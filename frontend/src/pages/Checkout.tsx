import { FormEvent, useState } from "react";
import type { Page } from "../App";
import { api, ApiError } from "../api";
import { CartApi } from "../cart";
import { useSession } from "../session";
import { formatPrice, Icon } from "../shared";
import { Field } from "./AuthPage";
import CardForm, { CardState, emptyCard, paymentMethod, validateCard } from "./CardForm";
import { Order, OrderLines, StatusPill } from "./orderUi";

const COUNTRIES = [
  ["FR", "France"],
  ["BE", "Belgium"],
  ["CH", "Switzerland"],
  ["LU", "Luxembourg"],
  ["DE", "Germany"],
  ["ES", "Spain"],
  ["IT", "Italy"],
  ["GB", "United Kingdom"],
  ["MA", "Morocco"],
  ["LB", "Lebanon"],
];

/*
 * Paiement : la commande est créée par orders-service, qui orchestre la saga
 * (catalogue → réservation du stock → paiement → confirmation, ou compensation).
 */
export default function Checkout({
  cart,
  go,
  notify,
  onOrderPlaced,
}: {
  cart: CartApi;
  go: (page: Page) => void;
  notify: (message: string) => void;
  onOrderPlaced: () => void;
}) {
  const { session } = useSession();
  const [address, setAddress] = useState({ street: "", city: "", zip_code: "", country: "FR" });
  const [card, setCard] = useState<CardState>(emptyCard);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [order, setOrder] = useState<Order | null>(null);
  /** Photos des pièces commandées (le panier est vidé après la commande) */
  const [images, setImages] = useState<Map<number, string>>(new Map());

  const lines = cart.lines;
  // La livraison et le total sont calculés par orders-service à la création de la commande
  const subtotal = lines.reduce((sum, line) => sum + line.product.price * line.qty, 0);

  const update = (field: keyof typeof address) => (event: { target: { value: string } }) =>
    setAddress((current) => ({ ...current, [field]: event.target.value }));

  const placeOrder = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (!address.street.trim() || !address.city.trim() || !address.zip_code.trim()) {
      setError("Please complete your delivery address.");
      return;
    }
    const cardProblem = validateCard(card);
    if (cardProblem) {
      setError(cardProblem);
      return;
    }
    setPending(true);
    try {
      const placed = await api<Order>("/api/v1/orders", {
        method: "POST",
        body: {
          shipping_address: {
            street: address.street.trim(),
            city: address.city.trim(),
            zip_code: address.zip_code.trim(),
            country: address.country,
          },
          payment_method: paymentMethod(card),
        },
      });
      setImages(new Map(lines.map((line) => [line.product.id, line.product.image])));
      setOrder(placed);
      notify(`Order #${placed.id} confirmed`);
      await cart.reload();
      onOrderPlaced();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        setError("One of your pieces is no longer available in the requested quantity. Please review your bag.");
        onOrderPlaced(); // rafraîchit le stock affiché
      } else if (caught instanceof ApiError && caught.status === 402) {
        // Commande annulée, stock libéré : le panier reste intact pour réessayer avec une autre carte
        setError(`${caught.message} No amount has been charged. Please try another card.`);
        onOrderPlaced();
      } else if (caught instanceof ApiError && caught.status === 503 && /pending/i.test(caught.message)) {
        // Paiement non confirmé : la commande reste en attente avec les pièces réservées
        setError(caught.message);
        await cart.reload();
        onOrderPlaced();
      } else if (caught instanceof ApiError && caught.status === 400) {
        setError(caught.message);
      } else {
        setError(caught instanceof Error ? caught.message : "The order could not be placed.");
      }
    } finally {
      setPending(false);
    }
  };

  if (order) {
    return (
      <div className="mx-auto max-w-3xl px-5 py-16 lg:py-24">
        <div className="text-center">
          <i className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[#171717] text-white">
            <Icon name="check" size={24} />
          </i>
          <p className="eyebrow mt-7">Thank you</p>
          <h1 className="mt-3 font-serif text-5xl">Order #{order.id}</h1>
          <div className="mt-4 flex justify-center">
            <StatusPill status={order.status} />
          </div>
          <p className="mx-auto mt-5 max-w-md text-sm leading-6 text-[#77736D]">
            A confirmation has been sent to {session?.email}. You can follow this order from your account.
          </p>
        </div>
        <div className="mt-12 bg-[#FFFEFB] p-6 md:p-9">
          <OrderLines
            order={order}
            imageFor={(id) => images.get(id)}
          />
        </div>
        <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
          <button onClick={() => go("account")} className="btn bg-[#171717] text-white">
            View my orders
          </button>
          <button onClick={() => go("catalog")} className="btn border border-[#cfc9c0]">
            Continue shopping
          </button>
        </div>
      </div>
    );
  }

  if (!lines.length) {
    return (
      <div className="px-5 py-28 text-center">
        <p className="font-serif text-3xl">Your bag is empty.</p>
        <button onClick={() => go("catalog")} className="btn mt-7 bg-[#171717] text-white">
          Explore collection
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1280px] px-5 py-12 lg:px-10 lg:py-20">
      <button onClick={() => go("cart")} className="text-[10px] tracking-wider uppercase">
        ← Back to bag
      </button>
      <h1 className="mt-6 font-serif text-5xl md:text-6xl">Checkout</h1>
      <form onSubmit={placeOrder} className="mt-12 grid gap-12 lg:grid-cols-[1.3fr_.9fr] lg:gap-20">
        <div className="space-y-12">
          <section>
            <p className="eyebrow">01 · Contact</p>
            <p className="mt-4 text-sm">{session?.email}</p>
          </section>
          <section>
            <p className="eyebrow">02 · Delivery address</p>
            <div className="mt-6 grid gap-5 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Field label="Street address">
                  <input className="input" required autoComplete="street-address" value={address.street} onChange={update("street")} />
                </Field>
              </div>
              <Field label="Postal code">
                <input className="input" required autoComplete="postal-code" value={address.zip_code} onChange={update("zip_code")} />
              </Field>
              <Field label="City">
                <input className="input" required autoComplete="address-level2" value={address.city} onChange={update("city")} />
              </Field>
              <div className="sm:col-span-2">
                <Field label="Country">
                  <select className="input" value={address.country} onChange={update("country")}>
                    {COUNTRIES.map(([code, name]) => (
                      <option key={code} value={code}>
                        {name}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
            </div>
          </section>
          <section>
            <p className="eyebrow">03 · Payment</p>
            <CardForm card={card} onChange={setCard} />
          </section>
        </div>

        <aside className="h-fit bg-[#eee8e0] p-7 md:p-9">
          <h2 className="font-serif text-3xl">Your order</h2>
          <div className="mt-6 space-y-4 border-b border-black/10 pb-6">
            {lines.map((line) => (
              <div key={line.key} className="flex gap-4">
                <img src={line.product.image} alt="" className="h-20 w-16 object-cover" />
                <div className="min-w-0 flex-1 text-sm">
                  <p>{line.product.name}</p>
                  <p className="mt-1 text-xs text-[#77736D]">
                    {line.color || "—"} · {line.size || "—"} · Qty {line.qty}
                  </p>
                </div>
                <p className="text-sm tabular-nums">{formatPrice(line.product.price * line.qty)}</p>
              </div>
            ))}
          </div>
          <div className="space-y-3 border-b border-black/10 py-5 text-sm">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>{formatPrice(subtotal)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery</span>
              <span className="text-[#77736D]">Added when the order is placed</span>
            </div>
          </div>
          <p className="py-5 text-xs leading-5 text-[#77736D]">
            The final total, including delivery, is calculated by VESTIA when you place the order and
            shown on your confirmation.
          </p>
          {error && (
            <p role="alert" className="mb-4 bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
              {error}
            </p>
          )}
          <button type="submit" disabled={pending || cart.busy} className="btn w-full bg-[#171717] text-white disabled:opacity-50">
            {pending ? "Placing your order…" : "Place order"}
          </button>
        </aside>
      </form>
    </div>
  );
}
