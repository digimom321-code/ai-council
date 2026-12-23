# -*- coding: utf-8 -*-
"""회차 5S 회귀 — 기능별 전문성(전문가 팩) · 원 대상 반영·되돌리기 · 종합 엔진 · 그림 첨부. 격리 켬 · 가짜 좌석 · 실호출 0.
   실행: python -X utf8 -B tests/test_r5s.py   (R5S_QUICK=1 이면 test_r5q 56 사슬 생략)

항목: ①값 칸 r5s · 큰 스위치(규약·환경 변수) · 팩 자료(experts.yaml 두 파서 같음) · features 이름
      ②팩 고르기 — research·decision(질문 낱말 · 법률 분야 얹기 · 호출 칸 expert) · engineers(분야 팩 + 기술 묶음) · design(꼴 + 세부) · legal(사건 꼴 + 분야)
      ③지시문 — 켬 = 팩 블록이 좌석·종합 지시문에 · 끔(features·큰 스위치) = 5R 과 바이트 같음 · kind 없는 질의 = 바이트 같음 · 출처 등급 줄
      ④Engineers — 리뷰에 소스 diff 전부(전문 파일) · 바이너리는 이름만 · 캐시 찌꺼기 패치 제외 · 채택 갈림 · 원 대상 반영 → 반영 뒤 검증 → 되돌리기 ·
        반영 거절 사유(끔 · 첨부 묶음 · 검증 명령 없음) · Claude 좌석 명령 실행 인자 · 기술 묶음 기본 검증
      ⑤Design — 코드 기계 점검(심사 지시문·갤러리) · 꼴별 채점 기준 · 최우수 자동 채택(work/adopted/ · design_out)
      ⑥Legal — 가명화 기본 끔(값 칸 · 켜면 5N 그대로) · 사건 꼴 × 단계 기준 + 분야 점검이 단계 지시문에 · 서면 검토 역할 글
      ⑦종합 엔진 — 고른 엔진으로 · Claude 한도 → 다음 계정 → 다른 엔진 · 좌석 호출·끔은 그대로 · 「종합 실패 — 사유」 머리 줄
      ⑧첨부 — 그림(그림 보는 좌석 = 파일 경로 · 그 밖 = 「받지 못함」 · 머리 경고) · 글 형식 넓히기(코드·csv·svg·json·hwpx) · 끄면 종전 그대로
      ⑨입구 — MCP(새 칸·council_rollback·서버 안 닿음 안내) · 명령줄(rollback·applied) · /api/kinds(r5s 칸·종류 글) · /api/result(r5s 칸)
      ⑩꼴 — 화면 <script> node --check · 최상위 이름 중복 0 · 앱 폴더에 남긴 파일 0 · test_r5q 56 사슬.
"""
import ast
import importlib.util
import io
import json
import os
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
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="r5s_")
ROOT_BEFORE = set(os.listdir(ROOT))                  # ⑩ 이 회귀가 앱 폴더에 파일을 남기지 않는지 볼 때 쓴다
os.environ["MULTIAI_R5S"] = "on"                     # 이 회귀는 5S 켠 동작을 잰다(끈 동작 = 앞 회차 회귀들 · 여기서는 군데군데 껐다 켠다)
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.environ["MULTIAI_ISOLATE"] = "1"
os.environ["MULTIAI_ISO_LOG"] = os.path.join(TMP, "iso.log")
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_MACHINE"] = "TESTHOST-R5S"
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE", "MULTIAI_BUDGET", "MULTIAI_SEAT_USAGE",
          "GEMINI_API_KEY", "GOOGLE_API_KEY", "MULTIAI_SSH", "MULTIAI_DRAFT_DIR"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CK, CE, CL, CX = m.CM, m.CK, m.CE, m.CL, m.CX
import council_apply as AP          # noqa: E402

m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
THESIS = os.path.join(TMP, "Thesis_automation")
os.makedirs(THESIS)
m.CFG["claude"]["mcpdir"] = THESIS
m.law_oc_value = lambda cfg=None: ""
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.2-sol"
m.WORK_DIR = os.path.join(TMP, "work")
m.vault_dir = lambda cfg=None: VAULT
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:1200]}"), flush=True)


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def rd(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def wr(p, text, mode="w"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode, encoding=None if "b" in mode else "utf-8", newline=None if "b" in mode else "\n") as fh:
        fh.write(text)


class r5s:
    """with r5s("off"): … — 큰 스위치를 잠깐 바꾼다(환경 변수 · 끝나면 되돌림)."""
    def __init__(self, v):
        self.v = v

    def __enter__(self):
        self.old = os.environ.get("MULTIAI_R5S")
        os.environ["MULTIAI_R5S"] = self.v

    def __exit__(self, *a):
        os.environ["MULTIAI_R5S"] = self.old


# ═════════════════════════════════ 시험 대상(작은 저장소) ═════════════════════════════════
def make_target(name, tests=True, big=True):
    t = os.path.join(TMP, name)
    os.makedirs(t)
    wr(os.path.join(t, "calc.py"), "def add(a, b):\n    return a - b\n")
    if tests:
        wr(os.path.join(t, "test_calc.py"), "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5, 'add 틀림'\n\n\n"
           "if __name__ == '__main__':\n    test_add()\n    print('total = 5.0')\n    print('ok')\n")
    wr(os.path.join(t, "pyproject.toml"), "[project]\nname = \"demo\"\nversion = \"0.1\"\n")
    if big:
        wr(os.path.join(t, "big_module.py"), "".join(f"def f{i}(x):\n    return x + {i}\n\n\n" for i in range(260)))
    wr(os.path.join(t, ".env"), "SECRET_TOKEN=do-not-copy\n")
    return t


TARGET = make_target("target_repo")
VCMD = f'"{sys.executable}" -B test_calc.py'
DIFF_GEMINI = "```diff\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return a - b\n+    return b + a\n```\n"
DIFF_PPLX = DIFF_GEMINI.replace("b + a", "a + b")
SEAT_NAMES = ("Claude", "ChatGPT", "Codex", "Gemini", "Perplexity", "claude", "codex", "gemini", "pplx", "anthropic", "openai", "google")
PROMPTS, CFGS, CLI_GUARD, SYNTH = {}, {}, [], []
MODE = {"v": "", "report_fail": False}
Q_LAW = "대법원 판례는 선하증권 소지인의 운송인에 대한 청구에서 책임제한을 어떻게 판단하는가"
RESEARCH_ANS = {"claude": "Claude 답 — 상법 조문과 판례 [https://www.law.go.kr/a] [https://blog.naver.com/x]\n\n## 못 찾음\n없음\n",
                "codex": "ChatGPT 답 [https://www.scourt.go.kr/b]\n\n## 못 찾음\n없음\n",
                "gemini": "Gemini 답 [https://example.org/c]\n\n## 못 찾음\n없음\n",
                "pplx": "Perplexity 답 [https://www.kci.go.kr/d]\n\n## 못 찾음\n없음\n"}
VOTE = {"claude": "원고 승", "codex": "피고 승", "gemini": "원고 승", "pplx": "원고 일부 승"}


def svg(color, vb=True, font=0):
    return ('<svg xmlns="http://www.w3.org/2000/svg"' + (' viewBox="0 0 64 64"' if vb else "") + f'><circle cx="32" cy="32" r="20" fill="{color}"/>'
            + (f'<text x="4" y="60" font-size="{font}">가</text>' if font else "") + "</svg>")


def _sections(q):
    """익명 리뷰 지시문 → {안 기호: 그 안 구획 글}."""
    out = {}
    for mm in re.finditer(r"### 안 ([A-Z])\n(.*?)(?=\n### 안 [A-Z]\n|\Z)", q, re.S):
        out[mm.group(1)] = mm.group(2)
    return out


def seat_answer(key, q, c):
    ws = (c or {}).get("_ws") or ""
    if "[익명 코드 리뷰]" in q:
        sec = _sections(q)
        who = {}
        for let, body in sec.items():
            who[let] = ("codex" if "big_module.py" in body else "gemini" if "return b + a" in body else
                        "claude" if "return (a + b)" in body else "pplx")
        L = []
        for let in sorted(sec):
            bad = (key == "claude" and who[let] == "pplx") or (key == "codex" and who[let] in ("claude", "pplx"))
            L.append(f"### 안 {let}\n" + ("- [하] 사소한 서식" if bad else "- 없음"))
        nom = next((x for x, w in who.items() if w == ("codex" if key == "claude" else "gemini")), "")
        return "\n".join(L) + f"\n가장 나은 안: {nom} — 시험\n"
    if "[합친 패치]" in q:
        return "합친 요지: 없음"
    if "[결선 — 고침 1회]" in q:
        return "### 출품 1 — 고친 안 (고침)\n고친 점: 선 굵게\n```svg\n" + svg("#123456") + "\n```"
    if "[심사 — 익명 전시]" in q:
        lets = re.findall(r"출품 ([A-Z0-9]+): `", q)
        return "\n".join(f"출품 {x} | 적합 {5 if x == 'A' else 3} | 가독 4 | 독창 3 | 일관 4 | 제작 5 | 실격 아니오 | 평: {key} 평 {x}" for x in lets)
    if "[출품]" in q:
        n = int(re.search(r"출품작 (\d+)점", q).group(1))
        col = {"claude": "#a00", "codex": "#0a0", "gemini": "#00a", "pplx": "#aa0"}[key]
        return "\n\n".join(f"### 출품 {i + 1} — {key} 안 {i + 1}\n의도: 단순 · 가정: 흰 바탕\n```svg\n"
                           + svg(col, vb=not (key == "codex" and i == 0)) + "\n```" for i in range(n))
    if "[과제]" in q:                                              # Engineers 구현
        if key == "claude":
            wr(os.path.join(ws, "calc.py"), "def add(a, b):\n    return (a + b)\n")
            wr(os.path.join(ws, ".cache", "compat.dat"), b"\x00\x01cache-junk\x00", "wb")      # 실행 환경 찌꺼기(패치에 들면 안 됨)
            return "바꾼 요지: 빼기를 더하기로"
        if key == "codex":
            wr(os.path.join(ws, "calc.py"), "def add(a, b):\n    return a+b\n")
            wr(os.path.join(ws, "big_module.py"), "".join(f"def f{i}(x):\n    y = x + {i}  # 고침 {i}\n    return y\n\n\n" for i in range(260)))
            wr(os.path.join(ws, "render", "out.blend"), b"BLENDER\x00\x00\x01\x02" * 400, "wb")  # 렌더 산출물(바이너리)
            return "바꾼 요지: 더하기 + 큰 모듈 정리"
        if key == "gemini":
            return "요지: 순서 바꿔 더함\n" + DIFF_GEMINI
        return "요지\n" + DIFF_PPLX
    if "쟁점 정리를 한다" in q:
        return ("## 쟁점표\n\n| 번호 | 쟁점 | 요건사실 | 증명책임(누가) |\n|---|---|---|---|\n| 1 | 약정해제권 발생 | 시정명령 | 원고 |\n"
                "| 2 | 위반의 중대성 요부 | 계약 해석 | 피고 |\n\n## 양쪽 확인 사항\n- 원고: 시정명령 경위\n- 피고: 귀책사유\n")
    if "[서면 공방 1회" in q:
        return ("## 주장 요지\n해제는 적법하다.\n\n## 쟁점별 주장\n| 쟁점 번호 | 주장 | 근거 꼬리표 | 증거 |\n|---|---|---|---|\n"
                "| 1 | 해제권 발생 | 〔근거: 민법 제543조〕 | 갑1 |\n\n## 입증 계획\n시정명령서.\n")
    if "증명책임 표" in q and "재판장이다" in q:
        return ("## 증명책임 표\n| 요건사실 | 누가 증명 | 낸 증거 | 다툼 |\n|---|---|---|---|\n| 시정명령 | 원고 | 갑1 | 없음 |\n\n## 석명 사항\n1. 귀책사유\n\n"
                "## 양쪽의 가장 센 논증\n- 원고: 문언\n- 피고: 경미\n")
    if "[서면 공방 2회" in q:
        return ("## 반박\n상대 주장은 이유 없다.\n\n## 증거 인부\n| 상대 증거 | 인정/부인/모름 | 이유 |\n|---|---|---|\n| 을1 | 부인 | 사후 작성 |\n\n"
                "## 석명 사항에 대한 답\n귀책은 피고에게.\n\n## 상대의 가장 센 반대 논증과 그에 대한 답\n상대: 경미 → 답: 문언에 중대성 요건 없음.\n")
    if "판사다(성향" in q:
        w = VOTE[key]
        return (f"## 주문\n{w}\n\n## 쟁점별 판단\n| 쟁점 번호 | 판단 | 이긴 쪽(원고/피고) | 근거 |\n|---|---|---|---|\n"
                f"| 1 | 해제권 발생 | {'피고' if w == '피고 승' else '원고'} | 민법 제543조 |\n\n## 이유\n민법 제543조에 따라 판단한다.\n\n결론: {w}\n")
    if "너는 서기다" in q:
        return ("## 1. 결론\n- 문언 해석을 앞세운다.\n- 귀책을 증명한다.\n\n## 3. 쟁점별 표\n| 번호 | 쟁점 | 우리 약점 | 상대의 가장 센 공격 |\n|---|---|---|---|\n"
                "| 1 | 약정해제권 | 귀책 증명 | 경미한 위반 |\n\n## 4. 보강할 증거\n| 무엇 | 왜 | 어느 쟁점 |\n|---|---|---|\n| 시정명령서 원본 | 귀책 | 1 |\n")
    if MODE["v"] == "research":
        return RESEARCH_ANS[key]
    return f"{key} 답 — 기타\n"


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        CFGS.setdefault(key, []).append(dict(c or {}))
        if key == "codex" and getattr(m._CALL, "meta", None) is not None:
            m._CALL.meta["model"] = "gpt-6.2-sol · high"
        return True, seat_answer(key, q, c)
    return fn


def fake_pplx_body(q, t, c=None):
    PROMPTS.setdefault("pplx", []).append(q)
    CFGS.setdefault("pplx", []).append(dict(c or {}))
    return True, seat_answer("pplx", q, c)


def fake_claude_synth(q, t, c=None):
    """좌석 밖 Claude(종합·검증대장·사회자) 가짜 몸통 — 종합 길(_synth_route)은 진짜를 그대로 쓴다."""
    acct = dict(getattr(m._CALL, "acct_env", None) or {})
    SYNTH.append(dict(q=q, eng="claude", acct=acct))
    lim = MODE.get("claude_limit")                      # "first" = 기본 계정만 한도 · "all" = 모든 Claude 계정 한도 · "other" = 한도 아닌 실패
    if lim == "all" or (lim == "first" and not acct):
        return False, "You've hit your usage limit — weekly limit reached"
    if lim == "other":
        return False, "[실패] 시간 초과 300초"
    if "앱이 뽑은 「검증 대상 문장」" in q or "법학 논문의 사실검증 담당" in q:
        return True, "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 상법 조문 | Claude | VERIFIED | [존재만] https://www.law.go.kr/a |"
    return True, "## 1. 결론\n기타"


REPORTS = []


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORTS.append(dict(question=question, note=thread_note, prompt=kw.get("prompt")))
    if MODE["report_fail"]:
        return False, "[실패] Claude 한도 소진 — 5-hour limit reached", ""
    if kw.get("prompt") is not None:
        ok, out = m.ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}))
        return ok, out, ""
    rep = ("# 최종보고서\n\n## 1. 결론\n- 책임제한은 상법 조문에 따라 판단한다.\n\n## 2. 근거\n- [https://www.law.go.kr/a] · [https://www.scourt.go.kr/b] · "
           "[https://www.kci.go.kr/d] · [https://blog.naver.com/x]\n\n## 3. 미확인\n없음\n\n## 4. 좌석 간 이견\n없음\n")
    return True, rep, "# 내부보고서\n시험"


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(dict(argv=list(argv)[:3]))
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


