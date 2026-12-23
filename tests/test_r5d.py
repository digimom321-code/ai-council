# -*- coding: utf-8 -*-
"""회차 5D 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0. 실행: python tests/test_r5d.py  (실패 0 이면 rc 0)

항목: Q1 교차 반박 1바퀴(입력·출력 꼴 · 좌석 이름 가림 · M1·자동 생략은 늘 끔 · 검증대장과 나란히 · issues.jsonl review_phase=rebut ·
      M3 반박 칸·「판단이 갈린 항목」) · Q2 근거 대조표(기계 검증 PASS·FAIL·미검증 · 결론 머리 「⚠ 근거 미확인 n건」 · unverified_n 을
      meta·/api/result·색인에) · Q3 지시문 공통 4줄(좌석·종합 · 끄면 없음) · Q4-1 첨부 발췌 캐시(적중·미적중·meta) · Q4-2 늦은 좌석 상한
      (표시 · 종합에서 뺌 · 늦게 온 답 run 폴더 저장 · 심층 좌석 두 배 · M3) · Perplexity 부분 입력이 M2 첨부 머리를 알아봄 ·
      features 덮어쓰기 · 끈 기능 = 종전 꼴(final_report 옛 인자) · test_r5c(→ r5b1 → r5a·r5b) 재실행.
엔진·pwm 은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
"""
import importlib.util
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5d_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM = m.CM
CM.r5j_attach_on = lambda mode: False              # 회차 5J — 첨부 전문 전달은 이 회귀의 5D 꼴(앞 2만 자 발췌 캐시)에서 끈다(켠 꼴은 test_r5j)
m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
THESIS = os.path.join(TMP, "Thesis_automation")
os.makedirs(THESIS)
m.CFG["claude"]["mcpdir"] = THESIS
m.law_oc_value = lambda cfg=None: ""
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.1-sol"
m.WORK_DIR = os.path.join(TMP, "work")
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:400]}"))


# ═════════════════════════════════ 가짜 엔진 ═════════════════════════════════════════════════════════
PROMPTS = {}            # 좌석 → 받은 지시문 목록
SLOW = {"codex": 0.0, "rebut": 0.0}
REBUT_TBL = {"m2": "| A | 판례가 있다 | 근거 없음 | |\n", "m3": "| A-1 | 틀림 — 그런 표현 없음 | https://example.org/x |\n"}


def _answer(key, q):
    PROMPTS.setdefault(key, []).append(q)
    if "[교차 반박 1바퀴]" in q:
        if SLOW["rebut"]:
            time.sleep(SLOW["rebut"])
        if "다른 검수자" in q:
            return True, ("## ① 다른 검수자의 지적 중 틀렸거나 근거 없는 것\n" + CM.REBUT_HEAD_M3 + "\n|---|---|---|\n" + REBUT_TBL["m3"]
                          + "## ② 내 지적에서 고칠 것\n- 내-2 철회 — 원문을 다시 보니 맞다\n## ③ 그래도 갈리는 점\n- §2 의 성격 — A 는 논리, 나는 형식\n")
        return True, ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n" + REBUT_TBL["m2"]
                      + "## ② 내 답에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 시효 기산점 — A 는 행위 시, 나는 안 날\n")
    if "독립 검수자" in q:
        return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                      f"| §2 | 논리 | 상 | {key} 지적 | 원문 | |\n| §3 | 수치 | 중 | {key} 둘째 | 원문 | |\n")
    return True, f"{key} 의 답: 손해배상 청구권은 3년이다. Claude 가 아니라 {key} 가 말함."


def fake_claude(q, t, c=None):
    ok, out = _answer("claude", q)
    return m._claude_result(0, json.dumps({"type": "result", "result": out, "modelUsage": {"claude-opus-5-5": {"outputTokens": 5}}}),
                            "", "", m._CALL.meta, want=(c or {}).get("model") or "")


