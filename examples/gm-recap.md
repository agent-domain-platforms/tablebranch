# What happened before we stopped?

At the start of your next solo or group session, reread one team’s recorded route and the latest ruling beside its earlier versions. This source example produces one private UTF-8 file, `gm-recap.md`. Open it manually in a Markdown editor or copy it to a private GM workspace you control. It needs no Obsidian plugin or network connection.

## Run the synthetic example

Use Python 3.12+ and a local copy of the [0.2.0a1 wheel](https://github.com/agent-domain-platforms/tablebranch/releases/download/v0.2.0a1/tablebranch-0.2.0a1-py3-none-any.whl). Compare the original wheel’s SHA-256 with `a58f87b35ae194d24e4fefcb7d2ad0bb1695ce5dc62f24ba129f7909c0a43bcd` before installing it in a separate Python environment. Save [gm_recap.py](gm_recap.py) from this repository in a new private folder. The script is distributed separately from the wheel. Use the same environment for Python and the CLI.

From that folder, put the verified wheel next to the script and run the following commands. The demo and output directories must both be new.

```sh
python -m pip install --no-index --no-deps tablebranch-0.2.0a1-py3-none-any.whl
tablebranch capabilities
tablebranch campaign-demo fog-harbor
python gm_recap.py --db fog-harbor/campaign.sqlite --team cormorant --out-dir next-session
```

The campaign demo creates a fictional SQLite campaign and its own GM artifacts. Open **next-session/gm-recap.md**. It should contain two session 2 transitions in this order, `visit-counter` from `square` to `counter`, followed by `door` from `counter` to `vault`. The ruling called `tide` has a request and a result. The latest result reads “판독 성공”. The failed rehearsal in the demo adds no recorded move.

Try a different team in its own new directory.

```sh
python gm_recap.py --db fog-harbor/campaign.sqlite --team heron --out-dir other-session
```

The second note includes the permit issue and excludes the first team’s `counter-play` events and `tide` ruling. Running either command again against the same output folder exits 2 and preserves existing files. A missing database or unknown team also exits 2. Check the team ID and choose a new private destination before retrying.

## Read your own saved campaign

Give the script the path to your local Tablebranch database, the GM-selected team ID, and a new folder outside any shared vault. The source database opens read-only. A temporary local SQLite backup lets the script page through the public `Project.run("session-feed", ...)` operation consistently. Keep temporary storage private. All sessions for that team are in scope. The script never scans a vault.

The note lists recorded movement and item-issuance transitions by session, including the steps of a GM-confirmed simulation. It uses the saved route identifiers, so a later rename cannot rewrite the history. A direct amendment to a traversal prompts you to check the ledger. Ruling requests stay pending until a result exists. A correction becomes the latest entry and the original result remains marked as earlier. Recreate the note in a fresh folder after later play or corrections.

The script omits drafts, previews, disclosure bodies, recipients, evidence, general notes, and character knowledge. Ruling text can still contain secrets. It collapses punctuation, line breaks and markup into spaces, preserving letters and numbers. Treat this as a reading aid and check the GM ledger for exact wording, signs, roll notation and formatting. Never forward the GM note to a player.

The example uses local Markdown only. It provides no vault indexing, live sync, remote delivery or Obsidian-specific compatibility guarantee. The checks use fictional records. To run the source regression tests from a checkout, use `python -m unittest discover -s tests -p test_gm_recap.py -v`.
