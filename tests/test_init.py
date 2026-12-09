"""Tests für Setup und Unload."""

from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_NETZBEZUG,
    CONF_SPARTEN,
    DOMAIN,
)


async def test_setup_und_unload(setup_umgebung):
    hass = setup_umgebung
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz"},
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED



async def _einrichten(hass, **data):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz", **data},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entfernen_loescht_store_und_issues(setup_umgebung, hass_storage):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.energie_auswertung.repairs import async_fehler_melden

    hass = setup_umgebung
    entry = await _einrichten(hass)
    daten = await entry.runtime_data.store.async_load()
    daten.jahreswerte[2024] = {"netzbezug": 1.0}
    await entry.runtime_data.store.async_save(daten)
    await hass.async_block_till_done()
    schluessel = f"{DOMAIN}.{entry.entry_id}"
    assert schluessel in hass_storage
    async_fehler_melden(hass, "X")
    ir.async_create_issue(hass, DOMAIN, "karten_fehlen", is_fixable=False,
                          severity=ir.IssueSeverity.WARNING, translation_key="karten_fehlen",
                          translation_placeholders={"fehlend": "Mushroom"})
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert schluessel not in hass_storage
    reg = ir.async_get(hass)
    assert reg.async_get_issue(DOMAIN, "paperless_fehler") is None
    assert reg.async_get_issue(DOMAIN, "karten_fehlen") is None


async def test_paperless_issue_weg_ohne_paperless(setup_umgebung):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.energie_auswertung.repairs import async_fehler_melden

    hass = setup_umgebung
    async_fehler_melden(hass, "X")
    await _einrichten(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "paperless_fehler") is None


async def test_pv_start_nur_einmal_uebernommen(setup_umgebung):
    hass = setup_umgebung
    entry = await _einrichten(
        hass, sparten=["strom", "pv"], pv="sensor.pv",
        pv_start={"investition_eur": 1000, "inbetriebnahme": "2023-01-01"},
    )
    daten = await entry.runtime_data.store.async_load()
    assert daten.pv.investition_eur == 1000
    assert "pv_start" not in entry.data
    # Nutzer leert die PV-Daten; nach Neustart kommen sie nicht zurück
    daten.pv.investition_eur = None
    daten.pv.inbetriebnahme = None
    await entry.runtime_data.store.async_save(daten)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    daten = await entry.runtime_data.store.async_load()
    assert daten.pv.investition_eur is None and daten.pv.inbetriebnahme is None
