"""Tests für die reine Kostenrechnung (erfundene Werte)."""

from datetime import date, datetime

import pytest

from custom_components.energie_auswertung.models import IstWert, Vertrag
from custom_components.energie_auswertung.tarif import (
    bonus_offen,
    jahreskosten,
    kosten_zeitraum,
    kuendigung_naechste,
    profil,
    prognose,
    vertrag_am,
)


def _v(id_, beginn, ende, ap=0.0, gp=0.0, bonus=0.0, sparte="strom", **kw):
    return Vertrag(
        id=id_,
        sparte=sparte,
        anbieter=kw.pop("anbieter", f"Anbieter {id_}"),
        tarif="Test",
        vertragsbeginn=date.fromisoformat(beginn),
        vertragsende=date.fromisoformat(ende),
        arbeitspreis_ct=ap,
        grundpreis_eur_monat=gp,
        bonus_eur=bonus,
        **kw,
    )


def test_ein_jahresvertrag_wie_jinja():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=12.0, bonus=120)
    k = kosten_zeitraum({m: 100 for m in range(1, 7)}, [v], "strom", 2026, date(2026, 6, 30))
    assert k.eur == round(600 * 0.30 + 12 * 6 - 120 * 181 / 365, 2) == 192.49
    assert k.effektiv_ct == round(192.49 / 600 * 100, 2)
    assert k.kwh == 600
    assert k.tage_ohne_vertrag == 0


def test_preiswechsel_zur_monatsmitte():
    v1 = _v("g1", "2026-01-01", "2026-03-15", ap=10.0, sparte="gas")
    v2 = _v("g2", "2026-03-16", "2026-12-31", ap=20.0, sparte="gas")
    k = kosten_zeitraum({3: 310}, [v1, v2], "gas", 2026, date(2026, 3, 31))
    assert k.eur == pytest.approx(310 * 15 / 31 * 0.10 + 310 * 16 / 31 * 0.20)
    assert k.eur == 47.0


def test_laufender_monat_verteilt_auf_tage_bis():
    # 10 Tage gemessen, Wechsel nach Tag 4 → 4/10 zu 10 ct, 6/10 zu 20 ct
    v1 = _v("a", "2026-01-01", "2026-03-04", ap=10.0)
    v2 = _v("b", "2026-03-05", "2026-12-31", ap=20.0)
    k = kosten_zeitraum({3: 100, 4: 999}, [v1, v2], "strom", 2026, date(2026, 3, 10))
    assert k.eur == 4.0 + 12.0
    assert k.kwh == 100


def test_luecke_zaehlt_tage_ohne_vertrag():
    v = _v("a", "2026-02-01", "2026-12-31", ap=10.0, gp=28.0)
    k = kosten_zeitraum({1: 100, 2: 100}, [v], "strom", 2026, date(2026, 2, 28))
    assert k.tage_ohne_vertrag == 31
    assert k.eur == 10.0 + 28.0
    assert k.kwh == 200


def test_ueberlappung_kein_doppelzaehlen():
    v1 = _v("a", "2026-01-01", "2026-12-31", ap=10.0, gp=10.0)
    v2 = _v("b", "2026-01-01", "2026-12-31", ap=10.0, gp=10.0)
    k = kosten_zeitraum({1: 100}, [v1, v2], "strom", 2026, date(2026, 1, 31))
    assert k.eur == 10.0 + 10.0


def test_vertrag_am_spaetester_beginn_gewinnt():
    alt = _v("alt", "2026-01-01", "2026-12-31")
    neu = _v("neu", "2026-06-01", "2027-05-31")
    gas = _v("gas", "2026-07-01", "2027-06-30", sparte="gas")
    vs = [neu, alt, gas]
    assert vertrag_am(vs, "strom", date(2026, 5, 31)) is alt
    assert vertrag_am(vs, "strom", date(2026, 7, 1)) is neu
    assert vertrag_am(vs, "strom", date(2025, 12, 31)) is None


def test_andere_sparte_wird_ignoriert():
    v = _v("g", "2026-01-01", "2026-12-31", ap=10.0, gp=10.0, sparte="gas")
    k = kosten_zeitraum({1: 100}, [v], "strom", 2026, date(2026, 1, 31))
    assert k.eur == 0
    assert k.tage_ohne_vertrag == 31


