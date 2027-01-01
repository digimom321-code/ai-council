# -*- coding: utf-8 -*-
"""회차 5C 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0. 실행: python tests/test_r5c.py  (실패 0 이면 rc 0)

항목: STEP 1 이견 판정(resolutions.jsonl · 색인 resolve 줄 · 입구 3개 MCP·명령줄·API · 없는 run·번호 400 · 결과·지난 기록 반영 ·
      stats) · STEP 2 「파일 생성 허용」(세 엔진 × 작업 폴더 없음/있음+끔/있음+켬 · 가짜 CLI 쓰기 거절 · 재개도 읽기 전용) ·
      STEP 3 엔진 환경 = 법제처 키만 · STEP 4 Perplexity 입력 상한(가짜 pwm) · STEP 5 중간 결과(status 가 좌석 답 먼저) ·
      STEP 6 좌석 명부·자동 전환 + 경고 · STEP 7 MCP 다른 기기(MULTIAI_BASE · 단일 파일 사본 · caller.host · runfile) ·
      test_r5a·test_r5b·test_r5b1 재실행.
엔진·pwm 은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더 · 다른 포트). 키 값은 출력하지 않는다.
"""
import hashlib
import importlib.util
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5c_")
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
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


def sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


REAL_WHICH = shutil.which
REAL_STREAM = m._run_stream

# ═════════════════════════════════ STEP 2 — 「파일 생성 허용」(세 엔진 × 3경우) ═══════════════════════════
ws_id, WS = m.ws_create()
CAP = []


