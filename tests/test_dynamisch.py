"""Tests für dynamische Tarife (erfundene Werte)."""

from datetime import date, datetime, timedelta

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energie_auswertung.const import CONF_NETZBEZUG, CONF_SPARTEN, DOMAIN
from custom_components.energie_auswertung.dynamisch import (
    durchschnitt_ct,
    faktor_ct,
    tageskosten,
)
from custom_components.energie_auswertung.models import EnergieDaten
from custom_components.energie_auswertung.tarif import kosten_zeitraum, prognose

from .test_sensor import NETZ, _einrichten, _st, _v, umgebung  # noqa: F401

PREIS = "sensor.boersenpreis"
STROM = {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}
DYN = _v("dyn", "2026-01-01", "2026-03-15", ap=0, gp=10, preis_sensor=PREIS)
FEST = _v("fest", "2026-03-16", "2026-12-31", ap=30, gp=10)


@pytest.mark.parametrize(
    ("einheit", "faktor"),
    [("EUR/kWh", 100), ("€/kWh", 100), ("ct/kWh", 1), ("Cent/kWh", 1), ("EUR/MWh", 0.1),
     ("€/Wh", 100000), (None, 100)],
)
def test_faktor(einheit, faktor):
    assert faktor_ct(einheit) == pytest.approx(faktor)


def _stunden(von: date, tage: int, kwh=1.0):
    """24 Stunden je Tag; Zeitstempel fortlaufend."""
    return [(d * 86400.0 + h * 3600, von + timedelta(days=d), kwh)
            for d in range(tage) for h in range(24)]


def test_tageskosten_luecken():
    std = _stunden(date(2026, 1, 1), 59)  # Januar und Februar
    # Januar: 20 ct, eine Stunde fehlt; Februar: gar keine Preise
    preise = {ts: 20.0 for ts, tag, _k in std if tag.month == 1}
    del preise[std[5][0]]
    tage, ohne = tageskosten(std, {PREIS: preise}, [DYN], "strom")
    assert ohne == 1 + 28 * 24
    assert tage[date(2026, 1, 1)] == pytest.approx((24.0, 4.8))
    assert date(2026, 2, 1) not in tage


def test_wechsel_mitten_im_monat():
    """Dynamisch bis 15.03., danach fest: jede Hälfte mit ihrem eigenen Verbrauch."""
    std = _stunden(date(2026, 3, 1), 15, kwh=2.0) + [
        (1e7 + n, tag, kwh) for n, (_t, tag, kwh) in enumerate(_stunden(date(2026, 3, 16), 16))
    ]
    preise = {ts: (10.0 if ts % 86400 < 43200 else 30.0) for ts, _d, _k in std}
    tage, ohne = tageskosten(std, {PREIS: preise}, [DYN, FEST], "strom")
    assert ohne == 0 and max(tage) == date(2026, 3, 15)
    k = kosten_zeitraum({3: 720 + 384}, [DYN, FEST], "strom", 2026, date(2026, 3, 31), tage)
    # 720 kWh zu im Mittel 20 ct, 384 kWh zu 30 ct, Grundpreis Jan–März
    assert k.eur == pytest.approx(720 * 0.20 + 384 * 0.30 + 30, abs=0.01)
    assert k.kwh == 1104


def test_prognose_rest_zum_durchschnitt():
    v = _v("d", "2026-01-01", "2026-12-31", ap=25, gp=0, preis_sensor=PREIS)
    tage = {date(2026, 1, t): (10.0, 1.0) for t in range(1, 32)}
    for jetzt in (datetime(2026, 1, 31, 12), datetime(2026, 2, 1, 0)):
        k, kwh = prognose({1: 310.0}, [v], "strom", 2026, jetzt, [1 / 12] * 12, tage)
        assert k.eur == pytest.approx(31.0 + (k.kwh - 310) * 0.25, abs=0.01)
        assert k.kwh == pytest.approx(kwh, abs=1)


def test_durchschnitt_nach_verbrauch():
    tag = date(2026, 1, 1)
    std = [(0.0, tag, 1.0), (1.0, tag, 3.0), (2.0, tag, 5.0)]
    assert durchschnitt_ct(std, {0.0: 10.0, 1.0: 30.0}, tag, tag) == 25.0
    assert durchschnitt_ct([], {0.0: 10.0, 1.0: 30.0}, tag, tag) == 20.0
    assert durchschnitt_ct(std, {}, tag, tag) is None


def _meta(sid, einheit, mittel):
    return {
        "mean_type": StatisticMeanType.ARITHMETIC if mittel else StatisticMeanType.NONE,
        "has_sum": not mittel, "name": None, "source": "recorder", "statistic_id": sid,
        "unit_class": None, "unit_of_measurement": einheit,
    }


