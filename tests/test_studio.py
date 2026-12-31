# -*- coding: utf-8 -*-
"""Design 팀 제작(council_studio) 회귀 — 격리 스위치 켬 · 가짜 좌석 · 가짜 ComfyUI(HTTP) · 가짜 SSH · 실호출 0.
실행: python -X utf8 -B tests/test_studio.py   (ffmpeg 가 없으면 합성 항목은 SKIP — PASS 로 세지 않음)

항목: ①받기(꼴·방식 판정 · 틀린 값 거절 · 기존 꼴 판정 그대로) ②이미지 팀 제작 전체(자기 회사 채점 제외 · 가린 이름 · 고침 · 채택 · 화면)
      ③좌석·생성이 실패할 때(감독 교대 · 무채점 · GPU 바쁨 · Codex 그림만 · 아무것도 못 만듦) ④영상(그림→영상 · 움직임 검수 · 자막 · 합성)
      ⑤윈도 작업자 길(push → studio → pull) ⑥작업자 단위(ComfyUI 빌려 쓰기 · 줄 서 있음 · 생성 오류) ⑦공모 길 그대로
"""
import http.server
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import urllib.parse
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="studio_")
FFMPEG = shutil.which("ffmpeg")


# ───────────────────────────── 가짜 ComfyUI ─────────────────────────────
def png(w, h, seed):
    """압축되지 않는 잡음 그림 — 크기 문턱(20KB)을 넘고 빈 프레임으로 잡히지 않는다."""
    import random
    r = random.Random(seed)
    raw = b"".join(b"\0" + r.randbytes(w * 3) for _ in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 1)) + ch(b"IEND", b"")


class FakeComfy(http.server.BaseHTTPRequestHandler):
    graphs, uploads, queue, fail = [], [], [], None

    def log_message(self, *a):
        pass

    def _out(self, b, code=200):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b if isinstance(b, bytes) else json.dumps(b).encode())

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/queue":
            return self._out(dict(queue_running=self.queue, queue_pending=[]))
        n = int(re.sub(r"\D", "", u.path) or 0) if "history" in u.path else 0
        if "history" in u.path:
            g = self.graphs[n - 1]
            if type(self).fail and type(self).fail(g):
                return self._out({f"p{n}": dict(status=dict(status_str="error", messages=[["execution_error", dict(exception_message="메모리 부족(시험)")]]), outputs={})})
            ext = ".mp4" if g["out"]["class_type"] == "SaveVideo" else ".png"
            return self._out({f"p{n}": dict(status=dict(status_str="success"), outputs={"out": {"images": [dict(filename=f"r{n}{ext}", subfolder="", type="output")]}})})
        fn = urllib.parse.parse_qs(u.query)["filename"][0]
        n = int(re.search(r"\d+", fn)[0])
        if fn.endswith(".png"):
            return self._out(png(160, 160, n))
        p = os.path.join(TMP, fn)
        subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=160x160:rate=16:duration=2,hue=h={n * 25 % 360}", "-pix_fmt", "yuv420p", p], check=True)
        with open(p, "rb") as fh:
            self._out(fh.read())

    def do_POST(self):
        b = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path.endswith("/upload/image"):
            nm = re.search(rb'filename="([^"]+)"', b)[1].decode()
            self.uploads.append(nm)
            return self._out(dict(name=nm, subfolder="", type="input"))
        self.graphs.append(json.loads(b)["prompt"])
        self._out(dict(prompt_id=f"p{len(self.graphs)}"))


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeComfy)
threading.Thread(target=srv.serve_forever, daemon=True).start()
COMFY_ROOT = os.path.join(TMP, "comfyui")
os.makedirs(COMFY_ROOT)
open(os.path.join(COMFY_ROOT, "main.py"), "w").close()

os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")
FAKE_HOME = os.path.join(TMP, "worker_home")
os.makedirs(FAKE_HOME)
with open(os.environ["MULTIAI_SETTINGS"], "w", encoding="utf-8") as _fh:
    json.dump({"protocol": {
        "studio": {"comfy": {"root": COMFY_ROOT, "port": srv.server_port, "gpu": 0}},
        "r5q": {"placement": {"tool_host": "TOOL-PC", "hosts": {"TOOL-PC": {"ssh": "fake@tool-pc", "os": "windows", "arch": "amd64", "key_file": "",
                                                                         "python": "python", "multiai": ROOT}}}}}}, _fh)
VAULT = os.path.join(TMP, "vault")
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.environ.update(MULTIAI_ISOLATE="1", MULTIAI_ISO_LOG=os.path.join(TMP, "iso.log"), MULTIAI_SAVE_DIR=os.path.join(TMP, "answers"), MULTIAI_VAULT=VAULT,
                  MULTIAI_LOCAL_HOME=os.path.join(TMP, "local"), MULTIAI_NO_CLI="1", MULTIAI_NO_CLI_LOG=os.path.join(TMP, "nocli.log"),
                  MULTIAI_MACHINE="TESTHOST-STUDIO")
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE", "MULTIAI_BUDGET", "MULTIAI_SEAT_USAGE",
          "GEMINI_API_KEY", "GOOGLE_API_KEY", "MULTIAI_SSH", "MULTIAI_DRAFT_DIR"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CE, CMED = m.CM, m.CE, m.CMED
import council_studio as CST  # noqa: E402

m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
m.CFG["claude"]["mcpdir"] = TMP
m.law_oc_value = lambda cfg=None: "fake-oc"
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.2-sol"
m.WORK_DIR = os.path.join(TMP, "work")
m.vault_dir = lambda cfg=None: VAULT
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)
RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:1500]}"), flush=True)


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


# ───────────────────────────── 가짜 좌석 ─────────────────────────────
CALLS, MODE = [], {}


def js(v):
    return "생각을 적었다.\n```json\n" + json.dumps(v, ensure_ascii=False) + "\n```"