def test_bis_in_spaeterem_jahr_heisst_ganzes_jahr():
    v = _v("a", "2025-01-01", "2025-12-31", gp=10.0)
    k = kosten_zeitraum({}, [v], "strom", 2025, date(2026, 3, 1))
    assert k.eur == 120.0
    assert k.effektiv_ct is None


def test_prognose_jahresanfang_ohne_division_durch_null():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=12.0)
    k, kwh = prognose({}, [v], "strom", 2026, datetime(2026, 1, 1, 0, 30), profil(None))
    assert kwh == 0
    assert k.eur == 144.0


def test_prognose_januar_nutzt_vorjahresverbrauch():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=12.0, bonus=200)
    p = [1 / 12] * 12
    # Neujahr ohne Messwerte: ganzes Jahr nach Vorjahr statt nur Grundpreis minus Bonus
    k, kwh = prognose({}, [v], "strom", 2026, datetime(2026, 1, 1), p, januar_kwh=1200)
    assert kwh == 1200
    assert k.eur == pytest.approx(1200 * 0.30 + 144 - 200, abs=0.01)
    # Mitte Januar: Gemessenes plus Rest des Vorjahresprofils
    k, kwh = prognose({1: 80}, [v], "strom", 2026, datetime(2026, 1, 16, 12), p, januar_kwh=1200)
    assert kwh == 80 + 1150
    assert k.kwh == pytest.approx(1230, abs=0.01)
    # Ab Februar zählt nur noch die Hochrechnung
    ohne, _ = prognose({1: 80}, [v], "strom", 2026, datetime(2026, 2, 1), p)
    mit, _ = prognose({1: 80}, [v], "strom", 2026, datetime(2026, 2, 1), p, januar_kwh=1200)
    assert mit == ohne


def test_prognose_jahresmitte_linear():
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.0, gp=12.0)
    monate = {m: 100 for m in range(1, 7)}
    k, kwh = prognose(monate, [v], "strom", 2026, datetime(2026, 7, 1, 0, 0), profil(None))
    erwartet_kwh = 600 * 365 / 181
    assert kwh == round(erwartet_kwh)
    assert k.eur == round(erwartet_kwh * 0.30 + 144, 2)


def test_prognose_laufender_monat_hochgerechnet_wenn_messwert_niedriger():
    v = _v("a", "2026-01-01", "2026-12-31", ap=10.0)
    p = [1 / 12] * 12
    # 15.1. 00:00 → anteil = 1/12 * 14/31; 100 kWh gemessen, Prognose ~2657 kWh
    k, kwh = prognose({1: 100}, [v], "strom", 2026, datetime(2026, 1, 15), p)
    erwartet = 100 / (1 / 12 * 14 / 31)
    assert kwh == round(erwartet)
    assert k.kwh == pytest.approx(erwartet, abs=0.01)


def test_profil_linear_ohne_vorjahr():
    p = profil(None)
    assert len(p) == 12
    assert sum(p) == pytest.approx(1.0, abs=1e-9)
    assert p[0] == pytest.approx(31 / 365)
    assert p[1] == pytest.approx(28 / 365)
    # unvollständiges Vorjahr → linear
    assert profil({m: 10 for m in range(1, 12)}) == p
    assert profil({**{m: 10 for m in range(1, 13)}, 5: 0}) == p


def test_profil_aus_vorjahr():
    vorjahr = {m: float(m) for m in range(1, 13)}
    p = profil(vorjahr)
    assert sum(p) == pytest.approx(1.0, abs=1e-9)
    assert p[11] == pytest.approx(12 / 78)


def test_schaltjahr_2028():
    v = _v("a", "2028-01-01", "2028-12-31", bonus=100.0)
    k = kosten_zeitraum({}, [v], "strom", 2028, date(2028, 12, 31))
    assert -k.eur == pytest.approx(100.0, abs=0.01)
    assert k.tage_ohne_vertrag == 0


