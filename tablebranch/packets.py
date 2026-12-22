"""Recipient-specific text output and independently reread GM handoff packages."""

from hashlib import sha256
import re
import tempfile
import unicodedata
from pathlib import Path

from .model import allowed, identifier, ids, need, shape
from .storage import dump, parse


def check_text(value, terms):
    folded = unicodedata.normalize("NFKC", value).casefold()
    for term in terms:
        marker = unicodedata.normalize("NFKC", term).casefold()
        need(marker not in folded, "Player artifact contains a forbidden phrase")
    need(not re.search(r"(?:\b[a-z][a-z0-9+.-]*://|www\.|\]\s*[\(\[]|^\s*\[[^]]+\]:|<[^>]+>|!\[)", folded, re.M),
         "Player artifacts support plain text without links or attachments")
    need(all(c in "\n\t" or not unicodedata.category(c).startswith("C") for c in value),
         "Unsupported control character in player artifact")


def validate_material(source, material):
    terms = [] if material["visibility"] == "personal" else source["secret_terms"]
    check_text(material["title"], terms)
    check_text(material["body"], terms)


def material_text(source, material, ordinal):
    validate_material(source, material)
    name = f"material-{ordinal:04d}.txt"
    body = material["title"] + "\n\n" + material["body"] + "\n"
    check_text(name, source["secret_terms"])
    check_text(body, [] if material["visibility"] == "personal" else source["secret_terms"])
    return name, body


def groups_for(table, material, recipients):
    if material["visibility"] == "table" and set(recipients) == set(table["attendance"]):
        return ["common"]
    return sorted(recipients)


def preview_materials(source, table, plan):
    views = {}
    for index, (key, recipients) in enumerate(sorted(plan["prepare"].items()), 1):
        material = source["handouts"][key]
        name, body = material_text(source, material, index)
        for audience in groups_for(table, material, recipients):
            views.setdefault(audience, {})[name] = {"text": body, "scene": material.get("scene"),
                                                    "preview_only": True}
    return views


def ready_materials(source, table, audience, stage):
    need(audience == "common" or audience in table["attendance"], "Packet unavailable")
    need(stage in ("ready", "delivered"), "Unsupported packet stage")
    files = {}
    if stage == "ready":
        need(table["prepared_epoch"] == table["release_epoch"], "Preparation requires current GM approval")
        entries = [(key, source["handouts"][key], recipients, index)
                   for index, (key, recipients) in enumerate(sorted(table["plan"]["prepare"].items()), 1)]
    else:
        selected = [event for event in table["events"] if event["session"] == table["session"]
                    and "snapshot" in event and event["type"] in ("reveal", "correction")]
        for event in selected[:]:
            if event.get("corrects"):
                # Supersession applies only to recipients confirmed for the correction.
                # Keep earlier snapshots for anyone else who still needs their own copy.
                selected = [old | {"recipients": sorted(set(old["recipients"]) - set(event["recipients"]))}
                            if old["id"] == event["corrects"] else old for old in selected]
        entries = [(event["payload"]["material"], event["snapshot"], event["recipients"], event["ordinal"])
                   for event in selected]
    for key, material, people, index in entries:
        if key not in source["handouts"] or source["handouts"][key]["visibility"] != material["visibility"]:
            continue
        if material.get("scene") and material["scene"] not in table["visited"]:
            continue
        recipients = sorted(set(people) & set(table["attendance"]) & set(table["permissions"].get(key, [])))
        if not recipients or (stage == "ready" and recipients != sorted(people)):
            continue
        if audience not in groups_for(table, material, recipients):
            continue
        allowed(source, table, key, recipients)
        name, body = material_text(source, material, len(files) + 1)
        files[name] = body
    need(files, "Packet unavailable")
    return files


def read_directory(directory, expected):
    directory = Path(directory)
    need(directory.is_dir() and not directory.is_symlink() and not directory.is_junction(),
         "Expected a real packet directory")
    entries = list(directory.iterdir())
    need({entry.name for entry in entries} == expected.keys(), "Unexpected or missing packet entries")
    for entry in entries:
        need(entry.is_file() and not entry.is_symlink(), "Unexpected packet entry type")
        need(entry.read_bytes() == expected[entry.name].encode("utf-8"), "Packet content differs from approved material")
    return {"verified": True, "files": sorted(expected)}


def write_directory(directory, expected):
    directory = Path(directory)
    with tempfile.TemporaryDirectory(prefix=".tablebranch-", dir=directory.parent) as temporary:
        staging = Path(temporary) / "packet"
        staging.mkdir()
        for name, content in expected.items():
            (staging / name).write_bytes(content.encode("utf-8"))
        read_directory(staging, expected)
        need(not directory.exists() and not directory.is_symlink(), "Output path already exists")
        staging.rename(directory)
    return read_directory(directory, expected)


def asset_files(source, root):
    if root is not None:
        root = Path(root)
    for key, asset in source.get("assets", {}).items():
        content = None
        path = root / asset["filename"] if root is not None else None
        if path is not None and not root.is_symlink() and not root.is_junction() and path.is_file() and not path.is_symlink():
            try:
                if path.stat().st_size <= 1_000_000:
                    raw = path.read_bytes()
                    if sha256(raw).hexdigest() == asset["sha256"]:
                        content = raw.decode("utf-8")
            except (OSError, UnicodeError):
                pass
        yield key, asset, content


def asset_status(source, root):
    return {key: "verified" if content is not None else "missing_or_changed"
            for key, _, content in asset_files(source, root)}


