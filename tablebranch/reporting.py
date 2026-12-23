"""Read-only GM reports for the session and stale candidate review."""

from . import packets, routes
from .model import need, overlay, plan_policy, shape
from .project import basis, find, source_for

MISSING = object()


def field_changes(original, accepted, proposed, path=()):
    if all(isinstance(value, dict) or value is MISSING for value in (original, accepted, proposed)):
        views = [value if value is not MISSING else {} for value in (original, accepted, proposed)]
        for key in sorted(set().union(*views)):
            yield from field_changes(*(view.get(key, MISSING) for view in views), path=(*path, key))
        return
    if original == proposed and original == accepted:
        return

    def value(item):
        return {"present": item is not MISSING, "value": item if item is not MISSING else None}

    yield {"field": list(path), "base": value(original), "current": value(accepted),
           "candidate": value(proposed), "conflict": accepted != original and proposed != original and accepted != proposed}


def compare(state, data):
    shape(data, ("team", "candidate"))
    team = find(state["tables"], data["team"], "team")
    candidate = find(state["candidates"], data["candidate"], "candidate")
    origin = candidate["basis"]
    need(origin["team"] == team["id"], "Candidate unavailable for this team")
    now = basis(team)
    before = candidate["report"]["change"]["previous"]
    diff = list(field_changes(before, team["plan"], candidate["plan"]))
    source = source_for(state, team)
    locations = source.get("evidence", {})
    for field in diff:
        location = field["field"]
        if len(location) > 1 and location[0] == "routes":
            route_id = location[1]
            edge = candidate["plan"]["routes"].get(route_id) or team["plan"]["routes"].get(route_id) or before["routes"].get(route_id)
            field["evidence"] = {key: locations.get(key, []) for key in (route_id, edge["from"], edge["to"])}
    changes = [key for key in now if origin[key] != now[key]]
    return {"team": team["id"], "candidate": data["candidate"], "state": candidate["state"],
            "base": origin, "current": now, "changes": diff,
            "review": {"required": bool(changes), "changed_basis": changes,
                       "conflicts": [field["field"] for field in diff if field["conflict"]],
                       "asset_recheck_required": bool(candidate["assets"])},
            "next": ["propose"] if changes else ["approve"] if candidate["state"] == "draft" else ["inspect"]}


def brief(state, data):
    shape(data, ("team",))
    table = find(state["tables"], data["team"], "team")
    base_source = source_for(state, table)
    source = overlay(base_source, table["plan"])
    report = routes.search(source, table, table["plan"])
    active = table["prepared_epoch"] == table["release_epoch"]
    policy = plan_policy(table, table["plan"]) if active else table
    available = source["handouts"] if active else base_source["handouts"]
    recipients = {}
    for person in table["attendance"]:
        can_share = []
        for key, people in policy["permissions"].items():
            if person in people and key in available:
                material = available[key]
                try:
                    packets.validate_material(source, material)
                except ValueError:
                    continue
                scene = material.get("scene")
                can_share.append({"material": key, "title": material["title"], "scene": scene,
                                  "timing": "later" if scene and scene not in table["visited"] else "now"})
        delivered = []
        unresolved = {}
        corrections = []
        for event in table["events"]:
            if event["type"] == "unconfirmed" and person in event["payload"]["recipients"]:
                unresolved[event["payload"]["material"]] = {
                    "id": event["id"], "material": event["payload"]["material"],
                    "reason": event["payload"]["reason"], "evidence": event["evidence"],
                }
            if person in event.get("recipients", []) and "snapshot" in event:
                material = event["payload"]["material"]
                unresolved.pop(material, None)
                record = {"id": event["id"], "material": material, "title": event["snapshot"]["title"],
                          "session": event["session"], "evidence": event["evidence"],
                          "corrects": event.get("corrects"), "citation": event.get("citation")}
                delivered.append(record)
                if record["corrects"]:
                    corrections.append(record)
        character = table["characters"].get(person)
        recipients[person] = {"player": table["players"][person], "character": character,
                              "known_facts": table["knowledge"].get(character, []),
                              "allowed": can_share, "delivered": delivered[-8:],
                              "unconfirmed": list(unresolved.values()), "corrections": corrections[-8:]}
    relevant = [event for event in table["events"] if event["session"] >= table["session"] - 1
                and event["type"] not in ("reveal", "unconfirmed", "correction")]
    candidates = [{"id": key, "state": value["state"], "stale": value["basis"] != basis(table),
                   "blockers": value["report"]["blockers"]}
                  for key, value in state["candidates"].items()
                  if value["basis"]["team"] == table["id"] and value["basis"]["session"] == table["session"]]
    draft_questions = [{"draft": key, "question": draft["question"]}
                       for key, draft in state["drafts"].items() if draft["basis"] == basis(table) and draft["question"]]
    rulings = {key: item["history"][-1] for key, item in table.get("rulings", {}).items()}
    return {"gm_only": True, "basis": basis(table), "scene": table["scene"], "scene_label": source["scenes"].get(
                table["scene"], table["scene_history"].get(table["scene"])),
            "routes": report, "preparation_approved": active, "gm_note": table["plan"]["note"],
            "candidates": candidates, "recipients": recipients, "note_questions": draft_questions, "rulings": rulings,
            "recent_events": [{"id": e["id"], "session": e["session"], "type": e["type"],
                               "evidence": e["evidence"], "citation": e.get("citation")} for e in relevant[-10:]],
            "source_evidence": {key: base_source.get("evidence", {}).get(key, [])
                                for key in set(report["options"]) | {table["scene"]}},
            "next": ["compare", "propose", "record"]}
