# -*- coding: utf-8 -*-
"""회차 5I 회귀 — 가짜 CLI · 실호출 0 보증. 실행: python tests/test_r5i.py  (실패 0 이면 rc 0)

항목: ①두 번 채점 평균·잡음 폭 · 잡음 폭 판정 규칙(차 < 잡음 폭 = 같음)
      ②심층 입력 좌석 답 줄임(answer_fit) — 상한 이하 바이트 같음 · 표 답은 넓힌 상한 안 전부 · 넘으면 줄마다 고르게 · 통째 빠진 줄 = 「⚠ 잘림 — 결정 n」 ·
        사회자·종합 지시문에 뒤쪽 결정(12·13)이 들어감 · 끄면 종전 [:cap] 그대로
      ③debate_model — 처음 답 그대로 · 토의만 바뀜 · 빈 값 = 그대로 · 호출자 seat_cfg 값 우선
      ④반대 논증 늦은 좌석 건너뛰기 — 늦은 좌석이 차례면 다음 다른 회사 좌석 · 다른 좌석 없으면 그대로 · 끄면 _devil_seat 그대로
      ⑤Claude 전 문서 읽기 — 덮은 비율 기계 계산(Read offset/limit) · 기록 없으면 잴 수 없음(표시 0) · 지시문(켬만) · 부분 전달 경고와 같은 자리
      ⑥Perplexity 출처 몫 — 부분 전달일 때만 지시문 · 전문이면 종전과 바이트 같음 · 종합 지시문 1줄 · M9 제외
      ⑦품질 우선 기본값 그대로(MCP M2 · 화면 M2) · replay_fresh(시험 경로) · 규약 내장 파서 = PyYAML
      ⑧실호출 0 + test_r5j 43항 재실행(안에서 r5h → … → r5a·r5b).
실제 앱(8787)·config.json·answers·볼트는 건드리지 않는다(임시 폴더). 키 값은 출력하지 않는다.
"""
import importlib.util
import json
import os
os.environ["MULTIAI_R5S"] = "off"           # 회차 5S — 이 회귀는 5S 이전 동작을 잰다(5S 켠 동작 = tests/test_r5s.py)
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")

TMP = tempfile.mkdtemp(prefix="r5i_")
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
m.CONFIG_PATH = os.path.join(TMP, "config.json")
os.makedirs(m.SAVE_DIR, exist_ok=True)

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def job(**kw):
    j = dict(id="t5i", mode="M2", engines=["claude", "codex", "gemini", "pplx"], features={}, opts={}, cfg={}, results={})
    j.update(kw)
    return j


# ═════════════════════════════════ ① 잡음 폭 · 판정 규칙 ══════════════════════════════════════════
check("잡음 폭 = 두 회 차이 평균", CM.noise_width([(4.0, 4.33), (3.5, 3.5), (3.0, 3.33)]) == round((0.33 + 0 + 0.33) / 3, 3))
check("잡음 폭 — 빈 목록 None", CM.noise_width([]) is None)
check("판정 — 차 < 잡음 폭 = 같음", CM.judge_noise(4.10, 4.0, 0.18) == "같음" and CM.judge_noise(3.9, 4.0, 0.18) == "같음")
check("판정 — 차 ≥ 잡음 폭 = 높음·낮음", CM.judge_noise(4.30, 4.0, 0.18) == "높음" and CM.judge_noise(3.7, 4.0, 0.18) == "낮음")

# ═════════════════════════════════ ② 심층 입력 좌석 답 줄임 ══════════════════════════════════════════
short = "짧은 답 " * 100
out, info = CM.fit_answer(short, 3500)
check("상한 이하 — 그대로(정보 없음)", out == short and info is None)
rows = ["| 결정 | 판정 | 이유 |", "|---|---|---|"] + [f"| 결정 {i} | 판정 {i}: 동의 | " + ("근거 문장 " * 50) + f"끝{i} |" for i in range(1, 14)]
bundle = "머리 글 한 줄\n\n" + "\n".join(rows)
out, info = CM.fit_answer(bundle, 3500)
check("표 답 — 넓힌 상한(7,000) 안이면 전부", len(bundle) <= 7000 and out == bundle and info["kind"] == "bundle_full", (len(bundle), info))
long_rows = ["| 결정 | 판정 | 이유 |", "|---|---|---|"] + [f"| 결정 {i} | 판정 {i}: 동의 | " + ("긴 근거 문장 " * 120) + f"끝{i} |" for i in range(1, 14)]
big = "머리\n\n" + "\n".join(long_rows)
out, info = CM.fit_answer(big, 3500)
check("표 답 — 넘으면 줄마다 고르게(결정 1~13 모두 남음 · 상한 안)",
      all(f"| 결정 {i} | 판정 {i}" in out for i in range(1, 14)) and info["kind"] == "rows" and not info["dropped"] and len(out) <= 7300,
      (len(out), {k: v for k, v in info.items() if k != "dropped"}))
