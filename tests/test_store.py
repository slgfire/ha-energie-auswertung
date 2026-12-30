"""Tests für Datenmodell und Store."""

from datetime import date

from custom_components.energie_auswertung.models import (
    EegAbrechnung,
    EnergieDaten,
    IstWert,
    PvAnlage,
    Vertrag,
)
from custom_components.energie_auswertung.store import EnergieStore


def _vertrag(id_, sparte, beginn, **kw):
    return Vertrag(
        id=id_, sparte=sparte, anbieter="Muster", tarif="Test",
        vertragsbeginn=beginn, vertragsende=date(beginn.year, 12, 31),
        arbeitspreis_ct=30.0, grundpreis_eur_monat=10.0, **kw,
    )


def test_vertrag_roundtrip():
    d = {
        "id": "v1", "sparte": "gas", "anbieter": "Muster AG", "tarif": "Basis",
        "vertragsbeginn": "2026-01-01", "vertragsende": "2026-12-31",
        "arbeitspreis_ct": 8.5, "grundpreis_eur_monat": 12.0,
        "bonus_eur": 50, "bonus_details": "Neukunde",
        "bonus_ausgezahlt_eur": 50.0, "bonus_ausgezahlt_am": "2026-03-01",
        "abschlag_eur_monat": 80.0, "kuendigungsfrist": "4 Wochen",
        "kuendigung_bis": "2026-12-01", "gekuendigt": True, "annahme_kwh": 12000,
        "zaehler": "Z-1", "malo_id": "M-1", "brennwert": 11.2,
        "zustandszahl": 0.95, "paperless_doc_id": 7, "preis_sensor": None,
    }
    assert Vertrag.from_dict(d).to_dict() == d


def test_vertrag_from_dict_ignoriert_unbekannte_schluessel():
    d = _vertrag("v", "strom", date(2026, 1, 1)).to_dict()
    assert Vertrag.from_dict({**d, "jahr": 2026, "x": 1}).id == "v"


async def test_store_speichern_laden(setup_umgebung):
    hass = setup_umgebung
    daten = EnergieDaten(
        vertraege=[_vertrag("v1", "strom", date(2026, 1, 1), bonus_ausgezahlt_am=date(2026, 2, 1))],
        ist_werte=[IstWert(jahr=2025, sparte="gas", verbrauch_kwh=1000,
                           kosten_effektiv_eur=99.5, paperless_doc_ids=[1, 2])],
        pv=PvAnlage(inbetriebnahme=date(2020, 5, 1), investition_eur=10000.0,
                    gutschriften_eur=5, eeg_verguetung_ct=8.0,
                    eeg_abrechnungen=[EegAbrechnung(von=None, bis=date(2025, 12, 31),
                                                    einspeisung_kwh=3000, verguetung_eur=240.0,
                                                    paperless_doc_id=None)]),
        jahreswerte={2024: {"netzbezug": 1.5, "pv": 2.0}},
    )
    await EnergieStore(hass, "e1").async_save(daten)
    assert await EnergieStore(hass, "e1").async_load() == daten


async def test_leerer_store(setup_umgebung):
    daten = await EnergieStore(setup_umgebung, "leer").async_load()
    assert daten.vertraege == [] and daten.ist_werte == [] and daten.jahreswerte == {}
    assert daten.pv.inbetriebnahme is None
    assert daten.pv.investition_eur is None
    assert daten.pv.eeg_verguetung_ct is None
    assert daten.pv.eeg_abrechnungen == []


def test_vertrag_finden_ohne_gueltig_ab_nimmt_spaetesten():
    daten = EnergieDaten(vertraege=[
        _vertrag("a", "gas", date(2026, 1, 1)),
        _vertrag("b", "gas", date(2026, 7, 1)),
        _vertrag("c", "strom", date(2026, 9, 1)),
    ], ist_werte=[], pv=PvAnlage(None, None, 0, None, []), jahreswerte={})
    assert EnergieStore.vertrag_finden(daten, "gas", 2026, None).id == "b"
    assert EnergieStore.vertrag_finden(daten, "gas", 2025, None) is None


def test_vertrag_finden_mit_gueltig_ab():
    daten = EnergieDaten(vertraege=[
        _vertrag("a", "gas", date(2026, 1, 1)),
        _vertrag("b", "gas", date(2026, 7, 1)),
    ], ist_werte=[], pv=PvAnlage(None, None, 0, None, []), jahreswerte={})
    assert EnergieStore.vertrag_finden(daten, "gas", 2026, date(2026, 1, 1)).id == "a"
    assert EnergieStore.vertrag_finden(daten, "gas", 2026, date(2026, 2, 1)) is None


def test_sortieren():
    daten = EnergieDaten(
        vertraege=[_vertrag("g", "gas", date(2026, 1, 1)), _vertrag("s", "strom", date(2026, 1, 1)),
                   _vertrag("f", "strom", date(2025, 1, 1))],
        ist_werte=[IstWert(2026, "gas", 1, 1.0), IstWert(2026, "strom", 1, 1.0), IstWert(2025, "gas", 1, 1.0)],
        pv=PvAnlage(None, None, 0, None, []), jahreswerte={})
    EnergieStore.sortieren(daten)
    assert [v.id for v in daten.vertraege] == ["f", "s", "g"]
    assert [(i.jahr, i.sparte) for i in daten.ist_werte] == [(2025, "gas"), (2026, "strom"), (2026, "gas")]