REAL_ASK_CLAUDE = m.ask_claude
for _k in ("claude", "codex", "gemini"):
    m.ENGINE_DEFS[_k]["fn"] = CL.guard_fn(fake_seat(_k), _k)       # 감시는 앱과 같은 감싸개(가짜 몸통 위)
    m.ENGINE_DEFS[_k]["check"] = lambda: True
m._ask_pplx_body = fake_pplx_body
m.ask_claude = m._synth_route(CL.guard_fn(fake_claude_synth, "claude"))   # 종합 길은 진짜 · 몸통만 가짜
m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
CM.check_dois = lambda items, timeout=15: items
CM.check_statutes = lambda items, oc, cache=None, timeout=25: items
CM.machine_check_rows = lambda job, rows, oc="", mcpdir="": [dict(r, check="기계 PASS — URL 열림") for r in rows]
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


def ask(**body):
    r = client.post("/api/ask", json=body)
    return r.status_code, r.get_json()


def meta_of(job):
    return json.loads(rd(os.path.join(job["run_dir"], "meta.json")) or "{}")


def seat_prompts(key, mark):
    return [p for p in PROMPTS.get(key, []) if mark in p]


# ═════════════════════════════════ ① 값 칸 · 큰 스위치 · 팩 자료 ═════════════════════════════════
c5 = CX.conf()
check("① 값 칸 r5s 기본 — 큰 스위치 켬 · 전문가 팩·반영·리뷰 전문·점검·채택 켬 · 가명화 기본 끔 · 사본 비밀 이름 제외 유지(copy_secrets 거짓)",
      c5.get("enabled") is True and CX.on({}, "expert") and CX.on({}, "apply") and CX.on({}, "review_full") and CX.on({}, "design_lint")
      and CX.on({}, "adopt") and CX.on({}, "source_tiers") and CX.on({}, "claude_exec") and CX.on({}, "auto_verify")
      and c5["legal"]["pseudo_default"] is False and c5["eng"]["copy_secrets"] is False and c5["eng"]["apply"]["binaries"] is False, c5)
proto = CM.load_protocol()
check("① protocol.yaml 에 r5s 블록(내장 기본과 같은 값) · 값 칸 이름 8개가 features 로 받아짐",
      isinstance(proto.get("r5s"), dict) and CX._merge(CX.R5S_DEFAULT, proto["r5s"]) == CX._merge(CX.R5S_DEFAULT, {}) | {}
      and m._features_arg(dict(features={k: False for k in CX.R5S_FEATURES})) == {k: False for k in CX.R5S_FEATURES},
      (proto.get("r5s"), m._features_arg(dict(features={k: False for k in CX.R5S_FEATURES}))))
with r5s("off"):
    off_state = (CX.master(), CX.on({}, "expert"), CX.on({}, "apply"), CX.val("eng", "review_diff_chars", default=-1), CX.synth_engine({"_r5s": {"synth_engine": "codex"}}),
                 CX.prepare(dict(question=Q_LAW), {"kind_used": "research"}))
check("① 큰 스위치 끔(환경 변수 MULTIAI_R5S=off) — 모든 5S 기능 거짓 · 값은 default · 종합 엔진 claude · 팩 고르기 빈 dict",
      off_state == (False, False, False, -1, "claude", {}) and CX.master() is True, off_state)
check("① features 로 이번 질의만 끔 — expert=false · apply=false(다른 칸은 그대로)",
      not CX.on(dict(features={"expert": False}), "expert") and not CX.on(dict(features={"apply": False}), "apply") and CX.on(dict(features={"apply": False}), "expert"))
data = CX.load()
check("① experts.yaml 읽힘 — 분야 5 · research 6 · decision 5 · engineers 5(+기술 묶음 10) · design 4(+세부 6) · legal 3",
      data.get("_src") == "experts.yaml" and len(CX._packs(data["fields"])) == 5 and len(CX._packs(data["research"])) == 6
      and len(CX._packs(data["decision"])) == 5 and len(CX._packs(data["engineers"])) == 5 and len(CX._packs(data["engineers"]["stacks"])) == 10
      and len(CX._packs(data["design"])) == 4 and len(CX._packs(data["design"]["subs"])) == 6 and len(CX._packs(data["legal"])) == 3,
      {k: len(CX._packs(v)) for k, v in data.items() if isinstance(v, dict)})
try:
    import yaml                                         # noqa — 있으면 두 파서를 대조(없으면 앱은 내장 파서만 쓴다)
    same = {f: json.dumps(yaml.safe_load(rd(os.path.join(ROOT, f))), ensure_ascii=False, sort_keys=True)
            == json.dumps(CM.mini_yaml(rd(os.path.join(ROOT, f))), ensure_ascii=False, sort_keys=True) for f in ("experts.yaml", "protocol.yaml", "kinds.yaml")}
    check("① 두 파서 같음 — experts.yaml · protocol.yaml · kinds.yaml(내장 파서 = PyYAML)", all(same.values()), same)
except ImportError:
    skip("① 두 파서 대조", "PyYAML 없음")
bad_regex = [(k, p) for sect in ("fields", "research", "decision") for k, v in CX._packs(data[sect]).items() for p in [v.get("match")] if p and not re.compile(p)]
law_free = [k for k, v in CX._packs(data["fields"]).items() if re.search(r"제\s*\d+\s*조|\d+\s*(?:년|개월|일)\s*(?:이내|안에)|\d[\d,]*\s*(?:SDR|원|달러)", str(v.get("points")))]
check("① 팩 글 — 낱말 규칙이 모두 정규식으로 읽힘 · 법률 분야 점검에 조문 번호·기간·금액을 적지 않음(「확인할 것」만)", not bad_regex and not law_free, (bad_regex, law_free))
missing = [(kd, k, st) for kd, sts in (("research", ("seat", "synth")), ("legal", ("issues", "brief", "judge", "appeal", "synth")),
                                       ("design", ("entry", "judge"))) for k, v in CX._packs(data[kd]).items() for st in sts if not str(v.get(st) or "").strip()]
missing += [("engineers", k, st) for k, v in CX._packs(data["engineers"]).items() for st in ("impl", "review") if not str(v.get(st) or "").strip()]
missing += [("decision", k, "seat") for k, v in CX._packs(data["decision"]).items() if not str(v.get("seat") or "").strip()]
check("① 팩마다 단계 글이 빠짐없이 있음(research 좌석·종합 · decision 좌석 · engineers 구현·리뷰 · design 출품·심사 · legal 5단계)", not missing, missing)

# ═════════════════════════════════ ② 팩 고르기 ═════════════════════════════════
p1 = CX.pick("research", Q_LAW)
p2 = CX.pick("research", "SOLAS 협약 부속서 개정의 당사국 비준 절차")
p3 = CX.pick("research", "이 논문의 DOI 와 게재 학술지를 알려 줘")
p4 = CX.pick("research", "안녕하세요")
p5 = CX.pick("research", "아무 질문", explicit=CX.explicit_of(dict(expert="law_kr+aviation")))
check("② research — 질문 낱말로 팩(국내 법령·판례 + 해상 / 조약·국제기구 + 국제법 / 학술 문헌 — 분야 없음) · 낱말 없으면 팩 없음 · 호출 칸 expert 가 앞섬",
      (p1.get("id"), p1.get("field")) == ("law_kr", "maritime") and (p2.get("id"), p2.get("field")) == ("law_intl", "intl")
      and (p3.get("id"), p3.get("field")) == ("scholarly", None) and p4 == {} and (p5.get("id"), p5.get("field"), p5.get("by")) == ("law_kr", "aviation", "호출 칸 expert")
      and CX.label(p1) == "국내 법령·판례 · 해상", (p1, p2, p3, p4, p5))
d1 = CX.pick("decision", "항소할지 화해할지 정해야 한다")
d2 = CX.pick("decision", "점심 차림")
d3 = CX.pick("decision", "파이썬 사내 도구의 설정 파일 형식을 고른다 — TOML · YAML · JSON")
t3 = CX.pick("research", "WCAG 2.1 의 본문 글자 명암비 기준은 얼마인가")
check("① 기술 질문 낱말 — 설정 파일 형식 고르기는 decision tech · 웹 표준 질문은 research tech · 표준 기구 원문(W3C·IETF)은 공식·1차",
      d3.get("id") == "tech" and t3.get("id") == "tech" and CX.tier_of("https://www.w3.org/TR/WCAG21/") == "공식·1차"
      and CX.tier_of("https://www.rfc-editor.org/rfc/rfc8259") == "공식·1차" and CX.tier_of("https://www3.org/x") == "기타", (d3, t3))
check("② decision — 결정 성격 팩(법률·소송 전략) · 낱말이 없어도 공통 기준(되돌리는 법 2줄)은 종합에 붙음",
      d1.get("id") == "legal" and d2.get("id") == "" and d2 != {} and "되돌리" in CX.block("decision", d2, "synth") and CX.block("decision", d2, "seat") == "", (d1, d2))
e1 = CX.pick("engineers", "", pack="coding", root=TARGET)
e2 = CX.pick("engineers", "", pack="3d")
e3 = CX.pick("engineers", "", pack="")
check("② engineers — 분야 팩 + 대상 폴더의 기술 묶음(pyproject.toml → Python) · 도구형 팩은 묶음 없음 · 팩 없으면 빈 dict",
      (e1.get("id"), e1.get("stack")) == ("coding", "python") and CX.label(e1) == "코딩 · Python" and e2.get("id") == "3d" and not e2.get("stack") and e3 == {}, (e1, e2, e3))
g1 = CX.pick("design", "우리 연구소 로고 초안", form="svg")
g2 = CX.pick("design", "홍보 영상", form="video")
check("② design — 꼴(svg) + 브리프 낱말 세부(로고) · 영상은 세부를 얹지 않음", (g1.get("id"), g1.get("sub")) == ("svg", "logo") and g2.get("id") == "video" and not g2.get("sub"), (g1, g2))
l1 = CX.pick("legal", "원고는 선박 충돌로 화물 손상을 입었고 선하증권 소지인이다", form="civil")
l2 = CX.pick("legal", "원고는 매매대금을 청구한다. 운송인은 무관하다", form="civil")
l3 = CX.pick("legal", "피고인은 무죄를 다툰다", form="criminal")
check("② legal — 사건 꼴(민사·형사) · 분야는 서로 다른 낱말 2개부터(해상) · 낱말 1개면 얹지 않음",
      (l1.get("id"), l1.get("field")) == ("civil", "maritime") and (l2.get("id"), l2.get("field")) == ("civil", None) and l3.get("id") == "criminal", (l1, l2, l3))
b1 = CX.block("research", p1, "seat")
b1s = CX.block("research", p1, "synth")
cap = int(CX.conf("expert").get("max_chars"))
check("② 블록 — research 좌석 = 「[전문가 기준 — 국내 법령·판례 · 해상]」 + 「[분야 점검 — 해상]」 · 종합 = 1구획 · 글자 상한 안",
      b1.startswith("[전문가 기준 — 국내 법령·판례 · 해상]") and "[분야 점검 — 해상]" in b1 and b1s.startswith("[전문가 기준 —") and "[분야 점검" not in b1s
      and len(b1) <= cap + 60, (b1[:200], len(b1)))
be = CX.block("engineers", e1, "impl")
br = CX.block("engineers", e1, "review")
bj = CX.block("design", g1, "judge")
bl = {st: CX.block("legal", l1, st) for st in ("issues", "brief", "mid", "judge", "appeal", "reply", "synth")}
check("② 블록 — engineers 구현(코딩 + Python 기준)·리뷰(결함 등급 기준) · design 심사 = 「[채점 기준」으로 시작 · legal 7단계 모두 + 해상 점검",
      "Python" in be and be.startswith("[전문가 기준 — 코딩 · Python]") and "[상]" in br and bj.startswith("[채점 기준")
      and all(v and "[분야 점검 — 해상]" in v for v in bl.values()) and bl["mid"].split("\n")[0] == bl["issues"].split("\n")[0], (be[:120], br[:120], bj[:80]))
_bad = {"research": {"packs": {"law_kr": "글이 올 자리에 낱말"}}, "fields": {"packs": {"maritime": ["목록"]}}}
check("② 블록 — 팩 자료 꼴이 틀어져도(맵 자리에 글·목록) 예외 없이 '' · 고르기(prepare)도 예외 없이 진행",
      CX.block("research", dict(kind="research", id="law_kr", field="maritime"), "seat", data=_bad) == ""
      and CX.block("research", dict(kind="research", id="law_kr"), "synth", data=_bad) == ""
      and isinstance(CX.prepare(dict(question="상법 제814조 제척기간 판례", features={"expert": 7}), dict(kind_used="research")), dict))

# ═════════════════════════════════ ③ 지시문 — Research·Decision · 끔 = 바이트 같음 ═════════════════════════════════
E4 = ["claude", "codex", "gemini", "pplx"]


def run_q(**body):
    """질의 1건 → (끝난 job, 좌석별 이번 질의의 지시문 목록)."""
    n0 = {k: len(PROMPTS.get(k, [])) for k in E4}
    st, r = ask(**body)
    assert st == 200, (st, r)
    j = wait_done(r["job"])
    return j, {k: PROMPTS.get(k, [])[n0[k]:] for k in E4}, r


