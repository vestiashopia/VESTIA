import { Field } from "./AuthPage";

/*
 * Formulaire de carte de démonstration. Le numéro complet et le cryptogramme restent dans le
 * navigateur : seuls la marque et les 4 derniers chiffres sont envoyés au backend.
 */

export type CardState = { name: string; number: string; expiry: string; cvc: string };
export type CardBrand = "visa" | "mastercard" | "amex" | "card";

export const emptyCard: CardState = { name: "", number: "", expiry: "", cvc: "" };

/** Cartes de test reconnues par le payment-service de démonstration */
export const TEST_CARDS: [string, string][] = [
  ["4242 4242 4242 4242", "Accepted"],
  ["4000 0000 0000 0002", "Declined"],
  ["4000 0000 0000 9995", "Insufficient funds"],
  ["4000 0000 0000 0069", "Expired card"],
];

const digits = (value: string) => value.replace(/\D/g, "");

export function cardBrand(number: string): CardBrand {
  const n = digits(number);
  if (/^4/.test(n)) return "visa";
  if (/^(5[1-5]|2(2[2-9][1-9]|2[3-9]\d|[3-6]\d\d|7[01]\d|720))/.test(n)) return "mastercard";
  if (/^3[47]/.test(n)) return "amex";
  return "card";
}

const BRAND_LABEL: Record<CardBrand, string> = { visa: "Visa", mastercard: "Mastercard", amex: "American Express", card: "Card" };
export const brandLabel = (brand: string | null | undefined) =>
  BRAND_LABEL[(brand ?? "card") as CardBrand] ?? brand ?? "Card";

function luhn(number: string) {
  let sum = 0;
  let double = false;
  for (let i = number.length - 1; i >= 0; i--) {
    let d = Number(number[i]);
    if (double) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    sum += d;
    double = !double;
  }
  return sum % 10 === 0;
}

/** Renvoie un message d'erreur, ou "" si la carte est valide. */
export function validateCard(card: CardState): string {
  const number = digits(card.number);
  const brand = cardBrand(number);
  if (!card.name.trim()) return "Enter the name on the card.";
  const expectedLength = brand === "amex" ? 15 : 16;
  if (number.length !== expectedLength || !luhn(number)) return "Enter a valid card number.";
  const match = /^(\d{2})\s*\/\s*(\d{2})$/.exec(card.expiry);
  if (!match || Number(match[1]) < 1 || Number(match[1]) > 12) return "Enter the expiry date as MM / YY.";
  const expiry = new Date(2000 + Number(match[2]), Number(match[1])); // 1er jour du mois suivant
  if (expiry <= new Date()) return "This card has expired.";
  if (!new RegExp(`^\\d{${brand === "amex" ? 4 : 3}}$`).test(card.cvc)) {
    return `Enter the ${brand === "amex" ? "4" : "3"}-digit security code.`;
  }
  return "";
}

/** Ce qui est envoyé au backend : jamais le numéro complet ni le cryptogramme. */
export function paymentMethod(card: CardState) {
  const number = digits(card.number);
  return { brand: cardBrand(number), last4: number.slice(-4) };
}

function formatNumber(value: string) {
  const number = digits(value);
  if (cardBrand(number) === "amex") {
    return number.slice(0, 15).replace(/^(\d{1,4})(\d{1,6})?(\d{1,5})?$/, (_, a, b, c) => [a, b, c].filter(Boolean).join(" "));
  }
  return number.slice(0, 16).replace(/(\d{4})(?=\d)/g, "$1 ");
}

function formatExpiry(value: string, previous: string) {
  const d = digits(value).slice(0, 4);
  if (value.length < previous.length) return value; // effacement : on ne reformate pas
  if (d.length === 1 && Number(d) > 1) return `0${d} / `;
  if (d.length >= 2) return `${d.slice(0, 2)} / ${d.slice(2)}`;
  return d;
}

export default function CardForm({ card, onChange }: { card: CardState; onChange: (card: CardState) => void }) {
  const brand = cardBrand(card.number);
  const set = (field: keyof CardState, value: string) => onChange({ ...card, [field]: value });
  return (
    <div className="mt-6 space-y-5">
      <div className="bg-[#FFFEFB] p-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label="Name on card">
              <input className="input" autoComplete="cc-name" value={card.name} onChange={(event) => set("name", event.target.value)} />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Card number" hint={card.number ? brandLabel(brand) : undefined}>
              <input
                className="input font-mono tracking-wider"
                inputMode="numeric"
                autoComplete="cc-number"
                placeholder="1234 1234 1234 1234"
                value={card.number}
                onChange={(event) => set("number", formatNumber(event.target.value))}
              />
            </Field>
          </div>
          <Field label="Expiry date">
            <input
              className="input font-mono"
              inputMode="numeric"
              autoComplete="cc-exp"
              placeholder="MM / YY"
              value={card.expiry}
              onChange={(event) => set("expiry", formatExpiry(event.target.value, card.expiry))}
            />
          </Field>
          <Field label="Security code">
            <input
              className="input font-mono"
              inputMode="numeric"
              autoComplete="cc-csc"
              placeholder={brand === "amex" ? "4 digits" : "3 digits"}
              value={card.cvc}
              onChange={(event) => set("cvc", digits(event.target.value).slice(0, brand === "amex" ? 4 : 3))}
            />
          </Field>
        </div>
      </div>
      <div className="border border-dashed border-[#c9c3ba] bg-[#f5f1eb] p-5 text-xs leading-5 text-[#5e5953]">
        <p className="text-[9px] tracking-[.14em] text-[#171717] uppercase">Demo payment · test cards</p>
        <p className="mt-2">
          No real amount is charged. Your card number stays in your browser: only the card brand and its last
          four digits are sent. Use any future expiry date and any security code.
        </p>
        <ul className="mt-3 grid gap-1 sm:grid-cols-2">
          {TEST_CARDS.map(([number, outcome]) => (
            <li key={number}>
              <button
                type="button"
                onClick={() => onChange({ ...card, number, expiry: card.expiry || "12 / 30", cvc: card.cvc || "123" })}
                className="font-mono underline-offset-2 hover:underline"
                title="Use this test card"
              >
                {number}
              </button>{" "}
              <span className="text-[#77736D]">· {outcome}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
