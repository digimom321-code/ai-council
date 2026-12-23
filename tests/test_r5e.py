# -*- coding: utf-8 -*-
"""회차 5E 회귀 — 가짜 CLI · 가짜 HTTP · 실호출 0. 실행: python tests/test_r5e.py  (실패 0 이면 rc 0)

항목: ①rebut.start 두 판(검증대장과 나란히 · 검증대장 끝난 뒤 — 시작 시각으로 확인) ②지시문 4줄 단독 끔(반박·대조표 끈 채 켬·끔)
      ③report.effort(호출자 값 · 기본 high · meta) ④근거 문구 둘로(기계 확인 실패 먼저 · 안 됨) ⑤전부 대조 경로 없음이면 1줄
      ⑥URL 기계 확인(가짜 HTTP · 로컬 시험 서버 — HEAD·405→GET·404·내부 주소로 넘김 거절 · 차단 목록·robots·봇 응답·내부 주소 제외 ·
      같은 URL 한 번 · 시간 상한 · 「열림」≠ 주장 확인) ⑦긴 법령명(띄어 쓴 법령명 8개 · 가짜 DRF · 근거표와 M9 같은 함수)
      ⑧시험 경로 replay(좌석 답·반박·검증대장 재사용 · 호출 0 · TEST 만) ⑨test_r5d 재실행 PASS(안에서 r5c → r5b1 → r5a·r5b).
엔진·pwm 은 전부 가짜. 실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
"""
import http.server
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
import urllib.robotparser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5e_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.makedirs(os.path.join(VAULT, "_state"))
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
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

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:400]}"))


# ═════════════════════════════════ 가짜 엔진 ═════════════════════════════════════════════════════════
PROMPTS = {}
EV = {"rebut_start": [], "verify_end": [], "verify_n": 0, "answer_n": 0}
SLOW = {"rebut": 0.0}


def _answer(key, q):
    PROMPTS.setdefault(key, []).append(q)
    if "[교차 반박 1바퀴]" in q:
        EV["rebut_start"].append(time.time())
        if SLOW["rebut"]:
            time.sleep(SLOW["rebut"])
        return True, ("## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + CM.REBUT_HEAD_M2 + "\n|---|---|---|---|\n| A | 판례가 있다 | 근거 없음 | |\n"
                      "## ② 내 답에서 고칠 것\n- 없음\n## ③ 그래도 갈리는 점\n- 기산점 — A 는 행위 시, 나는 안 날\n")
    EV["answer_n"] += 1
    return True, f"{key} 의 답: 손해배상 청구권은 3년이다.\n둘째 줄 — {key}."


def fake_claude(q, t, c=None):
    ok, out = _answer("claude", q)
    return m._claude_result(0, json.dumps({"type": "result", "result": out, "modelUsage": {"claude-opus-5-5": {"outputTokens": 5}}}),
                            "", "", m._CALL.meta, want=(c or {}).get("model") or "")


