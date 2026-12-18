import { FormEvent, useCallback, useEffect, useState } from "react";
import type { Page } from "../App";
import { api } from "../api";
import { useSession } from "../session";
import { formatCents, formatDate } from "../shared";
import { Field } from "./AuthPage";
import { brandLabel } from "./CardForm";
import { canCancel, Order, OrderLines, OrderSummary, Payment, StatusPill } from "./orderUi";

type Notification = {
  id: number;
  type: string;
  subject: string;
  body: string;
  order_id: number | null;
  is_read: boolean;
  created_at: string;
};

type Tab = "orders" | "payments" | "notifications" | "security";

/* Espace client : commandes (orders), paiements (payment), notifications et mot de passe (auth). */
export default function Account({
  go,
  notify,
  onOrdersChanged,
  onNotificationsChanged,
}: {
  go: (page: Page) => void;
  notify: (message: string) => void;
  onOrdersChanged: () => void;
  onNotificationsChanged: () => void;
}) {
  const { session, logout } = useSession();
  const [tab, setTab] = useState<Tab>("orders");
  const tabs: [Tab, string][] = [
    ["orders", "Orders"],
    ["payments", "Payments"],
    ["notifications", "Notifications"],
    ["security", "Security"],
  ];

  return (
    <div className="mx-auto max-w-[1280px] px-5 py-12 lg:px-10 lg:py-20">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="eyebrow">My account</p>
          <h1 className="mt-3 font-serif text-5xl md:text-6xl">Hello.</h1>
          <p className="mt-3 text-sm text-[#77736D]">{session?.email}</p>
        </div>
        <button
          onClick={() => {
            logout();
            notify("You have been signed out");
            go("home");
          }}
          className="text-[10px] tracking-wider underline uppercase"
        >
          Sign out
        </button>
      </div>
      <div className="mt-10 flex gap-7 overflow-x-auto border-b border-[#EAE7E2]" role="tablist">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`shrink-0 pb-3 text-[10px] tracking-[.14em] uppercase ${tab === id ? "border-b-2 border-[#171717]" : "text-[#77736D]"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="mt-10">
        {tab === "orders" && <Orders go={go} notify={notify} onOrdersChanged={onOrdersChanged} />}
        {tab === "payments" && <Payments />}
        {tab === "notifications" && <Notifications onChanged={onNotificationsChanged} />}
        {tab === "security" && <Security notify={notify} />}
      </div>
    </div>
  );
}

/** Chargement d'une ressource avec état d'erreur et rechargement. */
export function useResource<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api<T>(path));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load the data.");
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    void load();
  }, [load]);
  return { data, error, loading, reload: load };
}

export function State({ loading, error, empty, retry }: { loading: boolean; error: string; empty?: string; retry?: () => void }) {
  if (loading) return <p role="status" className="py-10 text-sm text-[#77736D]">Loading…</p>;
  if (error)
    return (
      <p role="alert" className="flex flex-wrap items-center gap-3 bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
        {error}
        {retry && (
          <button onClick={retry} className="underline">
            Retry
          </button>
        )}
      </p>
    );
  if (empty) return <p className="py-16 text-center font-serif text-2xl">{empty}</p>;
  return null;
}

function Orders({
  go,
  notify,
  onOrdersChanged,
}: {
  go: (page: Page) => void;
  notify: (message: string) => void;
  onOrdersChanged: () => void;
}) {
  const { data, error, loading, reload } = useResource<OrderSummary[]>("/api/v1/orders");
  const [openId, setOpenId] = useState<number | null>(null);
  const orders = [...(data ?? [])].sort((a, b) => b.id - a.id);

  if (loading || error || !orders.length) {
    return (
      <>
        <State loading={loading} error={error} retry={reload} empty={!orders.length ? "You have no orders yet." : undefined} />
        {!loading && !error && !orders.length && (
          <div className="text-center">
            <button onClick={() => go("catalog")} className="btn mt-2 bg-[#171717] text-white">
              Explore collection
            </button>
          </div>
        )}
      </>
    );
  }

  return (
    <div className="border-t border-[#EAE7E2]">
      {orders.map((order) => (
        <div key={order.id} className="border-b border-[#EAE7E2]">
          <button
            onClick={() => setOpenId(openId === order.id ? null : order.id)}
            aria-expanded={openId === order.id}
            className="grid w-full grid-cols-2 items-center gap-3 py-5 text-left text-sm md:grid-cols-[1fr_1.2fr_1fr_1fr_auto]"
          >
            <span className="font-serif text-xl">Order #{order.id}</span>
            <span className="text-xs text-[#77736D]">{formatDate(order.created_at)}</span>
            <span>
              <StatusPill status={order.status} />
            </span>
            <span className="tabular-nums">{formatCents(order.total_cents, order.currency ?? "EUR")}</span>
            <span className="text-[10px] tracking-wider uppercase">{openId === order.id ? "Close" : "Details"}</span>
          </button>
          {openId === order.id && (
            <OrderDetail
              id={order.id}
              notify={notify}
              onChanged={() => {
                void reload();
                onOrdersChanged();
              }}
            />
          )}
        </div>
      ))}
    </div>
  );
}

function OrderDetail({ id, notify, onChanged }: { id: number; notify: (message: string) => void; onChanged: () => void }) {
  const { data: order, error, loading, reload } = useResource<Order>(`/api/v1/orders/${id}`);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState("");

  const cancel = async () => {
    if (!order) return;
    const refund = order.status === "CONFIRMED" ? " The payment will be refunded." : "";
    if (!window.confirm(`Cancel order #${order.id}?${refund}`)) return;
    setCancelling(true);
    setCancelError("");
    try {
      await api(`/api/v1/orders/${order.id}/cancel`, { method: "POST" });
      notify(`Order #${order.id} cancelled`);
      await reload();
      onChanged();
    } catch (caught) {
      setCancelError(caught instanceof Error ? caught.message : "The order could not be cancelled.");
    } finally {
      setCancelling(false);
    }
  };

  if (!order) return <div className="pb-6"><State loading={loading} error={error} retry={reload} /></div>;
  return (
    <div className="grid gap-8 pb-8 lg:grid-cols-[1.4fr_.6fr]">
      <OrderLines order={order} />
      <div>
        {canCancel(order.status) ? (
          <>
            <button
              onClick={cancel}
              disabled={cancelling}
              className="btn w-full border border-[#8a352d] text-[#8a352d] disabled:opacity-50"
            >
              {cancelling ? "Cancelling…" : "Cancel this order"}
            </button>
            <p className="mt-3 text-xs leading-5 text-[#77736D]">
              Cancelling a paid order refunds the full amount and returns the pieces to stock.
            </p>
          </>
        ) : order.status === "SHIPPED" ? (
          <div className="text-sm leading-6">
            <p className="font-serif text-xl">On its way</p>
            {order.shipped_at && <p className="mt-2 text-[#5e5953]">Shipped on {formatDate(order.shipped_at)}</p>}
            {order.tracking_number && (
              <p className="text-[#5e5953]">
                Tracking number: <span className="font-medium tabular-nums">{order.tracking_number}</span>
              </p>
            )}
            <p className="mt-3 text-xs text-[#77736D]">A shipped order can no longer be cancelled.</p>
          </div>
        ) : (
          <p className="text-xs leading-5 text-[#77736D]">This order can no longer be cancelled.</p>
        )}
        {cancelError && (
          <p role="alert" className="mt-4 bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
            {cancelError}
          </p>
        )}
      </div>
    </div>
  );
}

