"""Tests für Paperless-Client und Sync (erfundene Fixtures)."""

import json
import logging
import re
from datetime import date
from pathlib import Path

import pytest
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_NETZBEZUG,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    CONF_SPARTEN,
    DOMAIN,
)
from custom_components.energie_auswertung.models import EnergieDaten, Vertrag
from custom_components.energie_auswertung.paperless import (
    PaperlessAuthFehler,
    PaperlessClient,
    PaperlessVerbindungsFehler,
    async_paperless_sync,
    sparte_optionen_aus,
    sync_in_store,
)

FIX = Path(__file__).parent / "fixtures"
URL = "http://paperless.test:8000"
TOKEN = "geheim-token-123"


def _lade(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))["results"]


@pytest.fixture
def felder():
    return _lade("paperless_felder.json")


@pytest.fixture
def docs():
    return _lade("paperless_dokumente.json")


@pytest.fixture
def korr():
    return {c["id"]: c["name"] for c in _lade("paperless_korrespondenten.json")}


def _opt(felder, **extra):
    return {**sparte_optionen_aus(felder), **extra}


def _sync(daten, docs, felder, korr, **extra):
    return sync_in_store(daten, docs, felder, korr, _opt(felder, **extra))


def _doc(docs, doc_id):
    return next(d for d in docs if d["id"] == doc_id)


def test_sync_vertrag_neu_und_ergaenzt(felder, docs, korr):
    daten = EnergieDaten()
    erg = _sync(daten, [_doc(docs, 101)], felder, korr)
    assert erg.geaendert and erg.vertraege == 1
    v = daten.vertraege[0]
    assert (v.sparte, v.vertragsbeginn, v.vertragsende) == (
        "strom", date(2026, 1, 1), date(2026, 12, 31))
    assert v.arbeitspreis_ct == 31.5 and v.annahme_kwh == 3000
    assert v.anbieter == "Beispiel Energie AG" and v.paperless_doc_id == 101
    assert len(v.id) == 32
    # erneut: nichts ändert sich; manuelle Felder bleiben, ausgefüllte werden überschrieben
    v.bonus_details = "manuell"
    v.arbeitspreis_ct = 1.0
    erg2 = _sync(daten, [_doc(docs, 101)], felder, korr)
    assert len(daten.vertraege) == 1 and v.bonus_details == "manuell"
    assert v.arbeitspreis_ct == 31.5 and erg2.geaendert
    assert not _sync(daten, [_doc(docs, 101)], felder, korr).geaendert


def test_vertrag_zuordnung_per_sparte_und_beginn(felder, docs, korr):
    alt = Vertrag(
        id="x", sparte="strom", anbieter="Alt", tarif="", vertragsbeginn=date(2026, 1, 1),
        vertragsende=date(2026, 6, 30), arbeitspreis_ct=1, grundpreis_eur_monat=1)
    daten = EnergieDaten(vertraege=[alt])
    _sync(daten, [_doc(docs, 101)], felder, korr)
    assert len(daten.vertraege) == 1 and alt.vertragsende == date(2026, 12, 31)
    assert alt.anbieter == "Alt" and alt.paperless_doc_id == 101


def test_teilrechnungen_werden_summiert(felder, docs, korr):
    daten = EnergieDaten()
    erg = _sync(daten, [_doc(docs, 102), _doc(docs, 103)], felder, korr)
    assert erg.abrechnungen == 2
    (i,) = daten.ist_werte
    assert (i.jahr, i.sparte, i.verbrauch_kwh) == (2025, "strom", 3100)
    assert i.kosten_effektiv_eur == 850.5
    assert i.paperless_doc_ids == [102, 103]


def test_unvollstaendig_wird_gemeldet(felder, docs, korr):
    daten = EnergieDaten()
    erg = _sync(daten, [_doc(docs, 104), _doc(docs, 107)], felder, korr)
    assert erg.dokumente == 1 and not erg.geaendert
    (u,) = erg.unvollstaendig
    assert u["id"] == 104 and u["art"] == "Vertrag"
    assert "Gültig bis" in u["fehlt"] and "Arbeitspreis ct/kWh" in u["fehlt"]


