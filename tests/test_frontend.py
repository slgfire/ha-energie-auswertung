"""Tests für die Auslieferung des Frontend-Moduls."""

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_NETZBEZUG,
    CONF_SPARTEN,
    DOMAIN,
)

URL = "/energie_auswertung/energie-auswertung.js"


async def test_js_wird_registriert(setup_umgebung, hass_client):
    hass = setup_umgebung
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: "sensor.netz"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = await hass_client()
    antwort = await client.get(URL)
    assert antwort.status == 200
    text = await antwort.text()
    assert "energie-zeitstrahl-card" in text
    assert "ll-strategy-dashboard-energie-auswertung" in text
    assert 'definiere("energie-vergleich-card"' in text
    # Wärmepumpe am Zwischenzähler bekommt eine Kachel
    assert "reg.waermepumpe_anteil_stromkosten" in text
    # Fehler nur im Dialog, nicht zusätzlich als Toast (notifyOnError=false)
    assert "daten, undefined, false, true)" in text

    urls = hass.data["frontend_extra_module_url"].urls
    assert any(u.startswith(f"{URL}?v=") for u in urls)
