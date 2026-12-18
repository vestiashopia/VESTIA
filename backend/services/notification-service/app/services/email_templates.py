"""E-mails HTML de VESTIA, aux couleurs du site.

render_email() renvoie le HTML et la liste des photos à joindre à l'e-mail (référencées par cid:),
car une URL localhost ne s'afficherait pas chez le destinataire.

Mise en page en tableaux et styles en ligne : c'est ce que lisent Gmail, Outlook et Apple Mail.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape

INK = "#171717"
MUTED = "#77736D"
LINE = "#EAE7E2"
PAPER = "#FFFEFB"
CREAM = "#F4F1EC"
GOLD = "#8C6D4F"
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "'Helvetica Neue', Helvetica, Arial, sans-serif"

DAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MONTHS_LONG = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
               "octobre", "novembre", "décembre"]
BRANDS = {"visa": "Visa", "mastercard": "Mastercard", "amex": "American Express"}
COUNTRIES = {"FR": "France", "BE": "Belgique", "CH": "Suisse", "LU": "Luxembourg", "DE": "Allemagne",
             "ES": "Espagne", "IT": "Italie", "GB": "Royaume-Uni", "MA": "Maroc", "TN": "Tunisie", "DZ": "Algérie"}

# Règle affichée sur le site : « Standard delivery in 2–4 business days »
DELIVERY_MIN_DAYS, DELIVERY_MAX_DAYS = 2, 4


@dataclass
class InlineImage:
    cid: str
    path: str  # chemin servi par la gateway, ex. /produits-photos/duo.jpg


def _money(cents: int | None, currency: str = "EUR") -> str:
    value = (cents or 0) / 100
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} €" if currency == "EUR" else f"{text} {currency}"


def _parse_day(value: str | None) -> date:
    if not value:
        return date.today()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return date.today()


def _short(day: date) -> str:
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


def _long(day: date) -> str:
    return f"{day.day} {MONTHS_LONG[day.month - 1]} {day.year}"


def add_business_days(start: date, days: int) -> date:
    current = start
    while days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def delivery_window(ordered_on: date) -> str:
    first = add_business_days(ordered_on, DELIVERY_MIN_DAYS)
    last = add_business_days(ordered_on, DELIVERY_MAX_DAYS)
    return f"{_short(first)} – {_short(last)}"


def _eyebrow(text: str) -> str:
    return (f'<p style="margin:0 0 14px;font:500 11px/1 {SANS};letter-spacing:3px;'
            f'text-transform:uppercase;color:{GOLD}">{escape(text)}</p>')


def _label(text: str) -> str:
    return (f'<p style="margin:0 0 8px;font:500 10px/1.4 {SANS};letter-spacing:2px;'
            f'text-transform:uppercase;color:{MUTED}">{escape(text)}</p>')


def _button(url: str, text: str) -> str:
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 0"><tr>'
            f'<td style="background:{INK}"><a href="{escape(url)}" style="display:inline-block;padding:16px 34px;'
            f'font:500 11px/1 {SANS};letter-spacing:3px;text-transform:uppercase;color:#ffffff;'
            f'text-decoration:none">{escape(text)}</a></td></tr></table>')


def _address(address: dict | None) -> str:
    if not address:
        return f'<p style="margin:0;color:{MUTED}">—</p>'
    country = address.get("country") or ""
    lines = [address.get("street"), f'{address.get("zip_code", "")} {address.get("city", "")}'.strip(),
             COUNTRIES.get(country.upper(), country)]
    return "<br>".join(escape(line) for line in lines if line)


def _items(items: list[dict], currency: str, images: list[InlineImage]) -> str:
    rows = []
    for index, item in enumerate(items):
        photo = item.get("image") or ""
        if photo.startswith("/produits-photos/"):
            cid = f"article-{index}@vestia"
            images.append(InlineImage(cid=cid, path=photo))
            picture = (f'<img src="cid:{cid}" width="96" height="120" alt="" '
                       f'style="display:block;width:96px;height:120px;object-fit:cover;background:{CREAM}">')
        else:
            picture = f'<div style="width:96px;height:120px;background:{CREAM}"></div>'
        details = "<br>".join(
            part for part in (
                item.get("color") and f'Couleur : {escape(str(item["color"]))}',
                item.get("size") and f'Taille : {escape(str(item["size"]))}',
            ) if part
        )
        rows.append(f"""
        <tr>
          <td width="96" valign="top" style="padding:18px 0;border-bottom:1px solid {LINE}">{picture}</td>
          <td valign="top" style="padding:18px 0 18px 20px;border-bottom:1px solid {LINE}">
            <p style="margin:0 0 6px;font:400 19px/1.3 {SERIF};color:{INK}">{escape(str(item.get("name") or "Article"))}</p>
            <p style="margin:0 0 4px;font:400 13px/1.6 {SANS};color:#5E5953">{details}</p>
            <p style="margin:0;font:400 13px/1.6 {SANS};color:{MUTED}">Quantité : {int(item.get("quantity") or 1)}</p>
          </td>
          <td valign="top" align="right" style="padding:18px 0;border-bottom:1px solid {LINE};
              font:400 14px/1.3 {SANS};color:{INK};white-space:nowrap">{_money(item.get("line_total_cents"), currency)}</td>
        </tr>""")
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-top:1px solid {LINE}">{"".join(rows)}</table>')


def _totals(details: dict) -> str:
    currency = details.get("currency") or "EUR"
    payment = details.get("payment") or {}
    rows = []
    if payment.get("last4"):
        brand = BRANDS.get(str(payment.get("brand", "")).lower(), "Carte")
        rows.append(("Méthode de paiement", f"{brand} •••• {escape(str(payment['last4']))}"))
    rows.append(("Sous-total", _money(details.get("subtotal_cents"), currency)))
    shipping = details.get("shipping_cents") or 0
    rows.append(("Livraison", _money(shipping, currency) if shipping else "Offerte"))
    body = "".join(
        f'<tr><td style="padding:5px 0;font:400 14px/1.5 {SANS};color:#5E5953">{label}</td>'
        f'<td align="right" style="padding:5px 0;font:400 14px/1.5 {SANS};color:{INK}">{value}</td></tr>'
        for label, value in rows
    )
    body += (f'<tr><td style="padding:18px 0 0;border-top:1px solid {INK};font:400 24px/1.2 {SERIF};color:{INK}">'
             f'Montant total</td><td align="right" style="padding:18px 0 0;border-top:1px solid {INK};'
             f'font:400 24px/1.2 {SERIF};color:{INK}">{_money(details.get("total_cents"), currency)}</td></tr>')
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:24px">{body}</table>'


def _summary(details: dict) -> str:
    """Adresse à gauche ; date, numéro (et suivi) à droite."""
    right = [
        _label("Date de la commande"),
        f'<p style="margin:0 0 22px;font:400 15px/1.6 {SANS};color:{INK}">'
        f'{_long(_parse_day(details.get("created_at")))}</p>',
        _label("Numéro de commande"),
        f'<p style="margin:0;font:500 15px/1.6 {SANS};color:{INK}">#{int(details.get("order_id") or 0)}</p>',
    ]
    if details.get("tracking_number"):
        right += [f'<div style="height:22px"></div>', _label("Numéro de suivi"),
                  f'<p style="margin:0;font:500 15px/1.6 {SANS};color:{INK}">{escape(str(details["tracking_number"]))}</p>']
    return f"""
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:34px 0 38px">
      <tr>
        <td width="50%" valign="top" style="padding-right:16px">
          {_label("Adresse de livraison")}
          <p style="margin:0;font:400 15px/1.6 {SANS};color:{INK}">{_address(details.get("shipping_address"))}</p>
        </td>
        <td width="50%" valign="top" style="padding-left:16px">{"".join(right)}</td>
      </tr>
    </table>"""


# Contenu propre à chaque type de notification : (sur-titre, titre, message)
def _copy(type: str, details: dict) -> tuple[str, str, str]:
    ordered_on = _parse_day(details.get("created_at"))
    if type == "ORDER_CONFIRMED":
        return ("Commande confirmée", f"Livraison estimée :<br>{delivery_window(ordered_on)}",
                "Merci pour votre commande chez VESTIA, nous espérons qu'elle vous plaira ! "
                "Nous vous informerons par e-mail dès qu'elle sera expédiée.")
    if type == "ORDER_SHIPPED":
        shipped_on = _parse_day(details.get("shipped_at"))
        return ("Commande expédiée", f"Votre commande est en route.<br>Livraison estimée : "
                f"{_short(add_business_days(shipped_on, DELIVERY_MIN_DAYS))}",
                "Bonne nouvelle : votre commande a quitté notre entrepôt."
                + (" Vous pouvez la suivre avec le numéro de suivi ci-dessous." if details.get("tracking_number") else ""))
    if type == "ORDER_CANCELLED":
        return ("Commande annulée", "Votre commande a bien été annulée.",
                "Nous confirmons l'annulation de votre commande. "
                + ("Le montant payé vous a été intégralement remboursé sur votre moyen de paiement."
                   if details.get("refunded") else "Aucun montant ne vous a été débité."))
    if type == "PAYMENT_FAILED":
        return ("Paiement refusé", "Votre paiement n'a pas abouti.",
                "Votre banque a refusé le paiement : aucun montant n'a été débité et votre panier vous attend. "
                "Vous pouvez réessayer avec une autre carte.")
    return ("VESTIA", escape(details.get("subject") or ""), escape(details.get("body") or ""))


def _layout(content: str, frontend_url: str, preheader: str) -> str:
    links = "".join(
        f'<a href="{escape(frontend_url)}" style="margin-right:22px;font:500 11px/1 {SANS};letter-spacing:2px;'
        f'text-transform:uppercase;color:{INK};text-decoration:none;border-bottom:1px solid {INK};'
        f'padding-bottom:3px">{label}</a>'
        for label in ("Femme", "Homme", "Nouveautés")
    )
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>VESTIA</title></head>
<body style="margin:0;padding:0;background:{CREAM}">
<div style="display:none;max-height:0;overflow:hidden;color:{CREAM}">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{CREAM}">
<tr><td align="center" style="padding:28px 12px">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:{PAPER}">
    <tr><td align="center" style="background:{INK};padding:11px 20px;font:500 10px/1 {SANS};letter-spacing:3px;
        text-transform:uppercase;color:#ffffff">Livraison offerte dès 150 €</td></tr>
    <tr><td style="padding:36px 32px 0">
      <a href="{escape(frontend_url)}" style="font:400 30px/1 {SERIF};letter-spacing:10px;color:{INK};
         text-decoration:none">VESTIA</a>
      <div style="margin-top:26px">{links}</div>
    </td></tr>
    <tr><td style="padding:40px 32px 12px">{content}</td></tr>
    <tr><td style="padding:32px 32px 36px;background:{CREAM};border-top:1px solid {LINE}">
      <p style="margin:0 0 10px;font:400 18px/1.4 {SERIF};color:{INK}">Une question ?</p>
      <p style="margin:0 0 22px;font:400 13px/1.7 {SANS};color:#5E5953">Livraison standard en 2 à 4 jours ouvrés,
        offerte dès 150 €. Retours acceptés sous 30 jours. Retrouvez le suivi de vos commandes dans votre compte VESTIA.</p>
      <p style="margin:0;font:400 11px/1.7 {SANS};color:{MUTED}">Vous recevez cet e-mail à la suite d'une commande
        sur VESTIA. © VESTIA — Fashion that fits you.</p>
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""


def render_email(type: str, subject: str, body: str, details: dict | None, frontend_url: str) -> tuple[str, list[InlineImage]]:
    """HTML de l'e-mail et photos à joindre. Sans détail de commande : simple message mis en page."""
    images: list[InlineImage] = []
    details = details or {}
    if not details.get("order_id"):
        content = (_eyebrow("VESTIA")
                   + f'<h1 style="margin:0 0 22px;font:400 32px/1.25 {SERIF};color:{INK}">{escape(subject)}</h1>'
                   + f'<p style="margin:0 0 30px;font:400 15px/1.7 {SANS};color:#3B3835">{escape(body)}</p>'
                   + _button(frontend_url, "Découvrir VESTIA"))
        return _layout(content, frontend_url, subject), images

    eyebrow, title, message = _copy(type, details)
    currency = details.get("currency") or "EUR"
    content = (
        _eyebrow(eyebrow)
        + f'<h1 style="margin:0 0 30px;font:400 32px/1.25 {SERIF};color:{INK}">{title}</h1>'
        + f'<p style="margin:0 0 14px;font:400 15px/1.7 {SANS};color:{INK}">Bonjour,</p>'
        + f'<p style="margin:0;font:400 15px/1.7 {SANS};color:#3B3835">{message}</p>'
        + _summary(details)
        + f'<p style="margin:0 0 4px;font:400 24px/1.3 {SERIF};color:{INK}">Vos articles</p>'
        + _items(details.get("items") or [], currency, images)
        + _totals(details)
        + '<div style="height:34px"></div>'
        + _button(f"{frontend_url}", "Voir ma commande")
    )
    return _layout(content, frontend_url, f"{eyebrow} — commande #{details.get('order_id')}"), images


def render_text(body: str, details: dict | None) -> str:
    """Version texte (clients mail sans HTML)."""
    details = details or {}
    lines = ["VESTIA", "", "Bonjour,", "", body]
    if details.get("order_id"):
        currency = details.get("currency") or "EUR"
        lines += ["", f"Commande #{details['order_id']} du {_long(_parse_day(details.get('created_at')))}", ""]
        for item in details.get("items") or []:
            variant = ", ".join(str(v) for v in (item.get("color"), item.get("size")) if v)
            lines.append(f"- {item.get('name')}{f' ({variant})' if variant else ''} x{item.get('quantity')} : "
                         f"{_money(item.get('line_total_cents'), currency)}")
        lines += ["", f"Total : {_money(details.get('total_cents'), currency)}"]
        if details.get("tracking_number"):
            lines.append(f"Numéro de suivi : {details['tracking_number']}")
    lines += ["", "Livraison standard en 2 à 4 jours ouvrés. Retours acceptés sous 30 jours.", "", "VESTIA — Fashion that fits you"]
    return "\n".join(lines)