def test_eeg_abrechnung_setzt_satz(felder, docs, korr):
    daten = EnergieDaten()
    erg = _sync(daten, [_doc(docs, 105)], felder, korr)
    assert erg.eeg == 1 and not daten.vertraege
    (e,) = daten.pv.eeg_abrechnungen
    assert (e.bis, e.einspeisung_kwh, e.verguetung_eur) == (date(2025, 12, 31), 4000, 320.0)
    assert daten.pv.eeg_verguetung_ct == 8.0


def test_waermepumpe_option(felder, docs, korr):
    daten = EnergieDaten()
    _sync(daten, [_doc(docs, 106)], felder, korr, o4="Wärmepumpe")
    assert daten.vertraege[0].sparte == "waermepumpe"


def _mock_paperless(aioclient_mock, status=200):
    for pfad, fix in (
        ("custom_fields", "paperless_felder.json"),
        ("correspondents", "paperless_korrespondenten.json"),
        ("documents", "paperless_dokumente.json"),
    ):
        aioclient_mock.get(
            re.compile(rf"^{URL}/api/{pfad}/"),
            status=status,
            json=json.loads((FIX / fix).read_text(encoding="utf-8")),
        )


async def test_paginierung_next_umgebogen(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    seite1 = {"next": "https://extern.example/api/documents/?page=2", "results": [{"id": 1}]}
    seite2 = {"next": None, "results": [{"id": 2}]}
    aioclient_mock.get(f"{URL}/api/documents/?page_size=100", json=seite1)
    aioclient_mock.get(f"{URL}/api/documents/?page=2", json=seite2)
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    client = PaperlessClient(async_get_clientsession(hass), URL + "/", TOKEN)
    assert await client._alle("documents/?page_size=100") == [{"id": 1}, {"id": 2}]
    hosts = {c[1].host for c in aioclient_mock.mock_calls}
    assert hosts == {"paperless.test"}
    assert aioclient_mock.mock_calls[0][3]["Accept"] == "application/json; version=9"


async def _entry(hass, **kw):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz",
            CONF_PAPERLESS_URL: URL, CONF_PAPERLESS_TOKEN: TOKEN, **kw,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_ungueltiger_token_startet_reauth(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass)
    from custom_components.energie_auswertung.repairs import async_fehler_melden

    async_fehler_melden(hass, "PaperlessVerbindungsFehler")
    _mock_paperless(aioclient_mock, status=401)
    vorher = (await entry.runtime_data.store.async_load()).to_dict()
    with pytest.raises(PaperlessAuthFehler):
        await async_paperless_sync(hass, entry)
    await hass.async_block_till_done()
    assert (await entry.runtime_data.store.async_load()).to_dict() == vorher
    # Statt des Issues fragt HA nach einem neuen Token
    assert ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler") is None
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]
    assert entry.runtime_data.coordinator.paperless_sync[1]["ok"] is False


