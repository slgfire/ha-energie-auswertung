# Installation

## Requirements

- Home Assistant **2026.12** or newer
- Marketplace (HACS) with the frontend cards **ApexCharts-Card** (`apexcharts-card`) and **Mushroom**, both added as dashboard resources. If they are missing, the integration shows “Dashboard cards missing” under Settings → Repairs.
- Meters with **long-term statistics**: the sensor needs `state_class` `total` or `total_increasing` and an energy (kWh, Wh, MWh) or gas unit (m³, kWh). Without statistics it cannot be selected in the setup.
- Optional: Paperless-ngx with an API token


## Installation

1. In Home Assistant open **Settings → Marketplace**.
2. Top right menu (three dots) → **Add from link**.
3. Enter the repository URL `https://github.com/slgfire/ha-energie-auswertung` and choose type **Integration**.
4. Download “Energie-Auswertung” and restart Home Assistant.

## Removal

1. **Settings → Devices & services → Energie-Auswertung** → menu (three dots) → **Delete**. This removes sensors, device and repair issues. The contracts and actual values you entered are deleted as well.
2. Delete the “Energiekosten” dashboard under **Settings → Dashboards** if you created it.
3. To remove the integration completely: in the **Marketplace** open Energie-Auswertung → **Remove**, then restart Home Assistant.

Paperless is not touched. The `Energie: ` fields on your documents stay and can be deleted there.
