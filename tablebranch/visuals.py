"""Self-contained, script-free HTML views of the GM's campaign."""

from collections import deque
from html import escape
import math
import unicodedata

from .campaign import activity, team_for, world
from .model import need, overlay, shape
from .project import fingerprint, source_for
from .routes import search


STYLE = """
:root{font:16px/1.6 system-ui,'Malgun Gothic',sans-serif;color:#18312f;background:#f4f3ec}
body{max-width:1080px;margin:auto;padding:3rem clamp(1rem,5vw,4rem);overflow-wrap:anywhere}
header{background:#163c37;color:#fff;padding:clamp(1rem,4vw,2.75rem);border-radius:24px}
h1,h2,h3{line-height:1.2;margin:.35em 0} h1{font-size:clamp(2rem,6vw,3.7rem)}
nav{display:flex;gap:1rem;flex-wrap:wrap;margin:1rem 0}a{color:#185e56}
section{margin-top:2rem}article{background:white;border:1px solid #b9cbc3;border-radius:14px;padding:1rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(18rem,100%),1fr));gap:.7rem}
.edge{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:.65rem}
.edge div{min-width:0}small,.meta{color:#375956} .label{grid-column:1/-1}
time{font-variant-numeric:tabular-nums}ol{padding-inline-start:1.6rem}li{margin-block:.5rem}
svg{width:1.6rem;height:1.6rem;color:#227268}
.diagram{overflow:auto;background:white;border:1px solid #b9cbc3;border-radius:14px}
.diagram svg{display:block;width:auto;height:auto}
.node{font-size:15px;line-height:1.35;padding:10px;color:#18312f;overflow-wrap:anywhere}
.node b{display:block}.node small{color:#375956}
.diagram-key{font-size:.9rem;margin-bottom:.5rem}
"""


def card_edge(left, right, label):
    arrow = '<svg viewBox="0 0 24 24" aria-label="to" role="img"><path d="M2 12h18m-7-6 7 6-7 6" fill="none" stroke="currentColor" stroke-width="2"/></svg>'
    return f'<article class="edge"><div>{escape(left)}</div>{arrow}<div>{escape(right)}</div><small class="label">{escape(label)}</small></article>'


def listed(items):
    return "".join(items) or "<p>No records available.</p>"


def graph_view(nodes, links, prefix, start=None, selected=None):
    """Lay out one shared node per object; keep feedback and converging edges."""
    if not nodes:
        return "<p>No nodes available.</p>"
    outgoing = {}
    for origin, destination, _, _ in links:
        outgoing.setdefault(origin, []).append(destination)
    layers = {}
    queue = deque([(start, 0)] if start in nodes else [])
    while queue:
        key, depth = queue.popleft()
        if key in layers:
            continue
        layers[key] = depth
        queue.extend((destination, depth + 1) for destination in outgoing.get(key, []))
    fallback = max(layers.values(), default=-1) + 1
    for index, key in enumerate(nodes):
        if key not in layers:
            layers[key] = fallback + index % min(3, len(nodes))
    heights = {}
    positions = {}
    for key, label in nodes.items():
        layer = layers[key]
        units = sum(2 if unicodedata.east_asian_width(c) in "FWA" else 1 for c in label)
        height = 58 + 22 * max(0, math.ceil(units / 20) - 1)
        x, y = 30 + layer * 290, heights.get(layer, 40)
        positions[key] = x, y, height
        heights[layer] = y + height + 48
    width = max(x for x, _, _ in positions.values()) + 235
    height = max(heights.values()) + 20
    colors = {"blocked": "#a3352c", "unknown": "#8e640f", "possible": "#237565",
              "outside current search": "#667672", "visited": "#2455a4", "relationship": "#237565"}
    drawing = [f'<defs><marker id="{prefix}-arrow" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
               '<path d="M0 0L10 5L0 10Z" fill="#425e57"/></marker></defs>']
    for index, (origin, destination, label, state) in enumerate(links):
        x, y, h = positions[origin]
        a, b, size = positions[destination]
        sy, dy = y + h // 2, b + size // 2
        if a > x:
            middle = (x + 192 + a) // 2
            path = f"M{x+192},{sy} C{middle},{sy} {middle},{dy} {a},{dy}"
        else:
            gutter = max(12, min(y, b) - 12 - 4 * (index % 5))
            path = f"M{x+192},{sy} H{x+210} V{gutter} H{a-12} V{dy} H{a}"
        dash = ' stroke-dasharray="7 4"' if state in ("blocked", "unknown", "outside current search") else ""
        drawing.append(f'<path d="{path}" fill="none" stroke="{colors[state]}" stroke-width="2"'
                       f'{dash} marker-end="url(#{prefix}-arrow)"><title>{escape(label)} · {state}</title></path>')
    for key, label in nodes.items():
        x, y, size = positions[key]
        fill = "#d9efe4" if key == selected else "#f4f8f6"
        status = "Current scene" if key == selected else ""
        drawing.append(f'<rect x="{x}" y="{y}" width="192" height="{size}" rx="12" fill="{fill}" stroke="#468375"/>'
                       f'<foreignObject x="{x}" y="{y}" width="192" height="{size}">'
                       f'<div xmlns="http://www.w3.org/1999/xhtml" class="node"><b>{escape(label)}</b>'
                       f'<small>{status}</small></div></foreignObject>')
    return (f'<div class="diagram" tabindex="0" aria-label="{prefix} diagram, scroll to explore">'
            f'<svg width="{width}" height="{height}" role="img" aria-label="{prefix} network">'
            + "".join(drawing) + "</svg></div>")


