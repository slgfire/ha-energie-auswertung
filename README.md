<p align="center">
  <img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/custom_components/energie_auswertung/brand/icon@2x.png" alt="Energie-Auswertung" width="128">
</p>

<h1 align="center">Energie-Auswertung</h1>

<p align="center"><b>Deutsch</b> · <a href="https://github.com/slgfire/ha-energie-auswertung/blob/main/README.en.md">English</a></p>

<p align="center">📖 <a href="https://slgfire.github.io/ha-energie-auswertung/"><b>Dokumentation</b></a></p>

Home-Assistant-Integration für Energiekosten und Verbrauch: Verträge und Tarife für Strom, Wärmepumpe und Gas (dazu PV-Anlage), Kosten pro Jahr, Effektivpreis, Kündigungsfristen, Bonus und ein fertiges Dashboard. Optional mit Paperless-ngx als Quelle für Tarifdokumente.

> **Beta.** Die Integration ist in Entwicklung (Versionen `0.x.y`) und steht nicht im Katalog. Sie wird per Link installiert. Datenmodell und Oberfläche können sich noch ändern. Fehler bitte als [Issue](https://github.com/slgfire/ha-energie-auswertung/issues) melden.

![Übersicht: Kosten, Preise und Verbrauch pro Jahr, Monatsvergleich und PV-Bilanz](https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/uebersicht.png)

<table><tr>
<td width="72%"><img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/vertraege.png" alt="Verträge und Dokumente: Zeitstrahl der Anbieter, Unterlagen pro Jahr, Eingabe"></td>
<td width="28%"><img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/handy.png" alt="Ansicht auf dem Handy"></td>
</tr></table>

<sub>Screenshots mit erfundenen Demo-Daten.</sub>

## Was sie kann

- Kosten Jahr bisher, Prognose und Effektivpreis je Sparte aus der Langzeitstatistik deiner Zähler
- Mehrere Verträge pro Jahr und Sparte (Preisanpassung, Anbieterwechsel), Kosten monatlich und tagesanteilig
- Dynamische Tarife (z. B. Tibber): stündliche Kosten mit dem Preissensor, Wechsel zu festem Preis jederzeit
- Sensoren für das HA-Energie-Dashboard (Preis aktuell je Sparte)
- Vorhersage je Sparte: Nachzahlung oder Guthaben, passender Abschlag
- Angebote mit dem eigenen Verbrauch gegen den laufenden Vertrag rechnen
- Kündigungsfristen (auch als Kalender), offene Boni, Jahreswerte auch für vergangene Jahre
- Benachrichtigungen aufs Handy: Kündigungsfrist naht, Bonus fehlt, Verträge vergleichen, Abschlag prüfen
- Zählerprüfung: meldet unter „Reparaturen“ Scheinsprünge (Zähler fällt kurz auf 0) und Zähler, die keine Werte mehr liefern
- PV: Eigenverbrauchsquote, Autarkiegrad, Amortisation
- Zeitstrahl-Karte, Eingabe-Formulare und Dashboard-Strategie sind enthalten
- Paperless-ngx optional: tägliche Übernahme der Tarife aus Dokumenten mit eigenen Feldern

## Voraussetzungen

- Home Assistant **2026.12** oder neuer
- Marketplace (HACS) mit den Frontend-Karten **ApexCharts-Card** (`apexcharts-card`) und **Mushroom**, beide als Dashboard-Ressource eingebunden. Fehlen sie, zeigt die Integration unter Einstellungen → Reparaturen den Hinweis „Dashboard-Karten fehlen“.
- Zähler mit **Langzeitstatistik**: Der Sensor braucht `state_class` `total` oder `total_increasing` und eine Energie- (kWh, Wh, MWh) oder Gas-Einheit (m³, kWh). Ohne Statistik lässt er sich im Assistenten nicht wählen.
- Optional: Paperless-ngx mit API-Token

<!-- ha-marketplace:exclude-start -->
## Installation

1. In Home Assistant: **Einstellungen → Marketplace** öffnen.
2. Oben rechts das Menü (drei Punkte) → **Aus Link hinzufügen**.
3. Die Repo-URL `https://github.com/slgfire/ha-energie-auswertung` eintragen und Typ **Integration** wählen.
4. „Energie-Auswertung“ herunterladen und Home Assistant neu starten.
<!-- ha-marketplace:exclude-end -->

## Schnellstart

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Energie-Auswertung** und dem Assistenten folgen: Sparten wählen, Zähler zuordnen, optional PV-Daten, Paperless und Benachrichtigungen.
2. **Einstellungen → Dashboards → Dashboard hinzufügen → Energie-Auswertung** ([falls nicht in der Liste](https://slgfire.github.io/ha-energie-auswertung/dashboard)).
3. Verträge über die Knöpfe im Dashboard eintragen (oder aus Paperless übernehmen).

## Dokumentation

Die ausführliche Anleitung steht unter **<https://slgfire.github.io/ha-energie-auswertung/>**:

- [Installation, Voraussetzungen, Entfernen](https://slgfire.github.io/ha-energie-auswertung/installation)
- [Einrichtung: Zähler, PV (EEG-Sonderfälle), Wärmepumpe, Gas, Sensoren](https://slgfire.github.io/ha-energie-auswertung/einrichtung)
- [Dashboard & Formulare](https://slgfire.github.io/ha-energie-auswertung/dashboard)
- [Benachrichtigungen & Beispiel-Automationen](https://slgfire.github.io/ha-energie-auswertung/benachrichtigungen)
- [Paperless-ngx](https://slgfire.github.io/ha-energie-auswertung/paperless)
- [Mit KI-Assistent einrichten](https://slgfire.github.io/ha-energie-auswertung/ki-assistent)
- [Häufige Fragen](https://slgfire.github.io/ha-energie-auswertung/faq)

## Mit KI-Assistent einrichten

Ein KI-Assistent mit Zugriff auf Home Assistant (z. B. Claude, ChatGPT oder Cursor mit dem [MCP-Server von Home Assistant](https://www.home-assistant.io/integrations/mcp_server/) oder [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) kann beim Einrichten helfen: passende Zähler finden, Verträge aus PDFs auslesen und eintragen. Die Einrichtung selbst (Einstellungen → Geräte & Dienste) machst du in der Oberfläche. Ohne HA-Zugriff hilft der Prompt immer noch beim Auslesen der Verträge.

Welcher MCP-Server was kann, steht in der [Doku](https://slgfire.github.io/ha-energie-auswertung/ki-assistent).

Diesen Text in den Assistenten kopieren:

<details>
<summary>Prompt anzeigen</summary>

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

</details>

## Fehler melden

Bitte als Issue auf <https://github.com/slgfire/ha-energie-auswertung/issues>, mit Home-Assistant-Version, Integrationsversion und relevanten Log-Zeilen. Diagnose-Download über das Geräte-&-Dienste-Menü der Integration anhängen. Er enthält keine Tokens oder Zählernummern. Bitte trotzdem kurz prüfen, bevor du ihn öffentlich postest.

## Lizenz

MIT
