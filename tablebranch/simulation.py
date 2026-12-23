"""Rehearse an ordered branch on a detached team state and confirm by fingerprint."""

from copy import deepcopy

from .campaign import stamp, team_for
from .events import apply_event, record
from .model import ProjectError, catalog, identifier, need, shape, string
from .project import basis, fingerprint, source_for


def evaluate(state, data):
    table = team_for(state, data)
    source = source_for(state, table)
    steps = data["steps"]
    need(isinstance(steps, list) and 0 < len(steps) <= 100, "Expected one to 100 selected steps")
    scratch = deepcopy(table)
    progression = []
    visited = {signature(scratch)}
    issue = None
    for index, step in enumerate(steps, 1):
        shape(step, ("route",), ("holder", "set_flags", "requires_flags"))
        identifier(step["route"])
        requirements = step.get("requires_flags", {})
        effects = step.get("set_flags", {})
        for flags in (requirements, effects):
            catalog(flags)
            need(all(type(value) is bool for value in flags.values()), "Flags must be true or false")
        if any(scratch["flags"].get(key) is not value for key, value in requirements.items()):
            issue = {"step": index, "kind": "contradictory_flags"}
            break
        edge = (source["routes"] | scratch["plan"]["routes"]).get(step["route"])
        if not edge or edge["from"] != scratch["scene"]:
            issue = {"step": index, "kind": "disconnected_route"}
            break
        event = {"type": "issue" if edge.get("issue") else "move", "route": step["route"]}
        if "holder" in step:
            event["holder"] = step["holder"]
        try:
            apply_event(source, scratch, event)
        except ProjectError as error:
            issue = {"step": index, "kind": "condition_failure", "reason": str(error)}
            break
        scratch["flags"].update(effects)
        current = signature(scratch)
        if current in visited:
            issue = {"step": index, "kind": "repeated_state"}
            break
        visited.add(current)
        progression.append({"step": index, "event": event, "scene": scratch["scene"],
                            "inventory": deepcopy(scratch["inventory"]), "flag_effects": effects})
    summary = {"gm_only": True, "basis": basis(table), "steps": progression, "issue": issue,
               "scene": progression[-1]["scene"] if progression else table["scene"],
               "committable": issue is None}
    summary["verification"] = fingerprint([basis(table), data["steps"], progression, issue])
    return summary


def signature(table):
    return fingerprint([table["scene"], table["flags"], table["inventory"]])


def simulate(state, data):
    shape(data, ("team", "steps"))
    return evaluate(state, data) | {"next": ["apply-simulation"]}


def apply_simulation(state, data):
    shape(data, ("team", "steps", "expected", "confirmation", "verification", "id", "evidence"))
    table = team_for(state, data, writing=True)
    evidence = string(data["evidence"])
    key = identifier(data["id"])
    result = evaluate(state, data)
    need(result["committable"] and result["verification"] == data["verification"], "Simulation failed or is stale")
    used = {item["id"] for item in table["events"]}
    for sequence, step in enumerate(result["steps"], 1):
        event_id = identifier(f"{key}-{sequence}")
        need(event_id not in used, "Play event identifier already used")
        event = record(state, {"team": table["id"], "expected": table["revision"], "id": event_id,
                               "confirmation": "gm", "evidence": evidence, "event": step["event"]})["event"]
        table["flags"].update(step["flag_effects"])
        if step["flag_effects"]:
            event["flag_effects"] = step["flag_effects"]
        stamp(table, "record", event)
    return {"basis": basis(table), "steps": len(result["steps"]), "next": ["session-feed", "gm-brief"]}