def fake_other(key):
    def fn(q, t, c=None):
        if key == "codex" and SLOW["codex"] and "[교차 반박 1바퀴]" not in q:
            time.sleep(SLOW["codex"])
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        if key == "gemini":
            m._CALL.meta["model"] = "gemini-3.1-pro-high"
        return _answer(key, q)
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_claude
m.ENGINE_DEFS["codex"]["fn"] = fake_other("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_other("gemini")
m.ENGINE_DEFS["pplx"]["fn"] = fake_other("pplx")
VERIFY = {"sleep": 0.0}


def fake_verify(question, ordered, case_md, timeout, claude_cfg=None):
    time.sleep(VERIFY["sleep"])
    return True, "| V# | 항목 | 주장 엔진 | 등급 | 확인 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |"


m.verify_pass = fake_verify
REPORT_KW = []
REPORT_TEXT = {"v": ""}


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORT_KW.append(dict(kw))
    return True, (REPORT_TEXT["v"] or "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문"), "# 내부보고서\n시험"


m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
_real_check_dois = CM.check_dois


def fake_dois(items, timeout=15):
    for it in items:
        if it.get("doi") is None:
            continue
        if it["doi"].startswith("10.1000/ok"):
            it.update(machine="PASS", machine_note="doi.org 핸들 실재", url="https://doi.org/" + it["doi"])
        else:
            it.update(machine="FAIL", machine_note="doi.org 핸들 없음(404)")
    return items


CM.check_dois = fake_dois
# 회차 5E — 근거 칸 URL 기계 확인(HEAD 1회)이 기본 켬이 됐다 · 회귀는 실호출 0 이어야 하므로 가짜로 바꾼다(전부 「열림 200」)
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
client = m.app.test_client()


def wait_done(jid, sec=40):
    t0 = time.time()
    while time.time() - t0 < sec:
        j = m.JOBS.get(jid)
        if j and j.get("done"):
            return j
        time.sleep(0.1)
    return m.JOBS.get(jid)


def ask(**body):
    r = client.post("/api/ask", json=body)
    return r.status_code, r.get_json()


def runfile(job, name):
    p = os.path.join(job.get("run_dir") or "", name)
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


# 회차 5E 조정(기대값 1곳) — STEP 3 단독 측정으로 M2 지시문 4줄 = 끔(채점자 엇갈림 · 규칙 ㉢㉣) · M3 은 켬 그대로
check("규약 기본값(판정 11-18 · 5E 11-19 M2 지시문 끔) — M2 반박·근거표 켬 · 지시문·캐시·늦은 좌석 끔 · M3 반박·지시문 켬 · M4·M1 반박 끔",
      CM.features_snapshot(dict(mode="M2")) == dict(rebut=True, evidence=True, guide=False, attach_cache=False, late_cap=False)
      and CM.features_snapshot(dict(mode="M3")) == dict(rebut=True, evidence=False, guide=True, attach_cache=False, late_cap=False)
      and not any(CM.features_snapshot(dict(mode="M4")).values()) and not CM.feature_on(dict(mode="M1"), "rebut"),
      (CM.features_snapshot(dict(mode="M2")), CM.features_snapshot(dict(mode="M3"))))
ON = dict(rebut=True, evidence=True, guide=True, attach_cache=True, late_cap=True)
OFF = dict(rebut=False, evidence=False, guide=False, attach_cache=False, late_cap=False)

# ═════════════════════════════════ 기본(규약 판정 전 = 끔) · 끄면 종전 꼴 ═══════════════════════════════
code, r = ask(question="민법상 불법행위 손해배상 청구권의 소멸시효는?", engines=["claude", "codex", "gemini", "pplx"], mode="M2",
              features=OFF)
j = wait_done(r["job"])
check("기능 끔 — 반박 호출 0 · 대조표 없음 · final_report 옛 인자 꼴(새 인자 0개)",
      not j.get("rebut_calls") and j.get("evidence") is None and REPORT_KW[-1] == {}, (j.get("rebut_calls"), REPORT_KW[-1]))
check("기능 끔 — 좌석 지시문에 공통 4줄 없음", not any(p.startswith("[답하는 방식") for p in PROMPTS["codex"]), PROMPTS["codex"][-1][:80])
check("기능 끔 — meta.features 전부 거짓 · features_caller 기록",
      json.loads(runfile(j, "meta.json")).get("features") == OFF and json.loads(runfile(j, "meta.json")).get("features_caller") == OFF)

# ═════════════════════════════════ Q1 반박 — 꼴 · 이름 가림 ═══════════════════════════════════════════
job0 = dict(id="x", mode="M2", question="질문 본문", features=dict(guide=True))
texts = {"claude": "> ⚠ 좌석 전환 — Claude A → B\nClaude 의 답: gpt-6.1-sol 과 Gemini 가 틀렸다", "codex": "ChatGPT 답 — 코덱스",
         "pplx": "Perplexity 답 sonar-pro"}
p, letters = CM.rebut_prompt(job0, "claude", texts)
check("반박 입력 꼴 — 다른 좌석 A·B · 자기 답 · 세 절(①②③) · 상한 글자 수 · 공통 4줄(지시문 켬)",
      letters == {"codex": "A", "pplx": "B"} and "### 답 A" in p and "### 답 B" in p and "[너의 답]" in p
      and all(h in p for h in ("## ① 다른 답에서", "## ② 내 답에서", "## ③ 그래도")) and "1,500자 이내" in p
      and p.startswith("[답하는 방식 — 공통 4줄]"), p[:300])
body = p.split("[다른 좌석 답 — 이름 가림]", 1)[1]
check("좌석 이름 가림 — 엔진·모델 이름 0 · 머리 인용 줄(좌석 전환) 빠짐",
      not re.search(r"Claude|ChatGPT|Gemini|Perplexity|gpt-6|sonar|코덱스", body) and "좌석 전환" not in body, body[:300])
out = ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n| A | 3년이다 | 틀림 — 10년 | 민법 제766조 |\n"
       "| B | 판례 | 근거 없음 | https://x.org/a |\n## ② 내 답에서 고칠 것\n- 기산점 보탬\n## ③ 그래도 갈리는 점\n- 기산점\n")