def fake_other(key):
    def fn(q, t, c=None):
        if key == "codex":
            m._CALL.meta["model"] = "gpt-6.1-sol · high"
        return _answer(key, q)
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_claude
m.ENGINE_DEFS["codex"]["fn"] = fake_other("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_other("gemini")
m.ENGINE_DEFS["pplx"]["fn"] = fake_other("pplx")
VERIFY = {"sleep": 0.0}


def fake_verify(question, ordered, case_md, timeout, claude_cfg=None):
    EV["verify_n"] += 1
    time.sleep(VERIFY["sleep"])
    EV["verify_end"].append(time.time())
    return True, "| V# | 항목 | 주장 엔진 | 등급 | 확인 |\n|---|---|---|---|---|\n| V1 | 민법 제766조 | Claude | VERIFIED | law.go.kr |"


m.verify_pass = fake_verify
REPORT = []
REPORT_TEXT = {"v": ""}


def fake_report(question, ordered, ledger, timeout, claude_cfg=None, thread_note="", report_cfg=None, **kw):
    REPORT.append(dict(kw=dict(kw), report_cfg=dict(report_cfg or {}), ledger=ledger))
    return True, (REPORT_TEXT["v"] or "## 1. 결론\n시험 보고서 결론.\n\n## 2. 근거와 쟁점\n본문"), "# 내부보고서\n시험"


_REAL_FR = m.final_report
m.final_report = fake_report
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CM.check_cases = lambda items, oc, mcpdir="": None
URLCALLS = []
_real_check_urls = CM.check_urls
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
client = m.app.test_client()


def wait_done(jid, sec=40):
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


ENG = ["claude", "codex", "pplx"]
Q = "1. 소멸시효는?\n2. 기산점은?"

# ═════════════════════════════════ 0 규약 기본값(5E 판정 11-19) ═══════════════════════════════════
_t = open(os.path.join(ROOT, "protocol.yaml"), encoding="utf-8").read()
try:
    import yaml as _yaml
    _same = _yaml.safe_load(_t).get("r5e") == CM.mini_yaml(_t).get("r5e") and _yaml.safe_load(_t).get("r5d") == CM.mini_yaml(_t).get("r5d")
except ImportError:
    _same = True
check("규약 기본값 — M2 rebut_start parallel · report_effort 칸 없음(→ config high) · 근거 문구 둘로·URL 확인 켬 · M2 지시문 끔·M3 켬 · "
      "차단 목록은 쉼표 글(PyYAML·내장 파서 같은 값) · 5T 부터 목록은 비고 robots 끔(사용자 결정)",
      CM.feature_opt(dict(mode="M2"), "rebut_start") == "parallel" and CM.feature_opt(dict(mode="M2"), "report_effort") == ""
      and CM.r5e_on(dict(mode="M2"), "evidence_split") and CM.r5e_on(dict(mode="M2"), "url_check")
      and not CM.feature_on(dict(mode="M2"), "guide") and CM.feature_on(dict(mode="M3"), "guide")
      and CM._host_blocked("www.b.or.kr", "a.kr, b.or.kr") and not CM.r5e_conf("url_check").get("blocked_hosts")
      and not CM._truthy(CM.r5e_conf("url_check").get("robots")) and _same,
      (CM.r5e_conf("url_check"), _same))

# ═════════════════════════════════ ① rebut.start 두 판 ═════════════════════════════════════════════
check("rebut.start 기본 = parallel(규약 값 없음 · 5D 동작) · 호출자 값만 받음(모르는 값 버림)",
      CM.feature_opt(dict(mode="M2"), "rebut_start") in ("parallel", "after_verify")
      and CM.opts_arg(dict(features=dict(rebut_start="after_verify"))) == dict(rebut_start="after_verify")
      and CM.opts_arg(dict(features=dict(rebut_start="sideways", report_effort="ultra"))) == {},
      CM.feature_opt(dict(mode="M2"), "rebut_start"))
VERIFY["sleep"], SLOW["rebut"] = 1.0, 0.6
for start in ("parallel", "after_verify"):
    EV["rebut_start"].clear()
    EV["verify_end"].clear()
    code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=True, evidence=False, guide=False, rebut_start=start))
    j = wait_done(r["job"])
    st = [s for s in j["stages"] if s["name"].startswith("③'")]
    first = min(EV["rebut_start"] or [0])
    vend = (EV["verify_end"] or [0])[0]
    if start == "parallel":
        check("rebut.start=parallel — 반박이 검증대장 끝나기 전에 시작 · 단계 이름 「검증대장과 나란히」 · meta rebut_start",
              len(EV["rebut_start"]) == 3 and first < vend and st and "나란히" in st[0]["name"]
              and json.loads(runfile(j, "meta.json")).get("rebut_start") == "parallel", (first, vend, st))
    else:
        check("rebut.start=after_verify — 반박 3좌석 모두 검증대장 끝난 뒤 시작 · 단계 이름 「검증대장 끝난 뒤」 · meta opts·rebut_start",
              len(EV["rebut_start"]) == 3 and first >= vend and st and "끝난 뒤" in st[0]["name"]
              and json.loads(runfile(j, "meta.json")).get("rebut_start") == "after_verify"
              and json.loads(runfile(j, "meta.json")).get("opts", {}).get("rebut_start") == "after_verify", (first, vend, st))
VERIFY["sleep"], SLOW["rebut"] = 0.0, 0.0

