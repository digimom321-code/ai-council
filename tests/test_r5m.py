# -*- coding: utf-8 -*-
"""회차 5M 회귀 — 가짜 엔진 · 실호출 0(엔진 CLI 프로세스 0 · git·python 검증 명령은 실제로 돈다). 실행: python tests/test_r5m.py

항목: ①kind 없음 = 바이트 같음(몸통·응답 칸·worker·meta·결과 머리·run_cli 환경·MCP 몸통) ②Engineers 끝까지(가짜 좌석 4 — 사본 직접 고침 2 ·
      글 diff 2) — 원 해시 같음 · 격리 사본 Drive 밖 · 검증 환경 인증값 0 · 시간 상한 · diff 적용·검증표 · 글만 내는 좌석 diff · 리뷰 이름 가림 ·
      최적안 규칙 · 합친 패치 재검증(심층) · 첨부 묶음(API · MCP zip · 위험 이름 거절) · 보관 폴더 옮김(삭제 0)
      ③Design 끝까지 — 출품 상한 · 익명 전시(무작위·가림 · 자기 회사 제외) · 실격 · 결선 켬/끔 · 갤러리 화면·파일 · 내보내기 표 · 실제 캡처(Playwright 있으면)
      ④5L 후속 — 릴레이 위치(늦은 좌석 합류 뒤) · 결론 줄 끊김(5L ③ 문장) ⑤입구 — council_kinds 상태 · kinds --suggest · MCP 칸
      ⑥node --check · 최상위 이름 겹침 0 · test_r5l 78 사슬(R5M_QUICK=1 이면 생략).
"""
import ast
import base64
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
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5m_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
NOCLI_LOG = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = NOCLI_LOG
os.environ["R5M_FAKE_API_KEY"] = "fake-value-for-test"
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CK, CE = m.CM, m.CK, m.CE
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
m.vault_dir = lambda cfg=None: VAULT
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:900]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def rd(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


# ═════════════════════════════════ 시험 대상(작은 저장소) ═════════════════════════════════
TARGET = os.path.join(TMP, "target_repo")
os.makedirs(TARGET)
open(os.path.join(TARGET, "calc.py"), "w", encoding="utf-8", newline="\n").write("def add(a, b):\n    return a - b\n")
open(os.path.join(TARGET, "test_calc.py"), "w", encoding="utf-8", newline="\n").write(
    "from calc import add\nassert add(2, 3) == 5, 'add 틀림'\nprint('total = 5.0')\nprint('ok')\n")
open(os.path.join(TARGET, ".env"), "w", encoding="utf-8").write("SECRET_TOKEN=do-not-copy\n")
open(os.path.join(TARGET, "old.bak"), "w", encoding="utf-8").write("x\n")
VCMD = f'"{sys.executable}" -B test_calc.py'
GOOD_DIFF = "```diff\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return a - b\n+    return b + a\n```\n"
SEAT_NAMES = ("Claude", "ChatGPT", "Codex", "Gemini", "Perplexity", "claude", "codex", "gemini", "pplx", "anthropic", "openai", "google")
PROMPTS, CLI_GUARD = {}, []
MODE = {"design_dq": False}


def svg(color):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="20" fill="{color}"/></svg>'


def seat_answer(key, q, c):
    ws = (c or {}).get("_ws") or ""
    if "[익명 코드 리뷰]" in q:
        lets = re.findall(r"### 안 ([A-Z])", q)
        return "\n".join(f"### 안 {x}\n" + ("- [상] 테스트를 우회함" if i == 0 and key == "codex" else "- 없음") for i, x in enumerate(lets)) + "\n가장 나은 안: A — 시험"
    if "[합친 패치]" in q:
        p = os.path.join(ws, "calc.py")
        open(p, "a", encoding="utf-8", newline="\n").write("\n\ndef sub(a, b):\n    return a - b\n")
        return "합친 요지: sub 추가"
    if "[결선 — 고침 1회]" in q:
        return "### 출품 1 — 고친 안 (고침)\n고친 점: 선 굵게\n```svg\n" + svg("#123456") + "\n```"
    if "[심사 — 익명 전시]" in q:
        lets = re.findall(r"출품 ([A-Z0-9]+): `", q)
        rows = []
        for x in lets:
            dq = MODE["design_dq"] and x == "A" and key in ("claude", "codex")     # A 는 많아야 한 회사 것 — 둘 중 하나는 반드시 심사
            rows.append(f"출품 {x} | 적합 {4 if x != 'B' else 2} | 가독 4 | 독창 3 | 일관 4 | 제작 5 | 실격 {'예 — 본뜸: 유명 로고' if dq else '아니오'} | 평: {key} 평 {x}")
        return "\n".join(rows)
    if "[출품]" in q:
        n = int(re.search(r"출품작 (\d+)점", q).group(1))
        col = {"claude": "#a00", "codex": "#0a0", "gemini": "#00a", "pplx": "#aa0"}[key]
        return "\n\n".join(f"### 출품 {i + 1} — {key} 안 {i + 1}\n의도: 단순 · 가정: 흰 바탕\n```svg\n{svg(col)}\n```" for i in range(n + 2))
    if "[과제]" in q:                                              # Engineers 구현
        if key == "claude":
            open(os.path.join(ws, "calc.py"), "w", encoding="utf-8", newline="\n").write("def add(a, b):\n    return a + b\n")
            return "바꾼 요지: 빼기를 더하기로"
        if key == "codex":
            open(os.path.join(ws, "calc.py"), "w", encoding="utf-8", newline="\n").write("def add(a, b):\n    return a * b\n")
            return "바꾼 요지: 곱하기(틀림)"
        if key == "gemini":
            return "요지: 순서 바꿔 더함\n" + GOOD_DIFF
        if key == "pplx":
            return "요지\n" + GOOD_DIFF.replace("b + a", "a + b")
    return "기타"


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return True, seat_answer(key, q, c)
    return fn


def fake_pplx_body(q, t, c=None):
    PROMPTS.setdefault("pplx", []).append(q)
    return True, seat_answer("pplx", q, c)


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(dict(argv=list(argv)[:3], env=dict(env or {})))
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


m.ENGINE_DEFS["claude"]["fn"] = fake_seat("claude")
m.ENGINE_DEFS["codex"]["fn"] = fake_seat("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_seat("gemini")
m._ask_pplx_body = fake_pplx_body
m.ask_claude = lambda q, t, c=None: (True, "## 1. 결론\n기타")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
m._run_stream = guard_stream
client = m.app.test_client()


def wait_done(jid, sec=180):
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


# ═════════════════════════════════ ① kind 없음 = 바이트 같음 ═════════════════════════════════
d0 = dict(question="q", mode="M2", engines=["claude"])
check("① CE.prepare — kind 없음·research 는 몸통 그대로 · 정보 빈 dict",
      CE.prepare(d0, {}) == (d0, {}) and CE.prepare(d0, {"kind_used": "research"}) == (d0, {}))
check("① worker_of — engineers·design 아니면 None · r5m_meta 빈 dict(meta 칸 없음)",
      CE.worker_of({"kind_used": "research"}) is None and CE.worker_of({}) is None and CE.r5m_meta({}) == {}
      and CM._r5m_meta({"kind_used": "decision"}) == {})
CLI_GUARD.clear()
m.run_cli(["python", "-c"], "pass", 5)
env_a = CLI_GUARD[-1]["env"] if CLI_GUARD else {}
check("① run_cli — strip_env 없으면 환경 그대로(자격증명처럼 보이는 이름도 남음 · 지금 동작)", env_a.get("R5M_FAKE_API_KEY") == "fake-value-for-test", sorted(env_a)[:5])
m._CALL.strip_env = CE.strip_names()
m.run_cli(["python", "-c"], "pass", 5)
m._CALL.strip_env = None
env_b = CLI_GUARD[-1]["env"] if CLI_GUARD else {}
check("① run_cli — strip_env(5M 좌석) 이면 자격증명 이름 빠짐 · 그 밖은 그대로",
      "R5M_FAKE_API_KEY" not in env_b and set(env_a) - set(env_b) == {k for k in env_a if CE.CRED_RE.search(k) and k not in CE.CRED_KEEP}
      and "PATH" in env_b, sorted(set(env_a) - set(env_b)))
hs_meta = dict(verdict="PASS", mode="M2", seats={})
body_l = "## 1. 결론\n\n권고 문장이다. 둘째 문장이다.\n- 가\n- 나\n- 다\n- 라\n- 마\n- 바\n"
hd0 = dict(meta=hs_meta, body=body_l, seats={}, states=[], verify="", late={}, resynth={})
hs0 = CM.head_struct(hd0)
check("① 결과 머리 — kind 없음은 옛 결론 줄 그대로(목록 항목만 · 「전문 보기」 없음)",
      hs0["conclusion"] == CM.conclusion_lines(body_l)[0] and not any("전문 보기" in x for x in hs0["conclusion"]), hs0["conclusion"])
mcp_spec = importlib.util.spec_from_file_location("cmcp", os.path.join(ROOT, "mcp", "council_mcp.py"))
MC = importlib.util.module_from_spec(mcp_spec)
mcp_spec.loader.exec_module(MC)
SENT = []
MC._ensure = lambda: None
MC._http = lambda method, path, body=None, timeout=30, raw=False: (SENT.append((path, body)) or (200, dict(job="abc123", mode="M2")))
MC.tool_ask(dict(question="q", mode="M2"))
check("① MCP council_ask — kind·5M 칸 없으면 몸통 칸 그대로(question·mode·verify·engines·via·caller)",
      sorted(SENT[-1][1]) == sorted(["question", "mode", "verify", "engines", "via", "caller"]), sorted(SENT[-1][1]))
st, r_plain = ask(question="소멸시효는?", mode="M1", engines=["claude", "pplx"])
check("① /api/ask kind 없음 — 응답에 5M 칸 없음 · 전용 작업 스레드 아님", st == 200 and "kind" not in r_plain
      and not m.JOBS[r_plain["job"]].get("_r5m"), r_plain)
wait_done(r_plain["job"])

# ═════════════════════════════════ ② Engineers ═════════════════════════════════
h_before, n_before = CE.tree_hash(TARGET)
check("② 격리 자리 Drive 밖 · Drive 경로 판별 · 사본 거절", not CE.in_drive(CE.local_root()) and CE.in_drive(r"C:\Users\x\내 드라이브\a")
      and CE.in_drive("G:/My Drive/x"), CE.local_root())
try:
    CE.make_copy(TARGET, os.path.join(os.path.expanduser("~"), "내 드라이브", "_r5m_should_not_exist"))
    ok_rej = False
except ValueError:
    ok_rej = True
check("② make_copy — Drive 안 사본 거절(만들지 않음)", ok_rej and not os.path.exists(os.path.join(os.path.expanduser("~"), "내 드라이브", "_r5m_should_not_exist")))
env_v = CE.clean_env(os.path.join(TMP, "cenv"))
check("② 검증 환경 — 허용 이름만 · 인증값 0 · 가짜 홈", not [k for k in env_v if CE.CRED_RE.search(k)] and "R5M_FAKE_API_KEY" not in env_v
      and env_v["USERPROFILE"].startswith(os.path.join(TMP, "cenv")), sorted(env_v))
t0 = time.time()
vt = CE.run_verify(f'"{sys.executable}" -c "import time; time.sleep(30)"', TMP, 2)
check("② 시간 상한 — 2초 상한이면 끊고 시간 초과 표시", vt["timeout"] and vt["rc"] is None and time.time() - t0 < 25, vt)
venv = CE.run_verify(f'"{sys.executable}" -c "import os; print(sorted(k for k in os.environ if \'KEY\' in k or \'TOKEN\' in k))"', TMP, 30)
check("② 검증 명령 안에서 본 환경 — KEY·TOKEN 이름 0", "[]" in venv["out"], venv["out"][-300:])

st, r_e = ask(question="calc.py 의 add 가 틀렸다 — 테스트가 통과하게 고쳐라", kind="engineers", kind_reason="시험", target=TARGET,
              verify_cmd=VCMD, pack="analysis", verify_expect=[dict(name="total", value=5, tol=0.01)], caller=dict(track="TEST"))
check("② /api/ask engineers — 200 · kind 됨(준비 중 안내 없음)", st == 200 and r_e.get("kind") == "engineers" and not r_e.get("kind_note"), r_e)
je = wait_done(r_e["job"])
eng = (je or {}).get("_eng") or {}
rows = {r["seat"]: r for r in eng.get("rows") or []}
check("② 끝남 · 검증표 4안(claude 고침 통과 · codex 고침 실패 · gemini·pplx 글 diff 적용 통과)",
      je and je.get("done") and rows.get("claude", {}).get("pass") and rows.get("codex", {}).get("applied") and not rows.get("codex", {}).get("pass")
      and rows.get("gemini", {}).get("pass") and rows.get("pplx", {}).get("pass") and "글로 낸 diff" in rows.get("pplx", {}).get("how", ""),
      {k: (v.get("applied"), v.get("pass"), v.get("how"), v.get("tail", "")[-200:]) for k, v in rows.items()})
check("② 분야 팩 analysis — 기대값 total=5±0.01 대조(통과 안은 ○)", all(e["ok"] for e in rows.get("claude", {}).get("expect") or [{"ok": False}]),
      rows.get("claude", {}).get("expect"))
h_after, _ = CE.tree_hash(TARGET)
info = eng.get("info") or {}
check("② 원 대상 해시 전·후 같음(원 저장소 쓰기 0) · 결과에도 같음 기록", h_before == h_after and info.get("hash_same") is True
      and rd(os.path.join(TARGET, "calc.py")).count("a - b") == 1, (h_before[:12], h_after[:12], info.get("hash_same")))
keep = info.get("keep") or {}
check("② 격리 사본 → 보관 폴더로 옮김(삭제 0) · Drive 밖 · 비밀 파일 사본 0",
      keep.get("moved") and os.path.isdir(keep.get("path", "")) and not CE.in_drive(keep["path"])
      and not os.path.exists(os.path.join(keep["path"], "claude", ".env")) and not os.path.exists(os.path.join(keep["path"], "claude", "old.bak"))
      and info.get("skipped_secret", 0) >= 2, (keep, info.get("skipped_secret")))
rv_prompts = [p for k in ("claude", "codex") for p in PROMPTS.get(k, []) if "[익명 코드 리뷰]" in p]
leak = [n for p in rv_prompts for n in SEAT_NAMES if re.search(r"\b" + re.escape(n) + r"\b", p)]
check("② 리뷰 — 2좌석 · 이름 가림(좌석·회사 이름 0) · 자기 회사 안 제외", len(rv_prompts) == 2 and not leak
      and all(len(re.findall(r"\n### 안 [A-Z]\n검증:", p)) == 3 for p in rv_prompts), (len(rv_prompts), leak[:5]))
fin = rd(os.path.join(je["run_dir"], "final.md"))
check("② 결과 틀 — 결론 → 검증표 → 리뷰 요지 → 채택 패치 → 반영하는 법 → 미확인·위험 · 안전 부록",
      all(s in fin for s in ("## 1. 결론", "## 2. 검증표", "## 3. 리뷰 요지", "## 4. 채택 패치", "## 5. 반영하는 법", "## 6. 미확인·위험", "## 안전 부록"))
      and fin.index("## 2. 검증표") < fin.index("## 4. 채택 패치"), fin[:600])
adp = rd(os.path.join(je["run_dir"], "work", "adopted.diff"))
check("② work/adopted.diff — 머리 「원 저장소에 쓰지 않음 — 반영은 부른 쪽」 · 통과 안 · 결함 적은 안", adp.startswith("# 원 저장소에 쓰지 않음")
      and "+    return" in adp and info.get("best_seat") in ("claude", "gemini", "pplx"), (adp[:200], info.get("best_seat")))
check("② 안전 부록 — 격리 위치·해시 전/후·환경 이름(인증값 0)·시간 상한 기계 기록", "격리 위치" in fin and "해시 전" in fin and "인증값 0" in fin
      and "R5M_FAKE_API_KEY" not in fin.split("검증 실행 환경 변수")[1].split("\n")[0] and "시간 상한" in fin)
check("② 결과 머리 「좌석 합의도」 = 검증 통과·리뷰 결함(5K 머리 · 기계)", "검증 통과 3/4안" in fin, fin[:900])
meta_e = json.loads(rd(os.path.join(je["run_dir"], "meta.json")))
check("② meta.json engineers 칸 · kind · 좌석 호출 = 구현 4 + 리뷰 2", meta_e.get("kind") == "engineers" and meta_e.get("engineers")
      and len(je.get("seat_calls") or []) == 6, (meta_e.get("kind"), len(je.get("seat_calls") or [])))
rows_t = [dict(letter="A", applied=True, **{"pass": False}, defects=[], add=1, **{"del": 0}),
          dict(letter="B", applied=True, **{"pass": True}, defects=[("상", "x")], add=50, **{"del": 3}),
          dict(letter="C", applied=True, **{"pass": True}, defects=[("하", "y")], add=80, **{"del": 0}),
          dict(letter="D", applied=True, **{"pass": True}, defects=[("하", "y")], add=5, **{"del": 0})]
check("② 최적안 규칙 — 검증 통과 먼저 → 결함 가중 → diff 크기", [r["letter"] for r in CE.best_order(rows_t)] == ["D", "C", "B", "A"])
_big = "import os\n\n\ndef helper(x):\n    return x\n\n\ndef target_fn(a):\n    return helper(a) + 1\n\n\n" + "".join(f"def f{i}():\n    return {i}\n\n\n" for i in range(4000))
_ex = CE._py_excerpt(_big, "target_fn 을 고쳐라", 40000)
check("② 글만 내는 좌석 — 큰 .py 는 과제에 이름이 나온 함수(+ 부르는 같은 파일 함수)만 원문 발췌 · 줄 번호 머리(5M STEP 6 ① 실측 — Perplexity 가 상한 넘어 코드를 못 받음)",
      "줄 8~9:" in _ex and "def target_fn" in _ex and "def helper" in _ex and "def f10" not in _ex and len(_big) > 40000, _ex[:300])
# 심층 = 합친 패치 다시 검증
st, r_i = ask(question="calc.py 의 add 가 틀렸다 — 고쳐라", kind="engineers", level="intensive", target=TARGET, verify_cmd=VCMD, caller=dict(track="TEST"))
ji = wait_done(r_i["job"])
mg = ((ji or {}).get("_eng") or {}).get("merged")
check("② 심층 — 합친 패치(1·2위 → 합침) 다시 검증 · eng_merged.diff", mg and mg.get("pass") is True
      and os.path.isfile(os.path.join(ji["run_dir"], "work", "eng_merged.diff")), mg)
# 빠름 = 2좌석(구현 1 + Perplexity) · 리뷰 없음
st, r_q = ask(question="add 고쳐라", kind="engineers", level="review", target=TARGET, verify_cmd=VCMD, caller=dict(track="TEST"))
jq = wait_done(r_q["job"])
check("② 빠름 — 2좌석(Perplexity 유지) · 리뷰 0 · 줄인 좌석은 excluded(깊이)", jq["engines"] == ["claude", "pplx"]
      and not jq["_eng"]["reviews"] and {x["seat"] for x in jq.get("excluded") or [] if x.get("by") == "깊이"} == {"codex", "gemini"},
      (jq["engines"], jq.get("excluded")))
# 첨부 묶음
st, r_b = ask(question="add 고쳐라", kind="engineers", level="review", verify_cmd=VCMD, caller=dict(track="TEST"),
              bundle=[dict(name="calc.py", text="def add(a, b):\n    return a - b\n"), dict(name="test_calc.py", text=rd(os.path.join(TARGET, "test_calc.py")))])
jb = wait_done(r_b["job"])
ib = (jb.get("_eng") or {}).get("info") or {}
check("② 첨부 묶음(API) — 격리 자리에 풀어 대상으로 · 통과", ib.get("target_src") == "첨부 묶음" and ib.get("bundle_files") == 2
      and any(r.get("pass") for r in jb["_eng"]["rows"]), ib)
st, r_bad = ask(question="x", kind="engineers", bundle=[dict(name="../evil.py", text="x")])
check("② 첨부 묶음 — 「..」·절대 경로 이름 거절(400)", st == 400 and "안전하지" in (r_bad or {}).get("error", ""), r_bad)
st, r_nt = ask(question="x", kind="engineers", target=os.path.join(TMP, "no_such_dir"))
check("② 서버에 없는 target — 400 + bundle 안내", st == 400 and "bundle" in (r_nt or {}).get("error", ""), r_nt)
zb = MC._bundle_zip([TARGET])
names = zipfile.ZipFile(io.BytesIO(base64.b64decode(zb))).namelist()
check("② MCP bundle_paths → zip — .env·*.bak 빼고 파일 묶음", sorted(names) == ["calc.py", "test_calc.py"], names)
SENT.clear()
MC.tool_ask(dict(question="q", kind="engineers", bundle_paths=[TARGET], verify_cmd="python t.py", pack="coding"))
bs = SENT[-1][1]
check("② MCP council_ask engineers — bundle(zip_b64) · verify_cmd · pack 전달", bs.get("kind") == "engineers" and bs.get("bundle", {}).get("zip_b64")
      and bs.get("verify_cmd") == "python t.py" and bs.get("pack") == "coding", sorted(bs))

# ═════════════════════════════════ ③ Design ═════════════════════════════════
CAPS = []


def fake_capture(entries, out_dir, form, size, small, timeout):
    CAPS.append([e["letter"] for e in entries])
    res = {}
    for e in entries:
        open(os.path.join(out_dir, f"entry_{e['letter']}.png"), "wb").write(b"\x89PNG\r\n\x1a\nfake")
        res[e["letter"]] = dict(png=f"entry_{e['letter']}.png")
    return res


real_capture = CE.capture
CE.capture = fake_capture
st, r_d = ask(question="「합의부 Research」 아이콘 — SVG 단색 · 32px 에서도 읽힘", kind="design", entries=9, caller=dict(track="TEST"))
jd = wait_done(r_d["job"])
dg = (jd or {}).get("_dsg") or {}
gj = json.loads(rd(os.path.join(jd["run_dir"], "work", "gallery.json")) or "{}")
check("③ design — 출품 상한(좌석당 3 · 9 요청 → 3 · 좌석이 더 내도 자름) · 4좌석 12점", dg.get("n_entries") == 12 and dg.get("form") == "svg",
      dg)
ent = gj.get("entries") or []
seat_seq = [e["seat"] for e in ent]
check("③ 익명 전시 — 무작위 순서(좌석 차례와 다름) · 기호 A~", [e["letter"] for e in ent][:3] == ["A", "B", "C"]
      and seat_seq != sorted(seat_seq, key=lambda s: ["claude", "codex", "gemini", "pplx"].index(s)), seat_seq)
jprompts = [(k, p) for k in ("claude", "codex", "gemini") for p in PROMPTS.get(k, []) if "[심사 — 익명 전시]" in p]
leak = [n for _, p in jprompts for n in SEAT_NAMES if re.search(r"\b" + re.escape(n) + r"\b", p.split("[출품]")[1])]
own = [(k, e["letter"]) for k, p in jprompts for e in ent if e["seat"] == k and f"출품 {e['letter']}: `" in p]
check("③ 심사 — 그림 보는 3좌석 · 작가 가림 · 자기 회사 출품 제외 · Perplexity 심사 0",
      {k for k, _ in jprompts} == {"claude", "codex", "gemini"} and not leak and not own
      and not [p for p in PROMPTS.get("pplx", []) if "[심사 — 익명 전시]" in p], (leak[:3], own[:3], sorted({k for k, _ in jprompts})))
check("③ 결선 켬 — 상위 2점 고침 1회 → 결선 심사 · 최우수·차점", dg.get("n_finals") == 2 and dg.get("winner", "").endswith("2")
      and dg.get("second"), dg)
fd = rd(os.path.join(jd["run_dir"], "final.md"))
check("③ 결과 — 갤러리 표 · 심사평 · 지금 정해야 할 것 = 사람이 고를 2안 · 좌석 합의도 = 심사 점수 갈림",
      "## 2. 갤러리" in fd and "| 출품 | 판 |" in fd and "## 3. 심사평" in fd and "심사 점수 갈림" in fd
      and fd.count("— 쓸지(사람이 고른다)") >= 1 and "대안으로 둘지" in fd, fd[:1200])
rg = client.get(f"/gallery/{jd['id']}")
png0 = ent[0]["png"]
rf = client.get(f"/gallery/{jd['id']}/f/{png0}")
rsv = client.get(f"/gallery/{jd['id']}/f/{ent[0]['file']}")
rbad = client.get(f"/gallery/{jd['id']}/f/..%2F..%2Fmeta.json")
check("③ 갤러리 화면 · 그림(image/png) · 원본(image/svg+xml) · 밖 경로 404", rg.status_code == 200 and "최우수" in rg.get_data(as_text=True)
      and rf.status_code == 200 and rf.mimetype == "image/png" and rsv.mimetype == "image/svg+xml" and rbad.status_code == 404,
      (rg.status_code, rf.status_code, rsv.mimetype, rbad.status_code))
ex = client.get(f"/api/export/{jd['id']}?fmt=md").get_data(as_text=True)
check("③ 내보내기 — 갤러리 표 포함", "| 출품 | 판 | 제목 |" in ex)
CE_meta = json.loads(rd(os.path.join(jd["run_dir"], "meta.json")))
check("③ meta design 칸 · 시험 산출물은 run 폴더에만(채택·등록 0)", CE_meta.get("design", {}).get("winner") and
      "채택·등록하지 않는다" in fd)
MODE["design_dq"] = True
st, r_d2 = ask(question="카드뉴스 HTML 1080", kind="design", design_form="svg", entries=1, features=dict(final_round=False), caller=dict(track="TEST"))
jd2 = wait_done(r_d2["job"])
gj2 = json.loads(rd(os.path.join(jd2["run_dir"], "work", "gallery.json")))
eA = [e for e in gj2["entries"] if e["letter"] == "A"][0]
check("③ 실격 — 본뜸 지적 1건이면 실격(심사 좌석 1이 지적) · 결선 끔 = 결선 0 · 최우수는 예선 1위",
      eA.get("dq") is True and gj2["finals"] == [] and jd2["_dsg"]["n_finals"] == 0 and gj2["winner"] != "A"
      and gj2["winner"] == gj2["pre_top"], (eA.get("dq"), gj2["winner"], gj2["pre_top"]))
MODE["design_dq"] = False
g1 = dict(letter="Q")
CE._agg(g1, {"claude": {"Q": dict(total=20, dq=True, dq_why="위반: 크기")}, "codex": {"Q": dict(total=18, dq=False)}})
check("③ 실격 — 「위반」은 심사 좌석 모두가 지적할 때만(1/2 = 실격 아님 · 의견 1)", g1["dq"] is False and g1["dq_votes"] == 1)
CE.capture = real_capture
try:
    import playwright  # noqa
    gd = os.path.join(TMP, "capreal")
    os.makedirs(gd)
    for L, c in (("A", "#c00"), ("B", "#00c")):
        open(os.path.join(gd, f"entry_{L}.svg"), "w", encoding="utf-8").write(svg(c))
    cr = CE.capture([dict(letter="A", src=os.path.join(gd, "entry_A.svg")), dict(letter="B", src=os.path.join(gd, "entry_B.svg"))],
                    gd, "svg", 128, 32, 120)
    from PIL import Image
    ok_sz = all(Image.open(os.path.join(gd, cr[L]["png"])).size == (128, 128) and Image.open(os.path.join(gd, cr[L]["png_small"])).size == (32, 32)
                for L in ("A", "B")) if all(cr.get(L, {}).get("png") for L in ("A", "B")) else False
    check("③ 실제 캡처(Playwright+Edge · 별도 프로세스) — 같은 크기 128 · 작은 크기 32", ok_sz, cr)
except ImportError:
    skip("③ 실제 캡처", "playwright 없음")

# ═════════════════════════════════ ④ 5L 후속 ═════════════════════════════════
src = rd(APP)
i_late, i_relay, i_frame = src.find("CM.late_join_finish(job, lw"), src.find("CE.relay_late(job)"), src.find("note += CM.synth_frame_rule(job)")
check("④ 릴레이 위치 — 미룬 릴레이는 늦은 좌석 합류(late_join_finish) 뒤 · 종합 지시문 앞", 0 < i_late < i_relay < i_frame, (i_late, i_relay, i_frame))
jr = dict(id="x", kind_used="research", _late_join=["gemini"], features=dict(relay=True), mode="M2", verify=True, level="deep")
check("④ relay_defer — research·릴레이 켬·늦은 좌석 있음 → 미룸 기록", CE.relay_defer(jr) is True and jr["_relay_deferred"]["late"] == ["gemini"])
check("④ relay_defer — 늦은 좌석 없음·릴레이 끔·값 칸 끔·심층이면 미루지 않음(지금 그대로)",
      not CE.relay_defer(dict(jr, _late_join=[])) and not CE.relay_defer(dict(jr, features=dict(relay=False)))
      and not CE.relay_defer(dict(jr, features=dict(relay=True, relay_after_late=False))) and not CE.relay_defer(dict(jr, level="intensive")))
calls = []
CM_r5l_relay = CM.r5l_relay
CM.r5l_relay = lambda job: calls.append(job["id"]) or {"items": 1}
jr2 = dict(jr, stages=[dict(note="릴레이 1바퀴")], results={"gemini": dict(usable=True)})
CE.relay_defer(jr2)
line = CE.relay_late(jr2)
CM.r5l_relay = CM_r5l_relay
check("④ relay_late — 옛 함수 r5l_relay 를 거쳐 부름 · 합류한 늦은 좌석 기록", calls == ["x"] and jr2["_relay_deferred"]["ran"]
      and jr2["_relay_deferred"]["joined"] == ["gemini"] and "릴레이" in line, jr2.get("_relay_deferred"))
_now = time.time()
_jg = dict(engines=["claude", "codex", "gemini"], results={"claude": dict(usable=True, end=_now - 0.3), "codex": dict(usable=True, end=_now - 0.2),
                                                         "gemini": dict(usable=False)})
_jg_old = dict(_jg, results=dict(_jg["results"], claude=dict(usable=True, end=_now - 5), codex=dict(usable=True, end=_now - 4)))
_gr = CM._r5m_early_grace
CM._r5m_early_grace = lambda: 0.0
_g0 = CM.early_ready(_jg, ["gemini"])
CM._r5m_early_grace = _gr
check("④ 3-3 흔들림 원인 — 먼저 시작 유예(2초): 방금 끝난 좌석 뒤 0.2초면 기다림 · 4초 지나면 먼저 시작 · 유예 0 = 5F 그대로",
      _gr() == 2.0 and CM.early_ready(_jg, ["gemini"]) is False and CM.early_ready(_jg_old, ["gemini"]) is True and _g0 is True)
_LED = ("| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 대법원 2020다12345 | Claude | VERIFIED | [존재만] x |\n"
        "| V2 | 민법 제766조 | Claude | VERIFIED | [내용 대조] y |\n| V3 | 민법 제999조 | Gemini | 확인 불가 | 도구 상한에 걸려 열지 못함 |")
_c1, _m1 = CM.verify_capped(_LED)
_c2, _m2 = CM.verify_capped(_LED + "\n\n[보충 검증대장 — 늦게 합류한 Gemini 답]\n" + _LED)
check("④ 3-3 늦은 좌석 보충 검증대장이 같은 항목을 다시 적어도 머리 경고는 한 번(상한 V3 1건 · 내용 대조 1 · 존재만 1) · 본 대장만이면 종전과 같은 셈",
      _c1 == _c2 == [("V3", "민법 제999조")] and _m1 == _m2 == dict(content=1, exist=1), (_c2, _m2))
import inspect as _insp
check("④ 3-3 늦은 좌석 보충 검증 — 5G light_rule 이 종전으로 돌린 질문(light False)은 보충도 종전 검증대장(옛 함수 verify_pass)",
      'get("light") is False' in _insp.getsource(CM.late_watch_start) and 'A("verify_pass")' in _insp.getsource(CM.late_watch_start))
BODY_5L = ("## 1. 결론\n\n> ⓘ 기계 확인 안 됨 8건\n\n권고: ⓑ. 릴레이를 늦은 좌석이 합류한 뒤에 돌도록 옮긴다. 다음 회차에 표본을 늘려 다시 재고, 그때까지 기본값은 끔으로 둔다.\n\n"
           "까닭은 네 가지다.\n- 지금 릴레이는 늦은 좌석의 「못 찾음」을 받지 못한다.\n- 6쌍에서 늘어난 이득은 한 쌍에 몰려 있다.\n- 틀린 출처가 1건 늘었다.\n"
           "- 릴레이가 늘리는 시간은 재지 않았다.\n\n이 가운데 결함은 원자료로 단정할 수 있다. 다음 두 가지는 유보한다.\n"
           "- 두 채점자의 점수 차가 잡음 폭 안이었다는 판정\n- 합류를 기다릴 때 적용할 대기 상한\n\n## 2. 선택지 표\n")
cw, _ = CM.conclusion_lines_whole(BODY_5L)
check("④ 결론 줄 끊김(5L ③) — 권고 문장 먼저 · 쓰인 차례 · 문장·줄 끝에서만 · 넘치면 「…(전문 보기)」 · 앞 문장 잃은 조각 0",
      cw[0].startswith("권고: ⓑ") and cw[-1] == CM.CONCL_MORE and "두 채점자의 점수 차가 잡음 폭 안이었다는 판정" not in cw
      and all(x.endswith(("다.", "다", ")")) or x == CM.CONCL_MORE for x in cw), cw)
hs_k = CM.head_struct(dict(hd0, meta=dict(hs_meta, kind="decision"), body=BODY_5L))
check("④ 결과 머리 — 종류 질의는 새 꼴(끝 「전문 보기」) · kind 없음은 옛 꼴(①)", hs_k["conclusion"][-1] == CM.CONCL_MORE, hs_k["conclusion"])

# ═════════════════════════════════ ⑤ 입구 ═════════════════════════════════
st_k = {x["kind"]: x["status"] for x in CK.kind_list()}
check("⑤ council_kinds — engineers·design 됨 · legal(5N 사양 변경 — 됨)", st_k == dict(research="ready", decision="ready", engineers="ready", design="ready", legal="ready"), st_k)
rk = client.get("/api/kinds?kind=engineers&depth=deep").get_json()
check("⑤ /api/kinds — 표에 「engineers … | 됨 |」 · 예상 1줄", "| 됨 |" in [ln for ln in rk["table"].splitlines() if ln.startswith("| engineers")][0]
      and rk.get("estimate", "").startswith("예상"), rk.get("estimate"))
s1, s2 = CK.suggest("calc.py 버그를 고쳐 테스트가 통과하게"), CK.suggest("합의부 Research 아이콘 시안 SVG")
check("⑤ kinds --suggest — 코드 고치기 → engineers · 아이콘 시안 → design(둘 다 됨 · 안내 없음)",
      s1[0]["kind"] == "engineers" and s1[0]["ready"] and s2[0]["kind"] == "design" and not s2[0]["note"], (s1, s2))
props = MC.TOOLS[0]["inputSchema"]["properties"]
check("⑤ MCP council_ask 칸 — target·bundle_paths·verify_cmd·pack·verify_expect·design_form·entries·assumed · 설명에 engineers·design 됨",
      all(k in props for k in ("target", "bundle_paths", "verify_cmd", "pack", "verify_expect", "design_form", "entries", "assumed"))
      and "준비 중(engineers" not in MC.TOOLS[0]["description"] and "합의부 Engineers" in MC.TOOLS[0]["description"])
check("⑤ 기존 MCP 칸 이름·뜻 그대로(question·mode·kind·files·folder·engines·level·features)",
      all(k in props for k in ("question", "mode", "kind", "kind_reason", "files", "folder", "engines", "seat_cfg", "level", "limits", "features")))
cli = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "council.py"), "kinds", "--suggest", "이 함수 버그 고쳐줘 .py"],
                     capture_output=True, text=True, encoding="utf-8", timeout=60, env=dict(os.environ, MULTIAI_BASE="http://127.0.0.1:9"))
