"""Zählerprüfung: Scheinsprünge und stillstehende Zähler als Reparatur-Hinweis."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import DOMAIN, konfig
from .coordinator import zaehler_entitaeten
from .statistik import _TOLERANZ, bereinigte_aenderungen

_LOGGER = logging.getLogger(__name__)

PRUEF_TAGE = 7
STILL_NACH = timedelta(hours=72)
LERNEN_URL = "https://slgfire.github.io/ha-energie-auswertung/faq"
PREFIX = "zaehler_"


def _issue_id(art: str, entity_id: str) -> str:
    return f"{PREFIX}{art}_{entity_id}"


def _zeit(ts: float) -> str:
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).strftime("%d.%m.%Y %H:%M")


def _name(hass: HomeAssistant, entity_id: str) -> str:
    st = hass.states.get(entity_id)
    return st.name if st is not None else entity_id


async def scheinspruenge(
    hass: HomeAssistant, entity_id: str, jetzt: datetime
) -> tuple[list[tuple[float, float, float]], str, datetime | None]:
    """Scheinsprünge der letzten PRUEF_TAGE Tage, Einheit und Ende der letzten Statistikzeile."""
    start = jetzt - timedelta(days=PRUEF_TAGE)

    def _lade():
        meta = get_metadata(hass, statistic_ids={entity_id})
        zeilen = statistics_during_period(
            hass, start, None, {entity_id}, "hour", None, {"change", "state"}
        )
        return meta, zeilen

    meta, zeilen = await get_instance(hass).async_add_executor_job(_lade)
    einheit = (meta.get(entity_id, (None, {}))[1] or {}).get("unit_of_measurement") or ""
    funde: list[tuple[float, float, float]] = []
    reihe = zeilen.get(entity_id, [])
    bereinigte_aenderungen(reihe, _TOLERANZ.get(einheit, 0.5), entity_id, funde)
    ende = (
        dt_util.utc_from_timestamp(reihe[-1]["start"]) + timedelta(hours=1) if reihe else None
    )
    return funde, einheit, ende


def _geraet_meldet(hass: HomeAssistant, entity_id: str, jetzt: datetime) -> bool:
    """Hat eine andere Entität desselben Geräts vor Kurzem einen Wert gemeldet?"""
    reg = er.async_get(hass)
    eintrag = reg.async_get(entity_id)
    if eintrag is None or eintrag.device_id is None:
        return False
    for nachbar in er.async_entries_for_device(reg, eintrag.device_id):
        st = hass.states.get(nachbar.entity_id)
        if (
            nachbar.entity_id != entity_id
            and st is not None
            and st.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            and jetzt - st.last_reported <= STILL_NACH
        ):
            return True
    return False


def still_seit(
    hass: HomeAssistant,
    entity_id: str,
    jetzt: datetime,
    statistik_bis: datetime | None = None,
) -> datetime | None:
    """Zeitpunkt, seit dem der Zähler keine Werte liefert (None = in Ordnung)."""
    st = hass.states.get(entity_id)
    if st is None:
        return None  # Entität fehlt: zeigt HA selbst an
    if st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        # Die Kosten kommen aus der Statistik. Wird sie importiert (z. B. aus dem Portal
        # des Messstellenbetreibers), ist „nicht verfügbar“ bei der Entität kein Fehler.
        seit = statistik_bis or st.last_changed
    else:
        # Manche Geräte melden nur Änderungen: ohne Einspeisung im Winter oder ohne
        # Gasverbrauch im Sommer steht der Wert, obwohl alles in Ordnung ist.
        seit = st.last_reported
        if jetzt - seit > STILL_NACH and _geraet_meldet(hass, entity_id, jetzt):
            return None
    return seit if jetzt - seit > STILL_NACH else None


async def async_zaehler_pruefen(hass: HomeAssistant, entry) -> None:
    """Alle konfigurierten Zähler prüfen und Reparatur-Hinweise anlegen oder löschen."""
    jetzt = dt_util.utcnow()
    aktiv: set[str] = set()
    for entity_id in zaehler_entitaeten(konfig(entry)).values():
        try:
            funde, einheit, statistik_bis = await scheinspruenge(hass, entity_id, jetzt)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Zählerprüfung für %s fehlgeschlagen", entity_id, exc_info=True)
            funde, einheit, statistik_bis = [], "", None
        if funde:
            ts, gemeldet, _echt = funde[-1]
            issue = _issue_id("sprung", entity_id)
            aktiv.add(issue)
            ir.async_create_issue(
                hass,
                DOMAIN,
                issue,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                learn_more_url=LERNEN_URL,
                translation_key="zaehler_sprung",
                translation_placeholders={
                    "zaehler": _name(hass, entity_id),
                    "entity_id": entity_id,
                    "anzahl": str(len(funde)),
                    "zeit": _zeit(ts),
                    "menge": f"{round(gemeldet):,}".replace(",", ".") + f" {einheit}".rstrip(),
                    "tage": str(PRUEF_TAGE),
                },
            )
        seit = still_seit(hass, entity_id, jetzt, statistik_bis)
        if seit is not None:
            issue = _issue_id("still", entity_id)
            aktiv.add(issue)
            ir.async_create_issue(
                hass,
                DOMAIN,
                issue,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="zaehler_still",
                translation_placeholders={
                    "zaehler": _name(hass, entity_id),
                    "entity_id": entity_id,
                    "seit": dt_util.as_local(seit).strftime("%d.%m.%Y %H:%M"),
                },
            )
    zaehler_issues_loeschen(hass, behalten=aktiv)


def zaehler_issues_loeschen(hass: HomeAssistant, behalten: set[str] | None = None) -> None:
    """Zähler-Hinweise löschen, die nicht mehr zutreffen."""
    behalten = behalten or set()
    for domain, issue_id in list(ir.async_get(hass).issues):
        if domain == DOMAIN and issue_id.startswith(PREFIX) and issue_id not in behalten:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
