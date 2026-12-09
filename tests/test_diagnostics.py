"""Tests für Diagnose (erfundene Daten)."""

from datetime import date

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energie_auswertung.const import (
    CONF_NETZBEZUG,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    CONF_SPARTEN,
    DOMAIN,
)
from custom_components.energie_auswertung.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.energie_auswertung.models import Vertrag

TOKEN = "geheim-token-123"
URL = "http://paperless.test:8000"
MALO = "12345678901"
ZAEHLER = "1ABC0000000"


async def test_diagnose_schwaerzt_token_und_malo(setup_umgebung):
    hass = setup_umgebung
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_SPARTEN: ["strom"],
            CONF_NETZBEZUG: "sensor.netz",
            CONF_PAPERLESS_URL: URL,
            CONF_PAPERLESS_TOKEN: TOKEN,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    store = entry.runtime_data.store
    daten = await store.async_load()
    daten.vertraege.append(
        Vertrag(
            id="v1",
            sparte="strom",
            anbieter="Test",
            tarif="T",
            vertragsbeginn=date(2025, 1, 1),
            vertragsende=date(2025, 12, 31),
            arbeitspreis_ct=30,
            grundpreis_eur_monat=10,
            zaehler=ZAEHLER,
            malo_id=MALO,
        )
    )
    daten.jahreswerte[2024] = {"netzbezug": 1000.0}
    await store.async_save(daten)
    entry.runtime_data.coordinator.paperless_sync = (
        None,
        {"ok": True, "dokumente": 2, "url": URL, "token": TOKEN},
    )

    d = await async_get_config_entry_diagnostics(hass, entry)
    text = str(d)
    for geheim in (TOKEN, URL, MALO, ZAEHLER):
        assert geheim not in text
    assert d["anzahl"]["vertraege"] == 1
    assert d["anzahl"]["ist_werte"] == 0
    assert d["anzahl"]["eeg_abrechnungen"] == 0
    assert d["jahreswerte_jahre"] == [2024]
    assert d["letzter_sync"]["dokumente"] == 2
    assert d["konfig"][CONF_NETZBEZUG] == "sensor.netz"
