"""Tests für Coordinator und Sensoren (erfundene Werte)."""

from datetime import date

import pytest
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_BRENNWERT,
    CONF_EINSPEISUNG,
    CONF_GAS,
    CONF_GAS_EINHEIT,
    CONF_NETZBEZUG,
    CONF_PV,
    CONF_SPARTEN,
    CONF_WP,
    CONF_WP_ART,
    CONF_ZUSTANDSZAHL,
    DOMAIN,
)
from custom_components.energie_auswertung.models import EnergieDaten, Vertrag
from custom_components.energie_auswertung.store import EnergieStore

from .test_statistik import _importiere

NETZ = "sensor.netz"
EINSP = "sensor.einspeisung"
PV = "sensor.pv"
WP = "sensor.wp"
GAS = "sensor.gas"


def _v(id_, beginn, ende, ap=30.0, gp=12.0, bonus=0.0, sparte="strom", **kw):
    return Vertrag(
        id=id_,
        sparte=sparte,
        anbieter=kw.pop("anbieter", "Test Energie"),
        tarif=kw.pop("tarif", "Basis"),
        vertragsbeginn=date.fromisoformat(beginn),
        vertragsende=date.fromisoformat(ende),
        arbeitspreis_ct=ap,
        grundpreis_eur_monat=gp,
        bonus_eur=bonus,
        **kw,
    )


def _monate(wert, bis=6, jahr=2026):
    """Kumulierte Summen Jan..bis mit konstantem Monatsverbrauch."""
    return {(jahr, m): wert * m for m in range(1, bis + 1)}


@pytest.fixture
async def umgebung(setup_umgebung, freezer):
    hass = setup_umgebung
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-06-30 10:00:00+00:00")  # 12:00 Berlin
    return hass


async def _einrichten(hass, data, daten: EnergieDaten | None = None):
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    # Standardmäßig ausgeblendet; für die Tests vorab aktiviert anlegen
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_strom_vertrag_aktuell", config_entry=entry
    )
    if daten is not None:
        await EnergieStore(hass, entry.entry_id).async_save(daten)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_vertrag_aktuell_ausgeblendet_und_diagnose(setup_umgebung):
    from homeassistant.const import EntityCategory
    from homeassistant.helpers.entity_registry import RegistryEntryDisabler

    hass = setup_umgebung
    await _importiere(hass, {(2026, 1): 100.0}, entity="sensor.netz")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reg = er.async_get(hass)
    eintrag = reg.async_get(_eid(hass, entry, "strom_vertrag_aktuell"))
    assert eintrag.disabled_by is RegistryEntryDisabler.INTEGRATION
    for key in ("vertraege", "jahreswerte"):
        assert reg.async_get(_eid(hass, entry, key)).entity_category is EntityCategory.DIAGNOSTIC
    assert reg.async_get(_eid(hass, entry, "strom_preis_aktuell")).entity_category is None


def _eid(hass, entry, key):
    return er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{key}"
    )


def _st(hass, entry, key):
    eid = _eid(hass, entry, key)
    assert eid is not None, key
    return hass.states.get(eid)


JAHRESVERTRAG = _v("a", "2026-01-01", "2026-12-31", bonus=120)


