import { ReactNode } from "react";

/* Éléments partagés par toutes les pages : modèle produit, formatage, icônes, suivi des clics. */

export type Product = {
  id: number;
  name: string;
  description: string;
  category: string;
  price: number;
  color: string;
  colors: string[];
  colorOptions: { name: string; code: string }[];
  /** Variantes du catalogue : une par couleur × taille, identifiée par son SKU */
  variants: { sku: string; size: string; color: string; code: string }[];
  sizes: string[];
  image: string;
  image2: string;
  /** Toutes les photos du produit, dans l'ordre d'affichage (catalogue) */
  images: string[];
  badge?: string;
  material?: string;
  /** Quantité disponible (stock-service) ; undefined si inconnue */
  stock?: number;
};

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function toProduct(value: unknown): Product {
  if (
    !isRecord(value) ||
    !Number.isInteger(value.id_produit) ||
    typeof value.nom !== "string" ||
    typeof value.description !== "string" ||
    typeof value.categorie !== "string" ||
    typeof value.prix_centimes !== "number"
  ) {
    throw new Error("The catalog API returned an invalid product.");
  }

  const images = Array.isArray(value.images)
    ? value.images.filter(
        (image): image is Record<string, unknown> =>
          isRecord(image) && typeof image.url === "string",
      )
    : [];
  const variants = Array.isArray(value.variantes)
    ? value.variantes.filter(
        (variant): variant is Record<string, unknown> =>
          isRecord(variant) && typeof variant.couleur === "string",
      )
    : [];
  const orderedImages = images.sort(
    (first, second) =>
      Number(first.ordre ?? 0) - Number(second.ordre ?? 0),
  );
  const parsedVariants = variants.map((variant) => ({
    sku: typeof variant.sku === "string" ? variant.sku : "",
    size: typeof variant.taille === "string" ? variant.taille : "",
    color: variant.couleur as string,
    code: typeof variant.code_couleur === "string" ? variant.code_couleur : "#c9b196",
  }));
  // Une pastille par couleur (les variantes répètent la couleur pour chaque taille)
  const colorOptions = parsedVariants
    .filter((variant, index) => parsedVariants.findIndex((v) => v.color === variant.color) === index)
    .map((variant) => ({ name: variant.color, code: variant.code }));
  const sizeOrder = ["XXS", "XS", "S", "M", "L", "XL", "XXL"];
  const sizes = [...new Set(parsedVariants.map((variant) => variant.size).filter(Boolean))].sort(
    (first, second) => sizeOrder.indexOf(first) - sizeOrder.indexOf(second),
  );
  const firstImage = typeof orderedImages[0]?.url === "string" ? orderedImages[0].url : photos.beige;
  const secondImage =
    typeof orderedImages[1]?.url === "string" ? orderedImages[1].url : firstImage;
  const attributes = isRecord(value.attributs) ? value.attributs : {};

  return {
    id: value.id_produit as number,
    name: value.nom,
    description: value.description,
    category: value.categorie,
    price: value.prix_centimes / 100,
    color: colorOptions[0]?.name ?? "",
    colors: colorOptions.map((option) => option.code),
    colorOptions,
    variants: parsedVariants.filter((variant) => variant.sku),
    sizes: sizes.length ? sizes : ["XS", "S", "M", "L", "XL"],
    image: firstImage,
    image2: secondImage,
    images: orderedImages.length ? orderedImages.map((image) => image.url as string) : [firstImage],
    badge: typeof attributes.badge === "string" ? attributes.badge : undefined,
    material: typeof attributes.matiere === "string" ? attributes.matiere : undefined,
  };
}

export const LOW_STOCK = 5;

/** Envoie un événement de navigation à Kafka (via dashboard-api). Ne bloque jamais l'interface. */
export function trackClick(eventType: "PAGE_VIEW" | "SEARCH_QUERY", data: { productId?: number; page?: string; query?: string }) {
  fetch("/api/v1/events/clicks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      event_type: eventType,
      product_id: data.productId !== undefined ? String(data.productId) : null,
      page: data.page ?? null,
      query: data.query ?? null,
    }),
    keepalive: true,
  }).catch(() => undefined);
}

