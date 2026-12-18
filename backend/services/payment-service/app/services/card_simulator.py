"""Simulation du prestataire de paiement (démonstration).

Le numéro de carte complet ne quitte jamais le navigateur : le service ne reçoit que la marque
et les 4 derniers chiffres. Comme les cartes de test des vrais prestataires, certaines fins de
numéro déclenchent un refus, ce qui permet de démontrer la compensation de la saga de commande.
"""

# Fin de numéro → motif du refus
DECLINED_CARDS = {
    "0002": "Your card was declined.",
    "9995": "Your card has insufficient funds.",
    "0069": "Your card has expired.",
    "0127": "Your card's security code is incorrect.",
}

PROVIDER = "vestia_demo"


def authorize(card_last4: str | None) -> tuple[str, str | None]:
    """Renvoie (statut, motif du refus)."""
    reason = DECLINED_CARDS.get(card_last4 or "")
    return ("FAILED", reason) if reason else ("SUCCEEDED", None)