# ═════════════════════════════════ ② 지시문 4줄 단독 ═══════════════════════════════════════════════
for g in (True, False):
    PROMPTS.clear()
    REPORT.clear()
    code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=False, evidence=False, guide=g))
    j = wait_done(r["job"])
    has = all(any(p.startswith("[답하는 방식 — 공통 4줄]") for p in PROMPTS.get(k, [])) for k in ENG)
    none = not any(p.startswith("[답하는 방식") for k in ENG for p in PROMPTS.get(k, []))
    kw = REPORT[-1]["kw"] if REPORT else None
    if g:
        check("4줄 단독 켬(반박·대조표 끔) — 좌석 지시문 맨 앞 4줄 · 종합엔 guide 인자만 · 반박 호출 0",
              has and kw == dict(guide=CM.GUIDE_LINES) and not j.get("rebut_calls"), (kw, j.get("rebut_calls")))
    else:
        check("4줄 단독 끔(반박·대조표 끔) — 좌석 지시문에 4줄 없음 · 종합 인자 0개(종전 꼴)", none and kw == {}, kw)

# ═════════════════════════════════ ③ report.effort ═════════════════════════════════════════════════
REPORT.clear()
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=False, evidence=False, guide=False, report_effort="xhigh"))
j = wait_done(r["job"])
mt = json.loads(runfile(j, "meta.json"))
check("report_effort=xhigh — 종합 report_cfg.effort xhigh · meta report_model.effort xhigh · 원장 report 행 effort xhigh",
      REPORT[-1]["report_cfg"].get("effort") == "xhigh" and (mt.get("report_model") or {}).get("effort") == "xhigh"
      and any(x.get("review_phase") == "report" and x.get("effort") == "xhigh" for x in mt.get("ledger_rows") or []),
      (REPORT[-1]["report_cfg"], mt.get("report_model")))
REPORT.clear()
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=False, evidence=False, guide=False))
j = wait_done(r["job"])
check("report_effort 없음 — 기본 high(config report.effort)", REPORT[-1]["report_cfg"].get("effort") == "high", REPORT[-1]["report_cfg"])
CAP = {}
_real_ask = m.ask_claude
m.ask_claude = lambda prompt, timeout, cfg=None: (CAP.update(cfg=cfg) or (True, "## 1. 결론\nx"))
# 진짜 final_report(바꿔 끼우기 전에 잡아 둔 것) — ★앱 모듈을 두 번 적재하지 않는다(CM.bind 가 진짜 엔진에 다시 묶인다 · 5E 사건)
_REAL_FR("q", [("Claude", True, "답")], "대장", 60, dict(model="fable"), report_cfg=dict(effort="xhigh"))
check("진짜 final_report — report_cfg.effort xhigh 가 Claude 호출 설정 effort 로 · 도구 끔", CAP["cfg"].get("effort") == "xhigh"
      and CAP["cfg"].get("tools") == "" and CAP["cfg"].get("model") == "fable", CAP.get("cfg"))
m.ask_claude = _real_ask

# ═════════════════════════════════ ④⑤ 근거 문구 둘로 · 1줄 ═════════════════════════════════════════
rows = [dict(claim="a", seats="x", basis="대법원 2099다1", dep=True, check="기계 FAIL — 2099다1 없음", route=True),
        dict(claim="b", seats="x", basis="https://x.org/a", dep=True, check="미검증", route=False),
        dict(claim="c", seats="x", basis="민법 제750조", dep=True, check="미검증 — 민법 제750조 조회 안 됨", route=True),
        dict(claim="d", seats="x", basis="없음", dep=False, check="미검증", route=False),
        dict(claim="e", seats="x", basis="2018다1", dep=True, check="기계 PASS — 2018다1 실재", route=True)]
sp = CM.unverified_split(rows)
check("근거 문구 둘로 — 결론 의존 중 실패 1 · 안 됨 2(대조 경로 없음 1 + 조회 안 됨 1) · 의존 아님 제외", sp == dict(failed=1, not_checked=2), sp)
h = CM.warn_head_split("## 1. 결론\n본문", sp)
check("결론 머리 — 실패가 먼저 · 다음 안 됨 · 「원문을 확인하지 않았다는 뜻이 아니라」 문구",
      re.match(r"## 1\. 결론\n\n> ⚠ 기계 확인 실패 1건[^\n]*\n> ⓘ 기계 확인 안 됨 2건[^\n]*원문을 확인하지 않았다는 뜻이 아니라", h)
      and "근거 미확인" not in h, h)
