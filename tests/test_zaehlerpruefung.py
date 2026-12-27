"""Tests für die Zählerprüfung (Reparatur-Hinweise)."""

from datetime import timedelta

from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energie_auswertung.const import CONF_NETZBEZUG, CONF_SPARTEN, DOMAIN
from custom_components.energie_auswertung.statistik import bereinigte_aenderungen
from custom_components.energie_auswertung.zaehlerpruefung import (
    async_zaehler_pruefen,
    zaehler_issues_loeschen,
)

NETZ = "sensor.netz"
SPRUNG = f"zaehler_sprung_{NETZ}"
STILL = f"zaehler_still_{NETZ}"


def test_funde_werden_gesammelt():
    zeilen = [
        {"start": 0.0, "state": 2717.0, "change": 0.2},
        {"start": 3600.0, "state": 2717.6, "change": 2717.6},
        {"start": 7200.0, "state": 2718.0, "change": 0.4},
    ]
    funde = []
    bereinigte_aenderungen(zeilen, 0.5, NETZ, funde)
    ((ts, gemeldet, echt),) = funde
    assert ts == 3600.0 and gemeldet == 2717.6 and round(echt, 3) == 0.6


async def _statistik(hass, mit_sprung: bool):
    basis = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=10)
    sprung = 1005.4 if mit_sprung else 0.4
    daten = [
        {"start": basis, "sum": 5.0, "state": 1005.0},
        {"start": basis + timedelta(hours=1), "sum": 5.0 + sprung, "state": 1005.4},
        {"start": basis + timedelta(hours=2), "sum": 6.0 + sprung, "state": 1006.4},
    ]
    meta = {
        "mean_type": StatisticMeanType.NONE,
        "has_sum": True,
        "name": None,
        "source": "recorder",
        "statistic_id": NETZ,
        "unit_class": None,
        "unit_of_measurement": "kWh",
    }
    async_import_statistics(hass, meta, daten)
    await async_wait_recording_done(hass)


def _entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}
    )
    entry.add_to_hass(hass)
    return entry


async def test_scheinsprung_gibt_hinweis_und_verschwindet(setup_umgebung):
    hass = setup_umgebung
    hass.states.async_set(NETZ, "1006.4", {"friendly_name": "Netzbezug"})
    await _statistik(hass, mit_sprung=True)
    entry = _entry(hass)
    await async_zaehler_pruefen(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, SPRUNG)
    assert issue is not None
    p = issue.translation_placeholders
    assert p["zaehler"] == "Netzbezug" and p["anzahl"] == "1" and p["menge"] == "1.005 kWh"
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is None

    zaehler_issues_loeschen(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, SPRUNG) is None


async def test_ohne_sprung_kein_hinweis(setup_umgebung):
    hass = setup_umgebung
    hass.states.async_set(NETZ, "1006.4")
    await _statistik(hass, mit_sprung=False)
    entry = _entry(hass)
    ir.async_create_issue(hass, DOMAIN, SPRUNG, is_fixable=False,
                          severity=ir.IssueSeverity.WARNING, translation_key="zaehler_sprung")
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, SPRUNG) is None


async def test_zaehler_steht_still(setup_umgebung, freezer):
    hass = setup_umgebung
    hass.states.async_set(NETZ, "unavailable")
    entry = _entry(hass)
    freezer.tick(timedelta(hours=71))
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is None
    freezer.tick(timedelta(hours=2))
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is not None
    hass.states.async_set(NETZ, "1000")
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is None


async def test_unveraenderter_wert_bei_lebendem_geraet(setup_umgebung, freezer):
    """Einspeisung im Winter: Der Wert steht, andere Sensoren des Geräts melden weiter."""
    hass = setup_umgebung
    entry = _entry(hass)
    geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("test", "wechselrichter")}
    )
    reg = er.async_get(hass)
    for name in ("netz", "leistung"):
        reg.async_get_or_create(
            "sensor", "test", name, suggested_object_id=name, device_id=geraet.id
        )
    hass.states.async_set(NETZ, "1000")
    hass.states.async_set("sensor.leistung", "50")
    freezer.tick(timedelta(hours=73))

    # Das ganze Gerät schweigt: Hinweis
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is not None

    # Ein nicht verfügbarer Nachbar ist kein Lebenszeichen
    hass.states.async_set("sensor.leistung", "unavailable")
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is not None

    # Das Gerät meldet wieder, der Zähler bleibt gleich: kein Hinweis
    hass.states.async_set("sensor.leistung", "60")
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is None

    # Der Zähler selbst ist nicht verfügbar: Hinweis trotz lebendem Gerät
    hass.states.async_set(NETZ, "unavailable")
    freezer.tick(timedelta(hours=73))
    hass.states.async_set("sensor.leistung", "70")
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is not None


async def test_nicht_verfuegbar_mit_importierter_statistik(setup_umgebung, freezer):
    """Import per recorder/import_statistics: Die Entität ist absichtlich nicht verfügbar."""
    hass = setup_umgebung
    entry = _entry(hass)
    hass.states.async_set(NETZ, "unavailable")
    freezer.tick(timedelta(hours=100))
    await _statistik(hass, mit_sprung=False)  # letzte Zeile vor 8 Stunden
    await async_zaehler_pruefen(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, STILL) is None

    # Der Import bleibt aus: Hinweis mit dem Ende der letzten Statistikzeile
    ende = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=7)
    freezer.tick(timedelta(hours=73))
    await async_zaehler_pruefen(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, STILL)
    assert issue is not None
    assert issue.translation_placeholders["seit"] == dt_util.as_local(ende).strftime(
        "%d.%m.%Y %H:%M"
    )