async def test_fehlerhafte_antwort_issue_ohne_token(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock, status=500)
    with pytest.raises(PaperlessVerbindungsFehler):
        await async_paperless_sync(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler")
    assert issue and issue.severity is ir.IssueSeverity.ERROR and not issue.is_fixable
    assert TOKEN not in json.dumps(issue.translation_placeholders)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_verbindungsfehler(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass)
    aioclient_mock.get(re.compile(rf"^{URL}/"), exc=TimeoutError())
    with pytest.raises(PaperlessVerbindungsFehler):
        await async_paperless_sync(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler")


async def test_erfolg_loescht_issue(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass)
    from custom_components.energie_auswertung.repairs import async_fehler_melden

    async_fehler_melden(hass, "X")
    _mock_paperless(aioclient_mock)
    erg = await async_paperless_sync(hass, entry)
    assert erg.geaendert and erg.vertraege == 1 and erg.abrechnungen == 2
    assert ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler") is None
    daten = await entry.runtime_data.store.async_load()
    assert len(daten.vertraege) == 1 and len(daten.ist_werte) == 1
    stand = entry.runtime_data.coordinator.paperless_sync
    assert stand and stand[1]["vertraege"] == 1


async def test_felder_anlegen_idempotent(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    client = PaperlessClient(async_get_clientsession(hass), URL, TOKEN)
    felder = [
        {"id": 1, "name": "Energie: Sparte", "data_type": "select", "extra_data": {
            "select_options": [{"id": "o1", "label": "Strom"}, {"id": "o2", "label": "Gas"},
                               {"id": "o3", "label": "PV"}]}},
        {"id": 2, "name": "Energie: Anbieter", "data_type": "string", "extra_data": {}},
    ]
    aioclient_mock.get(re.compile(rf"^{URL}/api/custom_fields/"),
                       json={"next": None, "results": felder})
    aioclient_mock.post(f"{URL}/api/custom_fields/", json={})
    aioclient_mock.patch(f"{URL}/api/custom_fields/1/", json={})
    erg = await client.felder_anlegen()
    assert erg["optionen_ergaenzt"] == ["Wärmepumpe"]
    assert "Sparte" not in erg["angelegt"] and "Anbieter" not in erg["angelegt"]
    assert len(erg["angelegt"]) == 18
    patch = next(c for c in aioclient_mock.mock_calls if c[0] == "PATCH")
    opts = patch[2]["extra_data"]["select_options"]
    assert opts[0] == {"id": "o1", "label": "Strom"} and opts[-1] == {"label": "Wärmepumpe"}

    # alles vorhanden -> keine Schreibzugriffe
    alle = json.loads((FIX / "paperless_felder.json").read_text(encoding="utf-8"))
    alle["results"][0]["extra_data"]["select_options"].append({"id": "o4", "label": "Wärmepumpe"})
    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(rf"^{URL}/api/custom_fields/"), json=alle)
    erg = await client.felder_anlegen()
    assert erg == {"angelegt": [], "optionen_ergaenzt": []}
    assert all(c[0] == "GET" for c in aioclient_mock.mock_calls)


async def test_token_nie_im_log(setup_umgebung, aioclient_mock, caplog):
    hass = setup_umgebung
    entry = await _entry(hass)
    caplog.set_level(logging.DEBUG)
    _mock_paperless(aioclient_mock, status=401)
    with pytest.raises(PaperlessAuthFehler):
        await async_paperless_sync(hass, entry)
    _mock_paperless(aioclient_mock)
    aioclient_mock.clear_requests()
    _mock_paperless(aioclient_mock)
    await async_paperless_sync(hass, entry)
    assert TOKEN not in caplog.text


async def test_taeglicher_sync_nur_mit_paperless(setup_umgebung, aioclient_mock, freezer):
    hass = setup_umgebung
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-06-30 01:29:50+00:00")  # 03:29:50 Berlin
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock)
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.coordinator.paperless_sync is not None


def test_ungueltiger_wert_blockiert_nicht_den_rest(felder, docs, korr):
    kaputt = json.loads(json.dumps(_doc(docs, 101)))
    kaputt["id"] = 201
    for c in kaputt["custom_fields"]:
        if c["field"] == 4:  # Gültig ab
            c["value"] = "kein-datum"
    daten = EnergieDaten()
    erg = _sync(daten, [kaputt, _doc(docs, 102), _doc(docs, 105)], felder, korr)
    assert erg.abrechnungen == 1 and erg.eeg == 1 and not daten.vertraege
    (u,) = erg.unvollstaendig
    assert u["id"] == 201 and u["fehlt"] == [] and u["fehler"] == "Gültig ab: ungültiger Wert"


def test_abrechnung_nur_kosten_vor_bonus_und_eur_string(felder, korr):
    idx = {f["name"].removeprefix("Energie: "): f["id"] for f in felder}
    doc = {"id": 301, "title": "Rechnung", "correspondent": 5, "custom_fields": [
        {"field": idx["Sparte"], "value": "o1"},
        {"field": idx["Gültig bis"], "value": "2025-12-31"},
        {"field": idx["Verbrauch kWh"], "value": 2000},
        {"field": idx["Kosten vor Bonus €"], "value": "EUR123.45"},
        {"field": idx["Bonus €"], "value": "EUR20.00"},
    ]}
    daten = EnergieDaten()
    erg = _sync(daten, [doc], felder, korr)
    assert erg.abrechnungen == 1 and not erg.unvollstaendig
    (i,) = daten.ist_werte
    assert i.kosten_brutto_eur == 123.45 and i.bonus_eur == 20.0
    assert i.kosten_effektiv_eur == 103.45


async def test_fehlerhafte_antwort_erzeugt_issue_store_unveraendert(
    setup_umgebung, aioclient_mock
):
    hass = setup_umgebung
    entry = await _entry(hass)
    aioclient_mock.get(re.compile(rf"^{URL}/api/"), json={"count": 0})  # kein "results"
    vorher = (await entry.runtime_data.store.async_load()).to_dict()
    with pytest.raises(KeyError):
        await async_paperless_sync(hass, entry)
    assert (await entry.runtime_data.store.async_load()).to_dict() == vorher
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler")
    assert issue and issue.translation_placeholders == {"fehler": "KeyError"}
    assert entry.runtime_data.coordinator.paperless_sync[1] == {"ok": False, "fehler": "KeyError"}


def test_sync_loest_verknuepfung_zu_fehlenden_dokumenten(felder, docs, korr):
    from custom_components.energie_auswertung.models import EegAbrechnung, IstWert

    daten = EnergieDaten(
        vertraege=[Vertrag(id="x", sparte="gas", anbieter="Alt", tarif="", paperless_doc_id=999,
                           vertragsbeginn=date(2020, 1, 1), vertragsende=date(2020, 12, 31),
                           arbeitspreis_ct=9.0, grundpreis_eur_monat=10.0)],
        ist_werte=[IstWert(jahr=2019, sparte="gas", verbrauch_kwh=1, kosten_effektiv_eur=1,
                           paperless_doc_ids=[998, 101])],
    )
    daten.pv.eeg_abrechnungen.append(EegAbrechnung(None, date(2019, 12, 31), 10, 1.0, 997))
    erg = _sync(daten, [_doc(docs, 101)], felder, korr)
    assert erg.geaendert
    alt = next(v for v in daten.vertraege if v.id == "x")
    assert alt.paperless_doc_id is None and alt.anbieter == "Alt"
    assert daten.ist_werte[0].paperless_doc_ids == [101]
    assert daten.pv.eeg_abrechnungen[0].paperless_doc_id is None


async def test_sensor_zeigt_letzten_erfolg_fehler_nur_in_attributen(
    setup_umgebung, aioclient_mock, freezer
):
    from datetime import timedelta

    from homeassistant.helpers import entity_registry as er

    hass = setup_umgebung
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock)
    await async_paperless_sync(hass, entry)
    erfolg = entry.runtime_data.coordinator.paperless_sync[0]
    freezer.tick(timedelta(hours=1))
    aioclient_mock.clear_requests()
    _mock_paperless(aioclient_mock, status=500)
    with pytest.raises(PaperlessVerbindungsFehler):
        await async_paperless_sync(hass, entry)
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.paperless_sync[0] == erfolg
    eid = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_paperless_sync")
    st = hass.states.get(eid)
    assert dt_util.parse_datetime(st.state) == erfolg.replace(microsecond=0) or \
        dt_util.parse_datetime(st.state) == erfolg
    assert st.attributes["ok"] is False and st.attributes["fehler"] == "PaperlessVerbindungsFehler"