MODE["v"] = "research"
j_on, p_on, r_on = run_q(question=Q_LAW, kind="research", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"})
m_on = meta_of(j_on)
fin_on = rd(os.path.join(j_on["run_dir"], "final.md"))
check("③ research 켬 — 4좌석 지시문 모두에 「[전문가 기준 — 국내 법령·판례 · 해상]」 + 「[분야 점검 — 해상]」(좌석 1회씩)",
      j_on and j_on.get("done") and all(len(p_on[k]) >= 1 and "[전문가 기준 — 국내 법령·판례 · 해상]" in p_on[k][0] and "[분야 점검 — 해상]" in p_on[k][0] for k in E4),
      {k: (len(v), v[0][-400:] if v else "") for k, v in p_on.items()})
check("③ meta.json r5s.expert = 국내 법령·판례 + 해상(고른 까닭 = 질문 낱말) · 결과 머리 판정 줄에 「(팩 국내 법령·판례 · 해상)」",
      (m_on.get("r5s") or {}).get("expert", {}).get("id") == "law_kr" and m_on["r5s"]["expert"].get("field") == "maritime"
      and m_on["r5s"]["expert"].get("label") == "국내 법령·판례 · 해상" and "(팩 국내 법령·판례 · 해상)" in fin_on, (m_on.get("r5s"), fin_on[:700]))
fr_on = CM.synth_frame_rule(j_on)
check("③ 종합 틀 — 종류 결과 틀 뒤에 팩의 종합 기준 1구획(좌석 기준과 다른 글)", "[전문가 기준 — 국내 법령·판례 · 해상]" in fr_on
      and CX.block("research", CX.job_pick(j_on), "synth") in fr_on and CX.block("research", CX.job_pick(j_on), "seat") not in fr_on, fr_on[-500:])
src = (m_on.get("r5s") or {}).get("sources") or {}
check("③ 출처 등급 줄 — 종합 글 URL 4개(공식·1차 2 · 학술 1 · 위키·블로그 1) → 결과 머리 「ⓘ 출처 …」 1줄 · meta r5s.sources",
      src.get("total") == 4 and src.get("by") == {"공식·1차": 2, "학술": 1, "위키·블로그": 1} and src.get("warn") is False
      and any(w.startswith("ⓘ ") and "공식·1차 2" in w for w in m_on.get("r5s_warns") or []) and any("공식·1차 2" in ln for ln in fin_on.splitlines()[:40]),
      (src, m_on.get("r5s_warns"), fin_on[:900]))
t_bad = CX.source_line("근거 [https://blog.naver.com/x] [https://namu.wiki/w/y] [https://example.org/z]", dict(id="law_kr"))
t_low = CX.source_line("근거 [https://blog.naver.com/x] [https://namu.wiki/w/y] [https://example.org/z]", dict(id="tech"))
t_ok = CX.source_line("근거 [https://www.imo.org/a] [https://treaties.un.org/b]", dict(id="law_intl"))
check("③ 출처 등급 규칙 — 법령 팩인데 공식·1차 0 = ⚠ · 위키·블로그가 절반 이상 = ⚠ · 국제기구 공식 = ⓘ · URL 없음 = 줄 없음",
      t_bad[0].startswith("⚠ 결론 글에 공식·1차 출처 URL 이 없음") and t_bad[1] and t_low[0].startswith("⚠ 출처의 절반 이상이 위키·블로그") and t_ok[0].startswith("ⓘ ")
      and not t_ok[1] and CX.source_line("URL 없는 글", dict(id="law_kr")) == ("", False, CX.source_tiers("URL 없는 글")), (t_bad, t_low, t_ok))
j_f, p_f, _ = run_q(question=Q_LAW, kind="research", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"}, features={"expert": False})
with r5s("off"):
    j_m, p_m, _ = run_q(question=Q_LAW, kind="research", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"})
m_f, m_m = meta_of(j_f), meta_of(j_m)
check("③ 끔 — features.expert=false 와 큰 스위치 끔의 좌석 지시문이 바이트 같음 · 팩 글 0 · 큰 스위치 끔이면 meta 에 r5s 칸 없음",
      all(p_f[k] == p_m[k] and p_f[k] and "[전문가 기준" not in p_f[k][0] for k in E4) and "r5s" not in m_m and "r5s_warns" not in m_m
      and not (m_f.get("r5s") or {}).get("expert"), ({k: (len(p_f[k]), len(p_m[k])) for k in E4}, m_m.get("r5s"), m_f.get("r5s")))
check("③ 켬 지시문 = 끔 지시문 + 팩 블록(그 밖의 글은 그대로 — 블록을 빼면 끔과 같음)",
      all(p_on[k][0].replace("\n\n" + CX.block("research", CX.job_pick(j_on), "seat"), "") == p_f[k][0] for k in E4),
      {k: (len(p_on[k][0]), len(p_f[k][0]), len(CX.block("research", CX.job_pick(j_on), "seat"))) for k in E4})
MODE["v"] = ""
j_p1, p_p1, r_p1 = run_q(question="소멸시효는 언제부터 진행하는가", mode="M2", engines=E4, via="API")
with r5s("off"):
    j_p0, p_p0, r_p0 = run_q(question="소멸시효는 언제부터 진행하는가", mode="M2", engines=E4, via="API")
pay1 = client.get(f"/api/result/{j_p1['id']}").get_json()
check("③ kind 없는 질의(P6) — 5S 켬·끔의 좌석 지시문 바이트 같음 · meta.json·/api/result 에 r5s 칸 없음",
      all(p_p1[k] == p_p0[k] and p_p1[k] for k in E4) and "r5s" not in meta_of(j_p1) and "r5s_warns" not in meta_of(j_p1) and "r5s" not in (pay1 or {}),
      ({k: (len(p_p1[k]), len(p_p0[k])) for k in E4}, [k for k in (pay1 or {}) if "r5s" in k]))
MODE["v"] = "decision"
j_d, p_d, _ = run_q(question="이 사건을 항소할지 화해할지 정해야 한다 ⓐ 항소 ⓑ 화해", kind="decision", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"})
fr_d = CM.synth_frame_rule(j_d)
check("③ decision — 좌석 지시문에 결정 성격 팩(법률·소송 전략) · 종합 틀에 공통 기준(되돌리는 법) + 팩 기준",
      all("[전문가 기준 — " in p_d[k][0] for k in E4) and (meta_of(j_d).get("r5s") or {}).get("expert", {}).get("id") == "legal"
      and "되돌리" in fr_d and "[전문가 기준 — " in fr_d, (p_d["claude"][0][-300:], fr_d[-400:], meta_of(j_d).get("r5s")))
j_x, p_x, _ = run_q(question="아무 주제", kind="research", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"}, expert="law_intl+aviation")
check("③ 호출 칸 expert — 질문 낱말이 없어도 「조약·국제기구 · 항공」 팩이 붙음(고른 까닭 = 호출 칸)",
      "[분야 점검 — 항공]" in p_x["claude"][0] and (meta_of(j_x).get("r5s") or {}).get("expert", {}).get("by") == "호출 칸 expert", meta_of(j_x).get("r5s"))
MODE["v"] = ""

# ═════════════════════════════════ ④ Engineers — 리뷰 전문 · 바이너리 · 채택 갈림 · 원 대상 반영 · 되돌리기 ═════════════════════════════════
h_before, _ = CE.tree_hash(TARGET)
j_e, p_e, r_e = run_q(question="calc.py 의 add 가 틀렸다 — 테스트가 통과하게 고쳐라", kind="engineers", kind_reason="회귀 5S", target=TARGET, verify_cmd=VCMD,
                      pack="coding", caller=dict(track="5S"))
eng = (j_e or {}).get("_eng") or {}
rows = {r["seat"]: r for r in eng.get("rows") or []}
info = eng.get("info") or {}
lets = {s: r.get("letter") for s, r in rows.items()}
fin_e = rd(os.path.join(j_e["run_dir"], "final.md"))
m_e = meta_of(j_e)


def ediff(j, seat_):
    """그 안의 패치(글 파일만) — run 폴더 work/eng_<기호>_<좌석>.diff."""
    r_ = next((x for x in j["_eng"]["rows"] if x["seat"] == seat_), {})
    return rd(os.path.join(j["run_dir"], "work", f"eng_{r_.get('letter')}_{seat_}.diff"))


check("④ 끝남 · 4안 모두 검증 통과 · 구현 지시문에 「[전문가 기준 — 코딩 · Python]」 · 리뷰 지시문은 「리뷰 지시」 + 리뷰 관점·결함 등급 기준(구현 지시 글 없음)",
      j_e.get("done") and len(rows) == 4 and all(r.get("pass") for r in rows.values())
      and all("[전문가 기준 — 코딩 · Python]" in next(p for p in p_e[k] if "[과제]" in p and "[익명 코드 리뷰]" not in p) for k in E4)
      and all("[전문가 기준 — 코딩 · Python 리뷰]" in p and "[결함 등급 기준]" in p and p.startswith("[합의부 Engineers — 리뷰 지시]")
              and "[합의부 Engineers — 구현 지시]" not in p for k in ("claude", "codex") for p in p_e[k] if "[익명 코드 리뷰]" in p)
      and (m_e.get("r5s") or {}).get("expert", {}).get("stack") == "python",
      ({k: (v.get("applied"), v.get("pass"), v.get("how"), (v.get("tail") or "")[-200:]) for k, v in rows.items()}, m_e.get("r5s")))
rv_c = next((p for p in p_e["claude"] if "[익명 코드 리뷰]" in p), "")
rf = info.get("review_full") or {}
rvd = os.path.join(j_e["run_dir"], "work", "review")
check("④ 리뷰에 소스 diff 전부 — 큰 안(1.2만 자 넘음)도 끝까지 실림 · 줄인 파일 0 · 전문 파일 「안_X.diff」 4개가 리뷰 폴더에",
      rf.get("chars", {}).get(lets.get("codex"), 0) > 12000 and not rf.get("cut") and "고침 259" in rv_c and f"패치 전문: `안_{lets.get('codex')}.diff`" in rv_c
      and "아래가 전부다" in rv_c and all(os.path.isfile(os.path.join(rvd, f"안_{x}.diff")) for x in lets.values())
      and rd(os.path.join(rvd, f"안_{lets.get('codex')}.diff")) == ediff(j_e, "codex") != "", (rf, lets, len(rv_c), os.listdir(rvd) if os.path.isdir(rvd) else None))
check("④ 바이너리 — 패치(글)에서 빠지고 이름만(좌석 사본에는 그대로 보관) · 리뷰 지시문에 「바이너리 1개(패치에서 뺌 — 이름만): render/out.blend」",
      rows["codex"].get("bins") == ["render/out.blend"] and "GIT binary patch" not in ediff(j_e, "codex") and "Binary files" not in ediff(j_e, "codex")
      and "out.blend" not in ediff(j_e, "codex") and "big_module.py" in ediff(j_e, "codex") and "바이너리 1개(패치에서 뺌 — 이름만): render/out.blend" in rv_c
      and not rows["claude"].get("bins") and os.path.isfile(os.path.join((info.get("keep") or {}).get("path", ""), "codex", "render", "out.blend")),
      (rows["codex"].get("bins"), ediff(j_e, "codex")[-300:]))
check("④ 캐시 찌꺼기(.cache/) — 좌석이 사본에 남겨도 패치에 들지 않음(바뀐 파일 = calc.py 하나)",
      ".cache" not in ediff(j_e, "claude") and ediff(j_e, "claude").count("diff --git") == 1, ediff(j_e, "claude")[:400])
c_impl = [c for c in CFGS.get("claude", []) if c.get("_ws_write")]
args_on = m._claude_tool_args(dict(c_impl[-1])) if c_impl else []
args_off = m._claude_tool_args({k: v for k, v in dict(c_impl[-1]).items() if k != "_ws_exec"}) if c_impl else []
check("④ Claude 좌석 명령 실행 — 격리 사본 구현 호출에 _ws_exec · 도구 인자에 Bash·PowerShell(없으면 5M 인자 그대로)",
      c_impl and c_impl[-1].get("_ws_exec") == "1" and {"Bash", "PowerShell"} <= set(args_on[args_on.index("--allowedTools") + 1].split(","))
      and not ({"Bash", "PowerShell"} & set(args_off[args_off.index("--allowedTools") + 1].split(",")))
      and [x for x in args_on[args_on.index("--allowedTools") + 1].split(",") if x not in ("Bash", "PowerShell")] == args_off[args_off.index("--allowedTools") + 1].split(","),
      (args_on, args_off))
sp = info.get("split") or {}
check("④ 채택 갈림 — 규칙은 Gemini 안(결함 0 · 바뀐 줄 적음), Claude 좌석은 다른 안을 지명 → 결과 머리·「6. 미확인·위험」에 「채택 갈림」(다수결 아님 — 채택은 규칙 그대로)",
      info.get("best_seat") == "gemini" and sp.get("split") is True and sp.get("best") == lets.get("gemini") and sp.get("diff") == {"claude": lets.get("codex")}
      and any("채택 갈림" in w for w in m_e.get("r5s_warns") or []) and fin_e.count("채택 갈림") >= 2, (info.get("best_seat"), sp, m_e.get("r5s_warns")))
ap = info.get("apply") or {}
man_p = os.path.join(CE.applied_root(), j_e["id"], "manifest.json")
man = json.loads(rd(man_p) or "{}")
check("④ 원 대상 반영 — 검증 통과한 채택 안(calc.py 1개 고침)이 원 대상에 들어감 · 반영 뒤 원 대상에서 검증 통과 · 다른 파일·.env 그대로",
      ap.get("done") is True and ap.get("counts") == {"A": 0, "M": 1, "D": 0} and "return b + a" in rd(os.path.join(TARGET, "calc.py"))
      and (ap.get("verify_after") or {}).get("passed") is True and "고침 0" not in rd(os.path.join(TARGET, "big_module.py"))
      and rd(os.path.join(TARGET, ".env")) == "SECRET_TOKEN=do-not-copy\n" and not os.path.exists(os.path.join(TARGET, "render")), (ap, rd(os.path.join(TARGET, "calc.py"))))
check("④ 반영 기록 — manifest(파일마다 앞·뒤 sha256) + before/ 원본 사본 · 기록 자리는 격리 자리(_applied) · Drive 밖",
      man.get("state") == "applied" and len(man.get("files") or []) == 1 and man["files"][0]["before"] != man["files"][0]["after"]
      and len(man["files"][0]["before"]) == 64 and "return a - b" in rd(os.path.join(CE.applied_root(), j_e["id"], "before", "calc.py"))
      and not CE.in_drive(CE.applied_root()), (man_p, man))
adp = rd(os.path.join(j_e["run_dir"], "work", "adopted.diff"))
check("④ 결과 글 — adopted.diff 머리 「# 원 대상에 반영함 … 되돌리기: python council.py rollback <run>」 · 결과 머리 「ⓘ 원 대상에 반영함」 · meta r5s.apply",
      adp.startswith("# 원 대상에 반영함 — 파일 1개(더함 0 · 고침 1 · 뺌 0)") and f"python council.py rollback {j_e['id']}" in adp.splitlines()[0]
      and any(w.startswith("ⓘ 원 대상에 반영함 — ") and "반영 뒤 원 대상 검증 통과" in w for w in m_e.get("r5s_warns") or [])
      and (m_e.get("r5s") or {}).get("apply", {}).get("done") is True and "원 대상에 반영함" in fin_e, (adp[:300], m_e.get("r5s_warns")))
keep = info.get("keep") or {}
check("④ 사본의 비밀 계열 이름 — 지금처럼 뺌(사용자 12-23 결정 · copy_secrets 거짓): 좌석 사본에 .env 없음 · 뺀 수 기록",
      keep.get("moved") and not os.path.exists(os.path.join(keep.get("path", ""), "claude", ".env")) and info.get("skipped_secret", 0) >= 1
      and "do-not-copy" not in "".join(p for k in E4 for p in p_e[k]), (keep, info.get("skipped_secret")))
la = client.get("/api/eng/applied").get_json()
check("④ /api/eng/applied — 반영 기록 목록에 이 run(상태 applied · 대상 경로)", la.get("on") is True
      and any(x.get("run_id") == j_e["id"] and x.get("state") == "applied" and x.get("target") == TARGET for x in la.get("applied") or []), la)
rb = client.post("/api/eng/rollback", json=dict(run_id=j_e["id"]))
rbj = rb.get_json()
h_rb, _ = CE.tree_hash(TARGET)
check("④ 되돌리기 — 원 대상이 반영 전 그대로(해시 같음) · 되살린 파일 1 · 반영본은 after/ 에 보관(지우지 않음)",
      rb.status_code == 200 and rbj.get("ok") is True and rbj.get("state") == "rolled_back" and rbj.get("restored") == 1 and h_rb == h_before
      and "return b + a" in rd(os.path.join(CE.applied_root(), j_e["id"], "after", "calc.py")), (rb.status_code, rbj, h_rb[:12], h_before[:12]))
rb2 = client.post("/api/eng/rollback", json=dict(run_id=j_e["id"])).get_json()
check("④ 되돌리기 거듭 = 「이미 되돌림」(아무것도 건드리지 않음) · 틀린 run 이름 400 · 없는 run 404",
      rb2.get("why") == "이미 되돌림" and rb2.get("restored") == 0 and CE.tree_hash(TARGET)[0] == h_before
      and client.post("/api/eng/rollback", json=dict(run_id="../x")).status_code == 400
      and client.post("/api/eng/rollback", json=dict(run_id="nosuchrun")).status_code == 404, rb2)
# 반영 끔 · 첨부 묶음 · 검증 명령 없음
j_n, _, _ = run_q(question="add 고쳐라", kind="engineers", target=TARGET, verify_cmd=VCMD, pack="coding", caller=dict(track="5S"), features={"apply": False})
i_n = j_n["_eng"]["info"]
check("④ features.apply=false — 원 대상 그대로(해시 같음) · apply 칸 없음 · adopted.diff 머리 「원 저장소에 쓰지 않음」(5M 그대로)",
      "apply" not in i_n and CE.tree_hash(TARGET)[0] == h_before and rd(os.path.join(j_n["run_dir"], "work", "adopted.diff")).startswith("# 원 저장소에 쓰지 않음"),
      i_n.get("apply"))
j_b, _, _ = run_q(question="add 고쳐라", kind="engineers", level="review", verify_cmd=VCMD, caller=dict(track="5S"),
                  bundle=[dict(name="calc.py", text="def add(a, b):\n    return a - b\n"), dict(name="test_calc.py", text=rd(os.path.join(TARGET, "test_calc.py")))])
a_b = j_b["_eng"]["info"].get("apply") or {}
check("④ 첨부 묶음으로 부름 — 반영하지 않음(원본이 부른 기기에 있음) · 사유 줄 · adopted.diff 머리에 손으로 반영하는 법",
      a_b.get("done") is False and a_b.get("why", "").startswith("첨부 묶음으로 부름")
      and rd(os.path.join(j_b["run_dir"], "work", "adopted.diff")).startswith("# 원 대상에 반영하지 않음 — 첨부 묶음으로 부름"), a_b)
T_NOTEST = make_target("target_notest", tests=False, big=False)
h_nt, _ = CE.tree_hash(T_NOTEST)
j_s, _, _ = run_q(question="add 고쳐라", kind="engineers", target=T_NOTEST, pack="coding", caller=dict(track="5S"))
a_s = j_s["_eng"]["info"].get("apply") or {}
check("④ 검증 명령 없음(시험 파일도 없음) — SKIP 은 통과가 아니다: 반영하지 않음 · 원 대상 그대로",
      a_s.get("done") is False and "SKIP 은 통과가 아니다" in a_s.get("why", "") and CE.tree_hash(T_NOTEST)[0] == h_nt
      and not j_s["_eng"]["info"].get("verify_cmd_src"), (a_s, j_s["_eng"]["info"].get("verify_cmd_src")))
if CX._has_mod("pytest"):
    T_AUTO = make_target("target_auto", big=False)
    j_a, _, _ = run_q(question="add 고쳐라", kind="engineers", target=T_AUTO, pack="coding", caller=dict(track="5S"))
    i_a = j_a["_eng"]["info"]
    check("④ 검증 명령 없이 부름 + 시험 파일 있음 — 분야 팩 기본 명령(pytest)으로 잰 것을 「6. 미확인·위험」에 밝힘 · 통과한 채택 안 반영 · 원 대상에 캐시 폴더 0",
          i_a.get("verify_cmd_src") == "분야 팩 기본 명령" and "-m pytest" in str(i_a.get("verify_cmd_used") or "")
          and (i_a.get("apply") or {}).get("done") is True and "return a - b" not in rd(os.path.join(T_AUTO, "calc.py"))
          and "검증 명령은 호출자가 주지 않아 분야 팩 기본 명령을 썼다" in rd(os.path.join(j_a["run_dir"], "final.md"))
          and not os.path.exists(os.path.join(T_AUTO, ".pytest_cache")) and not os.path.exists(os.path.join(T_AUTO, "__pycache__")),
          (i_a.get("verify_cmd_src"), i_a.get("verify_cmd_used"), i_a.get("apply"), sorted(os.listdir(T_AUTO))))
    j_a0, _, _ = run_q(question="add 고쳐라", kind="engineers", target=make_target("target_auto0", big=False), pack="coding", caller=dict(track="5S"),
                       features={"auto_verify": False})
    check("④ features.auto_verify=false — 5M 그대로(기본 명령은 쓰되 출처 줄을 달지 않음)",
          not j_a0["_eng"]["info"].get("verify_cmd_src") and "-m pytest" in str(j_a0["_eng"]["info"].get("verify_cmd_used") or ""),
          (j_a0["_eng"]["info"].get("verify_cmd_src"), j_a0["_eng"]["info"].get("verify_cmd_used")))
else:
    skip("④ 분야 팩 기본 명령(pytest) 출처 줄", "이 파이썬에 pytest 없음")
_hm = CX._has_mod
CX._has_mod = lambda n: False
try:
    T_NOPT = make_target("target_nopytest", big=False)
    h_np, _ = CE.tree_hash(T_NOPT)
    j_np, _, _ = run_q(question="add 고쳐라", kind="engineers", target=T_NOPT, pack="coding", caller=dict(track="5S"))
finally:
    CX._has_mod = _hm
i_np = j_np["_eng"]["info"]
check("④ 이 기기 파이썬에 pytest 가 없을 때 — 기본 명령을 쓰지 않음(전 안 FAIL 대신 검증 SKIP) · 결과 머리에 까닭 1줄 · 반영하지 않음",
      not i_np.get("verify_cmd_used") and (i_np.get("apply") or {}).get("done") is False and CE.tree_hash(T_NOPT)[0] == h_np
      and any("pytest 없음" in w for w in meta_of(j_np).get("r5s_warns") or []), (i_np.get("verify_cmd_used"), i_np.get("apply"), meta_of(j_np).get("r5s_warns")))
T_RUST = make_target("target_rust", tests=False, big=False)
wr(os.path.join(T_RUST, "Cargo.toml"), "[package]\nname = \"demo\"\n")
os.remove(os.path.join(T_RUST, "pyproject.toml"))
wr(os.path.join(T_RUST, "check.py"), "from calc import add\nassert add(2, 3) == 5\nprint('ok')\n")
_dv = CX.default_verify
CX.default_verify = lambda root, stack, which=None: (f'"{sys.executable}" -B check.py' if stack == "rust" else "")
try:
    j_r, p_r, _ = run_q(question="add 고쳐라", kind="engineers", target=T_RUST, pack="coding", caller=dict(track="5S"))
finally:
    CX.default_verify = _dv
i_r = j_r["_eng"]["info"]
check("④ 기술 묶음 기본 검증 — 분야 팩 기본 명령이 없는 묶음(Cargo.toml → Rust)은 그 묶음의 시험 명령으로 잼 · 구현 지시문에 Rust 기준 · 반영",
      i_r.get("verify_cmd_src") == "기술 묶음 기본(rust)" and (i_r.get("apply") or {}).get("done") is True
      and "[전문가 기준 — 코딩 · Rust]" in next(p for p in p_r["claude"] if "[과제]" in p)
      and "기술 묶음 기본(rust)" in rd(os.path.join(j_r["run_dir"], "final.md")), (i_r.get("verify_cmd_src"), i_r.get("apply"), meta_of(j_r).get("r5s")))
check("④ 기본 검증 명령 규칙 — 도구가 이 기기에 있을 때만(없으면 빈 글) · 기술 묶음별 명령",
      CX.default_verify(T_NOTEST, "python") == "" and CX.default_verify(TARGET, "rust", which=lambda x: None) == ""
      and CX.default_verify(TARGET, "rust", which=lambda x: "/bin/" + x) == "cargo test -q" and CX.default_verify(TARGET, "go", which=lambda x: "/bin/" + x) == "go test ./..."
      and CX.default_verify(os.path.join(TMP, "nope"), "python") == "")
# 되돌리기 — 반영 뒤 사람이 고친 파일은 건드리지 않음(충돌) · force · 더한 파일·뺀 파일
ST = os.path.join(TMP, "apply_store")
T2, C2 = os.path.join(TMP, "ap_target"), os.path.join(TMP, "ap_copy")
for d_ in (T2, C2):
    wr(os.path.join(d_, "a.txt"), "하나\n"); wr(os.path.join(d_, "b.txt"), "둘\n"); wr(os.path.join(d_, "sub", "c.txt"), "셋\n")
wr(os.path.join(C2, "a.txt"), "하나 — 고침\n"); wr(os.path.join(C2, "new.txt"), "새 파일\n"); os.remove(os.path.join(C2, "b.txt"))
mn = AP.apply_copy(C2, T2, "runA", ST, [("M", "a.txt"), ("A", "new.txt"), ("D", "b.txt"), ("M", "../evil.txt")])
check("④ 반영 모듈 — 고침·더함·뺌(뺀 파일은 before/ 로 옮김) · 대상 폴더 밖 경로는 건너뜀",
      mn.get("ok") and mn.get("counts") == {"A": 1, "M": 1, "D": 1} and rd(os.path.join(T2, "a.txt")) == "하나 — 고침\n" and rd(os.path.join(T2, "new.txt")) == "새 파일\n"
      and not os.path.exists(os.path.join(T2, "b.txt")) and rd(os.path.join(ST, "runA", "before", "b.txt")) == "둘\n"
      and [x["path"] for x in mn.get("skipped") or []] == ["../evil.txt"] and not os.path.exists(os.path.join(TMP, "evil.txt")), mn)
wr(os.path.join(T2, "a.txt"), "하나 — 사람이 다시 고침\n")
r1 = AP.rollback("runA", ST)
check("④ 되돌리기 충돌 — 반영 뒤 사람이 다시 고친 파일은 그대로 두고 conflicts 에 적음(나머지 2개는 되살림 · 상태 rolled_back_partial)",
      r1.get("ok") is False and r1.get("state") == "rolled_back_partial" and r1.get("restored") == 2 and [c["path"] for c in r1.get("conflicts") or []] == ["a.txt"]
      and rd(os.path.join(T2, "a.txt")) == "하나 — 사람이 다시 고침\n" and rd(os.path.join(T2, "b.txt")) == "둘\n" and not os.path.exists(os.path.join(T2, "new.txt"))
      and rd(os.path.join(ST, "runA", "after", "new.txt")) == "새 파일\n", r1)
r2 = AP.rollback("runA", ST, force=True)
check("④ force — 남은 1개도 되살림(사람이 고친 내용은 after/ 에 보관) · 이미 되살린 파일은 다시 건드리지 않음",
      r2.get("ok") is True and r2.get("state") == "rolled_back" and r2.get("restored") == 1 and r2.get("restored_all") == 3 and rd(os.path.join(T2, "a.txt")) == "하나\n"
      and rd(os.path.join(ST, "runA", "after", "a.txt")) == "하나 — 사람이 다시 고침\n" and rd(os.path.join(ST, "runA", "after", "new.txt")) == "새 파일\n", r2)
mn0 = AP.apply_copy(C2, T2, "runB", ST, [])
check("④ 바뀐 파일 없음 — 반영 안 함(state nothing) · 그 run 되돌리기는 「반영된 파일이 없음」 · run 이름에 경로 조각 = 기록 없음",
      mn0.get("ok") is False and mn0.get("state") == "nothing" and AP.rollback("runB", ST).get("why", "").startswith("반영된 파일이 없음")
      and AP.load("../runA", ST) is None and AP.rollback("..", ST).get("state") == "", mn0)

# ═════════════════════════════════ ⑤ Design — 꼴별 기준 · 코드 기계 점검 · 자동 채택 ═════════════════════════════════
CAPS = []


def fake_capture(entries, out_dir, form, size, small, timeout):
    CAPS.append([e["letter"] for e in entries])
    res = {}
    for e in entries:
        with open(os.path.join(out_dir, f"entry_{e['letter']}.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\nfake")
        res[e["letter"]] = dict(png=f"entry_{e['letter']}.png")
    return res


real_capture = CE.capture
CE.capture = fake_capture
OUT = os.path.join(TMP, "design_out")
j_g, p_g, _ = run_q(question="우리 연구소 로고 초안 — SVG 단색 · 작게 줄여도 읽힘", kind="design", entries=2, design_out=OUT, caller=dict(track="5S"))
dg = (j_g or {}).get("_dsg") or {}
wd_g = os.path.join(j_g["run_dir"], "work")
gj = json.loads(rd(os.path.join(wd_g, "gallery.json")) or "{}")
fin_g = rd(os.path.join(j_g["run_dir"], "final.md"))
m_g = meta_of(j_g)
ent_p = {k: next((p for p in p_g[k] if "[출품]" in p and "[심사 — 익명 전시]" not in p), "") for k in E4}
jud_p = {k: next((p for p in p_g[k] if "[심사 — 익명 전시]" in p), "") for k in ("claude", "codex", "gemini")}
check("⑤ 출품 지시문 — 꼴 기준(벡터 그림) + 브리프 낱말 세부(로고) · meta r5s.expert = svg + logo",
      all("[전문가 기준 — 벡터 그림(아이콘·로고) · 로고]" in ent_p[k] and "[세부 — 로고]" in ent_p[k] and ent_p[k].startswith("[합의부 Design — 출품 지시]") for k in E4)
      and (m_g.get("r5s") or {}).get("expert", {}).get("id") == "svg" and m_g["r5s"]["expert"].get("sub") == "logo",
      (ent_p["claude"][:900], m_g.get("r5s")))
ent_all = (gj.get("entries") or []) + (gj.get("finals") or [])
novb = [e for e in gj.get("entries") or [] if e.get("lint_defects")]
check("⑤ 코드 기계 점검 — 출품마다 사실 줄(viewBox·도형·색·글자·외부 참조·래스터) · viewBox 없는 출품은 「→ 결함: viewBox 없음」 · 갤러리·결과 「2-1. 기계 점검(코드)」",
      all(e.get("lint", "").startswith("viewBox ") for e in gj.get("entries") or []) and len(novb) == 1 and novb[0]["seat"] == "codex"
      and novb[0]["lint_defects"] == ["viewBox 없음"] and novb[0]["lint"].endswith("→ 결함: viewBox 없음")
      and dg.get("lint", {}).get(novb[0]["letter"]) == ["viewBox 없음"] and "## 2-1. 기계 점검(코드)" in fin_g, ([(e["letter"], e["seat"], e.get("lint")) for e in gj.get("entries") or []], dg.get("lint")))
check("⑤ 심사 지시문 — 「심사 지시」로 시작(출품 지시 글 없음) · 꼴별 채점 기준 · 출품 줄마다 「기계 점검: …」(다른 회사 심사 좌석은 viewBox 없는 출품의 결함을 봄)",
      all(jud_p[k].startswith("[합의부 Design — 심사 지시]") and "[합의부 Design — 출품 지시]" not in jud_p[k] and "[채점 기준" in jud_p[k]
          and jud_p[k].count(" · 기계 점검: viewBox ") >= 4 for k in jud_p)
      and all("→ 결함: viewBox 없음" in jud_p[k] for k in ("claude", "gemini")) and "→ 결함: viewBox 없음" not in jud_p["codex"],
      {k: (v[:200], v.count("기계 점검")) for k, v in jud_p.items()})
ad = dg.get("adopt") or {}
adj = json.loads(rd(os.path.join(wd_g, "adopted", "adopted.json")) or "{}")
outs = sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []
check("⑤ 자동 채택 — 최우수작(심사 점수 있음)이 work/adopted/(원본 svg · 그림 · adopted.json)에 · 호출 칸 design_out 폴더에도 사본 · 결과 「채택: 출품 …」",
      ad.get("done") is True and ad.get("letter") == dg.get("winner") and os.path.isfile(os.path.join(wd_g, "adopted", "adopted.svg"))
      and os.path.isfile(os.path.join(wd_g, "adopted", "adopted.png")) and adj.get("letter") == dg.get("winner") and adj.get("mean") is not None
      and adj.get("form") == "svg" and set(adj.get("files") or []) == {"adopted.svg", "adopted.png"} and ad.get("out") == os.path.normpath(OUT)
      and len(outs) == 3 and {x.split("_adopted")[1] for x in outs} == {".svg", ".png", ".json"} and f"- 채택: 출품 {dg.get('winner')} — 채택본 `work/adopted/`" in fin_g
      and (m_g.get("r5s") or {}).get("adopt", {}).get("done") is True and gj.get("adopted", {}).get("done") is True, (ad, adj, outs))
win_e = next((e for e in ent_all if e.get("letter") == gj.get("winner")), None)
if win_e and outs:
    keep_p = os.path.join(OUT, next(x for x in outs if x.endswith(".svg")))
    wr(keep_p, "<svg>사람이 고친 채택본</svg>")
    ad2 = CE.adopt_winner(j_g, dict(design_out=OUT), wd_g, os.path.join(wd_g, "gallery"), win_e, gj, "svg")
    check("⑤ 사본 폴더 — 같은 이름이 있으면 덮어쓰지 않음(사람이 고친 채택본 그대로)", ad2.get("done") is True and rd(keep_p) == "<svg>사람이 고친 채택본</svg>"
          and sorted(os.listdir(OUT)) == outs, (ad2, sorted(os.listdir(OUT))))
else:
    check("⑤ 사본 폴더 — 같은 이름이 있으면 덮어쓰지 않음", False, (win_e, outs, list(gj)))
ad0 = CE.adopt_winner(j_g, {}, wd_g, os.path.join(wd_g, "gallery"), dict(letter="A", mean=None, file="x.svg"), gj, "svg")
check("⑤ 심사 점수가 없으면 채택하지 않음(그때의 최우수는 출품 순서) · 최우수 없음도 같음",
      ad0 == dict(done=False, why="심사 점수 없음 — 순위가 아니라 출품 순서라 채택하지 않음") and CE.adopt_winner(j_g, {}, wd_g, wd_g, None, gj, "svg").get("done") is False, ad0)
j_g0, p_g0, _ = run_q(question="우리 연구소 로고 초안 — SVG 단색", kind="design", entries=1, caller=dict(track="5S"), features={"adopt": False, "design_lint": False})
fin_g0 = rd(os.path.join(j_g0["run_dir"], "final.md"))
check("⑤ features.adopt=false · design_lint=false — 채택 0(5M 문구 「run 폴더에만」) · 심사 지시문에 기계 점검 칸 없음 · work/adopted 없음",
      "adopt" not in j_g0["_dsg"] and "lint" not in j_g0["_dsg"] and "채택·등록하지 않는다(run 폴더에만)" in fin_g0 and "2-1. 기계 점검" not in fin_g0
      and not any("기계 점검:" in p for k in E4 for p in p_g0[k]) and not os.path.exists(os.path.join(j_g0["run_dir"], "work", "adopted")), j_g0["_dsg"])
l1 = CX.design_lint("svg", '<svg viewBox="0 0 8 8"><image href="https://x.example/a.png"/><script>1</script><rect fill="#fff"/><rect fill="#FFF"/><rect fill="rgb(0, 0, 0)"/></svg>')
l2 = CX.design_lint("html", '<div style="font-size: 14px; color:#111"><img src="a.png"></div><p style="font-size:32px;word-break: keep-all">글</p>')
l3 = CX.design_lint("video", '<p style="font-size:22px">자막</p>')
check("⑤ 점검 규칙 — svg: 외부 참조·래스터 내장·스크립트 = 결함 · 색은 같은 값 한 번 / html: 작은 글자(20px 밑) / 영상 장면: 24px 밑 / 그 밖 꼴은 줄 없음",
      l1["defects"] == ["외부 참조", "래스터 내장", "스크립트·foreignObject"] and "도형 3" in l1["line"] and "색 2" in l1["line"]
      and l2["defects"] == ["작은 글자 14px"] and "낱말 단위 줄바꿈 있음" in l2["line"] and "그림 요소 1" in l2["line"]
      and l3["defects"] == ["작은 글자 22px"] and CX.design_lint("pptx", "x") == dict(line="", defects=[])
      and CX.design_lint("svg", "<svg></svg>")["defects"] == ["viewBox 없음", "도형 없음"], (l1, l2, l3))
W_, K_ = (255, 255, 255), (0, 0, 0)
check("⑤ 명암비 계산(W3C WCAG 2.1 기법 G18 식) — 검정·흰색 21:1 · 같은 색 1:1 · #767676/흰 4.54(본문 기준 4.5 넘음) · #777777/흰 4.48(못 미침) · 차례 바꿔도 같음",
      abs(CX.contrast_ratio(W_, K_) - 21.0) < 1e-9 and CX.contrast_ratio(W_, W_) == 1.0 and round(CX.contrast_ratio((0x76,) * 3, W_), 2) == 4.54
      and round(CX.contrast_ratio((0x77,) * 3, W_), 2) == 4.48 and CX.contrast_ratio(K_, W_) == CX.contrast_ratio(W_, K_) and CX.CONTRAST_MIN == 3.0,
      (CX.contrast_ratio(W_, K_), CX.contrast_ratio((0x76,) * 3, W_), CX.contrast_ratio((0x77,) * 3, W_)))
c1 = CX.design_lint("html", '<style>body{background:#ffffff;color:#777777} .b{color:#fff;background:#0066cc}</style><p style="font-size:30px">글</p>')
c2 = CX.design_lint("html", '<div style="color:#cccccc;background-color:#ffffff;font-size:30px">글</div>')
c3 = CX.design_lint("svg", '<svg viewBox="0 0 100 40"><rect width="100" height="40" fill="#000"/><text x="5" y="30" fill="#fff">A</text></svg>')
c4 = CX.design_lint("svg", '<svg viewBox="0 0 100 40"><rect width="100%" height="100%" style="fill: #eeeeee"/><text x="5" y="30" fill="silver">A</text></svg>')
check("⑤ 기계 점검 명암비 — 한 규칙·한 style 에 글자색과 바탕색이 함께 적힌 짝만 잰다 · 최저값을 사실로(4.48:1 — 결함 아님) · 3:1 아래면 결함 「낮은 명암비」 · svg 는 바탕 사각형 하나일 때",
      "글자·바탕 명암비 최저 4.48:1(#777777 / #ffffff · 잰 짝 2)" in c1["line"] and c1["defects"] == []
      and c2["defects"] == ["낮은 명암비 1.61:1"] and "글자·바탕 명암비 최저 21.00:1(#ffffff / #000000 · 잰 짝 1)" in c3["line"] and c3["defects"] == []
      and c4["defects"] == ["낮은 명암비 1.57:1"] and "(#c0c0c0 / #eeeeee" in c4["line"], (c1, c2, c3, c4))
NO_C = [("html", '<style>.a{color:#fff;background:linear-gradient(#fff,#eee)} .c{color:#fff;background-color:#fff;background-image:url(a.png)}</style>'),
        ("html", '<style>.a{color:rgba(255,255,255,.5);background:#fff} .d{color:var(--fg);background:#fff}</style>'),
        ("html", '<style>.a{color:#fff}.b{background:#fff}</style>'),
        ("html", '<script>var o = {color: "#fff", background: "#fff"};</script>'),
        ("svg", '<svg viewBox="0 0 100 40"><rect width="100" height="40" fill="#fff"/><circle cx="20" cy="20" r="15" fill="#06c"/><text x="12" y="26" fill="#fff">A</text></svg>'),
        ("svg", '<svg viewBox="0 0 100 40"><rect width="100" height="40" fill="#fff"/><text x="5" y="30">A</text></svg>'),
        ("svg", '<svg viewBox="0 0 100 40"><rect width="100" height="40" fill="#fff"/><text x="5" y="30" fill="#fff" opacity="0.5">A</text></svg>'),
        ("svg", '<svg viewBox="0 0 100 40"><rect x="10" y="10" width="20" height="20" stroke-width="100" fill="#fff"/><text fill="#fff">A</text></svg>')]
nc = [CX.design_lint(f_, c_) for f_, c_ in NO_C]
check("⑤ 기계 점검 명암비 — 잴 수 없으면 적지 않는다(추측 0): 그라디언트·바탕 그림 · 투명도·변수 색 · 다른 규칙에 따로 적힌 색 · 스크립트 안 글 · 글자가 다른 도형 위일 수 있는 svg · 글자색 없음",
      all("명암비" not in x["line"] and not any("명암비" in d_ for d_ in x["defects"]) for x in nc), nc)
CE.capture = real_capture

# ═════════════════════════════════ ⑥ Legal — 가명화 기본 끔 · 사건 꼴 × 단계 기준 · 분야 점검 ═════════════════════════════════
CASE = ("원고 김철수는 2024. 3. 5. 피고 주식회사 시험해운과 화물 운송계약을 체결하였다. 피고가 운항하는 선박이 부산항 앞바다에서 다른 선박과 충돌하여 화물이 손상되었다. "
        "원고는 선하증권 소지인으로서 손해배상을 구한다. 피고는 운송인의 책임제한을 주장한다. 계약 제12조는 「운송인의 귀책사유로 화물이 손상된 경우 화주는 계약을 해제할 수 있다」고 정한다.")


def allp(pp):
    return [p for k in E4 for p in pp[k]]


j_l, p_l, _ = run_q(question=CASE, kind="legal", kind_reason="회귀 5S", legal=dict(form="civil", side="원고", repeats=1, instance="first"),
                    engines=E4, caller=dict(track="5S", window="회귀"))
lg = (j_l or {}).get("_legal") or {}
fin_l = j_l.get("final_md") or ""
m_l = meta_of(j_l)
P = allp(p_l)
check("⑥ 가명화 기본 끔(사용자 12-18) — 호출 칸 없이 부르면 서안 원문 그대로 좌석에 감 · 복원표 0 · 결과에 「가명화하지 않음(기본값 — 켜려면 호출 칸 pseudo=true)」",
      j_l.get("done") and not j_l.get("error") and lg.get("pseudo") is False and lg.get("pz_default_off") is True and all("김철수" in p and "시험해운" in p for p in P if "[서면 공방 1회" in p)
      and not lg.get("restore_path") and "가명화하지 않음(기본값 — 켜려면 호출 칸 pseudo=true)" in fin_l and len(P) >= 10,
      (j_l.get("error"), {k: lg.get(k) for k in ("pseudo", "pz_default_off", "restore_path", "pz_n")}, len(P)))
check("⑥ 단계 머리 — 가명화하지 않은 서안에는 「★서안의 가명 …」 줄이 없음(근거 꼬리표·사실 창작 금지 줄은 그대로)",
      all("★서안의 가명" not in p and "★근거 꼬리표" in p and "★서안에 없는 사실을 만들지 않는다" in p for p in P if p.startswith("[합의부 Legal — 모의재판 · 민사]"))
      and sum(1 for p in P if p.startswith("[합의부 Legal — 모의재판 · 민사]")) >= 9, [p[:120] for p in P][:12])
stage_mark = {"쟁점 정리": "쟁점 정리를 한다", "서면": "[서면 공방 1회", "판결": "판사다(성향", "대응전략 정리": "너는 서기다"}
got_l = {nm: [("[전문가 기준 — 민사 · " + nm + "]" in p, "[분야 점검 — 해상]" in p) for p in P if mk in p] for nm, mk in stage_mark.items()}
check("⑥ 사건 꼴 × 단계 기준 — 쟁점 정리·서면·판결·대응전략 정리 단계 지시문마다 「[전문가 기준 — 민사 · <단계>]」 + 「[분야 점검 — 해상]」(서안 낱말 2개 이상)",
      all(v and all(a and b for a, b in v) for v in got_l.values()) and (m_l.get("r5s") or {}).get("expert", {}).get("id") == "civil"
      and m_l["r5s"]["expert"].get("field") == "maritime" and m_l["r5s"]["expert"].get("label") == "민사 · 해상", (got_l, m_l.get("r5s")))
mid_p = [p for p in P if "증명책임 표" in p and "재판장이다" in p]
b2_p = [p for p in P if "[서면 공방 2회" in p]
check("⑥ 중간 정리(재판장)·2회 공방 — 쟁점 정리·서면 단계 기준을 그대로 받음(단계 별칭)",
      mid_p and all("[전문가 기준 — 민사 · 쟁점 정리]" in p for p in mid_p) and b2_p and all("[전문가 기준 — 민사 · 서면]" in p for p in b2_p),
      ([p[:300] for p in mid_p][:1], [p[:300] for p in b2_p][:1]))
j_lp, p_lp, _ = run_q(question=CASE, kind="legal", kind_reason="회귀 5S", legal=dict(form="civil", side="원고", repeats=1, instance="first", pseudo=True),
                      engines=E4, caller=dict(track="5S", window="회귀"))
lgp = j_lp["_legal"]
Pp = allp(p_lp)
check("⑥ 호출 칸 pseudo=true — 5N 가명화 그대로(원 이름 0 · 가명 안내 줄 · 복원표는 로컬) · 전문가 기준은 그대로 붙음",
      lgp.get("pseudo") is True and not lgp.get("pz_default_off") and (lgp.get("pz_n") or 0) >= 1 and not any("김철수" in p or "시험해운" in p for p in Pp)
      and all("★서안의 가명" in p for p in Pp if p.startswith("[합의부 Legal — 모의재판 · 민사]")) and any("[전문가 기준 — 민사 · 서면]" in p for p in Pp)
      and "가명화하지 않음" not in (j_lp.get("final_md") or ""), ({k: lgp.get(k) for k in ("pseudo", "pz_n", "pz_default_off")}, [p[:100] for p in Pp][:3]))
with r5s("off"):
    j_l0, p_l0, _ = run_q(question=CASE, kind="legal", kind_reason="회귀 5S", legal=dict(form="civil", side="원고", repeats=1, instance="first"),
                          engines=E4, caller=dict(track="5S", window="회귀"))
P0 = allp(p_l0)
check("⑥ 큰 스위치 끔 — 5N 그대로: 가명화 기본 켬(원 이름 0) · 전문가 기준 글 0 · 가명 안내 줄 있음",
      j_l0["_legal"].get("pseudo") is True and not any("김철수" in p for p in P0) and not any("[전문가 기준" in p or "[분야 점검" in p for p in P0)
      and all("★서안의 가명" in p for p in P0 if p.startswith("[합의부 Legal — 모의재판 · 민사]")) and "r5s" not in meta_of(j_l0),
      (j_l0["_legal"].get("pseudo"), [p[:100] for p in P0][:2]))
_pd = CX.R5S_DEFAULT["legal"]["pseudo_default"]
d_on, i_on = CL.prepare(dict(question=CASE, legal=dict(form="civil", side="원고", repeats=1, pseudo="false", pseudo_off_reason="공개 판결문")), {"kind_used": "legal"})
check("⑥ 값 칸 — 기본값 거짓(끔) · 호출 칸 pseudo=false + 이유는 5N 처럼 이유 줄(기본 끔일 때는 기본값 줄)",
      _pd is False and i_on.get("pseudo") is False and i_on.get("pz_default_off") is True, i_on)
j_lr, p_lr, _ = run_q(question=CASE, kind="legal", kind_reason="회귀 5S", legal=dict(legal_mode="review", form="civil", side="원고"), engines=E4,
                      caller=dict(track="5S"))
Pr = [p for p in allp(p_lr) if "[합의부 Legal — 서면 검토]" in p]
check("⑥ 서면 검토(모의재판 아님) — 역할 글에서 가명 안내 문장만 빠짐(나머지 그대로) · 서면 단계 기준 + 해상 점검이 붙음 · 서안 원문 그대로",
      Pr and all("서안의 가명" not in p and "조문·판례는 확실한 것만" in p and "[전문가 기준 — 민사 · 서면]" in p and "[분야 점검 — 해상]" in p and "김철수" in p for p in Pr),
      [p[:500] for p in Pr][:1])

# ═════════════════════════════════ ⑦ 종합 엔진 — 고른 엔진 · 계정 전환 · 다른 엔진 · 실패 사유 머리 줄 ═════════════════════════════════
def synth_call(job=None, q="좌석 답을 종합하라", cfg=None):
    """좌석 밖 호출 1회(종합·검증대장·사회자가 쓰는 길) → (ok, out, 이번에 불린 엔진 차례)."""
    n_c = len(SYNTH)
    n_o = {k: len(PROMPTS.get(k, [])) for k in ("codex", "gemini")}
    if job is not None:
        m.JOBS[job["id"]] = job
        m._CALL.job_id = job["id"]
    try:
        ok, out = m.ask_claude(q, 30, dict(cfg or {}))
    finally:
        m._CALL.job_id = None
    seq = ["claude"] * (len(SYNTH) - n_c) + [k for k in ("codex", "gemini") for _ in range(len(PROMPTS.get(k, [])) - n_o[k])]
    return ok, out, seq


def sjob(jid, **r5):
    return dict(id=jid, cfg={}, _r5s=dict(r5))


MODE["claude_limit"] = ""
m._meta_begin()
ok_a, out_a, seq_a = synth_call()
meta_a = m.call_meta()
check("⑦ 기본 — 종합은 Claude(5R 그대로) · 질의 밖 호출도 그대로", ok_a and seq_a == ["claude"] and CX.synth_engine({}) == "claude" and CX.synth_engine(None) == "claude", (ok_a, seq_a))
jb = sjob("synthB", synth_engine="codex")
m._meta_begin()
ok_b, out_b, seq_b = synth_call(jb)
meta_b = m.call_meta()
ok_b2, _, seq_b2 = synth_call(jb)
check("⑦ 호출 칸 synth_engine=codex — 종합·검증대장·사회자를 ChatGPT 가 맡음(Claude 호출 0) · 결과 머리에 알림 1줄(거듭 불러도 한 번)",
      ok_b and seq_b == ["codex"] and seq_b2 == ["codex"] and [x.get("kind") for x in jb["_r5s"].get("synth") or []] == ["pick"]
      and sum(1 for w in jb["_r5s"].get("warns") or [] if w.startswith("ⓘ 종합 엔진 — ChatGPT")) == 1, (seq_b, jb["_r5s"]))
check("⑦ 단계 이름 — 실제로 맡은 엔진(ChatGPT)이 meta 에 남아 단계 이름에 적힘 · Claude 가 맡으면 종전 이름 그대로",
      m.CM.synth_who(meta_b) == "ChatGPT" and m.CM.synth_who(meta_a) == "Claude" and "synth_by" not in meta_a and m.CM.synth_who(None) == "Claude", (meta_a, meta_b))
check("⑦ 종합 엔진 고르기 — 호출 칸이 값 칸보다 앞섬 · 별칭(chatgpt·gpt·google·agy) · 모르는 이름·Perplexity 는 받지 않음(Claude)",
      CX.synth_opt(dict(synth_engine="ChatGPT")) == "codex" and CX.synth_opt(dict(features=dict(synth_engine="agy"))) == "gemini"
      and CX.synth_opt(dict(synth_engine="pplx")) == "" and CX.synth_opt(dict(synth_engine="llama")) == "" and CX.synth_opt({}) == "")
_sa, _ca = m.seat_accounts, m._current_account
m.seat_accounts = lambda key, seats=None: ("CLAUDE_CONFIG_DIR", [("A", ""), ("B", os.path.join(TMP, "acctB"))]) if key == "claude" else ("", [])
m._current_account = lambda env_name, accts: "A"
try:
    MODE["claude_limit"] = "first"
    jc = sjob("synthC")
    ok_c, out_c, seq_c = synth_call(jc)
    acct_c = SYNTH[-1]["acct"]
    MODE["claude_limit"] = "all"
    jd_ = sjob("synthD")
    ok_d, out_d, seq_d = synth_call(jd_)
    with r5s("off"):
        je_ = sjob("synthE")
        ok_e, out_e, seq_e = synth_call(je_)
    m._CALL.in_seat = True
    try:
        ok_f, out_f, seq_f = synth_call(sjob("synthF"))
    finally:
        m._CALL.in_seat = False
    MODE["claude_limit"] = "other"
    jg_ = sjob("synthG")
    ok_g, out_g, seq_g = synth_call(jg_)
finally:
    m.seat_accounts, m._current_account = _sa, _ca
    MODE["claude_limit"] = ""
check("⑦ Claude 한도 → 등록된 다음 계정으로 한 번 다시(좌석과 같은 명부) — 성공 · 그 호출에만 계정 환경 · 결과 머리 「⚠ 종합 계정 전환 — Claude A → B」",
      ok_c and seq_c == ["claude", "claude"] and acct_c == {"CLAUDE_CONFIG_DIR": os.path.join(TMP, "acctB")} and getattr(m._CALL, "acct_env", None) is None
      and [x.get("kind") for x in jc["_r5s"].get("synth") or []] == ["account"] and jc["_r5s"]["synth"][0].get("ok") is True
      and any(w.startswith("⚠ 종합 계정 전환 — Claude A → B · 이유 「") for w in jc["_r5s"].get("warns") or []), (ok_c, seq_c, acct_c, jc["_r5s"]))
check("⑦ 모든 Claude 계정 한도 → 다른 엔진(값 칸 fallback 차례 — ChatGPT)으로 넘겨 종합을 끝냄 · 머리 2줄(계정 전환 실패 · 엔진 전환)",
      ok_d and seq_d == ["claude", "claude", "codex"] and [x.get("kind") for x in jd_["_r5s"].get("synth") or []] == ["account", "engine"]
      and jd_["_r5s"]["synth"][1].get("dst") == "codex" and any("종합 엔진 전환 — Claude → ChatGPT" in w for w in jd_["_r5s"].get("warns") or [])
      and any("전환 뒤에도 실패" in w for w in jd_["_r5s"].get("warns") or []), (ok_d, seq_d, jd_["_r5s"]))
check("⑦ 큰 스위치 끔 · 좌석 호출 안 · 한도 아닌 실패 — 손대지 않음(전환 0 · 실패 그대로 돌려줌)",
      (ok_e, seq_e) == (False, ["claude"]) and "usage limit" in out_e and "synth" not in je_["_r5s"] and (ok_f, seq_f) == (False, ["claude"])
      and (ok_g, seq_g) == (False, ["claude"]) and out_g == "[실패] 시간 초과 300초" and "synth" not in jg_["_r5s"], ((ok_e, seq_e), (ok_f, seq_f), (ok_g, seq_g, out_g)))
_chk = m.ENGINE_DEFS["codex"]["check"]
m.seat_accounts = lambda key, seats=None: ("", [])
m.ENGINE_DEFS["codex"]["check"] = lambda: False
try:
    MODE["claude_limit"] = "all"
    jh_ = sjob("synthH")
    ok_h, out_h, seq_h = synth_call(jh_)
finally:
    m.ENGINE_DEFS["codex"]["check"] = _chk
    m.seat_accounts = _sa
    MODE["claude_limit"] = ""
check("⑦ 넘길 엔진 고르기 — 로그인 안 된 엔진(check 거짓)은 건너뛰고 다음(Gemini) · Perplexity 는 종합에 쓰지 않음 · 등록 계정이 하나면 계정 전환 없이 바로",
      ok_h and seq_h == ["claude", "gemini"] and [x.get("kind") for x in jh_["_r5s"].get("synth") or []] == ["engine"]
      and "pplx" not in (CX.conf("synth").get("fallback") or []), (ok_h, seq_h, jh_["_r5s"]))
MODE["v"] = "research"
MODE["report_fail"] = True
try:
    j_ff, _, _ = run_q(question=Q_LAW, kind="research", kind_reason="회귀 5S", engines=E4, via="API", caller={"track": "5S"})
    j_fp, _, _ = run_q(question="소멸시효는 언제부터 진행하는가", mode="M2", engines=E4, via="API")
    with r5s("off"):
        j_f0, _, _ = run_q(question="소멸시효는 언제부터 진행하는가", mode="M2", engines=E4, via="API")
finally:
    MODE["report_fail"] = False
    MODE["v"] = ""
w_ff = meta_of(j_ff).get("r5s_warns") or []
fin_ff = rd(os.path.join(j_ff["run_dir"], "final.md")) or (j_ff.get("final_md") or "")
check("⑦ 종합이 실패로 끝남 — 결과 머리에 「✗ 종합 실패 — <사유> · 좌석 답은 그대로 있다」 1줄(kind 없는 질의도) · 큰 스위치 끔이면 줄 없음(5R 그대로)",
      j_ff.get("report_status") == "error" and any(w.startswith("✗ 종합 실패 — ") and "한도 소진" in w and "좌석 답은 그대로 있다" in w for w in w_ff)
      and any(w.startswith("✗ 종합 실패 — ") for w in meta_of(j_fp).get("r5s_warns") or []) and "r5s_warns" not in meta_of(j_f0)
      and len(j_ff.get("results") or {}) == 4, (j_ff.get("report_status"), w_ff, meta_of(j_fp).get("r5s_warns"), meta_of(j_f0).get("r5s_warns")))
pay_ff = client.get(f"/api/result/{j_ff['id']}").get_json() or {}
check("⑦ /api/result — 머리 경고에 종합 실패 줄이 실려 화면·MCP 가 그대로 받음",
      any("종합 실패 — " in str(w) for w in (pay_ff.get("warnings") or pay_ff.get("warn_lines") or [])) or "종합 실패 — " in json.dumps(pay_ff, ensure_ascii=False),
      [k for k in pay_ff])

# ═════════════════════════════════ ⑧ 첨부 — 그림은 그림 보는 좌석에 파일째 · 글 형식 넓히기 ═════════════════════════════════
AT = os.path.join(TMP, "attach_src")
SAVE = os.path.join(TMP, "attach_save")
os.makedirs(AT)
PNG = os.path.join(AT, "표 사진.png")
with open(PNG, "wb") as fh:
    fh.write(b"\x89PNG\r\n\x1a\n" + b"\x00fakepng" * 300)
wr(os.path.join(AT, "tool.py"), "def f():\n    return '한글'\n")
with open(os.path.join(AT, "옛표.csv"), "wb") as fh:
    fh.write("이름,값\n홍길동,3\n".encode("cp949"))
wr(os.path.join(AT, "logo.svg"), svg("#123"))
wr(os.path.join(AT, "conf.json"), json.dumps({"열쇠": [1, 2, 3], "name": "설정"}, ensure_ascii=False))
wr(os.path.join(AT, "tr.json"), json.dumps({"translated_text": "번역문 본문"}, ensure_ascii=False))
wr(os.path.join(AT, ".env.yaml"), "TOKEN: x\n")
with open(os.path.join(AT, "bin.log"), "wb") as fh:
    fh.write(b"\x00\x01\x02binary")
with zipfile.ZipFile(os.path.join(AT, "문서.hwpx"), "w") as z:
    z.writestr("Contents/section0.xml", '<?xml version="1.0"?><hs:sec xmlns:hs="s" xmlns:hp="p"><hp:p><hp:run><hp:t>첫 문단이다.</hp:t></hp:run></hp:p>'
                                         '<hp:p><hp:run><hp:t>둘째 </hp:t><hp:t>문단.</hp:t></hp:run></hp:p></hs:sec>')
    z.writestr("Contents/section1.xml", '<hs:sec xmlns:hs="s" xmlns:hp="p"><hp:p><hp:run><hp:t>다음 구역.</hp:t></hp:run></hp:p></hs:sec>')
txt, infos, subs = CM.build_attach([PNG], "M2", E4, save_dir=SAVE)
i0 = infos[0] if infos else {}
blk = subs[0][1] if subs else {}
check("⑧ 그림 첨부 — 그림 보는 3좌석 = 파일 경로 블록(사본은 저장 폴더 _attach/img_<해시>.png · 경로에 한글 없음) · Perplexity = 「받지 못했다」 블록",
      i0.get("image") is True and {k: v["mode"] for k, v in (i0.get("seats") or {}).items()} == dict(claude="image_file", codex="image_file", gemini="image_file", pplx="image_none")
      and os.path.isfile(i0.get("full_path", "")) and os.path.basename(i0["full_path"]) == f"img_{i0['sha16']}.png" and i0["full_path"].isascii()
      and all(f"경로: {i0['full_path']}" in blk[k] and "그림으로 직접 열어 보고" in blk[k] for k in ("claude", "codex", "gemini"))
      and "이 좌석은 그림을 받지 못했다" in blk["pplx"] and "경로:" not in blk["pplx"] and "=== 첨부(그림): 표 사진.png ===" in txt
      and "Perplexity 좌석은 받지 못했다" in txt, (i0, {k: v[:120] for k, v in blk.items()}))
check("⑧ 좌석 읽기 폴더 — 그림 받은 좌석에는 그 폴더를 열어 줌(--add-dir) · 못 받은 좌석은 빈 값",
      CM.attach_seat_dir(dict(attach_info=infos), "claude") == os.path.dirname(i0.get("full_path", "x")) and CM.attach_seat_dir(dict(attach_info=infos), "pplx") == "")
_v = CX.val
CX.val = lambda *pth, default=None: (0.00001 if pth == ("attach", "image_max_mb") else _v(*pth, default=default))
try:
    t_big, i_big, s_big = CM.build_attach([PNG], "M2", E4, save_dir=SAVE)
finally:
    CX.val = _v
check("⑧ 그림 상한(값 칸 image_max_mb) 넘으면 전달하지 않고 사유 — 「(읽지 못함 — 그림이 상한 …MB 를 넘음)」", "읽지 못함 — 그림이 상한" in t_big and not s_big, t_big)
rt = {n: CM.read_text(os.path.join(AT, n)) for n in ("tool.py", "옛표.csv", "logo.svg", "conf.json", "tr.json", "문서.hwpx", ".env.yaml", "bin.log")}
check("⑧ 글 첨부 형식 넓히기 — 코드(.py) · CP949 csv(한글 그대로) · svg(소스) · 일반 json(원문) · hwpx(문단) / 번역 산출물 json 은 종전 그대로",
      rt["tool.py"] == ("def f():\n    return '한글'\n", "") and rt["옛표.csv"] == ("이름,값\n홍길동,3\n", "") and rt["logo.svg"][0].startswith("<svg") and not rt["logo.svg"][1]
      and "열쇠" in rt["conf.json"][0] and not rt["conf.json"][1] and rt["tr.json"] == ("번역문 본문", "")
      and "첫 문단이다." in rt["문서.hwpx"][0] and "둘째 문단." in rt["문서.hwpx"][0] and "다음 구역." in rt["문서.hwpx"][0] and not rt["문서.hwpx"][1], rt)
check("⑧ 읽지 않는 것 — .env 계열 이름(.env.yaml) · NUL 이 든 바이너리(.log) = 「지원하지 않는 형식」",
      rt[".env.yaml"] == ("", "지원하지 않는 형식") and rt["bin.log"][0] == "" and rt["bin.log"][1].startswith("지원하지 않는 형식"), (rt[".env.yaml"], rt["bin.log"]))
with r5s("off"):
    rt0 = {n: CM.read_text(os.path.join(AT, n)) for n in ("tool.py", "옛표.csv", "conf.json", "문서.hwpx", "tr.json")}
    t_off, i_off, s_off = CM.build_attach([PNG], "M2", E4, save_dir=SAVE)
check("⑧ 큰 스위치 끔 — 종전 그대로(코드·csv·hwpx·그림 = 지원하지 않는 형식 · 일반 json = 빈 글 · 번역 산출물 json = 본문)",
      all(rt0[n] == ("", "지원하지 않는 형식") for n in ("tool.py", "옛표.csv", "문서.hwpx")) and rt0["conf.json"] == ("", "") and rt0["tr.json"] == ("번역문 본문", "")
      and "읽지 못함 — 지원하지 않는 형식" in t_off and not s_off and not i_off[0].get("image"), (rt0, t_off))
MODE["v"] = ""
j_i, p_i, _ = run_q(question="첨부 그림의 표에서 합계를 읽어 줘", mode="M2", engines=E4, via="API", files=[PNG, os.path.join(AT, "tool.py")])
m_i = meta_of(j_i)
c_cl = [c for c in CFGS.get("claude", []) if c.get("_attach_dir")]
check("⑧ 질의 끝까지 — Claude·ChatGPT·Gemini 지시문에 그림 경로 · Perplexity 지시문에 「받지 못했다」 · 코드 첨부는 4좌석 모두 전문 · Claude 좌석에 첨부 폴더 열림",
      all("경로: " in p_i[k][0] and "img_" in p_i[k][0] for k in ("claude", "codex", "gemini")) and "이 좌석은 그림을 받지 못했다" in p_i["pplx"][0]
      and "img_" not in p_i["pplx"][0] and all("return '한글'" in p_i[k][0] for k in E4)
      and c_cl and os.path.isdir(c_cl[-1]["_attach_dir"]) and any(f.startswith("img_") for f in os.listdir(c_cl[-1]["_attach_dir"])),
      ({k: p_i[k][0][-500:] for k in ("claude", "pplx")}, [c.get("_attach_dir") for c in c_cl][-1:]))
check("⑧ 결과 머리 — 「⚠ 그림 첨부 1건 — Perplexity 좌석은 받지 못함(그 좌석의 그림 관련 주장은 근거 부족) · ChatGPT, Claude, Gemini 좌석은 파일을 직접 엶」",
      any(w.startswith("⚠ 그림 첨부 1건 — Perplexity 좌석은 받지 못함") and "파일을 직접 엶" in w for w in m_i.get("r5s_warns") or []), m_i.get("r5s_warns"))
j_i1, _, _ = run_q(question="첨부 그림의 글자를 적어 줘", mode="M1", engines=E4, via="API", files=[PNG])
j_i0, _, _ = run_q(question="안녕", mode="M1", engines=E4, via="API")
h_i1, h_i0, h_i2 = ((client.get(f"/api/result/{j['id']}").get_json() or {}).get("head") or [] for j in (j_i1, j_i0, j_i))
check("⑧ M1(결과 머리 없음) — 그림을 못 받은 좌석 줄이 /api/result 의 head 로 부른 쪽에 감 · 그림 없는 M1 과 M2 의 head 는 종전 그대로",
      sum("그림 첨부 1건" in x for x in h_i1) == 1 and not any("그림 첨부" in x for x in h_i0 + h_i2), (h_i1, h_i0, h_i2))

# ═════════════════════════════════ ⑨ 입구 — MCP · 명령줄 · /api/kinds · /api/result ═════════════════════════════════
import base64          # noqa: E402
import contextlib      # noqa: E402


def load_mcp(name, settings=None, **env):
    """mcp/council_mcp.py 를 환경 변수를 바꿔 따로 불러온다(큰 스위치·서버 주소·settings 는 불러올 때 한 번 읽는다)."""
    sp_ = os.path.join(TMP, f"{name}_settings.json")
    wr(sp_, json.dumps(settings or {}, ensure_ascii=False))
    env = dict(env, MULTIAI_SETTINGS=sp_)
    old = {k: os.environ.get(k) for k in env}
    for k, v in env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        s_ = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "mcp", "council_mcp.py"))
        mod = importlib.util.module_from_spec(s_)
        s_.loader.exec_module(mod)
        return mod
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def via_client(method, path, body=None, timeout=30, raw=False):
    """MCP·명령줄의 HTTP 호출을 시험 앱으로 바로 잇는다(망 0)."""
    r = client.get(path) if method == "GET" else client.post(path, json=(body if body is not None else {}))
    return r.status_code, (r.get_data(as_text=True) if raw else (r.get_json(silent=True) or {}))


FAR = "http://council.invalid:8787"
MC = load_mcp("cmcp_on", MULTIAI_R5S="on", MULTIAI_BASE=None)
MC0 = load_mcp("cmcp_off", MULTIAI_R5S="off", MULTIAI_BASE=None)
MCR = load_mcp("cmcp_far", MULTIAI_R5S="on", MULTIAI_BASE=FAR)
MCR0 = load_mcp("cmcp_far_off", MULTIAI_R5S="off", MULTIAI_BASE=FAR)
MCN = load_mcp("cmcp_far_note", settings=dict(unreachable_note="이 기기 규칙 — 서버가 안 닿으면 30분 뒤 다시 부른다."), MULTIAI_R5S="on", MULTIAI_BASE=FAR)
ORIG = ["council_ask", "council_status", "council_result", "council_resolve", "council_resynth", "council_kinds"]
NEWK = {"expert", "synth_engine", "design_out"}
ask_on = next(t for t in MC.TOOLS if t["name"] == "council_ask")["inputSchema"]["properties"]
ask_off = next(t for t in MC0.TOOLS if t["name"] == "council_ask")["inputSchema"]["properties"]
check("⑨ MCP 도구 목록 — 켬 = 종전 6개 + council_rollback(맨 끝) · 끔 = 종전 6개 그대로(차례 같음) · council_ask 새 칸 3개(expert·synth_engine·design_out)는 켬에만",
      [t["name"] for t in MC.TOOLS] == ORIG + ["council_rollback"] and [t["name"] for t in MC0.TOOLS] == ORIG
      and set(ask_on) - set(ask_off) == NEWK and not (set(ask_off) - set(ask_on)) and "council_rollback" in MC.HANDLERS and "council_rollback" not in MC0.HANDLERS
      and MC.R5S is True and MC0.R5S is False and MC.LOCAL and not MCR.LOCAL, ([t["name"] for t in MC.TOOLS], sorted(set(ask_on) - set(ask_off))))
MSENT = []


def cap_http(method, path, body=None, timeout=30, raw=False):
    MSENT.append((method, path, body))
    return 200, dict(job="abc123", mode="M2")


for _M in (MC, MC0):
    _M._ensure = lambda: None
    _M._http = cap_http
A5 = dict(question="q", kind="research", expert="law_kr+maritime", synth_engine="codex", design_out="/srv/out")
MC.tool_ask(dict(A5))
b_on = MSENT[-1][2]
MC0.tool_ask(dict(A5))
b_off = MSENT[-1][2]
MC.tool_ask(dict(question="q", mode="M2"))
b_plain = MSENT[-1][2]
check("⑨ MCP council_ask — 켬 = 새 칸 3개를 몸통에 실어 보냄 · 끔 = 싣지 않음(그 밖의 몸통은 같음) · kind 없는 호출의 몸통 칸은 종전 6개 그대로",
      b_on.get("expert") == "law_kr+maritime" and b_on.get("synth_engine") == "codex" and b_on.get("design_out") == "/srv/out"
      and not (NEWK & set(b_off)) and {k: v for k, v in b_on.items() if k not in NEWK} == b_off
      and sorted(b_plain) == sorted(["question", "mode", "verify", "engines", "via", "caller"]), (sorted(b_on), sorted(b_off), sorted(b_plain)))
zb = MC._bundle_zip([TARGET])
zn = zipfile.ZipFile(io.BytesIO(base64.b64decode(zb))).namelist()
check("⑨ MCP 첨부 묶음(bundle_paths) — .env 는 지금처럼 묶음에 넣지 않음(사용자 12-23 결정 · 5S 가 손대지 않음)",
      ".env" not in zn and not any(os.path.basename(n).lower().startswith(".env") for n in zn) and "calc.py" in zn, zn)
# MCP 한 바퀴 — 묻기(engineers · 원 대상 반영) → 결과(r5s 칸) → 반영 기록 → 되돌리기 (HTTP 는 시험 앱으로 바로)
MC._http = via_client
T_MCP = make_target("target_mcp", big=False)
h_mcp, _ = CE.tree_hash(T_MCP)
MODE["v"] = ""
o_m = MC.tool_ask(dict(question="calc.py 의 add 가 틀렸다 — 테스트가 통과하게 고쳐라", kind="engineers", kind_reason="회귀 5S — MCP 한 바퀴", target=T_MCP,
                       verify_cmd=VCMD, pack="coding", caller=dict(track="5S")))
j_mc = wait_done(o_m["run_id"])
res_m = MC.tool_result(dict(run_id=o_m["run_id"]))
r5_m = res_m.get("r5s") or {}
fixed_m = rd(os.path.join(T_MCP, "calc.py"))
lst_m = MC.tool_rollback({})
check("⑨ MCP 한 바퀴 ① — council_ask(engineers · target) → council_result 에 r5s 칸(전문가 팩 · apply.done) · 원 대상이 실제로 고쳐짐 · 지난 기록 via = MCP",
      j_mc and j_mc.get("done") and (r5_m.get("apply") or {}).get("done") is True and (r5_m.get("expert") or {}).get("id") == "coding"
      and "return a - b" not in fixed_m and meta_of(j_mc).get("via") == "MCP" and CE.tree_hash(T_MCP)[0] != h_mcp, (r5_m, fixed_m))
check("⑨ MCP 한 바퀴 ② — council_rollback(run_id 없음) = 반영 기록 목록에 이 run(상태 applied) + 쓰는 법 1줄",
      any(x.get("run_id") == o_m["run_id"] and x.get("state") == "applied" for x in lst_m.get("applied") or [])
      and "council_rollback(run_id=" in (lst_m.get("note") or ""), {k: v for k, v in lst_m.items() if k != "applied"})
rb_h = MC.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "council_rollback", "arguments": {"run_id": o_m["run_id"]}}})
rb_s = ((rb_h or {}).get("result") or {}).get("structuredContent") or {}
check("⑨ MCP 한 바퀴 ③ — tools/call council_rollback(run_id) → 원 대상이 반영 전 그대로(해시 같음) · 「되돌림 끝」 안내 · isError 거짓",
      (rb_h.get("result") or {}).get("isError") is False and rb_s.get("ok") is True and rb_s.get("state") == "rolled_back"
      and str(rb_s.get("note") or "").startswith("되돌림 끝") and CE.tree_hash(T_MCP)[0] == h_mcp and "return a - b" in rd(os.path.join(T_MCP, "calc.py")),
      (rb_h, rd(os.path.join(T_MCP, "calc.py"))))
bad_h = MC.handle({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "council_rollback", "arguments": {"run_id": "nosuchrun"}}})
bad_t = (((bad_h.get("result") or {}).get("content") or [{}])[0]).get("text", "")
check("⑨ MCP 되돌리기 실패 — 없는 run = isError(프로토콜 오류 아님) · 404 사유 글 · 서버가 닿았으므로 「서버 안 닿음」 안내는 붙지 않음",
      (bad_h.get("result") or {}).get("isError") is True and "/api/eng/rollback 404" in bad_t and "서버 안 닿음" not in bad_t, bad_t)
