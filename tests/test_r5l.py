# -*- coding: utf-8 -*-
"""회차 5L 회귀 — 가짜 엔진 · 가짜 원장 · 실호출 0. 실행: python tests/test_r5l.py  (실패 0 이면 rc 0)

항목: ①kind 없음 = 바이트 같은 동작(몸통 그대로 · 좌석 지시문 · 종합 지시문 · meta·색인 칸 없음 · 반박 지시문)
      ②MCP council_kinds(목록·통계·후보·판단표) · council_ask kind/kind_reason · kind 없음 head 1줄 · 도구 차례(앞 5개 그대로)
      ③kind_reason — meta.json · 색인 start 줄 · 지난 기록 · ④suggest 사례표 · ⑤kind 기본값 · 호출자 우선 · 품질 우선
      ⑥준비 중 안내(오류 아님) · ⑦「못 찾음」 구획 해석 · ⑧막힘 릴레이 바퀴·대상 좌석(자기 항목은 자기에게 안 감) · 기계 대조
      ⑨미확인 구획 · 결과 머리 경고 · 찾기 원장 · ⑩decide --check 사례표 · ⑪결정문 틀 · 다수결 금지(갈리면 사람 결정 필요 = 예)
      ⑫accept → 원장 명령 조립(가짜 실행 · 실제 쓰기 0) · ⑬선례 찾기 · 뒤집힘 · ⑭peer_review 끔 = 반박 지시문 바이트 같음 · 켬 = 상호 평가 머리
      ⑮화면 node --check · 최상위 이름 겹침 0 · 실호출 0 · test_r5k 49항 사슬(R5L_QUICK=1 이면 생략).
"""
import ast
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

TMP = tempfile.mkdtemp(prefix="r5l_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
NOCLI_LOG = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = NOCLI_LOG
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CK = m.CM, m.CK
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
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude ══════════════════════════════════════════
PROMPTS, CLI_GUARD, CL, REPORTS = {}, [], [], []
NF_CLAUDE = ("Claude 답: 관리단체 지정 결의 효력정지 가처분이 있었다 [https://example.org/news].\n\n## 못 찾음\n"
             "| 항목 | 시도한 경로 | 필요한 것 |\n|---|---|---|\n| 서울동부지법 가처분 사건번호 | 법원 공고 검색 · 언론 보도 | 사건번호 원문 |\n"
             "| 대구고법 2022. 1. 28. 판결 사건번호 | 종합법률정보 | 판결문 |\n")
NF_PPLX = "Perplexity 답: 보도 있음 https://example.org/a\n\n## 못 찾음\n- KOVO 남자부 구단 수 — 시도: 연맹 누리집 — 필요: 2024 시즌 공식 목록\n"
SEAT_TXT = {
    "claude": "Claude 의 입장: 대법원 2020다12345 판결에 따라 소멸시효는 3년이다.\n\n## 근거\n- 민법 제766조",
    "codex": "ChatGPT 입장 — 2020다12345 판결의 적용은 의문이다. 민법 제766조 제1항.",
    "gemini": "Gemini 입장: 안 날부터 3년 · 민법 제766조.",
    "pplx": "Perplexity 입장: 민법 제766조 — 안 날부터 3년. https://example.org/a",
}
MODE = {"v": "plain"}
RELAY_OUT = {"codex": "| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n"
                      "| 1 | 찾음 | 2024카합10458 | https://example.org/case1 서울동부지법 2024카합10458 | 법원 공고 |\n"
                      "| 3 | 찾음 | 7개 구단 | https://bad.example/kovo | 연맹 |\n",
             "gemini": "| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n| 2 | 못 찾음 | | | 종합법률정보·로앤비 |\n",
             "claude": "| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n| 3 | 못 찾음 | | | KOVO 누리집 |\n",
             "pplx": "| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n| 1 | 못 찾음 | | | 대법원 |\n"}


def seat_answer(key, q):
    if "[막힘 릴레이" in q:
        return RELAY_OUT.get(key, "없음")
    if MODE["v"] == "research":
        return {"claude": NF_CLAUDE, "pplx": NF_PPLX, "codex": "ChatGPT 답 [https://example.org/b]\n\n## 못 찾음\n없음\n",
                "gemini": "Gemini 답 — 못 찾음 구획 없음"}[key]
    if MODE["v"] == "decision":
        return {"claude": "| 선택지 | 장점 | 단점 | 되돌림 비용 |\n|---|---|---|---|\n| ⓐ | 빠름 | 위험 | 큼 |\n\n권고: ⓐ\n확신도: 높음 — 근거",
                "codex": "권고: ⓑ\n확신도: 보통 — 비용", "gemini": "권고: ⓐ\n확신도: 낮음 — 모름",
                "pplx": "권고: ⓑ\n확신도: 보통 — 출처"}[key]
    return SEAT_TXT[key] + "\n"


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return True, seat_answer(key, q)
    return fn


def fake_pplx_body(q, t, c=None):
    PROMPTS.setdefault("pplx", []).append(q)
    return True, seat_answer("pplx", q)


def fake_ask_claude(q, t, c=None):
    kind = "verify" if ("앱이 뽑은 「검증 대상 문장」" in q or "법학 논문의 사실검증 담당" in q) else "other"
    CL.append(dict(kind=kind, q=q))
    if kind == "verify":
        return True, ("| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n"
                      "| V1 | 대법원 2020다12345 | Claude | VERIFIED | [존재만] https://example.org/case |")
    return True, "## 1. 결론\n기타"


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORTS.append(dict(question=question, note=thread_note, kw=list(kw)))
    if kw.get("prompt") is not None:
        ok, out = fake_ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}))
        return ok, out, ""
    if MODE["v"] == "research":
        rep = ("# 최종보고서\n\n## 1. 결론\n- 가처분이 있었다.\n\n## 2. 근거\n- [https://example.org/case1]\n\n"
               "## 3. 미확인\n- 대구고법 판결 사건번호 — 미확인(시도: 종합법률정보)\n- KOVO 구단 수 — 출처 불일치\n\n## 4. 좌석 간 이견\n없음\n")
    elif MODE["v"] == "decision":
        rep = ("# 최종보고서\n\n## 1. 결론\nⓐ 를 권고한다 — 빠르다.\n\n## 2. 선택지 표\n| 선택지 | 장점 |\n|---|---|\n| ⓐ | 빠름 |\n\n"
               "## 5. 사람 결정 필요\n사람 결정 필요: 아니오 — 권고 다수\n\n## 6. 되돌리는 법\n설정 되돌림\n")
    else:
        rep = ("# 최종보고서\n\n## 1. 결론\n- 소멸시효는 안 날부터 3년이다.\n\n## 2. 근거와 쟁점\n본문 근거 [링크](https://example.org/a)\n")
    return True, rep, "# 내부보고서\n시험"


