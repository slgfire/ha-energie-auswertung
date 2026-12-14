# Dashboard & Formulare

Die Integration liefert die Dashboard-Strategie `custom:energie-auswertung` mit.

1. **Einstellungen → Dashboards → Dashboard hinzufügen.** Steht dort „Energie-Auswertung“ in der Liste, wählen, fertig.
2. Sonst: **Neues Dashboard von Grund auf** anlegen, öffnen, oben rechts Stift → Menü → **Rohkonfigurationseditor** und den Inhalt ersetzen durch:

   ```yaml
   strategy:
     type: custom:energie-auswertung
   ```

3. Speichern. Das Dashboard erzeugt sich nun selbst aus deinen Sparten, in der Sprache von Home Assistant (Deutsch oder Englisch).
4. Um es zu verändern: **Bearbeiten → Übernehmen** („Take control“). Danach ist es ein normales Dashboard, das sich nicht mehr automatisch anpasst.

## Formulare und Aktionen

Verträge, Ist-Werte und Boni trägst du über **Aktionen** ein. Im Dashboard stehen dafür Knöpfe mit der `energie-eingabe-card`, die das Formular der jeweiligen Aktion zeigt. Dieselben Aktionen funktionieren in Automationen, Skripten und unter Entwicklerwerkzeuge → Aktionen:

| Aktion | Zweck |
| --- | --- |
| `energie_auswertung.vertrag_eintragen` | Vertrag anlegen oder ergänzen (Sparte und Gültig ab finden ihn, leer = zuletzt gültiger im Jahr) |
| `energie_auswertung.ist_wert_eintragen` | Schlussrechnung pro Jahr und Sparte (Verbrauch kWh und Kosten sind Pflicht) |
| `energie_auswertung.bonus_erhalten` | Ausgezahlten Bonus eintragen |
| `energie_auswertung.vertrag_gekuendigt` | Kündigung vermerken |
| `energie_auswertung.vertrag_loeschen` | Vertrag entfernen |
| `energie_auswertung.paperless_sync` | Tarife jetzt aus Paperless laden |
| `energie_auswertung.paperless_felder_anlegen` | Benutzerdefinierte Felder in Paperless anlegen |

Verträge und Ist-Werte liegen im internen Speicher der Integration (`.storage`), nicht in einer Datei im Config-Ordner.