def answer(key, q, ws):
    stage = (re.search(r"합의부 Design 팀 제작 — ([^\]]+)\]", q) or [0, "?"])[1]
    CALLS.append(dict(seat=key, stage=stage, q=q, ws=ws, files=sorted(os.listdir(ws)) if ws and os.path.isdir(ws) else []))
    if "Design 기획만" in q:
        camera = {} if MODE.get("no_cam") else dict(start="전경", parallax="둘의 속도차", target="등대", reject="이동 끊김")
        study = {} if MODE.get("no_study") else dict(frame="등대", light="역광", material="거친 돌", leave_out="배")
        if "공개 주제 조사" in q:
            url = "file:///invalid" if MODE.get("no_source") else "https://example.org/archive"
            return js(dict(sources=[dict(title="시설 기록", url=url, feature="흰 탑", limit="시점 미확인")]))
        if "감독 결정" in q:
            return js(dict(title="파도", choice="B", why="움직임", reject="빛은 시선을 뺏음", brand="형태", new_art="전경", fixed="색",
                           post="마크", test="무음 시사", fallback="하나 줄임",
                           beats=[dict(start_ms=0, end_ms=2000, action="비", camera="고정", sound="무음"),
                                  dict(start_ms=MODE.get("start", 2000), end_ms=9500, action="빛", camera="하강", sound="북")]))
        if "독립 반론" in q or "수정안 재심" in q:
            return js(dict(camera=camera, study=study, verdict=MODE.get("verdict", "pass"), sees="비와 빛", risk="수평선", test="작게 본다"))
        return js(dict(camera=camera, study=study, idea="등대", handoff="대비", drop="장식", risk="파도"))
    if stage in MODE.get("dead", {}).get(key, ()):
        return "죄송하지만 할 수 없습니다."
    if "자료 조사" in stage:
        return js(dict(facts=[dict(fact="동해 등대는 흰 원통형이 많다", source="https://example.org/a")]))
    if "움직임 설계" in stage or "내레이션" in stage or "편집" in stage:
        fix = "고칠 점" in q
        rows = [dict(id="S1", motion="waves roll faster" if fix else "waves roll", narration="고친 말, 새벽입니다." if fix else "", sec=2, camera="pan_left" if fix else "push_in", cut="cut"),
                dict(id="S2", motion="light sweeps", narration="", sec=2, camera="우주", cut="dissolve")]
        if fix and MODE.get("fix_both"):
            rows[1]["motion"] = "light sweeps faster"
            return js(dict(shots=rows))
        return js(dict(shots=rows[:1] if fix else rows))
    if "시사" in stage:
        if MODE.get("unscored"):
            return js({})
        return js(dict(story=4, picture=5, motion=4, sound=None if key != "gemini" else 3, edit=4 if key == "codex" else 9,
                       viewed=None if MODE.get("strip") else dict(sec=1, what="물결"), heard=None if MODE.get("mute") or key != "gemini" else dict(sec=0.5, what="쉼"),
                       block="절단" if MODE.get("block") and key == "codex" else "", note="좋다", fixes=MODE.get("fixes", {}).get(key, [])))
    if "견주기" in stage:
        v = MODE["duel"](key, ws)
        return js(v if isinstance(v, dict) else dict(better=v))
    if "기획 회의" in stage:
        return js(dict(concept=f"{key} 의 등대 생각", style="soft light", palette=["#112233"], shots=["등대"], risk="손"))
    if "감독 통합" in stage:
        n = MODE.get("shots", 1)
        return js(dict(title="새벽 등대", concept="빛", style="cinematic, 35mm", cast="one white round tower", palette=["#112233", "#FFEEDD"], avoid="글자",
                       adopted=["안 1에서 가져온 것 — 빛"],
                       shots=[dict(goal=f"목표 {i}", scene=f"lighthouse {i}", motion="waves", narration="", caption=f"새벽 바다 자막 {i}", order=i) for i in range(1, n + 1)]))
    if "분담 제작" in stage:
        ids = re.search(r"맡은 컷: ([^.]+)\.", q)[1].split(", ")
        return js(dict(shots=[dict(id=i, prompt=f"A lighthouse at dawn {i} by {key}", motion="waves move slowly") for i in ids]))
    if "그림 생성" in stage:
        if not MODE.get("codex_draws"):
            return "그림 도구 없음"
        for n, f in enumerate(re.findall(r"- `([^`]+)`", q)):
            with open(os.path.join(ws, f), "wb") as fh:
                fh.write(png(160, 160, 900 + n))
        return "저장함"
    if "교차 검수" in stage:
        ids = re.findall(r"`(S\d+-[\w]+)\.\w+`", q.split("[후보]")[1])
        if MODE.get("skip_last") == key and len(ids) > 1:
            ids = ids[:-1]
        return js(dict(cands=[dict(id=i, copy=False, note="" if MODE.get("no_observation") else "평", **MODE["score"](key, i)) for i in ids]))
    if stage == "고침":
        ids = re.findall(r"^- (S\d+) · 앞 지시문", q, re.M)
        return js(dict(shots=[dict(id=i, mode=MODE.get("fix", "regen"), prompt=f"Fixed lighthouse {i}", edit="Remove the extra boat") for i in ids]))
    if "움직임 검수" in stage:
        if MODE.get("bad_once") and sum(c["seat"] == key and c["stage"] == stage for c in CALLS) > 1:
            return js(dict(shots=[dict(id=i, bad="") for i in re.findall(r"`(S\d+)\.png`", q)]))
        return js(dict(shots=[dict(id=i, bad=MODE.get("bad", {}).get(i, "") if key in MODE.get("bad_by", ("claude", "codex", "gemini")) else "")
                              for i in re.findall(r"`(S\d+)\.png`", q)]))
    return "기타"


def fake_seat(key):
    def fn(q, t, c=None):
        return True, answer(key, q, (c or {}).get("_ws") or "")
    return fn


for _k in ("claude", "codex", "gemini"):
    m.ENGINE_DEFS[_k]["fn"] = fake_seat(_k)
m._ask_pplx_body = fake_seat("pplx")
m.ask_claude = lambda q, t, c=None: (True, "## 1. 결론\n기타")
CMED.doctor_load = lambda: dict(tools=dict(ffmpeg=dict(ok=bool(FFMPEG), path=FFMPEG or "")), spec=dict(vram_gb_max=16))
GOOD = lambda key, i: dict(fit=5, quality=4, consistency=5, fix="")


def reset(**mode):
    CALLS.clear()
    FakeComfy.graphs.clear()
    FakeComfy.uploads.clear()
    FakeComfy.queue, FakeComfy.fail = [], None
    MODE.clear()
    MODE.update(dict(score=GOOD), **mode)


def ask(sec=300, **body):
    body = dict(dict(question="새벽 등대 이미지 한 장(시험)", kind="design", engines=["claude", "codex", "gemini", "pplx"], caller=dict(track="TEST")), **body)
    r = m.app.test_client().post("/api/ask", json=body)
    d = r.get_json() or {}
    j, t0 = {}, time.time()
    while r.status_code == 200 and time.time() - t0 < sec:
        j = m.JOBS.get(d.get("job")) or {}
        if j.get("done"):
            break
        time.sleep(0.05)
    g = {}
    if j.get("run_dir"):
        p = os.path.join(j["run_dir"], "work", "gallery.json")
        g = json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
    return r.status_code, d, j, g


stages = lambda part: [c for c in CALLS if part in c["stage"]]

# ═════════════════════════════════ ① 받기 ═════════════════════════════════
KI = dict(kind_used="design")
P = lambda **d: CE.prepare(d, KI)[1]
i1, i2, i3 = P(question="바다 이미지 만들어 줘"), P(question="배 소개 영상"), P(question="세로 AI 영상으로 배 소개")
check("① 이미지 낱말 = image 팀 제작 · 영상 = 공모 그대로 · 「AI 영상」 = 팀 제작(세로 9:16 · 컷 4)",
      (i1["form"], i1.get("design_mode")) == ("image", "team") and i1["studio"]["aspect"] == "1:1" and i2["form"] == "video" and "design_mode" not in i2
      and i3.get("design_mode") == "team" and i3["studio"]["aspect"] == "9:16" and i3["studio"]["shots"] == 4, (i1, i2, i3))
check("① 기존 꼴 판정 그대로 — 아이콘 svg · 발표 자료 pptx · 카드뉴스·포스터 html",
      [P(question=q)["form"] for q in ("앱 아이콘 이미지", "발표 자료 양식", "카드뉴스 이미지", "행사 포스터 그림 한 장", "화면 시안")] == ["svg", "pptx", "html", "html", "html"])
bad = []
for d in (dict(design_mode="team", design_form="svg"), dict(design_mode="무엇"), dict(design_form="image", studio=dict(aspect="4:3"))):
    try:
        P(question="시험", **d)
    except ValueError as e:
        bad.append(str(e))
check("① 틀린 값은 까닭과 함께 거절 · 요청은 400", len(bad) == 3 and ask(design_form="svg", design_mode="team")[0] == 400, bad)
PRE = dict(question="등대 로고로 끝나는 릴스", design_mode="prepro", studio=dict(total=9.5))
for err in (dict(studio=dict(aspect="1:1")), dict(studio=dict(total=-5)), dict(studio=dict(total="nan")),
            dict(studio=dict(total=9.0005)), dict(studio=dict(sec=4)), dict(design_form="image"), dict(design_out="out")):
    check("① 기획만 거절 · " + str(err), ask(**dict(PRE, **err))[0] == 400)
reset()
st, d, j, g = ask(**PRE)
pre = os.path.join(j["run_dir"], "work", "preproduction.json")
info = json.load(open(pre, encoding="utf8")) if os.path.exists(pre) else {}
check("① 기획 전용 · 릴스 비율·총 길이 유지 · 4부서·독립 반론", st == 200 and info.get("status") == "기획 검토 가능"
      and info["spec"] == dict(aspect="9:16", duration_ms=9500) and len(info["proposals"]) == 4 and len(info["checks"]) >= 2
      and info["director"] not in info["checks"] and info["proposals"]["B"]["seat"] not in info["checks"], (j.get("error"), info))
check("① 기획만 · 생성 그래프·채택·갤러리·내보내기 없음", not FakeComfy.graphs and not g and not j.get("_r5q", {}).get("draft")
      and not os.path.exists(os.path.join(j["run_dir"], "work", "adopted")) and not info.get("produce") and not (j.get("_dsg") or {}).get("adopt", {}).get("done"))