m.ENGINE_DEFS["claude"]["fn"] = fake_seat("claude")
m.ENGINE_DEFS["codex"]["fn"] = fake_seat("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_seat("gemini")
m._ask_pplx_body = fake_pplx_body
m.ask_claude = fake_ask_claude
m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
CM.check_dois = lambda items, timeout=15: items
MC_ROWS = []


def fake_machine(job, rows, oc="", mcpdir=""):
    MC_ROWS.append(len(rows))
    return [dict(r, check=("기계 FAIL — 안 열림" if "bad.example" in r["basis"] else "기계 PASS — URL 열림")) for r in rows]


CM.machine_check_rows = fake_machine


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(list(argv)[:3])
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


m._run_stream = guard_stream
client = m.app.test_client()


def wait_done(jid, sec=90):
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


def rd(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def index_rows():
    p = CM.index_path(m.CFG)
    return [json.loads(x) for x in rd(p).splitlines() if x.strip()]


E4 = ["claude", "codex", "gemini", "pplx"]

# ═════════════════════════════════ ① kind 없음 = 바이트 같은 동작 ═══════════════════════════════════
d0 = {"question": "소멸시효?", "engines": E4, "mode": "M2", "via": "API", "features": {"rebut": True}}
d1, info = CK.apply_kind(d0)
check("apply_kind — kind 없음 = 같은 몸통 객체 그대로 · 정보 빈 dict", d1 is d0 and info == {}, (d1, info))
c0 = m._ask_contract(dict(d0), "소멸시효?")
c1 = m._ask_contract(dict(d0, kind_reason="까닭만"), "소멸시효?")
check("_ask_contract — kind 없으면 질문 글 그대로(역할 지시문 0 · kind_reason 만 와도 그대로)", c0["question"] == "소멸시효?" == c1["question"])
REPORTS.clear()
PROMPTS.clear()
code, r = ask(question="소멸시효 기간은? 대법원 2020다12345 와 민법 제766조를 보라.", engines=E4, mode="M2", via="API")
j = wait_done(r["job"])
rd0 = j.get("run_dir") or ""
meta0 = json.loads(rd(os.path.join(rd0, "meta.json")) or "{}")
st0 = [x for x in index_rows() if x.get("run_id") == r["job"] and x.get("ev") == "start"]
check("kind 없음 — /api/ask 응답에 kind 칸 없음 · job 에 kind 칸 없음", "kind" not in r and not any(k.startswith("kind") for k in j), sorted(r))
check("kind 없음 — 좌석 지시문에 종류 역할·「못 찾음」 지시 없음", all("[합의부 Research" not in q and "[합의부 Decision" not in q
                                                                   for v in PROMPTS.values() for q in v))
check("kind 없음 — 종합 지시문 = 5K 보고서 틀 그대로(종류 틀·릴레이·선례 블록 0)",
      REPORTS and CM.SYNTH_FRAME in REPORTS[-1]["note"] and "[결과 틀 —" not in REPORTS[-1]["note"], REPORTS[-1]["note"][:300] if REPORTS else "")
check("kind 없음 — meta.json 에 5L 칸 0(r5l · kind · r5l_warns) · 색인 start 줄 kind 칸 0",
      not any(k in meta0 for k in ("r5l", "kind", "kind_reason", "r5l_warns", "r5l_relay")) and st0 and "kind" not in st0[0],
      [k for k in meta0 if "r5l" in k or "kind" in k])
check("kind 없음 — 막힘 릴레이·결정 점검 호출 0 · run 폴더에 relay.json·decision.json 없음",
      not j.get("relay_calls") and not os.path.exists(os.path.join(rd0, "relay.json")) and not os.path.exists(os.path.join(rd0, "decision.json")))
check("kind 없음 — r5l 함수 = 빈 값(r5l_frame · r5l_meta · r5l_relay · r5l_finish)",
      CM.r5l_frame(j) == "" and CM.r5l_meta(j) == {} and CM.r5l_relay(j) is None and CM.r5l_finish(j) is None)
jx = dict(question="q", mode="M2", level="deep", features={})
t_a, _ = CM.rebut_prompt(jx, "claude", {"claude": "가", "codex": "나"}, "answer")
t_b, _ = CM.rebut_prompt(dict(jx, features={"peer_review": False}), "claude", {"claude": "가", "codex": "나"}, "answer")
check("⑭ peer_review 끔 = 반박 지시문 바이트 같음(kind 없음 · 끔 명시 둘 다)", t_a == t_b and "익명 상호 평가" not in t_a)
t_c, _ = CM.rebut_prompt(dict(jx, features={"peer_review": True}), "claude", {"claude": "가", "codex": "나"}, "answer")
check("⑭ peer_review 켬(호출자 명시) = 「익명 상호 평가 · 근거 약함」 머리로 바뀜 · 표 머리(REBUT_HEAD_M2) 그대로",
      "[익명 상호 평가]" in t_c and "근거 약함" in t_c and CM.REBUT_HEAD_M2 in t_c, t_c[:400])
jr = dict(jx, kind_used="research", level="deep")
t_d, _ = CM.rebut_prompt(jr, "claude", {"claude": "가", "codex": "나"}, "answer")
check("Research 심화 반박 = 교차 확인 1줄(다른 답 핵심 출처 직접 열기 · 「출처 불일치」) · 상호 평가는 끔",
      "[교차 확인 — 합의부 Research]" in t_d and "익명 상호 평가" not in t_d)
check("peer_review 범위 — 규약으로 켜도 Research 심층 · Decision 정식에만(호출자 명시 없을 때)",
      CM.peer_scope_ok(dict(mode="M2", level="intensive", kind_used="research", features={})) is False)   # 규약 기본 끔

# ═════════════════════════════════ ④ suggest 사례표 ═══════════════════════════════════════════════
SUG = [("관리단체 지정을 다툰 판례 사건번호를 찾아줘", "research"), ("이 조문이 실제로 있는지 원문 확인해 줘", "research"),
       ("ⓐ 와 ⓑ 중 어느 쪽으로 갈지 결정해 줘", "decision"), ("두 방안 중 무엇을 채택할지 권고안을 달라", "decision"),
       ("traceback 이 나는 함수 버그를 고쳐줘", "engineers"), ("화면 레이아웃 배치안을 비교", "design"),
       ("2023년 통계 수치가 몇 건인지 출처와 함께", "research"), ("되돌리기 어려운 구조 변경을 할지 말지", "decision")]
hit = [(q, want, (CK.suggest(q) or [{}])[0].get("kind")) for q, want in SUG]
check(f"④ suggest 사례표 {sum(1 for _, w, g in hit if w == g)}/{len(SUG)} 맞힘(언어모델 0)", all(w == g for _, w, g in hit), [h for h in hit if h[1] != h[2]])
check("④ suggest — 걸린 낱말 없으면 「부르지 않음 후보」 1개", CK.suggest("안녕하세요")[0]["kind"] == "")
check("④ suggest — 첨부 .py → engineers 후보(5M 부터 됨 — 안내 없음)", any(x["kind"] == "engineers" and x["ready"] and not x["note"]   # 5M 사양 변경
                                                                       for x in CK.suggest("이거 봐줘", ["a.py"])))

# ═════════════════════════════════ ⑤ kind 기본값 · 호출자 우선 · ⑥ 준비 중 ══════════════════════════
d, inf = CK.apply_kind({"question": "x", "kind": "research"})
check("⑤ kind=research 기본값 — M2 · 심화 · 4좌석 · relay 끔(5L 측정 — 채택 규칙 미충족) · 검증 켬(붙은 값 = applied)",
      d["mode"] == "M2" and d["level"] == "deep" and d["engines"] == E4 and d["features"] == {"relay": False} and d["verify"] is True
      and set(inf["applied"]) == {"mode", "level", "engines", "features.relay"}, (d, inf))
d, inf = CK.apply_kind({"question": "x", "kind": "결정", "level": "review", "engines": ["claude", "pplx"], "features": {"precedent": False}})
check("⑤ 호출자 값이 이긴다 — 수준·좌석·기능(precedent 끔)은 호출자 · 한국어 kind 「결정」 = decision",
      inf["kind"] == "decision" and d["level"] == "review" and d["engines"] == ["claude", "pplx"] and d["features"]["precedent"] is False
      and d["features"]["rebut_start"] == "after_verify" and "level" in inf["caller"], (d, inf))
try:
    CK.apply_kind({"question": "x", "kind": "없는종류"})
    bad = False
except ValueError:
    bad = True
check("⑤ 모르는 kind = ValueError(→ 400)", bad)
code, rr = ask(question="x", kind="zzz", engines=E4)
check("⑤ /api/ask 모르는 kind = 400 · 오류 글", code == 400 and "kind" in (rr or {}).get("error", ""), (code, rr))
d, inf = CK.apply_kind({"question": "x", "kind": "engineers"})
check("⑥ Engineers — 5M 부터 됨(kind_used=engineers · 안내 없음 · M2) — 5L 「준비 중 → M7」 사양은 5M 이 바꿈",
      inf["ready"] is True and not inf["note"] and d["mode"] == "M2" and inf["kind_used"] == "engineers", (d, inf))
_kk = json.loads(json.dumps(CK.load_kinds(), default=str))       # 5N 사양 변경 — 준비 중 종류가 없어져 legal 을 준비 중으로 바꾼 표로 같은 길을 잰다
_kk["kinds"]["legal"].update(status="soon", fallback="research")
d, inf = CK.apply_kind({"question": "x", "kind": "legal"}, _kk)
check("⑥ 준비 중 종류 → Research 로 돌림(kind_used=research · 안내 1줄) — 5N 부터 legal 됨 · 준비 중으로 바꾼 표로 잼", inf["kind_used"] == "research" and "Research" in inf["note"], inf)

# ═════════════════════════════════ ⑦ 「못 찾음」 구획 ════════════════════════════════════════════
nf = CK.parse_notfound(NF_CLAUDE)
check("⑦ 「## 못 찾음」 표 → 항목 2(항목·시도한 경로·필요한 것)", len(nf) == 2 and nf[0]["tried"].startswith("법원 공고") and nf[1]["need"] == "판결문", nf)
check("⑦ 목록 꼴(- 항목 — 시도: … — 필요: …) 해석", (CK.parse_notfound(NF_PPLX) or [{}])[0].get("tried") == "연맹 누리집", CK.parse_notfound(NF_PPLX))
check("⑦ 「없음」 = 빈 목록 · 구획 없음 = None(지시 안 따름 — 구분)", CK.parse_notfound("답\n\n## 못 찾음\n없음\n") == [] and CK.parse_notfound("구획 없음") is None)

# ═════════════════════════════════ ⑧⑨ Research 실행(가짜) — 릴레이 · 미확인 · 머리 경고 ═════════════
MODE["v"] = "research"
PROMPTS.clear()
REPORTS.clear()
code, r = ask(question="관리단체 지정 다툼 판례 사건번호", kind="research", kind_reason="사건번호 찾기 — 막힘 릴레이", engines=E4, via="API", features={"relay": True},
              caller={"track": "SPORTS-1", "window": "스포츠분쟁"})
check("③ /api/ask kind=research → 200 · 응답 kind·kind_reason·kind_applied", code == 200 and r.get("kind") == "research"
      and r.get("kind_reason", "").startswith("사건번호") and "mode" in (r.get("kind_applied") or {}), r)
j = wait_done(r["job"])
rdir = j.get("run_dir") or ""
meta = json.loads(rd(os.path.join(rdir, "meta.json")) or "{}")
seat_q = [q for k, v in PROMPTS.items() for q in v if "[막힘 릴레이" not in q and "[교차 반박" not in q]
check("② 좌석 지시문 = Research 역할(주장마다 출처 · 「## 못 찾음」 구획 지시) + [질문]", seat_q and all("[합의부 Research — 찾기 지시]" in q and "## 못 찾음" in q
                                                                                    and "[질문]" in q for q in seat_q), len(seat_q))
rel = [(k, q) for k, v in PROMPTS.items() for q in v if "[막힘 릴레이" in q]
check("⑧ 릴레이 1바퀴(심화) — 구조 요청 = 답한 좌석마다 1회(자기 항목을 받은 좌석 없음)",
      len(rel) == 4 and all(("항목 1**" not in q and "항목 2**" not in q) for k, q in rel if k == "claude")
      and all("항목 3**" not in q for k, q in rel if k == "pplx"), [(k, re.findall(r"항목 \d\*\*", q)) for k, q in rel])
ri = j.get("_r5l_relay") or {}
rows = ri.get("rows") or []
fin = {r_["no"]: r_["final"] for r_ in rows if r_.get("helper") == "codex"}
check("⑧ 찾은 값 기계 대조 — 항목 1 찾음(기계 PASS) · 항목 3 틀린 출처(기계 FAIL) · 항목 2 끝까지 못 찾음",
      fin.get(1) == "찾음" and fin.get(3) == "틀린 출처" and ri.get("found") == 1 and ri.get("wrong") == 1 and ri.get("items") == 3, (fin, ri))
check("⑧ 「못 찾음」 구획 없는 좌석(Gemini) = None 표시 · 없음 좌석(ChatGPT) = 0", ri.get("notfound_by_seat", {}).get("gemini") is None
      and ri.get("notfound_by_seat", {}).get("codex") == 0, ri.get("notfound_by_seat"))
check("⑨ 종합 지시문 = Research 결과 틀(결론→근거→미확인) + 릴레이 결과(기계 PASS 만 근거)",
      REPORTS and "[결과 틀 — 합의부 Research]" in REPORTS[-1]["note"] and "[막힘 릴레이 결과" in REPORTS[-1]["note"]
      and CM.SYNTH_FRAME not in REPORTS[-1]["note"], REPORTS[-1]["note"][:300] if REPORTS else "")
fm = rd(os.path.join(rdir, "final.md"))
check("⑨ final.md — 「미확인 — 끝까지 못 찾음」 구획 · 「찾기 원장」 표(항목·누가·바퀴·결과·기계 대조)",
      "## 미확인 — 끝까지 못 찾음" in fm and "## 찾기 원장" in fm and "| 1 |" in fm, fm[-800:])
check("⑨ 결과 머리 경고 — 「⚠ 미확인 n건」 · 「못 찾음 구획 없는 좌석」 · 종류 이름(합의부 Research) 판정 줄",
      re.search(r"⚠ 미확인 \d+건", fm) and "못 찾음」 구획 없는 좌석" in fm and "합의부 Research" in fm.split("<!-- r5k:head:end -->")[0], fm[:900])
check("③ meta.json — kind · kind_reason · kind_applied · r5l 스냅숏 · r5l_relay · unconfirmed_n",
      meta.get("kind") == "research" and meta.get("kind_reason", "").startswith("사건번호") and meta.get("r5l", {}).get("relay") is True
      and (meta.get("r5l_relay") or {}).get("found") == 1 and meta.get("unconfirmed_n", 0) >= 2, {k: meta.get(k) for k in ("kind", "r5l", "r5l_relay", "unconfirmed_n")})
st = [x for x in index_rows() if x.get("run_id") == r["job"] and x.get("ev") == "start"]
check("③ 색인 start 줄 — kind · kind_reason", st and st[0].get("kind") == "research" and st[0].get("kind_reason", "").startswith("사건번호"), st)
check("③ 지난 기록(read_index)에 kind", any(x.get("run_id") == r["job"] and x.get("kind") == "research" for x in CM.read_index(m.CFG)))
check("⑨ 「미확인 n」 = 종합 「미확인」 절만(기계 표와 겹쳐 세지 않음) · 릴레이로도 못 찾은 항목 수 따로", meta.get("unconfirmed_n") == 2
      and any("릴레이로도 못 찾은 항목 2" in w for w in meta.get("r5l_warns") or []), (meta.get("unconfirmed_n"), meta.get("r5l_warns")))
RW = [dict(no=1, final="못 찾음", item="a"), dict(no=1, final="찾음", item="a"), dict(no=2, final="찾음(기계 대조 못 함)", item="b"), dict(no=3, final="틀린 출처", item="c")]
check("⑨ 항목 단위 판정 — 한 좌석이라도 찾으면 풀림(다른 좌석 「못 찾음」 줄이 있어도) · 기계 대조 못 함·틀린 출처는 미확인",
      CK.unresolved_nos(RW) == [2, 3] and "— a ·" not in CK.unresolved_md(RW))
_d = CK.decide_check(reversible="예", scope="한 창", stakes="보통", question="알림 시각")
check("판단표 범위 별칭 — 「한 창」 = 과제(1) · 모름 표시 없음", _d["out"] == "부르지 않음" and not any("모름" in w for w in _d["reason"]), _d["reason"])
_hs = dict(verdict_line="판정 PASS", conclusion=["x"], agree=dict(kind="", issues=0, rows=[]), decide=[], warns=[])
try:
    _hm = CM.head_md(_hs)
except Exception as _e:                      # 머리 구조가 더 많은 칸을 요구하면 실제 run 머리로 대신 본다
    _hm = repr(_e)
check("결과 머리 — 이견 0 인 run 에 「옛 기록」 꼬리 없음", "좌석 간 이견 0" in _hm and "옛 기록" not in _hm, _hm[:300])
check("⑨ relay.json · relay.md 저장(run 폴더)", os.path.isfile(os.path.join(rdir, "relay.json")) and "찾기 원장" in rd(os.path.join(rdir, "relay.md")))
check("⑨ 좌석 호출 상한에 릴레이 함께 셈(relay_calls 4 · 좌석 답 덮지 않음)", len(j.get("relay_calls") or []) == 4
      and "[막힘 릴레이" not in (j["results"]["codex"]["output"] or ""))

# 심층 2바퀴 · 빠름 0바퀴(직접 호출 — 가짜 call · check)
def mk_job(level):
    return dict(id="t" + level, mode="M2", level=level, kind_used="research", features={"relay": True}, engines=E4, question="q",
                cfg=m.CFG, results={k: dict(usable=True, output=seat_answer(k, "q")) for k in E4}, run_dir="")


CALLS = []


def fcall(job, key, prompt, to):
    CALLS.append((key, re.findall(r"항목 (\d+)\*\*", prompt), "[기계 수단" in prompt))
    return True, "| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n", {}, 0.1


jj = mk_job("intensive")
CM.r5l_relay(jj, call=fcall, check=lambda j_, rs: rs)
check("⑧ 심층 = 2바퀴(아무도 못 찾으면 2바퀴째도 같은 항목) · 2바퀴째에만 기계 수단 자리",
      jj["_r5l_relay"]["rounds_done"] == 2 and len(CALLS) == 8 and not any(c[2] for c in CALLS[:4]), CALLS)
CALLS.clear()
jj = mk_job("review")
CM.r5l_relay(jj, call=fcall)
check("⑧ 빠름 = 0바퀴 · 호출 0", jj["_r5l_relay"]["skip"].startswith("수준 review") and not CALLS)

# ═════════════════════════════════ ⑩ decide --check 사례표 ═════════════════════════════════════════
DEC = [(("예", "파일 1", "낮음"), "부르지 않음"), (("예", "과제", "낮음"), "부르지 않음"), (("비용 큼", "과제", "보통"), "빠른 2좌석"),
       (("예", "여러 창", "보통"), "부르지 않음"), (("아니오", "과제", "보통"), "정식 소집(심화)"), (("비용 큼", "여러 창", "보통"), "정식 소집(심화)"),
       (("아니오", "여러 창", "높음"), "정식 소집(심층)"), (("아니오", "사람", "높음"), "정식 소집(심층)"), (("예", "파일 1", "높음"), "빠른 2좌석"),
       (("비용 큼", "사람", "높음"), "정식 소집(심층)")]
got = [(a, w, CK.decide_check(*a)["out"]) for a, w in DEC]
check(f"⑩ 호출 판단표 사례 {sum(1 for _, w, g in got if w == g)}/{len(DEC)} 맞힘(docs/Decision_호출판단표.md 와 같은 표)",
      all(w == g for _, w, g in got), [x for x in got if x[1] != x[2]])
check("⑩ 3-6 규칙 「되돌림 예 + 중요도 높음 아님 = 부르지 않음」 · easy_skip=False 면 종전 점수표(빠른 2좌석)",
      CK.decide_check("예", "여러 창", "보통")["out"] == "부르지 않음" and CK.decide_check("예", "여러 창", "보통", easy_skip=False)["out"] == "빠른 2좌석"
      and CK.decide_check("예", "파일 1", "높음")["out"] == "빠른 2좌석")
check("⑩ 사용량 낮으면 한 단 낮춤 + 경고 · 모르면 「사용량 모름」", CK.decide_check("아니오", "여러 창", "보통", usage={"codex": {"used": 92}})["out"] == "정식 소집(심화)"
      and "한 단 낮춤" in " ".join(CK.decide_check("아니오", "여러 창", "보통", usage={"codex": {"used": 92}})["reason"])
      and CK.decide_check("예", "파일 1", "낮음")["usage"] == "사용량 모름")
LED = [dict(id="L1", kind="결정", summary="볼트 원장 형식은 jsonl 덧붙이기로 유지한다", window="개선"),
       dict(id="L2", kind="결정", summary="합의부 반박 시작 위치를 검증대장 뒤로 바꾼다"),
       dict(id="L3", kind="변경", supersedes="L2", summary="반박 시작 위치 다시 나란히")]
for x in LED:
    x["_superseded"] = x["id"] in ("L2",)
check("⑩ 원장에 같은 결정 → 「선례 따름 — L1」", CK.decide_check("비용 큼", "과제", "보통", question="볼트 원장 형식을 jsonl 덧붙이기로 유지할지", ledger=LED)["out"] == "선례 따름")
check("⑩ 뒤집힌 원장 결정(L2 — 변경 L3)은 선례로 쓰지 않음", CK.decide_check("비용 큼", "과제", "보통", question="합의부 반박 시작 위치를 검증대장 뒤로 바꿀지",
                                                                    ledger=LED)["out"] != "선례 따름")
code, dd = client.post("/api/decide", json=dict(reversible="아니오", scope="여러 창", stakes="높음", question="x")).status_code, None
check("⑩ /api/decide 200", code == 200)
cp = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "council.py"), "decide", "--check", "--reversible", "예", "--scope", "파일 1",
                     "--stakes", "낮음", "-q", "작은 선택"], capture_output=True, text=True, encoding="utf-8", timeout=60,
                    env=dict(os.environ, MULTIAI_BASE="http://127.0.0.1:9"))
