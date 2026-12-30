# Dashboard & Formulare

Die Integration liefert die Dashboard-Strategie `custom:energie-auswertung` mit.

1. **Einstellungen → Dashboards → Dashboard hinzufügen.** Steht dort „Energie-Auswertung“ in der Liste, wählen, fertig. Fehlt der Eintrag direkt nach der Installation, die Seite einmal ohne Cache neu laden (Strg+Shift+R bzw. Cmd+Shift+R). Der Browser hat dann noch das alte Frontend.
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
| `energie_auswertung.vertrag_eintragen` | Vertrag anlegen oder ändern (Sparte und Gültig ab finden ihn, leer = zuletzt gültiger im Jahr) |
| `energie_auswertung.ist_wert_eintragen` | Schlussrechnung pro Jahr und Sparte (Verbrauch kWh und Kosten sind Pflicht) |
| `energie_auswertung.bonus_erhalten` | Ausgezahlten Bonus eintragen |
| `energie_auswertung.vertrag_gekuendigt` | Kündigung vermerken |
| `energie_auswertung.vertrag_loeschen` | Vertrag entfernen |
| `energie_auswertung.paperless_sync` | Tarife jetzt aus Paperless laden |
| `energie_auswertung.paperless_felder_anlegen` | Benutzerdefinierte Felder in Paperless anlegen |

## Verträge ändern

Ein bestehender Vertrag wird über dasselbe Formular geändert, im Dashboard heißt der Knopf **Vertrag eintragen / ändern**:

1. **Jahr** und **Sparte** wählen. Gibt es in dem Jahr mehrere Verträge (z. B. Preisanpassung), zusätzlich **Gültig ab** mit dem Beginn des gewünschten Vertrags.
2. Das Formular füllt sich mit den gespeicherten Werten, darüber steht „Bestehender Vertrag …“.
3. Nur das ändern, was neu ist (z. B. Bonus oder Abschlag), und speichern. Unveränderte Felder bleiben, wie sie sind.

**Abrechnung** und **Bonus** korrigierst du genauso: In **Ist-Wert eintragen** bzw. **Bonus erhalten** Jahr und Sparte wählen, dann füllt sich das Formular mit den gespeicherten Werten. Anders als beim Vertrag **ersetzt** Speichern hier den alten Eintrag komplett. Lass die vorausgefüllten Werte also stehen und ändere nur, was falsch ist. Eine Abrechnung aus Paperless änderst du in Paperless. **Gekündigt** setzt du einfach neu (auch zurück auf „nicht gekündigt“).

Findet das Formular keinen Vertrag, legt es einen neuen an. **Zählernummer** und **MaLo-ID** übernimmt der neue Vertrag dann vom letzten Vertrag derselben Sparte, wenn du sie nicht selbst einträgst. Beide sind aus Datenschutzgründen nicht in den Sensor-Attributen und erscheinen deshalb nicht im vorausgefüllten Formular.

## Dynamischer Tarif

Bei Tarifen mit stündlich wechselndem Preis (z. B. Tibber) wählst du im Vertragsformular unter **Dynamischer Preis (Sensor)** den Sensor mit dem aktuellen Preis. Den Arbeitspreis lässt du leer, den Grundpreis trägst du wie gewohnt ein. Die Integration rechnet dann jede Stunde mit ihrem eigenen Preis.

- Der Sensor muss den **vollen Preis je kWh** liefern, also mit Steuern, Umlagen und Netzentgelt. Ein reiner Börsenpreis ergibt zu niedrige Kosten. Möglich sind €/kWh, ct/kWh und €/MWh.
- Er braucht eine **Langzeitstatistik** (`state_class: measurement`). Preise aus der Zeit, bevor es den Sensor in Home Assistant gab, fehlen.
- Fehlt der Preis einer Stunde, gilt der Durchschnitt des Monats. Wie viele Stunden im laufenden Jahr fehlen, steht in den Vertragsdetails und im Attribut `stunden_ohne_preis` des Sensors „… Kosten Jahr bisher“.
- Prognose, Nachzahlung/Guthaben, PV-Ersparnis und Vergleich rechnen mit deinem **Durchschnittspreis** der letzten 12 Monate, gewichtet mit deinem Verbrauch. Er ist mit „Ø“ gekennzeichnet.
- Wechselt der Preis alle 15 Minuten, rechnet die Integration mit dem Mittelwert der Stunde. Die Kosten können dann leicht von der Rechnung abweichen.