check("결론 머리 — 실패 0 이면 「안 됨」 1줄만 · 둘 다 0 이면 그대로 · 결론 머리 없으면 맨 앞",
      CM.warn_head_split("## 1. 결론\nx", dict(failed=0, not_checked=3)).count("> ") == 1
      and "⚠ 기계 확인 실패" not in CM.warn_head_split("## 1. 결론\nx", dict(failed=0, not_checked=3))
      and CM.warn_head_split("x", dict(failed=0, not_checked=0)) == "x"
      and CM.warn_head_split("본문", dict(failed=2, not_checked=0)).startswith("> ⚠ 기계 확인 실패 2건"))
allno = [dict(claim="a", seats="x", basis="https://x.org/a", dep=True, check="미검증", route=False,
              urls=[dict(url="https://x.org/a", state="열림", note="200")]),
         dict(claim="b", seats="x", basis="없음", dep=True, check="미검증", route=False)]
e1 = CM.evidence_md_split(allno)
check("전부 대조 경로 없음 — 표 대신 1줄(주장 수 · URL 열림 수 · 「열림」≠ 주장 확인)",
      "| # |" not in e1 and "주장 2건 — 모두 기계 대조 경로 없음" in e1 and "URL 열림 1" in e1 and "주장이 맞다는 뜻이 아니다" in e1
      and e1.count("\n> ") == 1, e1)
e2 = CM.evidence_md_split(rows[:1] + allno)
check("대조 경로 있는 행이 하나라도 있으면 표 · URL 칸 「URL 열림(200)」 · 아래 URL 합계 줄",
      "| # | 주장 |" in e2 and "미검증 · URL 열림(200)" in e2 and "> URL 열림 1 · 안 열림 0 · 확인 안 함 0" in e2, e2)

# M2 흐름 — 전부 대조 경로 없음(URL 만)
REPORT_TEXT["v"] = ("## 1. 결론\n결론.\n\n## 2. 근거와 쟁점\n본문\n" + CM.EVID_SPLIT + "\n" + CM.EVID_HEAD + "\n|---|---|---|---|---|\n"
                    "| 주장1 | Claude | https://a.example/1 | 예 | 아니오 |\n| 주장2 | ChatGPT | https://a.example/1 및 없음 | 예 | 예 |\n")
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=False, evidence=True, guide=False))
j = wait_done(r["job"])
fin = runfile(j, "final.md")
mt = json.loads(runfile(j, "meta.json"))
res = client.get(f"/api/result/{j['id']}").get_json()
check("M2 흐름 — 전부 대조 경로 없음 → 대조표 1줄 · 결론 머리 「ⓘ 기계 확인 안 됨 2건」만 · meta·result·색인 unverified 둘로",
      "모두 기계 대조 경로 없음" in fin and "| # | 주장 |" not in fin and re.search(r"## 1\. 결론\n\n> ⓘ 기계 확인 안 됨 2건", fin)
      and "⚠ 기계 확인 실패" not in fin and mt.get("unverified") == dict(failed=0, not_checked=2) and mt.get("unverified_n") == 2
      and res.get("unverified") == dict(failed=0, not_checked=2)
      and any(json.loads(ln).get("unverified") == dict(failed=0, not_checked=2)
              for ln in open(CM.index_path(), encoding="utf-8") if j["id"] in ln and '"end"' in ln), (fin[:400], mt.get("unverified")))
check("meta.evidence 행 — route · urls(상태·코드) 기록", all("route" in x and isinstance(x.get("urls"), list) for x in mt.get("evidence") or [])
      and (mt["evidence"][0]["urls"] or [{}])[0].get("state") == "열림", mt.get("evidence"))
REPORT_TEXT["v"] = ""

