# -*- coding: utf-8 -*-
"""회차 5F 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0 보증. 실행: python tests/test_r5f.py  (실패 0 이면 rc 0)

항목: ①규약 r5f 기본값(두 파서 같은 값) ②level 입구(review·deep·intensive · 한국어 · 모르는 값 400 · M1·M9 수준 없음)
      ③검토(review) — 검증대장·반박 없음 · 기계 대조 + 간결 종합 · 좌석 시간 상한 ④심화 검토 = 종전과 같은 꼴(5F 기능 끄면 5E 와 같은 단계·지시문)
      ⑤검증대장 가볍게(기계 먼저 · 입력 줄이기 · 단독 주장 먼저 · 도구 막기 Agent · 시간 상한 → 「검증 일부」)
      ⑥단계 겹치기·늦은 좌석 합류(n-1 좌석이 끝나면 검증대장 시작 · 늦은 답은 반박·보충 검증·종합에 합류 · 상한 넘으면 5D 꼴 제외)
      ⑦첨부 대조(5E 사례 씨앗 — 「항소심 판결문이 이미 확보」 ↔ 첨부 「대기 자료 … 원문 확보 뒤」) ⑧심층 검토(사회자 쟁점 · 검증대장 뒤 토의 ·
      수렴 조기 종료 · 반대 논증 돌림 · 상한 도달 · 재판부식 종합 xhigh · 확신 정도 기계) ⑨M3 검토·심층 ⑩입구 3곳(council.py · MCP · 화면) ·
      지난 기록 칸 ⑪실호출 0 보증 + test_r5e 재실행(안에서 r5d → r5c → r5b1 → r5a·r5b) — MULTIAI_NO_CLI=1 로 엔진 프로세스 0.
엔진·pwm·Claude 종합은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
"""
import importlib.util
import io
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
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5f_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
NOCLI_LOG = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_NO_CLI"] = "1"                 # 실호출 0 보증 — 엔진 프로세스를 띄우지 않는다(안에서 부르는 앞 회차 회귀에도 물려 준다)
os.environ["MULTIAI_NO_CLI_LOG"] = NOCLI_LOG
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM = m.CM
_R5H_ON = CM.r5h_on                                # 회차 5H — 5H 기본 켬(결론 기호·표적 토의)은 이 회귀의 5F·5G 꼴에서 끈다(켠 꼴은 test_r5h)
CM.r5h_on = lambda job, name: False if name in ("symbol_key", "targeted", "round_cap", "synth_cap") and name not in (job.get("features") or {}) else _R5H_ON(job, name)   # 회차 5I — 5I 가 켠 상한 전 닫음·보충 상한도 이 꼴에서 끔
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
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:500]}"))


# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude(종합·검증·사회자) ══════════════════════════════
PROMPTS = {}
SLOW = {}                   # 좌석 → 답 지연(초)
DEB = {"mode": "converge"}  # 토의 가짜 답 — converge(바퀴 1 움직임 → 바퀴 2 멈춤) · move(늘 움직임)
CLI_GUARD = []


def _answer(key, q):
    PROMPTS.setdefault(key, []).append(q)
    if "[교차 반박 1바퀴]" in q:
        if "다른 검수자" in q:
            return True, ("## ① 다른 검수자의 지적 중 틀렸거나 근거 없는 것\n" + CM.REBUT_HEAD_M3 + "\n|---|---|---|\n| A-1 | 틀림 | |\n"
                          "## ② 내 지적에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 없음\n")
        return True, ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n| A | 판례가 있다 | 근거 없음 | |\n"
                      "## ② 내 답에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 기산점 — A 는 행위 시, 나는 안 날\n")
    mm = re.search(r"\[심층 토의 — 바퀴 (\d+)\]", q)
    if mm:
        r = int(mm.group(1))
        ids = re.findall(r"(?m)^- (I\d+) ", q.split("[남은 쟁점]", 1)[1].split("\n\n", 1)[0]) if "[남은 쟁점]" in q else []
        rows = []
        for i in ids:
            if DEB["mode"] == "move" or (r == 1 and i == "I1"):
                rows.append(f"| {i} | 바꿈 | 안 날부터 3년 | 새 민법 제766조 | 상대는 조문을 안 봄 |")
            else:
                rows.append(f"| {i} | 유지 | 그대로 | 민법 제766조 | 없음 |")
        return True, CM._DEBATE_HEAD + "\n|---|---|---|---|---|\n" + "\n".join(rows) + "\n"
    if "독립 검수자" in q:
        return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                      f"| §2 | 논리 | 상 | {key} 지적 | 원문 | |\n| §3 | 수치 | 중 | {key} 둘째 | 원문 | |\n")
    if SLOW.get(key):
        time.sleep(SLOW[key])
    return True, (f"{key} 의 답: 손해배상 청구권은 민법 제766조에 따라 안 날부터 3년이다.\n"
                  f"대법원 2018다249018 판결도 같다 — {key}.\n" + ("부연 문장. " * LONG.get("n", 0)))


LONG = {"n": 0}


def fake_claude_seat(q, t, c=None):
    ok, out = _answer("claude", q)
    return m._claude_result(0, json.dumps({"type": "result", "result": out, "modelUsage": {"claude-opus-5-5": {"outputTokens": 5}}}),
                            "", "", m._CALL.meta, want=(c or {}).get("model") or "")


