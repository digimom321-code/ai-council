# -*- coding: utf-8 -*-
"""회차 5P 회귀 — 격리 스위치 켬(MULTIAI_ISOLATE=1) · 가짜 좌석 · 실호출 0. 실행: py -3.12 -X utf8 -B tests/test_r5p.py
   (R5P_QUICK=1 이면 test_r5o 53 사슬 생략)

항목: ①모델 목록 출처 — 파일 없음·있음·깨짐 · 사라진 판 거름 · 현행 + 직전 1개 · 별칭 그대로 · 보급용(볼트 없음) 내장 표 기동 ·
      /api/model_catalog·/api/kinds 출처 1줄 · 한도 대체가 사라진 판을 거름 · Gemini 기본 고정 · 내장 표 = 화면 목록
      ②5I devil_skip_slow 값 칸(기본 끔 · features 로 켬) · 막힘 릴레이 근거 줄 「틀린 출처 증가(+5)」(끔 유지)
      ③날짜 표 — 뽑기(꼴 4가지) · 간격 셈(월·일·연 넘김 · 윤년 · 「약 n개월」 반올림 규칙) · 서기 지시문에 표 · 끄면 5O 지시문과 바이트 같음 ·
      어긋남 경고(5O L1 「약 3개월」 재현) · 머리 경고 1줄 · 종류별 켬(legal 켬 · decision 끔 · kind 없음 끔)
      ④성적표 — 시험·회차 측정 run 기본 제외 · 머리 「뺀 run n건」 · ?test=1 시험 포함 · seat_scores.jsonl 무변경
      ⑤kind 없는 질의 — 좌석·종합 지시문에 날짜 표 없음(바이트 같음) · meta 의 r5p 는 출처 줄뿐
      ⑥꼴 — node --check · 최상위 이름 중복 0 · test_r5o 53 사슬.
"""
import ast
import importlib.util
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="r5p_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
SEC = os.path.join(VAULT, "Secretary")
os.makedirs(os.path.join(SEC, "_state"))
os.makedirs(os.path.join(SEC, "config"))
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
CM, CK, CL, CS, ISO, CMOD = m.CM, m.CK, m.CL, m.CS, m.ISO, m.CMOD
import council_dates as CD          # noqa: E402

m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
THESIS = os.path.join(TMP, "Thesis_automation")
os.makedirs(THESIS)
m.CFG["claude"]["mcpdir"] = THESIS
m.law_oc_value = lambda cfg=None: "fake-oc"
AGY_DEFAULT = ["Gemini 3.1 Pro (High)"]
m._agy_default_model = lambda: AGY_DEFAULT[0]
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.2-sol"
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


def wj(p, obj, raw=None):
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(raw if raw is not None else json.dumps(obj, ensure_ascii=False))
    t = time.time() + len(RES) + 1                     # 출처 읽기는 수정 시각 캐시 — 시각을 밀어 다시 읽게
    os.utime(p, (t, t))


LATEST = {"updated": "2026-12-16T13:00:00+09:00",          # 비서 model_latest.json 실물 꼴(계열 → {model, newest_seen, at})
          "families": {k: {"model": v, "newest_seen": v, "at": "2026-12-16T13:00:00+09:00"} for k, v in (
              ("claude:opus", "claude-opus-5-5"), ("claude:fable", "claude-fable-5-2"), ("claude:sonnet", "claude-sonnet-5-5"),
              ("claude:haiku", "claude-haiku-5-5"), ("codex:sol", "gpt-6.2-sol"), ("codex:astra", "gpt-6.3-astra"))},
          "roles": {"agy": {"model": "gemini-4-neon-high", "newest_seen": "gemini-4-neon-high", "at": "2026-12-16T13:00:00+09:00"}}}