# ═════════════════════════════════ ⑥ URL 기계 확인 ═════════════════════════════════════════════════
CM.check_urls = _real_check_urls


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _go(self, head):
        p = self.path
        if p.startswith("/nohead") and head:
            self.send_response(405)
            self.end_headers()
        elif p.startswith("/missing"):
            self.send_response(404)
            self.end_headers()
        elif p.startswith("/redir"):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/inner")
            self.end_headers()
        elif p.startswith("/cf"):
            self.send_response(403)
            self.send_header("cf-mitigated", "challenge")
            self.end_headers()
        else:
            self.send_response(200)
            self.end_headers()
            if not head:
                self.wfile.write(b"ok")
        HITS.append((("HEAD" if head else "GET"), p))

    def do_HEAD(self):
        self._go(True)

    def do_GET(self):
        self._go(False)


HITS = []
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{srv.server_address[1]}"
r_ok = CM._open_once(B + "/ok", 5)
HITS_ok = list(HITS)
r_nh = CM._open_once(B + "/nohead", 5)
r_404 = CM._open_once(B + "/missing", 5)
r_cf = CM._open_once(B + "/cf", 5)
try:
    CM._open_once(B + "/redir", 5)
    redir = "열림"
except Exception as e:
    redir = type(e).__name__
check("_open_once(로컬 시험 서버) — HEAD 200 은 HEAD 1회 · 405 면 GET 1회 · 404 · 봇 확인 응답(cf-mitigated) 표시 · 내부 주소로 넘김 거절",
      r_ok[0] == 200 and HITS_ok == [("HEAD", "/ok")] and r_nh[0] == 200 and ("GET", "/nohead") in HITS
      and r_404[0] == 404 and r_cf[2] is True and redir in ("URLError",), (r_ok, r_nh, r_404, r_cf, redir, HITS))
srv.shutdown()

# check_urls — 판정 규칙(가짜 열기 · 가짜 이름 풀이 · robots 미리 채움)
OPEN = []
_real_open, _real_gai, _real_rob = CM._open_once, socket.getaddrinfo, dict(CM._ROBOTS)


def fake_open(u, t):
    OPEN.append(u)
    if "slow" in u:
        time.sleep(1.2)
    if "bot" in u:
        return 403, u, True
    if "gone" in u:
        return 404, u, False
    return 200, u.replace("/old", "/new"), False


def fake_gai(host, *a, **k):
    if host == "intra.example.com":
        return [(2, 1, 6, "", ("10.1.2.3", 0))]
    return [(2, 1, 6, "", ("93.184.216.34", 0))]


CM._open_once = fake_open
socket.getaddrinfo = fake_gai
rp = urllib.robotparser.RobotFileParser()
rp.parse(["User-agent: *", "Disallow: /private"])
CM._ROBOTS["https://pub.example.com"] = rp
for h in ("https://a.example.org", "https://b.example.org", "https://www.lawprofessors.or.kr", "https://slow.example.org", "https://x.example.net"):
    rp2 = urllib.robotparser.RobotFileParser()
    rp2.parse([])
    CM._ROBOTS[h] = rp2
urls = ["https://a.example.org/ok", "https://a.example.org/ok", "https://b.example.org/old/x", "https://a.example.org/gone",
        "https://www.lawprofessors.or.kr/bbs/board.php?bo_table=papers", "http://localhost:8787/api", "http://192.168.0.5/x",
        "https://intra.example.com/doc", "http://intranet/doc", "https://pub.example.com/private/a", "https://a.example.org/bot",
        "ftp://files.example.org/a"]
cr = CM.check_urls(urls, dict(budget=30, timeout=3, robots=True, blocked_hosts="lawprofessors.or.kr"))      # 5T — 두 값은 이제 켜야 돈다
check("check_urls — 열림 · 다른 주소로 열림 · 404 안 열림 · 같은 URL 은 한 번만 연다",
      cr["https://a.example.org/ok"]["state"] == "열림" and cr["https://b.example.org/old/x"]["note"].endswith("다른 주소")
      and cr["https://a.example.org/gone"]["state"] == "안 열림" and OPEN.count("https://a.example.org/ok") == 1, (cr, OPEN))