# 서버 안 닿음(원격 모드) — 대체 길 1줄
for _M in (MCR, MCR0, MCN):
    _M._alive = lambda: False
un_h = MCR.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "council_ask", "arguments": {"question": "q"}}})
un_t = (((un_h.get("result") or {}).get("content") or [{}])[0]).get("text", "")
un0_h = MCR0.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "council_ask", "arguments": {"question": "q"}}})
un0_t = (((un0_h.get("result") or {}).get("content") or [{}])[0]).get("text", "")
unn_h = MCN.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "council_status", "arguments": {"run_id": "x"}}})
unn_t = (((unn_h.get("result") or {}).get("content") or [{}])[0]).get("text", "")
ini_r = (MCR.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) or {}).get("result", {}).get("instructions", "")
ini_l = (MC.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) or {}).get("result", {}).get("instructions", "")
ini_0 = (MCR0.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) or {}).get("result", {}).get("instructions", "")
check("⑨ MCP 서버 안 닿음(원격) — 실패 글에 「[서버 안 닿음 — 대체 길]」 1줄(다시 부르기 · 이 기기에 앱을 따로 띄우지 않기 · 「합의부 미경유」 표시) · 접속 안내에도 같은 줄",
      (un_h.get("result") or {}).get("isError") is True and un_t.startswith("[실패] Unreachable: 합의부 서버(" + FAR + ")에 닿지 않음")
      and "\n[서버 안 닿음 — 대체 길] " + MCR.UNREACHABLE_RULE in un_t and "이 기기에 합의부 앱을 따로 띄우지 않는다" in un_t and "합의부 미경유" in un_t
      and MCR.UNREACHABLE_RULE in ini_r and MCR.UNREACHABLE_RULE not in ini_l, (un_t, ini_r[-200:]))
