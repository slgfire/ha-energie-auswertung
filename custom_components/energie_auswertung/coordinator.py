"""Coordinator: verbindet Store, Langzeitstatistik und Rechenmodule."""

from __future__ import annotations

import calendar
import logging
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import pv as pv_rechnung
from .abschlag import AbschlagVorhersage, verbrauch_basis, vorhersage
from .const import (
    CONF_BRENNWERT,
    CONF_EINSPEISUNG,
    CONF_GAS,
    CONF_NETZBEZUG,
    CONF_PV,
    CONF_SPARTEN,
    CONF_WP,
    CONF_WP_ART,
    CONF_ZUSTANDSZAHL,
    DEFAULT_BRENNWERT,
    DEFAULT_ZUSTANDSZAHL,
    DOMAIN,
    WP_ART_EIGENER_ZAEHLER,
    WP_ART_ZWISCHENZAEHLER,
    konfig,
)
from .dynamisch import (
    Preise,
    Stunden,
    Tage,
    durchschnitt_ct,
    faktor_ct,
    tageskosten,
    zeitraum_durchschnitt,
)
from .models import EnergieDaten, Vertrag
from .statistik import (
    erstes_jahr,
    gas_einheit,
    in_kwh,
    monatswerte,
    stundenpreise,
    stundenwerte,
)
from .store import EnergieStore
from .tarif import (
    Kosten,
    bonus_offen,
    jahreskosten,
    kosten_zeitraum,
    kuendigung_naechste,
    profil,
    prognose,
    vertrag_am,
)

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVALL = timedelta(minutes=15)
FRUEHESTES_JAHR = 2015

# Zähler-Schlüssel (wie in EnergieDaten.jahreswerte) → Config-Key
ZAEHLER = {
    "netzbezug": CONF_NETZBEZUG,
    "einspeisung": CONF_EINSPEISUNG,
    "pv": CONF_PV,
    "waermepumpe": CONF_WP,
    "gas": CONF_GAS,
}
# Vertragssparte → Zähler, nach dem abgerechnet wird (Strom: Netzbezug)
SPARTE_ZAEHLER = {"strom": "netzbezug", "waermepumpe": "waermepumpe", "gas": "gas"}

GEHEIM = ("malo_id", "zaehler")


def bereinigt(vertrag: Vertrag) -> dict[str, Any]:
    """Vertrag als JSON-taugliches Dict ohne MaLo und Zählernummer."""
    return {k: v for k, v in vertrag.to_dict().items() if k not in GEHEIM}


def zaehler_entitaeten(k: dict) -> dict[str, str]:
    """Konfigurierte Zähler: Schlüssel → entity_id."""
    return {name: k[conf] for name, conf in ZAEHLER.items() if k.get(conf)}


def vertragssparten(k: dict) -> list[str]:
    """Sparten mit eigenen Verträgen und Kosten-Sensoren."""
    gewaehlt = k.get(CONF_SPARTEN) or ["strom"]
    sparten = ["strom"]
    if (
        "waermepumpe" in gewaehlt
        and k.get(CONF_WP)
        and k.get(CONF_WP_ART) == WP_ART_EIGENER_ZAEHLER
    ):
        sparten.append("waermepumpe")
    if "gas" in gewaehlt and k.get(CONF_GAS):
        sparten.append("gas")
    return sparten


def hat_pv(k: dict) -> bool:
    return "pv" in (k.get(CONF_SPARTEN) or []) and bool(k.get(CONF_PV))


def hat_wp_zwischenzaehler(k: dict) -> bool:
    return (
        "waermepumpe" in (k.get(CONF_SPARTEN) or [])
        and bool(k.get(CONF_WP))
        and k.get(CONF_WP_ART) == WP_ART_ZWISCHENZAEHLER
    )


@dataclass
class SparteErgebnis:
    """Kennzahlen einer Vertragssparte im laufenden Jahr."""

    vertrag: Vertrag | None
    kosten_bisher: Kosten
    kosten_prognose: Kosten
    kwh_prognose: float
    # Nur bei dynamischem Tarif im laufenden Jahr, sonst None
    stunden_ohne_preis: int | None = None
    # None: kein Abschlag eingetragen oder Verbrauchsdaten fehlen
    abschlag: AbschlagVorhersage | None = None


