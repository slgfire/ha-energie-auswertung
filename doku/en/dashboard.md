# Dashboard & forms

The integration ships the dashboard strategy `custom:energie-auswertung`.

1. **Settings → Dashboards → Add dashboard.** If “Energie-Auswertung” is listed, pick it, done. If it is missing right after installing, reload the page once without cache (Ctrl+Shift+R or Cmd+Shift+R). The browser still has the old frontend.
2. Otherwise create a **New dashboard from scratch**, open it, top right pencil → menu → **Raw configuration editor** and replace the content with:

   ```yaml
   strategy:
     type: custom:energie-auswertung
   ```

3. Save. The dashboard now builds itself from your energy types, in your Home Assistant language.
4. To change it: **Edit → Take control**. After that it is a normal dashboard that no longer adapts automatically.

## Forms and actions

Contracts, actual values and bonuses are entered via **actions**. The dashboard has buttons for this (`energie-eingabe-card`) that show the form of the respective action. The same actions work in automations, scripts and under Developer tools → Actions:

| Action | Purpose |
| --- | --- |
| `energie_auswertung.vertrag_eintragen` | Create or edit a contract (found by energy type and valid-from date; empty = last valid one of the year) |
| `energie_auswertung.ist_wert_eintragen` | Final bill per year and energy type (consumption kWh and cost are required) |
| `energie_auswertung.bonus_erhalten` | Enter a bonus that was paid out |
| `energie_auswertung.vertrag_gekuendigt` | Mark a contract as cancelled |
| `energie_auswertung.vertrag_loeschen` | Delete a contract |
| `energie_auswertung.paperless_sync` | Load tariffs from Paperless now |
| `energie_auswertung.paperless_felder_anlegen` | Create the custom fields in Paperless |

## Edit contracts

An existing contract is changed with the same form; in the dashboard the button is called **Enter / edit contract**:

1. Choose **year** (`jahr`) and **energy type** (`sparte`). If the year has several contracts (e.g. a price change), also set **valid from** (`gueltig_ab`) to the start of the contract you want.
2. The form fills in the stored values and shows “Existing contract …” above it.
3. Change only what is new (e.g. bonus or instalment) and save. Fields you leave untouched stay as they are.

**Bills** and **bonuses** are corrected the same way: in **Enter actual value** or **Bonus received**, choose year and energy type and the form fills in the stored values. Unlike contracts, saving here **replaces** the old entry completely, so keep the pre-filled values and change only what is wrong. A bill from Paperless is changed in Paperless. **Cancelled** is simply set again (also back to “not cancelled”).

If the form finds no contract, it creates a new one. The new contract then takes the **meter number** and **MaLo ID** from the last contract of the same energy type, unless you enter them yourself. For privacy reasons both are not in the sensor attributes, so they do not appear in the pre-filled form.

## Dynamic tariff

For tariffs with a price that changes every hour (e.g. Tibber), select the sensor with the current price under **Dynamic price (sensor)** in the contract form. Leave the unit price empty and enter the base price as usual. The integration then calculates every hour with its own price.

- The sensor must provide the **full price per kWh**, including taxes, levies and grid fees. A bare exchange price results in costs that are too low. €/kWh, ct/kWh and €/MWh are supported.
- It needs **long-term statistics** (`state_class: measurement`). Prices from before the sensor existed in Home Assistant are missing.
- If the price of an hour is missing, the average of the month is used. The number of missing hours in the current year is shown in the contract details and in the attribute `stunden_ohne_preis` of the cost sensor for the current year.
- Forecast, expected balance, PV savings and comparison use your **average price** of the last 12 months, weighted by your consumption. It is marked with “Ø”.
- If the price changes every 15 minutes, the integration uses the hourly average. Costs can then differ slightly from the bill.

**Switching between dynamic and fixed:** Enter a separate contract with its own **Valid from** date for each period and set the end date of the old one. You can switch on any day, even in the middle of a month. If you selected the sensor by mistake, clear the field again and enter the unit price.

## Back payment or credit

If a contract has an **instalment**, the contract details (tap the row of the current contract) show under **Expected** whether the contract year will end with a back payment or a credit, and which instalment would fit.

- Calculation: instalments of the contract year minus the expected cost at this contract's prices. A longer contract is split into contract years of 12 months.
- The **bonus** is not included. The result including the bonus is shown next to it, because not every supplier settles it with the final bill.
- There is one instalment per contract. If it changed during the contract year, the result is inaccurate.
- In January the forecast uses last year's consumption (or the estimated annual consumption if last year is incomplete), after that the projection of the current year. If consumption data from the contract year is missing, no forecast is shown.

The sensor **“back payment/credit”** per energy type has the same values: positive = credit, negative = back payment, with bonus and suitable instalment as attributes. It is created once an instalment has been entered.

## Compare an offer

On the **Compare** tab you enter the unit price, standing charge and bonus of an offer and immediately see what it would cost per year, next to your current contract and any follow-up contracts you have already signed, each without and with bonus.

- The calculation uses your **own annual consumption** (projection of the current year; in January last year's bill or the estimated annual consumption). You can enter a different value in the **Consumption** field.
- Full 12 months are always compared. A bonus usually applies to the first year only; for the time after that, look at the “without bonus” column.
- The offer is **not saved**. Once you have signed the contract, enter it via **Enter / edit contract**.

Under **Your links** you can set bookmarks, for example to the comparison sites you use. Home Assistant stores them for your user, so they are available on all your devices, but not for other users.

If you took over the dashboard with “Take control”, the tab is missing. In that case add the card `custom:energie-vergleich-card` by hand.

## Calendar

The entity **“Deadlines”** is a Home Assistant calendar with the notice deadlines (of contracts not yet cancelled) and contract end dates. You find it in the sidebar under **Calendar** and can use it as a calendar trigger in automations. It can only be changed through the contracts.

## Settings

The settings from the setup (meters, PV system with investment and EEG tariff, Paperless, notifications) are changed under **Settings → Devices & services → Energie-Auswertung → Configure**.

Contracts and actual values are kept in the integration's internal storage (`.storage`), not in a file in the config folder.