def test_kuendigung_naechste_ignoriert_gekuendigte():
    heute = date(2026, 12, 8)
    a = _v("a", "2026-01-01", "2026-12-31", kuendigung_bis=date(2026, 12, 10), gekuendigt=True)
    b = _v("b", "2026-01-01", "2027-03-31", kuendigung_bis=date(2027, 2, 28))
    c = _v("c", "2026-01-01", "2027-01-31", kuendigung_bis=date(2026, 12, 31))
    d = _v("d", "2025-01-01", "2026-06-30", kuendigung_bis=date(2026, 5, 31))
    e = _v("e", "2025-01-01", "2026-12-31")
    assert kuendigung_naechste([a, b, c, d, e], heute) is c
    assert kuendigung_naechste([a, d, e], heute) is None
    assert kuendigung_naechste([_v("f", "2026-01-01", "2026-12-31", kuendigung_bis=heute)], heute).id == "f"


def test_bonus_offen_nach_92_tagen():
    heute = date(2026, 12, 8)
    grenze = date(2026, 9, 7)  # heute - 92 Tage
    alt = _v("alt", "2025-01-01", date(2026, 9, 6).isoformat(), bonus=50)
    genau = _v("genau", "2025-01-01", grenze.isoformat(), bonus=50)
    bezahlt = _v("bez", "2025-01-01", "2026-01-31", bonus=50, bonus_ausgezahlt_eur=50.0)
    ohne = _v("ohne", "2025-01-01", "2026-01-31")
    assert bonus_offen([alt, genau, bezahlt, ohne], heute) == [alt]


def test_jahreskosten_ist_wert_gewinnt():
    v = _v("a", "2025-01-01", "2025-12-31", ap=30.0, gp=12.0, anbieter="Vertrag GmbH")
    ist = IstWert(jahr=2025, sparte="strom", verbrauch_kwh=2000, kosten_effektiv_eur=650.0, anbieter="Rechnung AG")
    anderes = IstWert(jahr=2025, sparte="gas", verbrauch_kwh=9, kosten_effektiv_eur=9.0)
    r = jahreskosten(2025, "strom", {1: 100}, [v], [anderes, ist])
    assert r == {
        "kwh": 2000,
        "eur": 650.0,
        "effektiv_ct": 32.5,
        "quelle": "rechnung",
        "anbieter": "Rechnung AG",
    }
    ohne_name = IstWert(jahr=2025, sparte="strom", verbrauch_kwh=2000, kosten_effektiv_eur=650.0)
    assert jahreskosten(2025, "strom", {}, [v], [ohne_name])["anbieter"] == "Vertrag GmbH"


def test_jahreskosten_berechnet():
    v = _v("a", "2025-01-01", "2025-12-31", ap=30.0, gp=12.0, anbieter="Vertrag GmbH")
    r = jahreskosten(2025, "strom", {m: 100 for m in range(1, 13)}, [v], [])
    assert r == {
        "kwh": 1200,
        "eur": 504.0,
        "effektiv_ct": 42.0,
        "quelle": "berechnet",
        "anbieter": "Vertrag GmbH",
    }
    leer = jahreskosten(2025, "strom", {}, [], [])
    assert leer["anbieter"] == ""
    assert leer["effektiv_ct"] is None



def test_prognose_laufender_monat_nimmt_messwert_wenn_hoeher():
    v = _v("a", "2026-01-01", "2026-12-31", ap=10.0)
    p = profil(None)
    # 28.2. 00:00: anteil = (31 + 27) / 365; Februar gemessen 500 kWh > Hochrechnung ~246 kWh
    k, kwh = prognose({1: 10, 2: 500}, [v], "strom", 2026, datetime(2026, 2, 28), p)
    hoch = 510 / (58 / 365)
    assert kwh == round(hoch)
    # Gemessenes bleibt, nur der Rest des Jahres wird hochgerechnet → Summe = Prognose
    assert k.kwh == pytest.approx(hoch, abs=0.01)


def test_prognose_kwh_und_kosten_passen_zusammen():
    # Verlauf weicht vom Vorjahresprofil ab; Kosten müssen trotzdem auf der
    # angezeigten kWh-Prognose beruhen (laufender Monat nicht doppelt)
    v = _v("a", "2026-01-01", "2026-12-31", ap=30.48, gp=14.05)
    p = profil({m: 100 + 50 * (m == 12) for m in range(1, 13)})
    monate = {m: 150 for m in range(1, 12)} | {12: 120}
    k, kwh = prognose(monate, [v], "strom", 2026, datetime(2026, 12, 9, 12), p)
    assert k.kwh == pytest.approx(kwh, abs=0.5)
    assert k.eur == pytest.approx(k.kwh * 0.3048 + 12 * 14.05, abs=0.01)
