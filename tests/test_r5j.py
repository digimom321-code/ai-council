# -*- coding: utf-8 -*-
"""회차 5J 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0 보증. 실행: python tests/test_r5j.py  (실패 0 이면 rc 0)

항목: ①30만 자 첨부 — 파일 전문 좌석(Claude·ChatGPT·Gemini)은 가짜 좌석이 파일을 끝까지 읽은 길이 = 원본 · Claude·agy 인자 --add-dir
      ②Perplexity(fit) — 상한 안에서 문서마다 나눠 줄임 · 받은 글자(per_doc) · 좌석 칸 split · (분할 좌석 없음 = 조각 합 검사 SKIP — 결정)
      ③부분 전달 표시 4곳(질문 question.md · meta.json · 결과(final.md·/api/result) · MCP council_ask 응답 head) + status · 좌석 md · 종합 지시문 1줄
      ④작은 첨부(2만 자 이하)는 종전과 바이트 같은 블록 · r5j 끄면 종전 길(앞 2만 자)
      ⑤M3 큰 문서(6만 자 넘음) — 파일 전문 · Perplexity 줄임 · 응답부터 경고
      ⑥품질 우선 기본값 — MCP·M3·M7·M9 에만(심화 · 반박 켬·뒤 · 종합 xhigh · 좌석 노력 high 이상) · 화면 M1·M2 는 그대로 · 호출자 값 우선
      ⑦화면 HTML 통째 구문 검사 · MCP 칸·설명 ⑧실호출 0 보증 + test_r5h 35항 재실행(안에서 r5g → … → r5a·r5b).
엔진·pwm·Claude 종합은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
"""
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

TMP = tempfile.mkdtemp(prefix="r5j_")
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
REAL_ASK_CLAUDE, REAL_ASK_GEMINI, REAL_ASK_PPLX = m.ask_claude, m.ask_gemini, m.ask_pplx

RES = []
SKIPS = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


# ═════════════════════════════════ 시험 첨부 ══════════════════════════════════════════════════════
DOCS = os.path.join(TMP, "docs")
os.makedirs(DOCS)
BIG = os.path.join(DOCS, "big_report.txt")
lines = [f"{i:05d}면 본문 — 합의부 첨부 전문 전달 회귀용 줄입니다. 가나다라마바사아자차카타파하 abcdefghij {i}" for i in range(1, 5200)]
body = "\n".join(lines)
END_MARK = "마지막 면 제목: 끝표지 ZQX-300K"
body = (body + "\n")[: 300000 - len(END_MARK) - 1] + "\n" + END_MARK
open(BIG, "w", encoding="utf-8").write(body)
BIG_N = len(open(BIG, encoding="utf-8").read())
SMALL = os.path.join(DOCS, "small_note.md")
small_text = "# 작은 메모\n" + ("작은 첨부 본문 문장. " * 400)[:5000]
open(SMALL, "w", encoding="utf-8").write(small_text)
SMALL_N = len(open(SMALL, encoding="utf-8").read())

# ═════════════════════════════════ 가짜 엔진 · 가짜 Claude ══════════════════════════════════════════
PROMPTS, RECV, CFGS, PPLX_SENT = {}, {}, {}, []
CLI_GUARD = []
PTR_RE = re.compile(r"이 (?:첨부|문서)의 전문은 파일 (.+?) 에 있다")
SEC_RE = re.compile(r"^=== (?:첨부|문서): (.+?)(?: \([\d,]+자[^)]*\))? ===$", re.M)


def received(prompt):
    """가짜 좌석이 받은 첨부별 글자 — 파일 전달이면 그 파일을 끝까지 읽은 길이 · 아니면 질문 안 구획 길이."""
    out = {}
    hs = list(SEC_RE.finditer(prompt))
    for i, h in enumerate(hs):
        end = hs[i + 1].start() if i + 1 < len(hs) else len(prompt)
        blk = prompt[h.end():end]
        mm = PTR_RE.search(blk)
        if mm:
            out[h.group(1)] = ("file", len(open(mm.group(1), encoding="utf-8").read()))
        else:
            out[h.group(1)] = ("inline", len(blk.strip("\n")))
    return out


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        CFGS.setdefault(key, []).append(dict(c or {}))
        RECV.setdefault(key, []).append(received(q))
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        if CM.M3_HEAD in q:
            return True, (CM.M3_HEAD + "\n|---|---|---|---|---|---|\n"
                          f"| 1면 | 논리 | 중 | {key} 지적 | 원문 | https://example.org/{key} |\n")
        return True, f"{key} 의 답: 민법 제766조에 따라 안 날부터 3년이다 — {key}.\n"
    return fn


