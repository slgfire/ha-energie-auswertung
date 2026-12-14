# Mit KI-Assistent einrichten

Ein KI-Assistent mit Zugriff auf Home Assistant (z. B. Claude, ChatGPT oder Cursor mit dem [MCP-Server von Home Assistant](https://www.home-assistant.io/integrations/mcp_server/) oder [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) kann beim Einrichten helfen: passende Zähler finden, Verträge aus PDFs auslesen und eintragen. Die Einrichtung selbst (Einstellungen → Geräte & Dienste) machst du in der Oberfläche. Ohne HA-Zugriff hilft der Prompt immer noch beim Auslesen der Verträge.

Wie viel der Assistent selbst erledigen kann, hängt vom MCP-Server ab. Der offizielle MCP-Server sieht nur die für Assist freigegebenen Entitäten und kann keine beliebigen Aktionen aufrufen; Statistik prüfen und Verträge eintragen musst du dann selbst (der Assistent liefert dir die Werte). Mit ha-mcp kann er Statistik, Helfer und Aktionen direkt nutzen.

Diesen Text in den Assistenten kopieren:

```text
Hilf mir, die Home-Assistant-Integration „Energie-Auswertung“ einzurichten.
Lies zuerst diese Anleitungen und halte dich an sie statt an dein Vorwissen:
https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/doku/einrichtung.md
https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/doku/dashboard.md

Regeln:
- Erst lesen und vorschlagen, dann ändern. Vor jeder Änderung in Home Assistant fragst du mich.
- Erfinde keine Werte. Fehlt etwas in meinen Unterlagen, frag nach.
- Tokens und Passwörter nie in den Chat schreiben oder danach fragen.

1. Zähler: Suche die passenden Sensoren für Netzbezug, Einspeisung, PV, Wärmepumpe und Gas.
   Es müssen Energie-Sensoren (kWh bzw. m³) mit Langzeitstatistik sein, keine Leistung (W).
   Bei Messgeräten mit drei Phasen den Gesamtzähler nehmen. Zeig mir je Sparte deinen
   Vorschlag mit Begründung. Kläre bei der Wärmepumpe „Eigener Zähler“ (eigener Tarif)
   oder „Zwischenzähler“ (läuft über den Hausstrom).
2. Mehrere Erzeugungszähler: Schlage einen Template-Sensor (kWh, Geräteklasse Energie,
   Zustandsklasse „Gesamt steigend“) vor, der sie zusammenzählt.
3. Ich richte die Integration dann in der Oberfläche ein.
4. Verträge: Ich gebe dir Vertragsbestätigungen oder Rechnungen. Lies Anbieter, Tarif,
   Beginn, Ende, Arbeitspreis, Grundpreis, Bonus, Kündigungsfrist, Abschlag und
   angenommenen Jahresverbrauch aus,
   zeig sie mir als Tabelle und trag sie nach meinem OK mit der Aktion
   energie_auswertung.vertrag_eintragen ein (Felder unter Entwicklerwerkzeuge → Aktionen).
   Jahresabrechnungen kommen mit energie_auswertung.ist_wert_eintragen dazu.
5. Zum Schluss: Prüfe die Sensoren der Integration und sag mir, was noch fehlt.
```
