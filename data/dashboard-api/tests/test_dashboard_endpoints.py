from unittest.mock import patch


# ── Lakehouse Overview ─────────────────────────
def test_lakehouse_overview_ok(client):
    mock_stats = {"zone": "bronze", "object_count": 5, "total_size_bytes": 1024, "total_size_mb": 0.0}
    with patch("app.main.get_zone_stats", return_value=mock_stats):
        r = client.get("/api/v1/dashboard/lakehouse")
    assert r.status_code == 200
    body = r.json()
    assert "zones" in body
    assert len(body["zones"]) == 4


def test_lakehouse_overview_handles_minio_down(client):
    with patch("app.main.get_zone_stats", side_effect=Exception("MinIO unreachable")):
        r = client.get("/api/v1/dashboard/lakehouse")
    assert r.status_code == 200
    body = r.json()
    for zone in body["zones"]:
        assert zone["object_count"] == 0


# ── Zone Detail ────────────────────────────────
def test_zone_detail_valid(client):
    mock_objects = [{"name": "orders/part-0.parquet", "size": 2048, "last_modified": None}]
    with patch("app.main.list_zone_objects", return_value=mock_objects):
        r = client.get("/api/v1/dashboard/lakehouse/bronze")
    assert r.status_code == 200
    body = r.json()
    assert body["zone"] == "bronze"
    assert body["count"] == 1


def test_zone_detail_with_prefix(client):
    with patch("app.main.list_zone_objects", return_value=[]):
        r = client.get("/api/v1/dashboard/lakehouse/silver?prefix=orders_aggregated/")
    assert r.status_code == 200
    assert r.json()["prefix"] == "orders_aggregated/"


def test_zone_detail_invalid_zone(client):
    r = client.get("/api/v1/dashboard/lakehouse/unknown")
    assert r.status_code == 404
    assert "inconnue" in r.json()["detail"]


# ── KPIs ───────────────────────────────────────
def test_kpis(client):
    with patch("app.main.read_gold_table", return_value=[]):
        r = client.get("/api/v1/dashboard/kpis")
    assert r.status_code == 200
    body = r.json()
    assert "total_orders_today" in body
    assert "revenue_today_cents" in body
    assert "top_products" in body
    assert "alerts" in body


# ── Alerts ─────────────────────────────────────
def test_alerts(client):
    with patch("app.main.read_gold_table", return_value=[]):
        r = client.get("/api/v1/dashboard/alerts")
    assert r.status_code == 200
    body = r.json()
    assert "alerts" in body
    assert isinstance(body["alerts"], list)