def fake_pplx_body(q, t, c=None):
    PPLX_SENT.append(q)
    return True, "pplx 의 답: 민법 제766조 — 안 날부터 3년."


m.ENGINE_DEFS["claude"]["fn"] = fake_seat("claude")
m.ENGINE_DEFS["codex"]["fn"] = fake_seat("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_seat("gemini")
m.ENGINE_DEFS["pplx"]["fn"] = REAL_ASK_PPLX          # 진짜 ask_pplx(pplx_fit 포함) · 본체 호출만 가짜
m._ask_pplx_body = fake_pplx_body

CL, REPORTS = [], []


def fake_ask_claude(q, t, c=None):
    kind = ("m3_synth" if "[검수 종합 — 교차 검수(심화) 뒤]" in q else
            "verify" if ("앱이 뽑은 「검증 대상 문장」" in q or "법학 논문의 사실검증 담당" in q) else "other")
    CL.append(dict(kind=kind, q=q, cfg=dict(c or {})))
    if kind == "verify":
        return True, "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |"
    if kind == "m3_synth":
        return True, "### 1. 결정·항목별 최종 판정\n| 결정·항목 | 최종 판정 | 근거 종류 | 이유 | 부작용 | 사람이 정할 것 |\n|---|---|---|---|---|---|\n| 1 | 보류 | 기계 | 대조 | 없음 | 아니오 |"
    return True, "# 최종보고서\n## 1. 결론\n기타"


m.ask_claude = fake_ask_claude


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORTS.append(dict(question=question, note=thread_note, report_cfg=dict(report_cfg or {}), kw=list(kw)))
    if kw.get("prompt") is not None:
        ok, out = fake_ask_claude(kw["prompt"], timeout, dict(claude_cfg or {}, tools="", effort=(report_cfg or {}).get("effort") or "high"))
        return ok, out, ""
    return True, "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문", "# 내부보고서\n시험"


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


def runfile(job, name):
    p = os.path.join(job.get("run_dir") or "", name)
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def meta_of(job):
    t = runfile(job, "meta.json")
    return json.loads(t) if t else {}


def reset():
    for x in (PROMPTS, RECV, CFGS):
        x.clear()
    del PPLX_SENT[:]
    del CL[:]
    del REPORTS[:]


E4 = ["claude", "codex", "gemini", "pplx"]
BN, SN = os.path.basename(BIG), os.path.basename(SMALL)

# ═════════════════════════════════ ① 30만 자 첨부 — 파일 전문 좌석 ═════════════════════════════════
reset()
code, r = ask(question="이 첨부의 마지막 면 제목은?", engines=E4, mode="M2", files=[BIG, SMALL], via="API")
j = wait_done(r["job"])
check("시험 첨부 — 원본 30만 자(가짜 보고서)", BIG_N == 300000, BIG_N)
for k in ("claude", "codex", "gemini"):
    got = (RECV.get(k) or [{}])[0]
    check(f"{k} — 큰 첨부 = 파일 전문(가짜 좌석이 끝까지 읽은 길이 {BIG_N:,} = 원본) · 작은 첨부 = 질문 안 전문",
          got.get(BN) == ("file", BIG_N) and got.get(SN) == ("inline", SMALL_N), got)
ai = {x["name"]: x for x in j.get("attach_info") or []}
check("attach_info — 큰 첨부 orig_chars 30만 · Claude·ChatGPT·Gemini mode=full_file·sent_chars=원본 · 작은 첨부 전 좌석 full_inline",
      ai[BN]["orig_chars"] == BIG_N and all(ai[BN]["seats"][k] == dict(mode="full_file", sent_chars=BIG_N) for k in ("claude", "codex", "gemini"))
      and all(ai[SN]["seats"][k]["mode"] == "full_inline" for k in E4), {k: ai[BN]["seats"].get(k) for k in E4})
fp = ai[BN].get("full_path") or ""
check("전문 파일 — 앱 저장 폴더 _attach/att_<sha16>.txt(ASCII 이름) · 내용 = 원본 그대로",
      os.path.basename(fp) == f"att_{ai[BN]['sha16']}.txt" and os.path.dirname(fp) == os.path.join(m.SAVE_DIR, "_attach")
      and open(fp, encoding="utf-8").read() == open(BIG, encoding="utf-8").read(), fp)
check("Claude·Gemini 좌석 설정에 첨부 폴더(_attach_dir) — Codex 는 읽기 전용 sandbox 그대로(인자 없음)",
      CFGS["claude"][0].get("_attach_dir") == os.path.dirname(fp) and CFGS["gemini"][0].get("_attach_dir") == os.path.dirname(fp),
      {k: CFGS[k][0].get("_attach_dir") for k in ("claude", "gemini")})
check("좌석 지시문 — 끝까지 읽으라는 말 · 줄 수 · 원본 글자 수", all("마지막 줄까지 읽는다" in PROMPTS[k][0] and f"원본 {BIG_N:,}자" in PROMPTS[k][0]
                                                       for k in ("claude", "codex", "gemini")), PROMPTS["claude"][0][:400])

# ═════════════════════════════════ ② Perplexity — 상한 안에서 나눠 줄임 ══════════════════════════════
pq = PPLX_SENT[0] if PPLX_SENT else ""
pp = ai[BN]["seats"].get("pplx") or {}
check("Perplexity 받은 글 ≤ 상한 4만 자 · 머리 「Perplexity 부분 입력」 · 큰 첨부 칸 split · sent_chars < 원본 · 작은 첨부는 전문",
      0 < len(pq) <= m.PPLX_INPUT_CAP and pq.startswith("[Perplexity 부분 입력") and pp.get("mode") == "split"
      and 0 < pp.get("sent_chars", 0) < BIG_N and ai[SN]["seats"]["pplx"] == dict(mode="full_inline", sent_chars=SMALL_N), (len(pq), pp))
check("Perplexity 는 첨부 전문을 받고 pplx_fit 이 줄였다(단계 사본 2만 자가 아니라) — 큰 첨부 받은 글자 > 2만",
      pp.get("sent_chars", 0) > 20000, pp)
skip("분할 좌석 조각 합 = 원본", "이 회차에 분할(차례 「첨부 k/n」) 좌석 없음 — [결정] Perplexity 는 API 1회 입력 약 4만 자라 나눠 보내도 한 번에 보는 양이 같다 · agy 는 파일 전문")

# ═════════════════════════════════ ③ 부분 전달 표시 4곳 + ═════════════════════════════════════════
line = CM.attach_partial_line(j)
check("부분 전달 줄 — 「⚠ 첨부 부분 전달 1건 — Perplexity: big_report.txt M/300,000자」",
      line.startswith("⚠ 첨부 부분 전달 1건 — Perplexity: big_report.txt ") and line.endswith(f"/{BIG_N:,}자"), line)
qmd = runfile(j, "question.md")
check("① 질문 question.md — 큰 첨부 구획 머리 「원본 300,000자 · 좌석 전달 방식: 파일 전문(…) / Perplexity …」 · 사람이 읽는 사본 앞 2만 자",
      f"[원본 {BIG_N:,}자 · 좌석 전달 방식: 파일 전문(Claude·ChatGPT·Gemini) / Perplexity 상한 안에서 나눠 줄임(Perplexity)" in qmd
      and "아래는 사람이 읽는 사본 — 앞 20,000자" in qmd and len(qmd) < 40000, qmd[:300])
check("단계 사본(job.question) = 종전 길이(앞 2만 자 + 머리·끝 표지) — 검증·종합 단계 지시문 길이 그대로",
      len(j["question"]) < 20000 + SMALL_N + 1000 and END_MARK not in j["question"], len(j["question"]))
mt = meta_of(j)
check("② meta.json — attach(좌석별 mode·sent_chars) · attach_partial_n 1 · attach_partial_line",
      mt.get("attach_partial_n") == 1 and mt.get("attach_partial_line") == line and mt["attach"][0]["seats"]["claude"]["mode"] == "full_file",
      {k: mt.get(k) for k in ("attach_partial_n", "attach_partial_line")})
fin = runfile(j, "final.md")
check("③ final.md 머리 — 첫 경고 줄이 첨부 부분 전달(Perplexity 부분 입력 경고와 같은 자리 · 먼저)",
      f"> **{line}**" in fin and fin.index(line) < fin.index("Perplexity 부분 입력"), fin[:500])
rp = client.get(f"/api/result/{j['id']}").get_json()
check("③ /api/result — head[0] = 부분 전달 줄 · attach_partial · attach",
      (rp.get("head") or [""])[0] == line and rp.get("attach_partial_n") == 1 and rp.get("attach"), rp.get("head"))
check("④ /api/ask 응답 — attach_partial_line(질의 시작 때 미리 잰 Perplexity 몫)", r.get("attach_partial_line", "").startswith("⚠ 첨부 부분 전달 1건"), r)
st = client.get(f"/api/status/{j['id']}").get_json()
check("/api/status — attach_partial_line · attach_partial", st.get("attach_partial_line") == line and len(st.get("attach_partial") or []) == 1,
      st.get("attach_partial_line"))
check("좌석 md — Perplexity 머리에 「⚠ 첨부 부분 전달 — big_report.txt M/N자」 · 전문 좌석 md 에는 없음",
      "⚠ 첨부 부분 전달 — big_report.txt" in runfile(j, "seat_pplx.md") and "첨부 부분 전달" not in runfile(j, "seat_claude.md"))
check("종합 지시문(thread_note) 1줄 — 「부분만 받은 좌석의 그 첨부 관련 주장은 근거 부족」",
      REPORTS and "[첨부 부분 전달]" in REPORTS[0]["note"] and "근거 부족으로 다룬다" in REPORTS[0]["note"], [x["note"][:200] for x in REPORTS])
idx = [json.loads(x) for x in open(CM.index_path(), encoding="utf-8") if x.strip()]
row = next((x for x in idx if x.get("run_id") == j["id"] and x.get("ev") == "end"), {})
check("지난 기록 줄(index end) — attach_partial", row.get("attach_partial") == line, row)

# MCP council_ask · council_status · council_result
spec3 = importlib.util.spec_from_file_location("council_mcp_t", os.path.join(ROOT, "mcp", "council_mcp.py"))
mc = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mc)
mc._ensure = lambda: None