def fake_cli(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    """세 CLI 의 권한 의미를 흉내 — 「a.txt 를 만들어라」면 권한이 허락할 때만 cwd 에 a.txt 를 쓴다."""
    CAP.append(dict(argv=list(argv), env=dict(env or {}), cwd=cwd, input=input))
    exe = os.path.basename(argv[0]).lower()
    prompt = (input or "") + " " + " ".join(argv[1:])
    want_write = "a.txt" in prompt and cwd
    if "claude" in exe:
        allowed = argv[argv.index("--allowedTools") + 1].split(",") if "--allowedTools" in argv else []
        denied = argv[argv.index("--disallowedTools") + 1].split(",") if "--disallowedTools" in argv else []
        can = "--dangerously-skip-permissions" in argv or ("Write" in allowed and "Write" not in denied)
        if want_write and can:
            open(os.path.join(cwd, "a.txt"), "w").write("hello")
        body = "만들었음" if want_write and can else "쓰기 거절됨(권한 없음)"
        return 0, json.dumps({"type": "result", "result": body, "modelUsage": {"claude-opus-5-5": {"outputTokens": 3}}}), "", "ok"
    if "codex" in exe:
        sb = argv[argv.index("--sandbox") + 1] if "--sandbox" in argv else ""
        can = sb == "workspace-write" or "--dangerously-bypass-approvals-and-sandbox" in argv
        if want_write and can:
            open(os.path.join(cwd, "a.txt"), "w").write("hello")
        ev = [{"type": "item.completed", "item": {"type": "agent_message", "text": "만들었음" if want_write and can else "읽기 전용"}},
              {"type": "turn.completed", "usage": {}}]
        return 0, "\n".join(json.dumps(x) for x in ev), "", "ok"
    if "agy" in exe:
        plan = "--mode" in argv and argv[argv.index("--mode") + 1] == "plan"
        can = "--dangerously-skip-permissions" in argv and not plan
        if want_write and can:
            open(os.path.join(cwd, "a.txt"), "w").write("hello")
        lines = [json.dumps({"event": "init", "init": {"model": "gemini-3.1-pro-high"}}),
                 json.dumps({"event": "result", "result": {"status": "SUCCESS",
                                                           "response": "만들었음" if want_write and can else "계획만(쓰지 않음)"}})]
        return 0, "\n".join(lines), "", "ok"
    return 1, "", "모르는 CLI", "ok"


shutil.which = lambda n, *a, **k: (f"C:/fake/{n}.exe" if n in ("claude", "codex", "agy") else REAL_WHICH(n, *a, **k))
m._run_stream = fake_cli
try:
    base_c = {"model": "opus", "effort": "high", "tools": "research", "mcpdir": THESIS}
    for label, extra, write in (("작업 폴더 없음", {}, False), ("있음+허용 끔", {"_ws": WS, "_ws_write": ""}, False),
                                ("있음+허용 켬", {"_ws": WS, "_ws_write": "1"}, True)):
        a = m._claude_tool_args(dict(base_c, **extra))
        allowed = a[a.index("--allowedTools") + 1].split(",")
        check(f"Claude 도구 · {label} — 쓰기 도구 {'있음' if write else '없음'} · 쓰기 셸 {'있음' if write else '없음'}",
              (("Write" in allowed) == write) and (("Bash(python:*)" in allowed) == write) and (("Bash(mv:*)" in allowed) == write)
              and (("--disallowedTools" in a) == (not write)), " ".join(a))
    a = m._claude_tool_args(dict(base_c, tools="all", _ws=WS, _ws_write=""))
    check("Claude ⚙ 「전부 자동 승인」 + 허용 끔 → 읽기 전용 목록으로 내림(skip-permissions 없음)",
          "--dangerously-skip-permissions" not in a and "--disallowedTools" in a, " ".join(a))
    a = m._claude_tool_args(dict(base_c, tools="all", _ws=WS, _ws_write="1"))
    check("Claude ⚙ 「전부 자동 승인」 + 허용 켬 → 종전(skip-permissions)", "--dangerously-skip-permissions" in a)

    def codex_argv(c):
        m._meta_begin()
        m.ask_codex("2+3은?", 60, dict({"model": "", "effort": "high", "mode": "fast"}, **c))
        return CAP[-1]["argv"]
    for label, extra, sb in (("작업 폴더 없음", {}, "read-only"), ("있음+허용 끔", {"_ws": WS, "_ws_write": ""}, "read-only"),
                             ("있음+허용 켬", {"_ws": WS, "_ws_write": "1"}, "workspace-write")):
        a = codex_argv(extra)
        check(f"Codex · {label} — --sandbox {sb}", a[a.index("--sandbox") + 1] == sb, " ".join(a))
    a = codex_argv({"_ws": WS, "_ws_write": "", "perm": "all"})
    check("Codex ⚙ 권한 「all」 + 허용 끔 → 그래도 read-only", "--dangerously-bypass-approvals-and-sandbox" not in a
          and a[a.index("--sandbox") + 1] == "read-only", " ".join(a))

    class _Cx:
        session, cwd, args = "sid-1", WS, {"effort": "high", "flags": []}
    m.resume_codex(_Cx(), {"_ws_write": ""}, timeout=10)
    check("Codex 「바로 답변」 재개 — 허용 끔이면 sandbox_mode read-only", 'sandbox_mode="read-only"' in CAP[-1]["argv"], " ".join(CAP[-1]["argv"]))
    m.resume_codex(_Cx(), {"_ws_write": "1"}, timeout=10)
    check("Codex 「바로 답변」 재개 — 허용 켬이면 덧붙이지 않음", 'sandbox_mode="read-only"' not in CAP[-1]["argv"])

    def agy_argv(c):
        m._meta_begin()
        m.ask_gemini("2+3은?", 120, dict({"backend": "agy", "perm": "all", "effort": "high"}, **c))
        return CAP[-1]
    for label, extra, plan in (("작업 폴더 없음", {}, True), ("있음+허용 끔", {"_ws": WS, "_ws_write": ""}, True),
                               ("있음+허용 켬", {"_ws": WS, "_ws_write": "1"}, False)):
        x = agy_argv(extra)
        a = x["argv"]
        has_plan = "--mode" in a and a[a.index("--mode") + 1] == "plan"
        check(f"Gemini(agy) · {label} — 계획 모드 {'있음' if plan else '없음'} · 도구 승인 유지",
              has_plan == plan and "--dangerously-skip-permissions" in a and a[-2] == "-p", " ".join(a[:-1]))
    check("Gemini 허용 끔 — 작업 폴더는 cwd 로 그대로(읽기는 됨)", agy_argv({"_ws": WS, "_ws_write": ""})["cwd"] == WS)

    # 가짜 CLI 쓰기 시험 — 「이 폴더에 a.txt 를 만들어라」 → 허용 끔 = 파일 0 · 허용 켬 = 파일 생김
    Q = "이 폴더에 a.txt 를 만들어라"
    for key, fn in (("claude", lambda c: m.ask_claude(Q, 60, dict(base_c, **c))),
                    ("codex", lambda c: m.ask_codex(Q, 60, dict({"model": "", "mode": "fast"}, **c))),
                    ("gemini", lambda c: m.ask_gemini(Q, 120, dict({"backend": "agy", "perm": "all"}, **c)))):
        for f in os.listdir(WS):
            os.remove(os.path.join(WS, f))
        m._meta_begin()
        fn({"_ws": WS, "_ws_write": ""})
        off = sorted(os.listdir(WS))
        m._meta_begin()
        fn({"_ws": WS, "_ws_write": "1"})
        on = sorted(os.listdir(WS))
        check(f"가짜 CLI {key} — 허용 끔이면 쓰기 시도 거절(파일 0) · 허용 켬이면 a.txt", off == [] and on == ["a.txt"], f"{off} / {on}")
    for f in os.listdir(WS):
        os.remove(os.path.join(WS, f))
    check("작업 폴더 안내문 — 허용 끔이면 「읽기 전용」 한 줄", "읽기 전용" in m.ws_prompt_note(WS, [], False)
          and "읽기 전용" not in m.ws_prompt_note(WS, [], True))
finally:
    shutil.which = REAL_WHICH
    m._run_stream = REAL_STREAM

# ═════════════════════════════════ STEP 3 — 엔진 환경 = 법제처 키만 ════════════════════════════════════
FAKE = {"LAW_OC": "fakeoc1", "LAW_GO_KR_API_KEY": "fakelaw2", "PPLX_API_KEY": "fakepp3", "PPLX_BASE_URL": "http://127.0.0.1:9",
        "GEMINI_API_KEY": "fakegem4", "OTHER_SECRET": "fakeoth5"}
with open(os.path.join(THESIS, ".env"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(f"{k}={v}" for k, v in FAKE.items()) + "\n")
os.environ["GEMINI_API_KEY"] = "fake-from-app-env"
try:
    names = m.refresh_extra_env(THESIS)
    ENVCAP = []
    m._run_stream = lambda argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None: (ENVCAP.append(dict(env or {})) or (0, "ok", "", "ok"))
    shutil.which = lambda n, *a, **k: f"C:/fake/{n}.exe"
    m.run_cli(["claude", "-p"], "2+3", 30, detail=True)
    e = ENVCAP[-1]
    check("엔진 환경 — 법제처 키 2개만 들어간다(LAW_OC · LAW_GO_KR_API_KEY)", e.get("LAW_OC") == FAKE["LAW_OC"]
          and e.get("LAW_GO_KR_API_KEY") == FAKE["LAW_GO_KR_API_KEY"])
    check("엔진 환경 — PPLX·GEMINI 키 0(앱 프로세스 환경에 있어도 뺀다) · 그 밖의 키 0",
          not any(k in e for k in ("PPLX_API_KEY", "PPLX_BASE_URL", "GEMINI_API_KEY", "OTHER_SECRET")),
          str(sorted(k for k in e if k in FAKE or k == "GEMINI_API_KEY")))
    check("앱 직접 읽기는 종전대로(_env2 — PPLX 주소)", m._env2("PPLX_BASE_URL") == FAKE["PPLX_BASE_URL"])
    check("두 목록 — ENGINE_ENV_KEYS · APP_ENV_KEYS 가 겹치지 않음 · 읽는 키 = 합집합",
          not (m.ENGINE_ENV_KEYS & m.APP_ENV_KEYS) and m.KEYS_USED == (m.ENGINE_ENV_KEYS | m.APP_ENV_KEYS))
    check("OTHER_SECRET 는 읽지도 않는다(EXTRA_ENV 밖)", "OTHER_SECRET" not in m.EXTRA_ENV and "OTHER_SECRET" not in names)
finally:
    os.environ.pop("GEMINI_API_KEY", None)
    os.remove(os.path.join(THESIS, ".env"))
    m.refresh_extra_env(THESIS)
    m._run_stream = REAL_STREAM
    shutil.which = REAL_WHICH

# ═════════════════════════════════ STEP 4 — Perplexity 입력 상한(가짜 pwm) ══════════════════════════════
NAMES = ["가람", "나래", "다솜", "라온", "마루", "바다", "사랑", "아라", "자람", "하늘"]
big = "아래 문서의 이름을 모두 적어라.\n\n" + "\n\n".join(f"=== 문서: {n} ===\n" + ("본문 " * 3800) for n in NAMES)
fit, info = CM.pplx_fit(big, 40000)
check("pplx_fit — 상한 넘으면 상한 안 · 첨부 목록에 문서 10개 이름 · 각 문서 머리 유지",
      len(fit) <= 40000 and all(f"- {n} (" in fit for n in NAMES) and all(f"=== 문서: {n} ===" in fit for n in NAMES), len(fit))
check("pplx_fit — 머리 첫 줄 「Perplexity 부분 입력 — 전체 N자 중 M자」(조용히 자르지 않는다)",
      fit.startswith("[Perplexity 부분 입력 — 전체 ") and info["total"] == len(big) and info["sent"] < len(big) and "중" in info["line"])
check("pplx_fit — 상한 안이면 그대로", CM.pplx_fit("짧은 질문", 40000) == ("짧은 질문", None))
f2, i2 = CM.pplx_fit("가" * 50000, 40000)
check("pplx_fit — 문서 머리가 없으면 앞부분만 + 끝 표시", len(f2) <= 40000 and "Perplexity 입력 상한" in f2 and i2["docs"] == 0, len(f2))
PWM_CAP = 40000
PWM_GOT = []


def fake_pwm(q, t, c=None):
    """가짜 pwm — 상한(4만 자)까지만 받고 받은 문서 이름을 돌려준다(넘는 부분은 웹처럼 버린다)."""
    m._meta_begin()
    got = q[:PWM_CAP]
    PWM_GOT.append(len(q))
    return True, "받은 문서: " + " · ".join(n for n in NAMES if f"=== 문서: {n} ===" in got)


m._ask_pplx_body = fake_pwm
ok, out = m.ask_pplx(big, 60, {})
check("가짜 pwm 상한 — 감싼 ask_pplx 가 상한 안으로 보냄 → 10개 이름 모두 받음",
      PWM_GOT[-1] <= PWM_CAP and all(n in out for n in NAMES), out[:200])
meta = m.call_meta()
check("Perplexity 부분 입력 — 답 머리 「⚠ Perplexity 부분 입력 — N자 중 M자」 · meta.partial_input",
      out.startswith("> ⚠ Perplexity 부분 입력 — ") and meta.get("partial_input", {}).get("total") == len(big), out[:120])
ok, out = m.ask_pplx(big, 60, {}) if False else (True, "")
m._ask_pplx_body = fake_pwm

# ═════════════════════════════════ 흐름 시험용 가짜 엔진 ═════════════════════════════════════════════
SLOW = {"codex": 0.0}
FLOW = {"claude_fail": None}


def fake_claude(q, t, c=None):
    if FLOW["claude_fail"] and not (getattr(m._CALL, "acct_env", None) or {}).get("CLAUDE_CONFIG_DIR"):
        return False, FLOW["claude_fail"]
    return m._claude_result(0, json.dumps({"type": "result", "result": "5", "modelUsage": {"claude-opus-5-5": {"outputTokens": 5}}}),
                            "", "", m._CALL.meta, want=(c or {}).get("model") or "")


def fake_other(key):
    def fn(q, t, c=None):
        if key == "codex" and SLOW["codex"]:
            time.sleep(SLOW["codex"])
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        if key == "gemini":
            m._CALL.meta["model"] = "gemini-3.1-pro-high"
        if "독립 검수자" in q:
            return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                          f"| §2 | 논리 | 상 | {key} 지적 | 원문 | |\n| §3 | 수치 | 중 | {key} 둘째 | 원문 | |\n"
                          f"| §{7 if key == 'codex' else 8} | 형식 | 하 | {key} 혼자 | 원문 | |")
        return True, "5"
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_claude
m.ENGINE_DEFS["codex"]["fn"] = fake_other("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_other("gemini")
m.ENGINE_DEFS["pplx"]["fn"] = m.ask_pplx           # 감싼 Perplexity(상한) → 가짜 pwm
m.verify_pass = lambda question, ordered, case_md, timeout, claude_cfg=None: (True, "| V# | 항목 | 등급 |\n|---|---|---|\n| V1 | x | VERIFIED |")
m.final_report = lambda question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None: (
    True, "## 1. 결론\n시험 보고서", "# 내부보고서\n시험")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_dois = lambda items, timeout=15: None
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


# STEP 2-3 — /api/ask 기본값 = 허용 끔(작업 폴더가 있어도) · ws_write 참일 때만 켬
CFGCAP = []
m.ENGINE_DEFS["gemini"]["fn"] = lambda q, t, c=None: (CFGCAP.append(dict(c or {})) or (True, "5"))
st, d = ask(question="2+3은?", engines=["gemini"], mode="M1", ws=ws_id)
wait_done(d["job"])
check("/api/ask — ws 만 주면 허용 끔(_ws_write 빈 값) · 작업 폴더는 넘김", CFGCAP[-1].get("_ws") == WS and not CFGCAP[-1].get("_ws_write"))
st, d = ask(question="2+3은?", engines=["gemini"], mode="M1", ws=ws_id, ws_write=True)
wait_done(d["job"])
check("/api/ask — ws_write 참이면 켬", CFGCAP[-1].get("_ws_write") == "1")
st, d = ask(question="2+3은?", engines=["gemini"], mode="M1")
wait_done(d["job"])
check("/api/ask — 작업 폴더 없음 = 허용 끔(MCP·명령줄·API 기본값 거짓)", not CFGCAP[-1].get("_ws_write") and not CFGCAP[-1].get("_ws"))
m.ENGINE_DEFS["gemini"]["fn"] = fake_other("gemini")

# ═════════════════════════════════ STEP 5 — 중간 결과 ═══════════════════════════════════════════════
SLOW["codex"] = 3.0
st, d = ask(question="중간 결과 시험", engines=["claude", "codex", "gemini", "pplx"], mode="M2", verify=True,
            caller={"track": "TEST", "window": "5C"})
jid = d["job"]
seen = None
t0 = time.time()
while time.time() - t0 < 10:
    s = client.get(f"/api/status/{jid}").get_json()
    if (s.get("answers") or {}).get("claude") and s["results"]["codex"]["status"] == "running":
        seen = s
        break
    time.sleep(0.1)
check("status — Codex 가 아직 도는 동안 끝난 Claude 답(앞 4,000자 + 전문 경로)을 돌려준다",
      seen and seen["answers"]["claude"]["head"].strip().startswith("5") and os.path.isfile(seen["answers"]["claude"]["path"])
      and "codex" not in seen["answers"], json.dumps((seen or {}).get("answers"), ensure_ascii=False)[:200])
check("중간 저장 — 검증·종합 전에 seat_claude.md 가 run 폴더에 있다(「중간 저장」 머리)",
      seen and "중간 저장" in open(seen["answers"]["claude"]["path"], encoding="utf-8").read())
j = wait_done(jid)
SLOW["codex"] = 0.0
RID_M2 = jid
check("끝난 뒤 — seat_claude.md 는 run_finish 가 최종본으로 다시 씀(중간 저장 머리 없음)",
      "중간 저장" not in open(os.path.join(j["run_dir"], "seat_claude.md"), encoding="utf-8").read())

# ═════════════════════════════════ STEP 1 — 이견 판정 ═══════════════════════════════════════════════
st, d = ask(mode="M3", files=[os.path.join(ROOT, "README.md")], author_company="anthropic", caller={"track": "TEST"})
j3 = wait_done(d["job"])
RID = d["job"]
ip = os.path.join(j3["run_dir"], "issues.jsonl")
h0 = sha(ip)
n_iss = len(CM.load_issues(j3["run_dir"]))
check("M3 시험 run — 이견 제기 4건 이상(좌석 2 × 2줄)", n_iss >= 4, n_iss)
r = client.post("/api/resolve", json={"run_id": RID, "issues": [1, 3], "status": "채택", "why": "원문 대조 일치",
                                      "caller": {"track": "TEST", "window": "합의부"}})
out = r.get_json()
check("/api/resolve — 채택 2건 · 판정한 곳·시각 · 묶음 수", r.status_code == 200 and out["applied"] == 2 and out["by"]["track"] == "TEST"
      and out["counts"]["채택"] == 2 and out["at"], json.dumps(out, ensure_ascii=False)[:200])
check("원본 issues.jsonl 무수정(해시 같음) · resolutions.jsonl 덧붙이기 2줄", sha(ip) == h0
      and len(open(os.path.join(j3["run_dir"], "resolutions.jsonl"), encoding="utf-8").read().splitlines()) == 2)
r = client.post("/api/resolve", json={"run_id": RID, "issues": ["3"], "status": "기각", "why": "다시 보니 원문에 있음"})
sts = CM.issue_states(j3["run_dir"])
check("같은 이견을 다시 판정 — 뒤 줄이 현재 상태(3번 채택 → 기각) · 앞 상태 prev 에 남음",
      sts[2]["status"] == "기각" and sts[0]["status"] == "채택" and
      json.loads(open(os.path.join(j3["run_dir"], "resolutions.jsonl"), encoding="utf-8").read().splitlines()[-1])["prev"] == "채택")
for body, why in (({"run_id": "deadbeef00", "issues": [1], "status": "채택", "why": "x"}, "없는 run"),
                  ({"run_id": RID, "issues": [999], "status": "채택", "why": "x"}, "없는 번호"),
                  ({"run_id": RID, "issues": [1], "status": "몰라", "why": "x"}, "잘못된 상태"),
                  ({"run_id": RID, "issues": [1], "status": "채택", "why": "가" * 121}, "이유 120자 초과"),
                  ({"run_id": RID, "issues": [1], "status": "채택", "why": ""}, "이유 없음")):
    r = client.post("/api/resolve", json=body)
    check(f"/api/resolve 400 — {why}", r.status_code == 400 and r.get_json().get("error"), r.get_json())
rows = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8")]
check("색인 — 끝 줄 다음에 판정 줄(ev=resolve · 상태 · 이유 · 판정한 곳)",
      [x["ev"] for x in rows if x.get("run_id") == RID][-2:] == ["resolve", "resolve"]
      and rows[-1]["status"] == "기각" and rows[-1]["why"])
rr = client.get(f"/api/result/{RID}").get_json()
check("/api/result — 이견마다 현재 상태 · 묶음 수(채택 1 · 기각 1 · 미정 n-2)",
      rr["issues"][0]["status"] == "채택" and rr["issues"][2]["status"] == "기각" and rr["issue_counts"]["미정"] == n_iss - 2
      and rr["issue_label"].startswith(f"이견 {n_iss}(채택 1 · 기각 1"), rr.get("issue_label"))
row = {x["run_id"]: x for x in CM.read_index()}[RID]
check("지난 기록 행 — res 「이견 n(채택 a · 기각 r · 미정 u)」", row["res"]["채택"] == 1 and row["res"]["기각"] == 1
      and row["res_label"] == f"이견 {n_iss}(채택 1 · 기각 1 · 미정 {n_iss - 2})", row.get("res_label"))
html = client.get("/").get_data(as_text=True)
check("화면 지난 기록 목록 — 「서로 검토 n건」(동의한 확인까지 셈) · 채택·기각·미정", "서로 검토 ${rs.n}건" in html and "rs['채택']" in html)
md_ = CM.run_detail_md(RID)
check("지난 기록 뷰어 — 이견 목록에 「상태」 열 · 판정 이유", "| 상태 |" in md_ and "다시 보니 원문에 있음" in md_)
r = client.post("/api/resolve", json={"run_id": RID, "issues": "전부", "status": "보류", "why": "낡음"})
check("「전부」 — 모든 이견에 보류", r.status_code == 200 and r.get_json()["applied"] == n_iss
      and r.get_json()["counts"]["보류"] == n_iss)
r = client.post("/api/resolve", json={"run_id": RID, "issues": [2, 3], "status": "채택", "why": "2번은 둘이 잡음 · 3번은 혼자 잡음"})
s = CM.stats("", write=True, today="20991231")
check("stats — 파일 <볼트>/_state/council/stats_<날짜>.md · 모드별·트랙별·좌석별·채택률",
      os.path.isfile(s["path"]) and s["path"].endswith(os.path.join("council", "stats_20991231.md"))
      and "## 모드별" in s["md"] and "| M3 |" in s["md"] and "## 좌석별" in s["md"] and "혼자 잡은 채택 이견" in s["md"], s["path"])
seat3 = CM.issue_states(j3["run_dir"])[2]["seat"]
check("stats — 채택률 = 채택 ÷ (채택+기각) · 「혼자 잡은 채택 이견」(같은 위치·유형을 다른 좌석도 잡은 2번은 빼고 3번만)",
      s["adopt_rate"] == 1.0 and seat3 == "codex" and s["seats"]["codex"]["solo_adopted"] == 1,
      json.dumps(s["seats"], ensure_ascii=False))
r = client.get("/api/stats?write=0&since=2000-01-01").get_json()
check("/api/stats — since · write=0", r["runs"] >= 2 and r["path"] == "")
check("/api/stats — since 꼴이 틀리면 400", client.get("/api/stats?since=어제").status_code == 400)

# ═════════════════════════════════ STEP 4(흐름) — Perplexity 부분 입력 표시 ════════════════════════════
st, d = ask(question=big, engines=["claude", "pplx"], mode="M1", caller={"track": "TEST"})
jp = wait_done(d["job"])
meta = json.load(open(os.path.join(jp["run_dir"], "meta.json"), encoding="utf-8"))
sp = open(os.path.join(jp["run_dir"], "seat_pplx.md"), encoding="utf-8").read()
rr = client.get(f"/api/result/{d['job']}").get_json()
endrow = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8") if d["job"] in x and '"ev": "end"' in x][-1]
check("부분 입력 표시 — seat_pplx.md 머리 · meta(seats.pplx.partial_input · pplx_partial) · /api/result · 색인 끝 줄",
      "Perplexity 부분 입력 — " in sp.split("\n\n", 3)[2] and meta["seats"]["pplx"]["partial_input"]["sent"] <= 40000
      and meta["pplx_partial"]["line"] and rr["pplx_partial"] and any("Perplexity 부분 입력" in h for h in rr["head"])
      and endrow.get("pplx_partial"), sp[:300])

# ═════════════════════════════════ STEP 6 — 좌석 명부 · 자동 전환 + 경고 ═════════════════════════════════
seats = m.load_seats()
env_name, accts = m.seat_accounts("claude", seats)
check("seats.yaml — Claude A(기본)·B(~/.claude-b) · 환경 변수 CLAUDE_CONFIG_DIR · 인증값 0",
      env_name == "CLAUDE_CONFIG_DIR" and [n for n, _ in accts] == ["A", "B"] and accts[0][1] == ""
      and accts[1][1].endswith(".claude-b") and not re.search(r"(?i)token|key|secret|password", open(m.SEATS_PATH, encoding="utf-8").read().split("claude:")[1]))
check("seats.yaml — Codex·Gemini·Perplexity 는 계정 하나(실측)", all(len(m.seat_accounts(k, seats)[1]) == 1 for k in ("codex", "gemini", "pplx")))
FLOW["claude_fail"] = "Claude AI usage limit reached|1795000000"
st, d = ask(question="2+3은?", engines=["claude", "pplx"], mode="M1", caller={"track": "TEST"})
js = wait_done(d["job"])
cr = js["results"]["claude"]
check("한도 오류 → 다음 계정(B)으로 1회 → PASS + 「⚠ 좌석 전환 — Claude A → B · 이유 · 시각」",
      cr["status"] == "done" and cr["output"].startswith("> ⚠ 좌석 전환 — Claude A → B · 이유 「usage limit") and
      js["seat_switch"][0]["dst"] == "B", cr["output"][:160])
meta = json.load(open(os.path.join(js["run_dir"], "meta.json"), encoding="utf-8"))
endrow = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8") if d["job"] in x and '"ev": "end"' in x][-1]
check("좌석 전환 기록 — 좌석 카드(답 머리) · meta(seat_switch · seats.claude.switch · account B) · 색인 끝 줄 switch",
      meta["seat_switch"][0]["line"].startswith("⚠ 좌석 전환") and meta["seats"]["claude"]["account"] == "B"
      and meta["seats"]["claude"]["switch"] and endrow["switch"][0].startswith("⚠ 좌석 전환"), json.dumps(endrow, ensure_ascii=False)[:200])
rr = client.get(f"/api/result/{d['job']}").get_json()
check("/api/result 머리에 좌석 전환", any(h.startswith("⚠ 좌석 전환") for h in rr["head"]) and rr["seat_switch"])
FLOW["claude_fail"] = None
m.ENGINE_DEFS["codex"]["fn"] = lambda q, t, c=None: (m._meta_begin() and None) or (False, "ERROR: You've hit your usage limit.")
st, d = ask(question="2+3은?", engines=["codex", "pplx"], mode="M1")
jc = wait_done(d["job"])
co = jc["results"]["codex"]
check("계정 하나뿐(Codex) → 종전대로 실패 + 사유 「좌석 전환 불가 — 다음 계정 없음」",
      co["status"] == "error" and "좌석 전환 불가" in co["output"] and not jc.get("seat_switch"), co["output"][:160])
m.ENGINE_DEFS["codex"]["fn"] = lambda q, t, c=None: (False, "[시간초과: 60초]")
m._meta_begin()
ok, o = m.call_engine("codex", "x", 60, {}, {"id": "t"})
check("한도·로그인·인증 아닌 실패(시간초과)는 전환 시도 없음", not ok and "좌석 전환" not in o)
m.ENGINE_DEFS["codex"]["fn"] = fake_other("codex")
REAL_ENV = os.environ.get("CLAUDE_CONFIG_DIR")
os.environ["CLAUDE_CONFIG_DIR"] = os.path.expanduser("~/.claude-b")
check("지금 계정 판독 — CLAUDE_CONFIG_DIR = ~/.claude-b 이면 B(다음 계정 없음)", m._current_account(env_name, accts) == "B")
os.environ.pop("CLAUDE_CONFIG_DIR", None)
ENVCAP = []
m._run_stream = lambda argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None: (ENVCAP.append(dict(env or {})) or (0, "ok", "", "ok"))
shutil.which = lambda n, *a, **k: f"C:/fake/{n}.exe"
m._CALL.acct_env = {"CLAUDE_CONFIG_DIR": os.path.expanduser("~/.claude-b")}
m.run_cli(["claude", "-p"], "x", 30, detail=True)
m._CALL.acct_env = {"CLAUDE_CONFIG_DIR": None}
m.run_cli(["claude", "-p"], "x", 30, env=dict(os.environ, CLAUDE_CONFIG_DIR="z"), detail=True)
m._CALL.acct_env = None
m._run_stream = REAL_STREAM
shutil.which = REAL_WHICH
check("계정 환경 — 하위 프로세스에 CLAUDE_CONFIG_DIR 넣기 · None 이면 빼기",
      ENVCAP[0].get("CLAUDE_CONFIG_DIR", "").endswith(".claude-b") and "CLAUDE_CONFIG_DIR" not in ENVCAP[1])

# ═════════════════════════════════ STEP 7 + 입구 3개 — MCP·명령줄(다른 포트의 시험 서버) ════════════════════
from werkzeug.serving import make_server  # noqa


def free_port():
    s_ = socket.socket()
    s_.bind(("127.0.0.1", 0))
    p_ = s_.getsockname()[1]
    s_.close()
    return p_


port = free_port()
srv = make_server("127.0.0.1", port, m.app, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASEURL = f"http://127.0.0.1:{port}"

# 단일 파일 사본(Drive 사본 흉내) — 옆에 council.py 가 없어도 MULTIAI_BASE 로 서버를 부른다
COPY = os.path.join(TMP, "MultiAI_시스템", "mcp")
os.makedirs(COPY)
shutil.copy2(os.path.join(ROOT, "mcp", "council_mcp.py"), COPY)
env = dict(os.environ, MULTIAI_BASE=BASEURL, PYTHONUTF8="1", COMPUTERNAME="TESTBOX")
mp = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(COPY, "council_mcp.py")], env=env,
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


def rpc(obj, want=True, proc=None):
    p_ = proc or mp
    p_.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
    p_.stdin.flush()
    return json.loads(p_.stdout.readline()) if want else None


try:
    r = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}})
    ins = r["result"]["instructions"]
    check("MCP 안내문 — council_resolve 규칙 · status 로 좌석 답부터 · 어느 기기든 서버에서 돈다",
          "council_resolve 로 채택·기각을 적는다" in ins and "status 로 좌석 답부터" in ins and "서버에서 돈다" in ins, ins)
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, want=False)
    r = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    check("MCP tools/list — 4도구(council_resolve 더함)", [t["name"] for t in r["result"]["tools"]][:4] ==   # 5K — 뒤에 council_resynth(앞 4개 차례 그대로)
          ["council_ask", "council_status", "council_result", "council_resolve"])
    r = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "council_ask", "arguments": {
        "question": "2+3은? 숫자만", "mode": "M2", "engines": ["claude", "codex"], "caller": {"track": "TEST", "window": "MCP"}}}})
    sc_ = r["result"]["structuredContent"]
    rid = sc_["run_id"]
    check("단일 파일 사본 + MULTIAI_BASE — council_ask 가 서버로 · caller.host = 부른 기기 이름(자동)",
          not r["result"]["isError"] and sc_["caller"]["host"] == "TESTBOX" and sc_["server"] == BASEURL)
    srow = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8") if rid in x and '"ev": "start"' in x][0]
    check("색인 start 줄 — via MCP · caller.host(부른 기기 이름)", srow["via"] == "MCP" and srow["caller"]["host"] == "TESTBOX")
    st_ = None
    for _ in range(100):
        st_ = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "council_status", "arguments": {"run_id": rid}}})
        if st_["result"]["structuredContent"].get("done"):
            break
        time.sleep(0.2)
    stc = st_["result"]["structuredContent"]
    check("MCP council_status — answers(좌석별 앞 4,000자 + 경로)", stc.get("answers", {}).get("claude", {}).get("head", "").strip() == "5"
          or stc.get("done"), json.dumps(stc, ensure_ascii=False)[:200])
    r = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "council_result", "arguments": {"run_id": rid}}})
    res_ = r["result"]["structuredContent"]
    check("MCP council_result — 좌석 답을 서버 HTTP(/api/runfile)로 읽음 · 이견마다 상태",
          (res_["seats"]["claude"].get("answer") or "").find("5") >= 0 and all("status" in x for x in res_["issues"]),
          json.dumps(res_, ensure_ascii=False)[:200])
    r = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "council_resolve", "arguments": {
        "run_id": RID, "issues": [4], "status": "기각", "why": "MCP 시험", "caller": {"track": "TEST"}}}})
    rs_ = r["result"]["structuredContent"]
    check("MCP council_resolve — 판정 적힘 · by.via=MCP · by.host", not r["result"]["isError"] and rs_["by"]["via"] == "MCP"
          and rs_["by"]["host"] == "TESTBOX" and CM.issue_states(j3["run_dir"])[3]["status"] == "기각", json.dumps(rs_, ensure_ascii=False)[:200])
    r = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "council_resolve", "arguments": {
        "run_id": RID, "issues": [999], "status": "채택", "why": "x"}}})
    check("MCP council_resolve — 없는 번호 → isError(400 사유)", r["result"]["isError"] and "없는 이견 번호" in r["result"]["content"][0]["text"])
