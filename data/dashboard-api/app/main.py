"""
VESTIA Dashboard API.

- /api/v1/dashboard/*  : lecture seule du Lakehouse, chaque vue réservée aux rôles qui en ont besoin
  (voir app/security.py). Les KPIs viennent de la zone Gold, calculée par Spark (data/spark/jobs).
    kpis, payments, lakehouse  ADMIN               (montants)
    logistics                  ADMIN, LOGISTICS    (volumes, sans montants)
    catalog                    ADMIN, CATALOG_MANAGER (vues, conversion)
    trending, alerts           tous les rôles du dashboard
- /api/v1/events/clicks : ingestion des clics du front vers Kafka (public).
"""

from datetime import datetime, timezone
from typing import Literal

from prometheus_fastapi_instrumentator import Instrumentator
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.events import close_producer, publish_click
from app.lakehouse import get_zone_stats, list_zone_objects, read_gold_table
from app.security import (
    require_catalog_role,
    require_dashboard_role,
    require_finance_role,
    require_logistics_role,
)

app = FastAPI(
    title="VESTIA Dashboard API",
    description="Lecture seule du Lakehouse + ingestion des clics vers Kafka",
    version="1.1.0",
)

# Métriques Prometheus (débit, latence par route, codes HTTP) sur /metrics,
# non routé par la gateway : lisible seulement depuis le réseau interne
Instrumentator().instrument(app).expose(app, include_in_schema=False)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

ZONES = ["bronze", "silver", "gold", "platinum"]


def _gold(name: str) -> list[dict]:
    """Table Gold, ou [] si MinIO est injoignable ou si Spark n'a encore rien écrit."""
    try:
        return read_gold_table(name)
    except Exception:  # noqa: BLE001
        return []


def _platinum(name: str) -> list[dict]:
    """Rapport Platinum du batch quotidien, ou [] s'il n'a pas encore tourné."""
    try:
        return read_gold_table(name, zone="platinum")
    except Exception:  # noqa: BLE001
        return []


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


@app.on_event("shutdown")
async def shutdown() -> None:
    await close_producer()


# ── Health ─────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "healthy", "service": "dashboard-api"}


# ── Lakehouse Overview ─────────────────────────
@app.get("/api/v1/dashboard/lakehouse", dependencies=[Depends(require_finance_role)])
async def lakehouse_overview():
    """Vue d'ensemble des 4 zones du Lakehouse."""
    stats = []
    for zone in ZONES:
        try:
            stats.append(get_zone_stats(zone))
        except Exception:
            stats.append({"zone": zone, "object_count": 0, "total_size_bytes": 0, "total_size_mb": 0})
    return {"zones": stats}


@app.get("/api/v1/dashboard/lakehouse/{zone}", dependencies=[Depends(require_finance_role)])
async def zone_detail(zone: str, prefix: str = ""):
    """Liste les objets d'une zone."""
    if zone not in ZONES:
        raise HTTPException(status_code=404, detail=f"Zone '{zone}' inconnue. Zones valides : {ZONES}")
    objects = list_zone_objects(zone, prefix)
    return {"zone": zone, "prefix": prefix, "objects": objects, "count": len(objects)}


# ── KPIs ───────────────────────────────────────
@app.get("/api/v1/dashboard/kpis", dependencies=[Depends(require_finance_role)])
async def kpis():
    """KPIs du jour et cumulés, lus dans la zone Gold."""
    orders_by_day = _gold("orders_kpis")
    payments_by_day = _gold("payments_kpis")
    today = next((row for row in orders_by_day if row.get("day") == _today()), {})
    payments_today = next((row for row in payments_by_day if row.get("day") == _today()), {})

    def total(rows: list[dict], field: str) -> int:
        return sum(int(row.get(field) or 0) for row in rows)

    return {
        "total_orders_today": int(today.get("orders_confirmed") or 0),
        "revenue_today_cents": int(today.get("revenue_cents") or 0),
        "active_users": int(today.get("active_customers") or 0),
        "orders_cancelled_today": int(today.get("orders_cancelled") or 0),
        "payments_failed_today": int(payments_today.get("payments_failed") or 0),
        "totals": {
            "orders_confirmed": total(orders_by_day, "orders_confirmed"),
            "orders_cancelled": total(orders_by_day, "orders_cancelled"),
            "revenue_cents": total(orders_by_day, "revenue_cents"),
            "items_sold": total(orders_by_day, "items_sold"),
            "refunded_cents": total(payments_by_day, "refunded_cents"),
        },
        "orders_by_day": orders_by_day,
        "top_products": _gold("trending_products"),
        "alerts": _stock_alerts(),
    }


@app.get("/api/v1/dashboard/reports", dependencies=[Depends(require_finance_role)])
async def reports():
    """Rapports du batch quotidien (zone Platinum) : ventes par catégorie et qualité des données."""
    quality = _platinum("data_quality")
    return {
        "sales_by_category": _platinum("sales_by_category"),
        "data_quality": sorted(quality, key=lambda r: r.get("source") or ""),
        "last_report_date": max((r.get("report_date") or "" for r in quality), default=None) or None,
    }