check("① 결과 머리에 기획 전용 표시", "제작 안 함" in CE.head_agree(dict(design=j.get("_dsg") or {}))["line"])
reset(verdict="revise")
st, d, j, g = ask(**PRE)
check("① 반론은 평균으로 덮지 않음", j["_dsg"]["status"] == "보완 필요" and "수평선" in j["final_md"] and not FakeComfy.graphs)
reset(start=1999)
st, d, j, g = ask(**PRE)
check("① 1ms 중복이면 심사 전 중지", j["_dsg"]["status"] == "보완 필요" and not j["_dsg"]["n_reviews"] and not FakeComfy.graphs)
reset()
st, d, j, g = ask(**dict(PRE, limits=dict(seat_calls=4)))
check("① 좌석 한도가 차도 제작으로 넘어가지 않음", j.get("_dsg", {}).get("status") == "보완 필요" and len(j["seat_calls"]) == 4 and not FakeComfy.graphs)
REV = dict(PRE, studio=dict(total=9.5, phase="review", authors="claude+codex"))
reset()
st, d, j, g = ask(**REV)
check("① 수정안 재심 · 작성자 제척, 직접 심사, 재공모 없음", st == 200 and j["_dsg"]["status"] == "기획 검토 가능" and not FakeComfy.graphs
      and j["_dsg"]["n_entries"] == 0 and sorted(m["seat"] for m in j["seat_calls"]) == ["gemini", "pplx"], j.get("_dsg"))
reset(verdict="revise")
st, d, j, g = ask(**REV)
check("① 재심 반론도 보류", j["_dsg"]["status"] == "보완 필요" and "수평선" in j["final_md"])
reset()
st, d, j, g = ask(**dict(PRE, studio=dict(phase="review", authors="claude+codex+gemini")))
check("① 남은 심사자가 한 명이면 호출도 하지 않음", j["_dsg"]["status"] == "보완 필요" and not j.get("seat_calls"))
check("① 틀린 단계·제외자 거절", all(ask(**dict(PRE, studio=ss))[0] == 400 for ss in
                                (dict(phase="other"), dict(phase="review", authors="unknown"), dict(authors="gemini"))))
STUDY = dict(REV, studio=dict(REV["studio"], topic="전통 건축"))
reset()
st, d, j, g = ask(**STUDY)
extra = [v for v in CALLS if "공개 주제 조사" in v["q"]]
check("① 촬영의 시차·자료의 출처와 한계 분리", st == 200 and len(j["seat_calls"]) == 3 and "둘의 속도차" in j["final_md"]
      and "https://example.org/archive" in j["final_md"] and "시점 미확인" in j["final_md"] and not FakeComfy.graphs)
check("① 검색 전용 질의는 공개 주제만", len(extra) == 1 and extra[0]["seat"] == "pplx" and "전통 건축" in extra[0]["q"]
      and "등대 로고" not in extra[0]["q"] and not extra[0]["files"])
reset(no_cam=True, no_source=True)
_, _, j, _ = ask(**STUDY)
check("① 미완성 촬영표·로컬 파일 주소는 통과 불가", "촬영 설계 누락" in j["final_md"] and "원문 주소" in j["final_md"]
      and "file:///" not in j["final_md"] and j["_dsg"]["status"] == "보완 필요")
reset()
_, _, j, _ = ask(**dict(REV, studio=dict(total=15, phase="review", authors="claude+pplx", topic="전통 건축")))
check("① 자료 담당을 제척하면 조사도 생략하고 알림", not any(v["seat"] == "pplx" for v in CALLS)
      and "작성자로 제척" in j["final_md"] and j["_dsg"]["status"] == "보완 필요")
check("① 공개 주제 경로·주소·여러 줄 거절", all(ask(**dict(PRE, studio=dict(topic=val)))[0] == 400
      for val in ("https://example.org", "user@example.org", "one\\two", "one\ntwo", "a"*121)))
check("① 기획 전용 입력이 공모·제작으로 넘어가지 않음", ask(question="릴스", design_mode="team", studio=dict(total=15))[0] == 400)
reset(no_study=True)
_, _, j, _ = ask(**REV)
check("① 촬영표만 있고 미술안 없으면 보류", j["_dsg"]["status"] == "보완 필요" and "원화 설계 누락" in j["final_md"])
reset()
_, _, j, _ = ask(**REV)
check("① 영상 기획에서 조명·재질·생략 설계만 받음", "거친 돌" in j["final_md"] and "미술 설계" in j["final_md"] and not FakeComfy.graphs)

# ① 원화 한 장. 가짜 CLI 스트림과 실제 이미지 검사기를 이용한다.
import council_art as ART
from pathlib import Path
from unittest.mock import patch

ART_REQ = dict(question="등대 창으로 들어오는 아침빛", design_mode="keyart", design_form="image", studio=dict(aspect="9:16"))
for err in (dict(studio=dict(shots=2)), dict(design_form="video"), dict(design_out="bin"), dict(parent="x"),
            dict(studio=dict(topic="전통 건축")), dict(question="https://example.org"), dict(entries=3)):
    check("① 원화 입력 거절 " + str(err), ask(**dict(ART_REQ, **err))[0] == 400)

BRAIN = Path(TMP) / "brain"
NATIVE = []


def image_run(args, q, t, cwd, **kw):
    import uuid
    cid = str(uuid.uuid4())
    name = re.search(r"ImageName (study_[0-9a-f]+)", q)[1]
    NATIVE.append((args, name))
    stamp = Path(cwd)
    scene = BRAIN / cid
    scene.mkdir(parents=True)
    params = dict(Prompt="ocean", ImageName=name, AspectRatio="9:16")
    if MODE.get("paths"):
        params["ImagePaths"] = ["opaque"]
    payload = dict(toolCall=dict(name="generate_image", args=params), hookEventName="PreToolUse", conversationId=cid)
    if not MODE.get("no_hook"):
        try:
            ART.permit(payload, stamp, name)
        except ValueError:
            pass
    init = dict(event="init", conversation_id=cid, init=dict(agent="council-illustrator"))
    err = MODE.get("err")
    tool = dict(name="generate_image", parameters=params)
    if err:
        tool["error"] = dict(message="HTTP 503")
    part = dict(conversation_id=cid, step_index=3, tool_info=tool, state="ERROR" if err else "DONE")
    ev = [init, dict(event="step_update", step_update=part)]
    if MODE.get("lost"):
        ev.pop()
    if MODE.get("twice"):
        ev.append(dict(event="step_update", step_update=dict(part, step_index=5)))
    if MODE.get("missing"):
        pass
    else:
        img = scene / (name + "_1024.png")
        img.write_bytes(png(288, 288 if MODE.get("square") else 512, 35))
        if MODE.get("stale"):
            os.utime(img, (60, 60))
    ev.append(dict(event="result", result=dict(status="SUCCESS", response="FINISHED")))
    return 0, "\n".join(json.dumps(o) for o in ev), "", ""


def art_request(**opts):
    reset(**opts)
    NATIVE.clear()
    with patch.object(m, "run_cli", image_run), patch.object(ART, "_brain", lambda: BRAIN), \
            patch.dict(m.ENGINE_DEFS["gemini"], {"fn": m.ask_gemini}):
        return ask(**dict(ART_REQ, **opts.get("body", {})))


probe_dir = Path(TMP) / "gate-probe"
probe_dir.mkdir()
filename = "study_8901abe19fa3"
params = dict(Prompt="ocean", ImageName=filename, AspectRatio="9:16")
event = dict(toolCall=dict(name="generate_image", args=params), hookEventName="PreToolUse",
             conversationId="ba1043a8-2728-490f-a1ef-d98d4fd51fd7")
ART._agent(probe_dir, filename)


def probe(action):
    res = subprocess.run([sys.executable, "-IBS", ART.__file__, "--guard", str(probe_dir), filename],
                         input=json.dumps(action).encode(), capture_output=True, timeout=10)
    return (json.loads(res.stdout) or {}).get("decision")


for error in (dict(ImagePaths=["bad"]), dict(ImageName="file"), dict(AspectRatio="2:2"), dict(Unknown="x")):
    bad_tool = dict(event["toolCall"], args=dict(params, **error))
    check("① 실행 전 거절 " + str(error), probe(dict(event, toolCall=bad_tool)) == "deny")