check("check_urls — 열지 않음: 차단 목록(봇 확인·robots 사이트) · 내부 주소(localhost·사설망·이름이 사설 IP·한 낱말 호스트) · robots Disallow · 봇 확인 응답 · 주소 꼴 아님",
      cr["https://www.lawprofessors.or.kr/bbs/board.php?bo_table=papers"]["note"].startswith("차단")
      and all(cr[u]["note"] == "내부 주소" for u in ("http://localhost:8787/api", "http://192.168.0.5/x", "https://intra.example.com/doc", "http://intranet/doc"))
      and cr["https://pub.example.com/private/a"]["note"] == "차단 — robots"
      and cr["https://a.example.org/bot"]["state"] == "확인 안 함" and "봇 확인" in cr["https://a.example.org/bot"]["note"]
      and cr["ftp://files.example.org/a"]["note"] == "주소 꼴 아님"
      and not any(u in OPEN for u in ("https://www.lawprofessors.or.kr/bbs/board.php?bo_table=papers", "http://localhost:8787/api",
                                      "http://192.168.0.5/x", "https://intra.example.com/doc", "https://pub.example.com/private/a")), cr)
OPEN.clear()
t0 = time.time()
cr2 = CM.check_urls([f"https://slow.example.org/{i}" for i in range(6)], dict(budget=1.0, timeout=2, workers=2))
check("check_urls — 시간 상한(budget) 넘긴 것은 「확인 안 함 — 시간 상한」 · 전체가 상한 근처에서 끝남",
      any(v["note"] == "시간 상한" for v in cr2.values()) and time.time() - t0 < 6, (cr2, time.time() - t0))
cache = {}
CM.check_urls(["https://x.example.net/a"], {}, cache)
n1 = len(OPEN)
CM.check_urls(["https://x.example.net/a"], {}, cache)
check("check_urls — 질의 안 캐시(같은 URL 두 번째 호출은 열지 않음)", len(OPEN) == n1, OPEN)
jj = dict(mode="M2", case_table=[])
rows = CM.machine_check_rows(jj, [dict(claim="a", seats="x", basis="https://x.example.net/z 와 https://x.example.net/z", dep=True, disputed=False),
                                  dict(claim="b", seats="x", basis="https://x.example.net/z", dep=True, disputed=False)])
check("근거표 — 두 행에 같은 URL 이어도 한 번만 열기 · 행마다 urls · 기계 검증은 그대로 「미검증」(URL 열림 ≠ 주장 확인)",
      OPEN.count("https://x.example.net/z") == 1 and all(r["urls"] and r["urls"][0]["state"] == "열림" for r in rows)
      and all(r["check"] == "미검증" and r["route"] is False for r in rows), rows)
CM._open_once, socket.getaddrinfo = _real_open, _real_gai
CM._ROBOTS.clear()
CM._ROBOTS.update(_real_rob)

# ═════════════════════════════════ ⑦ 긴 법령명 ═════════════════════════════════════════════════════
LAWS = {"상고심절차에관한특례법": ("상고심절차에 관한 특례법", {(4, None)}),
        "의료사고피해구제및의료분쟁조정등에관한법률": ("의료사고 피해구제 및 의료분쟁 조정 등에 관한 법률", {(27, None)}),
        "채무자회생및파산에관한법률": ("채무자 회생 및 파산에 관한 법률", {(382, None)}),
        "독점규제및공정거래에관한법률": ("독점규제 및 공정거래에 관한 법률", {(45, None)}),
        "근로자퇴직급여보장법": ("근로자퇴직급여 보장법", {(8, None)}),
        "민사소송등인지법": ("민사소송 등 인지법", {(2, None)}),
        "부정경쟁방지및영업비밀보호에관한법률": ("부정경쟁방지 및 영업비밀보호에 관한 법률", {(2, 2)}),
        "국민체육진흥법": ("국민체육진흥법", {(18, None)}),
        "가사소송법": ("가사소송법", {(2, None)})}
DRF = []


def fake_drf(law, key, oc, cache, timeout=25):
    DRF.append(law)
    if key in LAWS:
        nm, arts = LAWS[key]
        cache[key] = dict(err="", found=True, name=nm, mst="1", arts={a: "" for a in arts})
    else:
        cache[key] = dict(err="", found=False, cands=[])
    return cache[key]