@dataclass
class EnergieErgebnis:
    """Ergebnis einer Aktualisierung."""

    jahr: int
    heute: date
    daten: EnergieDaten
    sparten: dict[str, SparteErgebnis] = field(default_factory=dict)
    # Jahr → {Sparte: jahreskosten-Dict, "pv"/"einspeisung"/"netzbezug": kWh}
    jahreswerte: dict[int, dict[str, Any]] = field(default_factory=dict)
    pv: dict | None = None
    kuendigung: Vertrag | None = None
    bonus_offen: list[Vertrag] = field(default_factory=list)
    wp_anteil: dict | None = None
    # Zähler → {"Jahr": 12 Monatswerte in kWh (None = Zukunft/keine Daten)}
    # für laufendes und Vorjahr; Grundlage der Monatsdiagramme
    monate: dict[str, dict[str, list[float | None]]] = field(default_factory=dict)
    # Dynamische Verträge: Vertrags-ID → Durchschnittspreis in ct/kWh
    durchschnitt: dict[str, float] = field(default_factory=dict)


def _verteilt(jahr: int, kwh: float) -> dict[int, float]:
    """Jahreswert gleichmäßig nach Tagen auf die Monate verteilen.

    So rechnet ``tarif`` jeden Tag mit dem dann gültigen Vertrag; ein
    Vertragswechsel im Jahr wird anteilig berücksichtigt.
    """
    tage_jahr = 366 if calendar.isleap(jahr) else 365
    return {
        m: kwh * calendar.monthrange(jahr, m)[1] / tage_jahr for m in range(1, 13)
    }