# ── CORS ───────────────────────────────────────
def test_cors_headers(client):
    r = client.options(
        "/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 200


# ── Read-Only : no POST/PUT/DELETE on dashboard
def test_no_post_on_kpis(client):
    r = client.post("/api/v1/dashboard/kpis")
    assert r.status_code == 405


def test_no_delete_on_lakehouse(client):
    r = client.delete("/api/v1/dashboard/lakehouse/bronze")
    assert r.status_code == 405


# ── Sécurité : réservé ADMIN / LOGISTICS ───────
def test_dashboard_requires_token(anonymous_client):
    assert anonymous_client.get("/api/v1/dashboard/kpis").status_code == 401


def test_dashboard_forbidden_for_customers(customer_client):
    assert customer_client.get("/api/v1/dashboard/kpis").status_code == 403


# ── KPIs lus dans la zone Gold ─────────────────
def test_kpis_read_gold_tables(client):
    from app.main import _today

    tables = {
        "orders_kpis": [{"day": _today(), "orders_confirmed": 3, "revenue_cents": 45000,
                         "active_customers": 2, "orders_cancelled": 1, "items_sold": 4}],
        "payments_kpis": [{"day": _today(), "payments_failed": 1, "refunded_cents": 9900}],
        "trending_products": [{"product_id": "1", "views": 10, "add_to_cart": 2, "score": 16}],
        "stock_alerts": [{"product_id": 4, "remaining": 2, "threshold": 5, "since": "2026-12-12"}],
    }
    with patch("app.main.read_gold_table", side_effect=lambda name: tables.get(name, [])):
        body = client.get("/api/v1/dashboard/kpis").json()
    assert body["total_orders_today"] == 3
    assert body["revenue_today_cents"] == 45000
    assert body["payments_failed_today"] == 1
    assert body["totals"]["refunded_cents"] == 9900
    assert body["top_products"][0]["product_id"] == "1"
    assert body["alerts"] == [{"type": "STOCK_LOW", "product_id": 4, "remaining": 2,
                               "threshold": 5, "since": "2026-12-12"}]


def test_kpis_survive_minio_outage(client):
    with patch("app.main.read_gold_table", side_effect=Exception("MinIO down")):
        r = client.get("/api/v1/dashboard/kpis")
    assert r.status_code == 200
    assert r.json()["total_orders_today"] == 0


# ── Ingestion des clics ────────────────────────
def test_click_ingestion_is_public(anonymous_client):
    with patch("app.main.publish_click", return_value=True) as publish:
        r = anonymous_client.post("/api/v1/events/clicks", json={"event_type": "PAGE_VIEW", "product_id": "2"})
    assert r.status_code == 202 and r.json() == {"accepted": True}
    assert publish.call_args.args[0] == "PAGE_VIEW"


def test_click_ingestion_rejects_unknown_event(anonymous_client):
    r = anonymous_client.post("/api/v1/events/clicks", json={"event_type": "ORDER_CONFIRMED"})
    assert r.status_code == 422


# ── Droits par vue ─────────────────────────────
from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402

from app.main import app  # noqa: E402
from tests.conftest import AuthedClient, make_token  # noqa: E402

ROUTES = {
    "/api/v1/dashboard/kpis": {"ADMIN"},
    "/api/v1/dashboard/payments": {"ADMIN"},
    "/api/v1/dashboard/lakehouse": {"ADMIN"},
    "/api/v1/dashboard/logistics": {"ADMIN", "LOGISTICS"},
    "/api/v1/dashboard/catalog": {"ADMIN", "CATALOG_MANAGER"},
    "/api/v1/dashboard/trending": {"ADMIN", "LOGISTICS", "CATALOG_MANAGER"},
    "/api/v1/dashboard/alerts": {"ADMIN", "LOGISTICS", "CATALOG_MANAGER"},
}


@pytest.mark.parametrize("role", ["ADMIN", "LOGISTICS", "CATALOG_MANAGER", "ANALYST", "CUSTOMER"])
@pytest.mark.parametrize("route", sorted(ROUTES))
def test_each_view_is_reserved_to_its_roles(route, role):
    client = AuthedClient(TestClient(app), make_token([role]))
    with patch("app.main.read_gold_table", return_value=[]), \
         patch("app.main.get_zone_stats", return_value={"zone": "x", "object_count": 0,
                                                       "total_size_bytes": 0, "total_size_mb": 0}):
        status = client.get(route).status_code
    assert status == (200 if role in ROUTES[route] else 403), (route, role, status)


GOLD = {
    "orders_kpis": [
        {"day": "2026-12-15", "orders_confirmed": 2, "orders_shipped": 1, "orders_cancelled": 0,
         "items_sold": 3, "revenue_cents": 30000},
    ],
    "product_sales": [
        {"product_id": 1, "orders": 2, "units_sold": 3, "units_shipped": 1, "units_cancelled": 1,
         "revenue_cents": 30000},
    ],
    "product_views": [
        {"product_id": "1", "views": 8, "add_to_cart": 4},
        {"product_id": "2", "views": 5, "add_to_cart": 0},
    ],
    "stock_alerts": [{"product_id": 2, "remaining": 1, "threshold": 5, "since": "2026-12-15"}],
}


def gold(name):
    return GOLD.get(name, [])


def test_logistics_view_has_volumes_but_no_amounts():
    client = AuthedClient(TestClient(app), make_token(["LOGISTICS"]))
    with patch("app.main.read_gold_table", side_effect=gold):
        body = client.get("/api/v1/dashboard/logistics").json()
    assert body["totals"] == {"orders_confirmed": 2, "orders_shipped": 1, "orders_cancelled": 0, "items_sold": 3}
    assert body["products"] == [{"product_id": "1", "units_sold": 3, "units_shipped": 1, "units_cancelled": 1}]
    assert body["alerts"][0]["product_id"] == 2
    assert "cents" not in str(body)


def test_catalog_view_computes_conversion():
    client = AuthedClient(TestClient(app), make_token(["CATALOG_MANAGER"]))
    with patch("app.main.read_gold_table", side_effect=gold):
        body = client.get("/api/v1/dashboard/catalog").json()
    first, second = body["products"]
    assert first == {"product_id": "1", "views": 8, "add_to_cart": 4, "orders": 2, "units_sold": 3,
                     "cart_rate": 0.5, "conversion_rate": 0.25}
    assert second["orders"] == 0 and second["conversion_rate"] == 0.0
    assert body["totals"] == {"views": 13, "add_to_cart": 4, "orders": 2, "conversion_rate": round(2 / 13, 4)}
    assert "cents" not in str(body)


def test_catalog_view_without_views_has_no_rate():
    client = AuthedClient(TestClient(app), make_token(["ADMIN"]))
    tables = {"product_sales": [{"product_id": 3, "orders": 1, "units_sold": 1}]}
    with patch("app.main.read_gold_table", side_effect=lambda name: tables.get(name, [])):
        body = client.get("/api/v1/dashboard/catalog").json()
    assert body["products"][0]["conversion_rate"] is None and body["totals"]["conversion_rate"] is None


# ── Rapports Platinum (batch quotidien) ─────────
def test_reports_reads_platinum_zone(client):
    tables = {
        "data_quality": [{"report_date": "2026-12-17", "source": "orders", "raw_events": 10,
                          "duplicates": 1, "rejected": 0, "clean_events": 9, "quality_rate": 0.9}],
        "sales_by_category": [{"report_date": "2026-12-17", "category": "robes", "revenue_cents": 5000}],
    }
    with patch("app.main.read_gold_table", side_effect=lambda name, zone="gold": tables[name]) as reader:
        r = client.get("/api/v1/dashboard/reports")
    assert r.status_code == 200
    body = r.json()
    assert body["last_report_date"] == "2026-12-17"
    assert body["sales_by_category"][0]["category"] == "robes"
    assert {c.kwargs["zone"] for c in reader.call_args_list} == {"platinum"}


def test_reports_empty_before_first_batch(client):
    with patch("app.main.read_gold_table", side_effect=Exception("NoSuchBucket")):
        r = client.get("/api/v1/dashboard/reports")
    assert r.status_code == 200
    assert r.json() == {"sales_by_category": [], "data_quality": [], "last_report_date": None}


def test_reports_forbidden_for_customers(customer_client):
    assert customer_client.get("/api/v1/dashboard/reports").status_code == 403
