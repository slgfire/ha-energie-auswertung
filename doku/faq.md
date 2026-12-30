# Häufige Fragen

::: details Unter „Reparaturen“ steht „Scheinsprung erkannt“. Was heißt das?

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

:::

::: details „Zähler liefert keine Werte“: Was ist kaputt?

Der Zähler ist nicht verfügbar und seine Statistik hat seit über 3 Tagen keine neuen Werte, oder er und alle anderen Sensoren desselben Geräts haben so lange nichts gemeldet. Bleibt nur der Zählerstand gleich, zum Beispiel die Einspeisung bei trübem Wetter, gibt es keinen Hinweis, solange das Gerät sonst Werte liefert. Hat der Sensor kein Gerät oder keine weiteren Sensoren (z. B. ein Template-Sensor), lässt sich das nicht unterscheiden, dann kann der Hinweis auch bei einem ruhenden Zähler erscheinen. Importierst du die Statistik selbst (z. B. mit `recorder.import_statistics`), kann die Entität ruhig auf „nicht verfügbar“ stehen, solange der Import läuft. Meist ist das Gerät offline (Wechselrichter, WLAN-Steckdose, Impulszähler). Solange fehlen Verbrauch und Kosten für diese Zeit. Der Hinweis verschwindet, sobald wieder Werte kommen.

:::

::: details Warum weichen die Kosten von meiner Jahresrechnung ab?

Die Integration rechnet mit dem, was Home Assistant gemessen hat, und mit den Preisen aus dem Vertrag. Abweichungen entstehen durch fehlende Messwerte (Zähler offline), einen Zähler, der etwas anders misst als der des Netzbetreibers, oder beim Gas durch einen anderen Brennwert. Für vergangene Jahre lässt sich der echte Wert aus der Rechnung als **Ist-Wert** eintragen, er hat dann Vorrang.

:::

::: details Wie wird ein Anbieterwechsel mitten im Monat gerechnet?

Welcher Vertrag gilt, entscheidet die Integration tagesgenau: Beginnt der neue Vertrag am 17., gilt ab dem 17. sein Preis. Der Verbrauch kommt aber monatsweise aus der Statistik und wird im Monat gleichmäßig auf die Tage verteilt. Im Dezember bekommt also jeder Tag 1/31 des Dezember-Verbrauchs, auch wenn du an einzelnen Tagen mehr verbraucht hast. Der Grundpreis wird je Tag anteilig gerechnet.

:::

::: details Was passiert mit Zeiten ohne Vertrag?

Tage ohne eingetragenen Vertrag kosten in der Rechnung 0 €. Ihr Verbrauch zählt trotzdem mit, dadurch fällt der Effektivpreis des Jahres zu niedrig aus. Die Zahl dieser Tage steht im Attribut `tage_ohne_vertrag` des Sensors „… Kosten Jahr bisher“. Einen dynamischen Tarif trägst du mit seinem [Preissensor](dashboard#dynamischer-tarif) ein. Fehlen dir für diese Zeit die Stundenpreise, nimm ersatzweise einen Vertrag mit deinem Durchschnittspreis. Das ist nicht exakt, reicht aber für den Jahresvergleich.

:::

::: details Ich bekomme keine Benachrichtigungen.

Unter **Konfigurieren → Benachrichtigungen** prüfen, ob ein Gerät gewählt und der Hinweis angekreuzt ist. Hinweise kommen nur an dem Tag, an dem sie fällig sind, immer um 9 Uhr. Für „Kündigungsfrist naht“ muss beim Vertrag die Kündigungsfrist eingetragen sein.

:::

::: details Wie ändere ich einen Vertrag oder Angaben aus der Einrichtung?

Verträge über den Knopf **Vertrag eintragen / ändern**: Jahr und Sparte wählen, das Formular füllt sich mit den gespeicherten Werten. Angaben aus der Einrichtung (Zähler, PV-Investition, EEG-Vergütung usw.) unter **Einstellungen → Geräte & Dienste → Energie-Auswertung → Konfigurieren**. Details unter [Verträge ändern](./dashboard#vertrage-andern).

:::

::: details Das Dashboard „Energie-Auswertung“ fehlt in der Auswahl.

Meist hat der Browser nach der Installation oder einem Update noch das alte Frontend im Cache. Seite einmal ohne Cache neu laden (Strg+Shift+R bzw. Cmd+Shift+R). Hilft das nicht, das Dashboard wie unter [Dashboard](./dashboard) beschrieben über den Rohkonfigurationseditor anlegen.

:::

::: details Wie erfasse ich ein Balkonkraftwerk ohne Einspeisevergütung?

Als **PV** einrichten: Erzeugungszähler ist der kWh-Zähler des Wechselrichters oder der Steckdose (z. B. Shelly), Einspeise-Zähler der 2.8.0-Wert des Zweirichtungszählers. EEG-Vergütung leer lassen, Anschaffungskosten als Investition eintragen. Die Integration bewertet den Eigenverbrauch (Erzeugung − Einspeisung) mit dem Arbeitspreis deines Stromvertrags und rechnet daraus Ersparnis und Amortisation. Details unter [Einrichtung](./einrichtung).

:::

::: details Meine Wärmepumpe hängt in Kaskade (WP-Zähler vor dem Hausstromzähler). Geht das?

Ja, mit Lesekopf an beiden Zählern. Bei der Kaskade misst der vordere Zähler (WP-Zähler) alles, der Hausstromzähler dahinter nur den Haushalt. Die Wärmepumpe ergibt sich als Differenz.

- **Strom → Netzbezug:** Bezug vom Hausstromzähler
- **Strom → Einspeisung:** Einspeisung vom vorderen Zähler (was wirklich ins Netz geht)
- **Wärmepumpe → Eigener Zähler:** ein Template-Sensor (kWh, Geräteklasse Energie, Zustandsklasse „Gesamt steigend“) mit der Differenz:

```jinja
{{ states('sensor.vorne_bezug')|float(0) - states('sensor.haus_bezug')|float(0)
   + states('sensor.haus_einspeisung')|float(0) - states('sensor.vorne_einspeisung')|float(0) }}
```

Die Einspeise-Werte braucht es, wenn die PV hinter dem Hausstromzähler hängt: PV-Überschuss aus dem Haus geht zuerst in die Wärmepumpe, bevor er ins Netz fließt. Liefert der Hausstromzähler keine Einspeisung, die beiden Einspeise-Werte weglassen; die Wärmepumpe fällt dann etwas zu hoch aus, wenn PV-Strom in sie fließt.

:::

::: details Brauche ich Paperless?

Nein. Verträge, Boni und Ist-Werte lassen sich auch über die Formulare im Dashboard eintragen. Paperless spart nur das Abtippen.

:::

## Was nicht unterstützt wird

- Öl (Lieferungen statt Vertrag), Fernwärme, Holz/Pellets
- HT/NT-Zähler, Wasser
- Mehrere Zähler pro Sparte (z. B. zwei Gaszähler)
- Oberfläche in anderen Sprachen als Deutsch und Englisch

## Fehler melden

Bitte als Issue auf <https://github.com/slgfire/ha-energie-auswertung/issues>, mit Home-Assistant-Version, Integrationsversion und relevanten Log-Zeilen. Diagnose-Download über das Geräte-&-Dienste-Menü der Integration anhängen. Er enthält keine Tokens oder Zählernummern. Bitte trotzdem kurz prüfen, bevor du ihn öffentlich postest.
