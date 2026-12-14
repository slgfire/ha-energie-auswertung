<p align="center">
  <img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/custom_components/energie_auswertung/brand/icon@2x.png" alt="Energie-Auswertung" width="128">
</p>

<h1 align="center">Energie-Auswertung</h1>

<p align="center"><b>Deutsch</b> · <a href="https://github.com/slgfire/ha-energie-auswertung/blob/main/README.en.md">English</a></p>

Home-Assistant-Integration für Energiekosten und Verbrauch: Verträge und Tarife für Strom, Wärmepumpe und Gas (dazu PV-Anlage), Kosten pro Jahr, Effektivpreis, Kündigungsfristen, Bonus und ein fertiges Dashboard. Optional mit Paperless-ngx als Quelle für Tarifdokumente.

> **Beta.** Die Integration ist in Entwicklung (Versionen `0.x.y`) und steht nicht im Katalog. Sie wird per Link installiert. Datenmodell und Oberfläche können sich noch ändern. Fehler bitte melden (siehe unten).

![Übersicht: Kosten, Preise und Verbrauch pro Jahr, Monatsvergleich und PV-Bilanz](https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/uebersicht.png)

<table><tr>
<td width="72%"><img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/vertraege.png" alt="Verträge und Dokumente: Zeitstrahl der Anbieter, Unterlagen pro Jahr, Eingabe"></td>
<td width="28%"><img src="https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/bilder/handy.png" alt="Ansicht auf dem Handy"></td>
</tr></table>

<sub>Screenshots mit erfundenen Demo-Daten.</sub>

## Was sie kann

- Kosten Jahr bisher, Prognose und Effektivpreis je Sparte aus der Langzeitstatistik deiner Zähler
- Mehrere Verträge pro Jahr und Sparte (Preisanpassung, Anbieterwechsel), Kosten monatlich und tagesanteilig
- Sensoren für das HA-Energie-Dashboard (Preis aktuell je Sparte)
- Kündigungsfristen, offene Boni, Jahreswerte auch für vergangene Jahre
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

## Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Energie-Auswertung.**
2. **Sparten:** Strom ist immer dabei. Dazu PV, Wärmepumpe und Gas nach Bedarf wählen.
3. **Strom:** Netzbezug-Zähler, optional Einspeise-Zähler.
4. **PV** (falls gewählt): Erzeugungszähler. Inbetriebnahme, Investition, bisherige Gutschriften und EEG-Vergütung sind optional und später ergänzbar. **Bisherige Gutschriften** sind Erträge und Erstattungen, die nicht aus den HA-Daten kommen, z. B. EEG-Zahlungen aus Jahren vor der Aufzeichnung in Home Assistant oder eine Erstattung auf den Kaufpreis. Zeiträume, für die HA schon Zählerdaten hat, hier nicht noch einmal eintragen, sonst zählen sie doppelt. Für Sonderfälle gibt es zwei weitere optionale Felder:
   - **Eigenverbrauchsvergütung:** nur für Anlagen mit Inbetriebnahme 2009 bis Anfang 2012 (§ 33 Abs. 2 EEG 2009). Vergütet wird jede selbst verbrauchte kWh (Erzeugung − Einspeisung), zusätzlich zur Ersparnis beim Strombezug. Als Erzeugungszähler dann genau den Zähler wählen, den der Netzbetreiber abliest. Steckt z. B. ein Balkonkraftwerk mit im Zähler, fällt der Eigenverbrauch zu hoch aus.
   - **Vergüteter Anteil (%):** für Mischanlagen, z. B. EEG-Anlage plus Steckersolar mit Speicher. Der Netzbetreiber vergütet nur den Anteil, der rechnerisch auf die EEG-Anlage entfällt. Der Prozentwert gilt für Einspeise- und Eigenverbrauchsvergütung, die Ersparnis bleibt voll. Leer heißt 100 %.

   Mehrere Erzeugungszähler (z. B. Dach plus Balkon) vorher zusammenzählen: Helfer **Template → Template-Sensor** mit z. B. `{{ states('sensor.pv_dach')|float(0) + states('sensor.pv_balkon')|float(0) }}`, Einheit kWh, Geräteklasse Energie, Zustandsklasse „Gesamt steigend“. Diesen Sensor hier eintragen. Die Statistik beginnt erst ab dem Anlegen des Helfers.
