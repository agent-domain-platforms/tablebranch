"""Document validation and declarative route analysis."""

import re


class ProjectError(ValueError):
    """Invalid input, conflicting state, or a rejected operation."""


def need(condition, message):
    if not condition:
        raise ProjectError(message)


def shape(value, required=(), optional=()):
    need(isinstance(value, dict), "Expected an object")
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    need(not missing and not extra, f"Missing fields {sorted(missing)}; unsupported fields {sorted(extra)}")


def identifier(value):
    need(isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", value), "Invalid identifier")
    return value


def string(value):
    need(isinstance(value, str) and bool(value.strip()) and len(value) <= 20000, "Expected nonempty text")
    return value


def ids(values, allowed):
    need(isinstance(values, list), "Expected an identifier list")
    for value in values:
        identifier(value)
    need(len(set(values)) == len(values) and set(values) <= set(allowed), "Duplicate or unknown identifiers")
    return values


def catalog(values):
    need(isinstance(values, dict), "Expected an identifier-keyed object")
    for key in values:
        identifier(key)


def minute(value):
    need(type(value) is int and value >= 0, "Time must be a nonnegative in-game minute")
    return value


def validate_routes(routes, source):
    catalog(routes)
    for route in routes.values():
        shape(route, ("from", "to", "title"),
              ("items", "facts", "issue", "uncertain", "choice", "all", "any", "expires"))
        for key in ("from", "to"):
            need(identifier(route[key]) in source["scenes"], "Unknown scene")
        string(route["title"])
        ids(route.get("items", []), source["items"])
        ids(route.get("facts", []), source["facts"])
        if "issue" in route:
            need(identifier(route["issue"]) in source["items"], "Unknown issued item")
        for key in ("uncertain", "choice"):
            if key in route:
                need(type(route[key]) is bool, f"{key} must be boolean")
        if "expires" in route:
            minute(route["expires"])
            need("issue" in route, "Expiry requires an issued item")
        for mode in ("all", "any"):
            conditions = route.get(mode, [])
            need(isinstance(conditions, list), "Conditions must be a list")
            for condition in conditions:
                shape(condition, optional=("item", "fact", "flag", "before"))
                need(len(condition) == 1, "One predicate per condition")
                kind, value = next(iter(condition.items()))
                if kind == "before":
                    minute(value)
                else:
                    identifier(value)
                    if kind in ("item", "fact"):
                        need(value in source[kind + "s"], "Unknown condition reference")


def validate_source(source):
    shape(source, ("title", "manuscript", "scenes", "characters", "items", "facts",
                   "handouts", "routes", "start", "goal", "secret_terms"), ("evidence", "assets"))
    string(source["title"])
    string(source["manuscript"])
    for group in ("scenes", "characters", "items", "facts"):
        catalog(source[group])
        for label in source[group].values():
            string(label)
    for key in ("start", "goal"):
        need(identifier(source[key]) in source["scenes"], "Unknown start or goal scene")
    catalog(source["handouts"])
    for material in source["handouts"].values():
        shape(material, ("title", "body", "visibility"), ("fact", "scene"))
        string(material["title"])
        string(material["body"])
        need(material["visibility"] in ("table", "personal", "gm"), "Invalid handout visibility")
        if "fact" in material:
            need(identifier(material["fact"]) in source["facts"], "Unknown handout fact")
        if "scene" in material:
            need(identifier(material["scene"]) in source["scenes"], "Unknown handout scene")
    need(isinstance(source["secret_terms"], list), "Expected secret term list")
    for term in source["secret_terms"]:
        string(term)
    validate_routes(source["routes"], source)
    evidence = source.get("evidence", {})
    catalog(evidence)
    for key, lines in evidence.items():
        need(any(key in source[group] for group in ("scenes", "routes", "handouts", "items", "facts", "characters")),
             "Evidence refers to an unknown source object")
        need(isinstance(lines, list) and bool(lines) and all(type(line) is int and
             1 <= line <= len(source["manuscript"].splitlines()) for line in lines),
             "Evidence line is outside the manuscript")
    assets = source.get("assets", {})
    catalog(assets)
    for name, asset in assets.items():
        shape(asset, ("filename", "sha256", "share"))
        need(asset["filename"] == f"{name}.txt", "Assets must have neutral identifier.txt filenames")
        need(isinstance(asset["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", asset["sha256"]),
             "Expected an asset SHA-256")
        need(type(asset["share"]) is bool, "Declare whether the local text asset can be transferred")


def validate_plan(plan, source, table):
    shape(plan, ("routes", "prepare", "note"), ("scenes", "materials", "grants"))
    additions = plan.get("scenes", {})
    materials = plan.get("materials", {})
    grants = plan.get("grants", {})
    catalog(additions)
    catalog(materials)
    catalog(grants)
    need(not (additions.keys() & source["scenes"].keys()), "New scenes require unique IDs")
    need(not (materials.keys() & source["handouts"].keys()), "New materials require unique IDs")
    for name in additions.values():
        string(name)
    need(grants.keys() == materials.keys(), "Each new material needs explicit grants")
    for people in grants.values():
        ids(people, table["players"])
    enriched = overlay(source, plan)
    validate_source(enriched)
    validate_routes(plan["routes"], enriched)
    need(not (source["routes"].keys() & plan["routes"].keys()), "Plan route IDs must be new")
    catalog(plan["prepare"])
    for material, recipients in plan["prepare"].items():
        need(material in enriched["handouts"], "Unknown handout")
        ids(recipients, table["players"])
        allowed(enriched, plan_policy(table, plan), material, recipients)
        need(set(recipients) <= set(table["attendance"]), "Preparation needs attending recipients")
    need(isinstance(plan["note"], str) and len(plan["note"]) <= 20000, "Invalid GM note")


def overlay(source, plan):
    return source | {"scenes": source["scenes"] | plan.get("scenes", {}),
                     "handouts": source["handouts"] | plan.get("materials", {})}


def plan_policy(table, plan):
    return table | {"permissions": table["permissions"] | plan.get("grants", {})}


def allowed(source, table, material, recipients):
    visibility = source["handouts"][material]["visibility"]
    need(bool(recipients) and visibility != "gm", "Handout cannot be shared with these recipients")
    need(set(recipients) <= set(table["permissions"].get(material, [])),
         "Explicit permission is missing for one or more recipients")
