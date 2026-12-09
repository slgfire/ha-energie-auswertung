"""Diagnose der Energie-Auswertung (sensible Werte geschwärzt)."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_PAPERLESS_TOKEN, CONF_PAPERLESS_URL, konfig

TO_REDACT = {
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    "token",
    "malo_id",
    "zaehler",
    "url",
    "paperless_url",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict:
    """Diagnosedaten ohne Token, URL, MaLo und Zählernummern."""
    laufzeit = entry.runtime_data
    daten = await laufzeit.store.async_load()
    sync = laufzeit.coordinator.paperless_sync
    letzter: dict[str, Any] | None = None
    if sync is not None:
        zeit, ergebnis = sync
        if is_dataclass(ergebnis):
            ergebnis = asdict(ergebnis)
        letzter = async_redact_data(dict(ergebnis), TO_REDACT)
        letzter["zeitpunkt"] = zeit.isoformat() if zeit else None
    return {
        "konfig": async_redact_data(konfig(entry), TO_REDACT),
        "anzahl": {
            "vertraege": len(daten.vertraege),
            "ist_werte": len(daten.ist_werte),
            "eeg_abrechnungen": len(daten.pv.eeg_abrechnungen),
        },
        "jahreswerte_jahre": sorted(daten.jahreswerte),
        "letzter_sync": letzter,
    }
