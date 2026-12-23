# Campaign operations

The expansion uses the same `Project.run` and JSON CLI operation names. The GM keeps the SQLite database and all outputs from these commands private.

| Work | Operations |
| --- | --- |
| Maintain NPCs, factions, places, events and links | `world-update`, `world-view` |
| Rehearse a chosen route and commit it after GM confirmation | `simulate`, `apply-simulation` |
| Poll selected team activity and track rulings | `session-feed`, `ruling` |
| Exchange selected Foundry journal text | `journal-import`, `journal-export` |
| Generate a self-contained local GM dashboard | `visualize` |

The installed [integrated example](../examples/expanded-campaign.md) runs as `tablebranch campaign-demo DIRECTORY`. Invoke individual commands as `tablebranch --db campaign.sqlite OP payload.json`, or call `Project("campaign.sqlite").run(OP, **payload)`. The inputs below are JSON keys. Mutations need a unique `request`, `team`, integer `expected` team revision, and `confirmation: "gm"`. Obtain the current revision from `inspect`. An exact request retry returns the stored result. Reusing a request with changed input or submitting against a stale revision fails.

## World and branch changes

- `world-update` takes `evidence` and `changes`. Each change is an `id`, `collection` (entities or relations), `action` (put or remove), and a `value` for put. Entities have `kind` (npc, faction, place or event), `label`, and optional `note`. Relations use `from`, `to`, `label`, and an optional note. A batch may remove a node alongside its edges. Missing endpoints, repeated edits to one ID, and changing an entity kind fail atomically. `world-view` takes the team and returns the current graph and its dated feed/history references.
- `simulate` takes the team and ordered `steps`. Each step has a declared `route`, optional issue `holder`, optional `requires_flags` and `set_flags` (boolean maps). It applies the existing item, knowledge, time and all/any requirements on an isolated state. Later steps see the previous selected effects. It returns the result after each completed step plus the failed step for disconnections, conflicting flags, blocked or unknown conditions, or a repeated state. A partial path can be valid even if it does not end at the goal.
- `apply-simulation` takes the same steps, returned `verification`, short operation `id`, and GM `evidence`. It rechecks the selection, records only those events and their flag changes atomically, and returns the new basis. Explicit selection covers declarative effects, with no dice execution, probabilistic forecast, or autonomous GM.

## Session activity and rulings

- `session-feed` takes `team`, optional `limit` (1–200) and prior `cursor` as `after`. Save the returned cursor only after consuming its entries. Continue polling with the same cursor if delivery of the response is uncertain. The cursor is scoped to the selected team and one database. Existing 0.1.0a1 events appear at the start as legacy entries with unknown recording time. New activity records exact order, current session and UTC time. This is local polling.
- `ruling` takes a team-local `id`, `action` (request, result or correction), `text`, and `evidence` for results and corrections. `advance` keeps the ruling history. The next session's `gm-brief` shows current rulings, including pending requests.
- `visualize` takes `team` and `confirmation: "gm"`. Use `--output campaign.html` for a new local HTML file. The response carries `html` when no output path is given. Views are team-local and GM-only, with no scripts or external assets.

## Foundry journal text

`journal-import` takes `id`, a `document` object taken from Foundry Export Data, and `pages` as unique, zero-based indexes. It stores only the explicitly selected text pages. The page must be type text, with `text.format: 1` and nonempty `text.content`. The importer discards Foundry IDs, ownership, flags and unrelated metadata. It accepts a restricted set of simple text tags and converts them to plain text. Attributes, media and non-text pages, secret sections, document references and inline rolls are rejected for selected pages. Other pages are counted as omitted. Reimporting identical selected text under the same ID is a no-op; changed text requires a new ID and GM review.

`journal-export` takes `team` and `confirmation: "gm"`, plus either `id` and `pages` of an imported journal, or `title` and `records` selecting real `rulings` and eligible `events` by ID. It emits a JournalEntry object with stable page IDs, escaped paragraph content, no active markup or carried permissions, and default ownership 0. `--output journal.json` writes that object alone to a new local file. Check permissions on the destination world after importing. Disclosure snapshots and player permissions remain in Tablebranch. Spreadsheet comparison still uses the independent [delivery CSV workflow](compare-delivery-csv.md).

The exchange follows Foundry's world document JSON interface and HTML page format. Runtime host behavior and third-party VTT formats are unverified. [Foundry v13 document import/export](https://foundryvtt.com/api/v13/classes/foundry.ClientDocument.html) · [Foundry v13 JournalEntry](https://foundryvtt.com/api/v13/classes/foundry.documents.JournalEntry.html) · [Foundry HTML page format](https://foundryvtt.com/api/v13/variables/CONST.JOURNAL_ENTRY_PAGE_FORMATS.html)
