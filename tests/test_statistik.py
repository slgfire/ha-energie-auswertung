"""Tests für Monatswerte aus der Langzeitstatistik."""

import logging
from datetime import datetime, timedelta

from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energie_auswertung.statistik import (
    hat_statistik,
    monatswerte,
)

ENTITY = "sensor.test_energie"


def _dt(jahr, monat, tag, stunde=0):
    return dt_util.as_utc(datetime(jahr, monat, tag, stunde, tzinfo=dt_util.DEFAULT_TIME_ZONE))


async def _importiere(hass, summen, einheit="kWh", entity=ENTITY, basis=(2024, 12, 31, 23)):
    """summen: {(jahr, monat): kumulierte Summe am letzten Stunden-Slot des Monats}.

    ``basis``: Zeitpunkt (Jahr, Monat, Tag, Stunde) des Startwerts 0.
    """
    daten = [{"start": _dt(*basis), "sum": 0.0, "state": 0.0}]
    for (jahr, monat), summe in summen.items():
        ende = _dt(jahr + (monat == 12), monat % 12 + 1, 1)
        letzter = dt_util.as_utc(ende - timedelta(hours=1))
        daten.append({"start": letzter, "sum": summe, "state": summe})
    meta = {
        "mean_type": StatisticMeanType.NONE,
        "has_sum": True,
        "name": None,
        "source": "recorder",
        "statistic_id": entity,
        "unit_class": None,
        "unit_of_measurement": einheit,
    }
    async_import_statistics(hass, meta, daten)
    await async_wait_recording_done(hass)


async def test_monatswerte_kwh(recorder_mock, hass):
    await _importiere(hass, {(2025, 1): 100.0, (2025, 2): 180.0})
    assert await monatswerte(hass, ENTITY, 2025) == {1: 100.0, 2: 80.0}


async def test_wh_wird_umgerechnet(recorder_mock, hass):
    await _importiere(hass, {(2025, 1): 100000.0, (2025, 2): 180000.0}, einheit="Wh")
    assert await monatswerte(hass, ENTITY, 2025) == {1: 100.0, 2: 80.0}


async def test_negativer_monat_wird_null_mit_warnung(recorder_mock, hass, caplog):
    await _importiere(hass, {(2025, 1): 100.0, (2025, 2): 90.0})
    from custom_components.energie_auswertung import statistik

    statistik._GEWARNT.clear()
    with caplog.at_level(logging.WARNING):
        werte = await monatswerte(hass, ENTITY, 2025)
    assert werte == {1: 100.0, 2: 0.0}
    assert ENTITY in caplog.text
    assert "2025" in caplog.text


async def test_m3_umrechnung(recorder_mock, hass):
    await _importiere(hass, {(2025, 1): 10.0}, einheit="m³", entity="sensor.gas")
    werte = await monatswerte(
        hass, "sensor.gas", 2025, lambda m, x: x * 11.2 * 0.95
    )
    assert werte[1] == 106.4 or abs(werte[1] - 106.4) < 1e-9


async def test_hat_statistik(recorder_mock, hass):
    await _importiere(hass, {(2025, 1): 1.0})
    assert await hat_statistik(hass, ENTITY) is True


async def test_hat_statistik_false_ohne_metadaten(recorder_mock, hass):
    assert await hat_statistik(hass, "sensor.gibt_es_nicht") is False


async def test_folgejahr_januar_landet_nicht_im_vorjahr(recorder_mock, hass):
    await _importiere(hass, {(2025, 1): 100.0, (2026, 1): 130.0})
    assert await monatswerte(hass, ENTITY, 2025) == {1: 100.0}
    assert await monatswerte(hass, ENTITY, 2026) == {1: 30.0}



async def test_negativer_monat_nur_einmal_gewarnt(recorder_mock, hass, caplog):
    from custom_components.energie_auswertung import statistik

    statistik._GEWARNT.clear()
    await _importiere(hass, {(2025, 1): 100.0, (2025, 2): 90.0})
    with caplog.at_level(logging.WARNING):
        await monatswerte(hass, ENTITY, 2025)
        await monatswerte(hass, ENTITY, 2025)
    assert caplog.text.count("Negative Monatsänderung") == 1


