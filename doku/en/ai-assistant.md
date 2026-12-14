# Set up with an AI assistant

An AI assistant with access to Home Assistant (e.g. Claude, ChatGPT or Cursor with the [Home Assistant MCP server](https://www.home-assistant.io/integrations/mcp_server/) or [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) can help with the setup: find the right meters, read contracts from PDFs and enter them. The setup itself (Settings → Devices & services) is done by you in the UI. Without HA access the prompt still helps with reading the contracts.

How much the assistant can do itself depends on the MCP server. The official MCP server only sees entities exposed to Assist and cannot call arbitrary actions; you then check statistics and enter contracts yourself (the assistant gives you the values). With ha-mcp it can use statistics, helpers and actions directly.

Copy this text into the assistant:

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