async def test_fehler_vor_erstem_erfolg_kein_zeitstempel(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock, status=401)
    with pytest.raises(PaperlessAuthFehler):
        await async_paperless_sync(hass, entry)
    assert entry.runtime_data.coordinator.paperless_sync[0] is None


async def test_sync_wartet_auf_store_sperre(setup_umgebung, aioclient_mock):
    import asyncio

    hass = setup_umgebung
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock)
    async with entry.runtime_data.lock:
        aufgabe = hass.async_create_task(async_paperless_sync(hass, entry))
        for _ in range(20):
            await asyncio.sleep(0)
        assert not aufgabe.done()
    await aufgabe
    assert len((await entry.runtime_data.store.async_load()).vertraege) == 1


async def test_sync_stand_ueberlebt_neustart(setup_umgebung, aioclient_mock):
    """Zeitpunkt und Ergebnis des letzten Syncs sind nach einem Neustart wieder da."""
    hass = setup_umgebung
    entry = await _entry(hass)
    _mock_paperless(aioclient_mock)
    await async_paperless_sync(hass, entry)
    vorher = entry.runtime_data.coordinator.paperless_sync
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    nachher = entry.runtime_data.coordinator.paperless_sync
    assert nachher is not None
    assert nachher[0] == vorher[0]
    assert nachher[1]["vertraege"] == 1