check("⑤ council.py kinds --suggest — engineers 후보(서버 없이도)", "engineers" in (cli.stdout + cli.stderr), (cli.stdout + cli.stderr)[-400:])
html = client.get("/").get_data(as_text=True)
check("⑤ 화면 종류 띠 — Engineers·Design 됨(soon 아님) · Legal 도 됨(5N 사양 변경)",
      re.search(r'class="kb" data-k="engineers"', html) and re.search(r'class="kb" data-k="design"', html)
      and re.search(r'class="kb" data-k="legal"', html) and 'class="kb soon"' not in html)
check("⑤ 화면 — Engineers 대상·검증 명령 칸 · Design 산출 꼴 칸", 'id="k-target"' in html and 'id="k-vcmd"' in html and 'id="k-form"' in html)

# ═════════════════════════════════ ⑥ 꼴 ═════════════════════════════════
pjs = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
jp = os.path.join(TMP, "page.js")
open(jp, "w", encoding="utf-8").write(pjs)
nd = shutil.which("node")
if nd:
    pr = subprocess.run([nd, "--check", jp], capture_output=True, text=True)
    check("⑥ 화면 스크립트 node --check", pr.returncode == 0, pr.stderr[-400:])
    pr2 = subprocess.run([nd, "--check", os.path.join(ROOT, "static", "council_render.js")], capture_output=True, text=True)
    check("⑥ council_render.js node --check", pr2.returncode == 0, pr2.stderr[-400:])
else:
    skip("⑥ node --check", "node 없음")
fn_names = re.findall(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", pjs, re.M)
check("⑥ 화면 함수 이름 중복 0", not sorted({n for n in fn_names if fn_names.count(n) > 1}), sorted({n for n in fn_names if fn_names.count(n) > 1}))
py_dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    py_dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑥ 파이썬 최상위 이름 중복 0(council_eng 포함)", not any(py_dup.values()), py_dup)
check("⑥ 실호출 0 — 엔진 CLI 프로세스 0(run_cli 직접 시험 2회 외) · MULTIAI_NO_CLI 기록 0",
      len(CLI_GUARD) == 2 and not (os.path.isfile(NOCLI_LOG) and rd(NOCLI_LOG).strip()), (len(CLI_GUARD), rd(NOCLI_LOG)[:300]))
for name, n in (() if os.environ.get("R5M_QUICK") else (("test_r5l.py", 78),)):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=7200, env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME", "R5M_FAKE_API_KEY")})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑥ {name} {n}항 다시 PASS(안에서 r5k → … → r5a 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
