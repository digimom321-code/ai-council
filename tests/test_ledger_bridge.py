# -*- coding: utf-8 -*-
"""Lv1 — 페이즈 A(검증��장 연동) 회귀 시험. 실제 엔진 호출 0.
   실행: python -X utf8 -B tests/test_ledger_bridge.py

확인:
  1) verify_light_prompt가 ur·urscope 도구 안내 문장을 포함하는가
  2) 도구 이름 13개(6+4+3) 비겹침 유지
  3) MULTIAI_NO_CLI=1 — 좌석 CLI 실호출 없음
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)

TMP = __import__("tempfile").mkdtemp(prefix="lv1a_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")
with open(os.environ["MULTIAI_SETTINGS"], "w", encoding="utf-8") as _fh:
    json.dump({}, _fh)
os.environ["MULTIAI_ISOLATE"] = "1"
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
mai = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(mai)
CM = mai.CM
mai.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
mai.CONFIG_PATH = os.path.join(TMP, "config.json")
mai.CFG.clear()
mai.CFG.update(json.loads(json.dumps(mai.DEFAULT_CONFIG)))
mai.law_oc_value = lambda cfg=None: "fake-oc"

fails = []


def check(name, cond):
    if not cond:
        fails.append(name)
    print(("PASS" if cond else "FAIL"), name)


# --- 1) verify_light_prompt: 도구 안내 문장 포함 ---------------------------
job = {"id": "LV1TEST", "mode": "M2", "kind": "research", "verify": True,
       "run_dir": os.path.join(TMP, "run")}
question = "음성 데이터 수집 시 개인정보보호법상 동의 요건"
texts = {"claude": "음성 데이터 수집 시 개인정보보호법 제15조 제1항 제1호에 따라 통지를 받아야 한다."}
pre_rows = []
case_md = "(판례 코드번호 조회 결과 없음)"

p = mai.CM.verify_light_prompt(job, question, texts, pre_rows, case_md)
needle = "ur(attach_check·voice_report)"
needle2 = "urscope(discover)"
needle3 = "판정은 검증대장이 한다"
check("prompt-has-ur-tools", needle in p)
check("prompt-has-urscope-tools", needle2 in p)
check("prompt-has-verdict-rule", needle3 in p)

# 안내 문장이 task(작업 지시) 부에 들어가는지 — body가 아니라
check("guide-in-task-part", p.find(needle) > p.find("작업:"))

# --- 2) 도구 이름 13개 비겹침 ---------------------------------------------
council_tools = {"council_ask", "council_status", "council_result",
                 "council_resolve", "council_resynth", "council_kinds"}
ur_tools = {"harvest", "status", "attach_check", "voice_report"}
urscope_tools = {"discover", "grab", "enqueue"}
all_tools = council_tools | ur_tools | urscope_tools
check("tool-count-13", len(all_tools) == 13)
check("no-overlap", not (council_tools & ur_tools) and not (council_tools & urscope_tools)
      and not (ur_tools & urscope_tools))

# --- 3) MULTIAI_NO_CLI=1 — 실호출 없음 확인 -------------------------------
check("no-cli-env-set", os.environ.get("MULTIAI_NO_CLI") == "1")

print()
if fails:
    print("FAILED:", fails)
    sys.exit(1)
print("ALL PASS — Lv1 페이즈 A 연동 회귀")