pr = CM.parse_rebut(out, letters)
check("반박 출력 꼴 — 표 행 2 · 글자 → 실제 좌석 되돌림 · 고칠 것 1 · 갈리는 점 1",
      [x["target"] for x in pr["rows"]] == ["codex", "pplx"] and pr["fixes"] == ["기산점 보탬"] and pr["split"] == ["기산점"], pr)
check("반박 끔 — M1 은 features 로 켜도 끔 · 자동 생략 대상도 끔",
      not CM.feature_on(dict(mode="M1", features=ON), "rebut") and not CM.feature_on(dict(mode="M2", features=ON, auto_skipped=True), "rebut")
      and CM.feature_on(dict(mode="M2", features=ON), "rebut"))

# ═════════════════════════════════ Q1+Q2+Q3 — M2 흐름(켬) ═══════════════════════════════════════════
REPORT_TEXT["v"] = ("## 1. 결론\n청구권은 3년 · 10년 안에 행사.\n\n## 2. 근거와 쟁점\n본문\n\n## 5. 판단이 갈린 항목\n| 항목 | 견해 | 판단 |\n|---|---|---|\n| 기산점 | 갈림 | 유보 |\n"
                    + CM.EVID_SPLIT + "\n" + CM.EVID_HEAD + "\n|---|---|---|---|---|\n"
                    "| 소멸시효 3년 | Claude, ChatGPT | doi:10.1000/ok123 | 예 | 아니오 |\n"
                    "| 10년 제척 | Gemini | 10.1000/bad9 | 예 | 예 |\n"
                    "| 학설 다수 | Perplexity | https://blog.example/x | 예 | 아니오 |\n"
                    "| 배경 | Claude | 없음 | 아니오 | 아니오 |\n")
VERIFY["sleep"], SLOW["rebut"] = 1.2, 1.0
PROMPTS.clear()
t0 = time.time()
code, r = ask(question="1. 소멸시효는?\n2. 기산점은?", engines=["claude", "codex", "gemini", "pplx"], mode="M2", features=ON)
j = wait_done(r["job"])
el = time.time() - t0
VERIFY["sleep"], SLOW["rebut"] = 0.0, 0.0
check("반박 1바퀴 — 좌석 4 · 호출 4(review_phase rebut) · rebut_<좌석>.md 4개",
      len(j.get("rebut") or {}) == 4 and len([c for c in j.get("rebut_calls") or [] if c.get("review_phase") == "rebut"]) == 4
      and all(os.path.isfile(os.path.join(j["run_dir"], f"rebut_{k}.md")) for k in ("claude", "codex", "gemini", "pplx")),
      (j.get("rebut_calls"), os.listdir(j["run_dir"])))