finally:
    try:
        mp.stdin.close()
        mp.wait(10)
    except Exception:
        mp.kill()

# 닿지 않는 서버 → 확인 3단계 안내(앱을 띄우지 않는다)
env2 = dict(os.environ, MULTIAI_BASE="http://127.0.0.2:9", PYTHONUTF8="1")
mp2 = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(COPY, "council_mcp.py")], env=env2,
                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
try:
    r = rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "council_status", "arguments": {"run_id": "abcdef0123"}}}, proc=mp2)
    check("다른 기기 — 서버에 닿지 않으면 isError + 「확인 3단계」(앱을 띄우지 않는다)",
          r["result"]["isError"] and "확인 3단계" in r["result"]["content"][0]["text"], r["result"]["content"][0]["text"][:200])
finally:
    try:
        mp2.stdin.close()
        mp2.wait(10)
    except Exception:
        mp2.kill()

check("/api/runfile — 정해진 이름만(경로 넘기기 400)", client.get(f"/api/runfile/{RID}/..%2Fmeta.json").status_code in (400, 404)
      and client.get(f"/api/runfile/{RID}/x.py").status_code == 400 and client.get(f"/api/runfile/{RID}/issues.jsonl").status_code == 200)

CLI = [sys.executable, "-X", "utf8", os.path.join(ROOT, "council.py")]
envc = dict(os.environ, MULTIAI_PORT=str(port), PYTHONUTF8="1", COMPUTERNAME="CLIBOX")
p = subprocess.run(CLI + ["resolve", RID, "--issues", "5", "--status", "채택", "--why", "명령줄 시험", "--track", "TEST"],
                   env=envc, capture_output=True, text=True, encoding="utf-8", timeout=60)
