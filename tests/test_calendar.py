"""Tests für den Fristen-Kalender (erfundene Werte)."""

from datetime import date

from homeassistant.helpers import entity_registry as er

from custom_components.energie_auswertung.calendar import termine
from custom_components.energie_auswertung.const import CONF_NETZBEZUG, CONF_SPARTEN, DOMAIN
from custom_components.energie_auswertung.models import EnergieDaten

from .test_sensor import NETZ, _einrichten, _monate, _v, umgebung  # noqa: F401
from .test_statistik import _importiere


def test_termine_ohne_frist_bei_gekuendigt():
    offen = _v("a", "2026-01-01", "2026-12-31", kuendigung_bis=date(2026, 11, 30))
    weg = _v("b", "2025-01-01", "2025-12-31", kuendigung_bis=date(2025, 11, 30), gekuendigt=True)
    t = termine([offen, weg])
    assert [(e.start, e.uid) for e in t] == [
        (date(2025, 12, 31), "b_ende"),
        (date(2026, 11, 30), "a_frist"),
        (date(2026, 12, 31), "a_ende"),
    ]
    assert t[1].summary == "Strom: Kündigungsfrist (Test Energie)"
    assert t[1].end == date(2026, 12, 1)
    assert termine([offen], en=True)[0].summary == "Electricity: cancel by today (Test Energie)"


async def test_kalender_entitaet(umgebung):  # noqa: F811
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    v = _v("a", "2026-01-01", "2026-12-31", kuendigung_bis=date(2026, 11, 30),
           zaehler="Z-TEST-1", malo_id="DE0000TESTMALO")
    entry = await _einrichten(
        hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ}, EnergieDaten([v])
    )
    eid = er.async_get(hass).async_get_entity_id(
        "calendar", DOMAIN, f"{entry.entry_id}_fristen"
    )
    st = hass.states.get(eid)
    assert st.state == "off"
    assert st.attributes["start_time"].startswith("2026-11-30")
    antwort = await hass.services.async_call(
        "calendar",
        "get_events",
        {"start_date_time": "2026-12-01 00:00:00", "end_date_time": "2027-01-01 00:00:00"},
        target={"entity_id": eid},
        blocking=True,
        return_response=True,
    )
    ereignisse = antwort[eid]["events"]
    assert len(ereignisse) == 1  # Frist vom 30.11. endet mit Beginn des Zeitraums
    assert "TEST" not in str(antwort).replace("Test Energie", "")


async def test_kalender_ohne_vertraege(umgebung):  # noqa: F811
    hass = umgebung
    await _importiere(hass, _monate(100.0), entity=NETZ)
    await _einrichten(hass, {CONF_SPARTEN: ["strom"], CONF_NETZBEZUG: NETZ})
    assert [s.state for s in hass.states.async_all("calendar")] == ["off"]
