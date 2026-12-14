"""Einrichtungsassistent und Optionen."""

from __future__ import annotations

import contextlib
from collections.abc import Mapping
from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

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
    CONF_BRENNWERT,
    CONF_EINSPEISUNG,
    CONF_GAS,
    CONF_GAS_EINHEIT,
    CONF_NETZBEZUG,
    CONF_PAPERLESS_TOKEN,
    CONF_PAPERLESS_URL,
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
from .models import PvAnlage
from .paperless import (
    PaperlessAuthFehler,
    PaperlessClient,
    PaperlessVerbindungsFehler,
    url_normalisieren,
)
from .statistik import gas_einheit, hat_statistik
from .store import EnergieStore

CONF_PAPERLESS_VERBINDEN = "paperless_verbinden"
PV_FELDER = (
    "inbetriebnahme",
    "investition_eur",
    "gutschriften_eur",
    "eeg_verguetung_ct",
    "eigenverbrauch_verguetung_ct",
    "eeg_anteil_prozent",
)
SPARTEN = ["strom", "pv", "waermepumpe", "gas"]


def _sensor(device_class: str | list[str] = "energy") -> EntitySelector:
    return EntitySelector(EntitySelectorConfig(domain="sensor", device_class=device_class))


def _zahl(
    min_: float = 0,
    step: float | str = "any",
    unit: str | None = None,
    max_: float | None = None,
):
    cfg = NumberSelectorConfig(min=min_, step=step, mode=NumberSelectorMode.BOX)
    if max_ is not None:
        cfg["max"] = max_
    if unit:
        cfg["unit_of_measurement"] = unit
    return NumberSelector(cfg)


