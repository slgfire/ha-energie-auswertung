"""Einmaliger Import der alten tarife.json (nur lesen, nie schreiben)."""

from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import SPARTEN_VERTRAG
from .models import EegAbrechnung, IstWert, Vertrag
from .store import EnergieStore


def _lesen(pfad: str) -> dict[str, Any]:
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


class _Ungueltig(ValueError):
    """Ein Datensatz lässt sich nicht in Zahlen/Daten wandeln."""


def _zahl(wert: Any, ganz: bool = False) -> float | int | None:
    """Zahl aus int/float/String (auch mit Komma); None bleibt None."""
    if wert is None or wert == "":
        return None
    if isinstance(wert, bool):
        raise _Ungueltig(wert)
    try:
        z = float(str(wert).strip().replace(",", ".")) if isinstance(wert, str) else float(wert)
    except (TypeError, ValueError) as err:
        raise _Ungueltig(wert) from err
    if z != z or z in (float("inf"), float("-inf")):
        raise _Ungueltig(wert)
    return int(round(z)) if ganz else z


def _zahlen(d: dict[str, Any], felder: tuple[str, ...], ganz: tuple[str, ...] = ()) -> None:
    """Zahlenfelder in ``d`` an Ort und Stelle wandeln (_Ungueltig bei Fehlern)."""
    for k in felder + ganz:
        if k in d:
            d[k] = _zahl(d[k], ganz=k in ganz)


_VERTRAG_ZAHLEN = ("arbeitspreis_ct", "grundpreis_eur_monat", "bonus_eur",
                   "bonus_ausgezahlt_eur", "abschlag_eur_monat", "brennwert", "zustandszahl")
_IST_ZAHLEN = ("kosten_effektiv_eur", "kosten_brutto_eur", "bonus_eur", "arbeitspreis_ct")


def _vertrag(r: dict[str, Any]) -> Vertrag | None:
    """Datensatz bereinigen; None, wenn Pflichtangaben fehlen."""
    sparte = str(r.get("sparte") or "").lower()
    if (
        sparte not in SPARTEN_VERTRAG
        or r.get("arbeitspreis_ct") is None
        or r.get("grundpreis_eur_monat") is None
    ):
        return None
    jahr = r.get("jahr")
    beginn = r.get("vertragsbeginn") or (f"{jahr}-01-01" if jahr else None)
    ende = r.get("vertragsende") or (f"{jahr}-12-31" if jahr else None)
    if beginn is None or ende is None:
        return None
    d = {k: v for k, v in r.items() if k != "jahr"}
    d.update(
        id=uuid.uuid4().hex, sparte=sparte, vertragsbeginn=beginn, vertragsende=ende,
        anbieter=r.get("anbieter") or "", tarif=r.get("tarif") or "",
        bonus_eur=r.get("bonus_eur") or 0, bonus_details=r.get("bonus_details") or "",
        kuendigungsfrist=r.get("kuendigungsfrist") or "",
        gekuendigt=bool(r.get("gekuendigt")),
    )
    try:
        _zahlen(d, _VERTRAG_ZAHLEN, ganz=("annahme_kwh",))
        if d["arbeitspreis_ct"] is None or d["grundpreis_eur_monat"] is None:
            return None
        return Vertrag.from_dict(d)
    except (TypeError, ValueError):
        return None


def _ist_wert(r: dict[str, Any]) -> IstWert | None:
    if r.get("verbrauch_kwh") is None or r.get("kosten_effektiv_eur") is None:
        return None
    d = dict(r)
    d["sparte"] = str(r.get("sparte") or "").lower()
    d["bonus_eur"] = r.get("bonus_eur") or 0
    d["anbieter"] = r.get("anbieter") or ""
    d["tarif"] = r.get("tarif") or ""
    d["hinweis"] = r.get("hinweis") or ""
    d["paperless_doc_ids"] = list(r.get("paperless_doc_ids") or [])
    try:
        _zahlen(d, _IST_ZAHLEN, ganz=("jahr", "verbrauch_kwh"))
        d["paperless_doc_ids"] = [int(x) for x in d["paperless_doc_ids"]]
        if d.get("jahr") is None or d.get("verbrauch_kwh") is None or d["kosten_effektiv_eur"] is None:
            return None
        return IstWert.from_dict(d)
    except (TypeError, ValueError):
        return None