def mc_http(method, path, body=None, timeout=30, raw=False):
    rr = client.post(path, json=body) if method == "POST" else client.get(path)
    if raw:
        return rr.status_code, rr.get_data(as_text=True)
    return rr.status_code, (rr.get_json() or {})


mc._http = mc_http
reset()
ra = mc.tool_ask(dict(question="이 첨부의 마지막 면 제목은?", mode="M2", files=[BIG], caller=dict(track="TEST5J")))
j2 = wait_done(ra["run_id"])
check("④ MCP council_ask 응답 head — 「⚠ 첨부 부분 전달 1건 — Perplexity: …」(곧바로 · 기다리지 않음)",
      (ra.get("head") or [""])[0].startswith("⚠ 첨부 부분 전달 1건 — Perplexity: big_report.txt") and ra.get("attach"), ra.get("head"))
rs = mc.tool_status(dict(run_id=ra["run_id"]))
rr_ = mc.tool_result(dict(run_id=ra["run_id"]))
check("MCP council_status head · council_result head[0]·attach·attach_partial·quality_first",
      (rs.get("head") or [""])[0].startswith("⚠ 첨부 부분 전달") and (rr_.get("head") or [""])[0].startswith("⚠ 첨부 부분 전달")
      and rr_.get("attach_partial_n") == 1 and (rr_.get("quality_first") or {}).get("on"), (rs.get("head"), rr_.get("head")))
