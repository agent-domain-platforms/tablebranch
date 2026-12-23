# Rehearse a branch, record play, and return to the GM’s tools

Use a Python 3.12+ environment with Tablebranch 0.2.0a1 installed. The synthetic workflow runs offline. Give it a new directory.

```sh
tablebranch capabilities
tablebranch campaign-demo harbor-campaign
```

The demo starts with the established two-team mystery. It adds a team-specific NPC relationship, rejects a route missing a witness flag, then records both chosen steps when the simulated flag effect makes the route possible. It records a GM ruling and reopens the campaign to read its activity feed. Look for `branch_scene: "vault"`, `unmet_branch: "condition_failure"`, and these local files:

- Open `harbor-campaign/campaign.html` from disk for the team’s relationship graph, timeline, and branch diagram. Horizontal scrolling keeps the nodes readable on narrow displays. The adjacent cards list the same edges as text.
- `harbor-campaign/journal.json` contains the selected actual steps and ruling as a GM-only Foundry JournalEntry. Use **Import Data** on a disposable GM journal entry in Foundry. Confirm the imported pages and actual permissions before use. To bring text back, **Export Data** from the journal and provide its object to `journal-import` with the team, expected revision and selected page indexes. The demo tests this representation offline.
- Open `harbor-campaign/deliveries.csv` in a spreadsheet, or check it directly with the existing comparison example. The CSV concerns the other team’s fifth session, which the simulated branch leaves alone.

```sh
python examples/compare_delivery_csv.py --db harbor-campaign/campaign.sqlite --team heron --session 5 --csv harbor-campaign/deliveries.csv
```

Run the CSV command from the source checkout containing the example. The installed demo creates its inputs. The CSV report should exit 0 and retain the earlier unconfirmed observation with its original status.

The JournalEntry file is plain JSON, and the demonstrated compatibility is an offline exchange against the documented Foundry v13 text-page schema. A licensed live Foundry server, module execution, media, UUID remapping and player visibility were outside this test. The demo never contacts Foundry or a spreadsheet service. See the [operation reference](../docs/campaign-workflow.md).