CM._drf_law = fake_drf
TXT = ("상고심절차에 관한 특례법 제4조, 의료사고 피해구제 및 의료분쟁 조정 등에 관한 법률 제27조 · 채무자 회생 및 파산에 관한 법률 제382조, "
       "독점규제 및 공정거래에 관한 법률 제45조, 근로자퇴직급여 보장법 제8조. 민사소송 등 인지법 제2조, "
       "부정경쟁방지 및 영업비밀보호에 관한 법률 제2조의2, 그리고 「국민체육진흥법」 제18조. 이 사건에서는 가사소송법 제2조. 같은 법 제3조.")
hits = CM.statute_hits(TXT)
check("statute_hits — 띄어 쓴 법령명마다 앞 낱말 붙인 후보(긴 것부터) · 「」 법령명은 후보 1개 · 「법률」 끝 낱말도 잡음",
      any(c[0] == "상고심절차에 관한 특례법" or "상고심절차에 관한 특례법" in c for _, _, c in hits)
      and any("의료사고 피해구제 및 의료분쟁 조정 등에 관한 법률" in c for _, _, c in hits)
      and any(law == "국민체육진흥법" and c == ["국민체육진흥법"] for _, law, c in hits), [(law, c[:3]) for _, law, c in hits])
items = [dict(type="조문", text=mm.group(0), law=law, art=int(mm.group(4)), branch=int(mm.group(5)) if mm.group(5) else None, law_cands=c)
         for mm, law, c in hits if law not in ("같은 법", "동법", "이 법", "법")]
CM.check_statutes(items, "OC", {})
got = {it["law"]: it.get("machine") for it in items}
want = ["상고심절차에 관한 특례법", "의료사고 피해구제 및 의료분쟁 조정 등에 관한 법률", "채무자 회생 및 파산에 관한 법률",
        "독점규제 및 공정거래에 관한 법률", "근로자퇴직급여 보장법", "민사소송 등 인지법", "부정경쟁방지 및 영업비밀보호에 관한 법률"]
check("긴 법령명 7개(띄어 씀) — DRF 정확 일치로 법령명 전체 확정 · 조문 PASS · 항목 글 = 「<법령명> 제N조」",
      all(got.get(w) == "PASS" for w in want) and any(it["text"] == "부정경쟁방지 및 영업비밀보호에 관한 법률 제2조의2" for it in items),
      (got, [it["text"] for it in items]))
check("「」 법령명 · 앞에 일반 낱말이 붙은 법령명(「이 사건에서는 가사소송법」) → 짧은 이름으로 확정 · 「같은 법」 제외",
      got.get("국민체육진흥법") == "PASS" and got.get("가사소송법") == "PASS"
      and not any(it["law"].startswith("이 사건") for it in items) and not any(it["law"] == "법" for it in items), got)
d_ex = CM.extract_items("doc.md", TXT)
st_ex = [it for it in d_ex if it["type"] == "조문"]
CM.check_statutes(st_ex, "OC", {})
check("M9 조문 길(extract_items → check_statutes)도 같은 함수 — 긴 법령명 7개 확정",
      sum(1 for it in st_ex if it["law"] in want and it.get("machine") == "PASS") == 7, [(it["law"], it.get("machine")) for it in st_ex])
jj = dict(mode="M2", case_table=[])
rr = CM.machine_check_rows(jj, [dict(claim="상고", seats="x", basis="상고심절차에 관한 특례법 제4조", dep=True, disputed=False),
                                dict(claim="파산", seats="x", basis="채무자 회생 및 파산에 관한 법률 제999조", dep=True, disputed=False)], oc="OC")
check("근거표 — 긴 법령명 「현행 실재」 PASS · 없는 조문은 FAIL(법령명 전체로 표시)",
      rr[0]["check"].startswith("기계 PASS — 상고심절차에 관한 특례법 제4조") and rr[1]["check"].startswith("기계 FAIL — 채무자 회생 및 파산에 관한 법률 제999조"),
      [r["check"] for r in rr])
check("「법률 제3조」 처럼 앞 낱말 없는 「법률」 은 조문 항목으로 만들지 않음(종전 동작)",
      not [it for it in CM.extract_items("d.md", "법률 제3조에 따라") if it["type"] == "조문"])