check("표 답 — 줄임 표지(원문 글자 · 줄마다 앞 N자)", "좌석 답 줄임(심층 입력 상한 7,000자)" in out and "줄마다 앞" in out)
huge_rows = ["| 결정 | 판정 |", "|---|---|"] + [f"| 결정 {i} | " + ("x" * 300) + " |" for i in range(1, 80)]
out, info = CM.fit_answer("\n".join(huge_rows), 3500)
check("표 줄이 너무 많으면 못 담은 줄 = 「⚠ 잘림 — 결정 n」", info["dropped"] and "⚠ 잘림 — 결정" in out and info["dropped"][-1] == "결정 79", info.get("dropped", [])[-3:])
m3txt = "\n".join(f"내-{i} [판단묶음_보류결정13건 표 #{i}] 논리·상 — " + ("판단 보류 근거 " * 30) for i in range(1, 14))
out, info = CM.fit_answer(m3txt, 3500)
check("M3 지적 목록(내-n) — 넓힌 상한 안이면 전부(결정 12·13 포함 · 3-2 [반증] 씨앗)",
      len(m3txt) <= 7000 and info["kind"] == "bundle_full" and "표 #12]" in out and "표 #13]" in out, (len(m3txt), info))
m3big = "\n".join(f"내-{i} [판단묶음_보류결정13건 표 #{i}] 논리·상 — " + ("판단 보류 근거 " * 90) for i in range(1, 14))
out, info = CM.fit_answer(m3big, 3500)
check("M3 지적 목록 — 넘으면 줄마다 고르게(13줄 모두 · 줄 이름은 「표 #n」 기준)", info["kind"] == "rows" and all(f"표 #{i}]" in out for i in range(1, 14)) and not info["dropped"], info)
check("줄 이름 — 「보류결정13건 표 #12」 = 결정 12", CM._row_label("내-12 [판단묶음_보류결정13건 표 #12] 논리") == "결정 12")
plain = "문단 " * 2000
out, info = CM.fit_answer(plain, 3500)
check("표가 아닌 긴 답 — 앞 상한 + 표지", out.startswith(plain[:3500]) and "심층 입력 상한" in out and info["kind"] == "head")
j = job()
txt = {"codex": big, "gemini": short}
mp = CM.moderator_prompt(j, txt, {"codex": "A", "gemini": "B"})
check("사회자 지시문 — 뒤쪽 결정 12·13 들어감 · meta answer_fit 기록",
      "| 결정 12 | 판정 12" in mp and "| 결정 13 | 판정 13" in mp and (j.get("answer_fit") or {}).get("moderator", {}).get("A"), list((j.get("answer_fit") or {}).keys()))
j2 = job(features={"answer_fit": False})
mp2 = CM.moderator_prompt(j2, txt, {"codex": "A", "gemini": "B"})
check("answer_fit 끄면 종전 앞 3,500자(결정 13 없음 · 기록 없음)", "| 결정 13 | 판정 13" not in mp2 and not j2.get("answer_fit") and CM.mask_names(big).strip()[:3500] in mp2)
check("잘림 표시 줄 — 잘린 결정이 없으면 빈 값", CM.answer_fit_line(j) == "")
jd = job(answer_fit={"synth": {"Claude": dict(dropped=["결정 79"])}})
check("잘림 표시 줄 — 「⚠ 심층 입력 좌석 답 잘림 — Claude: 결정 79」 · 부분 전달 줄과 같은 자리",
      CM.answer_fit_line(jd).startswith("⚠ 심층 입력 좌석 답 잘림") and "결정 79" in CM.attach_partial_line(jd))

