# -*- coding: utf-8 -*-
"""회차 5B 회귀 — 가짜 CLI · 실호출 0. 실행: python tests/test_r5b.py  (실패 0 이면 rc 0)

항목: 모델 목록 정리(계열 최신 · 별칭 중복 숨김 · 이전 판 · 저장값 보존 · 목록 없음) · /api/ask 옛 필드 그대로 · 새 필드 ·
      /api/result · run 폴더 · council.py 3명령·종료 코드 · protocol.yaml 읽기 · issues 형식 · M9 뽑기(유형별) ·
      기계 검증 넘김 · author_company 제외 · 상한 · 자동 생략(같음/다름/법률 근거/끔) · M2 issues · test_r5a 33항 재실행.
엔진·법제처·doi.org 는 전부 가짜로 바꾼다. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더 · 다른 포트).
"""
import importlib.util
import io
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5b_")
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

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


# ── 가짜 엔진 · 법제처 · doi.org ─────────────────────────────────────
ANSWERS = {"claude": "5", "codex": "5", "gemini": "5",
           "pplx": "5[1]\n\nCitations:\n[1]: https://a.example/x\n\n**출처**\n- https://a.example/x\n- https://b.example/y"}
PROMPTS = []


def fake_engine(key):
    def fn(q, t, c=None):
        PROMPTS.append((key, q))
        if "[항목 M9-" in q:            # M9 항목 대조 — 첫 항목을 의심으로
            import re
            ids = re.findall(r"\[항목 (M9-\d{3})\]", q)
            return True, "| 항목 | 판정 | 유형 | 지적 | 근거 |\n|---|---|---|---|---|\n" + \
                "\n".join(f"| {i} | {'의심' if n == 0 else '문제없음'} | 인용 | 시험 지적 {i} | https://example.org/{i} |"
                          for n, i in enumerate(ids))
        if "[짝 " in q:
            return True, ("| 짝 | 유형 | 원문 구절 | 역문 구절 | 지적 | 심각도 |\n|---|---|---|---|---|---|\n"
                          "| 문단1 | 수치변경 | 27.1 | 37.1 | 수치가 바뀜 | 상 |")
        if "독립 검수자" in q:
            return True, ("| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |\n|---|---|---|---|---|---|\n"
                          f"| §2 | 논리 | 상 | {key} 지적 하나 | 원문 | https://example.org/a |\n"
                          f"| §3 표 | 형식 | 하 | {key} 지적 둘 | | |")
        return True, ANSWERS.get(key, "5")
    return fn


for k in m.ENGINE_DEFS:
    m.ENGINE_DEFS[k]["fn"] = fake_engine(k)
CALLS = {"verify": 0, "report": 0}


def fake_verify(question, ordered, case_md, timeout, claude_cfg=None):
    CALLS["verify"] += 1
    return True, ("| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거(URL 또는 판례일련번호) |\n|---|---|---|---|---|\n"
                  "| V1 | 민법 제162조 제1항 | Claude | VERIFIED | https://www.law.go.kr/법령/민법/제162조 |\n"
                  "| V2 | 2099다1 | ChatGPT | REJECTED | 부존재 |")


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None):
    CALLS["report"] += 1
    return True, "## 1. 결론\n시험 보고서", "# 내부보고서\n시험"


m.verify_pass = fake_verify
m.final_report = fake_report
m.law_oc_value = lambda cfg=None: "TESTOC"


def fake_lookup(nos, oc, mcpdir="", routes=None):
    out = {}
    for n in nos:
        st = "확인" if n.startswith("2012") else ("미발견" if n.startswith("2099") else "미확인")
        out[n] = dict(no=n, status=st, route="법제처 사건번호 검색" if st == "확인" else "—", date="2013.12.18",
                      court="대법원", title="시험", id="123" if st == "확인" else "", note="", kind="prec")
    return out


m.lookup_cases = fake_lookup

LAW_XML = ("<LawSearch><law><법령명한글>민법</법령명한글><법령일련번호>999</법령일련번호><현행연혁코드>현행</현행연혁코드></law></LawSearch>")
SVC_XML = ("<법령><조문><조문단위><조문번호>162</조문번호><조문여부>조문</조문여부><조문제목>채권, 재산권의 소멸시효</조문제목></조문단위>"
           "<조문단위><조문번호>750</조문번호><조문여부>조문</조문여부><조문제목>불법행위의 내용</조문제목></조문단위></조문></법령>")
NET = []


