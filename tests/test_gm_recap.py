"""Standalone Markdown projection against a real, fictional Tablebranch history."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import sqlite3
from unittest.mock import patch

from examples.gm_recap import write_recap
from tablebranch import Project, ProjectError
from tablebranch.campaign_demo import campaign_demo
from tablebranch.demo import fixture


class Recap(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.output = self.root / "private"
        self.db = self.root / "campaign" / "campaign.sqlite"

    def test_one_team_after_restart_corrected_ruling_and_markdown(self):
        campaign_demo(self.db.parent)
        project = Project(self.db)
        team = "cormorant"
        project.run("ruling", id="tide", team=team, action="correction", confirmation="gm",
                    request="reread", expected=project.run("inspect", team=team)["basis"]["revision"],
                    evidence="private-gm-evidence", text="판독 보류\n![[secret]] [link](https://example.org) <script> ￭ #tag 1d20+3 1d20-3")
        project.run("advance", team=team, request="resume", confirmation="gm",
                    expected=project.run("inspect", team=team)["basis"]["revision"])
        original = self.db.read_bytes()
        note = write_recap(self.db, team, self.output)
        self.assertEqual(list(self.output.iterdir()), [note])
        body = note.read_text(encoding="utf-8")
        self.assertIn("GM ONLY", body)
        self.assertLess(body.index("Check the GM ledger for exact rulings and dice notation"), body.index("## Rulings"))
        self.assertIn("drops signs, punctuation and formatting", body)
        self.assertIn("1d20 3 1d20 3", body)
        self.assertIn("Session 2", body)
        self.assertIn("visit-counter", body)
        self.assertIn("counter-play-2", body)
        self.assertLess(body.index("visit-counter"), body.index("counter-play-2"))
        self.assertIn("result (earlier) · 판독 성공", body)
        self.assertIn("correction (latest) · 판독 보류", body)
        self.assertEqual(body.count("correction (latest)"), 1)
        for marker in ("![[", "](https", "example.org", "<script>", "#tag", "private-gm-evidence",
                       "heron", "등대지기", "knowledge", "witness", "world-update"):
            self.assertNotIn(marker, body)
        other = write_recap(self.db, "heron", self.root / "second").read_text(encoding="utf-8")
        self.assertNotIn("counter-play", other)
        self.assertNotIn("tide", other)
        self.assertNotIn("판독", other)
        self.assertIn("issue", other)
        self.assertEqual(self.db.read_bytes(), original)

    def test_successful_rehearsal_does_not_enter_the_recap(self):
        self.db.parent.mkdir()
        project = Project.create(self.db)
        source = fixture()["source"]
        source["routes"]["trial-only"] = {"from": "square", "to": "vault", "title": "Unplayed"}
        project.run("import", request="example", adventure="fog", version="v1", source=source)
        project.run("create-team", request="create", adventure="fog", version="v1",
                    team="fox", label="Fox", players={})
        preview = project.run("simulate", team="fox", steps=[{"route": "trial-only"}])
        self.assertTrue(preview["committable"])
        report = write_recap(self.db, "fox", self.output).read_text(encoding="utf-8")
        self.assertNotIn("trial-only", report)
        self.assertNotIn("vault", report)
        self.assertIn("No recorded route transitions", report)
        self.assertIn("No recorded rulings", report)

    def test_paginated_activity_uses_one_team_and_keeps_request_pending(self):
        campaign_demo(self.db.parent)
        project = Project(self.db)
        project.run("ruling", id="open", team="cormorant", action="request", confirmation="gm",
                    request="pending", expected=project.run("inspect", team="cormorant")["basis"]["revision"],
                    text="Next check")
        original = Project.run
        cursors = []

        def tiny_page(instance, op, **fields):
            self.assertEqual(op, "session-feed")
            self.assertEqual(fields["team"], "cormorant")
            cursors.append(fields["after"])
            return original(instance, op, **fields | {"limit": 1})

        with patch.object(Project, "run", tiny_page):
            note = write_recap(self.db, "cormorant", self.output).read_text(encoding="utf-8")
        self.assertGreater(len(cursors), 1)
        self.assertEqual(note.count("counter-play-1"), 1)
        self.assertEqual(note.count("request (pending) · Next check"), 1)

    def test_bad_source_unknown_team_and_existing_paths(self):
        with self.assertRaises(FileNotFoundError):
            write_recap(self.db, "heron", self.output)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.output.exists())
        campaign_demo(self.db.parent)
        before = self.db.read_bytes()
        with self.assertRaises(ProjectError):
            write_recap(self.db, "nonexistent", self.output)
        self.assertFalse(self.output.exists())
        self.output.mkdir()
        existing = self.output / "gm-recap.md"
        existing.write_bytes(b"GM's original copy")
        with self.assertRaises(FileExistsError):
            write_recap(self.db, "heron", self.output)
        self.assertEqual(existing.read_bytes(), b"GM's original copy")
        self.assertEqual(self.db.read_bytes(), before)
        damaged = self.root / "broken.sqlite"
        damaged.write_bytes(b"not a project")
        with self.assertRaises(sqlite3.DatabaseError):
            write_recap(damaged, "heron", self.root / "unavailable")
        self.assertFalse((self.root / "unavailable").exists())


if __name__ == "__main__":
    unittest.main()
