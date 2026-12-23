"""GM-confirmed actual events and the transition to a new session."""

from . import packets, routes
from .model import allowed, identifier, ids, minute, need, overlay, plan_policy, shape, string
from .project import EMPTY_PLAN, basis, current, find, fingerprint, invalidate_release, source_for, touches


def previous(table, key):
    event = next((entry for entry in table["events"] if entry["id"] == identifier(key)), None)
    need(event is not None, "Unknown prior event in this team")
    return event


def disclosure(source, table, event):
    shape(event, ("type", "material", "recipients"), ("corrects",))
    material = find(source["handouts"], event["material"], "material")
    people = ids(event["recipients"], table["players"])
    allowed(source, table, event["material"], people)
    if "scene" in material:
        need(material["scene"] in table["visited"], "Disclosure scene has not opened")
    if "corrects" in event:
        old = previous(table, event["corrects"])
        need(old["type"] in ("reveal", "correction") and old.get("snapshot") and
             set(people) <= set(old["recipients"]), "Correction recipients need the original disclosure")
    packets.validate_material(source, material)
    return {"snapshot": {**material}, "recipients": people, "corrects": event.get("corrects")}


def apply_event(source, table, event):
    need(isinstance(event, dict), "Event must be an object")
    kind = event.get("type")
    active = table["prepared_epoch"] == table["release_epoch"]
    if kind in ("reveal", "correction") and "material" in event:
        need(kind == "reveal" or "corrects" in event, "Correction requires a prior event")
        return disclosure(overlay(source, table["plan"]) if active else source,
                          plan_policy(table, table["plan"]) if active else table, event)
    if kind == "unconfirmed":
        shape(event, ("type", "material", "recipients", "reason"))
        find(source["handouts"], event["material"], "material")
        ids(event["recipients"], table["players"])
        string(event["reason"])
        return {}
    if kind == "correction":
        shape(event, ("type", "corrects", "note"))
        previous(table, event["corrects"])
        string(event["note"])
        return {"corrects": event["corrects"]}
    if kind in ("possess", "transfer"):
        shape(event, ("type", "item", "holder"), ("from", "expires"))
        find(source["items"], event["item"], "item")
        need(identifier(event["holder"]) in table["characters"].values(), "Unknown character")
        slot = table["inventory"].get(event["item"])
        if kind == "transfer":
            need(slot is not None and "from" in event and slot["owner"] == event["from"], "Transfer conflicts with current owner")
            need("expires" not in event, "Transfer preserves expiry")
            expiry = slot["expires"]
        else:
            need(slot is None and "from" not in event, "Item is already held or has invalid provenance")
            expiry = minute(event["expires"]) if "expires" in event else None
        table["inventory"][event["item"]] = {"owner": event["holder"], "expires": expiry}
        return {}
    if kind in ("move", "issue"):
        shape(event, ("type", "route"), ("holder",))
        edge = find(source["routes"] | table["plan"]["routes"], event["route"], "route")
        need(edge["from"] == table["scene"], "Route begins in a different scene")
        can, _ = routes.check_edge(edge, table, routes.usable_items(table))
        need(can is True, "Route prerequisites are blocked or unknown")
        issued = edge.get("issue")
        need(bool(issued) == (kind == "issue"), "Use the event type matching this route")
        if issued:
            need(identifier(event.get("holder")) in routes.attending_characters(table), "Issued item needs an attending holder")
            need(issued not in table["inventory"], "Item already issued")
            expiry = edge.get("expires")
            need(expiry is None or table["time"] is not None and table["time"] < expiry,
                 "Issuance expiry is passed or time is unknown")
            table["inventory"][issued] = {"owner": event["holder"], "expires": expiry}
        else:
            need("holder" not in event, "Movement cannot assign a holder")
        table["scene"] = edge["to"]
        table["scene_history"][edge["to"]] = overlay(source, table["plan"])["scenes"][edge["to"]]
        if edge["to"] not in table["visited"]:
            table["visited"].append(edge["to"])
        return {"traversal": {"route": event["route"], "from": edge["from"], "to": edge["to"],
                              "fingerprint": fingerprint(edge)}}
    if kind == "knowledge":
        shape(event, ("type", "character", "fact"))
        need(identifier(event["character"]) in table["characters"].values(), "Unknown character")
        find(source["facts"], event["fact"], "fact")
        knowledge = table["knowledge"].setdefault(event["character"], [])
        if event["fact"] not in knowledge:
            knowledge.append(event["fact"])
        return {}
    if kind == "choice":
        shape(event, ("type", "note"))
        string(event["note"])
        return {}
    raise ValueError("Unsupported event type")


def record(state, data):
    shape(data, ("team", "expected", "id", "confirmation", "evidence", "event"), ("citation",))
    need(data["confirmation"] == "gm", "Actual events require GM confirmation")
    table = find(state["tables"], data["team"], "team")
    key = identifier(data["id"])
    evidence = string(data["evidence"])
    citation = data.get("citation")
    for old in table["events"]:
        if old["id"] == key:
            original = {key: old["citation"][key] for key in ("draft", "line")} if old.get("citation") else None
            need(old["payload"] == data["event"] and old["evidence"] == evidence and original == citation,
                 "Event ID already used with different inputs")
            return {"basis": basis(table), "event": old, "duplicate": True, "next": ["inspect"]}
    current(table, data["expected"])
    if citation is not None:
        shape(citation, ("draft", "line"))
        draft = find(state["drafts"], citation["draft"], "draft")
        need(draft["scope_confirmed"] and draft["basis"]["team"] == table["id"] and
             draft["basis"]["session"] == table["session"] and citation["line"] in draft["lines"],
             "Event citation must point to a recorded line for this team and session")
        citation = citation | {"text": draft["lines"][citation["line"]]}
    event = data["event"]
    source = source_for(state, table)
    extra = apply_event(source, table, event)
    saved = {"id": key, "session": table["session"], "source_version": table["version"],
             "ordinal": len(table["events"]) + 1, "type": event["type"], "payload": event,
             "evidence": evidence, "citation": citation, "scene": table["scene"], "time": table["time"], **extra}
    table["events"].append(saved)
    return {"basis": touches(table), "event": saved, "duplicate": False, "next": ["record", "advance"]}


def advance(state, data):
    shape(data, ("team", "expected", "confirmation"))
    need(data["confirmation"] == "gm", "Session transition requires GM confirmation")
    table = find(state["tables"], data["team"], "team")
    current(table, data["expected"])
    table["archive"].append({"kind": "session_close", "session": table["session"], "scene": table["scene"],
                             "version": table["version"], "last_event": len(table["events"]),
                             "plan": table["plan"], "attendance": table["attendance"]})
    table["session"] += 1
    table["plan"] = dict(EMPTY_PLAN)
    table["attendance"] = []
    table["visited"] = [table["scene"]]
    table["time"] = None
    table["absence_allowed"] = []
    invalidate_release(table)
    return {"basis": touches(table), "scene": table["scene"], "next": ["draft-note", "configure", "inspect"]}
