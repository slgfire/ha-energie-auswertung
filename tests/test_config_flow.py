"""Tests für Einrichtungsassistent und Optionen."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_BRENNWERT,
    CONF_EINSPEISUNG,
    CONF_GAS,
    CONF_GAS_EINHEIT,
    CONF_NETZBEZUG,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    CONF_PV,
    CONF_SPARTEN,
    CONF_WP,
    CONF_WP_ART,
    CONF_ZUSTANDSZAHL,
    DOMAIN,
    konfig,
)
from custom_components.energie_auswertung.store import EnergieStore

from .test_statistik import _importiere

NETZ = "sensor.netz"
PV = "sensor.pv"
WP = "sensor.wp"
GAS = "sensor.gas"


async def _start(hass, sparten):
    res = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert res["type"] is FlowResultType.FORM and res["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_SPARTEN: sparten}
    )


async def test_flow_nur_strom(setup_umgebung):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity=NETZ)
    res = await _start(hass, ["strom"])
    assert res["step_id"] == "strom"
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_NETZBEZUG: NETZ}
    )
    assert res["step_id"] == "paperless"
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {"paperless_verbinden": False}
    )
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_SPARTEN] == ["strom"]
    assert res["data"][CONF_NETZBEZUG] == NETZ
    assert CONF_PAPERLESS_URL not in res["data"]


async def test_flow_alle_sparten_mit_pv_daten(setup_umgebung):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity=NETZ)
    await _importiere(hass, {(2025, 1): 100.0}, entity=PV)
    await _importiere(hass, {(2025, 1): 100.0}, entity=WP)
    await _importiere(hass, {(2025, 1): 100.0}, einheit="m³", entity=GAS)
    res = await _start(hass, ["strom", "pv", "waermepumpe", "gas"])
    fc = hass.config_entries.flow.async_configure
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ, CONF_EINSPEISUNG: PV})
    assert res["step_id"] == "pv"
    res = await fc(
        res["flow_id"],
        {
            CONF_PV: PV,
            "inbetriebnahme": "2023-05-01",
            "investition_eur": 12000,
            "gutschriften_eur": 150,
            "eeg_verguetung_ct": 8.2,
            "eigenverbrauch_verguetung_ct": 25.01,
            "eeg_anteil_prozent": 80,
        },
    )
    assert res["step_id"] == "waermepumpe"
    res = await fc(
        res["flow_id"], {CONF_WP: WP, CONF_WP_ART: "zwischenzaehler"}
    )
    assert res["step_id"] == "gas"
    res = await fc(res["flow_id"], {CONF_GAS: GAS, CONF_BRENNWERT: 11.5})
    assert res["step_id"] == "paperless"
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    d = res["data"]
    assert d[CONF_GAS_EINHEIT] == "m3"
    assert d[CONF_BRENNWERT] == 11.5
    assert d[CONF_ZUSTANDSZAHL] == 0.95
    assert d[CONF_WP_ART] == "zwischenzaehler"
    assert d["pv_start"] == {
        "inbetriebnahme": "2023-05-01",
        "investition_eur": 12000,
        "gutschriften_eur": 150,
        "eeg_verguetung_ct": 8.2,
        "eigenverbrauch_verguetung_ct": 25.01,
        "eeg_anteil_prozent": 80,
    }
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is ConfigEntryState.LOADED
    daten = await EnergieStore(hass, entry.entry_id).async_load()
    assert daten.pv.investition_eur == 12000
    assert daten.pv.eeg_verguetung_ct == 8.2
    assert daten.pv.eigenverbrauch_verguetung_ct == 25.01
    assert daten.pv.eeg_anteil_prozent == 80
    assert daten.pv.inbetriebnahme.isoformat() == "2023-05-01"


async def test_zaehler_ohne_statistik_zeigt_fehler(setup_umgebung):
    hass = setup_umgebung
    res = await _start(hass, ["strom"])
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_NETZBEZUG: "sensor.unbekannt"}
    )
    assert res["type"] is FlowResultType.FORM
    assert res["step_id"] == "strom"
    assert res["errors"] == {CONF_NETZBEZUG: "keine_statistik"}


async def test_nur_ein_eintrag(setup_umgebung):
    hass = setup_umgebung
    MockConfigEntry(
        domain=DOMAIN, data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}
    ).add_to_hass(hass)
    res = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "single_instance_allowed"


async def test_options_flow_gas_hinzufuegen(setup_umgebung):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity=NETZ)
    await _importiere(hass, {(2025, 1): 100.0}, einheit="kWh", entity=GAS)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    res = await hass.config_entries.options.async_init(entry.entry_id)
    assert res["step_id"] == "user"
    fc = hass.config_entries.options.async_configure
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom", "gas"]})
    assert res["step_id"] == "strom"
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    assert res["step_id"] == "gas"
    res = await fc(res["flow_id"], {CONF_GAS: GAS})
    assert res["step_id"] == "paperless"
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_SPARTEN] == ["strom", "gas"]
    assert entry.options[CONF_GAS] == GAS
    assert entry.options[CONF_GAS_EINHEIT] == "kwh"
    assert entry.state is ConfigEntryState.LOADED


async def test_paperless_falscher_token(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity=NETZ)
    aioclient_mock.get(
        "http://paperless.local:8000/api/custom_fields/?page_size=1", status=401
    )
    res = await _start(hass, ["strom"])
    fc = hass.config_entries.flow.async_configure
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    res = await fc(
        res["flow_id"],
        {
            "paperless_verbinden": True,
            CONF_PAPERLESS_URL: "http://paperless.local:8000/",
            CONF_PAPERLESS_TOKEN: "falsch",
        },
    )
    assert res["type"] is FlowResultType.FORM
    assert res["errors"] == {"base": "invalid_auth"}
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Token falsch"


async def test_paperless_ok_und_verbindungsfehler(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    await _importiere(hass, {(2025, 1): 100.0}, entity=NETZ)
    url = "http://p.local/api/custom_fields/?page_size=1"
    aioclient_mock.get(url, status=500)
    res = await _start(hass, ["strom"])
    fc = hass.config_entries.flow.async_configure
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    eingabe = {
        "paperless_verbinden": True,
        CONF_PAPERLESS_URL: "http://p.local/api",
        CONF_PAPERLESS_TOKEN: "tok",
    }
    res = await fc(res["flow_id"], eingabe)
    assert res["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={"results": []})
    res = await fc(res["flow_id"], eingabe)
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_PAPERLESS_URL] == "http://p.local"
    assert res["data"][CONF_PAPERLESS_TOKEN] == "tok"


async def _voll_eingerichtet(hass, aioclient_mock=None):
    for e in (NETZ, PV):
        await _importiere(hass, {(2025, 1): 100.0}, entity=e)
    await _importiere(hass, {(2025, 1): 100.0}, einheit="m³", entity=GAS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_SPARTEN: ["strom", "pv", "gas"],
            CONF_NETZBEZUG: NETZ,
            CONF_EINSPEISUNG: PV,
            CONF_PV: PV,
            CONF_GAS: GAS,
            CONF_GAS_EINHEIT: "m3",
            CONF_PAPERLESS_URL: "http://p.local",
            CONF_PAPERLESS_TOKEN: "geheim",
            "pv_start": {"investition_eur": 1000, "inbetriebnahme": "2023-01-01"},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_options_entfernen_und_token_behalten(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    aioclient_mock.get(
        "http://p.local/api/custom_fields/?page_size=1", json={"results": []}
    )
    fc = hass.config_entries.options.async_configure
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})  # Einspeisung geleert
    assert res["step_id"] == "paperless"
    res = await fc(
        res["flow_id"],
        {"paperless_verbinden": True, CONF_PAPERLESS_URL: "http://p.local"},
    )
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    k = konfig(entry)
    for key in (CONF_GAS, CONF_GAS_EINHEIT, CONF_PV, CONF_EINSPEISUNG, "pv_start"):
        assert key not in k
    assert k[CONF_PAPERLESS_TOKEN] == "geheim"


async def test_options_paperless_abwaehlen(setup_umgebung):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    fc = hass.config_entries.options.async_configure
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    await hass.async_block_till_done()
    k = konfig(entry)
    assert CONF_PAPERLESS_URL not in k and CONF_PAPERLESS_TOKEN not in k


async def test_options_pv_daten_in_store(setup_umgebung):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    fc = hass.config_entries.options.async_configure
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom", "pv"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    assert res["step_id"] == "pv"
    # Vorbelegung aus dem Store
    vorbelegt = {
        str(k): k.description["suggested_value"]
        for k in res["data_schema"].schema
        if k.description
    }
    assert vorbelegt["investition_eur"] == 1000
    res = await fc(res["flow_id"], {CONF_PV: PV, "investition_eur": 2500})
    res = await fc(res["flow_id"], {"paperless_verbinden": False})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    daten = await EnergieStore(hass, entry.entry_id).async_load()
    assert daten.pv.investition_eur == 2500
    assert daten.pv.inbetriebnahme is None
    assert "pv_start" not in konfig(entry)



async def test_options_neue_url_braucht_token(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    fc = hass.config_entries.options.async_configure
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await fc(res["flow_id"], {CONF_SPARTEN: ["strom"]})
    res = await fc(res["flow_id"], {CONF_NETZBEZUG: NETZ})
    res = await fc(res["flow_id"],
                   {"paperless_verbinden": True, CONF_PAPERLESS_URL: "http://anders.local"})
    assert res["type"] is FlowResultType.FORM
    assert res["errors"] == {CONF_PAPERLESS_TOKEN: "token_erforderlich"}
    assert aioclient_mock.call_count == 0  # alter Token geht nicht an den neuen Server
    aioclient_mock.get("http://anders.local/api/custom_fields/?page_size=1", json={"results": []})
    res = await fc(res["flow_id"], {"paperless_verbinden": True,
                                    CONF_PAPERLESS_URL: "http://anders.local",
                                    CONF_PAPERLESS_TOKEN: "neu"})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert konfig(entry)[CONF_PAPERLESS_TOKEN] == "neu"


async def _reauth(hass, entry):
    res = await entry.start_reauth_flow(hass)
    assert res["type"] is FlowResultType.FORM and res["step_id"] == "reauth_confirm"
    assert res["description_placeholders"]["url"] == "http://p.local"
    return res


async def test_reauth_neuer_token(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    url = "http://p.local/api/custom_fields/?page_size=1"
    res = await _reauth(hass, entry)
    aioclient_mock.get(url, status=401)
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_PAPERLESS_TOKEN: "auch-falsch"}
    )
    assert res["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, exc=TimeoutError())
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_PAPERLESS_TOKEN: "neu"}
    )
    assert res["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={"results": []})
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_PAPERLESS_TOKEN: "neu"}
    )
    assert res["type"] is FlowResultType.ABORT and res["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_PAPERLESS_TOKEN] == "neu"
    assert entry.data[CONF_GAS] == GAS  # übrige Einstellungen bleiben
    assert entry.state is ConfigEntryState.LOADED


async def test_reauth_schreibt_in_optionen(setup_umgebung, aioclient_mock):
    hass = setup_umgebung
    entry = await _voll_eingerichtet(hass)
    hass.config_entries.async_update_entry(entry, options={**entry.data})
    await hass.async_block_till_done()
    aioclient_mock.get("http://p.local/api/custom_fields/?page_size=1", json={"results": []})
    res = await _reauth(hass, entry)
    res = await hass.config_entries.flow.async_configure(
        res["flow_id"], {CONF_PAPERLESS_TOKEN: "neu"}
    )
    assert res["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert konfig(entry)[CONF_PAPERLESS_TOKEN] == "neu"
