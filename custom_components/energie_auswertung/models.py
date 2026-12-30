"""Datenmodell der Energie-Auswertung."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from typing import Any, Self


def _d(wert: Any) -> date | None:
    """ISO-String in Datum wandeln (None bleibt None)."""
    if wert is None or isinstance(wert, date):
        return wert
    return date.fromisoformat(wert)


def _iso(wert: date | None) -> str | None:
    return None if wert is None else wert.isoformat()


def _bekannt(cls: type, d: dict[str, Any]) -> dict[str, Any]:
    namen = {f.name for f in fields(cls)}
    return {k: v for k, v in d.items() if k in namen}


@dataclass
class Vertrag:
    """Ein Energieliefervertrag."""

    id: str
    sparte: str
    anbieter: str
    tarif: str
    vertragsbeginn: date
    vertragsende: date
    arbeitspreis_ct: float
    grundpreis_eur_monat: float
    bonus_eur: float = 0
    bonus_details: str = ""
    bonus_ausgezahlt_eur: float | None = None
    bonus_ausgezahlt_am: date | None = None
    abschlag_eur_monat: float | None = None
    kuendigungsfrist: str = ""
    kuendigung_bis: date | None = None
    gekuendigt: bool = False
    annahme_kwh: int | None = None
    zaehler: str | None = None
    malo_id: str | None = None
    brennwert: float | None = None
    zustandszahl: float | None = None
    paperless_doc_id: int | None = None
    # Dynamischer Tarif: Sensor mit dem Stundenpreis; der Arbeitspreis ist dann nur Ersatz
    preis_sensor: str | None = None

    _DATEN = ("vertragsbeginn", "vertragsende", "bonus_ausgezahlt_am", "kuendigung_bis")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        d = _bekannt(cls, d)
        for k in cls._DATEN:
            if k in d:
                d[k] = _d(d[k])
        return cls(**d)

    def to_dict(self) -> dict[str, Any]:
        out = {f.name: getattr(self, f.name) for f in fields(self)}
        for k in self._DATEN:
            out[k] = _iso(out[k])
        return out


@dataclass
class IstWert:
    """Tatsächlich abgerechnetes Jahr einer Sparte."""

    jahr: int
    sparte: str
    verbrauch_kwh: int
    kosten_effektiv_eur: float
    kosten_brutto_eur: float | None = None
    bonus_eur: float = 0
    anbieter: str = ""
    tarif: str = ""
    arbeitspreis_ct: float | None = None
    quelle: str = ""
    hinweis: str = ""
    paperless_doc_ids: list[int] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        d = _bekannt(cls, d)
        if "paperless_doc_ids" in d:
            d["paperless_doc_ids"] = list(d["paperless_doc_ids"])
        return cls(**d)

    def to_dict(self) -> dict[str, Any]:
        out = {f.name: getattr(self, f.name) for f in fields(self)}
        out["paperless_doc_ids"] = list(self.paperless_doc_ids)
        return out


@dataclass
class EegAbrechnung:
    """Eine EEG-Einspeiseabrechnung."""

    von: date | None
    bis: date
    einspeisung_kwh: int
    verguetung_eur: float
    paperless_doc_id: int | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        d = _bekannt(cls, d)
        d["von"] = _d(d.get("von"))
        d["bis"] = _d(d["bis"])
        return cls(**d)

    def to_dict(self) -> dict[str, Any]:
        out = {f.name: getattr(self, f.name) for f in fields(self)}
        out["von"] = _iso(self.von)
        out["bis"] = _iso(self.bis)
        return out


@dataclass
class PvAnlage:
    """Photovoltaikanlage."""

    inbetriebnahme: date | None = None
    investition_eur: float | None = None
    gutschriften_eur: float = 0
    eeg_verguetung_ct: float | None = None
    # EEG 2009–2012: Vergütung auch für selbst verbrauchten Strom (§ 33 Abs. 2)
    eigenverbrauch_verguetung_ct: float | None = None
    # Mischanlage: Anteil (%), der rechnerisch auf die EEG-Anlage entfällt
    eeg_anteil_prozent: float | None = None
    eeg_abrechnungen: list[EegAbrechnung] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        d = _bekannt(cls, d)
        d["inbetriebnahme"] = _d(d.get("inbetriebnahme"))
        d["eeg_abrechnungen"] = [
            EegAbrechnung.from_dict(e) for e in d.get("eeg_abrechnungen", [])
        ]
        return cls(**d)

    def to_dict(self) -> dict[str, Any]:
        out = {f.name: getattr(self, f.name) for f in fields(self)}
        out["inbetriebnahme"] = _iso(self.inbetriebnahme)
        out["eeg_abrechnungen"] = [e.to_dict() for e in self.eeg_abrechnungen]
        return out


@dataclass
class EnergieDaten:
    """Gesamter persistierter Datenbestand."""

    vertraege: list[Vertrag] = field(default_factory=list)
    ist_werte: list[IstWert] = field(default_factory=list)
    pv: PvAnlage = field(default_factory=PvAnlage)
    # Seed für Jahre ohne Statistik; Schlüssel netzbezug, einspeisung, pv, gas, waermepumpe
    jahreswerte: dict[int, dict[str, float]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Self:
        return cls(
            vertraege=[Vertrag.from_dict(v) for v in d.get("vertraege", [])],
            ist_werte=[IstWert.from_dict(i) for i in d.get("ist_werte", [])],
            pv=PvAnlage.from_dict(d.get("pv") or {}),
            jahreswerte={
                int(j): dict(w) for j, w in (d.get("jahreswerte") or {}).items()
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "vertraege": [v.to_dict() for v in self.vertraege],
            "ist_werte": [i.to_dict() for i in self.ist_werte],
            "pv": self.pv.to_dict(),
            "jahreswerte": {str(j): dict(w) for j, w in self.jahreswerte.items()},
        }
