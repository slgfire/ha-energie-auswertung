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
SYMBOL = {"strom": "⚡", "waermepumpe": "♨️", "gas": "🔥"}
KUENDIGUNG_TAGE = (42, 7)
ABWEICHUNG_PROZENT = 10


def _zahl(wert: float, stellen: int = 0) -> str:
    """Deutsche Schreibweise: 1.234,5."""
    text = f"{wert:,.{stellen}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def _datum(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def _offen(erg: EnergieErgebnis, heute: date) -> list[Vertrag]:
    """Nicht gekündigte Verträge mit Kündigungsfrist ab heute."""
    return [
        v
        for v in erg.daten.vertraege
        if not v.gekuendigt and v.kuendigung_bis is not None and v.kuendigung_bis >= heute
    ]


def _vertrag_text(v: Vertrag) -> str:
    return f"{NAME.get(v.sparte, v.sparte)}-Vertrag {v.anbieter} ({v.vertragsbeginn.year})"


def _ist_vergleichstag(heute: date, datum: str) -> bool:
    """`datum` als ISO-Datum; nur Monat und Tag zählen."""
    try:
        d = date.fromisoformat(datum)
    except (TypeError, ValueError):
        d = date.fromisoformat(DEFAULT_VERGLEICH_DATUM)
    return (heute.month, heute.day) == (d.month, d.day)


def faellige_hinweise(
    erg: EnergieErgebnis, heute: date | None = None, k: dict[str, Any] | None = None
) -> list[tuple[str, str]]:
    """Hinweise, die am Tag `heute` (Standard: `erg.heute`) fällig sind, als (Titel, Text).

    `k` ist die Konfiguration; fehlende Einstellungen gelten mit ihren Standardwerten.
    """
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
                        f"📅 Kündigungsfrist in {tage} Tagen",
                        f"{_vertrag_text(v)} – spätestens kündigen am "
                        f"{_datum(v.kuendigung_bis)}.",
                    )
                )

    if "bonus" in an and heute.day == 1 and erg.bonus_offen:
        liste = ", ".join(
            f"{NAME.get(b.sparte, b.sparte)} {b.vertragsbeginn.year} {b.anbieter} "
            f"({_zahl(b.bonus_eur, 2)} €)"
            for b in erg.bonus_offen
        )
        hinweise.append(
            (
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
                    text = f"{NAME.get(s, s)} {e.vertrag.anbieter} – {e.vertrag.tarif}"
                    if e.kosten_bisher.effektiv_ct is not None:
                        text += f" ({_zahl(e.kosten_bisher.effektiv_ct, 2)} ct/kWh effektiv)"
                    teile.append(text)
                if teile:
                    hinweise.append(
                        (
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
                            f"🔎 Neuen {NAME.get(v.sparte, v.sparte)}-Vertrag suchen",
                            f"{_vertrag_text(v)} kann noch bis {_datum(v.kuendigung_bis)} "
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
                hinweise.append(
                    (
                        f"{SYMBOL.get(s, '')} Abschlag prüfen ({NAME.get(s, s)})".strip(),
                        f"{NAME.get(s, s)}-Hochrechnung {_zahl(e.kwh_prognose)} kWh vs. "
                        f"Vertragsannahme {_zahl(annahme)} kWh "
                        f"({vorzeichen}{_zahl(abs(abweichung), 1)} %).",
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
    for titel, text in faellige_hinweise(erg, dt_util.now().date(), k):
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
