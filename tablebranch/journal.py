"""Foundry v13 world JournalEntry text exchange, GM scope only."""

from html import escape
from html.parser import HTMLParser
import re

from .campaign import stamp, team_for
from .model import identifier, ids, need, shape, string
from .project import fingerprint

SAFE_TAGS = {"p", "br", "strong", "b", "em", "i", "u", "ul", "ol", "li", "blockquote",
             "h1", "h2", "h3", "h4", "h5", "h6", "code", "pre"}
BLOCKS = {"br", "p", "li", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6"}


def plain(value):
    string(value)
    need(not re.search(r"@\w+\s*\[|\[\[|[\x00-\x08\x0b-\x1f\x7f]", value), "Active journal text is unsupported")
    return value


def title_text(value):
    plain(value)
    need(not any(char in value for char in "<>"), "Journal titles must be plain text")
    return value


class TextReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        need(tag in SAFE_TAGS and not attrs, "Unsupported journal markup or attributes")
        if tag != "br":
            self.stack.append(tag)
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        need(bool(self.stack) and self.stack.pop() == tag, "Unbalanced journal markup")
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, literal):
        self.parts.append(literal)

    def reject(self, *_):
        need(False, "Unsupported journal metadata in HTML")

    handle_comment = handle_decl = handle_pi = unknown_decl = reject


def decode_page(page):
    need(isinstance(page, dict) and page.get("type") == "text", "Selected page is not a text page")
    text = page.get("text")
    need(isinstance(text, dict) and type(text.get("format")) is int and text["format"] == 1,
         "Only HTML-format journal text pages are supported")
    need(not page.get("src") and not page.get("system"), "Media or system-specific text pages are unsupported")
    parser = TextReader()
    parser.feed(string(text.get("content")))
    parser.close()
    need(not parser.stack, "Unbalanced journal markup")
    lines = [line.strip() for line in "".join(parser.parts).splitlines()]
    return {"title": title_text(page.get("name")), "body": plain("\n".join(line for line in lines if line))}


def select_pages(indexes, pages):
    need(isinstance(indexes, list) and 0 < len(indexes) <= 100 and
         all(type(i) is int and 0 <= i < len(pages) for i in indexes) and len(set(indexes)) == len(indexes),
         "Select one to 100 unique available page indexes")
    return [pages[i] for i in indexes]


def journal_import(state, data):
    shape(data, ("team", "expected", "confirmation", "id", "document", "pages"))
    table = team_for(state, data, writing=True)
    key = identifier(data["id"])
    document = data["document"]
    need(isinstance(document, dict) and isinstance(document.get("pages"), list) and
         document.get("documentName", "JournalEntry") == "JournalEntry", "Expected a world JournalEntry JSON object")
    selected = select_pages(data["pages"], document["pages"])
    pages = [decode_page(page) for page in selected]
    source_ids = [page["_id"] for page in selected if "_id" in page]
    need(all(isinstance(key, str) and re.fullmatch("[A-Za-z0-9]{16}", key) for key in source_ids)
         and len(source_ids) == len(set(source_ids)), "Selected page IDs are invalid or repeated")
    bundle = {"title": title_text(document.get("name")), "pages": pages}
    digest = fingerprint(bundle)
    imports = table.setdefault("journals", {})
    old = imports.get(key)
    if old is not None:
        need(old["fingerprint"] == digest, "Journal ID already holds different selected content")
        return {"id": key, "revision": table["revision"], "duplicate": True, "next": ["journal-export"]}
    imports[key] = bundle | {"fingerprint": digest}
    table["revision"] += 1
    stamp(table, "journal", {"id": key, "pages": len(pages)})
    return {"id": key, "revision": table["revision"], "pages": len(pages),
            "omitted": len(document["pages"]) - len(pages), "duplicate": False,
            "next": ["journal-export"]}


def journal_export(state, data):
    shape(data, ("team", "confirmation"), ("id", "pages", "records", "title"))
    table = team_for(state, data)
    need(data["confirmation"] == "gm", "GM confirmation required")
    if "records" in data:
        need("id" not in data and "pages" not in data and "title" in data, "Choose record or imported page export")
        title = title_text(data["title"])
        key = "records"
        pages = record_pages(table, data["records"])
    else:
        need("id" in data and "pages" in data and "title" not in data, "Select an imported journal and its pages")
        key = identifier(data["id"])
        need(key in table.get("journals", {}), "Unknown journal in this team")
        bundle = table["journals"][key]
        title = bundle["title"]
        pages = select_pages(data["pages"], bundle["pages"])
    document = {"name": title, "ownership": {"default": 0}, "flags": {}, "pages": []}
    for index, page in enumerate(pages, 1):
        content = "".join("<p>" + escape(line) + "</p>" for line in plain(page["body"]).splitlines())
        document["pages"].append({"_id": fingerprint([key, index, page])[:16],
                                  "name": title_text(page["title"]), "type": "text",
                                  "title": {"show": True, "level": 1}, "sort": index * 100000,
                                  "ownership": {"default": 0}, "flags": {},
                                  "text": {"format": 1, "content": content}})
    return {"gm_only": True, "revision": table["revision"], "document": document,
            "fingerprint": fingerprint(document), "next": ["journal-import"]}


def record_pages(table, records):
    shape(records, optional=("rulings", "events"))
    rulings = table.get("rulings", {})
    events = {event["id"]: event for event in table["events"]
              if event["type"] in ("choice", "move", "issue", "possess", "transfer")}
    ruling_ids = ids(records.get("rulings", []), rulings)
    event_ids = ids(records.get("events", []), events)
    need(0 < len(ruling_ids) + len(event_ids) <= 100, "Select one to 100 campaign records")
    pages = []
    for key in ruling_ids:
        history = rulings[key]["history"]
        rows = [f"Session {item['session']} · {item['action']}\n{item['text']}" for item in history]
        pages.append({"title": f"Ruling {len(pages) + 1}", "body": "\n".join(rows)})
    for key in event_ids:
        event = events[key]
        payload = event["payload"]
        details = " · ".join(payload[name] for name in ("route", "item", "note") if name in payload)
        pages.append({"title": f"Event {len(pages) + 1}",
                      "body": f"Session {event['session']} · {event['type']}\n{details}"})
    return pages