check("⑩ council.py decide --check(앱 없음 → 로컬) = JSON 1줄 + 「부르지 않음 … 원장 1줄」", cp.returncode == 0 and "부르지 않음" in cp.stdout
      and "원장 1줄" in cp.stdout, cp.stdout + cp.stderr)

# ═════════════════════════════════ ⑪ Decision 실행(가짜) — 결정문 틀 · 다수결 금지 · 선례집 ═══════════
MODE["v"] = "decision"
REPORTS.clear()
PROMPTS.clear()
code, r = ask(question="ⓐ 지금 바꾼다 ⓑ 다음 회차로 미룬다 — 어느 쪽?", kind="decision", kind_reason="되돌리기 어려운 선택", engines=E4, via="MCP",
              caller={"track": "5L", "window": "합의부시험"})
j = wait_done(r["job"])
rdir = j.get("run_dir") or ""
fm = rd(os.path.join(rdir, "final.md"))
seat_q = [q for k, v in PROMPTS.items() for q in v if "[교차 반박" not in q]
check("⑪ 좌석 지시문 = Decision 역할(선택지 표 · 되돌림 비용 · 「권고:」·「확신도:」 줄)", seat_q and all("[합의부 Decision — 결정 지시]" in q and "권고: ⓐ" in q for q in seat_q))
check("⑪ 종합 지시문 = 결정문 틀(선택지 표 · 반대 의견 · 사람 결정 필요 · 되돌리는 법 · 다수결 금지)",
      REPORTS and all(x in REPORTS[-1]["note"] for x in ("[결과 틀 — 결정문]", "반대 의견", "사람 결정 필요", "되돌리는 법", "다수결")))
