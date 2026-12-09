"""Persistenz der Energie-Auswertung (.storage)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .models import EnergieDaten, Vertrag

STORE_VERSION = 1


class EnergieStore:
    """Lädt und speichert EnergieDaten."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}")
        # Stand des letzten Paperless-Syncs, damit er einen Neustart überlebt
        self._sync: Store[dict] = Store(hass, 1, f"{DOMAIN}.{entry_id}.sync")

    async def async_load(self) -> EnergieDaten:
        raw = await self._store.async_load()
        return EnergieDaten.from_dict(raw or {})

    async def async_save(self, daten: EnergieDaten) -> None:
        await self._store.async_save(daten.to_dict())

    async def async_remove(self) -> None:
        """Store-Dateien löschen (Config Entry entfernt)."""
        await self._store.async_remove()
        await self._sync.async_remove()

    async def async_sync_laden(self) -> tuple[datetime | None, dict[str, Any]] | None:
        """Gespeicherten Stand des letzten Paperless-Syncs laden."""
        raw = await self._sync.async_load()
        if not raw or not isinstance(raw.get("ergebnis"), dict):
            return None
        zeit = dt_util.parse_datetime(raw["zeit"]) if raw.get("zeit") else None
        return zeit, raw["ergebnis"]

    async def async_sync_merken(
        self, zeit: datetime | None, ergebnis: dict[str, Any]
    ) -> None:
        """Stand des letzten Paperless-Syncs speichern."""
        await self._sync.async_save(
            {"zeit": zeit.isoformat() if zeit else None, "ergebnis": ergebnis}
        )

    @staticmethod
    def vertrag_finden(
        daten: EnergieDaten, sparte: str, jahr: int, gueltig_ab: date | None
    ) -> Vertrag | None:
        kandidaten = [v for v in daten.vertraege if v.sparte == sparte]
        if gueltig_ab is not None:
            return next(
                (v for v in kandidaten if v.vertragsbeginn == gueltig_ab), None
            )
        im_jahr = [v for v in kandidaten if v.vertragsbeginn.year == jahr]
        return max(im_jahr, key=lambda v: v.vertragsbeginn, default=None)

    @staticmethod
    def sortieren(daten: EnergieDaten) -> None:
        daten.vertraege.sort(key=lambda v: (v.vertragsbeginn, v.sparte != "strom"))
        daten.ist_werte.sort(key=lambda i: (i.jahr, i.sparte != "strom"))
