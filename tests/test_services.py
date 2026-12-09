"""Tests für Aktionen und Import (erfundene Daten)."""

import asyncio
import json
import re
from datetime import date
from pathlib import Path

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_NETZBEZUG,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    CONF_SPARTEN,
    DOMAIN,
)
from custom_components.energie_auswertung.models import IstWert, Vertrag

FIX = Path(__file__).parent / "fixtures"
URL = "http://paperless.test:8000"
TOKEN = "geheim-token-123"


async def _entry(hass, paperless=True):
    data = {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz"}
    if paperless:
        data |= {CONF_PAPERLESS_URL: URL, CONF_PAPERLESS_TOKEN: TOKEN}
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _rufe(hass, name, **daten):
    return await hass.services.async_call(
        DOMAIN, name, daten, blocking=True, return_response=True
    )


def _fehlt(key):
    return pytest.raises(ServiceValidationError, check=lambda e: e.translation_key == key)


def _v(**kw):
    basis = dict(
        id="v1", sparte="strom", anbieter="Teststrom", tarif="Basis",
        vertragsbeginn=date(2025, 1, 1), vertragsende=date(2025, 12, 31),
        arbeitspreis_ct=30.0, grundpreis_eur_monat=10.0, bonus_eur=40.0,
    )
    return Vertrag(**{**basis, **kw})


async def _mit_vertrag(hass, **kw):
    entry = await _entry(hass)
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege.append(_v(**kw))
    await entry.runtime_data.store.async_save(daten)
    return entry


async def test_vertrag_neu_pflichtfelder(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    with _fehlt("pflichtfeld_neu"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom",
                    anbieter="X", grundpreis_eur_monat=5)
    r = await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", anbieter="X",
                    arbeitspreis_ct="30,5", grundpreis_eur_monat=5)
    assert "angelegt" in r["meldung"]
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert (v.vertragsbeginn, v.vertragsende, v.arbeitspreis_ct) == (
        date(2025, 1, 1), date(2025, 12, 31), 30.5)


async def test_vertrag_ergaenzen_nur_abschlag(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom",
                abschlag_eur_monat=88, anbieter="")
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert v.abschlag_eur_monat == 88 and v.anbieter == "Teststrom" and v.arbeitspreis_ct == 30.0


async def test_beginn_passt_nicht_zum_jahr(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    with _fehlt("beginn_passt_nicht"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", beginn="2024-05-01")
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert v.vertragsbeginn == date(2025, 1, 1)


async def test_paperless_rueckschreiben(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    await _mit_vertrag(hass, paperless_doc_id=42)
    felder = json.loads((FIX / "paperless_felder.json").read_text(encoding="utf-8"))
    aioclient_mock.get(re.compile(rf"^{URL}/api/custom_fields/"), json=felder)
    aioclient_mock.get(re.compile(rf"^{URL}/api/documents/42/"), json={"custom_fields": []})
    aioclient_mock.patch(re.compile(rf"^{URL}/api/documents/42/"), json={})
    r = await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", abschlag_eur_monat=77)
    patches = [c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]
    assert len(patches) == 1
    ids = {f["name"].removeprefix("Energie: "): f["id"] for f in felder["results"]}
    assert {"field": ids["Abschlag €/Monat"], "value": 77.0} in patches[0][2]["custom_fields"]
    assert "Paperless" in r["meldung"] and TOKEN not in r["meldung"]


async def test_paperless_fehler_ohne_token(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    await _mit_vertrag(hass, paperless_doc_id=42)
    aioclient_mock.get(re.compile(rf"^{URL}/"), exc=TimeoutError())
    with pytest.raises(HomeAssistantError) as ex:
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", abschlag_eur_monat=1)
    assert TOKEN not in str(ex.value)


async def test_ist_wert_aus_paperless_gesperrt(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    daten = await entry.runtime_data.store.async_load()
    daten.ist_werte.append(IstWert(jahr=2024, sparte="strom", verbrauch_kwh=1000,
                                   kosten_effektiv_eur=300, paperless_doc_ids=[7]))
    await entry.runtime_data.store.async_save(daten)
    with _fehlt("ist_aus_paperless"):
        await _rufe(hass, "ist_wert_eintragen", jahr=2024, sparte="strom",
                    verbrauch_kwh=1, kosten_effektiv=1)
    r = await _rufe(hass, "ist_wert_eintragen", jahr=2023, sparte="strom",
                    verbrauch_kwh=2000, kosten_vor_bonus="500,50", bonus=50)
    assert "450.50" in r["meldung"]
    i = [x for x in (await entry.runtime_data.store.async_load()).ist_werte if x.jahr == 2023][0]
    assert i.kosten_effektiv_eur == 450.5


async def test_bonus_ohne_betrag_nimmt_vertragsbonus(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    await _rufe(hass, "bonus_erhalten", jahr=2025, sparte="strom", datum="2025-06-01")
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert v.bonus_ausgezahlt_eur == 40.0 and v.bonus_ausgezahlt_am == date(2025, 6, 1)
    await _rufe(hass, "vertrag_gekuendigt", jahr=2025, sparte="strom", gekuendigt=True)
    assert (await entry.runtime_data.store.async_load()).vertraege[0].gekuendigt


async def test_loeschen_mit_paperless_abgewiesen(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass, paperless_doc_id=5)
    with _fehlt("loeschen_paperless"):
        await _rufe(hass, "vertrag_loeschen", jahr=2025, sparte="strom")
    assert len((await entry.runtime_data.store.async_load()).vertraege) == 1
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege[0].paperless_doc_id = None
    await entry.runtime_data.store.async_save(daten)
    await _rufe(hass, "vertrag_loeschen", jahr=2025, sparte="strom")
    assert (await entry.runtime_data.store.async_load()).vertraege == []


async def test_import_beispiel_json(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    hass.config.allowlist_external_dirs.add(str(FIX))
    pfad = str(FIX / "tarife_beispiel.json")
    vorher = Path(pfad).read_bytes()
    r = await _rufe(hass, "tarife_json_importieren", pfad=pfad)
    assert "3 Verträge, 2 Ist-Werte, 2 EEG" in r["meldung"]
    d = await entry.runtime_data.store.async_load()
    assert len(d.vertraege) == 3 and len(d.ist_werte) == 2
    assert len(d.pv.eeg_abrechnungen) == 2 and d.pv.gutschriften_eur == 150.5
    assert d.pv.investition_eur == 15000.0 and sorted(d.jahreswerte) == [2024, 2025]
    assert d.ist_werte[0].paperless_doc_ids == [901, 902]
    assert d.ist_werte[1].paperless_doc_ids == []
    gas = [v for v in d.vertraege if v.sparte == "gas"][0]
    assert gas.tarif == "" and gas.vertragsbeginn == date(2025, 1, 1)
    assert Path(pfad).read_bytes() == vorher


async def test_import_zweimal_ohne_duplikate(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    hass.config.allowlist_external_dirs.add(str(FIX))
    pfad = str(FIX / "tarife_beispiel.json")
    await _rufe(hass, "tarife_json_importieren", pfad=pfad)
    vorher = (await entry.runtime_data.store.async_load()).to_dict()
    await _rufe(hass, "tarife_json_importieren", pfad=pfad)
    nachher = (await entry.runtime_data.store.async_load()).to_dict()
    assert [v["id"] for v in vorher["vertraege"]] == [v["id"] for v in nachher["vertraege"]]
    assert vorher == nachher


async def test_import_datei_fehlt(setup_umgebung):
    hass = setup_umgebung
    await _entry(hass)
    with _fehlt("datei_fehlt"):
        await _rufe(hass, "tarife_json_importieren", pfad=hass.config.path("nicht_da.json"))


async def test_import_pfad_nicht_erlaubt(setup_umgebung):
    hass = setup_umgebung
    await _entry(hass)
    with _fehlt("pfad_nicht_erlaubt"):
        await _rufe(hass, "tarife_json_importieren", pfad=str(FIX / "tarife_beispiel.json"))
    with _fehlt("pfad_nicht_erlaubt"):
        await _rufe(hass, "tarife_json_importieren",
                    pfad=hass.config.path("..", "..", "etc", "passwd"))


async def test_admin_aktionen_nur_fuer_admins(setup_umgebung, hass_read_only_user):
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized

    hass = setup_umgebung
    await _entry(hass)
    ctx = Context(user_id=hass_read_only_user.id)
    for name in ("tarife_json_importieren", "paperless_felder_anlegen"):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(DOMAIN, name, {}, blocking=True,
                                           return_response=True, context=ctx)


async def test_import_wandelt_zahlen_und_ueberspringt_kaputte(setup_umgebung, tmp_path):
    hass = setup_umgebung
    entry = await _entry(hass)
    hass.config.allowlist_external_dirs.add(str(tmp_path))
    datei = tmp_path / "tarife.json"
    datei.write_text(json.dumps({
        "vertraege": [
            {"sparte": "strom", "jahr": 2025, "anbieter": "A", "arbeitspreis_ct": "30,5",
             "grundpreis_eur_monat": "10", "annahme_kwh": "2500"},
            {"sparte": "gas", "jahr": 2025, "arbeitspreis_ct": "teuer",
             "grundpreis_eur_monat": 5},
        ],
        "ist_werte": [
            {"jahr": "2024", "sparte": "strom", "verbrauch_kwh": "3000,0",
             "kosten_effektiv_eur": "900,10"},
            {"jahr": 2023, "sparte": "strom", "verbrauch_kwh": "viel",
             "kosten_effektiv_eur": 1},
        ],
        "pv_anlage": {"investition_eur": "abc", "eeg_verguetung_ct": "8,1",
                      "eeg_abrechnungen": [{"bis": "2025-12-31", "einspeisung_kwh": "x",
                                            "verguetung_eur": 1}]},
        "jahreswerte_ha": {"2024": {"netzbezug": "1,5"}, "2023": {"netzbezug": "nix"}},
    }), encoding="utf-8")
    r = await _rufe(hass, "tarife_json_importieren", pfad=str(datei))
    assert "1 Verträge, 1 Ist-Werte, 0 EEG-Abrechnungen, 1 Jahreswerte, 5 übersprungen" in r["meldung"]
    d = await entry.runtime_data.store.async_load()
    (v,) = d.vertraege
    assert (v.arbeitspreis_ct, v.grundpreis_eur_monat, v.annahme_kwh) == (30.5, 10.0, 2500)
    (i,) = d.ist_werte
    assert (i.jahr, i.verbrauch_kwh, i.kosten_effektiv_eur) == (2024, 3000, 900.1)
    assert d.pv.investition_eur is None and d.pv.eeg_verguetung_ct == 8.1
    assert d.jahreswerte == {2024: {"netzbezug": 1.5}}
    # Coordinator rechnet mit den Daten weiter
    await entry.runtime_data.coordinator.async_neu_laden()
    assert entry.runtime_data.coordinator.last_update_success


async def test_ohne_eintrag_fehler(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    with _fehlt("kein_eintrag"):
        await _rufe(hass, "vertrag_loeschen", jahr=2025, sparte="strom")


async def test_coordinator_nach_aktion_aktualisiert(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    aufrufe = []
    orig = entry.runtime_data.coordinator.async_neu_laden

    async def spion():
        aufrufe.append(1)
        await orig()

    entry.runtime_data.coordinator.async_neu_laden = spion
    await _rufe(hass, "vertrag_gekuendigt", jahr=2025, sparte="strom", gekuendigt=False)
    assert aufrufe == [1]


async def test_paperless_aktionen(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    await _entry(hass)
    aioclient_mock.get(re.compile(rf"^{URL}/"), status=401)
    with pytest.raises(HomeAssistantError) as ex:
        await _rufe(hass, "paperless_sync")
    assert TOKEN not in str(ex.value) and ex.value.translation_placeholders == {"fehler": "PaperlessAuthFehler"}
    with pytest.raises(HomeAssistantError):
        await _rufe(hass, "paperless_felder_anlegen")


async def test_ohne_paperless_loeschen_und_ist_wert_erlaubt(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass, paperless=False)
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege.append(_v(paperless_doc_id=5))
    daten.ist_werte.append(IstWert(jahr=2024, sparte="strom", verbrauch_kwh=1000,
                                   kosten_effektiv_eur=300, paperless_doc_ids=[7]))
    await entry.runtime_data.store.async_save(daten)
    await _rufe(hass, "ist_wert_eintragen", jahr=2024, sparte="strom",
                verbrauch_kwh=1100, kosten_effektiv=310)
    (i,) = (await entry.runtime_data.store.async_load()).ist_werte
    assert (i.verbrauch_kwh, i.kosten_effektiv_eur, i.paperless_doc_ids) == (1100, 310, [])
    await _rufe(hass, "vertrag_loeschen", jahr=2025, sparte="strom")
    assert (await entry.runtime_data.store.async_load()).vertraege == []
    assert aioclient_mock.call_count == 0


async def test_ohne_paperless_kein_rueckschreiben(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass, paperless=False)
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege.append(_v(paperless_doc_id=42))
    await entry.runtime_data.store.async_save(daten)
    await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", abschlag_eur_monat=70)
    await _rufe(hass, "bonus_erhalten", jahr=2025, sparte="strom", betrag=40)
    await _rufe(hass, "vertrag_gekuendigt", jahr=2025, sparte="strom", gekuendigt=True)
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert (v.abschlag_eur_monat, v.bonus_ausgezahlt_eur, v.gekuendigt) == (70, 40, True)
    assert aioclient_mock.call_count == 0


async def test_rueckschreiben_dokument_404_loest_verknuepfung(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass, paperless_doc_id=42)
    felder = json.loads((FIX / "paperless_felder.json").read_text(encoding="utf-8"))
    aioclient_mock.get(re.compile(rf"^{URL}/api/custom_fields/"), json=felder)
    aioclient_mock.get(re.compile(rf"^{URL}/api/documents/42/"), status=404)
    r = await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", abschlag_eur_monat=77)
    assert "42 nicht mehr vorhanden" in r["meldung"]
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert v.paperless_doc_id is None and v.abschlag_eur_monat == 77
    # danach ist Löschen ohne Paperless-Sperre möglich
    await _rufe(hass, "vertrag_loeschen", jahr=2025, sparte="strom")
    assert (await entry.runtime_data.store.async_load()).vertraege == []


async def test_zahl_vier_nachkommastellen(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", arbeitspreis_ct="30,123456")
    assert (await entry.runtime_data.store.async_load()).vertraege[0].arbeitspreis_ct == 30.1235


async def test_jahr_bereich_und_ende_vor_beginn(setup_umgebung):
    import voluptuous as vol

    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    for jahr in (1999, 2101):
        with pytest.raises(vol.Invalid):
            await _rufe(hass, "vertrag_eintragen", jahr=jahr, sparte="strom", anbieter="X")
    with _fehlt("ende_vor_beginn"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", ende="2024-12-31")
    assert (await entry.runtime_data.store.async_load()).vertraege[0].vertragsende == date(2025, 12, 31)


async def test_aktion_wartet_auf_store_sperre(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass)
    async with entry.runtime_data.lock:
        aufgabe = hass.async_create_task(
            _rufe(hass, "vertrag_gekuendigt", jahr=2025, sparte="strom", gekuendigt=True))
        for _ in range(5):
            await asyncio.sleep(0)
        assert not aufgabe.done()
    await aufgabe
    assert (await entry.runtime_data.store.async_load()).vertraege[0].gekuendigt
