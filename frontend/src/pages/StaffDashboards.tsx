import { FormEvent, useMemo, useState } from "react";
import { api } from "../api";
import { formatCents, formatDate, Product } from "../shared";
import { State, useResource } from "./Account";
import { Bar, ErrorBox, Panel, StockAlert, StockAlerts, Tiles } from "./adminUi";
import { Order, StatusPill } from "./orderUi";

/*
 * Tableaux de bord par métier :
 *   LogisticsDashboard  ADMIN, LOGISTICS        volumes vendus / expédiés, stock, alertes (aucun montant)
 *   Fulfillment         ADMIN, LOGISTICS        commandes payées à préparer, passage en « expédiée »
 *   CatalogInsights     ADMIN, CATALOG_MANAGER  consultation, conversion et santé du catalogue
 */

const nameFrom = (products: Product[]) => (id: number | string) =>
  products.find((product) => String(product.id) === String(id))?.name ?? `Product #${id}`;

const percent = (rate: number | null | undefined) =>
  rate === null || rate === undefined ? "—" : `${(rate * 100).toFixed(rate > 0 && rate < 0.1 ? 1 : 0)} %`;

function Refresh({ note, reload }: { note: string; reload: () => void }) {
  return (
    <div className="flex justify-between gap-4 text-xs text-[#77736D]">
      <span>{note}</span>
      <button onClick={reload} className="underline">
        Refresh
      </button>
    </div>
  );
}

/* ─────────────────────────── Logistique ─────────────────────────── */

type LogisticsData = {
  today: { orders_confirmed: number; orders_shipped: number; items_sold: number };
  totals: { orders_confirmed: number; orders_shipped: number; orders_cancelled: number; items_sold: number };
  orders_by_day: { day: string; orders_confirmed: number; orders_shipped: number; orders_cancelled: number; items_sold: number }[];
  products: { product_id: string; units_sold: number; units_shipped: number; units_cancelled: number }[];
  alerts: StockAlert[];
};
type StockRow = { productId: number; warehouseId: number; quantity: number };
type Warehouse = { id: number; name: string; capacityUnits: number };
type StaffOrderPage = { orders: (Order & { customer_email: string | null })[]; counts: Record<string, number> };

const LOW_STOCK = 5;