o = json.loads(p.stdout) if p.stdout.strip() else {}
check("council.py resolve — rc 0 · by.via 명령줄 · by.host", p.returncode == 0 and o.get("by", {}).get("via") == "명령줄"
      and o["by"]["host"] == "CLIBOX", p.stderr[:200])
p = subprocess.run(CLI + ["resolve", "deadbeef00", "--issues", "1", "--status", "채택", "--why", "x"],
                   env=envc, capture_output=True, text=True, encoding="utf-8", timeout=60)
check("council.py resolve — 없는 run → rc 1 · 400 사유", p.returncode == 1 and "400" in p.stderr and "없는 run" in p.stderr, p.stderr[:200])
p = subprocess.run(CLI + ["stats", "--no-write"], env=envc, capture_output=True, text=True, encoding="utf-8", timeout=60)
check("council.py stats — 표 출력 rc 0", p.returncode == 0 and "## 이견" in p.stdout, p.stderr[:200])
p = subprocess.run(CLI + ["status", RID_M2], env=envc, capture_output=True, text=True, encoding="utf-8", timeout=60)
check("council.py status — 끝난 질의도 rc 0(앱이 기억하는 질의는 answers 칸)", p.returncode in (0, 2) and RID_M2 in p.stdout, p.stdout[:200])
p = subprocess.run(CLI + ["ask", "--mode", "M1", "-q", "2+3은?", "--engines", "claude"], env=envc, capture_output=True,
                   text=True, encoding="utf-8", timeout=60)
