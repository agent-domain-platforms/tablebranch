"""Make one private Markdown recap from the public Tablebranch 0.2.0a1 feed."""

import argparse
from contextlib import closing
import re
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata

from tablebranch import Project


def code(value):
    if not isinstance(value, str) or not re.fullmatch("[a-z][a-z0-9_-]{0,47}", value):
        raise ValueError("Invalid identifier")
    return f"`{value}`"


def plain(text):
    # Obsidian also understands wiki links, transclusions, comments, tags and HTML.
    # Prefer a lossy one-line summary. Never interpolate user-provided Markdown.
    safe = "".join(ch if unicodedata.category(ch)[0] in "LN" else " " for ch in text)
    return " ".join(safe.split()) or "(no words retained)"


def entries(database, team):
    # Project.run starts a write-capable transaction. Use a consistent SQLite
    # backup so the original is only ever opened read-only, including on failure.
    with TemporaryDirectory(prefix="gm-recap-") as folder:
        copy = Path(folder) / "snapshot.sqlite"
        with closing(sqlite3.connect(database.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(copy)) as destination:
                source.backup(destination)
        project = Project(copy)
        cursor = 0
        while True:
            feed = project.run("session-feed", team=team, after=cursor, limit=100)
            if feed["team"] != team or feed["gm_only"] is not True:
                raise ValueError("Unexpected scope")
            yield from feed["entries"]
            if not feed["more"]:
                return
            cursor = feed["cursor"]


def recap(database, team):
    heading = f"# Session recap for {code(team)}"
    lines = [heading, "", "**GM ONLY. Keep this file private. Review it before preparing player material.**",
             "", "**Check the GM ledger for exact rulings and dice notation.** "
             "The recap drops signs, punctuation and formatting from ruling text. "
             "For example, both `1d20+3` and `1d20-3` appear as `1d20 3`.",
             "", "## Recorded routes", ""]
    rulings = {}
    traversals = set()
    for entry in entries(database, team):
        details = entry["details"]
        session = entry["session"]
        if type(session) is not int or session <= 0:
            raise ValueError("Invalid session")
        if entry["kind"] == "ruling":
            rulings.setdefault(code(details["id"]), []).append((session, details))
        elif entry["kind"] == "record":
            if details["type"] in ("move", "issue") and "traversal" in details:
                edge = details["traversal"]
                traversals.add(details["id"])
                lines.append(f"- Session {session} · {code(details['id'])} · {code(edge['route'])} "
                             f"({code(edge['from'])} → {code(edge['to'])})")
            elif details["type"] == "correction" and details.get("corrects") in traversals:
                lines.append(f"- Session {session} · GM amendment to {code(details['corrects'])}. Check the ledger.")
    if not traversals:
        lines.append("No recorded route transitions.")
    lines.extend(["", "## Rulings", ""])
    for key, history in rulings.items():
        lines.extend([f"### {key}", ""])
        for index, (session, item) in enumerate(history):
            action = item["action"]
            if action not in ("request", "result", "correction"):
                raise ValueError("Unsupported ruling")
            status = "earlier"
            if index == len(history) - 1:
                status = "pending" if action == "request" else "latest"
            lines.append(f"- Session {session} · {action} ({status}) · {plain(item['text'])}")
        lines.append("")
    if not rulings:
        lines.append("No recorded rulings.")
    return "\n".join(lines).rstrip() + "\n"


def write_recap(database, team, directory):
    content = recap(database, team).encode("utf-8")
    directory.mkdir(mode=0o700)
    target = directory / "gm-recap.md"
    with target.open("xb") as output:
        output.write(content)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--team", required=True)
    parser.add_argument("--out-dir", required=True, type=Path, help="New private folder outside your vault")
    args = parser.parse_args()
    try:
        write_recap(args.db, args.team, args.out_dir)
    except FileExistsError:
        parser.exit(2, "Output already exists. Use a new private directory.\n")
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
        parser.exit(2, "Check the local project, team and output location. Keep any partial file private.\n")
    print("GM only. Review gm-recap.md before the next session.")


if __name__ == "__main__":
    main()
