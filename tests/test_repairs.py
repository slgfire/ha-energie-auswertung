"""Tests für den Hinweis auf fehlende Dashboard-Karten."""

from unittest.mock import MagicMock

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.helpers import issue_registry as ir

from custom_components.energie_auswertung.const import DOMAIN
from custom_components.energie_auswertung.repairs import pruefe_karten


def _lovelace(hass, urls, mode="storage"):
    res = MagicMock()
    res.async_items.return_value = [{"url": u} for u in urls]

    async def _info():
        return {}

    res.async_get_info = _info
    data = MagicMock()
    data.resource_mode = mode
    data.resources = res
    hass.data[LOVELACE_DATA] = data


def _issue(hass):
    return ir.async_get(hass).async_get_issue(DOMAIN, "karten_fehlen")


async def test_issue_wenn_apexcharts_fehlt(hass):
    _lovelace(hass, ["/hacsfiles/lovelace-mushroom/mushroom.js"])
    await pruefe_karten(hass)
    issue = _issue(hass)
    assert issue is not None
    assert issue.translation_placeholders == {"fehlend": "ApexCharts-Card"}
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert issue.learn_more_url.endswith("#voraussetzungen")


async def test_kein_issue_wenn_beide_da(hass):
    _lovelace(hass, ["/x/ApexCharts-Card.js", "/x/Mushroom.js"])
    await pruefe_karten(hass)
    assert _issue(hass) is None


async def test_issue_wird_entfernt_wenn_karten_da(hass):
    _lovelace(hass, [])
    await pruefe_karten(hass)
    assert _issue(hass).translation_placeholders["fehlend"] == "ApexCharts-Card, Mushroom"
    _lovelace(hass, ["/a/apexcharts-card.js", "/m/mushroom.js"])
    await pruefe_karten(hass)
    assert _issue(hass) is None


async def test_yaml_modus_kein_issue(hass):
    _lovelace(hass, [], mode="yaml")
    await pruefe_karten(hass)
    assert _issue(hass) is None


async def test_ohne_lovelace_kein_issue(hass):
    await pruefe_karten(hass)
    assert _issue(hass) is None


async def test_fehler_beim_laden_kein_issue(hass):
    _lovelace(hass, [])

    async def _kaputt():
        raise RuntimeError("kaputt")

    hass.data[LOVELACE_DATA].resources.async_get_info = _kaputt
    await pruefe_karten(hass)
    assert _issue(hass) is None
