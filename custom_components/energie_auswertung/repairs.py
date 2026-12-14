"""Repairs-Issues der Energie-Auswertung."""

from __future__ import annotations

import logging

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

ISSUE_PAPERLESS = "paperless_fehler"
ISSUE_KARTEN = "karten_fehlen"
LERNEN_URL = "https://slgfire.github.io/ha-energie-auswertung/installation#voraussetzungen"
# (Teil der Ressourcen-URL, Anzeigename)
BENOETIGTE_KARTEN = (
    ("apexcharts-card", "ApexCharts-Card"),
    ("mushroom", "Mushroom"),
)


def async_fehler_melden(hass: HomeAssistant, fehler: str) -> None:
    """Issue für fehlgeschlagenen Paperless-Sync anlegen (ohne Token/URL)."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_PAPERLESS,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=ISSUE_PAPERLESS,
        translation_placeholders={"fehler": fehler},
    )


def async_fehler_zuruecksetzen(hass: HomeAssistant) -> None:
    """Issue nach erfolgreichem Sync löschen."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_PAPERLESS)


async def pruefe_karten(hass: HomeAssistant) -> None:
    """Issue anlegen, wenn ApexCharts-Card oder Mushroom als Ressource fehlen.

    Nur im Storage-Modus der Lovelace-Ressourcen; sonst (YAML, nicht geladen)
    wird nichts gemeldet.
    """
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None or getattr(lovelace, "resource_mode", None) != "storage":
        return
    try:
        await lovelace.resources.async_get_info()  # lädt die Sammlung
        urls = [
            str(item.get("url", "")).lower()
            for item in lovelace.resources.async_items() or []
        ]
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Kartenprüfung übersprungen", exc_info=True)
        return
    fehlend = [
        name for teil, name in BENOETIGTE_KARTEN if not any(teil in u for u in urls)
    ]
    if not fehlend:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_KARTEN)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_KARTEN,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        learn_more_url=LERNEN_URL,
        translation_key=ISSUE_KARTEN,
        translation_placeholders={"fehlend": ", ".join(fehlend)},
    )
