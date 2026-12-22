"""Energie-Auswertung: Kosten und Verbrauch aus Tarifen und Zählerständen."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.loader import async_get_integration

from .const import (
    CONF_BENACHRICHTIGEN,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    DOMAIN,
    konfig,
)
from .coordinator import EnergieCoordinator
from .hinweise import async_hinweise_senden
from .paperless import async_paperless_sync
from .repairs import ISSUE_KARTEN, ISSUE_PAPERLESS, pruefe_karten
from .services import async_setup_services
from .store import EnergieStore
from .zaehlerpruefung import async_zaehler_pruefen, zaehler_issues_loeschen

_LOGGER = logging.getLogger(__name__)
PRUEF_INTERVALL = timedelta(hours=1)

PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]

JS_URL = "/energie_auswertung/energie-auswertung.js"
JS_PFAD = Path(__file__).parent / "frontend" / "energie-auswertung.js"


@dataclass
class EnergieRuntime:
    """Laufzeitdaten eines Config Entries."""

    store: EnergieStore
    coordinator: EnergieCoordinator
    # Schützt jedes Laden-Ändern-Speichern des Stores (Aktionen, Sync, Import)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


type EnergieConfigEntry = ConfigEntry[EnergieRuntime]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Aktionen und Frontend-Modul einmalig registrieren."""
    async_setup_services(hass)
    await _frontend_registrieren(hass)
    return True


async def _frontend_registrieren(hass: HomeAssistant) -> None:
    """Karten und Dashboard-Strategie ausliefern und global laden."""
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(JS_URL, str(JS_PFAD), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{JS_URL}?v={integration.version}")


async def async_setup_entry(hass: HomeAssistant, entry: EnergieConfigEntry) -> bool:
    """Config Entry einrichten."""
    store = EnergieStore(hass, entry.entry_id)
    daten = await store.async_load()
    start = entry.data.get("pv_start")
    if start and daten.pv.investition_eur is None and daten.pv.inbetriebnahme is None:
        if start.get("inbetriebnahme"):
            daten.pv.inbetriebnahme = date.fromisoformat(start["inbetriebnahme"])
        daten.pv.investition_eur = start.get("investition_eur")
        daten.pv.gutschriften_eur = start.get("gutschriften_eur") or 0
        daten.pv.eeg_verguetung_ct = start.get("eeg_verguetung_ct")
        daten.pv.eigenverbrauch_verguetung_ct = start.get("eigenverbrauch_verguetung_ct")
        daten.pv.eeg_anteil_prozent = start.get("eeg_anteil_prozent")
        await store.async_save(daten)
    if "pv_start" in entry.data:
        # Nur einmal übernehmen; sonst käme gelöschte PV-Daten beim nächsten Start zurück
        hass.config_entries.async_update_entry(
            entry, data={k: v for k, v in entry.data.items() if k != "pv_start"}
        )
    coordinator = EnergieCoordinator(hass, entry, store)
    coordinator.paperless_sync = await store.async_sync_laden()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = EnergieRuntime(store=store, coordinator=coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    k = konfig(entry)
    if k.get(CONF_PAPERLESS_URL) and k.get(CONF_PAPERLESS_TOKEN):

        async def _taeglich(_jetzt) -> None:
            try:
                await async_paperless_sync(hass, entry)
            except Exception:  # noqa: BLE001
                # Issue `paperless_fehler` ist angelegt, Fehlerklasse steht im Log
                _LOGGER.error("Täglicher Paperless-Sync fehlgeschlagen")

        entry.async_on_unload(
            async_track_time_change(hass, _taeglich, hour=3, minute=30, second=0)
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_PAPERLESS)

    if k.get(CONF_BENACHRICHTIGEN):

        async def _hinweise(_jetzt) -> None:
            await async_hinweise_senden(hass, entry)

        entry.async_on_unload(
            async_track_time_change(hass, _hinweise, hour=9, minute=0, second=0)
        )

    async def _pruefen(_jetzt=None) -> None:
        await async_zaehler_pruefen(hass, entry)

    entry.async_on_unload(async_track_time_interval(hass, _pruefen, PRUEF_INTERVALL))

    async def _karten(_hass: HomeAssistant) -> None:
        await pruefe_karten(hass)
        await _pruefen()

    entry.async_on_unload(async_at_started(hass, _karten))
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    return True


async def _optionen_geaendert(hass: HomeAssistant, entry: EnergieConfigEntry) -> None:
    """Bei geänderten Optionen neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EnergieConfigEntry) -> bool:
    """Config Entry entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: EnergieConfigEntry) -> None:
    """Beim Entfernen Store-Datei und Issues löschen."""
    await EnergieStore(hass, entry.entry_id).async_remove()
    for issue in (ISSUE_PAPERLESS, ISSUE_KARTEN):
        ir.async_delete_issue(hass, DOMAIN, issue)
    zaehler_issues_loeschen(hass)
