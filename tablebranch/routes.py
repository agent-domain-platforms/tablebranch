"""Bounded searches over declared monotone scene transitions."""

from collections import deque

from .model import need


def attending_characters(table):
    return {table["characters"][player] for player in table["attendance"] if player in table["characters"]}


def character_facts(table):
    return {fact for character in attending_characters(table)
            for fact in table["knowledge"].get(character, [])}


def atoms_check(condition, view):
    kind, value = next(iter(condition.items()))
    valid, unknown = view[kind]
    if value in valid:
        return True
    return None if value in unknown else False


def combine(values, *, any_of):
    if any_of:
        return True if True in values else None if None in values else False
    return False if False in values else None if None in values else True


def check_edge(edge, table, items):
    present = attending_characters(table)
    absent = {key for key, slot in table["inventory"].items() if slot["owner"] not in present}
    time = table["time"]
    expired = {key for key, slot in table["inventory"].items()
               if slot["expires"] is not None and time is not None and time >= slot["expires"]}
    unknown_items = set(table["unknown_items"])
    if table["absence"] == "unknown":
        unknown_items.update(absent)
    if time is None:
        unknown_items.update(key for key, slot in table["inventory"].items() if slot["expires"] is not None
                             and (key not in absent or table["absence"] == "unknown" or
                                  key in table["absence_allowed"]))
    all_of = [{"item": item} for item in edge.get("items", [])]
    all_of += [{"fact": fact} for fact in edge.get("facts", [])]
    all_of += edge.get("all", [])
    if "expires" in edge:
        all_of.append({"before": edge["expires"]})
    any_of = edge.get("any", [])
    deadlines = {c["before"] for c in all_of + any_of if "before" in c}
    view = {
        "item": (items, unknown_items - expired),
        "fact": (character_facts(table), set(table["unknown_facts"])),
        "flag": ({key for key, value in table["flags"].items() if value},
                 {c["flag"] for c in edge.get("all", []) + edge.get("any", [])
                  if "flag" in c and table["flags"].get(c["flag"]) is None}),
        "before": ({deadline for deadline in deadlines if time is not None and time < deadline},
                   deadlines if time is None else set()),
    }
    missing = [c for c in all_of if atoms_check(c, view) is False]
    unknown = [c for c in all_of if atoms_check(c, view) is None]
    any_result = combine([atoms_check(c, view) for c in any_of], any_of=True) if any_of else True
    status = combine([False if missing else None if unknown else True, any_result], any_of=False)
    reasons = {"missing": missing, "unknown": unknown, "any": any_of if any_result is not True else [],
               "choice": bool(edge.get("choice") or edge.get("uncertain") or edge.get("issue"))}
    return status, reasons


def usable_items(table):
    present = attending_characters(table)
    return frozenset(key for key, slot in table["inventory"].items()
                     if (slot["owner"] in present or key in table["absence_allowed"]) and
                     (slot["expires"] is None or
                      table["time"] is not None and table["time"] < slot["expires"]))


def search(source, table, plan):
    routes = source["routes"] | plan["routes"]
    initial = table["scene"], usable_items(table), False, False
    queue = deque([initial])
    paths = {initial: []}
    options = {}
    goals = []
    earned = set(initial[1])
    while queue:
        current = queue.popleft()
        scene, items, conditional, uncertain = current
        if scene == source["goal"]:
            goals.append(current)
        for key, edge in routes.items():
            if edge["from"] != scene:
                continue
            status, reasons = check_edge(edge, table, items)
            if edge.get("issue") and edge["issue"] in table["inventory"]:
                status = False
                reasons["already_issued"] = True
            rank = 2 if status is True else 1 if status is None else 0
            if key not in options or rank > options[key][0]:
                options[key] = rank, reasons
            if status is False:
                continue
            after = items | {edge["issue"]} if edge.get("issue") else items
            if status is True and not uncertain:
                earned.update(after)
            next_state = edge["to"], after, conditional or reasons["choice"], uncertain or status is None
            if next_state not in paths:
                need(len(paths) < 10000, "Route state limit exceeded")
                paths[next_state] = paths[current] + [key]
                queue.append(next_state)
    best = min(goals, key=lambda g: (g[3], g[2], len(paths[g])), default=None)
    status = "blocked"
    if best is not None:
        status = "unknown" if best[3] else "conditional" if best[2] else "possible"
    questions = []
    if table["absence"] == "unknown" and any(
        slot["owner"] not in attending_characters(table) for slot in table["inventory"].values()
    ) and status == "unknown":
        questions.append("May the table use an absent character's item?")
    if table["time"] is None and (status == "unknown" or
                                   any(slot["expires"] is not None for slot in table["inventory"].values())):
        questions.append("What is the current in-game time?")
    locked = []
    for key, edge in routes.items():
        if "issue" not in edge or edge["issue"] in earned:
            continue
        no_issue_routes = [r for r in routes.values() if r.get("issue") != edge["issue"]]
        dependent = any(
            r["to"] == edge["from"] and edge["issue"] in
            r.get("items", []) + [c["item"] for c in r.get("all", []) if "item" in c]
            for r in no_issue_routes
        )
        if dependent and not any(state[0] == edge["from"] for state in paths):
            locked.append(key)
        if edge["issue"] in edge.get("items", []) or {"item": edge["issue"]} in edge.get("all", []):
            locked.append(key)
    return {"status": status, "path": paths[best] if best else None,
            "reached_goal": initial[0] == source["goal"], "guaranteed_completion": initial[0] == source["goal"],
            "options": {key: {"status": ["blocked", "unknown", "possible"][rank], **reason}
                        for key, (rank, reason) in options.items()}, "self_locked": sorted(set(locked)),
            "questions": questions,
            "unreached_scenes": sorted(set(source["scenes"]) - {state[0] for state in paths})}
