# -*- coding: utf-8 -*-
"""회차 5N 회귀 — 가짜 엔진 · 실호출 0(엔진 CLI 프로세스 0). 실행: python tests/test_r5n.py   (MULTIAI_NO_CLI=1 이 안에서 켜진다)

항목: ①kind 없음 = 바이트 같음(prepare·worker_of·meta·감시 감싸개) ②Legal 모의재판 끝까지(가짜 좌석 4) — 절차 순서 · 역할 배정·회전 ·
      재판관 회사 규칙 · 다수결 금지(갈림 그대로) · 검증 못 한 근거가 판결 이유에 없음 · 항소심 값 칸 · 반복 n 승패 분포 표 · 「실제 승소 가능성 아님」 표지 ·
      결과 틀 · 승소 가능성 문장 지움 ③서면 검토 = M3·M7·M9 그대로 감쌈 ④가명화 — 같은 실체 같은 가명 · 누락 0이어야 보냄 · 1건이면 호출 안 함 ·
      복원표 Drive 밖 · run 폴더·로그·answers 에 원 이름 0 · 조문 번호·법원명·날짜 안 망가짐 · 복원 화면(루프백만)
      ⑤릴레이 좁힌 판정(출처 안에 값) ⑥Engineers 결함 등급 가중(5M ① bef373ce93 사례) ⑦입구(kinds·MCP·화면·suggest)
      ⑧꼴 — node --check · 최상위 이름 중복 0 · test_r5m 66 사슬(R5N_QUICK=1 이면 생략).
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

TMP = tempfile.mkdtemp(prefix="r5n_")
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
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CK, CE, CL = m.CM, m.CK, m.CE, m.CL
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
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:900]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def rd(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


# ═════════════════════════════════ 가짜 좌석 ═════════════════════════════════
PROMPTS = {}
CALLS = []
VOTE = {"claude": "원고 승", "codex": "피고 승", "gemini": "원고 승", "pplx": "원고 일부 승"}


def seat_answer(key, q):
    if "쟁점 정리를 한다" in q:
        CALLS.append((key, "issues"))
        return ("## 쟁점표\n\n| 번호 | 쟁점 | 요건사실 | 증명책임(누가) |\n|---|---|---|---|\n| 1 | 약정해제권 발생 | 시정명령 | 원고 |\n"
                "| 2 | 위반의 중대성 요부 | 계약 해석 | 피고 |\n\n## 양쪽 확인 사항\n- 원고: 시정명령 경위\n- 피고: 귀책사유\n")
    if "[서면 공방 1회" in q:
        CALLS.append((key, "b1"))
        return ("## 주장 요지\n해제는 적법하다.\n\n## 쟁점별 주장\n| 쟁점 번호 | 주장 | 근거 꼬리표 | 증거 |\n|---|---|---|---|\n"
                "| 1 | 해제권 발생 | 〔근거: 민법 제543조〕 | 갑1 |\n| 2 | 중대성 불요 | 〔근거: 대법원 2010. 11. 11. 선고 2010다26769 판결〕 · 〔근거: 대법원 2099다99999 판결〕 | 갑2 |\n"
                "\n## 입증 계획\n시정명령서.\n")
    if "증명책임 표" in q and "재판장이다" in q:
        CALLS.append((key, "mid"))
        return "## 증명책임 표\n| 요건사실 | 누가 증명 | 낸 증거 | 다툼 |\n|---|---|---|---|\n| 시정명령 | 원고 | 갑1 | 없음 |\n\n## 석명 사항\n1. 귀책사유\n\n## 양쪽의 가장 센 논증\n- 원고: 문언\n- 피고: 경미\n"
    if "[서면 공방 2회" in q:
        CALLS.append((key, "b2"))
        return ("## 반박\n상대 주장은 이유 없다.\n\n## 증거 인부\n| 상대 증거 | 인정/부인/모름 | 이유 |\n|---|---|---|\n| 을1 | 부인 | 사후 작성 |\n\n"
                "## 석명 사항에 대한 답\n귀책은 피고에게.\n\n## 상대의 가장 센 반대 논증과 그에 대한 답\n상대: 위반이 경미하다 → 답: 문언에 중대성 요건 없음. 〔근거: 민법 제9999조〕\n")
    if "판사다(성향" in q:
        CALLS.append((key, "judge" + ("_app" if "[항소심" in q else "")))
        w = VOTE[key]
        return (f"## 주문\n{w}\n\n## 쟁점별 판단\n| 쟁점 번호 | 판단 | 이긴 쪽(원고/피고) | 근거 |\n|---|---|---|---|\n"
                f"| 1 | 해제권 발생 | {'피고' if w == '피고 승' else '원고'} | 민법 제543조 |\n| 2 | 중대성 | {'피고' if w == '피고 승' else '원고'} | 대법원 2099다99999 판결 |\n\n"
                f"## 이유\n대법원 2010다26769 판결과 대법원 2099다99999 판결 및 민법 제543조, 민법 제9999조에 따라 판단한다. 원고의 승소 가능성은 70%로 보인다.\n\n결론: {w}\n")
    if "항소이유" in q and "1심에서 진" in q:
        CALLS.append((key, "appeal"))
        return "## 항소이유\n1. 쟁점 2 판단 잘못 — 〔근거: 민법 제543조〕\n"
    if "피항소인" in q:
        CALLS.append((key, "reply"))
        return "## 답변\n항소 이유 없다.\n"
    if "너는 서기다" in q:
        CALLS.append((key, "synth"))
        return ("## 1. 결론\n- 원고 A의 해제 통지가 문언에 맞다는 점(문언 해석)을 앞세운다.\n- 시정명령의 귀책을 증명한다.\n- 이길 확률은 높다.\n\n## 3. 쟁점별 표\n| 번호 | 쟁점 | 우리 약점 | 상대의 가장 센 공격 |\n|---|---|---|---|\n"
                "| 1 | 약정해제권 | 귀책 증명 | 경미한 위반 |\n| 2 | 중대성 | 선례 부족 | 신의칙 |\n\n## 4. 보강할 증거\n| 무엇 | 왜 | 어느 쟁점 |\n|---|---|---|\n| 시정명령서 원본 | 귀책 | 1 |\n")
    CALLS.append((key, "other"))
    return "## 1. 결론\n- 서면 검토 결과(가짜) — 대법원 2010다26769 판결 참조.\n\n## 2. 근거\n- x\n"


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


CLI_GUARD = []


def guard_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    CLI_GUARD.append(dict(argv=list(argv)[:3]))
    return 1, "", "[회귀 — 프로세스 금지]", "ok"


REAL_FN = {k: m.ENGINE_DEFS[k]["fn"] for k in ("claude", "codex", "gemini", "pplx")}
m.ENGINE_DEFS["claude"]["fn"] = CL.guard_fn(fake_seat("claude"), "claude")     # 감시는 앱과 같은 감싸개(가짜 몸통 위)
m.ENGINE_DEFS["codex"]["fn"] = CL.guard_fn(fake_seat("codex"), "codex")
m.ENGINE_DEFS["gemini"]["fn"] = CL.guard_fn(fake_seat("gemini"), "gemini")
m._ask_pplx_body = fake_pplx_body
FINAL_PROMPTS = []
m.ask_claude = CL.guard_fn(lambda q, t, c=None: (FINAL_PROMPTS.append(q) or (True, "## 1. 결론\n- 서면 검토 종합(가짜)\n\n## 2. 근거\n- y\n")), "claude")
LOOK = []


def fake_lookup(nos, oc, mcpdir="", routes=None):
    LOOK.append(list(nos))
    out = {}
    for n in nos:
        if n == "2010다26769":
            out[n] = dict(no=n, status="확인", id="1", route="DRF", date="2010.11.11", court="대법원", title="", note="")
        elif n == "2099다99999":
            out[n] = dict(no=n, status="미발견", id="", route="DRF", date="", court="", title="", note="")
    return out


def fake_statutes(items, oc, cache=None, timeout=25):
    for it in items:
        if it.get("type") != "조문":
            continue
        it.update(machine="PASS" if it.get("art") == 543 else "WARN", machine_note="가짜 DRF")
    return items


m.lookup_cases = fake_lookup
CM.check_statutes = fake_statutes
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


# 가짜 서안(지어낸 이름·번호 — 실제 사건 아님)
FAKE = ("원고 김철수(45세, 주민등록번호 800101-1234567)는 2023. 3. 5. 피고 주식회사 한빛건설(사업자등록번호 123-45-67890)과 "
        "서울특별시 강남구 테헤란로 123, 한빛타워 1203호 오피스텔 분양계약을 체결하였다. 원고의 연락처는 010-1234-5678, 이메일 chulsoo.kim@example.com 이다. "
        "피고 대표이사 박영희는 계약금을 국민은행 계좌 123-456-789012 로 받았다. 증인 이민수는 차량 12가 3456 을 운전하였다. "
        "이 사건은 서울중앙지방법원 2024가합12345 로 계속 중이다. 계약 제12조는 「매도인의 귀책사유로 시정명령을 받은 경우 매수인은 해제할 수 있다」고 정한다. "
        "피고는 2024. 12. 18. 광고 위반으로 시정명령을 받았고, 김철수는 2025. 3. 31. 해제를 통지하였다. 박영희는 위반이 경미하다며 거절하였다. 민법 제543조 제1항.")
ORIG = ["김철수", "박영희", "이민수", "800101-1234567", "123-45-67890", "010-1234-5678", "chulsoo.kim@example.com", "123-456-789012",
        "12가 3456", "2024가합12345", "한빛건설", "테헤란로 123"]

# ═════════════════════════════════ ① kind 없음 = 바이트 같음 ═════════════════════════════════
d0 = dict(question="q", mode="M2", engines=["claude"])
check("① CL.prepare — kind 없음·research·engineers 는 몸통 그대로 · 정보 빈 dict",
      CL.prepare(d0, {}) == (d0, {}) and CL.prepare(d0, {"kind_used": "research"}) == (d0, {}) and CL.prepare(d0, {"kind_used": "engineers"}) == (d0, {}))
check("① worker_of — legal 모의재판이 아니면 None · r5n_meta 빈 dict · CM._r5m_meta 빈 dict",
      CL.worker_of({"kind_used": "research"}) is None and CL.worker_of({}) is None and CL.r5n_meta({}) == {} and CM._r5m_meta({"kind_used": "decision"}) == {}
      and CL.worker_of({"kind_used": "legal", "_legal": {"mode": "review"}}) is None)
_calls = []
_g = CL.guard_fn(lambda q, t, c=None: (_calls.append((q, t, c)) or (True, "x")), "t")
check("① 감시 감싸개 — 등록부가 비면 그대로 부름(같은 인자·같은 반환) · 앱의 ask_* 4개가 감싸개",
      not CL.GUARD and _g("가 나", 5, {"a": 1}) == (True, "x") and _calls == [("가 나", 5, {"a": 1})]
      and all(getattr(REAL_FN[k], "__wrapped__", None) is not None for k in REAL_FN), [getattr(REAL_FN[k], "__name__", "") for k in REAL_FN])
check("① head_agree — legal 아니면 None(5M 갈래 그대로)", CM._r5m_agree({}) is None and CL.head_agree({}) is None)

# ═════════════════════════════════ ④ 가명화(단위) ═════════════════════════════════
mt, pz = CL.pz_build(FAKE)
check("④ 가명화 — 원 이름·번호 0(누락 0) · 인명 3 · 번호 꼴 전부", not CL.pz_leaks(mt, ORIG) and sum(1 for r in pz.rows if r["kind"] == "인명") == 3
      and not CL.pz_residual(mt), (CL.pz_leaks(mt, ORIG), [(r["kind"], r["alias"]) for r in pz.rows]))
check("④ 같은 실체 같은 가명 — 김철수 두 번 → 같은 「원고 A」 · 박영희 두 번 → 같은 가명",
      mt.count("원고 A") >= 2 and len({r["alias"] for r in pz.rows if r["kind"] == "인명"}) == 3, mt)
om = CL.pz_overmask(FAKE, mt)
check("④ 지나친 가림 0 — 조문 번호·법원명·날짜가 그대로", om == {"조문": 0, "법원명": 0, "날짜": 0} and "민법 제543조" in mt and "서울중앙지방법원" in mt
      and "2024. 12. 18." in mt, om)
check("④ 인용 판례 사건번호는 그대로 · 이 사건 번호만 가림",
      "2010다26769" in CL.pz_build("대법원 2010. 11. 11. 선고 2010다26769 판결 참조. 이 사건 2024가합12345")[0]
      and "2024가합12345" not in CL.pz_build("대법원 2010. 11. 11. 선고 2010다26769 판결 참조. 이 사건 2024가합12345")[0])
check("④ 낱말 가운데의 같은 글자는 가리지 않음(이름은 낱말 머리에서만 — 「민수」 가 「이민수」 안에서 안 바뀜)", "이민수는" in CL.pz_apply("이민수는 왔고 민수는 안 왔다", CL.PZ.from_json(
    {"rows": [{"orig": "민수", "alias": "갑", "kind": "인명"}]})) and "갑은" in CL.pz_apply("민수는", CL.PZ.from_json({"rows": [{"orig": "민수", "alias": "갑", "kind": "인명"}]})))
check("④ 조사 맞춤(8788 C3 실측 「갑는」) — 받침 있는 가명 은·이·을·과 · 없는 가명(원고 A) 는·가·를·와 · 괄호 가명은 그대로",
      CL.pz_apply("민수는 민수가 민수를 민수와", CL.PZ.from_json({"rows": [{"orig": "민수", "alias": "갑", "kind": "인명"}]})) == "갑은 갑이 갑을 갑과"
      and CL.pz_apply("철수은 철수이 철수을", CL.PZ.from_json({"rows": [{"orig": "철수", "alias": "원고 A", "kind": "인명"}]})) == "원고 A는 원고 A가 원고 A를"
      and CL.pz_apply("010-1111-2222로", CL.PZ.from_json({"rows": [{"orig": "010-1111-2222", "alias": "〔전화1〕", "kind": "전화"}]})) == "〔전화1〕로")
r_ = CL.pz_restore(mt, pz)
check("④ 복원 — 원 이름·번호 전부 돌아옴(읽기용)", all(o in r_ for o in pz.originals()))
kp = CL.pz_build("피고 서울특별시장은 처분을 하였다. 피고 대전광역시선거관리위원회.", keep_public=True)[0]
check("④ 공공기관·법원 이름 유지(값 칸 keep_public 기본 켬)", "대전광역시선거관리위원회" in kp and "서울특별시장" in kp, kp)
pzt = CL.pz_build("회사 내부 프로젝트 블루문 은 비밀이다", ["블루문"])
check("④ 부른 쪽 지정 낱말(pz_terms)은 언제나 가림", "블루문" not in pzt[0], pzt[0])

# ═════════════════════════════════ 역할 배정 ═════════════════════════════════
S4 = ["claude", "codex", "gemini", "pplx"]
asg = CL.assign(S4, 3, "rotate")
check("② 역할 배정 — 반복마다 대리인 쌍 회전 · 재판관 3인 서로 다른 회사(자리 5 · 좌석 4 → 겹침 1)",
      len({(a["P"], a["D"]) for a in asg}) == 3 and all(len({CM.company_of(j) for j in a["judges"]}) == 3 for a in asg)
      and all(len(a["overlap"]) == 1 for a in asg), asg)
check("② 겹친 재판관은 재판장 안 함 · 겹친 편이 원고·피고로 번갈아",
      all(a["presiding"] not in a["overlap"] for a in asg)
      and [("P" if CM.company_of(a["overlap"][0]) == CM.company_of(a["P"]) else "D") for a in asg[:2]] in (["D", "P"], ["P", "D"]), asg)
asg2 = CL.assign(S4, 3, "allow")
check("② 고정 편성(allow) — 대리인 쌍 고정(값 칸)", len({(a["P"], a["D"]) for a in asg2}) == 1)
check("② 성향 변주 — 반복마다 판사 성향이 돈다", asg[0]["tempers"] != asg[1]["tempers"])

# ═════════════════════════════════ ② 모의재판 끝까지 ═════════════════════════════════
c, j = ask(question=FAKE, kind="legal", kind_reason="회귀 5N", legal=dict(form="civil", side="원고", repeats=2, instance="appeal"),
           engines=S4, caller=dict(track="TEST", window="회귀"))
check("② /api/ask legal — 200 · job", c == 200 and j.get("job"), j)
jid = j.get("job")
J = wait_done(jid)
check("② 끝남 · 오류 없음", J and J.get("done") and not J.get("error"), (J or {}).get("error"))
lg = J["_legal"]
seq = [x["stage"] for x in J.get("_legal_trace") or []]
order = [CL.STAGES[i] for i in (0, 1, 2, 3, 4, 5, 6, 7)]
first = {s: seq.index(s) for s in order if s in seq}
check("② 절차 순서 — ①쟁점 → ②1회 → ③④ → ②2회 → ⑤검증대장 → ⑥판결 → ⑦항소 → 항소심 → 정리",
      list(first) == order and seq[-1] == CL.STAGES[8], seq)
kinds_called = [k for _, k in CALLS]
check("② 좌석 호출 수 — 쟁점 1 + 반복 2×(공방 4 + 재판장 1 + 판결 3 + 항소 1 + 항소심 3) + 정리 1 = 26(피항소인 답변 끔)",
      len(J.get("seat_calls") or []) == 26 and kinds_called.count("reply") == 0, (len(J.get("seat_calls") or []), kinds_called))
fm = J.get("final_md") or ""
check("② 결과 틀 — 결론 → 승패 분포 → 쟁점별 표 → 보강할 증거 → 소수 의견 → 검증대장 요지 → 부록(역할 배정표·서면 공방 전문·판결문들)",
      all(x in fm for x in ("## 1. 결론", "## 2. 승패 분포", "## 3. 쟁점별 표", "## 4. 보강할 증거", "## 5. 소수 의견", "## 6. 검증대장 요지",
                            "## 부록 A. 역할 배정표", "## 부록 C. 서면 공방 전문", "## 부록 D. 판결문들"))
      and fm.index("## 1. 결론") < fm.index("## 2. 승패 분포") < fm.index("## 3. 쟁점별 표") < fm.index("## 6. 검증대장 요지"), fm[:1500])
check("② 「실제 승소 가능성 아님」 표지 — 분포 표와 머리", fm.count("실제 승소 가능성이 아님") >= 2)
check("② 승소 가능성 단정 문장 지움(판결·종합)", "70%로 보인다" not in fm and "이길 확률은 높다" not in fm and "〔지움 — 모의재판 분포는" in fm)
judg = fm[fm.index("## 부록 D. 판결문들"):]
check("② 검증 못 한 근거는 판결 이유에 없음 — 없는 판례 2099다99999 · 현행에 없는 민법 제9999조 지움 · 통과한 2010다26769·민법 제543조 남음",
      "2099다99999" not in judg and "제9999조" not in judg and "2010다26769" in judg and "민법 제543조" in judg and "〔검증 못 한 근거 — 판결 이유에서 뺌〕" in judg, judg[:800])
recs = lg["records"]
st1 = [r["state"]["label"] for r in recs]
check("② 다수결 금지 — 갈린 재판부는 「갈림(원고 쪽 n · 피고 쪽 m)」 그대로 · 다수 결론으로 바꾸지 않음",
      any(s.startswith("갈림") for s in st1) and "다수결" not in (lg.get("synth") or ""), st1)
_fin0 = open(os.path.join(J["run_dir"], "final.md"), encoding="utf-8").read() if J.get("run_dir") else ""
check("② 편 이름은 꼴을 따름(8788 C3 실측 — 형사에 「피고 쪽」이 찍힘) — 형사 = 검사·피고인 · 행정 = 피고(행정청)",
      CL.panel_state(["D", "D", "D"], "criminal")["label"] == "전원 피고인(변호인) 쪽" and CL.panel_state(["P", "D", "D"], "criminal")["label"] == "갈림(검사 쪽 1 · 피고인(변호인) 쪽 2)"
      and CL.panel_state(["D"], "admin")["label"] == "전원 피고(행정청) 쪽" and CL.panel_state(["P", "P"])["label"] == "전원 원고 쪽")
check("② 서기 정리 글 — 서안에 없는 모의재판 가정은 「(모의재판 가정)」 표시(5N 채점 정확 감점 처방 · 효과 측정은 PENDING)",
      "(모의재판 가정)" in CL.synth_prompt({"_legal": {"form": "criminal", "side": "D"}, "id": "x"}, "요약"))
import council as _CLI                                                     # noqa: E402 — 회차 5N 명령줄 --legal
_sent = {}
_o1, _o2 = _CLI.ensure_app, _CLI._http
_CLI.ensure_app = lambda *x, **k: (True, "")
_CLI._http = lambda m, path, body=None, *x, **k: (_sent.update(body=body) or (400, {"error": "시험 — 보내지 않음"}))
try:
    _CLI.main(["ask", "--kind", "legal", "--legal", '{"form": "criminal", "side": "변호인", "repeats": 1}', "-q", "시험"])
except SystemExit:
    pass
finally:
    _CLI.ensure_app, _CLI._http = _o1, _o2
check("⑦ 명령줄 --legal JSON → 몸통 legal 칸(계약 v14 §3)",
      (_sent.get("body") or {}).get("legal") == {"form": "criminal", "side": "변호인", "repeats": 1} and (_sent.get("body") or {}).get("kind") == "legal", _sent)
check("② 판정 못 한 판사가 있으면 「전원」이라 하지 않음(8789 실측 — 판사 2 실패 · 1표를 「전원 피고 쪽」으로 적음)",
      CL.panel_state(["D", None, None])["label"] == "피고 쪽 1 · 판정 못 함 2" and not CL.panel_state(["D", None, None])["unanimous"]
      and CL.panel_state(["P", "D", None])["label"] == "갈림(원고 쪽 1 · 피고 쪽 1) · 판정 못 함 1" and CL.panel_state([None, None])["label"] == "판정 없음")
check("② 머리 경고의 「실제 승소 가능성 아님」 줄은 굵게 없는 글(본문 ⓘ 줄과 겹쳐 한 번만)",
      all("**" not in w for w in CL.legal_warns(dict(_legal={}, id="x"))) and "### 경고" in _fin0
      and _fin0.split("### 경고")[1].split("<!--")[0].count("실제 승소 가능성이 아님") == 1, _fin0.split("### 경고")[-1][:600])
check("② 소수 의견 절 — 갈린 재판부의 소수 판사 결론·이유", "## 5. 소수 의견" in fm and re.search(r"반복 \d 1심 — .*결론 피고 승", fm), fm[fm.index("## 5. 소수 의견"):][:600])
check("② 항소심(값 칸 켬) — 반복마다 진 쪽 항소 · 항소심 재판부 3 · 분포에 심급별 줄",
      all((r.get("app") or {}).get("judgments") for r in recs) and "| 항소심(" in fm and "- 항소심 2회" in fm, [r.get("app", {}).get("state") for r in recs])
check("② 반복 n 승패 분포 표 — 1심 2줄 · 항소심 2줄 · 합계 줄", fm.count("| 1심 |") == 2 and "- 1심 2회" in fm)
check("② 쟁점별 표 — 「재판부가 갈린 정도」 열 붙음", "재판부가 갈린 정도" in fm)
meta = json.load(open(os.path.join(J["run_dir"], "meta.json"), encoding="utf-8"))
check("② meta.legal — 분포·검증대장·역할 · 결과 머리 좌석 합의도 「재판」 꼴",
      (meta.get("legal") or {}).get("dist") and (meta["legal"].get("ledger") or {}).get("n") and CM._r5m_agree(meta)["kind"] == "재판", meta.get("legal"))
fin = rd(os.path.join(J["run_dir"], "final.md"))
check("② run 폴더 final.md — 결과 머리 + Legal 본문(표지 포함)", "실제 승소 가능성" in fin and "## 2. 승패 분포" in fin, fin[:500])
check("② work/legal_record.json — 역할·표결·검증 캐시", os.path.isfile(os.path.join(J["run_dir"], "work", "legal_record.json")))
_lr = json.load(open(os.path.join(J["run_dir"], "work", "legal_record.json"), encoding="utf-8"))
check("② 기록 schema 2 — 서면·재판장 글·판결문 글까지(서기 정리를 기록에서 다시 할 수 있게)",
      _lr.get("schema") == 2 and all(r.get("briefs") and r.get("mid") and all(j.get("text") for j in r["judgments"]) for r in _lr["records"]))
_sp = []
_syn, _dist = CL.resynth(_lr, keep=[1], appeal=False, call=lambda p: (_sp.append(p) or "## 1. 결론\n\n- 원고 A 쪽 전략 — 승소 가능성 70%"))
check("② resynth(측정 3-2·3-3) — 반복 1만 · 항소심 뺌 · 서기 호출 1 · 승소 가능성 문장 지움",
      len(_sp) == 1 and "| 항소심" not in _dist and _dist.count("| 1심 |") == 1 and "70%" not in _syn and "[반복 2]" not in _sp[0], (_dist[:400], _syn))
_tail = fin[fin.index("## 부록 C."):] if "## 부록 C." in fin else ""
check("② 부록에 넣은 좌석 글의 제목은 셋 내림 — 부록 C 뒤에 「## 」 맨 위 절은 부록 D·E 머리뿐(8788 C3 실측)",
      _tail and all(ln.startswith("## 부록") for ln in _tail.splitlines() if ln.startswith("## ")), [ln for ln in _tail.splitlines() if ln.startswith("## ")][:8])

# 가명화 — 실제로 나간 글 전부에 원 이름 0
sent = [q for v in PROMPTS.values() for q in v] + FINAL_PROMPTS
check("④ 외부 좌석에 나간 글 전부 원 이름·번호 0", sent and not any(o in q for q in sent for o in ORIG),
      [o for o in ORIG if any(o in q for q in sent)])
check("④ 나간 글 대조 수 = 좌석 호출 수 · 막은 호출 0", lg.get("sent_checked") == 26 and not lg.get("blocked"), (lg.get("sent_checked"), lg.get("blocked")))
rp = lg.get("restore_path") or ""
check("④ 복원표 — Drive 밖 로컬(LEGALVAULT_LOCAL_HOME 아래) · run 폴더 밖", rp and os.path.isfile(rp) and not CE.in_drive(rp)
      and rp.startswith(os.path.join(TMP, "local")) and not rp.startswith(J["run_dir"]), rp)
blob = ""
for root_, _ds, fs in os.walk(J["run_dir"]):
    for f in fs:
        try:
            blob += open(os.path.join(root_, f), encoding="utf-8", errors="replace").read()
        except OSError:
            pass
for root_, _ds, fs in os.walk(m.SAVE_DIR):
    for f in fs:
        blob += open(os.path.join(root_, f), encoding="utf-8", errors="replace").read()
logp = getattr(m, "LOG_PATH", "") or os.path.join(m.SAVE_DIR, "app.log")
blob += rd(logp)
check("④ run 폴더·answers·앱 로그에 원 이름·번호 0 · 「가명 n개 · 복원표 위치(로컬)」 만", not [o for o in ORIG if o in blob] and "복원표 = 로컬(Drive 밖)" in blob,
      [o for o in ORIG if o in blob])
st_api = client.get(f"/api/status/{jid}").get_data(as_text=True)
check("④ /api/status 에 원 이름 0 · 복원표 객체 안 나감", not [o for o in ORIG if o in st_api], [o for o in ORIG if o in st_api])
rr = client.get(f"/legal/restored/{jid}", environ_base={"REMOTE_ADDR": "127.0.0.1"})
rr2 = client.get(f"/legal/restored/{jid}", environ_base={"REMOTE_ADDR": "10.0.0.7"})
check("④ 복원 화면 — 루프백은 원 이름 복원 · 다른 주소는 403", rr.status_code == 200 and "김철수" in rr.get_data(as_text=True) and rr2.status_code == 403,
      (rr.status_code, rr2.status_code))
check("④ 끝나면 감시 등록부에서 내려감", jid not in CL.GUARD)

# 누락 1건 → 그 호출 안 함
CL.guard_register("leaktest", CL.PZ.from_json({"rows": [{"orig": "홍길순", "alias": "원고 Z", "kind": "인명"}]}))
n0 = len(PROMPTS.get("pplx", []))
ok_, out_ = m.ENGINE_DEFS["pplx"]["fn"]("원고 Z 와 홍길순 은 같은 사람", 10, {})
check("④ 누락 1건 → 그 좌석 호출 안 함(몸통 미호출) · 머리 문구", not ok_ and "가명화 누락" in out_ and len(PROMPTS.get("pplx", [])) == n0, out_)
ok2_, _o2 = m.ENGINE_DEFS["pplx"]["fn"]("원고 Z 는 해제를 통지하였다", 10, {})
check("④ 누락 0 이면 보냄", ok2_ and len(PROMPTS.get("pplx", [])) == n0 + 1)
CL.guard_unregister("leaktest")
jx = dict(id="jx", _legal=dict(form="civil", side="both"), _legal_pz=CL.PZ.from_json({"rows": [{"orig": "홍길순", "alias": "원고 Z", "kind": "인명"}]}))
okx, outx, _ = CL._call(jx, "claude", "홍길순 의 서면", "legal_b1", "x")
check("④ 모의재판 안쪽 대조 — 원어 남은 프롬프트는 좌석 호출 0 · blocked 기록 · 머리 경고", not okx and jx["_legal"].get("blocked")
      and any("가명화 누락" in w for w in CL.legal_warns(jx)), (outx, jx["_legal"]))

# 가명화 끔 — 명시할 때만
d_off, i_off = CL.prepare(dict(question="원고 김철수", legal=dict(pseudo=False, pseudo_off_reason="지어낸 사안")), {"kind_used": "legal", "applied": {}})
check("④ 가명화 끔 = 부른 쪽 명시(pseudo=false) · 이유가 머리에 · 끄지 않으면 기본 켬",
      "김철수" in d_off["question"] and "지어낸 사안" in i_off.get("pz_off_note", "")
      and "김철수" not in CL.prepare(dict(question="원고 김철수는"), {"kind_used": "legal", "applied": {}})[0]["question"])
for bad in (dict(form="x"), dict(side="x"), dict(legal_mode="x"), dict(panel="x")):
    try:
        CL.prepare(dict(question="q", legal=bad), {"kind_used": "legal", "applied": {}})
        bad_ok = False
    except ValueError:
        bad_ok = True
    if not bad_ok:
        break
check("② 잘못된 칸(form·side·legal_mode·panel) → 400 꼴 오류", bad_ok)
c1, j1 = ask(question="원고 김철수", kind="legal", legal=dict(form="x"))
check("② /api/ask 잘못된 form → 400", c1 == 400 and "legal" in (j1.get("error") or ""), j1)
e1 = CL.estimate(3, True)
check("② 예상 1줄 — 반복 3·항소심 = 좌석 호출 38 · 반복 1·1심만 = 10", e1["calls"] == 38 and CL.estimate(1, False)["calls"] == 10 and "좌석 호출 약 38" in e1["line"], e1)

# ═════════════════════════════════ ③ 서면 검토 = M7 그대로 감쌈 ═════════════════════════════════
n_before = len(CALLS)
c3, j3 = ask(question=FAKE, kind="legal", legal=dict(legal_mode="review", form="civil", side="원고"), caller=dict(track="TEST"))
J3 = wait_done(j3.get("job")) if c3 == 200 else {}
check("③ 서면 검토 — 모드 M7(서안만) · 모의재판 단계 없음 · 좌석 호출은 M7 그대로",
      c3 == 200 and J3.get("mode") == "M7" and not J3.get("_legal_trace") and all(k == "other" for _, k in CALLS[n_before:]), (c3, j3, J3.get("mode") if J3 else None))
ro = J3.get("report_output") or ""
check("③ Legal 결과 틀로 감쌈 — 머리 「서면 검토(M7 … 그대로)」 · 원 모드 본문 그대로 들어 있음 · 분포 「해당 없음」",
      ro.startswith("> 합의부 Legal — 서면 검토(M7") and "서면 검토 종합(가짜)" in ro and "해당 없음(서면 검토" in ro, ro[:500])
sent3 = [q for v in PROMPTS.values() for q in v] + FINAL_PROMPTS
check("③ 서면 검토도 가명화 — 나간 글에 원 이름 0", not any(o in q for q in sent3 for o in ORIG))
try:
    CL.prepare(dict(question="q", legal=dict(legal_mode="review", review_as="M3")), {"kind_used": "legal", "applied": {"mode": "M2"}})
    m3_ok = False
except ValueError as e:
    m3_ok = "files" in str(e)
check("③ 서면 검토 M3·M9 는 files 필요(없으면 오류 — 서안만이면 M7)", m3_ok)
src = os.path.join(TMP, "brief.md")
open(src, "w", encoding="utf-8").write("준비서면\n원고 김철수의 주장: 피고 박영희는 해제를 거절하였다. 연락처 010-1234-5678.")
d3, i3 = CL.prepare(dict(question="이 서면 검토", files=[src], legal=dict(legal_mode="review")), {"kind_used": "legal", "applied": {"mode": "M2"}})
f3 = rd(d3["files"][0])
check("③ 서면 검토 M3 — 첨부도 가명본(Drive 밖 로컬 .md)으로 바꿔 보냄", d3["mode"] == "M3" and "김철수" not in f3 and "원고 A" in f3
      and not CE.in_drive(d3["files"][0]), (d3.get("mode"), f3[:200]))

# ═════════════════════════════════ ⑤ 릴레이 좁힌 판정 ═════════════════════════════════
rows = [dict(no=1, final="찾음", value="대법원 2010다26769", source="https://example.org/a"),
        dict(no=2, final="찾음", value="제2권 제3호 45면", source="https://example.org/b"),
        dict(no=3, final="못 찾음", value="", source=""),
        dict(no=4, final="찾음", value="2015다1234", source="2015다1234")]
pages = {"https://example.org/a": ("판결 2010다26769 원문", ""), "https://example.org/b": ("이 학술지 제1권 제2호", "")}
rj = CL.rejudge_relay(rows, fetch=lambda u: pages.get(u, (None, "x")))
check("⑤ 릴레이 「찾음」 좁힘 — 출처 안에 값 있음 = 찾음 · 없음 = 틀린 출처 · 못 찾음 그대로 · 출처=값 표지면 찾음",
      [r["final_strict"] for r in rj] == ["찾음", "틀린 출처", "못 찾음", "찾음"], [(r["final_strict"], r.get("value_check")) for r in rj])
check("⑤ 출처를 못 열면 「미확인(출처 안 열림)」 — 찾음으로 세지 않음(지시서 「찾음 = 출처 열림 + 값」)",
      CL.rejudge_relay([dict(no=1, final="찾음", value="제5조", source="https://x.invalid/")], fetch=lambda u: (None, "열림 실패"))[0]["final_strict"] == "미확인(출처 안 열림)")


def _relay_job(feats):
    nf = "답\n\n## 못 찾음\n| 항목 | 찾아본 곳 |\n|---|---|\n| 가 사건 사건번호 | 검색 |\n| 나 논문 권호 | 검색 |\n"
    return dict(id="rs", mode="M2", level="deep", kind_used="research", features=dict(relay=True, **feats), engines=["claude", "codex"],
                question="q", cfg=m.CFG, run_dir="", results={"claude": dict(usable=True, output=nf), "codex": dict(usable=True, output="답 [https://e.org]")})


def _rcall(job, key, prompt, to):
    return True, ("| 항목 번호 | 찾음/못 찾음 | 값 | 출처 | 연 경로 |\n|---|---|---|---|---|\n"
                  "| 1 | 찾음 | 2010다26769 | https://e.org/a | 검색 |\n| 2 | 찾음 | 제2권 제3호 45면 | https://e.org/b | 검색 |\n"), {}, 0.1


_pg = {"https://e.org/a": ("판결 2010다26769 원문", ""), "https://e.org/b": ("이 학술지 제1권 제2호", "")}
_chk = lambda j_, rs: [dict(r, check="기계 PASS") for r in rs]
jr = _relay_job({})
CM.r5l_relay(jr, call=_rcall, check=_chk, fetch=lambda u: _pg.get(u, (None, "x")))
fin = {r["no"]: r.get("final") for r in jr["_r5l_relay"]["rows"] if r.get("round") == 1}
jr0 = _relay_job({"relay_strict": False})
CM.r5l_relay(jr0, call=_rcall, check=_chk, fetch=lambda u: _pg.get(u, (None, "x")))
fin0 = {r["no"]: r.get("final") for r in jr0["_r5l_relay"]["rows"] if r.get("round") == 1}
check("⑤ 실제 릴레이 길에 배선 — 켬: 출처 안에 값 있음 찾음 · 없음 틀린 출처 / relay_strict=False: 5M 판 그대로(둘 다 찾음)",
      sorted(fin.values()) == ["찾음", "틀린 출처"] and sorted(fin0.values()) == ["찾음", "찾음"], (fin, fin0))

# ═════════════════════════════════ ⑥ Engineers 결함 등급 ═════════════════════════════════
def _row(letter, defects, add, dele, ok=True):
    return dict(letter=letter, applied=True, defects=defects, add=add, **{"pass": ok, "del": dele})


X = [_row("X", [("상", "경계값에서 0 으로 나눔")], 8, 2), _row("Y", [("하", "a"), ("하", "b"), ("하", "c"), ("하", "d")], 30, 5), _row("Z", [], 1, 0, ok=False)]
check("⑥ 결함 등급 가중(값 칸 켬) — [상] 결함 안을 뒤로 · 검증 실패 안은 맨 뒤 · 끄면 5M 규칙(가중 합) 그대로",
      [r["letter"] for r in CL.graded_order(X)] == ["Y", "X", "Z"] and [r["letter"] for r in CE.best_order(X, grade=False)] == ["X", "Y", "Z"]
      and [r["letter"] for r in CE.best_order(X)] == ["Y", "X", "Z"], ([r["letter"] for r in CL.graded_order(X)], [r["letter"] for r in CE.best_order(X, grade=False)]))
# 5M ① bef373ce93 실제 리뷰(심각도만 · 내용 줄임) — 세 안 모두 [상] 1건 → 등급 가중으로도 채택 B(ChatGPT) 그대로
E1 = [_row("A", [("상", ""), ("중", ""), ("하", ""), ("중", ""), ("하", ""), ("하", ""), ("하", ""), ("하", "")], 54, 3),
      _row("B", [("상", ""), ("중", ""), ("하", ""), ("하", ""), ("하", "")], 17, 2),
      _row("C", [("상", ""), ("중", ""), ("중", ""), ("중", "")], 42, 3)]
check("⑥ 5M ① bef373ce93 사례(회귀) — 세 안 모두 [상] 1건이라 등급 가중 뒤에도 채택 B · 순서 B·C·A",
      [r["letter"] for r in CL.graded_order(E1)] == ["B", "C", "A"], [r["letter"] for r in CL.graded_order(E1)])
check("⑥ 결함 표지 읽기 — (심각도, 내용) · 「[중] …」 글", CL.defect_grade(("상", "x")) == "상" and CL.defect_grade("[중] x") == "중" and CL.defect_grade("x") == "")
# 4-3 실호출 적발(run b4757685f5) — 글 좌석 diff 가 앞 문맥 3줄 · 뒤 문맥 0줄이면 git 이 「파일 끝 덩어리」로 읽어 거절 → -C1 로 다시
_ad = os.path.join(TMP, "apply43")
os.makedirs(_ad, exist_ok=True)
with open(os.path.join(_ad, "m.py"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("def a():\n    return 1\n\ndef f(x):\n    y = x\n    z = y\n    return z * 2\n\ndef g():\n    return 3\n")
_dx = "--- a/m.py\n+++ b/m.py\n@@ -4,4 +4,4 @@\n def f(x):\n     y = x\n     z = y\n-    return z * 2\n+    return z * 3\n"
_ok, _how = CE.apply_diff(_ad, _dx)
check("⑥ 글로 낸 diff — 뒤 문맥 없는 덩어리도 적용(문맥 1줄로 낮춤 · 사유에 적음) · 결과 줄 맞음",
      _ok and "-C1" in _how and "return z * 3" in open(os.path.join(_ad, "m.py"), encoding="utf-8").read()
      and "def g():" in open(os.path.join(_ad, "m.py"), encoding="utf-8").read(), (_ok, _how))
_ok2, _how2 = CE.apply_diff(_ad, "--- a/m.py\n+++ b/m.py\n@@ -1,2 +1,2 @@\n def nope():\n-    return 9\n+    return 8\n")
check("⑥ 맞지 않는 diff 는 여전히 거절 · 사유에 -p1 오류 먼저", not _ok2 and _how2.startswith("적용 실패 — -p1"), _how2)

# ═════════════════════════════════ ⑦ 입구 ═════════════════════════════════
st_k = {x["kind"]: x["status"] for x in CK.kind_list()}
check("⑦ council_kinds — legal 됨(5종 모두 됨)", st_k == dict(research="ready", decision="ready", engineers="ready", design="ready", legal="ready"), st_k)
inf = CK.apply_kind({"question": "x", "kind": "legal"})[1]
check("⑦ apply_kind legal — kind_used=legal · 안내 없음 · M2", inf["kind_used"] == "legal" and not inf["note"], inf)
sg = CK.suggest("이 사건 소송 전략과 요건사실 — 원고 대리인으로 모의재판")
check("⑦ kinds --suggest — 소송 전략 → legal(됨 · 안내 없음)", sg and sg[0]["kind"] == "legal" and sg[0]["ready"] and not sg[0]["note"], sg[:2])
sg2 = [CK.suggest(q)[0]["kind"] for q in ("상대방 준비서면에 대응해야 한다 — 원고 대리인으로서 반대 논증을 미리 보고 싶다",
                                          "대법원 2010다26769 판결의 선고일과 사건번호를 원문으로 확인해 줘",
                                          "답변서에서 항변을 ⓐ 주위적으로 낼지 ⓑ 예비적으로만 낼지 정할 일")]
check("⑦ kinds --suggest 낱말 보강 — 서면 대응 → legal · 판례 확인 → research(legal 아님) · 고르기 → decision(legal 아님)",
      sg2 == ["legal", "research", "decision"], sg2)
html = client.get("/").get_data(as_text=True)
check("⑦ 화면 종류 띠 — Legal 됨(soon 아님) · 칸(서안·편성 꼴·우리 편·반복 수·심급) · 예상 1줄 자리",
      re.search(r'class="kb" data-k="legal"', html) and all(x in html for x in ('id="k-lform"', 'id="k-lside"', 'id="k-lrep"', 'id="k-linst"', 'id="k-lmode"')))
sys.path.insert(0, os.path.join(ROOT, "mcp"))
import council_mcp as MC  # noqa: E402
props = MC.TOOLS[0]["inputSchema"]["properties"]
check("⑦ MCP council_ask 칸 — legal(form·side·repeats·instance·legal_mode·pseudo·pz_terms) · 설명에 legal 됨",
      "legal" in props and all(k in props["legal"]["properties"] for k in ("form", "side", "repeats", "instance", "legal_mode", "pseudo", "pz_terms"))
      and "legal = 준비 중" not in MC.TOOLS[0]["description"], list(props))
check("⑦ 기존 MCP 칸 이름·뜻 그대로", all(k in props for k in ("question", "mode", "kind", "kind_reason", "files", "folder", "engines", "seat_cfg", "level",
                                                         "limits", "features", "target", "bundle_paths", "verify_cmd")))
body = {}
MC._ensure = lambda: None
MC._http = lambda method, path, payload=None, timeout=30, raw=False: (body.update(payload or {}) or (200, {"job": "x", "seats": [], "mode": "M2"}))
try:
    MC.tool_ask(dict(question="q", kind="legal", legal=dict(form="criminal", side="변호인", repeats=1)))
except Exception:
    pass
check("⑦ MCP tool_ask — legal 칸을 몸통으로 옮김", (body.get("legal") or {}).get("form") == "criminal", body)

# ═════════════════════════════════ ⑧ 꼴 ═════════════════════════════════
pjs = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
jp = os.path.join(TMP, "page.js")
open(jp, "w", encoding="utf-8").write(pjs)
nd = shutil.which("node")
if nd:
    pr = subprocess.run([nd, "--check", jp], capture_output=True, text=True)
    check("⑧ 화면 스크립트 node --check", pr.returncode == 0, pr.stderr[-400:])
else:
    skip("⑧ node --check", "node 없음")
fn_names = re.findall(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", m.PAGE, re.M)   # 화면 제 함수만(안에 넣은 부품의 이름은 부품 안에 갇혀 있다)
check("⑧ 화면 함수 이름 중복 0", not sorted({n for n in fn_names if fn_names.count(n) > 1}), sorted({n for n in fn_names if fn_names.count(n) > 1}))
py_dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py", "council_legal.py"):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    py_dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑧ 파이썬 최상위 이름 중복 0(council_legal 포함)", not any(py_dup.values()), py_dup)
check("⑧ 실호출 0 — 엔진 CLI 프로세스 0 · MULTIAI_NO_CLI 기록 0", not CLI_GUARD and not (os.path.isfile(NOCLI_LOG) and rd(NOCLI_LOG).strip()),
      (len(CLI_GUARD), rd(NOCLI_LOG)[:300]))
for name, n in (() if os.environ.get("R5N_QUICK") else (("test_r5m.py", 66),)):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=7200, env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME",)})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑧ {name} {n}항 다시 PASS(안에서 r5l → … → r5a 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
