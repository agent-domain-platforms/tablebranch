# Compare a delivery log exported as CSV

Use this example when a returning or new participant needs a correction and the GM tracks deliveries in a spreadsheet. Compare the sheet to a specific team and session saved in Tablebranch before deciding what needs human follow-up.

## Run the fictional example

Open a source checkout with the example files and use Python 3.12+ with Tablebranch 0.2.0a1 installed. The example also supports 0.1.0a1. A local release wheel can be installed with `python -m pip install --no-index --no-deps PATH_TO_WHEEL`. Run these commands from the checkout root. The demo needs a new directory.

```sh
tablebranch demo fog-harbor
python examples/compare_delivery_csv.py --db fog-harbor/campaign.sqlite --team heron --session 5 --csv examples/delivery-log.csv
```

The bundled CSV is synthetic. Its first data row matches an unconfirmed observation for the returning participant. A later row independently matches a confirmed delivery to the same participant. The newcomer’s confirmed delivery and both recipients’ recorded correction appear in separate rows. For example, the returning participant’s correction is reported as:

```json
{"line":7,"result":"matched","ledger_status":"corrected","recipient":"recipient-01","corrects_line":5}
```

A failed scope example uses the same file with `--session 4`. The program returns exit code 1, flags the sheet’s session 5 rows and does not accept them as evidence for session 4.

## Prepare a local CSV

Export the sheet as UTF-8 comma-separated values. Use these exact headers in any order, one row per recorded event ID and recipient ID.

| Column | Value |
| --- | --- |
| `team` | The Tablebranch team ID selected with `--team`. |
| `session` | The session number selected with `--session`. |
| `event_id` | The stored disclosure, correction or unconfirmed event ID from the GM view. |
| `recipient` | An existing participant ID for that team. |
| `status` | `delivered`, `corrected`, or `unconfirmed`. |

Use IDs from the GM view. For current participants, `gm-brief` lists individual delivery and correction records. `inspect` includes historical events. Keep names, email addresses, handout text, URLs, notes and other columns out of the CSV.

A report refers to the original CSV by physical line number, beginning with the header at line 1. Recipient labels are local to that report. Match a label to the recipient via the input row. If a correction’s original delivery also has a unique matching CSV row for that person in the selected session, `corrects_line` points to it. A null line means the original lacks a matching row in this comparison. For ledger observations without a matched sheet row, the report gives only a per-recipient count by stored status.

- **Exit 0** · Every sheet row agrees with its recipient’s stored event, and every comparable ledger observation has a match. An agreed `unconfirmed` row still describes an unconfirmed observation.
- **Exit 1** · GM review needed. Examples include missing evidence, an unknown recipient, a row for another team or session, duplicate or conflicting rows, or a ledger observation without a matching sheet row.
- **Exit 2** · Invalid input or the project could not be read. Examples include missing or extra headers, invalid UTF-8, a missing database, or an unknown selected team or session.

The comparison uses the recorded event ID, recipient and session. Permission to receive a handout, a sheet checkbox, and a later independent disclosure do not establish that an earlier unconfirmed event occurred. It reports what the GM recorded. The script opens the original database in read-only mode and runs the SDK against a disposable local copy. Treat the report, CSV, project database and temporary storage as GM-only. The script does not emit IDs, display names, messages, handout text, input paths or GM notes.

This is a repository example for an existing release. It works with a local CSV export from a spreadsheet, including Google Sheets. It has no Sheets API, spreadsheet authentication, live sync, workbook parsing, participant delivery, or update to either input. It does not read arbitrary worksheet columns, infer identities, recompute formulas, or verify external delivery.
