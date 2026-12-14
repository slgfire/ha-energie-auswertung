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


async def test_neuer_vertrag_uebernimmt_zaehler_und_malo(setup_umgebung):
    hass = setup_umgebung
    entry = await _mit_vertrag(hass, zaehler="1EMH0012345", malo_id="DE000111")
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege.append(_v(id="g1", sparte="gas", zaehler="GAS-9", malo_id="DE999"))
    await entry.runtime_data.store.async_save(daten)
    r = await _rufe(hass, "vertrag_eintragen", jahr=2026, sparte="strom", anbieter="Neu",
                    arbeitspreis_ct=28, grundpreis_eur_monat=12)
    assert "Zählernummer" in r["meldung"] and "übernommen" in r["meldung"]
    v = next(x for x in (await entry.runtime_data.store.async_load()).vertraege
             if x.anbieter == "Neu")
    assert (v.zaehler, v.malo_id) == ("1EMH0012345", "DE000111")
    # eigene Angaben gehen vor
    await _rufe(hass, "vertrag_eintragen", jahr=2027, sparte="strom", anbieter="Anders",
                arbeitspreis_ct=28, grundpreis_eur_monat=12, zaehler="NEU-1")
    v = next(x for x in (await entry.runtime_data.store.async_load()).vertraege
             if x.anbieter == "Anders")
    assert (v.zaehler, v.malo_id) == ("NEU-1", "DE000111")


async def test_erster_vertrag_ohne_vorgaenger_bleibt_leer(setup_umgebung):
    hass = setup_umgebung
    entry = await _entry(hass)
    r = await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", anbieter="X",
                    arbeitspreis_ct=30, grundpreis_eur_monat=5)
    assert "übernommen" not in r["meldung"]
    v = (await entry.runtime_data.store.async_load()).vertraege[0]
    assert (v.zaehler, v.malo_id) == (None, None)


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


async def test_admin_aktionen_nur_fuer_admins(setup_umgebung, hass_read_only_user):
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized

    hass = setup_umgebung
    await _entry(hass)
    ctx = Context(user_id=hass_read_only_user.id)
    for name in ("paperless_felder_anlegen",):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(DOMAIN, name, {}, blocking=True,
                                           return_response=True, context=ctx)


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


async def test_ungueltige_eingaben(setup_umgebung):
    hass = setup_umgebung
    await _entry(hass, paperless=False)
    with _fehlt("zahl_ungueltig"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom", arbeitspreis_ct="viel")
    with _fehlt("datum_ungueltig"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom",
                    arbeitspreis_ct=30, gueltig_ab="31.12.")
    with _fehlt("keine_werte"):
        await _rufe(hass, "vertrag_eintragen", jahr=2025, sparte="strom")
    with _fehlt("ist_pflicht"):
        await _rufe(hass, "ist_wert_eintragen", jahr=2025, sparte="strom", verbrauch_kwh=100)


async def test_vertrag_nicht_gefunden(setup_umgebung):
    hass = setup_umgebung
    await _entry(hass, paperless=False)
    for aktion in ("bonus_erhalten", "vertrag_gekuendigt", "vertrag_loeschen"):
        with _fehlt("vertrag_nicht_gefunden"):
            await _rufe(hass, aktion, jahr=2024, sparte="strom")


async def test_paperless_felder_ohne_paperless(setup_umgebung):
    hass = setup_umgebung
    await _entry(hass, paperless=False)
    with _fehlt("paperless_nicht_konfiguriert"):
        await _rufe(hass, "paperless_felder_anlegen")
    with pytest.raises(HomeAssistantError):
        await _rufe(hass, "paperless_sync")
