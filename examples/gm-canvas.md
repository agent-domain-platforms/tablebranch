# Resume a tabletop RPG session on a private GM canvas

Open one team's recorded moves beside its ruling history. The example writes **one UTF-8 file** named `gm-session.canvas` to a new directory. For an offline solo session, you can reread the last confirmed route and see which calls are pending before deciding where to pick up play.

## Run the example

Use Python 3.12+ in an isolated environment. Start in a private working folder outside any shared or synced vault. Place these three files together:

- [gm_canvas.py](gm_canvas.py) creates the board.
- [gm_recap.py](gm_recap.py) provides the existing feed reader and identifier checks. Keep both source files together. The public wheel ships separately from the scripts.
- [Tablebranch v0.2.0a1](https://github.com/agent-domain-platforms/tablebranch/releases/download/v0.2.0a1/tablebranch-0.2.0a1-py3-none-any.whl) supplies the SDK and CLI. Verify the original wheel bytes with `sha256sum` or PowerShell `Get-FileHash -Algorithm SHA256`. The expected SHA-256 is `a58f87b35ae194d24e4fefcb7d2ad0bb1695ce5dc62f24ba129f7909c0a43bcd`.

With the verified wheel present, install it offline if needed. Run the commands in the same environment. Give the demo and recap new directory names.

```sh
python -m pip install --no-index --no-deps tablebranch-0.2.0a1-py3-none-any.whl
tablebranch capabilities
tablebranch campaign-demo harbor-campaign
python gm_canvas.py --db harbor-campaign/campaign.sqlite --team cormorant --out-dir next-session
```

The fictional campaign creates its own GM files in `harbor-campaign`. The recap command creates only `next-session/gm-session.canvas`. Open that file manually with a JSON Canvas reader. For Obsidian, review it first, then manually put a copy in a private location you control if desired. The script never reads your vault or changes app settings.

The left column should show two recorded transitions in session 2. The party visits the counter from the square, then goes through the door to the vault. The right column shows the request and successful result for `tide`. The demo also rehearses a failed route. Only the steps that the GM confirmed enter the feed.

## See a correction and an unresolved request

Use only the fresh synthetic demo above. Check that you are reviewing team `cormorant`, revision 12, in this disposable project. If you choose to confirm a correction for this example, save the following as UTF-8 `correction.json` in the working folder.

```json
{
  "team": "cormorant",
  "expected": 12,
  "request": "demo-reread",
  "confirmation": "gm",
  "id": "tide",
  "action": "correction",
  "text": "Recheck 1d20+3",
  "evidence": "Synthetic GM ruling"
}
```

After recording the correction, the revision is 13. To leave a separate question pending, save the following as `question.json` if you approve it for this fictional team.

```json
{
  "team": "cormorant",
  "expected": 13,
  "request": "demo-question",
  "confirmation": "gm",
  "id": "lookout",
  "action": "request",
  "text": "Check 1d20-3"
}
```

```sh
tablebranch --db harbor-campaign/campaign.sqlite ruling correction.json
tablebranch --db harbor-campaign/campaign.sqlite ruling question.json
python gm_canvas.py --db harbor-campaign/campaign.sqlite --team cormorant --out-dir revised-session
```

These two ruling commands change only the demonstration campaign. Stop if the team, revision, or GM decision differs. The recap itself only reads the source. In the new canvas, find `tide` with its earlier result and latest correction, then `lookout` with a pending request. Check the plus and minus signs. The first board remains available for comparison.

## Read the limits before using a saved campaign

- Choose the local campaign DB, one exact team ID, and a fresh private output folder. The existing Markdown helper opens the source in read-only mode and makes a temporary SQLite backup. The SDK reads all pages of that team's `session-feed` from the same snapshot. Protect the temporary storage and campaign as GM data.
- Follow arrows down each column. Numbers give the original feed positions, so gaps are expected. A row alignment across columns implies no causal link. Moves and item issues require recorded traversal evidence. A direct movement amendment points back to the GM ledger. Rulings keep the request, results and later corrections under the same ID. Matching titles never merge records.
- **GM only.** Ruling text can reveal secrets. Keep the file private. The script omits general notes, evidence, attachments, recipient details and unselected branches. It keeps Unicode letters and numbers, ASCII plus and minus, and the Unicode minus sign. Other characters become spaces. The summary collapses spaces, wraps after 18 characters, and marks text beyond 96 normalized characters as truncated. Static code spans contain the simplified text. Check the GM ledger for exact notation and wording.
- Missing team, invalid source or an existing destination causes exit 2. Preserve any existing output and use a new directory. Keep any partial output private if a write fails. Running the example again creates a fresh snapshot.
- The example targets text nodes and directed edges in [JSON Canvas 1.0](https://jsoncanvas.org/spec/1.0/). [Obsidian Canvas help](https://obsidian.md/help/plugins/canvas) describes manual use. Local checks cover deserialization, geometry and a synthetic campaign. Rendering with specific fonts, actual Obsidian builds, plugins, vault sync, and real-game usage are unverified.

From a source checkout, run `python -m unittest discover -s tests -p test_gm_canvas.py -v` for the focused suite.