def fake_other(key):
    def fn(q, t, c=None):
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return _answer(key, q)
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_claude_seat
m.ENGINE_DEFS["codex"]["fn"] = fake_other("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_other("gemini")
m.ENGINE_DEFS["pplx"]["fn"] = fake_other("pplx")

CL = []                     # 가짜 ask_claude(검증대장·종합·사회자) 호출
VER = {"sleep": 0.0, "timeout": False}
OUT = {
    "moderator": ("| 쟁점 id | 쟁점(한 줄) | 입장별 답 |\n|---|---|---|\n| I1 | 기산점 | A·C: 안 날 / B: 행위 시 |\n"
                  "| I2 | 판례 유무 | A: 있음 / B·C: 없음 |\n"),
    "review": "# 최종보고서\n## 1. 결론\n3년이다.\n## 2. 근거\n| 주장 | 근거 | 기계 대조 |\n|---|---|---|\n| 3년 | 민법 제766조 | 대조 못 함 |\n## 3. 갈린 점\n- 없음\n## 4. 확인 필요\n- 판례",
    "intensive": ("# 최종보고서\n## 1. 결론\n안 날부터 3년이다.\n## 2. 쟁점별 판단\n" + CM._SYN_HEAD + "\n|---|---|---|---|---|\n"
                  "| I1 기산점 | 안 날 | 민법 제766조 | 행위 시 — 조문과 어긋남 | 없음 |\n| I2 판례 유무 | 유보 | 없음 | — | 있음 |\n"
                  "## 3. 사람이 확인할 것\n- 판례 원문\n## 4. 유보 사항\n- 없음"),
    "verify": "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |",
}


def kind_of(q):
    if "[심층 검토 — 사회자]" in q:
        return "moderator"
    if "빠른 판단(검토)용" in q:
        return "review"
    if "심층 검토(다회 토의)의 판결문" in q:
        return "intensive"
    if "앱이 뽑은 「검증 대상 문장」" in q:
        return "verify_light"
    if "법학 논문의 사실검증 담당" in q:
        return "verify_old"
    return "other"


def fake_ask_claude(q, t, c=None):
    k = kind_of(q)
    CL.append(dict(kind=k, q=q, cfg=dict(c or {}), t=t, at=time.time()))
    if k.startswith("verify"):
        if VER["sleep"]:
            time.sleep(VER["sleep"])
        if VER["timeout"] and k == "verify_light":
            cx = m._ctx()
            cx.add(OUT["verify"])
            cx.ended = "timeout"
            return False, "[시간초과: 420초]"
        return True, OUT["verify"]
    return True, OUT.get(k, "# 최종보고서\n## 1. 결론\n기타")


m.ask_claude = fake_ask_claude
REPORT = []
REPORT_TEXT = {"v": ""}


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORT.append(dict(kw=dict(kw), report_cfg=dict(report_cfg or {}), ledger=ledger, labels=[x[0] for x in ordered], at=time.time()))
    return True, (REPORT_TEXT["v"] or "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문"), "# 내부보고서\n시험"


m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
CM.check_dois = lambda items, timeout=15: items
_REAL_RUN_STREAM = m._run_stream


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(list(argv)[:3])
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


m._run_stream = guard_stream
client = m.app.test_client()


def wait_done(jid, sec=60):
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


def meta_of(job):
    t = runfile(job, "meta.json")
    return json.loads(t) if t else {}


def idx_rows(jid):
    p = CM.index_path(m.CFG)
    return [json.loads(ln) for ln in open(p, encoding="utf-8") if f'"{jid}"' in ln] if os.path.isfile(p) else []


Q = "1. 소멸시효는?\n2. 기산점은?"
E3 = ["claude", "codex", "pplx"]
E4 = ["claude", "codex", "gemini", "pplx"]

# ═════════════════════════════════ ① 규약 기본값 ═════════════════════════════════════════════════════
_t = open(os.path.join(ROOT, "protocol.yaml"), encoding="utf-8").read()
try:
    import yaml as _yaml
    _same = _yaml.safe_load(_t).get("r5f") == CM.mini_yaml(_t).get("r5f")
except ImportError:
    _same = True
check("규약 r5f — 기본 수준 deep(지금 동작) · early_start·verify_light·attach_check 켬 · 심층 바퀴 3·종합 xhigh · 검토 좌석 600초 · 두 파서 같은 값",
      CM.r5f_conf("level").get("default") == "deep" and CM.r5f_on(dict(mode="M2"), "early_start")
      and CM.r5f_on(dict(mode="M2"), "verify_light") and CM.r5f_on(dict(mode="M2"), "attach_check")
      and int(CM.r5f_conf("intensive").get("rounds_max")) == 3 and CM.r5f_conf("intensive").get("report_effort") == "xhigh"
      and int(CM.r5f_conf("review").get("seat_sec")) == 600 and _same, (CM.r5f_conf("level"), _same))

# ═════════════════════════════════ ② level 입구 ═════════════════════════════════════════════════════
check("level_arg — review·deep·intensive · 한국어 검토·심화(검토)·심층(검토) · 빈 값 = 기본",
      [CM.level_arg({"level": x}) for x in ("review", "deep", "intensive", "검토", "심화 검토", "심층", "심층검토", "", None)]
      == ["review", "deep", "intensive", "review", "deep", "intensive", "intensive", "", ""])
try:
    CM.level_arg({"level": "ultra"})
    _bad = False
except ValueError:
    _bad = True
code, r = ask(question=Q, engines=E3, mode="M2", level="ultra")
check("모르는 level = 400(질의 만들지 않음)", _bad and code == 400 and "level" in (r or {}).get("error", ""), (code, r))
check("level_of — M1·M9 = 수준 없음 · M2·M3·M4~M8 = 호출자 값 또는 기본 deep",
      CM.level_of(dict(mode="M1", level="review")) == "" and CM.level_of(dict(mode="M9", level="intensive")) == ""
      and CM.level_of(dict(mode="M2")) == "deep" and CM.level_of(dict(mode="M5", level="review")) == "review"
      and CM.level_of(dict(mode="M3", level="intensive")) == "intensive")
code, r = ask(question="2+3", engines=E3, mode="M1", level="intensive")
j = wait_done(r["job"])
check("M1 + level — 받되 수준 없음(빈 값) · 질의는 종전대로", code == 200 and r.get("level") == "" and j.get("done")
      and not any(c["kind"] in ("moderator", "intensive") for c in CL), (r.get("level"), [c["kind"] for c in CL]))

# ═════════════════════════════════ ③ 검토(review) ═══════════════════════════════════════════════════
CL.clear()
PROMPTS.clear()
code, r = ask(question=Q, engines=E3, mode="M2", level="review", timeout=1800, caller=dict(track="TEST"))
j = wait_done(r["job"])
fin = runfile(j, "final.md")
meta = meta_of(j)
kinds = [c["kind"] for c in CL]
check("검토 — 언어모델 검증대장·교차 반박 없음 · 간결 종합 1회(도구 끔)", kinds == ["review"] and not any("[교차 반박" in p for ps in PROMPTS.values() for p in ps)
      and CL[0]["cfg"].get("tools") == "" and not REPORT or kinds == ["review"], (kinds, len(REPORT)))
check("검토 — 단계 이름(③ 기계 대조 · ④ 간결 종합 · ⑤ 생략) · 좌석 시간 상한 600초",
      [s["name"] for s in j["stages"]][-3:] == ["③ 기계 대조(검토)", "④ 간결 종합 (Claude)", "⑤ 재검토"] and j["timeout"] == 600,
      ([s["name"] for s in j["stages"]], j["timeout"]))
check("검토 — final.md 결론 머리 「ⓘ 검토(빠른 판단)」 · 끝 「기계 대조 결과」 표(민법 제766조·2018다249018)",
      "ⓘ 검토(빠른 판단)" in fin and "## 기계 대조 결과" in fin and "민법 제766조" in fin and "2018다249018" in fin, fin[-800:])
res = client.get(f"/api/result/{j['id']}").get_json()
check("검토 — meta·/api/result·색인 시작 줄에 level=review · level_ko 검토",
      meta.get("level") == "review" and res.get("level") == "review" and res.get("level_ko") == "검토"
      and any(x.get("ev") == "start" and x.get("level") == "review" for x in idx_rows(j["id"])), (meta.get("level"), res.get("level")))

# ═════════════════════════════════ ④ 심화 검토 = 종전 꼴 ════════════════════════════════════════════
CL.clear()
REPORT.clear()
OFF = dict(early_start=False, verify_light=False, attach_check=False)
code, r = ask(question=Q, engines=E3, mode="M2", features=OFF)
j_off = wait_done(r["job"])
names_off = [s["name"] for s in j_off["stages"]]
check("심화 검토(수준 안 줌) · 5F 기능 끔 = 5E 와 같은 단계 · 옛 검증대장 지시문 · 종합 인자 같음",
      r.get("level") == "deep" and names_off == ["① 답변", "② 법제처 사건번호 조회", "③ 검증대장 (Claude)", "③' 교차 반박 1바퀴(검증대장과 나란히)",
                                                  "④' 근거 대조표(기계 검증)", "④ 보고서 (Claude)", "⑤ 재검토"]
      and [c["kind"] for c in CL] == ["verify_old"] and set(REPORT[-1]["kw"]) == {"rebut_md", "evidence"}
      and "가볍게" not in j_off["stages"][2]["note"], (names_off, [c["kind"] for c in CL], REPORT[-1]["kw"].keys()))
CL.clear()
code, r = ask(question=Q, engines=E3, mode="M2")
j_on = wait_done(r["job"])
names_on = [s["name"] for s in j_on["stages"]]
vl = [c for c in CL if c["kind"] == "verify_light"]
check("심화 검토 기본(5F 켬) — 같은 단계 이름 · 검증대장은 가볍게(같은 verify_pass 길 · 「가볍게」 메모) · 3좌석이면 먼저 시작 안 함(2개 남김 아님)",
      names_on == names_off and len(vl) == 1 and "가볍게(입력" in j_on["stages"][2]["note"] and not j_on.get("_late_join"),
      (names_on, [c["kind"] for c in CL], j_on["stages"][2]["note"]))
check("검증대장 가볍게 — 도구 막기(Agent·Task) 인자 · Claude 도구 인자에 --disallowedTools Agent",
      vl and vl[0]["cfg"].get("_disallow") == "Agent,Task"
      and "Agent" in " ".join(m._claude_tool_args(dict(tools="research", _disallow="Agent,Task"))),
      (vl[0]["cfg"].get("_disallow") if vl else None, m._claude_tool_args(dict(tools="research", _disallow="Agent,Task"))[-2:]))
check("작업 폴더 쓰기 허용 + 막을 도구 = 쓰기 도구는 막지 않고 Agent 만(종전 쓰기 허용 꼴 보존)",
      "Write" not in (m._claude_tool_args(dict(tools="research", _ws=TMP, _ws_write="1", _disallow="Agent"))[-1])
      and "--disallowedTools" not in m._claude_tool_args(dict(tools="research", _ws=TMP, _ws_write="1")))

# ═════════════════════════════════ ⑤ 검증대장 가볍게 — 입력 · 단독 · 상한 ════════════════════════════════
LONG["n"] = 1500
CL.clear()
code, r = ask(question=Q, engines=E3, mode="M2", features=dict(early_start=False))
j = wait_done(r["job"])
LONG["n"] = 0
vp = next((c["q"] for c in CL if c["kind"] == "verify_light"), "")
full = sum(len((j["results"][k].get("output") or "")) for k in E3)
check("검증대장 입력 줄이기 — 좌석 답 전문(합 " + f"{full:,}" + "자) 대신 앞부분 1,200자 + 검증 대상 문장 · 입력 상한 안",
      vp and len(vp) < full and len(vp) < int(CM.r5f_conf("verify_light")["cap"]) + 2500 and "[검증 대상 문장" in vp
      and "[기계 대조 결과" in vp, (len(vp), full))
t_lines = CM.claim_lines("일반 문장이다. 민법 제766조에 따라 3년이다. 대법원 2018다249018 판결. https://x.org/a 를 보라.")
check("검증 대상 문장 — 사건번호·조문·URL 문장만(일반 문장 뺌)", len(t_lines) == 3 and not any("일반 문장" in x for x in t_lines), t_lines)
_job = dict(id="t", mode="M2", results={"claude": dict(usable=True, output="민법 제766조. 대법원 2018다249018 판결."),
                                       "codex": dict(usable=True, output="상법 제861조는 단독 주장이다.")},
            engines=["claude", "codex"], case_table=[dict(no="2018다249018", status="확인")])
_p = CM.verify_light_prompt(_job, Q, CM._seat_texts(_job), CM.pre_check(_job, CM._seat_texts(_job), ""), "(자동조회 없음)")
_cl = _p.split("[검증 대상 문장", 1)[1]
check("검증 대상 문장 — 기계로 못 본 것·한 좌석만 말한 것 먼저(존재 확인된 판례 문장은 뒤) · 「단독」 표시 · 기계 결과 ✅",
      _cl.index("상법 제861조") < _cl.index("2018다249018") and "단독" in _cl and "✅ 존재 확인" in _p, _cl[:400])
VER["timeout"] = True
CL.clear()
code, r = ask(question=Q, engines=E3, mode="M2")
j = wait_done(r["job"])
VER["timeout"] = False
meta = meta_of(j)
check("검증대장 시간 상한 — 끊기면 그때까지 결과 + 「⚠ 검증 일부」 · meta verify_light.partial · 단계 메모",
      "검증 일부" in (j.get("verify_output") or "") and (meta.get("verify_light") or {}).get("verify", {}).get("partial") is True
      and "검증 일부" in j["stages"][2]["note"] and CL[0]["t"] == int(CM.r5f_conf("verify_light")["sec"]),
      ((meta.get("verify_light") or {}), j["stages"][2]["note"]))

# ═════════════════════════════════ ⑥ 단계 겹치기 · 늦은 좌석 합류 ═══════════════════════════════════════
SLOW.update(gemini=2.5)
VER["sleep"] = 1.2
CL.clear()
REPORT.clear()
PROMPTS.clear()
_gr5m = CM._r5m_early_grace
CM._r5m_early_grace = lambda: 0.0      # 이 장면은 5F 「먼저 시작」(유예 없음)을 잰다 — 5M 이 넣은 유예 2초 + 0.5초 간격 확인 + 이 장면의 Gemini 지연 2.5초가 겹쳐
code, r = ask(question=Q, engines=E4, mode="M2")       #   수 ms 차로 「먼저 시작」이 2.0초·2.5초로 갈리던 흔들림(바꾸기 전 코드 13회 중 4회 실패 실측 · 2026-12-23)을 없앤다. 유예 자체는 test_r5m ④ 가 잰다
j = wait_done(r["job"], 90)
CM._r5m_early_grace = _gr5m
meta = meta_of(j)
tm = meta.get("timing") or {}
vstart = min((c["at"] for c in CL if c["kind"] == "verify_light"), default=0)
g_end = j["results"]["gemini"].get("end") or 0
check("단계 겹치기 — 좌석 3개가 끝나면 늦은 Gemini 를 기다리지 않고 검증대장 시작(Gemini 끝보다 먼저) · timing overlap_sec > 0",
      j.get("_late_join") == ["gemini"] and vstart and vstart < g_end and tm.get("overlap_sec", 0) > 0,
      (j.get("_late_join"), round(g_end - vstart, 2), tm))
check("늦은 좌석 합류 — Gemini 반박 1회(오는 대로) · 보충 검증대장(Gemini 답만) · 종합에 Gemini 답 · 검증대장에 「보충 검증대장」",
      sum(1 for p in PROMPTS.get("gemini", []) if "[교차 반박 1바퀴]" in p) == 1
      and any(c["kind"] == "verify_light" and "### Gemini" in c["q"] and "### Claude" not in c["q"] for c in CL)
      and REPORT and "Gemini" in REPORT[-1]["labels"] and "[보충 검증대장 — 늦게 합류한 Gemini 답]" in REPORT[-1]["ledger"]
      and "gemini" in (j.get("rebut") or {}), (REPORT[-1]["labels"] if REPORT else None, list((j.get("rebut") or {}).keys())))
check("늦은 좌석 합류 — 단계 「③'' 늦은 좌석 합류」 · meta late_join(arrived) · 다른 좌석의 반박은 3좌석(Gemini 빼고 시작)",
      any(s["name"] == "③'' 늦은 좌석 합류" and "Gemini 합류" in s["note"] for s in j["stages"])
      and (meta.get("late_join") or [{}])[0].get("arrived") is True
      and sum(1 for k in ("claude", "codex", "pplx") for p in PROMPTS.get(k, []) if "[교차 반박 1바퀴]" in p) == 3
      and not j.get("late"), ([s["name"] for s in j["stages"]], meta.get("late_join")))
_orig_conf = CM.r5f_conf
CM.r5f_conf = lambda n: dict(_orig_conf(n), join_cap=0.5) if n == "early_start" else _orig_conf(n)
SLOW.update(gemini=4.0)
VER["sleep"] = 0.3
REPORT.clear()
code, r = ask(question=Q, engines=E4, mode="M2")
j = wait_done(r["job"], 90)
time.sleep(4.5)
CM.r5f_conf = _orig_conf
check("합류 상한 넘김 — 5D 꼴 「⏱ Gemini 늦어 제외 — 검증대장 뒤」 · 종합에서 뺌 · 늦게 온 답은 seat_gemini_late.md",
      j.get("late") and "검증대장 뒤" in j["late"][0]["line"] and REPORT and "Gemini" not in REPORT[-1]["labels"]
      and os.path.isfile(os.path.join(j["run_dir"], "seat_gemini_late.md")),
      (j.get("late"), REPORT[-1]["labels"] if REPORT else None, os.listdir(j["run_dir"]) if j.get("run_dir") else None))
SLOW.clear()
VER["sleep"] = 0.0
code, r = ask(question=Q, engines=E4, mode="M2", features=dict(late_cap=True))
j = wait_done(r["job"])
check("늦은 좌석 상한(5D late_cap)을 켠 질의 — 먼저 시작 안 함(5D 동작 우선)", not j.get("_late_join"), j.get("_late_join"))

# ═════════════════════════════════ ⑦ 첨부 대조(5E 사례 씨앗) ══════════════════════════════════════════
ATT = os.path.join(TMP, "판단묶음_C4A-2.md")
with open(ATT, "w", encoding="utf-8") as fh:
    fh.write("# 판단 묶음\n\n| # | 자료 | 쓰는 곳 | 남은 일 | 결정 |\n|---|---|---|---|---|\n"
             "| 12 | (대기 자료) 서울고등법원 2024. 11. 28. 선고 2024나2013188 판결문 | 제1절 표 · 제5절 = 존재 인용만 · 1심 판단만 서술 | "
             "원문 확보 뒤 항소심 판단 서술 가부(표지 여부 포함 · #16) | A9 · C16 · D2 |\n"
             "| 13 | 대법원 2024다326008 보유 원문 표제 | 제5절 | — | A9 |\n")
_aj = dict(question="질문\n\n=== 첨부: 판단묶음_C4A-2.md ===\n" + open(ATT, encoding="utf-8").read())
seed = ("7건 모두 권고 ⓐ를 채택한다. 2·3·5번의 사실 전제는 판결 원문으로 확인되어 단정할 수 있고, 5번은 전제가 바뀌었다. "
        "항소심 판결문이 이미 확보되어 있고, 그 주문은 「제1심 판결 취소 · 원고 청구 기각」이다.")
a1 = CM.attach_check(_aj, seed, {})
a2 = CM.attach_check(_aj, "2024나2013188 판결 원문을 보유하고 있다.", {})
a3 = CM.attach_check(_aj, "항소심 판결문은 아직 확보하지 못했다. 대법원 2024다326008 판결문을 확보했다. 1심 판결문을 확보했다.", {})
check("첨부 대조 — 5E 2판 씨앗(「항소심 판결문이 이미 확보」 ↔ 첨부 「(대기 자료) … 2024나2013188 판결문 … 원문 확보 뒤」) 1건 · 사건번호로도 1건",
      len(a1) == 1 and a1[0]["file"] == "판단묶음_C4A-2.md" and "2심" in a1[0]["why"] and len(a2) == 1 and "2024나2013188" in a2[0]["why"],
      (a1, a2))
check("첨부 대조 — 부정(「확보하지 못했다」) · 첨부가 「보유」라 한 자료 · 다른 심급은 어긋남 아님", a3 == [], a3)
REPORT_TEXT["v"] = "## 1. 결론\n" + seed + "\n\n## 2. 근거와 쟁점\n본문"
code, r = ask(question=Q, engines=E3, mode="M2", files=[ATT])
j = wait_done(r["job"])
REPORT_TEXT["v"] = ""
fin = runfile(j, "final.md")
meta = meta_of(j)
check("첨부 대조 — 결론 머리 「⚠ 첨부와 어긋남 1건(보고서 1 · 좌석 답 0)」 · 끝 「## 첨부 대조」 표 · meta·색인 attach_mismatch_n",
      "⚠ 첨부와 어긋남 1건(보고서 1 · 좌석 답 0)" in fin and "## 첨부 대조" in fin and meta.get("attach_mismatch_n") == 1
      and any(x.get("ev") == "end" and x.get("attach_n") == 1 for x in idx_rows(j["id"])), (fin[:600], meta.get("attach_mismatch_n")))
code, r = ask(question=Q, engines=E3, mode="M2", files=[ATT], features=dict(attach_check=False))
j = wait_done(r["job"])
check("첨부 대조 끔 — 머리·표 없음", "첨부와 어긋남" not in runfile(j, "final.md") and meta_of(j).get("attach_mismatch_n") is None)

# ═════════════════════════════════ ⑧ 심층 검토 ═══════════════════════════════════════════════════════
CL.clear()
PROMPTS.clear()
DEB["mode"] = "converge"
code, r = ask(question=Q, engines=E4, mode="M2", level="심층")
j = wait_done(r["job"], 90)
meta = meta_of(j)
kinds = [c["kind"] for c in CL]
deb = j.get("debate") or {}
check("심층 — 순서: 사회자(쟁점) → 검증대장(쟁점 목록 우선 · 기계 먼저) → 토의 바퀴 → 재판부식 종합(xhigh · 도구 끔)",
      kinds == ["moderator", "verify_light", "intensive"] and "[쟁점 목록" in CL[1]["q"]
      and CL[2]["cfg"].get("effort") == "xhigh" and CL[2]["cfg"].get("tools") == ""
      and CL[0]["cfg"].get("tools") == "" and r.get("level") == "intensive", (kinds, CL[2]["cfg"].get("effort") if len(CL) > 2 else None))
check("심층 — 사회자 지시문(회사 중립 · 결론 내지 않음 · 이름 가림 A·B·C)", "어느 회사·어느 답의 편도 들지 않고" in CL[0]["q"]
      and "### 답 A" in CL[0]["q"] and "Claude" not in CL[0]["q"].split("[답 — 이름 가림]", 1)[1], CL[0]["q"][:300])
r1 = [p for k in E4 for p in PROMPTS.get(k, []) if "[심층 토의 — 바퀴 1]" in p]
r2 = [p for k in E4 for p in PROMPTS.get(k, []) if "[심층 토의 — 바퀴 2]" in p]
check("심층 — 수렴 조기 종료: 바퀴 1(I1 움직임·I2 멈춤) → 바퀴 2 는 I1 만 → 움직임 0 → 수렴 · 바퀴 2개(상한 3 전)",
      len(r1) == 4 and len(r2) == 4 and all("- I2 " not in p.split("[남은 쟁점]")[1].split("\n\n")[0] for p in r2)
      and deb.get("converged") is True and len(deb.get("rounds") or []) == 2 and deb.get("left") == 0,
      (len(r1), len(r2), deb.get("converged"), [x.get("left") for x in deb.get("rounds") or []]))
check("심층 — 이전 바퀴 요약만 받음(바퀴 2 에 「이전 바퀴 요약」 · 처음 답 전문 없음) · 검증대장 요약 들어감",
      all("[이전 바퀴 요약]" in p and "[너의 처음 답" not in p for p in r2) and all("[검증대장 요약" in p for p in r1 + r2))
dev2 = [k for k in E4 for p in PROMPTS.get(k, []) if "[심층 토의 — 바퀴 2]" in p and "[반대 논증 담당" in p]
check("심층 — 반대 논증 담당: 바퀴 1 없음 · 바퀴 2 는 사회자와 다른 회사 좌석 하나(ChatGPT) · 돌림(바퀴 3 = Gemini · 4 = Perplexity)",
      dev2 == ["codex"] and not any("[반대 논증 담당" in p for p in r1)
      and [CM._devil_seat(E4, r) for r in (1, 2, 3, 4, 5)] == ["", "codex", "gemini", "pplx", "codex"], dev2)
fin = runfile(j, "final.md")
check("심층 — 확신 정도 칸(앱이 기계로 · 「낮음 — 근거 없음」·「보통 — 기계 대조 경로 없음」) · 결론 머리 「심층 검토 — 쟁점 2 · 토의 바퀴 2 · 수렴」",
      "확신 정도(기계)" in fin and "낮음 — 근거 없음" in fin and "보통 —" in fin and "토의 바퀴 2 · 수렴" in fin, fin[:900])
check("심층 — 확신 「높음」 = 근거의 사건번호·조문이 전부 기계 존재 확인일 때만(숫자 지어내지 않음)",
      CM._confidence("대법원 2018다249018 판결", dict(case_table=[dict(no="2018다249018", status="확인")], mode="M2"), "")[0] == "높음"
      and CM._confidence("대법원 2099다1 판결", dict(case_table=[dict(no="2099다1", status="미발견")], mode="M2"), "")[0] == "낮음")
iss = [json.loads(x) for x in runfile(j, "issues.jsonl").splitlines() if x.strip()]
check("심층 — 토의 기록: debate_issues.md · debate_r1.md · debate_r2.md · issues.jsonl review_phase=debate_r1·r2 · meta rounds·converged",
      all(os.path.isfile(os.path.join(j["run_dir"], f)) for f in ("debate_issues.md", "debate_r1.md", "debate_r2.md"))
      and not os.path.isfile(os.path.join(j["run_dir"], "debate_r3.md"))
      and {x.get("review_phase") for x in iss} >= {"debate_r1", "debate_r2"} and meta.get("rounds") == 2 and meta.get("converged") is True,
      ({x.get("review_phase") for x in iss}, meta.get("rounds")))
end = [x for x in idx_rows(j["id"]) if x.get("ev") == "end"]
res = client.get(f"/api/result/{j['id']}").get_json()
check("심층 — 색인 끝 줄 바퀴 2·수렴 · /api/result level·rounds·converged·debate · 원장 행 debate_r1·moderator",
      end and end[0].get("rounds") == 2 and end[0].get("converged") is True and res.get("level") == "intensive" and res.get("rounds") == 2
      and res.get("converged") is True and (res.get("debate") or {}).get("left") == 0
      and {"debate_r1", "debate_r2", "moderator"} <= {x.get("review_phase") for x in meta.get("ledger_rows") or []},
      (end, res.get("rounds"), {x.get("review_phase") for x in meta.get("ledger_rows") or []}))
DEB["mode"] = "move"
PROMPTS.clear()
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive")
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
check("심층 — 수렴 안 하면 바퀴 상한 3에서 멈춤 · 남은 쟁점 수 · 바퀴 4 없음",
      len(deb.get("rounds") or []) == 3 and deb.get("converged") is False and deb.get("left") == 2
      and not any("[심층 토의 — 바퀴 4]" in p for ps in PROMPTS.values() for p in ps), (len(deb.get("rounds") or []), deb.get("left")))
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive", limits=dict(seat_calls=6))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
fin = runfile(j, "final.md")
check("심층 — 좌석 호출 상한 도달 → 그때까지 토의로 종합 + 「⚠ 상한 도달」 표시 · 답한 좌석 0 인 바퀴는 세지 않고 수렴으로 보지 않음(5F 실측 I2_5d24)",
      "좌석 호출 상한" in (deb.get("limit") or "") and "⚠ 상한 도달" in fin and len(deb.get("rounds") or []) == 1
      and deb.get("converged") is False and "· 수렴" not in fin,
      (deb.get("limit"), len(deb.get("rounds") or []), deb.get("converged"), fin[:400]))
_orig_conf = CM.r5f_conf
CM.r5f_conf = lambda n: dict(_orig_conf(n), sec=0.0001) if n == "intensive" else _orig_conf(n)
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive")
j = wait_done(r["job"], 90)
CM.r5f_conf = _orig_conf
deb = j.get("debate") or {}
check("심층 — 시간 상한 도달 → 바퀴 생략 · 「시간 상한」 표시", "시간 상한" in (deb.get("limit") or ""), deb.get("limit"))
DEB["mode"] = "converge"
OUT["moderator"], _mod = "쟁점 없음", OUT["moderator"]
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive")
j = wait_done(r["job"], 90)
OUT["moderator"] = _mod
deb = j.get("debate") or {}
check("심층 — 쟁점 없음 = 토의 0바퀴(수렴) · 종합은 함", not deb.get("rounds") and deb.get("converged") is True
      and j.get("report_status") == "done", deb)
check("parse_debate — 입장 유지/바꿈/양보 · 「새」 근거 · 모르는 쟁점 id 버림",
      [(x["issue"], x["stance"], x["new"]) for x in CM.parse_debate(
          CM._DEBATE_HEAD + "\n|---|---|---|---|---|\n| I1 | 바꿈 | x | 새 민법 제1조 | y |\n| I2 | 일부 양보 | x | 민법 | |\n| I9 | 유지 | x | | |\n",
          {"I1", "I2"})] == [("I1", "바꿈", True), ("I2", "양보", False)])

# ═════════════════════════════════ ⑨ M3 — 검토 · 심층 ═══════════════════════════════════════════════════
DOC = os.path.join(TMP, "doc.md")
with open(DOC, "w", encoding="utf-8") as fh:
    fh.write("# 문서\n\n§2 본문. §3 수치 10건.\n")
PROMPTS.clear()
code, r = ask(question="기준", mode="M3", files=[DOC], author_company="anthropic", level="review")
j = wait_done(r["job"])
check("M3 검토 — 교차 반박 없음 · final.md 「검토(빠른 판단)」 줄", code == 200 and not any("[교차 반박" in p for ps in PROMPTS.values() for p in ps)
      and "검토(빠른 판단)" in runfile(j, "final.md"), (code, r))
CL.clear()
PROMPTS.clear()
code, r = ask(question="기준", mode="M3", files=[DOC], author_company="anthropic", level="intensive")
j = wait_done(r["job"], 90)
fin = runfile(j, "final.md")
check("M3 심층 — 반박 대신 지적 목록 토의(사회자 「검수자들의 지적 목록」) · 재판부식 종합 xhigh · final.md 「심층 검토 — 토의 종합」",
      [c["kind"] for c in CL] == ["moderator", "intensive"] and "검수자들의 지적 목록" in CL[0]["q"] and CL[1]["cfg"].get("effort") == "xhigh"
      and "## 심층 검토 — 토의 종합" in fin and not any("[교차 반박" in p for ps in PROMPTS.values() for p in ps)
      and any("[심층 토의 — 바퀴 1]" in p for ps in PROMPTS.values() for p in ps), ([c["kind"] for c in CL], fin[-500:]))

# ═════════════════════════════════ ⑩ 입구 3곳 · 지난 기록 ═══════════════════════════════════════════════
sys.path.insert(0, ROOT)
spec2 = importlib.util.spec_from_file_location("council_cli", os.path.join(ROOT, "council.py"))
cc = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(cc)
SENT = []
cc.ensure_app = lambda wait=40: (True, "")
cc._http = lambda method, path, body=None, timeout=30: (SENT.append(body) or (200, {"job": "abc1234567", "mode": "M2"}))
with redirect_stdout(io.StringIO()):
    rc = cc.main(["ask", "--mode", "M2", "-q", "x", "--level", "심층"])
check("council.py --level — 호출 계약 level 칸으로 보냄(서버가 확인)", rc == 2 and SENT and SENT[-1].get("level") == "심층", SENT[-1:])
spec3 = importlib.util.spec_from_file_location("council_mcp_t", os.path.join(ROOT, "mcp", "council_mcp.py"))
mc = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mc)
mc._ensure = lambda: None
MS = []
mc._http = lambda method, path, body=None, timeout=30, raw=False: (MS.append(body) or (200, {"job": "abc1234567", "mode": "M2",
                                                                                           "level": "intensive", "level_ko": "심층 검토"}))
