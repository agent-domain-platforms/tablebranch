"""Replay a complete original session with the public SDK."""

from importlib.resources import files
from pathlib import Path

from .project import Project
from .storage import parse


def fixture():
    return parse(files("tablebranch").joinpath("demo.json").read_text(encoding="utf-8"))


def run_demo(directory):
    root = Path(directory)
    root.mkdir()
    project = Project.create(root / "campaign.sqlite")
    sample = fixture()
    counter = 0

    def apply(operation, **data):
        nonlocal counter
        counter += 1
        return project.run(operation, request=f"demo-{counter}", **data)

    def observe(team, event, evidence):
        return apply("record", team=team, expected=rev(team), id=f"event-{counter + 1}",
                     confirmation="gm", event=event, evidence=evidence)

    def rev(team):
        return project.run("inspect", team=team)["basis"]["revision"]

    apply("import", adventure="harbor", version="v7", source=sample["source"])
    apply("create-team", team="heron", label="해오라기", adventure="harbor", version="v7", session=3,
          players={"mina": "미나", "doyun": "도윤", "seoa": "서아"},
          characters={"mina": "min", "doyun": "do", "seoa": "seo"}, attendance=["seoa"],
          permissions={"letter": ["seoa"]}, absence="unavailable")
    observe("heron", {"type": "possess", "item": "key", "holder": "seo"}, "해오라기 3회 GM 기록")
    observe("heron", {"type": "reveal", "material": "letter", "recipients": ["seoa"]}, "서아에게만 건넴")
    observe("heron", {"type": "knowledge", "character": "seo", "fact": "secret"}, "서아의 캐릭터가 편지를 읽음")
    apply("advance", team="heron", expected=rev("heron"), confirmation="gm")
    apply("create-team", team="cormorant", label="가마우지", adventure="harbor", version="v7",
          players={"jiun": "지운", "harin": "하린"}, characters={"jiun": "ji", "harin": "ha"},
          attendance=["jiun", "harin"], absence="unavailable")
    observe("cormorant", {"type": "possess", "item": "key", "holder": "ji"}, "가마우지 1회 기록")
    observe("cormorant", {"type": "transfer", "item": "key", "from": "ji", "holder": "ha"}, "가마우지 1회 양도")
    apply("advance", team="cormorant", expected=rev("cormorant"), confirmation="gm")
    for team, attendance, line in (("heron", ["mina", "doyun"], "3"), ("cormorant", ["harin"], "3")):
        apply("draft-note", team=team, draft=f"{team}-note", text=sample["notes"][team])
        apply("review-note", team=team, draft=f"{team}-note", attendance=attendance, evidence_lines=[line])
    other = project.run("inspect", team="cormorant")
    apply("configure", team="heron", expected=rev("heron"), time=1320,
          permissions={"brief": ["mina", "doyun"], "notice": ["mina", "doyun"],
                       "hint": ["mina"], "letter": ["seoa"]})
    candidate = apply("propose", team="heron", candidate="counter", expected=rev("heron"), plan=sample["plan"])
    approval = apply("approve", team="heron", candidate="counter", confirmation="gm")["approval"]
    apply("commit", team="heron", candidate="counter", approval=approval)
    public = apply("export", team="heron", expected=rev("heron"), audience="common", stage="ready",
                   directory=str(root / "session-04-common"))
    reread = project.run("verify", artifact=public["artifact"], directory=str(root / "session-04-common"))
    private = apply("export", team="heron", expected=rev("heron"), audience="mina", stage="ready",
                    directory=str(root / "session-04-individual"))
    observe("heron", {"type": "move", "route": "walk"}, "창구에 도착")
    observe("heron", {"type": "reveal", "material": "notice", "recipients": ["mina", "doyun"]}, "두 사람에게 안내")
    observe("heron", {"type": "issue", "route": "issue", "holder": "min"}, "미나가 요청하고 통행증을 받음")
    apply("advance", team="heron", expected=rev("heron"), confirmation="gm")
    apply("configure", team="heron", expected=rev("heron"), attendance=["seoa", "eunho"],
          players={"mina": "미나", "doyun": "도윤", "seoa": "서아", "eunho": "은호"},
          characters={"mina": "min", "doyun": "do", "seoa": "seo", "eunho": "eun"},
          permissions={"letter": ["seoa"], **{key: ["seoa", "eunho"] for key in ("recap", "wrong", "correct")}})
    people = ["seoa", "eunho"]
    observe("heron", {"type": "unconfirmed", "material": "recap", "recipients": ["seoa"], "reason": "전달 미확인"},
            "GM이 전달을 기억하지 못함")
    observe("heron", {"type": "reveal", "material": "recap", "recipients": people}, "GM이 시작 전에 요약을 읽어 줌")
    wrong = observe("heron", {"type": "reveal", "material": "wrong", "recipients": people}, "동문으로 잘못 안내함")
    observe("heron", {"type": "correction", "material": "correct", "recipients": people, "corrects": wrong["event"]["id"]},
            "두 사람에게 서문으로 정정함")
    fresh = apply("export", team="heron", expected=rev("heron"), audience="common", stage="delivered",
                  directory=str(root / "session-05-common"))
    fork = apply("fork", from_team="heron", team="sandpiper", label="물떼새", players={"guest": "새 참가자"})
    resumed = Project(root / "campaign.sqlite").run("inspect", team="heron")
    return {"example": sample["source"]["title"], "before": candidate["report"]["before"]["status"],
            "after": candidate["report"]["after"]["status"], "other_team_preserved": other == project.run("inspect", team="cormorant"),
            "common_verified": reread["verified"], "private_files": private["files"], "resumed": resumed["basis"],
            "session_05_files": fresh["files"], "inventory": resumed["team"]["inventory"], "fork": fork["basis"],
            "next": ["inspect"]}
