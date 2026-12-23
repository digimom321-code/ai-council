# -*- coding: utf-8 -*-
"""회차 5G 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0 보증. 실행: python tests/test_r5g.py  (실패 0 이면 rc 0)

항목: ①규약 r5g 기본값(두 파서 같은 값) ②결론 변화 기준 수렴(양보·결론 같음 = 수렴 · 「새」 근거 = 미수렴 · 갈림 확정 · 바퀴 1 표지 ·
      반대 논증이 새 근거 없이는 수렴을 막지 않음) ③심층 실제 흐름(결론 칸 지시문 · 닫힌 쟁점은 다음 바퀴로 안 넘김 · 머리 「수렴(합의 · 갈림 확정)」 ·
      종합 입력에 쟁점별 토의 결과) · 끄면 5F 꼴 ④심층 종합 읽기 쉬움(본문 쟁점 id 없음 · 좌석별 견해 칸 · 확신 정도 칸 자리 · 끄면 종전 지시문)
      ⑤M3 심화 검수 종합(반박 뒤 · 다수결 금지 순서 · 도구 끔 high · 이견 목록 앞 · 검토·심층·끔엔 없음) ⑥미확인 값 단정(5F 77373 「후」 판 KCI
      발행월 문장 씨앗 · 「확인 필요」 붙은 문장은 0 · 열린 URL 행 0 · 결론 머리 맨 앞 · 대조표 칸 표시 · 종합 지시문 1줄) ⑦검증대장 가볍게 적용 규칙
      (경계값 위·아래 · 끄면 늘 가볍게) ⑧시험 경로 replay_upto=debate(종합만 새로 · 좌석 호출 0) · M3 좌석 답 재사용 ⑨MCP 결과 칸
      ⑩실호출 0 보증 + test_r5f 50항 재실행(안에서 r5e → r5d → r5c → r5b1 → r5a·r5b) — MULTIAI_NO_CLI=1 로 엔진 프로세스 0.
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
import time
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5g_")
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
CM.quality_first_on = lambda mode, via: False      # 회차 5J — 품질 우선 기본값(M3 검수 종합 xhigh 등)은 이 회귀의 5G 꼴에서 끈다(켠 꼴은 test_r5j)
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
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:600]}"))


# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude ══════════════════════════════════════════
PROMPTS = {}
CLI_GUARD = []
DEB = {"mode": "5g"}         # 5g = 결론 칸 꼴(바퀴 1: I1 움직임 · I2 갈림 / 바퀴 2: I1 양보·결론 같음) · move = 늘 결론 바뀜
ANS = {"mode": "route2"}     # route2 = 사건번호·조문 2개 · route0 = 기계 대조 대상 없음(규정 해석형)


def _debate_rows(key, r, ids, six):
    rows = []
    for i in ids:
        if DEB["mode"] == "move":
            row = (i, "바꿈", f"결론{r}{key}", "바뀐 입장", f"새 근거{r}", "없음")
        elif i == "I1":
            if r == 1:
                row = (i, "바꿈" if key == "codex" else ("양보" if key == "claude" else "유지"), "3년", "안 날부터 3년",
                       "새 민법 제766조" if key == "codex" else "민법 제766조", "상대는 조문을 안 봄")
            else:                                # 바퀴 2 — 양보(일부 인정)지만 결론 같음 · 반대 논증 담당도 새 근거 없음
                row = (i, "양보", "3년", "안 날부터 3년(일부 인정)", "민법 제766조",
                       "반대 논증: 행위 시 기산이 법적 안정성에 낫다" if key == "codex" else "없음")
        else:                                    # I2 — 결론이 갈렸지만 모두 유지 · 새 근거 없음 → 바퀴 1에서 갈림 확정
            row = (i, "유지", "있음" if key == "claude" else "없음", "판례 유무", "대법원 2018다249018 판결", "없음")
        rows.append("| " + " | ".join(row if six else (row[0], row[1], row[3], row[4], row[5])) + " |")
    head = CM._DEBATE_HEAD_5G if six else CM._DEBATE_HEAD
    return head + "\n|" + "---|" * (6 if six else 5) + "\n" + "\n".join(rows) + "\n"


def _answer(key, q):
    PROMPTS.setdefault(key, []).append(q)
    if "[교차 반박 1바퀴]" in q:
        if "다른 검수자" in q:
            return True, ("## ① 다른 검수자의 지적 중 틀렸거나 근거 없는 것\n" + CM.REBUT_HEAD_M3 + "\n|---|---|---|\n| A-1 | 틀림 | |\n"
                          "## ② 내 지적에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- §2 결론 — A 는 받아들임, 나는 보류\n")
        return True, ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n| A | 판례가 있다 | 근거 없음 | |\n"
                      "## ② 내 답에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 없음\n")
    mm = re.search(r"\[심층 토의 — 바퀴 (\d+)\]", q)
    if mm:
        r = int(mm.group(1))
        ids = re.findall(r"(?m)^- (I\d+) ", q.split("[남은 쟁점]", 1)[1].split("\n\n", 1)[0]) if "[남은 쟁점]" in q else []
        return True, _debate_rows(key, r, ids, "결론(정해진 꼴)" in q)
    if "독립 검수자" in q:
        return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                      f"| §2 | 논리 | 상 | {key} 지적 — 결론이 근거보다 넓다 | 원문 | https://example.org/{key} |\n| §3 | 수치 | 중 | {key} 둘째 | 원문 | |\n")
    if ANS["mode"] == "route0":
        return True, f"{key} 의 답: 규정의 문언으로 보아 그대로 둔다. 표준안 20면 기준이다 — {key}.\n"
    return True, (f"{key} 의 답: 손해배상 청구권은 민법 제766조에 따라 안 날부터 3년이다.\n"
                  f"대법원 2018다249018 판결도 같다 — {key}.\n")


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
SYN_5G = ("# 최종보고서\n## 1. 결론\n안 날부터 3년이다(I1). 판례 유무는 갈렸다(I2).\n## 2. 쟁점별 판단\n" + CM._SYN_HEAD_5G + "\n|---|---|---|---|---|---|\n"
          "| 1. 기산점 | A: 3년<br>B: 3년<br>C: 3년 | 안 날 | 민법 제766조 | 행위 시 — 조문과 어긋남 | 없음 |\n"
          "| 2. 판례 유무 | A: 있음<br>B: 없음<br>C: 없음 | 유보 | 없음 | — | 있음(I2 갈림 확정) |\n"
          "### 쟁점별 보충\n2. I2 는 원문 확인 뒤 다시 본다.\n## 3. 사람이 확인할 것\n- 판례 원문\n## 4. 유보 사항\n- 없음")
OUT = {
    "moderator": ("| 쟁점 id | 쟁점(한 줄) | 입장별 답 |\n|---|---|---|\n| I1 | 기산점 | A·C: 안 날 / B: 행위 시 |\n"
                  "| I2 | 판례 유무 | A: 있음 / B·C: 없음 |\n"),
    "review": "# 최종보고서\n## 1. 결론\n3년이다.\n## 2. 근거\n| 주장 | 근거 | 기계 대조 |\n|---|---|---|\n| 3년 | 민법 제766조 | 대조 못 함 |\n## 3. 갈린 점\n- 없음\n## 4. 확인 필요\n- 판례",
    "intensive": SYN_5G,
    "verify": "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |",
    "m3_synth": ("### 1. 결정·항목별 최종 판정\n" + CM.M3_SYNTH_HEAD + "\n|---|---|---|\n| §2 | 받아들임 | 근거 있는 지적(URL) |\n"
                 "### 2. 남은 이견\n- §2 결론 — 받아들임/보류\n### 3. 사람이 볼 것\n- §2 원문"),
}


def kind_of(q):
    if "[심층 검토 — 사회자]" in q:
        return "moderator"
    if "[검수 종합 — 교차 검수(심화) 뒤]" in q:
        return "m3_synth"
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
        return True, OUT["verify"]
    return True, OUT.get(k, "# 최종보고서\n## 1. 결론\n기타")


m.ask_claude = fake_ask_claude
REPORT = []
REPORT_TEXT = {"v": ""}


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    if kw.get("prompt") is not None:                 # 회차 5G — M3 검수 종합이 같은 호출 길(final_report(prompt=…))로 온다
        ok, out = fake_ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}, tools="", effort=(report_cfg or {}).get("effort") or "high"))
        return ok, out, ""
    REPORT.append(dict(kw=dict(kw), thread_note=thread_note, ledger=ledger, labels=[x[0] for x in ordered], at=time.time()))
    return True, (REPORT_TEXT["v"] or "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문"), "# 내부보고서\n시험"


_REAL_FR = m.final_report
m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
URLS = {"block": ()}
CM.check_urls = lambda urls, conf=None, cache=None: {
    u: (dict(state="확인 안 함", code=0, final=u, note="차단 — robots") if any(b in u for b in URLS["block"]) else
        dict(state="열림", code=200, final=u, note="200")) for u in urls}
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

# ═════════════════════════════════ ① 규약 기본값 ═════════════════════════════════════════════════════
_t = open(os.path.join(ROOT, "protocol.yaml"), encoding="utf-8").read()
try:
    import yaml as _yaml
    _same = _yaml.safe_load(_t).get("r5g") == CM.mini_yaml(_t).get("r5g")
except ImportError:
    _same = True
P5G = CM.mini_yaml(_t).get("r5g") or {}
check("규약 r5g — 다섯 기능 블록(converge·readable·m3_synth·unconfirmed_check·light_rule) · min_route 2 · M3 종합 1500자 high · 두 파서 같은 값",
      set(P5G) == set(CM.R5G_FEATURES) and int(CM.r5g_conf("light_rule").get("min_route")) == 2
      and int(CM.r5g_conf("m3_synth").get("cap")) == 1500 and CM.r5g_conf("m3_synth").get("effort") == "high" and _same, (P5G.keys(), _same))
SNAP = CM.r5g_snapshot(dict(mode="M2"))
check("r5g 켬 상태 = 규약 값 그대로(채택 결과) · 호출자 features 가 이번 질의만 덮음",
      all(SNAP[f] == CM._truthy(((P5G.get(f) or {}).get("enabled") or {}).get("default")) for f in CM.R5G_FEATURES)
      and CM.r5g_on(dict(mode="M2", features=dict(converge=False)), "converge") is False
      and CM.r5g_on(dict(mode="M2", features=dict(converge=True)), "converge") is True, SNAP)
check("채택 결과(5G 비교) — 결론 칸 수렴 converge 끔(점수 하락) · 읽기 쉬움·M3 검수 종합·미확인 값 단정·가볍게 적용 규칙 켬 · M3 종합 「확인 필요」 1줄 끔",
      SNAP == dict(converge=False, readable=True, m3_synth=True, unconfirmed_check=True, light_rule=True)
      and CM._truthy(CM.r5g_conf("m3_synth").get("confirm_line")) is False, SNAP)
ON = {f: True for f in CM.R5G_FEATURES}           # 이 회귀는 5G 기능을 켠 꼴과 끈 꼴을 모두 본다(규약 값과 무관하게)
OFF5G = {f: False for f in CM.R5G_FEATURES}

# ═════════════════════════════════ ② 결론 변화 기준 수렴(단위) ════════════════════════════════════════
LET = {"claude": "A", "codex": "B", "pplx": "C"}
ISS = [dict(id="I1", text="기산점", sides=""), dict(id="I2", text="판례 유무", sides="")]


def rw(i, stance, key, new=False):
    return dict(issue=i, stance=stance, pos="x", basis=("새 " if new else "") + "근거", new=new, weak="", key=key)


def res_of(rows_by):
    return {k: dict(ok=True, rows=v) for k, v in rows_by.items()}


deb = {}
s1, c1, _ = CM.converge_judge(deb, 1, ISS, res_of({"claude": [rw("I1", "양보", "3년"), rw("I2", "유지", "있음")],
                                                     "codex": [rw("I1", "유지", "3년"), rw("I2", "유지", "없음")],
                                                     "pplx": [rw("I1", "양보", "3년"), rw("I2", "유지", "없음")]}), LET)
check("수렴 — 바퀴 1: 양보·유지 + 결론 같음 + 새 근거 0 = 합의(닫음) · 결론이 갈린 채 모두 유지 = 갈림 확정(닫음)",
      not s1 and c1 == {"I1": "합의", "I2": "갈림 확정"} and deb["issue_state"]["I2"]["keys"] == {"A": "있음", "B": "없음", "C": "없음"}, (s1, c1))
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({k: [rw("I1", "바꿈", "3년", new=(k == "codex"))] for k in LET}), LET)
s2, c2, kc2 = CM.converge_judge(deb, 2, ISS[:1], res_of({"claude": [rw("I1", "양보", "3 년")], "codex": [rw("I1", "양보", "「3년」")],
                                                          "pplx": [rw("I1", "유지", "**3년**")]}), LET)
check("수렴 — 바퀴 2: 표지 「양보」라도 결론 칸이 직전과 같으면(공백·따옴표·굵게 무시) 수렴 → 합의 · 결론 바뀜 0",
      not s2 and c2 == {"I1": "합의"} and kc2 == 0, (s2, c2, kc2))
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({k: [rw("I1", "바꿈", "3년")] for k in LET}), LET)
s3, c3, _ = CM.converge_judge(deb, 2, ISS[:1], res_of({"claude": [rw("I1", "유지", "3년")], "codex": [rw("I1", "유지", "3년", new=True)],
                                                        "pplx": [rw("I1", "유지", "3년")]}), LET)
check("수렴 — 결론이 같아도 「새」 근거가 있으면 미수렴(다음 바퀴로)", [x["id"] for x in s3] == ["I1"] and not c3, (s3, c3))
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({"claude": [rw("I1", "바꿈", "있음")], "codex": [rw("I1", "유지", "없음")], "pplx": [rw("I1", "유지", "없음")]}), LET)
s4, c4, _ = CM.converge_judge(deb, 2, ISS[:1], res_of({"claude": [rw("I1", "유지", "있음", new=True)], "codex": [rw("I1", "유지", "없음")],
                                                        "pplx": [rw("I1", "유지", "없음")]}), LET)
check("갈림 확정 — 바퀴 2부터 결론이 둘로 갈린 채 모든 좌석이 직전과 같으면 「새」 근거가 있어도 닫음(종합에 남은 이견)",
      not s4 and c4 == {"I1": "갈림 확정"}, (s4, c4))
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({k: [rw("I1", "바꿈", "3년")] for k in LET}), LET)
s5, c5, kc5 = CM.converge_judge(deb, 2, ISS[:1], res_of({"claude": [rw("I1", "유지", "3년")], "codex": [rw("I1", "유지", "10년")],
                                                          "pplx": [rw("I1", "유지", "3년")]}), LET)
check("미수렴 — 한 좌석이라도 결론 칸이 바뀌면 다음 바퀴로(결론 바뀜 1)", [x["id"] for x in s5] == ["I1"] and kc5 == 1, (s5, c5, kc5))
deb = {}
s6, c6, _ = CM.converge_judge(deb, 1, ISS[:1], res_of({"claude": [rw("I1", "양보", None)], "codex": [rw("I1", "유지", None)]}), LET)
s7, c7, _ = CM.converge_judge({}, 1, ISS[:1], res_of({"claude": [rw("I1", "바꿈", None)], "codex": [rw("I1", "유지", None)]}), LET)
check("결론 칸 없는 옛 꼴(5열) — 표지로: 바꿈 = 결론 바뀜 · 유지·양보 = 같음(옛 가짜·옛 판도 그대로 돈다)",
      not s6 and c6 == {"I1": "수렴"} and [x["id"] for x in s7] == ["I1"], (c6, s7))
s10, c10, _ = CM.converge_judge({}, 1, ISS, res_of({"claude": [rw("I1", "양보", "ⓐ"), rw("I2", "유지", "현 권고 문구")],
                                                     "codex": [rw("I1", "유지", "ⓐ 보완"), rw("I2", "양보", "좁힘")],
                                                     "pplx": [rw("I1", "유지", "**ⓐ**+안전장치"), rw("I2", "유지", "직접 쟁점")]}), LET)
check("합의/갈림 표지 — 결론 칸 앞머리(선택지 기호)로: 「ⓐ」·「ⓐ 보완」·「ⓐ+안전장치」 = 합의 · 서로 다른 낱말 = 갈림 확정(5G 실측 5d24 바퀴 1)",
      c10 == {"I1": "합의", "I2": "갈림 확정"} and CM.core_key("ⓐ+안전장치") == CM.core_key("ⓐ") and CM.core_key("A안") == CM.core_key("A") != CM.core_key("B"), c10)
dv = {"claude": [rw("I1", "유지", "3년")], "codex": [dict(rw("I1", "유지", "3년"), weak="반대 논증: 행위 시가 낫다")], "pplx": [rw("I1", "유지", "3년")]}
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({k: [rw("I1", "바꿈", "3년")] for k in LET}), LET)
s8, c8, _ = CM.converge_judge(deb, 2, ISS[:1], res_of(dv), LET)
dv["codex"][0]["new"] = True
deb = {}
CM.converge_judge(deb, 1, ISS[:1], res_of({k: [rw("I1", "바꿈", "3년")] for k in LET}), LET)
s9, c9, _ = CM.converge_judge(deb, 2, ISS[:1], res_of(dv), LET)
check("반대 논증 담당 — 새 근거 없이 반대 논증만 쓰면 수렴을 막지 않음 · 새 근거를 내면 막음(1-3)", c8 == {"I1": "합의"} and [x["id"] for x in s9] == ["I1"],
      (c8, s9))
check("parse_debate — 6열(결론 칸) 꼴 · 5열 옛 꼴 둘 다 읽음",
      [(x["issue"], x["stance"], x["key"], x["new"]) for x in CM.parse_debate(_debate_rows("codex", 1, ["I1", "I2"], True), {"I1", "I2"})]
      == [("I1", "바꿈", "3년", True), ("I2", "유지", "없음", False)]
      and [x["key"] for x in CM.parse_debate(_debate_rows("codex", 1, ["I1"], False), {"I1"})] == [None])

# ═════════════════════════════════ ③ 심층 실제 흐름 ════════════════════════════════════════════════
CL.clear()
PROMPTS.clear()
DEB["mode"] = "5g"
code, r = ask(question=Q, engines=E3, mode="M2", level="심층", features=ON)
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
r1 = [p for k in E3 for p in PROMPTS.get(k, []) if "[심층 토의 — 바퀴 1]" in p]
r2 = [p for k in E3 for p in PROMPTS.get(k, []) if "[심층 토의 — 바퀴 2]" in p]
check("심층 5G — 토의 지시문에 결론 칸(정해진 꼴) 머리·규칙 · 바퀴 1 에서 갈림 확정된 I2 는 바퀴 2 로 안 넘김 · 바퀴 2 양보·결론 같음 → 수렴(바퀴 2)",
      len(r1) == 3 and all("결론(정해진 꼴)" in p and "결론 칸을 글자 그대로 똑같이" in p for p in r1)
      and len(r2) == 3 and all("- I2 " not in p.split("[남은 쟁점]")[1].split("\n\n")[0] for p in r2)
      and deb.get("converged") is True and len(deb.get("rounds") or []) == 2
      and (deb.get("issue_state") or {}).get("I1", {}).get("state") == "합의" and deb["issue_state"]["I2"]["state"] == "갈림 확정",
      (len(r1), len(r2), deb.get("converged"), deb.get("issue_state")))
check("심층 5G — 바퀴 2 반대 논증 담당(ChatGPT)이 새 근거 없이 반대 논증 → 수렴을 막지 않음 · 바퀴 2 요약에 결론 칸",
      any("[반대 논증 담당" in p for p in PROMPTS.get("codex", []) if "[심층 토의 — 바퀴 2]" in p)
      and all("[결론 3년]" in p for p in r2), [p[:200] for p in r2])
fin = runfile(j, "final.md")
meta = meta_of(j)
syn = [c for c in CL if c["kind"] == "intensive"]
check("심층 5G — 머리 「토의 바퀴 2 · 수렴(합의 1 · 갈림 확정 1)」 · 종합 입력에 쟁점별 토의 결과(갈림 확정·결론 칸) · meta converge",
      "토의 바퀴 2 · 수렴(합의 1 · 갈림 확정 1)" in fin and syn and "[쟁점별 토의 결과 — 앱이 좌석의 결론 칸으로 기계 판정" in syn[0]["q"]
      and "I2 판례 유무 — 갈림 확정(바퀴 1)" in syn[0]["q"] and (meta.get("converge") or {}).get("split") == ["I2"]
      and (meta.get("converge") or {}).get("agreed") == ["I1"], (fin[:700], (meta.get("converge") or {}).get("split")))
d1 = runfile(j, "debate_r1.md")
check("심층 5G — 토의 기록 머리 「결론 바뀜 · 닫힘 합의 · 갈림 확정」 · 색인 끝 split · /api/result converge",
      "닫힘 합의 0 · 갈림 확정 1" in d1 and any(x.get("ev") == "end" and x.get("split") == 1 for x in idx_rows(j["id"]))
      and (client.get(f"/api/result/{j['id']}").get_json().get("converge") or {}).get("split") == ["I2"], d1[:300])
JOB_INT = j
PROMPTS.clear()
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive", features=dict(ON, converge=False))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
check("수렴 끔(5F 꼴) — 결론 칸 없는 지시문 · 「양보」를 움직임으로 세어 바퀴 상한 3까지 · issue_state 없음",
      not any("결론(정해진 꼴)" in p for ps in PROMPTS.values() for p in ps) and len(deb.get("rounds") or []) == 3
      and deb.get("converged") is False and not deb.get("issue_state"), (len(deb.get("rounds") or []), deb.get("converged")))

# ═════════════════════════════════ ④ 심층 종합 읽기 쉬움 ═══════════════════════════════════════════
fin = runfile(JOB_INT, "final.md")
body = fin.split("## 1. 결론", 1)[-1]
syn = [c for c in CL if c["kind"] == "intensive"]
check("읽기 쉬움 — 종합 지시문: 좌석별 견해 칸 머리 · 「쟁점 id(I1·I2 …)는 쓰지 않는다」 · 칸당 두 문장 · 「쟁점별 보충」",
      syn and CM._SYN_HEAD_5G in syn[0]["q"] and "쟁점 id(I1·I2 …)는 쓰지 않는다" in syn[0]["q"] and "### 쟁점별 보충" in syn[0]["q"]
      and "칸마다 두 문장 이내" in syn[0]["q"], syn[0]["q"][-1500:] if syn else "")
check("읽기 쉬움 — 본문의 쟁점 id 를 쟁점 이름으로 바꿈(「기산점」·「판례 유무」) · 본문 I1·I2 0 · meta ids_replaced",
      not re.search(r"(?<![A-Za-z0-9_#])I[12](?![0-9A-Za-z_])", body) and "「기산점」" in body and "「판례 유무」" in body
      and meta_of(JOB_INT).get("ids_replaced", 0) >= 3, body[:800])
check("읽기 쉬움 — 좌석별 견해 칸 뒤에도 확신 정도는 「이긴 근거」 칸으로(민법 제766조 = 보통 · 없음 = 낮음)",
      "| 1. 기산점 | A: 3년<br>B: 3년<br>C: 3년 | 안 날 | 민법 제766조 | 행위 시 — 조문과 어긋남 | 없음 | 보통 —" in fin
      and "| 낮음 — 근거 없음 |" in fin, fin[fin.find("## 2."):fin.find("## 2.") + 600])
deb0 = dict(issues=ISS, letters=LET, rounds=[], prev_md="")
p_off = CM.intensive_report_prompt(dict(mode="M2", features=OFF5G, question=Q), [("Claude", True, "x")], "led", deb0, [])
p_on = CM.intensive_report_prompt(dict(mode="M2", features=ON, question=Q), [("Claude", True, "x")], "led", deb0, [])
check("읽기 쉬움 끔 — 종전 지시문(종전 표 머리 · 「A·B」 글자 대신 쟁점 id · 확인 필요 1줄 없음) · 켬 — 새 머리 · 확인 필요 1줄",
      CM._SYN_HEAD in p_off and CM._SYN_HEAD_5G not in p_off and "「A·B」 글자 대신 쟁점 id 와 근거로 말할 것" in p_off and CM.CONFIRM_LINE not in p_off
      and CM._SYN_HEAD_5G in p_on and CM.CONFIRM_LINE in p_on and p_off.endswith("한국어 ~한다체."))
p_iss = CM.intensive_report_prompt(dict(mode="M3", features=ON, criteria="기준"), [("ChatGPT", True, "x")], "led", deb0, [], kind="issues")
check("「확인 필요」 1줄 — M2 종합에만 · M3 심층 종합(kind=issues · 문서 본문을 받지 않음)엔 없음(5G H3B)",
      CM.CONFIRM_LINE in p_on and CM.CONFIRM_LINE not in p_iss and CM._SYN_HEAD_5G in p_iss)
p_old = CM.debate_prompt(dict(mode="M2", features=OFF5G, question=Q), "claude", 1, ISS, LET, "", {"claude": "x"}, "")
check("토의 지시문 끔 — 종전 5열 머리 그대로 · 결론 칸 규칙 없음", CM._DEBATE_HEAD in p_old and "결론(정해진 꼴)" not in p_old and "결론 칸" not in p_old)

# ═════════════════════════════════ ⑤ M3 심화 검수 종합 ══════════════════════════════════════════════
DOC = os.path.join(TMP, "doc.md")
with open(DOC, "w", encoding="utf-8") as fh:
    fh.write("# 문서\n\n§2 본문. §3 수치 10건.\n")
CL.clear()
PROMPTS.clear()
code, r = ask(question="1. §2 결론이 맞는가\n2. §3 수치", mode="M3", files=[DOC], author_company="anthropic", features=ON)
j = wait_done(r["job"], 90)
fin = runfile(j, "final.md")
ms = [c for c in CL if c["kind"] == "m3_synth"]
check("M3 심화 — 교차 반박 뒤 검수 종합 1회(Claude · 도구 끔 · high) · 판정 순서(기계 > 근거 있는 지적 > 근거 없는 지적) · 다수결 금지 · 이름 가림",
      code == 200 and len(ms) == 1 and ms[0]["cfg"].get("tools") == "" and ms[0]["cfg"].get("effort") == "high"
      and "① 기계 판정" in ms[0]["q"] and "② 근거(원문 구절·조문·URL)가 있는 지적 ③ 근거 없는 지적" in ms[0]["q"]
      and "다수결로 정하지 않는다" in ms[0]["q"] and "1,500자 이내" in ms[0]["q"] and "ChatGPT" not in ms[0]["q"].split("[지적 목록", 1)[1]
      and CM.CONFIRM_LINE not in ms[0]["q"]
      and any("[교차 반박" in p for ps in PROMPTS.values() for p in ps), ([c["kind"] for c in CL], ms[0]["q"][:400] if ms else ""))
check("M3 심화 — final.md 「## 검수 종합」이 이견 목록 앞 · 근거 있음/없음 표시 · meta m3_synth · 단계 「M3 검수 종합」",
      "## 검수 종합" in fin and fin.find("## 검수 종합") < fin.find("## 이견 목록") and "근거 있음" in ms[0]["q"] and "근거 없음" in ms[0]["q"]
      and (meta_of(j).get("m3_synth") or {}).get("ok") is True and any(s["name"].startswith("M3 검수 종합") for s in j.get("stages") or [])
      and any(x.get("review_phase") == "report" and x.get("label") == "M3 검수 종합" for x in meta_of(j).get("ledger_rows") or []),
      (fin[:900], meta_of(j).get("m3_synth")))
M3_JOB = j
CL.clear()
okr, outr, inr = _REAL_FR("", [], "", 10, {"model": "opus"}, report_cfg=dict(effort="high"), prompt="[검수 종합 — 교차 검수(심화) 뒤] 시험")
check("M3 검수 종합 호출 길 — 앱 final_report(prompt=…) = 그 지시문 그대로 · 도구 끔 · report_cfg.effort(옛 회귀는 가짜 종합을 거침)",
      okr and [c["kind"] for c in CL] == ["m3_synth"] and CL[0]["q"] == "[검수 종합 — 교차 검수(심화) 뒤] 시험"
      and CL[0]["cfg"].get("tools") == "" and CL[0]["cfg"].get("effort") == "high" and inr == "", CL[:1])
CL.clear()
code, r = ask(question="기준", mode="M3", files=[DOC], author_company="anthropic", features=dict(ON, m3_synth=False))
j = wait_done(r["job"], 90)
code2, r2 = ask(question="기준", mode="M3", files=[DOC], author_company="anthropic", level="review", features=ON)
j2 = wait_done(r2["job"], 90)
check("M3 검수 종합 끔 · 검토(반박 없음) — 검수 종합 없음", not any(c["kind"] == "m3_synth" for c in CL)
      and "## 검수 종합" not in runfile(j, "final.md") and "## 검수 종합" not in runfile(j2, "final.md"))

# ═════════════════════════════════ ⑥ 미확인 값 단정 ═══════════════════════════════════════════════
SEED_ROW1 = ("| 결정 4 — 학술지 출판월 | **A**. 표준안 인쇄 20면 4.1 ➌은 1년에 한 번 이상 간행되면 출판 월까지, 한 달에 한 번 이상이면 출판 일까지 적도록 한다. "
             "원문으로 확인한 권호는 아래 세 건이다. | 확인한 권호: 「스포츠엔터테인먼트와 법 제26권 제1호 (2023. 2.)」 · 「아주법학 제17권 제4호 (2024. 2.)」 · "
             "「국제거래법연구 제24권 제2호 (2015. 12.)」(KCI 권호 면). 처리 원칙은 다음과 같다. ① 한양법학과 나머지 각주는 [PENDING:발행월 미확인]으로 둔다. "
             "② 계절호는 표준안 예시 「(2001. 가을호)」 꼴로 적을 수 있으므로 PENDING 대상이 아니다. |")
SEED_ROW2 = "| KCI 권호 면(스포츠엔터테인먼트와 법 26-1 · 아주법학 17-4 · 국제거래법연구 24-2) | 본문 인용 가능 | 발행월 표기를 확인했다. |"
KCI = ("https://www.kci.go.kr/kciportal/landing/journalArticleList.kci?sere_id=001898&vol_isse_id=VOL000156645 · "
       "https://kci.go.kr/kciportal/landing/journalArticleList.kci?sere_id=SER000000364&vol_isse_id=VOL000168866")
EV_KCI = dict(claim="스포츠엔터테인먼트와 법 26-1 = 2023. 2. · 아주법학 17-4 = 2024. 2. · 국제거래법연구 24-2 = 2015. 12.", seats="ChatGPT",
              basis=KCI, check="미검증", dep=True, disputed=True, route=False,
              urls=[dict(url="https://www.kci.go.kr/x", state="확인 안 함", code=0, note="차단 — robots")])
EV_OPEN = dict(claim="meitoku 글의 URL과 작성일 2026. 9. 28.", seats="ChatGPT", basis="https://meitoku-law.jp/rensai/756/", check="미검증",
               dep=False, disputed=True, route=False, urls=[dict(url="https://meitoku-law.jp/rensai/756/", state="열림", code=200, note="200")])
REP = ("## 1. 결론\n\n> ⓘ 기계 확인 안 됨 10건 — 대조 경로 없음\n\n결정 4·6은 A다.\n\n## 2. 근거와 쟁점\n\n| 쟁점 | 결론 | 근거 |\n|---|---|---|\n"
       + SEED_ROW1 + "\n| 결정 6 — 각주 437 URL | **A**. 작성일은 2026. 9. 28.이다. | meitoku-law.jp |\n\n## 3. 유보 사항\n\n"
       "- 한양법학 제24권 제2호의 발행월: 「2013. 5.」은 확인된 것이다.\n\n## 4. 인용 시 주의\n\n| 항목 | 인용 등급 | 사유 |\n|---|---|---|\n" + SEED_ROW2 + "\n")
jb = dict(mode="M2", evidence=[EV_KCI, EV_OPEN])
out = CM.unconfirmed_apply(jb, REP, "")
hits = jb["unconfirmed"]
check("미확인 값 단정 — 5F 77373 「후」 판 씨앗: KCI 발행월(robots 대조 막힘)을 「확인한 권호 … (2023. 2.)」·「발행월 표기를 확인했다」로 단정 → 2건",
      len(hits) == 2 and {h["where"] for h in hits} == {"근거와 쟁점", "인용 시 주의"} and all(h["state"] == "대조 막힘(robots)" for h in hits)
      and "d:2023-2" in hits[0]["values"] and "v:26-1" in hits[1]["values"], hits)
mm = out.split("## 1. 결론", 1)[1]
check("미확인 값 단정 — 결론 머리 맨 앞 「⚠ 미확인 값 단정 2건」(기계 확인 안 됨 줄보다 먼저) · 끝 「## 미확인 값 단정」 표(값 · 대조표 상태)",
      mm.lstrip().startswith("> ⚠ 미확인 값 단정 2건") and mm.find("⚠ 미확인 값 단정") < mm.find("ⓘ 기계 확인 안 됨") and "## 미확인 값 단정" in out
      and "2023. 2." in out.split("## 미확인 값 단정", 1)[1] and "대조 막힘(robots)(근거 대조표)" in out, out[:400])
check("미확인 값 단정 — 열린 URL 행(2026. 9. 28.)·유보 절(2013. 5.)은 세지 않음",
      not any("2026. 9. 28." in h["text"] or "2013. 5." in h["text"] for h in hits))
REP2 = REP.replace("원문으로 확인한 권호는 아래 세 건이다.", "원문으로 확인한 권호는 아래 세 건이다(확인 필요).").replace(
    "확인한 권호: 「스포츠", "확인한 권호(확인 필요): 「스포츠").replace("발행월 표기를 확인했다.", "발행월 표기는 확인 필요다.")
jb2 = dict(mode="M2", evidence=[EV_KCI, EV_OPEN])
out2 = CM.unconfirmed_apply(jb2, REP2, "")
check("미확인 값 단정 — 「확인 필요」 표지가 붙은 문장은 0 · 0건이면 보고서 그대로", jb2["unconfirmed"] == [] and out2 == REP2, jb2["unconfirmed"])
EV_TAB = CM.evidence_md_split([dict(EV_KCI, route=True), dict(EV_OPEN, route=True)])
jb4 = dict(mode="M2", evidence=[EV_KCI, EV_OPEN])
out4 = CM.unconfirmed_apply(jb4, REP + EV_TAB, "")
check("미확인 값 단정 — 근거 대조표가 표 꼴이면 그 행 주장 칸에 「⚠ 단정 —」 표시(열린 URL 행은 표시 없음)",
      "| ⚠ 단정 — 스포츠엔터테인먼트와 법 26-1" in out4 and "| ⚠ 단정 — meitoku" not in out4 and len(jb4["unconfirmed"]) == 2,
      out4[out4.find("## 주장별 근거 대조표"):][:600])
jb3 = dict(mode="M2", evidence=[])
CM.unconfirmed_apply(jb3, "## 1. 결론\n2023. 2.에 발행된 것으로 확인했다.\n", "| V# | 항목 | 주장 엔진 | 등급 | 확인 |\n|---|---|---|---|---|\n"
                     "| V9 | 한양법학 발행 2023. 2. | ChatGPT | 확인불가 | 상한 |")
check("미확인 값 단정 — 검증대장 「확인불가」 행의 값도 원천", len(jb3["unconfirmed"]) == 1 and jb3["unconfirmed"][0]["src"] == "검증대장", jb3["unconfirmed"])
jb5 = dict(mode="M2", evidence=[], case_table=[dict(no="2008다85345", status="확인"), dict(no="84가합1302", status="확인")])
CM.unconfirmed_apply(jb5, "## 1. 결론\n단정하는 것은 공개 원문 네 건(2008다85345 · 84가합1302)을 대조해 나온 부분이다.\n",
                     "| V# | 항목 | 주장 엔진 | 등급 | 확인 |\n|---|---|---|---|---|\n| V3 | 2008다85345를 빼면 제2장 포함례와 충돌 | Claude | 확인불가 | 상한 |")
check("미확인 값 단정 — 기계로 이미 확인된 값(법제처 사건번호 「확인」)은 세지 않음(5G 실측 오탐 5d24 재종합 씨앗)", jb5["unconfirmed"] == [], jb5["unconfirmed"])
EV_404 = dict(claim="뉴욕협약 = 조약 제471호, 대한민국 발효 1973. 5. 9.", seats="Claude", basis="https://law.go.kr/x", check="미검증", dep=True,
              disputed=False, route=False, urls=[dict(url="https://law.go.kr/x", state="안 열림", code=404, note="404")])
EV_200 = dict(claim="협약 일반 발효일은 1959. 6. 7.이고 1973. 5. 9.은 대한민국에 대한 발효일이다", seats="Claude", basis="https://treaties.un.org/x",
              check="미검증", dep=True, disputed=False, route=False, urls=[dict(url="https://treaties.un.org/x", state="열림", code=200, note="200")])
REP7 = "## 1. 결론\n- 결정 7: 1973. 5. 9.은 협약 자체의 발효일이 아니라 대한민국에 대한 발효일이다.\n"
jb6 = dict(mode="M2", evidence=[EV_404, EV_200])
CM.unconfirmed_apply(jb6, REP7, "")
jb7 = dict(mode="M2", evidence=[EV_404])
CM.unconfirmed_apply(jb7, REP7, "")
check("미확인 값 단정 — 같은 값을 열린 URL 행이 받치면 세지 않음 · 404 행만 있으면 셈 「대조 막힘(404)」(5G 실측 77373 씨앗)",
      jb6["unconfirmed"] == [] and len(jb7["unconfirmed"]) == 1 and jb7["unconfirmed"][0]["state"] == "대조 막힘(404)", (jb6["unconfirmed"], jb7["unconfirmed"]))
EVID_TXT = ("\n" + CM.EVID_SPLIT + "\n" + CM.EVID_HEAD + "\n|---|---|---|---|---|\n| " + EV_KCI["claim"] + " | ChatGPT | " + KCI + " | 예 | 예 |\n")
REPORT_TEXT["v"] = REP + EVID_TXT
URLS["block"] = ("kci.go.kr",)
REPORT.clear()
code, r = ask(question=Q, engines=E3, mode="M2", features=ON)
j = wait_done(r["job"], 90)
REPORT_TEXT["v"] = ""
URLS["block"] = ()
fin = runfile(j, "final.md")
mt = meta_of(j)
check("미확인 값 단정 — 심화 실제 흐름: 근거 대조표(robots) ↔ 종합 → 결론 머리 「⚠ 미확인 값 단정 2건」 · 끝 표 · meta·색인·result",
      "⚠ 미확인 값 단정 2건" in fin and "## 미확인 값 단정" in fin and mt.get("unconfirmed_n") == 2
      and any(x.get("ev") == "end" and x.get("unconfirmed_n") == 2 for x in idx_rows(j["id"]))
      and client.get(f"/api/result/{j['id']}").get_json().get("unconfirmed_n") == 2, (fin[:900], mt.get("unconfirmed_n")))
check("미확인 값 — 종합 지시문에 1줄(「확인 필요」 표지) · 종합 인자 꼴은 종전 그대로(thread_note 로)",
      REPORT and CM.CONFIRM_LINE in REPORT[-1]["thread_note"] and set(REPORT[-1]["kw"]) == {"rebut_md", "evidence"}, REPORT[-1] if REPORT else None)
REPORT.clear()
code, r = ask(question=Q, engines=E3, mode="M2", features=OFF5G)
j = wait_done(r["job"], 90)
check("미확인 값 끔 — 종합 지시문 1줄 없음 · meta unconfirmed_n 없음", REPORT and CM.CONFIRM_LINE not in REPORT[-1]["thread_note"]
      and meta_of(j).get("unconfirmed_n") is None)
rp = CM.review_prompt(dict(mode="M2", features=ON), Q, [("Claude", True, "x")], [], [])
check("미확인 값 — 검토 지시문에도 1줄(켬) · 끄면 없음", CM.CONFIRM_LINE in rp
      and CM.CONFIRM_LINE not in CM.review_prompt(dict(mode="M2", features=OFF5G), Q, [("Claude", True, "x")], [], []))

# ═════════════════════════════════ ⑦ 검증대장 가볍게 적용 규칙 ══════════════════════════════════════
check("적용 규칙 — 기계 대조 대상 수(사건번호·조문·DOI · 겹치면 하나 · URL 은 세지 않음)",
      CM.route_count({"a": "민법 제766조와 대법원 2018다249018 판결", "b": "민법 제766조 https://x.org/1"}) == 2
      and CM.route_count({"a": "표준안 20면 · https://x.org"}) == 0 and CM.route_count({"a": "대법원 2018다249018 판결"}) == 1)
jl = dict(mode="M2", engines=["a", "b"], results={"a": dict(usable=True, output="대법원 2018다249018 판결"), "b": dict(usable=True, output="x")})
jh = dict(mode="M2", engines=["a"], results={"a": dict(usable=True, output="대법원 2018다249018 판결 · 민법 제750조")})
check("적용 규칙 경계값 — 대상 1 < 2 = 가볍게 안 씀 · 2 = 씀 · 끄면 늘 씀", CM.light_applies(jl) is False and jl["light_rule"]["route"] == 1
      and CM.light_applies(jh) is True and CM.light_applies(dict(jl, features=dict(light_rule=False))) is True, (jl.get("light_rule"), jh.get("light_rule")))
CL.clear()
ANS["mode"] = "route0"
code, r = ask(question=Q, engines=E3, mode="M2", features=ON)
j = wait_done(r["job"], 90)
note0 = next((s["note"] for s in j.get("stages") or [] if s["name"].startswith("③ 검증대장")), "")
k0 = [c["kind"] for c in CL]
CL.clear()
ANS["mode"] = "route2"
code, r = ask(question=Q, engines=E3, mode="M2", features=ON)
j2 = wait_done(r["job"], 90)
k2 = [c["kind"] for c in CL]
check("적용 규칙 실제 흐름 — 규정 해석형(대상 0) = 종전 검증대장 + 단계 메모 「가볍게 안 씀(… 0 < 2 …)」 · 대상 2 = 가볍게 · meta light_rule",
      "verify_old" in k0 and "verify_light" not in k0 and "가볍게 안 씀(기계 대조 대상 0 < 2" in note0
      and "verify_light" in k2 and (meta_of(j).get("light_rule") or {}).get("light") is False
      and (meta_of(j2).get("light_rule") or {}).get("light") is True, (k0, note0, k2))

# ═════════════════════════════════ ⑧ 시험 경로(replay) ═══════════════════════════════════════════
CL.clear()
PROMPTS.clear()
code, r = ask(question=Q, engines=E3, mode="M2", level="intensive", caller=dict(track="TEST"),
              features=dict(ON, replay=JOB_INT["id"], replay_upto="debate"))
j = wait_done(r["job"], 90)
deb = j.get("debate") or {}
mt = meta_of(j)
check("replay_upto=debate — 좌석 답·쟁점·검증대장·토의 바퀴 재사용(좌석 호출 0 · 사회자·검증대장 호출 0) · 종합만 새로 · 같은 바퀴·판정",
      code == 200 and [c["kind"] for c in CL] == ["intensive"] and not PROMPTS
      and len(deb.get("rounds") or []) == 2 and (deb.get("issue_state") or {}).get("I2", {}).get("state") == "갈림 확정"
      and all(x.get("replayed") for x in j.get("debate_calls") or []) and (j.get("debate_calls") or []), (code, r, [c["kind"] for c in CL], list(PROMPTS)))
CL.clear()
PROMPTS.clear()
code, r = ask(question="1. §2 결론이 맞는가\n2. §3 수치", mode="M3", files=[DOC], author_company="anthropic", caller=dict(track="TEST"),
              features=dict(ON, replay=M3_JOB["id"], replay_upto="rebut"))
j = wait_done(r["job"], 90)
check("M3 시험 경로 — 좌석 지적 표·반박 재사용(좌석 호출 0) · 검수 종합만 새로 · 지적 수 같음",
      code == 200 and not PROMPTS and [c["kind"] for c in CL] == ["m3_synth"]
      and len([x for x in j.get("issues") or [] if x.get("review_phase") != "rebut"])
      == len([x for x in M3_JOB.get("issues") or [] if x.get("review_phase") != "rebut"])
      and all(x.get("replayed") for x in j.get("seat_calls") or []), (code, r, list(PROMPTS), [c["kind"] for c in CL]))

# ═════════════════════════════════ ⑨ MCP 결과 칸 ═══════════════════════════════════════════════════
spec3 = importlib.util.spec_from_file_location("council_mcp_t", os.path.join(ROOT, "mcp", "council_mcp.py"))
mc = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mc)
mc._ensure = lambda: None
mc._http = lambda method, path, body=None, timeout=30, raw=False: (200, dict(state="done", level="intensive", unconfirmed_n=2,
                                                                              converge=dict(split=["I2"]), m3_synth=dict(ok=True), paths={}))
rr = mc.tool_result(dict(run_id="abc1234567"))
desc = next(t for t in mc.TOOLS if t["name"] == "council_result")["description"]
check("MCP council_result — unconfirmed_n · converge · m3_synth 칸 · 설명에 「⚠ 미확인 값 단정」",
      rr.get("unconfirmed_n") == 2 and (rr.get("converge") or {}).get("split") == ["I2"] and (rr.get("m3_synth") or {}).get("ok")
      and "⚠ 미확인 값 단정" in desc, rr)

# ═════════════════════════════════ ⑩ 실호출 0 보증 · 앞 회차 재실행 ═════════════════════════════════════
check("실호출 0 보증 — 이 시험의 엔진·종합이 가짜 · 엔진 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0",
      CM.G["_g"] is m.__dict__ and CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report
      and not CLI_GUARD and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()),
      (CLI_GUARD[:3], open(NOCLI_LOG, encoding="utf-8").read()[:300] if os.path.isfile(NOCLI_LOG) else ""))
for name, n in (() if os.environ.get("R5G_QUICK") else (("test_r5f.py", 50),)):     # R5G_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=5400, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
    check(f"{name} {n}항 다시 PASS(안에서 test_r5e 35 → r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0(MULTIAI_NO_CLI 기록 0)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-800:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