async def test_europe_berlin_januar_beginnt_31_12_23_uhr_utc(recorder_mock, hass):
    from homeassistant.components.recorder.statistics import statistics_during_period

    await hass.config.async_set_time_zone("Europe/Berlin")
    await _importiere(hass, {(2025, 1): 100.0, (2025, 2): 180.0, (2025, 12): 400.0})
    zeilen = await recorder_mock.async_add_executor_job(
        statistics_during_period, hass, _dt(2025, 1, 1), _dt(2026, 1, 1), {ENTITY},
        "month", None, {"change"})
    erste = zeilen[ENTITY][0]
    assert dt_util.utc_from_timestamp(erste["start"]).isoformat() == "2024-12-31T23:00:00+00:00"
    werte = await monatswerte(hass, ENTITY, 2025)
    assert werte[1] == 100.0 and werte[2] == 80.0 and werte[12] == 220.0
    assert 0 not in werte and set(werte) <= set(range(1, 13))


# --- Scheinsprünge (Zähler fällt kurz auf 0 und kehrt zurück) ---

from custom_components.energie_auswertung.statistik import bereinigte_aenderungen


def _z(stunden):
    """stunden: Liste (stand, änderung) -> Recorder-Zeilen im Stundenabstand."""
    return [{"start": 3600.0 * i, "state": s, "change": c} for i, (s, c) in enumerate(stunden)]


def _werte(zeilen):
    return [round(c, 3) for _, c in bereinigte_aenderungen(zeilen, 0.5)]


def test_normaler_verlauf_bleibt_unveraendert():
    assert _werte(_z([(100, 1), (101, 1), (103.5, 2.5)])) == [1, 1, 2.5]


def test_abfall_und_rueckkehr_in_einer_stunde():
    # Deye: 2717.2 -> kurz 0 -> 2717.6, HA zählt 2717.6 statt 0.4
    assert _werte(_z([(2717.0, 0.2), (2717.2, 0.2), (2717.6, 2717.6), (2718.0, 0.4)])) == [
        0.2, 0.2, 0.4, 0.4]


def test_abfall_ueber_mehrere_stunden():
    # Stand 0 für zwei Stunden, dann zurück auf den alten Stand
    assert _werte(_z([(500.0, 1), (0.0, 0), (0.0, 0), (500.3, 500.3), (501.0, 0.7)])) == [
        1, 0, 0, 0.3, 0.7]


def test_echter_zaehlerwechsel_bleibt():
    # Neuer Zähler startet bei 0 und steigt langsam
    assert _werte(_z([(900.0, 1), (0.5, 0.5), (1.5, 1), (2.0, 0.5)])) == [1, 0.5, 1, 0.5]


def test_taeglich_zurueckgesetzter_zaehler_bleibt():
    tag1 = [(2.0, 2), (6.0, 4), (10.0, 4)]
    tag2 = [(0.3, 0.3), (4.0, 3.7), (9.4, 5.4), (10.2, 0.8), (12.0, 1.8)]
    assert _werte(_z(tag1 + tag2)) == [2, 4, 4, 0.3, 3.7, 5.4, 0.8, 1.8]


def test_grosser_echter_verbrauch_bleibt():
    # Hoher Verbrauch, der zum Zählerstand passt, ist kein Scheinsprung
    assert _werte(_z([(100.0, 1), (130.0, 30), (131.0, 1)])) == [1, 30, 1]


async def test_monatswerte_ignorieren_scheinsprung(recorder_mock, hass):
    basis = _dt(2025, 1, 10, 5)
    daten = [
        {"start": _dt(2024, 12, 31, 23), "sum": 0.0, "state": 1000.0},
        {"start": basis, "sum": 5.0, "state": 1005.0},
        # Stunde mit Abfall auf 0 und Rückkehr: HA addiert den vollen Stand
        {"start": basis + timedelta(hours=1), "sum": 1010.4, "state": 1005.4},
        {"start": basis + timedelta(hours=2), "sum": 1011.4, "state": 1006.4},
    ]
    meta = {
        "mean_type": StatisticMeanType.NONE,
        "has_sum": True,
        "name": None,
        "source": "recorder",
        "statistic_id": ENTITY,
        "unit_class": None,
        "unit_of_measurement": "kWh",
    }
    async_import_statistics(hass, meta, daten)
    await async_wait_recording_done(hass)
    werte = await monatswerte(hass, ENTITY, 2025)
    assert round(werte[1], 3) == 6.4
