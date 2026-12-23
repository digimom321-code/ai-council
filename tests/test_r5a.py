# -*- coding: utf-8 -*-
"""회차 5A 회귀 — 가짜 CLI · 실호출 0. 실행: python tests/test_r5a.py  (실패 0 이면 rc 0)

항목: Codex 인자 조립 3경우 + 재시도 · 모델 목록 유무 2경우 · sol 풀기 · Drive 복사 성공/실패 ·
      /api/engines 키 이름 비노출 · config 이행(옛 저장값 → 새 칸 기본) · 배지.
앱 파일·설정·answers 는 건드리지 않는다(임시 폴더에서만 쓴다).
"""
import importlib.util
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5a_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
for k in ("PPLX_BASE_URL", "PPLX_API_KEY"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
# 시험 기준 설정 — 실제 config.json 값에 흔들리지 않게 기본값에서 시작
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
m.CFG["claude"]["mcpdir"] = os.path.join(TMP, "Thesis_automation")

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


CATALOG = {"at": "2026-11-12T11:48:42+09:00", "agents": {
    "claude": {"ok": True, "at": "2026-11-12T11:48", "models": [
        {"id": "opus", "label": "opus", "alias": True, "target": "claude-opus-5-5"}]},
    "codex": {"ok": False, "at": "2026-11-10T08:18", "models": [
        {"id": "gpt-6-astra"}, {"id": "gpt-6-sol"}, {"id": "gpt-6.1-sol"}, {"id": "gpt-5.6-sol"},
        {"id": "gpt-6.1-terra"}, {"id": "gpt-6.10-solar"}]},
    "agy": {"ok": True, "at": "2026-11-12T11:48", "models": [
        {"id": "gemini-4-argon", "efforts": ["low", "high"], "join": True},
        {"id": "claude-opus-5-5", "efforts": ["high"], "join": True}]}}}
CAT_PATH = os.path.join(VAULT, "Secretary", "_state", "model_catalog.json")


def write_catalog(d=CATALOG):
    with open(CAT_PATH, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    m._CATALOG_CACHE.update(path=None, mtime=None, data=None)


def drop_catalog():
    if os.path.exists(CAT_PATH):
        os.remove(CAT_PATH)
    m._CATALOG_CACHE.update(path=None, mtime=None, data=None)


# ── 가짜 CLI: run_cli 를 바꿔 argv 만 거둔다 ─────────────────────────
CALLS = []
SCRIPT = []          # 차례로 돌려줄 (rc, out, err)


def fake_run_cli(argv, question, timeout, env=None, stdin_dash=False, long_mode="stdin", cwd=None,
                 detail=False, on_line=None):
    CALLS.append(list(argv))
    rc, o, e = SCRIPT.pop(0) if SCRIPT else (0, "", "")
    return (rc, o, e, "") if detail else (rc == 0, o)


m.run_cli = fake_run_cli
OK_EVENTS = "\n".join(json.dumps(x) for x in [
    {"type": "item.completed", "item": {"type": "agent_message", "text": "5"}},
    {"type": "turn.completed", "usage": {}}])


def codex_args(cfg_over, script=None):
    CALLS.clear()
    SCRIPT[:] = list(script or [(0, OK_EVENTS, "")])
    c = dict(m.CFG["codex"])
    c.update(cfg_over)
    m.ask_codex("2+3은?", 30, c)
    return [list(a) for a in CALLS]


def has_seq(a, *seq):
    return any(a[i:i + len(seq)] == list(seq) for i in range(len(a)))


# 1) sol 풀기
write_catalog()
check("sol 풀기 = 판번 최신(gpt-6.1-sol)", m.codex_sol_latest() == "gpt-6.1-sol", m.codex_sol_latest())
check("sol 풀기 — 목록 인자로도", m.codex_sol_latest(catalog={"agents": {"codex": {"models": [
    {"id": "gpt-5.6-sol"}, {"id": "gpt-7-sol"}, {"id": "gpt-6.9-sol"}]}}}) == "gpt-7-sol")
check("sol 풀기 — sol 없으면 빈 값", m.codex_sol_latest(catalog={"agents": {"codex": {"models": [
    {"id": "gpt-6-astra"}]}}}) == "")

# 2) Codex 인자 조립 3경우
a = codex_args({"model": "", "perm": ""})[0]
check("Codex ① 질문만(작업 폴더 없음) = read-only", has_seq(a, "--sandbox", "read-only"), " ".join(a))
check("Codex ① 빈 모델 → -m sol 최신 명시", has_seq(a, "-m", "gpt-6.1-sol"), " ".join(a))
check("Codex ① --skip-git-repo-check", "--skip-git-repo-check" in a)
check("Codex ① --full-auto 없음", "--full-auto" not in a)
wsd = os.path.join(TMP, "ws1")
os.makedirs(wsd)
# 회차 5C(사용자 결정 A ⓐ) — 쓰기는 「파일 생성 허용」(_ws_write)이 켜졌을 때만. 허용 끔 쪽은 test_r5c 가 본다.
a = codex_args({"model": "gpt-6-sol", "perm": "", "_ws": wsd, "_ws_write": "1"})[0]
check("Codex ② 작업 폴더 = workspace-write(결정 12)", has_seq(a, "--sandbox", "workspace-write"), " ".join(a))
check("Codex ② 사용자가 고른 모델 그대로", has_seq(a, "-m", "gpt-6-sol") and "gpt-6.1-sol" not in a, " ".join(a))
a = codex_args({"model": "", "perm": "all", "_ws": wsd, "_ws_write": "1"})[0]     # 회차 5C — ⚙ 권한 칸은 허용 켬일 때만
check("Codex ③ 전체 해제", "--dangerously-bypass-approvals-and-sandbox" in a and "read-only" not in a, " ".join(a))
# 재시도(옵션 미지원) — --skip-git-repo-check · 권한 유지
calls = codex_args({"model": "", "perm": ""},
                   [(2, "", "error: unexpected argument '--json' found"), (0, "5", "")])
check("Codex 재시도 2회 호출", len(calls) == 2, str(calls))
if len(calls) == 2:
    check("Codex 재시도 — --skip-git-repo-check 유지", "--skip-git-repo-check" in calls[1], " ".join(calls[1]))
    check("Codex 재시도 — read-only 유지 · --full-auto 없음",
          has_seq(calls[1], "--sandbox", "read-only") and "--full-auto" not in calls[1], " ".join(calls[1]))
# 목록 없음 → -m 없음 + 배지
drop_catalog()
a = codex_args({"model": "", "perm": ""})[0]
check("Codex 목록 없음 → -m 없이(config.toml)", "-m" not in a, " ".join(a))
check("배지 — 기본 모델(목록 없음)", "기본 모델(목록 없음)" in m.settings_badge("codex", {"model": ""}))

# 3) 모델 목록 유무 2경우(/api/model_catalog)
cl = m.app.test_client()
d = cl.get("/api/model_catalog").get_json()
check("모델 목록 없음 → ok=False · 내장 목록 사유", d.get("ok") is False and "내장" in (d.get("msg") or ""), str(d))
write_catalog()
d = cl.get("/api/model_catalog").get_json()
ids = [x["id"] for x in d["agents"]["agy"]["models"]]
check("모델 목록 있음 → ok · codex_default", d.get("ok") and d.get("codex_default") == "gpt-6.1-sol", str(d)[:200])
check("agy join → id-노력 펼침", "gemini-4-argon-high" in ids, str(ids))
check("codex 갱신 실패 표시", "갱신 실패" in d["agents"]["codex"]["state"], d["agents"]["codex"]["state"])
m.CFG["catalog"]["path"] = "off"
d = cl.get("/api/model_catalog").get_json()
check("catalog.path=off → 내장 목록", d.get("ok") is False, str(d))
m.CFG["catalog"]["path"] = ""

# 4) Drive 복사 성공/실패
src = os.environ["MULTIAI_SAVE_DIR"]
os.makedirs(src, exist_ok=True)
for n in ("final_20261112_000001.md", "internal_20261112_000001.md"):
    with open(os.path.join(src, n), "w", encoding="utf-8") as fh:
        fh.write("# 시험\n")
n, note = m.mirror_files(["final_20261112_000001.md", "internal_20261112_000001.md", "final_없음.md"])
dst = os.path.join(VAULT, "_state", "council", "answers")
check("Drive 복사 성공 2건", n == 2 and os.path.isfile(os.path.join(dst, "internal_20261112_000001.md")), note)
check("Drive 복사 — .tmp 잔재 0", not [x for x in os.listdir(dst) if x.endswith(".tmp")])
blocker = os.path.join(TMP, "blocker")
with open(blocker, "w") as fh:
    fh.write("x")
m.CFG["save"]["mirror"] = os.path.join(blocker, "sub")     # 파일 아래 폴더 = 만들 수 없다
try:
    n, note = m.mirror_files(["final_20261112_000001.md"])
    check("Drive 복사 실패 → 예외 없이 알림", n == 0 and "실패" in note, note)
except Exception as e:
    check("Drive 복사 실패 → 예외 없이 알림", False, repr(e))
m.CFG["save"]["mirror"] = "off"
check("save.mirror=off → 끔", m.mirror_files(["final_20261112_000001.md"])[0] == 0)
m.CFG["save"]["mirror"] = ""
os.environ["MULTIAI_VAULT"] = os.path.join(TMP, "없는볼트")
n, note = m.mirror_files(["final_20261112_000001.md"])
check("볼트 없는 기기 → 건너뜀 · 폴더를 만들지 않음",
      n == 0 and "볼트 폴더 없음" in note and not os.path.exists(os.path.join(TMP, "없는볼트")), note)
os.environ["MULTIAI_VAULT"] = VAULT
# _finish 경로 — 실패해도 질의 완료 표시
m.CFG["save"]["mirror"] = os.path.join(blocker, "sub")
job = dict(id="t1", question="q", engines=[], verify=False, stopped=False, noanswer=False, settings={}, results={},
           verify_output="", stages=[], cfg={}, file="", done=False)
try:
    m._finish(job)
    check("_finish — Drive 실패여도 done", job.get("done") and "실패" in (job.get("mirror") or ""), job.get("mirror"))
except Exception as e:
    check("_finish — Drive 실패여도 done", False, repr(e))
m.CFG["save"]["mirror"] = ""

# 5) /api/engines 키 이름 비노출 · 허용 목록
envdir = m.CFG["claude"]["mcpdir"]
os.makedirs(envdir, exist_ok=True)
with open(os.path.join(envdir, ".env"), "w", encoding="utf-8") as fh:
    fh.write("ZZ_SECRET_NAME_TEST=1\nLAW_OC=test\nANOTHER_TEST_KEY=2\n")
d = cl.get("/api/engines").get_json()
blob = json.dumps(d, ensure_ascii=False)
check("/api/engines — env_keys 이름 목록 없음", "env_keys" not in d and d.get("env_keys_n") == 1, str(d.get("env_keys_n")))
check("/api/engines — 키 이름 문자열 비노출", "ZZ_SECRET_NAME_TEST" not in blob and "ANOTHER_TEST_KEY" not in blob)
check("엔진 CLI 환경 = 허용 목록만", set(m.EXTRA_ENV) == {"LAW_OC"}, str(sorted(m.EXTRA_ENV)))

# 6) config 이행 — 옛 저장값(9-07 판 꼴)
with open(m.CONFIG_PATH, "w", encoding="utf-8") as fh:
    json.dump({"claude": {"model": "opus", "effort": "high", "tools": "research", "mcpdir": envdir},
               "codex": {"model": "", "effort": "", "perm": ""},
               "gemini": {"backend": "agy", "model": "", "effort": "high", "perm": ""},
               "pplx": {"model": "perplexity-sonar", "context": "high"}, "verify": {"law_oc": ""}}, fh)
c = m.load_config()
check("이행 — 새 칸 catalog·save 기본", c["catalog"] == {"path": ""} and c["save"] == {"mirror": ""})
check("이행 — gemini.perm 공란 → all(결정 14)", c["gemini"]["perm"] == "all")
check("이행 — codex.mode 기본 fast", c["codex"]["mode"] == "fast")
check("기본 — claude effort high(K5) · report effort high 그대로",
      m.DEFAULT_CONFIG["claude"]["effort"] == "high" and m.DEFAULT_CONFIG["report"]["effort"] == "high")

shutil.rmtree(TMP, ignore_errors=True)
fail = [r for r in RES if not r[1]]
print(f"\n합계 {len(RES)} · PASS {len(RES) - len(fail)} · FAIL {len(fail)}")
sys.exit(1 if fail else 0)