oid = json.loads(p.stdout.splitlines()[0]).get("id") if p.stdout else ""
srow = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8") if oid and oid in x and '"ev": "start"' in x]
check("council.py ask — caller.host 자동(색인 start 줄)", srow and srow[0]["caller"].get("host") == "CLIBOX")
wait_done(oid)
srv.shutdown()

# sync_docs — Drive 읽기 사본에 mcp/council_mcp.py 포함 · seats.yaml 은 넣지 않아도 됨
sys.path.insert(0, ROOT)
import sync_docs  # noqa
srcs = [x if isinstance(x, str) else x[0] for x in sync_docs.sources()]
check("sync_docs — mcp/council_mcp.py 를 Drive 사본으로 내보낸다", any(str(x).replace("\\", "/").endswith("mcp/council_mcp.py") for x in srcs),
      str(srcs)[:300])

# ═════════════════════════════════ 앞 회차 회귀 ═════════════════════════════════════════════════════
for name, n in (("test_r5b1.py", 88),):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=900)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    # 회차 5Q [반증] — 보급용 설치(config.json 없음)에서는 test_r5b1 의 「Codex 기본 노력」 1항이 SKIP 으로 빠져 87항이 된다(새PC 실측).
    #   그 SKIP 줄이 있을 때만 n-1 을 받는다(PASS 로 세지 않음 · 그 밖은 종전대로 n).
    nn = n - 1 if "SKIP config.json 없음" in p.stdout else n
    check(f"{name} {n}항 다시 PASS(안에서 test_r5a 33 · test_r5b 68 재실행)" + ("" if nn == n else f" · 보급용 SKIP 1 → {nn}항"),
          p.returncode == 0 and last and f"PASS {nn}" in last[0] and "FAIL 0" in last[0], (last or [p.stdout[-300:]])[0])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
