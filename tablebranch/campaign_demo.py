"""Installed synthetic campaign spanning the existing and expanded workflows."""

import csv
import json
from pathlib import Path

from .demo import run_demo
from .project import Project


def campaign_demo(directory):
    root = Path(directory)
    initial = run_demo(root)
    project = Project(root / "campaign.sqlite")
    team = "cormorant"

    def write(op, key, **data):
        return project.run(op, request="expansion-" + key, team=team, **data)

    def revision():
        return project.run("inspect", team=team)["basis"]["revision"]

    world = write("world-update", "world", expected=revision(), confirmation="gm", evidence="GM setup",
                  changes=[
                      {"collection": "entities", "id": "keeper", "action": "put",
                       "value": {"kind": "npc", "label": "서문 당직자"}},
                      {"collection": "entities", "id": "post", "action": "put",
                       "value": {"kind": "place", "label": "안개항 우체국"}},
                      {"collection": "relations", "id": "work", "action": "put",
                       "value": {"from": "keeper", "to": "post", "label": "근무"}},
                  ])
    plan = {"routes": {
        "visit-counter": {"from": "square", "to": "counter", "title": "당직자 만나기", "choice": True},
        "door": {"from": "counter", "to": "vault", "title": "열쇠로 진입",
                 "all": [{"item": "key"}, {"flag": "witness"}]},
    }, "prepare": {}, "note": "당직자의 확인을 받은 뒤 문으로 진행."}
    write("propose", "plan", expected=revision(), candidate="counter-visit", plan=plan)
    approval = write("approve", "approval", candidate="counter-visit", confirmation="gm")["approval"]
    write("commit", "commit", candidate="counter-visit", approval=approval)
    bad = project.run("simulate", team=team, steps=[{"route": "visit-counter"}, {"route": "door"}])
    steps = [{"route": "visit-counter", "set_flags": {"witness": True}}, {"route": "door"}]
    preview = project.run("simulate", team=team, steps=steps)
    write("apply-simulation", "play", expected=revision(), confirmation="gm", id="counter-play",
          evidence="GM confirmed both selected steps", verification=preview["verification"], steps=steps)
    write("ruling", "ruling-request", expected=revision(), confirmation="gm", id="tide",
          action="request", text="대장의 소인을 판독할 수 있는가?")
    write("ruling", "ruling-result", expected=revision(), confirmation="gm", id="tide",
          action="result", text="판독 성공", evidence="GM 판정 기록")
    journal = {"name": "안개항 진행 메모", "pages": [
        {"_id": "A03BF03AB03B03B1", "name": "보관실", "type": "text",
         "text": {"format": 1, "content": "<p>일행이 보관실에 도착했습니다.</p>"}}
    ]}
    write("journal-import", "journal", expected=revision(), confirmation="gm",
          id="harbor", pages=[0], document=journal)
    document = project.run("journal-export", team=team, confirmation="gm", id="harbor", pages=[0])["document"]
    write("journal-import", "verify-journal", expected=revision(), confirmation="gm",
          id="harbor", pages=[0], document=document)
    export = project.run("journal-export", team=team, confirmation="gm", title="가마우지 진행과 판정",
                         records={"rulings": ["tide"], "events": ["counter-play-1", "counter-play-2"]})
    (root / "journal.json").write_text(json.dumps(export["document"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    view = project.run("visualize", team=team, confirmation="gm")
    (root / "campaign.html").write_text(view["html"], encoding="utf-8")
    heron = project.run("inspect", team="heron")["team"]
    statuses = {"reveal": "delivered", "unconfirmed": "unconfirmed", "correction": "corrected"}
    with (root / "deliveries.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(["team", "session", "event_id", "recipient", "status"])
        for event in heron["events"]:
            if event["session"] != 5 or event["type"] not in statuses:
                continue
            for person in event["payload"]["recipients"]:
                writer.writerow(["heron", 5, event["id"], person, statuses[event["type"]]])
    feed = Project(root / "campaign.sqlite").run("session-feed", team=team)
    return {"gm_only": True, "old_workflow_verified": initial["common_verified"], "world_changes": len(world["changes"]),
            "unmet_branch": bad["issue"]["kind"], "branch_scene": preview["scene"],
            "feed_count": len(feed["entries"]), "files": ["journal.json", "campaign.html", "deliveries.csv"],
            "next": ["session-feed", "gm-brief"]}