check("① 다른 도구 거절", probe(dict(event, toolCall=dict(event["toolCall"], name="other"))) == "deny")
check("① 원래 권한 따라 단 한 번", probe(event) == "allow" and probe(event) == "deny")

if FFMPEG:
    st, _, j, g = art_request()
    check("① 원화 실물과 결과 머리", st == 200 and g.get("status") == "원화 검토 가능" and not g["adopted"]["done"]
          and "독립 검수 2/2" in CE.head_agree(dict(design=j["_dsg"]))["line"] and "원화" in CE.gallery_html(j["run_dir"], j["id"]),
          (g.get("notes"), j.get("error"), j.get("final_md", "")[:220]))
    check("① agy 단독 1장 · 독립 두 곳 · 외부 생성기·추가 호출 없음", len(NATIVE) == 1 and "--dangerously-skip-permissions" not in NATIVE[0][0]
          and not FakeComfy.graphs and {s["seat"] for s in j.get("seat_calls", [])} == {"claude", "codex", "gemini"}
          and sorted(c["seat"] for c in CALLS) == ["claude", "codex"] and all(c["files"] == ["S1-1.png"] for c in CALLS))
    for code in ("err", "twice", "missing", "paths", "stale", "lost", "no_hook"):
        _, _, j, g = art_request(**{code: True})
        check("① CLI 성공만으로 원화 인정 안 함 " + code, len(NATIVE) == 1 and not g.get("cands") and not CALLS
              and g.get("status") == "보류" and not g["adopted"]["done"] and not FakeComfy.graphs, g.get("notes"))
    _, _, j, g = art_request(err=True)
    check("① 용량 부족과 성공 응답 구분", "503" in j.get("final_md", ""))
    _, _, j, g = art_request(body=dict(engines=["codex", "gemini"]))
    check("① 다른 회사 2곳 없으면 호출 전 보류", not NATIVE and not g.get("cands") and g.get("status") == "보류")
    _, _, j, g = art_request(square=True)
    check("① 원본 구도 차이 보류", g.get("status") == "보완 필요" and "3%" in j["final_md"] and g.get("cands"))
    _, _, j, g = art_request(no_observation=True)
    check("① 그림 위치를 보지 않은 점수 제외", g.get("status") == "보완 필요" and not j["_dsg"]["n_reviews"])
    _, _, j, g = art_request(body=dict(limits=dict(seat_calls=2)))
    check("① 검수 예산이 모자라면 그리기 전 중지", g.get("status") == "보류" and not NATIVE and not CALLS)
    with patch.dict(m.CFG["gemini"], {"backend": "api"}):
        _, _, j, g = art_request()
    check("① API 연결이면 호출 전 중지", not NATIVE and not CALLS and g.get("status") == "보류")
else:
    skip("① 원화 도구 중계", "ffmpeg 없음")

i4 = P(question="등대", design_form="image", studio=dict(shots="99", sec="x", aspect="16:9"))["studio"]
check("① 컷 수 상한 6 · 숫자가 아니면 기본값", i4["shots"] == 6 and i4["sec"] == 4 and i4["aspect"] == "16:9", i4)

# ═════════════════════════════════ ② 이미지 팀 제작 ═════════════════════════════════
reset(codex_draws=True)
st, d, j, g = ask()
rd = lambda j, *p: open(os.path.join(j["run_dir"], *p), encoding="utf-8").read()
check("② 이미지 — 200 · 완성 · 채택본 파일이 진짜 PNG", st == 200 and g.get("status") == "완성" and g["adopted"]["done"]
      and open(os.path.join(j["run_dir"], "work", "adopted", "adopted_S1.png"), "rb").read(8) == b"\x89PNG\r\n\x1a\n", (st, d, g.get("notes"), g.get("status")))
check("② 조사 = 검색 좌석 · 기획 회의 = 나머지 좌석 3개 · 감독 1명 · 분담 = 그림 보는 좌석 3개", {c["seat"] for c in stages("기획")} == {"claude", "codex", "gemini"} and [c["seat"] for c in stages("조사")] == ["pplx"]
      and len(stages("감독")) == 1 and {c["seat"] for c in stages("분담")} == {"claude", "codex", "gemini"}, [(c["seat"], c["stage"]) for c in CALLS])
cs = {x["id"]: x for x in g.get("cands") or []}
check("② 후보 = ComfyUI 6(좌석 3 × 2) + Codex 그림 1", len(cs) == 7 and sum("Codex" in x["made"] for x in cs.values()) == 1, [(k, x["made"]) for k, x in cs.items()])
own = [(k, a) for x in cs.values() for k in x["by"] for a in x["authors"] if CM.company_of(k) == CM.company_of(a)]
check("② 자기 회사 후보는 채점하지 않음 · 모든 후보가 다른 회사 2곳 이상(Codex 그림은 1곳 이상)에게 채점됨", not own
      and all(len(x["by"]) >= (1 if "Codex" in x["made"] else 2) for x in cs.values()), own)
check("② 검수 폴더의 이름에서 좌석·만든 길을 알 수 없음", all(re.fullmatch(r"S\d+-\d+\.png", f) for c in stages("교차") for f in c["files"]) and stages("교차")[0]["files"],
      stages("교차")[0]["files"])
check("② 안 묶음에서 좌석 이름을 가림(감독 지시문)", "[안 1]" in stages("감독")[0]["q"] and not re.search(r"claude 가|codex 가", stages("감독")[0]["q"]))
check("② 조사한 것이 감독에게 가고 결과 글에 남음", "흰 원통형" in stages("감독")[0]["q"] and "example.org" in rd(j, "final.md"))
check("② 좌석 설정이 되돌아옴(_ws 가 남지 않음)", not any((c or {}).get("_ws") for c in (j.get("cfg") or {}).values()), {k: (c or {}).get("_ws") for k, c in j["cfg"].items()})
gp = FakeComfy.graphs[0]
check("② 그래프 — 지시문 뒤에 공통 피사체 모습·스타일·팔레트", "one white round tower. cinematic, 35mm" in gp["pos"]["inputs"]["text"] and "#112233" in gp["pos"]["inputs"]["text"], gp["pos"])
meta = json.loads(rd(j, "meta.json"))
check("② meta·결과 글 — 팀 제작 · 승패로 세지 않음(winner 없음) · 역할 표", (meta.get("design") or {}).get("mode") == "team" and not meta["design"].get("winner")
      and "누가 무엇을 맡았나" in rd(j, "final.md") and "entries" not in g, meta.get("design"))
cl = m.app.test_client()
pg = cl.get(f"/gallery/{j['id']}")
im = cl.get(f"/gallery/{j['id']}/f/{next(iter(cs.values()))['file']}")
check("② 갤러리 화면·파일 200", pg.status_code == 200 and "팀 제작" in pg.get_data(as_text=True) and im.status_code == 200 and im.mimetype == "image/png",
      (pg.status_code, im.status_code, im.mimetype))
check("② 머리 줄에 팀 제작 상태", "팀 제작 완성" in CE.head_agree(meta)["line"], CE.head_agree(meta))

check("② Codex 그림 지시에 넣지 않을 것과 공통 피사체", "넣지 않을 것: 글자" in stages("그림 생성")[0]["q"] and "one white round tower" in stages("그림 생성")[0]["q"])
reset(skip_last="claude")
st, d, j, g = ask()
check("② 검수에서 빠뜨린 후보는 그 좌석에게 빠진 것만 한 번 더 물음", [c["seat"] for c in stages("교차")].count("claude") == 2 and len(stages("교차")) == 4
      and all(len(x["by"]) == 2 for x in g["cands"]), ([c["seat"] for c in stages("교차")], [x["by"].keys() for x in g["cands"]]))

# 고침 — 첫 채점이 낮으면 고치고, 고친 것이 더 나으면 바꾼다
reset(fix="edit", score=lambda k, i: dict(fit=5, quality=5, consistency=5, fix="") if "-r" in i else dict(fit=3, quality=3, consistency=3, fix="배가 두 척"))
st, d, j, g = ask()
ed = [x for x in FakeComfy.graphs if x["ks"]["class_type"] == "SamplerCustomAdvanced"]
check("② 고침 — 부분 고침 그래프 1회 · 앞 그림을 올림 · 고친 것을 고름 · 완성", len(ed) == 1 and "Remove the extra boat" in ed[0]["pos"]["inputs"]["text"]
      and len(FakeComfy.uploads) == 1 and g["chosen"]["S1"] == "S1-r11" and g["status"] == "완성", (len(ed), g.get("chosen"), g.get("status"), g.get("notes")))
