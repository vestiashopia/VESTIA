import {
  ChangeEvent,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  Icon,
  Product,
  StockNote,
  fetchStock,
  formatPrice,
  photos,
  skuFor,
  toProduct,
  trackClick,
} from "./shared";
import { api, getToken, UNAUTHORIZED_EVENT } from "./api";
import { CartApi, CartLine, useCart } from "./cart";
import { SessionProvider, STAFF_ROLES, useSession } from "./session";
import AuthPage from "./pages/AuthPage";
import Checkout from "./pages/Checkout";
import Account from "./pages/Account";
import Admin from "./pages/Admin";

export type Page =
  | "home"
  | "catalog"
  | "product"
  | "tryon"
  | "cart"
  | "login"
  | "checkout"
  | "account"
  | "admin";
type CatalogContextValue = {
  products: Product[];
  selectedProduct: Product | null;
  selectProduct: (product: Product) => void;
};

const CatalogContext = createContext<CatalogContextValue | null>(null);

function useCatalog() {
  const context = useContext(CatalogContext);
  if (!context) throw new Error("CatalogContext is not available");
  return context;
}

function App() {
  return (
    <SessionProvider>
      <Shop />
    </SessionProvider>
  );
}

function Shop() {
  const { session, hasRole } = useSession();
  const [page, setPage] = useState<Page>("home");
  /** Page à rouvrir après la connexion (ex. : le paiement) */
  const [afterLogin, setAfterLogin] = useState<Page>("account");
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogRequest, setCatalogRequest] = useState(0);
  const [favorites, setFavorites] = useState<number[]>([]);
  const [menu, setMenu] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setCatalogLoading(true);
    setCatalogError("");

    const catalogRequestPromise = fetch("/api/v1/products").then(async (response) => {
      if (!response.ok) {
        throw new Error(`Catalog request failed (${response.status}).`);
      }
      const data: unknown = await response.json();
      if (!Array.isArray(data)) {
        throw new Error("The catalog API returned an invalid response.");
      }
      return data.map(toProduct);
    });
    // Le stock est un complément : s'il est indisponible, le catalogue s'affiche quand même
    const stockRequest = fetchStock().catch(() => new Map<number, number>());

    Promise.all([catalogRequestPromise, stockRequest])
      .then(([catalog, stock]) =>
        catalog.map((product) => ({ ...product, stock: stock.get(product.id) })),
      )
      .then((catalog) => {
        if (cancelled) return;
        setProducts(catalog);
        setSelectedProduct((current) =>
          catalog.find((product) => product.id === current?.id) ?? catalog[0] ?? null,
        );
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setProducts([]);
        setSelectedProduct(null);
        setCatalogError(error instanceof Error ? error.message : "Could not load the catalog.");
      })
      .finally(() => {
        if (!cancelled) setCatalogLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [catalogRequest]);

  const go = (next: Page) => {
    // Pages réservées : connexion d'abord, puis retour sur la page demandée
    if ((next === "checkout" || next === "account" || next === "admin") && !session) {
      setAfterLogin(next);
      next = "login";
    } else if (next === "login") {
      setAfterLogin("account");
    }
    setPage(next);
    setMenu(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const notify = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(""), 2600);
  }, []);
  const cart = useCart(products, session?.token ?? null, notify);
  const add = (product: Product, size?: string, color?: string, qty = 1) =>
    cart.add(product, size ?? (product.sizes.includes("M") ? "M" : product.sizes[0]), color ?? product.color, qty);
  const count = cart.lines.reduce((sum, item) => sum + item.qty, 0);
  /** Recharge catalogue + stock (après une commande, une annulation ou une modification admin) */
  const refreshCatalog = useCallback(() => setCatalogRequest((request) => request + 1), []);

  // Pastille des notifications non lues
  const refreshUnread = useCallback(() => {
    if (!session) return setUnread(0);
    api<{ unread_count: number }>("/api/v1/notifications/unread/count")
      .then((data) => setUnread(data.unread_count))
      .catch(() => setUnread(0));
  }, [session]);
  useEffect(() => {
    refreshUnread();
    const timer = window.setInterval(refreshUnread, 60000);
    return () => window.clearInterval(timer);
  }, [refreshUnread]);

  // Une page protégée ouverte sans session (ex. : jeton expiré) renvoie vers la connexion,
  // et la connexion réussie ramène sur la page demandée
  useEffect(() => {
    if (!session && (page === "checkout" || page === "account" || page === "admin")) {
      setAfterLogin(page);
      setPage("login");
    } else if (session && page === "login") {
      setPage(afterLogin);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [session, page, afterLogin]);

  return (
    <CatalogContext.Provider
      value={{
        products,
        selectedProduct,
        selectProduct: (product: Product) => {
          setSelectedProduct(product);
          trackClick("PAGE_VIEW", { productId: product.id, page: `/product/${product.id}` });
        },
      }}
    >
      <div className="min-h-screen bg-[#FAF9F6] text-[#171717]">
      <Announcement />
      <Header
        page={page}
        go={go}
        count={count}
        unread={unread}
        signedIn={!!session}
        staff={hasRole(...STAFF_ROLES)}
        menu={menu}
        setMenu={setMenu}
        onSearch={() => setSearchOpen(true)}
      />
      <main>
        {catalogError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-center gap-3 bg-[#f2e7e2] px-5 py-3 text-center text-sm"
          >
            <span>Could not load products: {catalogError}</span>
            <button
              onClick={() => setCatalogRequest((request) => request + 1)}
              className="underline"
            >
              Retry
            </button>
          </div>
        )}
        {catalogLoading && products.length === 0 && (
          <p role="status" className="px-5 py-4 text-center text-sm text-[#77736D]">
            Loading products…
          </p>
        )}
        {page === "home" && (
          <Home
            go={go}
            add={add}
            favorites={favorites}
            setFavorites={setFavorites}
            notify={notify}
          />
        )}
        {page === "catalog" && (
          <Catalog
            go={go}
            add={add}
            favorites={favorites}
            setFavorites={setFavorites}
            notify={notify}
          />
        )}
        {page === "product" && (
          <ProductPage
            go={go}
            add={add}
            favorites={favorites}
            setFavorites={setFavorites}
            notify={notify}
          />
        )}
        {page === "tryon" && <TryOn go={go} add={add} notify={notify} />}
        {page === "cart" && <Cart cart={cart} go={go} />}
        {page === "login" && <AuthPage notify={notify} />}
        {page === "checkout" && session && (
          <Checkout cart={cart} go={go} notify={notify} onOrderPlaced={refreshCatalog} />
        )}
        {page === "account" && session && (
          <Account
            go={go}
            notify={notify}
            onOrdersChanged={refreshCatalog}
            onNotificationsChanged={refreshUnread}
          />
        )}
        {page === "admin" && session && (
          <Admin go={go} notify={notify} products={products} onCatalogChanged={refreshCatalog} />
        )}
      </main>
      {page !== "tryon" && page !== "admin" && <Footer go={go} notify={notify} />}
      {searchOpen && <SearchModal close={() => setSearchOpen(false)} go={go} />}
      {toast && (
        <div className="toast">
          <Icon name="check" size={17} />
          {toast}
        </div>
      )}
      </div>
    </CatalogContext.Provider>
  );
}

const Announcement = () => (
  <div className="bg-[#171717] px-4 py-2 text-center text-[10px] tracking-[.18em] text-white uppercase">
    Complimentary delivery on orders over €150
  </div>
);

function Header({
  page,
  go,
  count,
  unread,
  signedIn,
  staff,
  menu,
  setMenu,
  onSearch,
}: {
  page: Page;
  go: (p: Page) => void;
  count: number;
  unread: number;
  signedIn: boolean;
  staff: boolean;
  menu: boolean;
  setMenu: (v: boolean) => void;
  onSearch: () => void;
}) {
  const nav = ["Home", "New Arrivals", "Women", "Men", "Collections"];
  return (
    <header className="sticky top-0 z-40 border-b border-[#EAE7E2] bg-[#FAF9F6]/95 backdrop-blur">
      <div className="mx-auto flex h-[74px] max-w-[1480px] items-center justify-between px-5 lg:px-10">
        <button className="lg:hidden" onClick={() => setMenu(!menu)} aria-label="Open menu">
          <Icon name={menu ? "close" : "menu"} />
        </button>
        <button onClick={() => go("home")} className="font-serif text-[27px] tracking-[.19em]">
          VESTIA
        </button>
        <nav className="hidden items-center gap-9 lg:flex">
          {nav.map((item) => (
            <button
              key={item}
              onClick={() => go(item === "Home" ? "home" : "catalog")}
              className={`nav-link ${page === "home" && item === "Home" ? "active" : ""}`}
            >
              {item}
            </button>
          ))}
        </nav>
        <div className="flex items-center gap-4 sm:gap-6">
          <button onClick={onSearch} aria-label="Search">
            <Icon name="search" />
          </button>
          {staff && (
            <button
              onClick={() => go("admin")}
              className={`hidden text-[10px] tracking-[.14em] uppercase sm:block ${page === "admin" ? "border-b border-black" : ""}`}
            >
              Back office
            </button>
          )}
          <button
            className="relative hidden sm:block"
            onClick={() => go(signedIn ? "account" : "login")}
            aria-label={signedIn ? "My account" : "Sign in"}
            title={signedIn ? "My account" : "Sign in"}
          >
            <Icon name="user" />
            {unread > 0 && (
              <span className="absolute -right-1.5 -top-1 h-2.5 w-2.5 rounded-full bg-[#8a352d]" aria-label={`${unread} unread notifications`} />
            )}
          </button>
          <button onClick={() => go("cart")} className="relative" aria-label="Shopping bag">
            <Icon name="bag" />
            <span className="absolute -right-2.5 -top-2 flex h-[17px] min-w-[17px] items-center justify-center rounded-full bg-[#171717] px-1 text-[9px] text-white">
              {count}
            </span>
          </button>
        </div>
      </div>
      {menu && (
        <nav className="border-t border-[#EAE7E2] bg-[#FAF9F6] px-6 py-5 lg:hidden">
          {nav.map((item) => (
            <button
              key={item}
              onClick={() => go(item === "Home" ? "home" : "catalog")}
              className="block w-full border-b border-[#EAE7E2] py-3 text-left text-xs tracking-[.15em] uppercase"
            >
              {item}
            </button>
          ))}
          <button
            onClick={() => go(signedIn ? "account" : "login")}
            className="block w-full border-b border-[#EAE7E2] py-3 text-left text-xs tracking-[.15em] uppercase"
          >
            {signedIn ? `My account${unread ? ` (${unread})` : ""}` : "Sign in"}
          </button>
          {staff && (
            <button
              onClick={() => go("admin")}
              className="block w-full border-b border-[#EAE7E2] py-3 text-left text-xs tracking-[.15em] uppercase"
            >
              Back office
            </button>
          )}
        </nav>
      )}
    </header>
  );
}

function Home({ go, add, favorites, setFavorites, notify }: any) {
  const { products } = useCatalog();
  return (
    <>
      <section className="hero relative min-h-[720px] overflow-hidden lg:min-h-[790px]">
        <img
          src={photos.hero}
          className="absolute inset-0 h-full w-full object-cover object-center"
          alt="VESTIA neutral tailoring editorial"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-black/50 via-black/10 to-transparent" />
        <div className="relative mx-auto flex min-h-[720px] max-w-[1480px] items-end px-6 pb-20 text-white lg:min-h-[790px] lg:items-center lg:px-10 lg:pb-0">
          <div className="max-w-[610px]">
            <p className="eyebrow text-white">The new perspective — SS 2026</p>
            <h1 className="mt-5 font-serif text-6xl leading-[.94] tracking-[-.035em] md:text-8xl">
              Fashion that
              <br />
              fits you.
            </h1>
            <p className="mt-7 max-w-md text-sm leading-6 text-white/85 md:text-base">
              Discover considered silhouettes and experience the future of fitting with our
              AI-powered virtual try-on.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <button onClick={() => go("catalog")} className="btn bg-white text-[#171717]">
                Explore collection
              </button>
              <button
                onClick={() => go("tryon")}
                className="btn border border-white text-white hover:bg-white hover:text-[#171717]"
              >
                <Icon name="sparkle" size={18} />
                Try it with AI
              </button>
            </div>
          </div>
        </div>
        <div className="absolute bottom-7 right-8 hidden text-[10px] tracking-[.2em] text-white/70 uppercase lg:block">
          Campaign 01 / 06
        </div>
      </section>

      <section className="section">
        <SectionTitle
          eyebrow="Just in"
          title="New arrivals"
          action="View all pieces"
          onClick={() => go("catalog")}
        />
        <div className="mt-10 grid grid-cols-2 gap-x-4 gap-y-9 lg:grid-cols-4 lg:gap-6">
          {products.slice(0, 4).map((p) => (
            <ProductCard
              key={p.id}
              product={p}
              go={go}
              add={add}
              favorites={favorites}
              setFavorites={setFavorites}
              notify={notify}
            />
          ))}
        </div>
      </section>

      <section className="mx-auto grid max-w-[1480px] gap-4 px-5 pb-24 md:grid-cols-2 lg:px-10">
        <CollectionCard
          image={photos.duo}
          title="The Quiet Edit"
          sub="Soft structure. Effortless movement."
          onClick={() => go("catalog")}
        />
        <CollectionCard
          image={photos.coat}
          title="Modern Tailoring"
          sub="A new code for everyday dressing."
          onClick={() => go("catalog")}
        />
      </section>

      <section className="bg-[#E8E0D5]">
        <div className="mx-auto grid max-w-[1480px] items-center lg:grid-cols-2">
          <div className="order-2 px-7 py-16 lg:order-1 lg:px-20 lg:py-24">
            <p className="eyebrow">VESTIA virtual fitting room</p>
            <h2 className="mt-5 max-w-xl font-serif text-5xl leading-[1.03] md:text-7xl">
              See the fit.
              <br />
              <em>Feel certain.</em>
            </h2>
            <p className="mt-7 max-w-md text-sm leading-7 text-[#615d57]">
              Upload a photo, select your size, and discover how each piece could look on you. A
              thoughtful new way to shop, made to reduce uncertainty.
            </p>
            <div className="mt-6 grid max-w-md grid-cols-3 gap-4 border-y border-black/10 py-5">
              {["Upload photo", "Choose a piece", "See your look"].map((x, i) => (
                <div key={x}>
                  <span className="font-serif text-xl">0{i + 1}</span>
                  <p className="mt-1 text-[10px] tracking-wider uppercase">{x}</p>
                </div>
              ))}
            </div>
            <button onClick={() => go("tryon")} className="btn mt-8 bg-[#171717] text-white">
              <Icon name="sparkle" size={18} />
              Experience AI try-on
            </button>
          </div>
          <div className="order-1 h-[570px] lg:order-2 lg:h-[740px]">
            <img
              src={photos.ivory}
              className="h-full w-full object-cover"
              alt="Model wearing an ivory dress"
            />
          </div>
        </div>
      </section>

      <section className="section text-center">
        <p className="eyebrow">Worn & loved</p>
        <div className="mx-auto mt-9 max-w-4xl">
          <p className="font-serif text-3xl leading-snug md:text-5xl">
            “The virtual try-on gave me the confidence to choose a silhouette I would never have
            tried before. It felt personal, simple, and remarkably considered.”
          </p>
          <p className="mt-7 text-[11px] tracking-[.16em] uppercase">Amelia R. — London</p>
          <div className="mt-6 flex justify-center gap-2">
            <i className="h-1.5 w-6 bg-[#171717]" />
            <i className="h-1.5 w-1.5 bg-[#c9c3ba]" />
            <i className="h-1.5 w-1.5 bg-[#c9c3ba]" />
          </div>
        </div>
      </section>
      <Newsletter notify={notify} />
    </>
  );
}

function SectionTitle({ eyebrow, title, action, onClick }: any) {
  return (
    <div className="flex items-end justify-between gap-5">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2 className="mt-3 font-serif text-4xl md:text-5xl">{title}</h2>
      </div>
      <button onClick={onClick} className="link-arrow hidden sm:flex">
        {action}
        <Icon name="arrow" size={17} />
      </button>
    </div>
  );
}

function CollectionCard({ image, title, sub, onClick }: any) {
  return (
    <button onClick={onClick} className="group relative h-[600px] overflow-hidden text-left">
      <img
        src={image}
        alt=""
        className="h-full w-full object-cover transition duration-700 group-hover:scale-[1.025]"
      />
      <div className="absolute inset-0 bg-gradient-to-t from-black/55 via-transparent to-transparent" />
      <div className="absolute bottom-0 p-8 text-white md:p-12">
        <p className="text-[10px] tracking-[.2em] uppercase">{sub}</p>
        <h3 className="mt-3 font-serif text-4xl md:text-5xl">{title}</h3>
        <span className="mt-6 flex items-center gap-3 text-xs tracking-[.12em] uppercase">
          Discover <Icon name="arrow" size={17} />
        </span>
      </div>
    </button>
  );
}

function ProductCard({ product, go, add, favorites, setFavorites, notify }: any) {
  const { selectProduct } = useCatalog();
  const liked = favorites.includes(product.id);
  const openProduct = () => {
    selectProduct(product);
    go("product");
  };
  return (
    <article className="group">
      <div className="relative aspect-[3/4] overflow-hidden bg-[#eeeae4]">
        <button
          onClick={openProduct}
          className="absolute inset-0 z-10"
          aria-label={`View ${product.name}`}
        />
        <img
          src={product.image}
          className="h-full w-full object-cover transition duration-500 group-hover:opacity-0"
          alt={product.name}
        />
        <img
          src={product.image2}
          className="absolute inset-0 h-full w-full object-cover opacity-0 transition duration-500 group-hover:opacity-100"
          alt=""
        />
        {product.badge && (
          <span className="absolute left-3 top-3 bg-[#FAF9F6] px-2.5 py-1.5 text-[9px] tracking-[.14em]">
            {product.badge}
          </span>
        )}
        <button
          onClick={() =>
            setFavorites(
              liked
                ? favorites.filter((x: number) => x !== product.id)
                : [...favorites, product.id],
            )
          }
          className={`absolute right-3 top-3 z-20 rounded-full bg-[#FAF9F6]/90 p-2 ${liked ? "fill-[#171717]" : ""}`}
          aria-label="Favorite"
        >
          <Icon name="heart" size={17} />
        </button>
        <div className="absolute inset-x-3 bottom-3 z-20 flex translate-y-3 gap-2 opacity-0 transition group-hover:translate-y-0 group-hover:opacity-100">
          <button
            onClick={() => add(product)}
            disabled={product.stock !== undefined && product.stock <= 0}
            className="flex-1 bg-[#FAF9F6] py-3 text-[10px] tracking-[.12em] uppercase disabled:opacity-50"
          >
            {product.stock !== undefined && product.stock <= 0 ? "Sold out" : "Quick add"}
          </button>
          <button
            onClick={openProduct}
            className="bg-[#171717] px-4 text-[10px] tracking-[.12em] text-white uppercase"
          >
            View
          </button>
        </div>
      </div>
      <div className="mt-4 flex items-start justify-between gap-3">
        <div>
          <button onClick={openProduct} className="text-left text-sm">
            {product.name}
          </button>
          <p className="mt-1 text-xs text-[#77736D]">
            {product.color} <StockNote product={product} />
          </p>
        </div>
        <span className="text-sm">{formatPrice(product.price)}</span>
      </div>
      <div className="mt-3 flex items-center justify-between">
        <div className="flex gap-1.5">
          {product.colors.map((c: string) => (
            <i
              key={c}
              style={{ background: c }}
              className="h-3 w-3 rounded-full border border-black/10"
            />
          ))}
        </div>
        <button
          onClick={() => go("tryon")}
          className="flex items-center gap-1 text-[9px] tracking-[.12em] uppercase"
        >
          <Icon name="sparkle" size={13} />
          Virtual try-on
        </button>
      </div>
    </article>
  );
}

function Catalog({ go, add, favorites, setFavorites, notify }: any) {
  const { products } = useCatalog();
  const [category, setCategory] = useState("All");
  const [sort, setSort] = useState("Newest");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState(false);
  const shown = useMemo(() => {
    let list = products.filter(
      (p) =>
        (category === "All" || p.category === category) &&
        p.name.toLowerCase().includes(query.toLowerCase()),
    );
    if (sort === "Price low to high") list = [...list].sort((a, b) => a.price - b.price);
    if (sort === "Price high to low") list = [...list].sort((a, b) => b.price - a.price);
    return list;
  }, [products, category, sort, query]);
  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) return;
    const timer = window.setTimeout(() => trackClick("SEARCH_QUERY", { query: term, page: "/catalog" }), 800);
    return () => window.clearTimeout(timer);
  }, [query]);
  // Catégories présentes dans le catalogue (ordre habituel d'abord, puis les nouvelles par ordre alphabétique)
  const cats = useMemo(() => {
    const usual = ["Dresses", "Tops", "Pants", "Skirts", "Jackets", "Shoes", "Accessories"];
    const present = [...new Set(products.map((product) => product.category))];
    const rank = (category: string) => (usual.includes(category) ? usual.indexOf(category) : usual.length);
    return ["All", ...present.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))];
  }, [products]);
  useEffect(() => {
    if (category !== "All" && !cats.includes(category)) setCategory("All");
  }, [cats, category]);
  return (
    <div className="pb-24">
      <div className="border-b border-[#EAE7E2] px-5 py-16 text-center md:py-24">
        <p className="eyebrow">The VESTIA edit</p>
        <h1 className="mt-4 font-serif text-5xl md:text-7xl">New arrivals</h1>
        <p className="mx-auto mt-5 max-w-lg text-sm leading-6 text-[#77736D]">
          Modern pieces, made to become part of your everyday ritual.
        </p>
      </div>
      <div className="sticky top-[74px] z-30 border-b border-[#EAE7E2] bg-[#FAF9F6]">
        <div className="mx-auto flex max-w-[1480px] items-center justify-between gap-3 px-5 py-4 lg:px-10">
          <div className="hidden items-center gap-6 lg:flex">
            {cats.map((c) => (
              <button
                key={c}
                onClick={() => setCategory(c)}
                className={`text-[10px] tracking-[.12em] uppercase ${category === c ? "border-b border-black pb-1" : "text-[#77736D]"}`}
              >
                {c}
              </button>
            ))}
          </div>
          <button
            onClick={() => setFilters(!filters)}
            className="flex items-center gap-2 text-[10px] tracking-[.12em] uppercase lg:hidden"
          >
            Filters <Icon name="plus" size={15} />
          </button>
          <div className="flex items-center gap-4">
            <label className="hidden items-center gap-2 border-b border-[#c9c4bd] py-1 md:flex">
              <Icon name="search" size={15} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search styles"
                className="w-28 bg-transparent text-xs outline-none"
              />
            </label>
            <label className="flex items-center gap-1 text-[10px] tracking-[.1em] uppercase">
              <span className="hidden sm:inline">Sort:</span>
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value)}
                className="bg-transparent outline-none"
              >
                <option>Newest</option>
                <option>Price low to high</option>
                <option>Price high to low</option>
                <option>Popularity</option>
              </select>
            </label>
          </div>
        </div>
        {filters && (
          <div className="grid grid-cols-2 gap-3 border-t border-[#EAE7E2] p-5 lg:hidden">
            {cats.map((c) => (
              <button
                key={c}
                onClick={() => {
                  setCategory(c);
                  setFilters(false);
                }}
                className={`border p-3 text-xs ${category === c ? "border-black" : "border-[#EAE7E2]"}`}
              >
                {c}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="mx-auto max-w-[1480px] px-5 pt-8 lg:px-10">
        <div className="mb-7 flex justify-between text-xs text-[#77736D]">
          <span>{shown.length} pieces</span>
          <button
            onClick={() => {
              setCategory("All");
              setQuery("");
            }}
            className="underline"
          >
            Clear filters
          </button>
        </div>
        {shown.length ? (
          <div className="grid grid-cols-2 gap-x-4 gap-y-10 lg:grid-cols-4 lg:gap-x-6 lg:gap-y-14">
            {shown.map((p) => (
              <ProductCard
                key={p.id}
                product={p}
                go={go}
                add={add}
                favorites={favorites}
                setFavorites={setFavorites}
                notify={notify}
              />
            ))}
          </div>
        ) : (
          <div className="py-28 text-center font-serif text-3xl">No pieces match your search.</div>
        )}
      </div>
    </div>
  );
}

function ProductPage({ go, add, favorites, setFavorites, notify }: any) {
  const { selectedProduct: p } = useCatalog();
  const [size, setSize] = useState("M");
  const [color, setColor] = useState("");
  const [qty, setQty] = useState(1);
  const [open, setOpen] = useState("Description");
  const [related, setRelated] = useState<Product[]>([]);
  useEffect(() => {
    let active = true;
    setRelated([]);
    if (p) api<unknown[]>(`/api/v1/recommendations/${p.id}`, { auth: false })
      .then(items => { if (active) setRelated(items.map(toProduct)); })
      .catch(() => {});
    return () => { active = false; };
  }, [p]);
  useEffect(() => {
    setColor(p?.color ?? "");
    setSize(p && !p.sizes.includes("M") ? p.sizes[0] : "M");
    setQty(1);
  }, [p]);
  if (!p) {
    return (
      <div className="px-5 py-28 text-center text-sm text-[#77736D]">
        No product is selected. Choose an item from the collection.
      </div>
    );
  }
  const liked = favorites.includes(p.id);
  return (
    <div className="mx-auto max-w-[1480px] px-5 py-7 lg:px-10">
      <div className="mb-7 text-[10px] tracking-[.12em] text-[#77736D] uppercase">
        <button onClick={() => go("home")}>Home</button> /{" "}
        <button onClick={() => go("catalog")}>{p.category}</button> /{" "}
        <span className="text-[#171717]">{p.name}</span>
      </div>
      <div className="grid gap-10 lg:grid-cols-[1.55fr_.85fr] lg:gap-16">
        <div className="grid gap-3 sm:grid-cols-2">
          {p.images.map((img, i) => (
            <div
              key={`${img}-${i}`}
              className={`${
                i === 0
                  ? "sm:col-span-2 sm:aspect-[1.24/1]"
                  : // une photo seule sur sa ligne prend toute la largeur
                    p.images.length % 2 === 0 && i === p.images.length - 1
                    ? "aspect-[3/4] sm:col-span-2 sm:aspect-[1.24/1]"
                    : "aspect-[3/4]"
              } overflow-hidden bg-[#eeeae4]`}
            >
              <img src={img} className="h-full w-full object-cover" alt={i === 0 ? p.name : ""} />
            </div>
          ))}
        </div>
        <div className="lg:sticky lg:top-28 lg:self-start">
          <p className="eyebrow">VESTIA signature</p>
          <h1 className="mt-4 font-serif text-4xl leading-tight md:text-5xl">{p.name}</h1>
          <p className="mt-4 text-base">{formatPrice(p.price)}</p>
          <p className="mt-1 text-xs text-[#77736D]">
            Taxes included <StockNote product={p} />
          </p>
          <div className="mt-8 border-t border-[#EAE7E2] pt-6">
            <div className="flex justify-between text-xs">
              <span>
                Color: <b className="font-normal">{color}</b>
              </span>
              <span className="text-[#77736D]">{p.colorOptions.length} colors</span>
            </div>
            <div className="mt-4 flex gap-3">
              {p.colorOptions.map((option) => (
                <button
                  key={option.name}
                  onClick={() => setColor(option.name)}
                  aria-label={option.name}
                  className={`h-8 w-8 rounded-full border-2 ${color === option.name ? "border-black p-[3px]" : "border-transparent"}`}
                >
                  <i
                    className="block h-full w-full rounded-full"
                    style={{ background: option.code }}
                  />
                </button>
              ))}
            </div>
          </div>
          <div className="mt-7">
            <div className="flex justify-between text-xs">
              <span>Select size</span>
              <button
                className="underline text-[#77736D]"
                onClick={() => notify("Size guide: XS–XL follows EU sizing")}
              >
                Size guide
              </button>
            </div>
            <div className="mt-4 grid grid-cols-5 gap-2">
              {p.sizes.map((s) => (
                <button
                  onClick={() => setSize(s)}
                  key={s}
                  disabled={p.variants.length > 0 && !skuFor(p, s, color)}
                  className={`border py-3 text-xs disabled:cursor-not-allowed disabled:opacity-30 ${size === s ? "border-[#171717] bg-[#171717] text-white" : "border-[#D9D5CF]"}`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
          <div className="mt-7 flex h-12 items-center justify-between border border-[#D9D5CF] px-4 text-sm">
            <button onClick={() => setQty(Math.max(1, qty - 1))}>
              <Icon name="minus" size={16} />
            </button>
            {qty}
            <button
              onClick={() =>
                p.stock !== undefined && qty >= p.stock
                  ? notify(`Only ${p.stock} available`)
                  : setQty(qty + 1)
              }
            >
              <Icon name="plus" size={16} />
            </button>
          </div>
          <button
            onClick={() => add(p, size, color, qty)}
            disabled={p.stock !== undefined && p.stock <= 0}
            className="btn mt-3 w-full bg-[#171717] text-white disabled:opacity-40"
          >
            {p.stock !== undefined && p.stock <= 0
              ? "Sold out"
              : `Add to bag — ${formatPrice(p.price * qty)}`}
          </button>
          <button
            onClick={() => go("tryon")}
            className="btn ai-btn mt-3 w-full border border-[#B69B7D] bg-[#E8E0D5]"
          >
            <Icon name="sparkle" size={19} />
            Try it on with AI
          </button>
          <button
            onClick={() =>
              setFavorites(
                liked ? favorites.filter((x: number) => x !== p.id) : [...favorites, p.id],
              )
            }
            className="mt-5 flex w-full items-center justify-center gap-2 text-[10px] tracking-[.12em] uppercase"
          >
            <Icon name="heart" size={16} />
            {liked ? "Saved to wishlist" : "Add to wishlist"}
          </button>
          <div className="mt-8 border-t border-[#EAE7E2]">
            {["Description", "Materials & care", "Delivery & returns"].map((x) => (
              <div key={x} className="border-b border-[#EAE7E2]">
                <button
                  onClick={() => setOpen(open === x ? "" : x)}
                  className="flex w-full justify-between py-5 text-xs tracking-[.08em] uppercase"
                >
                  {x}
                  <Icon name={open === x ? "minus" : "plus"} size={15} />
                </button>
                {open === x && (
                  <p className="pb-5 text-sm leading-6 text-[#77736D]">
                    {x === "Description"
                      ? p.description
                      : x === "Materials & care"
                        ? `${p.material ?? "Responsibly sourced materials"}. Dry clean only; store hanging in the garment bag provided.`
                        : "Complimentary delivery over €150. Standard delivery in 2–4 business days. Returns accepted within 30 days."}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
      {related.length > 0 && <section className="mt-12">
        <h2 className="mb-6 font-serif text-3xl">Similar pieces</h2>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {related.map(product => <ProductCard key={product.id} {...{ product, go, add, favorites, setFavorites, notify }} />)}
        </div>
      </section>}
    </div>
  );
}

function TryOn({ go, add, notify }: any) {
  const { products, selectedProduct } = useCatalog();
  const product = selectedProduct ?? products[0] ?? null;
  const [step, setStep] = useState(1);
  const [preview, setPreview] = useState("");
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [size, setSize] = useState("M");
  const [compare, setCompare] = useState(52);
  const input = useRef<HTMLInputElement>(null);
  const upload = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setPreview(URL.createObjectURL(file));
      setStep(2);
    }
  };
  const [result, setResult] = useState("");
  useEffect(() => () => URL.revokeObjectURL(preview), [preview]);
  useEffect(() => () => URL.revokeObjectURL(result), [result]);
  const generate = async () => {
    const token = getToken();
    if (!token) return notify("Please sign in to use virtual try-on");
    if (!product) return notify("Please select a garment");
    if (!preview) return notify("Please upload a photo first");
    if (!consent) return notify("Please confirm photo processing consent");
    setLoading(true);
    setStep(3);
    try {
      const garment = await fetch(product.image);
      if (!garment.ok) throw new Error("The garment photo is unavailable.");
      const body = new FormData();
      body.append("photo", await (await fetch(preview)).blob(), "photo");
      body.append("garment", await garment.blob(), "garment");
      const response = await fetch("/api/v1/tryon", {
        method: "POST", headers: { Authorization: `Bearer ${token}` }, body,
      });
      if (!response.ok) {
        // Session expirée : déconnexion comme pour les autres appels (client commun api.ts)
        if (response.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
        const error = await response.json().catch(() => ({}));
        throw new Error(
          response.status === 401
            ? "Your session has expired. Please sign in again."
            : error.detail || "Try-on failed. Please try again.",
        );
      }
      setResult(URL.createObjectURL(await response.blob()));
      setStep(4);
    } catch (error) {
      notify(error instanceof Error ? error.message : "Try-on failed.");
      setStep(2);
    } finally {
      setLoading(false);
    }
  };
  return (
    <div className="min-h-[calc(100vh-108px)] bg-[#f2eee8]">
      <div className="border-b border-black/10 bg-[#FAF9F6] px-5 py-5">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <button
            onClick={() => go("product")}
            className="flex items-center gap-2 text-[10px] tracking-wider uppercase"
          >
            ← Back to product
          </button>
          <div className="flex items-center gap-2">
            <Icon name="sparkle" size={17} />
            <span className="font-serif text-xl">VESTIA Fitting Room</span>
          </div>
          <span className="hidden text-[10px] tracking-wider text-[#77736D] uppercase md:block">
            Private & secure
          </span>
        </div>
      </div>
      <div className="mx-auto max-w-6xl px-5 py-9 lg:py-14">
        <div className="mb-10 flex items-center justify-center">
          {["Your photo", "Garment", "Generate", "Your look"].map((label, i) => (
            <div key={label} className="flex items-center">
              <div className="flex flex-col items-center">
                <i
                  className={`flex h-8 w-8 items-center justify-center rounded-full text-[11px] ${step >= i + 1 ? "bg-[#171717] text-white" : "border border-[#bbb5ad]"}`}
                >
                  {step > i + 1 ? <Icon name="check" size={14} /> : i + 1}
                </i>
                <span className="mt-2 hidden text-[9px] tracking-wider uppercase sm:block">
                  {label}
                </span>
              </div>
              {i < 3 && (
                <i
                  className={`mx-2 mb-4 h-px w-10 sm:w-20 ${step > i + 1 ? "bg-[#171717]" : "bg-[#cfc9c0]"}`}
                />
              )}
            </div>
          ))}
        </div>

        {loading ? (
          <div className="flex min-h-[570px] flex-col items-center justify-center bg-[#FAF9F6] px-5 text-center">
            <div className="loader">
              <Icon name="sparkle" size={30} />
            </div>
            <p className="eyebrow mt-8">Virtual try-on</p>
            <h2 className="mt-3 font-serif text-4xl">Creating your virtual look...</h2>
            <p className="mt-4 text-sm text-[#77736D]">
              Draping the satin and refining your silhouette.
            </p>
            <div className="mt-8 h-1 w-56 overflow-hidden bg-[#e5dfd7]">
              <i className="loading-bar block h-full bg-[#B69B7D]" />
            </div>
          </div>
        ) : step === 4 ? (
          <div className="grid overflow-hidden bg-[#FAF9F6] lg:grid-cols-[1.4fr_.8fr]">
            <div className="relative min-h-[620px] overflow-hidden bg-[#d8d1c8]">
              <img
                src={preview}
                className="absolute inset-0 h-full w-full object-cover"
                alt="Before"
              />
              <div
                className="absolute inset-y-0 left-0 overflow-hidden"
                style={{ width: `${compare}%` }}
              >
                <img
                  src={result}
                  className="h-full max-w-none object-cover"
                  style={{ width: "750px" }}
                  alt="Simulated after"
                />
              </div>
              <div className="absolute inset-y-0 w-px bg-white" style={{ left: `${compare}%` }}>
                <i className="absolute left-1/2 top-1/2 flex h-10 w-10 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-white shadow">
                  ↔
                </i>
              </div>
              <input
                type="range"
                min="5"
                max="95"
                value={compare}
                onChange={(e) => setCompare(Number(e.target.value))}
                className="absolute inset-0 z-10 h-full w-full cursor-ew-resize opacity-0"
              />
              <span className="absolute left-4 top-4 bg-white/90 px-3 py-2 text-[9px] tracking-wider uppercase">
                After · simulated preview
              </span>
              <span className="absolute right-4 top-4 bg-white/90 px-3 py-2 text-[9px] tracking-wider uppercase">
                Before
              </span>
            </div>
            <div className="flex flex-col p-7 lg:p-10">
              <p className="eyebrow">Your look is ready</p>
              <h2 className="mt-3 font-serif text-4xl">A new way to see yourself.</h2>
              <p className="mt-4 text-xs leading-5 text-[#77736D]">
                This AI preview illustrates the garment. Actual fit may vary.
              </p>
              {product && (
                <div className="mt-7 flex gap-4 border-y border-[#EAE7E2] py-5">
                  <img src={product.image} className="h-24 w-20 object-cover" alt={product.name} />
                  <div>
                    <p className="font-serif text-lg">{product.name}</p>
                    <p className="mt-2 text-xs text-[#77736D]">
                      {product.color} · Size {size}
                    </p>
                    <p className="mt-2 text-sm">{formatPrice(product.price)}</p>
                  </div>
                </div>
              )}
              <button
                onClick={() => product && add(product, size, product.color)}
                disabled={!product}
                className="btn mt-7 bg-[#171717] text-white"
              >
                Add to bag
              </button>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <button
                  onClick={() => {
                    setStep(2);
                  }}
                  className="btn border border-[#cfc9c0]"
                >
                  Try another
                </button>
              </div>
              <a href={result} download="vestia-look"
                className="mt-5 flex items-center justify-center gap-2 text-[10px] tracking-wider uppercase"
              >
                <Icon name="download" size={15} />
                Download image
              </a>
              <button onClick={() => setStep(2)} className="mt-auto pt-8 text-xs underline">
                Change size
              </button>
            </div>
          </div>
        ) : (
          <div className="grid overflow-hidden bg-[#FAF9F6] lg:grid-cols-[1.2fr_.8fr]">
            <div className="p-6 md:p-10 lg:p-14">
              <p className="eyebrow">Step 01</p>
              <h1 className="mt-3 font-serif text-4xl md:text-5xl">Upload your photo</h1>
              <p className="mt-4 max-w-lg text-sm leading-6 text-[#77736D]">
                For the most natural preview, choose a clear, full-body photo taken in good light.
              </p>
              <input
                ref={input}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={upload}
                className="hidden"
              />
              <button
                onClick={() => input.current?.click()}
                onDragOver={(e) => e.preventDefault()}
                className="mt-8 flex min-h-[350px] w-full flex-col items-center justify-center border border-dashed border-[#aaa39a] bg-[#f5f1eb] p-8"
              >
                {preview ? (
                  <img
                    src={preview}
                    className="max-h-[310px] max-w-full object-contain"
                    alt="Your upload preview"
                  />
                ) : (
                  <>
                    <i className="flex h-14 w-14 items-center justify-center rounded-full bg-[#E8E0D5]">
                      <Icon name="upload" size={24} />
                    </i>
                    <span className="mt-5 font-serif text-2xl">Drop your photo here</span>
                    <span className="mt-2 text-xs text-[#77736D]">
                      or click to browse · JPG, PNG, WEBP
                    </span>
                    <span className="btn mt-6 bg-[#171717] text-white">Upload your photo</span>
                  </>
                )}
              </button>
            </div>
            <aside className="border-l border-[#EAE7E2] bg-[#efe9e1] p-6 md:p-10">
              <p className="eyebrow">Step 02 · Selected garment</p>
              <div className="mt-6 flex gap-5">
                {product ? (
                  <>
                    <img src={product.image} className="h-40 w-28 object-cover" alt={product.name} />
                    <div>
                      <p className="font-serif text-xl">{product.name}</p>
                      <p className="mt-3 text-xs text-[#77736D]">{product.color}</p>
                      <p className="mt-2 text-sm">{formatPrice(product.price)}</p>
                      <button
                        onClick={() => go("catalog")}
                        className="mt-4 text-[10px] tracking-wider underline uppercase"
                      >
                        Change garment
                      </button>
                    </div>
                  </>
                ) : (
                  <div>
                    <p className="text-sm text-[#77736D]">No garment is available yet.</p>
                    <button
                      onClick={() => go("catalog")}
                      className="mt-4 text-[10px] tracking-wider underline uppercase"
                    >
                      Browse collection
                    </button>
                  </div>
                )}
              </div>
              <label className="mt-7 block text-xs">Select size</label>
              <div className="mt-3 grid grid-cols-5 gap-1">
                {["XS", "S", "M", "L", "XL"].map((s) => (
                  <button
                    onClick={() => setSize(s)}
                    className={`border py-2 text-xs ${size === s ? "border-black bg-black text-white" : "border-[#c8c0b6]"}`}
                    key={s}
                  >
                    {s}
                  </button>
                ))}
              </div>
              <div className="mt-8 border-t border-black/10 pt-6">
                <p className="text-xs font-medium">Photo guidelines</p>
                <ul className="mt-3 space-y-2 text-xs leading-5 text-[#6d6861]">
                  <li>• Stand facing the camera</li>
                  <li>• Keep your full body visible</li>
                  <li>• Avoid loose, layered clothing</li>
                  <li>• Use a simple, well-lit background</li>
                </ul>
              </div>
              <label className="mt-7 flex items-start gap-3 text-xs leading-5 text-[#5e5953]">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  className="mt-1 accent-black"
                />
                I agree to send my photo and the garment image to Google Gemini to generate this preview.
              </label>
              <button
                onClick={generate}
                className="btn mt-6 w-full bg-[#171717] text-white disabled:opacity-40"
                disabled={!preview}
              >
                <Icon name="sparkle" size={18} />
                Generate my look
              </button>
              <p className="mt-3 text-center text-[9px] tracking-wider text-[#77736D] uppercase">
                Prototype simulation · not real AI processing
              </p>
            </aside>
          </div>
        )}
      </div>
    </div>
  );
}

function Cart({ cart, go }: { cart: CartApi; go: (page: Page) => void }) {
  const lines = cart.lines;
  const subtotal = lines.reduce((sum, line) => sum + line.product.price * line.qty, 0);
  return (
    <div className="mx-auto max-w-[1280px] px-5 py-12 lg:px-10 lg:py-20">
      <p className="eyebrow">Your selection</p>
      <h1 className="mt-3 font-serif text-5xl md:text-6xl">
        Shopping bag <sup className="text-lg">({lines.length})</sup>
      </h1>
      {!lines.length ? (
        <div className="py-28 text-center">
          <p className="font-serif text-3xl">Your bag is waiting.</p>
          <button onClick={() => go("catalog")} className="btn mt-7 bg-[#171717] text-white">
            Explore collection
          </button>
        </div>
      ) : (
        <div className="mt-12 grid gap-12 lg:grid-cols-[1.5fr_.75fr] lg:gap-20">
          <div className={`border-t border-[#EAE7E2] ${cart.busy ? "opacity-60" : ""}`} aria-busy={cart.busy}>
            {lines.map((item: CartLine) => (
              <div key={item.key} className="flex gap-5 border-b border-[#EAE7E2] py-6 md:gap-8">
                <img
                  src={item.product.image}
                  alt={item.product.name}
                  className="h-40 w-28 object-cover md:h-52 md:w-40"
                />
                <div className="flex min-w-0 flex-1 flex-col">
                  <div className="flex justify-between gap-3">
                    <div>
                      <p className="font-serif text-xl md:text-2xl">{item.product.name}</p>
                      <p className="mt-2 text-xs text-[#77736D]">
                        Color: {item.color || "—"} · Size: {item.size || "—"}
                      </p>
                      <p className="mt-1 text-xs">
                        <StockNote product={item.product} />
                      </p>
                    </div>
                    <p className="text-sm">{formatPrice(item.product.price * item.qty)}</p>
                  </div>
                  <div className="mt-auto flex items-end justify-between">
                    <div className="flex h-10 w-28 items-center justify-between border border-[#D9D5CF] px-3 text-xs">
                      <button
                        onClick={() => cart.setQty(item, item.qty - 1)}
                        disabled={cart.busy || item.qty <= 1}
                        aria-label="Decrease quantity"
                      >
                        <Icon name="minus" size={13} />
                      </button>
                      {item.qty}
                      <button
                        onClick={() => cart.setQty(item, item.qty + 1)}
                        disabled={cart.busy}
                        aria-label="Increase quantity"
                      >
                        <Icon name="plus" size={13} />
                      </button>
                    </div>
                    <button
                      onClick={() => cart.remove(item)}
                      disabled={cart.busy}
                      className="text-[10px] tracking-wider underline uppercase"
                    >
                      Remove
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
          <aside className="h-fit bg-[#eee8e0] p-7 md:p-9">
            <h2 className="font-serif text-3xl">Order summary</h2>
            <div className="mt-7 space-y-4 border-b border-black/10 pb-6 text-sm">
              <div className="flex justify-between">
                <span>Delivery</span>
                <span className="text-[#77736D]">Calculated at checkout</span>
              </div>
            </div>
            <div className="flex justify-between py-6">
              <span className="font-medium">Subtotal</span>
              <span className="font-serif text-xl">{formatPrice(subtotal)}</span>
            </div>
            <button
              onClick={() => go("checkout")}
              disabled={cart.busy}
              className="btn w-full bg-[#171717] text-white disabled:opacity-50"
            >
              Secure checkout
            </button>
            <button
              onClick={() => go("catalog")}
              className="mt-5 w-full text-center text-[10px] tracking-wider underline uppercase"
            >
              Continue shopping
            </button>
            <div className="mt-7 border-t border-black/10 pt-5 text-xs leading-5 text-[#77736D]">
              Complimentary returns within 30 days.
              <br />
              Secure encrypted checkout.
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

function Newsletter({ notify }: any) {
  const [email, setEmail] = useState("");
  return (
    <section className="border-y border-[#EAE7E2] bg-[#F4F1EC] px-5 py-20 text-center">
      <p className="eyebrow">The private list</p>
      <h2 className="mt-4 font-serif text-4xl md:text-5xl">Notes on style, thoughtfully sent.</h2>
      <p className="mx-auto mt-4 max-w-md text-sm leading-6 text-[#77736D]">
        Receive new collections, editorial stories, and private access to VESTIA releases.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (email) {
            notify("Welcome to the VESTIA private list");
            setEmail("");
          }
        }}
        className="mx-auto mt-8 flex max-w-md border-b border-[#171717]"
      >
        <input
          required
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Your email address"
          className="flex-1 bg-transparent py-3 text-sm outline-none"
        />
        <button className="flex items-center gap-2 text-[10px] tracking-wider uppercase">
          Subscribe <Icon name="arrow" size={16} />
        </button>
      </form>
    </section>
  );
}

function Footer({ go, notify }: any) {
  return (
    <footer className="bg-[#171717] px-6 pb-8 pt-16 text-white lg:px-10">
      <div className="mx-auto grid max-w-[1480px] gap-12 md:grid-cols-[1.5fr_1fr_1fr_1fr]">
        <div>
          <button onClick={() => go("home")} className="font-serif text-3xl tracking-[.2em]">
            VESTIA
          </button>
          <p className="mt-5 max-w-xs text-xs leading-6 text-white/55">
            Discover your style.
            <br />
            Try it before you buy it.
          </p>
        </div>
        {[
          ["Shop", "New arrivals", "Women", "Men", "Collections"],
          ["About", "Our story", "AI fitting room", "Materials", "Journal"],
          ["Client care", "Contact", "Delivery & returns", "Size guide", "Privacy"],
        ].map(([title, ...links]) => (
          <div key={title}>
            <p className="text-[10px] tracking-[.15em] uppercase">{title}</p>
            <div className="mt-5 space-y-3">
              {links.map((link) => (
                <button
                  key={link}
                  onClick={() =>
                    link === "AI fitting room"
                      ? go("tryon")
                      : link.includes("arrivals") || ["Women", "Men", "Collections"].includes(link)
                        ? go("catalog")
                        : notify(`${link} preview opened`)
                  }
                  className="block text-xs text-white/55 hover:text-white"
                >
                  {link}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="mx-auto mt-16 flex max-w-[1480px] flex-col justify-between gap-5 border-t border-white/15 pt-7 text-[9px] tracking-[.12em] text-white/40 uppercase sm:flex-row">
        <span>© 2026 VESTIA. All rights reserved.</span>
        <span>Instagram &nbsp; Pinterest &nbsp; TikTok</span>
        <span>EUR / EN</span>
      </div>
    </footer>
  );
}

function SearchModal({ close, go }: any) {
  const { products, selectProduct } = useCatalog();
  const [q, setQ] = useState("");
  const results = products.filter((p) => p.name.toLowerCase().includes(q.toLowerCase()));
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) return;
    const timer = window.setTimeout(() => trackClick("SEARCH_QUERY", { query: term, page: "/search" }), 800);
    return () => window.clearTimeout(timer);
  }, [q]);
  return (
    <div className="fixed inset-0 z-50 bg-[#FAF9F6]/98 p-5 backdrop-blur">
      <button onClick={close} className="absolute right-7 top-7" aria-label="Close search">
        <Icon name="close" size={25} />
      </button>
      <div className="mx-auto max-w-3xl pt-20">
        <p className="eyebrow">Search VESTIA</p>
        <div className="mt-5 flex items-center border-b border-black pb-3">
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="What are you looking for?"
            className="w-full bg-transparent font-serif text-3xl outline-none md:text-5xl"
          />
          <Icon name="search" size={26} />
        </div>
        {q && (
          <div className="mt-8 grid grid-cols-2 gap-4 md:grid-cols-4">
            {results.slice(0, 4).map((p) => (
              <button
                onClick={() => {
                  close();
                  selectProduct(p);
                  go("product");
                }}
                key={p.id}
                className="text-left"
              >
                <img src={p.image} className="aspect-[3/4] w-full object-cover" />
                <p className="mt-2 text-xs">{p.name}</p>
              </button>
            ))}
          </div>
        )}
        <p className="mt-8 text-xs text-[#77736D]">Popular: satin dress, tailoring, new arrivals</p>
      </div>
    </div>
  );
}

export default App;
