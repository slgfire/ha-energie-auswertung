"""services.yaml mit dem YAML-Lader von Home Assistant prüfen."""

from pathlib import Path

from homeassistant.util.yaml import load_yaml_dict

SERVICES = Path(__file__).parents[1] / "custom_components/energie_auswertung/services.yaml"


def test_services_yaml_ohne_doppelte_schluessel(caplog):
    dienste = load_yaml_dict(str(SERVICES))
    assert "duplicate key" not in caplog.text
    zahl = dienste["vertrag_eintragen"]["fields"]["annahme_kwh"]["selector"]["number"]
    assert zahl["unit_of_measurement"] == "kWh/a"
