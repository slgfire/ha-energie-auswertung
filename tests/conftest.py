"""Gemeinsame Test-Fixtures."""

import pytest


@pytest.fixture
def setup_umgebung(recorder_mock, enable_custom_integrations, hass):
    """Recorder (In-Memory) und Custom-Integrationen aktivieren.

    Die Reihenfolge ist wichtig: recorder_mock muss vor hass angefordert werden
    (Abhängigkeit `recorder`), daher kein autouse für enable_custom_integrations.
    """
    return hass