check("⑨ MCP 서버 안 닿음 — 큰 스위치 끔 = 종전 글 그대로(RuntimeError · 안내 줄 없음) · settings.json unreachable_note 로 그 기기 규칙을 바꿔 적음",
      un0_t.startswith("[실패] RuntimeError: 합의부 서버(") and "대체 길" not in un0_t and MCR0.UNREACHABLE_RULE not in ini_0
      and unn_t.endswith("[서버 안 닿음 — 대체 길] 이 기기 규칙 — 서버가 안 닿으면 30분 뒤 다시 부른다."), (un0_t, unn_t))
kd_r = MCR.tool_kinds({})
kd_0 = MCR0.tool_kinds({})
check("⑨ MCP council_kinds 서버 안 닿음 — 이 파일의 표를 돌려주고 note 끝에 대체 길(끔 = 종전 note) · 종류 5개 그대로",
      "서버 안 닿음(Unreachable) — 이 파일의 표만 · " + MCR.UNREACHABLE_RULE == kd_r.get("note") and kd_0.get("note") == "서버 안 닿음(RuntimeError) — 이 파일의 표만"
      and [k["kind"] for k in kd_r.get("kinds") or []] == [k["kind"] for k in kd_0.get("kinds") or []] and len(kd_r.get("kinds") or []) == 5, (kd_r.get("note"), kd_0.get("note")))
