"""Paperless-ngx: Client und Sync in den Store (Port von paperless_sync.py)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CONF_PAPERLESS_TOKEN, CONF_PAPERLESS_URL, konfig
from .models import EegAbrechnung, EnergieDaten, IstWert, Vertrag
from .store import VOM_VORGAENGER, EnergieStore

_LOGGER = logging.getLogger(__name__)

PREFIX = "Energie: "

# Paperless-Feld -> Vertrag-Attribut (1:1 aus paperless_sync.py)
VERTRAG_MAP = {
    "Anbieter": "anbieter", "Tarif": "tarif",
    "Arbeitspreis ct/kWh": "arbeitspreis_ct", "Grundpreis €/Monat": "grundpreis_eur_monat",
    "Abschlag €/Monat": "abschlag_eur_monat",
    "Bonus €": "bonus_eur", "Bonus ausgezahlt €": "bonus_ausgezahlt_eur",
    "Bonus ausgezahlt am": "bonus_ausgezahlt_am", "Gültig ab": "vertragsbeginn",
    "Gültig bis": "vertragsende", "Kündigungsfrist": "kuendigungsfrist",
    "Kündigen bis": "kuendigung_bis", "Gekündigt": "gekuendigt",
    "Verbrauch kWh": "annahme_kwh", "Zählernummer": "zaehler", "MaLo-ID": "malo_id",
}
PFLICHT_VERTRAG = ["Sparte", "Gültig ab", "Gültig bis", "Arbeitspreis ct/kWh", "Grundpreis €/Monat"]
PFLICHT_EEG = ["Sparte", "Gültig bis", "Verbrauch kWh", "Vergütung €"]
PFLICHT_ABRECHNUNG = ["Sparte", "Gültig bis", "Verbrauch kWh", "Kosten effektiv €"]

_ZAHL_ATTR = {"arbeitspreis_ct", "grundpreis_eur_monat", "bonus_eur",
              "bonus_ausgezahlt_eur", "abschlag_eur_monat"}
_DATUM_ATTR = {"vertragsbeginn", "vertragsende", "bonus_ausgezahlt_am", "kuendigung_bis"}

# Felder für felder_anlegen (FIELDS aus paperless_setup.py, Sparte um Wärmepumpe ergänzt)
SPARTEN_OPTIONEN = ["Strom", "Gas", "PV", "Wärmepumpe"]
FIELDS: list[tuple[str, str, dict | None]] = [
    ("Sparte", "select", {"select_options": [{"label": o} for o in SPARTEN_OPTIONEN]}),
    ("Anbieter", "string", None),
    ("Tarif", "string", None),
    ("Gültig ab", "date", None),
    ("Gültig bis", "date", None),
    ("Arbeitspreis ct/kWh", "float", None),
    ("Grundpreis €/Monat", "float", None),
    ("Abschlag €/Monat", "float", None),
    ("Bonus €", "float", None),
    ("Verbrauch kWh", "integer", None),
    ("Kündigungsfrist", "string", None),
    ("Kündigen bis", "date", None),
    ("Gekündigt", "boolean", None),
    ("Bonus ausgezahlt €", "float", None),
    ("Bonus ausgezahlt am", "date", None),
    ("Kosten vor Bonus €", "float", None),
    ("Kosten effektiv €", "float", None),
    ("MaLo-ID", "string", None),
    ("Zählernummer", "string", None),
    ("Vergütung €", "float", None),
]


class PaperlessFehler(Exception):
    """Basisfehler."""


class PaperlessAuthFehler(PaperlessFehler):
    """Token ungültig (401/403)."""


class PaperlessVerbindungsFehler(PaperlessFehler):
    """Server nicht erreichbar oder unerwartete Antwort."""


class PaperlessNichtGefunden(PaperlessVerbindungsFehler):
    """Dokument existiert nicht (mehr) (HTTP 404)."""


def url_normalisieren(url: str) -> str:
    """Basis-URL ohne abschließenden Slash und ohne /api."""
    url = url.strip().rstrip("/")
    if url.endswith("/api"):
        url = url[: -len("/api")]
    return url.rstrip("/")


class PaperlessClient:
    """Client für die Paperless-ngx-API."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url_normalisieren(url)
        self._token = token

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Token {self._token}",
            "Accept": "application/json; version=9",
        }

    async def _anfrage(
        self, methode: str, pfad: str, json_body: Any = None
    ) -> Any:
        """Request mit einheitlicher Fehlerübersetzung (nie Token loggen)."""
        try:
            async with self._session.request(
                methode,
                self._url_fuer(pfad),
                headers=self._headers,
                json=json_body,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as antwort:
                if antwort.status in (401, 403):
                    raise PaperlessAuthFehler
                if antwort.status == 404:
                    raise PaperlessNichtGefunden("HTTP 404")
                if antwort.status >= 400:
                    raise PaperlessVerbindungsFehler(f"HTTP {antwort.status}")
                return await antwort.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise PaperlessVerbindungsFehler(type(err).__name__) from err

    def _url_fuer(self, pfad: str) -> str:
        """Relativen Pfad oder `next`-URL auf die konfigurierte Basis-URL abbilden."""
        if pfad.startswith("http"):
            teile = urlsplit(pfad)
            ziel = teile.path + (f"?{teile.query}" if teile.query else "")
            idx = ziel.find("/api/")
            return self._url + (ziel[idx:] if idx >= 0 else ziel)
        return f"{self._url}/api/{pfad.lstrip('/')}"

    async def _alle(self, pfad: str) -> list[dict]:
        """Alle Seiten einer Liste lesen (Paginierung über `next`)."""
        out: list[dict] = []
        url: str | None = pfad
        while url:
            daten = await self._anfrage("GET", url)
            out += daten["results"]
            url = daten.get("next")
        return out

    async def felder(self) -> list[dict]:
        """Alle benutzerdefinierten Felder."""
        return await self._alle("custom_fields/?page_size=500")

    async def korrespondenten(self) -> dict[int, str]:
        """Korrespondenten als id -> Name."""
        liste = await self._alle("correspondents/?page_size=1000")
        return {c["id"]: c["name"] for c in liste}

    async def dokumente(self, felder: list[dict] | None = None) -> list[dict]:
        """Dokumente mit mindestens einem ausgefüllten Energie-Feld."""
        felder = felder if felder is not None else await self.felder()
        fids = [f["id"] for f in felder if f["name"].startswith(PREFIX)]
        if not fids:
            return []
        q = (
            "documents/?page_size=100&fields=id,title,correspondent,custom_fields,tags"
            "&custom_fields__id__in=" + ",".join(map(str, fids))
        )
        return [
            d
            for d in await self._alle(q)
            if any(
                c["field"] in fids and c["value"] not in (None, "")
                for c in d.get("custom_fields", [])
            )
        ]

    async def felder_anlegen(self) -> dict[str, list[str]]:
        """Fehlende Energie-Felder und Sparten-Optionen anlegen (idempotent)."""
        vorhanden = {f["name"].removeprefix(PREFIX): f for f in await self.felder()}
        angelegt: list[str] = []
        ergaenzt: list[str] = []
        for name, typ, extra in FIELDS:
            feld = vorhanden.get(name)
            if feld is None:
                body: dict[str, Any] = {"name": PREFIX + name, "data_type": typ}
                if extra:
                    body["extra_data"] = extra
                await self._anfrage("POST", "custom_fields/", body)
                angelegt.append(name)
            elif name == "Sparte" and typ == "select":
                optionen = list((feld.get("extra_data") or {}).get("select_options") or [])
                labels = {o.get("label") for o in optionen if isinstance(o, dict)}
                neu = [o for o in SPARTEN_OPTIONEN if o not in labels]
                if neu:
                    optionen += [{"label": o} for o in neu]
                    await self._anfrage(
                        "PATCH",
                        f"custom_fields/{feld['id']}/",
                        {"extra_data": {"select_options": optionen}},
                    )
                    ergaenzt += neu
        return {"angelegt": angelegt, "optionen_ergaenzt": ergaenzt}

    async def felder_setzen(self, doc_id: int, werte: dict[str, Any]) -> None:
        """Energie-Felder eines Dokuments setzen (Schlüssel: Feldname mit/ohne Präfix).

        PaperlessNichtGefunden nur, wenn das Dokument selbst fehlt.
        """
        try:
            felder = {f["name"].removeprefix(PREFIX): f for f in await self.felder()}
        except PaperlessNichtGefunden as err:
            raise PaperlessVerbindungsFehler("HTTP 404") from err
        doc = await self._anfrage("GET", f"documents/{doc_id}/?fields=custom_fields")
        aktuell = {c["field"]: c["value"] for c in doc.get("custom_fields", [])}
        for name, wert in werte.items():
            feld = felder.get(name.removeprefix(PREFIX))
            if feld is None:
                raise PaperlessFehler(
                    f"Feld unbekannt: {name} (bitte die Aktion 'Paperless-Felder anlegen' ausführen)"
                )
            if feld.get("data_type") == "select" and isinstance(wert, str):
                opt = next(
                    (o["id"] for o in (feld.get("extra_data") or {}).get("select_options", [])
                     if isinstance(o, dict) and o.get("label", "").lower() == wert.lower()),
                    None,
                )
                if opt is None:
                    raise PaperlessFehler(f"Option unbekannt: {wert}")
                wert = opt
            aktuell[feld["id"]] = wert
        await self._anfrage(
            "PATCH",
            f"documents/{doc_id}/",
            {"custom_fields": [{"field": k, "value": v} for k, v in aktuell.items()]},
        )

    async def pruefen(self) -> None:
        """Verbindung und Token prüfen."""
        try:
            async with self._session.get(
                f"{self._url}/api/custom_fields/?page_size=1",
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as antwort:
                if antwort.status in (401, 403):
                    raise PaperlessAuthFehler
                if antwort.status >= 400:
                    raise PaperlessVerbindungsFehler(f"HTTP {antwort.status}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise PaperlessVerbindungsFehler(type(err).__name__) from err


# --- Sync (rein, ohne I/O) ------------------------------------------------------

SPARTE_INTERN = {
    "strom": "strom", "gas": "gas", "pv": "pv",
    "wärmepumpe": "waermepumpe", "waermepumpe": "waermepumpe",
}


@dataclass
class SyncErgebnis:
    """Ergebnis eines Sync-Laufs."""

    geaendert: bool = False
    dokumente: int = 0
    vertraege: int = 0
    abrechnungen: int = 0
    eeg: int = 0
    unvollstaendig: list[dict[str, Any]] = field(default_factory=list)
    # (Dokument-ID, {Paperless-Feld: Wert}): in HA ergänzt, nach Paperless nachzutragen
    nachtragen: list[tuple[int, dict[str, str]]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "geaendert": self.geaendert,
            "dokumente": self.dokumente,
            "vertraege": self.vertraege,
            "abrechnungen": self.abrechnungen,
            "eeg": self.eeg,
            "unvollstaendig": list(self.unvollstaendig),
        }


def sparte_optionen_aus(felder: list[dict]) -> dict[str, str]:
    """Option-id -> Label des Sparte-Feldes."""
    for f in felder:
        if f["name"].removeprefix(PREFIX) == "Sparte":
            return {
                o["id"]: o["label"]
                for o in (f.get("extra_data") or {}).get("select_options", [])
                if isinstance(o, dict) and "id" in o
            }
    return {}


def _zahl(v: Any) -> float | None:
    if v in (None, ""):
        return None
    if isinstance(v, str) and v[:3].isalpha():  # monetary "EUR12.34"
        v = v[3:]
    return round(float(v), 4)


def _datum(v: Any) -> date:
    return date.fromisoformat(str(v)[:10])


class _Ungueltig(Exception):
    """Ein Feldwert eines Dokuments ist nicht auswertbar."""


_DATUM_FELDER = ("Gültig ab", "Gültig bis", "Kündigen bis", "Bonus ausgezahlt am")
_ZAHL_FELDER = (
    "Arbeitspreis ct/kWh", "Grundpreis €/Monat", "Abschlag €/Monat", "Bonus €",
    "Verbrauch kWh", "Bonus ausgezahlt €", "Kosten vor Bonus €", "Kosten effektiv €",
    "Vergütung €",
)


def _pruefen(cf: dict[str, Any]) -> None:
    """Alle Datums- und Zahlenfelder vorab parsen; sonst _Ungueltig(feld)."""
    for name in _DATUM_FELDER:
        if name in cf:
            try:
                _datum(cf[name])
            except (ValueError, TypeError) as err:
                raise _Ungueltig(name) from err
    for name in _ZAHL_FELDER:
        if name in cf:
            try:
                _zahl(cf[name])
            except (ValueError, TypeError) as err:
                raise _Ungueltig(name) from err


def sync_in_store(
    daten: EnergieDaten,
    dokumente: list[dict],
    felder: list[dict],
    korrespondenten: dict[int, str],
    sparte_optionen: dict[str, str],
) -> SyncErgebnis:
    """Paperless-Dokumente in `daten` einarbeiten (mutiert, kein I/O)."""
    vorher = daten.to_dict()
    name_von = {f["id"]: f["name"].removeprefix(PREFIX) for f in felder}
    energie_fids = {f["id"] for f in felder if f["name"].startswith(PREFIX)}

    docs = [
        d for d in dokumente
        if any(c["field"] in energie_fids and c["value"] not in (None, "")
               for c in d.get("custom_fields", []))
    ]
    vertraege_pl, eeg_pl = [], []
    abrechnungen: dict[tuple[int, str], list] = {}
    erg = SyncErgebnis(dokumente=len(docs))

    # Verknüpfungen zu Dokumenten lösen, die Paperless nicht mehr als Energie-Dokument liefert
    vorhanden = {d["id"] for d in dokumente}
    for v in daten.vertraege:
        if v.paperless_doc_id is not None and v.paperless_doc_id not in vorhanden:
            v.paperless_doc_id = None
    for i in daten.ist_werte:
        i.paperless_doc_ids = [x for x in i.paperless_doc_ids if x in vorhanden]
    for a in daten.pv.eeg_abrechnungen:
        if a.paperless_doc_id is not None and a.paperless_doc_id not in vorhanden:
            a.paperless_doc_id = None

    for d in docs:
        cf = {name_von.get(c["field"]): c["value"] for c in d.get("custom_fields", [])}
        cf = {k: v for k, v in cf.items() if k and v not in (None, "")}
        try:
            _pruefen(cf)
        except _Ungueltig as err:
            erg.unvollstaendig.append(
                {"id": d["id"], "titel": d.get("title", ""), "art": "Dokument",
                 "fehlt": [], "fehler": f"{err}: ungültiger Wert"})
            continue
        if "Sparte" in cf:
            label = sparte_optionen.get(cf["Sparte"], str(cf["Sparte"]))
            cf["Sparte"] = SPARTE_INTERN.get(label.lower(), label.lower())
        if cf.get("Sparte") == "pv":
            fehlt = [p for p in PFLICHT_EEG if p not in cf]
            if fehlt:
                erg.unvollstaendig.append(
                    {"id": d["id"], "titel": d["title"], "art": "EEG-Abrechnung", "fehlt": fehlt})
            else:
                eeg_pl.append((d, cf))
            continue
        ist_abrechnung = "Kosten effektiv €" in cf or "Kosten vor Bonus €" in cf
        pflicht = PFLICHT_ABRECHNUNG if ist_abrechnung else PFLICHT_VERTRAG
        fehlt = [p for p in pflicht if p not in cf
                 and not (p == "Kosten effektiv €" and "Kosten vor Bonus €" in cf)]
        if cf.get("Sparte") not in ("strom", "gas", "waermepumpe") and "Sparte" not in fehlt:
            fehlt.insert(0, "Sparte")
        if fehlt:
            erg.unvollstaendig.append(
                {"id": d["id"], "titel": d["title"],
                 "art": "Abrechnung" if ist_abrechnung else "Vertrag", "fehlt": fehlt})
            continue
        anbieter = cf.get("Anbieter") or korrespondenten.get(d.get("correspondent")) or ""
        if ist_abrechnung:
            abrechnungen.setdefault((_datum(cf["Gültig bis"]).year, cf["Sparte"]), []).append(
                (d, cf, anbieter))
        else:
            vertraege_pl.append((d, cf, anbieter))
    erg.vertraege = len(vertraege_pl)
    erg.abrechnungen = sum(len(t) for t in abrechnungen.values())
    erg.eeg = len(eeg_pl)

    # --- Verträge
    for d, cf, anbieter in vertraege_pl:
        sparte, beginn = cf["Sparte"], _datum(cf["Gültig ab"])
        v = next((x for x in daten.vertraege if x.paperless_doc_id == d["id"]), None) \
            or next((x for x in daten.vertraege
                     if x.sparte == sparte and x.vertragsbeginn == beginn), None)
        if v is None:
            v = Vertrag(
                id=uuid.uuid4().hex, sparte=sparte, anbieter="", tarif="",
                vertragsbeginn=beginn, vertragsende=_datum(cf["Gültig bis"]),
                arbeitspreis_ct=_zahl(cf["Arbeitspreis ct/kWh"]),
                grundpreis_eur_monat=_zahl(cf["Grundpreis €/Monat"]),
            )
            daten.vertraege.append(v)
        for feld, attr in VERTRAG_MAP.items():
            if feld not in cf:
                continue
            val = cf[feld]
            if attr in _ZAHL_ATTR:
                val = _zahl(val)
            elif attr in _DATUM_ATTR:
                val = _datum(val)
            elif attr == "annahme_kwh":
                val = int(_zahl(val))
            setattr(v, attr, val)
        if "Anbieter" not in cf and not v.anbieter:
            v.anbieter = anbieter
        v.sparte = sparte
        v.paperless_doc_id = d["id"]

    # Zählernummer/MaLo-ID: fehlen sie im Dokument, gilt der Wert aus HA bzw. vom
    # Vorgänger derselben Sparte. Er wird nach Paperless nachgetragen, damit Paperless
    # die vollständige Quelle bleibt.
    pl_feld = {a: f for f, a in VERTRAG_MAP.items()}
    for d, cf, _ in sorted(vertraege_pl, key=lambda t: _datum(t[1]["Gültig ab"])):
        v = next(x for x in daten.vertraege if x.paperless_doc_id == d["id"])
        gesetzt = {a for a in VOM_VORGAENGER if pl_feld[a] in cf}
        EnergieStore.vom_vorgaenger(daten, v, v.vertragsbeginn, gesetzt)
        fehlt = {pl_feld[a]: getattr(v, a) for a in VOM_VORGAENGER
                 if a not in gesetzt and getattr(v, a)}
        if fehlt:
            erg.nachtragen.append((d["id"], fehlt))

    # --- Ist-Werte (Teilrechnungen werden summiert)
    for (jahr, sparte), teile in abrechnungen.items():
        e = next((x for x in daten.ist_werte if x.jahr == jahr and x.sparte == sparte), None)
        if e is None:
            e = IstWert(jahr=jahr, sparte=sparte, verbrauch_kwh=0, kosten_effektiv_eur=0.0)
            daten.ist_werte.append(e)

        def summe(k: str) -> float:
            return round(sum(_zahl(cf.get(k)) or 0 for _, cf, _ in teile), 2)

        e.verbrauch_kwh = int(summe("Verbrauch kWh"))
        if any("Kosten vor Bonus €" in cf for _, cf, _ in teile):
            e.kosten_brutto_eur = summe("Kosten vor Bonus €")
        e.bonus_eur = summe("Bonus €")
        e.kosten_effektiv_eur = round(sum(
            _zahl(cf["Kosten effektiv €"]) if "Kosten effektiv €" in cf
            else (_zahl(cf.get("Kosten vor Bonus €")) or 0) - (_zahl(cf.get("Bonus €")) or 0)
            for _, cf, _ in teile), 2)
        _, cf0, anb0 = teile[-1]
        e.anbieter = anb0
        if cf0.get("Tarif"):
            e.tarif = cf0["Tarif"]
        if cf0.get("Arbeitspreis ct/kWh") is not None:
            e.arbeitspreis_ct = _zahl(cf0["Arbeitspreis ct/kWh"])
        e.paperless_doc_ids = sorted(d["id"] for d, _, _ in teile)

    # --- EEG (Sparte PV)
    if eeg_pl:
        liste = daten.pv.eeg_abrechnungen
        for d, cf in eeg_pl:
            bis = _datum(cf["Gültig bis"])
            e = next((x for x in liste if x.paperless_doc_id == d["id"]), None) \
                or next((x for x in liste if x.bis == bis), None)
            if e is None:
                e = EegAbrechnung(von=None, bis=bis, einspeisung_kwh=0, verguetung_eur=0.0)
                liste.append(e)
            if "Gültig ab" in cf:
                e.von = _datum(cf["Gültig ab"])
            e.bis = bis
            e.einspeisung_kwh = int(_zahl(cf["Verbrauch kWh"]))
            e.verguetung_eur = _zahl(cf["Vergütung €"])
            e.paperless_doc_id = d["id"]
        liste.sort(key=lambda x: x.bis)
        if liste[-1].einspeisung_kwh:
            daten.pv.eeg_verguetung_ct = round(
                liste[-1].verguetung_eur / liste[-1].einspeisung_kwh * 100, 3)

    EnergieStore.sortieren(daten)
    erg.geaendert = daten.to_dict() != vorher
    return erg


# --- Async-Wrapper ---------------------------------------------------------------


async def async_paperless_sync(hass: HomeAssistant, entry) -> SyncErgebnis:
    """Sync ausführen.

    Jeder Fehler: Store bleibt unverändert und die Ausnahme wird erneut geworfen.
    Ungültiger Token startet die erneute Anmeldung (Reauth), andere Fehler
    (Verbindung/Timeout/unerwartete Antwort) legen das Issue `paperless_fehler` an.
    Erfolg: Issue wird gelöscht.
    """
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .repairs import async_fehler_melden, async_fehler_zuruecksetzen

    k = konfig(entry)
    if not k.get(CONF_PAPERLESS_URL) or not k.get(CONF_PAPERLESS_TOKEN):
        raise PaperlessFehler("Paperless nicht konfiguriert")
    laufzeit = entry.runtime_data
    client = PaperlessClient(
        async_get_clientsession(hass), k[CONF_PAPERLESS_URL], k[CONF_PAPERLESS_TOKEN]
    )
    try:
        felder = await client.felder()
        korr = await client.korrespondenten()
        dokumente = await client.dokumente(felder)
        async with laufzeit.lock:
            daten = await laufzeit.store.async_load()
            erg = sync_in_store(daten, dokumente, felder, korr, sparte_optionen_aus(felder))
            if erg.geaendert:
                await laufzeit.store.async_save(daten)
    except Exception as err:  # noqa: BLE001 - jeder Fehler: Issue, Store bleibt unverändert
        name = type(err).__name__
        _LOGGER.error("Paperless-Sync fehlgeschlagen: %s", name)
        if isinstance(err, PaperlessAuthFehler):
            # Token ungültig: HA fragt über die Integrationsseite nach einem neuen
            async_fehler_zuruecksetzen(hass)
            entry.async_start_reauth(hass)
        else:
            async_fehler_melden(hass, name)
        await _merken(laufzeit, {"ok": False, "fehler": name}, erfolg=False)
        raise
    for doc_id, werte in erg.nachtragen:
        # Nachtragen ist Zusatz: ein Fehler hier lässt den Sync gelingen,
        # der nächste Lauf versucht es erneut
        try:
            await client.felder_setzen(doc_id, werte)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Zählernummer/MaLo-ID für Paperless-Dokument %s nicht nachgetragen: %s",
                            doc_id, type(err).__name__)
    if erg.geaendert:
        await laufzeit.coordinator.async_neu_laden()
    async_fehler_zuruecksetzen(hass)
    await _merken(laufzeit, erg.to_dict(), erfolg=True)
    return erg


async def _merken(laufzeit, ergebnis: dict[str, Any], *, erfolg: bool) -> None:
    """Ergebnis merken; der Zeitstempel ist der des letzten erfolgreichen Syncs."""
    vorher = laufzeit.coordinator.paperless_sync
    zeit = dt_util.utcnow() if erfolg else (vorher[0] if vorher else None)
    laufzeit.coordinator.paperless_sync = (zeit, ergebnis)
    await laufzeit.store.async_sync_merken(zeit, ergebnis)
    laufzeit.coordinator.async_update_listeners()