# ═════════════════════════════════ ③ debate_model ══════════════════════════════════════════
_conf = CM.r5i_conf
check("debate_model 기본 = 빈 값 — 토의 설정 그대로", CM.r5i_debate_cfg(job(), "gemini", {"effort": "high"}) == {"effort": "high"})
CM.r5i_conf = lambda name: ({"gemini": {"model": "gemini-x-fast", "effort": "low"}} if name == "debate_model" else _conf(name))
jm = job()
c = CM.r5i_debate_cfg(jm, "gemini", {"effort": "high"})
check("debate_model 값 — 토의 바퀴 좌석 설정만 바뀜 · 기록", c == {"effort": "low", "model": "gemini-x-fast"} and jm["debate_model_used"]["gemini"]["model"] == "gemini-x-fast")
jc = job(seat_cfg_src={"gemini": {"model": "호출자"}})
c = CM.r5i_debate_cfg(jc, "gemini", {"model": "gemini-caller", "effort": "high"})
check("호출자 seat_cfg 값이 이김(model 그대로 · effort 만 바뀜)", c["model"] == "gemini-caller" and c["effort"] == "low", c)
check("처음 답 설정(job cfg)은 그대로 — r5i_debate_cfg 는 사본만 바꾼다", jc.get("cfg") == {})
CM.r5i_conf = _conf

# ═════════════════════════════════ ④ 반대 논증 늦은 좌석 건너뛰기 ══════════════════════════════════════
keys = ["claude", "codex", "gemini", "pplx"]
deb = dict(rounds=[dict(r=1, seats={"claude": dict(ok=True, sec=46), "codex": dict(ok=True, sec=39), "gemini": dict(ok=True, sec=125), "pplx": dict(ok=True, sec=18)})])
d_base = CM._devil_seat(keys, 3)
check("기준 — 바퀴 3 반대 논증 차례 = gemini(_devil_seat)", d_base == "gemini", d_base)
check("끄면 그대로 gemini", CM.r5i_devil(job(), dict(deb), keys, 3) == "gemini")
jdv = job(features={"devil_skip_slow": True})
dd = dict(deb)
got = CM.r5i_devil(jdv, dd, keys, 3)
check("켜면 지난 바퀴 가장 늦은 gemini 건너뜀 → 다음 다른 회사 좌석(pplx) · 기록", got == "pplx" and dd["devil_skipped"][0]["slow"] == "gemini", (got, dd.get("devil_skipped")))
deb2 = dict(rounds=[dict(r=1, seats={"claude": dict(ok=True, sec=46), "codex": dict(ok=True, sec=200), "gemini": dict(ok=True, sec=125)})])
check("늦은 좌석이 차례가 아니면 그대로", CM.r5i_devil(jdv, dict(deb2), ["claude", "codex", "gemini"], 3) == "gemini")
check("다른 회사 좌석이 없으면 그대로(Claude + 한 좌석)", CM.r5i_devil(jdv, dict(rounds=[dict(r=1, seats={"claude": dict(ok=True, sec=1), "codex": dict(ok=True, sec=9)})]),
                                                   ["claude", "codex"], 2) == "codex")
check("바퀴 2 를 쉰 좌석은 마지막으로 답한 바퀴 시간으로 — 바퀴 1 에 가장 늦었던 gemini 가 쉬었어도 건너뜀(5I 측정 [반증])",
      CM.r5i_devil(jdv, dict(rounds=[dict(r=1, seats={"claude": dict(ok=True, sec=46), "codex": dict(ok=True, sec=39), "gemini": dict(ok=True, sec=125), "pplx": dict(ok=True, sec=18)}),
                                    dict(r=2, seats={"gemini": dict(ok=True, sec=0, rested=True), "codex": dict(ok=True, sec=50), "pplx": dict(ok=True, sec=10)})]), keys, 3) == "pplx")
check("어느 바퀴에서도 답하지 않은 좌석은 늦은 좌석으로 보지 않음", CM.r5i_devil(jdv, dict(rounds=[dict(r=1, seats={"gemini": dict(ok=False, sec=999), "codex": dict(ok=True, sec=50),
                                                                                       "pplx": dict(ok=True, sec=10)})]), keys, 3) == "gemini")

# ═════════════════════════════════ ⑤ Claude 전 문서 읽기 ══════════════════════════════════════════
fp = os.path.join(TMP, "att_0123456789abcdef.txt")
open(fp, "w", encoding="utf-8").write("\n".join(f"줄 {i}" for i in range(1, 4693)))
ai = [dict(name="report.txt", full_path=fp, lines=4692, orig_chars=290000, seats={"claude": dict(mode="full_file", sent_chars=290000)})]
jr = job(attach_info=json.loads(json.dumps(ai)))
CM.note_claude_read(jr, [dict(name="Read", input=dict(file_path=fp, offset=1, limit=400)),
                         dict(name="Read", input=dict(file_path=fp, offset=4660, limit=33)),
                         dict(name="Grep", input=dict(pattern="x", path=fp))])