check("⑨ MCP 종류 안내 글 — 켬 = 「회차 5S 전문가 팩」·원 대상 반영·가명화 기본 끔 안내 · 끔 = 종전 글(「원 저장소 쓰기 0 — 반영은 부른 쪽」·「가명화 켬 그대로」)",
      "회차 5S 전문가 팩" in MC.KIND_GUIDE and "council_rollback(run_id)" in MC.KIND_GUIDE and "가명화는 기본 끔" in MC.KIND_GUIDE
      and "회차 5S" not in MC0.KIND_GUIDE and "원 저장소 쓰기 0 — 반영은 부른 쪽" in MC0.KIND_GUIDE and "가명화 켬 그대로" in MC0.KIND_GUIDE, MC.KIND_GUIDE[-300:])
# 명령줄
import council as _CLI                                                     # noqa: E402
_o1, _o2 = _CLI.ensure_app, _CLI._http
CSENT = []


def cli_http(method, path, body=None, *x, **k):
    CSENT.append((method, path, body))
    if path == "/api/ask":
        return 400, {"error": "시험 — 보내지 않음"}
    return via_client(method, path, body)


def jtail(text):
    """명령줄이 찍은 JSON — 시험에서는 앱 기록 줄이 같은 표준 출력에 섞이므로 「{」 로 시작하는 줄부터 읽는다."""
    L = text.splitlines()
    i = next((n for n, ln in enumerate(L) if ln.strip() == "{"), None)
    try:
        return json.loads("\n".join(L[i:])) if i is not None else {}
    except ValueError:
        return {}


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = _CLI.main(list(argv))
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


