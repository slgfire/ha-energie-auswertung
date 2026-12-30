"""Sensoren der Energie-Auswertung."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EnergieConfigEntry
from .const import CONF_PAPERLESS_URL, DOMAIN, konfig
from .coordinator import (
    EnergieCoordinator,
    EnergieErgebnis,
    bereinigt,
    hat_pv,
    hat_wp_zwischenzaehler,
    vertragssparten,
    zaehler_entitaeten,
)

EUR = "EUR"
# Alle Werte kommen aus dem Coordinator, kein eigenes Abfragen je Entität
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EnergieSensorBeschreibung(SensorEntityDescription):
    """Beschreibung mit Wert-, Attribut- und Verfügbarkeitsfunktion."""

    wert: Callable[[EnergieErgebnis, EnergieCoordinator], Any]
    attribute: Callable[[EnergieErgebnis, EnergieCoordinator], dict[str, Any]] | None = None
    verfuegbar: Callable[[EnergieErgebnis], bool] | None = None


def _sparte(s: str) -> list[EnergieSensorBeschreibung]:
    def erg(d: EnergieErgebnis):
        return d.sparten[s]

    def prognose_attr(d: EnergieErgebnis, _c) -> dict[str, Any]:
        e = erg(d)
        annahme = e.vertrag.annahme_kwh if e.vertrag else None
        abweichung = (
            round((e.kwh_prognose - annahme) / annahme * 100, 1) if annahme else None
        )
        return {
            "verbrauch_prognose_kwh": e.kwh_prognose,
            "annahme_vertrag_kwh": annahme,
            "abweichung_prozent": abweichung,
        }

    return [
        EnergieSensorBeschreibung(
            key=f"{s}_vertrag_aktuell",
            # Nur Text; das Dashboard zeigt den Vertrag ohnehin an
            entity_registry_enabled_default=False,
            wert=lambda d, _c: (
                f"{erg(d).vertrag.anbieter} – {erg(d).vertrag.tarif}"
                if erg(d).vertrag
                else "kein Vertrag"
            ),
            attribute=lambda d, _c: {
                "vertrag": bereinigt(erg(d).vertrag) if erg(d).vertrag else None
            },
        ),
        EnergieSensorBeschreibung(
            key=f"{s}_preis_aktuell",
            native_unit_of_measurement=f"{EUR}/kWh",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=4,
            wert=lambda d, c: (
                None
                if (ct := c.preis_jetzt_ct(erg(d).vertrag)) is None
                else round(ct / 100, 5)
            ),
            attribute=lambda d, _c: {
                "grundpreis_eur_monat": erg(d).vertrag.grundpreis_eur_monat,
                "bonus_eur": erg(d).vertrag.bonus_eur,
            },
            verfuegbar=lambda d: erg(d).vertrag is not None,
        ),
        EnergieSensorBeschreibung(
            key=f"{s}_kosten_jahr_bisher",
            native_unit_of_measurement=EUR,
            device_class=SensorDeviceClass.MONETARY,
            suggested_display_precision=2,
            wert=lambda d, _c: erg(d).kosten_bisher.eur,
            attribute=lambda d, _c: {
                "tage_ohne_vertrag": erg(d).kosten_bisher.tage_ohne_vertrag,
                "verbrauch_kwh": erg(d).kosten_bisher.kwh,
                **(
                    {}
                    if erg(d).stunden_ohne_preis is None
                    else {"stunden_ohne_preis": erg(d).stunden_ohne_preis}
                ),
            },
        ),
        EnergieSensorBeschreibung(
            key=f"{s}_kosten_jahr_prognose",
            native_unit_of_measurement=EUR,
            device_class=SensorDeviceClass.MONETARY,
            suggested_display_precision=2,
            wert=lambda d, _c: erg(d).kosten_prognose.eur,
            attribute=prognose_attr,
        ),
        EnergieSensorBeschreibung(
            key=f"{s}_effektivpreis_jahr",
            native_unit_of_measurement="ct/kWh",
            suggested_display_precision=2,
            wert=lambda d, _c: erg(d).kosten_bisher.effektiv_ct,
            attribute=lambda d, _c: {"prognose_ct": erg(d).kosten_prognose.effektiv_ct},
        ),
    ]


def _abschlag(s: str) -> EnergieSensorBeschreibung:
    """Nachzahlung (negativ) oder Guthaben (positiv) zum Ende des Vertragsjahres."""

    def attribute(d: EnergieErgebnis, _c) -> dict[str, Any]:
        e = d.sparten[s]
        a = e.abschlag
        bonus = e.vertrag.bonus_eur or 0
        return {
            "vertrag_id": e.vertrag.id,
            "von": a.von.isoformat(),
            "bis": a.bis.isoformat(),
            "abschlaege_eur": a.abschlaege_eur,
            "kosten_eur": a.kosten_eur,
            "bonus_eur": bonus,
            "mit_bonus_eur": round(a.saldo_eur + bonus, 2),
            "abschlag_eur": e.vertrag.abschlag_eur_monat,
            "abschlag_passend_eur": a.abschlag_passend_eur,
        }

    return EnergieSensorBeschreibung(
        key=f"{s}_abschlag_saldo",
        native_unit_of_measurement=EUR,
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=0,
        wert=lambda d, _c: d.sparten[s].abschlag.saldo_eur,
        attribute=attribute,
        verfuegbar=lambda d: d.sparten[s].abschlag is not None,
    )


def _jahre(d: EnergieErgebnis) -> dict[str, Any]:
    """Jahreswerte JSON-tauglich mit String-Jahren."""
    aus: dict[str, Any] = {}
    for jahr, werte in sorted(d.jahreswerte.items()):
        eintrag: dict[str, Any] = {}
        for k, w in werte.items():
            eintrag[f"{k}_kwh" if k in ("pv", "einspeisung", "netzbezug") else k] = w
        aus[str(jahr)] = eintrag
    return aus


GLOBAL = [
    EnergieSensorBeschreibung(
        key="kuendigung_naechste",
        device_class=SensorDeviceClass.DATE,
        wert=lambda d, _c: d.kuendigung.kuendigung_bis if d.kuendigung else None,
        attribute=lambda d, _c: {
            "vertrag": bereinigt(d.kuendigung) if d.kuendigung else None,
            "tage": (d.kuendigung.kuendigung_bis - d.heute).days if d.kuendigung else None,
        },
    ),
    EnergieSensorBeschreibung(
        key="bonus_offen",
        wert=lambda d, _c: len(d.bonus_offen),
        attribute=lambda d, _c: {"liste": [bereinigt(v) for v in d.bonus_offen]},
    ),
    EnergieSensorBeschreibung(
        key="vertraege",
        entity_category=EntityCategory.DIAGNOSTIC,
        wert=lambda d, _c: len(d.daten.vertraege),
        attribute=lambda d, c: {
            "vertraege": [
                {**bereinigt(v), "durchschnitt_ct": d.durchschnitt.get(v.id)}
                if v.preis_sensor
                else bereinigt(v)
                for v in d.daten.vertraege
            ],
            "ist_werte": [i.to_dict() for i in d.daten.ist_werte],
            "paperless_url": konfig(c.config_entry).get(CONF_PAPERLESS_URL),
            "zaehler_entitaeten": zaehler_entitaeten(konfig(c.config_entry)),
        },
    ),
    EnergieSensorBeschreibung(
        key="jahreswerte",
        entity_category=EntityCategory.DIAGNOSTIC,
        wert=lambda d, _c: len(d.jahreswerte),
        attribute=lambda d, _c: {"jahre": _jahre(d), "monate": d.monate},
    ),
]

PV = [
    EnergieSensorBeschreibung(
        key="pv_eigenverbrauchsquote_jahr",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        wert=lambda d, _c: d.pv["eigenverbrauchsquote"],
    ),
    EnergieSensorBeschreibung(
        key="pv_autarkiegrad_jahr",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        wert=lambda d, _c: d.pv["autarkiegrad"],
    ),
    EnergieSensorBeschreibung(
        key="pv_amortisation",
        native_unit_of_measurement=PERCENTAGE,
        wert=lambda d, _c: d.pv["amortisation"]["prozent"],
        attribute=lambda d, _c: {
            **d.pv["amortisation"],
            "eeg_abrechnungen": [e.to_dict() for e in d.daten.pv.eeg_abrechnungen],
            "inbetriebnahme": (
                d.daten.pv.inbetriebnahme.isoformat() if d.daten.pv.inbetriebnahme else None
            ),
        },
    ),
]

WP_ANTEIL = EnergieSensorBeschreibung(
    key="waermepumpe_anteil_stromkosten",
    native_unit_of_measurement=EUR,
    device_class=SensorDeviceClass.MONETARY,
    suggested_display_precision=2,
    wert=lambda d, _c: d.wp_anteil["eur"],
    attribute=lambda d, _c: {"anteil_prozent": d.wp_anteil["anteil_prozent"]},
)

PAPERLESS_SYNC = EnergieSensorBeschreibung(
    key="paperless_sync",
    entity_category=EntityCategory.DIAGNOSTIC,
    device_class=SensorDeviceClass.TIMESTAMP,
    wert=lambda _d, c: c.paperless_sync[0] if c.paperless_sync else None,
    attribute=lambda _d, c: {
        k: (c.paperless_sync[1].get(k) if c.paperless_sync else None)
        for k in ("ok", "fehler", "dokumente", "vertraege", "abrechnungen", "unvollstaendig")
    },
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren je nach Konfiguration anlegen."""
    coordinator = entry.runtime_data.coordinator
    k = konfig(entry)
    beschreibungen: list[EnergieSensorBeschreibung] = []
    for s in vertragssparten(k):
        beschreibungen += _sparte(s)
    beschreibungen += GLOBAL
    if hat_pv(k):
        beschreibungen += PV
    if hat_wp_zwischenzaehler(k):
        beschreibungen.append(WP_ANTEIL)
    if k.get(CONF_PAPERLESS_URL):
        beschreibungen.append(PAPERLESS_SYNC)
    async_add_entities(EnergieSensor(coordinator, b) for b in beschreibungen)

    # Nachzahlung/Guthaben erst anlegen, wenn es etwas anzuzeigen gibt
    offen = set(vertragssparten(k))

    @callback
    def _abschlag_sensoren() -> None:
        if coordinator.data is None:
            return
        neu = {s for s in offen if coordinator.data.sparten[s].abschlag}
        offen.difference_update(neu)
        if neu:
            async_add_entities(EnergieSensor(coordinator, _abschlag(s)) for s in sorted(neu))

    _abschlag_sensoren()
    entry.async_on_unload(coordinator.async_add_listener(_abschlag_sensoren))


class EnergieSensor(CoordinatorEntity[EnergieCoordinator], SensorEntity):
    """Ein Sensor, gespeist aus dem Coordinator-Ergebnis."""

    _attr_has_entity_name = True
    # Große, oft wechselnde Attribute nicht in die Recorder-Datenbank schreiben
    _unrecorded_attributes = frozenset(
        {"vertraege", "ist_werte", "jahre", "liste", "vertrag", "paperless_url", "unvollstaendig",
         "eeg_abrechnungen", "monate"}
    )
    entity_description: EnergieSensorBeschreibung

    def __init__(
        self, coordinator: EnergieCoordinator, beschreibung: EnergieSensorBeschreibung
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = beschreibung
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = beschreibung.key
        self._attr_unique_id = f"{entry_id}_{beschreibung.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Energie-Auswertung",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        if not super().available or self.coordinator.data is None:
            return False
        pruefen = self.entity_description.verfuegbar
        return pruefen is None or pruefen(self.coordinator.data)

    @property
    def native_value(self) -> Any:
        return self.entity_description.wert(self.coordinator.data, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attr = self.entity_description.attribute
        return None if attr is None else attr(self.coordinator.data, self.coordinator)