5. **Wärmepumpe** (falls gewählt): Zähler und Art:
   - **Eigener Zähler:** Die Wärmepumpe hat einen eigenen Stromzähler des Netzbetreibers und einen eigenen Tarif (Wärmepumpenstrom). Sie wird eine eigene Sparte mit eigenen Verträgen und Kosten-Sensoren.
   - **Zwischenzähler:** Die Wärmepumpe läuft über den normalen Hausstrom und wird nur zusätzlich gemessen, z. B. mit einem Shelly in der Zuleitung. Sie braucht keinen eigenen Vertrag. Der Sensor **Wärmepumpe Anteil Stromkosten** zeigt ihren Anteil: Stromkosten × kWh der Wärmepumpe ÷ gesamter Hausverbrauch (Netzbezug plus PV-Eigenverbrauch).

   In beiden Fällen muss es ein Energie-Sensor (kWh) mit Langzeitstatistik sein, kein Leistungs-Sensor (W). Bei Messgeräten mit drei Phasen den Gesamtzähler wählen oder die Phasen vorher mit einem Helfer zusammenzählen.
6. **Gas** (falls gewählt): Gaszähler, Brennwert und Zustandszahl für die Umrechnung von m³ in kWh. Die Einheit wird aus der Statistik erkannt.
7. **Paperless** (optional): URL und API-Token. Die Verbindung wird geprüft.
8. **Benachrichtigungen** (optional): ein oder mehrere Geräte, z. B. `mobile_app_<dein_handy>` aus der Home-Assistant-App. Der Schritt erscheint nur, wenn es Benachrichtigungsdienste gibt.

### Benachrichtigungen

Jeden Morgen um 9 Uhr prüft die Integration, ob ein Hinweis fällig ist, und schickt ihn an die gewählten Geräte. Welche Hinweise kommen, kreuzt man im Schritt **Benachrichtigungen** an:

| Hinweis | Wann |
|---|---|
| Kündigungsfrist naht | 6 Wochen und 7 Tage vor der Kündigungsfrist jedes nicht gekündigten Vertrags |
| Neuen Vertrag suchen / Verträge vergleichen | wahlweise **X Wochen vor der Kündigungsfrist** (je Vertrag, Standard 8 Wochen) oder an einem **festen Tag im Jahr** |
| Bonus fehlt noch | am 1. jedes Monats, solange ein fälliger Bonus nicht als ausgezahlt eingetragen ist |
| Abschlag prüfen | am 15. (März bis Dezember), wenn die Jahreshochrechnung einer Sparte mehr als 10 % von der Annahme im Vertrag abweicht |

Die Texte folgen der Sprache von Home Assistant (Deutsch oder Englisch). Eigene Automationen sind dafür nicht nötig. Wer andere Zeitpunkte will, wählt kein Gerät aus und baut sich Automationen auf die Sensoren (z. B. Attribut `tage` von „Nächste Kündigung“).

### Wie oft wird aktualisiert?

- **Kosten, Prognosen, Preise:** alle 15 Minuten aus der Langzeitstatistik und sofort nach jeder Eingabe über die Formulare oder Aktionen.
- **Paperless:** täglich um 3:30 Uhr und auf Knopfdruck (`paperless_sync`).
- **Benachrichtigungen:** täglich um 9 Uhr.
- **Zählerprüfung:** beim Start und danach stündlich.

### Sensoren

Die Integration legt ein Gerät **Energie-Auswertung** an. Die meisten Sensoren sind sofort aktiv. Zwei Ausnahmen:

- **„… Vertrag aktuell“** (Anbieter und Tarif als Text) ist bei neuen Installationen ausgeblendet, weil das Dashboard den Vertrag ohnehin zeigt. Bei Bedarf auf der Geräteseite aktivieren.
- **Verträge, Jahreswerte, Paperless-Sync** stehen unter **Diagnose**. Sie tragen die Daten für das Dashboard in ihren Attributen und sind für eigene Karten selten nützlich.

## Mit KI-Assistent einrichten