dsc = " ".join(t["description"] for t in mc.TOOLS)
check("MCP 설명 — (회차 5J) 첨부 전문 · 부분 전달 · 품질 우선 기본값", dsc.count("(회차 5J)") >= 2 and "첨부 부분 전달" in dsc and "품질 우선" in dsc)

# ═════════════════════════════════ ④ 작은 첨부 바이트 같음 · r5j 끄면 종전 ══════════════════════════════
reset()
code, r = ask(question="작은 첨부 질문", engines=E4, mode="M2", files=[SMALL], via="API")
j3 = wait_done(r["job"])
new_prompts = {k: PROMPTS[k][0] for k in ("claude", "codex", "gemini")}
_on = CM.r5j_attach_on
CM.r5j_attach_on = lambda mode: False
reset()
code, r = ask(question="작은 첨부 질문", engines=E4, mode="M2", files=[SMALL], via="API")
j4 = wait_done(r["job"])
old_prompts = {k: PROMPTS[k][0] for k in ("claude", "codex", "gemini")}
check("작은 첨부(2만 자 이하) — 좌석이 받는 글이 5J 끄기 전후 바이트 같음 · 부분 전달 0",
      new_prompts == old_prompts and not CM.attach_partial(j3), [len(new_prompts[k]) - len(old_prompts[k]) for k in new_prompts])