YAML = ("families:\n  codex:\n    sol: {model: gpt-6.2-sol, prev: gpt-6.1-sol}\n    astra: {model: gpt-6.3-astra, prev: gpt-6.2-astra}\n"
        "external:\n  agy: {model: gemini-4-neon-high, prev: gemini-3.8-flash-high}\n")
CAT = {"agents": {
    "claude": {"ok": True, "models": [{"id": "opus"}, {"id": "fable"}, {"id": "claude-opus-5-5"}, {"id": "claude-opus-5"},
                                      {"id": "claude-opus-4-8"}, {"id": "claude-fable-5-2"}, {"id": "claude-fable-5-1"}, {"id": "claude-fable-5"}]},
    "codex": {"ok": True, "models": [{"id": "gpt-6.3-astra"}, {"id": "gpt-6.2-astra"}, {"id": "gpt-6-astra"}, {"id": "gpt-6.2-sol"},
                                     {"id": "gpt-6.1-sol"}, {"id": "gpt-6-sol"}]},
    "agy": {"ok": True, "models": [{"id": "gemini-4-neon", "efforts": ["high", "low"], "join": True},
                                   {"id": "gemini-4-carbon", "efforts": ["high"], "join": True}, {"id": "claude-opus-5-5-high"}]}}}

# ═════════════════════════════════ ① 모델 목록 출처 ═════════════════════════════════
s0 = CMOD.source(VAULT)
check("① 출처 파일 둘 다 없음 → 앱 내장 표 · 못 읽음 사유 1줄", s0["src"] == "builtin" and "앱 내장 표" in s0["line"] and "없음" in s0["line"], s0["line"])
wj(os.path.join(SEC, "_state", "model_latest.json"), LATEST)
s1 = CMOD.source(VAULT)
check("① model_latest.json 있음 → 첫 출처 = 비서 model_latest · 계열 현행", s1["src"] == "latest" and s1["families"]["codex:sol"] == "gpt-6.2-sol"
      and s1["families"]["agy"] == "gemini-4-neon-high" and "model_latest.json(2026-12-16 13:00)" in s1["line"], s1)
with open(os.path.join(SEC, "config", "models.yaml"), "w", encoding="utf-8") as fh:
    fh.write(YAML)
wj(os.path.join(SEC, "_state", "model_latest.json"), None, raw="{ 깨진 json")
s2 = CMOD.source(VAULT)
check("① model_latest 깨짐 → models.yaml 로 넘어감 · 「깨짐」 사유 · 직전 판도 읽음", s2["src"] == "yaml" and "깨짐" in s2["line"]
      and s2["prev"].get("codex:sol") == "gpt-6.1-sol" and s2["prev"].get("agy") == "gemini-3.8-flash-high", s2)
os.utime(os.path.join(SEC, "config", "models.yaml"), (time.time() + 99, time.time() + 99))
with open(os.path.join(SEC, "config", "models.yaml"), "w", encoding="utf-8") as fh:
    fh.write("families: [깨짐\n")
os.utime(os.path.join(SEC, "config", "models.yaml"), (time.time() + 199, time.time() + 199))
s3 = CMOD.source(VAULT)
check("① 둘 다 깨짐 → 내장 표(멈추지 않음)", s3["src"] == "builtin" and s3["families"]["codex:sol"] == CMOD.BUILTIN_LATEST["codex:sol"], s3["line"])
with open(os.path.join(SEC, "config", "models.yaml"), "w", encoding="utf-8") as fh:
    fh.write(YAML)
os.utime(os.path.join(SEC, "config", "models.yaml"), (time.time() + 299, time.time() + 299))
wj(os.path.join(SEC, "_state", "model_latest.json"), LATEST)
src = CMOD.source(VAULT)
keep, drop = CMOD.prune("codex", [x["id"] for x in CAT["agents"]["codex"]["models"]], src)
check("① 정리 — 계열마다 현행 + 직전 1개 · 사라진 판(gpt-6-sol·gpt-6-astra) 뺌", keep == ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol"]
      and set(drop) == {"gpt-6-astra", "gpt-6-sol"}, (keep, drop))
