<p align="center">
  <img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/custom_components/energie_auswertung/brand/icon@2x.png" alt="Energie-Auswertung" width="128">
</p>

<h1 align="center">Energie-Auswertung</h1>

<p align="center"><a href="https://github.com/slgfire/ha-energie-auswertung/blob/main/README.md">Deutsch</a> · <b>English</b></p>

<p align="center">📖 <a href="https://slgfire.github.io/ha-energie-auswertung/en/"><b>Documentation</b></a></p>

Home Assistant integration for energy costs and consumption: contracts and tariffs for electricity, heat pump and gas (plus a PV system), cost per year, effective price, notice deadlines, bonuses and a ready-made dashboard. Paperless-ngx can optionally be used as the source for tariff documents.

> **Beta.** The integration is under development (versions `0.x.y`) and is not in the catalogue. It is installed via link. Data model and UI may still change. Please report bugs as an [issue](https://github.com/slgfire/ha-energie-auswertung/issues).
>
> The integration was built for German energy contracts (Arbeitspreis, Grundpreis, Abschlag, Bonus, EEG feed-in tariff). The UI is available in German and English; Paperless field names stay German.

![Overview: cost, price and consumption per year, monthly comparison and PV balance](https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/uebersicht.png)

<sub>Screenshots with made-up demo data (German UI).</sub>

## Features

- Cost of the year so far, forecast and effective price per energy type from the long-term statistics of your meters
- Several contracts per year and energy type (price change, change of supplier), cost calculated per month and pro rata per day
- Dynamic tariffs (e.g. Tibber): hourly costs with the price sensor, switch to a fixed price at any time
- Sensors for the HA energy dashboard (current price per energy type)
- Forecast per energy type: back payment or credit, suitable instalment
- Compare offers with your current contract using your own consumption
- Notice deadlines (also as a calendar), open bonuses, yearly values for past years as well
- Phone notifications: notice deadline approaching, bonus missing, compare contracts, check instalment
- Meter check: reports spurious jumps (meter briefly drops to 0) and meters that stop reporting under “Repairs”
- PV: self-consumption rate, self-sufficiency, payback
- Timeline card, input forms and dashboard strategy are included
- Optional Paperless-ngx: daily import of tariffs from documents with custom fields

## Requirements

- Home Assistant **2026.12** or newer
- Marketplace (HACS) with the frontend cards **ApexCharts-Card** (`apexcharts-card`) and **Mushroom**, both added as dashboard resources. If they are missing, the integration shows “Dashboard cards missing” under Settings → Repairs.
- Meters with **long-term statistics**: the sensor needs `state_class` `total` or `total_increasing` and an energy (kWh, Wh, MWh) or gas unit (m³, kWh). Without statistics it cannot be selected in the setup.
- Optional: Paperless-ngx with an API token

<!-- ha-marketplace:exclude-start -->
## Installation

1. In Home Assistant open **Settings → Marketplace**.
2. Top right menu (three dots) → **Add from link**.
3. Enter the repository URL `https://github.com/slgfire/ha-energie-auswertung` and choose type **Integration**.
4. Download “Energie-Auswertung” and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Quick start

1. **Settings → Devices & services → Add integration → Energie-Auswertung** and follow the steps: choose energy types, assign meters, optionally PV data, Paperless and notifications.
2. **Settings → Dashboards → Add dashboard → Energie-Auswertung** ([if it is not listed](https://slgfire.github.io/ha-energie-auswertung/en/dashboard)).
3. Enter contracts with the buttons in the dashboard (or import them from Paperless).

## Documentation

The full guide is at **<https://slgfire.github.io/ha-energie-auswertung/en/>**:

- [Installation, requirements, removal](https://slgfire.github.io/ha-energie-auswertung/en/installation)
- [Setup: meters, PV (EEG special cases), heat pump, gas, sensors](https://slgfire.github.io/ha-energie-auswertung/en/setup)
- [Dashboard & forms](https://slgfire.github.io/ha-energie-auswertung/en/dashboard)
- [Notifications & example automations](https://slgfire.github.io/ha-energie-auswertung/en/notifications)
- [Paperless-ngx](https://slgfire.github.io/ha-energie-auswertung/en/paperless)
- [Set up with an AI assistant](https://slgfire.github.io/ha-energie-auswertung/en/ai-assistant)
- [FAQ](https://slgfire.github.io/ha-energie-auswertung/en/faq)

## Set up with an AI assistant

An AI assistant with access to Home Assistant (e.g. Claude, ChatGPT or Cursor with the [Home Assistant MCP server](https://www.home-assistant.io/integrations/mcp_server/) or [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) can help with the setup: find the right meters, read contracts from PDFs and enter them. The setup itself (Settings → Devices & services) is done by you in the UI. Without HA access the prompt still helps with reading the contracts.

What each MCP server can do is described in the [docs](https://slgfire.github.io/ha-energie-auswertung/en/ai-assistant).

Copy this text into the assistant:

<details>
<summary>Show prompt</summary>

```text
Help me set up the Home Assistant integration "Energie-Auswertung" (energy cost analysis).
First read these guides and follow them instead of your prior knowledge:
https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/doku/en/setup.md
https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/doku/en/dashboard.md

Rules:
- Read and propose first, then change. Ask me before every change in Home Assistant.
- Do not invent values. If something is missing from my documents, ask.
- Never write tokens or passwords into the chat or ask for them.

1. Meters: Find the right sensors for grid import, feed-in, PV, heat pump and gas.
   They must be energy sensors (kWh or m³) with long-term statistics, not power (W).
   For three-phase meters use the total counter. Show me your proposal per category
   with a reason. For the heat pump, clarify "Dedicated meter" (own tariff) or
   "Sub-meter" (runs on household power).
2. Several generation meters: propose a template sensor (kWh, device class Energy,
   state class "Total increasing") that adds them up.
3. I then set up the integration in the UI.
4. Contracts: I give you contract confirmations or bills. Extract provider, tariff,
   start, end, energy price, standing charge, bonus, notice period, instalment and
   estimated annual consumption, show them to me as a table and, after my OK, enter
   them with the action energie_auswertung.vertrag_eintragen (fields under
   Developer tools → Actions). Annual bills go in with energie_auswertung.ist_wert_eintragen.
5. Finally: check the integration's sensors and tell me what is still missing.
```

</details>

## Report a bug

Please open an issue at <https://github.com/slgfire/ha-energie-auswertung/issues> with Home Assistant version, integration version and relevant log lines. Attach the diagnostics download from the integration's menu under Devices & services. It contains no tokens or meter numbers, but please check it briefly before posting it publicly.

## License

MIT