cr = jr["claude_read"]["report.txt"]
check("덮은 비율 기계 계산 — 433/4,692줄(9.2%) · 검색 1회", cr["covered"] == 433 and cr["pct"] == 9.2 and cr["greps"] == 1, cr)
check("「⚠ Claude 좌석 일부 읽음」 — 부분 전달 경고와 같은 자리", CM.claude_read_line(jr).startswith("⚠ Claude 좌석 일부 읽음") and "9.2%" in CM.attach_partial_line(jr))
jr2 = job(attach_info=json.loads(json.dumps(ai)))
CM.note_claude_read(jr2, [dict(name="Read", input=dict(file_path=fp, offset=i, limit=2000)) for i in (1, 2001, 4001)])
check("끝까지 읽음(100%) — 표시 없음", jr2["claude_read"]["report.txt"]["pct"] == 100.0 and CM.claude_read_line(jr2) == "")
jr3 = job(attach_info=json.loads(json.dumps(ai)))
CM.note_claude_read(jr3, [])
check("도구 호출 기록 없음 = 잴 수 없음(표시 0 · 가짜 좌석·스트림 끊김)", "claude_read" not in jr3 and CM.attach_partial_line(jr3) == "")
pr = "앞\n" + CM._FILE_BLOCK_TAIL + "\n뒤"
check("지시문 강화 — 끄면 그대로", CM.claude_fullread_prompt(job(features={"claude_fullread": False}), "claude", pr) == pr)
on = CM.claude_fullread_prompt(job(features={"claude_fullread": True}), "claude", pr)
check("지시문 강화 — 켜면 Claude 만(Read offset · 읽은 범위 줄)", "offset" in on and "읽은 범위" in on and CM.claude_fullread_prompt(job(features={"claude_fullread": True}), "codex", pr) == pr)
calls = []
m._claude_on_line  # 스트림 기록 자리 실재
ctx = m.RunCtx("t", "claude")
m._CALL.ctx = ctx
m._claude_on_line(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": fp, "offset": 1, "limit": 2000}},
                                                                         {"type": "text", "text": "답"}]}}))
m._CALL.ctx = None
check("Claude 스트림 도구 호출 기록(RunCtx.tool_uses)", ctx.tool_uses and ctx.tool_uses[0]["name"] == "Read" and ctx.tool_uses[0]["input"]["limit"] == 2000, ctx.tool_uses)
skip("이어 읽기 1회(ⓑ)", "4-2 실측 — ⓐ(지시문)만으로 덮은 비율 9.6% → 100% · ⓑ 길은 필요 없어 만들지 않음(보고 STEP 4)")

# ═════════════════════════════════ ⑥ Perplexity 출처 몫 ══════════════════════════════════════════
part = [dict(name="big.txt", orig_chars=290000, seats={"pplx": dict(mode="split", sent_chars=39000), "claude": dict(mode="full_file", sent_chars=290000)})]
full = [dict(name="s.txt", orig_chars=5000, seats={"pplx": dict(mode="full_inline", sent_chars=5000)})]
p0 = "질문 본문"
jp = job(features={"pplx_partial_role": True}, attach_info=json.loads(json.dumps(part)))
check("부분 전달 + 켬 — Perplexity 지시문 맨 앞 출처 몫", CM.pplx_role_prompt(jp, "pplx", p0).startswith(CM.PPLX_ROLE_RULE) and jp.get("pplx_role"))
check("다른 좌석은 그대로", CM.pplx_role_prompt(jp, "claude", p0) == p0)
jf = job(features={"pplx_partial_role": True}, attach_info=json.loads(json.dumps(full)))
check("전문 전달이면 종전과 바이트 같음", CM.pplx_role_prompt(jf, "pplx", p0) == p0 and CM.seat_prompt(jf, "pplx", p0) == p0)
check("끄면 그대로", CM.pplx_role_prompt(job(features={"pplx_partial_role": False}, attach_info=json.loads(json.dumps(part))), "pplx", p0) == p0)
check("M9 는 제외(이미 출처 몫)", CM.pplx_role_prompt(job(mode="M9", features={"pplx_partial_role": True}, attach_info=json.loads(json.dumps(part))), "pplx", p0) == p0)
r_on = CM.attach_partial_rule(jp)
r_off = CM.attach_partial_rule(job(features={"pplx_partial_role": False}, attach_info=json.loads(json.dumps(part))))
check("종합 지시문 1줄 — 켬이면 「Perplexity 는 출처 몫」 · 끔이면 종전 글", r_on == r_off + CM.PPLX_ROLE_SYNTH and "출처 몫" not in r_off)