check("⑪ 좌석 권고 갈림(ⓐ 2 · ⓑ 2) → 결정문이 「아니오」여도 기계가 「사람 결정 필요 = 예」 머리 · ★다수결 금지 표시",
      "사람 결정 필요 = 예" in fm and "다수결 금지" in fm, fm[:1200])
dj = json.loads(rd(os.path.join(rdir, "decision.json")) or "{}")
check("⑪ decision.json — 좌석 권고·확신도 · split · override", dj.get("split") is True and dj.get("override") is True
      and dj["recs"]["claude"]["rec"] == "ⓐ" and dj["recs"]["claude"]["conf"] == "높음", dj)
check("⑤ MCP 경로 품질 우선 그대로(kind 위에 · 반박 시작 = 종류 기본 after_verify)", (j.get("quality_first") or {}).get("on") and j.get("rebut_start_used") == "after_verify",
      (j.get("quality_first"), j.get("rebut_start_used")))
pl = CK.prec_load(CK.prec_path(VAULT))
check("⑬ 선례집 precedents.jsonl 에 이 결정 1줄(질문 = 원 질문 · 역할 글 없음 · track 5L)", any(p.get("run_id") == r["job"] and p.get("track") == "5L"
                                                                                       and "합의부 Decision" not in p.get("q", "") for p in pl), pl)

