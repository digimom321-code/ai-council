# -*- coding: utf-8 -*-
"""논의 그림 자료와 지식그래프 노트 회귀. 좌석 호출 0, 임시 폴더만 쓴다.
   실행: python -X utf8 -B tests/test_graph.py"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import council_graph as G          # noqa: E402

FAIL, N = [], [0]


def check(name, ok):
    N[0] += 1
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        FAIL.append(name)


def payload(claims=2):
    row = ["| 1 | 첫째 주장 | 예 | 예 | Claude, Gemini | [A](https://ex.org/a.pdf) | 기계 PASS |",
           "| 2 | 둘째 주장 | 아니오 | 아니오 | Gemini | https://ex.org/b | URL 열림 |"][:claims]
    body = "## 1. 결론\n\n글\n\n## 주장별 근거 대조표\n\n| 번호 | 주장 | 결론 의존 | 반박 다툼 | 말한 좌석 | 근거 | 기계 검증 |\n|---|---|---|---|---|---|---|\n" + "\n".join(row) + "\n"
    dis = lambda c, v, u: dict(seat="claude", target={"좌석": "gemini"}, claim=c + " — " + v, evidence=dict(url=u), severity="상")   # noqa: E731
    return dict(run_id="0123456789", question="[질문]\n시험 질문", body_md=body, disputes=[dis("첫째가 틀림", "틀림", "https://ex.org/a"), dis("문제없음", "문제없음", "")],
                seats=[dict(key="claude", label="Claude", body="답"), dict(key="gemini", label="Gemini", body="답")])


p = payload()
g = G.graph_data(p)
check("그림 자료: 좌석 2, 주장 2", len(g["seats"]) == 2 and len(g["claims"]) == 2)
check("그림 자료: 문제없다는 확인은 지적과 가름", sorted(x["ok"] for x in g["points"]) == [False, True])
check("검토 방향: 틀림은 반박, 문제없음은 지지, 근거 없음과 그 밖은 근거 부족",
      [G.kind_of(x) for x in ("틀림(읽기에 따라)", "문제 있음. 까닭", "문제없음. 일치", "원문 일치", "근거 없음", "조사 불충분")] == ["against", "against", "support", "support", "weak", "weak"]
      and sorted(x["kind"] for x in g["points"]) == ["against", "support"])
check("주장 상태: 기계 PASS 는 pass, 링크만 열림은 link", [c["state"] for c in g["claims"]] == ["pass", "link"])
check("제목: 지시문 뒤 [질문]부터", G.title_of(p["question"]) == "시험 질문")
n = G.build_notes(p, when="2027-01-01")
names = {k.rsplit("/", 1)[1][:-3] for k in n}
check("노트: 목차 1, 주장 2, 지적 1, 좌석 2", len(n) == 6)
check("노트: 모든 [[링크]]가 실제 노트로 이어짐", all(x in names for t in n.values() for x in re.findall(r"\[\[([^\]|]+)", t)))
check("노트: 쟁점 노트 꼴", all(h in t for k, t in n.items() if "/C_" in k or "/Q_" in k for h in ("## 물음", "## 내 견해", "## 근거 자료", "## 이어진 쟁점")))

with tempfile.TemporaryDirectory() as v:
    meta = dict(started_at="2027-01-01T09:00:00", caller={})
    check("볼트가 아니면 쓰지 않음", "안 씀" in G.save_run(v, p, meta) and not os.listdir(v))
    os.makedirs(os.path.join(v, "60_Synthesis"))
    check("끔이면 쓰지 않음", G.save_run(v, p, meta, on=False) == "" and not os.listdir(os.path.join(v, "60_Synthesis")))
    check("시험 회차는 쓰지 않음", "시험" in G.save_run(v, p, dict(meta, caller=dict(track="TEST"))) and not os.listdir(os.path.join(v, "60_Synthesis")))
    check("끝난 회차는 씀", "6개(새로 씀 6" in G.save_run(v, p, meta))
    check("다시 쓰면 그대로", "새로 씀 0" in G.save_run(v, p, meta))
    f = os.path.join(v, *next(k for k in n if "/C_001" in k).split("/"))
    with open(f, encoding="utf-8") as fh:
        mine = fh.read().replace("## 내 견해\n", "## 내 견해\n\n내가 적은 글\n")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(mine)
    rm, held = os.remove, []                             # Windows처럼 열린 파일을 지우면 걸리게 한다

    def strict(x):
        if os.path.isdir("/proc/self/fd"):
            held.extend(x for d in os.listdir("/proc/self/fd") if os.path.realpath("/proc/self/fd/" + d) == os.path.realpath(x))
        rm(x)
    os.remove = strict
    r = G.write_notes(v, G.build_notes(payload(1), when="2027-01-01"))
    os.remove = rm
    check("치울 노트는 닫은 뒤에 지움(Windows)", not held)
    with open(f, encoding="utf-8") as fh:
        check("사람이 고친 노트는 덮지 않음", fh.read() == mine and len(r["kept"]) == 1)
    check("없어진 주장의 노트만 치움", len(r["gone"]) == 1 and "/C_002" in r["gone"][0])
    r = G.write_notes(v, {k: t for k, t in n.items() if "/C_001" not in k})
    check("없어진 주장이라도 사람이 고친 노트는 치우지 않음", os.path.exists(f) and not r["gone"])
    for bad in ("60_Synthesis/다른곳/x.md", "60_Synthesis/합의부/../../x.md"):
        try:
            G.write_notes(v, {bad: "x"})
            check("합의부 폴더 밖 거부 " + bad, False)
        except ValueError:
            check("합의부 폴더 밖 거부 " + bad, True)
try:
    G.write_notes(ROOT, n)
    check("공개 저장소 안에는 쓰지 않음", False)
except ValueError:
    check("공개 저장소 안에는 쓰지 않음", True)

print(f"\n{N[0] - len(FAIL)}/{N[0]} PASS" + ("" if not FAIL else " · FAIL " + " / ".join(FAIL)))
sys.exit(1 if FAIL else 0)
