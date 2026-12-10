"""Tests für die Benachrichtigungen."""

from datetime import date, timedelta

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.energie_auswertung.const import (
    CONF_BENACHRICHTIGEN,
    CONF_NETZBEZUG,
    CONF_SPARTEN,
    DOMAIN,
)
from custom_components.energie_auswertung.coordinator import EnergieErgebnis, SparteErgebnis
from custom_components.energie_auswertung.hinweise import faellige_hinweise
from custom_components.energie_auswertung.models import EnergieDaten, Vertrag
from custom_components.energie_auswertung.tarif import Kosten

from .test_statistik import _importiere


def _vertrag(sparte="gas", **kw) -> Vertrag:
    werte = dict(
        id=f"{sparte}-2026",
        sparte=sparte,
        anbieter="Octopus",
        tarif="Fix",
        vertragsbeginn=date(2026, 1, 1),
        vertragsende=date(2026, 12, 31),
        arbeitspreis_ct=10.19,
        grundpreis_eur_monat=12.0,
    )
    werte.update(kw)
    return Vertrag(**werte)


def _erg(heute: date, **kw) -> EnergieErgebnis:
    return EnergieErgebnis(jahr=heute.year, heute=heute, daten=EnergieDaten(), **kw)


def _sparte(vertrag, prognose=0.0, effektiv=None) -> SparteErgebnis:
    k = Kosten(eur=0, kwh=0, tage_ohne_vertrag=0, effektiv_ct=effektiv)
    return SparteErgebnis(vertrag=vertrag, kosten_bisher=k, kosten_prognose=k, kwh_prognose=prognose)


def test_kuendigung_42_und_7_tage_vorher():
    v = _vertrag(kuendigung_bis=date(2026, 11, 30))
    for tage, faellig in ((43, False), (42, True), (8, False), (7, True), (0, False)):
        heute = date(2026, 11, 30) - timedelta(days=tage)
        hinweise = faellige_hinweise(_erg(heute, kuendigung=v))
        assert bool(hinweise) is faellig, tage
    ((titel, text),) = faellige_hinweise(_erg(date(2026, 11, 23), kuendigung=v))
    assert titel == "📅 Kündigungsfrist in 7 Tagen"
    assert text == "Gas-Vertrag Octopus (2026) – spätestens kündigen am 30.11.2026."


def test_bonus_nur_am_ersten():
    offen = [_vertrag(bonus_eur=345.43)]
    assert not faellige_hinweise(_erg(date(2026, 3, 2), bonus_offen=offen))
    ((titel, text),) = faellige_hinweise(_erg(date(2026, 3, 1), bonus_offen=offen))
    assert titel == "💶 Bonus fehlt noch"
    assert "Gas 2026 Octopus (345,43 €)" in text
    assert not faellige_hinweise(_erg(date(2026, 3, 1)))


def test_vertragsvergleich_am_1_juni():
    sparten = {
        "strom": _sparte(_vertrag("strom", anbieter="Aras", tarif="Green"), effektiv=28.94),
        "gas": _sparte(None),
    }
    ((titel, text),) = faellige_hinweise(_erg(date(2026, 6, 1), sparten=sparten))
    assert titel == "⚡🔥 Energieverträge vergleichen"
    assert "Strom Aras – Green (28,94 ct/kWh effektiv)" in text
    assert "Gas" not in text
    assert not faellige_hinweise(_erg(date(2026, 5, 1), sparten=sparten))


def test_abschlag_jede_sparte_ab_maerz_am_15():
    sparten = {
        "gas": _sparte(_vertrag(annahme_kwh=15000), prognose=16800),  # +12 %
        "strom": _sparte(_vertrag("strom", annahme_kwh=2000), prognose=2100),  # +5 %
        "waermepumpe": _sparte(_vertrag("waermepumpe", annahme_kwh=4000), prognose=3000),
    }
    assert not faellige_hinweise(_erg(date(2026, 2, 15), sparten=sparten))
    assert not faellige_hinweise(_erg(date(2026, 3, 14), sparten=sparten))
    hinweise = faellige_hinweise(_erg(date(2026, 3, 15), sparten=sparten))
    assert [t for t, _ in hinweise] == [
        "🔥 Abschlag prüfen (Gas)",
        "♨️ Abschlag prüfen (Wärmepumpe)",
    ]
    assert hinweise[0][1] == "Gas-Hochrechnung 16.800 kWh vs. Vertragsannahme 15.000 kWh (+12,0 %)."
    assert hinweise[1][1].endswith("(−25,0 %).")


async def test_flow_schritt_benachrichtigungen(setup_umgebung):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity="sensor.netz")
    async_mock_service(hass, "notify", "mobile_app_handy")
    async_mock_service(hass, "notify", "persistent_notification")
    fc = hass.config_entries.flow.async_configure
    res = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: "sensor.netz"})
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    assert res["step_id"] == "benachrichtigungen"
    feld = next(iter(res["data_schema"].schema))
    optionen = res["data_schema"].schema[feld].config["options"]
    assert optionen == ["mobile_app_handy"]
    res = await fc(res["flow_id"], {CONF_BENACHRICHTIGEN: ["mobile_app_handy"]})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_BENACHRICHTIGEN] == ["mobile_app_handy"]


async def test_options_ohne_dienste_behalten_auswahl(setup_umgebung):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity="sensor.netz")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz",
              CONF_BENACHRICHTIGEN: ["mobile_app_weg"]},
    )
    entry.add_to_hass(hass)
    fc = hass.config_entries.options.async_configure
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: "sensor.netz"})
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_BENACHRICHTIGEN] == ["mobile_app_weg"]


async def test_um_9_uhr_wird_gesendet(setup_umgebung, freezer):
    hass = setup_umgebung
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-01 07:59:50+00:00")  # 08:59:50 Berlin, Monatserster
    aufrufe = async_mock_service(hass, "notify", "mobile_app_handy")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz",
              CONF_BENACHRICHTIGEN: ["mobile_app_handy", "mobile_app_fehlt"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.coordinator.data.bonus_offen = [_vertrag(bonus_eur=50)]
    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(aufrufe) == 1
    assert aufrufe[0].data["title"] == "💶 Bonus fehlt noch"