function Payments() {
  const { data, error, loading, reload } = useResource<Payment[]>("/api/v1/payments");
  const payments = [...(data ?? [])].sort((a, b) => b.id - a.id);
  if (loading || error || !payments.length) {
    return <State loading={loading} error={error} retry={reload} empty="No payments yet." />;
  }
  return <PaymentsTable payments={payments} />;
}

export function PaymentsTable({ payments, showCustomer = false }: { payments: Payment[]; showCustomer?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            <th>Payment</th>
            <th>Order</th>
            {showCustomer && <th>Customer</th>}
            <th>Date</th>
            <th>Status</th>
            <th>Card</th>
            <th>Reference</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {payments.map((payment) => (
            <tr key={payment.id}>
              <td>#{payment.id}</td>
              <td>#{payment.order_id}</td>
              {showCustomer && <td>#{payment.customer_id}</td>}
              <td className="text-[#77736D]">{formatDate(payment.created_at)}</td>
              <td>
                <StatusPill status={payment.status} />
                {payment.failure_reason && <p className="mt-1 text-xs text-[#8a352d]">{payment.failure_reason}</p>}
              </td>
              <td className="whitespace-nowrap">
                {payment.card_last4 ? `${brandLabel(payment.card_brand)} •••• ${payment.card_last4}` : "—"}
              </td>
              <td className="font-mono text-[11px] text-[#77736D]">{payment.provider_ref ?? "—"}</td>
              <td className="num">{formatCents(payment.amount_cents, payment.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Notifications({ onChanged }: { onChanged: () => void }) {
  const { data, error, loading, reload } = useResource<Notification[]>("/api/v1/notifications");
  const [marking, setMarking] = useState(false);
  const notifications = [...(data ?? [])].sort((a, b) => b.id - a.id);
  const unread = notifications.filter((notification) => !notification.is_read);

  const markRead = async (ids: number[]) => {
    if (!ids.length) return;
    setMarking(true);
    try {
      await api("/api/v1/notifications/read", { method: "PATCH", body: { notification_ids: ids } });
      await reload();
      onChanged();
    } finally {
      setMarking(false);
    }
  };

  if (loading || error || !notifications.length) {
    return <State loading={loading} error={error} retry={reload} empty="No notifications yet." />;
  }
  return (
    <div>
      <div className="mb-5 flex items-center justify-between text-xs text-[#77736D]">
        <span>{unread.length} unread</span>
        <button
          onClick={() => markRead(unread.map((notification) => notification.id))}
          disabled={marking || !unread.length}
          className="underline disabled:opacity-40"
        >
          Mark all as read
        </button>
      </div>
      <ul className="border-t border-[#EAE7E2]">
        {notifications.map((notification) => (
          <li key={notification.id} className="flex gap-4 border-b border-[#EAE7E2] py-5">
            <i
              className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${notification.is_read ? "bg-transparent" : "bg-[#8a352d]"}`}
              aria-label={notification.is_read ? undefined : "Unread"}
            />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap justify-between gap-2">
                <p className={`text-sm ${notification.is_read ? "" : "font-medium"}`}>{notification.subject}</p>
                <span className="text-xs text-[#77736D]">{formatDate(notification.created_at)}</span>
              </div>
              <p className="mt-1 text-sm leading-6 text-[#5e5953]">{notification.body}</p>
              {!notification.is_read && (
                <button
                  onClick={() => markRead([notification.id])}
                  disabled={marking}
                  className="mt-2 text-[10px] tracking-wider underline uppercase"
                >
                  Mark as read
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Security({ notify }: { notify: (message: string) => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (next.length < 12) return setError("Your new password must contain at least 12 characters.");
    if (next !== confirm) return setError("The two new passwords do not match.");
    setPending(true);
    try {
      await api("/api/v1/auth/change-password", {
        method: "POST",
        body: { currentPassword: current, newPassword: next },
      });
      setCurrent("");
      setNext("");
      setConfirm("");
      notify("Your password has been changed");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The password could not be changed.");
    } finally {
      setPending(false);
    }
  };

  return (
    <form onSubmit={submit} className="max-w-md space-y-5">
      <h2 className="font-serif text-3xl">Change password</h2>
      <Field label="Current password">
        <input type="password" className="input" autoComplete="current-password" value={current} onChange={(event) => setCurrent(event.target.value)} />
      </Field>
      <Field label="New password" hint="12 characters minimum">
        <input type="password" className="input" autoComplete="new-password" value={next} onChange={(event) => setNext(event.target.value)} />
      </Field>
      <Field label="Confirm new password">
        <input type="password" className="input" autoComplete="new-password" value={confirm} onChange={(event) => setConfirm(event.target.value)} />
      </Field>
      {error && (
        <p role="alert" className="bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
          {error}
        </p>
      )}
      <button type="submit" disabled={pending || !current || !next} className="btn bg-[#171717] text-white disabled:opacity-50">
        {pending ? "Saving…" : "Update password"}
      </button>
    </form>
  );
}