class EnergieCoordinator(DataUpdateCoordinator[EnergieErgebnis]):
    """Rechnet alle 15 Minuten Kosten und Kennzahlen neu."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, store: EnergieStore) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVALL,
        )
        self._store = store
        self._daten: EnergieDaten | None = None
        # Rohwerte (kWh bzw. m³) abgeschlossener Jahre: (Jahr, Zähler) → Monate
        self._cache: dict[tuple[int, str], dict[int, float]] = {}
        self._cache_jahr: int | None = None
        # Dynamische Tarife, abgeschlossene Jahre: Stundenwerte je Zähler bzw. Preissensor
        self._cache_stunden: dict[tuple[int, str], Stunden] = {}
        self._cache_preise: dict[tuple[int, str], Preise] = {}
        self._preis_sensoren: set[str] = set()
        self._preis_abmelden: CALLBACK_TYPE | None = None
        entry.async_on_unload(self._preise_abmelden)
        self._erstes_jahr: dict[str, int | None] = {}
        # Letzter Paperless-Sync: Zeitpunkt des letzten Erfolgs und Ergebnis des letzten Laufs
        self.paperless_sync: tuple[datetime | None, dict[str, Any]] | None = None

    async def async_neu_laden(self) -> None:
        """Store neu lesen und sofort rechnen (nach jeder Änderung)."""
        self._daten = await self._store.async_load()
        await self.async_refresh()

    async def _roh(
        self, schluessel: str, entity_id: str, jahr: int, heute: date
    ) -> dict[int, float]:
        """Monatswerte des Zählers; abgeschlossene Jahre aus dem Cache.

        Am 1.1. wird das Vorjahr noch nicht zwischengespeichert, weil die
        Statistik der letzten Stunden des 31.12. evtl. noch fehlt.
        """
        if jahr < heute.year and (jahr, schluessel) in self._cache:
            return self._cache[(jahr, schluessel)]
        # Identität: m³ bleiben m³, die Umrechnung erfolgt mit aktuellen Verträgen
        werte = await monatswerte(self.hass, entity_id, jahr, lambda _m, x: x)
        # Leere Ergebnisse nicht merken: Die Statistik kann noch nachkommen
        # (Recorder schreibt nach einem Import oder einer Migration noch)
        if werte and self._abgeschlossen(jahr, heute):
            self._cache[(jahr, schluessel)] = werte
        return werte

    @callback
    def _preise_abmelden(self) -> None:
        if self._preis_abmelden:
            self._preis_abmelden()
            self._preis_abmelden = None
        self._preis_sensoren = set()

    @callback
    def _preise_verfolgen(self, sensoren: set[str]) -> None:
        """„Preis aktuell“ sofort mitführen, wenn sich ein Stundenpreis ändert."""
        if sensoren == self._preis_sensoren:
            return
        self._preise_abmelden()
        self._preis_sensoren = sensoren
        if sensoren:
            self._preis_abmelden = async_track_state_change_event(
                self.hass, sensoren, self._preis_geaendert
            )

    @callback
    def _preis_geaendert(self, _event) -> None:
        self.async_update_listeners()

    def preis_jetzt_ct(self, vertrag: Vertrag) -> float | None:
        """Aktueller Arbeitspreis; bei dynamischem Tarif der Wert des Preissensors."""
        if not vertrag.preis_sensor:
            return vertrag.arbeitspreis_ct
        st = self.hass.states.get(vertrag.preis_sensor)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(st.state) * faktor_ct(st.attributes.get("unit_of_measurement"))
        except ValueError:
            return None

    async def _stunden(
        self, schluessel: str, entity_id: str, jahr: int, heute: date
    ) -> Stunden:
        """Stundenwerte des Zählers in kWh bzw. m³; abgeschlossene Jahre aus dem Cache."""
        if jahr < heute.year and (jahr, schluessel) in self._cache_stunden:
            return self._cache_stunden[(jahr, schluessel)]
        roh, einheit = await stundenwerte(self.hass, entity_id, jahr)
        faktor = in_kwh(einheit)
        werte = [(ts, beginn.date(), wert * faktor) for ts, beginn, wert in roh]
        if werte and self._abgeschlossen(jahr, heute):
            self._cache_stunden[(jahr, schluessel)] = werte
        return werte

    async def _preise(self, entity_id: str, jahr: int, heute: date) -> Preise:
        """Stundenpreise in ct/kWh; abgeschlossene Jahre aus dem Cache."""
        if jahr < heute.year and (jahr, entity_id) in self._cache_preise:
            return self._cache_preise[(jahr, entity_id)]
        werte = await stundenpreise(self.hass, entity_id, jahr)
        if werte and self._abgeschlossen(jahr, heute):
            self._cache_preise[(jahr, entity_id)] = werte
        return werte

    @staticmethod
    def _abgeschlossen(jahr: int, heute: date) -> bool:
        """Vorjahre; am 1.1. kann die Statistik des 31.12. noch fehlen."""
        neujahr = heute.month == 1 and heute.day == 1 and jahr == heute.year - 1
        return jahr < heute.year and not neujahr

    def _gas_umrechnung(self, k: dict, vertraege: list[Vertrag], jahr: int):
        def umrechnung(monat: int, m3: float) -> float:
            v = vertrag_am(vertraege, "gas", date(jahr, monat, 15))
            brennwert = (v and v.brennwert) or k.get(CONF_BRENNWERT) or DEFAULT_BRENNWERT
            zustand = (
                (v and v.zustandszahl) or k.get(CONF_ZUSTANDSZAHL) or DEFAULT_ZUSTANDSZAHL
            )
            return m3 * brennwert * zustand

        return umrechnung

    async def _startjahr(self, zaehler: dict[str, str], daten: EnergieDaten, jahr: int) -> int:
        kandidaten = [jahr]
        for name, entity_id in zaehler.items():
            if name not in self._erstes_jahr:
                self._erstes_jahr[name] = await erstes_jahr(
                    self.hass, entity_id, FRUEHESTES_JAHR
                )
            if self._erstes_jahr[name] is not None:
                kandidaten.append(self._erstes_jahr[name])
        kandidaten += [v.vertragsbeginn.year for v in daten.vertraege]
        kandidaten += list(daten.jahreswerte)
        kandidaten += [i.jahr for i in daten.ist_werte]
        return max(min(kandidaten), FRUEHESTES_JAHR)

    async def _async_update_data(self) -> EnergieErgebnis:
        if self._daten is None:
            self._daten = await self._store.async_load()
        daten = self._daten
        k = konfig(self.config_entry)
        jetzt = dt_util.now()
        heute = jetzt.date()
        jahr = heute.year
        if self._cache_jahr != jahr:
            self._cache.clear()
            self._cache_stunden.clear()
            self._cache_preise.clear()
            self._erstes_jahr.clear()
            self._cache_jahr = jahr

        zaehler = zaehler_entitaeten(k)
        gas_m3 = "gas" in zaehler and await gas_einheit(self.hass, zaehler["gas"]) == "m3"

        gemerkt: dict[tuple[str, int], dict[int, float]] = {}
        geschaetzt: set[tuple[str, int]] = set()  # Jahreswert statt Statistik

        async def monate(name: str, j: int) -> dict[int, float]:
            """kWh je Monat; Vorjahre mit Lücken aus daten.jahreswerte.

            Für ein Vorjahr gewinnt ein Seed-Wert aus ``daten.jahreswerte``,
            sobald die Statistik nicht alle 12 Monate mit Werten > 0 hat
            (z. B. Statistik erst ab September oder nur der Startwert der
            Summe). Der Seed wird nach Tagen auf die Monate verteilt.
            """
            if (name, j) in gemerkt:
                return gemerkt[(name, j)]
            werte: dict[int, float] = {}
            if name in zaehler:
                werte = await self._roh(name, zaehler[name], j, heute)
                if name == "gas" and gas_m3:
                    umrechnung = self._gas_umrechnung(k, daten.vertraege, j)
                    werte = {m: umrechnung(m, x) for m, x in werte.items()}
            vollstaendig = all((werte.get(m) or 0) > 0 for m in range(1, 13))
            if j < jahr and not vollstaendig:
                seed = daten.jahreswerte.get(j, {}).get(name)
                if seed:
                    werte = _verteilt(j, float(seed))
                    geschaetzt.add((name, j))
            gemerkt[(name, j)] = werte
            return werte

        async def hat_daten(name: str, j: int) -> bool:
            """Verbrauchsdaten (Statistik > 0 oder Seed) für Zähler und Jahr."""
            return any(w > 0 for w in (await monate(name, j)).values())

        sparten = vertragssparten(k)
        ergebnis = EnergieErgebnis(jahr=jahr, heute=heute, daten=daten)

        async def stunden(name: str, j: int) -> Stunden:
            werte = await self._stunden(name, zaehler[name], j, heute)
            if name == "gas" and gas_m3:
                umrechnung = self._gas_umrechnung(k, daten.vertraege, j)
                werte = [(ts, tag, umrechnung(tag.month, x)) for ts, tag, x in werte]
            return werte

        # Dynamische Verträge rechnen überall, wo ein fester Preis nötig ist
        # (Prognose, PV-Ersparnis), mit ihrem Durchschnittspreis
        vertraege: list[Vertrag] = []
        for v in daten.vertraege:
            name = SPARTE_ZAEHLER.get(v.sparte)
            if v.preis_sensor and v.sparte in sparten and name in zaehler:
                von, bis = zeitraum_durchschnitt(v, heute)
                std: Stunden = []
                preise: Preise = {}
                for j in range(von.year, bis.year + 1):
                    std += await stunden(name, j)
                    preise |= await self._preise(v.preis_sensor, j, heute)
                schnitt = durchschnitt_ct(std, preise, von, bis)
                if schnitt is not None:
                    ergebnis.durchschnitt[v.id] = schnitt
                    v = replace(v, arbeitspreis_ct=schnitt)
            vertraege.append(v)

        async def dynamisch(sparte: str, j: int) -> tuple[Tage, int | None]:
            """Gemessene Tageskosten im Jahr; leer ohne dynamischen Vertrag."""
            name = SPARTE_ZAEHLER[sparte]
            sensoren = {
                v.preis_sensor
                for v in daten.vertraege
                if v.sparte == sparte
                and v.preis_sensor
                and v.vertragsbeginn.year <= j <= v.vertragsende.year
            }
            if not sensoren or name not in zaehler or (name, j) in geschaetzt:
                return {}, None
            return tageskosten(
                await stunden(name, j),
                {s: await self._preise(s, j, heute) for s in sensoren},
                daten.vertraege,
                sparte,
            )

        # Laufendes Jahr je Vertragssparte
        for sparte in sparten:
            name = SPARTE_ZAEHLER[sparte]
            akt = await monate(name, jahr)
            vorjahr = await monate(name, jahr - 1)
            anteile = profil(vorjahr)
            tage, ohne_preis = await dynamisch(sparte, jahr)
            vertrag = vertrag_am(vertraege, sparte, heute)
            annahme = vertrag.annahme_kwh if vertrag else None
            kosten_prog, kwh_prog = prognose(
                akt,
                vertraege,
                sparte,
                jahr,
                jetzt,
                anteile,
                tage,
                verbrauch_basis(heute, 0, vorjahr, annahme),
            )
            ergebnis.sparten[sparte] = SparteErgebnis(
                vertrag=vertrag,
                kosten_bisher=kosten_zeitraum(akt, vertraege, sparte, jahr, heute, tage),
                kosten_prognose=kosten_prog,
                kwh_prognose=kwh_prog,
                stunden_ohne_preis=ohne_preis,
                abschlag=vorhersage(
                    vertrag,
                    heute,
                    (heute.day - 1 + jetzt.hour / 24)
                    / calendar.monthrange(jahr, heute.month)[1],
                    {jahr - 1: vorjahr, jahr: akt},
                    anteile,
                    verbrauch_basis(heute, kwh_prog, vorjahr, annahme),
                ),
            )

        # Jahreswerte (laufendes Jahr nur bis heute)
        start = await self._startjahr(zaehler, daten, jahr)
        for j in range(start, jahr + 1):
            bis = heute if j == jahr else date(j, 12, 31)
            eintrag: dict[str, Any] = {}
            for sparte in sparten:
                name = SPARTE_ZAEHLER[sparte]
                verbrauch = await monate(name, j)
                werte = jahreskosten(
                    j,
                    sparte,
                    verbrauch,
                    vertraege,
                    daten.ist_werte,
                    bis=bis,
                    tage=(await dynamisch(sparte, j))[0],
                )
                if werte["quelle"] != "rechnung" and not await hat_daten(name, j):
                    # Weder Statistik noch Seed: keine Grundpreis-Phantomkosten
                    werte = {
                        "kwh": None,
                        "eur": None,
                        "effektiv_ct": None,
                        "quelle": "keine_daten",
                        "anbieter": werte["anbieter"],
                    }
                eintrag[sparte] = werte
            for name in ("pv", "einspeisung", "netzbezug"):
                if name in zaehler or daten.jahreswerte.get(j, {}).get(name):
                    eintrag[name] = round(sum((await monate(name, j)).values()), 2)
            ergebnis.jahreswerte[j] = eintrag

        for name in zaehler:
            ergebnis.monate[name] = {}
            for j in (jahr - 1, jahr):
                werte = await monate(name, j)
                ergebnis.monate[name][str(j)] = [
                    None
                    if (j == jahr and m > heute.month) or werte.get(m) is None
                    else round(werte[m], 2)
                    for m in range(1, 13)
                ]

        akt_jahr = ergebnis.jahreswerte[jahr]
        netz = akt_jahr.get("netzbezug", 0.0)
        einsp = akt_jahr.get("einspeisung", 0.0)
        pv_kwh = akt_jahr.get("pv", 0.0)

        if hat_pv(k):
            # Nur Jahre mit PV-Daten; Jahre ohne Daten verfälschen den Jahresertrag
            pv_jahre = {
                j: {"pv": w.get("pv", 0.0), "einspeisung": w.get("einspeisung", 0.0)}
                for j, w in ergebnis.jahreswerte.items()
                if await hat_daten("pv", j)
            }
            ergebnis.pv = {
                "eigenverbrauchsquote": pv_rechnung.eigenverbrauchsquote(pv_kwh, einsp),
                "autarkiegrad": pv_rechnung.autarkiegrad(pv_kwh, einsp, netz),
                "amortisation": pv_rechnung.amortisation(
                    daten.pv,
                    pv_jahre,
                    vertraege,
                    heute,
                    daten.ist_werte,
                ),
            }

        if hat_wp_zwischenzaehler(k):
            wp_kwh = sum((await monate("waermepumpe", jahr)).values())
            gesamt = netz + max(pv_kwh - einsp, 0.0)
            anteil = min(wp_kwh / gesamt, 1.0) if gesamt > 0 else 0.0
            ergebnis.wp_anteil = {
                "eur": round(ergebnis.sparten["strom"].kosten_bisher.eur * anteil, 2),
                "anteil_prozent": round(anteil * 100, 1),
            }

        ergebnis.kuendigung = kuendigung_naechste(daten.vertraege, heute)
        ergebnis.bonus_offen = bonus_offen(daten.vertraege, heute)
        self._preise_verfolgen(
            {
                e.vertrag.preis_sensor
                for e in ergebnis.sparten.values()
                if e.vertrag and e.vertrag.preis_sensor
            }
        )
        return ergebnis