kc, dc = CMOD.prune("claude", [x["id"] for x in CAT["agents"]["claude"]["models"]], src)
check("① 정리 — 별칭(opus·fable) 그대로 · 같은 계열 3판째부터 뺌", kc[:2] == ["opus", "fable"] and "claude-opus-4-8" in dc and "claude-fable-5" in dc
      and "claude-fable-5-1" in kc and "claude-opus-5" in kc, (kc, dc))
k0, _ = CMOD.prune("codex", ["gpt-6.2-sol", "gpt-6.1-sol", "gpt-6-sol"], src, keep_prev=0)
check("① keep_prev 값 칸 — 0 이면 현행만", k0 == ["gpt-6.2-sol"], k0)
pc, tab = CMOD.pruned_catalog(CAT, src)
check("① 목록 정리본 — 원본 무수정 · agy 비Gemini 줄 유지 · 정리 표",
      len(CAT["agents"]["codex"]["models"]) == 6 and any(x["id"] == "claude-opus-5-5-high" for x in pc["agents"]["agy"]["models"])
      and tab["codex"]["dropped"] == ["gpt-6-astra", "gpt-6-sol"], tab)
fb, gone = CMOD.agy_fallback(VAULT, CAT, "gemini-4-neon-high")
check("① 한도 대체 — 출처의 직전 판이 지금 agy 목록에 없으면 거름(사라진 gemini-3.8-flash-high)", fb == () and gone == ["gemini-3.8-flash-high"], (fb, gone))
fb2, _ = CMOD.agy_fallback(VAULT, CAT, "gemini-4-neon-low")
check("① 한도 대체 — 방금 시도한 판이 아니면 현행 판이 후보", fb2 == ("gemini-4-neon-high",), fb2)
check("① 옛 상수 AGY_QUOTA_FALLBACK 없음(출처에서 읽음)", not hasattr(m, "AGY_QUOTA_FALLBACK"))
pinD, _ = CMOD.gemini_pin(VAULT, CAT, "Gemini 3.1 Pro (High)")
check("① Gemini 기본 고정 — 기본 끔(6③ 측정 PENDING · 5O 동작 그대로)", pinD == "", pinD)
pin, why = CMOD.gemini_pin(VAULT, CAT, "Gemini 3.1 Pro (High)", job={"features": {"gemini_pin": True}})
check("① Gemini 기본 고정 — 켜면 agy 기본이 목록에 없는 판일 때 출처 현행 명시", pin == "gemini-4-neon-high" and "목록에 없음" in why, (pin, why))
pin2, _ = CMOD.gemini_pin(VAULT, CAT, "Gemini 3.1 Pro (High)", job={"features": {"gemini_pin": False}})
check("① Gemini 기본 고정 — features.gemini_pin=false 면 그대로(값 칸)", pin2 == "", pin2)
pin3, _ = CMOD.gemini_pin(VAULT, None, "Gemini 3.1 Pro (High)", job={"features": {"gemini_pin": True}})
check("① Gemini 기본 고정 — agy 목록을 모르면 고정 안 함(추정 금지)", pin3 == "", pin3)
empty = os.path.join(TMP, "NoVault")
os.makedirs(empty)
sb = CMOD.source("")
vb, sbv, tb = CMOD.views(None, empty)
check("① 보급용(볼트 없음) — 내장 표로 기동 · 화면 목록 = 내장 현행", sb["src"] == "builtin" and "볼트 없음" in sb["line"]
      and [i for i, _ in vb["codex"]["latest"]][:2] == ["gpt-6.3-astra", "gpt-6.2-sol"] and sbv["src"] == "builtin", (sb["line"], vb["codex"]["latest"]))
