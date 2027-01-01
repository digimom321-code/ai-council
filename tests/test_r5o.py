# -*- coding: utf-8 -*-
"""회차 5O 회귀 — 격리 스위치 켬(MULTIAI_ISOLATE=1) · 가짜 좌석 · 실호출 0. 실행: py -3.12 -X utf8 -B tests/test_r5o.py
   (R5O_QUICK=1 이면 test_r5n 81 사슬 생략)

항목: ①격리 — 외부 호출 0 · 실호출 시도 = 예외 · 운영 8787 은 스위치를 안 읽음 ②예산 계수기 90% 경고 · 100% 거절 · replay 0 · 사전 계산표
      ③좌석 성적표 — 표본 부족 · 가중 켬/끔(좌석을 빼지 않음) · /api/seats·/seats ④사용량 조정 — 순서(노력 → 반복 → 다른 길) · 머리 1줄 ·
      못 읽는 좌석은 조정 없음 · 좌석을 빼지 않음 ⑤잡음 폭 값 칸 · 심층 종합 기본 xhigh ⑥Legal — 1심만 replay · 「(모의재판 가정)」 값 칸 ·
      가명화 건물·상호 · 공공기관·법원 안 망가짐 · 가명 대조는 그 질의 글만(8788 실측 결함) · 「지위를」 인명 아님
      ⑦찾기 원장 꼴 — full 바이트 같음 · compact·contra ⑧화면 — 결론→근거 · 이어 묻기 · 390px 머리 ⑨kind 없음 바이트 같음 · 같은 초 저장 이름
      ⑩꼴 — node --check · 최상위 이름 중복 0 · test_r5n 81 사슬.
"""
import ast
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
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="r5o_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.environ["MULTIAI_ISOLATE"] = "1"
os.environ["MULTIAI_ISO_LOG"] = os.path.join(TMP, "iso.log")
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = os.path.join(TMP, "nocli.log")
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE", "MULTIAI_BUDGET", "MULTIAI_SEAT_USAGE",
          "GEMINI_API_KEY", "GOOGLE_API_KEY"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CK, CL, CS, ISO = m.CM, m.CK, m.CL, m.CS, m.ISO
