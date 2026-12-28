# Tablebranch

Prepare the next TRPG session from a GM’s existing notes, check a change for one team, and reread the exact local handouts before sharing. Keep actual events and disclosures for the next session. Tablebranch 0.2.0a1 runs offline on Python 3.12+ with no runtime dependencies.

[Official task guides](https://agent-domain-platforms.github.io/tablebranch/#workflows) · [Agent JSON](https://agent-domain-platforms.github.io/tablebranch/agent.json) · [Supported scope](https://agent-domain-platforms.github.io/tablebranch/#limits)

## Rehearse a route and run the campaign

```sh
tablebranch campaign-demo harbor-campaign
```

The installed example checks a conditional branch, records the GM-confirmed choice and ruling, and creates a local relationship graph, event timeline, branch diagram, Foundry JournalEntry JSON and delivery CSV. [Run the Foundry and spreadsheet workflow](examples/expanded-campaign.md).

- **한국어** · NPC와 세력 관계를 보고 선택의 결과를 미리 점검한 뒤, 실제 판정과 회차 기록을 Foundry 저널 및 CSV와 대조한다.
- **English** · Rehearse a branch, track NPC relationships and rulings, then compare the saved session with Foundry journal text and a spreadsheet.
- **日本語** · NPC と勢力の関係を確認し、分岐を試してから、実際の裁定と記録を Foundry のジャーナルと CSV で確認する。

[Campaign operation reference](docs/campaign-workflow.md)

## Try the original Korean mystery

From the source checkout, or install a locally built wheel with `python -m pip install --no-index --no-deps PATH_TO_WHEEL`:

```sh
python -m pip install .
tablebranch capabilities
tablebranch demo fog-harbor
```

Use a new output directory. The demo writes a SQLite campaign, separate common and individual session 4 folders, and the session 5 common folder. In session 4 the absent key holder blocks one table. A confirmed preparation offers a conditional route. The other table can still enter with its key. The example records an actual permit issue, restarts from the saved database, corrects a disclosure, and creates a third clean team. All people, notes and events in the example are fictional.

```sh
tablebranch --db fog-harbor/campaign.sqlite list
tablebranch --db fog-harbor/campaign.sqlite inspect team.json
tablebranch --db fog-harbor/campaign.sqlite gm-brief team.json
```

Save `{"team":"heron"}` as `team.json`. `inspect` is GM-only and includes history and diagnostics. The demo’s `fog-harbor/session-04-common/` can be read without the database. After session 5, those files are historical.

## For agents

Use the [standalone TRPG session-prep skill](skills/trpg-session-prep/SKILL.md) to handle a missing player, rehearse a branch before recording play, or reconcile a session delivery CSV. It includes the pinned inputs and local commands for v0.2.0a1.

- **한국어** · “결석자가 열쇠를 가진 팀의 다음 회차만 준비해 줘.” 먼저 `tablebranch capabilities`, 자체 예제는 `tablebranch demo fog-harbor`. 원고·메모의 출처와 수신자를 검토한 뒤 명시적 조건을 입력한다. 외부 발송·자동 룰북 판정은 지원하지 않는다. [이용 흐름](docs/planning/session-walkthrough.md)
- **English** · “Prepare next session for the team whose key holder is absent.” Start with `tablebranch capabilities` and `tablebranch demo fog-harbor`. Preserve the original and prepare local recipient-specific text. Live VTT and automatic delivery are outside this release.
- **日本語** · 「鍵を持つ人が欠席する卓だけ、次回の準備をして。」最初に `tablebranch capabilities` と `tablebranch demo fog-harbor`。根拠と配布先を確認し、ローカルで受取人別のテキストを作成する。外部送信や画像内の秘密の判定には対応しない。

CLI commands and `Project.run()` use the same operation names and JSON-shaped inputs. Pass a UTF-8 file after the operation or `-` for standard input. CLI stdout is JSON with `ok`, and failures exit 2 with a structured error. Successful operations return the current scope, status or result and applicable next operations. Examples and field details are in the [operation reference](docs/operations.md).

```python
from tablebranch import Project

campaign = Project("fog-harbor/campaign.sqlite")
session = campaign.run("inspect", team="heron")
print(session["basis"]["session"])
print(session["team"]["inventory"])
```

## Resume a solo or group session from one private Markdown note

[Create a GM recap for Obsidian or a text editor](examples/gm-recap.md) from one team’s recorded scene changes and ruling history. The source example keeps rehearsals out of the note and labels corrections. Open the file manually and keep it private. The script ships separately from the 0.2.0a1 wheel and has no vault integration.

## Review recorded moves and rulings side by side

[Make a private JSON Canvas file for the next session](examples/gm-canvas.md) using the 0.2.0a1 SDK and two source scripts. The GM can open the file manually in Obsidian. The example reads one team’s recorded history offline. It has no vault or plugin integration, and live app rendering is unverified.

## Reconcile player corrections with a spreadsheet

Compare a local UTF-8 CSV exported from Google Sheets or another spreadsheet against one team’s saved Tablebranch disclosure history. The GM can review confirmed, corrected, unconfirmed and conflicting rows without editing the sheet or campaign. [Run the CSV example](docs/compare-delivery-csv.md).

With the release wheel installed, the [portable CSV guide](https://agent-domain-platforms.github.io/tablebranch/#exchange-data) uses one pinned helper file saved under `examples/` in a new working folder. The Agent JSON lists the file and wheel SHA-256 values.

- **한국어** · 복귀자와 신규 참가자 중 누가 정정 내용을 받았는지 CSV와 회차 기록을 대조한다.
- **English** · Check who received a correction and whose delivery is still unconfirmed.
- **日本語** · 復帰・新規参加者への訂正について、卓の記録と CSV を照合し、未確認の受取人を確認する。

## Changes in 0.1.0a1

- Immutable imported manuscript revisions with line references, isolated teams and encounter preparation, team-scoped approval and rollback.
- Declared route checks for attendance, items and expiry, character knowledge, flags, any/all conditions and repeat-state termination.
- Local GM-reviewed document previews, approved audience-scoped plain text output, rereads, retry receipts and historical status.
- GM-confirmed events, disclosures, corrections, and session continuation, plus source-only local GM handoff and selective route promotion.

## Security and scope

The SQLite database, CLI, previews and GM handoff are trusted GM-side resources. Keep those files and client logs private. Give participants only the contents of their own verified packet. A packet path has no authentication, and local filesystem access remains governed by the operating system. Check the current status before manual delivery. Historical content can be reread and compared, and the tool cannot recall content already delivered by a person.

Intake recognizes explicit text labels and preserves the rest for GM/Agent review. It does not infer ownership, sender intent, character knowledge or permission from free prose. Model requirements explicitly, with supplied scene and object IDs. Route analysis is bounded, uses a fixed in-game clock for each search and models monotone item issuance, not arbitrary play or all dice outcomes. General circular possibilities can remain unresolved. Conditions, hints and allowed recipients still need a GM’s review. Detection covers explicit deny phrases, prohibited link markup, unsupported metadata, ownership and recipient checks, and exact agreement with approved output. It does not recognize every paraphrase, spoiler implied by context, image content or external renderer behavior. Team preparation is per session. Team-level facts, possessions and disclosure history carry forward. Source-only GM handoff excludes team events; it supports explicitly marked UTF-8 assets and local re-verification, with no VTT importer or external identity verification.

## Verify locally

```sh
python -m unittest discover -s tests -v
python -m build
```

[TB-01–10 acceptance criteria](docs/planning/acceptance.md) describe the synthetic scenarios. Actual GM adoption, market claims, live service and autonomous discovery have not been measured by these tests.

MIT license.
