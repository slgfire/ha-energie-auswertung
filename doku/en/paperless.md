# Paperless-ngx (optional)

Instead of entering contracts by hand you can keep the tariff documents in Paperless. The integration reads them once a day and on demand (`paperless_sync`).

1. Enter URL and API token in the options.
2. Run the action **Create Paperless fields** (`paperless_felder_anlegen`). It creates the fields and adds missing options of the energy type field.
3. Fill in the fields on your documents.

## Create an API token in Paperless

1. In Paperless click your user at the top right → **My profile**.
2. Next to **API auth token** click the arrow icon (generate token) and copy the token.
3. In Home Assistant open the integration → **Configure → Paperless**, enter the Paperless address as you open it in the browser (e.g. `http://paperless.local:8000`, without `/api`) and paste the token.

If the token becomes invalid later (e.g. regenerated), Home Assistant shows “Reauthentication required” under **Settings → Devices & services**. Enter the new token there and you are done.

The user needs read access to the energy documents. For **Create Paperless fields** it must also be allowed to create custom fields, and to write manual entries back it must be allowed to edit documents. No tag is needed: the integration recognises its documents by the `Energie: ` fields.

## Example: add a new contract

1. Upload the contract confirmation as PDF to Paperless.
2. Open the document → **Custom fields** → add and fill in one after another:
   - `Energie: Sparte` = Strom
   - `Energie: Anbieter` = supplier name, `Energie: Tarif` = tariff name
   - `Energie: Gültig ab` = 2027-01-01, `Energie: Gültig bis` = 2027-12-31
   - `Energie: Arbeitspreis ct/kWh` = 28.5, `Energie: Grundpreis €/Monat` = 12.90
   - optional: instalment, bonus, cancel by, estimated consumption
3. Save.
4. In the dashboard under **Contracts & documents** tap **Load tariffs from Paperless** (or wait for the next daily sync). The contract appears in the timeline. Tapping “Contract” opens the document in Paperless.

Do the same for the final bill later: upload the PDF and fill in `Sparte`, `Gültig bis`, `Verbrauch kWh` and `Kosten effektiv €` (or `Kosten vor Bonus €`). For that year the integration then uses the actual cost instead of the estimate.

If the **Load tariffs from Paperless** tile shows “incomplete”, a document is missing a required field (see tables below).

All fields carry the prefix **`Energie: `** (e.g. `Energie: Anbieter`). Field names and the options of `Sparte` are German and must stay as they are:

| Field | Type | Meaning |
| --- | --- | --- |
| Sparte | Select | Strom (electricity), Gas, PV, Wärmepumpe (heat pump) |
| Anbieter, Tarif | Text | Supplier and tariff name |
| Gültig ab, Gültig bis | Date | Contract term (valid from / until) |
| Arbeitspreis ct/kWh | Number | Unit price per kWh |
| Grundpreis €/Monat | Number | Monthly standing charge |
| Abschlag €/Monat | Number | Monthly instalment |
| Bonus € | Number | Promised bonus |
| Verbrauch kWh | Integer | Estimated annual consumption (contract) or actual consumption (bill) |
| Kündigungsfrist | Text | Notice period, e.g. “4 Wochen” |
| Kündigen bis | Date | Latest cancellation date |
| Gekündigt | Yes/No | Contract has been cancelled |
| Bonus ausgezahlt €, Bonus ausgezahlt am | Number, date | Bonus received and when |
| Kosten vor Bonus €, Kosten effektiv € | Number | Values of the final bill (before bonus / effective) |
| MaLo-ID, Zählernummer | Text | Identification (redacted in diagnostics) |
| Vergütung € | Number | Feed-in tariff payment (PV statement) |

Which fields are required depends on the document type:

| Document type | Recognised by | Required fields |
| --- | --- | --- |
| Contract | neither a cost field nor energy type PV | Sparte, Gültig ab, Gültig bis, Arbeitspreis ct/kWh, Grundpreis €/Monat |
| Bill (final bill) | Kosten effektiv € or Kosten vor Bonus € filled in | Sparte, Gültig bis, Verbrauch kWh, Kosten effektiv € **or** Kosten vor Bonus € |
| Feed-in statement | Sparte PV | Sparte (PV), Gültig bis, Verbrauch kWh (fed in), Vergütung € |

Documents with a missing required field or an invalid value are skipped during the sync. They are listed with ID, title and missing fields in the attribute `unvollstaendig` of the **Paperless sync** sensor (Developer tools → States). The state of this sensor is the time of the last successful sync; the attributes `ok` and `fehler` show whether the last run worked.

If a document is deleted in Paperless or its energy fields are cleared, the next sync removes the link; the record stays in the internal storage and can then be edited by hand.

**Rule “Paperless wins”:** if a contract has a Paperless document, Paperless is authoritative. Manual entries on such a contract are written back to Paperless so the next sync does not overwrite them. Values that come from Paperless cannot be changed in the internal storage. Without a document the internal storage applies. If Paperless is not (or no longer) configured, changes are only stored locally. If fetching fails, the stored data stays unchanged and a repair notice appears.

**Meter number and MaLo ID** usually stay the same when you switch providers. If a contract document lacks them, the sync takes the value from Home Assistant or from the previous contract of the same energy type and adds it to the Paperless document. This keeps Paperless complete. If the document has a value, that value wins. If adding it fails (e.g. no edit permission), a warning is logged, the sync still succeeds and tries again next time.

The token is stored in the config entry and never logged. Token, URL, MaLo ID and meter number are redacted in diagnostics downloads.