async def _daten(hass, bis: datetime, ohne=()):
    """1 kWh je Stunde ab 01.01.2026; Preis nach lokaler Uhrzeit 0,20 oder 0,40 €."""
    start = dt_util.as_utc(datetime(2026, 1, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    zaehler = [{"start": start - timedelta(hours=1), "state": 0.0, "sum": 0.0}]
    preise, n, t = [], 0, start
    while t < bis:
        n += 1
        zaehler.append({"start": t, "state": float(n), "sum": float(n)})
        lokal = dt_util.as_local(t)
        if lokal.date() not in ohne:
            p = 0.2 if lokal.hour < 12 else 0.4
            preise.append({"start": t, "mean": p, "min": p, "max": p})
        t += timedelta(hours=1)
    async_import_statistics(hass, _meta(NETZ, "kWh", False), zaehler)
    async_import_statistics(hass, _meta(PREIS, "EUR/kWh", True), preise)
    await async_wait_recording_done(hass)


async def test_sensoren_dynamisch_dann_fest(umgebung):  # noqa: F811
    hass = umgebung
    await _daten(hass, dt_util.utcnow(), ohne={date(2026, 2, 3)})
    entry = await _einrichten(hass, STROM, EnergieDaten(vertraege=[DYN, FEST]))
    st = _st(hass, entry, "strom_kosten_jahr_bisher")
    # 74 Tage à 24 kWh zu 30 ct im Mittel; ab 16.03. fest 30 ct, Sommerzeit: −1 Stunde
    stunden = 180 * 24 - 1 + 12
    assert float(st.state) == pytest.approx(stunden * 0.30 + 5 * 10 + 10, abs=0.02)
    assert st.attributes["stunden_ohne_preis"] == 24
    alle = {v["id"]: v for v in _st(hass, entry, "vertraege").attributes["vertraege"]}
    assert alle["dyn"]["durchschnitt_ct"] == 30.0 and alle["dyn"]["arbeitspreis_ct"] == 0
    assert "durchschnitt_ct" not in alle["fest"]
    assert float(_st(hass, entry, "strom_preis_aktuell").state) == 0.3


async def test_preis_aktuell_folgt_dem_sensor(umgebung):  # noqa: F811
    hass = umgebung
    await _daten(hass, dt_util.utcnow())
    v = _v("d", "2026-01-01", "2026-12-31", ap=0, gp=10, abschlag_eur_monat=250,
           preis_sensor=PREIS)
    hass.states.async_set(PREIS, "0.2512", {"unit_of_measurement": "EUR/kWh"})
    entry = await _einrichten(hass, STROM, EnergieDaten(vertraege=[v]))
    assert float(_st(hass, entry, "strom_preis_aktuell").state) == 0.2512
    hass.states.async_set(PREIS, "-1.5", {"unit_of_measurement": "ct/kWh"})
    await hass.async_block_till_done()
    assert float(_st(hass, entry, "strom_preis_aktuell").state) == -0.015
    hass.states.async_set(PREIS, "unavailable")
    await hass.async_block_till_done()
    assert _st(hass, entry, "strom_preis_aktuell").state == "unknown"
    # Vorhersage rechnet mit dem Durchschnittspreis
    a = _st(hass, entry, "strom_abschlag_saldo").attributes
    assert a["kosten_eur"] == pytest.approx(8760 * 0.30 + 120, rel=0.01)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_ohne_dynamischen_vertrag_keine_zusatzabfrage(umgebung, monkeypatch):  # noqa: F811
    hass = umgebung

    async def _verboten(*_a):
        raise AssertionError("Preisabfrage ohne dynamischen Vertrag")

    monkeypatch.setattr(
        "custom_components.energie_auswertung.coordinator.stundenpreise", _verboten
    )
    monkeypatch.setattr(
        "custom_components.energie_auswertung.coordinator.stundenwerte", _verboten
    )
    await _daten(hass, dt_util.utcnow())
    entry = await _einrichten(hass, STROM, EnergieDaten(vertraege=[FEST]))
    st = _st(hass, entry, "strom_kosten_jahr_bisher")
    assert st.state != "unavailable" and "stunden_ohne_preis" not in st.attributes


async def test_aktion_eintragen_und_zurueck(umgebung):  # noqa: F811
    hass = umgebung
    await _daten(hass, dt_util.utcnow())
    entry = await _einrichten(hass, STROM)

    async def rufe(**kw):
        return await hass.services.async_call(
            DOMAIN, "vertrag_eintragen", {"jahr": 2026, "sparte": "strom", **kw},
            blocking=True, return_response=True)

    async def vertrag():
        return (await entry.runtime_data.store.async_load()).vertraege[0]

    neu = {"anbieter": "Dyn", "grundpreis_eur_monat": 10}
    # NETZ hat nur eine Summe, keine Mittelwerte
    for sensor in (NETZ, "sensor.gibt_es_nicht"):
        with pytest.raises(ServiceValidationError) as e:
            await rufe(**neu, preis_sensor=sensor)
        assert e.value.translation_key == "preis_sensor_ohne_statistik"
    await rufe(**neu, preis_sensor=PREIS)  # Arbeitspreis nicht nötig
    assert (await vertrag()).preis_sensor == PREIS
    await rufe(abschlag_eur_monat=90)  # andere Felder lassen den Sensor stehen
    assert (await vertrag()).preis_sensor == PREIS
    with pytest.raises(ServiceValidationError) as e:
        await rufe(preis_sensor="")
    assert e.value.translation_key == "pflichtfeld_fest"
    await rufe(preis_sensor="", arbeitspreis_ct=28)
    v = await vertrag()
    assert v.preis_sensor is None and v.arbeitspreis_ct == 28
