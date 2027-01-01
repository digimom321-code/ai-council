# -*- coding: utf-8 -*-
"""회차 5K 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0 보증. 실행: python tests/test_r5k.py  (실패 0 이면 rc 0)

항목: ①결과 머리 5구획(final.md · /api/result · MCP council_result 글 머리 · 내보내기 — 같은 머리) · 결론 절 없을 때 첫 문단 · 날짜 점에서 안 자름
      ②내보내기 .md·.txt(머리 + 질문 + 종합 전문 + 좌석 간 이견 + 부록 1~4) · answers/final_*.md = 내보내기(실록 질문 보기 정규식 그대로 읽힘)
      ③이견 종류(seat_dispute · verify_row) · 「이견 n」 = 좌석 간 이견만 · 검증으로 가려짐(사건번호·조문 열쇠) · 근거 부족(Perplexity 첨부 못 받음)
      ④늦은 답 — seat_<좌석>_late.md 보관 · 재종합 = 좌석 호출 0 · 새 run · 원 run 머리 「미반영 → 반영됨」 · 품질 우선 늦은 대기 상한
      ⑤작업 파일 run 폴더 work/ 복사(원본 그대로) · 상대 경로 · ⑥Perplexity 화면 업로드 첨부 — 글은 본문에 · 못 읽는 첨부 = 「받지 못했다」 지시문
      ⑦검증대장 조문 묶음(법령마다 한 번) · 도구 상한 늘림 · 상한 걸린 V# = 머리 경고 · 「내용 대조/존재만」 셈
      ⑧MCP council_result 새 칸(summary · decide_now …) · 옛 칸 그대로 · council_resynth 도구
      ⑨화면 — CDN 0 · 정화(DOMPurify) · node --check(화면 PAGE · 독립 VIEW_PAGE · council_render.js) · 최상위 이름 겹침 0
      ⑩실호출 0 보증 + test_r5i 53항 재실행(안에서 r5j → … → r5a·r5b).
엔진·Claude 종합은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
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
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5k_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state"))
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

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude ══════════════════════════════════════════
PROMPTS, CLI_GUARD, CL, REPORTS = {}, [], [], []
SEAT_TXT = {
    "claude": "Claude 의 입장: 대법원 2020다12345 판결에 따라 소멸시효는 3년이다. | 표 줄 아님\n\n## 근거\n- 민법 제766조",
    "codex": "ChatGPT 입장 — 2020다12345 판결의 적용은 의문이다. 민법 제766조 제1항 해석이 갈린다.",
    "gemini": "Gemini 입장: 안 날부터 3년 · 민법 제766조.",
}


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return True, SEAT_TXT[key] + "\n"
    return fn


def fake_pplx_body(q, t, c=None):
    PROMPTS.setdefault("pplx", []).append(q)
    return True, "Perplexity 입장: 민법 제766조 — 안 날부터 3년. https://example.org/a"


def fake_ask_claude(q, t, c=None):
    kind = "verify" if ("앱이 뽑은 「검증 대상 문장」" in q or "법학 논문의 사실검증 담당" in q) else "other"
    CL.append(dict(kind=kind, q=q))
    if kind == "verify":
        return True, ("| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n"
                      "| V1 | 대법원 2020다12345 | Claude | VERIFIED | [존재만] https://example.org/case |\n"
                      "| V2 | 민법 제766조 | Claude | VERIFIED | [내용 대조] law.go.kr |\n"
                      "| V3 | 민법 제999조 | Gemini | 확인 불가 | 도구 상한에 걸려 열지 못함 |")
    return True, "## 1. 결론\n기타"


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORTS.append(dict(question=question, note=thread_note, kw=list(kw)))
    if kw.get("prompt") is not None:
        ok, out = fake_ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}))
        return ok, out, ""
    rep = ("# 최종보고서\n\n## 1. 결론\n- 소멸시효는 안 날부터 3년이다.\n- 2026. 6. 30. 시행 규정의 적용은 유보한다.\n- 판례 2020다12345 는 존재만 확인했다.\n\n"
           "## 2. 근거와 쟁점\n본문 근거 [링크](https://example.org/a)\n\n| 항목 | 값 |\n|---|---|\n| 1 | 2 |\n\n"
           "## 5. 판단이 갈린 항목\n| 항목 | 좌석별 입장 |\n|---|---|\n| 제766조 제1항 해석 | Claude 3년 / ChatGPT 의문 |\n")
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


def seat_calls():
    return sum(len(v) for v in PROMPTS.values())


E4 = ["claude", "codex", "gemini", "pplx"]
H5 = ["### 결론", "### 좌석 합의도", "### 지금 정해야 할 것", "### 경고"]

# ═════════════════════════════════ ① 결과 머리 ════════════════════════════════════════════════════
code, r = ask(question="소멸시효 기간은? 대법원 2020다12345 와 민법 제766조를 보라.", engines=E4, mode="M2", via="API")
j = wait_done(r["job"])
d = j.get("run_dir") or ""
fin = rd(os.path.join(d, "final.md"))
head, body = CM.split_head(fin)
check("final.md — 제목 → 머리(판정 1줄 「> **판정 …」 · 결론 · 좌석 합의도 · 지금 정해야 할 것 · 경고) → 머리 끝 표지 → 원 종합 본문",
      fin.startswith("# 최종보고서") and CM.HEAD_END in fin and "> **판정 " in head and all(h in head for h in H5)
      and "## 1. 결론" in body and "## 결과 머리" not in body, fin[:900])
check("결론 3구 — 결론 절 목록 그대로(날짜 「2026. 6. 30.」 에서 안 자름)",
      "- 소멸시효는 안 날부터 3년이다." in head and "- 2026. 6. 30. 시행 규정의 적용은 유보한다." in head, head[:600])
check("지금 정해야 할 것 — 종합의 「판단이 갈린 항목」 표에서(좌석 입장 함께)", "제766조 제1항 해석" in head.split("### 지금 정해야 할 것")[1].split("###")[0],
      head)
check("경고 — 검증대장 상한 걸린 V3 · 「조문 — 내용 대조 1 · 존재만 1」", "검증대장 상한 — 확인 못 한 항목 1건(V3)" in head and "내용 대조 1 · 존재만 1" in head,
      head.split("### 경고")[-1])
rr = client.get(f"/api/result/{r['job']}").get_json()
check("/api/result — result_head_md 가 final.md 머리와 같음 · decide_now · dispute_counts · export 주소",
      rr.get("result_head_md") and rr["result_head_md"].strip() in head and rr.get("decide_now")
      and rr.get("dispute_counts") is not None and (rr.get("export") or {}).get("md", "").endswith("fmt=md"), {k: rr.get(k) for k in ("decide_now", "export")})
cl1, src1 = CM.conclusion_lines("# 제목\n\n첫 문단 첫 문장이다. 둘째 문장은 2026. 6. 30. 날짜를 품는다. 셋째.\n\n## 2. 근거\n본문")
check("결론 절 없음 → 첫 문단(기계) · 문장 셋 · 날짜 점에서 안 자름", src1 == "first" and len(cl1) == 3 and "2026. 6. 30." in cl1[1], cl1)
hs0 = CM.head_struct(dict(meta={}, body="", seats={}, states=[], verify="", late={}, resynth={}, work={}))
md0 = CM.head_md(hs0)
check("빈 run 도 머리 5구획(결론 없음 · 지금 정해야 할 것 없음 · 경고 없음)", all(h in md0 for h in H5) and "- (종합 결론 없음)" in md0, md0)
check("종합 지시문에 보고서 틀(절 순서) — synth_frame 켬 · 끄면 빈 글",
      REPORTS and CM.SYNTH_FRAME in REPORTS[0]["note"] and "frame" not in REPORTS[0]["kw"]
      and CM.synth_frame_rule(dict(mode="M2", features={"synth_frame": False})) == "",
      REPORTS[-1] if REPORTS else None)

# ═════════════════════════════════ ② 내보내기 · answers final ═════════════════════════════════════════
ex = client.get(f"/api/export/{r['job']}?fmt=md")
emd = ex.get_data(as_text=True)
check("내보내기 .md — 머리 + 질문 + 종합 전문 + 좌석 간 이견 + 부록 1(좌석 답 전문)·2(검증대장)·3(검증 행)·4(작업 파일) · 첨부 이름",
      ex.status_code == 200 and "attachment" in ex.headers.get("Content-Disposition", "")
      and all(x in emd for x in ("## 결과 머리", "## 질문", "## 종합보고서", "## 좌석 간 이견", "## 부록 1. 좌석 답 전문", "## 부록 2. 검증대장",
                                 "## 부록 3. 검증 행", "## 부록 4. 작업 파일", SEAT_TXT["codex"][:20], "| V3 |"))
      and len(re.findall(r"^## 질문\s*$", emd, re.M)) == 1, emd[:400])
et = client.get(f"/api/export/{r['job']}?fmt=txt").get_data(as_text=True)
check("내보내기 .txt — 마크다운 표지(#·**·표 구분 줄) 없음 · 같은 내용", "**" not in et and not re.search(r"^#", et, re.M)
      and not re.search(r"^\|[\s:\-|]+\|\s*$", et, re.M) and "결과 머리" in et and SEAT_TXT["gemini"][:15] in et, et[:300])
af = os.path.join(m.SAVE_DIR, f"final_{j['stamp']}.md")
aft = rd(af)
qm = re.search(r"^## 질문\s*\n+(.+?)(?:\n\s*\n|\n#)", aft, re.S | re.M)
cm_ = re.search(r"^## 1\. 결론\s*\n+(.+?)(?:\n## |\Z)", aft, re.S | re.M)
check("answers/final_*.md = 내보내기 글 · 실록 질문 보기 정규식(「## 질문」·「## 1. 결론」) 그대로 읽힘",
      aft.startswith("# 합의부 결과") and "## 부록 1." in aft and qm and "소멸시효 기간은" in qm.group(1) and cm_ and "3년" in cm_.group(1), aft[:300])

# ═════════════════════════════════ ③ 이견 종류 ════════════════════════════════════════════════════
iss = [json.loads(x) for x in rd(os.path.join(d, "issues.jsonl")).splitlines() if x.strip()]
kinds = {x.get("kind") for x in iss}
check("issues.jsonl — 모든 줄에 kind(seat_dispute·verify_row) · 검증대장 행 = verify_row", iss and kinds <= {"seat_dispute", "verify_row"}
      and all(x["kind"] == "verify_row" for x in iss if str(x.get("seat", "")).startswith(("검증대장", "법제처"))), [(x.get("seat"), x.get("kind")) for x in iss][:8])
st = CM.issue_states(d)
dc = CM.dispute_counts(st)
check("이견 셈 — 좌석 간 이견만 n · 검증 행은 따로(합 = 전체)", dc and dc["n"] + dc["verify_rows"] == len(st), dc)
check("dispute_label — 「좌석 간 이견 n(…) · 검증 행 m(따로)」 · 옛 run(kind 없음) = None",
      CM.dispute_label(dc).startswith("좌석 간 이견") and "검증 행" in CM.dispute_label(dc)
      and CM.dispute_counts([dict(seat="claude", status="")]) is None, CM.dispute_label(dc))
check("좌석 한 줄 입장 — 표가 먼저면 첫 데이터 행 · 링크만(「조문: https…」)·코드·「아래와 같습니다」 머리말은 건너뜀",
      CM.seat_one_line("| 구분 | 기간 |\n|---|---|\n| 단기 | 3년 |") == "단기 · 3년"
      and CM.seat_one_line("계획서를 작성했습니다. 요약은 아래와 같습니다.\n- 조문: https://www.law.go.kr/x\n결론은 원고 승소 가능성이 높다.") == "결론은 원고 승소 가능성이 높다."
      and CM.seat_one_line("```python\nr\"(?<![0-9])[0-9]{4}\"\n```\n답은 5이다.") == "답은 5이다.",
      CM.seat_one_line("| 구분 | 기간 |\n|---|---|\n| 단기 | 3년 |"))
_row = next((x for x in CM.read_index(m.CFG) if x.get("run_id") == os.path.basename(d).rsplit("_", 1)[-1]), {})
check("지난 기록 행 — res_label 꼴 그대로 「이견 n(채택 · 기각 · 미정)」 · n = 좌석 간 이견 · 새 칸 dispute_label(검증 행 따로)",
      _row.get("res_label", "").split("(")[0] == f"이견 {dc['n']}" and _row.get("dispute_label", "").startswith(f"좌석 간 이견 {dc['n']} · 검증 행"),
      (_row.get("res_label"), _row.get("dispute_label")))
fake_iss = [dict(id="I1", seat="codex", claim="2020다12345 판결 적용은 의문", verdict="WARN"),
            dict(id="I2", seat="검증대장(Claude)", claim="대법원 2020다12345 존재 확인", verdict="PASS"),
            dict(id="I3", seat="gemini", claim="민법 제999조 해석이 다르다", verdict="WARN"),
            dict(id="I4", seat="pplx", claim="첨부에 따르면 기한은 5년", verdict="WARN")]
cj = dict(mode="M2", _r5k_pplx_none=["scan.pdf"])
out = CM.classify_issues(cj, [dict(x) for x in fake_iss])
check("검증으로 가려짐 — 사건번호 열쇠가 PASS 검증 행과 겹친 이견만 · 근거 부족 — Perplexity 가 첨부를 못 받은 질의의 그 좌석 이견 · 다수결 0",
      out[0].get("settled") == "검증으로 가려짐" and out[0].get("settled_by") == ["I2"] and not out[2].get("settled")
      and out[3].get("settled", "").startswith("근거 부족") and out[1]["kind"] == "verify_row", out)

# ═════════════════════════════════ ④ 늦은 답 · 재종합 ═══════════════════════════════════════════════
check("늦은 좌석 대기 상한 — 품질 우선·심층 = 600초 · 화면 M2 = 종전 180 · 호출자 r5k_join_cap 우선",
      CM.r5k_join_cap(dict(mode="M2", quality_first={"on": True}), 180) == 600 and CM.r5k_join_cap(dict(mode="M2"), 180) == 180
      and CM.r5k_join_cap(dict(mode="M2", opts={"r5k_join_cap": 2}), 180) == 2)
open(os.path.join(d, "seat_codex_late.md"), "w", encoding="utf-8").write(
    "# ChatGPT — 늦게 온 답 · 200초 · PASS · 종합에 넣지 않음\n\nChatGPT 늦은 답: 2020다12345 는 이 사건에 맞지 않는다.\n")
v0 = client.get(f"/api/view/{r['job']}").get_json()
check("늦은 답 보관 — 머리 경고 「⏱ ChatGPT 늦은 답 미반영 …」 · view late=['codex'] · 좌석 목록에 「늦게 온 답」",
      any("늦은 답 미반영" in w for w in v0["head"]["warns"]) and v0["late"] == ["codex"]
      and any(s["late"] and "늦게 온 답" in s["label"] for s in v0["seats"]), v0["head"]["warns"])
n_before, rep_before = seat_calls(), len(REPORTS)
rs = client.post(f"/api/resynth/{r['job']}", json=dict(caller=dict(via="TEST")))
rsj = rs.get_json() or {}
j2 = wait_done(rsj.get("job", ""), 60) if rsj.get("job") else {}
m2 = json.loads(rd(os.path.join((j2 or {}).get("run_dir") or "", "meta.json")) or "{}")
check("재종합 — 좌석 호출 0 · 종합 1회 · 새 run(resynth_of = 원 run · late_in = codex) · 늦은 답이 그 좌석 답으로",
      rs.status_code == 200 and seat_calls() == n_before and len(REPORTS) == rep_before + 1 and m2.get("resynth_of") == r["job"]
      and m2.get("late_in") == ["codex"] and "늦은 답: 2020다12345" in rd(os.path.join(j2["run_dir"], "seat_codex.md")),
      (rs.status_code, rsj, seat_calls() - n_before, m2.get("resynth_of")))
v1 = client.get(f"/api/view/{r['job']}").get_json()
h2 = CM.split_head(rd(os.path.join(j2["run_dir"], "final.md")))[0]
check("원 run 머리 「↻ ChatGPT 늦은 답 반영됨 — 재종합 run …」 · 새 run 머리 「↻ 재종합 — 원 run … · 좌석 호출 0」 · 원 run 종합 본문 그대로",
      any("늦은 답 반영됨" in w and rsj["job"] in w for w in v1["head"]["warns"]) and f"재종합 — 원 run {r['job']}" in h2
      and CM.split_head(rd(os.path.join(d, "final.md")))[1] == body, (v1["head"]["warns"], h2[-400:]))
bad = client.post(f"/api/resynth/{rsj['job']}", json={})
check("늦은 답 없는 run 재종합 = 400(다시 종합할 것 없음)", bad.status_code == 400, bad.get_json())

# ═════════════════════════════════ ⑤ 작업 파일 복사 ═══════════════════════════════════════════════
ws = "a1b2c3d4"
wsd = os.path.join(m.WORK_DIR, ws)
os.makedirs(os.path.join(wsd, "sub"))
open(os.path.join(wsd, "sub", "계획.md"), "w", encoding="utf-8").write("작업 파일 본문")
rdir = os.path.join(TMP, "run_w")
os.makedirs(rdir)
wl = CM.work_copy(dict(mode="M2", ws=ws, ws_files=[dict(name="sub/계획.md", created=True), dict(name="old.md", created=False)]), rdir)
cp = os.path.join(rdir, "work", "sub", "계획.md")
check("작업 파일 → run 폴더 work/ 복사(새로 만든 것만) · 원본 그대로 · work_files.json",
      len(wl) == 1 and wl[0]["rel"] == "work/sub/계획.md" and rd(cp) == "작업 파일 본문" and os.path.isfile(os.path.join(wsd, "sub", "계획.md"))
      and CM.work_list(rdir).get("ws") == ws, wl)
lt = CM.rel_links(f"보라: {wsd}\\sub\\계획.md 와 file:///{wsd.replace(os.sep, '/')}/sub/%EA%B3%84%ED%9A%8D.md", CM.work_list(rdir))
check("본문 링크 — 작업 폴더 절대 경로(역슬래시·file:///·%인코딩) → 상대 경로 work/sub/계획.md", lt.count("work/sub/계획.md") == 2 and wsd not in lt, lt)

# ═════════════════════════════════ ⑥ Perplexity 화면 업로드 첨부 ════════════════════════════════════
wsp = os.path.join(TMP, "wsp")
os.makedirs(wsp)
open(os.path.join(wsp, "메모.txt"), "w", encoding="utf-8").write("첨부 메모 본문 — 기한은 5년.")
open(os.path.join(wsp, "scan.xyz"), "wb").write(b"\x00\x01\x02binary")
pj = dict(mode="M2")
hd_, miss = CM.pplx_ws_inline(pj, wsp, [dict(name="메모.txt", size=40), dict(name="scan.xyz", size=9)])
ai = {x["name"]: x["seats"]["pplx"]["mode"] for x in pj["attach_info"]}
check("Perplexity — 읽을 수 있는 첨부 글은 본문에 「=== 첨부: 메모.txt ===」 · 못 읽는 첨부 = 「받지 못했다」 지시문 · attach_info full_inline/none",
      "=== 첨부: 메모.txt ===\n첨부 메모 본문" in hd_ and "[받지 못한 첨부] scan.xyz" in hd_ and "첨부를 받지 못했다" in hd_ and miss == 1
      and ai == {"메모.txt": "full_inline", "scan.xyz": "none"} and pj["_r5k_pplx_none"] == ["scan.xyz"], hd_[:300])
check("못 받은 첨부 → 머리 경고 줄 「⚠ Perplexity 첨부 못 받음 — scan.xyz」",
      any("Perplexity 첨부 못 받음 — scan.xyz" in w for w in CM._warn_lines(dict(meta={"pplx_none": ["scan.xyz"]}, body="", verify="", late={}, resynth={}))))

# ═════════════════════════════════ ⑦ 검증대장 묶음 · 상한 ═══════════════════════════════════════════
x = ET.fromstring("<법령><조문><조문단위><조문번호>766</조문번호><조문여부>조문</조문여부><조문내용>제766조(손해배상청구권의 소멸시효)</조문내용>"
                  "<항><항내용>① 안 날로부터 3년간 행사하지 아니하면 소멸한다.</항내용></항></조문단위>"
                  "<조문단위><조문번호>767</조문번호><조문여부>전문</조문여부><조문내용>제7장</조문내용></조문단위></조문></법령>")
arts = CM.law_article_texts(x, 600)
check("조문 원문 — 법령 XML 한 번에 조마다(전문·장 제목 제외) · 항 본문 포함", list(arts) == [(766, None)] and "3년간" in arts[(766, None)], arts)
bj = dict(mode="M2")
pre = [dict(kind="조문", key=f"민법 제{i}조", state="PASS", art_text="가" * 500) for i in range(1, 40)]
bm = CM.bundle_md(bj, pre)
check("검증대장 입력 묶음 — 「다시 열지 마라」 · 총 상한(1만 2천 자)에서 끊고 「나머지 n조」 · 법령 수", "다시 열지 마라" in bm and "나머지" in bm
      and len(bm) < 13500 and bj["_r5k_bundle"]["laws"] == 1, (len(bm), bj.get("_r5k_bundle")))
check("검증대장 첫 호출 지시문에 조문 묶음 · 「[내용 대조]/[존재만]」 표지 지시",
      any(c["kind"] == "verify" and CM.BUNDLE_TASK.strip()[:20] in c["q"] for c in CL), [c["q"][:120] for c in CL if c["kind"] == "verify"][:1])
legal = [dict(kind="사건번호", key=f"2020다{i}", state="PENDING") for i in range(30)]
check("도구 상한 늘림 — 법률 질의(대상 ≥5) = 대상 × 0.5(최대 60) · 법률 아님 = 종전 · 시간 상한 비례(최대 900초)",
      CM.r5k_tool_cap(dict(mode="M2"), legal, 10, 25) == 25 and CM.r5k_tool_cap(dict(mode="M2"), legal * 3, 10, 25) == 50
      and CM.r5k_tool_cap(dict(mode="M2"), legal[:3], 0, 25) == 25 and CM.r5k_sec_cap({}, 300, 25, 50) == 600
      and CM.r5k_sec_cap({}, 300, 25, 200) == 900)
cv, mk = CM.verify_capped("| V3 | 민법 제999조 | G | 확인 불가 | 도구 상한 |\n| V4 | x | G | 확인 불가 | 원문 없음 |\n[내용 대조] [존재만] [존재만]")
check("상한 걸린 V# 만 골라냄(사유 「상한」) · 표지 셈", cv == [("V3", "민법 제999조")] and mk == dict(content=1, exist=2), (cv, mk))
check("사건 식별값 URL — 기본 = 지금 동작(model) · allow·block 값 · 엉뚱한 값 = model",
      CM.verify_case_url(dict()) == "model" and CM.verify_case_url(dict(opts={"verify_case_url": "block"})) == "block"
      and CM.verify_case_url(dict(opts={"verify_case_url": "zz"})) == "model" and "외부로 조회하지 마라" in CM.CASE_URL_RULE["block"])

# ═════════════════════════════════ ⑧ MCP ════════════════════════════════════════════════════════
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
tr = mc.tool_result(dict(run_id=r["job"]))
old = ("run_id", "state", "mode", "verdict", "head", "seats", "final", "note")
check("MCP council_result — 새 칸 summary(머리 마크다운) · decide_now · result_head · dispute_counts · export · late_answers · 옛 칸 그대로",
      tr.get("summary", "").startswith("> **판정") and isinstance(tr.get("decide_now"), list) and tr.get("result_head")
      and "export" in tr and tr.get("late_answers") == ["codex"] and all(k in tr for k in old) and isinstance(tr["head"], list), sorted(tr))
hm = mc.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "council_result", "arguments": {"run_id": r["job"]}}})
txt = hm["result"]["content"][0]["text"]
check("MCP tools/call council_result 글 = 결과 머리로 시작 → 「---」 → JSON(옛 소비자 그대로 읽힘)",
      txt.startswith("> **판정") and "\n---\n{" in txt and json.loads(txt.split("\n---\n", 1)[1]).get("run_id") == r["job"], txt[:200])
names = [t["name"] for t in mc.TOOLS]
check("MCP 도구 council_resynth(목록 끝·처리기) · 기존 4도구 그대로(차례 포함)", "council_resynth" in names and "council_resynth" in mc.HANDLERS
      and names[:4] == ["council_ask", "council_status", "council_result", "council_resolve"], names)

# ═════════════════════════════════ ⑨ 화면 ═══════════════════════════════════════════════════════
html = client.get("/").get_data(as_text=True)
vhtml = client.get(f"/view/{r['job']}").get_data(as_text=True)
rjs = rd(os.path.join(ROOT, "static", "council_render.js"))
rcss = rd(os.path.join(ROOT, "static", "council_render.css"))
CDN = re.compile(r"cdn\.jsdelivr|cdnjs\.|unpkg\.com|fonts\.googleapis|fonts\.gstatic|googletagmanager", re.I)
check("외부 CDN 0 — 화면 PAGE · 독립 VIEW_PAGE · council_render.js·css(글꼴·marked·highlight·DOMPurify = /static/vendor)",
      not CDN.search(html) and not CDN.search(vhtml) and not CDN.search(rjs) and not CDN.search(rcss)
      and all(f"/static/vendor/{v}" in m.PAGE for v in ("marked.min.js", "purify.min.js", "highlight.min.js")),
      [mm.group(0) for mm in CDN.finditer(html + vhtml)][:5])
vend = os.path.join(ROOT, "static", "vendor")
check("내장 라이브러리 파일 실재(marked · DOMPurify · highlight.js · 밝은/어두운 코드 색)",
      all(os.path.getsize(os.path.join(vend, f)) > 1000 for f in ("marked.min.js", "purify.min.js", "highlight.min.js", "hljs-github.min.css", "hljs-github-dark.min.css")))
check("정화 — md() 는 DOMPurify.sanitize 를 거친다 · DOMPurify 없으면 날글(escape) · style·form 금지",
      "DOMPurify.sanitize(" in rjs and "FORBID_TAGS" in rjs and re.search(r"if\s*\(!window\.DOMPurify", rjs) is not None, rjs[:200])
for st_ in ("/static/council_render.js", "/static/council_render.css", "/static/vendor/purify.min.js"):
    check(f"앱이 {st_} 를 준다(200)", client.get(st_).status_code == 200)
check("화면 — 읽기 보기 자리(#readv) · 좌석 비교 보기 단추 · 지난 기록 뷰어 = /api/view + CR.render", 'id="readv"' in html and "toggleRead" in html
      and "/api/view/" in html and "CR.render" in html)
if shutil.which("node"):
    for nm, src in (("PAGE", html), ("VIEW_PAGE", vhtml)):
        js = "\n;\n".join(re.findall(r"<script>(.*?)</script>", src, re.S))
        jf = os.path.join(TMP, nm + ".js")
        open(jf, "w", encoding="utf-8").write(js)
        p = subprocess.run(["node", "--check", jf], capture_output=True, text=True, encoding="utf-8", timeout=60)
        check(f"{nm} <script> 통째 node --check PASS", p.returncode == 0 and len(js) > 50, (p.stderr or "")[-300:])
    p = subprocess.run(["node", "--check", os.path.join(ROOT, "static", "council_render.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("static/council_render.js node --check PASS", p.returncode == 0, (p.stderr or "")[-300:])
else:
    skip("node --check 3건", "node 없음(이 기기)")
pjs = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
fn_names = re.findall(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", m.PAGE, re.M)   # 화면 제 함수만(안에 넣은 부품의 이름은 부품 안에 갇혀 있다)
dups = sorted({n for n in fn_names if fn_names.count(n) > 1})
glob_r = set(re.findall(r"window\.([A-Za-z_$][\w$]*)\s*=", rjs))
clash = sorted(glob_r & set(fn_names))
check("최상위 이름 겹침 0 — 화면 함수 이름 중복 0 · 그리기 부품 전역(window.CR) ↔ 화면 함수 겹침 0", not dups and not clash and glob_r == {"CR"}, (dups, clash, glob_r))
py_dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py")):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    py_dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("파이썬 최상위 함수 이름 중복 0(council_modes · multi_ai_app · council_mcp)", not any(py_dup.values()), py_dup)

# ═════════════════════════════════ ⑩ 실호출 0 보증 · 앞 회차 재실행 ═════════════════════════════════
check("실호출 0 보증 — 엔진·종합이 가짜 · 엔진 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0",
      CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report and not CLI_GUARD
      and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()),
      (CLI_GUARD[:3], rd(NOCLI_LOG)[:300]))
for name, n in (() if os.environ.get("R5K_QUICK") else (("test_r5i.py", 53),)):     # R5K_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=7200, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = rd(NOCLI_LOG).strip()
    check(f"{name} {n}항 다시 PASS(안에서 test_r5j 43 → r5h 35 → r5g 47 → r5f 50 → r5e 35 → r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-1500:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
