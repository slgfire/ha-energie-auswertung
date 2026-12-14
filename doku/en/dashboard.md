# Dashboard & forms

The integration ships the dashboard strategy `custom:energie-auswertung`.

1. **Settings → Dashboards → Add dashboard.** If “Energie-Auswertung” is listed, pick it, done.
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
| `energie_auswertung.vertrag_eintragen` | Create or complete a contract (found by energy type and valid-from date; empty = last valid one of the year) |
| `energie_auswertung.ist_wert_eintragen` | Final bill per year and energy type (consumption kWh and cost are required) |
| `energie_auswertung.bonus_erhalten` | Enter a bonus that was paid out |
| `energie_auswertung.vertrag_gekuendigt` | Mark a contract as cancelled |
| `energie_auswertung.vertrag_loeschen` | Delete a contract |
| `energie_auswertung.paperless_sync` | Load tariffs from Paperless now |
| `energie_auswertung.paperless_felder_anlegen` | Create the custom fields in Paperless |

Contracts and actual values are kept in the integration's internal storage (`.storage`), not in a file in the config folder.