reset()
code, r = ask(question="큰 첨부 질문", engines=E4, mode="M2", files=[BIG], via="API")
j5 = wait_done(r["job"])
got = (RECV.get("claude") or [{}])[0].get(BN)
check("r5j 끄면 종전 길 — 좌석은 앞 2만 자(질문 안) · attach_info 종전 꼴(cached_extract)", got == ("inline", 20000)
      and "orig_chars" not in (j5.get("attach_info") or [{}])[0], got)
CM.r5j_attach_on = _on

# ═════════════════════════════════ ⑤ M3 큰 문서 ═══════════════════════════════════════════════════
reset()
code, r = ask(question="", engines=[], mode="M3", files=[BIG], author_company="anthropic", via="API")
j6 = wait_done(r["job"])
m3 = (j6.get("attach_info") or [{}])[0]
cg = {k: (RECV.get(k) or [{}])[0].get(BN) for k in ("codex", "gemini")}
check("M3 큰 문서(30만 > 6만) — ChatGPT·Gemini = 파일 전문(끝까지 읽은 길이 = 원본) · 종전 「앞 60,000자만」 아님",
      cg["codex"] == ("file", BIG_N) and cg["gemini"] == ("file", BIG_N) and m3["seats"]["codex"]["mode"] == "full_file", cg)
check("M3 Perplexity — 상한 안 줄임(split) · 응답부터 경고 · meta attach_partial_n 1",
      m3["seats"]["pplx"]["mode"] == "split" and r.get("attach_partial_line", "").startswith("⚠ 첨부 부분 전달 1건")
      and meta_of(j6).get("attach_partial_n") == 1, (m3["seats"].get("pplx"), r.get("attach_partial_line")))
small_m3 = CM.m3_attach({}, [dict(path=SMALL, text=small_text)], ["codex", "gemini", "pplx"])
check("M3 작은 문서 — 블록이 종전과 같다(「=== 문서: 이름 (N자) ===」 + 전문) · 대체 없음",
      small_m3[0] == [f"=== 문서: {SN} ({len(small_text):,}자) ===\n{small_text}"] and small_m3[2] == [], small_m3[0][0][:80])

# ═════════════════════════════════ ⑥ 품질 우선 기본값 ═══════════════════════════════════════════════
qf2 = j2.get("quality_first") or {}
check("MCP M2 — 품질 우선 켬 · 수준 심화 · 반박 켬 · 시작 「뒤」(after_verify) · 종합 노력 xhigh · 심층 종합 xhigh",
      qf2.get("on") and CM.level_of(j2) == "deep" and CM.feature_on(j2, "rebut") and j2.get("rebut_start_used") == "after_verify"
      and ((j2.get("cfg") or {}).get("report") or {}).get("effort") == "xhigh" and CM.synth_effort(j2) == "xhigh", qf2)
