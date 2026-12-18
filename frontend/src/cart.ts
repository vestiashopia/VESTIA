import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { Product, skuFor } from "./shared";

/*
 * Panier : en local (localStorage) tant que le client n'est pas connecté,
 * puis dans orders-service (/api/v1/cart) une fois connecté. À la connexion,
 * le panier local est versé dans le panier du serveur.
 */

export type CartLine = {
  key: string;
  /** Identifiant de la ligne dans orders-service (client connecté) */
  serverId?: number;
  product: Product;
  size: string;
  color: string;
  qty: number;
};

type GuestLine = { productId: number; size: string; color: string; qty: number };
type ServerCart = { items: { id: number; product_id: number; sku: string | null; quantity: number }[] };

const GUEST_KEY = "vestia.cart";

function readGuest(): GuestLine[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(GUEST_KEY) ?? "[]");
    return Array.isArray(data) ? (data as GuestLine[]) : [];
  } catch {
    return [];
  }
}

function writeGuest(lines: CartLine[]) {
  localStorage.setItem(
    GUEST_KEY,
    JSON.stringify(
      lines.map((line) => ({ productId: line.product.id, size: line.size, color: line.color, qty: line.qty })),
    ),
  );
}

const lineKey = (productId: number, size: string, color: string) => `${productId}-${size}-${color}`;

function message(error: unknown) {
  if (error instanceof ApiError && error.status === 409) return "Not enough stock for this piece.";
  return error instanceof Error ? error.message : "Something went wrong.";
}

export function useCart(products: Product[], token: string | null, notify: (message: string) => void) {
  const [lines, setLines] = useState<CartLine[]>([]);
  const [busy, setBusy] = useState(false);
  const productsRef = useRef(products);
  productsRef.current = products;
  const mergedFor = useRef<string | null>(null);

  const loadServer = useCallback(async () => {
    const cart = await api<ServerCart>("/api/v1/cart");
    const next: CartLine[] = [];
    for (const item of cart.items) {
      const product = productsRef.current.find((candidate) => candidate.id === item.product_id);
      if (!product) continue; // produit retiré du catalogue
      const variant = product.variants.find((candidate) => candidate.sku === item.sku);
      next.push({
        key: `server-${item.id}`,
        serverId: item.id,
        product,
        size: variant?.size ?? "",
        color: variant?.color ?? product.color,
        qty: item.quantity,
      });
    }
    setLines(next);
  }, []);

  useEffect(() => {
    if (!products.length) return;
    if (!token) {
      mergedFor.current = null;
      const restored: CartLine[] = [];
      for (const guest of readGuest()) {
        const product = products.find((candidate) => candidate.id === guest.productId);
        if (product && guest.qty > 0) {
          restored.push({ key: lineKey(product.id, guest.size, guest.color), product, ...guest });
        }
      }
      setLines(restored);
      return;
    }
    if (mergedFor.current === token) {
      // Rafraîchissement du catalogue (stock) : on rattache les lignes aux nouveaux produits
      setLines((current) =>
        current.map((line) => ({
          ...line,
          product: products.find((candidate) => candidate.id === line.product.id) ?? line.product,
        })),
      );
      return;
    }
    mergedFor.current = token;
    const guest = readGuest();
    localStorage.removeItem(GUEST_KEY);
    void (async () => {
      setBusy(true);
      try {
        for (const line of guest) {
          const product = products.find((candidate) => candidate.id === line.productId);
          if (!product) continue;
          try {
            await api("/api/v1/cart/items", {
              method: "POST",
              body: { product_id: product.id, sku: skuFor(product, line.size, line.color) ?? null, quantity: line.qty },
            });
          } catch (error) {
            notify(`${product.name}: ${message(error)}`);
          }
        }
        await loadServer();
      } catch (error) {
        notify(message(error));
      } finally {
        setBusy(false);
      }
    })();
  }, [token, products, loadServer, notify]);

  const quantityOf = (productId: number, except?: CartLine) =>
    lines
      .filter((line) => line.product.id === productId && line !== except)
      .reduce((sum, line) => sum + line.qty, 0);

  const add = async (product: Product, size: string, color: string, qty = 1) => {
    if (product.stock !== undefined && quantityOf(product.id) + qty > product.stock) {
      notify(product.stock <= 0 ? `${product.name} is sold out` : `Only ${product.stock} available`);
      return false;
    }
    if (token) {
      setBusy(true);
      try {
        await api("/api/v1/cart/items", {
          method: "POST",
          body: { product_id: product.id, sku: skuFor(product, size, color) ?? null, quantity: qty },
        });
        await loadServer();
      } catch (error) {
        notify(message(error));
        return false;
      } finally {
        setBusy(false);
      }
    } else {
      const key = lineKey(product.id, size, color);
      const found = lines.find((line) => line.key === key);
      const next = found
        ? lines.map((line) => (line === found ? { ...line, qty: line.qty + qty } : line))
        : [...lines, { key, product, size, color, qty }];
      setLines(next);
      writeGuest(next);
    }
    notify("Added to your bag");
    return true;
  };

  const setQty = async (line: CartLine, qty: number) => {
    if (qty < 1) return;
    if (line.product.stock !== undefined && quantityOf(line.product.id, line) + qty > line.product.stock) {
      notify(`Only ${line.product.stock} available`);
      return;
    }
    if (token && line.serverId !== undefined) {
      setBusy(true);
      try {
        await api(`/api/v1/cart/items/${line.serverId}`, { method: "PATCH", body: { quantity: qty } });
        await loadServer();
      } catch (error) {
        notify(message(error));
      } finally {
        setBusy(false);
      }
    } else {
      const next = lines.map((candidate) => (candidate === line ? { ...candidate, qty } : candidate));
      setLines(next);
      writeGuest(next);
    }
  };

  const remove = async (line: CartLine) => {
    if (token && line.serverId !== undefined) {
      setBusy(true);
      try {
        await api(`/api/v1/cart/items/${line.serverId}`, { method: "DELETE" });
        await loadServer();
      } catch (error) {
        notify(message(error));
      } finally {
        setBusy(false);
      }
    } else {
      const next = lines.filter((candidate) => candidate !== line);
      setLines(next);
      writeGuest(next);
    }
  };

  /** Après une commande, le panier du serveur est converti : on recharge le nouveau (vide). */
  const reload = useCallback(async () => {
    if (token) await loadServer();
  }, [token, loadServer]);

  return { lines, busy, add, setQty, remove, reload };
}

export type CartApi = ReturnType<typeof useCart>;