class _Schritte:
    """Gemeinsame Schritte für Config- und Options-Flow."""

    def __init__(self) -> None:
        self._daten: dict[str, Any] = {}

    def _vorgabe(self) -> dict[str, Any]:
        """Aktuelle Werte (für Vorbelegung)."""
        return {}

    async def _pv_vorgabe(self) -> dict[str, Any]:
        """Aktuelle PV-Startdaten (Config-Flow: keine)."""
        return {}

    def _optional(self, key: str, default: Any = None) -> vol.Optional:
        wert = self._daten.get(key, self._vorgabe().get(key, default))
        if wert is None:
            return vol.Optional(key)
        return vol.Optional(key, description={"suggested_value": wert})

    def _pflicht(self, key: str) -> vol.Required:
        wert = self._daten.get(key, self._vorgabe().get(key))
        if wert is None:
            return vol.Required(key)
        return vol.Required(key, description={"suggested_value": wert})

    async def _async_fertig(self, daten: dict[str, Any]) -> ConfigFlowResult:
        raise NotImplementedError

    def _naechster(self, nach: str | None) -> str:
        reihenfolge = ["strom", "pv", "waermepumpe", "gas"]
        gewaehlt = self._daten[CONF_SPARTEN]
        start = reihenfolge.index(nach) + 1 if nach else 0
        for s in reihenfolge[start:]:
            if s in gewaehlt:
                return s
        return "paperless"

    async def _weiter(self, nach: str | None) -> ConfigFlowResult:
        return await getattr(self, f"async_step_{self._naechster(nach)}")()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            sparten = list(dict.fromkeys(["strom", *user_input[CONF_SPARTEN]]))
            self._daten[CONF_SPARTEN] = [s for s in SPARTEN if s in sparten]
            return await self._weiter(None)
        vorgabe = self._daten.get(CONF_SPARTEN, self._vorgabe().get(CONF_SPARTEN, ["strom"]))
        schema = vol.Schema(
            {
                vol.Required(CONF_SPARTEN, default=vorgabe): SelectSelector(
                    SelectSelectorConfig(
                        options=SPARTEN,
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                        translation_key="sparten",
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def _pruefe_zaehler(
        self, user_input: dict[str, Any], keys: tuple[str, ...]
    ) -> dict[str, str]:
        fehler = {}
        for key in keys:
            if user_input.get(key) and not await hat_statistik(self.hass, user_input[key]):
                fehler[key] = "keine_statistik"
        return fehler

    async def async_step_strom(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._pruefe_zaehler(user_input, (CONF_NETZBEZUG, CONF_EINSPEISUNG))
            self._daten.pop(CONF_EINSPEISUNG, None)
            self._daten.update(user_input)
            if not fehler:
                return await self._weiter("strom")
        schema = vol.Schema(
            {
                self._pflicht(CONF_NETZBEZUG): _sensor(),
                self._optional(CONF_EINSPEISUNG): _sensor(),
            }
        )
        return self.async_show_form(step_id="strom", data_schema=schema, errors=fehler)

    async def async_step_pv(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._pruefe_zaehler(user_input, (CONF_PV,))
            self._daten[CONF_PV] = user_input[CONF_PV]
            self._daten["pv_start"] = {
                k: user_input[k] for k in PV_FELDER if user_input.get(k) not in (None, "")
            }
            if not fehler:
                return await self._weiter("pv")
        start = self._daten.get("pv_start") or await self._pv_vorgabe()
        schema = vol.Schema(
            {
                self._pflicht(CONF_PV): _sensor(),
                **{
                    (
                        vol.Optional(k, description={"suggested_value": start[k]})
                        if k in start
                        else vol.Optional(k)
                    ): sel
                    for k, sel in (
                        ("inbetriebnahme", DateSelector()),
                        ("investition_eur", _zahl(unit="€")),
                        ("gutschriften_eur", _zahl(unit="€")),
                        ("eeg_verguetung_ct", _zahl(unit="ct/kWh")),
                        ("eigenverbrauch_verguetung_ct", _zahl(unit="ct/kWh")),
                        ("eeg_anteil_prozent", _zahl(unit="%", max_=100)),
                    )
                },
            }
        )
        return self.async_show_form(step_id="pv", data_schema=schema, errors=fehler)

    async def async_step_waermepumpe(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._pruefe_zaehler(user_input, (CONF_WP,))
            self._daten.update(user_input)
            if not fehler:
                return await self._weiter("waermepumpe")
        schema = vol.Schema(
            {
                self._pflicht(CONF_WP): _sensor(),
                vol.Required(
                    CONF_WP_ART,
                    default=self._daten.get(
                        CONF_WP_ART, self._vorgabe().get(CONF_WP_ART, WP_ART_EIGENER_ZAEHLER)
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[WP_ART_EIGENER_ZAEHLER, WP_ART_ZWISCHENZAEHLER],
                        mode=SelectSelectorMode.LIST,
                        translation_key="wp_art",
                    )
                ),
            }
        )
        return self.async_show_form(step_id="waermepumpe", data_schema=schema, errors=fehler)

    async def async_step_gas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._pruefe_zaehler(user_input, (CONF_GAS,))
            self._daten.update(user_input)
            if not fehler:
                self._daten[CONF_GAS_EINHEIT] = await gas_einheit(
                    self.hass, user_input[CONF_GAS]
                )
                return await self._weiter("gas")
        schema = vol.Schema(
            {
                self._pflicht(CONF_GAS): _sensor(["gas", "energy"]),
                vol.Required(
                    CONF_BRENNWERT,
                    default=self._daten.get(
                        CONF_BRENNWERT, self._vorgabe().get(CONF_BRENNWERT, DEFAULT_BRENNWERT)
                    ),
                ): _zahl(min_=0, unit="kWh/m³"),
                vol.Required(
                    CONF_ZUSTANDSZAHL,
                    default=self._daten.get(
                        CONF_ZUSTANDSZAHL,
                        self._vorgabe().get(CONF_ZUSTANDSZAHL, DEFAULT_ZUSTANDSZAHL),
                    ),
                ): _zahl(min_=0),
            }
        )
        return self.async_show_form(step_id="gas", data_schema=schema, errors=fehler)

    async def async_step_paperless(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        vorgabe = self._vorgabe()
        if user_input is not None:
            for k in (CONF_PAPERLESS_URL, CONF_PAPERLESS_TOKEN):
                self._daten.pop(k, None)
            if not user_input.get(CONF_PAPERLESS_VERBINDEN):
                return await self.async_step_benachrichtigungen()
            url = url_normalisieren(user_input.get(CONF_PAPERLESS_URL) or "")
            # Leeres Token: bestehendes behalten (wird nie angezeigt), aber nur für
            # dieselbe URL; ein alter Token geht nie an einen anderen Server.
            token = user_input.get(CONF_PAPERLESS_TOKEN)
            alte_url = vorgabe.get(CONF_PAPERLESS_URL)
            if not token and alte_url and url == url_normalisieren(alte_url):
                token = vorgabe.get(CONF_PAPERLESS_TOKEN)
            if not url:
                fehler["base"] = "cannot_connect"
            elif not token and alte_url and vorgabe.get(CONF_PAPERLESS_TOKEN):
                fehler[CONF_PAPERLESS_TOKEN] = "token_erforderlich"
            elif not token:
                fehler["base"] = "invalid_auth"
            else:
                try:
                    await PaperlessClient(
                        async_get_clientsession(self.hass), url, token
                    ).pruefen()
                except PaperlessAuthFehler:
                    fehler["base"] = "invalid_auth"
                except PaperlessVerbindungsFehler:
                    fehler["base"] = "cannot_connect"
                else:
                    self._daten[CONF_PAPERLESS_URL] = url
                    self._daten[CONF_PAPERLESS_TOKEN] = token
                    return await self.async_step_benachrichtigungen()
        url_vorgabe = (user_input or {}).get(CONF_PAPERLESS_URL) or vorgabe.get(
            CONF_PAPERLESS_URL
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_PAPERLESS_VERBINDEN,
                    default=(user_input or {}).get(
                        CONF_PAPERLESS_VERBINDEN, bool(vorgabe.get(CONF_PAPERLESS_URL))
                    ),
                ): BooleanSelector(),
                (
                    vol.Optional(CONF_PAPERLESS_URL, description={"suggested_value": url_vorgabe})
                    if url_vorgabe
                    else vol.Optional(CONF_PAPERLESS_URL)
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                vol.Optional(CONF_PAPERLESS_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="paperless", data_schema=schema, errors=fehler)

    def _notify_dienste(self) -> list[str]:
        """Benachrichtigungsdienste, an die Hinweise gehen können (z. B. Handy-App)."""
        ohne = {"persistent_notification", "send_message"}
        return sorted(
            d for d in self.hass.services.async_services_for_domain("notify") if d not in ohne
        )

    async def async_step_benachrichtigungen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        felder = (
            CONF_BENACHRICHTIGEN,
            CONF_HINWEISE,
            CONF_VERGLEICH_ART,
            CONF_VERGLEICH_WOCHEN,
            CONF_VERGLEICH_DATUM,
        )
        vorgabe = self._vorgabe()
        if user_input is not None:
            self._daten[CONF_BENACHRICHTIGEN] = user_input.get(CONF_BENACHRICHTIGEN) or []
            self._daten[CONF_HINWEISE] = user_input.get(CONF_HINWEISE) or []
            self._daten[CONF_VERGLEICH_ART] = user_input.get(
                CONF_VERGLEICH_ART, VERGLEICH_VOR_FRIST
            )
            self._daten[CONF_VERGLEICH_WOCHEN] = int(
                user_input.get(CONF_VERGLEICH_WOCHEN, DEFAULT_VERGLEICH_WOCHEN)
            )
            self._daten[CONF_VERGLEICH_DATUM] = (
                user_input.get(CONF_VERGLEICH_DATUM) or DEFAULT_VERGLEICH_DATUM
            )
            return await self._async_fertig(self._daten)
        dienste = self._notify_dienste()
        bisher = list(vorgabe.get(CONF_BENACHRICHTIGEN) or [])
        if not dienste:
            # Kein Handy o. Ä. eingerichtet: Schritt überspringen, Einstellungen behalten
            for f in felder:
                if f in vorgabe:
                    self._daten[f] = vorgabe[f]
            return await self._async_fertig(self._daten)
        optionen = sorted(set(dienste) | set(bisher))
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_BENACHRICHTIGEN, description={"suggested_value": bisher}
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=optionen, multiple=True, mode=SelectSelectorMode.DROPDOWN
                    )
                ),
                vol.Optional(
                    CONF_HINWEISE, default=list(vorgabe.get(CONF_HINWEISE, HINWEISE))
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=HINWEISE,
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                        translation_key="hinweise",
                    )
                ),
                vol.Required(
                    CONF_VERGLEICH_ART,
                    default=vorgabe.get(CONF_VERGLEICH_ART, VERGLEICH_VOR_FRIST),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[VERGLEICH_VOR_FRIST, VERGLEICH_DATUM],
                        mode=SelectSelectorMode.LIST,
                        translation_key="vergleich_art",
                    )
                ),
                vol.Required(
                    CONF_VERGLEICH_WOCHEN,
                    default=vorgabe.get(CONF_VERGLEICH_WOCHEN, DEFAULT_VERGLEICH_WOCHEN),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=52, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_VERGLEICH_DATUM,
                    default=vorgabe.get(CONF_VERGLEICH_DATUM, DEFAULT_VERGLEICH_DATUM),
                ): DateSelector(),
            }
        )
        return self.async_show_form(step_id="benachrichtigungen", data_schema=schema)


class EnergieConfigFlow(_Schritte, ConfigFlow, domain=DOMAIN):
    """Einrichtungsassistent."""

    VERSION = 1

    def __init__(self) -> None:
        _Schritte.__init__(self)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergieOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return await _Schritte.async_step_user(self, user_input)

    async def _async_fertig(self, daten: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title="Energie-Auswertung", data=dict(daten))

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Paperless lehnt den Token ab: neuen Token abfragen."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        k = konfig(entry)
        url = k.get(CONF_PAPERLESS_URL) or ""
        fehler: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_PAPERLESS_TOKEN]
            try:
                await PaperlessClient(async_get_clientsession(self.hass), url, token).pruefen()
            except PaperlessAuthFehler:
                fehler["base"] = "invalid_auth"
            except PaperlessVerbindungsFehler:
                fehler["base"] = "cannot_connect"
            else:
                neu = {**k, CONF_PAPERLESS_TOKEN: token}
                # Token dort ablegen, wo die maßgebliche Konfiguration steht
                if entry.options:
                    return self.async_update_reload_and_abort(entry, options=neu)
                return self.async_update_reload_and_abort(entry, data=neu)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PAPERLESS_TOKEN): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=fehler,
            description_placeholders={"url": url},
        )