check("MCP M2 — 호출자 features 칸을 흐리지 않음(meta features_caller = 빈 값 · 품질 우선 몫은 quality_first.applied)",
      meta_of(j2).get("features_caller") == {} and qf2["applied"].get("rebut") is True, meta_of(j2).get("features_caller"))
m.CFG["codex"]["effort"] = "medium"
m.CFG["claude"]["effort"] = ""
reset()
code, r = ask(question="자문 질문", engines=E4, mode="M7", via="화면")
j7 = wait_done(r["job"])
check("화면 M7(모드 대상) — 품질 우선 · 좌석 노력 high 이상으로 올림(ChatGPT medium→high · Claude 기본→high) · 응답 quality_first",
      (j7.get("quality_first") or {}).get("on") and j7["cfg"]["codex"]["effort"] == "high" and j7["cfg"]["claude"]["effort"] == "high"
      and (r.get("quality_first") or {}).get("why") == "모드 M7", (j7.get("quality_first"), r.get("quality_first")))
for mode in ("M1", "M2"):
    reset()
    code, r = ask(question="화면 질문", engines=E4, mode=mode, via="화면")
    jx = wait_done(r["job"])
    check(f"화면 {mode} — 품질 우선 없음(속도) · 노력·반박·시작 위치·종합 노력 종전 그대로",
          not jx.get("quality_first") and not jx.get("qf_features") and not (jx.get("opts") or {}) and jx["cfg"]["codex"]["effort"] == "medium"
          and ((jx.get("cfg") or {}).get("report") or {}).get("effort") != "xhigh"
          and ((jx.get("rebut_start_used") or "") in ("", "parallel")),
          (jx.get("quality_first"), jx.get("opts"), jx["cfg"]["codex"].get("effort"), jx.get("rebut_start_used"),
           ((jx.get("cfg") or {}).get("report") or {}).get("effort")))
reset()
code, r = ask(question="M3 검수", engines=[], mode="M3", files=[SMALL], author_company="anthropic", via="API")
j8 = wait_done(r["job"])
ms = [c for c in CL if c["kind"] == "m3_synth"]
check("M3(API · 모드 대상) — 품질 우선 · 검수 종합 노력 xhigh(종전 high) · 반박 켬 · 시작 위치 칸 없음(검증대장 없음)",
      (j8.get("quality_first") or {}).get("on") and ms and ms[0]["cfg"].get("effort") == "xhigh" and CM.feature_on(j8, "rebut")
      and "rebut_start" not in (j8.get("opts") or {}), (j8.get("quality_first"), [c["cfg"].get("effort") for c in ms]))
reset()
code, r = ask(question="M9 사실 검수", engines=[], mode="M9", files=[SMALL], author_company="anthropic", via="API")
j9 = wait_done(r["job"])
check("M9(모드 대상) — 품질 우선 켬 · 반박 없음(M9 길 그대로) · 좌석 노력 high 이상",
      (j9.get("quality_first") or {}).get("on") and "rebut" not in (j9.get("qf_features") or {}) and j9["cfg"]["codex"]["effort"] == "high",
      j9.get("quality_first"))
reset()
code, r = ask(question="호출자 값", engines=E4, mode="M2", via="MCP", level="review",
              features=dict(rebut=False, rebut_start="parallel", report_effort="high", synth_effort="high"),
              seat_cfg=dict(claude=dict(effort="low")))
jc = wait_done(r["job"])
qc = jc.get("quality_first") or {}
check("호출자 값 우선 — 수준 검토 · 반박 끔 · parallel · 종합 high · Claude low 그대로 · caller_kept 에 적힘",
      CM.level_of(jc) == "review" and not CM.feature_on(jc, "rebut") and (jc.get("opts") or {}).get("rebut_start") == "parallel"
      and (jc.get("opts") or {}).get("report_effort") == "high" and jc["cfg"]["claude"]["effort"] == "low"
      and {"수준 검토(호출자)", "반박(호출자)", "rebut_start(호출자)", "report_effort(호출자)", "claude 노력(호출자)"} <= set(qc.get("caller_kept") or []), qc)