# ═════════════════════════════════ ⑫ accept → 원장 명령(가짜 실행) ═══════════════════════════════
RUNS = []


def fake_runner(argv):
    RUNS.append(argv)
    return 0, '{"id": "LED-TEST-1", "kind": "결정"}'


CM._run_ledger = fake_runner
w_before = sorted(os.listdir(os.path.join(VAULT, "_state", "ledger", "w")))
rr = client.post("/api/resolve", json=dict(run_id=r["job"], issues=[], status="채택", why="결정문 권고 따름", accept="받아들임",
                                           caller={"window": "스포츠분쟁", "track": "SPORTS-1"})).get_json()
a0 = RUNS[-1] if RUNS else []
check("⑫ accept=받아들임 → ledger.py add --kind 결정 · --window 부른 창 · --agent claude-code · --source run 경로 · --json",
      a0 and a0[a0.index("--kind") + 1] == "결정" and a0[a0.index("--window") + 1] == "스포츠분쟁" and a0[a0.index("--agent") + 1] == "claude-code"
      and "runs" in a0[a0.index("--source") + 1] and "--json" in a0 and a0[a0.index("--summary") + 1].startswith("합의부 결정문 받아들임:"), a0)
check("⑫ 응답 accept.ledger.id · 선례집 받아들임 줄(ledger_id)", (rr.get("accept") or {}).get("ledger", {}).get("id") == "LED-TEST-1"
      and any(p.get("run_id") == r["job"] and p.get("ledger_id") == "LED-TEST-1" for p in CK.prec_load(CK.prec_path(VAULT))), rr)
