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

The settings from the setup (meters, PV system with investment and EEG tariff, Paperless, notifications) are changed under **Settings → Devices & services → Energie-Auswertung → Configure**.

Contracts and actual values are kept in the integration's internal storage (`.storage`), not in a file in the config folder.
