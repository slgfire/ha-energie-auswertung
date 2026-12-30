"""Dynamische Tarife: Stundenpreis × Stundenverbrauch (ohne Home-Assistant-Abhängigkeiten)."""

from __future__ import annotations

from datetime import date, timedelta

from .models import Vertrag
from .tarif import vertrag_am

# (Beginn der Stunde als UTC-Zeitstempel, lokaler Tag, kWh)
Stunden = list[tuple[float, date, float]]
# Beginn der Stunde → ct/kWh
Preise = dict[float, float]
# Tag → (kWh, €)
Tage = dict[date, tuple[float, float]]

_CENT = ("ct", "cent", "cents", "c", "¢")


def faktor_ct(einheit: str | None) -> float:
    """Faktor von der Einheit eines Preissensors auf ct/kWh; ohne Angabe gilt €/kWh."""
    geld, _, energie = (einheit or "").strip().lower().partition("/")
    faktor = 1.0 if geld.strip() in _CENT else 100.0
    return faktor * {"mwh": 0.001, "wh": 1000.0}.get(energie.strip(), 1.0)


def tageskosten(
    stunden: Stunden, preise: dict[str, Preise], vertraege: list[Vertrag], sparte: str
) -> tuple[Tage, int]:
    """Gemessene Kosten je Tag mit dynamischem Vertrag, dazu die Stunden ohne Preis.

    Fehlt der Preis einer Stunde, gilt der Durchschnitt des Monats. Gibt es im
    ganzen Monat keinen, fehlt der Tag im Ergebnis und wird wie bei einem festen
    Preis mit dem Durchschnittspreis des Vertrags gerechnet.
    """
    je_tag = {tag: vertrag_am(vertraege, sparte, tag) for _ts, tag, _kwh in stunden}
    monat: dict[tuple[str, int, int], list[float]] = {}
    for ts, tag, _kwh in stunden:
        v = je_tag[tag]
        if v and v.preis_sensor and (ct := preise.get(v.preis_sensor, {}).get(ts)) is not None:
            monat.setdefault((v.preis_sensor, tag.year, tag.month), []).append(ct)
    mittel = {k: sum(w) / len(w) for k, w in monat.items()}

    tage: Tage = {}
    ohne_preis = 0
    for ts, tag, kwh in stunden:
        v = je_tag[tag]
        if v is None or not v.preis_sensor:
            continue
        ct = preise.get(v.preis_sensor, {}).get(ts)
        if ct is None:
            ohne_preis += 1
            ct = mittel.get((v.preis_sensor, tag.year, tag.month))
            if ct is None:
                continue
        alt_kwh, alt_eur = tage.get(tag, (0.0, 0.0))
        tage[tag] = (alt_kwh + kwh, alt_eur + kwh * ct / 100)
    return tage, ohne_preis


def zeitraum_durchschnitt(vertrag: Vertrag, heute: date) -> tuple[date, date]:
    """Zwölf Monate bis heute bzw. bis zum Ende eines abgelaufenen Vertrags."""
    bis = min(heute, vertrag.vertragsende)
    return bis - timedelta(days=364), bis


def durchschnitt_ct(stunden: Stunden, preise: Preise, von: date, bis: date) -> float | None:
    """Durchschnittspreis, gewichtet mit dem eigenen Verbrauch; ohne Verbrauch das Mittel."""
    paare = [
        (kwh, preise[ts]) for ts, tag, kwh in stunden if von <= tag <= bis and ts in preise
    ]
    summe = sum(kwh for kwh, _ct in paare)
    if summe > 0:
        return round(sum(kwh * ct for kwh, ct in paare) / summe, 4)
    werte = list(preise.values())
    return round(sum(werte) / len(werte), 4) if werte else None