reset(score=lambda k, i: dict(fit=1, quality=1, consistency=1, fix="무너짐") if "-r" in i else dict(fit=3, quality=3, consistency=3, fix="배가 두 척"))
st, d, j, g = ask()
check("② 고친 것이 더 나쁘면 앞 것을 지킴 · 기준 미달은 미완성 · 채택하지 않음", "-r" not in g["chosen"]["S1"] and g["status"] == "미완성" and not g["adopted"]["done"]
      and not os.path.isdir(os.path.join(j["run_dir"], "work", "adopted")), (g.get("chosen"), g.get("status")))

# ═════════════════════════════════ ③ 실패할 때 ═════════════════════════════════
reset(dead=dict(claude=["② 감독 통합", "③ 분담 제작"]))
st, d, j, g = ask()
check("③ 감독이 못 하면 다음 좌석 · 한 좌석의 지시문이 없어도 완성", g["director"] == "codex" and g["status"] == "완성" and len(g["cands"]) == 4, (g.get("director"), g.get("status"), len(g.get("cands") or [])))
reset(dead={k: ["⑤ 교차 검수"] for k in ("claude", "codex", "gemini")})
st, d, j, g = ask()
check("③ 채점이 하나도 없으면 완성으로 치지 않음 · 사유", g["status"] == "미완성" and any("검수 점수가 없는" in n for n in g["notes"]), g.get("notes"))
reset(score=lambda k, i: dict(fit=9, quality="5", consistency=5, fix=""))
st, d, j, g = ask()
check("③ 범위 밖·글자 점수는 세지 않음", all(not x["by"] for x in g["cands"]) and g["status"] == "미완성", [x["by"] for x in g["cands"]][:2])
reset(codex_draws=True)
FakeComfy.queue = [1]
st, d, j, g = ask()
check("③ ComfyUI 를 다른 일이 쓰는 중 = 손대지 않음(그래프 0) · Codex 그림으로 완성", not FakeComfy.graphs and [x["made"] for x in g["cands"]] == ["Codex 내장 그림 도구"]
      and any("줄 서 있음" in n for n in g["notes"]) and g["status"] == "완성", (len(FakeComfy.graphs), g.get("status"), g.get("notes")))
_f = CMED.find_tool
_th = CMED.conf
CMED.find_tool = lambda n: "" if n == "comfyui" else _f(n)
CMED.conf = lambda name: dict(_th(name), tool_host="") if name == "placement" else _th(name)
reset(codex_draws=True)
st, d, j, g = ask()
check("③ ComfyUI 자리 없음 = Codex 가 좌석 3개의 지시문을 모두 그림 · 고른 컷의 검수 좌석 수 · 맞는 안내", len(g["cands"]) == 3 and len({x["owner"] for x in g["cands"]}) == 3
      and any("comfy.root" in n for n in g["notes"]) and "곳 |" in rd(j, "final.md") and g["status"] == "완성", (len(g["cands"]), g.get("notes")))
reset(codex_draws=True, fix="edit", score=lambda k, i: dict(fit=5, quality=5, consistency=5, fix="") if "-r" in i else dict(fit=3, quality=3, consistency=3, fix="배가 두 척"))
st, d, j, g = ask()
ed = stages("그림 생성")[-1]
check("③ ComfyUI 없이 부분 고침 = 앞 그림을 Codex 작업 폴더에 넣고 고침 지시를 줌", "Remove the extra boat" in ed["q"] and any(f.startswith("base_S1") for f in ed["files"])
      and "-r" in g["chosen"]["S1"], (ed["files"], g.get("chosen")))
CMED.find_tool, CMED.conf = _f, _th
xs = [dict(shot=s, author=a) for a in ("claude", "codex", "gemini") for s in ("S1", "S2", "S3")]
check("③ Codex 가 그릴 지시문 — 컷마다 Codex 것이 앞 · 혼자면 6장까지 컷을 고루", [(x["shot"], x["author"]) for x in CST.codex_picks(xs, False)] == [(s, "codex") for s in ("S1", "S2", "S3")]
      and [(x["author"], x["prompt"]) for x in CST.codex_picks([dict(shot="S1", author="claude")], False, [dict(id="S1", scene="바다", goal="", motion="")])] == [("codex", "바다")]
      and [x["shot"] for x in CST.codex_picks(xs, True)] == ["S1", "S2", "S3"] * 2 and CST.codex_picks([], True) == [])
reset()
FakeComfy.fail = lambda gr: True
st, d, j, g = ask()
check("③ 그림이 하나도 없음 = 실패 · 보고 상태 error · 사유", g["status"] == "실패" and j.get("report_status") == "error" and any("메모리 부족(시험)" in n for n in g["notes"])
      and "실패" in rd(j, "final.md"), (g.get("status"), j.get("report_status"), g.get("notes")))
reset(dead={k: ["① 기획 회의"] for k in ("claude", "codex", "gemini", "pplx")})
st, d, j, g = ask()
check("③ 기획안을 읽을 수 없음 = 실패(끝까지 돌고 사유를 남김)", j.get("done") and g["status"] == "실패" and "하나도 없음" in g["notes"][0], g.get("notes"))
reset()
st, d, j, g = ask(engines=["claude"], design_form="image")
check("③ 좌석 1개 = 자기 것뿐이라 채점 없음 · 미완성", st != 200 or g["status"] == "미완성", (st, d, g.get("status")))
xs = [dict(id="S1-1", mean=15.0, flags=[], copy=True), dict(id="S1-2", mean=None, flags=[], copy=False), dict(id="S1-3", mean=9.0, flags=["a"], copy=False)]
check("③ 고르기 — 본뜸 지적은 빼고 채점된 것이 앞 · 모두 본뜸이면 없음", CST.pick(xs)["id"] == "S1-3" and CST.pick(xs[:1]) is None)