export async function fetchStock(): Promise<Map<number, number>> {
  const response = await fetch("/api/v1/inventory/products");
  if (!response.ok) throw new Error(`Stock request failed (${response.status}).`);
  const data: unknown = await response.json();
  const stock = new Map<number, number>();
  if (Array.isArray(data)) {
    for (const row of data) {
      if (isRecord(row) && typeof row.productId === "number" && typeof row.quantity === "number") {
        stock.set(row.productId, row.quantity);
      }
    }
  }
  return stock;
}

export function StockNote({ product }: { product: Product }) {
  if (product.stock === undefined) return null;
  if (product.stock <= 0) return <span className="text-[#8a352d]">Sold out</span>;
  if (product.stock <= LOW_STOCK) return <span className="text-[#8a352d]">Only {product.stock} left</span>;
  return null;
}

export function formatPrice(price: number) {
  return new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: "EUR",
  }).format(price);
}

// Photos servies par la gateway depuis le dossier produits-photos/ du projet
export const photo = (name: string) => `/produits-photos/${name}.jpg`;
export const photos = {
  hero: photo("hero"),
  ivory: photo("ivory"),
  beige: photo("beige"),
  chair: photo("chair"),
  chair2: photo("chair2"),
  coat: photo("coat"),
  drape: photo("drape"),
  stool: photo("stool"),
  studio: photo("studio"),
  duo: photo("duo"),
  seated: photo("seated"),
};

export const Icon = ({ name, size = 20 }: { name: string; size?: number }) => {
  const paths: Record<string, ReactNode> = {
    search: (
      <>
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-4-4" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21c.6-4.4 3.3-7 8-7s7.4 2.6 8 7" />
      </>
    ),
    bag: (
      <>
        <path d="M5 8h14l1 13H4L5 8Z" />
        <path d="M9 9V6a3 3 0 0 1 6 0v3" />
      </>
    ),
    heart: (
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21l7.8-7.5 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z" />
    ),
    arrow: (
      <>
        <path d="M5 12h14" />
        <path d="m14 7 5 5-5 5" />
      </>
    ),
    close: (
      <>
        <path d="m6 6 12 12" />
        <path d="m18 6-12 12" />
      </>
    ),
    plus: (
      <>
        <path d="M12 5v14" />
        <path d="M5 12h14" />
      </>
    ),
    minus: <path d="M5 12h14" />,
    upload: (
      <>
        <path d="M12 16V4" />
        <path d="m7 9 5-5 5 5" />
        <path d="M5 14v6h14v-6" />
      </>
    ),
    check: <path d="m5 12 4 4L19 6" />,
    download: (
      <>
        <path d="M12 4v12" />
        <path d="m7 11 5 5 5-5" />
        <path d="M5 20h14" />
      </>
    ),
    share: (
      <>
        <circle cx="18" cy="5" r="2" />
        <circle cx="6" cy="12" r="2" />
        <circle cx="18" cy="19" r="2" />
        <path d="m8 11 8-5M8 13l8 5" />
      </>
    ),
    menu: (
      <>
        <path d="M4 7h16M4 12h16M4 17h16" />
      </>
    ),
    chevron: <path d="m8 10 4 4 4-4" />,
    sparkle: (
      <>
        <path d="m12 2 1.4 5.6L19 9l-5.6 1.4L12 16l-1.4-5.6L5 9l5.6-1.4L12 2Z" />
        <path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7L19 15Z" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
};


/** SKU de la variante correspondant à la taille et à la couleur choisies, s'il existe. */
export function skuFor(product: Product, size: string, color: string): string | undefined {
  return product.variants.find((variant) => variant.size === size && variant.color === color)?.sku;
}

export function formatCents(cents: number | null | undefined, currency = "EUR") {
  return new Intl.NumberFormat("fr-FR", { style: "currency", currency: currency || "EUR" }).format(
    (cents ?? 0) / 100,
  );
}

export function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}
