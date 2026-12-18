import { FormEvent, useEffect, useMemo, useState } from "react";
import type { Page } from "../App";
import { api, ApiError } from "../api";
import { useSession } from "../session";
import { formatCents, Icon, photos, Product } from "../shared";
import { Field } from "./AuthPage";
import { PaymentsTable, State, useResource } from "./Account";
import { Payment } from "./orderUi";
import { ErrorBox, Panel, StockAlerts } from "./adminUi";
import { CatalogInsights, Fulfillment, LogisticsDashboard } from "./StaffDashboards";

/*
 * Back-office. Les onglets suivent les rôles exigés par chaque service :
 *   Tableau de bord complet (dashboard-api /kpis)  : ADMIN
 *   Logistique (dashboard-api /logistics + stock)  : ADMIN, LOGISTICS
 *   Commandes à expédier (orders /staff/orders)    : ADMIN, LOGISTICS
 *   Catalogue : conversion (dashboard-api /catalog): ADMIN, CATALOG_MANAGER
 *   Produits (catalogue)            : ADMIN, CATALOG_MANAGER
 *   Stock (stock-service)           : ADMIN, LOGISTICS
 *   Paiements (payment-service)     : ADMIN
 *   Comptes (auth-service)          : ADMIN
 */

type Tab = "overview" | "logistics" | "fulfillment" | "insights" | "products" | "stock" | "payments" | "users";

const TABS: { id: Tab; label: string; roles: string[] }[] = [
  { id: "overview", label: "Dashboard", roles: ["ADMIN"] },
  { id: "logistics", label: "Logistics", roles: ["ADMIN", "LOGISTICS"] },
  { id: "fulfillment", label: "Orders to ship", roles: ["ADMIN", "LOGISTICS"] },
  { id: "insights", label: "Catalogue insights", roles: ["ADMIN", "CATALOG_MANAGER"] },
  { id: "products", label: "Products", roles: ["ADMIN", "CATALOG_MANAGER"] },
  { id: "stock", label: "Stock", roles: ["ADMIN", "LOGISTICS"] },
  { id: "payments", label: "Payments", roles: ["ADMIN"] },
  { id: "users", label: "Accounts", roles: ["ADMIN"] },
];