# ═════════════════════════════════ ④ 영상 ═════════════════════════════════
VID = dict(question="등대 소개 영상(시험)", design_form="video", design_mode="team", studio=dict(aspect="1:1", shots=2, sec=2), limits={})
CMED.tts = lambda text, out, *a, **k: (False, "", "시험 — 음성 끔")
CST.ASPECTS["1:1"] = ((256, 256), (160, 160), (320, 320))                    # 시험은 작은 크기로
if FFMPEG:
    reset(shots=2)
    st, d, j, g = ask(**VID)
    f = g.get("final") or {}
    kinds = [x["out"]["class_type"] for x in FakeComfy.graphs]
    check("④ 영상 — 완성 · 320×320 · 4초 · 소리 칸 있음 · 자막 파일", g["status"] == "완성" and f["ok"] and (f["inspect"]["width"], f["inspect"]["height"]) == (320, 320)
          and abs(f["inspect"]["duration"] - 4) < 0.3 and f["inspect"]["audio"] and "새벽 바다" in rd(j, "work", "gallery", "st_final.srt"), (g.get("status"), g.get("notes"), f))
    check("④ 그림→영상 2컷 · 기본은 화질 개선 없음", kinds.count("SaveVideo") == 2 and not any("upvid" in str(x) or "SeedVR2" in str(x) for x in FakeComfy.graphs), kinds)
    check("④ 채택본 = mp4 + srt", {"adopted.mp4", "adopted.srt"} <= set(os.listdir(os.path.join(j["run_dir"], "work", "adopted"))))
    dep = {c["seat"]: c for c in CALLS if "⑥" in c["stage"]}
    check("④ 부서 분업 — 움직임 Gemini · 내레이션 Claude · 편집 Codex · 완성된 그림을 봄", {k: c["stage"] for k, c in dep.items()} == dict(gemini="⑥ 움직임 설계", claude="⑥ 내레이션", codex="⑥ 편집")
          and dep["gemini"]["files"] == ["S1.png", "S2.png"], {k: (c["stage"], c["files"]) for k, c in dep.items()})
    check("④ 부서 결과가 생성·편집표에 들어감 · 모르는 카메라는 버림", any(x["pos"]["inputs"]["text"] == "waves roll" for x in FakeComfy.graphs if "wan" in x)
          and g["cut"]["S2"]["cut"] == "dissolve" and g["cut"]["S2"]["camera"] == "", g["cut"])
    check("④ 시사 — 세 좌석 · 완성본 영상과 띠를 받음 · 범위 밖 점수는 버림 · 고칠 점이 없으면 고침 0", len(g["screen"]["by"]) == 3 and stages("시사")[0]["files"] == ["완성본.mp4", "완성본.png"]
          and [k for k, b in g["screen"]["by"].items() if "edit" in b["scores"]] == ["codex"] and g["duel"] is None and "| 움직임 설계 |" in rd(j, "final.md"), g["screen"])
    check("④ 갤러리에 영상", "<video" in cl.get(f"/gallery/{j['id']}").get_data(as_text=True))
    for opt, msg in (("mute", "소리를 듣고"), ("strip", "움직임을 재생"), ("unscored", "시사 점수가 없음"), ("block", "중대 결함")):
        reset(shots=2, **{opt: True})
        _, _, _, v = ask(**VID)
        check("④ 시사 누락·차단 " + opt + " · 채택 보류", v.get("status") == "미완성" and not v["adopted"]["done"]
              and any(msg in n for n in v["notes"]), v.get("notes"))
    fx = dict(claude=[dict(dept="motion", shot="S1", what="물결이 멈춘 듯함"), dict(dept="music", shot="S1", what="x"), dict(dept="sound", shot="S9", what="x")])
    new_is = lambda want: lambda key, ws: next((n for n in "AB" if (blob(os.path.join(ws, n + ".mp4")) == new_film()) == want), "same")

    def blob(p):
        with open(p, "rb") as fh:
            return fh.read()

    def new_film():
        gd = os.path.join(TMP, "vault", "_state", "council", "runs")
        ps = [os.path.join(a, f) for a, _, fs in os.walk(gd) for f in fs if f == "st_final2_preview.mp4"]
        return blob(max(ps, key=os.path.getmtime))
    reset(shots=2, fixes=fx, duel=new_is(True))
    st, d, j, g = ask(**VID)
    wan = [x for x in FakeComfy.graphs if "wan" in x]
    check("④ 시사 지적 → 맡은 부서만 고침 → 바뀐 컷만 다시 생성 → 나은 판으로 바꿈", g["duel"]["changed"] == ["motion"] and len(wan) == 3 and wan[-1]["pos"]["inputs"]["text"] == "waves roll faster"
          and g["duel"]["kept"] == "고친 판" and g["final"]["video"] == "st_final2.mp4" and g["cut"]["S1"]["motion"] == "waves roll faster" and g["status"] == "완성", (g.get("duel"), len(wan), g.get("notes")))
    check("④ 견줄 때 어느 쪽이 새 판인지 가림", stages("견주기")[0]["files"] == ["A.mp4", "A.png", "B.mp4", "B.png"] and "고친 판" not in stages("견주기")[0]["q"])
    check("④ 고친 판을 별도 재시사", g["screen"]["video"] == g["final"]["video"] and g["first_screen"]["video"] != g["screen"]["video"])
    reset(shots=2, fixes=fx, duel=new_is(False))
    st, d, j, g = ask(**VID)
    check("④ 고친 판이 낫지 않으면 앞 판을 지킴", g["duel"]["kept"] == "앞 판" and g["final"]["video"] == "st_final.mp4" and g["cut"]["S1"]["motion"] == "waves roll", g.get("duel"))
    def split(key, ws):
        new = new_is(True)(key, ws)
        old = "B" if new == "A" else "A"
        return dict(better=old, shots=dict(S1=new, S2=old))
    fx2 = dict(claude=[dict(dept="motion", shot=s, what="멈춘 듯함") for s in ("S1", "S2")])
    reset(shots=2, fixes=fx2, fix_both=True, duel=split)
    st, d, j, g = ask(**VID)
    check("④ 컷마다 나은 쪽이 다르면 나은 컷끼리 다시 이음 · 표와 자리를 견주기에 줌", g["duel"]["shots"] == dict(S1="new", S2="old") and g["final"]["video"] == "st_final3.mp4"
          and (g["clips"]["S1"]["file"], g["clips"]["S2"]["file"]) == ("st_clip2_S1.mp4", "st_clip_S2.mp4") and g["cut"]["S2"]["motion"] == "light sweeps"
          and "S1 0.0~2.0초(움직이는 영상)" in stages("견주기")[0]["q"] and "컷마다 S1 고친 것 · S2 앞 것" in rd(j, "final.md"), (g.get("duel"), g.get("final"), g.get("notes")))
    reset(shots=2, bad=dict(S2="없던 배가 생김"))
    st, d, j, g = ask(**VID)
    check("④ 움직임 검수에서 여럿이 지적한 컷은 정지 그림으로 바꾸고 미완성으로 알림", g["clips"]["S2"]["still"] and not g["clips"]["S1"]["still"] and g["final"].get("video")
          and g["status"] == "미완성", (g.get("clips"), g.get("status"), g.get("notes")))
    check("④ 떨어진 컷만 지적을 붙여 한 번 다시 만듦 · 그래도 떨어지면 그 사실을 알림", sum("wan" in x for x in FakeComfy.graphs) == 3 and "S2: 없던 배가 생김" in stages("움직임 설계")[-1]["q"]
          and any("S2(쓰지 못함)" in n for n in g["notes"]), g.get("notes"))
    reset(shots=2, bad=dict(S1="없던 배가 생김"), bad_once=True)
    st, d, j, g = ask(**VID)
    check("④ 다시 만든 컷이 통과하면 그 영상을 씀 · 완성", g["clips"]["S1"]["file"] == "st_clip1_S1.mp4" and g["cut"]["S1"]["motion"] == "waves roll faster" and g["status"] == "완성",
          (g.get("clips"), g.get("notes")))
    reset(shots=2, bad=dict(S2="조금 흔들림"), bad_by=("claude",))
    st, d, j, g = ask(**VID)
    check("④ 한 좌석만의 지적은 기록만", not g["clips"]["S2"]["still"] and g["clips"]["S2"]["bad"] == ["조금 흔들림"] and g["status"] == "완성", (g.get("clips"), g.get("notes")))
    reset(shots=2)
    FakeComfy.fail = lambda gr: gr["out"]["class_type"] == "SaveVideo"
    st, d, j, g = ask(**VID)
    check("④ 그림→영상이 모두 실패해도 정지 그림으로 이어 붙이고 미완성으로 알림", g["final"].get("video") and all(k["still"] for k in g["clips"].values()) and g["status"] == "미완성",
          (g.get("final"), g.get("notes")))
else:
    skip("④ 영상", "ffmpeg 없음")
