"""Team-scoped lore, adjudication and resumable activity."""

from copy import deepcopy
from datetime import datetime, timezone

from .model import identifier, need, shape, string


def team_for(state, data, *, writing=False):
    team = data["team"]
    need(identifier(team) in state["tables"], "Unknown team")
    table = state["tables"][team]
    if writing:
        need(type(data["expected"]) is int and data["expected"] == table["revision"], "Stale team revision")
        need(data["confirmation"] == "gm", "GM confirmation required")
    return table


def stamp(table, kind, details):
    entries = table.setdefault("campaign_feed", [])
    entries.append({"revision": table["revision"], "session": table["session"],
                    "kind": kind, "recorded_at": datetime.now(timezone.utc).isoformat(),
                    "details": details})


def world_view(state, data):
    shape(data, ("team",))
    table = team_for(state, data)
    return {"gm_only": True, "revision": table["revision"], **world(table)}


def world(table):
    return table.get("world", {"entities": {}, "relations": {}, "history": []})


def world_update(state, data):
    shape(data, ("team", "expected", "confirmation", "changes", "evidence"))
    table = team_for(state, data, writing=True)
    evidence = string(data["evidence"])
    changes = data["changes"]
    need(isinstance(changes, list) and 0 < len(changes) <= 100, "Expected one to 100 changes")
    lore = deepcopy(world(table))
    batch = []
    seen = set()
    for change in changes:
        shape(change, ("collection", "id", "action"), ("value",))
        collection, key = change["collection"], identifier(change["id"])
        need(collection in ("entities", "relations"), "Unknown world collection")
        need((collection, key) not in seen, "Change an object only once in a batch")
        seen.add((collection, key))
        objects = lore[collection]
        previous = objects.get(key)
        if change["action"] == "remove":
            need(previous is not None and "value" not in change, "Object is missing or removal has a value")
            del objects[key]
            value = None
        else:
            need(change["action"] == "put" and "value" in change, "Use put or remove")
            value = change["value"]
            if collection == "entities":
                shape(value, ("kind", "label"), ("note",))
                need(value["kind"] in ("npc", "faction", "place", "event"), "Unsupported entity kind")
                need(previous is None or value["kind"] == previous["kind"], "Entity kind is immutable")
            else:
                shape(value, ("from", "to", "label"), ("note",))
                need(identifier(value["from"]) != identifier(value["to"]), "Relation needs distinct endpoints")
            string(value["label"])
            if "note" in value:
                string(value["note"])
            objects[key] = value
        batch.append({"collection": collection, "id": key, "before": previous, "after": value})
    for edge in lore["relations"].values():
        need(edge["from"] in lore["entities"] and edge["to"] in lore["entities"], "Relation needs endpoints in this team")
    table["revision"] += 1
    history = {"revision": table["revision"], "session": table["session"], "time": table["time"],
               "evidence": evidence, "changes": batch}
    lore["history"].append(history)
    table["world"] = lore
    stamp(table, "world", history)
    return {"revision": table["revision"], "changes": batch, "next": ["world-view", "visualize"]}


def ruling(state, data):
    shape(data, ("team", "expected", "confirmation", "id", "action", "text"), ("evidence",))
    table = team_for(state, data, writing=True)
    key = identifier(data["id"])
    action = data["action"]
    text = string(data["text"])
    rulings = table.setdefault("rulings", {})
    old = rulings.get(key)
    if action == "request":
        need(old is None, "Ruling already exists")
    elif action == "result":
        need(old is not None and old["history"][-1]["action"] == "request", "Ruling is not pending")
    elif action == "correction":
        need(old is not None and old["history"][-1]["action"] != "request", "Ruling needs a result first")
    else:
        need(False, "Unknown ruling action")
    proof = string(data["evidence"]) if "evidence" in data else None
    need(action == "request" or proof is not None, "Outcome requires evidence")
    table["revision"] += 1
    item = {"action": action, "text": text, "evidence": proof, "session": table["session"],
            "revision": table["revision"]}
    rulings.setdefault(key, {"history": []})["history"].append(item)
    stamp(table, "ruling", {"id": key, **item})
    return {"id": key, "revision": table["revision"], "ruling": rulings[key], "next": ["session-feed", "gm-brief"]}


def activity(table):
    covered = {e["details"]["id"] for e in table.get("campaign_feed", []) if e["kind"] == "record"}
    old = [{"revision": 0, "session": item["session"], "kind": "record",
            "recorded_at": None, "details": item}
           for item in table["events"] if item["id"] not in covered]
    return old + table.get("campaign_feed", [])


def session_feed(state, data):
    shape(data, ("team",), ("after", "limit"))
    table = team_for(state, data)
    entries = activity(table)
    cursor = data.get("after", 0)
    if cursor:
        shape(cursor, ("team", "offset"))
        need(cursor["team"] == table["id"], "Cursor belongs to another team")
        cursor = cursor["offset"]
    limit = data.get("limit", 50)
    need(type(cursor) is int and 0 <= cursor <= len(entries) and type(limit) is int and 1 <= limit <= 200,
         "Invalid feed cursor or limit")
    items = entries[cursor:cursor + limit]
    return {"gm_only": True, "team": table["id"], "session": table["session"], "revision": table["revision"],
            "entries": items, "cursor": {"team": table["id"], "offset": cursor + len(items)},
            "more": cursor + len(items) < len(entries), "next": ["session-feed", "gm-brief"]}
