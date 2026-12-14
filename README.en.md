<p align="center">
  <img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/custom_components/energie_auswertung/brand/icon@2x.png" alt="Energie-Auswertung" width="128">
</p>

<h1 align="center">Energie-Auswertung</h1>

<p align="center"><a href="https://github.com/slgfire/ha-energie-auswertung/blob/main/README.md">Deutsch</a> · <b>English</b></p>

Home Assistant integration for energy costs and consumption: contracts and tariffs for electricity, heat pump and gas (plus a PV system), cost per year, effective price, notice deadlines, bonuses and a ready-made dashboard. Paperless-ngx can optionally be used as the source for tariff documents.

> **Beta.** The integration is under development (versions `0.x.y`) and is not in the catalogue. It is installed via link. Data model and UI may still change. Please report bugs (see below).
>
> The integration was built for German energy contracts (Arbeitspreis, Grundpreis, Abschlag, Bonus, EEG feed-in tariff). The UI is available in German and English; Paperless field names stay German.

![Overview: cost, price and consumption per year, monthly comparison and PV balance](https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/uebersicht.png)

<sub>Screenshots with made-up demo data (German UI).</sub>

## Features

- Cost of the year so far, forecast and effective price per energy type from the long-term statistics of your meters
- Several contracts per year and energy type (price change, change of supplier), cost calculated per month and pro rata per day
- Sensors for the HA energy dashboard (current price per energy type)
- Notice deadlines, open bonuses, yearly values for past years as well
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

## Setup

1. **Settings → Devices & services → Add integration → Energie-Auswertung.**
2. **Energy types:** electricity is always included. Add PV, heat pump and gas as needed.
3. **Electricity:** grid import meter, optionally grid export meter.
4. **PV** (if selected): generation meter. Commissioning date, investment, credits received so far and feed-in tariff are optional and can be added later. **Credits so far** are income and refunds not covered by HA data, e.g. feed-in payments from years before Home Assistant recorded the meters, or a refund on the purchase price. Do not enter periods HA already has meter data for, or they count twice. Two more optional fields cover special cases:
   - **Self-consumption tariff:** only for German systems commissioned 2009 to early 2012 (§ 33(2) EEG 2009). Every self-consumed kWh (generation − feed-in) is paid, on top of the savings on grid power. Use exactly the generation meter the grid operator reads; if e.g. a balcony system is included, self-consumption comes out too high.
   - **Remunerated share (%):** for mixed systems, e.g. an EEG system plus balcony solar with a battery. The grid operator only pays for the share attributed to the EEG system. The percentage applies to feed-in and self-consumption payments; the savings stay in full. Empty means 100 %.

   Add up several generation meters (e.g. roof plus balcony) first: helper **Template → Template sensor** with e.g. `{{ states('sensor.pv_roof')|float(0) + states('sensor.pv_balcony')|float(0) }}`, unit kWh, device class Energy, state class "Total increasing". Select that sensor here. Its statistics only start when the helper is created.
5. **Heat pump** (if selected): meter and type:
   - **Own meter:** The heat pump has its own utility meter and its own tariff (heat pump electricity). It becomes a separate energy type with its own contracts and cost sensors.
   - **Sub-meter:** The heat pump runs on normal household electricity and is only measured additionally, e.g. with a Shelly in the supply line. It needs no contract of its own. The sensor **Heat pump share of electricity costs** shows its share: electricity costs × heat pump kWh ÷ total household consumption (grid import plus PV self-consumption).

   In both cases it must be an energy sensor (kWh) with long-term statistics, not a power sensor (W). For three-phase meters pick the total counter or add up the phases with a helper first.
6. **Gas** (if selected): gas meter, calorific value and correction factor (Zustandszahl) for converting m³ to kWh. The unit is detected from the statistics.
7. **Paperless** (optional): URL and API token. The connection is checked.
8. **Notifications** (optional): one or more devices, e.g. `mobile_app_my_phone` from the Home Assistant app. This step only appears if notify services exist.

### Notifications

Every morning at 9 am the integration checks whether a reminder is due and sends it to the selected devices. Which reminders you get is selected in the **Notifications** step:

| Reminder | When |
|---|---|
| Notice deadline approaching | 6 weeks and 7 days before the notice deadline of every contract not yet cancelled |
| Look for a new contract / compare contracts | either **X weeks before the notice deadline** (per contract, default 8 weeks) or on a **fixed day of the year** |
| Bonus still missing | on the 1st of every month while a due bonus has not been marked as paid out |
| Check instalment | on the 15th (March to December) if the yearly projection of an energy type deviates more than 10 % from the estimate in the contract |