if FFMPEG:
    vd = os.path.join(TMP, "silent")
    os.makedirs(vd)
    with open(os.path.join(vd, "a.png"), "wb") as fh:
        fh.write(png(160, 160, 7))
    r = CST.assemble(dict(size=[320, 320], clip_max_sec=8, clips=[dict(id="S1", file="a.png", sec=2, narration="", caption="자막만 있는 짧은 컷")]), vd)
    check("④ 소리가 없는 짧은 영상(2초)도 합성됨", r["ok"] and r["inspect"]["audio"], r)
    r = CST.assemble(dict(size=[320, 320], out="st_t", clip_max_sec=8, clips=[dict(id=f"S{i}", file="a.png", sec=2, narration="", caption="", camera=cam, cut=ct)
                                                                    for i, (cam, ct) in enumerate((("pan_left", "cut"), ("hold", "dissolve"), ("pull_out", "fade"), ("x", "cut")))]), vd)
    check("④ 카메라 4꼴 · 장면 전환 3꼴 — 겹쳐 넘겨도 전체 길이 8초 그대로 · 소리와 길이 같음", r["ok"] and abs(r["inspect"]["duration"] - 8) < 0.07 and r["video"] == "st_t.mp4", r)
    r = CST.assemble(dict(size=[320, 320], out="st_h", clip_max_sec=8, clips=[dict(id="S1", file="a.png", sec=2, narration="", caption="", camera="hold", cut="cut")]), vd)
    ends = []
    for t in ("0.1", "1.8"):
        subprocess.run([FFMPEG, "-y", "-v", "error", "-ss", t, "-i", os.path.join(vd, "st_h.mp4"), "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", os.path.join(vd, "f.raw")], check=True)
        with open(os.path.join(vd, "f.raw"), "rb") as fh:
            ends.append(fh.read())
    diff = sum(abs(a - b) for a, b in zip(*ends)) / len(ends[0])
    check("④ 정지 그림은 편집표가 hold 여도 화면이 멈추지 않음", r["ok"] and r["shots"] == [dict(id="S1", start=0.0, end=2.0, still=True)] and diff > 5, (r, diff))
    tone = os.path.join(vd, "tone.wav")                                       # 0.4초 쉼 → 말 1초 → 0.5초 쉼 → 말 1초 → 0.6초 쉼
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=3.5", "-af",
                    "volume='if(between(t,0.4,1.4)+between(t,1.9,2.9),1,0)':eval=frame", tone], check=True)
    a, z, rest = CST.speech_span(tone, 3.5)
    q = CST.cues("동해는 아직 어둡고, 등대만 켜져 있어요.", a, z - a, pauses=[x - a for x in rest])
    check("④ 자막이 말의 처음·쉼·끝에 맞음 — 문장부호에서 끊음", abs(a - 0.4) < 0.1 and abs(z - 2.9) < 0.1 and len(rest) == 1 and abs(q[1]["start"] - 1.9) < 0.1 and abs(q[1]["end"] - 2.9) < 0.1
          and [x["text"] for x in q] == ["동해는 아직 어둡고,", "등대만 켜져 있어요."], (a, z, rest, q))
if FFMPEG:
    vs = os.path.join(TMP, "voice.py")
    with open(vs, "w", encoding="utf-8") as fh:
        fh.write("import subprocess,sys\nif sys.argv[3]=='고장': sys.exit(3)\n"
                 "subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1',sys.argv[2]],check=True)\n")
    V = dict(command=[sys.executable, vs, "{text_file}", "{out}", "{name}", "{seed}"], name="A", tries=3)
    heard, _tr, _tts = iter(["엉뚱한 말", "새벽 바다입니다"]), CMED.transcribe, CMED.tts
    CMED.transcribe = lambda p, *a: dict(text=next(heard))
    f1 = CST.speak("새벽 바다입니다.", os.path.join(vd, "v1"), V)
    CMED.transcribe = lambda p, *a: dict(text="엉뚱한 말")
    f2 = CST.speak("새벽 바다입니다.", os.path.join(vd, "v2"), V)
    CMED.tts = lambda text, out, voice=None: (True, 0, "")
    f3 = CST.speak("새벽 바다입니다.", os.path.join(vd, "v3"), dict(V, name="고장"))
    CMED.transcribe, CMED.tts = _tr, _tts
    check("④ 로컬 음성 — 잘못 읽으면 다시 · 끝내 다르면 알림 · 고장이면 edge-tts 로 대신하고 알림", f1 == (os.path.join(vd, "v1_1.wav"), "") and "들어 볼 것" in f2[1] and f2[0]
          and f3[0].endswith("v3.mp3") and "대신함" in f3[1], (f1, f2, f3))
check("④ 자막 줄 — 낱말을 끊지 않고 20자 안팎 · 시간 이어짐", (lambda c: all(len(x["text"]) <= 20 for x in c) and abs(c[-1]["end"] - 5) < 1e-6 and c[0]["start"] == 1)(
    CST.cues("새벽 바다를 비추는 등대는 오늘도 배들의 길을 밝힙니다", 1.0, 4.0)))
if FFMPEG:
    lib = os.path.join(TMP, "sec_lib")
    os.makedirs(lib)
    with open(os.path.join(lib, "tts.py"), "w", encoding="utf-8") as fh:      # 가짜 비서 음성 — 부른 횟수를 남긴다
        fh.write("import os,shutil,subprocess\n_tcfg=lambda: {}\nffmpeg=lambda: shutil.which('ffmpeg')\n"
                 "def synth(text, engine=None, out_dir=None):\n"
                 "    open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'calls.txt'),'a',encoding='utf-8').write(engine+'|'+text+'|'+_tcfg()['opus_bitrate']+'\\n')\n"
                 "    p=os.path.join(out_dir,'a.ogg')\n"
                 "    subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','sine=duration=1',p],check=True)\n"
                 "    return dict(ok=engine=='fish',path=p,engine=engine,dur_s=1,usd=0.001,why='키 없음')\n")
    vc = lambda e: dict(command=[sys.executable, os.path.join(ROOT, "tools", "say_assistant.py"), "{text_file}", "{out}", lib, e], name="대시보드", tries=1, at="caller", paid=True)
    _tr, _tts, _cf = CMED.transcribe, CMED.tts, CST.conf
    CMED.transcribe = lambda p, *a: dict(text="고친 말, 새벽입니다.")
    CST.conf = lambda: dict(_cf(), voice=vc("fish"))
    reset(shots=2, fixes=dict(claude=[dict(dept="sound", shot="S1", what="말이 없음")]), duel=lambda key, ws: "A")
    st, d, j, g = ask(**VID)
    with open(os.path.join(lib, "calls.txt"), encoding="utf-8") as fh:
        called = fh.read().splitlines()
    ship = [f for f in os.listdir(os.path.join(j["run_dir"], "work", "gallery")) if f.startswith("st_say_") and f.endswith(".wav")]
    check("④ 비서 음성을 앱 기기에서 빌려 읽음 · 결과 글에 유료 음성을 적음", called == ["fish|고친 말, 새벽입니다.|128k"] and len(ship) == 1
          and ("내레이션 음성뿐" in rd(j, "final.md")) == bool(g["cut"]["S1"]["narration"]), (called, ship, g.get("notes")))
    gd2 = os.path.join(TMP, "say2")
    os.makedirs(gd2)
    s1, s2 = CST.say_here("고친 말, 새벽입니다.", vc("fish"), gd2), CST.say_here("고친 말, 새벽입니다.", vc("fish"), gd2)
    with open(os.path.join(lib, "calls.txt"), encoding="utf-8") as fh:
        n = len(fh.read().splitlines())
    CMED.tts = lambda text, out, voice=None: (False, 0, "없음")
    s3 = CST.say_here("다른 말", vc("없는엔진"), gd2)
    check("④ 같은 글은 다시 읽지 않음(유료 호출 1회) · 실패하면 까닭을 남기고 다음에 다시 시도", s1 == s2 and s1[0].endswith(".wav") and n == 2 and s3[0] == "" and "지정한 음성 실패" in s3[1]
          and len([f for f in os.listdir(gd2) if f.endswith(".json")]) == 1, (s1, s2, s3, n))
    CMED.transcribe, CMED.tts, CST.conf = _tr, _tts, _cf
check("④ 자막 끝줄에 짧은 낱말 하나만 남기지 않음", [x["text"] for x in CST.cues("넓고 어두운 바다에 작은 불빛 하나.", 0, 4)][-1] == "작은 불빛 하나.",
      [x["text"] for x in CST.cues("넓고 어두운 바다에 작은 불빛 하나.", 0, 4)])
row = CST.dept_rows("edit", '{"shots": [{"id": "S1", "lines": ["새벽", "바다입니다."]}]}', {"S1"}, dict(sec=4))["S1"]
check("④ 편집 부서가 정한 자막 줄 — 내레이션과 글자가 같을 때만 씀", [x["text"] for x in CST.cues("새벽 바다입니다.", 0, 2, **row)] == ["새벽", "바다입니다."]
      and [x["text"] for x in CST.cues("고친 말입니다.", 0, 2, **row)] == ["고친 말입니다."], row)
gu = CST.graph("upvid", CST.conf()["comfy"]["models"], dict(name="n", x=2.25, seed=1), "a.mp4")
gi = CST.graph("i2v", CST.conf()["comfy"]["models"], dict(name="n", w=480, h=832, sec=4, seed=1, prompt="p"), "a.png")
links = lambda gr: [(n, v[0]) for n, x in gr.items() for v in x["inputs"].values() if isinstance(v, list) and v[0] not in gr]
check("④ 그래프 이음 — 없는 마디를 가리키지 않음 · 4초 = 65프레임(4의 배수 + 1)", not links(gu) and not links(gi) and gi["wan"]["inputs"]["length"] == 65, (links(gu), links(gi)))

