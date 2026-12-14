# Installation

## Voraussetzungen

- Home Assistant **2026.12** oder neuer
- Marketplace (HACS) mit den Frontend-Karten **ApexCharts-Card** (`apexcharts-card`) und **Mushroom**, beide als Dashboard-Ressource eingebunden. Fehlen sie, zeigt die Integration unter Einstellungen → Reparaturen den Hinweis „Dashboard-Karten fehlen“.
- Zähler mit **Langzeitstatistik**: Der Sensor braucht `state_class` `total` oder `total_increasing` und eine Energie- (kWh, Wh, MWh) oder Gas-Einheit (m³, kWh). Ohne Statistik lässt er sich im Assistenten nicht wählen.
- Optional: Paperless-ngx mit API-Token


## Installation

1. In Home Assistant: **Einstellungen → Marketplace** öffnen.
2. Oben rechts das Menü (drei Punkte) → **Aus Link hinzufügen**.
3. Die Repo-URL `https://github.com/slgfire/ha-energie-auswertung` eintragen und Typ **Integration** wählen.
4. „Energie-Auswertung“ herunterladen und Home Assistant neu starten.

## Entfernen

1. **Einstellungen → Geräte & Dienste → Energie-Auswertung** → Menü (drei Punkte) → **Löschen**. Damit verschwinden Sensoren, Gerät und Reparatur-Hinweise. Die eingetragenen Verträge und Ist-Werte werden ebenfalls gelöscht.
2. Das Dashboard „Energiekosten“ unter **Einstellungen → Dashboards** löschen, falls angelegt.
3. Wer die Integration ganz loswerden will: im **Marketplace** bei Energie-Auswertung → **Entfernen**, danach Home Assistant neu starten.

Paperless bleibt unberührt. Die `Energie: `-Felder an den Dokumenten bleiben stehen und können dort gelöscht werden.
