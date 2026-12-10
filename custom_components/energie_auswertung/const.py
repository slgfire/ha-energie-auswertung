"""Konstanten der Energie-Auswertung."""

DOMAIN = "energie_auswertung"

SPARTEN_VERTRAG = ("strom", "waermepumpe", "gas")

CONF_SPARTEN = "sparten"
CONF_NETZBEZUG = "netzbezug"
CONF_EINSPEISUNG = "einspeisung"
CONF_PV = "pv"
CONF_WP = "wp"
CONF_GAS = "gas"
CONF_WP_ART = "wp_art"  # "eigener_zaehler" | "zwischenzaehler"
CONF_GAS_EINHEIT = "gas_einheit"  # "kwh" | "m3"
CONF_BRENNWERT = "brennwert"
CONF_ZUSTANDSZAHL = "zustandszahl"
CONF_PAPERLESS_URL = "paperless_url"
CONF_PAPERLESS_TOKEN = "paperless_token"
CONF_BENACHRICHTIGEN = "benachrichtigen"  # Liste von notify-Diensten, z. B. "mobile_app_iphone"

WP_ART_EIGENER_ZAEHLER = "eigener_zaehler"
WP_ART_ZWISCHENZAEHLER = "zwischenzaehler"
GAS_EINHEIT_KWH = "kwh"
GAS_EINHEIT_M3 = "m3"

DEFAULT_BRENNWERT = 11.2
DEFAULT_ZUSTANDSZAHL = 0.95


def konfig(entry) -> dict:
    """Maßgebliche Konfiguration: Optionen (vollständig) vor Einrichtungsdaten."""
    return dict(entry.options) if entry.options else dict(entry.data)
