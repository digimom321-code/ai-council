# -*- coding: utf-8 -*-
"""회차 5B-1 회귀 — 가짜 CLI · 실호출 0. 실행: python tests/test_r5b1.py  (실패 0 이면 rc 0)

항목: agy 입력 방식(-p 뒤 인자 · 긴 입력 파일 경유 · 1.5.10 가짜) · Claude 주/보조 모델 판정 · 지정 미사용 WARN 표시 ·
      seat_cfg 부분 덮어쓰기(빈 칸 유지) · 뺀 좌석 이유 · Perplexity 자동 추가(M1·M2·M3·M9 · 작성사 perplexity 예외) ·
      색인 시작 줄·끝 줄 · 옛 기록 메우기 · 지난 기록 API · 화면 통째 구문 검사 · MCP 3도구 · council.py --seat-cfg ·
      Codex 기본 노력 high · test_r5a·test_r5b 재실행.
엔진·법제처·doi.org 는 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더 · 다른 포트).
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

TMP = tempfile.mkdtemp(prefix="r5b1_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
for k in ("PPLX_BASE_URL", "PPLX_API_KEY"):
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
m.CFG["claude"]["mcpdir"] = os.path.join(TMP, "Thesis_automation")
m.law_oc_value = lambda cfg=None: ""
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.1-sol"
os.makedirs(m.SAVE_DIR, exist_ok=True)

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


# ═════════════════════════════════ 1. agy 입력 방식(STEP 2) ═════════════════════════════
REAL_WHICH = shutil.which
REAL_STREAM = m._run_stream
CAP = []


def fake_agy_1510(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    """agy 1.5.10~1.5.11 흉내 — `-p` 뒤 인자 필수(없으면 rc 2 「flag needs an argument: -p」) · 표준입력은 읽지 않는다."""
    CAP.append(dict(argv=list(argv), input=input))
    if argv[-1] in ("-p", "--print"):
        return 2, "", "flag needs an argument: -p\nUsage of agy.exe:", "ok"
    i = max(j for j, a in enumerate(argv) if a in ("-p", "--print"))
    prompt = argv[i + 1]
    got, src = len(prompt), "인자"
    mm = re.search(r"질문 전문이 파일 (.+?) 에 들어 있다", prompt)
    if mm:
        p = mm.group(1)
        if "--add-dir" not in argv or os.path.normcase(argv[argv.index("--add-dir") + 1]) != os.path.normcase(os.path.dirname(p)):
            return 1, "", "파일 폴더가 작업 공간에 없음", "ok"
        with open(p, encoding="utf-8-sig") as fh:
            got, src = len(fh.read()), "파일"
    lines = [json.dumps({"event": "init", "init": {"model": "gemini-3.1-pro-high"}}),
             json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": f"받음 {src} {got}자"}})]
    return 0, "\n".join(lines), "", "ok"


shutil.which = lambda n, *a, **k: ("C:/fake/agy.exe" if n == "agy" else REAL_WHICH(n, *a, **k))
m._run_stream = fake_agy_1510
try:
    m._meta_begin()
    ok, out = m.ask_gemini("2+3은? 숫자만", 120, {"backend": "agy", "effort": "high", "perm": "all"})
    a0 = CAP[-1]["argv"]
    check("agy 짧은 질문 → `-p <질문>` 인자 · 표준입력 없음 · 가짜 1.5.10 PASS",
          ok and out.startswith("받음 인자") and a0[-2] == "-p" and a0[-1] == "2+3은? 숫자만" and CAP[-1]["input"] is None, str(a0)[-200:])
    q_multi = "첫 줄\n둘째 줄\x00NUL 섞임\n" + "가" * 7000             # 옛 길: 6,000자 초과 → 표준입력 → 1.5.10 이 거절
    ok, out = m.ask_gemini(q_multi, 120, {"backend": "agy", "perm": "all"})
    a1 = CAP[-1]["argv"]
    check("agy 7천 자·여러 줄 → 여전히 인자(명령줄 한도 안) · 제어문자 제거",
          ok and "\x00" not in a1[-1] and a1[-1].startswith("첫 줄\n둘째 줄NUL") and CAP[-1]["input"] is None, out[:80])
    meta = m.call_meta()
    check("agy 입력 방식 메모 — 인자(N자)", meta.get("input_mode", "").startswith("인자"), meta.get("input_mode"))
    big = ("문서 " + "가나다라마바사 " * 9000)[:60000]                # 6만 자 — 명령줄 한도 초과 → 파일 경유
    ok, out = m.ask_gemini(big, 120, {"backend": "agy", "perm": "all"})
    a2 = CAP[-1]["argv"]
    meta = m.call_meta()
    check("agy 긴 입력(6만 자) → 파일 경유 · --add-dir 그 폴더 · 가짜가 파일 전문을 읽음",
          ok and out.startswith("받음 파일") and str(len(big)) in out.replace(",", "") and "--add-dir" in a2
          and a2[-2] == "-p" and m._cmdline_len(a2) < m.ARG_CMDLINE_MAX, out[:120])
    check("agy 파일 경유 — 끝나면 임시 프롬프트 파일을 지운다",
          not any(os.path.isfile(p) for p in re.findall(r"파일 (.+?) 에 들어 있다", a2[-1])))
    check("agy 파일 경유 메모 — 「파일 경유(N자 · 명령줄 한도 …)」", meta.get("input_mode", "").startswith("파일 경유"), meta.get("input_mode"))
    # 옛 길(표준입력)이면 가짜 1.5.10 이 잡는다 — 판이 다시 바뀌어 입력 방식이 어긋나면 이 시험이 먼저 FAIL 을 낸다
    rc, o, e, n = m.run_cli(["agy", "-p"], "가" * 7000, 60, detail=True)
    check("옛 길(-p 뒤 비우고 표준입력)은 가짜 1.5.10 이 rc 2 로 거절 — 시험이 어긋남을 잡는다",
          rc == 2 and "needs an argument" in e and CAP[-1]["input"], f"rc={rc}")
    check("명령줄 길이 — UTF-16 단위(한글 1 · BMP 밖 2) · 따옴표 이스케이프 포함",
          m._cmdline_len(["a", "가"]) == 3 and m._cmdline_len(["a", "😀"]) == 4 and m._cmdline_len(["a", 'x"y']) > 5)
    meta = m.call_meta()
    mc = m.seat_model_check("gemini", {"backend": "agy", "model": ""}, {"model": ""})
    check("R2 Gemini 실제 모델 — init 없으면 「agy 기본 = <표시명>」",
          mc["actual"] == "agy 기본 = Gemini 3.1 Pro (High)" and mc["match"] == "지정 없음", str(mc))
    mc = m.seat_model_check("gemini", {"model": "gemini-3.1-pro-high"}, {"model": "gemini-3.1-pro-high"})
    check("R2 Gemini 실제 모델 — stream-json init 모델 · 지정과 일치", mc["actual"] == "gemini-3.1-pro-high" and mc["match"] == "일치")
finally:
    shutil.which = REAL_WHICH
    m._run_stream = REAL_STREAM

# ═════════════════════════════════ 2. Claude 주/보조 모델(STEP 3) ═══════════════════════
U_REAL = {"claude-fable-5-2": {"inputTokens": 4, "outputTokens": 168}, "claude-haiku-5-5": {"inputTokens": 4, "outputTokens": 424}}
line = json.dumps({"type": "result", "result": "Example Domain", "modelUsage": U_REAL})
meta = m._meta_begin()
ok, body = m._claude_result(0, line, "", "", meta, want="claude-fable-5-2")
check("11-18 실측 꼴(fable 출력 168 · 보조 haiku 424) — 지정 fable 이면 주 모델 = fable",
      ok and meta["model"] == "claude-fable-5-2" and any("claude-haiku-5-5 출력 424토큰" in n for n in meta["notes"]), str(meta["notes"]))
check("modelUsage 전체(모델별 입력·출력 토큰)를 meta 에", meta["usage"]["claude-haiku-5-5"]["out"] == 424
      and meta["usage"]["claude-fable-5-2"]["out"] == 168)
mc = m.seat_model_check("claude", {"model": "claude-fable-5-2"}, meta)
check("지정 fable · 주 fable · 보조 haiku → 「일치」", mc["match"] == "일치" and mc["actual"] == "claude-fable-5-2"
      and mc["aux"] == ["claude-haiku-5-5 424토큰"], str(mc))
badge = m.result_badge("claude", {"model": "claude-fable-5-2", "effort": "high"}, meta)
check("카드 배지 — 「지정 X · 주 모델 Y · 보조 Z N토큰 · 일치」",
      "지정 claude-fable-5-2 · 주 모델 claude-fable-5-2 · 보조 claude-haiku-5-5 424토큰 · 일치" in badge, badge)
meta = m._meta_begin()
m._claude_result(0, line, "", "", meta, want="")
check("지정 없음 → 종전대로 출력 최다(haiku)", meta["model"] == "claude-haiku-5-5")
meta = m._meta_begin()
m._claude_result(0, json.dumps({"type": "result", "result": "x", "modelUsage": {"claude-haiku-5-5": {"outputTokens": 30}}}),
                 "", "", meta, want="claude-fable-5-2")
mc = m.seat_model_check("claude", {"model": "claude-fable-5-2"}, meta)
check("지정 fable 이 modelUsage 에 없음 → 「불일치」 · 「⚠ 지정 … 미사용 — 실제 haiku(모름)」",
      mc["match"] == "불일치" and mc["line"] == "⚠ 지정 claude-fable-5-2 미사용 — 실제 claude-haiku-5-5(모름)", str(mc))
meta["fallback"] = m.MODEL_FALLBACK_TAG
check("폴백이면 원인 칸 = 폴백", m.seat_model_check("claude", {"model": "claude-fable-5-2"}, meta)["cause"] == "폴백")
meta = m._meta_begin()
m._claude_result(0, json.dumps({"type": "result", "result": "x", "modelUsage": {"claude-fable-5-2": {"outputTokens": 0},
                                                                               "claude-haiku-5-5": {"outputTokens": 9}}}),
                 "", "", meta, want="claude-fable-5-2")
check("지정 모델 출력 0 → 주 모델로 올리지 않음 · 불일치",
      meta["model"] == "claude-haiku-5-5" and m.seat_model_check("claude", {"model": "claude-fable-5-2"}, meta)["match"] == "불일치")
check("별칭 일치 — opus ↔ claude-opus-5-5[1m] · fable ↔ claude-fable-5-2 · 날짜 꼬리",
      m.model_matches("opus", "claude-opus-5-5[1m]") and m.model_matches("fable", "claude-fable-5-2")
      and m.model_matches("claude-haiku-4-5", "claude-haiku-4-5-20251001") and not m.model_matches("opus", "claude-fable-5-2"))
mc = m.seat_model_check("codex", {"model": ""}, {"model": "gpt-6.1-sol · high"})
check("Codex — 지정(빈 값 = 목록 sol 최신) · 실제 · 일치", mc["designated"] == "gpt-6.1-sol" and mc["match"] == "일치", str(mc))
mc = m.seat_model_check("codex", {"model": "gpt-6-astra"}, {"model": "gpt-6.1-sol · high"})
check("Codex — 지정 astra · 실제 sol → 불일치(WARN)", mc["match"] == "불일치")
mc = m.seat_model_check("pplx", {"model": "perplexity-sonar"}, {})
check("Perplexity — 실제 모델 회수 미지원 → 「모름」(지어내지 않는다)", mc["match"] == "모름" and mc["actual"] == "모름")

# ═════════════════════════════════ 가짜 엔진(흐름 시험) ═══════════════════════════════════
PLAN = {"claude_mismatch": False}
PROMPTS = []


def fake_claude(q, t, c=None):
    c = c or {}
    PROMPTS.append(("claude", q, dict(c)))
    want = (c.get("model") or "").strip()
    full = want if want.startswith("claude-") else (f"claude-{want}-5-5" if want else "claude-opus-5-5")
    usage = ({"claude-haiku-5-5": {"outputTokens": 30}} if PLAN["claude_mismatch"]
             else {full: {"outputTokens": 5}, "claude-haiku-5-5": {"outputTokens": 50}})
    return m._claude_result(0, json.dumps({"type": "result", "result": "5", "modelUsage": usage}), "", "",
                            m._CALL.meta, want=want)


def fake_other(key):
    def fn(q, t, c=None):
        PROMPTS.append((key, q, dict(c or {})))
        if key == "gemini":
            m._CALL.meta["model"] = "gemini-3.1-pro-high"
        if key == "codex":
            m._CALL.meta["model"] = ((c or {}).get("model") or "gpt-6.1-sol") + " · " + ((c or {}).get("effort") or "medium")
        if "[항목 M9-" in q:
            ids = re.findall(r"\[항목 (M9-\d{3})\]", q)
            return True, "| 항목 | 판정 | 유형 | 지적 | 근거 |\n|---|---|---|---|---|\n" + \
                "\n".join(f"| {i} | 문제없음 | 사건번호 | — | https://example.org/{i} |" for i in ids)
        if "독립 검수자" in q:
            return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                          f"| §2 | 논리 | 상 | {key} 지적 | 원문 | |")
        return True, "5"
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_claude
for k in ("codex", "gemini", "pplx"):
    m.ENGINE_DEFS[k]["fn"] = fake_other(k)
m.verify_pass = lambda question, ordered, case_md, timeout, claude_cfg=None: (True, "| V# | 항목 | 등급 |\n|---|---|---|\n| V1 | x | VERIFIED |")
m.final_report = lambda question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None: (
    True, "## 1. 결론\n시험 보고서", "# 내부보고서\n시험")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_dois = lambda items, timeout=15: None
client = m.app.test_client()


def wait_done(jid, sec=30):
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


# ═════════════════════════════════ 3. Perplexity 필수(STEP 5) ═════════════════════════════
st, d = ask(question="2+3은? 숫자만", engines=["claude"], mode="M1")
check("M1 engines=[claude] → pplx 서버가 더함 · pplx_auto · 안내 문구",
      d.get("seats") == ["claude", "pplx"] and d.get("pplx_auto") and "Perplexity 자동 추가" in d.get("note", ""), str(d)[:300])
j1 = wait_done(d["job"])
st, d = ask(question="2+3은?", engines=["claude", "codex", "gemini"], mode="M2", verify=True)
check("M2 3좌석 → 4좌석(pplx 추가)", d.get("seats") == ["claude", "codex", "gemini", "pplx"] and d.get("pplx_auto"))
j2 = wait_done(d["job"])
doc = os.path.join(TMP, "plan.md")
with open(doc, "w", encoding="utf-8") as fh:
    fh.write("# 계획\n\n## §2\n대법원 2012다12345 판결에 따르면 문장 하나.\n")
st, d = ask(mode="M3", files=[doc], author_company="anthropic")
check("M3 작성사 anthropic → Codex·Gemini + Perplexity", d.get("seats") == ["codex", "gemini", "pplx"] and d.get("pplx_auto"), str(d.get("seats")))
wait_done(d["job"], 60)
st, d = ask(mode="M3", files=[doc], author_company="perplexity")
check("M3 작성사 perplexity → 2좌석만(Perplexity 예외) · 자동 추가 없음",
      d.get("seats") == ["codex", "gemini"] and not d.get("pplx_auto"), str(d.get("seats")))
wait_done(d["job"], 60)
PROMPTS.clear()
st, d = ask(mode="M9", files=[doc], author_company="anthropic")
check("M9 작성사 anthropic → Codex·Gemini + Perplexity", d.get("seats") == ["codex", "gemini", "pplx"], str(d.get("seats")))
wait_done(d["job"], 60)
pp = [q for k, q, _ in PROMPTS if k == "pplx"]
check("M9 Perplexity 의 몫 = 근거·출처 찾기(역할 지시문) · 다수결 금지 문구",
      pp and all("근거·출처 찾기" in q and "다수결 금지" in q for q in pp), str(len(pp)))
st, d = ask(mode="M9", files=[doc], author_company="perplexity")
check("M9 작성사 perplexity → 2좌석만", d.get("seats") == ["codex", "gemini"] and not d.get("pplx_auto"))
wait_done(d["job"], 60)

okp = m.ENGINE_DEFS["pplx"]["fn"]
m.ENGINE_DEFS["pplx"]["fn"] = lambda q, t, c=None: (False, "[재로그인 필요] pwm 토큰 만료(시험)")
st, d = ask(question="2+3은?", engines=["claude", "codex"], mode="M1")
j = wait_done(d["job"])
m.ENGINE_DEFS["pplx"]["fn"] = okp
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("5-3 Perplexity 실패(로그인 만료) — 질의는 계속 · 다른 좌석 PASS · 카드에 사유 · 좌석 FAIL",
      j["done"] and j["results"]["claude"]["status"] == "done" and j["results"]["pplx"]["status"] == "error"
      and "재로그인 필요" in j["results"]["pplx"]["output"] and mt["seats"]["pplx"]["status"] == "FAIL"
      and mt["seats"]["claude"]["status"] == "PASS", str(mt["seats"])[:200])

# ═════════════════════════════════ 4. seat_cfg · 뺀 좌석(STEP 4) ═══════════════════════════
st, d = ask(question="2+3은? 숫자만", engines=["claude", "codex", "gemini", "pplx"], mode="M1",
            seat_cfg={"claude": {"model": "claude-fable-5-2", "effort": ""}, "codex": {"effort": "high", "deep": True},
                      "pplx": {"effort": "medium"}})
j = wait_done(d["job"])
cc = j["cfg"]
check("seat_cfg — 준 칸만 바꿈(claude 모델 fable) · 빈 칸은 기본 유지(effort high)",
      cc["claude"]["model"] == "claude-fable-5-2" and cc["claude"]["effort"] == m.CFG["claude"]["effort"], str(cc["claude"]))
check("seat_cfg — codex effort high · deep → mode deep · pplx effort → 검색 문맥(context) medium",
      cc["codex"]["effort"] == "high" and cc["codex"]["mode"] == "deep" and cc["pplx"]["context"] == "medium")
check("seat_cfg — 주지 않은 좌석(gemini)은 config 기본 그대로", cc["gemini"] == m.CFG["gemini"] | {} or cc["gemini"].get("model") == m.CFG["gemini"]["model"])
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("meta.json 좌석별 지정값 — 호출자/기본값 구분",
      mt["seats"]["claude"]["cfg"] == {"model": "호출자", "effort": "기본값"} and mt["seats"]["codex"]["cfg"]["effort"] == "호출자"
      and mt["seats"]["gemini"]["cfg"] == {"model": "기본값", "effort": "기본값"}, str(mt["seats"]["claude"].get("cfg")))
check("meta.json 좌석 — 지정 · 실제 · 보조 · 일치 · 토큰", mt["seats"]["claude"]["designated"] == "claude-fable-5-2"
      and mt["seats"]["claude"]["actual"] == "claude-fable-5-2" and mt["seats"]["claude"]["match"] == "일치"
      and mt["seats"]["claude"]["usage"]["claude-haiku-5-5"]["out"] == 50, str(mt["seats"]["claude"])[:300])
sc = open(os.path.join(j["run_dir"], "seat_claude.md"), encoding="utf-8").read()
check("seat_claude.md 머리 — 지정 · 주 모델 · 보조 · 일치", "> 지정 claude-fable-5-2 · 주 모델 claude-fable-5-2 · 보조 claude-haiku-5-5 50토큰 · 일치" in sc, sc[:300])
st, d = ask(question="x", engines=["claude"], seat_cfg={"foo": {}})
check("seat_cfg — 없는 좌석 = 400", st == 400 and "foo" in d.get("error", ""))
st, d = ask(question="x", engines=["claude"], seat_cfg={"claude": {"effort": "ultra"}})
check("seat_cfg — 잘못된 노력 = 400", st == 400)
st, d = ask(question="x", engines=["claude"], seat_cfg={"claude": {"temperature": "1"}})
check("seat_cfg — 받지 않는 칸 = 400", st == 400)
st, d = ask(question="x", engines=["claude"], settings={"claude": {"model": "sonnet"}})
jj = wait_done(d["job"])
check("종전 settings 덮어쓰기도 그대로(호환)", jj["cfg"]["claude"]["model"] == "sonnet")
# 뺀 좌석 이유(R3)
st, d = ask(question="2+3은?", engines=["claude", "codex"], exclude_reason={"gemini": "한도 소진"})
j = wait_done(d["job"])
check("뺀 좌석 · 이유(호출자 글) — gemini 「한도 소진」 · pplx 는 빠지지 않음",
      d["excluded"] == [{"seat": "gemini", "why": "한도 소진", "by": "호출자"}] and "pplx" in d["seats"], str(d["excluded"]))
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("meta.json 뺀 좌석 칸", mt["excluded"][0]["seat"] == "gemini" and mt["excluded"][0]["why"] == "한도 소진")
st, d = ask(question="2+3은?", engines=["claude"], mode="M2", verify=True)
j = wait_done(d["job"])
rr = client.get(f"/api/result/{d['job']}").get_json()
check("이유 없이 뺀 좌석 → 결과 머리 「ChatGPT 제외 — 이유 없음」 · 「Gemini 제외 — 이유 없음」",
      "ChatGPT 제외 — 이유 없음" in rr["head"] and "Gemini 제외 — 이유 없음" in rr["head"], str(rr["head"]))
fin = open(os.path.join(j["run_dir"], "final.md"), encoding="utf-8").read()
check("final.md 머리에도 같은 줄 · Perplexity 자동 추가", "ChatGPT 제외 — 이유 없음" in fin and "Perplexity 자동 추가" in fin, fin[:300])
ans = open(os.path.join(m.SAVE_DIR, j["file"].split(" ")[0] if j["file"].startswith("final_") else j["file"]), encoding="utf-8").read()
check("answers 종합보고서 머리에도 같은 줄", "Perplexity 자동 추가" in ans)

# ═════════════════════════════════ 5. 지정 미사용 = WARN(D-A ⓑ) ═══════════════════════════
PLAN["claude_mismatch"] = True
st, d = ask(question="2+3은?", engines=["claude", "codex", "gemini", "pplx"], mode="M2", verify=True,
            seat_cfg={"claude": {"model": "claude-fable-5-2", "effort": "high"}}, caller={"track": "TEST", "round": "5B-1"})
j = wait_done(d["job"])
PLAN["claude_mismatch"] = False
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("지정 미사용 좌석 = WARN(답은 종합에 남김 · FAIL 아님)", mt["seats"]["claude"]["status"] == "WARN"
      and mt["seats"]["claude"]["match"] == "불일치" and j["results"]["claude"]["usable"], str(mt["seats"]["claude"])[:200])
check("카드 배지에 「⚠ 지정 … 미사용 — 실제 …(원인)」 · 붉은 표시(fallback)",
      "⚠ 지정 claude-fable-5-2 미사용 — 실제 claude-haiku-5-5(모름)" in j["results"]["claude"]["badge"] and j["results"]["claude"]["fallback"])
sc = open(os.path.join(j["run_dir"], "seat_claude.md"), encoding="utf-8").read()
check("seat_claude.md — 「# Claude — WARN」 · 머리에 미사용 줄", sc.startswith("# Claude — WARN") and "미사용" in sc)
fin = open(os.path.join(j["run_dir"], "final.md"), encoding="utf-8").read()
check("final.md 머리 — 지정≠실제", "Claude — 지정 claude-fable-5-2 미사용 — 실제 claude-haiku-5-5(모름)" in fin, fin[:400])
rr = client.get(f"/api/result/{d['job']}").get_json()
check("/api/result — 좌석 지정·실제·일치 · mismatch 줄 · 「답은 단서」",
      rr["seats"]["claude"]["match"] == "불일치" and rr["mismatch"] and "단서" in rr["note"], str(rr["seats"]["claude"])[:200])
rows = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8")]
endr = [x for x in rows if x["run_id"] == d["job"] and x["ev"] == "end"]
check("색인 끝 줄 — 지정≠실제 좌석", endr and endr[0]["mismatch"] == ["claude"], str(endr)[:200])
WARN_RUN = d["job"]

# ═════════════════════════════════ 6. 색인 · 지난 기록(STEP 6) ═══════════════════════════════
st_ = [x for x in rows if x["run_id"] == WARN_RUN and x["ev"] == "start"]
check("색인 시작 줄 — run_id·시각·부른 곳·caller·mode·질문 80자·좌석·좌석별 지정",
      st_ and st_[0]["via"] == "API" and st_[0]["caller"]["track"] == "TEST" and st_[0]["mode"] == "M2"
      and st_[0]["q"] == "2+3은?" and st_[0]["seats"] == ["claude", "codex", "gemini", "pplx"]
      and st_[0]["seat_cfg"]["claude"]["model"] == "claude-fable-5-2", str(st_)[:300])
check("색인 끝 줄 — 상태 끝 · 소요 · 좌석별 · 보고서 유무", endr[0]["state"] == "끝" and endr[0]["sec"] >= 0
      and endr[0]["seats"]["pplx"] == "PASS" and endr[0]["report"] is True)
check("색인 위치 = <볼트>/_state/council/runs/index.jsonl", CM.index_path() == os.path.join(VAULT, "_state", "council", "runs", "index.jsonl"))
st, d = ask(question="화면에서", engines=["claude"], via="화면")
wait_done(d["job"])
st, d2 = ask(question="MCP 에서", engines=["claude"], via="MCP")
wait_done(d2["job"])
idx = {r["run_id"]: r for r in CM.read_index()}
check("부른 곳 — 화면 · MCP · (없으면) API", idx[d["job"]]["via"] == "화면" and idx[d2["job"]]["via"] == "MCP")
# 옛 기록 메우기
old = os.path.join(VAULT, "_state", "council", "runs", "20261117_135812_abcdef1234")
os.makedirs(old)
json.dump({"run_id": "abcdef1234", "mode": "M2", "seats": {"claude": {"status": "PASS", "model": "claude-haiku-4-5"},
                                                            "codex": {"status": "PASS"}, "gemini": {"status": "FAIL"}},
           "started": "20261117_135812", "ended": "20261117_140112", "end_state": "outputs_ready", "issues_n": 2,
           "answers_file": "final_20261117_140112.md", "caller": {"track": "SPORTS-1"}},
          open(os.path.join(old, "meta.json"), "w", encoding="utf-8"))
open(os.path.join(old, "question.md"), "w", encoding="utf-8").write("# 질문 — M2 종합 보고\n\n결정 15 — 옛 질의\n")
open(os.path.join(old, "seat_gemini.md"), "w", encoding="utf-8").write("# Gemini — FAIL\n\n[오류 rc=2] flag needs an argument: -p\n")
for n in ("final_20261101_101010.md", "internal_20261101_101010.md", "final_20261117_140112.md"):
    open(os.path.join(m.SAVE_DIR, n), "w", encoding="utf-8").write("# 최종보고서 (2026-11-01 10:10)\n\n## 질문\n\n옛 answers 질문\n")
hb = {p: hashlib.sha256(open(p, "rb").read()).hexdigest() for p in
      [os.path.join(old, f) for f in os.listdir(old)] + [os.path.join(m.SAVE_DIR, "final_20261101_101010.md")]}
old2 = os.path.join(VAULT, "_state", "council", "runs", "20261117_145500_1234abcd99")    # 5B meta — answers_file 빈 값
os.makedirs(old2)
json.dump({"run_id": "1234abcd99", "mode": "M2", "seats": {"claude": {"status": "PASS"}}, "started": "20261117_145500",
           "ended": "20261117_150000", "answers_file": ""}, open(os.path.join(old2, "meta.json"), "w", encoding="utf-8"))
open(os.path.join(m.SAVE_DIR, "internal_20261117_150001.md"), "w", encoding="utf-8").write("# 내부 기록\n\n## 질문\n\n짝 시험\n")
busy = os.path.join(VAULT, "_state", "council", "runs", "20261118_175959_fedcba9876")   # meta 없음 = 아직 도는 질의
os.makedirs(busy)
open(os.path.join(busy, "question.md"), "w", encoding="utf-8").write("# 질문 — M2\n\n옛 앱이 돌리는 중\n")
n1 = CM.index_backfill()
n2 = CM.index_backfill()
idx = {r["run_id"]: r for r in CM.read_index()}
check("meta 없는 3시간 안 run(옛 앱이 돌리는 중일 수 있음)은 메우지 않는다 — 다음에", "fedcba9876" not in idx)
o = idx.get("abcdef1234", {})
check("옛 run 폴더 메우기 — 부른 곳 「모름」 · 질문 첫 줄 · 소요", o.get("via") == "모름" and o.get("q") == "결정 15 — 옛 질의"
      and o.get("end", {}).get("sec") == 180, str(o)[:300])
check("옛 run 표지 — 「Perplexity 없음(5B-1 이전)」 · 「Gemini FAIL(인자 오류 · 5B-1 이전)」 · 「실제 모델 판정 이전」",
      {"Perplexity 없음(5B-1 이전)", "Gemini FAIL(인자 오류 · 5B-1 이전)", "실제 모델 판정 이전"} <= set(o.get("notes") or []), str(o.get("notes")))
a = idx.get("ans:20261101_101010", {})
check("answers 만 있는 옛 기록 — final·internal 한 줄 · 질문 · 「옛 기록」",
      a.get("q") == "옛 answers 질문" and sorted(a.get("answers") or []) == ["final_20261101_101010.md", "internal_20261101_101010.md"]
      and a.get("end", {}).get("state") == "끝(옛 기록)", str(a)[:300])
check("run 폴더가 쓴 answers 파일(final_20261117_140112)은 따로 줄을 만들지 않는다", "ans:20261117_140112" not in idx)
check("answers_file 이 빈 5B meta — 끝 시각(±3초)으로 answers 와 짝(옛 기록 줄 중복 없음)",
      "1234abcd99" in idx and "ans:20261117_150001" not in idx)
check("메우기 두 번째 = 0건(같은 run 은 한 번만)", n1 >= 2 and n2 == 0, f"n1={n1} n2={n2}")
check("옛 기록 원본 무수정(읽기만)", all(hashlib.sha256(open(p, "rb").read()).hexdigest() == h for p, h in hb.items()))
r = client.get("/api/runs").get_json()
ids = [x["run_id"] for x in r["runs"]]
check("/api/runs — 최신순 · 끝 줄 합침", ids.index(d2["job"]) < ids.index("abcdef1234") and r["runs"][0].get("end"), str(ids[:5]))
md = client.get(f"/api/run/{WARN_RUN}").get_json()["md"]
check("/api/run — 질문 전문 · 좌석별 답 · 검증대장 · 이견 목록 · 종합보고서 경로",
      all(x in md for x in ("## 질문 전문", "## 좌석 답 — claude", "## 검증대장", "## 이견 목록", "종합보고서: `")), md[:300])
md = client.get("/api/run/abcdef1234").get_json()["md"]
check("/api/run 옛 run — 검증대장 없으면 answers 파일 안내", "검증대장 파일 없음" in md and "final_20261117_140112.md" in md)
md = client.get("/api/run/ans:20261101_101010").get_json()["md"]
check("/api/run ans: — answers 원문", "옛 answers 질문" in md)
check("/api/run 잘못된 id = 400", client.get("/api/run/..%2Fx").status_code in (400, 404))
# 진행 중 — live 좌석
gate = threading.Event()
slow = m.ENGINE_DEFS["codex"]["fn"]
m.ENGINE_DEFS["codex"]["fn"] = lambda q, t, c=None: (gate.wait(10), (True, "5"))[1]
st, d = ask(question="진행 중 시험", engines=["claude", "codex"], caller={"track": "LIVE"})
time.sleep(0.5)
r = client.get("/api/runs").get_json()
lv = next((x for x in r["runs"] if x["run_id"] == d["job"]), {})
check("/api/runs 진행 중 — live 좌석 상태(다른 세션이 부른 것도 화면이 실시간으로)",
      lv.get("live", {}).get("codex") == "running" and lv.get("question_full") == "진행 중 시험", str(lv)[:200])
gate.set()
wait_done(d["job"])
m.ENGINE_DEFS["codex"]["fn"] = slow

# ═════════════════════════════════ 7. 화면 통째 구문 검사(STEP 1-2) ══════════════════════════
if shutil.which("node"):
    html = client.get("/").get_data(as_text=True)
    js = "\n;\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    jf = os.path.join(TMP, "page.js")
    open(jf, "w", encoding="utf-8").write(js)
    p = subprocess.run(["node", "--check", jf], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("화면 HTML 의 <script> 통째 node --check 구문 검사 PASS", p.returncode == 0 and len(js) > 10000, (p.stderr or "")[-300:])
    open(jf, "w", encoding="utf-8").write(js + "\nlet MVIEW=1;\n")         # 전역 이름 충돌(11-12 사고 꼴)을 넣으면 잡는가
    p = subprocess.run(["node", "--check", jf], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("구문 검사가 전역 이름 충돌(11-12 VIEW 사고 꼴)을 잡는다", p.returncode != 0 and "already been declared" in p.stderr)
    check("화면 — 지난 기록 색인 표 · go() 가 서버 좌석으로 카드 · via 화면",
          "loadHistory" in html and "/api/runs?limit=100" in html and "d.seats&&d.seats.length" in html and "via:'화면'" in html)
else:
    print("SKIP 화면 구문 검사 — node 없음(이 기기) · PASS 로 세지 않음")

# ═════════════════════════════════ 8. MCP 3도구 · council.py(다른 포트의 시험 서버) ═══════════
from werkzeug.serving import make_server  # noqa


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


port = free_port()
srv = make_server("127.0.0.1", port, m.app, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
env = dict(os.environ, MULTIAI_PORT=str(port), PYTHONUTF8="1")
mp = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(ROOT, "mcp", "council_mcp.py")], env=env,
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


def rpc(obj, want=True):
    mp.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
    mp.stdin.flush()
    return json.loads(mp.stdout.readline()) if want else None


try:
    r = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}})
    check("MCP initialize — 프로토콜 판 · tools 능력 · serverInfo council", r["result"]["protocolVersion"] == "2025-06-18"
          and "tools" in r["result"]["capabilities"] and r["result"]["serverInfo"]["name"] == "council")
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, want=False)
    r = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    check("MCP tools/list — council_ask · council_status · council_result(+ 회차 5C council_resolve)",
          [t["name"] for t in r["result"]["tools"]][:3] == ["council_ask", "council_status", "council_result"])
    r = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "council_ask", "arguments": {
        "question": "2+3은? 숫자만", "mode": "M1", "engines": ["claude", "codex", "gemini"],
        "seat_cfg": {"claude": {"model": "claude-fable-5-2", "effort": "high"}}, "caller": {"track": "TEST", "window": "MCP시험"}}}})
    sc_ = r["result"].get("structuredContent") or {}
    rid = sc_.get("run_id")
    check("MCP council_ask — 곧바로 run_id · run_dir · 좌석별 지정값 · Perplexity 자동 추가",
          not r["result"]["isError"] and rid and sc_.get("pplx_auto") and sc_["seats"] == ["claude", "codex", "gemini", "pplx"]
          and sc_["seat_cfg"]["claude"]["model"] == "claude-fable-5-2" and sc_.get("run_dir"), str(r)[:300])
    wait_done(rid)
    r = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "council_status", "arguments": {"run_id": rid}}})
    sc_ = r["result"]["structuredContent"]
    check("MCP council_status — done · 단계 · 좌석별 상태", sc_["done"] and sc_["seats"]["pplx"]["status"] == "done"
          and sc_["stages"]["답"] == "끝", str(sc_)[:300])
    r = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "council_result", "arguments": {"run_id": rid}}})
    sc_ = r["result"]["structuredContent"]
    check("MCP council_result — 좌석별 답 본문 · 지정/주/보조 · 일치 · verdict · 「답은 단서」",
          "5" in (sc_["seats"]["claude"].get("answer") or "") and sc_["seats"]["claude"]["designated"] == "claude-fable-5-2"
          and sc_["seats"]["claude"]["match"] == "일치" and sc_["verdict"] in ("PASS", "WARN", "FAIL", "PENDING", "SKIP")
          and "단서" in sc_["note"], str(sc_)[:400])
    idx = {x["run_id"]: x for x in CM.read_index()}
    check("MCP 로 부른 질의도 지난 기록에(부른 곳 MCP · caller)", idx[rid]["via"] == "MCP" and idx[rid]["caller"]["window"] == "MCP시험")
    r = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "council_result", "arguments": {"run_id": "nonexist00"}}})
    check("MCP 없는 run_id → isError(프로토콜 오류 아님)", r["result"]["isError"])
    r = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "nope", "arguments": {}}})
    check("MCP 없는 도구 → JSON-RPC 오류", r.get("error", {}).get("code") == -32602)
    r = rpc({"jsonrpc": "2.0", "id": 8, "method": "ping"})
    check("MCP ping", r.get("result") == {})
finally:
    try:
        mp.stdin.close()
        mp.wait(10)
    except Exception:
        mp.kill()
CLI = [sys.executable, "-X", "utf8", os.path.join(ROOT, "council.py")]
p = subprocess.run(CLI + ["ask", "--mode", "M1", "-q", "2+3은?", "--engines", "claude,codex",
                          "--seat-cfg", "claude=claude-fable-5-2:high,codex=:high:deep", "--exclude-reason", "gemini=한도"],
                   env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
o = json.loads(p.stdout.splitlines()[0]) if p.stdout else {}
check("council.py --seat-cfg · --exclude-reason · pplx 빠지면 「서버가 더합니다」",
      p.returncode == 2 and "서버가 더합니다" in p.stderr and o.get("pplx_auto")
      and o["seat_cfg"]["codex"]["mode"] == "deep" and o["seat_cfg"]["claude"]["model"] == "claude-fable-5-2"
      and o["excluded"][0]["why"] == "한도", f"rc={p.returncode} {p.stderr[:200]} {p.stdout[:200]}")
wait_done(o.get("id", ""))
check("council.py 로 부른 질의 — 부른 곳 명령줄", {x["run_id"]: x for x in CM.read_index()}[o["id"]]["via"] == "명령줄")
sys.path.insert(0, ROOT)
import council as C  # noqa
check("council.parse_seat_cfg 꼴 3가지", C.parse_seat_cfg("claude=claude-fable-5-2:high,codex=:high:deep,pplx=:high") ==
      {"claude": {"model": "claude-fable-5-2", "effort": "high"}, "codex": {"effort": "high", "deep": True}, "pplx": {"effort": "high"}})
srv.shutdown()

# ═════════════════════════════════ 9. Codex 기본 노력 high(R4 · D-B ⓐ) ══════════════════════
cfgp = os.path.join(ROOT, "config.json")
if os.path.isfile(cfgp):
    check("config.json Codex 기본 노력 = high", json.load(open(cfgp, encoding="utf-8")).get("codex", {}).get("effort") == "high")
else:
    print("SKIP config.json 없음(보급용) — Codex 기본 노력 확인 생략 · PASS 로 세지 않음")
check("Codex 배지 — 노력 high 를 그대로 표시", "high" in m.settings_badge("codex", {"model": "", "effort": "high", "mode": "fast"}))

# ═════════════════════════════════ 10. 앞 회차 회귀 ═════════════════════════════════════
for name, n in (("test_r5a.py", 33), ("test_r5b.py", 68)):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=600)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"{name} {n}항 다시 PASS", p.returncode == 0 and last and f"PASS {n}" in last[0] and "FAIL 0" in last[0],
          (last or [p.stdout[-300:]])[0])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
sys.exit(0 if n_ok == len(RES) else 1)
