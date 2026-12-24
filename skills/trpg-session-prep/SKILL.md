---
name: trpg-session-prep
description: Prepare a tabletop RPG session around an absent player while preserving the other party's state, rehearse a chosen branch before recording play, or reconcile session delivery and correction records from a CSV.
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

Keep databases, CSVs, reports and temporary working copies private to the GM. Provide a participant only the separately verified handout intended for them. The sample also writes Foundry v13 world JournalEntry text JSON for offline exchange. Full Foundry Scene transfer, live VTT synchronization, automatic delivery and live host permission verification are outside this workflow. [Official task guide](https://agent-domain-platforms.github.io/tablebranch/#workflows) · [Agent JSON](https://agent-domain-platforms.github.io/tablebranch/agent.json)
