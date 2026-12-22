"""Nachzahlung oder Guthaben zum Vertragsende vorhersagen (reine Rechnung).

Verglichen werden die Abschläge eines Vertragsjahres mit den Kosten zu den
Preisen dieses Vertrags. Der Bonus steht getrennt, weil ihn nicht jeder
Anbieter mit der Schlussrechnung verrechnet.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, timedelta

from .models import Vertrag


@dataclass
class AbschlagVorhersage:
    """Vorhersage für ein Vertragsjahr."""

    von: date
    bis: date
    kosten_eur: float  # vor Bonus
    abschlaege_eur: float
    saldo_eur: float  # positiv = Guthaben, negativ = Nachzahlung (ohne Bonus)
    abschlag_passend_eur: int


def _jahrestag(beginn: date, jahre: int) -> date:
    try:
        return beginn.replace(year=beginn.year + jahre)
    except ValueError:  # 29.02. in einem Nicht-Schaltjahr
        return date(beginn.year + jahre, 3, 1)


def vertragsjahr(vertrag: Vertrag, heute: date) -> tuple[date, date]:
    """Vertragsjahr, in dem ``heute`` liegt; längere Verträge werden jährlich abgerechnet."""
    n = 0
    while _jahrestag(vertrag.vertragsbeginn, n + 1) <= heute:
        n += 1
    ende = _jahrestag(vertrag.vertragsbeginn, n + 1) - timedelta(days=1)
    return _jahrestag(vertrag.vertragsbeginn, n), min(ende, vertrag.vertragsende)


def verbrauch_basis(
    heute: date,
    kwh_prognose: float,
    vorjahr: dict[int, float],
    annahme_kwh: float | None,
) -> float | None:
    """Jahresverbrauch, nach dem der Rest des Jahres hochgerechnet wird.

    Im Januar ist die Hochrechnung aus wenigen Tagen wertlos; dann zählt das
    vollständige Vorjahr, sonst die Annahme aus dem Vertrag.
    """
    if heute.month > 1:
        return kwh_prognose or None
    if all((vorjahr.get(m) or 0) > 0 for m in range(1, 13)):
        return sum(vorjahr.values())
    return annahme_kwh or None


def vorhersage(
    vertrag: Vertrag | None,
    heute: date,
    teil: float,
    kwh_je_jahr: dict[int, dict[int, float]],
    anteile: list[float],
    basis_kwh: float | None,
) -> AbschlagVorhersage | None:
    """Vorhersage; None ohne Abschlag oder wenn Verbrauchsdaten fehlen.

    ``teil`` ist der vergangene Anteil des laufenden Monats, ``anteile`` das
    Jahresprofil (12 Werte, Summe 1).
    """
    if vertrag is None or not vertrag.abschlag_eur_monat or not basis_kwh:
        return None
    von, bis = vertragsjahr(vertrag, heute)
    kosten = monate = 0.0
    jahr, monat = von.year, von.month
    while (jahr, monat) <= (bis.year, bis.month):
        gemessen = kwh_je_jahr.get(jahr, {}).get(monat)
        geschaetzt = basis_kwh * anteile[monat - 1]
        if (jahr, monat) < (heute.year, heute.month):
            if gemessen is None:
                return None  # Lücke: Kosten wären zu niedrig, das Guthaben zu hoch
            kwh = gemessen
        elif (jahr, monat) == (heute.year, heute.month):
            kwh = (gemessen or 0.0) + geschaetzt * (1 - teil)
        else:
            kwh = geschaetzt
        tage = calendar.monthrange(jahr, monat)[1]
        erster = max(von, date(jahr, monat, 1))
        letzter = min(bis, date(jahr, monat, tage))
        abgedeckt = ((letzter - erster).days + 1) / tage
        kosten += abgedeckt * (
            kwh * vertrag.arbeitspreis_ct / 100 + vertrag.grundpreis_eur_monat
        )
        monate += abgedeckt
        jahr, monat = (jahr + 1, 1) if monat == 12 else (jahr, monat + 1)
    abschlaege = monate * vertrag.abschlag_eur_monat
    return AbschlagVorhersage(
        von=von,
        bis=bis,
        kosten_eur=round(kosten, 2),
        abschlaege_eur=round(abschlaege, 2),
        saldo_eur=round(abschlaege - kosten, 2),
        abschlag_passend_eur=math.ceil(round(kosten / monate, 2)),
    )