_CLI.ensure_app = lambda *x, **k: (True, "")
_CLI._http = cli_http
try:
    cli("ask", "--kind", "research", "-q", "시험", "--expert", "law_kr+maritime", "--synth-engine", "codex", "--features", "apply=false,source_tiers=on,expert=law_intl")
    c1 = CSENT[-1][2]
    cli("ask", "--kind", "engineers", "-q", "고쳐라", "--target", T_MCP, "--verify-cmd", VCMD, "--pack", "coding")
    c2 = CSENT[-1][2]
    cli("ask", "--kind", "design", "-q", "로고", "--design-form", "svg", "--design-out", os.path.join(TMP, "cli_out"))
    c3 = CSENT[-1][2]
    cli("ask", "-q", "평범한 질문", "--mode", "M2")
    c4 = CSENT[-1][2]
    T_CLI = make_target("target_cli", big=False)
    h_cli, _ = CE.tree_hash(T_CLI)
    j_cl, _, _ = run_q(question="calc.py 의 add 가 틀렸다 — 테스트가 통과하게 고쳐라", kind="engineers", kind_reason="회귀 5S — 명령줄", target=T_CLI, verify_cmd=VCMD,
                       pack="coding", caller=dict(track="5S"))
    rc_a, out_a2, _ = cli("applied")
    rc_j, out_j, _ = cli("applied", "--json")
    rc_r, out_r, _ = cli("rollback", j_cl["id"])
    rc_r2, out_r2, _ = cli("rollback", "nosuchrun")
