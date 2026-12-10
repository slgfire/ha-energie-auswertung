"""Benachrichtigungen: Kündigungsfrist, offener Bonus, Vertragsvergleich, Abschlag."""

from __future__ import annotations

import logging
from datetime import date
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BENACHRICHTIGEN,
    CONF_HINWEISE,
    CONF_VERGLEICH_ART,
    CONF_VERGLEICH_DATUM,
    CONF_VERGLEICH_WOCHEN,
    DEFAULT_VERGLEICH_DATUM,
    DEFAULT_VERGLEICH_WOCHEN,
    HINWEISE,
    VERGLEICH_DATUM,
    VERGLEICH_VOR_FRIST,
    konfig,
)

if TYPE_CHECKING:
    from .coordinator import EnergieErgebnis
    from .models import Vertrag

_LOGGER = logging.getLogger(__name__)

NAME = {"strom": "Strom", "waermepumpe": "Wärmepumpe", "gas": "Gas"}
NAME_EN = {"strom": "Electricity", "waermepumpe": "Heat pump", "gas": "Gas"}
SYMBOL = {"strom": "⚡", "waermepumpe": "♨️", "gas": "🔥"}
KUENDIGUNG_TAGE = (42, 7)
ABWEICHUNG_PROZENT = 10


class _Text:
    """Texte und Zahlenformat je Sprache (Deutsch, sonst Englisch)."""

    def __init__(self, en: bool) -> None:
        self.en = en

    def name(self, sparte: str) -> str:
        return (NAME_EN if self.en else NAME).get(sparte, sparte)

    def zahl(self, wert: float, stellen: int = 0) -> str:
        text = f"{wert:,.{stellen}f}"
        if self.en:
            return text
        return text.replace(",", "X").replace(".", ",").replace("X", ".")

    def datum(self, d: date) -> str:
        return d.strftime("%m/%d/%Y" if self.en else "%d.%m.%Y")

    def vertrag(self, v: Vertrag) -> str:
        if self.en:
            return f"{self.name(v.sparte)} contract {v.anbieter} ({v.vertragsbeginn.year})"
        return f"{self.name(v.sparte)}-Vertrag {v.anbieter} ({v.vertragsbeginn.year})"


def _offen(erg: EnergieErgebnis, heute: date) -> list[Vertrag]:
    """Nicht gekündigte Verträge mit Kündigungsfrist ab heute."""
    return [
        v
        for v in erg.daten.vertraege
        if not v.gekuendigt and v.kuendigung_bis is not None and v.kuendigung_bis >= heute
    ]


def _ist_vergleichstag(heute: date, datum: str) -> bool:
    """`datum` als ISO-Datum; nur Monat und Tag zählen."""
    try:
        d = date.fromisoformat(datum)
    except (TypeError, ValueError):
        d = date.fromisoformat(DEFAULT_VERGLEICH_DATUM)
    return (heute.month, heute.day) == (d.month, d.day)