check("① 내장 표 — 계열마다 현행 + 직전 1개뿐(사라진 판 0)", all(not CMOD.prune(s, list(CMOD.BUILTIN[s]), CMOD.source(""))[1] for s in ("claude", "codex", "gemini")),
      {s: CMOD.prune(s, list(CMOD.BUILTIN[s]), CMOD.source(""))[1] for s in ("claude", "codex", "gemini")})
check("① council_modes.BUILTIN = council_models.BUILTIN(한 곳)", CM.BUILTIN is CMOD.BUILTIN)
page = m.app.test_client().get("/").get_data(as_text=True)
check("① 화면 내장 목록(JS) = 내장 표 — 옛 판(gpt-6-astra·gemini-3.8·claude-fable-5-1 해석) 없음",
      "'gpt-6.3-astra'" in page and "'gpt-6-astra'" not in page and "gemini-3.8-flash" not in page and "fable:'claude-fable-5-2'" in page)
client = m.app.test_client()
os.makedirs(os.path.dirname(m.catalog_path()), exist_ok=True)
wj(m.catalog_path(), CAT)
rc = client.get("/api/model_catalog").get_json() or {}
check("① /api/model_catalog — 출처 1줄(model_src) · 정리 표(pruned) · 옛 칸 그대로",
      "모델 출처: 비서 model_latest.json" in (rc.get("model_src") or "") and (rc.get("pruned") or {}).get("codex", {}).get("dropped") == ["gpt-6-astra", "gpt-6-sol"]
      and "view" in rc, {k: rc.get(k) for k in ("model_src", "pruned")})
rk = client.get("/api/kinds").get_json() or {}
check("① /api/kinds — 출처 1줄", "모델 출처:" in (rk.get("model_src") or ""), rk.get("model_src"))

# ═════════════════════════════════ ② 5I · 막힘 릴레이 값 칸 ═════════════════════════════════
check("② devil_skip_slow — 기본 끔 · features 로 켬(값 칸)", not CM.r5i_on({}, "devil_skip_slow")
      and CM.r5i_on({"features": {"devil_skip_slow": True}}, "devil_skip_slow"))
ky = rd(os.path.join(ROOT, "kinds.yaml"))
check("② 막힘 릴레이 — 끔 유지 · 근거 줄 「틀린 출처 증가(+5)」", "relay: false" in ky and "틀린 출처 증가(+5)" in ky)

# ═════════════════════════════════ ③ 날짜 표 ═════════════════════════════════
ex = CD.extract("계약은 2023년 12월 1일, 해지는 2024.6.3. 연체는 2021. 4.~6. 사이, 매수 2022. 7. 1.")
check("③ 뽑기 — 「2023년 12월 1일」·「2024.6.3」·「2021. 4.~6.」(범위 두 달)·「2022. 7. 1.」", [CD.fmt(x) for x in ex] ==
      ["2023. 12. 1.", "2024. 6. 3.", "2021. 4.", "2021. 6.", "2022. 7. 1."], [CD.fmt(x) for x in ex])
D = lambda y, mo, d=None: dict(y=y, m=mo, d=d)     # noqa: E731
g1 = CD.gap(D(2023, 12, 1), D(2024, 6))
check("③ 간격 — 월까지만 = 달 차(연 넘김) 「약 6개월」", g1["months"] == 6 and g1["approx"] and CD.gap_text(g1) == "약 6개월", g1)
g2 = CD.gap(D(2024, 2, 28), D(2024, 3, 1))
g3 = CD.gap(D(2023, 2, 28), D(2023, 3, 1))
check("③ 간격 — 윤년(2024-02-28→03-01 = 2일 · 2023 = 1일)", g2["days"] == 2 and g3["days"] == 1 and CD.gap_text(g2) == "2일", (g2, g3))
g4 = CD.gap(D(2023, 11, 15), D(2024, 2, 14))
check("③ 간격 — 일이 모자라면 달 1 뺌 · 나머지 일 · 연 넘김(2023-11-15→2024-02-14 = 2개월 30일 · 91일 · 약 3개월)",
      g4["months"] == 2 and g4["rem_days"] == 30 and g4["days"] == 91 and g4["about_months"] == 3 and CD.gap_text(g4) == "2개월 30일(91일 · 약 3개월)", g4)