rb = [x for x in j.get("issues") or [] if x.get("review_phase") == "rebut"]
iss = [json.loads(ln) for ln in runfile(j, "issues.jsonl").splitlines() if ln.strip()]
check("반박 지적 → issues.jsonl 새 항목(review_phase=rebut · 유형·근거 칸 같은 꼴 · 상태 제기)",
      len(rb) == 4 and sum(1 for x in iss if x.get("review_phase") == "rebut") == 4
      and all(set(x) >= {"id", "type", "evidence", "verdict", "status", "seat", "target"} and x["status"] == "제기" for x in rb), rb[:1])
st = [s for s in j["stages"] if s["name"].startswith("③'")]
check("반박이 검증대장과 나란히 — 검증대장 끝난 뒤 더 기다린 시간 < 0.8초 · 전체 < 반박+검증 합(2.2초)+여유",
      st and float(re.search(r"더 기다린 시간 ([\d.]+)초", st[0]["note"]).group(1)) < 0.8 and el < 2.2 + 1.5, (st, el))
check("종합 입력 — rebut_md(좌석 이름 표기) · 공통 4줄 · 근거표 요청 인자",
      REPORT_KW[-1].get("rebut_md", "").count("의 반박(") == 4 and REPORT_KW[-1].get("guide") == CM.GUIDE_LINES
      and REPORT_KW[-1].get("evidence") is True, list(REPORT_KW[-1]))
check("좌석 지시문 공통 4줄(지시문 켬) — 네 좌석 답 지시문 맨 앞",
      all(any(p.startswith("[답하는 방식 — 공통 4줄]") and "[교차 반박" not in p for p in PROMPTS[k]) for k in ("claude", "codex", "gemini", "pplx")))
fin = runfile(j, "final.md")
check("근거 대조표 — 끝에 「주장별 근거 대조표」 · 기계 PASS(DOI)·FAIL(DOI)·미검증(URL·없음) · 결론 의존·반박 다툼 칸",
      "## 주장별 근거 대조표" in fin and "기계 PASS — DOI 10.1000/ok123" in fin and "기계 FAIL — DOI 10.1000/bad9" in fin
      and fin.count("| 미검증 |") == 1 and "| 미검증 · URL 열림(200) |" in fin and CM.EVID_SPLIT not in fin, fin[-900:])
# 회차 5E 조정(기대값 2곳) — URL 칸은 「미검증 · URL 열림(200)」(가짜 HTTP) · 결론 머리는 「⚠ 근거 미확인 n건」 대신 둘로 나눔(실패 먼저)
check("unverified_n — 결론 의존 3 중 PASS 1 → 2(FAIL 1 + 미검증 1) · 결론 머리 「⚠ 기계 확인 실패 1건」·「ⓘ 기계 확인 안 됨 1건」(5E)",
      j.get("unverified_n") == 2 and re.search(r"## 1\. 결론\n\n> ⚠ 기계 확인 실패 1건[^\n]*\n> ⓘ 기계 확인 안 됨 1건", fin), fin[:300])
mt = json.loads(runfile(j, "meta.json"))
res = client.get(f"/api/result/{j['id']}").get_json()
check("unverified_n — meta · /api/result · 색인 끝 줄",
      mt.get("unverified_n") == 2 and res.get("unverified_n") == 2
      and any(json.loads(ln).get("unverified_n") == 2 for ln in open(CM.index_path(), encoding="utf-8") if j["id"] in ln and '"end"' in ln),
      (mt.get("unverified_n"), res.get("unverified_n")))
check("「좌석 답은 단서」 문구 그대로(/api/result note)", res.get("note") == "좌석 답은 단서다 — 확정은 호출 창이 원출처로 대조한다.", res.get("note"))
rows = CM.ledger_rows(j)
check("원장 행 — 답 4 + 검증·보고 + 반박 4(review_phase rebut)", sum(1 for x in rows if x.get("review_phase") == "rebut") == 4
      and sum(1 for x in rows if x.get("review_phase") == "answer") == 4, [x.get("review_phase") for x in rows])
check("meta.rebut — 좌석별 ok·행 수 · 새 이견(③ 갈리는 점) 수", mt["rebut"]["issues_n"] == 4 and mt["rebut"]["new_disputes"] == 4
      and all(v["ok"] for v in mt["rebut"]["seats"].values()), mt.get("rebut"))

