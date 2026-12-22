"""Kalender mit Kündigungsfristen und Vertragsenden."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import EnergieConfigEntry
from .const import DOMAIN
from .coordinator import EnergieCoordinator
from .hinweise import NAME, NAME_EN
from .models import Vertrag

PARALLEL_UPDATES = 0


def termine(vertraege: list[Vertrag], en: bool = False) -> list[CalendarEvent]:
    """Ganztägige Termine aller Verträge, nach Datum sortiert."""
    aus: list[CalendarEvent] = []

    def neu(v: Vertrag, art: str, tag: date, titel: str) -> None:
        sparte = (NAME_EN if en else NAME).get(v.sparte, v.sparte)
        aus.append(
            CalendarEvent(
                start=tag,
                end=tag + timedelta(days=1),
                summary=f"{sparte}: {titel} ({v.anbieter})",
                description=v.tarif,
                uid=f"{v.id}_{art}",
            )
        )

    for v in vertraege:
        if v.kuendigung_bis and not v.gekuendigt:
            neu(v, "frist", v.kuendigung_bis, "cancel by today" if en else "Kündigungsfrist")
        neu(v, "ende", v.vertragsende, "contract ends" if en else "Vertragsende")
    return sorted(aus, key=lambda e: e.start)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Kalender anlegen."""
    async_add_entities([FristenKalender(entry.runtime_data.coordinator)])


class FristenKalender(CoordinatorEntity[EnergieCoordinator], CalendarEntity):
    """Nur lesbarer Kalender, gespeist aus den eingetragenen Verträgen."""

    _attr_has_entity_name = True
    _attr_translation_key = "fristen"

    def __init__(self, coordinator: EnergieCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_fristen"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Energie-Auswertung",
            entry_type=DeviceEntryType.SERVICE,
        )

    def _termine(self) -> list[CalendarEvent]:
        en = not str(self.hass.config.language or "de").lower().startswith("de")
        return termine(self.coordinator.data.daten.vertraege, en)

    @property
    def event(self) -> CalendarEvent | None:
        """Laufender oder nächster Termin."""
        heute = dt_util.now().date()
        return next((e for e in self._termine() if e.end > heute), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Termine im Zeitraum."""
        return [
            e
            for e in self._termine()
            if e.start_datetime_local < end_date and e.end_datetime_local > start_date
        ]