m.CFG["codex"]["effort"] = m.DEFAULT_CONFIG["codex"].get("effort", "")
m.CFG["claude"]["effort"] = m.DEFAULT_CONFIG["claude"].get("effort", "")

# ═════════════════════════════════ 인자 — --add-dir ═══════════════════════════════════════════════
ARGV = []


def cap_run_cli(argv, question, timeout, **kw):
    ARGV.append(list(argv))
    return None, "", "", "[중단]"


_rc, _rr, _rp = m.run_cli, m._run, m._run_via_pty
m.run_cli = cap_run_cli
m._run = lambda argv, timeout=None, input=None, capture_output=False, **kw: (ARGV.append(["_run"] + list(argv)[:2]),
                                                                            subprocess.CompletedProcess(argv, 1, "", ""))[1]
m._run_via_pty = lambda argv, timeout: (ARGV.append(["_pty"] + list(argv)[:2]), None)[1]
m._meta_begin()
REAL_ASK_CLAUDE("q", 30, dict(m.CFG["claude"], _attach_dir=r"C:\x\_attach"))
REAL_ASK_GEMINI("q", 60, dict(m.CFG["gemini"], _attach_dir=r"C:\x\_attach"))
a_cl = next((a for a in ARGV if a and a[0] == "claude"), [])
a_ag = next((a for a in ARGV if a and a[0] == "agy"), [])
check("Claude 인자 --add-dir <첨부 폴더>(쓰기 도구 금지 규칙 그대로) · agy 인자 --add-dir 가 -p 앞(끝은 -p)",
      "--add-dir" in a_cl and a_cl[a_cl.index("--add-dir") + 1] == r"C:\x\_attach" and "--disallowedTools" in a_cl
      and "--add-dir" in a_ag and a_ag[-1] == "-p" and a_ag.index("--add-dir") < a_ag.index("-p"), (a_cl, a_ag))
ARGV.clear()
REAL_ASK_CLAUDE("q", 30, dict(m.CFG["claude"]))
check("첨부 폴더 없으면 Claude 인자에 --add-dir 없음(종전 그대로)", ARGV and "--add-dir" not in ARGV[0], ARGV[:1])
m.run_cli, m._run, m._run_via_pty = _rc, _rr, _rp

# ═════════════════════════════════ ⑦ 화면 통째 구문 검사 ═════════════════════════════════════════════
html = client.get("/").get_data(as_text=True)
check("화면 — 좌석 카드 「⚠ 첨부 부분 전달」 · 지난 기록 「첨부 부분 전달」·「품질 우선」 꼬리표",
      "j.attach_partial" in html and "e.attach_partial" in html and "e.quality_first" in html)
if shutil.which("node"):
    js = "\n;\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    jf = os.path.join(TMP, "page.js")
    open(jf, "w", encoding="utf-8").write(js)
    p = subprocess.run(["node", "--check", jf], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("화면 HTML 의 <script> 통째 node --check 구문 검사 PASS", p.returncode == 0 and len(js) > 10000, (p.stderr or "")[-300:])
else:
    skip("화면 구문 검사", "node 없음(이 기기)")

# ═════════════════════════════════ ⑧ 실호출 0 보증 · 앞 회차 재실행 ═════════════════════════════════
check("실호출 0 보증 — 엔진·종합이 가짜 · 엔진 프로세스 띄움 0 · MULTIAI_NO_CLI 기록 0",
      CM.A("ask_claude") is fake_ask_claude and CM.A("final_report") is fake_report and not CLI_GUARD
      and not (os.path.isfile(NOCLI_LOG) and open(NOCLI_LOG, encoding="utf-8").read().strip()),
      (CLI_GUARD[:3], open(NOCLI_LOG, encoding="utf-8").read()[:300] if os.path.isfile(NOCLI_LOG) else ""))
for name, n in (() if os.environ.get("R5J_QUICK") else (("test_r5h.py", 35),)):     # R5J_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=5400, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
    check(f"{name} {n}항 다시 PASS(안에서 test_r5g 47 → r5f 50 → r5e 35 → r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-800:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
