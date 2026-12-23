"""JSON command line for the same operations as Project.run."""

import argparse
from importlib.resources import files
import json
from pathlib import Path
import sqlite3
import sys

from .demo import run_demo
from .campaign_demo import campaign_demo
from .model import ProjectError, need
from .packets import verify_portable_handoff
from .project import OPERATIONS, Project
from .storage import parse


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ProjectError(message)


def emit(value):
    print(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2))


def main(argv=None):
    parser = Parser(prog="tablebranch", description="Local TRPG session continuity with JSON output")
    parser.add_argument("--db", default="campaign.sqlite", help="Trusted local GM database path")
    parser.add_argument("operation", choices=sorted(OPERATIONS.keys() | {
        "init", "capabilities", "demo", "campaign-demo", "verify-portable"}))
    parser.add_argument("input", nargs="?", help="JSON file, '-' for stdin, or directory for demo/verify-portable")
    parser.add_argument("--output", help="New local file for visualize or journal-export")
    try:
        args = parser.parse_args(argv)
        need(args.output is None or args.operation in ("visualize", "journal-export"),
             "--output is only available for visualize and journal-export")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
        if args.operation == "capabilities":
            need(args.input is None, "capabilities takes no input")
            result = parse(files("tablebranch").joinpath("capabilities.json").read_text(encoding="utf-8"))
        elif args.operation == "init":
            need(args.input is None, "init takes only --db")
            Project.create(args.db)
            result = {"initialized": True, "next": ["import"]}
        elif args.operation in ("demo", "campaign-demo"):
            need(args.input is not None, "Give a new directory for the demonstration")
            result = run_demo(args.input) if args.operation == "demo" else campaign_demo(args.input)
        elif args.operation == "verify-portable":
            need(args.input is not None, "Give a local GM handoff directory")
            result = verify_portable_handoff(args.input)
        else:
            data = {}
            if args.input is not None:
                text = sys.stdin.buffer.read().decode("utf-8-sig") if args.input == "-" else Path(args.input).read_text(encoding="utf-8-sig")
                data = parse(text)
            need(isinstance(data, dict), "Operation input must be a JSON object")
            result = Project(args.db).run(args.operation, **data)
        if args.output is not None:
            with Path(args.output).open("x", encoding="utf-8", newline="\n") as target:
                target.write(result["html"] if args.operation == "visualize" else
                             json.dumps(result["document"], ensure_ascii=False, indent=2) + "\n")
            result = {key: value for key, value in result.items() if key not in ("html", "document")} | {"written": True}
        emit({"ok": True, **result})
        return 0
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as error:
        # JSON decoder and system exceptions can embed raw input, filenames or contents.
        message = str(error) if isinstance(error, ProjectError) else "Input or local storage could not be processed"
        emit({"ok": False, "error": {"kind": type(error).__name__, "message": message}})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