# 실제 final_report 지시문 꼴(ask_claude 가짜로 지시문만 잡는다)
CAP = {}
_real_ask_claude = m.ask_claude
m.ask_claude = lambda prompt, timeout, cfg=None: (CAP.update(p=prompt, cfg=cfg) or (True, "## 1. 결론\nx\n" + CM.EVID_SPLIT + "\n| a |\n<<<내부보고서>>>\n내부"))
src = open(APP, encoding="utf-8").read()
g = dict(m.__dict__)
exec(compile(src[src.index("def final_report("):src.index("# 재검토에서 뺄 엔진")], APP, "exec"), g)
ok, fr, internal = g["final_report"]("질문", [("Claude", True, "답")], "대장", 60, dict(m.CFG["claude"]), report_cfg={"effort": "high"},
                                     rebut_md="### Claude 의 반박(답 A = ChatGPT)\n...", guide=CM.GUIDE_LINES, evidence=True)
check("종합 지시문 — 공통 4줄 · 반박 블록 · 「5. 판단이 갈린 항목」 · 근거표 요청 · 노력 high · 도구 끔",
      CM.GUIDE_LINES.strip()[:20] in CAP["p"] and "[교차 반박 1바퀴" in CAP["p"] and "## 5. 판단이 갈린 항목" in CAP["p"]
      and CM.EVID_SPLIT in CAP["p"] and CAP["cfg"]["effort"] == "high" and CAP["cfg"]["tools"] == "", CAP.get("cfg"))
check("종합 결과 — 근거표는 최종보고서 쪽에 남고 내부보고서는 분리", CM.EVID_SPLIT in fr and internal == "내부", (fr, internal))
ok, fr2, _ = g["final_report"]("질문", [("Claude", True, "답")], "대장", 60, dict(m.CFG["claude"]), report_cfg={"effort": "high"})
check("종합 지시문 — 기능 끄면 반박·5절·근거표·4줄 없음(종전 꼴)",
      "[교차 반박" not in CAP["p"] and "## 5. 판단이 갈린" not in CAP["p"] and CM.EVID_SPLIT not in CAP["p"] and "[답하는 방식" not in CAP["p"])
m.ask_claude = _real_ask_claude

# Q2 — 기계 검증 경로(사건번호 판정표 재사용 · 조문 DRF)
_real_cs = CM.check_statutes


def fake_statutes(items, oc, cache=None, timeout=25):
    for it in items:
        it.update(machine="PASS" if it["art"] == 750 else "WARN")
    return items


CM.check_statutes = fake_statutes
jj = dict(case_table=[dict(no="2018다249018", status="확인"), dict(no="2099다1", status="미발견")])
rows = CM.machine_check_rows(jj, [dict(claim="a", seats="x", basis="대법원 2018다249018 판결", dep=True, disputed=False),
                                  dict(claim="b", seats="x", basis="2099다1", dep=True, disputed=False),
                                  dict(claim="c", seats="x", basis="민법 제750조", dep=True, disputed=False),
                                  dict(claim="d", seats="x", basis="민법 제9999조", dep=False, disputed=False)], oc="OC")
check("기계 검증 — 사건번호(질의 판정표 재사용) PASS·FAIL · 조문 DRF PASS·현행본에 없음=FAIL",
      [r["check"].split(" —")[0] for r in rows] == ["기계 PASS", "기계 FAIL", "기계 PASS", "기계 FAIL"]
      and CM.unverified_count(rows) == 1, [r["check"] for r in rows])
CM.check_statutes = _real_cs
check("결론 머리 표시 — 「## 1. 결론」 아래 · 결론 머리 없으면 맨 앞 · 0건이면 그대로",
      CM.warn_head("## 1. 결론\n본문", 3).startswith("## 1. 결론\n\n> ⚠ 근거 미확인 3건") and CM.warn_head("본문", 1).startswith("> ⚠ 근거 미확인 1건")
      and CM.warn_head("본문", 0) == "본문")

# ═════════════════════════════════ Q4-1 첨부 발췌 캐시 ═══════════════════════════════════════════════
att = os.path.join(TMP, "첨부_시험.md")
with open(att, "w", encoding="utf-8") as fh:
    fh.write("첨부 본문 " * 4000)          # 24,000자 — 발췌 상한 2만 자에 닿게