n_runs = len(RUNS)
rr2 = client.post("/api/resolve", json=dict(run_id=r["job"], issues=[], status="보류", why="다르게 정함", accept="다르게 정함")).get_json()
check("⑫ accept=다르게 정함 → 원장 명령 0 · 실제 원장 쓰기 0(w/ 폴더 그대로)", len(RUNS) == n_runs and (rr2.get("accept") or {}).get("accept") == "다르게 정함"
      and sorted(os.listdir(os.path.join(VAULT, "_state", "ledger", "w"))) == w_before, rr2)
check("⑫ accept 잘못된 값 = 400", client.post("/api/resolve", json=dict(run_id=r["job"], issues=[], why="x", accept="몰라")).status_code == 400)

# ═════════════════════════════════ ⑬ 선례 찾기 · 뒤집힘 ═════════════════════════════════════════
PR = [dict(run_id="aaa1111111", q="합의부 반박 시작 위치를 바꿀지", decision="검증대장 뒤로", track="5E", ledger_id="L2"),
      dict(run_id="bbb2222222", q="볼트 원장 형식 유지", decision="jsonl 유지", track="VAULT", ledger_id="L1")]
h = CK.find_precedents("합의부 반박 시작 위치를 검증대장 뒤로 바꿀지", PR, track="5E", ledger=LED)
check("⑬ 가까운 선례(글 겹침 + 같은 트랙) · 원장 변경 L3 가 L2 를 뒤집음 → reversed=True", h and h[0]["run_id"] == "aaa1111111" and h[0]["reversed"]
      and h[0]["reversed_by"] == "L3", h)