**Wechsel zwischen dynamisch und fest:** Trag für jeden Abschnitt einen eigenen Vertrag mit eigenem **Gültig ab** ein und setz beim alten das Vertragsende. Der Wechsel geht an jedem Tag, auch mitten im Monat. Hast du den Sensor versehentlich eingetragen, leerst du das Feld wieder und trägst den Arbeitspreis ein.

## Nachzahlung oder Guthaben

Ist im Vertrag ein **Abschlag** eingetragen, zeigen die Vertragsdetails (Zeile des laufenden Vertrags antippen) unter **Voraussichtlich**, ob am Ende des Vertragsjahres eine Nachzahlung oder ein Guthaben herauskommt und welcher Abschlag passen würde.

- Gerechnet wird: Abschläge des Vertragsjahres minus voraussichtliche Kosten zu den Preisen dieses Vertrags. Ein Vertrag mit längerer Laufzeit wird in Vertragsjahre zu 12 Monaten geteilt.
- Der **Bonus** ist nicht eingerechnet. Das Ergebnis mit Bonus steht daneben, weil ihn nicht jeder Anbieter mit der Schlussrechnung verrechnet.
- Pro Vertrag gibt es einen Abschlag. Hat er sich im Vertragsjahr geändert, ist das Ergebnis ungenau.
- Im Januar rechnet die Vorhersage mit dem Verbrauch des Vorjahres (ohne vollständiges Vorjahr mit dem angenommenen Jahresverbrauch), danach mit der Hochrechnung des laufenden Jahres. Fehlen Verbrauchsdaten aus dem Vertragsjahr, erscheint keine Vorhersage.

Dieselben Werte liefert der Sensor **„Nachzahlung/Guthaben“** je Sparte: positiv = Guthaben, negativ = Nachzahlung, Bonus und passender Abschlag als Attribute. Er entsteht erst, wenn ein Abschlag eingetragen ist.

## Angebot vergleichen

Im Tab **Vergleich** trägst du Arbeitspreis, Grundpreis und Bonus eines Angebots ein und siehst sofort, was es im Jahr kosten würde, neben deinem laufenden Vertrag und bereits abgeschlossenen Folgeverträgen, jeweils ohne und mit Bonus.

- Gerechnet wird mit deinem **eigenen Jahresverbrauch** (Hochrechnung des laufenden Jahres, im Januar die Abrechnung des Vorjahres oder der angenommene Jahresverbrauch). Im Feld **Verbrauch** kannst du einen anderen Wert eintragen.
- Verglichen werden immer volle 12 Monate. Der Bonus fällt meist nur im ersten Jahr an, für die Zeit danach zählt die Spalte „ohne Bonus“.
- Das Angebot wird **nicht gespeichert**. Hast du den Vertrag abgeschlossen, trägst du ihn über **Vertrag eintragen / ändern** ein.

Unter **Eigene Links** kannst du dir Lesezeichen setzen, zum Beispiel zu den Vergleichsportalen, die du nutzt. Home Assistant speichert sie für deinen Benutzer, sie sind also auf allen deinen Geräten da, aber nicht bei anderen Benutzern.

Hast du das Dashboard mit „Take control“ übernommen, fehlt der Tab. Dann die Karte `custom:energie-vergleich-card` von Hand hinzufügen.

## Kalender

Die Entität **„Fristen“** ist ein Home-Assistant-Kalender mit den Kündigungsfristen (nicht gekündigter Verträge) und Vertragsenden. Sie steht in der Seitenleiste unter **Kalender** und lässt sich in Automationen als Kalender-Auslöser nutzen. Bearbeiten geht nur über die Verträge.

## Einstellungen

Die Angaben aus der Einrichtung (Zähler, PV-Anlage mit Investition und EEG-Vergütung, Paperless, Benachrichtigungen) änderst du unter **Einstellungen → Geräte & Dienste → Energie-Auswertung → Konfigurieren**.

Verträge und Ist-Werte liegen im internen Speicher der Integration (`.storage`), nicht in einer Datei im Config-Ordner.
