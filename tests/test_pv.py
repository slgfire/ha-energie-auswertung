from datetime import date, timedelta

from custom_components.energie_auswertung.models import EegAbrechnung, IstWert, PvAnlage, Vertrag
from custom_components.energie_auswertung.pv import (
    amortisation,
    autarkiegrad,
    eigenverbrauchsquote,
)


def _strom(beginn, ende, ap, id="s"):
    return Vertrag(
        id=id, sparte="strom", anbieter="X", tarif="T",
        vertragsbeginn=beginn, vertragsende=ende,
        arbeitspreis_ct=ap, grundpreis_eur_monat=10,
    )


def test_quote_und_autarkie():
    assert eigenverbrauchsquote(9000, 5000) == 44.4
    assert autarkiegrad(9000, 5000, 1500) == 72.7
    assert eigenverbrauchsquote(0, 0) is None
    assert autarkiegrad(0, 0, 0) is None


def test_amortisation_rechnet_wie_bisher():
    anlage = PvAnlage(
        inbetriebnahme=date(2024, 5, 1), investition_eur=11000, eeg_verguetung_ct=8.0
    )
    v = [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)]
    r = amortisation(
        anlage, {2025: {"pv": 9000, "einspeisung": 5000, "netzbezug": 1500}},
        v, date(2026, 12, 8),
    )
    assert r["investition_netto_eur"] == 11000
    j = r["jahre"][0]
    assert j["eigenverbrauch_kwh"] == 4000
    assert j["einspeisung_kwh"] == 5000
    assert j["arbeitspreis_ct"] == 30.0
    assert j["ersparnis_eur"] == 1200.0
    assert j["einspeisung_eur"] == 400.0
    assert j["ertrag_eur"] == 1600.0
    assert j["laufend"] is False
    assert r["amortisiert_eur"] == 1600.0
    assert r["rest_eur"] == 9400.0
    assert r["prozent"] == round(1600 / 11000 * 100, 1)
    assert r["ertrag_pro_jahr_eur"] == 1600.0
    assert r["rest_jahre"] == round(9400 / 1600, 1)
    assert r["amortisiert_ca"] == (date(2026, 12, 8) + timedelta(days=5.9 * 365.25)).isoformat()


def test_amortisation_ohne_stromvertrag_kein_default():
    anlage = PvAnlage(
        inbetriebnahme=date(2024, 5, 1), investition_eur=11000, eeg_verguetung_ct=8.0
    )
    r = amortisation(
        anlage, {2025: {"pv": 9000, "einspeisung": 5000}}, [], date(2026, 12, 8)
    )
    j = r["jahre"][0]
    assert j["arbeitspreis_ct"] is None
    assert j["ersparnis_eur"] == 0
    assert j["einspeisung_eur"] == 400.0
    assert j["hinweis"] == "kein Stromvertrag hinterlegt"
    assert r["ertrag_pro_jahr_eur"] == 400.0


def test_eeg_satz_aus_neuester_abrechnung():
    anlage = PvAnlage(
        investition_eur=1000, eeg_verguetung_ct=8.0,
        eeg_abrechnungen=[
            EegAbrechnung(None, date(2024, 12, 31), 1000, 80.0),
            EegAbrechnung(None, date(2025, 12, 31), 2000, 150.0),
        ],
    )
    r = amortisation(anlage, {2025: {"pv": 3000, "einspeisung": 2000}}, [], date(2026, 1, 5))
    assert r["jahre"][0]["einspeisung_eur"] == 150.0  # 7.5 ct


def test_ap_naechster_vertrag_und_laufend_und_vorjahre():
    anlage = PvAnlage(inbetriebnahme=date(2025, 3, 1), investition_eur=1000, gutschriften_eur=200)
    v = [_strom(date(2026, 1, 1), date(2026, 12, 31), 35.0)]
    w = {
        2024: {"pv": 999, "einspeisung": 0},
        2025: {"pv": 1000, "einspeisung": 400},
        2026: {"pv": 500, "einspeisung": 100},
    }
    r = amortisation(anlage, w, v, date(2026, 6, 1))
    assert [j["laufend"] for j in r["jahre"]] == [False, True]
    assert r["jahre"][0]["arbeitspreis_ct"] == 35.0  # nächster Vertrag
    assert r["investition_netto_eur"] == 800
    assert r["ertrag_pro_jahr_eur"] == round(600 * 0.35, 2)  # 2025, EEG None


def test_ohne_investition():
    r = amortisation(PvAnlage(), {2025: {"pv": 10, "einspeisung": 5}}, [], date(2026, 1, 1))
    assert r["prozent"] is None
    assert r["investition_netto_eur"] is None
    assert r["rest_jahre"] is None



def test_einspeisung_groesser_als_pv_wird_begrenzt():
    # z. B. fehlerhafte Zählerzuordnung: mehr Einspeisung als Erzeugung
    assert eigenverbrauchsquote(1000, 1500) == 0.0
    assert autarkiegrad(1000, 1500, 2000) == 0.0
    assert autarkiegrad(1000, 1500, 0) is None
    r = amortisation(
        PvAnlage(investition_eur=1000, eeg_verguetung_ct=10.0),
        {2025: {"pv": 1000, "einspeisung": 1500}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)],
        date(2026, 1, 5),
    )
    j = r["jahre"][0]
    assert j["eigenverbrauch_kwh"] == 0 and j["ersparnis_eur"] == 0.0
    assert j["ertrag_eur"] == 150.0 and r["ertrag_pro_jahr_eur"] == 150.0