t1, e1, i1 = CM.cached_extract(att, 20000, True)
t2, e2, i2 = CM.cached_extract(att, 20000, True)
t3, e3, i3 = CM.cached_extract(att, 20000, False)
check("첨부 캐시 — 첫 번 미적중 → 둘째 적중 · 같은 발췌 · cache/<sha>_20000.txt · 끄면 캐시 안 봄",
      not i1["hit"] and i2["hit"] and t1 == t2 == t3 and len(t1) == 20000 and not i3["hit"]
      and os.path.isfile(os.path.join(CM.cache_dir(), [f for f in os.listdir(CM.cache_dir()) if f.endswith("_20000.txt")][0])),
      (i1, i2, i3))
with open(att, "a", encoding="utf-8") as fh:
    fh.write("바뀜")
_, _, i4 = CM.cached_extract(att, 20000, True)
check("첨부 캐시 — 파일이 바뀌면(SHA 다름) 미적중", not i4["hit"] and i4["sha16"] != i1["sha16"], (i1["sha16"], i4["sha16"]))
code, r = ask(question="첨부 보고 답하라", engines=["claude", "pplx"], mode="M2", files=[att], features=dict(attach_cache=True))
j = wait_done(r["job"])
mt = json.loads(runfile(j, "meta.json"))
check("첨부 캐시 — /api/ask 길 · meta.attach_cache(적중 1 · 글자 수 · 시간)",
      mt.get("attach_cache", {}).get("hits") == 1 and mt["attach_cache"]["files"][0]["chars"] == 20000, mt.get("attach_cache"))
code, r = ask(question="첨부 보고 답하라", engines=["claude", "pplx"], mode="M2", files=[att], features=dict(attach_cache=False))
j = wait_done(r["job"])
mt = json.loads(runfile(j, "meta.json"))
check("첨부 캐시 끔 — meta 에 hit 0 · cached 거짓", mt.get("attach_cache", {}).get("hits") == 0
      and mt["attach_cache"]["files"][0]["cached"] is False, mt.get("attach_cache"))
big = "질문\n\n" + "\n\n".join(f"=== 첨부: 문서{i}.md ===\n" + ("가" * 15000) for i in range(4))
q2, info = CM.pplx_fit(big, 40000)
check("Perplexity 부분 입력 — M2 첨부 머리(「=== 첨부: … ===」)를 문서로 알아봄 · 4개 모두 앞부분",
      info and info["docs"] == 4 and all(f"=== 첨부: 문서{i}.md ===" in q2 for i in range(4)) and len(q2) <= 40000, info)

# ═════════════════════════════════ Q4-2 늦은 좌석 상한 ══════════════════════════════════════════════
_real_cap = CM.late_cap_sec
check("늦은 좌석 상한 — 규약 값(M2 120초) · 끄면 0 · 심층 조사 좌석 두 배(Codex deep · Perplexity research)",
      CM.late_cap_sec(dict(mode="M2", features=dict(late_cap=True), cfg={"codex": {}}), "codex") == 120
      and CM.late_cap_sec(dict(mode="M2", features=dict(late_cap=False), cfg={}), "codex") == 0
      and CM.late_cap_sec(dict(mode="M2", features=dict(late_cap=True), cfg={"codex": {"mode": "deep"}}), "codex") == 240
      and CM.late_cap_sec(dict(mode="M2", features=dict(late_cap=True), cfg={"pplx": {"research": "on"}}), "pplx") == 240
      and CM.late_cap_sec(dict(mode="M3", features=dict(late_cap=True), cfg={}), "gemini") == 150)
CM.late_cap_sec = lambda job, key: 1.0 if CM.feature_on(job, "late_cap") else 0.0
SLOW["codex"] = 4.0
t0 = time.time()
code, r = ask(question="빠른 시험", engines=["claude", "codex", "pplx"], mode="M2", features=dict(late_cap=True))
j = wait_done(r["job"])
el = time.time() - t0
fin = runfile(j, "final.md")
res = client.get(f"/api/result/{j['id']}").get_json()
check("늦은 좌석 — 상한 넘으면 그 좌석 없이 다음 단계(전체 < 늦은 좌석 4초) · 「⏱ ChatGPT 늦어 제외 — n초」",
      el < 3.6 and j["results"]["codex"].get("late") and not j["results"]["codex"].get("usable")
      and any(x["line"].startswith("⏱ ChatGPT 늦어 제외 — ") for x in j.get("late") or []), (el, j.get("late")))
