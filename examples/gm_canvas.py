"""Read one team's Tablebranch feed into a single, private JSON Canvas file."""

import argparse
import json
from pathlib import Path
import sqlite3
import unicodedata

if __package__:
    from .gm_recap import code, entries
else:
    from gm_recap import code, entries


TEXT_LIMIT = 96
LINE_LENGTH = 18
WIDTH = 490
GUTTER = 64


def summary(raw):
    # Only constant template markup. User text cannot close our inline code spans.
    cleaned = "".join(c if c in "+-−" or unicodedata.category(c)[0] in "LN" else " " for c in raw)
    words = " ".join(cleaned.split()) or "(empty)"
    short = words[:TEXT_LIMIT]
    rows = [f"`{short[n:n + LINE_LENGTH]}`" for n in range(0, len(short), LINE_LENGTH)]
    if len(words) > TEXT_LIMIT:
        rows.append("… truncated. Check the ledger.")
    return "  \n".join(rows)


def build(team, history):
    """Order each lane by feed position, never by route name or ruling text."""
    team_label = code(team)
    nodes = []
    edges = []

    def node(x, y, width, height, text, color):
        key = f"n{len(nodes):015x}"
        nodes.append({"type": "text", "id": key, "x": x, "y": y, "width": width,
                      "height": height, "text": text, "color": color})
        return key

    def connect(old, new):
        edges.append({"id": f"e{len(edges):015x}", "fromNode": old, "toNode": new,
                      "fromSide": "bottom", "toSide": "top", "toEnd": "arrow"})

    node(0, 0, WIDTH * 2 + GUTTER, 195,
         f"## GM ONLY · Team {team_label}\n\n"
         "Keep this canvas private. Check the GM ledger for exact rulings. "
         "Text is simplified and limited to 96 characters. Check dice signs and any amendments. "
         "Read each column down. Numbers show feed order across columns.", "2")
    lanes = ["Recorded movement", "Rulings and corrections"]
    tails = [node(i * (WIDTH + GUTTER), 240, WIDTH, 95, "## " + title, "5")
             for i, title in enumerate(lanes)]
    y = [390, 390]
    selected = []
    last = {}
    moves = set()
    for position, entry in enumerate(history, 1):
        detail = entry["details"]
        session = entry["session"]
        if type(session) is not int or session < 1:
            raise ValueError("Invalid session")
        if entry["kind"] == "ruling":
            last[code(detail["id"])] = position
            selected.append((position, session, 1, detail))
        elif entry["kind"] == "record":
            if detail["type"] in ("move", "issue") and "traversal" in detail:
                moves.add(detail["id"])
                selected.append((position, session, 0, detail))
            elif detail["type"] == "correction" and detail.get("corrects") in moves:
                selected.append((position, session, 0, detail))

    def card(lane, text, color):
        height = 190 + 32 * text.count("\n")
        key = node(lane * (WIDTH + GUTTER), y[lane], WIDTH, height, text, color)
        connect(tails[lane], key)
        tails[lane] = key
        y[lane] += height + GUTTER

    for position, session, lane, item in selected:
        head = f"Session {session} · Feed {position}"
        key = code(item["id"])
        if lane:
            action = item["action"]
            if action not in ("request", "result", "correction"):
                raise ValueError("Unknown ruling action")
            status = "earlier"
            if position == last[key]:
                status = "pending" if action == "request" else "latest"
            color = {"earlier": "6", "pending": "3", "latest": "4"}[status]
            card(lane, f"{head} · {key}\n\n**{action} ({status})**\n\n{summary(item['text'])}", color)
        elif item["type"] == "correction":
            card(lane, f"{head} · {key}\n\n**Amendment to {code(item['corrects'])}**\n\nCheck the GM ledger.", "3")
        else:
            travel = item["traversal"]
            card(lane, f"{head} · {key}\n\n**{item['type']}** · {code(travel['route'])}\n\n"
                 f"{code(travel['from'])} → {code(travel['to'])}", "4")
    if not moves:
        card(0, "No recorded transitions.", "5")
    if not last:
        card(1, "No recorded rulings.", "5")
    return {"nodes": nodes, "edges": edges}


def write_canvas(database, team, directory):
    code(team)
    board = build(team, entries(database, team))
    payload = (json.dumps(board, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    directory.mkdir(mode=0o700)
    target = directory / "gm-session.canvas"
    with target.open("xb") as stream:
        stream.write(payload)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--team", required=True)
    parser.add_argument("--out-dir", type=Path, required=True, help="New GM-only folder outside shared vaults")
    args = parser.parse_args()
    try:
        write_canvas(args.db, args.team, args.out_dir)
    except FileExistsError:
        parser.exit(2, "Output exists. Choose a new private directory.\n")
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError):
        parser.exit(2, "Check the database, team and output location. Keep any partial file private.\n")
    print("GM only. Check gm-session.canvas against the ledger before play.")


if __name__ == "__main__":
    main()