class _R(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(url, timeout=None):
    u = url if isinstance(url, str) else url.full_url
    NET.append(u)
    if "lawSearch.do" in u:
        if "query=%EB%AF%BC%EB%B2%95" in u:      # 민법
            return _R(LAW_XML.encode("utf-8"))
        return _R(b"<LawSearch></LawSearch>")
    if "lawService.do" in u:
        return _R(SVC_XML.encode("utf-8"))
    if "doi.org/api/handles/" in u:
        if "10.9999" in u:
            import urllib.error
            raise urllib.error.HTTPError(u, 404, "nf", {}, None)
        return _R(b'{"responseCode": 1}')
    raise OSError("시험 — 외부 호출 차단 " + u)


REAL_URLOPEN = CM.urllib.request.urlopen
CM.urllib.request.urlopen = fake_urlopen
client = m.app.test_client()


def wait_done(jid, sec=30):
    t0 = time.time()
    while time.time() - t0 < sec:
        j = m.JOBS.get(jid)
        if j and j.get("done"):
            return j
        time.sleep(0.1)
    return m.JOBS.get(jid)


# ═════════════════════════════════ 1. 모델 목록 정리 ═══════════════════════════════
CAT = {"at": "2026-11-12T16:27", "agents": {
    "claude": {"ok": True, "models": [
        {"id": "opus", "alias": True, "target": "claude-opus-5-5"}, {"id": "fable", "alias": True, "target": "claude-fable-5-2"},
        {"id": "claude-fable-5-2"}, {"id": "claude-opus-5-5"}, {"id": "claude-fable-5-1"}, {"id": "claude-opus-4-8"},
        {"id": "claude-sonnet-5-5"}, {"id": "claude-haiku-4-5-20251001"}]},
    "codex": {"ok": True, "models": [{"id": "gpt-6.1-sol"}, {"id": "gpt-6-astra"}, {"id": "gpt-6.1-terra"},
                                      {"id": "gpt-6-sol"}, {"id": "gpt-6-luna"}, {"id": "gpt-5.6-sol"}, {"id": "gpt-5.6-luna"}]},
    "agy": {"ok": True, "models": [{"id": "gemini-4-argon", "efforts": ["low", "medium", "high"], "join": True},
                                    {"id": "gemini-3.8-flash", "efforts": ["low", "high"], "join": True},
                                    {"id": "gemini-3.7-flash", "efforts": ["high"], "join": True},
                                    {"id": "claude-opus-5-5", "efforts": ["high"], "join": True}]}}}
v = CM.model_views(CAT, agy_default="Gemini 3.1 Pro (High)", codex_default="gpt-6.1-sol")
lat = {k: [i for i, _ in x["latest"]] for k, x in v.items()}
old = {k: [i for i, _ in x["older"]] for k, x in v.items()}
check("모델 목록 — Claude 계열별 최신(별칭 줄만 · 같은 판 전체 ID 숨김)",
      lat["claude"][:2] == ["opus", "fable"] and "claude-opus-5-5" not in lat["claude"] and "claude-fable-5-2" not in lat["claude"]
      and "claude-sonnet-5-5" in lat["claude"] and "claude-haiku-4-5-20251001" in lat["claude"], str(lat["claude"]))
check("모델 목록 — 별칭 표기 「opus (→ claude-opus-5-5)」 · fable 은 목록 대상(5-2)",
      dict(v["claude"]["latest"])["fable"] == "fable (→ claude-fable-5-2)", str(v["claude"]["latest"][:2]))
check("모델 목록 — 이전 판에 숨긴 판(옛 판 + 별칭이 가린 전체 ID)",
      {"claude-fable-5-1", "claude-opus-4-8", "claude-opus-5-5", "claude-fable-5-2"} <= set(old["claude"]), str(old["claude"]))
check("모델 목록 — ChatGPT sol·astra·terra·luna 각 최신 1개",
      lat["codex"] == ["gpt-6.1-sol", "gpt-6-astra", "gpt-6.1-terra", "gpt-6-luna"] and set(old["codex"]) == {"gpt-6-sol", "gpt-5.6-sol", "gpt-5.6-luna"},
      str(lat["codex"]))
check("모델 목록 — ChatGPT 첫 줄 「목록의 sol 최신 → …」 유지", v["codex"]["first"] == "목록의 sol 최신 → gpt-6.1-sol")
check("모델 목록 — Gemini argon·flash 최신 판 × 노력 · claude 겹침 제외 · 옛 flash 숨김",
      lat["gemini"] == ["gemini-4-argon-high", "gemini-4-argon-medium", "gemini-4-argon-low",
                        "gemini-3.8-flash-high", "gemini-3.8-flash-low"] and old["gemini"] == ["gemini-3.7-flash-high"],
      str(lat["gemini"]) + str(old["gemini"]))
check("모델 목록 — Gemini 첫 줄 「agy 기본」 + settings 값이 최신 계열과 다르면 괄호",
      v["gemini"]["first"] == "agy 기본 (settings.json: Gemini 3.1 Pro (High))", v["gemini"]["first"])
v2 = CM.model_views(CAT, agy_default="Gemini 4 Argon (High)")
check("모델 목록 — settings 값이 최신이면 괄호 없음", v2["gemini"]["first"] == "agy 기본", v2["gemini"]["first"])
vb = CM.model_views(None, agy_default="")
check("모델 목록 — 목록 없음(보급용) = 내장 목록에 같은 규칙",
      [i for i, _ in vb["codex"]["latest"]] == ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"]     # 회차 5P — 내장 표 현행화(현행 + 직전 1개)
      and "gpt-6.1-sol" in [i for i, _ in vb["codex"]["older"]] and vb["claude"]["latest"][0][1] == "opus (→ claude-opus-5-5)",
      str(vb["codex"]))
check("모델 목록 — Perplexity 그대로(계열별 1개씩 · 4A 결정 17)", lat["pplx"] == CM.BUILTIN["pplx"] and not old["pplx"])
cat_path = os.path.join(VAULT, "Secretary", "_state", "model_catalog.json")
with open(cat_path, "w", encoding="utf-8") as fh:
    json.dump(CAT, fh)
m._CATALOG_CACHE.update(path=None, mtime=None, data=None)
r = client.get("/api/model_catalog").get_json()
check("/api/model_catalog — view 동봉(목록 있음)", r.get("ok") and set(r.get("view", {})) == {"claude", "codex", "gemini", "pplx"})
os.remove(cat_path)
m._CATALOG_CACHE.update(path=None, mtime=None, data=None)
r = client.get("/api/model_catalog").get_json()
check("/api/model_catalog — 목록 없음에도 view(내장 목록)", (not r.get("ok")) and r.get("view", {}).get("codex"))
with open(cat_path, "w", encoding="utf-8") as fh:
    json.dump(CAT, fh)
m._CATALOG_CACHE.update(path=None, mtime=None, data=None)
page = client.get("/").get_data(as_text=True)
check("화면 — 「이전 판…」 펼침 · 저장값이 숨긴 판이면 펼친 상태(값 보존) 코드",
      "const OLDER='__older__'" in page and "if(vv&&vv.older.some(x=>x[0]===cur))EXPAND[k]=true" in page
      and "sel.value=keep" in page and "'agy 기본'" in page and "Gemini 3.1 Pro (High)'}" not in page)
check("화면 — 모드 선택 UI 를 더하지 않음(결정 20 · 체크 하나 유지)",
      page.count('id="verify"') == 1 and "M3 교차" not in page and "mode:" not in page.split("async function go(")[-1][:3000])

# ═════════════════════════════════ 2. 규약 파일 ═══════════════════════════════════
P = CM.load_protocol()
check("protocol.yaml — M1~M9 정의 · 역할 지시문(M3~M9)",
      list(P["modes"]) == list(CM.MODES) and all(P["modes"][k].get("role") for k in ("M3", "M4", "M5", "M6", "M7", "M8", "M9"))
      and all(P["modes"][k].get("rounds_max", 0) <= 2 for k in CM.MODES))
with open(CM.PROTOCOL_PATH, encoding="utf-8") as fh:
    txt = fh.read()
import yaml  # noqa
check("protocol.yaml — 내장 파서 = PyYAML(보급용 기기 대비)", CM.mini_yaml(txt) == yaml.safe_load(txt))

# ═════════════════════════════════ 3. /api/ask 옛 필드 · 새 필드 ═══════════════════
r = client.post("/api/ask", json={"question": "2+3은? 숫자만", "engines": ["claude", "codex"], "verify": False})
jid = r.get_json().get("job")
j = wait_done(jid)
check("옛 필드만 — 그대로 동작(M1 · 검증 끔 · 보고서 0회)", j and j["done"] and j["mode"] == "M1" and not j["verify"]
      and CALLS["report"] == 0 and j["file"].startswith("internal_"), str((j or {}).get("file")))
rd = j.get("run_dir", "")
check("run 폴더 — <볼트>/_state/council/runs/<시각>_<id>/",
      rd.startswith(os.path.join(VAULT, "_state", "council", "runs")) and rd.endswith("_" + jid), rd)
check("run 폴더 — question.md · meta.json · seat_<엔진>.md",
      all(os.path.isfile(os.path.join(rd, f)) for f in ("question.md", "meta.json", "seat_claude.md", "seat_codex.md")))
meta = json.load(open(os.path.join(rd, "meta.json"), encoding="utf-8"))
check("meta.json — mode·좌석·실제 모델·소요·5값 · 원장 행(좌석 호출 1회 = 1행)",
      meta["mode"] == "M1" and meta["seats"]["claude"]["status"] == "PASS"
      and len(meta["ledger_rows"]) == 3          # 회차 5B-1 — Perplexity 필수(서버가 더함): claude·codex + pplx
      and {"at", "run_id", "mode", "seat", "model", "effort", "sec", "ok", "review_phase", "cost_kind"} <= set(meta["ledger_rows"][0]))
lr = os.path.join(VAULT, "_state", "council", "ledger_rows.jsonl")
check("원장 행 — council/ledger_rows.jsonl 덧붙이기", os.path.isfile(lr) and sum(1 for _ in open(lr, encoding="utf-8")) >= 2)
r = client.post("/api/ask", json={"question": "x", "engines": ["claude"], "mode": "M10"})
check("새 필드 — 잘못된 mode = 400", r.status_code == 400)
r = client.post("/api/ask", json={"question": "", "mode": "M3"})
check("새 필드 — M3 인데 files·folder 없음 = 400", r.status_code == 400)
r = client.post("/api/ask", json={"mode": "M3", "files": [os.path.join(TMP, "없는파일.md")]})
check("새 필드 — 없는 파일 = 400", r.status_code == 400)

# ═════════════════════════════════ 4. 자동 생략 (STEP 6) ═══════════════════════════
CALLS.update(verify=0, report=0)
r = client.post("/api/ask", json={"question": "2+3은? 숫자만", "engines": ["claude", "codex", "pplx"], "verify": True})
j = wait_done(r.get_json()["job"])
check("자동 생략 — 답 같음([1] 출처 표기 제거) · 법률 근거 없음 → 「일치 — 보고서 생략」 · 검증·보고서 0회",
      j.get("auto_skipped") and CALLS["verify"] == 0 and CALLS["report"] == 0 and "일치 — 보고서 생략" in j["report_output"]
      and j["file"].startswith("final_"), str((j.get("auto_skipped"), CALLS)))
fin = open(os.path.join(j["run_dir"], "final.md"), encoding="utf-8").read()
check("자동 생략 — final 자리에 「일치 — 보고서 생략」", "일치 — 보고서 생략" in fin)
check("자동 생략 — 정규화가 「**출처**」(콜론 없음)·Citations·[n]·URL 을 걷어냄(실호출 11-12 17:40 적발)",
      CM.normalize_answer(ANSWERS["pplx"]) == "5" and CM.normalize_answer("참고 자료: x") == "")
ANSWERS["codex"] = "6"
r = client.post("/api/ask", json={"question": "2+3은? 숫자만", "engines": ["claude", "codex"], "verify": True})
j = wait_done(r.get_json()["job"])
check("자동 생략 — 답 다름 → 끝까지(검증·보고서 1회씩)", not j.get("auto_skipped") and CALLS["verify"] == 1 and CALLS["report"] == 1)
ANSWERS["codex"] = "5"
CALLS.update(verify=0, report=0)
r = client.post("/api/ask", json={"question": "민법 제162조의 기간은? 숫자만", "engines": ["claude", "codex"], "verify": True})
j = wait_done(r.get_json()["job"])
check("자동 생략 — 법률 근거(조문) 있음 → 끝까지", not j.get("auto_skipped") and CALLS["report"] == 1)
check("M2 — issues.jsonl(검증대장 VERIFIED→PASS · REJECTED→FAIL)",
      os.path.isfile(os.path.join(j["run_dir"], "issues.jsonl")))
iss = [json.loads(x) for x in open(os.path.join(j["run_dir"], "issues.jsonl"), encoding="utf-8")]
check("issues 형식 — 필수 필드 · type 표 안 · verdict 5값 · status 제기",
      iss and all({"id", "run_id", "mode", "seat", "target", "type", "severity", "claim", "evidence", "verdict", "status"} <= set(x)
                  and x["type"] in CM.ISSUE_TYPES and x["verdict"] in ("PASS", "FAIL", "WARN", "PENDING", "SKIP")
                  and x["status"] == "제기" and x["severity"] in ("상", "중", "하") for x in iss)
      and [x["verdict"] for x in iss if x["seat"] == "검증대장(Claude)"] == ["PASS", "FAIL"], str(iss[:2])[:300])
m.CFG["report"]["auto_skip"] = "off"
CALLS.update(verify=0, report=0)
r = client.post("/api/ask", json={"question": "2+3은? 숫자만", "engines": ["claude", "codex"], "verify": True})
j = wait_done(r.get_json()["job"])
check("자동 생략 — report.auto_skip=off → 종전처럼 끝까지", not j.get("auto_skipped") and CALLS["report"] == 1)
m.CFG["report"]["auto_skip"] = "on"

# ═════════════════════════════════ 5. M3 · author_company · /api/result ═════════════════
doc = os.path.join(TMP, "plan.md")
with open(doc, "w", encoding="utf-8") as fh:
    fh.write("# 계획\n\n## §2\n문장 하나.\n")
before = open(doc, "rb").read()
PROMPTS.clear()
r = client.post("/api/ask", json={"mode": "M3", "files": [doc], "author_company": "anthropic",
                                  "caller": {"track": "5B", "round": "R1", "window": "합의부"}})
d = r.get_json()
check("author_company=anthropic → 좌석 Codex·Gemini(Claude 제외) + Perplexity(5B-1 필수)",
      d.get("seats") == ["codex", "gemini", "pplx"], str(d))
rr = client.get(f"/api/result/{d['job']}").get_json()
check("/api/result — 진행 중 state=running 또는 끝", rr.get("state") in ("running", "done") and rr.get("run_dir"))
j = wait_done(d["job"])
rr = client.get(f"/api/result/{d['job']}").get_json()
check("/api/result — 끝: run 폴더 · final·issues 경로 · 요지 ≤1000자",
      rr["state"] == "done" and rr["paths"]["final"] and rr["paths"]["issues"] and 0 < len(rr["summary"]) <= 1000, str(rr)[:300])
iss = [json.loads(x) for x in open(rr["paths"]["issues"], encoding="utf-8")]
check("M3 — 좌석별 이견 → issues.jsonl(WARN · 제기 · 심각도·위치)",
      len(iss) == 6 and all(x["verdict"] == "WARN" and x["status"] == "제기" for x in iss)   # 5B-1: 3좌석 x 2
      and {x["severity"] for x in iss} == {"상", "하"} and iss[0]["target"]["위치"] in ("§2", "§3 표"), str(iss[:1]))
check("M3 — 대상 파일 무수정(읽기만)", open(doc, "rb").read() == before)
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("M3 — meta caller·author·end_state outputs_ready", mt["caller"].get("track") == "5B" and mt["author_company"] == "anthropic"
      and mt["end_state"] == "outputs_ready" and all(r_["review_phase"] == "m3" for r_ in mt["ledger_rows"]
                                                     if r_["review_phase"] != "rebut"      # 회차 5D — M3 반박 1바퀴 기본 켬 → rebut 행이 더해진다
                                                     and r_.get("label") != "M3 검수 종합"))   # 회차 5G — M3 심화 검수 종합(Claude 1회) 행
r = client.post("/api/ask", json={"mode": "M3", "files": [doc], "author_company": "openai"})
check("author_company=openai → 좌석 Claude·Gemini + Perplexity(5B-1 필수)",
      r.get_json().get("seats") == ["claude", "gemini", "pplx"])
wait_done(r.get_json()["job"])
jid3 = d["job"]
saved = m.JOBS.pop(jid3)
rr = client.get(f"/api/result/{jid3}").get_json()
check("/api/result — 앱을 다시 띄운 뒤에도 run 폴더(meta.json)에서", rr.get("state") == "done" and rr.get("mode") == "M3", str(rr)[:200])
m.JOBS[jid3] = saved
check("/api/result — 없는 id = 404", client.get("/api/result/nonexist00").status_code == 404)

# ═════════════════════════════════ 6. M9 뽑기 · 기계 검증 · 좌석 · 상한 ═════════════════
ms = os.path.join(TMP, "manuscript.md")
with open(ms, "w", encoding="utf-8") as fh:
    fh.write("서론이다.\n\n대법원 2012다89399 판결과 2099다12345 판결은 「민법」 제162조와 민법 제999조를 인용하였다. "
             "근로기준법 제2조도 있다.\n\n"
             "「국제물품매매계약에 관한 국제연합 협약」과 Convention on the Law of the Sea 를 본다.\n\n"
             "Smith (2019) 와 홍길동, 「시험 논문」, 및 doi 10.1000/xyz123 그리고 10.9999/none 을 본다.\n\n"
             "손해액은 1,200,000원이고 비율은 35% 이며 2024년 3월 5일에 선고되었다.\n\n"
             "그는 “이 사건 규정은 명확성 원칙에 반하지 않는다”라고 하였다.\n")
items = CM.extract_items(ms, open(ms, encoding="utf-8").read())
types = {}
for it in items:
    types.setdefault(it["type"], []).append(it["text"])
check("M9 뽑기 — 유형별 1건 이상(사건번호·조문·조약·서지·수치·인용)",
      all(types.get(t) for t in ("사건번호", "조문", "조약", "서지", "수치", "인용")), json.dumps(types, ensure_ascii=False)[:400])
check("M9 뽑기 — 위치(줄·문단) · 문단 맥락", all(it["loc"].get("줄") and it["context"] for it in items))
PROMPTS.clear()
NET.clear()
mdoc_before = open(ms, "rb").read()
r = client.post("/api/ask", json={"mode": "M9", "files": [ms], "author_company": "anthropic", "caller": {"track": "5B"}})
j = wait_done(r.get_json()["job"])
txt = open(os.path.join(j["run_dir"], "items.md"), encoding="utf-8").read()
seat_text = "\n".join(q for _, q in PROMPTS)
blocks = seat_text.split("[항목 ")
sent = " ".join(b.split("\n")[2] if len(b.split("\n")) > 2 else "" for b in blocks[1:])
check("M9 — 좌석에 보낸 것 = 기계로 안 된 항목만(조문 PASS·사건번호 PASS 제외)",
      "«2012다89399»" not in sent and "«「민법」 제162조»" not in sent and "«2099다12345»" not in sent and "근로기준법 제2조" in sent,
      sent[:300])
check("M9 — 좌석에 파일 통째 금지(문단·항목만)", all("서론이다." not in q or "[항목" not in q for _, q in PROMPTS))
iv = {}
for ln in txt.splitlines():
    if ln.startswith("| M9-"):
        c = [x.strip() for x in ln.strip("|").split("|")]
        iv[c[3]] = c[4]
check("M9 판정 — 사건번호 실재 PASS · 미발견 FAIL(기계)", iv.get("2012다89399") == "PASS" and iv.get("2099다12345") == "FAIL", str(iv)[:300])
check("M9 판정 — 조문 실재 PASS · 현행본에 없는 조문 WARN · DOI 실재 PASS · DOI 없음 FAIL",
      iv.get("「민법」 제162조") == "PASS" and iv.get("민법 제999조") == "WARN" and iv.get("10.1000/xyz123") == "PASS"
      and iv.get("10.9999/none") == "FAIL", str(iv))
check("M9 판정 — 다수결 아님: 좌석 의견만 = WARN(지적)/PENDING(지적 없음)",
      set(v_ for k_, v_ in iv.items() if k_ not in ("2012다89399", "2099다12345", "「민법」 제162조", "민법 제999조",
                                                   "10.1000/xyz123", "10.9999/none")) <= {"WARN", "PENDING"})
check("M9 — items.md·issues.jsonl·final.md · 대상 파일 무수정",
      all(os.path.isfile(os.path.join(j["run_dir"], f)) for f in ("items.md", "issues.jsonl", "final.md", "meta.json"))
      and open(ms, "rb").read() == mdoc_before)
check("M9 — 법제처·doi.org 만 불렀다(가짜 망)", NET and all(("law.go.kr" in u) or ("doi.org" in u) for u in NET))
# 번역 짝 — 파일 2개(원문 영어 · 역문 한국어 · 문단 수 같음)
src = os.path.join(TMP, "src.md")
tgt = os.path.join(TMP, "tgt.md")
open(src, "w", encoding="utf-8").write("The rate was 27.1 per 100,000 workers.\n\nEleven lives were lost in 2010.\n")
open(tgt, "w", encoding="utf-8").write("근로자 10만 명당 37.1명이었다.\n\n2010년에 11명이 사망하였다.\n")
PROMPTS.clear()
r = client.post("/api/ask", json={"mode": "M9", "files": [src, tgt], "author_company": "anthropic"})
j = wait_done(r.get_json()["job"])
txt = open(os.path.join(j["run_dir"], "items.md"), encoding="utf-8").read()
check("M9 번역 — 파일 2개 문단 짝 · 원문에 없는 역문 수치(37.1) 기계 표시 · 좌석 지적 WARN",
      "| 문단1 | WARN | 37.1" in txt and any("[짝 문단1]" in q and "37.1" in q.split("[짝 문단1]")[1][:200] for _, q in PROMPTS), txt[:600])
iss = [json.loads(x) for x in open(os.path.join(j["run_dir"], "issues.jsonl"), encoding="utf-8")]
check("M9 번역 — issues type 수치변경", any(x["type"] == "수치변경" for x in iss))
open(tgt, "w", encoding="utf-8").write("근로자 10만 명당 27.1명이었다.\n")
r = client.post("/api/ask", json={"mode": "M9", "files": [src, tgt]})
j = wait_done(r.get_json()["job"])
txt = open(os.path.join(j["run_dir"], "items.md"), encoding="utf-8").read()
check("M9 번역 — 문단 수가 다르면 짝 PENDING", "짝 못 지음" in txt)
# 폴더 짝 규칙(번역 파이프라인 산출물: chunks/ ↔ translated/)
fold = os.path.join(TMP, "artifacts")
os.makedirs(os.path.join(fold, "chunks"))
os.makedirs(os.path.join(fold, "translated"))
json.dump({"id": "page_001", "body": "Rate 27.1."}, open(os.path.join(fold, "chunks", "page_001.json"), "w", encoding="utf-8"))
json.dump({"id": "page_001", "translated_text": "비율 27.1."}, open(os.path.join(fold, "translated", "page_001.json"), "w", encoding="utf-8"))
json.dump({"id": "page_002", "translated_text": "짝 없음"}, open(os.path.join(fold, "translated", "page_002.json"), "w", encoding="utf-8"))
inp = CM.collect_inputs([], fold)
check("M9 폴더 짝 — chunks/↔translated/ 같은 id · 원문 없는 쪽은 PENDING",
      [p["id"] for p in inp["pairs"]] == ["page_001"] and inp["pending"] and "page_002" in inp["pending"][0])
# 실호출 적발 3건(11-12 17:46) — NUL 제거 · URL 속 DOI · 번역 짝 원문 동일 표기
json.dump({"id": "page_003", "body": "Stable URL: https://www.jstor.org/stable/10.2307/24852166\nThis content downloaded from\n\x00\x00163.1 on Sun\nSee doi:10.9999/none ."},
          open(os.path.join(fold, "chunks", "page_003.json"), "w", encoding="utf-8"))
json.dump({"id": "page_003", "translated_text": "고정 URL: https://www.jstor.org/stable/10.2307/24852166\n참고 doi:10.9999/none ."},
          open(os.path.join(fold, "translated", "page_003.json"), "w", encoding="utf-8"))
os.remove(os.path.join(fold, "translated", "page_002.json"))
PROMPTS.clear()
r = client.post("/api/ask", json={"mode": "M9", "folder": fold, "author_company": "anthropic"})
j = wait_done(r.get_json()["job"])
txt = open(os.path.join(j["run_dir"], "items.md"), encoding="utf-8").read()
check("실호출 적발 — 좌석에 보내는 글에서 NUL 등 제어문자 제거(agy 표준입력 잘림)",
      PROMPTS and all("\x00" not in q for _, q in PROMPTS) and any("163.1 on Sun" in q for _, q in PROMPTS))
check("실호출 적발 — 다른 주소 속 10.2307/… 는 DOI 로 안 잡음 · doi: 표기는 잡음",
      "24852166" not in txt.split("## 항목")[-1] and "10.9999/none" in txt)
check("실호출 적발 — 번역 짝에서 기계 FAIL 이어도 원문에 같은 표기면 WARN(번역 환각 아님)",
      any("10.9999/none" in ln and "| WARN |" in ln and "번역 환각 아님" in ln for ln in txt.splitlines()), txt[-600:])
# 상한
PROMPTS.clear()
r = client.post("/api/ask", json={"mode": "M9", "files": [ms], "limits": {"seat_calls": 1, "items": 5}})
j = wait_done(r.get_json()["job"])
mt = json.load(open(os.path.join(j["run_dir"], "meta.json"), encoding="utf-8"))
check("상한 — 항목 5개로 자름 · 좌석 호출 1회 · meta 「상한 도달」",
      mt["items_n"] == 5 and len(mt["ledger_rows"]) == 1 and any("상한" in x for x in mt["limit_hit"]), str(mt["limit_hit"]))
# gate_reports 넘겨받기
gr = os.path.join(TMP, "gate.md")
open(gr, "w", encoding="utf-8").write("Gate19 PASS: 2012다89399\n")
r = client.post("/api/ask", json={"mode": "M9", "files": [ms], "gate_reports": [gr]})
j = wait_done(r.get_json()["job"])
txt = open(os.path.join(j["run_dir"], "items.md"), encoding="utf-8").read()
check("gate_reports — 게이트가 판정한 항목은 넘겨받음(SKIP · 다시 안 함)",
      any("2012다89399" in ln and "| SKIP |" in ln for ln in txt.splitlines()))

# ═════════════════════════════════ 7. council.py (다른 포트의 시험 서버) ═══════════════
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
CLI = [sys.executable, "-X", "utf8", os.path.join(ROOT, "council.py")]


def run_cli(*args, timeout=60):
    p = subprocess.run(CLI + list(args), env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return p.returncode, p.stdout, p.stderr


rc, out, err = run_cli("ask", "--mode", "M1", "-q", "2+3은? 숫자만", "--engines", "claude,codex")
jid = json.loads(out.splitlines()[0]).get("id") if rc == 2 and out else ""
check("council ask(--wait 없음) → 종료 코드 2(진행 중 반환)", rc == 2 and jid, f"rc={rc} {err[:200]}")
wait_done(jid)
rc, out, err = run_cli("status", jid)
check("council status → 0(끝)", rc == 0 and '"done": true' in out, f"rc={rc} {out[:200]} {err[:200]}")
rc, out, err = run_cli("result", jid)
check("council result → 0 · run 폴더", rc == 0 and json.loads(out).get("run_dir"), f"rc={rc} {err[:200]}")
rc, out, err = run_cli("ask", "--mode", "M3", "--files", doc, "--track", "5B", "--author", "anthropic", "--wait", timeout=120)
res = json.loads(out[out.index("\n") + 1:]) if rc == 0 else {}
check("council ask --mode M3 --files --track --wait → 0 · issues 경로", rc == 0 and res.get("paths", {}).get("issues"),
      f"rc={rc} {err[:200]}")
rc, out, err = run_cli("result", "nonexist00")
check("council result 없는 id → 1(실패)", rc == 1)
rc, out, err = run_cli("ask", "--mode", "M3")
check("council ask M3 입력 없음 → 1(실패)", rc == 1)
srv.shutdown()
# 8787 이 비어 있으면 띄운다 — 빈 포트에서 실제 앱을 띄우고 「종료」로 내린다(질의 0)
port2 = free_port()
env2 = dict(env, MULTIAI_PORT=str(port2))
p = subprocess.run(CLI + ["result", "nonexist00"], env=env2, capture_output=True, text=True, encoding="utf-8", timeout=90)
import urllib.request  # noqa
try:
    up = json.load(REAL_URLOPEN(f"http://127.0.0.1:{port2}/api/ping", timeout=5)).get("app") == "multiai"
except Exception:
    up = False
check("council — 포트가 비어 있으면 대시보드와 같은 명령으로 앱을 띄움", up and p.returncode == 1, f"rc={p.returncode}")
try:
    REAL_URLOPEN(urllib.request.Request(f"http://127.0.0.1:{port2}/api/shutdown", data=b"{}", method="POST",
                                                  headers={"Content-Type": "application/json"}), timeout=5)
except Exception:
    pass

# ═════════════════════════════════ 7-2. 화면 JS(node 가 있으면) ══════════════════════════
import shutil  # noqa
if shutil.which("node"):
    p = subprocess.run(["node", os.path.join(HERE, "js_modellist_check.js")], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    check("화면 JS — 「이전 판…」 펼침·저장값 보존·view 없음 폴백(node 실행 6항)", p.returncode == 0, p.stdout[-300:])
else:
    print("SKIP 화면 JS — node 없음(이 기기) · PASS 로 세지 않음")

# ═════════════════════════════════ 8. 회차 5A 회귀 ═══════════════════════════════════
p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "test_r5a.py")], capture_output=True, text=True,
                   encoding="utf-8", timeout=300)
last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
check("test_r5a.py 33항 다시 PASS", p.returncode == 0 and last and "PASS 33" in last[0] and "FAIL 0" in last[0],
      (last or [p.stdout[-300:]])[0])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
sys.exit(0 if n_ok == len(RES) else 1)