def _vorjahr(**kw):
    return Vertrag(
        id="alt", sparte="strom", anbieter="Alt", tarif="", vertragsbeginn=date(2025, 1, 1),
        vertragsende=date(2025, 12, 31), arbeitspreis_ct=30, grundpreis_eur_monat=10,
        zaehler="1EMH0012345", malo_id="DE000111", **kw)


def test_sync_uebernimmt_zaehler_und_malo_vom_vorgaenger(felder, docs, korr):
    daten = EnergieDaten(vertraege=[_vorjahr()])
    erg = _sync(daten, [_doc(docs, 101)], felder, korr)
    v = next(x for x in daten.vertraege if x.paperless_doc_id == 101)
    assert (v.zaehler, v.malo_id) == ("1EMH0012345", "DE000111")
    assert erg.nachtragen == [(101, {"Zählernummer": "1EMH0012345", "MaLo-ID": "DE000111"})]


def test_sync_paperless_wert_hat_vorrang(felder, docs, korr):
    daten = EnergieDaten(vertraege=[_vorjahr()])
    doc = json.loads(json.dumps(_doc(docs, 101)))
    doc["custom_fields"].append({"field": 19, "value": "NEU-1"})
    erg = _sync(daten, [doc], felder, korr)
    v = next(x for x in daten.vertraege if x.paperless_doc_id == 101)
    assert (v.zaehler, v.malo_id) == ("NEU-1", "DE000111")
    assert erg.nachtragen == [(101, {"MaLo-ID": "DE000111"})]


def test_sync_ohne_vorgaenger_nichts_nachzutragen(felder, docs, korr):
    daten = EnergieDaten()
    erg = _sync(daten, [_doc(docs, 101)], felder, korr)
    assert erg.nachtragen == [] and daten.vertraege[0].zaehler is None


def test_sync_lokaler_wert_wird_nachgetragen(felder, docs, korr):
    """Lokal schon vorhandene Zählernummer kommt auch ins Paperless-Dokument."""
    eigen = Vertrag(
        id="x", sparte="strom", anbieter="", tarif="", vertragsbeginn=date(2026, 1, 1),
        vertragsende=date(2026, 12, 31), arbeitspreis_ct=1, grundpreis_eur_monat=1,
        zaehler="LOKAL-7")
    daten = EnergieDaten(vertraege=[eigen])
    erg = _sync(daten, [_doc(docs, 101)], felder, korr)
    assert eigen.zaehler == "LOKAL-7"
    assert erg.nachtragen == [(101, {"Zählernummer": "LOKAL-7"})]


async def _mit_vorjahr(hass):
    entry = await _entry(hass)
    daten = await entry.runtime_data.store.async_load()
    daten.vertraege.append(_vorjahr())
    await entry.runtime_data.store.async_save(daten)
    return entry


async def test_sync_schreibt_nachtrag_nach_paperless(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _mit_vorjahr(hass)
    _mock_paperless(aioclient_mock)
    aioclient_mock.patch(re.compile(rf"^{URL}/api/documents/101/"), json={})
    await async_paperless_sync(hass, entry)
    patches = [c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]
    assert len(patches) == 1
    werte = {f["field"]: f["value"] for f in patches[0][2]["custom_fields"]}
    assert werte[19] == "1EMH0012345" and werte[18] == "DE000111"
    daten = await entry.runtime_data.store.async_load()
    v = next(x for x in daten.vertraege if x.paperless_doc_id == 101)
    assert v.zaehler == "1EMH0012345"


async def test_sync_nachtrag_fehler_bricht_sync_nicht_ab(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _mit_vorjahr(hass)
    _mock_paperless(aioclient_mock)
    aioclient_mock.patch(re.compile(rf"^{URL}/api/documents/101/"), status=500)
    erg = await async_paperless_sync(hass, entry)
    assert erg.vertraege == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler") is None
    daten = await entry.runtime_data.store.async_load()
    v = next(x for x in daten.vertraege if x.paperless_doc_id == 101)
    assert v.malo_id == "DE000111"