check("⑬ 선례 블록 = 좌석 지시문용(뒤집힘 표시)", "원장에서 뒤집힘" in CK.precedent_block(h))
CK.prec_add(dict(ev="run", run_id="ccc3333333", q="ⓐ 지금 바꾼다 ⓑ 다음 회차로 미룬다 — 어느 쪽?", decision="ⓐ", track="5L"), CK.prec_path(VAULT))
PROMPTS.clear()
code, r3 = ask(question="ⓐ 지금 바꾼다 ⓑ 다음 회차로 미룬다 — 어느 쪽?", kind="decision", engines=E4, via="API", caller={"track": "5L"})
j3 = wait_done(r3["job"])
check("⑬ 다음 Decision 질의 — 선례 블록이 좌석 지시문에 · 응답 precedents", r3.get("precedents") and any("[선례 — 합의부 선례집" in q for v in PROMPTS.values() for q in v),
      r3.get("precedents"))

# 옛 run 메우기(색인의 결정 성격 run 만 · 시험·이미 있는 run 제외 · 결론 못 읽으면 넣지 않음)
BF = os.path.join(VAULT, "_state", "council", "runs")
for rid, mode, tr, body in (("bf00000001", "M7", "SPORTS-1", "# 최종보고서\n\n## 1. 결론\nⓐ 안을 채택한다.\n"), ("bf00000002", "M1", "SPORTS-1", "x"),
                            ("bf00000003", "M7", "TEST", "## 1. 결론\nⓑ\n"), ("bf00000004", "M7", "5J", "## 1. 결론\nⓑ\n"),
                            ("bf00000005", "M7", "DRAFTING", "> **⚠ 경고**\n\n아래 문제에 대한 조언을 번호 목록으로 써라.\n")):
    os.makedirs(os.path.join(BF, "r_" + rid), exist_ok=True)
    open(os.path.join(BF, "r_" + rid, "final.md"), "w", encoding="utf-8").write(body)
    open(os.path.join(BF, "r_" + rid, "question.md"), "w", encoding="utf-8").write("# 질문\n\n아래 문제에 대한 조언을 번호 목록으로 써라.\n\n[입력]\n원장 형식을 바꿀지")
IR = [dict(ev="start", run_id=r, mode=md, caller=dict(track=t), q="q", run_dir="r_" + r) for r, md, t in
      (("bf00000001", "M7", "SPORTS-1"), ("bf00000002", "M1", "SPORTS-1"), ("bf00000003", "M7", "TEST"), ("bf00000004", "M7", "5J"), ("bf00000005", "M7", "DRAFTING"))] \
    + [dict(ev="end", run_id=r, state="끝") for r in ("bf00000001", "bf00000002", "bf00000003", "bf00000004", "bf00000005")]
bf = CK.prec_backfill(VAULT, IR, write=True)
pl2 = {p_["run_id"]: p_ for p_ in CK.prec_load(CK.prec_path(VAULT))}
check("⑬ 옛 run 메우기 — 결정 성격(M7) 1건만 · M1 제외 · TEST·합의부 회차 제외 · 결론 대신 질문 = 넣지 않음 · 질문은 역할 지시문 뗌",
      bf["added"] == 1 and bf["decision_like"] == 4 and pl2.get("bf00000001", {}).get("decision", "").startswith("ⓐ 안을 채택")
      and pl2["bf00000001"].get("q") == "원장 형식을 바꿀지" and "bf00000005" not in pl2 and CK.prec_backfill(VAULT, IR, write=False)["added"] == 0, (bf, pl2.get("bf00000001")))

# ═════════════════════════════════ ② MCP ═══════════════════════════════════════════════════════
spec3 = importlib.util.spec_from_file_location("council_mcp_t", os.path.join(ROOT, "mcp", "council_mcp.py"))
mc = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mc)
mc._ensure = lambda: None


def mc_http(method, path, body=None, timeout=30, raw=False):
    rr_ = client.post(path, json=body) if method == "POST" else client.get(path)
    if raw:
        return rr_.status_code, rr_.get_data(as_text=True)
    return rr_.status_code, (rr_.get_json() or {})


mc._http = mc_http
names = [t["name"] for t in mc.TOOLS]
check("② MCP 도구 council_kinds(목록 끝 · 처리기) · 앞 5개 차례 그대로", names[:5] == ["council_ask", "council_status", "council_result", "council_resolve",
                                                                               "council_resynth"] and names[-1] == "council_kinds" and "council_kinds" in mc.HANDLERS, names)
