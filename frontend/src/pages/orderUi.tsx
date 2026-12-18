import { formatCents, formatDate } from "../shared";

/* Types et composants communs aux commandes (orders-service) et paiements (payment-service). */

export type OrderItem = {
  id: number;
  product_id: number;
  quantity: number;
  unit_price_cents: number;
  sku: string | null;
  product_name_snapshot: string | null;
  size_snapshot: string | null;
  color_snapshot: string | null;
  line_total_cents: number | null;
};

export type ShippingAddress = { street: string; city: string; zip_code: string; country: string };

export type Order = {
  id: number;
  customer_id: number;
  status: string;
  subtotal_cents: number | null;
  shipping_cents: number | null;
  total_cents: number;
  currency: string | null;
  shipping_address: ShippingAddress | null;
  items: OrderItem[];
  created_at: string;
  updated_at: string | null;
  shipped_at?: string | null;
  tracking_number?: string | null;
};

export type OrderSummary = Pick<Order, "id" | "customer_id" | "status" | "total_cents" | "currency" | "created_at">;

export type Payment = {
  id: number;
  order_id: number;
  customer_id: number;
  amount_cents: number;
  currency: string;
  status: string;
  provider: string;
  provider_ref: string | null;
  failure_reason: string | null;
  card_brand?: string | null;
  card_last4?: string | null;
  created_at: string;
};

const STATUS: Record<string, { label: string; color: string }> = {
  CONFIRMED: { label: "Confirmed", color: "#3d6b4a" },
  SHIPPED: { label: "Shipped", color: "#4b5d7a" },
  PENDING_PAYMENT: { label: "Awaiting payment", color: "#8a6a2d" },
  PAYMENT_FAILED: { label: "Payment failed", color: "#8a352d" },
  CANCELLED: { label: "Cancelled", color: "#77736d" },
  SUCCEEDED: { label: "Paid", color: "#3d6b4a" },
  PENDING: { label: "Pending", color: "#8a6a2d" },
  FAILED: { label: "Failed", color: "#8a352d" },
  REFUNDED: { label: "Refunded", color: "#4b5d7a" },
};

export function StatusPill({ status }: { status: string }) {
  const known = STATUS[status] ?? { label: status, color: "#77736d" };
  return (
    <span className="status-pill" style={{ color: known.color }}>
      <i className="h-1.5 w-1.5 rounded-full" style={{ background: known.color }} aria-hidden="true" />
      {known.label}
    </span>
  );
}

export const canCancel = (status: string) => status === "CONFIRMED" || status === "PENDING_PAYMENT";

export function OrderLines({ order, imageFor }: { order: Order; imageFor?: (productId: number) => string | undefined }) {
  const currency = order.currency ?? "EUR";
  return (
    <div>
      <div className="border-t border-[#EAE7E2]">
        {order.items.map((item) => {
          const image = imageFor?.(item.product_id);
          return (
            <div key={item.id} className="flex items-center gap-4 border-b border-[#EAE7E2] py-4">
              {image && <img src={image} alt="" className="h-20 w-16 object-cover" />}
              <div className="min-w-0 flex-1">
                <p className="font-serif text-lg">{item.product_name_snapshot ?? `Product #${item.product_id}`}</p>
                <p className="mt-1 text-xs text-[#77736D]">
                  {[item.color_snapshot && `Color: ${item.color_snapshot}`, item.size_snapshot && `Size: ${item.size_snapshot}`, `Qty: ${item.quantity}`]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <p className="text-sm tabular-nums">
                {formatCents(item.line_total_cents ?? item.unit_price_cents * item.quantity, currency)}
              </p>
            </div>
          );
        })}
      </div>
      <dl className="mt-5 space-y-2 text-sm">
        <div className="flex justify-between">
          <dt>Subtotal</dt>
          <dd className="tabular-nums">{formatCents(order.subtotal_cents, currency)}</dd>
        </div>
        <div className="flex justify-between">
          <dt>Delivery</dt>
          <dd className="tabular-nums">
            {order.shipping_cents ? formatCents(order.shipping_cents, currency) : "Complimentary"}
          </dd>
        </div>
        <div className="flex justify-between border-t border-black/10 pt-3 font-medium">
          <dt>Total</dt>
          <dd className="font-serif text-xl tabular-nums">{formatCents(order.total_cents, currency)}</dd>
        </div>
      </dl>
      {order.shipping_address && (
        <div className="mt-6 text-xs leading-5 text-[#77736D]">
          <p className="text-[9px] tracking-[.14em] text-[#171717] uppercase">Delivery address</p>
          <p className="mt-2">
            {order.shipping_address.street}
            <br />
            {order.shipping_address.zip_code} {order.shipping_address.city}, {order.shipping_address.country}
          </p>
        </div>
      )}
      <p className="mt-4 text-xs text-[#77736D]">Placed on {formatDate(order.created_at)}</p>
    </div>
  );
}
