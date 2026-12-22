"""Tests für die Vorhersage Nachzahlung/Guthaben (erfundene Werte)."""

from datetime import date

import pytest

from custom_components.energie_auswertung.abschlag import (
    verbrauch_basis,
    vertragsjahr,
    vorhersage,
)

from .test_tarif import _v

GLEICH = [1 / 12] * 12


def _voll(kwh=100.0, bis=12):
    return {m: kwh for m in range(1, bis + 1)}


def test_volles_jahr_guthaben():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=10.0, bonus=100, abschlag_eur_monat=50)
    a = vorhersage(v, date(2026, 12, 31), 1.0, {2026: _voll()}, GLEICH, 1200)
    assert a.kosten_eur == 480.0  # 1200 kWh × 0,30 + 12 × 10; Bonus nicht enthalten
    assert a.abschlaege_eur == 600.0
    assert a.saldo_eur == 120.0
    assert a.abschlag_passend_eur == 40


def test_nachzahlung_negativ_und_abschlag_aufgerundet():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=10.5, abschlag_eur_monat=30)
    a = vorhersage(v, date(2026, 12, 31), 1.0, {2026: _voll()}, GLEICH, 1200)
    assert a.saldo_eur == -126.0
    assert a.abschlag_passend_eur == 41


def test_rest_des_jahres_wird_hochgerechnet():
    v = _v("a", "2026-01-01", "2026-12-31", ap=10.0, abschlag_eur_monat=10)
    # Jan–Mai je 100, Juni halb vorbei mit 50, Rest nach Profil
    werte = {**_voll(bis=5), 6: 50.0}
    a = vorhersage(v, date(2026, 6, 16), 0.5, {2026: werte}, GLEICH, 1200)
    assert a.kosten_eur == pytest.approx(120.0)


def test_vertrag_ueber_den_jahreswechsel():
    v = _v("a", "2025-10-01", "2026-09-30", ap=10.0, abschlag_eur_monat=10)
    a = vorhersage(
        v, date(2026, 3, 1), 0.0, {2025: _voll(200), 2026: _voll(bis=2)}, GLEICH, 1200
    )
    # 3 × 200 aus dem Vorjahr, 9 × 100 aus 2026
    assert a.kosten_eur == pytest.approx(150.0)
    assert (a.von, a.bis) == (date(2025, 10, 1), date(2026, 9, 30))


def test_angebrochener_monat_zaehlt_anteilig():
    v = _v("a", "2026-06-16", "2026-06-30", ap=10.0, gp=10.0, abschlag_eur_monat=20)
    a = vorhersage(v, date(2026, 6, 30), 1.0, {2026: _voll(bis=6)}, GLEICH, 1200)
    assert a.kosten_eur == 10.0
    assert a.abschlaege_eur == 10.0


def test_ohne_abschlag_oder_mit_luecke_keine_vorhersage():
    ohne = _v("a", "2026-01-01", "2026-12-31", ap=30.0)
    mit = _v("a", "2025-10-01", "2026-09-30", ap=30.0, abschlag_eur_monat=50)
    heute = date(2026, 3, 1)
    assert vorhersage(None, heute, 0, {2026: _voll()}, GLEICH, 1200) is None
    assert vorhersage(ohne, heute, 0, {2026: _voll()}, GLEICH, 1200) is None
    assert vorhersage(mit, heute, 0, {2025: {12: 100.0}, 2026: _voll()}, GLEICH, 1200) is None
    assert vorhersage(mit, heute, 0, {2025: _voll(), 2026: _voll()}, GLEICH, None) is None


def test_vertragsjahr_bei_langer_laufzeit_und_schalttag():
    lang = _v("a", "2024-05-01", "2030-04-30")
    assert vertragsjahr(lang, date(2026, 4, 30)) == (date(2025, 5, 1), date(2026, 4, 30))
    assert vertragsjahr(lang, date(2026, 5, 1)) == (date(2026, 5, 1), date(2027, 4, 30))
    kurz = _v("a", "2026-01-01", "2026-08-31")
    assert vertragsjahr(kurz, date(2026, 2, 1)) == (date(2026, 1, 1), date(2026, 8, 31))
    schalt = _v("a", "2024-02-29", "2027-02-28")
    assert vertragsjahr(schalt, date(2025, 3, 1)) == (date(2025, 3, 1), date(2026, 2, 28))


def test_basis_im_januar_aus_vorjahr_oder_annahme():
    jan, feb = date(2026, 1, 3), date(2026, 2, 1)
    assert verbrauch_basis(jan, 9999, _voll(), 3000) == 1200
    assert verbrauch_basis(jan, 9999, {12: 100.0}, 3000) == 3000
    assert verbrauch_basis(jan, 9999, {}, None) is None
    assert verbrauch_basis(feb, 1500, _voll(), 3000) == 1500
    assert verbrauch_basis(feb, 0, _voll(), 3000) is None
