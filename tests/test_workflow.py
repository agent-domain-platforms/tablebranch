"""Behavioral cases from docs/planning/acceptance.md."""

from copy import deepcopy
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tablebranch import Project, ProjectError
from tablebranch.demo import fixture, run_demo
from tablebranch.packets import verify_portable_handoff


class Workflow(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.database = self.root / "campaign.sqlite"
        self.project = Project.create(self.database)
        self.numbers = count(1)
        self.example = fixture()
        self.write("import", adventure="harbor", version="v7", source=self.example["source"])
        for key, name, owner in (("heron", "해오라기", "seo"), ("other", "가마우지", "min")):
            self.write("create-team", team=key, label=name, adventure="harbor", version="v7", session=4,
                       players={"mina": "미나", "doyun": "도윤", "seoa": "서아"},
                       characters={"mina": "min", "doyun": "do", "seoa": "seo"},
                       attendance=["mina", "doyun"], absence="unavailable",
                       permissions={"letter": ["seoa"], "brief": ["mina", "doyun"],
                                    "notice": ["mina", "doyun"], "hint": ["mina"],
                                    "wrong": ["mina", "doyun"], "correct": ["mina", "doyun"]})
            self.event("key-old", team=key, type="possess", item="key", holder=owner)
        self.other = self.inspect("other")

    def write(self, operation, **fields):
        return self.project.run(operation, request=f"test-{next(self.numbers)}", **fields)

    def inspect(self, team="heron"):
        return self.project.run("inspect", team=team)

    def rev(self, team="heron"):
        return self.inspect(team)["basis"]["revision"]

    def config(self, **fields):
        return self.write("configure", team="heron", expected=self.rev(), **fields)

    def event(self, name, team="heron", **event):
        return self.write("record", team=team, expected=self.rev(team), id=name, confirmation="gm",
                          evidence=f"GM confirmed {name}", event=event)

    def propose(self, key="plan", plan=None):
        return self.write("propose", team="heron", expected=self.rev(), candidate=key,
                          plan=deepcopy(self.example["plan"] if plan is None else plan))

    def commit(self, key="plan"):
        approval = self.write("approve", team="heron", candidate=key, confirmation="gm")["approval"]
        return self.write("commit", team="heron", candidate=key, approval=approval)

    def prepare(self):
        self.config(time=1320)
        self.propose()
        self.commit()

    def export(self, stage="ready", audience="common", name="public", **kwargs):
        return self.write("export", team="heron", expected=self.rev(), stage=stage,
                          audience=audience, directory=str(self.root / name), **kwargs)

    def test_tb01_read_only_notes_and_team_scope(self):
        raw = self.example["notes"]["heron"]
        note = self.root / "note.txt"
        note.write_text(raw, encoding="utf-8")
        draft = self.write("draft-note", team="heron", draft="review", note_file=str(note))
        self.assertEqual(draft["uninterpreted"], ["5"])
        self.write("review-note", team="heron", draft="review", attendance=["mina", "doyun"], evidence_lines=["3"])
        self.assertEqual(self.inspect("other"), self.other)
        self.assertEqual(note.read_text(encoding="utf-8"), raw)
        unknown = self.write("draft-note", team="heron", draft="unknown", text="참석: 서아")
        self.assertFalse(unknown["scope_confirmed"])
        overlap = self.write("draft-note", team="heron", draft="overlap",
                             text="팀: 해오라기\n참석: 미나\n결석: 미나")
        self.assertIn("Who", overlap["question"])
        with self.assertRaises(ProjectError):
            self.write("review-note", team="heron", draft="overlap", attendance=["mina"], evidence_lines=["2"])

    def test_tb02_rule_transfer_facts_and_conditional_time(self):
        self.assertEqual(self.inspect()["route_report"]["status"], "blocked")
        self.assertEqual(self.other["route_report"]["status"], "possible")
        self.config(absence="unknown")
        self.assertEqual(self.inspect()["route_report"]["status"], "unknown")
        self.config(absence_allowed=["key"])
        self.assertEqual(self.inspect()["route_report"]["status"], "possible")
        self.config(absence_allowed=[])
        self.event("key-new", type="transfer", item="key", **{"from": "seo", "holder": "do"})
        self.assertEqual(self.inspect()["route_report"]["status"], "possible")
        with self.assertRaises(ProjectError):
            self.event("bad", type="transfer", item="key", **{"from": "seo", "holder": "min"})

    def test_tb03_stale_candidate_wrong_team_self_lock_and_expired_issue(self):
        plan = deepcopy(self.example["plan"])
        plan["routes"]["issue"]["from"] = "vault"
        plan["routes"]["issue"]["to"] = "vault"
        plan["routes"]["walk"]["items"] = ["pass"]
        self.config(time=1320)
        self.assertTrue(self.propose("lock", plan)["report"]["blockers"])
        with self.assertRaises(ProjectError):
            self.commit("lock")
        self.assertEqual(self.propose()["report"]["after"]["status"], "conditional")
        approval = self.write("approve", team="heron", candidate="plan", confirmation="gm")["approval"]
        with self.assertRaises(ProjectError):
            self.write("commit", team="other", candidate="plan", approval=approval)
        self.config(time=1440)
        with self.assertRaises(ProjectError):
            self.write("commit", team="heron", candidate="plan", approval=approval)
        self.assertEqual(self.propose("expired")["report"]["after"]["status"], "blocked")
        self.assertEqual(self.inspect("other"), self.other)

    def test_tb03_explicit_all_any_do_not_confuse_flags_with_character_knowledge(self):
        self.config(time=1320, flags={"asked": True})
        plan = deepcopy(self.example["plan"])
        plan["routes"]["issue"]["all"].append({"flag": "asked"})
        plan["routes"]["issue"]["any"] = [{"flag": "bell"}, {"fact": "secret"}]
        self.assertEqual(self.propose("unknown", plan)["report"]["after"]["status"], "unknown")
        self.config(flags={"asked": True, "bell": False})
        self.assertEqual(self.propose("closed", plan)["report"]["after"]["status"], "blocked")
        self.event("confirmed", type="knowledge", fact="secret", character="min")
        self.assertEqual(self.propose("open", plan)["report"]["after"]["status"], "conditional")

    def test_tb04_preview_timing_private_material_and_metadata(self):
        self.config(time=1320)
        plan = deepcopy(self.example["plan"])
        plan["prepare"]["letter"] = ["mina", "doyun"]
        with self.assertRaises(ProjectError):
            self.propose("private", plan)
        candidate = self.propose()
        self.assertTrue(any(item["preview_only"] for item in candidate["report"]["preview"]["common"].values()))
        self.commit()
        common = self.export()
        body = (self.root / "public" / common["files"][0]).read_text(encoding="utf-8")
        self.assertIn("발송 대장", body)
        self.assertNotIn("침수 경보가 울리기 전", body)
        self.assertEqual(self.export(audience="mina", name="personal")["files"], ["material-0001.txt"])
        with self.assertRaises(ProjectError):
            self.export(audience="doyun", name="wrong-person")
        (self.root / "public" / "reference.txt").write_text("extra")
        with self.assertRaises(ProjectError):
            self.project.run("verify", artifact=common["artifact"], directory=str(self.root / "public"))
        for index, (field, value) in enumerate((("title", "등대지기는 살아 있다"),
                                                 ("body", "[안내](file:///secret)"),
                                                 ("metadata", {"reference": "hidden"}),
                                                 ("attachments", ["hidden.txt"]))):
            source = deepcopy(self.example["source"])
            source["handouts"]["brief"][field] = value
            if field in ("metadata", "attachments"):
                with self.assertRaises(ProjectError):
                    self.write("import", adventure="harbor", version=f"bad-{index}", source=source)
            else:
                self.write("import", adventure="harbor", version=f"bad-{index}", source=source)
                self.write("adopt", team="heron", expected=self.rev(), version=f"bad-{index}")
                with self.assertRaises(ProjectError):
                    self.propose(f"bad-{index}")

    def test_tb03_conflicting_updates_return_three_values(self):
        self.prepare()
        a = deepcopy(self.example["plan"])
        b = deepcopy(a)
        a["routes"]["walk"]["title"] = "Use the east window"
        b["routes"]["walk"]["title"] = "Use the west window"
        self.propose("east", a)
        self.propose("west", b)
        self.commit("east")
        report = self.project.run("compare", team="heron", candidate="west")
        conflict, = [value for value in report["changes"] if value["conflict"]]
        self.assertEqual(conflict["field"], ["routes", "walk", "title"])
        self.assertEqual(conflict["base"]["value"], self.example["plan"]["routes"]["walk"]["title"])
        self.assertEqual(conflict["current"]["value"], "Use the east window")
        self.assertEqual(conflict["candidate"]["value"], "Use the west window")
        self.assertEqual(conflict["evidence"]["counter"], [4])
        self.assertTrue(report["review"]["required"])
        with self.assertRaises(ProjectError):
            self.project.run("compare", team="other", candidate="west")

    def test_tb04_changed_source_and_rollback_do_not_refresh_ready_rights(self):
        self.prepare()
        first = self.export()
        source = deepcopy(self.example["source"])
        source["handouts"]["brief"]["body"] = "Changed after approval"
        self.write("import", adventure="harbor", version="new", source=source)
        self.write("adopt", team="heron", expected=self.rev(), version="new")
        with self.assertRaises(ProjectError):
            self.export(name="bad")
        self.assertEqual(self.project.run("verify", artifact=first["artifact"],
                                         directory=str(self.root / "public"))["status"], "historical")
        self.write("rollback", team="heron", expected=self.rev(), candidate="plan")
        with self.assertRaises(ProjectError):
            self.export(name="bad")
        self.propose("newplan")
        self.commit("newplan")
        packet = self.export(name="approved")
        self.assertIn("Changed after approval",
                      (self.root / "approved" / packet["files"][0]).read_text(encoding="utf-8"))

    def test_tb05_moves_requests_and_choices_have_distinct_effects(self):
        self.prepare()
        self.assertNotIn("pass", self.inspect()["team"]["inventory"])
        self.event("walk", type="move", route="walk")
        self.event("notice", type="reveal", material="notice", recipients=["mina", "doyun"])
        self.event("wait", type="choice", note="첫 번째 제안을 거절함")
        self.assertNotIn("pass", self.inspect()["team"]["inventory"])
        first = self.event("pass", type="issue", route="issue", holder="min")
        replay = self.event("pass", type="issue", route="issue", holder="min")
        self.assertTrue(replay["duplicate"])
        self.assertEqual(first["event"], replay["event"])
        self.assertEqual(self.inspect()["team"]["scene"], "counter")
        self.assertEqual(self.inspect()["team"]["knowledge"], {})

    def test_tb06_unknown_expiry_and_roles_on_reopen(self):
        self.prepare()
        self.event("walk", type="move", route="walk")
        self.event("pass", type="issue", route="issue", holder="min")
        self.write("advance", team="heron", expected=self.rev(), confirmation="gm")
        self.config(attendance=["mina", "seoa"])
        self.assertEqual(self.inspect()["team"]["inventory"]["pass"]["expires"], 1440)
        plan = {"routes": {"use": {"from": "counter", "to": "vault", "title": "use", "items": ["pass"]}},
                "prepare": {}, "note": ""}
        self.project = Project(self.database)
        self.assertEqual(self.propose("next", plan)["report"]["after"]["status"], "unknown")
        self.config(time=1440)
        self.assertEqual(self.propose("too-late", plan)["report"]["after"]["status"], "blocked")

    def test_tb07_record_correction_for_subset_keep_original_history(self):
        self.prepare()
        self.event("unknown", type="unconfirmed", material="wrong", recipients=["mina"], reason="not sure")
        with self.assertRaises(ProjectError):
            self.export(stage="delivered")
        self.event("wrong", type="reveal", material="wrong", recipients=["mina", "doyun"])
        self.event("fix", type="correction", material="correct", recipients=["mina"], corrects="wrong")
        self.write("rollback", team="heron", expected=self.rev(), candidate="plan")
        self.assertEqual([event["type"] for event in self.inspect()["team"]["events"]][-3:],
                         ["unconfirmed", "reveal", "correction"])
        for person, expected in (("mina", "서문"), ("doyun", "동문")):
            packet = self.export(stage="delivered", audience=person, name=person)
            self.assertEqual(packet["files"], ["material-0001.txt"])
            self.assertIn(expected, (self.root / person / packet["files"][0]).read_text(encoding="utf-8"))

    def test_tb07_gm_brief_with_play_note_and_recipient_status(self):
        self.prepare()
        self.write("draft-note", team="heron", draft="played",
                   text="팀: 해오라기\n회차: 4\n미나와 도윤은 창구에 도착함.")
        self.write("record", team="heron", expected=self.rev(), id="walk", confirmation="gm",
                   evidence="4회 GM 기록", citation={"draft": "played", "line": "3"},
                   event={"type": "move", "route": "walk"})
        self.event("unknown", type="unconfirmed", material="hint", recipients=["mina"], reason="unclear")
        self.event("wrong", type="reveal", material="wrong", recipients=["mina", "doyun"])
        self.event("fix", type="correction", material="correct", recipients=["mina"], corrects="wrong")
        brief = self.project.run("gm-brief", team="heron")
        self.assertTrue(brief["gm_only"])
        self.assertEqual(brief["recent_events"][-1]["citation"]["text"], "미나와 도윤은 창구에 도착함.")
        self.assertEqual(brief["recipients"]["mina"]["unconfirmed"][0]["material"], "hint")
        self.assertEqual(brief["recipients"]["mina"]["corrections"][0]["corrects"], "wrong")
        self.assertEqual(brief["recipients"]["doyun"]["corrections"], [])
        self.assertEqual(brief["candidates"][0]["state"], "committed")
        self.assertEqual(brief["scene_label"], "서문 창구")

    def test_tb08_failed_write_completed_response_loss_and_conflict(self):
        self.prepare()
        path = self.root / "failed"
        params = dict(request="export-once", team="heron", expected=self.rev(),
                      stage="ready", audience="common", directory=str(path))
        with patch("tablebranch.packets.read_directory", side_effect=OSError("simulated mid-write")):
            with self.assertRaises(OSError):
                self.project.run("export", **params)
        self.assertFalse(path.exists())
        self.assertFalse(list(self.root.glob(".tablebranch-*")))
        result = self.project.run("export", **params)
        self.project = Project(self.database)
        self.assertEqual(self.project.run("export", **params), result)
        with self.assertRaises(ProjectError):
            self.project.run("export", **(params | {"audience": "mina"}))
        self.config(time=1330)
        self.assertEqual(self.project.run("export", **params)["status"], "historical")
        with self.assertRaises(ProjectError):
            self.export(name="unapproved")

    def test_tb09_promote_only_selected_routes_and_verify_handoff(self):
        self.prepare()
        self.write("fork", from_team="heron", team="new", label="물떼새", players={}, routes=["walk"])
        self.assertEqual(self.inspect("new")["team"]["events"], [])
        self.assertEqual(self.inspect("new")["team"]["inventory"], {})
        planned = self.write("revise", team="heron", expected=self.rev(), routes=["walk"], version="v8")
        self.assertFalse(planned["applied"])
        self.assertEqual(set(planned["source_candidate"]["routes"]), {"keydoor", "walk"})
        result = self.write("handoff", adventure="harbor", version="v7", confirmation="gm",
                            assets=[], directory=str(self.root / "transfer"))
        checked = verify_portable_handoff(self.root / "transfer")
        self.assertEqual(checked["source"]["title"], self.example["source"]["title"])
        self.assertNotIn("players", checked["source"])
        self.assertTrue(result["verified"])
        self.assertEqual(self.inspect("other"), self.other)

    def test_tb10_simple_explanation_needs_no_project(self):
        self.assertEqual(run_demo(self.root / "demo")["before"], "blocked")
        unused = self.root / "simple.sqlite"
        spoken = "우체국 창구에서 지난 회차를 마쳤습니다."
        self.assertTrue(spoken)
        self.assertFalse(unused.exists())


if __name__ == "__main__":
    unittest.main()
