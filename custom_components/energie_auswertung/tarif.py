"""Reine Kostenrechnung (ohne Home-Assistant-Abhängigkeiten).

Rechenregel je Tag t im Zeitraum [1.1., bis] (bis inklusive), Monat m:

* Messzeitraum M des Monats: der ganze Monat, im Monat von ``bis`` nur die
  Tage 1..bis.day. ``monats_kwh[m]`` verteilt sich gleichmäßig auf die Tage
  von M; jeder Tag kostet kWh/len(M) × Arbeitspreis des an dem Tag gültigen
  Vertrags.
* Tage mit dynamischem Vertrag stehen mit gemessenen kWh und Kosten in ``tage``
  (siehe ``dynamisch``). Nur der übrige Verbrauch des Monats verteilt sich dann
  auf die übrigen Tage.
* Grundpreis: GP / Tage im Monat je abgedecktem Tag.
* Bonus: bonus_eur / Vertragsdauer in Tagen je abgedecktem Tag.
* Tage ohne Vertrag erzeugen keine Kosten und werden in
  ``tage_ohne_vertrag`` gezählt. Ihr kWh-Anteil steckt trotzdem in
  ``Kosten.kwh`` (dadurch sinkt ``effektiv_ct``; die Lücke ist über
  ``tage_ohne_vertrag`` erkennbar).

Gerundet (2 Nachkommastellen) wird erst bei den Ergebnissen.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .models import IstWert, Vertrag


@dataclass
class Kosten:
    """Ergebnis einer Kostenrechnung."""

    eur: float
    kwh: float
    tage_ohne_vertrag: int
    effektiv_ct: float | None


def _tage_im_monat(jahr: int, monat: int) -> int:
    return calendar.monthrange(jahr, monat)[1]


def _effektiv_ct(eur: float, kwh: float) -> float | None:
    return None if kwh <= 0 else round(eur / kwh * 100, 2)


def vertrag_am(vertraege: list[Vertrag], sparte: str, tag: date) -> Vertrag | None:
    """Am Tag gültiger Vertrag der Sparte; bei Überlappung der mit spätestem Beginn."""
    gueltig = [
        v
        for v in vertraege
        if v.sparte == sparte and v.vertragsbeginn <= tag <= v.vertragsende
    ]
    return max(gueltig, key=lambda v: v.vertragsbeginn, default=None)


def _rechne(
    monats_kwh: dict[int, float],
    vertraege: list[Vertrag],
    sparte: str,
    jahr: int,
    bis: date,
    tage: dict[date, tuple[float, float]] | None = None,
) -> tuple[Kosten, Vertrag | None]:
    """Ungerundete Rechnung plus Vertrag des letzten abgedeckten Tages."""
    if bis.year > jahr:
        bis = date(jahr, 12, 31)
    elif bis.year < jahr:
        # Zeitraum liegt komplett vor dem Jahr → nichts zu rechnen
        return Kosten(0.0, 0.0, 0, None), None

    arbeit = grund = bonus = kwh_summe = 0.0
    ohne = 0
    letzter: Vertrag | None = None
    for monat in range(1, bis.month + 1):
        tage_monat = _tage_im_monat(jahr, monat)
        tage_mess = bis.day if monat == bis.month else tage_monat
        kwh = float(monats_kwh.get(monat) or 0)
        kwh_summe += kwh
        gemessen = {
            t: tage[date(jahr, monat, t)]
            for t in range(1, tage_mess + 1)
            if tage and date(jahr, monat, t) in tage
        }
        offen = tage_mess - len(gemessen)
        if gemessen:
            kwh = max(kwh - sum(k for k, _eur in gemessen.values()), 0.0)
        for tag_nr in range(1, tage_mess + 1):
            v = vertrag_am(vertraege, sparte, date(jahr, monat, tag_nr))
            if v is None:
                ohne += 1
                continue
            letzter = v
            if tag_nr in gemessen:
                arbeit += gemessen[tag_nr][1]
            else:
                arbeit += kwh / offen * v.arbeitspreis_ct / 100
            grund += v.grundpreis_eur_monat / tage_monat
            dauer = (v.vertragsende - v.vertragsbeginn).days + 1
            if v.bonus_eur and dauer > 0:
                bonus += v.bonus_eur / dauer
        if not offen and letzter:
            # Prognose am letzten Tag des Monats: Rest zum Durchschnittspreis
            arbeit += kwh * letzter.arbeitspreis_ct / 100
    eur = arbeit + grund - bonus
    return (
        Kosten(round(eur, 2), round(kwh_summe, 2), ohne, _effektiv_ct(eur, kwh_summe)),
        letzter,
    )


def kosten_zeitraum(
    monats_kwh: dict[int, float],
    vertraege: list[Vertrag],
    sparte: str,
    jahr: int,
    bis: date,
    tage: dict[date, tuple[float, float]] | None = None,
) -> Kosten:
    """Kosten vom 1.1. des Jahres bis ``bis`` (inklusive).

    Liegt ``bis`` in einem späteren Jahr, wird das ganze Jahr gerechnet;
    Monate nach ``bis`` werden ignoriert.
    """
    return _rechne(monats_kwh, vertraege, sparte, jahr, bis, tage)[0]


def profil(vorjahr_monats_kwh: dict[int, float] | None) -> list[float]:
    """12 Monatsanteile (Summe 1): aus dem Vorjahr, sonst linear nach Tagen."""
    if vorjahr_monats_kwh and all(
        (vorjahr_monats_kwh.get(m) or 0) > 0 for m in range(1, 13)
    ):
        werte = [float(vorjahr_monats_kwh[m]) for m in range(1, 13)]
    else:
        # 365-Tage-Jahr; Schaltjahre ändern den Februar-Anteil nur minimal
        werte = [float(_tage_im_monat(2025, m)) for m in range(1, 13)]
    summe = sum(werte)
    return [w / summe for w in werte]


def prognose(
    monats_kwh: dict[int, float],
    vertraege: list[Vertrag],
    sparte: str,
    jahr: int,
    jetzt: datetime,
    profil_anteile: list[float],
    tage: dict[date, tuple[float, float]] | None = None,
    januar_kwh: float | None = None,
) -> tuple[Kosten, float]:
    """Kosten fürs ganze Jahr und hochgerechneter Jahresverbrauch (kWh).

    Im Januar ist die Hochrechnung aus wenigen Tagen wertlos. Dann kommt der
    Rest des Jahres aus ``januar_kwh`` (Vorjahr oder Annahme), falls bekannt.
    """
    m = jetzt.month
    teil = (jetzt.day - 1 + jetzt.hour / 24) / _tage_im_monat(jahr, m)
    anteil = sum(profil_anteile[: m - 1]) + profil_anteile[m - 1] * teil
    bisher = sum(float(w or 0) for w in monats_kwh.values())
    if m == 1 and januar_kwh:
        rest_kwh = januar_kwh
        kwh_prognose = bisher + januar_kwh * (1 - anteil)
    else:
        rest_kwh = kwh_prognose = bisher / max(anteil, 0.01)

    # Gemessenes bleibt; nur der restliche Teil des Jahres (Rest des laufenden
    # Monats und die Folgemonate) wird nach Profil hochgerechnet. Die Summe
    # entspricht damit genau ``kwh_prognose``.
    voll: dict[int, float] = {}
    for i in range(1, 13):
        gemessen = float(monats_kwh.get(i) or 0)
        if i < m:
            voll[i] = gemessen
        elif i == m:
            voll[i] = gemessen + rest_kwh * profil_anteile[i - 1] * (1 - teil)
        else:
            voll[i] = rest_kwh * profil_anteile[i - 1]
    kosten = kosten_zeitraum(voll, vertraege, sparte, jahr, date(jahr, 12, 31), tage)
    return kosten, round(kwh_prognose)


def kuendigung_naechste(vertraege: list[Vertrag], heute: date) -> Vertrag | None:
    """Nicht gekündigter Vertrag mit der nächsten Kündigungsfrist ab heute."""
    offen = [
        v
        for v in vertraege
        if not v.gekuendigt and v.kuendigung_bis is not None and v.kuendigung_bis >= heute
    ]
    return min(offen, key=lambda v: v.kuendigung_bis, default=None)


def bonus_offen(vertraege: list[Vertrag], heute: date) -> list[Vertrag]:
    """Verträge, deren Bonus 92 Tage nach Vertragsende noch nicht ausgezahlt ist."""
    grenze = heute - timedelta(days=92)
    return [
        v
        for v in vertraege
        if v.bonus_eur > 0 and v.bonus_ausgezahlt_eur is None and v.vertragsende < grenze
    ]


def jahreskosten(
    jahr: int,
    sparte: str,
    monats_kwh: dict[int, float],
    vertraege: list[Vertrag],
    ist_werte: list[IstWert],
    bis: date | None = None,
    tage: dict[date, tuple[float, float]] | None = None,
) -> dict:
    """Jahreskosten: Ist-Wert aus der Rechnung, sonst berechnet.

    ``bis`` (Standard 31.12.) begrenzt die Rechnung für das laufende Jahr.
    """
    kosten, letzter = _rechne(
        monats_kwh, vertraege, sparte, jahr, bis or date(jahr, 12, 31), tage
    )
    anbieter = letzter.anbieter if letzter else ""
    for ist in ist_werte:
        if ist.jahr == jahr and ist.sparte == sparte:
            return {
                "kwh": ist.verbrauch_kwh,
                "eur": round(ist.kosten_effektiv_eur, 2),
                "effektiv_ct": _effektiv_ct(ist.kosten_effektiv_eur, ist.verbrauch_kwh),
                "quelle": "rechnung",
                "anbieter": ist.anbieter or anbieter,
            }
    return {
        "kwh": kosten.kwh,
        "eur": kosten.eur,
        "effektiv_ct": kosten.effektiv_ct,
        "quelle": "berechnet",
        "anbieter": anbieter,
    }
