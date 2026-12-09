"""Persistenz der Energie-Auswertung (.storage)."""

from __future__ import annotations

from datetime import date

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .models import EnergieDaten, Vertrag

STORE_VERSION = 1


class EnergieStore:
    """Lädt und speichert EnergieDaten."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}")

    async def async_load(self) -> EnergieDaten:
        raw = await self._store.async_load()
        return EnergieDaten.from_dict(raw or {})

    async def async_save(self, daten: EnergieDaten) -> None:
        await self._store.async_save(daten.to_dict())

    async def async_remove(self) -> None:
        """Store-Datei löschen (Config Entry entfernt)."""
        await self._store.async_remove()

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