g5, g6 = CD.gap(D(2023, 1, 1), D(2023, 2, 15)), CD.gap(D(2023, 1, 1), D(2023, 2, 16))
check("③ 「약 n개월」 반올림 규칙 고정 — 날수 ÷ 30.4375 사사오입(45일 → 1 · 46일 → 2)", g5["about_months"] == 1 and g6["about_months"] == 2, (g5, g6))
g7 = CD.gap(D(2022, 7, 1), D(2023, 12, 1))
check("③ 간격 — 1년 넘으면 「n년 m개월」", CD.gap_text(g7) == "1년 5개월(518일 · 약 17개월)", CD.gap_text(g7))
g8 = CD.gap(D(2023, 3, 31), D(2023, 4, 30))
check("③ 간격 — 달 끝(3-31→4-30 = 30일 · 0개월)", g8["months"] == 0 and g8["days"] == 30 and CD.gap_text(g8) == "30일", g8)
L1Q = ("원고 도하람은 2019. 3. 2.부터 부산 수영구의 한 상가 1층에서 식당을 운영하였다. 원고의 연체는 2021. 4.~6. 사이 두 달분이었고 곧 갚았다. "
       "피고 마도윤은 2022. 7. 1. 건물을 매수해 임대인 지위를 승계하였다. 원고는 임대차 종료 3개월 전인 2023. 12. 1. 신규임차인 후보를 주선하였는데, "
       "피고는 「건물을 재건축할 계획」이라며 거절하였다. 그러나 피고는 2024. 6. 다른 사람에게 같은 점포를 카페로 임대하였다.")
rows, md = CD.table(L1Q)
check("③ 날짜 표 — 날짜 순 6행 · 「간격은 이 표 값만」 1줄", len(rows) == 6 and rows[-1]["gap"] == "약 6개월" and "이 표의 값만 쓴다" in md, md)
check("③ 날짜 1개 이하 = 표 없음(빈 글)", CD.table("2023. 1. 1. 계약")[1] == "" and CD.table("날짜 없음")[1] == "")
bad = "거절 약 3개월 뒤 같은 점포를 카페로 임대한 사실은 고지와 모순되는 정황이다."
good = "거절 약 6개월 뒤 같은 점포를 카페로 임대한 사실은 고지와 모순되는 정황이다."
check("③ 어긋남 검사 — 5O L1 서기 「약 3개월 뒤」 = 1곳 · 「약 6개월 뒤」 = 0", len(CD.issues(bad, L1Q)) == 1 and CD.issues(good, L1Q) == [],
      (CD.issues(bad, L1Q), CD.issues(good, L1Q)))
check("③ 어긋남 검사 — 서안이 같은 말로 적은 기간(「종료 3개월 전」)·기간 이름(「5년 임대차」)·종료 기준 셈은 경고 안 함",
      CD.issues("임대차 종료 3개월 전 주선했다. 5년 임대차였다. 종료 약 3개월 뒤 카페로 임대했다.", L1Q) == [])
check("③ 켬 판단 — legal 켬 · decision 끔 · kind 없음 끔 · features 가 이김",
      CD.on({"_legal": {"form": "civil"}}) and not CD.on({"kind_used": "decision", "question": L1Q}) and not CD.on({"question": L1Q})
      and CD.on({"question": L1Q, "features": {"date_table": True}}) and not CD.on({"_legal": {}, "features": {"date_table": False}}))