The texts follow the Home Assistant language (German or English). No automations of your own are needed. If you want other times, select no device and build automations on the sensors (e.g. attribute `tage` of “Next cancellation”).

### How often is data updated?

- **Costs, forecasts, prices:** every 15 minutes from the long-term statistics, and right after every entry via the forms or actions.
- **Paperless:** daily at 3:30 am and on demand (`paperless_sync`).
- **Notifications:** daily at 9 am.
- **Meter check:** at startup and hourly after that.

### Sensors

The integration creates a device **Energie-Auswertung**. Most sensors are active right away. Two exceptions:

- **“… current contract”** (provider and tariff as text) is disabled on new installations because the dashboard shows the contract anyway. Enable it on the device page if you need it.
- **Contracts, Yearly values, Paperless sync** are listed under **Diagnostic**. They carry the dashboard data in their attributes and are rarely useful on cards of your own.

## Set up with an AI assistant

An AI assistant with access to Home Assistant (e.g. Claude, ChatGPT or Cursor with the [Home Assistant MCP server](https://www.home-assistant.io/integrations/mcp_server/) or [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) can help with the setup: find the right meters, read contracts from PDFs and enter them. The setup itself (Settings → Devices & services) is done by you in the UI. Without HA access the prompt still helps with reading the contracts.

How much the assistant can do itself depends on the MCP server. The official MCP server only sees entities exposed to Assist and cannot call arbitrary actions; you then check statistics and enter contracts yourself (the assistant gives you the values). With ha-mcp it can use statistics, helpers and actions directly.

Copy this text into the assistant:

```text
Help me set up the Home Assistant integration "Energie-Auswertung" (energy cost analysis).
First read https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/README.en.md
and follow it instead of your prior knowledge.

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

## Add the dashboard

The integration ships the dashboard strategy `custom:energie-auswertung`.

1. **Settings → Dashboards → Add dashboard.** If “Energie-Auswertung” is listed, pick it, done.
2. Otherwise create a **New dashboard from scratch**, open it, top right pencil → menu → **Raw configuration editor** and replace the content with:

   ```yaml
   strategy:
     type: custom:energie-auswertung
   ```

3. Save. The dashboard now builds itself from your energy types, in your Home Assistant language.
4. To change it: **Edit → Take control**. After that it is a normal dashboard that no longer adapts automatically.

## Forms

Contracts, actual values and bonuses are entered via **actions**. The dashboard has buttons for this (`energie-eingabe-card`) that show the form of the respective action. The same actions work in automations, scripts and under Developer tools → Actions:

| Action | Purpose |
| --- | --- |
| `energie_auswertung.vertrag_eintragen` | Create or complete a contract (found by energy type and valid-from date; empty = last valid one of the year) |
| `energie_auswertung.ist_wert_eintragen` | Final bill per year and energy type (consumption kWh and cost are required) |
| `energie_auswertung.bonus_erhalten` | Enter a bonus that was paid out |
| `energie_auswertung.vertrag_gekuendigt` | Mark a contract as cancelled |
| `energie_auswertung.vertrag_loeschen` | Delete a contract |
| `energie_auswertung.paperless_sync` | Load tariffs from Paperless now |
| `energie_auswertung.paperless_felder_anlegen` | Create the custom fields in Paperless |

Contracts and actual values are kept in the integration's internal storage (`.storage`), not in a file in the config folder.

## Paperless-ngx (optional)

Instead of entering contracts by hand you can keep the tariff documents in Paperless. The integration reads them once a day and on demand (`paperless_sync`).

1. Enter URL and API token in the options.
2. Run the action **Create Paperless fields** (`paperless_felder_anlegen`). It creates the fields and adds missing options of the energy type field.
3. Fill in the fields on your documents.

### Create an API token in Paperless

1. In Paperless click your user at the top right → **My profile**.
2. Next to **API auth token** click the arrow icon (generate token) and copy the token.
3. In Home Assistant open the integration → **Configure → Paperless**, enter the Paperless address as you open it in the browser (e.g. `http://paperless.local:8000`, without `/api`) and paste the token.

If the token becomes invalid later (e.g. regenerated), Home Assistant shows “Reauthentication required” under **Settings → Devices & services**. Enter the new token there and you are done.

The user needs read access to the energy documents. For **Create Paperless fields** it must also be allowed to create custom fields, and to write manual entries back it must be allowed to edit documents. No tag is needed: the integration recognises its documents by the `Energie: ` fields.

### Example: add a new contract

1. Upload the contract confirmation as PDF to Paperless.
2. Open the document → **Custom fields** → add and fill in one after another:
   - `Energie: Sparte` = Strom
   - `Energie: Anbieter` = supplier name, `Energie: Tarif` = tariff name
   - `Energie: Gültig ab` = 2027-01-01, `Energie: Gültig bis` = 2027-12-31
   - `Energie: Arbeitspreis ct/kWh` = 28.5, `Energie: Grundpreis €/Monat` = 12.90
   - optional: instalment, bonus, cancel by, estimated consumption
3. Save.
4. In the dashboard under **Contracts & documents** tap **Load tariffs from Paperless** (or wait for the next daily sync). The contract appears in the timeline. Tapping “Contract” opens the document in Paperless.

Do the same for the final bill later: upload the PDF and fill in `Sparte`, `Gültig bis`, `Verbrauch kWh` and `Kosten effektiv €` (or `Kosten vor Bonus €`). For that year the integration then uses the actual cost instead of the estimate.

If the **Load tariffs from Paperless** tile shows “incomplete”, a document is missing a required field (see tables below).

All fields carry the prefix **`Energie: `** (e.g. `Energie: Anbieter`). Field names and the options of `Sparte` are German and must stay as they are:

| Field | Type | Meaning |
| --- | --- | --- |
| Sparte | Select | Strom (electricity), Gas, PV, Wärmepumpe (heat pump) |
| Anbieter, Tarif | Text | Supplier and tariff name |
| Gültig ab, Gültig bis | Date | Contract term (valid from / until) |
| Arbeitspreis ct/kWh | Number | Unit price per kWh |
| Grundpreis €/Monat | Number | Monthly standing charge |
| Abschlag €/Monat | Number | Monthly instalment |
| Bonus € | Number | Promised bonus |
| Verbrauch kWh | Integer | Estimated (contract) or actual consumption (bill) |
| Kündigungsfrist | Text | Notice period, e.g. “4 Wochen” |
| Kündigen bis | Date | Latest cancellation date |
| Gekündigt | Yes/No | Contract has been cancelled |
| Bonus ausgezahlt €, Bonus ausgezahlt am | Number, date | Bonus received and when |
| Kosten vor Bonus €, Kosten effektiv € | Number | Values of the final bill (before bonus / effective) |
| MaLo-ID, Zählernummer | Text | Identification (redacted in diagnostics) |
| Vergütung € | Number | Feed-in tariff payment (PV statement) |

Which fields are required depends on the document type:

| Document type | Recognised by | Required fields |
| --- | --- | --- |
| Contract | neither a cost field nor energy type PV | Sparte, Gültig ab, Gültig bis, Arbeitspreis ct/kWh, Grundpreis €/Monat |
| Bill (final bill) | Kosten effektiv € or Kosten vor Bonus € filled in | Sparte, Gültig bis, Verbrauch kWh, Kosten effektiv € **or** Kosten vor Bonus € |
| Feed-in statement | Sparte PV | Sparte (PV), Gültig bis, Verbrauch kWh (fed in), Vergütung € |

Documents with a missing required field or an invalid value are skipped during the sync. They are listed with ID, title and missing fields in the attribute `unvollstaendig` of the **Paperless sync** sensor (Developer tools → States). The state of this sensor is the time of the last successful sync; the attributes `ok` and `fehler` show whether the last run worked.

If a document is deleted in Paperless or its energy fields are cleared, the next sync removes the link; the record stays in the internal storage and can then be edited by hand.

**Rule “Paperless wins”:** if a contract has a Paperless document, Paperless is authoritative. Manual entries on such a contract are written back to Paperless so the next sync does not overwrite them. Values that come from Paperless cannot be changed in the internal storage. Without a document the internal storage applies. If Paperless is not (or no longer) configured, changes are only stored locally. If fetching fails, the stored data stays unchanged and a repair notice appears.

The token is stored in the config entry and never logged. Token, URL, MaLo ID and meter number are redacted in diagnostics downloads.

## Example automations

The entity IDs below are those of an English installation. Yours are listed on the integration's device page.

**Yearly electricity costs getting out of hand:**

```yaml
alias: "Electricity: yearly forecast over budget"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_electricity_costs_year_forecast
    above: 1200
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: "⚡ Electricity over budget"
      message: "Forecast: {{ states('sensor.energie_auswertung_electricity_costs_year_forecast') }} €"
```

**Own reminder 30 days before the next notice deadline** (in addition to the built-in 6 weeks and 7 days):

```yaml
alias: "Notice deadline in 30 days"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_next_cancellation
    attribute: tage
    below: 31
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: "📅 Notice deadline"
      message: "{{ state_attr('sensor.energie_auswertung_next_cancellation', 'tage') }} days left until {{ states('sensor.energie_auswertung_next_cancellation') }}."
```

## FAQ

<details>
<summary><b>“Spurious jump detected” shows up under Repairs. What does it mean?</b></summary>

A total meter briefly dropped, usually to 0, and then returned to its previous reading. This happens e.g. when an inverter restarts. Home Assistant treats this as a new meter and counts the whole meter reading a second time.

- **Energie-Auswertung** detects this and removes such jumps. Its values are correct.
- The **HA energy dashboard**, however, counts the jump, so it shows e.g. one day with 3,000 kWh.

The fix is a filtered meter that only accepts rising values. Add this to `configuration.yaml` (or an included file under `template:`), replace `sensor.my_meter_total` with your meter and restart Home Assistant:

```yaml
template:
  - triggers:
      - trigger: state
        entity_id: sensor.my_meter_total
      - trigger: homeassistant
        event: start
    conditions:
      - condition: template
        value_template: "{{ states('sensor.my_meter_total') | float(0) > 0 }}"
    sensor:
      - name: My meter filtered
        unique_id: my_meter_filtered
        unit_of_measurement: kWh
        device_class: energy
        state_class: total_increasing
        state: >
          {% set new = states('sensor.my_meter_total') | float(0) %}
          {% set old = this.state | float(0) %}
          {% if old == 0 %}{{ new }}
          {% elif new > old and new - old < 100 %}{{ new }}
          {% else %}{{ old }}{% endif %}
```

Then use the filtered sensor in the HA energy dashboard instead of the original. Jumps already in the statistics can be corrected under **Developer tools → Statistics** (icon “Adjust sum”). The notice disappears by itself once there has been no jump for 7 days.

</details>

<details>
<summary><b>“Meter is not reporting”: what is broken?</b></summary>

The meter has not reported a new value for more than 3 days or is unavailable. Usually the device is offline (inverter, Wi-Fi plug, pulse counter). Consumption and cost for that time are missing. The notice disappears as soon as values arrive again.

</details>

<details>
<summary><b>Why does the cost differ from my annual bill?</b></summary>

The integration uses what Home Assistant measured and the prices from the contract. Differences come from missing readings (meter offline), a meter that measures slightly differently from the grid operator's meter, or, for gas, a different calorific value. For past years you can enter the real values from the bill as **actual values**; they then take precedence.

</details>

<details>
<summary><b>How is a provider change in the middle of a month calculated?</b></summary>

Which contract applies is decided per day: if the new contract starts on the 17th, its price applies from the 17th. Consumption, however, comes from the statistics per month and is spread evenly over the days of that month. In December each day gets 1/31 of the December consumption, even if you used more on some days. The base fee is prorated per day.

</details>

<details>
<summary><b>What happens to periods without a contract (e.g. a dynamic tariff)?</b></summary>

Days without a contract cost 0 € in the calculation. Their consumption is still counted, so the effective price of that year comes out too low. The number of such days is in the attribute `tage_ohne_vertrag` of the sensor “… costs year to date”. For a dynamic tariff you can enter a contract with your average price instead; not exact, but good enough for comparing years.

</details>

<details>
<summary><b>I don't get any notifications.</b></summary>

Under **Configure → Notifications** check that a device is selected and the reminder is ticked. Reminders only arrive on the day they are due, always at 9 am. For “Notice deadline approaching” the contract needs a cancel-by date.

</details>

<details>
<summary><b>Do I need Paperless?</b></summary>

No. Contracts, bonuses and actual values can also be entered via the forms in the dashboard. Paperless just saves typing.

</details>

## Removal

1. **Settings → Devices & services → Energie-Auswertung** → menu (three dots) → **Delete**. This removes sensors, device and repair issues. The contracts and actual values you entered are deleted as well.
2. Delete the “Energiekosten” dashboard under **Settings → Dashboards** if you created it.
3. To remove the integration completely: in the **Marketplace** open Energie-Auswertung → **Remove**, then restart Home Assistant.

Paperless is not touched. The `Energie: ` fields on your documents stay and can be deleted there.

## Not supported

- Heating oil (deliveries instead of a contract), district heating, wood/pellets
- Dynamic tariffs (Tibber etc.), dual-rate (HT/NT) meters, water
- Several meters per energy type (e.g. two gas meters)
- UI languages other than German and English

## Report a bug

Please open an issue at <https://github.com/slgfire/ha-energie-auswertung/issues> with Home Assistant version, integration version and relevant log lines. Attach the diagnostics download from the integration's menu under Devices & services. It contains no tokens or meter numbers, but please check it briefly before posting it publicly.

## License

MIT
