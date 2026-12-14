# Benachrichtigungen & Automationen

Jeden Morgen um 9 Uhr prüft die Integration, ob ein Hinweis fällig ist, und schickt ihn an die gewählten Geräte. Welche Hinweise kommen, kreuzt man im Schritt **Benachrichtigungen** an:

| Hinweis | Wann |
|---|---|
| Kündigungsfrist naht | 6 Wochen und 7 Tage vor der Kündigungsfrist jedes nicht gekündigten Vertrags |
| Neuen Vertrag suchen / Verträge vergleichen | wahlweise **X Wochen vor der Kündigungsfrist** (je Vertrag, Standard 8 Wochen) oder an einem **festen Tag im Jahr** |
| Bonus fehlt noch | am 1. jedes Monats, solange ein fälliger Bonus nicht als ausgezahlt eingetragen ist |
| Abschlag prüfen | am 15. (März bis Dezember), wenn die Jahreshochrechnung einer Sparte mehr als 10 % von der Annahme im Vertrag abweicht |

Die Texte folgen der Sprache von Home Assistant (Deutsch oder Englisch). Eigene Automationen sind dafür nicht nötig. Wer andere Zeitpunkte will, wählt kein Gerät aus und baut sich Automationen auf die Sensoren (z. B. Attribut `tage` von „Nächste Kündigung“).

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