Ein KI-Assistent mit Zugriff auf Home Assistant (z. B. Claude, ChatGPT oder Cursor mit dem [MCP-Server von Home Assistant](https://www.home-assistant.io/integrations/mcp_server/) oder [ha-mcp](https://github.com/homeassistant-ai/ha-mcp)) kann beim Einrichten helfen: passende Zähler finden, Verträge aus PDFs auslesen und eintragen. Die Einrichtung selbst (Einstellungen → Geräte & Dienste) machst du in der Oberfläche. Ohne HA-Zugriff hilft der Prompt immer noch beim Auslesen der Verträge.

Wie viel der Assistent selbst erledigen kann, hängt vom MCP-Server ab. Der offizielle MCP-Server sieht nur die für Assist freigegebenen Entitäten und kann keine beliebigen Aktionen aufrufen; Statistik prüfen und Verträge eintragen musst du dann selbst (der Assistent liefert dir die Werte). Mit ha-mcp kann er Statistik, Helfer und Aktionen direkt nutzen.

Diesen Text in den Assistenten kopieren:

```text
Hilf mir, die Home-Assistant-Integration „Energie-Auswertung“ einzurichten.
Lies zuerst https://raw.githubusercontent.com/slgfire/ha-energie-auswertung/main/README.md
und halte dich an diese Anleitung statt an dein Vorwissen.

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

## Dashboard anlegen

Die Integration liefert die Dashboard-Strategie `custom:energie-auswertung` mit.

1. **Einstellungen → Dashboards → Dashboard hinzufügen.** Steht dort „Energie-Auswertung“ in der Liste, wählen, fertig.
2. Sonst: **Neues Dashboard von Grund auf** anlegen, öffnen, oben rechts Stift → Menü → **Rohkonfigurationseditor** und den Inhalt ersetzen durch:

   ```yaml
   strategy:
     type: custom:energie-auswertung
   ```

3. Speichern. Das Dashboard erzeugt sich nun selbst aus deinen Sparten, in der Sprache von Home Assistant (Deutsch oder Englisch).
4. Um es zu verändern: **Bearbeiten → Übernehmen** („Take control“). Danach ist es ein normales Dashboard, das sich nicht mehr automatisch anpasst.

## Formulare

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

## Paperless-ngx (optional)

Statt Verträge von Hand einzutragen, kannst du Tarifdokumente in Paperless pflegen. Die Integration liest sie einmal täglich und auf Knopfdruck (`paperless_sync`).

1. In den Optionen URL und API-Token hinterlegen.
2. Aktion **Paperless-Felder anlegen** (`paperless_felder_anlegen`) ausführen. Sie legt die Felder an und ergänzt fehlende Optionen der Sparte.
3. An den Dokumenten die Felder ausfüllen.

### API-Token in Paperless erzeugen

1. In Paperless oben rechts auf deinen Benutzer klicken → **Mein Profil**.
2. Bei **API-Auth-Token** auf das Pfeil-Symbol (Token erzeugen) klicken und den Token kopieren.
3. In Home Assistant bei der Integration unter **Konfigurieren → Paperless** die Adresse von Paperless eintragen, so wie du sie im Browser aufrufst (z. B. `http://paperless.local:8000`, ohne `/api`), und den Token einfügen.

Wird der Token später ungültig (z. B. neu erzeugt), meldet Home Assistant das unter **Einstellungen → Geräte & Dienste** mit „Erneute Authentifizierung erforderlich“. Dort den neuen Token eintragen, fertig.

Der Benutzer braucht Leserechte auf die Energie-Dokumente. Für **Paperless-Felder anlegen** muss er außerdem benutzerdefinierte Felder anlegen dürfen, und damit Handeingaben zurückgeschrieben werden können, Dokumente bearbeiten dürfen. Ein Tag ist nicht nötig: Die Integration erkennt ihre Dokumente an den `Energie: `-Feldern.

### Beispiel: neuen Vertrag hinzufügen

1. Die Vertragsbestätigung als PDF in Paperless hochladen.
2. Das Dokument öffnen → **Benutzerdefinierte Felder** → nacheinander hinzufügen und ausfüllen:
   - `Energie: Sparte` = Strom
   - `Energie: Anbieter` = Name des Versorgers, `Energie: Tarif` = Tarifname
   - `Energie: Gültig ab` = 01.01.2027, `Energie: Gültig bis` = 31.12.2027
   - `Energie: Arbeitspreis ct/kWh` = 28,5, `Energie: Grundpreis €/Monat` = 12,90
   - optional: Abschlag, Bonus, Kündigen bis, angenommener Verbrauch
3. Speichern.
4. Im Dashboard unter **Verträge & Dokumente** auf **Tarife aus Paperless laden** tippen (oder bis zum nächsten täglichen Abgleich warten). Der Vertrag erscheint im Zeitstrahl. Ein Tipp auf „Vertrag“ öffnet das Dokument in Paperless.

Die Schlussrechnung später genauso: PDF hochladen, `Sparte`, `Gültig bis`, `Verbrauch kWh` und `Kosten effektiv €` (bzw. `Kosten vor Bonus €`) ausfüllen. Dann rechnet die Integration für dieses Jahr mit den tatsächlichen Kosten statt mit der Schätzung.

Zeigt die Kachel **Tarife aus Paperless laden** „unvollständig“, fehlt an einem Dokument ein Pflichtfeld (siehe Tabellen unten).

Alle Felder tragen das Präfix **`Energie: `** (z. B. `Energie: Anbieter`):

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| Sparte | Auswahl | Strom, Gas, PV, Wärmepumpe |
| Anbieter, Tarif | Text | Versorger und Tarifname |
| Gültig ab, Gültig bis | Datum | Vertragslaufzeit |
| Arbeitspreis ct/kWh | Zahl | Preis je kWh |
| Grundpreis €/Monat | Zahl | Monatlicher Grundpreis |
| Abschlag €/Monat | Zahl | Monatlicher Abschlag |
| Bonus € | Zahl | Zugesagter Bonus |
| Verbrauch kWh | Ganzzahl | Angenommener (Vertrag) bzw. tatsächlicher Verbrauch (Rechnung) |
| Kündigungsfrist | Text | z. B. „4 Wochen“ |
| Kündigen bis | Datum | Spätester Kündigungstermin |
| Gekündigt | Ja/Nein | Kündigung ist raus |
| Bonus ausgezahlt €, Bonus ausgezahlt am | Zahl, Datum | Erhaltener Bonus |
| Kosten vor Bonus €, Kosten effektiv € | Zahl | Werte der Schlussrechnung |
| MaLo-ID, Zählernummer | Text | Identifikation (wird in Diagnosen geschwärzt) |
| Vergütung € | Zahl | EEG-Vergütung (PV-Abrechnung) |

Welche Felder Pflicht sind, hängt von der Art des Dokuments ab:

| Dokumentart | Erkannt an | Pflichtfelder |
| --- | --- | --- |
| Vertrag | weder Kosten-Feld noch Sparte PV | Sparte, Gültig ab, Gültig bis, Arbeitspreis ct/kWh, Grundpreis €/Monat |
| Abrechnung (Schlussrechnung) | Kosten effektiv € oder Kosten vor Bonus € ausgefüllt | Sparte, Gültig bis, Verbrauch kWh, Kosten effektiv € **oder** Kosten vor Bonus € |
| EEG-Abrechnung | Sparte PV | Sparte (PV), Gültig bis, Verbrauch kWh (eingespeist), Vergütung € |

Dokumente, bei denen ein Pflichtfeld fehlt oder ein Wert ungültig ist, werden beim Sync übersprungen. Sie stehen mit ID, Titel und fehlenden Feldern im Attribut `unvollstaendig` des Sensors **Paperless-Sync** (Entwicklerwerkzeuge → Zustände). Der Zustand dieses Sensors ist der Zeitpunkt des letzten erfolgreichen Syncs; die Attribute `ok` und `fehler` zeigen, ob der letzte Lauf geklappt hat.

Wird ein Dokument in Paperless gelöscht oder seine Energie-Felder geleert, löst der nächste Sync die Verknüpfung; der Datensatz bleibt im internen Speicher und ist danach von Hand änderbar.

**Regel „Paperless gewinnt“:** Hat ein Vertrag ein Paperless-Dokument, ist Paperless maßgeblich. Handeingaben an einem solchen Vertrag werden dorthin zurückgeschrieben, damit der nächste Sync sie nicht überschreibt. Aus Paperless stammende Werte lassen sich nicht im internen Speicher ändern. Ohne Dokument gilt der interne Speicher. Ist Paperless nicht (mehr) konfiguriert, werden Änderungen nur lokal gespeichert. Schlägt der Abruf fehl, bleiben die gespeicherten Daten unverändert und eine Reparatur-Meldung erscheint.

Der Token liegt im Config Entry und wird nie geloggt. In Diagnose-Downloads sind Token, URL, MaLo-ID und Zählernummer geschwärzt.

## Beispiel-Automationen

Die Entity-IDs unten gelten für eine deutschsprachige Installation. Deine stehen auf der Geräteseite der Integration.

**Jahreskosten Strom laufen aus dem Ruder:**

```yaml
alias: "Strom: Jahresprognose über Budget"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_strom_kosten_jahr_prognose
    above: 1200
actions:
  - action: notify.mobile_app_mein_handy
    data:
      title: "⚡ Strom über Budget"
      message: "Prognose: {{ states('sensor.energie_auswertung_strom_kosten_jahr_prognose') }} €"
```

**Eigene Erinnerung 30 Tage vor der nächsten Kündigungsfrist** (zusätzlich zu den eingebauten 6 Wochen und 7 Tagen):

```yaml
alias: "Kündigungsfrist in 30 Tagen"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_nachste_kundigung
    attribute: tage
    below: 31
actions:
  - action: notify.mobile_app_mein_handy
    data:
      title: "📅 Kündigungsfrist"
      message: "Noch {{ state_attr('sensor.energie_auswertung_nachste_kundigung', 'tage') }} Tage bis {{ states('sensor.energie_auswertung_nachste_kundigung') }}."
```

## Häufige Fragen

<details>
<summary><b>Unter „Reparaturen“ steht „Scheinsprung erkannt“. Was heißt das?</b></summary>

Ein Gesamtzähler ist kurz abgefallen, meist auf 0, und danach auf den alten Stand zurückgekehrt. Das passiert z. B. beim Neustart eines Wechselrichters. Home Assistant hält das für einen neuen Zähler und zählt den kompletten Zählerstand ein zweites Mal.

- Die **Energie-Auswertung** erkennt das und rechnet solche Sprünge heraus. Ihre Werte stimmen.
- Das **HA-Energie-Dashboard** zählt den Sprung aber mit, dort steht dann z. B. ein Tag mit 3.000 kWh.

Abhilfe ist ein gefilterter Zähler, der nur steigende Werte übernimmt. In die `configuration.yaml` (oder eine eingebundene Datei unter `template:`) eintragen, `sensor.mein_zaehler_total` durch den eigenen Zähler ersetzen und Home Assistant neu starten:

```yaml
template:
  - triggers:
      - trigger: state
        entity_id: sensor.mein_zaehler_total
      - trigger: homeassistant
        event: start
    conditions:
      - condition: template
        value_template: "{{ states('sensor.mein_zaehler_total') | float(0) > 0 }}"
    sensor:
      - name: Mein Zähler gefiltert
        unique_id: mein_zaehler_gefiltert
        unit_of_measurement: kWh
        device_class: energy
        state_class: total_increasing
        state: >
          {% set neu = states('sensor.mein_zaehler_total') | float(0) %}
          {% set alt = this.state | float(0) %}
          {% if alt == 0 %}{{ neu }}
          {% elif neu > alt and neu - alt < 100 %}{{ neu }}
          {% else %}{{ alt }}{% endif %}
```

Den gefilterten Sensor dann im HA-Energie-Dashboard statt des Originals verwenden. Sprünge, die schon in der Statistik stehen, lassen sich unter **Entwicklerwerkzeuge → Statistik** (Symbol „Summe anpassen“) korrigieren. Der Hinweis verschwindet von selbst, wenn 7 Tage lang kein Sprung mehr auftritt.

</details>

<details>
<summary><b>„Zähler liefert keine Werte“: Was ist kaputt?</b></summary>

Der Zähler hat seit über 3 Tagen keinen neuen Wert gemeldet oder ist nicht verfügbar. Meist ist das Gerät offline (Wechselrichter, WLAN-Steckdose, Impulszähler). Solange fehlen Verbrauch und Kosten für diese Zeit. Der Hinweis verschwindet, sobald wieder Werte kommen.

</details>

<details>
<summary><b>Warum weichen die Kosten von meiner Jahresrechnung ab?</b></summary>

Die Integration rechnet mit dem, was Home Assistant gemessen hat, und mit den Preisen aus dem Vertrag. Abweichungen entstehen durch fehlende Messwerte (Zähler offline), einen Zähler, der etwas anders misst als der des Netzbetreibers, oder beim Gas durch einen anderen Brennwert. Für vergangene Jahre lässt sich der echte Wert aus der Rechnung als **Ist-Wert** eintragen, er hat dann Vorrang.

</details>

<details>
<summary><b>Wie wird ein Anbieterwechsel mitten im Monat gerechnet?</b></summary>

Welcher Vertrag gilt, entscheidet die Integration tagesgenau: Beginnt der neue Vertrag am 17., gilt ab dem 17. sein Preis. Der Verbrauch kommt aber monatsweise aus der Statistik und wird im Monat gleichmäßig auf die Tage verteilt. Im Dezember bekommt also jeder Tag 1/31 des Dezember-Verbrauchs, auch wenn du an einzelnen Tagen mehr verbraucht hast. Der Grundpreis wird je Tag anteilig gerechnet.

</details>

<details>
<summary><b>Was passiert mit Zeiten ohne Vertrag (z. B. dynamischer Tarif)?</b></summary>

Tage ohne eingetragenen Vertrag kosten in der Rechnung 0 €. Ihr Verbrauch zählt trotzdem mit, dadurch fällt der Effektivpreis des Jahres zu niedrig aus. Die Zahl dieser Tage steht im Attribut `tage_ohne_vertrag` des Sensors „… Kosten Jahr bisher“. Für einen dynamischen Tarif kannst du ersatzweise einen Vertrag mit deinem Durchschnittspreis eintragen, das ist nicht exakt, reicht aber für den Jahresvergleich.

</details>

<details>
<summary><b>Ich bekomme keine Benachrichtigungen.</b></summary>

Unter **Konfigurieren → Benachrichtigungen** prüfen, ob ein Gerät gewählt und der Hinweis angekreuzt ist. Hinweise kommen nur an dem Tag, an dem sie fällig sind, immer um 9 Uhr. Für „Kündigungsfrist naht“ muss beim Vertrag die Kündigungsfrist eingetragen sein.

</details>

<details>
<summary><b>Brauche ich Paperless?</b></summary>

Nein. Verträge, Boni und Ist-Werte lassen sich auch über die Formulare im Dashboard eintragen. Paperless spart nur das Abtippen.

</details>

## Entfernen

1. **Einstellungen → Geräte & Dienste → Energie-Auswertung** → Menü (drei Punkte) → **Löschen**. Damit verschwinden Sensoren, Gerät und Reparatur-Hinweise. Die eingetragenen Verträge und Ist-Werte werden ebenfalls gelöscht.
2. Das Dashboard „Energiekosten“ unter **Einstellungen → Dashboards** löschen, falls angelegt.
3. Wer die Integration ganz loswerden will: im **Marketplace** bei Energie-Auswertung → **Entfernen**, danach Home Assistant neu starten.

Paperless bleibt unberührt. Die `Energie: `-Felder an den Dokumenten bleiben stehen und können dort gelöscht werden.

## Was nicht unterstützt wird

- Öl (Lieferungen statt Vertrag), Fernwärme, Holz/Pellets
- Dynamische Tarife (Tibber o. ä.), HT/NT-Zähler, Wasser
- Mehrere Zähler pro Sparte (z. B. zwei Gaszähler)
- Oberfläche in anderen Sprachen als Deutsch und Englisch

## Fehler melden

Bitte als Issue auf <https://github.com/slgfire/ha-energie-auswertung/issues>, mit Home-Assistant-Version, Integrationsversion und relevanten Log-Zeilen. Diagnose-Download über das Geräte-&-Dienste-Menü der Integration anhängen. Er enthält keine Tokens oder Zählernummern. Bitte trotzdem kurz prüfen, bevor du ihn öffentlich postest.

## Lizenz

MIT
