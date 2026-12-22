"""Read a small set of explicitly labelled notes while preserving all source lines."""

import re

from .model import ids, need, shape, string


def draft_note(text, table, players):
    string(text)
    lines = {str(index): line for index, line in enumerate(text.splitlines(), 1) if line.strip()}
    fields = {}
    unknown = []
    aliases = {"team": "team", "팀": "team", "チーム": "team",
               "present": "present", "참석": "present", "出席": "present",
               "absent": "absent", "결석": "absent", "欠席": "absent",
               "session": "session", "회차": "session", "回": "session"}
    for loc, line in lines.items():
        match = re.fullmatch(r"\s*([^:：]+)[:：]\s*(.+)", line)
        key = aliases.get(match[1].strip().casefold()) if match else None
        if key is None:
            unknown.append(loc)
            continue
        fields.setdefault(key, []).append({"line": loc, "text": match[2].strip()})

    team = fields.get("team", [])
    if len(team) != 1 or team[0]["text"] not in {table, players["label"]}:
        return {"lines": lines, "proposal": {}, "uninterpreted": list(lines),
                "question": "Which team does this note describe?", "scope_confirmed": False}
    proposal = {}
    lookup = {label: key for key, label in players["players"].items()
              if list(players["players"].values()).count(label) == 1}
    for key in ("present", "absent"):
        if len(fields.get(key, [])) != 1:
            continue
        entry = fields[key][0]
        names = [s.strip() for s in re.split("[,、]", entry["text"])]
        known = [person if person in players["players"] else lookup.get(person) for person in names]
        if None in known or len(set(known)) != len(known):
            unknown.append(entry["line"])
            continue
        proposal[key] = {"value": known, "line": entry["line"]}
    for entry in fields.get("session", []):
        if entry["text"] == str(players["session"]) and len(fields["session"]) == 1:
            proposal["session"] = {"value": players["session"], "line": entry["line"]}
        else:
            unknown.append(entry["line"])
    present = proposal.get("present", {}).get("value")
    absent = proposal.get("absent", {}).get("value", [])
    question = None
    if present is None or set(present) & set(absent) or ("absent" in fields and "absent" not in proposal):
        proposal.pop("present", None)
        question = "Who is attending this session?"
    if fields.get("session") and "session" not in proposal:
        return {"lines": lines, "proposal": {}, "uninterpreted": list(lines),
                "question": "Which session does this note describe?", "scope_confirmed": False}
    return {"lines": lines, "proposal": proposal, "uninterpreted": sorted(set(unknown), key=int),
            "question": question, "scope_confirmed": True}


def review_note(draft, table, attendance, evidence_lines):
    need(draft["scope_confirmed"], "Note scope needs confirmation in the source note")
    need(not (draft["question"] and not draft["proposal"]), "Resolve the scope question before applying")
    ids(attendance, table["players"])
    need(isinstance(evidence_lines, list) and bool(evidence_lines) and
         all(isinstance(line, str) and line in draft["lines"] for line in evidence_lines),
         "Attendance needs source lines")
    proposal = draft["proposal"].get("present")
    need(proposal is not None and set(attendance) == set(proposal["value"]) and
         proposal["line"] in evidence_lines, "Attendance conflicts with the selected note evidence")
    return {"attendance": attendance, "evidence_lines": evidence_lines}