class EnergieOptionsFlow(_Schritte, OptionsFlow):
    """Optionen: dieselben Schritte, vorbelegt."""

    def __init__(self) -> None:
        _Schritte.__init__(self)

    def _vorgabe(self) -> dict[str, Any]:
        return konfig(self.config_entry)

    def _store(self) -> EnergieStore:
        laufzeit = getattr(self.config_entry, "runtime_data", None)
        if laufzeit is not None:
            return laufzeit.store
        return EnergieStore(self.hass, self.config_entry.entry_id)

    async def _pv_vorgabe(self) -> dict[str, Any]:
        pv: PvAnlage = (await self._store().async_load()).pv
        werte = {
            "inbetriebnahme": pv.inbetriebnahme.isoformat() if pv.inbetriebnahme else None,
            "investition_eur": pv.investition_eur,
            "gutschriften_eur": pv.gutschriften_eur,
            "eeg_verguetung_ct": pv.eeg_verguetung_ct,
            "eigenverbrauch_verguetung_ct": pv.eigenverbrauch_verguetung_ct,
            "eeg_anteil_prozent": pv.eeg_anteil_prozent,
        }
        return {k: v for k, v in werte.items() if v is not None}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_user(user_input)

    async def _async_fertig(self, daten: dict[str, Any]) -> ConfigFlowResult:
        daten = dict(daten)
        start = daten.pop("pv_start", None)
        if start is not None and CONF_PV in daten:
            laufzeit = getattr(self.config_entry, "runtime_data", None)
            sperre = laufzeit.lock if laufzeit is not None else contextlib.nullcontext()
            async with sperre:
                store = self._store()
                alle = await store.async_load()
                alle.pv.inbetriebnahme = (
                    date.fromisoformat(start["inbetriebnahme"])
                    if start.get("inbetriebnahme")
                    else None
                )
                alle.pv.investition_eur = start.get("investition_eur")
                alle.pv.gutschriften_eur = start.get("gutschriften_eur") or 0
                alle.pv.eeg_verguetung_ct = start.get("eeg_verguetung_ct")
                alle.pv.eigenverbrauch_verguetung_ct = start.get("eigenverbrauch_verguetung_ct")
                alle.pv.eeg_anteil_prozent = start.get("eeg_anteil_prozent")
                await store.async_save(alle)
        return self.async_create_entry(data=daten)