# ═════════════════════════════════ ⑧ 시험 경로 replay ══════════════════════════════════════════════
check("실호출 0 보증 — 모듈(CM)이 이 시험의 가짜 엔진·가짜 종합에 묶여 있음(5E 사건 재발 방지)",
      CM.G["_g"] is m.__dict__ and CM.A("ENGINE_DEFS")["codex"]["fn"].__name__ == "fn" and CM.A("final_report") is fake_report)
REPORT_TEXT["v"] = ""
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=True, evidence=False, guide=True))
src = wait_done(r["job"])
n_ans, n_ver, n_reb = EV["answer_n"], EV["verify_n"], len(EV["rebut_start"])
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=True, evidence=False, guide=True, replay=src["id"]),
              caller=dict(track="TEST", round="5E"))
j = wait_done(r["job"])
check("replay(answers) — 좌석 호출 0(답 그대로) · 검증대장·반박은 새로 · 원장 answer 행 replayed",
      code == 200 and EV["answer_n"] == n_ans and EV["verify_n"] == n_ver + 1 and len(EV["rebut_start"]) == n_reb + 3
      and all(j["results"][k]["output"] == src["results"][k]["output"] for k in ENG)
      and all(x.get("replayed") for x in CM.ledger_rows(j) if x.get("review_phase") == "answer"),
      (code, r, EV["answer_n"] - n_ans, EV["verify_n"] - n_ver))
n_ans, n_ver, n_reb = EV["answer_n"], EV["verify_n"], len(EV["rebut_start"])
REPORT.clear()
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=True, evidence=False, guide=True, replay=src["id"], replay_upto="verify",
                                                                report_effort="xhigh"), caller=dict(track="TEST", round="5E"))
j2 = wait_done(r["job"])
check("replay(verify) — 좌석·반박·검증대장 호출 0 · 반박 지적 같은 수로 다시 파싱 · 종합만 새로(effort xhigh) · 검증대장 글 같음",
      EV["answer_n"] == n_ans and EV["verify_n"] == n_ver and len(EV["rebut_start"]) == n_reb
      and sum(len(v.get("rows") or []) for v in (j2.get("rebut") or {}).values()) == sum(len(v.get("rows") or []) for v in (src.get("rebut") or {}).values())
      and len(j2.get("rebut") or {}) == 3 and REPORT and REPORT[-1]["report_cfg"].get("effort") == "xhigh"
      and REPORT[-1]["ledger"] == src["verify_output"] and not j2.get("rebut_calls"),
      (EV["answer_n"] - n_ans, EV["verify_n"] - n_ver, len(EV["rebut_start"]) - n_reb, j2.get("rebut")))
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(rebut=False, evidence=False, replay=src["id"]))
j3 = wait_done(r["job"])
check("replay — 호출자 track 이 TEST 가 아니면 받지 않음(좌석을 실제로 부름)", code == 200 and not (j3.get("opts") or {}).get("replay")
      and EV["answer_n"] == n_ans + 3, (j3.get("opts"), EV["answer_n"] - n_ans))
code, r = ask(question=Q, engines=ENG, mode="M2", features=dict(replay="0000000000"), caller=dict(track="TEST"))
check("replay — 없는 run 이면 400(질의 만들지 않음)", code == 400 and "replay" in (r or {}).get("error", ""), (code, r))
body = "# Claude — PASS · 12.3초\n\n`opus · effort high`\n\n> 지정 opus · 주 모델 x · 일치\n> 둘째 줄\n\n본문 첫 줄\n> 본문 안 인용\n끝\n"
check("seat_<좌석>.md 머리 벗기기 — 본문 안 「>」 줄은 남김", CM._seat_body(body) == "본문 첫 줄\n> 본문 안 인용\n끝", repr(CM._seat_body(body)))

# ═════════════════════════════════ ⑨ test_r5d 재실행 ═══════════════════════════════════════════════
for name, n in (() if os.environ.get("R5E_QUICK") else (("test_r5d.py", 46),)):     # R5E_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=2400)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"{name} {n}항 다시 PASS(안에서 test_r5c 82 → r5b1 88 → r5a 33 · r5b 68)", p.returncode == 0 and last and f"PASS {n}" in last[0]
          and "FAIL 0" in last[0], (last or [p.stdout[-800:]])[0])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
