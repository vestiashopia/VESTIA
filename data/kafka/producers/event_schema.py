"""
Schéma des événements publiés par les microservices dans Kafka.
Chaque service publie ses événements dans son topic dédié.
"""

TOPICS = {
    "orders":        "vestia.orders.events",
    "payments":      "vestia.payments.events",
    "stock":         "vestia.stock.events",
    "clicks":        "vestia.clicks.events",
    "notifications": "vestia.notifications.events",
}

# ── Événements Orders ──────────────────────────
# Publiés par orders-service quand une commande change d'état
ORDER_EVENTS = [
    "ORDER_CREATED",       # client passe une commande
    "ORDER_CONFIRMED",     # paiement OK, stock réservé
    "ORDER_CANCELLED",     # annulation (stock libéré, remboursement)
    "ORDER_SHIPPED",       # commande expédiée
    "ORDER_DELIVERED",     # commande livrée
]

# ── Événements Payments ────────────────────────
PAYMENT_EVENTS = [
    "PAYMENT_INITIATED",   # paiement lancé
    "PAYMENT_SUCCEEDED",   # paiement réussi
    "PAYMENT_FAILED",      # paiement échoué
    "REFUND_ISSUED",       # remboursement effectué
]

# ── Événements Stock ───────────────────────────
STOCK_EVENTS = [
    "STOCK_RESERVED",      # stock réservé pour une commande
    "STOCK_RELEASED",      # stock libéré (annulation)
    "STOCK_LOW",           # alerte stock bas
    "STOCK_REPLENISHED",   # réapprovisionnement
]

# ── Événements Clicks ─────────────────────────
CLICK_EVENTS = [
    "PAGE_VIEW",           # visite d'une page produit
    "ADD_TO_CART",         # ajout au panier
    "REMOVE_FROM_CART",   # retrait du panier
    "SEARCH_QUERY",        # recherche produit
]

# ── Format standard d'un événement ────────────
EVENT_TEMPLATE = {
    "event_id": "uuid",
    "event_type": "ORDER_CREATED",
    "timestamp": "2024-01-15T10:30:00Z",
    "service": "orders-service",
    "data": {},
}
