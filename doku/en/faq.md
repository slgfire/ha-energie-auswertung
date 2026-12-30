# FAQ

::: details “Spurious jump detected” shows up under Repairs. What does it mean?

A total meter briefly dropped, usually to 0, and then returned to its previous reading. This happens e.g. when an inverter restarts. Home Assistant treats this as a new meter and counts the whole meter reading a second time.

- **Energie-Auswertung** detects this and removes such jumps. Its values are correct.
- The **HA energy dashboard**, however, counts the jump, so it shows e.g. one day with 3,000 kWh.

The fix is a filtered meter that only accepts rising values. Add this to `configuration.yaml` (or an included file under `template:`), replace `sensor.my_meter_total` with your meter and restart Home Assistant:

```yaml
template:
  - triggers:
      - trigger: state
        entity_id: sensor.my_meter_total
      - trigger: homeassistant
        event: start
    conditions:
      - condition: template
        value_template: "{{ states('sensor.my_meter_total') | float(0) > 0 }}"
    sensor:
      - name: My meter filtered
        unique_id: my_meter_filtered
        unit_of_measurement: kWh
        device_class: energy
        state_class: total_increasing
        state: >
          {% set new = states('sensor.my_meter_total') | float(0) %}
          {% set old = this.state | float(0) %}
          {% if old == 0 %}{{ new }}
          {% elif new > old and new - old < 100 %}{{ new }}
          {% else %}{{ old }}{% endif %}
```

Then use the filtered sensor in the HA energy dashboard instead of the original. Jumps already in the statistics can be corrected under **Developer tools → Statistics** (icon “Adjust sum”). The notice disappears by itself once there has been no jump for 7 days.

:::

::: details “Meter is not reporting”: what is broken?

The meter is unavailable and its statistics have had no new values for more than 3 days, or it and all other sensors of the same device have reported nothing for that long. If only the reading stays the same, for example grid export in dull weather, there is no notice as long as the device delivers other values. If the sensor has no device or no sibling sensors (e.g. a template sensor), the two cases cannot be told apart, so the notice can also appear for an idle meter. If you import the statistics yourself (e.g. with `recorder.import_statistics`), the entity may be unavailable as long as the import keeps running. Usually the device is offline (inverter, Wi-Fi plug, pulse counter). Consumption and cost for that time are missing. The notice disappears as soon as values arrive again.

:::

::: details Why does the cost differ from my annual bill?

The integration uses what Home Assistant measured and the prices from the contract. Differences come from missing readings (meter offline), a meter that measures slightly differently from the grid operator's meter, or, for gas, a different calorific value. For past years you can enter the real values from the bill as **actual values**; they then take precedence.

:::

::: details How is a provider change in the middle of a month calculated?

Which contract applies is decided per day: if the new contract starts on the 17th, its price applies from the 17th. Consumption, however, comes from the statistics per month and is spread evenly over the days of that month. In December each day gets 1/31 of the December consumption, even if you used more on some days. The base fee is prorated per day.

:::

::: details What happens to periods without a contract?

Days without a contract cost 0 € in the calculation. Their consumption is still counted, so the effective price of that year comes out too low. The number of such days is in the attribute `tage_ohne_vertrag` of the sensor “… costs year to date”. Enter a dynamic tariff with its [price sensor](dashboard#dynamic-tariff). If you have no hourly prices for that time, enter a contract with your average price instead. That is not exact but good enough for comparing years.

:::

::: details I don't get any notifications.

Under **Configure → Notifications** check that a device is selected and the reminder is ticked. Reminders only arrive on the day they are due, always at 9 am. For “Notice deadline approaching” the contract needs a cancel-by date.

:::

::: details How do I change a contract or a setting from the setup?

Contracts via the **Enter / edit contract** button: choose year and energy type, the form fills in the stored values. Settings from the setup (meters, PV investment, EEG tariff etc.) under **Settings → Devices & services → Energie-Auswertung → Configure**. Details under [Edit contracts](./dashboard#edit-contracts).

:::

::: details The “Energie-Auswertung” dashboard is missing from the list.

Usually the browser still has the old frontend cached after installing or updating. Reload the page once without cache (Ctrl+Shift+R or Cmd+Shift+R). If that does not help, create the dashboard via the raw configuration editor as described under [Dashboard](./dashboard).

:::

::: details How do I add a balcony solar system without feed-in payment?

Set it up as **PV**: the generation meter is the kWh counter of the inverter or smart plug (e.g. Shelly), the grid export meter is the 2.8.0 value of the bidirectional meter. Leave the feed-in tariff empty and enter the purchase price as investment. The integration values self-consumption (generation − feed-in) at the energy price of your electricity contract and calculates savings and payback from it. Details under [Setup](./setup).

:::

::: details My heat pump is wired in cascade (heat pump meter before the household meter). Does that work?

Yes, with a reader on both meters. In a cascade the front meter (heat pump meter) measures everything, the household meter behind it only the household. The heat pump is the difference.

- **Electricity → grid import:** import of the household meter
- **Electricity → grid export:** export of the front meter (what actually goes to the grid)
- **Heat pump → Dedicated meter:** a template sensor (kWh, device class Energy, state class "Total increasing") with the difference:

```jinja
{{ states('sensor.front_import')|float(0) - states('sensor.house_import')|float(0)
   + states('sensor.house_export')|float(0) - states('sensor.front_export')|float(0) }}
```

The export values are needed if the PV is behind the household meter: PV surplus from the house goes into the heat pump first before reaching the grid. If the household meter has no export register, leave out both export values; the heat pump then comes out slightly too high when PV power flows into it.

:::

::: details Do I need Paperless?

No. Contracts, bonuses and actual values can also be entered via the forms in the dashboard. Paperless just saves typing.

:::

## Not supported

- Heating oil (deliveries instead of a contract), district heating, wood/pellets
- Dual-rate (HT/NT) meters, water
- Several meters per energy type (e.g. two gas meters)
- UI languages other than German and English

## Report a bug

Please open an issue at <https://github.com/slgfire/ha-energie-auswertung/issues> with Home Assistant version, integration version and relevant log lines. Attach the diagnostics download from the integration's menu under Devices & services. It contains no tokens or meter numbers, but please check it briefly before posting it publicly.