export function LogisticsDashboard({ products, go }: { products: Product[]; go: () => void }) {
  const kpis = useResource<LogisticsData>("/api/v1/dashboard/logistics");
  const stock = useResource<StockRow[]>("/api/v1/inventory/products");
  const warehouses = useResource<Warehouse[]>("/api/v1/inventory/warehouses");
  const toShip = useResource<StaffOrderPage>("/api/v1/staff/orders?status=CONFIRMED&limit=5");
  const nameOf = nameFrom(products);

  const reload = () => {
    void kpis.reload();
    void stock.reload();
    void warehouses.reload();
    void toShip.reload();
  };

  const stockRows = stock.data ?? [];
  const byProduct = new Map<number, number>();
  stockRows.forEach((row) => byProduct.set(row.productId, (byProduct.get(row.productId) ?? 0) + row.quantity));
  const outOfStock = products.filter((product) => (byProduct.get(product.id) ?? 0) === 0);
  const lowStock = products.filter((product) => {
    const quantity = byProduct.get(product.id) ?? 0;
    return quantity > 0 && quantity <= LOW_STOCK;
  });

  if (!kpis.data) return <State loading={kpis.loading} error={kpis.error} retry={kpis.reload} />;
  const data = kpis.data;
  const counts = toShip.data?.counts ?? {};
  const days = [...data.orders_by_day].sort((a, b) => a.day.localeCompare(b.day)).slice(-14);
  const maxItems = Math.max(1, ...days.map((day) => day.items_sold));
  const sold = data.products.filter((row) => row.units_sold || row.units_cancelled || row.units_shipped);
  const maxSold = Math.max(1, ...sold.map((row) => row.units_sold));

  return (
    <div className="space-y-6">
      <Refresh note="Volumes computed by Spark from the Kafka streams; stock read live from stock-service." reload={reload} />
      <Tiles
        items={[
          ["Orders to ship", String(counts.CONFIRMED ?? 0)],
          ["Shipped today", String(data.today.orders_shipped)],
          ["Pieces sold today", String(data.today.items_sold)],
          ["Out of stock", String(outOfStock.length)],
          [`Low stock (≤ ${LOW_STOCK})`, String(lowStock.length)],
        ]}
      />
      <Tiles
        prefix="All time · "
        items={[
          ["Paid orders", String(data.totals.orders_confirmed)],
          ["Shipped orders", String(data.totals.orders_shipped)],
          ["Cancelled orders", String(data.totals.orders_cancelled)],
          ["Pieces sold", String(data.totals.items_sold)],
        ]}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel
          title="Next orders to ship"
          action={
            <button onClick={go} className="text-[10px] tracking-[.14em] uppercase underline">
              Open the list
            </button>
          }
        >
          {toShip.data ? (
            toShip.data.orders.length ? (
              <ul className="divide-y divide-[#EAE7E2] text-sm">
                {toShip.data.orders.map((order) => (
                  <li key={order.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
                    <span className="font-medium">#{order.id}</span>
                    <span className="flex-1 text-[#5e5953]">
                      {order.items.reduce((sum, item) => sum + item.quantity, 0)} piece(s) · {order.shipping_address?.city ?? "—"}
                    </span>
                    <span className="text-xs text-[#77736D]">paid {formatDate(order.created_at)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-[#77736D]">Nothing to ship: every paid order has left the warehouse.</p>
            )
          ) : (
            <State loading={toShip.loading} error={toShip.error} retry={toShip.reload} />
          )}
        </Panel>

        <Panel title="Stock by warehouse">
          {stock.data && warehouses.data ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Warehouse</th>
                  <th className="w-1/2">Fill rate</th>
                  <th className="num">Units</th>
                </tr>
              </thead>
              <tbody>
                {warehouses.data.map((warehouse) => {
                  const units = stockRows.filter((row) => row.warehouseId === warehouse.id).reduce((sum, row) => sum + row.quantity, 0);
                  return (
                    <tr key={warehouse.id}>
                      <td>{warehouse.name}</td>
                      <td>
                        <Bar
                          value={units}
                          max={warehouse.capacityUnits}
                          label={warehouse.capacityUnits ? percent(units / warehouse.capacityUnits) : "—"}
                          title={`${units} of ${warehouse.capacityUnits} units`}
                        />
                      </td>
                      <td className="num">{units}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <State loading={stock.loading || warehouses.loading} error={stock.error || warehouses.error} retry={reload} />
          )}
        </Panel>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Pieces sold by day">
          {days.length ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Day</th>
                  <th className="w-2/5">Pieces sold</th>
                  <th className="num">Paid</th>
                  <th className="num">Shipped</th>
                  <th className="num">Cancelled</th>
                </tr>
              </thead>
              <tbody>
                {days.map((day) => (
                  <tr key={day.day}>
                    <td className="whitespace-nowrap">{day.day}</td>
                    <td>
                      <Bar value={day.items_sold} max={maxItems} label={String(day.items_sold)} />
                    </td>
                    <td className="num">{day.orders_confirmed}</td>
                    <td className="num">{day.orders_shipped}</td>
                    <td className="num">{day.orders_cancelled}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-sm text-[#77736D]">No orders recorded yet.</p>
          )}
        </Panel>

        <Panel title="Pieces by product">
          {sold.length ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th className="w-2/5">Sold</th>
                  <th className="num">Shipped</th>
                  <th className="num">In stock</th>
                </tr>
              </thead>
              <tbody>
                {sold.map((row) => (
                  <tr key={row.product_id}>
                    <td>{nameOf(row.product_id)}</td>
                    <td>
                      <Bar value={row.units_sold} max={maxSold} label={String(row.units_sold)} />
                    </td>
                    <td className="num">{row.units_shipped}</td>
                    <td className="num">{byProduct.get(Number(row.product_id)) ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-sm text-[#77736D]">No sales recorded per product yet.</p>
          )}
        </Panel>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Stock alerts (Spark)">
          <StockAlerts alerts={data.alerts} nameOf={nameOf} productIds={products.map((product) => product.id)} />
        </Panel>
        <Panel title="To restock">
          {outOfStock.length || lowStock.length ? (
            <ul className="divide-y divide-[#EAE7E2] text-sm">
              {[...outOfStock, ...lowStock].map((product) => (
                <li key={product.id} className="flex items-center gap-4 py-3">
                  <span className="flex-1">{product.name}</span>
                  <span className="tabular-nums">
                    {(byProduct.get(product.id) ?? 0) === 0 ? "Out of stock" : `${byProduct.get(product.id)} left`}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[#77736D]">Every product has more than {LOW_STOCK} units.</p>
          )}
        </Panel>
      </div>
    </div>
  );
}

/* ─────────────────────────── Commandes à expédier ─────────────────────────── */

const FILTERS: [string, string][] = [
  ["CONFIRMED", "To ship"],
  ["SHIPPED", "Shipped"],
  ["PENDING_PAYMENT", "Awaiting payment"],
  ["CANCELLED", "Cancelled"],
  ["", "All"],
];

export function Fulfillment({ products, notify }: { products: Product[]; notify: (message: string) => void }) {
  const [status, setStatus] = useState("CONFIRMED");
  const page = useResource<StaffOrderPage>(`/api/v1/staff/orders${status ? `?status=${status}` : ""}`);
  const [open, setOpen] = useState<number | null>(null);
  const imageOf = (id: number) => products.find((product) => product.id === id)?.image;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Order status">
        {FILTERS.map(([value, label]) => {
          const count = value ? page.data?.counts[value] : undefined;
          return (
            <button
              key={label}
              role="tab"
              aria-selected={status === value}
              onClick={() => {
                setStatus(value);
                setOpen(null);
              }}
              className={`border px-4 py-2 text-[10px] tracking-[.14em] uppercase ${status === value ? "border-[#171717] bg-[#171717] text-white" : "border-black/15 bg-[#FFFEFB]"}`}
            >
              {label}
              {count !== undefined && <span className="tabular-nums opacity-70"> · {count}</span>}
            </button>
          );
        })}
        <button onClick={page.reload} className="ml-auto text-xs text-[#77736D] underline">
          Refresh
        </button>
      </div>

      <Panel title={status === "CONFIRMED" ? "Paid orders, oldest first" : FILTERS.find(([value]) => value === status)?.[1] ?? "Orders"}>
        {!page.data ? (
          <State loading={page.loading} error={page.error} retry={page.reload} />
        ) : !page.data.orders.length ? (
          <p className="text-sm text-[#77736D]">
            {status === "CONFIRMED" ? "Nothing to ship: every paid order has left the warehouse." : "No orders in this status."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Date</th>
                  <th>Customer</th>
                  <th>Ship to</th>
                  <th className="num">Pieces</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {page.data.orders.map((order) => (
                  <OrderRow
                    key={order.id}
                    order={order}
                    open={open === order.id}
                    toggle={() => setOpen(open === order.id ? null : order.id)}
                    imageOf={imageOf}
                    onShipped={() => {
                      notify(`Order #${order.id} marked as shipped`);
                      setOpen(null);
                      void page.reload();
                    }}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

function OrderRow({
  order,
  open,
  toggle,
  imageOf,
  onShipped,
}: {
  order: Order & { customer_email: string | null };
  open: boolean;
  toggle: () => void;
  imageOf: (id: number) => string | undefined;
  onShipped: () => void;
}) {
  const [tracking, setTracking] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const address = order.shipping_address;

  const ship = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/staff/orders/${order.id}/ship`, {
        method: "POST",
        body: { tracking_number: tracking.trim() || null },
      });
      onShipped();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The order could not be updated.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <tr>
        <td className="font-medium">#{order.id}</td>
        <td className="whitespace-nowrap">{formatDate(order.created_at)}</td>
        <td>{order.customer_email ?? `Customer #${order.customer_id}`}</td>
        <td>{address ? `${address.city} (${address.country})` : "—"}</td>
        <td className="num">{order.items.reduce((sum, item) => sum + item.quantity, 0)}</td>
        <td>
          <StatusPill status={order.status} />
        </td>
        <td className="text-right">
          <button onClick={toggle} aria-expanded={open} className="text-xs underline">
            {open ? "Close" : order.status === "CONFIRMED" ? "Prepare" : "Details"}
          </button>
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={7} className="bg-[#f8f6f2]">
            <div className="grid gap-6 p-4 md:grid-cols-[1.3fr_.7fr]">
              <div>
                <p className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">Pick list</p>
                <ul className="mt-3 divide-y divide-[#EAE7E2]">
                  {order.items.map((item) => (
                    <li key={item.id} className="flex items-center gap-4 py-3 text-sm">
                      {imageOf(item.product_id) && <img src={imageOf(item.product_id)} alt="" className="h-14 w-11 object-cover" />}
                      <span className="flex-1">
                        {item.product_name_snapshot ?? `Product #${item.product_id}`}
                        <span className="block text-xs text-[#77736D]">
                          {[item.color_snapshot, item.size_snapshot && `Size ${item.size_snapshot}`, item.sku].filter(Boolean).join(" · ")}
                        </span>
                      </span>
                      <span className="tabular-nums">× {item.quantity}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="text-sm">
                <p className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">Ship to</p>
                {address ? (
                  <p className="mt-3 leading-6">
                    {order.customer_email}
                    <br />
                    {address.street}
                    <br />
                    {address.zip_code} {address.city}
                    <br />
                    {address.country}
                  </p>
                ) : (
                  <p className="mt-3 text-[#77736D]">No address on this order.</p>
                )}
                {order.status === "CONFIRMED" && (
                  <form onSubmit={ship} className="mt-5 space-y-3">
                    <label className="block text-xs">
                      Tracking number (optional)
                      <input
                        className="input mt-2"
                        value={tracking}
                        maxLength={64}
                        onChange={(event) => setTracking(event.target.value)}
                      />
                    </label>
                    <ErrorBox message={error} />
                    <button disabled={busy} className="btn w-full bg-[#171717] text-white disabled:opacity-50">
                      {busy ? "Saving…" : "Mark as shipped"}
                    </button>
                    <p className="text-xs leading-5 text-[#77736D]">
                      The customer is notified and can no longer cancel the order.
                    </p>
                  </form>
                )}
                {order.status === "SHIPPED" && (
                  <p className="mt-5 leading-6 text-[#5e5953]">
                    Shipped {order.shipped_at ? formatDate(order.shipped_at) : ""}
                    {order.tracking_number && (
                      <>
                        <br />
                        Tracking: {order.tracking_number}
                      </>
                    )}
                  </p>
                )}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

/* ─────────────────────────── Catalogue ─────────────────────────── */

type CatalogData = {
  totals: { views: number; add_to_cart: number; orders: number; conversion_rate: number | null };
  products: {
    product_id: string;
    views: number;
    add_to_cart: number;
    orders: number;
    units_sold: number;
    cart_rate: number | null;
    conversion_rate: number | null;
  }[];
  alerts: StockAlert[];
};

export function CatalogInsights({ products }: { products: Product[] }) {
  const insights = useResource<CatalogData>("/api/v1/dashboard/catalog");
  const nameOf = nameFrom(products);

  const health = useMemo(() => {
    const categories = new Map<string, number>();
    products.forEach((product) => categories.set(product.category, (categories.get(product.category) ?? 0) + 1));
    const prices = products.map((product) => product.price);
    return {
      categories: [...categories.entries()].sort((a, b) => b[1] - a[1]),
      issues: products
        .map((product) => ({
          product,
          problems: [
            product.images.length === 0 && "no photo",
            product.images.length === 1 && "only one photo",
            product.variants.length === 0 && "no size or color",
            !product.description?.trim() && "no description",
            product.stock === 0 && "out of stock",
          ].filter(Boolean) as string[],
        }))
        .filter((row) => row.problems.length),
      minPrice: prices.length ? Math.min(...prices) : 0,
      maxPrice: prices.length ? Math.max(...prices) : 0,
      averagePrice: prices.length ? prices.reduce((sum, price) => sum + price, 0) / prices.length : 0,
    };
  }, [products]);

  if (!insights.data) return <State loading={insights.loading} error={insights.error} retry={insights.reload} />;
  const data = insights.data;
  // Les produits du catalogue jamais vus apparaissent aussi, avec zéro vue
  const rows = [
    ...data.products,
    ...products
      .filter((product) => !data.products.some((row) => row.product_id === String(product.id)))
      .map((product) => ({
        product_id: String(product.id),
        views: 0,
        add_to_cart: 0,
        orders: 0,
        units_sold: 0,
        cart_rate: null,
        conversion_rate: null,
      })),
  ].sort((a, b) => b.views - a.views || b.orders - a.orders);
  const maxViews = Math.max(1, ...rows.map((row) => row.views));
  const maxCategory = Math.max(1, ...health.categories.map(([, count]) => count));
  const euros = (value: number) => formatCents(Math.round(value * 100));

  return (
    <div className="space-y-6">
      <Refresh note="Views and sales computed by Spark from the Kafka streams; catalogue read live from catalog-service." reload={insights.reload} />
      <Tiles
        items={[
          ["Products online", String(products.length)],
          ["Product views", String(data.totals.views)],
          ["Added to bag", String(data.totals.add_to_cart)],
          ["Paid orders", String(data.totals.orders)],
          ["Conversion", percent(data.totals.conversion_rate)],
        ]}
      />

      <Panel title="Conversion by product">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th className="w-1/4">Views</th>
                <th className="num">Added to bag</th>
                <th className="num">Orders</th>
                <th className="num">Pieces sold</th>
                <th className="num">Conversion</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.product_id}>
                  <td>{nameOf(row.product_id)}</td>
                  <td>
                    <Bar value={row.views} max={maxViews} label={String(row.views)} />
                  </td>
                  <td className="num">{row.add_to_cart}</td>
                  <td className="num">{row.orders}</td>
                  <td className="num">{row.units_sold}</td>
                  <td className="num font-medium">{percent(row.conversion_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs leading-5 text-[#77736D]">
          Conversion = paid orders (not refunded) ÷ product page views; “—” means the product has not been viewed yet.
          Quick add from a product list adds to the bag without opening the product page, so it is not counted as a view.
        </p>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Catalogue health">
          <dl className="grid grid-cols-3 gap-px bg-black/10 text-sm">
            {[
              ["Lowest price", euros(health.minPrice)],
              ["Average price", euros(health.averagePrice)],
              ["Highest price", euros(health.maxPrice)],
            ].map(([label, value]) => (
              <div key={label} className="bg-[#FFFEFB] p-4">
                <dt className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">{label}</dt>
                <dd className="mt-2 font-serif text-xl tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-6 text-[9px] tracking-[.14em] text-[#77736D] uppercase">To fix</p>
          {health.issues.length ? (
            <ul className="mt-2 divide-y divide-[#EAE7E2] text-sm">
              {health.issues.map(({ product, problems }) => (
                <li key={product.id} className="flex flex-wrap gap-x-4 py-3">
                  <span className="flex-1">{product.name}</span>
                  <span className="text-[#8a6a2d]">{problems.join(", ")}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm text-[#77736D]">Every product has photos, sizes, a description and stock.</p>
          )}
        </Panel>

        <Panel title="Products by category">
          <table className="data-table">
            <thead>
              <tr>
                <th>Category</th>
                <th className="w-1/2">Products</th>
              </tr>
            </thead>
            <tbody>
              {health.categories.map(([category, count]) => (
                <tr key={category}>
                  <td>{category}</td>
                  <td>
                    <Bar value={count} max={maxCategory} label={String(count)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      </div>

      <Panel title="Stock alerts">
        <StockAlerts alerts={data.alerts} nameOf={nameOf} productIds={products.map((product) => product.id)} />
      </Panel>
    </div>
  );
}