cap = []
rec = {"form": "civil", "side": "P", "issues": ["손해배상"], "records": [
    {"r": 1, "roles": {"P": "claude", "D": "codex", "judges": ["gemini"]}, "briefs": {}, "judgments": [
        {"seat": "gemini", "temper": "엄격", "concl": "P", "text": "## 이유\n이유.\n\n결론: 원고 승"}]}], "cache": {}}
fake = lambda p: (cap.append(p) or (True, "## 1. 결론\n- 거절 약 3개월 뒤 카페 임대를 앞세운다.\n"))     # noqa: E731
syn_on, _ = CL.resynth(rec, call=fake, question=L1Q)
syn_off, _ = CL.resynth(rec, call=fake, question=L1Q, features={"date_table": False})
syn_old, _ = CL.resynth(rec, call=fake)
check("③ 서기 지시문 — 켬 = 날짜 표 + 「이 표 값만」 · 끔 = 서안 없는 5O 지시문과 바이트 같음",
      "[날짜 표 —" in cap[0] and "이 표의 값만 쓴다" in cap[0] and cap[1] == cap[2] and "[날짜 표" not in cap[1], [len(x) for x in cap])
jb = {"_legal": {"form": "civil"}, "question": L1Q}
CD.check(jb, "## 1. 결론\n- 거절 약 3개월 뒤 카페 임대를 앞세운다.\n")
check("③ 결과 검사 — job.r5p.date_check 1곳 · 머리 경고 1줄(result_head_lines)",
      jb["r5p"]["date_check"]["n"] == 1 and any(x.startswith("⚠ 날짜 간격 1곳") for x in CM.result_head_lines(jb)), jb.get("r5p"))
jn = {"question": L1Q}
check("③ kind 없음 — 검사 안 함 · 머리 줄 그대로", CD.check(jn, bad) is None and "r5p" not in jn and not any("날짜 간격" in x for x in CM.result_head_lines(jn)))
check("③ 종합 지시문 블록 — legal 켬은 표 · kind 없음은 빈 글", "[날짜 표" in CM._r5p_date({"_legal": {"form": "civil"}, "question": L1Q}) and CM._r5p_date({"question": L1Q}) == "")

# ═════════════════════════════════ ④ 성적표 — 시험 run 제외 ═════════════════════════════════
runs = CM.runs_root(m.CFG)
os.makedirs(runs, exist_ok=True)
for rid, caller in (("aaaaaaaaaa", {"track": "TEST", "round": "5O", "window": "5O 2-2 가중 끔"}),
                    ("bbbbbbbbbb", {"track": "SPORTS-1", "round": "UREV-2", "window": "스포츠분쟁·본문작성"}),
                    ("cccccccccc", {"track": "5K", "round": "5K", "window": "합의부 회차 5K · STEP 5-4 실호출"}),
                    ("dddddddddd", {"track": "VOX-1", "window": "합의부 회차 5L · 측정 · D_1"})):
    d = os.path.join(runs, f"20991231_120000_{rid}")
    os.makedirs(d, exist_ok=True)
    wj(os.path.join(d, "meta.json"), {"run_id": rid, "mode": "M2", "kind": "decision", "caller": caller,
                                       "seats": {"claude": {"status": "PASS", "sec": 10}, "codex": {"status": "PASS", "sec": 12}}})
ss = os.path.join(os.path.dirname(runs), "seat_scores.jsonl")
with open(ss, "w", encoding="utf-8") as fh:
    fh.write('{"run_id": "aaaaaaaaaa", "seat": "claude"}\n')
ss0 = rd(ss)
st = {}
md0, rs0 = CS.report_md(runs, include_test=None, stats=st)
st1 = {}
md1, rs1 = CS.report_md(runs, include_test=True, stats=st1)
check("④ 시험·회차 측정 run 기본 제외(TEST · 5K · 「합의부 회차 5L · 측정」) · 실제 run 만 셈", st["excluded"] == 3 and st["included"] == 1
      and sum(r["n"] for r in rs0) == 2 and sum(r["n"] for r in rs1) == 8, (st, st1))
