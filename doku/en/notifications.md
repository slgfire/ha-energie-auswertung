# Notifications & automations

Every morning at 9 am the integration checks whether a reminder is due and sends it to the selected devices. Which reminders you get is selected in the **Notifications** step:

| Reminder | When |
|---|---|
| Notice deadline approaching | 6 weeks and 7 days before the notice deadline of every contract not yet cancelled |
| Look for a new contract / compare contracts | either **X weeks before the notice deadline** (per contract, default 8 weeks) or on a **fixed day of the year** |
| Bonus still missing | on the 1st of every month while a due bonus has not been marked as paid out |
| Check instalment | on the 15th (March to December) if the yearly projection of an energy type deviates more than 10 % from the estimate in the contract |

The texts follow the Home Assistant language (German or English). No automations of your own are needed. If you want other times, select no device and build automations on the sensors (e.g. attribute `tage` of “Next cancellation”).

## Example automations

The entity IDs below are those of an English installation. Yours are listed on the integration's device page.

**Yearly electricity costs getting out of hand:**

```yaml
alias: "Electricity: yearly forecast over budget"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_electricity_costs_year_forecast
    above: 1200
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: "⚡ Electricity over budget"
      message: "Forecast: {{ states('sensor.energie_auswertung_electricity_costs_year_forecast') }} €"
```

**Own reminder 30 days before the next notice deadline** (in addition to the built-in 6 weeks and 7 days):

```yaml
alias: "Notice deadline in 30 days"
triggers:
  - trigger: numeric_state
    entity_id: sensor.energie_auswertung_next_cancellation
    attribute: tage
    below: 31
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: "📅 Notice deadline"
      message: "{{ state_attr('sensor.energie_auswertung_next_cancellation', 'tage') }} days left until {{ states('sensor.energie_auswertung_next_cancellation') }}."
```
