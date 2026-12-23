# -*- coding: utf-8 -*-
"""회차 5H 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0 보증. 실행: python tests/test_r5h.py  (실패 0 이면 rc 0)

항목: ①규약 r5h 기본값(두 파서 같은 값 · 채택 결과) ②선택지 칸·결론 기호(parse_options · sym_key · 사회자 지시문 · 덧붙임은 지금 입장 칸)
      ③표적 토의(바퀴 2부터 결론이 같은 좌석은 쉼 · 반대 논증 담당은 그대로 · 갈린·움직인 좌석만 · 쉰 좌석의 직전 결론으로 수렴 판정 · 좌석 호출 수)
      ④마지막 바퀴 앞 상한 전 닫음(결론이 하나면 합의 · 갈리면 갈림 확정 · 머리 표지) ⑤선택지 붙이기(옛 쟁점 목록 · 1회 · 기록 · 재사용)
      ⑥시험 경로 replay_upto=issues(쟁점·검증대장 재사용 · 토의부터 새로) · replay_upto=debate(표적 토의도 같은 바퀴·같은 좌석)
      ⑦심층 종합 노력 값(synth_effort · 기본 xhigh) · 「쟁점별 보충」 글자 상한 지시문 · 보충 글자 수 계측
      ⑧M3 검수 종합 이유 칸(정해진 낱말 · 모순 꼴 「근거 없는 지적이다 + 받아들임」 → ⚠ · 판단 묶음이면 부작용·사람이 정할 것 칸 · 끄면 5G 글 그대로)
      ⑨끄면 종전과 같은 지시문(사회자·토의) ⑩MCP 결과 칸 ⑪실호출 0 보증 + test_r5g 47항 재실행(안에서 r5f → r5e → r5d → r5c → r5b1 → r5a·r5b).
엔진·pwm·Claude 종합은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5h_")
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
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude ══════════════════════════════════════════
PROMPTS = {}
CLI_GUARD = []
# 시나리오(좌석 4 · 쟁점 2): (좌석, 쟁점, 바퀴) → (입장, 결론 칸, 새 근거)
SC = {
    ("claude", "I1", 1): ("유지", "ⓐ", False), ("codex", "I1", 1): ("유지", "ⓐ", False),
    ("gemini", "I1", 1): ("유지", "ⓐ", False), ("pplx", "I1", 1): ("유지", "ⓑ", True),
    ("claude", "I2", 1): ("유지", "ⓐ 보완", False), ("codex", "I2", 1): ("바꿈", "ⓑ", False),
    ("gemini", "I2", 1): ("유지", "ⓑ", False), ("pplx", "I2", 1): ("유지", "ⓑ", False),
    ("codex", "I1", 2): ("유지", "ⓐ", False), ("pplx", "I1", 2): ("유지", "ⓑ", False),
    ("claude", "I2", 2): ("바꿈", "ⓑ", False), ("codex", "I2", 2): ("유지", "ⓑ", False),
    ("claude", "I2", 3): ("유지", "ⓑ", False), ("gemini", "I2", 3): ("유지", "ⓑ", False),
}
LASTK = {}


def _debate_rows(key, r, ids, head):
    rows = []
    for i in ids:
        st, k, new = SC.get((key, i, r)) or ("유지", LASTK.get((key, i), "ⓐ"), False)
        LASTK[(key, i)] = k
        rows.append(f"| {i} | {st} | {k} | {key} 지금 입장 {i} | {'새 ' if new else ''}민법 제766조 | 없음 |")
    return head + "\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n"


def _answer(key, q):
    PROMPTS.setdefault(key, []).append(q)
    if "[교차 반박 1바퀴]" in q:
        if "다른 검수자" in q:
            return True, ("## ① 다른 검수자의 지적 중 틀렸거나 근거 없는 것\n" + CM.REBUT_HEAD_M3 + "\n|---|---|---|\n| A-1 | 틀림 | |\n"
                          "## ② 내 지적에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 결정 1 — A 는 받아들임, 나는 보류\n")
        return True, ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n| A | 판례가 있다 | 근거 없음 | |\n"
                      "## ② 내 답에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 없음\n")
    mm = re.search(r"\[심층 토의 — 바퀴 (\d+)\]", q)
    if mm:
        r = int(mm.group(1))
        ids = re.findall(r"(?m)^- (I\d+) ", q.split("[남은 쟁점]", 1)[1].split("\n\n", 1)[0]) if "[남은 쟁점]" in q else []
        return True, _debate_rows(key, r, ids, CM._DEBATE_HEAD_5H if "결론(선택지 기호 하나)" in q else CM._DEBATE_HEAD_5G)
    if "독립 검수자" in q:
        return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                      f"| 결정 1 | 논리 | 상 | {key} 지적 — 권고가 기준보다 넓다 | 원문 | https://example.org/{key} |\n"
                      f"| 결정 2 | 수치 | 중 | {key} 둘째 | 원문 | |\n")
    return True, (f"{key} 의 답: 손해배상 청구권은 민법 제766조에 따라 안 날부터 3년이다.\n대법원 2018다249018 판결도 같다 — {key}.\n")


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

CL = []
SYN = ("# 최종보고서\n## 1. 결론\n안 날부터 3년이다(I1). 판례 유무는 갈렸다(I2).\n## 2. 쟁점별 판단\n" + CM._SYN_HEAD_5G + "\n|---|---|---|---|---|---|\n"
       "| 1. 기산점 | A: ⓐ<br>B: ⓐ | 안 날 | 민법 제766조 | 행위 시 — 조문과 어긋남 | 없음 |\n"
       "| 2. 판례 유무 | A: ⓑ<br>B: ⓑ | 없음 | 없음 | — | 없음 |\n"
       "### 쟁점별 보충\n2. 판례 유무는 원문 확인 뒤 다시 본다. 다섯 글자 더.\n## 3. 사람이 확인할 것\n- 판례 원문\n## 4. 유보 사항\n- 없음")
M3_5H_OUT = ("### 1. 결정·항목별 최종 판정\n| 결정·항목 | 최종 판정 | 근거 종류 | 이유 | 부작용 | 사람이 정할 것 |\n|---|---|---|---|---|---|\n"
             "| 1 | 기각 | 근거 없는 지적 | 반박에서 철회됐다. | 없음 | 아니오 |\n"
             "| 2 | 받아들임 | 논리만 | 근거 없는 지적이다. | 재독 작업량이 는다 | 예 — 합격선 |\n"
             "| 3 | 보류 | 기계 | 법제처 대조에서 조문이 없다. | 없음 | 아니오 |\n"
             "### 2. 남은 이견\n- 없음\n### 3. 사람이 볼 것\n- 결정 2 합격선")
OUT = {
    "moderator": ("| 쟁점 id | 쟁점(한 줄) | 입장별 답 | 선택지(2~4개) |\n|---|---|---|---|\n| I1 | 기산점 | A·B·C: 안 날 / D: 행위 시 | ⓐ 3년 / ⓑ 10년 |\n"
                  "| I2 | 판례 유무 | A: 있음 / B·C·D: 없음 | |\n"),
    "options": "| 쟁점 id | 선택지(2~4개) |\n|---|---|\n| I2 | ⓐ 있음 / ⓑ 없음 |\n",
    "intensive": SYN,
    "verify": "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |",
    "m3_synth": M3_5H_OUT,
}


def kind_of(q):
    if "[심층 검토 — 사회자 · 선택지 붙이기]" in q:
        return "options"
    if "[심층 검토 — 사회자]" in q:
        return "moderator"
    if "[검수 종합 — 교차 검수(심화) 뒤]" in q:
        return "m3_synth"
    if "심층 검토(다회 토의)의 판결문" in q:
        return "intensive"
    if "앱이 뽑은 「검증 대상 문장」" in q or "법학 논문의 사실검증 담당" in q:
        return "verify"
    return "other"


def fake_ask_claude(q, t, c=None):
    k = kind_of(q)
    CL.append(dict(kind=k, q=q, cfg=dict(c or {}), t=t, at=time.time()))
    return True, OUT.get(k, "# 최종보고서\n## 1. 결론\n기타")


m.ask_claude = fake_ask_claude


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    if kw.get("prompt") is not None:
        ok, out = fake_ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}, tools="", effort=(report_cfg or {}).get("effort") or "high"))
        return ok, out, ""
    return True, "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문", "# 내부보고서\n시험"


m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
CM.check_dois = lambda items, timeout=15: items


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


def prompts_round(r):
    return {k: [p for p in ps if f"[심층 토의 — 바퀴 {r}]" in p] for k, ps in PROMPTS.items()}


def asked_ids(p):
    return re.findall(r"(?m)^- (I\d+) ", p.split("[남은 쟁점]", 1)[1].split("\n\n", 1)[0]) if "[남은 쟁점]" in p else []


Q = "1. 소멸시효 기산점은?\n2. 판례가 있는가?"
E4 = ["claude", "codex", "gemini", "pplx"]

# ═════════════════════════════════ ① 규약 기본값 ═════════════════════════════════════════════════════
_t = open(os.path.join(ROOT, "protocol.yaml"), encoding="utf-8").read()
try:
    import yaml as _yaml
    _same = _yaml.safe_load(_t).get("r5h") == CM.mini_yaml(_t).get("r5h")
except ImportError:
    _same = True
P5H = CM.mini_yaml(_t).get("r5h") or {}
check("규약 r5h — 기능 블록 5개 + synth_effort 값 칸 · small_left 2 · supp_cap 1200 · bundle_cap 2500 · rep_order(코드 기본 = 0-4 응답 중앙값 순) · 두 파서 같은 값",
      set(P5H) == set(CM.R5H_FEATURES) | {"synth_effort"} and int(CM.r5h_conf("round_cap").get("small_left")) == 2
      and int(CM.r5h_conf("synth_cap").get("supp_cap")) == 1200 and int(CM.r5h_conf("m3_reason").get("bundle_cap")) == 2500
      and CM.r5h_conf("targeted").get("rep_order") == ["pplx", "codex", "claude", "gemini"] and _same, (sorted(P5H), _same))
SNAP = CM.r5h_snapshot(dict(mode="M2"))
check("r5h 켬 상태 = 규약 값 그대로 · 호출자 features 가 이번 질의만 덮음",
      all(SNAP[f] == CM._truthy(((P5H.get(f) or {}).get("enabled") or {}).get("default")) for f in CM.R5H_FEATURES)
      and CM.r5h_on(dict(mode="M2", features=dict(targeted=True)), "targeted") is True
      and CM.r5h_on(dict(mode="M2", features=dict(targeted=False)), "targeted") is False, SNAP)
ADOPT = json.load(open(os.path.join(HERE, "r5h_adopt.json"), encoding="utf-8")) if os.path.isfile(os.path.join(HERE, "r5h_adopt.json")) else None
check("채택 결과(5H 비교) — 규약 켬 상태·종합 노력이 보고서 결정과 같음(tests/r5h_adopt.json)",
      ADOPT is not None and SNAP == dict(ADOPT["features"], **(json.load(open(os.path.join(HERE, "r5i_adopt.json"), encoding="utf-8")).get("r5h_overrides") if os.path.isfile(os.path.join(HERE, "r5i_adopt.json")) else {})) and str(((P5H.get("synth_effort") or {}).get("value") or {}).get("default") or "") == ADOPT["synth_effort"],   # 회차 5I — STEP 6 이 다시 정한 2칸(round_cap·synth_cap)
      (SNAP, ADOPT))
ON = {f: True for f in CM.R5H_FEATURES}
ON["targeted_rule"] = "active"        # 표적 토의 흐름 시나리오는 active 규칙으로 짰다(one 은 단위 항목에서 따로)
OFF = {f: False for f in CM.R5H_FEATURES}

# ═════════════════════════════════ ② 선택지 · 결론 기호 ═════════════════════════════════════════════
o = CM.parse_options("ⓐ C / ⓑ B / ⓒ A")
check("parse_options — 「ⓐ … / ⓑ …」 · 기호 없는 「동의 / 다른 선택지 권고 / 판단 보류」 · 붙여 쓴 「ⓐ 예ⓑ 아니오」 · 1개·빈 칸 = []",
      o == [("ⓐ", "C"), ("ⓑ", "B"), ("ⓒ", "A")]
      and CM.parse_options("동의 / 다른 선택지 권고 / 판단 보류") == [("ⓐ", "동의"), ("ⓑ", "다른 선택지 권고"), ("ⓒ", "판단 보류")]
      and CM.parse_options("ⓐ 예ⓑ 아니오") == [("ⓐ", "예"), ("ⓑ", "아니오")] and CM.parse_options("하나만") == [] and CM.parse_options("") == [], o)
check("sym_key — 기호 그대로 · 「ⓐ 보완」 = ⓐ(덧붙임 버림) · 선택지 글 그대로(「C」 = ⓐ — 글자 위치가 아니라 선택지 글로) · 「기타」끼리 합의 아님",
      CM.sym_key("ⓑ", o) == "ⓑ" and CM.sym_key("ⓐ 보완", o) == "ⓐ" and CM.sym_key("C", o) == "ⓐ" and CM.sym_key("**B**", o) == "ⓑ"
      and CM.sym_key("기타", o, "가 입장") != CM.sym_key("기타", o, "나 입장") and CM.sym_key("기타", o, "x").startswith("기타"),
      [CM.sym_key(x, o) for x in ("ⓑ", "ⓐ 보완", "C", "**B**")])
mp_on = CM.moderator_prompt(dict(mode="M2", features=ON, question=Q), {"claude": "x", "codex": "y"}, {"claude": "A", "codex": "B"})
mp_off = CM.moderator_prompt(dict(mode="M2", features=OFF, question=Q), {"claude": "x", "codex": "y"}, {"claude": "A", "codex": "B"})
check("사회자 지시문 — 켬: 4열(선택지) 머리 + 선택지 규칙 · 끔: 종전 3열 머리 그대로(선택지 규칙 없음)",
      CM._ISSUE_HEAD_5H in mp_on and CM.OPTIONS_RULE in mp_on and CM._ISSUE_HEAD in mp_off and CM._ISSUE_HEAD_5H not in mp_off
      and CM.OPTIONS_RULE not in mp_off)
pi = CM.parse_issues(OUT["moderator"])
check("parse_issues — 4열 선택지 칸을 읽음(빈 칸 = 선택지 없음) · 3열 옛 꼴은 options 키 없음",
      pi[0].get("options") == [("ⓐ", "3년"), ("ⓑ", "10년")] and "options" not in pi[1]
      and "options" not in CM.parse_issues("| 쟁점 id | 쟁점(한 줄) | 입장별 답 |\n|---|---|---|\n| I1 | 기산점 | A: 안 날 |\n")[0], pi)
dp_on = CM.debate_prompt(dict(mode="M2", features=ON, question=Q), "claude", 1, pi, {"claude": "A"}, "", {"claude": "x"}, "")
dp_off = CM.debate_prompt(dict(mode="M2", features=OFF, question=Q), "claude", 1, CM.parse_issues(OUT["moderator"].replace(" ⓐ 3년 / ⓑ 10년 ", "")),
                          {"claude": "A"}, "", {"claude": "x"}, "")
check("토의 지시문 — 켬: 결론 칸 = 선택지 기호 하나(덧붙임은 지금 입장 칸) · 쟁점 줄에 선택지 · 끔(선택지 없음): 종전 5열 머리 그대로",
      CM._DEBATE_HEAD_5H in dp_on and CM.SYMBOL_RULE in dp_on and "· 선택지: ⓐ 3년 / ⓑ 10년" in dp_on
      and CM._DEBATE_HEAD in dp_off and "선택지" not in dp_off and "결론 칸" not in dp_off)

# ═════════════════════════════════ ③ 표적 토의 · 결론 기호 실제 흐름 ════════════════════════════════════
CL.clear()
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(ON, round_cap=False, synth_cap=False))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
R1, R2, R3 = prompts_round(1), prompts_round(2), prompts_round(3)
called2 = {k: asked_ids(v[0]) for k, v in R2.items() if v}
called3 = {k: asked_ids(v[0]) for k, v in R3.items() if v}
check("표적 토의 — 바퀴 1 은 네 좌석 모두 · 바퀴 2: I1 = 반대 논증 담당(ChatGPT · ⓐ 묶음 대표 겸함) + 「새」 근거 낸 Perplexity(ⓑ) · "
      "I2 = 결론을 바꾼 ChatGPT + 혼자 ⓐ 인 Claude · ⓑ 묶음의 Gemini·Perplexity 는 쉼",
      code == 200 and sum(len(v) for v in R1.values()) == 4 and called2 == {"codex": ["I1", "I2"], "pplx": ["I1"], "claude": ["I2"]},
      (code, called2))
check("표적 토의 — 바퀴 3: I2 만 남음 · 결론을 바꾼 Claude + 반대 논증 담당 Gemini(ⓑ 묶음 대표 겸함) · 쉰 좌석 = ChatGPT·Perplexity · 좌석 호출 4+3+2 = 9(전원 12)",
      called3 == {"claude": ["I2"], "gemini": ["I2"]} and len([c for c in j.get("debate_calls") or [] if not c.get("replayed")]) == 9,
      (called3, len(j.get("debate_calls") or [])))
st = deb.get("issue_state") or {}
check("결론 기호 판정 — 쉰 좌석은 직전 결론 그대로: I1 = 바퀴 2 갈림 확정(ⓐ 3 · ⓑ 1) · I2 = 바퀴 3 합의(ⓑ) · 「ⓐ 보완」은 ⓐ 로 셈 · 수렴",
      st.get("I1", {}).get("state") == "갈림 확정" and st["I1"].get("r") == 2 and st.get("I2", {}).get("state") == "합의" and st["I2"].get("r") == 3
      and deb.get("converged") is True and len(deb.get("rounds") or []) == 3
      and set((st["I1"].get("keys") or {}).values()) == {"ⓐ", "ⓑ"}, st)
rd2 = runfile(j, "debate_r2.md")
mt = meta_of(j)
check("표적 토의 기록 — debate_r2.md 「쉼(표적 토의 — 직전 결론 그대로)」 줄 · 쉰 좌석 절 없음 · meta targeted(바퀴별 부른·쉰 좌석) · 바퀴 2 요약에 「(쉼」",
      "> 쉼(표적 토의 — 직전 결론 그대로): " in rd2 and "## Gemini(C)" not in rd2 and "## ChatGPT(B)" in rd2
      and [x["r"] for x in mt.get("targeted") or []] == [2, 3] and (mt.get("targeted") or [{}])[0].get("rested", {}).get("gemini") == ["I1", "I2"]
      and any("(쉼 — 직전 그대로)" in p for p in R3.get("claude", [])), (rd2[:600], mt.get("targeted")))
syn = [c for c in CL if c["kind"] == "intensive"]
check("결론 기호 — 종합 입력의 쟁점·토의 결과에 선택지 · 머리 「수렴(합의 1 · 갈림 확정 1)」 · 토의 이견 행은 쉰 좌석을 되풀이하지 않음",
      syn and "· 선택지: ⓐ 3년 / ⓑ 10년" in syn[0]["q"] and "수렴(합의 1 · 갈림 확정 1)" in runfile(j, "final.md")
      and len([x for x in j.get("issues") or [] if str(x.get("review_phase", "")).startswith("debate_r")]) == 4 * 2 + 4 + 2,
      len([x for x in j.get("issues") or [] if str(x.get("review_phase", "")).startswith("debate_r")]))
oc = [c for c in CL if c["kind"] == "options"]
check("선택지 붙이기 — 사회자가 선택지를 빠뜨린 쟁점(I2)만 Claude 1회(도구 끔 · medium) · debate_options.md · meta options_attach · 원장 행 「선택지 붙이기」",
      len(oc) == 1 and "- I2 " in oc[0]["q"] and "- I1 " not in oc[0]["q"] and oc[0]["cfg"].get("tools") == "" and oc[0]["cfg"].get("effort") == "medium"
      and runfile(j, "debate_options.md") and (mt.get("options_attach") or {}).get("got") == 1
      and any(x.get("label") == "선택지 붙이기" for x in mt.get("ledger_rows") or []) and (mt.get("options") or {}).get("I2") == [["ⓐ", "있음"], ["ⓑ", "없음"]],
      (len(oc), mt.get("options_attach"), mt.get("options")))
JOB_T = j

# 대표 규칙 one(묶음마다 한 좌석 — 움직인 좌석도 하나만)
_last = {"claude|I1": dict(key="ⓐ", kmoved=True), "codex|I1": dict(key="ⓐ"), "gemini|I1": dict(key="ⓐ", kmoved=True), "pplx|I1": dict(key="ⓑ", new=True)}
_ka, _kr = CM.targeted_assign({"_last_rows": _last}, [dict(id="I1")], E4, "", dict(CM.r5h_conf("targeted"), rep_rule="one"))
_aa, _ar = CM.targeted_assign({"_last_rows": _last}, [dict(id="I1")], E4, "", dict(CM.r5h_conf("targeted"), rep_rule="active"))
_da, _dr = CM.targeted_assign({"_last_rows": _last}, [dict(id="I1")], E4, "codex", dict(CM.r5h_conf("targeted"), rep_rule="one"))
check("대표 규칙 — active: 움직인 좌석(Claude·Gemini) 모두 + 「새」 Perplexity · one: 묶음마다 하나(ⓐ = 움직인 좌석 중 rep_order 첫 Claude · Gemini 쉼) · "
      "반대 논증 담당이 묶음에 있으면 그 좌석이 대표(ChatGPT · Claude·Gemini 쉼)",
      sorted(_aa) == ["claude", "gemini", "pplx"] and sorted(_ka) == ["claude", "pplx"] and _kr == {"codex": ["I1"], "gemini": ["I1"]}
      and sorted(_da) == ["codex", "pplx"] and sorted(_dr) == ["claude", "gemini"], (sorted(_aa), sorted(_ka), _kr, sorted(_da)))
check("대표 규칙 값 칸 — 호출자 features.targeted_rule(active·one 만 · 그 밖은 버림) · 규약 기본 rep_rule",
      CM.opts_arg(dict(features=dict(targeted_rule="one"))).get("targeted_rule") == "one"
      and "targeted_rule" not in CM.opts_arg(dict(features=dict(targeted_rule="all")))
      and CM.r5h_conf("targeted").get("rep_rule") in ("active", "one"))

# 표적 끔 · 결론 기호만
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(ON, targeted=False, round_cap=False))
j = wait_done(r["job"], 90)
check("표적 끔 — 바퀴마다 남은 좌석 모두 부름(쉼 없음) · meta targeted 없음",
      all(len(prompts_round(rr).get(k, [])) == (1 if rr <= len((j.get("debate") or {}).get("rounds") or []) else 0) for rr in (1, 2) for k in E4)
      and not meta_of(j).get("targeted"), [len((j.get("debate") or {}).get("rounds") or [])])

# ═════════════════════════════════ ④ 상한 전 닫음 ══════════════════════════════════════════════════
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(ON, round_cap=True))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
fin = runfile(j, "final.md")
check("상한 전 닫음 — 바퀴 2 뒤 남은 쟁점 1(≤ 2) → 바퀴 3 을 돌리지 않음 · 결론이 이미 하나(ⓑ)면 합의 · capped · 머리 「그중 바퀴 상한 전 닫음 1」",
      len(deb.get("rounds") or []) == 2 and not any(prompts_round(3).values()) and deb.get("capped") == ["I2"]
      and (deb.get("issue_state") or {}).get("I2", {}).get("state") == "합의" and "그중 바퀴 상한 전 닫음 1" in fin
      and meta_of(j).get("capped") == ["I2"] and deb.get("converged") is False, (deb.get("capped"), deb.get("issue_state"), fin[:500]))
deb_u = dict(issue_state={"I9": dict(state="남음", keys={"A": "ⓐ", "B": "ⓑ"})})
SC2 = dict(SC)
SC[("claude", "I2", 2)] = ("유지", "ⓐ", False)               # 바퀴 2 — Claude ⓐ 그대로 · ChatGPT ⓑ→ⓐ(결론 바뀜) → I2 갈린 채 남음
SC[("codex", "I2", 2)] = ("바꿈", "ⓐ", False)
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(ON, round_cap=True))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
SC.clear()
SC.update(SC2)
check("상한 전 닫음 — 결론이 갈린 채(ⓐ·ⓑ) 남으면 갈림 확정(남은 이견) · 종합 입력에 「바퀴 상한 전 닫음(남은 이견)」",
      deb.get("capped") == ["I2"] and (deb.get("issue_state") or {}).get("I2", {}).get("state") == "갈림 확정"
      and any("바퀴 상한 전 닫음(남은 이견)" in c["q"] for c in CL if c["kind"] == "intensive"), deb.get("issue_state"))

# ═════════════════════════════════ ⑥ 시험 경로 ═════════════════════════════════════════════════════
CL.clear()
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", caller=dict(track="TEST"),
              features=dict(ON, round_cap=False, replay=JOB_T["id"], replay_upto="issues"))
j = wait_done(r["job"], 90)
kinds = [c["kind"] for c in CL]
check("replay_upto=issues — 좌석 답·쟁점 목록·검증대장·선택지 재사용(사회자·검증대장·선택지 붙이기 호출 0) · 토의는 새로(좌석 호출 9) · 종합 새로",
      code == 200 and kinds == ["intensive"] and sum(len(v) for v in PROMPTS.values()) == 9
      and len((j.get("debate") or {}).get("rounds") or []) == 3 and (j.get("options_attach") or {}).get("src") == "재사용",
      (code, r, kinds, {k: len(v) for k, v in PROMPTS.items()}))
CL.clear()
PROMPTS.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", caller=dict(track="TEST"),
              features=dict(ON, round_cap=False, replay=JOB_T["id"], replay_upto="debate"))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
check("replay_upto=debate — 표적 토의도 같은 바퀴·같은 좌석으로 재사용(좌석 호출 0 · 재사용 없음 0) · 같은 판정",
      code == 200 and not PROMPTS and [c["kind"] for c in CL] == ["intensive"]
      and [x.get("called") for x in deb.get("rounds") or []] == [x.get("called") for x in JOB_T["debate"]["rounds"]]
      and all(c.get("ok") for c in j.get("debate_calls") or []) and (deb.get("issue_state") or {}).get("I2", {}).get("state") == "합의",
      (list(PROMPTS), [c["kind"] for c in CL], [x.get("called") for x in deb.get("rounds") or []]))
# 4번째 열 없는 옛 쟁점 목록(5F run) 재사용 → 선택지 붙이기 1회
OUT_MOD = OUT["moderator"]
OUT["moderator"] = "| 쟁점 id | 쟁점(한 줄) | 입장별 답 |\n|---|---|---|\n| I1 | 기산점 | A·B·C: 안 날 / D: 행위 시 |\n| I2 | 판례 유무 | A: 있음 / B·C·D: 없음 |\n"
OUT["options"] = "| 쟁점 id | 선택지(2~4개) |\n|---|---|\n| I1 | ⓐ 3년 / ⓑ 10년 |\n| I2 | ⓐ 있음 / ⓑ 없음 |\n"
PROMPTS.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(OFF))
JOB_OLD = wait_done(r["job"], 90)
CL.clear()
PROMPTS.clear()
LASTK.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", caller=dict(track="TEST"),
              features=dict(ON, round_cap=False, replay=JOB_OLD["id"], replay_upto="issues"))
j = wait_done(r["job"], 90)
OUT["moderator"] = OUT_MOD
check("옛 쟁점 목록(선택지 칸 없음) 재사용 — 선택지 붙이기 1회로 두 쟁점에 선택지 · 사회자 호출 0 · 토의 결론 기호",
      [c["kind"] for c in CL] == ["options", "intensive"] and (j.get("options_attach") or {}).get("got") == 2
      and all(x.get("options") for x in (j.get("debate") or {}).get("issues") or []), [c["kind"] for c in CL])

# ═════════════════════════════════ ⑦ 종합 노력 · 보충 상한 ══════════════════════════════════════════
CL.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", caller=dict(track="TEST"),
              features=dict(ON, synth_effort="high", replay=JOB_T["id"], replay_upto="debate"))
j = wait_done(r["job"], 90)
syn = [c for c in CL if c["kind"] == "intensive"]
check("synth_effort — 호출자 high → 심층 종합 노력 high(도구 끔) · meta synth_effort · 단계 이름 「(Claude · high)」",
      syn and syn[0]["cfg"].get("effort") == "high" and syn[0]["cfg"].get("tools") == "" and meta_of(j).get("synth_effort") == "high"
      and any(s["name"] == "④ 재판부식 종합 (Claude · high)" for s in j.get("stages") or []), (syn[0]["cfg"] if syn else None))
CL.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", caller=dict(track="TEST"),
              features=dict(ON, synth_cap=False, replay=JOB_T["id"], replay_upto="debate"))
j = wait_done(r["job"], 90)
syn0 = [c for c in CL if c["kind"] == "intensive"]
exp_eff = CM.synth_effort(dict(mode="M2")) or "xhigh"
check("synth_effort 값 없음 → 규약 값(빈 값이면 r5f.intensive.report_effort = xhigh) · 보충 상한 끔 = 상한 지시문 없음",
      syn0 and syn0[0]["cfg"].get("effort") == exp_eff and "「쟁점별 보충」은 전체" not in syn0[0]["q"], (syn0[0]["cfg"] if syn0 else None, exp_eff))
check("synth_cap — 켬: 「쟁점별 보충」은 전체 1,200자 이내 지시문 · 보충 글자 수 계측(meta supp_chars > 0)",
      syn and "「쟁점별 보충」은 전체 1,200자 이내" in syn[0]["q"] and (meta_of(JOB_T).get("supp_chars") or 0) > 0
      and CM.supp_chars("## 2.\n### 쟁점별 보충\n가나다라\n## 3. 사람") == 4 and CM.supp_chars("본문") == 0, meta_of(JOB_T).get("supp_chars"))

# ═════════════════════════════════ ⑧ M3 검수 종합 이유 칸 ═══════════════════════════════════════════
fx, stx = CM.m3_reason_fix(M3_5H_OUT, True)
check("m3_reason_fix — 판정 「기각」→받아들이지 않음 · 근거 종류 「근거 없는 지적」·「논리만」→논리만(근거 없음) · 「기계」→기계 판정 · "
      "논리만 + 받아들임 + 이유가 「근거 없는 지적이다」뿐 → ⚠ 받아들인 이유 없음 · 부작용·사람이 정할 것 칸 2",
      "| 1 | 받아들이지 않음 | 논리만(근거 없음) | 반박에서 철회됐다. |" in fx and "| 3 | 보류 | 기계 판정 |" in fx
      and "⚠ 받아들인 이유 없음(논리만) — 근거 없는 지적이다." in fx
      and stx == dict(rows=3, normalized=3, contra=1, no_reason=1, side_cols=2, bundle=True), (stx, fx))
DOC = os.path.join(TMP, "doc.md")
with open(DOC, "w", encoding="utf-8") as fh:
    fh.write("# 판단 묶음\n\n결정 1. 권고 A.\n결정 2. 권고 B.\n")
CL.clear()
PROMPTS.clear()
QM3 = "판단 묶음 결정 2건 — 결정마다 판정·부작용·사람 결정 필요 여부"
code, r = ask(question=QM3, mode="M3", files=[DOC], author_company="anthropic", features=dict(ON))
j = wait_done(r["job"], 90)
fin = runfile(j, "final.md")
ms = [c for c in CL if c["kind"] == "m3_synth"]
check("M3 이유 칸 켬(판단 묶음) — 지시문: 판정·근거 종류 낱말 · 「논리만」 받아들임 이유 필수 · 부작용·사람이 정할 것 칸 · 2,500자 · final 에 낱말 맞춘 표 · meta m3_reason",
      code == 200 and len(ms) == 1 and CM.m3_head_5h(True) in ms[0]["q"] and "받아들임 / 받아들이지 않음 / 보류" in ms[0]["q"]
      and "기계 판정 / 근거 있는 지적 / 논리만(근거 없음)" in ms[0]["q"] and "이유 칸에 반드시 적는다" in ms[0]["q"] and "2,500자 이내" in ms[0]["q"]
      and "⚠ 받아들인 이유 없음(논리만)" in fin and (meta_of(j).get("m3_reason") or {}).get("no_reason") == 1
      and (meta_of(j).get("m3_reason") or {}).get("side_cols") == 2, (code, ms[0]["q"][-1500:] if ms else "", meta_of(j).get("m3_reason")))
CL.clear()
code, r = ask(question="§2 결론이 맞는가", mode="M3", files=[DOC], author_company="anthropic", features=dict(ON))
j = wait_done(r["job"], 90)
ms = [c for c in CL if c["kind"] == "m3_synth"]
check("M3 이유 칸 켬(판단 묶음 아님) — 부작용·사람이 정할 것 칸 없음 · 상한 1,500자 그대로",
      ms and CM.m3_head_5h(False) in ms[0]["q"] and "부작용 |" not in ms[0]["q"] and "1,500자 이내" in ms[0]["q"], ms[0]["q"][-900:] if ms else "")
CL.clear()
code, r = ask(question=QM3, mode="M3", files=[DOC], author_company="anthropic", features=dict(OFF))
j = wait_done(r["job"], 90)
ms = [c for c in CL if c["kind"] == "m3_synth"]
check("M3 이유 칸 끔 — 5G 지시문 그대로(3열 머리 · 「받아들임 / 기각 / 판단 보류」 · 1,500자) · 표 고침 없음 · meta m3_reason 없음",
      ms and CM.M3_SYNTH_HEAD in ms[0]["q"] and "받아들임 / 기각 / 판단 보류" in ms[0]["q"] and "1,500자 이내" in ms[0]["q"]
      and "근거 종류" not in ms[0]["q"] and meta_of(j).get("m3_reason") is None, ms[0]["q"][-900:] if ms else "")
check("판단 묶음 판정(m3_bundle) — 「판단 묶음」·「결정 13건」·「결정마다」·서로 다른 「결정 n」 2개 = 묶음 · 일반 기준 = 아님",
      CM.m3_bundle(dict(question="보류 결정 13건에 대해")) and CM.m3_bundle(dict(criteria="결정 1 … 결정 2 …"))
      and CM.m3_bundle(dict(question="결정마다 판정")) and not CM.m3_bundle(dict(question="§2 결론이 맞는가")))

# ═════════════════════════════════ ⑨ 끄면 종전 흐름 ═════════════════════════════════════════════════
PROMPTS.clear()
CL.clear()
code, r = ask(question=Q, engines=E4, mode="M2", level="심층", features=dict(OFF, converge=False))
j = wait_done(r["job"], 90)
allp = [p for ps in PROMPTS.values() for p in ps if "[심층 토의" in p]
check("5H 모두 끔 — 선택지 붙이기 0 · 토의 지시문에 결론 칸·선택지 없음(5F 꼴) · 바퀴마다 전원 · meta r5h 모두 거짓 · targeted·capped 없음",
      not [c for c in CL if c["kind"] == "options"] and allp and all("결론(선택지" not in p and "· 선택지:" not in p for p in allp)
      and all(len(prompts_round(rr).get(k, [])) == 1 for rr in range(1, len((j.get("debate") or {}).get("rounds") or []) + 1) for k in E4)
      and meta_of(j).get("r5h") == OFF and not meta_of(j).get("targeted") and not meta_of(j).get("capped"), meta_of(j).get("r5h"))

# ═════════════════════════════════ ⑩ MCP 결과 칸 ═══════════════════════════════════════════════════
spec3 = importlib.util.spec_from_file_location("council_mcp_t", os.path.join(ROOT, "mcp", "council_mcp.py"))
mc = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mc)
mc._ensure = lambda: None
mc._http = lambda method, path, body=None, timeout=30, raw=False: (200, dict(state="done", level="intensive", targeted=[dict(r=2)],
                                                                              capped=["I2"], synth_effort="high", m3_reason=dict(no_reason=1), paths={}))
rr = mc.tool_result(dict(run_id="abc1234567"))
desc = next(t for t in mc.TOOLS if t["name"] == "council_result")["description"]
check("MCP council_result — targeted · capped · synth_effort · m3_reason 칸 · 설명 「(회차 5H)」",
      rr.get("targeted") == [dict(r=2)] and rr.get("capped") == ["I2"] and rr.get("synth_effort") == "high"
      and (rr.get("m3_reason") or {}).get("no_reason") == 1 and "(회차 5H)" in desc, rr)
rp = client.get(f"/api/result/{JOB_T['id']}").get_json()
check("/api/result — r5h · targeted 칸", (rp.get("r5h") or {}).get("targeted") is True and [x["r"] for x in rp.get("targeted") or []] == [2, 3],
      {k: rp.get(k) for k in ("r5h", "targeted")})

# ═════════════════════════════════ ⑪ 실호출 0 보증 · 앞 회차 재실행 ═════════════════════════════════════
check("실호출 0 보증 — 이 시험의 엔진·종합이 가짜 · 엔진 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0",
      CM.G["_g"] is m.__dict__ and CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report
      and not CLI_GUARD and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()),
      (CLI_GUARD[:3], open(NOCLI_LOG, encoding="utf-8").read()[:300] if os.path.isfile(NOCLI_LOG) else ""))
for name, n in (() if os.environ.get("R5H_QUICK") else (("test_r5g.py", 47),)):     # R5H_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=5400, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
    check(f"{name} {n}항 다시 PASS(안에서 test_r5f 50 → r5e 35 → r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0(MULTIAI_NO_CLI 기록 0)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-800:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