sc = CS.scorecard(write=False, cfg=m.CFG)
check("④ 표 머리 「뺀 run 3건」 1줄", sc["md"].splitlines()[2].startswith("> 뺀 run 3건") and sc["excluded"] == 3, sc["md"][:300])
ja = client.get("/api/seats?write=0").get_json() or {}
jt = client.get("/api/seats?write=0&test=1").get_json() or {}
hp = client.get("/seats").get_data(as_text=True)
check("④ /api/seats 기본 제외 · ?test=1 시험 포함 · /seats 머리 줄", ja.get("excluded") == 3 and jt.get("include_test") is True and jt.get("excluded") == 0
      and "뺀 run 3건" in hp, (ja.get("excluded_line"), jt.get("excluded_line")))
check("④ seat_scores.jsonl 그대로(덧붙이기 원장 무수정)", rd(ss) == ss0)
check("④ 값 칸 r5p.scorecard.include_test 기본 거짓", CS.r5p_score_conf().get("include_test") is False)

# ═════════════════════════════════ ④-2 Perplexity 「가입 요청」 답 = 실패(12-16 실측 침묵 실패) ═════════════════════════════════
import io                     # noqa: E402
_uo = m.urllib.request.urlopen     # 격리 그물을 잠시 가짜 응답으로 바꿔 몸통(__wrapped__)만 부른다 — 바깥 호출 0
_env_keep = {k: os.environ.get(k) for k in ("PPLX_BASE_URL", "PPLX_API_KEY")}
os.environ["PPLX_BASE_URL"] = "http://pplx.invalid/v1"
os.environ["PPLX_API_KEY"] = "fake"
PPLX_REPLY = ["가입한 뒤 요청을 다시 보내주세요."]
m.urllib.request.urlopen = lambda req, timeout=None: io.BytesIO(json.dumps({"choices": [{"message": {"content": PPLX_REPLY[0]}}]}).encode("utf-8"))
try:
    okp, txp = m._ask_pplx_body.__wrapped__("질문", 5, {"model": "perplexity-sonar"})
    PPLX_REPLY[0] = "본문에 「가입한 뒤 요청을 다시 보내주세요」라는 문장을 인용하며 긴 답을 한다. " * 10
    okq, _ = m._ask_pplx_body.__wrapped__("질문", 5, {"model": "perplexity-sonar"})
finally:
    m.urllib.request.urlopen = _uo
    for k, v in _env_keep.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
check("④-2 Perplexity 가 「가입한 뒤 요청을 다시 보내주세요」만 주면 실패 + 재로그인 안내(좌석 PASS 로 세지 않음) · 긴 답 속 인용은 그대로 성공",
      okp is False and txp.startswith("[재로그인 필요]") and okq is True, (okp, txp[:80], okq))
check("④-2 「재로그인 필요」 = 좌석 전환·실패 분류 정규식(SWITCH_RE)에 걸림", bool(m.SWITCH_RE.search(txp)), txp[:80])

# ═════════════════════════════════ ⑤ kind 없는 질의 — 바이트 같음 ═════════════════════════════════
SYN = []


def fake_seat(key):
    def fn(q, t, c=None):
        SYN.append((key, q))
        return True, "## 1. 결론\n- 갑안(가짜).\n"
    return fn


for k in ("claude", "codex", "gemini"):
    m.ENGINE_DEFS[k]["fn"] = CL.guard_fn(fake_seat(k), k)
m._ask_pplx_body = fake_seat("pplx")
m.ask_claude = CL.guard_fn(lambda q, t, c=None: (SYN.append(("report", q)) or (True, "## 1. 결론\n- 거절 약 3개월 뒤(가짜).\n")), "claude")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_statutes = lambda items, oc, cache=None, timeout=25: items
r = client.post("/api/ask", json=dict(question=L1Q, engines=["claude", "codex", "pplx"], mode="M1", verify=False))
jid = (r.get_json() or {}).get("job")
t0 = time.time()
while time.time() - t0 < 240 and not (m.JOBS.get(jid) or {}).get("done"):
    time.sleep(0.1)