check("늦은 좌석 표시 — final.md 머리 · /api/result head·late · 색인 끝 줄",
      "⏱ ChatGPT 늦어 제외" in fin.split("##", 2)[0] + fin[:600] and any("⏱ ChatGPT" in h for h in res.get("head") or [])
      and res.get("late") and any("⏱ ChatGPT" in ln for ln in open(CM.index_path(), encoding="utf-8") if j["id"] in ln), (fin[:400], res.get("head")))
time.sleep(3.5)
check("늦게 온 답 — run 폴더 seat_codex_late.md 에만 저장(종합에는 넣지 않음)",
      os.path.isfile(os.path.join(j["run_dir"], "seat_codex_late.md")) and "codex 의 답" in runfile(j, "seat_codex_late.md")
      and "codex 의 답" not in fin, os.listdir(j["run_dir"]))
code, r = ask(question="빠른 시험", engines=["claude", "codex", "pplx"], mode="M2", features=dict(late_cap=False))
j = wait_done(r["job"], 20)
check("늦은 좌석 상한 끔 — 늦은 좌석을 끝까지 기다림", j["results"]["codex"]["status"] == "done" and not j.get("late"), j.get("late"))
# M3 — 늦은 좌석
SLOW["codex"] = 4.0
src_doc = os.path.join(TMP, "검수대상.md")
with open(src_doc, "w", encoding="utf-8") as fh:
    fh.write("# 문서\n\n§2 본문\n\n§3 숫자 12\n")
code, r = ask(mode="M3", files=[src_doc], author_company="anthropic", features=dict(late_cap=True, rebut=False))
j = wait_done(r["job"])
check("M3 늦은 좌석 — 상한 넘은 좌석 없이 이견 목록 · ⏱ 표시", any(x["seat"] == "codex" for x in j.get("late") or [])
      and "⏱ ChatGPT 늦어 제외" in runfile(j, "final.md"), (j.get("late"), runfile(j, "final.md")[:300]))
SLOW["codex"] = 0.0
CM.late_cap_sec = _real_cap
jm3 = j
time.sleep(4.2)
check("M3 늦게 온 답 — seat_codex_late.md 에만 · seat_codex.md(최종본)는 덮지 않음 · 좌석 판정 그대로(partial)",
      os.path.isfile(os.path.join(jm3["run_dir"], "seat_codex_late.md")) and "중간 저장" not in runfile(jm3, "seat_codex.md")
      and jm3["results"]["codex"]["status"] == "partial", (os.listdir(jm3["run_dir"]), runfile(jm3, "seat_codex.md")[:120]))

# ═════════════════════════════════ Q1 — M3 반박 ═════════════════════════════════════════════════════
code, r = ask(mode="M3", files=[src_doc], author_company="anthropic", features=dict(rebut=True, guide=True))
j = wait_done(r["job"])
fin = runfile(j, "final.md")
base = [x for x in j["issues"] if x.get("review_phase") != "rebut"]
# M3 좌석 = 작성 회사(anthropic) 제외 2(codex·gemini) + Perplexity 자동 = 3 · 좌석마다 「A-1」 다툼 1 · 「내-2 철회」 1
#   A = 다른 좌석 중 첫째 → codex 는 gemini 1번을, gemini·pplx 는 codex 1번을 다툰다 → 다툼 표시 지적 2개
check("M3 반박 — 좌석 3 · 다른 좌석 지적 「A-1」 다툼 표시(대상 지적 2개) · 「내-2 철회」 스스로 표시 3",
      len(j.get("rebut") or {}) == 3 and sum(1 for x in base if x.get("rebut_by")) == 2
      and sum(1 for x in base if (x.get("rebut_self") or "").startswith("철회")) == 3, [(x["seat"], x.get("rebut_by"), x.get("rebut_self")) for x in base])
