"""Aktionen (Services) für Handeingabe, Paperless und Import."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .const import (
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
    DOMAIN,
    SPARTEN_VERTRAG,
    konfig,
)
from .models import IstWert, Vertrag
from .paperless import PaperlessClient, PaperlessNichtGefunden, async_paperless_sync
from .statistik import hat_preis_statistik
from .store import EnergieStore

_NAME = {"strom": "Strom", "waermepumpe": "Wärmepumpe", "gas": "Gas"}

_OPT = vol.Any(None, str, int, float, bool)
_BASIS = {
    vol.Required("jahr"): vol.All(vol.Coerce(int), vol.Range(min=2000, max=2100)),
    vol.Required("sparte"): vol.In(SPARTEN_VERTRAG),
}


def _schema(*namen: str, basis: dict | None = None) -> vol.Schema:
    return vol.Schema({**(basis or _BASIS), **{vol.Optional(n): _OPT for n in namen}})


def _fehler(key: str, **ph: Any) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key=key,
        translation_placeholders={k: str(v) for k, v in ph.items()},
    )


def _leer(roh: Any) -> bool:
    return roh is None or str(roh).strip() in ("", "None")


def zahl(roh: Any) -> float | None:
    if _leer(roh):
        return None
    try:
        return round(float(str(roh).replace(",", ".")), 4)
    except ValueError as err:
        raise _fehler("zahl_ungueltig", wert=roh) from err


def ganzzahl(roh: Any) -> int | None:
    z = zahl(roh)
    return None if z is None else int(z)


def datum(roh: Any) -> date | None:
    if _leer(roh):
        return None
    try:
        return date.fromisoformat(str(roh)[:10])
    except ValueError as err:
        raise _fehler("datum_ungueltig", wert=roh) from err


def text(roh: Any) -> str | None:
    return None if _leer(roh) else str(roh).strip()


# (Formularfeld, Attribut, Paperless-Feld, Wandler)
_VERTRAG_FELDER = [
    ("anbieter", "anbieter", "Anbieter", text),
    ("tarif", "tarif", "Tarif", text),
    ("beginn", "vertragsbeginn", "Gültig ab", datum),
    ("ende", "vertragsende", "Gültig bis", datum),
    ("arbeitspreis_ct", "arbeitspreis_ct", "Arbeitspreis ct/kWh", zahl),
    ("grundpreis_eur_monat", "grundpreis_eur_monat", "Grundpreis €/Monat", zahl),
    ("abschlag_eur_monat", "abschlag_eur_monat", "Abschlag €/Monat", zahl),
    ("bonus_eur", "bonus_eur", "Bonus €", zahl),
    ("annahme_kwh", "annahme_kwh", "Verbrauch kWh", ganzzahl),
    ("kuendigungsfrist", "kuendigungsfrist", "Kündigungsfrist", text),
    ("kuendigung_bis", "kuendigung_bis", "Kündigen bis", datum),
    ("zaehler", "zaehler", "Zählernummer", text),
    ("malo_id", "malo_id", "MaLo-ID", text),
    ("brennwert", "brennwert", None, zahl),
    ("zustandszahl", "zustandszahl", None, zahl),
    ("preis_sensor", "preis_sensor", None, text),
]


def _entry(hass: HomeAssistant):
    for e in hass.config_entries.async_entries(DOMAIN):
        if e.state is ConfigEntryState.LOADED:
            return e
    raise _fehler("kein_eintrag")


def _client(hass: HomeAssistant, entry) -> PaperlessClient | None:
    k = konfig(entry)
    if not k.get(CONF_PAPERLESS_URL) or not k.get(CONF_PAPERLESS_TOKEN):
        return None
    return PaperlessClient(
        async_get_clientsession(hass), k[CONF_PAPERLESS_URL], k[CONF_PAPERLESS_TOKEN]
    )


async def _paperless_setzen(
    hass: HomeAssistant, entry, v: Vertrag, werte: dict[str, Any]
) -> str:
    """Werte nach Paperless zurückschreiben; Hinweistext für die Meldung.

    Ohne Paperless-Konfiguration wird nichts versucht. Fehlt das Dokument in
    Paperless (404), wird die Verknüpfung gelöst und nur lokal gespeichert.
    """
    doc_id = v.paperless_doc_id
    if not doc_id or not werte:
        return ""
    client = _client(hass, entry)
    if client is None:
        return " (Paperless nicht konfiguriert, nur lokal geändert)"
    try:
        await client.felder_setzen(doc_id, werte)
    except PaperlessNichtGefunden:
        v.paperless_doc_id = None
        return (f" (Paperless-Dokument {doc_id} nicht mehr vorhanden, "
                "Verknüpfung entfernt, nur lokal gespeichert)")
    except Exception as err:  # noqa: BLE001
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="paperless_fehlgeschlagen",
            translation_placeholders={"fehler": type(err).__name__},
        ) from err
    return f" (auch in Paperless-Dokument {doc_id} gesetzt)"


async def _speichern(entry, daten) -> None:
    EnergieStore.sortieren(daten)
    await entry.runtime_data.store.async_save(daten)
    await entry.runtime_data.coordinator.async_neu_laden()


def _vertrag_suchen(daten, p) -> tuple[Vertrag | None, str]:
    name = f"{_NAME[p['sparte']]} {p['jahr']}"
    return EnergieStore.vertrag_finden(daten, p["sparte"], p["jahr"], datum(p.get("gueltig_ab"))), name


_NAME_FELD = {"zaehler": "Zählernummer", "malo_id": "MaLo-ID",
              "preis_sensor": "Dynamischer Preis (Sensor)"}


def _gesperrt(
    hass: HomeAssistant, handler: Callable[[ServiceCall], Awaitable[dict[str, str]]]
) -> Callable[[ServiceCall], Awaitable[dict[str, str]]]:
    """Handler unter der Store-Sperre des Eintrags ausführen (Laden-Ändern-Speichern)."""

    async def ausfuehren(call: ServiceCall) -> dict[str, str]:
        async with _entry(hass).runtime_data.lock:
            return await handler(call)

    return ausfuehren


def async_setup_services(hass: HomeAssistant) -> None:
    """Aktionen einmalig auf Integrationsebene registrieren."""

    async def vertrag_eintragen(call: ServiceCall) -> dict[str, str]:
        p = call.data
        entry = _entry(hass)
        daten = await entry.runtime_data.store.async_load()
        jahr = p["jahr"]
        werte = {a: (pl, w(p.get(f))) for f, a, pl, w in _VERTRAG_FELDER}
        werte = {a: v for a, v in werte.items() if v[1] is not None}
        # Leer übergeben heißt: zurück zum festen Preis
        fest = "preis_sensor" in p and _leer(p["preis_sensor"])
        if not werte and not fest:
            raise _fehler("keine_werte")
        if "preis_sensor" in werte and not await hat_preis_statistik(
            hass, werte["preis_sensor"][1]
        ):
            raise _fehler("preis_sensor_ohne_statistik", sensor=werte["preis_sensor"][1])
        v, name = _vertrag_suchen(daten, p)
        neu = v is None
        uebernommen: list[str] = []
        if neu:
            fehlend = [
                n for n, a in (("Anbieter", "anbieter"), ("Arbeitspreis", "arbeitspreis_ct"),
                               ("Grundpreis", "grundpreis_eur_monat")) if a not in werte
                and not (a == "arbeitspreis_ct" and "preis_sensor" in werte)
            ]
            if fehlend:
                raise _fehler("pflichtfeld_neu", name=name, fehlend=", ".join(fehlend))
            beginn = werte["vertragsbeginn"][1] if "vertragsbeginn" in werte else (
                datum(p.get("gueltig_ab")) or date(jahr, 1, 1))
            v = Vertrag(
                id=uuid.uuid4().hex, sparte=p["sparte"], anbieter="", tarif="",
                vertragsbeginn=beginn, vertragsende=date(jahr, 12, 31),
                arbeitspreis_ct=0, grundpreis_eur_monat=0,
            )
            uebernommen = [_NAME_FELD[a] for a in EnergieStore.vom_vorgaenger(
                daten, v, beginn, set(werte))]
        elif fest and v.preis_sensor and not (
            werte.get("arbeitspreis_ct", (None, v.arbeitspreis_ct))[1]
        ):
            raise _fehler("pflichtfeld_fest", name=name)
        # erst auf einer Kopie prüfen, damit bei Fehlern nichts halb geändert ist
        neu_beginn = werte["vertragsbeginn"][1] if "vertragsbeginn" in werte else v.vertragsbeginn
        if neu_beginn.year != jahr:
            raise _fehler("beginn_passt_nicht", beginn=neu_beginn.isoformat(), jahr=jahr)
        neu_ende = werte["vertragsende"][1] if "vertragsende" in werte else v.vertragsende
        if neu_ende < neu_beginn:
            raise _fehler("ende_vor_beginn", ende=neu_ende.isoformat(),
                          beginn=neu_beginn.isoformat())
        for a, (_pl, w) in werte.items():
            setattr(v, a, w)
        if fest:
            v.preis_sensor = None
        if neu:
            daten.vertraege.append(v)
        pl_werte = {pl: (w.isoformat() if isinstance(w, date) else w)
                    for _a, (pl, w) in werte.items() if pl}
        zusatz = await _paperless_setzen(hass, entry, v, pl_werte)
        await _speichern(entry, daten)
        geaendert = ", ".join(
            [pl or _NAME_FELD.get(a, a) for a, (pl, _w) in werte.items()]
            + (["fester Preis"] if fest else [])
        )
        return {"meldung": f"Vertrag {name} ({v.anbieter}) "
                f"{'angelegt' if neu else 'ergänzt'}: {geaendert}{zusatz}"
                + (f" ({', '.join(uebernommen)} vom vorherigen Vertrag übernommen)"
                   if uebernommen else "")}

    async def ist_wert_eintragen(call: ServiceCall) -> dict[str, str]:
        p = call.data
        entry = _entry(hass)
        daten = await entry.runtime_data.store.async_load()
        jahr, sparte = p["jahr"], p["sparte"]
        name = f"{_NAME[sparte]} {jahr}"
        e = next((x for x in daten.ist_werte if x.jahr == jahr and x.sparte == sparte), None)
        if e and e.paperless_doc_ids and _client(hass, entry) is not None:
            raise _fehler("ist_aus_paperless", name=name,
                          dokumente=", ".join(map(str, e.paperless_doc_ids)))
        kwh, brutto, bonus = zahl(p.get("verbrauch_kwh")), zahl(p.get("kosten_vor_bonus")), zahl(p.get("bonus")) or 0
        effektiv = zahl(p.get("kosten_effektiv"))
        if effektiv is None and brutto is not None:
            effektiv = round(brutto - bonus, 2)
        if not kwh or effektiv is None:
            raise _fehler("ist_pflicht")
        if e is None:
            e = IstWert(jahr=jahr, sparte=sparte, verbrauch_kwh=0, kosten_effektiv_eur=0)
            daten.ist_werte.append(e)
        e.verbrauch_kwh, e.bonus_eur, e.kosten_effektiv_eur = int(kwh), bonus, effektiv
        e.paperless_doc_ids = []  # Handeingabe ersetzt die Paperless-Werte
        e.quelle = "Handeingabe " + date.today().strftime("%d.%m.%Y")
        if brutto is not None:
            e.kosten_brutto_eur = brutto
        for k in ("anbieter", "hinweis"):
            if text(p.get(k)):
                setattr(e, k, text(p[k]))
        await _speichern(entry, daten)
        return {"meldung": f"Ist-Wert {name} gespeichert: {int(kwh)} kWh, {effektiv:.2f} € effektiv"}

    async def bonus_erhalten(call: ServiceCall) -> dict[str, str]:
        p = call.data
        entry = _entry(hass)
        daten = await entry.runtime_data.store.async_load()
        v, name = _vertrag_suchen(daten, p)
        if v is None:
            raise _fehler("vertrag_nicht_gefunden", name=name)
        betrag = zahl(p.get("betrag"))
        if betrag is None:
            betrag = v.bonus_eur
        tag = datum(p.get("datum")) or date.today()
        v.bonus_ausgezahlt_eur, v.bonus_ausgezahlt_am = betrag, tag
        zusatz = await _paperless_setzen(
            hass, entry, v,
            {"Bonus ausgezahlt €": betrag, "Bonus ausgezahlt am": tag.isoformat()},
        )
        await _speichern(entry, daten)
        return {"meldung": f"Bonus {name} ({v.anbieter}): {betrag} € am {tag.isoformat()} erhalten{zusatz}"}

    async def vertrag_gekuendigt(call: ServiceCall) -> dict[str, str]:
        p = call.data
        entry = _entry(hass)
        daten = await entry.runtime_data.store.async_load()
        v, name = _vertrag_suchen(daten, p)
        if v is None:
            raise _fehler("vertrag_nicht_gefunden", name=name)
        wert = str(p.get("gekuendigt", True)).strip().lower() in ("true", "1", "on", "ja", "yes")
        v.gekuendigt = wert
        zusatz = await _paperless_setzen(hass, entry, v, {"Gekündigt": wert})
        await _speichern(entry, daten)
        return {"meldung": f"Vertrag {name} ({v.anbieter}): "
                f"{'gekündigt' if wert else 'nicht gekündigt'}{zusatz}"}

    async def vertrag_loeschen(call: ServiceCall) -> dict[str, str]:
        p = call.data
        entry = _entry(hass)
        daten = await entry.runtime_data.store.async_load()
        v, name = _vertrag_suchen(daten, p)
        if v is None:
            raise _fehler("vertrag_nicht_gefunden", name=name)
        if v.paperless_doc_id and _client(hass, entry) is not None:
            raise _fehler("loeschen_paperless", name=name, dokument=v.paperless_doc_id)
        daten.vertraege.remove(v)
        await _speichern(entry, daten)
        return {"meldung": f"Vertrag {name} ({v.anbieter}) gelöscht"}

    async def paperless_sync(call: ServiceCall) -> dict[str, str]:
        entry = _entry(hass)
        try:
            erg = await async_paperless_sync(hass, entry)
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="paperless_fehlgeschlagen",
                translation_placeholders={"fehler": type(err).__name__},
            ) from err
        return {"meldung": f"Paperless-Sync: {erg.dokumente} Dokumente, {erg.vertraege} Verträge, "
                f"{erg.abrechnungen} Abrechnungen, {erg.eeg} EEG"}

    async def paperless_felder_anlegen(call: ServiceCall) -> dict[str, str]:
        entry = _entry(hass)
        client = _client(hass, entry)
        if client is None:
            raise _fehler("paperless_nicht_konfiguriert")
        try:
            erg = await client.felder_anlegen()
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="paperless_fehlgeschlagen",
                translation_placeholders={"fehler": type(err).__name__},
            ) from err
        return {"meldung": f"Felder angelegt: {len(erg['angelegt'])}, "
                f"Optionen ergänzt: {len(erg['optionen_ergaenzt'])}"}

    dienste = {
        "vertrag_eintragen": (_gesperrt(hass, vertrag_eintragen), _schema(
            "gueltig_ab", *[f for f, *_ in _VERTRAG_FELDER])),
        "ist_wert_eintragen": (_gesperrt(hass, ist_wert_eintragen), _schema(
            "verbrauch_kwh", "kosten_vor_bonus", "bonus", "kosten_effektiv", "anbieter", "hinweis")),
        "bonus_erhalten": (_gesperrt(hass, bonus_erhalten), _schema("gueltig_ab", "betrag", "datum")),
        "vertrag_gekuendigt": (_gesperrt(hass, vertrag_gekuendigt), _schema("gueltig_ab", "gekuendigt")),
        "vertrag_loeschen": (_gesperrt(hass, vertrag_loeschen), _schema("gueltig_ab")),
        "paperless_sync": (paperless_sync, vol.Schema({})),  # sperrt selbst
    }
    for name, (handler, schema) in dienste.items():
        hass.services.async_register(
            DOMAIN, name, handler, schema=schema, supports_response=SupportsResponse.OPTIONAL
        )
    # Nur für Administratoren: legt Felder in Paperless an
    admin = {
        "paperless_felder_anlegen": (paperless_felder_anlegen, vol.Schema({})),
    }
    for name, (handler, schema) in admin.items():
        async_register_admin_service(
            hass, DOMAIN, name, handler, schema, SupportsResponse.OPTIONAL
        )