ask_t = next(t for t in mc.TOOLS if t["name"] == "council_ask")
check("② council_ask 설명 = 종류 고르기 표 + 「질의마다 kind 를 스스로 골라」 · 칸 kind(enum 5) · kind_reason",
      "질의마다 kind 를 스스로 골라" in ask_t["description"] and ask_t["inputSchema"]["properties"]["kind"]["enum"] == list(mc.KINDS)
      and "kind_reason" in ask_t["inputSchema"]["properties"])
kd = mc.tool_kinds(dict(question="판례 사건번호를 찾아줘", decide=dict(reversible="예", scope="파일 1", stakes="낮음")))
check("② council_kinds — 목록(쓸 수 있는지) · 통계 · 깊이 · suggest 후보 · decide 판단", [x["kind"] for x in kd["kinds"]] == list(CK.KIND_ORDER)
      and kd["kinds"][0]["status"] == "ready" and "stats" in kd and len(kd["depths"]) == 3 and kd["suggest"][0]["kind"] == "research"
      and kd["decide"]["out"] == "부르지 않음", {k: kd.get(k) for k in ("suggest", "decide")})
MODE["v"] = "plain"
ta = mc.tool_ask(dict(question="x", mode="M1", engines=["pplx"]))
check("② council_ask kind 없음 = 종전 동작 + head 「kind 미지정 — council_kinds 를 보고 고를 것」 1줄", ta["head"] == [mc.NO_KIND_LINE] and ta["mode"] == "M1"
      and "kind" not in ta, ta["head"])
wait_done(ta["run_id"])
tb = mc.tool_ask(dict(question="x", kind="research", kind_reason="찾기", level="review", engines=["pplx", "claude"]))
jb = wait_done(tb["run_id"])
check("② council_ask kind=research — 모드는 종류 기본(M2) · 수준·좌석 = 준 값 · 응답 kind·kind_reason", tb["mode"] == "M2" and tb["level"] == "review"
      and tb.get("kind") == "research" and tb.get("kind_reason") == "찾기" and mc.NO_KIND_LINE not in tb["head"], tb)
tc = mc.tool_ask(dict(question="x", kind="legal", legal=dict(legal_mode="review"), engines=["pplx", "claude"]))   # 5N 사양 변경 — legal 됨(서면 검토 = M7 그대로)
wait_done(tc["run_id"])
check("⑥ MCP legal(5N 부터 됨) → 「준비 중」 안내 없음 · 서면 검토 = M7 · 오류 아님", not any("준비 중" in h for h in tc["head"]) and tc["mode"] == "M7", (tc["head"], tc["mode"]))

# ═════════════════════════════════ ⑮ 화면 · 이름 · 실호출 0 · 사슬 ═══════════════════════════════
html = client.get("/").get_data(as_text=True)
check("⑮ 화면 — 종류 띠(Research · Decision · Engineers·Design 됨(5M) · Legal 됨(5N) · 직접 설정) · 깊이 3단 · 「자세히」 · 판단표", all(x in html for x in (
    'id="kindbar"', 'data-k="research"', 'data-k="decision"', 'class="kb" data-k="engineers"', 'class="kb" data-k="legal"', ">직접 설정<", 'id="kdepth"', 'id="kmore"', 'id="kd-go"')))
check("⑮ 화면 — 깊이 단추는 .seg 와 다른 이름(보기 전환 .seg button 과 섞이지 않음)", 'class="kseg"' in html and 'class="seg" id="kdepth"' not in html)
if shutil.which("node"):
    js = "\n;\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    jf = os.path.join(TMP, "PAGE.js")
    open(jf, "w", encoding="utf-8").write(js)
    p = subprocess.run(["node", "--check", jf], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("⑮ PAGE <script> 통째 node --check PASS", p.returncode == 0 and len(js) > 50, (p.stderr or "")[-300:])
else:
    skip("node --check", "node 없음(이 기기)")
pjs = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
fn_names = re.findall(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", m.PAGE, re.M)   # 화면 제 함수만(안에 넣은 부품의 이름은 부품 안에 갇혀 있다)
check("⑮ 화면 함수 이름 중복 0(kindSet·kindInfo·kindDepth 포함)", not sorted({n for n in fn_names if fn_names.count(n) > 1})
      and {"kindSet", "kindInfo", "kindDepth"} <= set(fn_names))
py_dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    py_dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑮ 파이썬 최상위 이름 중복 0(council_modes · app · mcp · council_kinds · council)", not any(py_dup.values()), py_dup)
cm_names = {n.name for n in ast.parse(rd(os.path.join(ROOT, "council_modes.py"))).body if isinstance(n, ast.FunctionDef)}
ck_names = {n.name for n in ast.parse(rd(os.path.join(ROOT, "council_kinds.py"))).body if isinstance(n, ast.FunctionDef)}
check("⑮ council_kinds ↔ council_modes 최상위 함수 이름 겹침 0(앱 globals 에 섞이지 않게 — CK. 로만 부름)", not (cm_names & ck_names) or
      all(not hasattr(m, n) or getattr(m, n) is not getattr(CK, n) for n in cm_names & ck_names), sorted(cm_names & ck_names))
check("⑮ 실호출 0 보증 — 엔진·종합 가짜 · 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0 · 원장 실행 = 가짜",
      CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report and not CLI_GUARD
      and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()), (CLI_GUARD[:3], rd(NOCLI_LOG)[:300]))
for name, n in (() if os.environ.get("R5L_QUICK") else (("test_r5k.py", 49),)):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=7200, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = rd(NOCLI_LOG).strip()
    check(f"⑮ {name} {n}항 다시 PASS(안에서 test_r5i 53 → … → r5a · r5b) · 엔진 프로세스 0",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-1500:]])[-1], hits[:300], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