check("M3 final.md — 「반박」 칸 · 「판단이 갈린 항목(반박 뒤에도 갈린 것만)」 · 반박 지적 수",
      "| 반박 |" in fin and "## 판단이 갈린 항목(반박 뒤에도 갈린 것만)" in fin and "다툼(" in fin and "스스로 철회" in fin
      and "반박 지적 3건" in fin, fin[-1200:])
check("M3 반박 — issues.jsonl review_phase=rebut 3 · 원장 행 rebut 3(seat_calls 와 함께 · m3 3)",
      sum(1 for ln in runfile(j, "issues.jsonl").splitlines() if '"review_phase": "rebut"' in ln) == 3
      and sum(1 for x in CM.ledger_rows(j) if x.get("review_phase") == "rebut") == 3
      and sum(1 for x in CM.ledger_rows(j) if x.get("review_phase") == "m3") == 3)
check("M3 지시문 공통 4줄(지시문 켬)", any(p.startswith("[답하는 방식 — 공통 4줄]") and "독립 검수자" in p for p in PROMPTS["codex"]))
check("반박 ③ 파싱 — 글머리표 줄만(각주·근거 목록·문단 줄 뺌) · 「A-n」·「내-n」 → 실제 지적 id(실호출 STEP 6 적발)",
      CM._bullets("- 결정 2 — 갈림\n근거: [1] 출처\n- [1] 각주\n- **근거:** x\n1. 결정 5 — 보류\n없음") == ["결정 2 — 갈림", "결정 5 — 보류"]
      and CM.relabel_refs("내-2·A-1 은 다르다", "codex", {"gemini": "A"},
                          {"codex": [dict(id="r#0001"), dict(id="r#0002")], "gemini": [dict(id="r#0009")]}) == "ChatGPT r#0002·Gemini r#0009 은 다르다"
      and "내-" not in fin.split("## 판단이 갈린 항목", 1)[1], fin.split("## 판단이 갈린 항목", 1)[1][:300])
code, r = ask(mode="M3", files=[src_doc], author_company="anthropic", features=dict(rebut=False))
j = wait_done(r["job"])
check("M3 반박 끔 — 반박 칸·절 없음(종전 꼴)", "| 반박 |" not in runfile(j, "final.md") and not j.get("rebut_calls"))

# 반박 마감 — deadline 을 넘긴 좌석은 기다리지 않는다
SLOW["rebut"] = 3.0
jd = dict(id="dl", mode="M2", question="q", features=dict(rebut=True), cfg={}, engines=["claude", "codex"], limits={"seat_calls": 20},
          _ctx={}, results={})
t0 = time.time()
rr = CM.run_rebut(jd, {"claude": "가", "codex": "나"}, "answer", deadline=time.time() + 0.5)
check("반박 마감 — 마감 넘긴 좌석은 「반박 늦어 제외」(기다리지 않음)", time.time() - t0 < 1.5 and all(v.get("late") for v in rr.values()), rr)
SLOW["rebut"] = 0.0
jl = dict(id="lim", mode="M2", question="q", features=dict(rebut=True), cfg={}, engines=["claude", "codex"], limits={"seat_calls": 3},
          _ctx={}, results={})
rr = CM.run_rebut(jl, {"claude": "가", "codex": "나"}, "answer")
check("좌석 호출 상한 — 답 2 + 반박 1 = 3 에서 멈춤(상한 도달 기록)", sum(1 for v in rr.values() if v["ok"]) == 1 and jl.get("limit_hit"), jl.get("limit_hit"))
j1 = dict(id="one", mode="M2", features=dict(rebut=True))
check("반박 — 답한 좌석 1개면 생략(사유 기록 · 호출 0)", CM.run_rebut(j1, {"claude": "가", "codex": ""}) == {}
      and "답한 좌석 1개" in j1.get("rebut_skip", "") and not j1.get("rebut_calls"), j1)
time.sleep(3.2)

# ═════════════════════════════════ 앞 회차 회귀 ═════════════════════════════════════════════════════
for name, n in (() if os.environ.get("R5D_QUICK") else (("test_r5c.py", 82),)):     # R5D_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=1500)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"{name} {n}항 다시 PASS(안에서 test_r5b1 88 → r5a 33 · r5b 68 재실행)", p.returncode == 0 and last and f"PASS {n}" in last[0]
          and "FAIL 0" in last[0], (last or [p.stdout[-600:]])[0])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
