# Setup

1. **Settings → Devices & services → Add integration → Energie-Auswertung.**
2. **Energy types:** electricity is always included. Add PV, heat pump and gas as needed.
3. **Electricity:** grid import meter, optionally grid export meter.
4. **PV** (if selected): generation meter. Commissioning date, investment, credits received so far and feed-in tariff are optional and can be added later. **Credits so far** are income and refunds not covered by HA data, e.g. feed-in payments from years before Home Assistant recorded the meters, or a refund on the purchase price. Do not enter periods HA already has meter data for, or they count twice. Two more optional fields cover special cases:
   - **Self-consumption tariff:** only for German systems commissioned 2009 to early 2012 (§ 33(2) EEG 2009). Every self-consumed kWh (generation − feed-in) is paid, on top of the savings on grid power. Use exactly the generation meter the grid operator reads; if e.g. a balcony system is included, self-consumption comes out too high.
   - **Remunerated share (%):** for mixed systems, e.g. an EEG system plus balcony solar with a battery. The grid operator only pays for the share attributed to the EEG system. The percentage applies to feed-in and self-consumption payments; the savings stay in full. Empty means 100 %.
   - **Balcony solar without feed-in payment:** the generation meter is the kWh counter of the inverter or smart plug, the grid export meter (under electricity) is the 2.8.0 value of the bidirectional meter. Leave the feed-in tariff empty and enter the purchase price as investment. Feed-in then counts as 0 €. The savings are (generation − feed-in) × energy price of the electricity contract; the payback is based on that.

   Add up several generation meters (e.g. roof plus balcony) first: helper **Template → Template sensor**, unit kWh, device class Energy, state class "Total increasing", state template e.g.:

   ```jinja
   {{ states('sensor.pv_roof')|float(0) + states('sensor.pv_balcony')|float(0) }}
   ```

   Select that sensor here. Its statistics only start when the helper is created.
5. **Heat pump** (if selected): meter and type:
   - **Dedicated meter:** The heat pump has its own utility meter and its own tariff (heat pump electricity). It becomes a separate energy type with its own contracts and cost sensors.
   - **Sub-meter:** The heat pump runs on normal household electricity and is only measured additionally, e.g. with a Shelly in the supply line. It needs no contract of its own. The sensor **Heat pump share of electricity costs** shows its share: electricity costs × heat pump kWh ÷ total household consumption (grid import plus PV self-consumption).

   In both cases it must be an energy sensor (kWh) with long-term statistics, not a power sensor (W). For three-phase meters pick the total counter or add up the phases with a helper first.
6. **Gas** (if selected): gas meter, calorific value and correction factor (Zustandszahl) for converting m³ to kWh. The unit is detected from the statistics.
7. **Paperless** (optional): URL and API token. The connection is checked. Details under [Paperless-ngx](./paperless).
8. **Notifications** (optional): one or more devices, e.g. `mobile_app_my_phone` from the Home Assistant app. This step only appears if notify services exist. What is sent when is described under [Notifications](./notifications).

## Sensors

The integration creates a device **Energie-Auswertung**. Most sensors are active right away. Two exceptions:

- **“… current contract”** (provider and tariff as text) is disabled on new installations because the dashboard shows the contract anyway. Enable it on the device page if you need it.
- **Contracts, Yearly values, Paperless sync** are listed under **Diagnostic**. They carry the dashboard data in their attributes and are rarely useful on cards of your own.

## How often is data updated?

- **Costs, forecasts, prices:** every 15 minutes from the long-term statistics, and right after every entry via the forms or actions.
- **Paperless:** daily at 3:30 am and on demand (`paperless_sync`).
- **Notifications:** daily at 9 am.
- **Meter check:** at startup and hourly after that.
