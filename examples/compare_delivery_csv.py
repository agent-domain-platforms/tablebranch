"""Compare a GM's CSV delivery log with one Tablebranch team's session."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from tablebranch import Project, ProjectError


COLUMNS = {"team", "session", "event_id", "recipient", "status"}
STATUS = {"reveal": "delivered", "correction": "corrected", "unconfirmed": "unconfirmed"}
ID = re.compile(r"[a-z][a-z0-9_-]{0,47}")
SESSION = re.compile(r"[1-9][0-9]{0,8}")


class ReviewError(ValueError):
    """Fixed error code safe to display without echoing input."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ReviewError("invalid_arguments")


def read_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        headers = next(reader, [])
        if len(headers) != len(COLUMNS) or set(headers) != COLUMNS:
            raise ReviewError("invalid_header")
        while True:
            start = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                return
            if len(cells) != len(headers):
                yield start, None
            else:
                yield start, dict(zip(headers, cells))


def inspect_snapshot(database, team):
    # Release 0.1.0a1 uses a write-capable transaction even for inspect.
    # Meet that contract on a disposable copy and open the source read-only.
    with TemporaryDirectory(prefix="tablebranch-review-") as directory:
        snapshot = Path(directory) / "review.sqlite"
        connection = Path(database).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(connection, uri=True)) as source:
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
        try:
            return Project(snapshot).run("inspect", team=team)
        except ProjectError:
            raise ReviewError("team_or_project_unavailable") from None


def ledger_index(table, session):
    ledger = {}
    for event in table["events"]:
        kind = event["type"]
        if event["session"] != session or kind not in STATUS:
            continue
        if kind == "unconfirmed":
            recipients = event["payload"]["recipients"]
        elif "snapshot" in event:
            recipients = event["recipients"]
        else:
            # GM annotations without a disclosure snapshot have no recipients.
            continue
        for person in recipients:
            ledger[event["id"], person] = STATUS[kind], event.get("corrects")
    return ledger


def validate_rows(rows, team, session, players):
    for line, cells in rows:
        if cells is None:
            yield line, None, None, "invalid_column_count"
        elif cells["team"] != team or cells["session"] != str(session):
            yield line, None, None, "wrong_team_or_session"
        elif not ID.fullmatch(cells["event_id"]) or not ID.fullmatch(cells["recipient"]):
            yield line, None, None, "invalid_identifier"
        elif cells["recipient"] not in players:
            yield line, None, None, "unknown_recipient"
        else:
            key = cells["event_id"], cells["recipient"]
            status = cells["status"]
            if status not in STATUS.values():
                yield line, key, None, "invalid_status"
            else:
                yield line, key, status, None


def compare(database, sheet, team, session):
    """Return row references, opaque recipient labels, and trusted observations."""
    if not ID.fullmatch(team) or not SESSION.fullmatch(str(session)):
        raise ReviewError("invalid_scope")
    session = int(session)
    rows = list(read_rows(sheet))
    if not rows:
        raise ReviewError("empty_csv")
    table = inspect_snapshot(database, team)["team"]
    if session != table["session"] and not any(
        entry["kind"] == "session_close" and entry["session"] == session for entry in table["archive"]
    ):
        raise ReviewError("unknown_session")
    ledger = ledger_index(table, session)
    checked = list(validate_rows(rows, team, session, table["players"]))
    claims = defaultdict(list)
    aligned = {}
    for line, key, status, issue in checked:
        if key is not None:
            claims[key].append((status, issue))
        if issue is None and key in ledger and ledger[key][0] == status:
            aligned[key] = line
    aligned = {key: line for key, line in aligned.items() if len(claims[key]) == 1}

    aliases = {}

    def label(person):
        if person not in aliases:
            aliases[person] = f"recipient-{len(aliases) + 1:02d}"
        return aliases[person]

    result = []
    for line, key, claim, issue in checked:
        observation = corrects = None
        if issue is None:
            matching_claims = claims[key]
            if len(matching_claims) > 1:
                issue = "duplicate_row" if all(item == (claim, None) for item in matching_claims) else "conflicting_rows"
            elif key not in ledger:
                issue = "no_matching_recipient_event"
            else:
                observation, corrects = ledger[key]
                if claim != observation:
                    issue = "status_mismatch"
        row = {"line": line, "result": issue or "matched", "ledger_status": observation}
        if key is not None:
            row["recipient"] = label(key[1])
        if corrects is not None:
            row["corrects_line"] = aligned.get((corrects, key[1]))
        result.append(row)

    # A conflicting or malformed claim must not make an actual event silently disappear.
    unaligned = Counter((label(person), status) for (event, person), (status, _) in ledger.items()
                        if (event, person) not in aligned)
    ledger_without_match = [{"recipient": person, "ledger_status": status, "count": count}
                            for (person, status), count in sorted(unaligned.items())]
    return {"gm_only": True, "needs_review": any(row["result"] != "matched" for row in result)
            or bool(ledger_without_match), "rows": result, "ledger_without_match": ledger_without_match}


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--db", required=True, help="Existing Tablebranch campaign database")
    parser.add_argument("--csv", required=True, help="UTF-8 CSV with the documented header")
    parser.add_argument("--team", required=True)
    parser.add_argument("--session", required=True)
    try:
        args = parser.parse_args(argv)
        report = compare(args.db, args.csv, args.team, args.session)
        code = 1 if report["needs_review"] else 0
    except ReviewError as error:
        report, code = {"gm_only": True, "error": str(error)}, 2
    except (OSError, UnicodeError, csv.Error, sqlite3.Error, KeyError, TypeError, ValueError):
        report, code = {"gm_only": True, "error": "unreadable_input_or_project"}, 2
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
