"""Reine PV-Rechnung (Eigenverbrauch, Autarkie, Amortisation)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .models import IstWert, PvAnlage, Vertrag
from .tarif import vertrag_am


def eigenverbrauchsquote(pv_kwh: float, einspeisung_kwh: float) -> float | None:
    """Anteil des selbst genutzten PV-Stroms in Prozent."""
    if pv_kwh <= 0:
        return None
    return round(max(pv_kwh - einspeisung_kwh, 0) / pv_kwh * 100, 1)


def autarkiegrad(
    pv_kwh: float, einspeisung_kwh: float, netzbezug_kwh: float
) -> float | None:
    """Anteil des Verbrauchs, der nicht aus dem Netz kommt, in Prozent."""
    eigen = max(pv_kwh - einspeisung_kwh, 0)
    verbrauch = eigen + netzbezug_kwh
    if verbrauch <= 0:
        return None
    return round(eigen / verbrauch * 100, 1)


def _arbeitspreis(
    vertraege: list[Vertrag], jahr: int, ist_werte: list[IstWert] | None = None
) -> float | None:
    """Arbeitspreis am 1.7.; sonst aus der Strom-Abrechnung des Jahres;
    sonst der zeitlich nächste Stromvertrag."""
    stichtag = date(jahr, 7, 1)
    v = vertrag_am(vertraege, "strom", stichtag)
    if v is None:
        for i in ist_werte or []:
            if i.sparte == "strom" and i.jahr == jahr and i.arbeitspreis_ct:
                return i.arbeitspreis_ct
        strom = [x for x in vertraege if x.sparte == "strom"]
        v = min(strom, key=lambda x: abs((x.vertragsbeginn - stichtag).days), default=None)
    return None if v is None else v.arbeitspreis_ct


def _eeg_satz(anlage: PvAnlage) -> float | None:
    """EEG-Satz in ct/kWh; neueste Abrechnung hat Vorrang."""
    for a in sorted(anlage.eeg_abrechnungen, key=lambda a: a.bis, reverse=True):
        if a.einspeisung_kwh > 0:
            return round(a.verguetung_eur / a.einspeisung_kwh * 100, 3)
    return anlage.eeg_verguetung_ct


def _schwelle_erreicht(
    jahre: list[dict[str, Any]], netto: float, ab: date | None, heute: date
) -> str | None:
    """Ungefährer Tag, an dem die Erträge die Netto-Investition erreicht haben.

    None, wenn das schon vor den erfassten Jahren war (z. B. durch Gutschriften).
    """
    if netto <= 0:
        return None
    summe = 0.0
    for j in jahre:
        ertrag = j["ertrag_eur"]
        if ertrag > 0 and summe + ertrag >= netto:
            start = date(j["jahr"], 1, 1)
            if ab is not None and ab > start:
                start = ab
            ende = heute if j["laufend"] else date(j["jahr"], 12, 31)
            anteil = (netto - summe) / ertrag
            return (start + timedelta(days=round((ende - start).days * anteil))).isoformat()
        summe += ertrag
    return None


def amortisation(
    anlage: PvAnlage,
    jahreswerte: dict[int, dict[str, float]],
    vertraege: list[Vertrag],
    heute: date,
    ist_werte: list[IstWert] | None = None,
) -> dict[str, Any]:
    """Ertrag je Jahr und Amortisation der Anlage."""
    eeg = _eeg_satz(anlage)
    ev_satz = anlage.eigenverbrauch_verguetung_ct
    # Mischanlage: nur dieser Anteil wird vom Netzbetreiber vergütet
    anteil = 1.0 if anlage.eeg_anteil_prozent is None else anlage.eeg_anteil_prozent / 100

    def verguetung(einsp_kwh: float, eigen_kwh: float) -> tuple[float, float]:
        """(Einspeisevergütung €, Eigenverbrauchsvergütung €)."""
        return (
            einsp_kwh * anteil * (eeg or 0) / 100,
            eigen_kwh * anteil * (ev_satz or 0) / 100,
        )

    ab = anlage.inbetriebnahme.year if anlage.inbetriebnahme else None
    jahre: list[dict[str, Any]] = []
    for jahr in sorted(jahreswerte):
        if ab is not None and jahr < ab:
            continue
        w = jahreswerte[jahr]
        ex = w.get("einspeisung", 0) or 0
        ev = max((w.get("pv", 0) or 0) - ex, 0)
        ap = _arbeitspreis(vertraege, jahr, ist_werte)
        ersparnis = 0.0 if ap is None else ev * ap / 100
        eins_eur, ev_eur = verguetung(ex, ev)
        eintrag: dict[str, Any] = {
            "jahr": jahr,
            "eigenverbrauch_kwh": round(ev),
            "einspeisung_kwh": round(ex),
            "arbeitspreis_ct": ap,
            "ersparnis_eur": round(ersparnis, 2),
            "einspeisung_eur": round(eins_eur, 2),
            "eigenverbrauch_verguetung_eur": round(ev_eur, 2),
            "ertrag_eur": round(ersparnis + eins_eur + ev_eur, 2),
            "laufend": jahr == heute.year,
        }
        if ap is None:
            eintrag["hinweis"] = "kein Stromvertrag hinterlegt"
        jahre.append(eintrag)

    amortisiert = round(sum(j["ertrag_eur"] for j in jahre), 2)
    netto = (
        None
        if anlage.investition_eur is None
        else round(anlage.investition_eur - (anlage.gutschriften_eur or 0), 2)
    )
    rest = None if netto is None else round(max(netto - amortisiert, 0), 2)
    # Gutschriften zählen wie Ertrag; so bleibt der Wert auch definiert,
    # wenn sie schon höher sind als die Investition
    prozent = (
        round((amortisiert + (anlage.gutschriften_eur or 0)) / anlage.investition_eur * 100, 1)
        if anlage.investition_eur
        else None
    )

    # Jahresertrag: letztes volles Jahr, sonst das laufende
    voll = [j for j in jahreswerte if j < heute.year and any(e["jahr"] == j for e in jahre)]
    basis_jahr = max(voll) if voll else heute.year
    basis = next((e for e in jahre if e["jahr"] == basis_jahr), None)
    ertrag_pa = None
    if basis is not None:
        strom = [v for v in vertraege if v.sparte == "strom"]
        neuester = max(strom, key=lambda v: v.vertragsbeginn, default=None)
        ersp = (
            0.0
            if neuester is None
            else basis["eigenverbrauch_kwh"] * neuester.arbeitspreis_ct / 100
        )
        ertrag_pa = round(
            ersp + sum(verguetung(basis["einspeisung_kwh"], basis["eigenverbrauch_kwh"])), 2
        )

    rest_jahre = None
    ca = None
    if rest == 0 and netto is not None:
        rest_jahre = 0.0
        ca = _schwelle_erreicht(jahre, netto, anlage.inbetriebnahme, heute)
    elif rest is not None and ertrag_pa is not None and ertrag_pa > 0:
        rest_jahre = round(rest / ertrag_pa, 1)
        ca = (heute + timedelta(days=rest_jahre * 365.25)).isoformat()

    return {
        "prozent": prozent,
        "investition_netto_eur": netto,
        "amortisiert_eur": amortisiert,
        "rest_eur": rest,
        "ertrag_pro_jahr_eur": ertrag_pa,
        "rest_jahre": rest_jahre,
        "amortisiert_ca": ca,
        "eeg_anteil_prozent": anlage.eeg_anteil_prozent,
        "jahre": jahre,
    }