def handoff_files(state, data):
    from .project import revision

    need(data["confirmation"] == "gm", "GM must confirm a source-only handoff")
    source = revision(state, data["adventure"], data["version"])
    assets = ids(data["assets"], source.get("assets", {}))
    out = {}
    document = {**source, "assets": {key: source["assets"][key] for key in assets}}
    for key, asset, content in asset_files(document, data.get("asset_root")):
        need(asset["share"] and content is not None, "Selected asset is unavailable or not approved for handoff")
        need(asset["filename"] != "manifest.txt", "Reserved asset name")
        out[asset["filename"]] = content
    out["source.json"] = dump(document) + "\n"
    out["manifest.txt"] = dump({name: sha256(text.encode("utf-8")).hexdigest()
                               for name, text in sorted(out.items())}) + "\n"
    return {"adventure": data["adventure"], "version": data["version"]}, out


def publish(storage, operation, data, snapshot):
    from .project import current, fingerprint

    if operation in ("verify", "verify-handoff"):
        shape(data, ("artifact", "directory"), ("asset_root",))
        with storage.transaction() as state:
            previous = state["requests"].get(identifier(data["artifact"]), {})
            need(previous.get("operation") == ("export" if operation == "verify" else "handoff")
                 and "result" in previous, "Completed artifact unavailable")
            return read_directory(data["directory"], previous["files"]) | artifact_state(state, previous, data)
    if operation == "export":
        shape(data, ("request", "team", "expected", "audience", "stage", "directory"), ("asset_root",))
    else:
        shape(data, ("request", "adventure", "version", "confirmation", "assets", "directory"), ("asset_root",))
    key = identifier(data["request"])
    supplied = Path(data["directory"]).absolute()
    need(not supplied.is_symlink() and not supplied.is_junction(), "Output path cannot be a link")
    directory = supplied.resolve()
    digest = fingerprint([operation, data | {"directory": str(directory)}])
    with storage.transaction() as state:
        old = state["requests"].get(key)
        if old is None:
            need(not any(item.get("directory") == str(directory) for item in state["requests"].values()),
                 "Output directory already reserved")
            need(not directory.exists(), "Output directory already exists")
            if operation == "export":
                team = state["tables"].get(data["team"])
                need(team is not None, "Packet unavailable")
                current(team, data["expected"])
                from .project import source_for
                need(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", directory.name), "Use a neutral output directory name")
                source = source_for(state, team)
                check_text(directory.name, source["secret_terms"])
                assets = asset_status(source, data.get("asset_root")) if data["stage"] == "ready" else {}
                need(all(value == "verified" for value in assets.values()), "Approved source assets need verification")
                bound, files = snapshot(state, data["team"], data["audience"], data["stage"])
            else:
                bound, files = handoff_files(state, data)
                assets = {}
            state["requests"][key] = {"digest": digest, "operation": operation, "basis": bound,
                                       "files": files, "directory": str(directory), "assets": assets}
        else:
            need(old["digest"] == digest, "Request ID already used with different inputs")
    with storage.transaction() as state:
        reservation = state["requests"][key]
        expected = reservation["files"]
        if directory.exists():
            result = read_directory(directory, expected)
        else:
            need("result" not in reservation, "Completed artifact is missing")
            if operation == "export":
                current(state["tables"][data["team"]], data["expected"])
                need(artifact_state(state, reservation, data)["status"] == "current",
                     "Approved source assets need verification")
            else:
                _, fresh = handoff_files(state, data)
                need(fresh == expected, "Handoff asset changed")
            result = write_directory(directory, expected)
        reservation["result"] = result
        return result | artifact_state(state, reservation, data) | {
            "artifact": key, "next": ["verify" if operation == "export" else "verify-handoff"]}


def artifact_state(state, reservation, data):
    from .project import basis, source_for

    bound = reservation["basis"]
    status = "immutable_source_revision"
    if reservation["operation"] == "export":
        table = state["tables"][bound["team"]]
        status = "historical"
        if bound == basis(table):
            status = "current"
            if reservation["assets"] and reservation["assets"] != asset_status(
                source_for(state, table), data.get("asset_root")
            ):
                status = "assets_unverified"
    return {"basis": bound, "status": status}


def verify_portable_handoff(directory):
    """Reread a GM handoff without a project. Integrity only; confirm provenance separately."""
    from .model import validate_source

    root = Path(directory)
    need(root.is_dir() and not root.is_symlink() and not root.is_junction(), "Invalid handoff directory")
    for entry in root.iterdir():
        need(entry.is_file() and not entry.is_symlink() and entry.stat().st_size <= 1_000_000,
             "Unsupported handoff entry")
    manifest = parse((root / "manifest.txt").read_bytes().decode("utf-8"))
    source = parse((root / "source.json").read_bytes().decode("utf-8"))
    validate_source(source)
    declared = {asset["filename"]: asset["sha256"] for asset in source.get("assets", {}).values()}
    need(all(asset["share"] for asset in source.get("assets", {}).values()), "Asset lacks transfer permission")
    need(isinstance(manifest, dict) and set(manifest) == {"source.json", *declared}, "Unexpected manifest entries")
    need({path.name for path in root.iterdir()} == {"manifest.txt", *manifest}, "Unexpected handoff entries")
    for name, checksum in manifest.items():
        need(sha256((root / name).read_bytes()).hexdigest() == checksum, "Handoff digest mismatch")
        need(name not in declared or declared[name] == checksum, "Handoff asset differs from source declaration")
    return {"verified": True, "files": sorted(manifest), "source": source, "next": ["import"]}
