# Local operations

The database is for the GM. The SDK and CLI apply the same checks. In CLI examples, `tablebranch --db campaign.sqlite OP input.json` reads the JSON fields below. In Python, execute `project.run(OP, **payload)`. Initialize with `tablebranch --db campaign.sqlite init` or `Project.create("campaign.sqlite")`. Use IDs beginning with a lowercase ASCII letter followed by letters, digits, underscores or hyphens.

All mutations and artifact creation take a stable `request` ID. Use a new ID for new inputs. For operations using `expected`, take the integer team revision from `inspect.basis.revision`. CLI output is GM data, including errors and previews. Recipient directories are the only player-facing output surface.

## Import and prepare

| Operation | Payload (besides request) |
| --- | --- |
| `import` | `adventure`, `version`, `source`. Explicit `manuscript_file` may supply UTF-8 text instead of `source.manuscript`. Existing versions are immutable. |
| `create-team` | `team`, `label`, `adventure`, `version`, `players` (ID → display name). Optional `session`, `attendance` (player IDs), `characters` (player ID → character ID), `permissions` (material ID → player IDs), `absence` (unknown or unavailable). |
| `draft-note` | `team`, `draft`, one of `text` or `note_file`. Recognizes Team/팀/チーム, Present/참석/出席, Absent/결석/欠席, Session/회차/回, followed by a colon. Rest is returned with source lines; unrelated prose stays unconfirmed. |
| `review-note` | `team`, `draft`, `attendance`, `evidence_lines` (strings like `["3"]`). Use the line cited by the draft. Resolve contradictory scope or roster at its source. |
| `configure` | `team`, `expected`, changes among `attendance`, `players`, `characters`, `permissions`, `absence`, `absence_allowed`, `time`, `flags`, `unknown_items`, `unknown_facts`. Give explicit permission for eligible absent items; possession stays with the recorded owner. |
| `inspect`, `list` | `team` for inspect; no fields for list. |
| `gm-brief` | `team`. GM-only route options, questions, current candidate status, recent events, and allowance, timing, delivery and corrections for today’s participants. Use this in place of the full `inspect` state during a session. |
| `propose` | `team`, `expected`, `candidate`, `plan`, optional `asset_root`. Compare current and proposed paths in the report. An empty route overlay can represent a no-change or materials-only proposal. |
| `compare` | `team`, `candidate`. GM-only three-way comparison of the candidate’s base, current prepared value, and proposed value. Lists changed scope, source-line evidence, and conflicting fields. |
| `approve` | `team`, `candidate`, `confirmation: "gm"`, optional `asset_root`. Requires GM’s explicit decision on the preview. |
| `commit` | `team`, `candidate`, `approval` returned by approve, optional `asset_root`. Records preparation only. |
| `rollback` | `team`, `candidate`, `expected`. Discard an uncommitted candidate or withdraw the most recent current-session preparation. Reapprove output separately; actual events and received disclosures are preserved. |

The installed `demo.json` contains examples of `source`, `notes` and `plan`; retrieve it with `importlib.resources.files("tablebranch").joinpath("demo.json")`. A source has title, manuscript, keyed scene and character/item/fact catalogs, routes, start/goal scene IDs, handouts and explicit secret terms. Optional evidence maps object IDs to 1-based manuscript lines. Assets map IDs to `{"filename":"id.txt","sha256":"…","share":true}`. A plan has `routes`, `prepare` (material ID → player ID list), and `note`. Optional `scenes`, `materials`, and `grants` add local preparation; newly drafted material requires an explicit grant entry for GM review. Common material still needs explicit recipients. Player file titles and bodies are plain text, with conservative rejection of link markup and undeclared metadata.

A route requires `from`, `to`, and `title`. Optional keys include `items`, `facts`, `all`, `any`, `choice`, `uncertain`, `issue`, and `expires`. Conditions are single-key objects such as `{"item":"key"}`, `{"fact":"witness"}`, `{"flag":"bell"}`, and `{"before":1380}`. Time uses nonnegative minutes on a GM-defined campaign timeline; `null` means unknown. Facts in path conditions refer to attending characters. Undeclared flags are unknown. The analysis classifies possible, conditional, unknown and blocked. “Blocked” applies only to declared routes.

## Publish locally, record and resume

| Operation | Payload (besides request) |
| --- | --- |
| `export` | `team`, `expected`, `audience` (common or individual player ID), `stage` (ready or delivered), `directory` (new neutral folder), optional `asset_root`. Ready reads the currently approved preparation, rechecks declared assets, and hides unopened scenes. Delivered reads recorded snapshots; current policy can narrow the exported subset. |
| `verify` | `artifact` (original export request ID), `directory` (may be a local copy), optional `asset_root`. Byte and entry comparison are independent of present validity. Use the returned status to distinguish current, historical or assets that could not be rechecked. |
| `record` | `team`, `expected`, `id` (event ID), `confirmation: "gm"`, `evidence` (GM source note or citation), and `event` (see below). |
| `advance` | `team`, `expected`, `confirmation: "gm"`. Preserves facts and events, refreshes attendance, clock and per-session preparation. |

A handout can specify an opening `scene`. Arriving and issuing a permit are separate actual events. Records use one of these shapes:

```json
{"type":"possess","item":"key","holder":"seoa-character"}
{"type":"transfer","item":"key","from":"seoa-character","holder":"doyun-character"}
{"type":"move","route":"walk"}
{"type":"issue","route":"issue","holder":"mina-character"}
{"type":"knowledge","character":"mina-character","fact":"witness"}
{"type":"choice","note":"The group left the counter without requesting a pass."}
{"type":"unconfirmed","material":"recap","recipients":["seoa"],"reason":"GM cannot confirm delivery"}
{"type":"reveal","material":"recap","recipients":["seoa"]}
{"type":"correction","corrects":"old-note","material":"updated","recipients":["seoa"]}
{"type":"correction","corrects":"old-event","note":"GM corrected the historical record."}
```

Each line is a separate JSON object. Correction notes retain the old event and add GM context; a corrected disclosure replaces the displayed message only for its confirmed recipients. Knowledge entries and disclosure entries are distinct. All audience selection, transmission and confirmation of real people’s actions remain GM responsibilities.

An optional event citation such as `"citation":{"draft":"play-notes","line":"4"}` links a GM-confirmed event to a retained note line from the same team and session. Intake creates the reviewable line and event recording copies its cited text. The same link is visible in the SDK and CLI GM brief.

## Reuse and local GM handoff

- `fork`: input `from_team`, new `team`, `label`, `players`, optional `attendance`, `characters`, `routes` (selected prepared route IDs). This uses the same adventure and revision, starts without old state, and can return a route-only proposal.
- `revise`: input `team`, `expected`, proposed `version`, and `routes` (selected prepared route IDs). Returns a source candidate, with neutral route/scene titles and no team handouts or events. Review and explicitly import it as a new revision.
- `adopt`: input `team`, `expected`, and `version`. Update one team’s revision. Obtain new approval before exporting ready materials.
- `handoff`: input `adventure`, `version`, selected `assets` IDs, optional `asset_root`, `directory`, `confirmation: "gm"`. Packages source and eligible selected text assets only, with a SHA-256 manifest. The source includes GM content and needs the GM’s authorization.
- `verify-handoff`: input `artifact` and `directory` for a known artifact. `tablebranch verify-portable DIR` rereads a handoff on another machine without the originating project. Check provenance independently. To import, supply the resulting `source` object to `import` with the recipients’ chosen adventure/revision IDs.