def faellige_hinweise(
    erg: EnergieErgebnis,
    heute: date | None = None,
    k: dict[str, Any] | None = None,
    en: bool = False,
) -> list[tuple[str, str]]:
    """Hinweise, die am Tag `heute` (Standard: `erg.heute`) fällig sind, als (Titel, Text).

    `k` ist die Konfiguration; fehlende Einstellungen gelten mit ihren Standardwerten.
    `en`: Texte auf Englisch statt Deutsch.
    """
    tx = _Text(en)
    heute = heute or erg.heute
    k = k or {}
    an = set(k.get(CONF_HINWEISE, HINWEISE))
    hinweise: list[tuple[str, str]] = []

    if "kuendigung" in an:
        for v in sorted(_offen(erg, heute), key=lambda v: v.kuendigung_bis):
            tage = (v.kuendigung_bis - heute).days
            if tage in KUENDIGUNG_TAGE:
                hinweise.append(
                    (
                        f"📅 Notice deadline in {tage} days",
                        f"{tx.vertrag(v)} – cancel by {tx.datum(v.kuendigung_bis)} at the latest.",
                    )
                    if en
                    else (
                        f"📅 Kündigungsfrist in {tage} Tagen",
                        f"{tx.vertrag(v)} – spätestens kündigen am "
                        f"{tx.datum(v.kuendigung_bis)}.",
                    )
                )

    if "bonus" in an and heute.day == 1 and erg.bonus_offen:
        liste = ", ".join(
            f"{tx.name(b.sparte)} {b.vertragsbeginn.year} {b.anbieter} "
            f"({tx.zahl(b.bonus_eur, 2)} €)"
            for b in erg.bonus_offen
        )
        hinweise.append(
            (
                "💶 Bonus still missing",
                f"Bonus not paid out or not entered yet: {liste}. "
                "Please check and mark it as paid out.",
            )
            if en
            else (
                "💶 Bonus fehlt noch",
                f"Bonus noch nicht ausgezahlt bzw. nicht eingetragen: {liste}. "
                "Bitte prüfen und als ausgezahlt eintragen.",
            )
        )

    if "vergleich" in an:
        if k.get(CONF_VERGLEICH_ART, VERGLEICH_VOR_FRIST) == VERGLEICH_DATUM:
            if _ist_vergleichstag(heute, k.get(CONF_VERGLEICH_DATUM, DEFAULT_VERGLEICH_DATUM)):
                teile = []
                for s, e in erg.sparten.items():
                    if e.vertrag is None:
                        continue
                    text = f"{tx.name(s)} {e.vertrag.anbieter} – {e.vertrag.tarif}"
                    if e.kosten_bisher.effektiv_ct is not None:
                        wort = "effective" if en else "effektiv"
                        text += f" ({tx.zahl(e.kosten_bisher.effektiv_ct, 2)} ct/kWh {wort})"
                    teile.append(text)
                if teile:
                    hinweise.append(
                        (
                            "🔎 Compare energy contracts",
                            "Time to compare contracts. Current: " + ", ".join(teile) + ".",
                        )
                        if en
                        else (
                            "🔎 Energieverträge vergleichen",
                            "Zeit für den Vertragsvergleich. Aktuell: " + ", ".join(teile) + ".",
                        )
                    )
        else:
            wochen = int(k.get(CONF_VERGLEICH_WOCHEN, DEFAULT_VERGLEICH_WOCHEN) or 0)
            for v in _offen(erg, heute):
                if wochen > 0 and (v.kuendigung_bis - heute).days == wochen * 7:
                    hinweise.append(
                        (
                            f"🔎 Look for a new {tx.name(v.sparte).lower()} contract",
                            f"{tx.vertrag(v)} can still be cancelled until "
                            f"{tx.datum(v.kuendigung_bis)}. Time to compare offers.",
                        )
                        if en
                        else (
                            f"🔎 Neuen {tx.name(v.sparte)}-Vertrag suchen",
                            f"{tx.vertrag(v)} kann noch bis {tx.datum(v.kuendigung_bis)} "
                            f"gekündigt werden. Zeit, Angebote zu vergleichen.",
                        )
                    )

    if "abschlag" in an and heute.day == 15 and heute.month >= 3:
        for s, e in erg.sparten.items():
            annahme = e.vertrag.annahme_kwh if e.vertrag else None
            if not annahme or not e.kwh_prognose:
                continue
            abweichung = (e.kwh_prognose - annahme) / annahme * 100
            if abs(abweichung) > ABWEICHUNG_PROZENT:
                vorzeichen = "+" if abweichung > 0 else "−"
                prozent = f"({vorzeichen}{tx.zahl(abs(abweichung), 1)} %)"
                hinweise.append(
                    (
                        f"{SYMBOL.get(s, '')} Check instalment ({tx.name(s)})".strip(),
                        f"{tx.name(s)} projection {tx.zahl(e.kwh_prognose)} kWh vs. "
                        f"contract estimate {tx.zahl(annahme)} kWh {prozent}.",
                    )
                    if en
                    else (
                        f"{SYMBOL.get(s, '')} Abschlag prüfen ({tx.name(s)})".strip(),
                        f"{tx.name(s)}-Hochrechnung {tx.zahl(e.kwh_prognose)} kWh vs. "
                        f"Vertragsannahme {tx.zahl(annahme)} kWh {prozent}.",
                    )
                )
    return hinweise


async def async_hinweise_senden(hass: HomeAssistant, entry) -> int:
    """Fällige Hinweise an die gewählten notify-Dienste schicken; Anzahl gesendet."""
    k = konfig(entry)
    ziele: list[str] = k.get(CONF_BENACHRICHTIGEN) or []
    erg = entry.runtime_data.coordinator.data
    if not ziele or erg is None:
        return 0
    gesendet = 0
    en = not str(hass.config.language or "de").lower().startswith("de")
    for titel, text in faellige_hinweise(erg, dt_util.now().date(), k, en):
        for ziel in ziele:
            dienst = ziel.removeprefix("notify.")
            if not hass.services.has_service("notify", dienst):
                _LOGGER.warning("Benachrichtigungsdienst notify.%s gibt es nicht", dienst)
                continue
            try:
                await hass.services.async_call(
                    "notify", dienst, {"title": titel, "message": text}, blocking=True
                )
                gesendet += 1
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Hinweis an notify.%s fehlgeschlagen", dienst)
    return gesendet
