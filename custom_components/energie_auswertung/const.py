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
CONF_HINWEISE = "hinweise"  # welche Hinweise gesendet werden
CONF_VERGLEICH_ART = "vergleich_art"  # "vor_frist" | "datum"
CONF_VERGLEICH_WOCHEN = "vergleich_wochen"
CONF_VERGLEICH_DATUM = "vergleich_datum"  # ISO-Datum, nur Monat und Tag zählen

WP_ART_EIGENER_ZAEHLER = "eigener_zaehler"
WP_ART_ZWISCHENZAEHLER = "zwischenzaehler"
GAS_EINHEIT_KWH = "kwh"
GAS_EINHEIT_M3 = "m3"

HINWEISE = ["kuendigung", "vergleich", "bonus", "abschlag"]
VERGLEICH_VOR_FRIST = "vor_frist"
VERGLEICH_DATUM = "datum"
DEFAULT_VERGLEICH_WOCHEN = 8
DEFAULT_VERGLEICH_DATUM = "2000-06-01"  # Schaltjahr, damit auch der 29.02. geht

DEFAULT_BRENNWERT = 11.2
DEFAULT_ZUSTANDSZAHL = 0.95


def konfig(entry) -> dict:
    """Maßgebliche Konfiguration: Optionen (vollständig) vor Einrichtungsdaten."""
    return dict(entry.options) if entry.options else dict(entry.data)
