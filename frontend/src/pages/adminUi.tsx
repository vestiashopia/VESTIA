import type { ReactNode } from "react";

/* Briques communes aux écrans du back-office. */

export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="bg-[#FFFEFB] p-6 md:p-8">
      <div className="mb-5 flex items-center justify-between gap-3">
        <h2 className="font-serif text-2xl">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function ErrorBox({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
      {message}
    </p>
  );
}

/** Rangée de chiffres clés : [libellé, valeur]. */
export function Tiles({ items, prefix = "" }: { items: [string, string][]; prefix?: string }) {
  return (
    <div className={`grid grid-cols-2 gap-px bg-black/10 ${items.length >= 5 ? "md:grid-cols-5" : "md:grid-cols-4"}`}>
      {items.map(([label, value]) => (
        <div key={label} className="bg-[#FFFEFB] p-5">
          <p className="text-[9px] tracking-[.14em] text-[#77736D] uppercase">
            {prefix}
            {label}
          </p>
          <p className="mt-3 font-serif text-3xl tabular-nums">{value}</p>
        </div>
      ))}
    </div>
  );
}

/** Barre horizontale proportionnelle, avec sa valeur en texte. */
export function Bar({ value, max, label, title }: { value: number; max: number; label: string; title?: string }) {
  return (
    <div className="flex items-center gap-3" title={title ?? label}>
      <span
        className="block h-2.5 rounded-r-[4px] bg-[#8c6d4f]"
        style={{ width: `${Math.max(2, (value / Math.max(1, max)) * 100)}%` }}
      />
      <span className="whitespace-nowrap text-xs tabular-nums">{label}</span>
    </div>
  );
}

export type StockAlert = { type: string; product_id: number | string; remaining: number; threshold: number; since: string };

/** Alertes Spark des seuls produits encore au catalogue (un produit retiré garde son historique Kafka). */
export function StockAlerts({
  alerts: all,
  nameOf,
  productIds,
}: {
  alerts: StockAlert[];
  nameOf: (id: number | string) => string;
  productIds: (number | string)[];
}) {
  const known = new Set(productIds.map(String));
  const alerts = all.filter((alert) => known.has(String(alert.product_id)));
  if (!alerts.length) return <p className="text-sm text-[#77736D]">No stock alerts.</p>;
  return (
    <ul className="divide-y divide-[#EAE7E2]">
      {alerts.map((alert) => (
        <li key={`${alert.product_id}-${alert.since}`} className="flex flex-wrap items-center gap-4 py-3 text-sm">
          <span className="status-pill" style={{ color: "#8a6a2d" }}>
            <span aria-hidden="true">!</span> Low stock
          </span>
          <span className="flex-1">{nameOf(alert.product_id)}</span>
          <span className="tabular-nums">
            {alert.remaining} left (threshold {alert.threshold})
          </span>
        </li>
      ))}
    </ul>
  );
}
