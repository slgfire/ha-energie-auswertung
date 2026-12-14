# Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Energie-Auswertung.**
2. **Sparten:** Strom ist immer dabei. Dazu PV, Wärmepumpe und Gas nach Bedarf wählen.
3. **Strom:** Netzbezug-Zähler, optional Einspeise-Zähler.
4. **PV** (falls gewählt): Erzeugungszähler. Inbetriebnahme, Investition, bisherige Gutschriften und EEG-Vergütung sind optional und später ergänzbar. **Bisherige Gutschriften** sind Erträge und Erstattungen, die nicht aus den HA-Daten kommen, z. B. EEG-Zahlungen aus Jahren vor der Aufzeichnung in Home Assistant oder eine Erstattung auf den Kaufpreis. Zeiträume, für die HA schon Zählerdaten hat, hier nicht noch einmal eintragen, sonst zählen sie doppelt. Für Sonderfälle gibt es zwei weitere optionale Felder:
   - **Eigenverbrauchsvergütung:** nur für Anlagen mit Inbetriebnahme 2009 bis Anfang 2012 (§ 33 Abs. 2 EEG 2009). Vergütet wird jede selbst verbrauchte kWh (Erzeugung − Einspeisung), zusätzlich zur Ersparnis beim Strombezug. Als Erzeugungszähler dann genau den Zähler wählen, den der Netzbetreiber abliest. Steckt z. B. ein Balkonkraftwerk mit im Zähler, fällt der Eigenverbrauch zu hoch aus.
   - **Vergüteter Anteil (%):** für Mischanlagen, z. B. EEG-Anlage plus Steckersolar mit Speicher. Der Netzbetreiber vergütet nur den Anteil, der rechnerisch auf die EEG-Anlage entfällt. Der Prozentwert gilt für Einspeise- und Eigenverbrauchsvergütung, die Ersparnis bleibt voll. Leer heißt 100 %.
   - **Balkonkraftwerk ohne Vergütung:** Erzeugungszähler ist der kWh-Zähler des Wechselrichters oder der Steckdose, Einspeise-Zähler (beim Strom) der 2.8.0-Wert des Zweirichtungszählers, EEG-Vergütung leer lassen, Anschaffungskosten als Investition. Die Einspeisung zählt dann mit 0 €. Die Ersparnis ist (Erzeugung − Einspeisung) × Arbeitspreis des Stromvertrags, daraus ergibt sich die Amortisation.

   Mehrere Erzeugungszähler (z. B. Dach plus Balkon) vorher zusammenzählen: Helfer **Template → Template-Sensor**, Einheit kWh, Geräteklasse Energie, Zustandsklasse „Gesamt steigend“, Zustandsvorlage z. B.:

   ```jinja
   {{ states('sensor.pv_dach')|float(0) + states('sensor.pv_balkon')|float(0) }}
   ```

   Diesen Sensor hier eintragen. Die Statistik beginnt erst ab dem Anlegen des Helfers.
5. **Wärmepumpe** (falls gewählt): Zähler und Art:
   - **Eigener Zähler:** Die Wärmepumpe hat einen eigenen Stromzähler des Netzbetreibers und einen eigenen Tarif (Wärmepumpenstrom). Sie wird eine eigene Sparte mit eigenen Verträgen und Kosten-Sensoren.
   - **Zwischenzähler:** Die Wärmepumpe läuft über den normalen Hausstrom und wird nur zusätzlich gemessen, z. B. mit einem Shelly in der Zuleitung. Sie braucht keinen eigenen Vertrag. Der Sensor **Wärmepumpe Anteil Stromkosten** zeigt ihren Anteil: Stromkosten × kWh der Wärmepumpe ÷ gesamter Hausverbrauch (Netzbezug plus PV-Eigenverbrauch).

   In beiden Fällen muss es ein Energie-Sensor (kWh) mit Langzeitstatistik sein, kein Leistungs-Sensor (W). Bei Messgeräten mit drei Phasen den Gesamtzähler wählen oder die Phasen vorher mit einem Helfer zusammenzählen.
6. **Gas** (falls gewählt): Gaszähler, Brennwert und Zustandszahl für die Umrechnung von m³ in kWh. Die Einheit wird aus der Statistik erkannt.
7. **Paperless** (optional): URL und API-Token. Die Verbindung wird geprüft. Details unter [Paperless-ngx](./paperless).
8. **Benachrichtigungen** (optional): ein oder mehrere Geräte, z. B. `mobile_app_<dein_handy>` aus der Home-Assistant-App. Der Schritt erscheint nur, wenn es Benachrichtigungsdienste gibt. Was wann kommt, steht unter [Benachrichtigungen](./benachrichtigungen).

## Sensoren

Die Integration legt ein Gerät **Energie-Auswertung** an. Die meisten Sensoren sind sofort aktiv. Zwei Ausnahmen:

- **„… Vertrag aktuell“** (Anbieter und Tarif als Text) ist bei neuen Installationen ausgeblendet, weil das Dashboard den Vertrag ohnehin zeigt. Bei Bedarf auf der Geräteseite aktivieren.
- **Verträge, Jahreswerte, Paperless-Sync** stehen unter **Diagnose**. Sie tragen die Daten für das Dashboard in ihren Attributen und sind für eigene Karten selten nützlich.

## Wie oft wird aktualisiert?

- **Kosten, Prognosen, Preise:** alle 15 Minuten aus der Langzeitstatistik und sofort nach jeder Eingabe über die Formulare oder Aktionen.
- **Paperless:** täglich um 3:30 Uhr und auf Knopfdruck (`paperless_sync`).
- **Benachrichtigungen:** täglich um 9 Uhr.
- **Zählerprüfung:** beim Start und danach stündlich.