J = m.JOBS.get(jid) or {}
meta = json.loads(rd(os.path.join(J.get("run_dir") or TMP, "meta.json")) or "{}")
check("⑤ kind 없음 — 좌석·종합 지시문에 날짜 표 없음 · 날짜 검사 없음", J.get("done") and SYN and not any("[날짜 표" in q for _, q in SYN)
      and "date_check" not in (J.get("r5p") or {}), (J.get("done"), len(SYN), J.get("r5p")))
check("⑤ kind 없음 — meta r5p = 모델 출처 줄뿐(날짜 표·검사 칸 없음)", set((meta.get("r5p") or {})) <= {"model_src", "gemini_pin"}
      and "모델 출처:" in ((meta.get("r5p") or {}).get("model_src") or {}).get("line", ""), meta.get("r5p"))
fin = rd(os.path.join(J.get("run_dir") or TMP, "final.md"))
check("⑤ kind 없음 — 결과 머리에 날짜 경고 없음", "날짜 간격" not in fin, fin[:400])

# 8788 실측 결함(5P 6③) — features 이름 목록에 gemini_pin·date_table 이 없어 「끔」이 버려졌다
jobs_pin = {}
for tag, feats in (("기본", {"gemini_pin": True}), ("끔", {"gemini_pin": False, "date_table": True})):
    body = dict(question="짧은 질의", engines=["gemini", "pplx"], mode="M1", verify=False)
    if feats is not None:
        body["features"] = feats
    rj = client.post("/api/ask", json=body).get_json() or {}
    t0 = time.time()
    while time.time() - t0 < 120 and not (m.JOBS.get(rj.get("job")) or {}).get("done"):
        time.sleep(0.1)
    jobs_pin[tag] = m.JOBS.get(rj.get("job")) or {}
gp0 = (jobs_pin["기본"].get("r5p") or {}).get("gemini_pin", "")
gp1 = (jobs_pin["끔"].get("r5p") or {}).get("gemini_pin", "")
check("⑤ features.gemini_pin — true = 출처 현행 명시 · false = 고정 안 함(이름 목록에 있어 버려지지 않음) · date_table 도 받음",
      "gemini-4-neon-high" in gp0 and "gemini-4-neon-high" in (jobs_pin["기본"].get("settings") or {}).get("gemini", "")
      and not gp1 and "gemini-4-neon-high" not in (jobs_pin["끔"].get("settings") or {}).get("gemini", "")
      and (jobs_pin["끔"].get("features") or {}).get("date_table") is True,
      (gp0, gp1, (jobs_pin["끔"].get("settings") or {}).get("gemini"), jobs_pin["끔"].get("features")))

# ═════════════════════════════════ ⑥ 꼴 ═════════════════════════════════
nd = shutil.which("node")
if nd:
    pr = subprocess.run([nd, "--check", os.path.join(ROOT, "static", "council_render.js")], capture_output=True, text=True)
    check("⑥ council_render.js node --check", pr.returncode == 0, pr.stderr[-400:])
else:
    skip("⑥ node --check", "node 없음")
dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py",
          "council_legal.py", "council_scores.py", "council_iso.py", "council_models.py", "council_dates.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑥ 파이썬 최상위 이름 중복 0(council_models·council_dates 포함)", not any(dup.values()), dup)
for name, n in (() if os.environ.get("R5P_QUICK") else (("test_r5o.py", 53),)):
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(HERE, name)], capture_output=True, text=True, encoding="utf-8", timeout=9000,
                       env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME", "MULTIAI_SAVE_DIR", "MULTIAI_VAULT")})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑥ {name} {n}항 다시 PASS(격리 켬 · 안에서 r5n → … 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