@app.get("/api/v1/dashboard/trending", dependencies=[Depends(require_dashboard_role)])
async def trending():
    """Produits les plus vus / ajoutés au panier."""
    return {"products": _gold("trending_products")}


@app.get("/api/v1/dashboard/payments", dependencies=[Depends(require_finance_role)])
async def payments():
    return {"payments_by_day": _gold("payments_kpis")}


def _int(row: dict, field: str) -> int:
    return int(row.get(field) or 0)


def _product_sales() -> dict[str, dict]:
    """Ventes par produit (Gold product_sales), indexées par identifiant produit en texte."""
    return {str(row.get("product_id")): row for row in _gold("product_sales") if row.get("product_id") is not None}


# ── Logistique : volumes, sans aucun montant ───
@app.get("/api/v1/dashboard/logistics", dependencies=[Depends(require_logistics_role)])
async def logistics():
    """Pièces vendues / expédiées par jour et par produit, alertes de stock."""
    orders_by_day = [
        {
            "day": row.get("day"),
            "orders_confirmed": _int(row, "orders_confirmed"),
            "orders_shipped": _int(row, "orders_shipped"),
            "orders_cancelled": _int(row, "orders_cancelled"),
            "items_sold": _int(row, "items_sold"),
        }
        for row in _gold("orders_kpis")
    ]
    today = next((row for row in orders_by_day if row["day"] == _today()), {})
    products = sorted(
        (
            {
                "product_id": product_id,
                "units_sold": _int(row, "units_sold"),
                "units_shipped": _int(row, "units_shipped"),
                "units_cancelled": _int(row, "units_cancelled"),
            }
            for product_id, row in _product_sales().items()
        ),
        key=lambda row: row["units_sold"],
        reverse=True,
    )
    return {
        "today": {
            "orders_confirmed": today.get("orders_confirmed", 0),
            "orders_shipped": today.get("orders_shipped", 0),
            "items_sold": today.get("items_sold", 0),
        },
        "totals": {
            "orders_confirmed": sum(row["orders_confirmed"] for row in orders_by_day),
            "orders_shipped": sum(row["orders_shipped"] for row in orders_by_day),
            "orders_cancelled": sum(row["orders_cancelled"] for row in orders_by_day),
            "items_sold": sum(row["items_sold"] for row in orders_by_day),
        },
        "orders_by_day": orders_by_day,
        "products": products,
        "alerts": _stock_alerts(),
    }


# ── Catalogue : consultation et conversion ─────
@app.get("/api/v1/dashboard/catalog", dependencies=[Depends(require_catalog_role)])
async def catalog():
    """Par produit : vues, ajouts au panier, ventes et taux de conversion (vues → achats)."""
    views = {str(row.get("product_id")): row for row in _gold("product_views") if row.get("product_id") is not None}
    sales = _product_sales()
    products = []
    for product_id in sorted(set(views) | set(sales), key=lambda value: (len(value), value)):
        seen, sold = views.get(product_id, {}), sales.get(product_id, {})
        view_count, carts, orders = _int(seen, "views"), _int(seen, "add_to_cart"), _int(sold, "orders")
        products.append({
            "product_id": product_id,
            "views": view_count,
            "add_to_cart": carts,
            "orders": orders,
            "units_sold": _int(sold, "units_sold"),
            # Part des vues qui mènent à un ajout au panier / à une commande payée (None sans vue)
            "cart_rate": round(carts / view_count, 4) if view_count else None,
            "conversion_rate": round(orders / view_count, 4) if view_count else None,
        })
    total_views = sum(row["views"] for row in products)
    total_orders = sum(row["orders"] for row in products)
    return {
        "totals": {
            "views": total_views,
            "add_to_cart": sum(row["add_to_cart"] for row in products),
            "orders": total_orders,
            "conversion_rate": round(total_orders / total_views, 4) if total_views else None,
        },
        "products": products,
        "trending": _gold("trending_products"),
        "alerts": _stock_alerts(),
    }


# ── Alertes ────────────────────────────────────
def _stock_alerts() -> list[dict]:
    return [
        {
            "type": "STOCK_LOW",
            "product_id": row.get("product_id"),
            "remaining": row.get("remaining"),
            "threshold": row.get("threshold"),
            "since": row.get("since"),
        }
        for row in _gold("stock_alerts")
    ]


@app.get("/api/v1/dashboard/alerts", dependencies=[Depends(require_dashboard_role)])
async def alerts():
    """Produits dont le dernier stock connu est sous le seuil d'alerte."""
    return {"alerts": _stock_alerts()}


# ── Ingestion des clics (front → Kafka) ────────
class ClickEvent(BaseModel):
    event_type: Literal["PAGE_VIEW", "SEARCH_QUERY"]
    product_id: str | None = Field(default=None, max_length=64)
    page: str | None = Field(default=None, max_length=200)
    query: str | None = Field(default=None, max_length=200)


@app.post("/api/v1/events/clicks", status_code=202)
async def ingest_click(event: ClickEvent):
    """Publie un clic dans vestia.clicks.events. Les ajouts panier sont publiés par orders-service."""
    published = await publish_click(
        event.event_type,
        {"product_id": event.product_id, "page": event.page, "action": event.event_type, "query": event.query},
    )
    return {"accepted": published}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8090)