export default function Admin({
  go,
  notify,
  products,
  onCatalogChanged,
}: {
  go: (page: Page) => void;
  notify: (message: string) => void;
  products: Product[];
  onCatalogChanged: () => void;
}) {
  const { session, hasRole } = useSession();
  const allowed = TABS.filter((tab) => hasRole(...tab.roles));
  const [tab, setTab] = useState<Tab | null>(allowed[0]?.id ?? null);

  if (!allowed.length) {
    return (
      <div className="px-5 py-28 text-center">
        <p className="font-serif text-3xl">The back office is reserved for VESTIA staff.</p>
        <button onClick={() => go("home")} className="btn mt-7 bg-[#171717] text-white">
          Back to the shop
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-[calc(100vh-108px)] bg-[#f4f1ec]">
      <div className="mx-auto max-w-[1480px] px-5 py-10 lg:px-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="eyebrow">VESTIA back office</p>
            <h1 className="mt-3 font-serif text-4xl md:text-5xl">
              {allowed.find((item) => item.id === tab)?.label}
            </h1>
          </div>
          <p className="text-xs text-[#77736D]">
            {session?.email} · {session?.roles.join(", ")}
          </p>
        </div>
        <div className="mt-8 flex gap-7 overflow-x-auto border-b border-black/10" role="tablist">
          {allowed.map((item) => (
            <button
              key={item.id}
              role="tab"
              aria-selected={tab === item.id}
              onClick={() => setTab(item.id)}
              className={`shrink-0 pb-3 text-[10px] tracking-[.14em] uppercase ${tab === item.id ? "border-b-2 border-[#171717]" : "text-[#77736D]"}`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="mt-8">
          {tab === "overview" && <Overview products={products} />}
          {tab === "logistics" && <LogisticsDashboard products={products} go={() => setTab("fulfillment")} />}
          {tab === "fulfillment" && <Fulfillment products={products} notify={notify} />}
          {tab === "insights" && <CatalogInsights products={products} />}
          {tab === "products" && <ProductsAdmin notify={notify} onCatalogChanged={onCatalogChanged} />}
          {tab === "stock" && <StockAdmin products={products} notify={notify} onCatalogChanged={onCatalogChanged} />}
          {tab === "payments" && <PaymentsAdmin />}
          {tab === "users" && <UsersAdmin notify={notify} />}
        </div>
      </div>
    </div>
  );
}


/* ─────────────────────────── Tableau de bord ─────────────────────────── */

type DayKpi = {
  day: string;
  orders_created?: number;
  orders_confirmed?: number;
  orders_cancelled?: number;
  revenue_cents?: number;
  refunded_cents?: number;
  items_sold?: number;
  active_customers?: number;
};

type Kpis = {
  total_orders_today: number;
  revenue_today_cents: number;
  active_users: number;
  orders_cancelled_today: number;
  payments_failed_today: number;
  totals: { orders_confirmed: number; orders_cancelled: number; revenue_cents: number; items_sold: number; refunded_cents: number };
  orders_by_day: DayKpi[];
  top_products: { product_id: string; views?: number; add_to_cart?: number; remove_from_cart?: number; score?: number }[];
  alerts: { type: string; product_id: number | string; remaining: number; threshold: number; since: string }[];
};

function Overview({ products }: { products: Product[] }) {
  const { data, error, loading, reload } = useResource<Kpis>("/api/v1/dashboard/kpis");
  const nameOf = (id: number | string) =>
    products.find((product) => String(product.id) === String(id))?.name ?? `Product #${id}`;

  if (!data) return <State loading={loading} error={error} retry={reload} />;

  const days = [...data.orders_by_day].sort((a, b) => a.day.localeCompare(b.day)).slice(-14);
  const maxRevenue = Math.max(1, ...days.map((day) => day.revenue_cents ?? 0));
  const topProducts = [...data.top_products].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const maxScore = Math.max(1, ...topProducts.map((product) => product.score ?? 0));

  const tiles: [string, string, string?][] = [
    ["Orders today", String(data.total_orders_today)],
    ["Revenue today", formatCents(data.revenue_today_cents)],
    ["Active customers today", String(data.active_users)],
    ["Cancelled today", String(data.orders_cancelled_today)],
    ["Failed payments today", String(data.payments_failed_today)],
  ];
  const totals: [string, string][] = [
    ["Confirmed orders", String(data.totals.orders_confirmed)],
    ["Net revenue", formatCents(data.totals.revenue_cents)],
    ["Refunded", formatCents(data.totals.refunded_cents)],
    ["Items sold", String(data.totals.items_sold)],
  ];

  return (
    <div className="space-y-6">
      <div className="flex justify-between text-xs text-[#77736D]">
        <span>Computed by Spark from the Kafka streams (gold zone). Days are in UTC.</span>
        <button onClick={reload} className="underline">
          Refresh
        </button>
      </div>
      <div className="grid grid-cols-2 gap-px bg-black/10 md:grid-cols-5">
        {tiles.map(([label, value]) => (
          <div key={label} className="bg-[#FFFEFB] p-5">
            <p className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">{label}</p>
            <p className="mt-3 font-serif text-3xl tabular-nums">{value}</p>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-px bg-black/10 md:grid-cols-4">
        {totals.map(([label, value]) => (
          <div key={label} className="bg-[#FFFEFB] p-5">
            <p className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">All time · {label}</p>
            <p className="mt-3 font-serif text-2xl tabular-nums">{value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Net revenue by day">
          {days.length ? (
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Day</th>
                    <th className="w-1/2">Net revenue</th>
                    <th className="num">Confirmed</th>
                    <th className="num">Cancelled</th>
                    <th className="num">Items</th>
                  </tr>
                </thead>
                <tbody>
                  {days.map((day) => (
                    <tr key={day.day}>
                      <td className="whitespace-nowrap">{day.day}</td>
                      <td>
                        <div className="flex items-center gap-3" title={`${day.day}: ${formatCents(day.revenue_cents)}`}>
                          <span
                            className="block h-2.5 rounded-r-[4px] bg-[#8c6d4f]"
                            style={{ width: `${Math.max(2, ((day.revenue_cents ?? 0) / maxRevenue) * 100)}%` }}
                          />
                          <span className="whitespace-nowrap text-xs tabular-nums">{formatCents(day.revenue_cents)}</span>
                        </div>
                      </td>
                      <td className="num">{day.orders_confirmed ?? 0}</td>
                      <td className="num">{day.orders_cancelled ?? 0}</td>
                      <td className="num">{day.items_sold ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-[#77736D]">No orders recorded yet.</p>
          )}
        </Panel>

        <Panel title="Trending products">
          {topProducts.length ? (
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th className="w-2/5">Score</th>
                    <th className="num">Views</th>
                    <th className="num">Added</th>
                    <th className="num">Removed</th>
                  </tr>
                </thead>
                <tbody>
                  {topProducts.map((product) => (
                    <tr key={product.product_id}>
                      <td>{nameOf(product.product_id)}</td>
                      <td>
                        <div className="flex items-center gap-3" title={`Score ${product.score ?? 0} = views + 3 × added to bag`}>
                          <span
                            className="block h-2.5 rounded-r-[4px] bg-[#8c6d4f]"
                            style={{ width: `${Math.max(2, ((product.score ?? 0) / maxScore) * 100)}%` }}
                          />
                          <span className="text-xs tabular-nums">{product.score ?? 0}</span>
                        </div>
                      </td>
                      <td className="num">{product.views ?? 0}</td>
                      <td className="num">{product.add_to_cart ?? 0}</td>
                      <td className="num">{product.remove_from_cart ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-[#77736D]">Score = views + 3 × added to bag.</p>
            </div>
          ) : (
            <p className="text-sm text-[#77736D]">No browsing activity recorded yet.</p>
          )}
        </Panel>
      </div>

      <Panel title="Stock alerts">
        <StockAlerts alerts={data.alerts} nameOf={nameOf} productIds={products.map((product) => product.id)} />
      </Panel>
    </div>
  );
}

/* ─────────────────────────── Produits (catalogue) ─────────────────────────── */

type RawProduct = {
  id_produit: number;
  nom: string;
  slug: string;
  description: string | null;
  categorie: string;
  marque: string;
  prix_centimes: number;
  devise: string;
  statut: string;
  attributs: Record<string, string>;
  images: { url: string; texte_alternatif: string; ordre: number }[];
  variantes: { sku: string; taille: string; couleur: string; code_couleur: string }[];
};

const SIZES = ["XS", "S", "M", "L", "XL"];
const PHOTO_URLS = Object.values(photos);

type Draft = {
  id: number;
  name: string;
  slug: string;
  description: string;
  category: string;
  price: string;
  material: string;
  badge: string;
  images: string[];
  colors: { name: string; code: string }[];
  sizes: string[];
  initialStock: string;
};

const slugify = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

function toDraft(product: RawProduct): Draft {
  const colors: Draft["colors"] = [];
  for (const variant of product.variantes) {
    if (!colors.some((color) => color.name === variant.couleur)) colors.push({ name: variant.couleur, code: variant.code_couleur });
  }
  return {
    id: product.id_produit,
    name: product.nom,
    slug: product.slug,
    description: product.description ?? "",
    category: product.categorie,
    price: (product.prix_centimes / 100).toFixed(2),
    material: product.attributs?.matiere ?? "",
    badge: product.attributs?.badge ?? "",
    images: [...product.images].sort((a, b) => a.ordre - b.ordre).map((image) => image.url),
    colors,
    sizes: SIZES.filter((size) => product.variantes.some((variant) => variant.taille === size)),
    initialStock: "",
  };
}

function emptyDraft(nextId: number): Draft {
  return {
    id: nextId,
    name: "",
    slug: "",
    description: "",
    category: "",
    price: "",
    material: "",
    badge: "",
    images: [],
    colors: [{ name: "", code: "#c9b196" }],
    sizes: [...SIZES],
    initialStock: "25",
  };
}

/** Construit le document attendu par catalog-service ; les SKU existants sont conservés. */
function toRequest(draft: Draft, existing?: RawProduct) {
  const attributes: Record<string, string> = { ...(existing?.attributs ?? {}) };
  delete attributes.matiere;
  delete attributes.badge;
  if (draft.material.trim()) attributes.matiere = draft.material.trim();
  if (draft.badge.trim()) attributes.badge = draft.badge.trim().toUpperCase();
  const variants = draft.colors.flatMap((color) =>
    draft.sizes.map((size) => {
      const kept = existing?.variantes.find((variant) => variant.couleur === color.name.trim() && variant.taille === size);
      const code = slugify(color.name).replace(/-/g, "").slice(0, 3).toUpperCase() || "COL";
      return {
        sku: kept?.sku ?? `VST-${String(draft.id).padStart(3, "0")}-${code}-${size}`,
        taille: size,
        couleur: color.name.trim(),
        code_couleur: color.code,
      };
    }),
  );
  return {
    id_produit: draft.id,
    nom: draft.name.trim(),
    slug: draft.slug.trim(),
    description: draft.description.trim(),
    categorie: draft.category.trim(),
    marque: existing?.marque ?? "VESTIA",
    prix_centimes: Math.round(Number(draft.price.replace(",", ".")) * 100),
    devise: existing?.devise ?? "EUR",
    statut: "actif",
    attributs: attributes,
    images: draft.images.map((url, index) => ({
      url,
      texte_alternatif: index === 0 ? draft.name.trim() : `${draft.name.trim()} — view ${index + 1}`,
      ordre: index,
    })),
    variantes: variants,
  };
}

function ProductsAdmin({ notify, onCatalogChanged }: { notify: (message: string) => void; onCatalogChanged: () => void }) {
  const { hasRole } = useSession();
  const { data, error, loading, reload } = useResource<RawProduct[]>("/api/v1/products");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [editing, setEditing] = useState<RawProduct | undefined>();
  const products = data ?? [];

  const refresh = async () => {
    await reload();
    onCatalogChanged();
  };

  const deactivate = async (product: RawProduct) => {
    if (!window.confirm(`Remove “${product.nom}” from the shop? It will no longer be visible to customers.`)) return;
    try {
      await api(`/api/v1/products/${product.id_produit}`, { method: "DELETE" });
      notify(`${product.nom} removed from the shop`);
      await refresh();
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : "The product could not be removed.");
    }
  };

  if (draft) {
    return (
      <ProductForm
        draft={draft}
        existing={editing}
        categories={[...new Set(products.map((product) => product.categorie))].sort()}
        canSetStock={hasRole("ADMIN", "LOGISTICS")}
        onCancel={() => setDraft(null)}
        onSaved={async (name) => {
          setDraft(null);
          notify(`${name} saved`);
          await refresh();
        }}
      />
    );
  }

  return (
    <Panel
      title={`${products.length} active products`}
      action={
        <button
          onClick={() => {
            setEditing(undefined);
            setDraft(emptyDraft(Math.max(0, ...products.map((product) => product.id_produit)) + 1));
          }}
          className="btn bg-[#171717] text-white"
        >
          <Icon name="plus" size={15} /> New product
        </button>
      }
    >
      {!data ? (
        <State loading={loading} error={error} retry={reload} />
      ) : (
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Category</th>
                <th>Colors</th>
                <th>Sizes</th>
                <th className="num">Price</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {products.map((product) => {
                const draftView = toDraft(product);
                return (
                  <tr key={product.id_produit}>
                    <td>
                      <div className="flex items-center gap-3">
                        {draftView.images[0] && <img src={draftView.images[0]} alt="" className="h-14 w-11 object-cover" />}
                        <div>
                          <p>{product.nom}</p>
                          <p className="text-xs text-[#77736D]">
                            #{product.id_produit} · {product.slug}
                            {draftView.badge && ` · ${draftView.badge}`}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td>{product.categorie}</td>
                    <td>
                      <div className="flex gap-1.5">
                        {draftView.colors.map((color) => (
                          <i key={color.name} title={color.name} className="h-3.5 w-3.5 rounded-full border border-black/10" style={{ background: color.code }} />
                        ))}
                      </div>
                    </td>
                    <td className="text-xs">{draftView.sizes.join(" ")}</td>
                    <td className="num">{formatCents(product.prix_centimes, product.devise)}</td>
                    <td className="whitespace-nowrap text-right">
                      <button
                        onClick={() => {
                          setEditing(product);
                          setDraft(toDraft(product));
                        }}
                        className="mr-4 text-[10px] tracking-wider underline uppercase"
                      >
                        Edit
                      </button>
                      <button onClick={() => deactivate(product)} className="text-[10px] tracking-wider text-[#8a352d] underline uppercase">
                        Remove
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function ProductForm({
  draft: initial,
  existing,
  categories,
  canSetStock,
  onCancel,
  onSaved,
}: {
  draft: Draft;
  existing?: RawProduct;
  categories: string[];
  canSetStock: boolean;
  onCancel: () => void;
  onSaved: (name: string) => void;
}) {
  const [draft, setDraft] = useState<Draft>(initial);
  const [slugTouched, setSlugTouched] = useState(!!existing);
  const [customImage, setCustomImage] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((current) => ({ ...current, [key]: value }));

  const validate = () => {
    if (!draft.name.trim()) return "The product name is required.";
    if (!draft.category.trim()) return "The category is required.";
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(draft.slug)) return "The slug must contain lowercase letters, digits and dashes.";
    const price = Number(draft.price.replace(",", "."));
    if (!Number.isFinite(price) || price < 0) return "Enter a valid price.";
    if (!draft.images.length) return "Choose at least one photo.";
    if (!draft.colors.length || draft.colors.some((color) => !color.name.trim())) return "Every color needs a name.";
    if (new Set(draft.colors.map((color) => color.name.trim().toLowerCase())).size !== draft.colors.length) return "Two colors have the same name.";
    if (!draft.sizes.length) return "Choose at least one size.";
    if (!existing && canSetStock && !/^\d+$/.test(draft.initialStock)) return "Enter the initial stock quantity.";
    return "";
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const problem = validate();
    setError(problem);
    if (problem) return;
    setPending(true);
    try {
      const body = toRequest(draft, existing);
      if (existing) await api(`/api/v1/products/${draft.id}`, { method: "PUT", body });
      else await api("/api/v1/products", { method: "POST", body });
      if (!existing && canSetStock) {
        // Un nouveau produit n'a pas encore de ligne de stock : on la crée dans le premier entrepôt
        const warehouses = await api<{ id: number }[]>("/api/v1/inventory/warehouses");
        if (warehouses.length) {
          await api(`/api/v1/inventory/products/${draft.id}`, {
            method: "PUT",
            body: { warehouseId: warehouses[0].id, quantity: Number(draft.initialStock) },
          });
        }
      }
      onSaved(draft.name.trim());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The product could not be saved.");
    } finally {
      setPending(false);
    }
  };

  const toggleImage = (url: string) =>
    set("images", draft.images.includes(url) ? draft.images.filter((image) => image !== url) : [...draft.images, url]);

  return (
    <form onSubmit={save} className="grid gap-6 lg:grid-cols-[1.2fr_.8fr]">
      <Panel title={existing ? `Edit #${draft.id}` : `New product #${draft.id}`}>
        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label="Name">
              <input
                className="input"
                value={draft.name}
                onChange={(event) => {
                  const name = event.target.value;
                  setDraft((current) => ({ ...current, name, slug: slugTouched ? current.slug : slugify(name) }));
                }}
              />
            </Field>
          </div>
          <Field label="Slug" hint="used in the URL">
            <input
              className="input"
              value={draft.slug}
              onChange={(event) => {
                setSlugTouched(true);
                set("slug", event.target.value);
              }}
            />
          </Field>
          <Field label="Category" hint="choose or type a new one">
            <input
              className="input"
              list="vestia-categories"
              value={draft.category}
              onChange={(event) => set("category", event.target.value)}
            />
            <datalist id="vestia-categories">
              {categories.map((category) => (
                <option key={category} value={category} />
              ))}
            </datalist>
          </Field>
          <Field label="Price (EUR)">
            <input className="input" inputMode="decimal" value={draft.price} onChange={(event) => set("price", event.target.value)} />
          </Field>
          <Field label="Badge" hint="optional, e.g. NEW">
            <input className="input" value={draft.badge} onChange={(event) => set("badge", event.target.value)} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Materials">
              <input className="input" value={draft.material} onChange={(event) => set("material", event.target.value)} />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Description">
              <textarea className="input min-h-28" value={draft.description} onChange={(event) => set("description", event.target.value)} />
            </Field>
          </div>
          {!existing && canSetStock && (
            <Field label="Initial stock" hint="main warehouse">
              <input className="input" inputMode="numeric" value={draft.initialStock} onChange={(event) => set("initialStock", event.target.value)} />
            </Field>
          )}
        </div>

        <div className="mt-8">
          <p className="text-[10px] tracking-[.14em] uppercase">Colors</p>
          <div className="mt-3 space-y-2">
            {draft.colors.map((color, index) => (
              <div key={index} className="flex items-center gap-3">
                <input
                  type="color"
                  value={color.code}
                  aria-label="Color code"
                  onChange={(event) =>
                    set("colors", draft.colors.map((item, i) => (i === index ? { ...item, code: event.target.value } : item)))
                  }
                  className="h-10 w-12 cursor-pointer border border-[#d9d5cf] bg-transparent"
                />
                <input
                  className="input"
                  placeholder="Color name, e.g. Champagne"
                  value={color.name}
                  onChange={(event) =>
                    set("colors", draft.colors.map((item, i) => (i === index ? { ...item, name: event.target.value } : item)))
                  }
                />
                <button
                  type="button"
                  onClick={() => set("colors", draft.colors.filter((_, i) => i !== index))}
                  disabled={draft.colors.length === 1}
                  aria-label="Remove color"
                  className="disabled:opacity-30"
                >
                  <Icon name="close" size={16} />
                </button>
              </div>
            ))}
          </div>
          <button
            type="button"
            onClick={() => set("colors", [...draft.colors, { name: "", code: "#171717" }])}
            className="mt-3 text-[10px] tracking-wider underline uppercase"
          >
            Add a color
          </button>
        </div>

        <div className="mt-8">
          <p className="text-[10px] tracking-[.14em] uppercase">Sizes</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {SIZES.map((size) => (
              <button
                type="button"
                key={size}
                aria-pressed={draft.sizes.includes(size)}
                onClick={() =>
                  set("sizes", draft.sizes.includes(size) ? draft.sizes.filter((item) => item !== size) : SIZES.filter((item) => item === size || draft.sizes.includes(item)))
                }
                className={`w-14 border py-2.5 text-xs ${draft.sizes.includes(size) ? "border-[#171717] bg-[#171717] text-white" : "border-[#D9D5CF]"}`}
              >
                {size}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-[#77736D]">
            {draft.colors.length * draft.sizes.length} variants (one SKU per color and size).
          </p>
        </div>
      </Panel>

      <div className="space-y-6">
        <Panel title="Photos">
          <p className="mb-3 text-xs text-[#77736D]">
            Click to add in display order (first = main photo). Photos live in the <code>produits-photos</code> folder.
          </p>
          <div className="grid grid-cols-4 gap-2">
            {[...new Set([...PHOTO_URLS, ...draft.images])].map((url) => {
              const position = draft.images.indexOf(url);
              return (
                <button
                  type="button"
                  key={url}
                  onClick={() => toggleImage(url)}
                  aria-pressed={position >= 0}
                  className={`relative aspect-[3/4] overflow-hidden border-2 ${position >= 0 ? "border-[#171717]" : "border-transparent"}`}
                >
                  <img src={url} alt="" className="h-full w-full object-cover" />
                  {position >= 0 && (
                    <span className="absolute left-1 top-1 flex h-5 w-5 items-center justify-center rounded-full bg-[#171717] text-[10px] text-white">
                      {position + 1}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
          <div className="mt-4 flex gap-2">
            <input
              className="input"
              placeholder="/produits-photos/my-photo.jpg"
              value={customImage}
              onChange={(event) => setCustomImage(event.target.value)}
            />
            <button
              type="button"
              onClick={() => {
                const url = customImage.trim();
                if (url && !draft.images.includes(url)) set("images", [...draft.images, url]);
                setCustomImage("");
              }}
              className="btn border border-[#cfc9c0]"
            >
              Add
            </button>
          </div>
        </Panel>
        <ErrorBox message={error} />
        <div className="flex gap-3">
          <button type="submit" disabled={pending} className="btn flex-1 bg-[#171717] text-white disabled:opacity-50">
            {pending ? "Saving…" : existing ? "Save changes" : "Create product"}
          </button>
          <button type="button" onClick={onCancel} className="btn border border-[#cfc9c0]">
            Cancel
          </button>
        </div>
      </div>
    </form>
  );
}

/* ─────────────────────────── Stock ─────────────────────────── */

type StockRow = { productId: number; warehouseId: number; quantity: number };
type Warehouse = { id: number; name: string; capacityUnits: number };

function StockAdmin({
  products,
  notify,
  onCatalogChanged,
}: {
  products: Product[];
  notify: (message: string) => void;
  onCatalogChanged: () => void;
}) {
  const stock = useResource<StockRow[]>("/api/v1/inventory/products");
  const warehouses = useResource<Warehouse[]>("/api/v1/inventory/warehouses");
  const [edits, setEdits] = useState<Record<number, { quantity: string; warehouseId: number }>>({});
  const [savingId, setSavingId] = useState<number | null>(null);
  const [newWarehouse, setNewWarehouse] = useState({ name: "", capacity: "" });
  const [warehouseError, setWarehouseError] = useState("");

  const rows = useMemo(() => {
    const byProduct = new Map((stock.data ?? []).map((row) => [row.productId, row]));
    const ids = [...new Set([...products.map((product) => product.id), ...byProduct.keys()])].sort((a, b) => a - b);
    return ids.map((id) => ({
      id,
      product: products.find((product) => product.id === id),
      row: byProduct.get(id),
    }));
  }, [products, stock.data]);

  useEffect(() => setEdits({}), [stock.data]);

  const firstWarehouse = warehouses.data?.[0]?.id;

  const save = async (productId: number) => {
    const edit = edits[productId];
    if (!edit || !/^\d+$/.test(edit.quantity)) return notify("Enter a whole quantity (0 or more).");
    setSavingId(productId);
    try {
      await api(`/api/v1/inventory/products/${productId}`, {
        method: "PUT",
        body: { warehouseId: edit.warehouseId, quantity: Number(edit.quantity) },
      });
      notify("Stock updated");
      await stock.reload();
      onCatalogChanged();
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : "The stock could not be updated.");
    } finally {
      setSavingId(null);
    }
  };

  const createWarehouse = async (event: FormEvent) => {
    event.preventDefault();
    setWarehouseError("");
    if (!newWarehouse.name.trim() || !/^\d+$/.test(newWarehouse.capacity)) {
      return setWarehouseError("Enter a name and a capacity.");
    }
    try {
      await api("/api/v1/inventory/warehouses", {
        method: "POST",
        body: { name: newWarehouse.name.trim(), capacityUnits: Number(newWarehouse.capacity) },
      });
      setNewWarehouse({ name: "", capacity: "" });
      notify("Warehouse created");
      await warehouses.reload();
    } catch (caught) {
      setWarehouseError(caught instanceof ApiError ? caught.message : "The warehouse could not be created.");
    }
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[1.5fr_.5fr]">
      <Panel title="Stock by product">
        {!stock.data || !warehouses.data ? (
          <State
            loading={stock.loading || warehouses.loading}
            error={stock.error || warehouses.error}
            retry={() => {
              void stock.reload();
              void warehouses.reload();
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Warehouse</th>
                  <th className="num">In stock</th>
                  <th>New quantity</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map(({ id, product, row }) => {
                  const edit = edits[id] ?? { quantity: row ? String(row.quantity) : "", warehouseId: row?.warehouseId ?? firstWarehouse ?? 1 };
                  const changed = edits[id] !== undefined;
                  const low = row !== undefined && row.quantity <= 5;
                  return (
                    <tr key={id}>
                      <td>
                        <p>{product?.name ?? `Product #${id}`}</p>
                        <p className="text-xs text-[#77736D]">#{id}{!product && " · not in the catalog"}</p>
                      </td>
                      <td>
                        <select
                          className="input py-2"
                          value={edit.warehouseId}
                          onChange={(event) => setEdits((current) => ({ ...current, [id]: { ...edit, warehouseId: Number(event.target.value) } }))}
                        >
                          {(warehouses.data ?? []).map((warehouse) => (
                            <option key={warehouse.id} value={warehouse.id}>
                              {warehouse.name}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="num">
                        {row ? (
                          <span className={low ? "text-[#8a352d]" : ""}>
                            {row.quantity}
                            {low && " · low"}
                          </span>
                        ) : (
                          <span className="text-[#77736D]">none</span>
                        )}
                      </td>
                      <td>
                        <input
                          className="input w-24 py-2"
                          inputMode="numeric"
                          aria-label={`New quantity for ${product?.name ?? id}`}
                          value={edit.quantity}
                          onChange={(event) => setEdits((current) => ({ ...current, [id]: { ...edit, quantity: event.target.value } }))}
                        />
                      </td>
                      <td className="text-right">
                        <button
                          onClick={() => save(id)}
                          disabled={!changed || savingId === id}
                          className="text-[10px] tracking-wider underline uppercase disabled:no-underline disabled:opacity-30"
                        >
                          {savingId === id ? "Saving…" : "Save"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <Panel title="Warehouses">
        <ul className="divide-y divide-[#EAE7E2] text-sm">
          {(warehouses.data ?? []).map((warehouse) => {
            const units = (stock.data ?? []).filter((row) => row.warehouseId === warehouse.id).reduce((sum, row) => sum + row.quantity, 0);
            return (
              <li key={warehouse.id} className="py-3">
                <p>{warehouse.name}</p>
                <p className="text-xs text-[#77736D] tabular-nums">
                  {units} / {warehouse.capacityUnits} units
                </p>
              </li>
            );
          })}
        </ul>
        <form onSubmit={createWarehouse} className="mt-6 space-y-3 border-t border-[#EAE7E2] pt-5">
          <p className="text-[10px] tracking-[.14em] uppercase">New warehouse</p>
          <input className="input" placeholder="Name" value={newWarehouse.name} onChange={(event) => setNewWarehouse((current) => ({ ...current, name: event.target.value }))} />
          <input className="input" placeholder="Capacity (units)" inputMode="numeric" value={newWarehouse.capacity} onChange={(event) => setNewWarehouse((current) => ({ ...current, capacity: event.target.value }))} />
          <ErrorBox message={warehouseError} />
          <button type="submit" className="btn w-full border border-[#cfc9c0]">
            Create warehouse
          </button>
        </form>
      </Panel>
    </div>
  );
}

/* ─────────────────────────── Paiements ─────────────────────────── */

function PaymentsAdmin() {
  const { data, error, loading, reload } = useResource<Payment[]>("/api/v1/payments");
  const payments = [...(data ?? [])].sort((a, b) => b.id - a.id);
  const total = (status: string) => payments.filter((payment) => payment.status === status).reduce((sum, payment) => sum + payment.amount_cents, 0);
  return (
    <Panel title="All payments" action={<button onClick={reload} className="text-xs underline">Refresh</button>}>
      {!data || !payments.length ? (
        <State loading={loading} error={error} retry={reload} empty="No payments yet." />
      ) : (
        <>
          <div className="mb-6 flex flex-wrap gap-8 text-sm">
            <p>
              <span className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">Collected</span>
              <br />
              <span className="font-serif text-2xl">{formatCents(total("SUCCEEDED"))}</span>
            </p>
            <p>
              <span className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">Refunded</span>
              <br />
              <span className="font-serif text-2xl">{formatCents(total("REFUNDED"))}</span>
            </p>
          </div>
          <PaymentsTable payments={payments} showCustomer />
        </>
      )}
    </Panel>
  );
}

/* ─────────────────────────── Comptes ─────────────────────────── */

function UsersAdmin({ notify }: { notify: (message: string) => void }) {
  const roles = useResource<string[]>("/api/v1/roles");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [created, setCreated] = useState<{ id: number; email: string; roles: string[] }[]>([]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (password.length < 12) return setError("The password must contain at least 12 characters.");
    if (!selected.length) return setError("Choose at least one role.");
    setPending(true);
    try {
      const user = await api<{ id: number; email: string; roles: string[] }>("/api/v1/users", {
        method: "POST",
        body: { email: email.trim(), password, roles: selected },
      });
      setCreated((current) => [user, ...current]);
      setEmail("");
      setPassword("");
      setSelected([]);
      notify(`Account ${user.email} created`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The account could not be created.");
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Panel title="Create a staff account">
        <form onSubmit={submit} className="space-y-5">
          <Field label="Email address">
            <input type="email" className="input" autoComplete="off" value={email} onChange={(event) => setEmail(event.target.value)} />
          </Field>
          <Field label="Temporary password" hint="12 characters minimum">
            <input type="password" className="input" autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </Field>
          <fieldset>
            <legend className="text-[10px] tracking-[.14em] uppercase">Roles</legend>
            {!roles.data ? (
              <State loading={roles.loading} error={roles.error} retry={roles.reload} />
            ) : (
              <div className="mt-3 flex flex-wrap gap-2">
                {roles.data.map((role) => (
                  <label
                    key={role}
                    className={`cursor-pointer border px-3 py-2 text-xs ${selected.includes(role) ? "border-[#171717] bg-[#171717] text-white" : "border-[#D9D5CF]"}`}
                  >
                    <input
                      type="checkbox"
                      className="sr-only"
                      checked={selected.includes(role)}
                      onChange={() => setSelected((current) => (current.includes(role) ? current.filter((item) => item !== role) : [...current, role]))}
                    />
                    {role}
                  </label>
                ))}
              </div>
            )}
          </fieldset>
          <ErrorBox message={error} />
          <button type="submit" disabled={pending || !email || !password} className="btn bg-[#171717] text-white disabled:opacity-50">
            {pending ? "Creating…" : "Create account"}
          </button>
        </form>
      </Panel>
      <Panel title="Role guide">
        <dl className="space-y-4 text-sm">
          {[
            ["ADMIN", "Full access to the back office."],
            ["CATALOG_MANAGER", "Creates, edits and removes products."],
            ["LOGISTICS", "Manages stock and warehouses, reads the dashboard."],
            ["ANALYST", "Reserved for analytics tools."],
            ["CUSTOMER", "Shop account (created by registration)."],
          ].map(([role, text]) => (
            <div key={role}>
              <dt className="text-[10px] tracking-[.14em] uppercase">{role}</dt>
              <dd className="mt-1 text-[#5e5953]">{text}</dd>
            </div>
          ))}
        </dl>
        {created.length > 0 && (
          <div className="mt-8 border-t border-[#EAE7E2] pt-5">
            <p className="text-[10px] tracking-[.14em] uppercase">Created in this session</p>
            <ul className="mt-3 space-y-2 text-sm">
              {created.map((user) => (
                <li key={user.id}>
                  {user.email} <span className="text-xs text-[#77736D]">· {user.roles.join(", ")}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Panel>
    </div>
  );
}