# ═════════════════════════════════ ⑦ 품질 우선 · replay_fresh · 규약 ══════════════════════════════════
check("품질 우선 기본값 그대로 — MCP 는 켬 · 화면 M2 는 끔", CM.quality_first_on("M2", "MCP") and not CM.quality_first_on("M2", "화면"))
check("품질 우선 값 칸 그대로(심화 · 반박 뒤 · xhigh · 좌석 high)",
      (lambda c: c["level"] == "deep" and c["rebut_start"] == "after_verify" and c["report_effort"] == "xhigh" and c["seat_effort_floor"] == "high")(CM.r5j_conf("quality_first")))
o = CM.opts_arg(dict(features=dict(replay="0123456789", replay_upto="answers", replay_fresh=["pplx", "bad"])), dict(track="TEST"))
check("replay_fresh — 시험 경로에서만 · 모르는 좌석 버림", o.get("replay_fresh") == ["pplx"])
o2 = CM.opts_arg(dict(features=dict(replay="0123456789", replay_fresh=["pplx"])), dict(track="SPORTS-1"))
check("replay_fresh — 시험 경로 아니면 없음", "replay_fresh" not in o2 and "replay" not in o2)
try:
    import yaml
    a, b = CM.load_protocol().get("r5i"), yaml.safe_load(open(os.path.join(ROOT, "protocol.yaml"), encoding="utf-8"))["r5i"]
    check("규약 r5i — 내장 파서 = PyYAML", a == b)
except ImportError:
    skip("규약 r5i 파서 대조", "PyYAML 없음")
check("기능 이름 — /api/ask features 가 받음", all(k in m._features_arg(dict(features={k: True})) for k in CM.R5I_FEATURES))
check("r5i meta — 켜진 기능 칸", set(CM.r5i_meta(job())["r5i"]) == set(CM.R5I_FEATURES))
AD = json.load(open(os.path.join(HERE, "r5i_adopt.json"), encoding="utf-8"))
check("채택 결과(5I) — 규약 켬 상태 = 보고서 결정(tests/r5i_adopt.json · r5h 2칸 포함)",
      CM.r5i_snapshot(dict(mode="M2")) == AD["features"] and all(CM.r5h_on(dict(mode="M2"), k) == v for k, v in AD["r5h_overrides"].items()),
      (CM.r5i_snapshot(dict(mode="M2")), AD))
check("result 칸 — answer_fit·claude_read·pplx_role·devil_skipped", set(CM._r5i_payload(job(), {})) == {"answer_fit", "claude_read", "pplx_role", "devil_skipped"})
client = m.app.test_client()
html = client.get("/").get_data(as_text=True)
if shutil.which("node"):
    import re
    js = "\n;\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    jf2 = os.path.join(TMP, "page.js")
    open(jf2, "w", encoding="utf-8").write(js)
    p = subprocess.run(["node", "--check", jf2], capture_output=True, text=True, encoding="utf-8", timeout=60)
    check("화면 HTML 의 <script> 통째 node --check 구문 검사 PASS", p.returncode == 0 and len(js) > 10000, (p.stderr or "")[-300:])
else:
    skip("화면 구문 검사", "node 없음(이 기기)")

# ═════════════════════════════════ ⑧ 실호출 0 · 앞 회차 ══════════════════════════════════════════
hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
check("엔진 프로세스 기록 0줄(MULTIAI_NO_CLI)", not hits, hits[:300])
for name, n in (() if os.environ.get("R5I_QUICK") else (("test_r5j.py", 43),)):     # R5I_QUICK=1 — 고치는 동안만 앞 회차 생략
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, name)], capture_output=True, text=True,
                       encoding="utf-8", timeout=7200, env=dict(os.environ))
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    hits = open(NOCLI_LOG, encoding="utf-8").read().strip() if os.path.isfile(NOCLI_LOG) else ""
    check(f"{name} {n}항 다시 PASS(안에서 test_r5h 35 → r5g 47 → r5f 50 → r5e 35 → r5d 46 → r5c 82 → r5b1 88 → r5a 33 · r5b 68) · 엔진 프로세스 0",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1] and not hits,
          ((last or [p.stdout[-800:]])[-1], hits[:300]))

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