def timeline_detail(entry):
    detail = entry["details"]
    if entry["kind"] == "world":
        return "; ".join(f'{item["collection"]}: '
                         f'{(item["before"] or {}).get("label", "New")} → '
                         f'{(item["after"] or {}).get("label", "Removed")}' for item in detail["changes"])
    if entry["kind"] == "ruling":
        return f'{detail["action"]} · {detail["text"]}'
    if entry["kind"] == "record":
        payload = detail["payload"]
        return " · ".join(str(value) for value in (detail["type"], detail.get("scene"), payload.get("route"),
                            payload.get("item"), payload.get("note"), detail.get("corrects")) if value)
    if entry["kind"] == "journal":
        return f'{detail["pages"]} text pages imported'
    return f'Next scene · {detail.get("scene", "")}'


def visualize(state, data):
    shape(data, ("team", "confirmation"))
    table = team_for(state, data)
    need(data["confirmation"] == "gm", "GM confirmation required")
    source = overlay(source_for(state, table), table["plan"])
    lore = world(table)
    entities = lore["entities"]
    edges = listed(card_edge(entities[edge["from"]]["label"], entities[edge["to"]]["label"], edge["label"])
                   for edge in lore["relations"].values())
    world_graph = graph_view({key: node["label"] for key, node in entities.items()},
                             [(edge["from"], edge["to"], edge["label"], "relationship")
                              for edge in lore["relations"].values()], "world")
    nodes = listed(f'<article><small>{escape(obj["kind"])}</small><h3>{escape(obj["label"])}</h3></article>'
                   for obj in entities.values())
    timeline = listed(f'<li><article><small>Session {entry["session"]} · {escape(entry["recorded_at"] or "Imported history")}</small>'
                      f'<h3>{escape(entry["kind"])}</h3><p>{escape(timeline_detail(entry))}</p></article></li>'
                      for entry in activity(table))
    options = search(source, table, table["plan"])["options"]
    traveled = {(event["traversal"]["route"], event["traversal"]["fingerprint"])
                for event in table["events"] if event["source_version"] == table["version"] and "traversal" in event}
    route_rows = []
    for key, edge in (source["routes"] | table["plan"]["routes"]).items():
        availability = options.get(key, {}).get("status", "outside current search")
        visited = (key, fingerprint(edge)) in traveled
        label = edge["title"] + (" · Visited" if visited else "") + " · " + availability
        route_rows.append((edge["from"], edge["to"], label, "visited" if visited else availability))
    scenes = table["scene_history"] | source["scenes"] if "scene_history" in table else source["scenes"]
    graph = listed(card_edge(scenes[origin], scenes[target], label) for origin, target, label, _ in route_rows)
    branch_graph = graph_view(scenes, route_rows,
        "branch", start=source["start"], selected=table["scene"])
    title = escape(table["label"])
    html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} | Tablebranch GM</title><style>{STYLE}</style>
<body><header><p>Tablebranch · GM only</p><h1>{title}</h1><p>Session {table["session"]} · Revision {table["revision"]}</p></header>
<nav><a href="#world">World</a><a href="#history">Timeline</a><a href="#branches">Branches</a></nav>
<main><section id="world"><h2>World relationships</h2>{world_graph}<div class="grid">{nodes}</div><div class="grid">{edges}</div></section>
<section id="history"><h2>Session timeline</h2><ol>{timeline}</ol></section>
<section id="branches"><h2>Scenario branches</h2><p class="diagram-key">Blue: visited · Green: available from current search · Dashed: blocked, unknown, or outside current search</p>{branch_graph}<div class="grid">{graph}</div></section></main></body></html>
"""
    return {"gm_only": True, "revision": table["revision"], "html": html, "next": ["session-feed"]}
