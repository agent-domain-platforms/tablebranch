"""Round-trip checks for the small, source-only JSON Canvas example."""

from itertools import combinations
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.gm_canvas import build, summary, write_canvas
from tablebranch import Project, ProjectError
from tablebranch.campaign_demo import campaign_demo
from tablebranch.demo import fixture


def read_board(path):
    return json.loads(path.read_text(encoding="utf-8"))


class CanvasExample(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "demo" / "campaign.sqlite"
        self.output = self.root / "next"

    def validate_board(self, board):
        self.assertEqual(set(board), {"nodes", "edges"})
        nodes, edges = board["nodes"], board["edges"]
        ids = [item["id"] for item in nodes + edges]
        self.assertEqual(len(ids), len(set(ids)))
        for key in ids:
            self.assertRegex(key, "^[ne][0-9a-f]{15}$")
        self.assertIn("GM ONLY", nodes[0]["text"])
        self.assertIn("ledger", nodes[0]["text"])
        for node in nodes:
            self.assertEqual(set(node), {"id", "x", "y", "width", "height", "text", "color", "type"})
            self.assertEqual(node["type"], "text")
            self.assertIn(node["color"], "123456")
            self.assertTrue(node["text"].strip())
            self.assertTrue(all(type(node[key]) is int for key in ("x", "y", "width", "height")))
            self.assertGreater(min(node["width"], node["height"]), 0)
        for a, b in combinations(nodes, 2):
            self.assertTrue(a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                            or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])
        actual = set()
        for edge in edges:
            self.assertEqual(set(edge), {"id", "fromNode", "toNode", "fromSide", "toSide", "toEnd"})
            self.assertEqual((edge["fromSide"], edge["toSide"], edge["toEnd"]), ("bottom", "top", "arrow"))
            actual.add((edge["fromNode"], edge["toNode"]))
        wanted = set()
        for left in (nodes[1]["x"], nodes[2]["x"]):
            lane = sorted((n for n in nodes[1:] if n["x"] == left), key=lambda n: n["y"])
            wanted.update((a["id"], b["id"]) for a, b in zip(lane, lane[1:]))
        self.assertEqual(len(edges), len(wanted))
        self.assertEqual(actual, wanted)

    def test_recorded_routes_same_team_correction_and_safe_literal_text(self):
        campaign_demo(self.db.parent)
        project = Project(self.db)
        team = "cormorant"

        def ruling(key, action, text):
            project.run("ruling", team=team, id=key, action=action, text=text, confirmation="gm",
                        request=key + "-" + action, evidence="gm-secret-evidence",
                        expected=project.run("inspect", team=team)["basis"]["revision"])

        ruling("tide", "correction", "1d20+3 1d20-3\n![[note]] [ref](https://example.org) <img> %% #tag "
               "`close` @UUID[actor] \u202e" + "안개항" * 64)
        ruling("second", "request", "다음 회차에 확인")
        project.run("advance", team=team, request="next", confirmation="gm",
                    expected=project.run("inspect", team=team)["basis"]["revision"])
        before = self.db.read_bytes()
        target = write_canvas(self.db, team, self.output)
        self.assertEqual(list(self.output.iterdir()), [target])
        self.assertEqual(target.name, "gm-session.canvas")
        board = read_board(target)
        self.validate_board(board)
        text = "\n".join(node["text"] for node in board["nodes"])
        self.assertIn("Session 2", text)
        self.assertLess(text.index("counter-play-1"), text.index("counter-play-2"))
        self.assertIn("visit-counter", text)
        self.assertIn("result (earlier)", text)
        self.assertIn("correction (latest)", text)
        self.assertIn("request (pending)", text)
        self.assertIn("1d20+3 1d20-3", text)
        self.assertIn("truncated", text)
        self.assertEqual(text.count("`tide`"), 3)
        for fragment in ("[[", "]]", "<img", "https:", "example.org", "#tag", "@UUID", "%%", "\u202e",
                         "gm-secret-evidence", "heron", "등대지기", "witness"):
            self.assertNotIn(fragment, text)
        other = read_board(write_canvas(self.db, "heron", self.root / "other"))
        self.validate_board(other)
        self.assertNotIn("counter-play", str(other))
        self.assertNotIn("tide", str(other))
        self.assertIn("issue", str(other))
        self.assertEqual(self.db.read_bytes(), before)

    def test_rehearsal_without_recorded_play(self):
        self.db.parent.mkdir()
        project = Project.create(self.db)
        source = fixture()["source"]
        source["routes"]["unplayed"] = {"from": "square", "to": "vault", "title": "Preview only"}
        project.run("import", request="source", adventure="sample", version="v1", source=source)
        project.run("create-team", request="team", team="fox", label="Fox", players={},
                    adventure="sample", version="v1")
        example = project.run("simulate", team="fox", steps=[{"route": "unplayed"}])
        self.assertTrue(example["committable"])
        board = read_board(write_canvas(self.db, "fox", self.output))
        self.validate_board(board)
        self.assertNotIn("unplayed", str(board))
        self.assertNotIn("vault", str(board))
        self.assertIn("No recorded transitions", str(board))
        self.assertIn("No recorded rulings", str(board))

    def test_same_route_twice_and_identical_titles_do_not_alias(self):
        rows = []
        for index in range(2):
            rows.append({"session": index + 1, "kind": "record",
                         "details": {"id": f"walk-{index}", "type": "move", "traversal":
                                     {"route": "walk", "from": "east", "to": "west"}}})
            rows.append({"session": index + 1, "kind": "ruling",
                         "details": {"id": f"call-{index}", "action": "request", "text": "Same title"}})
        rows.append({"session": 2, "kind": "record", "details": {
            "id": "amended", "type": "correction", "corrects": "walk-0", "note": "private comment"}})
        with patch("examples.gm_canvas.entries", return_value=iter(rows)):
            board = read_board(write_canvas(self.db, "fox", self.output))
        self.validate_board(board)
        body = "\n".join(n["text"] for n in board["nodes"])
        self.assertEqual(body.count("Same title"), 2)
        self.assertEqual(body.count("`walk`"), 2)
        self.assertIn("Amendment to `walk-0`", body)
        self.assertNotIn("private comment", body)

    def test_appended_ruling_between_feed_pages_waits_for_next_snapshot(self):
        campaign_demo(self.db.parent)
        team = "cormorant"
        active = Project(self.db)
        revision = active.run("inspect", team=team)["basis"]["revision"]
        sdk_run = Project.run
        calls = []

        def one_at_a_time(reader, operation, **fields):
            self.assertEqual(operation, "session-feed")
            self.assertEqual(fields["team"], team)
            calls.append(fields["after"])
            page = sdk_run(reader, operation, **fields | {"limit": 1})
            if len(calls) == 1:
                sdk_run(active, "ruling", team=team, id="late", action="request",
                        expected=revision, request="late-question", confirmation="gm", text="Late arrival")
            return page

        with patch.object(Project, "run", one_at_a_time):
            snapshot = read_board(write_canvas(self.db, team, self.output))
        self.assertGreater(len(calls), 1)
        self.assertNotIn("Late arrival", str(snapshot))
        self.assertIn("counter-play-2", str(snapshot))
        resumed = read_board(write_canvas(self.db, team, self.root / "later"))
        self.assertIn("Late arrival", str(resumed))
        self.assertEqual(str(resumed).count("counter-play-2"), 1)

    def test_limits_and_rejected_inputs(self):
        self.assertNotIn("truncated", summary("강" * 96))
        self.assertIn("truncated", summary("강" * 97))
        self.assertNotIn("javascript:", summary("javascript:alert(1)"))
        with self.assertRaises(ValueError):
            build("bad[[link]]", [])
        with self.assertRaises(ValueError):
            build("fox", [{"kind": "record", "session": True, "details": {}}])
        with self.assertRaises(FileNotFoundError):
            write_canvas(self.db, "unknown", self.output)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.output.exists())
        self.db.parent.mkdir()
        self.db.write_bytes(b"not sqlite")
        with self.assertRaises(sqlite3.DatabaseError):
            write_canvas(self.db, "fox", self.output)
        self.assertFalse(self.output.exists())

    def test_existing_directory_and_missing_team_leave_inputs_intact(self):
        campaign_demo(self.db.parent)
        before = self.db.read_bytes()
        with self.assertRaises(ProjectError):
            write_canvas(self.db, "nonexistent", self.output)
        self.assertFalse(self.output.exists())
        self.output.mkdir()
        old = self.output / "gm-session.canvas"
        old.write_bytes(b"earlier output")
        with self.assertRaises(FileExistsError):
            write_canvas(self.db, "heron", self.output)
        self.assertEqual(old.read_bytes(), b"earlier output")
        self.assertEqual(self.db.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