async def test_sensoren_nur_fuer_gewaehlte_sparten(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([JAHRESVERTRAG])
    )
    ids = {
        e.unique_id.removeprefix(f"{entry.entry_id}_")
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert "strom_kosten_jahr_bisher" in ids
    assert {"vertraege", "jahreswerte", "kuendigung_naechste", "bonus_offen"} <= ids
    assert not [i for i in ids if i.startswith(("gas_", "waermepumpe_", "pv_", "paperless"))]


async def test_kosten_bisher_wert(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([JAHRESVERTRAG])
    )
    st = _st(hass, entry, "strom_kosten_jahr_bisher")
    assert st.state == "192.49"
    assert st.attributes["tage_ohne_vertrag"] == 0
    assert st.attributes["device_class"] == "monetary"
    assert _st(hass, entry, "strom_vertrag_aktuell").state == "Test Energie – Basis"
    preis = _st(hass, entry, "strom_preis_aktuell")
    assert float(preis.state) == 0.3
    assert preis.attributes["grundpreis_eur_monat"] == 12.0
    assert float(_st(hass, entry, "strom_effektivpreis_jahr").state) == round(
        192.49 / 600 * 100, 2
    )
    prognose = _st(hass, entry, "strom_kosten_jahr_prognose")
    assert prognose.attributes["verbrauch_prognose_kwh"] > 600


async def test_preis_aktuell_unavailable_ohne_vertrag(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass,
        {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ},
        EnergieDaten([_v("a", "2026-01-01", "2026-05-31")]),
    )
    assert _st(hass, entry, "strom_preis_aktuell").state == "unavailable"
    assert _st(hass, entry, "strom_vertrag_aktuell").state == "kein Vertrag"
    kosten = _st(hass, entry, "strom_kosten_jahr_bisher")
    assert kosten.state != "unavailable"
    assert kosten.attributes["tage_ohne_vertrag"] == 30


async def test_vertraege_attribut_ohne_malo(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    v = _v(
        "a",
        "2026-01-01",
        "2026-12-31",
        malo_id="DE0000TESTMALO",
        zaehler="Z-TEST-1",
        kuendigung_bis=date(2026, 9, 30),
        bonus=50,
    )
    alt = _v("b", "2025-01-01", "2025-12-31", malo_id="DE0000TESTMALO", bonus=40)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([alt, v])
    )
    st = _st(hass, entry, "vertraege")
    assert st.state == "2"
    assert all("malo_id" not in x and "zaehler" not in x for x in st.attributes["vertraege"])
    assert st.attributes["zaehler_entitaeten"] == {"netzbezug": NETZ}
    assert st.attributes["ist_werte"] == []
    for s in hass.states.async_all("sensor"):
        assert "DE0000TESTMALO" not in str(s.attributes)
        assert "Z-TEST-1" not in str(s.attributes)
    k = _st(hass, entry, "kuendigung_naechste")
    assert k.state == "2026-09-30"
    assert k.attributes["tage"] == 92
    assert "malo_id" not in k.attributes["vertrag"]
    assert _st(hass, entry, "bonus_offen").state == "1"


async def test_wp_zwischenzaehler_anteil(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    await _importiere(hass, _monate(50.0), entity=PV)
    await _importiere(hass, _monate(20.0), entity=EINSP)
    await _importiere(hass, _monate(39.0), entity=WP)
    entry = await _einrichten(
        hass,
        {
            CONF_SPARTEN: ["strom", "pv", "waermepumpe"],
            CONF_NETZBEZUG: NETZ,
            CONF_EINSPEISUNG: EINSP,
            CONF_PV: PV,
            CONF_WP: WP,
            CONF_WP_ART: "zwischenzaehler",
        },
        EnergieDaten([JAHRESVERTRAG]),
    )
    # 234 kWh WP / (600 Netz + 300 PV − 120 Einspeisung) = 30 %
    st = _st(hass, entry, "waermepumpe_anteil_stromkosten")
    assert st.state == str(round(192.49 * 0.3, 2))
    assert st.attributes["anteil_prozent"] == 30.0
    assert _eid(hass, entry, "waermepumpe_kosten_jahr_bisher") is None
    assert _st(hass, entry, "pv_eigenverbrauchsquote_jahr").state == "60.0"


async def test_neu_laden_nach_store_aenderung(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([])
    )
    assert _st(hass, entry, "strom_preis_aktuell").state == "unavailable"
    runtime = entry.runtime_data
    daten = await runtime.store.async_load()
    daten.vertraege.append(JAHRESVERTRAG)
    await runtime.store.async_save(daten)
    await runtime.coordinator.async_neu_laden()
    await hass.async_block_till_done()
    assert _st(hass, entry, "strom_kosten_jahr_bisher").state == "192.49"
    assert _st(hass, entry, "vertraege").state == "1"


async def test_gas_m3_nutzt_brennwert_des_vertrags(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    await _importiere(hass, _monate(10.0), einheit="m³", entity=GAS)
    g1 = _v("g1", "2026-01-01", "2026-03-31", ap=10.0, gp=0, sparte="gas",
            brennwert=10.0, zustandszahl=1.0)
    g2 = _v("g2", "2026-04-01", "2026-12-31", ap=10.0, gp=0, sparte="gas")
    entry = await _einrichten(
        hass,
        {
            CONF_SPARTEN: ["strom", "gas"],
            CONF_NETZBEZUG: NETZ,
            CONF_GAS: GAS,
            CONF_GAS_EINHEIT: "m3",
            CONF_BRENNWERT: 11.0,
            CONF_ZUSTANDSZAHL: 1.0,
        },
        EnergieDaten([JAHRESVERTRAG, g1, g2]),
    )
    # 3 × 10 m³ × 10 + 3 × 10 m³ × 11 = 630 kWh à 10 ct
    assert _st(hass, entry, "gas_kosten_jahr_bisher").state == "63.0"
    jahre = _st(hass, entry, "jahreswerte").attributes["jahre"]
    assert jahre["2026"]["gas"]["kwh"] == 630


async def test_jahreswerte_mit_seed_und_bis_heute(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    alt = _v("alt", "2024-01-01", "2024-12-31", ap=10.0, gp=10.0, anbieter="Alt AG")
    daten = EnergieDaten([alt, JAHRESVERTRAG], jahreswerte={2024: {"netzbezug": 3660}})
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, daten
    )
    st = _st(hass, entry, "jahreswerte")
    jahre = st.attributes["jahre"]
    assert set(jahre) == {"2024", "2025", "2026"}
    assert st.state == "3"
    # laufendes Jahr nur bis heute (Grundpreis nicht fürs ganze Jahr)
    assert jahre["2026"]["strom"]["eur"] == 192.49
    assert jahre["2026"]["netzbezug_kwh"] == 600
    # Vorjahr ohne Statistik → Seed gleichmäßig verteilt
    assert jahre["2024"]["strom"]["kwh"] == pytest.approx(3660)
    assert jahre["2024"]["strom"]["eur"] == pytest.approx(366 + 120, abs=0.01)
    assert jahre["2024"]["strom"]["anbieter"] == "Alt AG"
    assert jahre["2024"]["netzbezug_kwh"] == pytest.approx(3660)


def test_grosse_attribute_nicht_im_recorder():
    from custom_components.energie_auswertung.sensor import EnergieSensor

    ausgeschlossen = EnergieSensor._Entity__combined_unrecorded_attributes
    assert {"vertraege", "ist_werte", "jahre", "liste", "paperless_url",
            "unvollstaendig", "eeg_abrechnungen"} <= ausgeschlossen


async def test_seed_gewinnt_bei_teilstatistik(umgebung):
    hass = umgebung
    summen = {(2024, m): 100.0 * (m - 8) for m in range(9, 13)}  # nur Sep–Dez
    summen |= {(2026, m): 400.0 + 100.0 * m for m in range(1, 7)}
    await _importiere(hass, summen, entity=NETZ, basis=(2024, 8, 31, 23))
    daten = EnergieDaten([JAHRESVERTRAG], jahreswerte={2024: {"netzbezug": 3660}})
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, daten
    )
    jahre = _st(hass, entry, "jahreswerte").attributes["jahre"]
    assert jahre["2024"]["netzbezug_kwh"] == pytest.approx(3660)
    assert jahre["2024"]["strom"]["kwh"] == pytest.approx(3660)
    assert jahre["2026"]["strom"]["eur"] == 192.49


async def test_vorjahr_nur_vertrag_ohne_daten(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    alt = _v("alt", "2025-01-01", "2025-12-31", anbieter="Alt AG")
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([alt, JAHRESVERTRAG])
    )
    jahre = _st(hass, entry, "jahreswerte").attributes["jahre"]
    assert jahre["2025"]["strom"] == {
        "kwh": None,
        "eur": None,
        "effektiv_ct": None,
        "quelle": "keine_daten",
        "anbieter": "Alt AG",
    }
    assert jahre["2026"]["strom"]["quelle"] == "berechnet"


async def test_amortisation_neuinstallation_nutzt_laufendes_jahr(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    await _importiere(hass, _monate(50.0), entity=PV)
    daten = EnergieDaten([_v("a", "2025-01-01", "2026-12-31")])
    daten.pv.investition_eur = 5000.0
    entry = await _einrichten(
        hass,
        {CONF_SPARTEN: ["strom", "pv"], CONF_NETZBEZUG: NETZ, CONF_PV: PV},
        daten,
    )
    amort = _st(hass, entry, "pv_amortisation").attributes
    assert [j["jahr"] for j in amort["jahre"]] == [2026]
    assert amort["rest_jahre"] is not None



async def test_amortisation_eeg_abrechnungen_attribut(umgebung):
    from datetime import date

    from custom_components.energie_auswertung.models import EegAbrechnung

    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    await _importiere(hass, _monate(50.0), entity=PV)
    daten = EnergieDaten([_v("a", "2025-01-01", "2026-12-31")])
    daten.pv.investition_eur = 5000.0
    daten.pv.inbetriebnahme = date(2024, 11, 28)
    daten.pv.eeg_abrechnungen = [
        EegAbrechnung(date(2025, 1, 1), date(2025, 12, 31), 1234, 98.76, 42),
        EegAbrechnung(None, date(2026, 12, 31), 10, 1.5),
    ]
    entry = await _einrichten(
        hass,
        {CONF_SPARTEN: ["strom", "pv"], CONF_NETZBEZUG: NETZ, CONF_PV: PV},
        daten,
    )
    attrs = _st(hass, entry, "pv_amortisation").attributes
    assert attrs["inbetriebnahme"] == "2024-11-28"
    eeg = attrs["eeg_abrechnungen"]
    assert eeg == [
        {"von": "2025-01-01", "bis": "2025-12-31", "einspeisung_kwh": 1234,
         "verguetung_eur": 98.76, "paperless_doc_id": 42},
        {"von": None, "bis": "2026-12-31", "einspeisung_kwh": 10,
         "verguetung_eur": 1.5, "paperless_doc_id": None},
    ]


async def test_monatswerte_fuer_diagramme(umgebung):
    """Bereinigte Monatswerte (laufendes und Vorjahr) für die Monatsdiagramme."""
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([JAHRESVERTRAG])
    )
    st = _st(hass, entry, "jahreswerte")
    monate = st.attributes["monate"]["netzbezug"]
    assert monate["2026"][:6] == [100.0] * 6
    assert monate["2026"][6:] == [None] * 6  # Zukunft
    assert len(monate["2025"]) == 12
    from custom_components.energie_auswertung.sensor import EnergieSensor

    assert "monate" in EnergieSensor._Entity__combined_unrecorded_attributes


async def test_leeres_vorjahr_wird_nicht_zwischengespeichert(umgebung):
    """Kommt die Statistik eines Vorjahres erst nach dem Start an (z. B. Import,
    Datenbank-Migration), erscheint sie beim nächsten Aktualisieren."""
    hass = umgebung
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([JAHRESVERTRAG])
    )
    assert _st(hass, entry, "jahreswerte").attributes["monate"]["netzbezug"]["2025"] == [None] * 12
    await _importiere(hass, _monate(50.0, bis=12, jahr=2025), entity=NETZ)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _st(hass, entry, "jahreswerte").attributes["monate"]["netzbezug"]["2025"] == [50.0] * 12


async def test_abschlag_saldo_erscheint_erst_mit_abschlag(umgebung):
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([JAHRESVERTRAG])
    )
    assert _eid(hass, entry, "strom_abschlag_saldo") is None

    mit = _v("a", "2026-01-01", "2026-12-31", bonus=120, abschlag_eur_monat=50)
    await entry.runtime_data.store.async_save(EnergieDaten([mit]))
    await entry.runtime_data.coordinator.async_neu_laden()
    await hass.async_block_till_done()
    st = _st(hass, entry, "strom_abschlag_saldo")
    a = st.attributes
    assert a["abschlaege_eur"] == 600.0
    assert float(st.state) == round(600.0 - a["kosten_eur"], 2)
    assert a["mit_bonus_eur"] == round(float(st.state) + 120, 2)
    assert (a["von"], a["bis"], a["vertrag_id"]) == ("2026-01-01", "2026-12-31", "a")
    # Passt zur Jahresprognose, die den Bonus schon abzieht (kWh dort auf ganze gerundet)
    prognose = float(_st(hass, entry, "strom_kosten_jahr_prognose").state)
    assert a["kosten_eur"] == pytest.approx(prognose + 120, abs=0.16)

    # Abschlag wieder weg: Sensor bleibt, ist aber nicht verfügbar
    await entry.runtime_data.store.async_save(EnergieDaten([JAHRESVERTRAG]))
    await entry.runtime_data.coordinator.async_neu_laden()
    await hass.async_block_till_done()
    assert _st(hass, entry, "strom_abschlag_saldo").state == "unavailable"