async def importieren(hass: HomeAssistant, store: EnergieStore, pfad: str) -> dict[str, int]:
    """tarife.json in den Store übernehmen; Vorhandenes wird nicht überschrieben."""
    roh = await hass.async_add_executor_job(_lesen, pfad)
    daten = await store.async_load()
    erg = dict.fromkeys(
        ("vertraege", "ist_werte", "eeg_abrechnungen", "jahreswerte", "uebersprungen"), 0
    )

    for r in roh.get("vertraege") or []:
        v = _vertrag(r)
        if v is None:
            erg["uebersprungen"] += 1
        elif any(
            x.sparte == v.sparte and x.vertragsbeginn == v.vertragsbeginn
            for x in daten.vertraege
        ):
            erg["uebersprungen"] += 1
        else:
            daten.vertraege.append(v)
            erg["vertraege"] += 1

    for r in roh.get("ist_werte") or []:
        i = _ist_wert(r)
        if i is None or any(
            x.jahr == i.jahr and x.sparte == i.sparte for x in daten.ist_werte
        ):
            erg["uebersprungen"] += 1
        else:
            daten.ist_werte.append(i)
            erg["ist_werte"] += 1

    pv = roh.get("pv_anlage") or {}
    if pv.get("inbetriebnahme") and daten.pv.inbetriebnahme is None:
        try:
            daten.pv.inbetriebnahme = date.fromisoformat(str(pv["inbetriebnahme"])[:10])
        except ValueError:
            erg["uebersprungen"] += 1
    for feld in ("investition_eur", "eeg_verguetung_ct"):
        if pv.get(feld) is None or getattr(daten.pv, feld) is not None:
            continue
        try:
            setattr(daten.pv, feld, _zahl(pv[feld]))
        except _Ungueltig:
            erg["uebersprungen"] += 1
    summe = 0.0
    for g in pv.get("gutschriften") or []:
        try:
            summe += _zahl(g.get("betrag_eur") if isinstance(g, dict) else None) or 0
        except _Ungueltig:
            erg["uebersprungen"] += 1
    summe = round(summe, 2)
    if summe and not daten.pv.gutschriften_eur:
        daten.pv.gutschriften_eur = summe
    for r in pv.get("eeg_abrechnungen") or []:
        try:
            e = EegAbrechnung.from_dict(
                {**r, "einspeisung_kwh": _zahl(r.get("einspeisung_kwh"), ganz=True) or 0,
                 "verguetung_eur": _zahl(r.get("verguetung_eur")) or 0}
            )
        except (TypeError, ValueError, KeyError, AttributeError):
            erg["uebersprungen"] += 1
            continue
        if any(x.bis == e.bis for x in daten.pv.eeg_abrechnungen):
            erg["uebersprungen"] += 1
        else:
            daten.pv.eeg_abrechnungen.append(e)
            erg["eeg_abrechnungen"] += 1
    daten.pv.eeg_abrechnungen.sort(key=lambda x: x.bis)

    for jahr, werte in (roh.get("jahreswerte_ha") or {}).items():
        try:
            j = int(jahr)
            neu = {k: _zahl(v) for k, v in werte.items() if v not in (None, "")}
        except (TypeError, ValueError, AttributeError):
            erg["uebersprungen"] += 1
            continue
        if j not in daten.jahreswerte:
            daten.jahreswerte[j] = neu
            erg["jahreswerte"] += 1

    EnergieStore.sortieren(daten)
    await store.async_save(daten)
    return erg