# ═════════════════════════════════ ⑤ 윈도 작업자 길 ═════════════════════════════════
FAKE_SSH = os.path.join(TMP, "fake_ssh_win.py")
with open(FAKE_SSH, "w", encoding="utf-8") as fh:
    fh.write(textwrap.dedent(f"""
        import os, shlex, subprocess, sys
        a = sys.argv[1:]
        while a and a[0] in ("-o", "-i"):
            a = a[2:]
        argv = shlex.split(a[1])
        argv[0] = sys.executable
        open({os.path.join(TMP, 'verbs.log')!r}, "a").write(argv[-2] + " " + str(len(a[1])) + "\\n")
        env = dict(os.environ, HOME={FAKE_HOME!r}, USERPROFILE={FAKE_HOME!r}, MULTIAI_MACHINE="TOOL-PC")
        sys.exit(subprocess.run(argv, stdin=sys.stdin.buffer, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer, env=env).returncode)
    """))
os.environ["MULTIAI_SSH"] = FAKE_SSH
_find, _busy, _sync = CMED.find_tool, CMED.newpc_busy, CMED._sync_before
CMED.find_tool = lambda n: "" if n == "comfyui" else _find(n)                  # 부른 기기에는 ComfyUI 가 없다
CMED.newpc_busy = lambda *a, **k: dict(busy=False, why="GPU 3%", util=3.0, reach=True, tools={})
CMED._sync_before = lambda w, hc: dict(w, code_sync=dict(state="same"))
reset(shots=2)
st, d, j, g = ask(**(VID if FFMPEG else {}))
vb = [x.split() for x in open(os.path.join(TMP, "verbs.log")).read().splitlines()] if os.path.isfile(os.path.join(TMP, "verbs.log")) else []
check("⑤ 작업자에서 생성·합성 — push → studio → pull 이 차례로 · 완성", g["status"] == "완성" and [v[0] for v in vb][:3] == ["push", "studio", "pull"]
      and (j["_r5q"].get("placement") or {}).get("where") == "remote", (g.get("status"), g.get("notes"), vb))
check("⑤ 원격 명령 길이 — 윈도 cmd 상한 8191 안", vb and max(int(v[1]) for v in vb) < 7500, vb[:4])
check("⑤ 실행 기기 기록", all(r["worker"] == "TOOL-PC" for r in j["_r5q"].get("runs") or [0]), j["_r5q"].get("runs"))
CMED.newpc_busy = lambda *a, **k: dict(busy=True, why="GPU 96%", util=96.0, reach=True, tools={})
_conf = CMED.conf
CMED.conf = lambda name: dict(_conf(name), wait_max_s=0) if name == "newpc_policy" else _conf(name)
reset(codex_draws=True)
st, d, j, g = ask()
check("⑤ 작업자 바쁨 = 보내지 않음 · 사유 · Codex 그림으로 이어 감", not FakeComfy.graphs and any("ComfyUI 못 씀" in n and "96%" in n for n in g["notes"]) and g["status"] == "완성",
      (g.get("status"), g.get("notes")))
CMED.conf, CMED.find_tool, CMED.newpc_busy, CMED._sync_before = _conf, _find, _busy, _sync

# ═════════════════════════════════ ⑥ 작업자 단위 ═════════════════════════════════
wd = os.path.join(TMP, "unit")
os.makedirs(wd)
CST.BUSY_STEP = 0
off = dict(CST.conf()["comfy"], port=1, root=COMFY_ROOT)
_run = CMED._run
CMED._run = lambda a, *r, **k: (0, "97, 1200\n", 0.1) if a[0] == "nvidia-smi" else _run(a, *r, **k)
r = CST.worker_main(dict(op="gen", comfy=off, tasks=[dict(name="st_a", kind="image", prompt="p", w=64, h=64)]), wd)
check("⑥ 꺼진 ComfyUI + 바쁜 GPU = 켜지 않고 사유", not r["ok"] and "97%" in r["why"] and not os.path.exists(os.path.join(wd, "comfy.log")), r)
seq = iter(["32, 15000", "0, 16000", "1, 16000", "95, 15500", "0, 16000"])
CMED._run = lambda a, *r, **k: (0, next(seq), 0.1) if a[0] == "nvidia-smi" else _run(a, *r, **k)
check("⑥ 잠깐 튄 사용률에는 속지 않음(5번 재어 가운데값)", CST.Comfy(off, wd)._gpu_why() == "")
def _two(vals):
    CMED._run = lambda a, *r, **k: ((0, "0\n1\n", 0.1) if "--query-gpu=index" in a else (0, vals[a[a.index("-i") + 1]], 0.1)) if a[0] == "nvidia-smi" else _run(a, *r, **k)
_two({"0": "97, 1200\n", "1": "2, 15000\n"})
_cf = CST.Comfy(dict(off, gpu=0), wd)
check("⑥ 설정 카드가 바쁘면 빈 카드로 옮김", _cf._gpu_why() == "" and _cf.cfg["gpu"] == 1 and CST.free_card(0) == 1, _cf.cfg)
_two({"0": "97, 1200\n", "1": "88, 900\n"})
_cf = CST.Comfy(dict(off, gpu=0), wd)
_why = _cf._gpu_why()
check("⑥ 두 카드가 다 바쁘면 두 사유를 남기고 설정 카드 그대로", "GPU 0" in _why and "GPU 1" in _why and _cf.cfg["gpu"] == 0 and CST.free_card(0) == 0, _why)
CMED._run = _run
check("⑥ ComfyUI 자리가 없으면 사유", "자리 없음" in CST.worker_main(dict(op="gen", comfy=dict(off, root=""), tasks=[]), wd)["why"])
with open(os.path.join(COMFY_ROOT, "main.py"), "w") as fh:
    fh.write("import json,sys\nfrom http.server import *\nclass H(BaseHTTPRequestHandler):\n def log_message(s,*a): pass\n def do_GET(s):\n  s.send_response(200); s.end_headers(); s.wfile.write(json.dumps(dict(queue_running=[],queue_pending=[])).encode())\n"
             "HTTPServer(('127.0.0.1',int(sys.argv[sys.argv.index('--port')+1])),H).serve_forever()\n")
import socket  # noqa: E402
s = socket.socket()
s.bind(("127.0.0.1", 0))
free = s.getsockname()[1]
s.close()
CMED._run = lambda a, *r, **k: (0, "2, 15000\n", 0.1) if a[0] == "nvidia-smi" else _run(a, *r, **k)
cf = CST.Comfy(dict(off, port=free, python=sys.executable), wd)
why = cf.start()
alive = cf._alive()
cf.stop()
CMED._run = _run
check("⑥ 꺼져 있으면 켜서 쓰고 끝나면 끔", why == "" and alive and cf.proc.poll() is not None and cf._alive() is None, why)
reset()
FakeComfy.fail = lambda gr: "bad" in gr["pos"]["inputs"]["text"]
r = CST.worker_main(dict(op="gen", comfy=CST.conf()["comfy"], tasks=[dict(name="st_b", kind="image", prompt="bad", w=64, h=64), dict(name="st_c", kind="image", prompt="ok", w=64, h=64),
                                                                    dict(name="st_d", kind="edit", prompt="p", src="st_b")]), wd)
check("⑥ 한 건이 실패해도 나머지는 계속 · 앞 단계가 실패한 일은 사유", r["ok"] and r["results"]["st_c"].get("file") and "메모리 부족" in r["results"]["st_b"]["err"]
      and "앞 단계" in r["results"]["st_d"]["err"], r)
check("⑥ 좌석 답 읽기 — 코드 블록·앞말·깨진 JSON", CST.parse_json('앞말 {"a": 1} 뒷말') == {"a": 1} and CST.parse_json("```json\n{깨짐\n```") == {} and CST.parse_json("") == {})

srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
bad = [r for r in RES if not r[1]]
print(f"\n결과: {len(RES) - len(bad)}/{len(RES)} PASS · FAIL {len(bad)} · SKIP {len(SKIPS)}")
sys.exit(1 if bad else 0)
