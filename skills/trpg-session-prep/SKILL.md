---
name: trpg-session-prep
description: Prepare for an absent tabletop RPG player without changing the other party, rehearse a branch, compare delivery and correction records from a CSV, or transfer one Foundry journal text page offline.
license: MIT
---

# TRPG session prep

Use Tablebranch to review one team and session at a time. For a GM's existing campaign, work from the GM-selected local database, team ID and session number. The commands below use fictional data to check the workflow. Run each example in a separate empty working folder.

## Check the installed tool and inputs

Use the local Python 3.12+ environment with Tablebranch v0.2.0a1 already installed. `tablebranch` and `python` must come from that environment. Run `tablebranch capabilities` and check that it reports version `0.2.0a1`. If the environment lacks the pinned version, stop the example and tell the GM what is missing.

Use files from the pinned sources below. Verify the original bytes with `sha256sum FILE` or PowerShell `Get-FileHash FILE -Algorithm SHA256`. Hold if the digest differs or the source cannot be trusted. The wheel and CSV helper are separate artifacts.

| Source | Local name or location | SHA-256 |
| --- | --- | --- |
| [Release wheel](https://github.com/agent-domain-platforms/tablebranch/releases/download/v0.2.0a1/tablebranch-0.2.0a1-py3-none-any.whl) | `tablebranch-0.2.0a1-py3-none-any.whl` | `a58f87b35ae194d24e4fefcb7d2ad0bb1695ce5dc62f24ba129f7909c0a43bcd` |
| [GM brief input](https://raw.githubusercontent.com/agent-domain-platforms/tablebranch/e022eb79e965586cef00fa102c7459cb95de50a9/site/inputs/brief.json) | `brief.json` | `a7e2c5e3ebf7d8d3aec2eec33e08974997e9f77a928b65cbf65c748760b62997` |
| [Branch input](https://raw.githubusercontent.com/agent-domain-platforms/tablebranch/e022eb79e965586cef00fa102c7459cb95de50a9/site/inputs/simulate.json) | `simulate.json` | `36c0c0463d1791cd66238d09422e5a58cbe3df0d5948663575379171bdce6c0c` |
| [CSV comparison helper](https://raw.githubusercontent.com/agent-domain-platforms/tablebranch/5c797a0f98b29da7aa6a1db44901000b3224a6b7/examples/compare_delivery_csv.py) | `examples/compare_delivery_csv.py` | `e6eb22087093c9be953f26a0794c99a885b2f29ac7e276b522e78297df027eff` |

## Prepare around a missing player

Save the brief input in the new working folder. Run the sample once, then read the GM-only result.

```sh
tablebranch demo fog-harbor
tablebranch --db fog-harbor/campaign.sqlite gm-brief brief.json
```

The sample changes a blocked route to a conditional one. Check `other_team_preserved: true` and `common_verified: true` in the demo response. The GM brief reports session 5 and individual correction records. For a live campaign, check the selected team's scope, roster, and evidence with the GM before using handouts. A preview or permission alone does not establish delivery.

## Rehearse a branch

Save the branch input in a separate new working folder and run the original demo there.

```sh
tablebranch demo fog-harbor
tablebranch --db fog-harbor/campaign.sqlite simulate simulate.json
```

The chosen route returns `scene: "vault"`, `committable: true`, and `issue: null` without recording play. A solo player acting as GM can rehearse several candidates and confirm only what they actually choose. For live play, hold until the GM confirms that choice. The command `tablebranch --db CAMPAIGN_DB apply-simulation confirm.json` requires the selected `team` and `steps`, the preview's `verification`, the current team revision in `expected`, `confirmation: "gm"`, and an `id`, `evidence`, and `request`. Stop if the preview is not committable or the revision changed. Run a fresh preview before asking the GM to confirm again. For a response lost after a write, retry the identical request with the same request ID. Use a new ID for changed input.

## Reconcile session deliveries

Save the helper at the stated path in a third new working folder. The integrated demo writes the local campaign and delivery CSV. The comparison runs with those two files and the helper. A full source checkout is optional.

```sh
tablebranch campaign-demo harbor-campaign
python examples/compare_delivery_csv.py --db harbor-campaign/campaign.sqlite --team heron --session 5 --csv harbor-campaign/deliveries.csv
python examples/compare_delivery_csv.py --db harbor-campaign/campaign.sqlite --team heron --session 4 --csv harbor-campaign/deliveries.csv
```

Session 5 exits 0 with seven matching rows, including one historically unconfirmed entry. Session 4 deliberately exits 1 and marks the rows `wrong_team_or_session`. Keep the mismatch and any unconfirmed entries for GM review rather than updating the delivery ledger. Exit 2 means the input or local project could not be read. Check the scope and evidence before retrying. The helper compares without changing either input.

Keep databases, CSVs, reports and temporary working copies private to the GM. Provide a participant only the separately verified handout intended for them. Review all deliveries manually. [Official task guide](https://agent-domain-platforms.github.io/tablebranch/#workflows)

## Transfer one Foundry v13 journal text page offline

Use [the page-selection guide](https://agent-domain-platforms.github.io/tablebranch/#journal-pages) and [Agent JSON](https://agent-domain-platforms.github.io/tablebranch/agent.json) under `exchange-data → foundry → selected_pages`. Work in a fresh folder separate from the CSV demo. That demo's `journal.json` is an output. The import request below wraps a fictional JournalEntry in `document`.

Save these two inputs in the working folder and verify their original SHA-256 values. Leave both originals at `confirmation: "pending"`. Never grant approval automatically or on the GM's behalf.

| File | SHA-256 |
| --- | --- |
| [journal-import.json](https://raw.githubusercontent.com/agent-domain-platforms/tablebranch/92f5cb43b0183c286ebc3eb85fe5a5fdf76a8ddb/site/inputs/journal-import.json) | `e95007d7619364aa6a3864b96cb44a2fd4f72fa2de41cfb7d5e9486365a26822` |
| [journal-export.json](https://raw.githubusercontent.com/agent-domain-platforms/tablebranch/92f5cb43b0183c286ebc3eb85fe5a5fdf76a8ddb/site/inputs/journal-export.json) | `f9b67fafae010edb04c9290e92dc27d26735c243b8379b2a655511961d07e1e0` |

Run `tablebranch demo journal-lab`. **Stop for import approval.** Have the GM check team `heron`, revision 17 and source page 1, “Bell watch”. Indexes start at zero. Only the GM may save `journal-import-reviewed.json` with just `confirmation` changed to `"gm"`. After approval, import the selection and check that the pending export is refused.

```sh
tablebranch --db journal-lab/campaign.sqlite journal-import journal-import-reviewed.json
tablebranch --db journal-lab/campaign.sqlite journal-export journal-export.json --output watch.json
```

Expect one page imported, two omitted and revision 18. The second command must exit 2 with `GM confirmation required` and leave no file. **Stop for separate export approval.** The GM reviews imported page 0 and the new destination, then saves `journal-export-reviewed.json` with only the same confirmation field changed if approved.

```sh
tablebranch --db journal-lab/campaign.sqlite journal-export journal-export-reviewed.json --output watch.json
```

Expect exit 0 and a GM-only `watch.json` with only “Bell watch” and the normalized text “The bell rang twice.” Check that ownership is `{"default":0}` and flags are empty on both entry and page. Hold on any mismatch, unsafe markup, missing approval or stale revision. An existing path must exit 2 and keep the old bytes. Ask the GM to review a fresh path before retrying.

Keep the journal private. This offline exchange covers HTML-format text pages only. Full Scenes, media, live synchronization and server permission checks are outside scope.

## License

```text
MIT License

Copyright (c) 2026 Tablebranch contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
