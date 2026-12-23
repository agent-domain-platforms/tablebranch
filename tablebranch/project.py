"""The local GM SDK and command dispatcher."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import intake, packets, routes
from .model import (
    ProjectError, catalog, identifier, ids, minute, need, overlay, plan_policy, shape, string,
    validate_plan, validate_source,
)
from .storage import Storage, dump

EMPTY_PLAN = {"routes": {}, "prepare": {}, "note": ""}

MUTATIONS = {
    "import", "create-team", "fork", "draft-note", "review-note", "configure",
    "propose", "approve", "commit", "rollback", "record", "advance", "revise", "adopt",
    "world-update", "ruling", "apply-simulation", "journal-import",
}


def fingerprint(value):
    return sha256(dump(value).encode("utf-8")).hexdigest()


def find(items, key, label):
    need(identifier(key) in items, f"Unknown {label}")
    return items[key]


def revision(state, adventure, version):
    return find(find(state["sources"], adventure, "adventure"), version, "revision")


def source_for(state, table):
    return revision(state, table["adventure"], table["version"])


def basis(table):
    return {"adventure": table["adventure"], "version": table["version"], "team": table["id"],
            "revision": table["revision"], "session": table["session"],
            "attendance": table["attendance"], "permissions": table["permissions"]}


def current(table, expected):
    need(type(expected) is int and table["revision"] == expected, "Stale team revision")


def touches(table):
    table["revision"] += 1
    return basis(table)


def invalidate_release(table):
    table["release_epoch"] += 1
    table["prepared_epoch"] = None


def policies(source, players, permissions):
    catalog(permissions)
    for key, recipients in permissions.items():
        handout = find(source["handouts"], key, "handout")
        ids(recipients, players)
        need(not recipients or handout["visibility"] != "gm", "GM-only material cannot be authorized")


def membership(players, characters, attendance):
    catalog(players)
    need("common" not in players, "Reserved participant identifier")
    for name in players.values():
        string(name)
    catalog(characters)
    need(set(characters) <= set(players), "Unknown player in character assignment")
    for name in characters.values():
        identifier(name)
    need(len(set(characters.values())) == len(characters), "A character must have one controller")
    ids(attendance, players)


class Project:
    """Trusted GM interface. Give recipients only their finished packet directory."""

    def __init__(self, database):
        self.storage = Storage(database)

    @classmethod
    def create(cls, database):
        project = cls(database)
        with project.storage.transaction(create=True):
            pass
        return project

    def run(self, operation, /, **data):
        """Execute a documented operation with the same inputs and results as the CLI."""
        need(operation in OPERATIONS, "Unknown operation")
        if operation in ("export", "verify", "handoff", "verify-handoff"):
            return self._artifact(operation, data)
        if operation == "import" and "manuscript_file" in data:
            source = data.get("source")
            need(isinstance(source, dict) and "manuscript" not in source,
                 "Use either embedded manuscript or a manuscript file")
            data["source"] = source | {"manuscript": Path(data.pop("manuscript_file")).read_text(encoding="utf-8-sig")}
        if operation == "draft-note" and "note_file" in data:
            need("text" not in data, "Give text or note_file")
            data["text"] = Path(data.pop("note_file")).read_text(encoding="utf-8-sig")
        with self.storage.transaction() as state:
            if operation not in MUTATIONS:
                return deepcopy(OPERATIONS[operation](state, data))
            request = identifier(data.get("request"))
            digest = fingerprint([operation, data])
            old = state["requests"].get(request)
            if old is not None:
                need(old["digest"] == digest and "result" in old, "Request ID already used with different inputs")
                return deepcopy(old["result"])
            inputs = {key: value for key, value in data.items() if key != "request"}
            result = OPERATIONS[operation](state, inputs)
            if operation == "record" and not result["duplicate"]:
                stamp(state["tables"][inputs["team"]], "record", result["event"])
            elif operation == "advance":
                stamp(state["tables"][inputs["team"]], "advance", {"scene": result["scene"]})
            state["requests"][request] = {"digest": digest, "result": result}
            return deepcopy(result)

    def _artifact(self, operation, data):
        return packets.publish(self.storage, operation, data, packet_snapshot)


def import_source(state, data):
    shape(data, ("adventure", "version", "source"))
    adventure, version = identifier(data["adventure"]), identifier(data["version"])
    source = data["source"]
    validate_source(source)
    versions = state["sources"].setdefault(adventure, {})
    need(version not in versions, "Source revision already exists")
    versions[version] = deepcopy(source)
    return {"adventure": adventure, "version": version, "fingerprint": fingerprint(source),
            "next": ["create-team"]}


def create_team(state, data):
    shape(data, ("team", "label", "adventure", "version", "players"),
          ("session", "attendance", "characters", "permissions", "absence"))
    team = identifier(data["team"])
    need(team not in state["tables"], "Team already exists")
    source = revision(state, data["adventure"], data["version"])
    players = data["players"]
    characters = data.get("characters", {})
    attendance = data.get("attendance", [])
    permissions = data.get("permissions", {})
    membership(players, characters, attendance)
    policies(source, players, permissions)
    session = data.get("session", 1)
    need(type(session) is int and session > 0, "Session must be a positive number")
    absence = data.get("absence", "unknown")
    need(absence in ("unknown", "unavailable"), "Unsupported absence rule")
    record = {"id": team, "label": string(data["label"]), "adventure": data["adventure"],
              "version": data["version"], "revision": 1, "session": session, "scene": source["start"],
              "players": players, "characters": characters, "attendance": attendance,
              "absence": absence, "absence_allowed": [], "permissions": permissions, "events": [], "inventory": {},
              "knowledge": {}, "flags": {}, "time": None, "last_time": None,
              "unknown_items": [], "unknown_facts": [],
              "plan": deepcopy(EMPTY_PLAN), "archive": [], "preparation": [], "visited": [source["start"]],
              "release_epoch": 0, "prepared_epoch": None, "scene_history": {}}
    state["tables"][team] = record
    return {"basis": basis(record), "next": ["draft-note", "inspect"]}


def fork(state, data):
    shape(data, ("from_team", "team", "label", "players"),
          ("attendance", "characters", "routes"))
    old = find(state["tables"], data["from_team"], "team")
    source = source_for(state, old)
    selected = ids(data.get("routes", []), old["plan"]["routes"])
    choice, scenes = select_routes(old["plan"], selected, source)
    result = create_team(state, {key: value for key, value in data.items() if key not in ("routes", "from_team")} |
                         {"adventure": old["adventure"], "version": old["version"]})
    # Nothing is applied: this is an inspectable, opt-in preparation proposal.
    if choice:
        result["route_proposal"] = {"routes": choice, "scenes": scenes, "prepare": {}, "note": ""}
    return result


def select_routes(plan, selected, source):
    choice = {}
    scenes = {}
    for key in selected:
        edge = plan["routes"][key]
        # Carry the topology and declared preconditions only. Supply fresh visible copy.
        choice[key] = {name: value for name, value in edge.items() if name != "title"}
        choice[key]["title"] = "Selected route " + str(len(choice) + 1)
        for scene in (edge["from"], edge["to"]):
            if scene not in source["scenes"]:
                scenes.setdefault(scene, "Selected scene " + str(len(scenes) + 1))
    validate_source(source | {"routes": source["routes"] | choice, "scenes": source["scenes"] | scenes})
    return choice, scenes


def revise(state, data):
    shape(data, ("team", "expected", "routes", "version"))
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    source = source_for(state, table)
    selected = ids(data["routes"], table["plan"]["routes"])
    need(selected, "Select at least one prepared route")
    choice, scenes = select_routes(table["plan"], selected, source)
    return {"adventure": table["adventure"], "version": identifier(data["version"]),
            "base": table["version"], "source_candidate": source | {
                "routes": source["routes"] | choice, "scenes": source["scenes"] | scenes},
            "next": ["import"], "applied": False}


def adopt(state, data):
    shape(data, ("team", "expected", "version"))
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    old = source_for(state, table)
    new = revision(state, table["adventure"], data["version"])
    # Historical IDs remain valid. Conflicting current plan IDs require explicit withdrawal.
    for group in ("scenes", "items", "facts", "handouts"):
        need(set(old[group]) <= set(new[group]), "Revision removes previously referenced IDs")
    validate_plan(table["plan"], new, table)
    policies(new, table["players"], table["permissions"])
    table["version"] = data["version"]
    invalidate_release(table)
    return {"basis": touches(table), "next": ["inspect"]}


def draft_note(state, data):
    shape(data, ("team", "draft", "text"))
    table = find(state["tables"], data["team"], "team")
    draft_id = identifier(data["draft"])
    need(draft_id not in state["drafts"], "Draft already exists")
    draft = intake.draft_note(data["text"], data["team"], table) | {"basis": basis(table)}
    state["drafts"][draft_id] = draft
    return draft | {"draft": draft_id, "next": ["review-note"] if draft["scope_confirmed"] else ["draft-note"]}


def review_note(state, data):
    shape(data, ("team", "draft", "attendance", "evidence_lines"))
    table = find(state["tables"], data["team"], "team")
    draft = find(state["drafts"], data["draft"], "draft")
    need(draft["basis"] == basis(table), "Draft belongs to a different or stale team state")
    review = intake.review_note(draft, table, data["attendance"], data["evidence_lines"])
    if table["attendance"] != review["attendance"]:
        invalidate_release(table)
    table["attendance"] = review["attendance"]
    table["archive"].append({"kind": "attendance_review", "draft": data["draft"],
                             "source_lines": review["evidence_lines"], "session": table["session"]})
    return {"basis": touches(table), "next": ["inspect"]}


def configure(state, data):
    shape(data, ("team", "expected"), ("attendance", "players", "characters", "permissions",
          "absence", "absence_allowed", "time", "flags", "unknown_items", "unknown_facts"))
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    changes = {k: v for k, v in data.items() if k not in ("expected", "team")}
    new = table | changes
    # Retain past recipients even if they stop attending.
    need(set(table["players"]) <= set(new["players"]), "Use attendance to retire a participant")
    membership(new["players"], new["characters"], new["attendance"])
    source = source_for(state, table)
    policies(source, new["players"], new["permissions"])
    need(new["absence"] in ("unknown", "unavailable"), "Unsupported absence rule")
    if new["time"] is not None:
        minute(new["time"])
        need(table["last_time"] is None or new["time"] >= table["last_time"], "Time cannot move backwards")
    catalog(new["flags"])
    need(all(type(value) is bool or value is None for value in new["flags"].values()), "Flags are true, false, or null")
    ids(new["unknown_items"], source["items"])
    ids(new["unknown_facts"], source["facts"])
    ids(new["absence_allowed"], table["inventory"])
    table["archive"].append({"kind": "configuration", "session": table["session"],
                             "before": {k: table[k] for k in changes}, "after": changes})
    if any(table[k] != v for k, v in changes.items()):
        invalidate_release(table)
    table.update(changes)
    if table["time"] is not None:
        table["last_time"] = table["time"]
    return {"basis": touches(table), "next": ["inspect", "propose"]}


def inspect(state, data):
    shape(data, ("team",))
    table = find(state["tables"], data["team"], "team")
    source = source_for(state, table)
    return {"basis": basis(table), "team": table, "source_evidence": source.get("evidence", {}),
            "manuscript": source["manuscript"], "route_report": routes.search(
                overlay(source, table["plan"]), table, table["plan"]),
            "next": ["propose", "record"]}


def roster(state, data):
    shape(data)
    return {"teams": [basis(table) for table in state["tables"].values()],
            "adventures": {key: sorted(versions) for key, versions in state["sources"].items()},
            "next": ["inspect"]}


def candidate_report(source, table, plan):
    validate_plan(plan, source, table)
    preview = packets.preview_materials(overlay(source, plan), plan_policy(table, plan), plan)
    before = routes.search(overlay(source, table["plan"]), table, table["plan"])
    after = routes.search(overlay(source, plan), table, plan)
    blockers = []
    if after["self_locked"]:
        blockers.append("Declared issuance route is self-locked")
    if plan["routes"] and after["status"] == "blocked":
        blockers.append("Added routes do not reach the goal under declared conditions")
    return {"before": before, "after": after, "preview": preview, "blockers": blockers,
            "assets": source.get("assets", {}),
            "change": {"previous": table["plan"], "proposed": plan}}


def propose(state, data):
    shape(data, ("team", "candidate", "expected", "plan"), ("asset_root",))
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    key = identifier(data["candidate"])
    need(key not in state["candidates"], "Candidate ID already used")
    source = source_for(state, table)
    report = candidate_report(source, table, data["plan"])
    assets = packets.asset_status(source, data.get("asset_root"))
    if any(value != "verified" for value in assets.values()):
        report["blockers"].append("A declared source asset could not be verified")
    candidate = {"basis": basis(table), "plan": data["plan"], "report": report,
                 "source": fingerprint(source), "assets": assets, "approval": None, "state": "draft"}
    state["candidates"][key] = candidate
    return {"candidate": key, **candidate, "next": ["approve"] if not report["blockers"] else ["propose"]}


def recheck(state, data, table, candidate):
    if candidate["basis"] != basis(table):
        old = candidate["basis"]
        changed = [k for k, value in basis(table).items() if value != old[k]]
        raise ProjectError("Stale or wrong-team candidate; changed: " + ", ".join(changed))
    source = source_for(state, table)
    need(candidate["source"] == fingerprint(source), "Source changed")
    assets = packets.asset_status(source, data.get("asset_root"))
    need(assets == candidate["assets"] and all(value == "verified" for value in assets.values()),
         "Source asset changed or is unavailable")


def approve(state, data):
    shape(data, ("team", "candidate", "confirmation"), ("asset_root",))
    table = find(state["tables"], data["team"], "team")
    candidate = find(state["candidates"], data["candidate"], "candidate")
    need(candidate["state"] == "draft", "Candidate is not awaiting approval")
    need(data["confirmation"] == "gm", "GM confirmation required")
    recheck(state, data, table, candidate)
    need(not candidate["report"]["blockers"], "Candidate has blockers")
    approval = fingerprint([data["candidate"], candidate["basis"], candidate["source"],
                            candidate["plan"], candidate["assets"]])
    candidate["approval"] = approval
    candidate["state"] = "approved"
    return {"approval": approval, "candidate": data["candidate"], "basis": basis(table), "next": ["commit"]}


def commit(state, data):
    shape(data, ("team", "candidate", "approval"), ("asset_root",))
    table = find(state["tables"], data["team"], "team")
    candidate = find(state["candidates"], data["candidate"], "candidate")
    need(candidate["state"] == "approved" and data["approval"] == candidate["approval"], "Approval mismatch")
    recheck(state, data, table, candidate)
    table["preparation"].append({"candidate": data["candidate"], "prior": table["plan"],
                                 "session": table["session"], "epoch": table["release_epoch"]})
    table["plan"] = candidate["plan"]
    table["prepared_epoch"] = table["release_epoch"]
    candidate["state"] = "committed"
    return {"basis": touches(table), "candidate": data["candidate"], "next": ["export", "record"]}


def rollback(state, data):
    shape(data, ("team", "candidate", "expected"))
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    candidate = find(state["candidates"], data["candidate"], "candidate")
    need(candidate["basis"]["team"] == table["id"], "Candidate belongs to another team")
    if candidate["state"] in ("draft", "approved"):
        candidate["state"] = "discarded"
    else:
        history = table["preparation"]
        need(bool(history) and history[-1]["candidate"] == data["candidate"] and
             history[-1]["session"] == table["session"], "Only the latest preparation can be restored")
        entry = history.pop()
        if entry["epoch"] == table["release_epoch"]:
            table["plan"] = entry["prior"]
        else:
            table["plan"] = deepcopy(EMPTY_PLAN)
        invalidate_release(table)
        candidate["state"] = "restored"
        touches(table)
    return {"basis": basis(table), "state": candidate["state"], "next": ["inspect"]}


def packet_snapshot(state, team, audience, stage):
    table = find(state["tables"], team, "team")
    source = source_for(state, table)
    if table["prepared_epoch"] == table["release_epoch"]:
        source, table = overlay(source, table["plan"]), plan_policy(table, table["plan"])
    files = packets.ready_materials(source, table, audience, stage)
    return basis(table), files


from .events import advance, record
from .reporting import brief, compare
from .campaign import ruling, session_feed, stamp, world_update, world_view
from .journal import journal_export, journal_import
from .simulation import apply_simulation, simulate
from .visuals import visualize

OPERATIONS = {
    "import": import_source, "create-team": create_team, "fork": fork, "draft-note": draft_note,
    "review-note": review_note, "configure": configure, "inspect": inspect, "list": roster,
    "propose": propose, "approve": approve, "commit": commit, "rollback": rollback,
    "record": record, "advance": advance, "revise": revise, "adopt": adopt,
    "compare": compare, "gm-brief": brief,
    "world-update": world_update, "world-view": world_view,
    "simulate": simulate, "apply-simulation": apply_simulation,
    "session-feed": session_feed, "ruling": ruling,
    "journal-import": journal_import, "journal-export": journal_export, "visualize": visualize,
    "export": None, "verify": None, "handoff": None, "verify-handoff": None,
}