m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
THESIS = os.path.join(TMP, "Thesis_automation")
os.makedirs(THESIS)
m.CFG["claude"]["mcpdir"] = THESIS
m.law_oc_value = lambda cfg=None: "fake-oc"
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.1-sol"
m.WORK_DIR = os.path.join(TMP, "work")
m.vault_dir = lambda cfg=None: VAULT
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:900]}"), flush=True)


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def rd(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


# ═════════════════════════════════ 가짜 좌석(지어낸 글) ═════════════════════════════════
def seat_answer(key, q):
    if "쟁점 정리를 한다" in q:
        return "## 쟁점표\n\n| 번호 | 쟁점 | 요건사실 | 증명책임(누가) |\n|---|---|---|---|\n| 1 | 해제권 | 시정명령 | 원고 |\n\n## 양쪽 확인 사항\n- 원고: 경위\n"
    if "[서면 공방 1회" in q:
        return "## 주장 요지\n해제는 적법하다.\n\n## 쟁점별 주장\n| 쟁점 번호 | 주장 | 근거 꼬리표 | 증거 |\n|---|---|---|---|\n| 1 | 해제권 | 〔근거: 민법 제543조〕 | 갑1 |\n"
    if "증명책임 표" in q and "재판장이다" in q:
        return "## 증명책임 표\n| 요건사실 | 누가 증명 | 낸 증거 | 다툼 |\n|---|---|---|---|\n| 시정명령 | 원고 | 갑1 | 없음 |\n\n## 석명 사항\n1. 귀책\n"
    if "[서면 공방 2회" in q:
        return "## 반박\n이유 없다.\n\n## 상대의 가장 센 반대 논증과 그에 대한 답\n경미 → 문언.\n"
    if "판사다(성향" in q:
        w = {"claude": "원고 승", "codex": "피고 승", "gemini": "원고 승", "pplx": "원고 승"}[key]
        return (f"## 주문\n{w}\n\n## 쟁점별 판단\n| 쟁점 번호 | 판단 | 이긴 쪽(원고/피고) | 근거 |\n|---|---|---|---|\n| 1 | 해제권 | {'피고' if w == '피고 승' else '원고'} | 민법 제543조 |\n\n"
                f"## 이유\n민법 제543조에 따라 판단한다.\n\n결론: {w}\n")
    if "항소이유" in q and "1심에서 진" in q:
        return "## 항소이유\n1. 쟁점 1 판단 잘못\n"
    if "피항소인" in q:
        return "## 답변\n항소 이유 없다.\n"
    if "너는 서기다" in q:
        return "## 1. 결론\n- 문언 해석을 앞세운다.\n\n## 3. 쟁점별 표\n| 번호 | 쟁점 | 우리 약점 | 상대의 가장 센 공격 |\n|---|---|---|---|\n| 1 | 해제권 | 귀책 | 경미 |\n"
    return ("## 1. 결론\n- Claude 와 ChatGPT 는 갑안을 권고한다(가짜).\n- 회의록 이름은 날짜를 앞에 둔다.\n\n## 2. 근거\n- 정렬이 쉽다. 날짜를 앞에 두면 정렬이 쉽다.\n")


PROMPTS = {}


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return True, seat_answer(key, q)
    return fn


CLI_GUARD = []


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(list(argv)[:3])
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


for k in ("claude", "codex", "gemini"):
    m.ENGINE_DEFS[k]["fn"] = CL.guard_fn(fake_seat(k), k)
m._ask_pplx_body = fake_seat("pplx")
SYN = []
m.ask_claude = CL.guard_fn(lambda q, t, c=None: (SYN.append(q) or (True, seat_answer("claude", q))), "claude")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_statutes = lambda items, oc, cache=None, timeout=25: items
m._run_stream = guard_stream
client = m.app.test_client()


def wait_done(jid, sec=240):
    t0 = time.time()
    while time.time() - t0 < sec:
        j = m.JOBS.get(jid)
        if j and j.get("done"):
            return j
        time.sleep(0.1)
    return m.JOBS.get(jid)


# ═════════════════════════════════ ① 격리 ═════════════════════════════════
check("① 격리 스위치 켬 · 덫 설치(Popen·socket·urlopen)", ISO.on() and ISO.installed())
st = ISO.wrap_seat(lambda q, t, c=None: (True, "진짜"), "pplx", "http")("q", 5)
check("① 좌석 감싸개 — 격리 켬 = 가짜 응답(진짜 함수 안 부름)", st[0] is False and "실호출 금지" in st[1], st)
br = []
for what, fn in (("Popen claude", lambda: subprocess.Popen(["claude", "-p"])),
                 ("socket 바깥", lambda: socket.create_connection(("8.8.8.8", 443), timeout=1))):
    try:
        fn()
        br.append((what, "통과"))
    except ISO.IsolationBreach:
        br.append((what, "예외"))
    except Exception as e:
        br.append((what, type(e).__name__))
check("① 실호출 시도 = 예외(엔진 실행 파일 · 바깥 소켓)", all(x[1] == "예외" for x in br), br)
try:
    urllib.request.urlopen("https://api.perplexity.ai/x", timeout=1)
    ur = "통과"
except ISO.IsolationBreach:
    ur = "예외"
except Exception as e:
    ur = type(e).__name__
check("① 바깥 HTTP = 막힘(가짜 오류 · 호출 0)", ur in ("URLError", "예외"), ur)
p_loop = subprocess.run([sys.executable, "-X", "utf8", "-c", "print('ok')"], capture_output=True, text=True)
check("① 엔진이 아닌 프로세스(파이썬)는 그대로", p_loop.stdout.strip() == "ok", p_loop.stderr[-200:])
ISO.mark_operational(8788)
op8 = ISO.on()
ISO.mark_operational(8787)
op = ISO.on()
ISO._STATE["operational"] = False          # 시험만 되돌림(앱에서는 한 번 켜면 그대로)
check("① 운영 8787 은 격리 스위치를 읽지 않음(켜져 있어도 꺼진 것으로) · 시험 8788 은 읽음", op8 is True and op is False and ISO.on() is True)
gr = ISO.cli(["codex", "exec", "-"], input="x", kind="grade")
check("① 채점 CLI — 격리 켬 = 가짜 JSON(프로세스 0)", gr.returncode == 0 and json.loads(gr.stdout)["A"]["평균"] == 3)

# ═════════════════════════════════ ② 예산 ═════════════════════════════════
B = ISO.Budget(os.path.join(TMP, "budget.json"))
B.plan("시험 측정", seat=90, grade=4, synth=2, detail="대조군 포함")
r1 = B.charge("seat", 89, label="x")
r2 = B.charge("seat", 1, label="y")
r3 = B.charge("seat", 5, label="replay", replay=True)
try:
    B.charge("seat", 11, label="넘침")
    ref = False
except ISO.BudgetRefused:
    ref = True
s_ = B.summary()
check("② 예산 — 90% 닿으면 경고 1줄(한 번) · replay 0 · 100% 넘으면 거절(BudgetRefused)",
      not r1["warn"] and r2["warn"] and r3["used"] == 90 and ref and s_["used"]["seat"] == 90 and s_["refused"] == 1 and B.warned("seat"), (r1, r2, r3, s_))
check("② 사전 계산표 — 측정 행 · 합 · 계수기 줄", "| 시험 측정 | 90 | 4 | 2 |" in B.table_md() and "사전 계산 합" in B.table_md() and "90 / 100" in B.table_md(),
      B.table_md())
B2 = ISO.Budget(os.path.join(TMP, "b2.json"))
B2.charge("synth", 500)
check("② 종합(비좌석)은 상한 없음 — 기록만", B2.summary()["used"]["synth"] == 500)

# ═════════════════════════════════ ③ 성적표 ═════════════════════════════════
_coll, _rows = CS.collect, CS.rows
CS.collect = lambda root=None, grade_files=(): {}
CS.rows = lambda cells, by=("kind", "mode"): []
o, sc, why = CS.weight_order("research", ["claude", "codex", "gemini", "pplx"])
check("③ 표본 부족 — 순서 그대로 · 「표본 부족」", o == ["claude", "codex", "gemini", "pplx"] and why.startswith("표본 부족"), why)
fake = [dict(kind="research", seat=k, n=20, adopt=a, adopt_n=10, win=None, win_n=0, mention=mn, mention_n=20, bad_src=b)
        for k, a, mn, b in (("claude", 0.5, 0.4, 0), ("codex", 0.2, 0.1, 0), ("gemini", 0.3, 0.6, 2), ("pplx", 0.9, 0.5, 10))]
CS.rows = lambda cells, by=("kind", "mode"): fake
job_off = dict(kind="research", features={})
job_on = dict(kind="research", features={"seat_weight": True})
l_off, o_off = CS.weight_line(job_off, ["claude", "codex", "gemini", "pplx"])
l_on, o_on = CS.weight_line(job_on, ["claude", "codex", "gemini", "pplx"])
check("③ 가중 끔(기본) — 머리 없음 · 순서 그대로", l_off == "" and o_off == ["claude", "codex", "gemini", "pplx"] and "r5o" not in job_off)
check("③ 가중 켬 — 순서만 바꿈 · 좌석을 빼지 않음(Perplexity 그대로) · 「다수결 아님」",
      sorted(o_on) == sorted(["claude", "codex", "gemini", "pplx"]) and o_on[0] == "pplx" and "다수결 아님" in l_on and "빼지 않음" in l_on, (o_on, l_on))
CS.collect, CS.rows = _coll, _rows
check("③ 기본값 — seat_weight 끔 · min_n 5", CS.R5O_DEFAULT["seat_weight"]["enabled"]["default"] is False and CS.MIN_N == 5)
rr = client.get("/api/seats?write=0")
js = rr.get_json() or {}
check("③ /api/seats — md 표 · 좌석 호출 0", rr.status_code == 200 and "| 좌석 |" in (js.get("md") or "") or "표본" in (js.get("md") or ""), str(js)[:300])
rh = client.get("/seats")
check("③ /seats 화면 — 200 · HTML", rh.status_code == 200 and "<table" in rh.get_data(as_text=True).lower() or "표본" in rh.get_data(as_text=True))

# ═════════════════════════════════ ④ 사용량 조정 ═════════════════════════════════
now = time.strftime("%Y-%m-%dT%H:%M:%S")
data = {"seats": [{"agent": "claude", "seat_id": "A", "usage": {"seven_day": {"pct": 95, "at": now}}},
                  {"agent": "claude", "seat_id": "B", "usage": {"seven_day": {"pct": 91, "at": now}}},
                  {"agent": "codex", "seat_id": "C", "usage": {"seven_day": {"pct": 10, "at": now}}}]}
U = CS.read_usage(data=data, pwm=None)
check("④ 잔량 읽기 — 계정 둘이면 덜 쓴 쪽 · 낮음/보통/모름", U["claude"]["state"] == "낮음" and U["claude"]["used_pct"] == 91 and U["codex"]["state"] == "보통"
      and U["gemini"]["state"] == "모름" and U["pplx"]["state"] == "모름", U)
seats = ["claude", "codex", "gemini", "pplx"]
cfg = {"claude": {"effort": "high"}}
adj, line = CS.usage_adjust({}, U, seats, cfg=cfg, env={})
check("④ 조정 순서 ① 노력 낮춤 · 머리 「사용량 때문에 낮춤: 좌석·무엇」 · 좌석 목록 그대로",
      adj and adj[0]["what"] == "노력 high→medium" and line.startswith("사용량 때문에 낮춤: Claude 노력 high→medium") and seats == ["claude", "codex", "gemini", "pplx"], (adj, line))
cfg2 = {"claude": {"effort": "low"}}
jl = {"_legal": {"repeats": 3}}
adj2, _ = CS.usage_adjust(jl, U, seats, cfg=cfg2, env={})
check("④ 조정 순서 ② 노력이 가장 낮으면 반복 줄임(3→2)", adj2[0]["what"] == "모의재판 반복 3→2" and jl["_legal"]["repeats"] == 2, adj2)
Ug = dict(U, gemini=dict(state="낮음", why="t"))
adj3, _ = CS.usage_adjust({}, Ug, ["gemini"], cfg={"gemini": {"effort": "low"}}, env={"GEMINI_API_KEY": "x"})
adj4, _ = CS.usage_adjust({}, Ug, ["gemini"], cfg={"gemini": {"effort": "low"}}, env={})
check("④ 조정 순서 ③ 같은 회사 다른 길(키 있을 때만) · 없으면 「낮출 것 없음 — 그대로 부름」",
      adj3[0]["what"] == "길 agy→api" and adj4[0]["what"].startswith("낮출 것 없음"), (adj3, adj4))
U0 = CS.read_usage(data={}, pwm=None)
adj5, line5 = CS.usage_adjust({}, U0, seats, cfg={"claude": {"effort": "high"}}, env={})
check("④ 못 읽는 좌석(모름)은 조정 없음 · 머리 없음", not adj5 and line5 == "" and all(v["state"] == "모름" for v in U0.values()), U0)
old = data["seats"][0]["usage"]["seven_day"]["at"]
data_old = {"seats": [{"agent": "claude", "usage": {"seven_day": {"pct": 99, "at": "2020-01-01T00:00:00"}}}]}
check("④ 낡은 잔량(>24시간)은 모름", CS.read_usage(data=data_old)["claude"]["state"] == "모름")
check("④ 값 칸 기본 — decision 켬 · 그 밖 끔", CS.r5o_on({"kind": "decision"}, "usage", "decision") is True
      and CS.r5o_on({"kind": "research"}, "usage", "research") is False and CS.r5o_on({"features": {"usage_aware": False}}, "usage", "decision") is False)

# ═════════════════════════════════ ⑤ 잡음 폭 · 심층 종합 ═════════════════════════════════
check("⑤ 잡음 폭 — 끔이면 채점 잡음(Codex 0.18 · Claude 0.25)",
      CS.noise_width("codex", dict(codex=0.18, claude=0.25, use_rerun=False)) == 0.18 and CS.noise_width("claude", dict(codex=0.18, claude=0.25, use_rerun=False)) == 0.25)
nc = dict(codex=0.18, claude=0.25, use_rerun=True, rerun={"codex": 0.32, "claude": 0.14})
check("⑤ 잡음 폭 — 켬이면 채점 잡음과 재실행 흔들림 중 큰 값", CS.noise_width("codex", nc) == 0.32 and CS.noise_width("claude", nc) == 0.25)
check("⑤ 같음/앞섬 — 폭 안이면 같음", CS.same_or_diff(4.2, 4.0, "codex", nc)[0] == "같음" and CS.same_or_diff(4.6, 4.0, "codex", nc)[0] == "앞섬")
check("⑤ 심층 종합 기본 노력 xhigh 불변(5J·5H)", CM.LEVEL_DEF["intensive"]["report_effort"] == "xhigh" if hasattr(CM, "LEVEL_DEF")
      else 'report_effort": "xhigh"' in rd(os.path.join(ROOT, "council_modes.py")))

# ═════════════════════════════════ ⑥ Legal ═════════════════════════════════
pt = ("원고 도하람은 피고 마도윤이 임대인 지위를 승계한 하람빌딩 1층 청솔학원 옆 점포를 빌렸다. 공인중개사 탁세린이 중개하였고, 처 마세린도 동석하였다. "
      "원고는 서울중앙지방법원에 소를 냈고 국민건강보험공단 자료와 서울특별시청 회신을 냈다. 해변한의원 원장도 증인이다.")
mt, pz = CL.pz_build(pt)
origs = [r["orig"] for r in pz.rows]
check("⑥ 가명화 — 건물·상호(하람빌딩·청솔학원·해변한의원) 가림 · 관계어 뒤 이름(처 마세린)·직업어 뒤 이름(공인중개사 탁세린) 가림",
      all(x not in mt for x in ("하람빌딩", "청솔학원", "해변한의원", "마세린", "탁세린", "도하람", "마도윤")), (mt, origs))
check("⑥ 공공기관·법원 안 망가짐(서울중앙지방법원·국민건강보험공단·서울특별시청)",
      all(x in mt for x in ("서울중앙지방법원", "국민건강보험공단", "서울특별시청")), mt)
check("⑥ 「지위를」 은 인명이 아님(8788 실측 — 지어낸 사안 L1)", "지위를" not in origs and "지위" in mt, origs)
check("⑥ 값 칸 places 끄면 건물·상호 그대로(옛 동작)", "하람빌딩" in CL.pz_build(pt, places=False)[0])
# 가명 대조 — 그 질의 글만(8788 실측: 한 Legal 질의 등록부가 다른 질의 종합을 막음)
CL.guard_register("J1", pz)
k_other = CL.guard_check("다른 질의 — 도하람 이라는 말이 우연히 들어간 글")
CL._GUARD_TL.key = "J1"
k_mine = CL.guard_check("이 질의 좌석 글 — 도하람")
CL._GUARD_TL.key = None
k_alias = CL.guard_check(f"서기 종합 — {pz.rows[0]['alias']} 와 도하람")
CL.guard_unregister("J1")
check("⑥ 가명 대조 — 다른 질의 글은 대조하지 않음 · 그 질의 좌석 호출·그 질의 가명이 든 글은 막음",
      k_other == ([], []) and k_mine[0] == ["J1"] and k_alias[0] == ["J1"], (k_other, k_mine, k_alias))
check("⑥ 등록부 비면 대조 없음(바이트 같은 동작)", not CL.GUARD and CL.guard_check("도하람") == ([], []))
# 모의재판 끝까지(가짜) → 기록 → 1심만 replay
r = client.post("/api/ask", json=dict(question=pt, kind="legal", kind_reason="회귀 5O", legal=dict(form="civil", side="원고", repeats=1, instance="appeal"),
                                      engines=seats, caller=dict(track="TEST", window="회귀")))
J = wait_done((r.get_json() or {}).get("job"))
rec = json.loads(rd(os.path.join(J["run_dir"], "work", "legal_record.json")) or "{}") if J and J.get("run_dir") else {}
check("⑥ 모의재판(가짜) 끝 · 기록 schema 2 · 항소심 있음", J and J.get("done") and not J.get("error") and rec.get("schema") == 2
      and any(x.get("app") for x in rec.get("records") or []), (J or {}).get("error"))
cap = []
t_app, _ = CL.resynth(rec, appeal=True, call=lambda p: (cap.append(p) or "## 1. 결론\n- x\n"))
t_1, _ = CL.resynth(rec, appeal=False, call=lambda p: (cap.append(p) or "## 1. 결론\n- x\n"))
check("⑥ 1심만 replay — 서기 지시문에 항소심 없음 · 항소심 판은 있음(좌석 0)", "항소심" in cap[0] and "항소심 판사" not in cap[1] and "[항소" not in cap[1], (cap[0][-300:], cap[1][-300:]))
rec1 = json.loads(json.dumps(rec))
top = [dict(x.get("roles") or {}, r=x["r"]) for x in rec1["records"]]
for x in rec1["records"]:
    x.pop("roles", None)
rec1["roles"] = top
try:
    CL.resynth(rec1, appeal=False, call=lambda p: "## 1. 결론\n- x\n")
    ok1 = True
except Exception as e:
    ok1 = repr(e)
check("⑥ schema 1 기록(반복별 roles 없음)도 머리 roles 로 다시 정리(5O 고침)", ok1 is True, ok1)
cap2 = []
CL.resynth(rec, call=lambda p: (cap2.append(p) or "x"), features={"assume_mark": False})
CL.resynth(rec, call=lambda p: (cap2.append(p) or "x"))
check("⑥ 「(모의재판 가정)」 값 칸 — 기본 켬 · 끄면 그 지시 줄 없음", "(모의재판 가정)" not in cap2[0] and "(모의재판 가정)" in cap2[1])

# ═════════════════════════════════ ⑦ 찾기 원장 꼴 ═════════════════════════════════
rows = [dict(no=1, item="갑 판결", from_label="Claude", round=1, helper_label="Perplexity", result="찾음", final="찾음", source="https://x", check="PASS"),
        dict(no=2, item="을 조문", from_label="ChatGPT", round=1, helper_label="Gemini", result="틀린 출처", final="틀린 출처", source="https://y", check="FAIL"),
        dict(no=3, item="병 통계", from_label="Gemini", round=2, helper_label="Claude", result="못 찾음", final="못 찾음", source="", check="")]
check("⑦ full = 옛 호출 바이트 같음", CK.ledger_md(rows) == CK.ledger_md(rows, style="full") == CK.ledger_md(rows, "full", 8))
cp, ct = CK.ledger_md(rows, style="compact"), CK.ledger_md(rows, style="contra")
check("⑦ compact — 찾음만 표 · 나머지 건수 1줄", "갑 판결" in cp and "을 조문" not in cp and "틀린 출처 1" in cp and "못 찾음 1" in cp, cp)
check("⑦ contra — 「출처와 값이 어긋남 — 본문에 쓰지 않음」 줄", "본문에 쓰지 않음" in ct and "#2 을 조문" in ct and "틀린 출처" not in ct.split("그 밖:")[-1], ct)
check("⑦ 원장 꼴 기본 full · _r5o_relay_style 빈 dict(옛 길)", CS.R5O_DEFAULT["relay_ledger"]["style"] == "full" and CM._r5o_relay_style({}) == {})

# ═════════════════════════════════ ⑧ 화면 ═════════════════════════════════
js_r = rd(os.path.join(ROOT, "static", "council_render.js"))
check("⑧ 결론→근거 연결(linkConcl) · 이어 묻기(followBox·/api/followup) · 늦은 답 재종합 제안 1줄",
      "function linkConcl" in js_r and "function followBox" in js_r and "/api/followup/" in js_r and "그 답까지 넣어 다시 종합" in js_r)
css_r = rd(os.path.join(ROOT, "static", "council_render.css"))
check("⑧ 좁은 화면 — 결론은 종합 답변에 한 번만 · 목차는 단추로 펼침 · 표는 한 건씩", "'종합 답변'" in js_r and "'목차'" in js_r and "@container (max-width:799px)" in css_r)
r = client.post("/api/ask", json=dict(question="회의록 이름 — 날짜 먼저? (회귀)", mode="M1", engines=seats, caller=dict(track="TEST", window="회귀")))
J0 = wait_done((r.get_json() or {}).get("job"))
rid0 = (J0 or {}).get("id")
fr = client.post(f"/api/followup/{rid0}", json=dict(question="그럼 시각도 넣나?"))
fj = fr.get_json() or {}
J1 = wait_done(fj.get("job")) if fj.get("job") else None
vp = CM.view_payload(J1["run_dir"]) if J1 and J1.get("run_dir") else {}
check("⑧ 이어 묻기 — 새 run · 앞 질문·결론 맥락 · 새 run 에 follow_of", fr.status_code == 200 and J1 and "[이어 묻기 — 앞 run" in J1.get("question", "")
      and vp.get("follow_of") == rid0, (fr.status_code, fj, vp.get("follow_of")))
check("⑧ 이어 묻기 — 없는 run · 빈 질문 = 400", client.post("/api/followup/zzzz", json=dict(question="x")).status_code == 400
      and client.post(f"/api/followup/{rid0}", json=dict(question="")).status_code == 400)

# ═════════════════════════════════ ⑨ kind 없음 바이트 같음 ═════════════════════════════════
vp0 = CM.view_payload(J0["run_dir"]) if J0 else {}
meta0 = json.loads(rd(os.path.join(J0["run_dir"], "meta.json")) or "{}") if J0 else {}
check("⑨ kind 없음 — 응답에 usage_line 없음 · meta 에 r5o 없음 · 화면 자료에 follow_of 없음",
      "usage_line" not in (r.get_json() or {}) and "r5o" not in meta0 and "follow_of" not in vp0, (list(meta0)[:40], list(vp0)))
check("⑨ _r5o_meta — r5o 없으면 빈 dict", CM._r5o_meta({}) == {} and CM._r5o_meta({"r5o": {}}) == {})
check("⑨ 기본 질의는 가중·사용량 조정 기록 없음(값 칸 기본 끔)", not (J0 or {}).get("r5o"))
s1 = m._stamp_reserve("20991231_235959", {"id": "aaaaaaaa"})
s2 = m._stamp_reserve("20991231_235959", {"id": "bbbbbbbb"})
check("⑨ 같은 초에 끝난 두 질의 — 저장 이름이 겹치지 않음(8788 실측 PermissionError) · 첫 이름은 종전 그대로",
      s1 == "20991231_235959" and s2 == "20991231_235959_bbbbbb", (s1, s2))

# ═════════════════════════════════ ⑩ 꼴 ═════════════════════════════════
nd = shutil.which("node")
if nd:
    pr = subprocess.run([nd, "--check", os.path.join(ROOT, "static", "council_render.js")], capture_output=True, text=True)
    check("⑩ council_render.js node --check", pr.returncode == 0, pr.stderr[-400:])
else:
    skip("⑩ node --check", "node 없음")
dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py",
          "council_legal.py", "council_scores.py", "council_iso.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑩ 파이썬 최상위 이름 중복 0(council_scores·council_iso 포함)", not any(dup.values()), dup)
check("⑩ 실호출 0 — 엔진 CLI 프로세스 0 · 격리 기록에 바깥 시도는 덫이 잡은 것뿐", not CLI_GUARD, CLI_GUARD)
for name, n in (() if os.environ.get("R5O_QUICK") else (("test_r5n.py", 81),)):
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(HERE, name)], capture_output=True, text=True, encoding="utf-8", timeout=7200,
                       env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME", "MULTIAI_SAVE_DIR", "MULTIAI_VAULT")})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑩ {name} {n}항 다시 PASS(격리 켬 · 안에서 r5m → … 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