def test_ap_aus_abrechnung_wenn_kein_vertrag_im_jahr():
    # 2025 gibt es nur eine Abrechnung (Ist-Wert) mit Arbeitspreis, keinen Vertrag
    anlage = PvAnlage(inbetriebnahme=date(2024, 11, 28), investition_eur=1000)
    v = [_strom(date(2026, 1, 1), date(2026, 12, 31), 30.48)]
    ist = [IstWert(jahr=2025, sparte="strom", verbrauch_kwh=1343,
                   kosten_effektiv_eur=440.2, arbeitspreis_ct=37.17),
           IstWert(jahr=2025, sparte="gas", verbrauch_kwh=1, kosten_effektiv_eur=1,
                   arbeitspreis_ct=99.0)]
    w = {2025: {"pv": 1000, "einspeisung": 400}, 2026: {"pv": 500, "einspeisung": 100}}
    r = amortisation(anlage, w, v, date(2026, 6, 1), ist)
    assert [j["arbeitspreis_ct"] for j in r["jahre"]] == [37.17, 30.48]


def test_eigenverbrauchsverguetung_eeg_2009():
    # § 33 Abs. 2 EEG 2009: auch selbst verbrauchter Strom wird vergütet
    anlage = PvAnlage(
        investition_eur=20000, eeg_verguetung_ct=43.01, eigenverbrauch_verguetung_ct=25.01
    )
    r = amortisation(
        anlage,
        {2025: {"pv": 10000, "einspeisung": 6000}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)],
        date(2026, 1, 5),
    )
    j = r["jahre"][0]
    assert j["ersparnis_eur"] == 1200.0
    assert j["einspeisung_eur"] == 2580.6
    assert j["eigenverbrauch_verguetung_eur"] == 1000.4
    assert j["ertrag_eur"] == 4781.0
    assert r["ertrag_pro_jahr_eur"] == 4781.0
    assert r["eeg_anteil_prozent"] is None


def test_mischanlage_nur_anteil_verguetet():
    anlage = PvAnlage(
        investition_eur=20000, eeg_verguetung_ct=43.01,
        eigenverbrauch_verguetung_ct=25.01, eeg_anteil_prozent=80,
    )
    r = amortisation(
        anlage,
        {2025: {"pv": 10000, "einspeisung": 6000}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)],
        date(2026, 1, 5),
    )
    j = r["jahre"][0]
    # Ersparnis (vermiedener Netzbezug) bleibt voll, nur die Vergütung wird gekürzt
    assert j["ersparnis_eur"] == 1200.0
    assert j["einspeisung_eur"] == 2064.48
    assert j["eigenverbrauch_verguetung_eur"] == 800.32
    assert j["ertrag_eur"] == 4064.8
    assert r["ertrag_pro_jahr_eur"] == 4064.8
    assert r["eeg_anteil_prozent"] == 80


def test_ohne_neue_felder_keine_eigenverbrauchsverguetung():
    r = amortisation(
        PvAnlage(investition_eur=1000, eeg_verguetung_ct=8.0),
        {2025: {"pv": 1000, "einspeisung": 500}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)],
        date(2026, 1, 5),
    )
    j = r["jahre"][0]
    assert j["eigenverbrauch_verguetung_eur"] == 0.0
    assert j["ertrag_eur"] == 150.0 + 40.0


def test_gutschriften_hoeher_als_investition():
    # Issue #4: Anlage von 2009, Gutschriften übersteigen die Investition
    anlage = PvAnlage(
        inbetriebnahme=date(2009, 6, 1), investition_eur=20623, gutschriften_eur=42128,
        eeg_verguetung_ct=43.01, eigenverbrauch_verguetung_ct=25.01,
    )
    r = amortisation(
        anlage,
        {2025: {"pv": 10000, "einspeisung": 6000}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)],
        date(2026, 1, 5),
    )
    assert r["prozent"] == 227.5
    assert r["investition_netto_eur"] == -21505
    assert r["rest_eur"] == 0
    assert r["rest_jahre"] == 0.0
    # schon vor den erfassten Jahren amortisiert: kein Datum statt „heute“
    assert r["amortisiert_ca"] is None


def test_amortisiert_innerhalb_der_erfassten_jahre():
    anlage = PvAnlage(inbetriebnahme=date(2024, 1, 1), investition_eur=1000, eeg_verguetung_ct=10.0)
    w = {2024: {"pv": 6000, "einspeisung": 6000}, 2025: {"pv": 6000, "einspeisung": 6000}}
    r = amortisation(anlage, w, [], date(2026, 1, 5))
    assert r["prozent"] == 120.0
    assert r["rest_eur"] == 0
    # 400 von 600 € im Jahr 2025 → nach 2/3 des Jahres
    assert r["amortisiert_ca"] == "2025-09-01"


def test_prozent_zaehlt_gutschriften_als_ertrag():
    anlage = PvAnlage(inbetriebnahme=date(2025, 1, 1), investition_eur=1000, gutschriften_eur=200)
    r = amortisation(
        anlage, {2025: {"pv": 1000, "einspeisung": 0}},
        [_strom(date(2025, 1, 1), date(2025, 12, 31), 30.0)], date(2026, 1, 5),
    )
    assert r["amortisiert_eur"] == 300.0
    assert r["prozent"] == 50.0  # (300 + 200) / 1000
    assert r["rest_eur"] == 500.0