finally:
    _CLI.ensure_app, _CLI._http = _o1, _o2
check("⑨ 명령줄 ask — --expert·--synth-engine·--features(k=v → 참/거짓·글) · --target·--verify-cmd·--pack · --design-form·--design-out 이 몸통 칸으로(경로는 절대 경로)",
      c1.get("expert") == "law_kr+maritime" and c1.get("synth_engine") == "codex" and c1.get("features") == {"apply": False, "source_tiers": True, "expert": "law_intl"}
      and c2.get("target") == os.path.abspath(T_MCP) and c2.get("verify_cmd") == VCMD and c2.get("pack") == "coding"
      and c3.get("design_form") == "svg" and c3.get("design_out") == os.path.abspath(os.path.join(TMP, "cli_out")), (c1, c2, c3))
check("⑨ 명령줄 ask — 새 칸을 안 주면 몸통에 새 칸 없음(kind 없는 호출 몸통 = 종전 7개 칸 그대로)",
      sorted(c4) == sorted(["question", "mode", "verify", "engines", "timeout", "via", "caller"]) and c4.get("via") == "명령줄", sorted(c4))
check("⑨ 명령줄 applied — 반영 기록 표(이 run · 상태 applied · 대상 경로) · --json 은 목록 그대로",
      rc_a == 0 and out_a2.startswith("반영 기록 ") and any(j_cl["id"] in ln and "applied" in ln and T_CLI in ln for ln in out_a2.splitlines())
      and rc_j == 0 and any(x.get("run_id") == j_cl["id"] for x in (jtail(out_j).get("applied") or [])), (rc_a, out_a2[:400]))
check("⑨ 명령줄 rollback <run> — 원 대상이 반영 전 그대로 · 끝 코드 0 · 없는 run 은 끝 코드 1",
      rc_r == 0 and jtail(out_r).get("ok") is True and CE.tree_hash(T_CLI)[0] == h_cli and rc_r2 == 1, (rc_r, out_r[:300], rc_r2, out_r2[:200]))
# /api/kinds · /api/result
kj = client.get("/api/kinds").get_json() or {}
with r5s("off"):
    kj0 = client.get("/api/kinds").get_json() or {}
    plain0 = CK.kind_table_plain()
kl = {k["kind"]: k for k in kj.get("kinds") or []}
kl0 = {k["kind"]: k for k in kj0.get("kinds") or []}
check("⑨ /api/kinds — 켬 = r5s 칸(가명화 기본 끔 · 반영 켬 · 전문가 팩 켬 · 종합 엔진 빈 값) · 끔 = r5s 칸 없음",
      kj.get("r5s") == dict(pseudo_default=False, apply=True, expert=True, synth_engine="") and "r5s" not in kj0, (kj.get("r5s"), "r5s" in kj0))
check("⑨ 종류 설명 글 — 켬 = 바뀐 동작(engineers 「원 대상에 반영(되돌리기)」 · legal 「가명화는 기본 끔」)으로 · 끔 = kinds.yaml 원래 줄 · 고르기 글(guide)도 같음",
      "원 대상에 반영" in kl["engineers"]["desc"] and "원 대상에 반영" not in kl0["engineers"]["desc"] and kl["legal"]["desc"] != kl0["legal"]["desc"]
      and kj0.get("guide") == plain0 == CK.KIND_TABLE_PLAIN and kj.get("guide") == CK.kind_table_plain() != CK.KIND_TABLE_PLAIN
      and kl["research"]["name"] == kl0["research"]["name"] and [k for k in kl] == [k for k in kl0],
      (kl["engineers"]["desc"], kl0["engineers"]["desc"]))
pay_e = client.get(f"/api/result/{j_e['id']}").get_json() or {}
pay_on = client.get(f"/api/result/{j_on['id']}").get_json() or {}
pay_m = client.get(f"/api/result/{j_m['id']}").get_json() or {}
check("⑨ /api/result — 5S 가 한 일이 있는 run 에만 r5s 칸(전문가 팩 · apply · 채택 갈림) · 큰 스위치 끄고 돈 run 에는 칸 없음",
      (pay_e.get("r5s") or {}).get("apply", {}).get("done") is True and (pay_e.get("r5s") or {}).get("expert", {}).get("id") == "coding"
      and (pay_on.get("r5s") or {}).get("expert", {}).get("label") == "국내 법령·판례 · 해상" and "r5s" not in pay_m,
      (pay_e.get("r5s"), pay_on.get("r5s"), "r5s" in pay_m))

# ═════════════════════════════════ ⑩ 꼴 ═════════════════════════════════
NOCLI_LOG = os.environ["MULTIAI_NO_CLI_LOG"]
check("⑩ 실호출 0 — 엔진 CLI 프로세스 0 · MULTIAI_NO_CLI 기록 0(좌석·종합은 모두 가짜 몸통)",
      not CLI_GUARD and not (os.path.isfile(NOCLI_LOG) and rd(NOCLI_LOG).strip()), (CLI_GUARD[:3], rd(NOCLI_LOG)[:300] if os.path.isfile(NOCLI_LOG) else ""))
nd = shutil.which("node")
if nd:
    page = client.get("/").get_data(as_text=True)
    with r5s("off"):
        page0 = client.get("/").get_data(as_text=True)
    for nm, html_ in (("화면(5S 켬)", page), ("화면(5S 끔)", page0)):
        scr = "\n".join(re.findall(r"<script>(.*?)</script>", html_, re.S))
        jp_ = os.path.join(TMP, "chk.js")
        wr(jp_, scr)
        pr = subprocess.run([nd, "--check", jp_], capture_output=True, text=True)
        check(f"⑩ {nm} <script> node --check", pr.returncode == 0 and scr.strip(), pr.stderr[-400:])
else:
    skip("⑩ node --check", "node 없음")
PY_FILES = ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py",
            "council_legal.py", "council_scores.py", "council_iso.py", "council_models.py", "council_dates.py", "council_media.py",
            os.path.join("tools", "media_doctor.py"), "council_expert.py", "council_apply.py")
dup = {}
for f in PY_FILES:
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑩ 파이썬 최상위 이름 중복 0(council_expert·council_apply 포함 15개 파일)", not any(dup.values()), {k: v for k, v in dup.items() if v})
std = set(getattr(sys, "stdlib_module_names", ()) or ())
ext = {}
for f in ("council_expert.py", "council_apply.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            mods.add(n.module.split(".")[0])
    ext[f] = sorted(x for x in mods if std and x not in std and not x.startswith("council") and x != "yaml")
if std:
    check("⑩ 새 모듈 2개는 표준 라이브러리만(더 깔 것 없음 · PyYAML 은 있으면 쓰고 없으면 내장 읽기)", not any(ext.values()), ext)
else:
    skip("⑩ 새 모듈 표준 라이브러리 점검", "이 파이썬에 sys.stdlib_module_names 없음")
olds = sorted(f for f in os.listdir(HERE) if re.fullmatch(r"test_(?:c1s|r5[a-q]\d?)\.py", f))
pin = [f for f in olds if 'os.environ["MULTIAI_R5S"] = "off"' in rd(os.path.join(HERE, f))]
check("⑩ 앞 회차 회귀 19개 파일 — 모두 큰 스위치 끔으로 고정(5S 이전 동작을 그대로 잰다 · 켠 동작은 이 파일이 잰다)", len(olds) == 19 and pin == olds, (len(olds), sorted(set(olds) - set(pin))))
for name, n in (() if os.environ.get("R5S_QUICK") else (("test_r5q.py", 56),)):
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(HERE, name)], capture_output=True, text=True, encoding="utf-8", timeout=12000,
                       env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME", "MULTIAI_SAVE_DIR", "MULTIAI_VAULT", "MULTIAI_MACHINE",
                                                                             "MULTIAI_DRAFT_DIR", "MULTIAI_R5S", "MULTIAI_SETTINGS")})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑩ {name} {n}항 다시 PASS(큰 스위치 끔 · 격리 켬 · 안에서 r5p → … 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))
left = sorted(x for x in set(os.listdir(ROOT)) - ROOT_BEFORE if x not in ("__pycache__", ".pytest_cache"))
check("⑩ 회귀가 앱 폴더에 파일을 남기지 않음(새로 생긴 것 0)", not left, left)
n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
