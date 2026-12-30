"""Monatswerte aus der Recorder-Langzeitstatistik."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .dynamisch import faktor_ct

_LOGGER = logging.getLogger(__name__)

_FAKTOR = {"kWh": 1.0, "Wh": 0.001, "MWh": 1000.0}
# Toleranz für Rundung der Zählerstände, in der Einheit der Statistik
_TOLERANZ = {"kWh": 0.5, "Wh": 500.0, "MWh": 0.0005, "m³": 0.05}
# (entity_id, Jahr, Monat), für die schon gewarnt wurde (nur einmal je Laufzeit)
_GEWARNT: set[tuple[str, int, int]] = set()


async def hat_statistik(hass: HomeAssistant, entity_id: str) -> bool:
    """True, wenn es Statistik-Metadaten mit Summe gibt."""
    meta = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={entity_id})
    )
    eintrag = meta.get(entity_id)
    return bool(eintrag and eintrag[1].get("has_sum"))


async def gas_einheit(hass: HomeAssistant, entity_id: str) -> str:
    """"m3" wenn die Statistik in m³ geführt wird, sonst "kwh"."""
    meta = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={entity_id})
    )
    eintrag = meta.get(entity_id)
    einheit = eintrag[1].get("unit_of_measurement") if eintrag else None
    return "m3" if einheit == "m³" else "kwh"


def bereinigte_aenderungen(
    zeilen: list[dict],
    toleranz: float,
    entity_id: str = "",
    funde: list[tuple[float, float, float]] | None = None,
) -> list[tuple[float, float]]:
    """Stündliche Änderungen ohne Scheinsprünge durch kurz auf 0 fallende Zähler.

    Fällt ein Gesamtzähler (z. B. beim Neustart eines Wechselrichters) kurz auf 0
    und kehrt dann auf seinen alten Stand zurück, wertet HA das als Zählerwechsel
    und zählt den kompletten Zählerstand ein zweites Mal. Erkannt wird das daran,
    dass der Zähler auf seinen alten Stand zurückkehrt, die Statistik aber viel
    mehr Änderung meldet als der Stand gestiegen ist. Echte Zählerwechsel und
    täglich zurückgesetzte Zähler steigen danach langsam und bleiben unberührt.

    Rückgabe: Liste (start_ts, änderung). Gefundene Scheinsprünge hängt die
    Funktion als (start_ts, gemeldete Änderung, echte Änderung) an ``funde`` an.
    """
    ergebnis: list[tuple[float, float]] = []
    vorher: float | None = None  # Stand der vorigen Stunde
    referenz: float | None = None  # letzter Stand vor einem Abfall
    for zeile in zeilen:
        aenderung = zeile.get("change")
        stand = zeile.get("state")
        if aenderung is None:
            continue
        if stand is not None and vorher is not None and referenz is not None:
            echt: float | None = None
            if stand >= vorher - toleranz and aenderung > (stand - vorher) + toleranz:
                # Abfall und Rückkehr innerhalb derselben Stunde
                echt = max(stand - vorher, 0.0)
            elif (
                vorher < referenz - toleranz
                and stand >= referenz - toleranz
                and stand - vorher >= 0.5 * referenz
                and aenderung > (stand - referenz) + toleranz
            ):
                # Zähler war mehrere Stunden unten und springt auf den alten Stand zurück
                echt = max(stand - referenz, 0.0)
            if echt is not None:
                _LOGGER.info(
                    "Scheinsprung in der Statistik von %s um %s ignoriert: %s statt %s",
                    entity_id,
                    dt_util.utc_from_timestamp(zeile["start"]).isoformat(),
                    round(echt, 3),
                    round(aenderung, 3),
                )
                if funde is not None:
                    funde.append((zeile["start"], aenderung, echt))
                aenderung = echt
        ergebnis.append((zeile["start"], aenderung))
        if stand is not None:
            if referenz is None or stand >= referenz - toleranz:
                referenz = stand
            vorher = stand
    return ergebnis


async def stundenwerte(
    hass: HomeAssistant, entity_id: str, jahr: int
) -> tuple[list[tuple[float, datetime, float]], str | None]:
    """Stündlicher Verbrauch (start_ts, lokaler Beginn, Änderung) und die Einheit.

    Ohne Scheinsprünge, siehe ``bereinigte_aenderungen``.
    """
    zone = dt_util.DEFAULT_TIME_ZONE
    start = datetime(jahr, 1, 1, tzinfo=zone)
    ende = datetime(jahr + 1, 1, 1, tzinfo=zone)
    # Einen Tag Vorlauf, damit auch ein Sprung in der ersten Stunde erkannt wird
    vorlauf = start - timedelta(days=1)

    def _lade():
        meta = get_metadata(hass, statistic_ids={entity_id})
        zeilen = statistics_during_period(
            hass,
            dt_util.as_utc(vorlauf),
            dt_util.as_utc(ende),
            {entity_id},
            "hour",
            None,
            {"change", "state"},
        )
        return meta, zeilen

    meta, zeilen = await get_instance(hass).async_add_executor_job(_lade)
    einheit = (meta.get(entity_id, (None, {}))[1] or {}).get("unit_of_measurement")
    toleranz = _TOLERANZ.get(einheit, 0.5)

    stunden: list[tuple[float, datetime, float]] = []
    for start_ts, aenderung in bereinigte_aenderungen(
        zeilen.get(entity_id, []), toleranz, entity_id
    ):
        beginn = dt_util.as_local(dt_util.utc_from_timestamp(start_ts))
        # Vorlauf und die Stunde, die genau am Ende beginnt, gehören nicht dazu
        if beginn.year == jahr:
            stunden.append((start_ts, beginn, aenderung))
    return stunden, einheit


def in_kwh(einheit: str | None) -> float:
    """Faktor von der Einheit der Statistik auf kWh (m³ bleiben m³)."""
    return _FAKTOR.get(einheit, 1.0)


async def hat_preis_statistik(hass: HomeAssistant, entity_id: str) -> bool:
    """True, wenn es eine Langzeitstatistik mit Mittelwerten gibt."""
    meta = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={entity_id})
    )
    eintrag = meta.get(entity_id)
    return bool(eintrag and eintrag[1].get("mean_type"))


async def stundenpreise(hass: HomeAssistant, entity_id: str, jahr: int) -> dict[float, float]:
    """Mittlerer Preis je Stunde in ct/kWh (Beginn der Stunde → Preis)."""
    zone = dt_util.DEFAULT_TIME_ZONE
    start = dt_util.as_utc(datetime(jahr, 1, 1, tzinfo=zone))
    ende = dt_util.as_utc(datetime(jahr + 1, 1, 1, tzinfo=zone))

    def _lade():
        meta = get_metadata(hass, statistic_ids={entity_id})
        zeilen = statistics_during_period(
            hass, start, ende, {entity_id}, "hour", None, {"mean"}
        )
        return meta, zeilen

    meta, zeilen = await get_instance(hass).async_add_executor_job(_lade)
    einheit = (meta.get(entity_id, (None, {}))[1] or {}).get("unit_of_measurement")
    faktor = faktor_ct(einheit)
    return {
        z["start"]: z["mean"] * faktor
        for z in zeilen.get(entity_id, [])
        if z.get("mean") is not None
    }


async def monatswerte(
    hass: HomeAssistant,
    entity_id: str,
    jahr: int,
    umrechnung: Callable[[int, float], float] | None = None,
) -> dict[int, float]:
    """Monatlicher Verbrauch in kWh (Monate ohne Daten fehlen).

    Grundlage sind die Stundenwerte, damit Scheinsprünge erkannt werden können.
    """
    stunden, einheit = await stundenwerte(hass, entity_id, jahr)
    summen: dict[int, float] = {}
    for _start_ts, beginn, aenderung in stunden:
        summen[beginn.month] = summen.get(beginn.month, 0.0) + aenderung

    ergebnis: dict[int, float] = {}
    for monat, aenderung in sorted(summen.items()):
        if einheit == "m³":
            wert = umrechnung(monat, aenderung) if umrechnung else aenderung
        else:
            wert = aenderung * in_kwh(einheit)
        if wert < 0:
            if (entity_id, jahr, monat) not in _GEWARNT:
                _GEWARNT.add((entity_id, jahr, monat))
                _LOGGER.warning(
                    "Negative Monatsänderung für %s (%s-%02d): %s, setze 0",
                    entity_id,
                    jahr,
                    monat,
                    wert,
                )
            wert = 0.0
        ergebnis[monat] = wert
    return ergebnis


async def erstes_jahr(hass: HomeAssistant, entity_id: str, ab_jahr: int) -> int | None:
    """Erstes Jahr (ab ``ab_jahr``) mit einer Monatsänderung > 0, sonst None."""
    start = dt_util.as_utc(datetime(ab_jahr, 1, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))

    def _lade():
        return statistics_during_period(
            hass, start, None, {entity_id}, "month", None, {"change"}
        )

    zeilen = await get_instance(hass).async_add_executor_job(_lade)
    for zeile in zeilen.get(entity_id, []):
        if (zeile.get("change") or 0) > 0:
            return dt_util.as_local(dt_util.utc_from_timestamp(zeile["start"])).year
    return None