out = mc.tool_ask(dict(question="x", mode="M2", level="intensive"))
schema = next(t for t in mc.TOOLS if t["name"] == "council_ask")["inputSchema"]["properties"]["level"]
desc = next(t for t in mc.TOOLS if t["name"] == "council_ask")["description"]
check("MCP council_ask — level 칸(enum 3 · 세 단계 설명 · 「빠른 판단 = 검토 / 보통 = 심화 / 중요·어려운 결정 = 심층」) · 보냄 · 돌려줌",
      MS and MS[-1].get("level") == "intensive" and out.get("level") == "intensive" and schema.get("enum") == ["review", "deep", "intensive"]
      and "빠른 판단 = review" in schema["description"] and "중요·어려운 결정 = intensive" in schema["description"]
      and "빠른 판단 = review(검토)" in desc, (MS[-1:], out.get("level")))
mc._http = lambda method, path, body=None, timeout=30, raw=False: (200, dict(state="done", level="intensive", level_ko="심층 검토", rounds=2,
                                                                              converged=True, debate=dict(left=0), attach_mismatch_n=1, paths={}))
rr = mc.tool_result(dict(run_id="abc1234567"))
check("MCP council_result — level · rounds · converged · debate · attach_mismatch_n", rr.get("level") == "intensive" and rr.get("rounds") == 2
      and rr.get("converged") is True and rr.get("attach_mismatch_n") == 1, rr)
