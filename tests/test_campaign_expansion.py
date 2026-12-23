"""Campaign expansion across persistence, conditions, and local interchange."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.compare_delivery_csv import compare
from tablebranch import Project, ProjectError
from tablebranch.campaign_demo import campaign_demo


class Campaign(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "campaign"
        self.result = campaign_demo(self.root)
        self.project = Project(self.root / "campaign.sqlite")
        self.team = "cormorant"
        self.serial = 0

    def inspect(self):
        return self.project.run("inspect", team=self.team)

    def change(self, operation, **data):
        self.serial += 1
        return self.project.run(operation, team=self.team, request=f"test-{self.serial}",
                                confirmation="gm", expected=self.inspect()["basis"]["revision"], **data)

    def test_world_history_integrity_and_isolation(self):
        self.change("world-update", evidence="Changed location", changes=[
            {"collection": "entities", "id": "post", "action": "put",
             "value": {"kind": "place", "label": "새 우체국"}},
        ])
        current = self.project.run("world-view", team=self.team)
        self.assertEqual(current["history"][-1]["changes"][0]["before"]["label"], "안개항 우체국")
        with self.assertRaises(ProjectError):
            self.change("world-update", evidence="Would leave a dangling edge", changes=[
                {"collection": "entities", "id": "post", "action": "remove"},
            ])
        self.assertEqual(self.project.run("world-view", team="heron")["entities"], {})
        self.assertEqual(self.project.run("world-view", team=self.team), current)

    def test_simulation_non_destructive_stale_cycle_and_conflict(self):
        original = self.inspect()
        self.assertEqual(self.result["unmet_branch"], "condition_failure")
        self.assertEqual(original["team"]["scene"], "vault")
        steps = [{"route": "door", "requires_flags": {"witness": False}}]
        blocked = self.project.run("simulate", team=self.team, steps=steps)
        self.assertEqual(blocked["issue"]["kind"], "contradictory_flags")
        self.assertEqual(self.inspect(), original)
        plan = {"routes": {"loop": {"from": "vault", "to": "vault", "title": "loop"},
                           "return": {"from": "vault", "to": "counter", "title": "return"}},
                "prepare": {}, "note": ""}
        self.project.run("propose", team=self.team, expected=self.inspect()["basis"]["revision"],
                         request="loop-draft", candidate="loop", plan=plan)
        approval = self.project.run("approve", team=self.team, request="loop-approved",
                                    candidate="loop", confirmation="gm")["approval"]
        self.project.run("commit", team=self.team, request="loop-committed", candidate="loop", approval=approval)
        cycle = self.project.run("simulate", team=self.team, steps=[{"route": "loop"}])
        self.assertEqual(cycle["issue"]["kind"], "repeated_state")
        valid = [{"route": "return"}]
        preview = self.project.run("simulate", team=self.team, steps=valid)
        self.assertTrue(preview["committable"])
        self.change("ruling", id="unrelated", action="request", text="Updated team base")
        original = self.inspect()
        revision = self.inspect()["basis"]["revision"]
        with self.assertRaises(ProjectError):
            self.project.run("apply-simulation", team=self.team, request="bad-sim", expected=revision,
                             confirmation="gm", verification=preview["verification"], id="attempt",
                             evidence="GM", steps=valid)
        self.assertEqual(self.inspect(), original)

    def test_resume_feed_and_ruling_correction(self):
        start = self.project.run("session-feed", team=self.team, limit=3)
        self.assertTrue(start["more"])
        recent = self.project.run("session-feed", team=self.team)
        inputs = {"team": self.team, "expected": self.inspect()["basis"]["revision"],
                  "confirmation": "gm", "id": "tide", "action": "correction", "text": "판독 보류",
                  "evidence": "GM reread", "request": "correct-once"}
        changed = self.project.run("ruling", **inputs)
        reopened = Project(self.root / "campaign.sqlite")
        self.assertEqual(reopened.run("ruling", **inputs), changed)
        delta = reopened.run("session-feed", team=self.team, after=recent["cursor"])
        self.assertEqual([e["details"]["action"] for e in delta["entries"]], ["correction"])
        with self.assertRaises(ProjectError):
            reopened.run("session-feed", team="heron", after=recent["cursor"])
        self.change("advance")
        self.assertEqual(reopened.run("gm-brief", team=self.team)["rulings"]["tide"]["text"], "판독 보류")

    def test_journal_sanitization_scope_and_actual_export(self):
        doc = json.loads((self.root / "journal.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["pages"]), 3)
        self.assertRegex(doc["pages"][0]["_id"], r"^[0-9A-Za-z]{16}$")
        restored = self.change("journal-import", id="review", document=doc, pages=[0])
        self.assertEqual(restored["omitted"], 2)
        with self.assertRaises(ProjectError):
            self.project.run("journal-export", team="heron", confirmation="gm", id="review", pages=[0])
        for bad in ("<section class='secret'>Hidden</section>", "<p>@UUID[Actor.x]</p>",
                    "<p>@Embed[Journal.x]</p>", "<p>[[/roll 1d20]]</p>", "<img src='x'>"):
            doc["pages"][0]["text"]["content"] = bad
            with self.assertRaises(ProjectError):
                self.change("journal-import", id="bad", document=doc, pages=[0])
        with self.assertRaises(ProjectError):
            self.change("journal-import", id="missing", document=doc, pages=[99])

    def test_local_html_and_existing_csv(self):
        label = "오래된 안개항 우체국과 해안 경비가 만나는 아주 긴 장소 이름" * 5 + "<script>"
        self.change("world-update", evidence="Synthetic", changes=[
            {"collection": "entities", "id": "post", "action": "put",
             "value": {"kind": "place", "label": label}},
        ])
        view = self.project.run("visualize", team=self.team, confirmation="gm")["html"]
        self.assertIn("Current scene", view)
        self.assertIn("당직자 만나기 · Visited · outside current search", view)
        self.assertIn("열쇠로 진입 · Visited · outside current search", view)
        self.assertIn("열쇠로 보관실 열기 · outside current search", view)
        self.assertNotIn("열쇠로 보관실 열기 · Visited", view)
        self.assertIn("marker-end=", view)
        self.assertIn("&lt;script&gt;", view)
        self.assertNotIn("<script>", view)
        self.assertNotIn("등대지기는 살아 있다", view)
        report = compare(self.root / "campaign.sqlite", self.root / "deliveries.csv", "heron", 5)
        self.assertFalse(report["needs_review"])

    def test_route_redefinition_does_not_inherit_visited_badge(self):
        plan = {"routes": {"door": {"from": "vault", "to": "square", "title": "같은 ID, 새 경로"}},
                "prepare": {}, "note": ""}
        self.project.run("propose", team=self.team, expected=self.inspect()["basis"]["revision"],
                         request="route-change", candidate="new-door", plan=plan)
        approval = self.project.run("approve", team=self.team, request="route-approval",
                                    candidate="new-door", confirmation="gm")["approval"]
        self.project.run("commit", team=self.team, request="route-commit", candidate="new-door", approval=approval)
        view = self.project.run("visualize", team=self.team, confirmation="gm")["html"]
        self.assertIn("같은 ID, 새 경로 · possible", view)
        self.assertNotIn("같은 ID, 새 경로 · Visited", view)
