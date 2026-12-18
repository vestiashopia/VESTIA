"""E-mails HTML : contenu, échappement, photos jointes et version texte."""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.services import notification_service as service_module
from app.services.email_templates import add_business_days, delivery_window, render_email, render_text

DETAILS = {
    "order_id": 15, "created_at": "2026-12-16T14:19:42+00:00", "currency": "EUR",
    "subtotal_cents": 26800, "shipping_cents": 0, "total_cents": 26800,
    "shipping_address": {"street": "24 rue de Rivoli", "city": "Paris", "zip_code": "75004", "country": "FR"},
    "payment": {"brand": "visa", "last4": "4242"},
    "items": [
        {"name": "The Elegant Satin Dress", "color": "Champagne", "size": "S", "quantity": 1,
         "line_total_cents": 16900, "image": "/produits-photos/duo.jpg"},
        {"name": "<script>x</script>", "color": None, "size": "M", "quantity": 1,
         "line_total_cents": 9900, "image": "https://exemple.com/autre.jpg"},
    ],
}


def test_business_days_skip_weekends():
    assert add_business_days(date(2026, 12, 18), 2) == date(2026, 12, 22)  # vendredi → mardi
    assert delivery_window(date(2026, 12, 16)) == "ven. 18 déc. 2026 – mar. 22 déc. 2026"


def test_confirmation_email_contains_the_order():
    html, images = render_email("ORDER_CONFIRMED", "Commande #15 confirmée", "Merci", DETAILS, "http://shop")
    for expected in ("Commande confirmée", "Livraison estimée", "ven. 18 déc. 2026", "24 rue de Rivoli",
                     "75004 Paris", "16 décembre 2026", "#15", "The Elegant Satin Dress", "Couleur : Champagne",
                     "Taille : S", "France", "169,00 €", "Visa •••• 4242", "Offerte", "268,00 €", 'href="http://shop"'):
        assert expected in html, expected
    # Seules les photos du site sont jointes ; le texte venant des données est échappé
    assert [image.path for image in images] == ["/produits-photos/duo.jpg"]
    assert 'src="cid:article-0@vestia"' in html
    assert "<script>" not in html and "&lt;script&gt;" in html


@pytest.mark.parametrize("type, expected", [
    ("ORDER_SHIPPED", "Votre commande est en route"),
    ("ORDER_CANCELLED", "Votre commande a bien été annulée"),
    ("PAYMENT_FAILED", "Votre paiement n&#x27;a pas abouti"),
])
def test_each_order_email_has_its_own_message(type, expected):
    html, _ = render_email(type, "Sujet", "Corps", {**DETAILS, "tracking_number": "COL-1", "refunded": True}, "http://shop")
    assert expected in html.replace("'", "&#x27;") or expected.replace("&#x27;", "'") in html


def test_email_without_order_is_a_simple_message():
    html, images = render_email("WELCOME", "Bienvenue", "Bonjour <b>", None, "http://shop")
    assert "Bienvenue" in html and "Bonjour &lt;b&gt;" in html and images == []


def test_text_version_lists_the_articles():
    text = render_text("Merci", DETAILS)
    assert "Commande #15 du 16 décembre 2026" in text
    assert "- The Elegant Satin Dress (Champagne, S) x1 : 169,00 €" in text and "Total : 268,00 €" in text


@pytest.mark.anyio
async def test_message_is_multipart_with_inline_photo():
    notif = SimpleNamespace(type="ORDER_CONFIRMED", subject="Commande #15 confirmée", body="Merci",
                            customer_email="client@example.com")
    photo = {"article-0@vestia": (b"\xff\xd8jpeg", "jpeg")}
    with patch.object(service_module, "_fetch_images", AsyncMock(return_value=photo)):
        msg = await service_module.build_message(notif, DETAILS)
    assert msg["From"] == "VESTIA <noreply@vestia.com>"
    assert msg.get_content_type() == "multipart/alternative"
    text, html = msg.get_payload()
    assert text.get_content_type() == "text/plain" and "Total : 268,00 €" in text.get_content()
    assert html.get_content_type() == "multipart/related"
    parts = list(html.iter_parts())
    assert parts[0].get_content_type() == "text/html"
    assert parts[1].get_content_type() == "image/jpeg" and parts[1]["Content-ID"] == "<article-0@vestia>"


@pytest.mark.anyio
async def test_missing_photo_does_not_break_the_email():
    notif = SimpleNamespace(type="ORDER_CONFIRMED", subject="S", body="B", customer_email="c@example.com")
    with patch.object(service_module, "_fetch_images", AsyncMock(return_value={})):
        msg = await service_module.build_message(notif, DETAILS)
    html = msg.get_payload()[1].get_content()
    assert "cid:article-0@vestia" not in html