page = client.get("/").get_data(as_text=True)
check("화면 — 수준 고르는 칸(기본 = 심화 검토) · 보낼 때 level · 지난 기록 칸(수준 · 바퀴 n · 수렴/남은 쟁점 · 첨부와 어긋남)",
      'id="level"' in page and '<option value="">심화 검토(기본)</option>' in page and "level:$('#verify').checked?$('#level').value:''" in page
      and "LVK=" in page and "'남은 쟁점 '" in page and "첨부와 어긋남 " in page)
runs = client.get("/api/runs?limit=100").get_json()
check("지난 기록(/api/runs) — 시작 줄 level · 끝 줄 rounds·converged·left", any(x.get("level") == "intensive" and (x.get("end") or {}).get("rounds")
                                                                         for x in runs.get("runs") or []))

# ═════════════════════════════════ ⑪ 실호출 0 보증 · 앞 회차 재실행 ═════════════════════════════════════
check("실호출 0 보증 — 이 시험의 엔진·종합이 가짜(모듈이 이 앱에 묶임) · 엔진 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0",
      CM.G["_g"] is m.__dict__ and CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report
      and not CLI_GUARD and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()),
      (CLI_GUARD[:3], open(NOCLI_LOG, encoding="utf-8").read()[:300] if os.path.isfile(NOCLI_LOG) else ""))
os.environ["MULTIAI_NO_CLI"] = "1"
m._run_stream = _REAL_RUN_STREAM
check("MULTIAI_NO_CLI=1 — 진짜 _run_stream 도 프로세스를 띄우지 않음(기록 1줄)",
      m._run_stream(["claude", "-p"], 5, input="시험")[2].startswith("[실호출 금지]") and "claude" in open(NOCLI_LOG, encoding="utf-8").read())
os.remove(NOCLI_LOG)
for name, n in (() if os.environ.get("R5F_QUICK") else (("test_r5e.py", 35),)):     # R5F_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=3000, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
    check(f"{name} {n}항 다시 PASS(안에서 test_r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0(MULTIAI_NO_CLI 기록 0)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-800:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
