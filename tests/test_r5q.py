# -*- coding: utf-8 -*-
"""회차 5Q 회귀 — 격리 스위치 켬(MULTIAI_ISOLATE=1) · 가짜 좌석 · 가짜 SSH · 실호출 0. 실행: python -X utf8 -B tests/test_r5q.py
   (R5Q_QUICK=1 이면 test_r5p 53 사슬 생략)

항목: ①값 칸 r5q(기본값 · 덮어쓰기) · 배치 규칙(기본형 = 이 기기 · 도구 있음 = 이 기기 · 도구 없음 = 안내 · 대형 메모리 → ATOM ·
      ATOM 바쁨 yield = 이 기기로 낮춤 · wait = 기다림 · 끔 = 이 기기) · features 이름(recipe_memory · placement)
      ②가짜 SSH 작업자 — busy · push → run → pull(산출물이 돌아옴 · 실행 기기 칸) · 접속 실패 = 바쁨으로 봄
      ③산출물 기계 점검 — ffmpeg 시험 영상(길이·해상도·프레임·오디오·빈 프레임) · 대표 프레임 6장 + 띠 + 미리보기 · 결함 판정
      ④Engineers 3d(가짜 좌석이 렌더 스크립트를 씀 → 실제 렌더 → 점검 → 그림 리뷰 · 리뷰 작업 폴더 = 띠 폴더 · meta r5q·host) · sim(기대값 대조)
      ⑤Design 영상(파이프라인 가짜) — 6항 30점 심사 · 결선 · 갤러리 <video>·반응 단추 · 레시피 원장 · 초안 사본 /
        Design PPT(실제 python-pptx → LibreOffice 쪽 그림 · 없으면 SKIP)
      ⑥레시피 원장 — 끔 = 지시문 바이트 같음 · 켬 = 참고 블록 · 반응 채택·수정·버림 · 잘못된 반응 400 · /recipes
      ⑦kind 없는 질의·svg Design — r5q 칸 없음 · 지시문 바이트 같음 / 색인 host 칸 · 기기별 조각 합침 · 성적표 실행 기기 절
      ⑧꼴 — 화면·갤러리 <script> node --check · 최상위 이름 중복 0(council_media 포함) · test_r5p 53 사슬.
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
import textwrap
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="r5q_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리
with open(os.environ["MULTIAI_SETTINGS"], "w", encoding="utf-8") as _fh:   # 배치 시험용 기기 명부(가상 이름 · 실제 기기 아님)
    json.dump({"protocol": {"r5q": {"placement": {
        "tool_host": "TOOL-PC", "big_host": "big-box",
        "hosts": {"big-box": {"ssh": "user@big-box", "os": "linux", "arch": "aarch64", "mem_gb": 121, "unified": True},
                  "TOOL-PC": {"ssh": "", "os": "windows", "arch": "amd64"}}}}}}, _fh)
VAULT = os.path.join(TMP, "LegalVault")
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
DRAFT = os.path.join(TMP, "Branding", "video", "_draft")
os.makedirs(DRAFT)
os.environ["MULTIAI_ISOLATE"] = "1"
os.environ["MULTIAI_ISO_LOG"] = os.path.join(TMP, "iso.log")
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_DRAFT_DIR"] = DRAFT
os.environ["MULTIAI_MACHINE"] = "TESTHOST-R5Q"
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE", "MULTIAI_BUDGET", "MULTIAI_SEAT_USAGE",
          "GEMINI_API_KEY", "GOOGLE_API_KEY", "MULTIAI_SSH"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CE, CS, CMED = m.CM, m.CE, m.CS, m.CMED

m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
THESIS = os.path.join(TMP, "Thesis_automation")
os.makedirs(THESIS)
m.CFG["claude"]["mcpdir"] = THESIS
m.law_oc_value = lambda cfg=None: "fake-oc"
m._agy_default_model = lambda: "Gemini 3.1 Pro (High)"
m.codex_sol_latest = lambda cfg=None, catalog=None: "gpt-6.2-sol"
m.WORK_DIR = os.path.join(TMP, "work")
m.vault_dir = lambda cfg=None: VAULT
os.makedirs(m.SAVE_DIR, exist_ok=True)
os.makedirs(m.WORK_DIR, exist_ok=True)

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:900]}"), flush=True)


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def rd(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


client = m.app.test_client()


def wait_done(jid, sec=300):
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


FF = CMED.find_tool("ffmpeg")
TOOLS_ALL = {n: dict(ok=True, path=f"C:/fake/{n}") for n in CMED.TOOL_ORDER}
FAKE_DOC = dict(tools=TOOLS_ALL, spec=dict(vram_gb_max=16), at="2026-12-18T00:00:00+09:00")
FAKE_DOC_NONE = dict(tools={n: dict(ok=False) for n in CMED.TOOL_ORDER}, spec=dict(vram_gb_max=16))

# ═════════════════════════════════ ① 값 칸 · 배치 규칙 ═════════════════════════════════
c0 = CMED.conf("placement")
check("① 값 칸 r5q — protocol.yaml·settings.json 이 기본값 위에 얹힘(tool_host·big_host·ATOM 접속 길)",
      c0.get("tool_host") == "TOOL-PC" and c0.get("big_host") == "big-box"
      and (c0.get("hosts") or {}).get("big-box", {}).get("ssh") and CMED.conf("atom_policy") == "yield"
      and CMED.conf("recipe_memory")["enabled"]["default"] is False, c0)
p0 = CMED.place("research", "", job={})
check("① 기본형(도구 필요 없음) = 부른 기기", p0["where"] == "local" and p0["host"] == "TESTHOST-R5Q", p0)
p1 = CMED.place("engineers", "3d", 0, doc=FAKE_DOC, job={})
check("① 도구형 · 이 기기에 도구 있음 = 이 기기(blender·ffmpeg)", p1["where"] == "local" and "blender" in p1["why"], p1)
p2 = CMED.place("engineers", "3d", 0, doc=FAKE_DOC_NONE, job={}, here="TOOL-PC")
check("① 도구형 · 도구 없음 · 이 기기가 tool_host = none + 설치 안내(missing)", p2["where"] == "none" and p2.get("missing") and "blender" in p2["why"], p2)
p3 = CMED.place("engineers", "3d", 64, atom_state=dict(busy=False, why="GPU 0%"), doc=FAKE_DOC, job={})
check("① 대형 메모리(64GB > 16GB) · ATOM 비어 있음 = ATOM 작업자(remote · ssh 칸)", p3["where"] == "remote" and p3["host"] == "big-box"
      and "@" in p3["ssh"], p3)
p4 = CMED.place("engineers", "3d", 64, atom_state=dict(busy=True, why="GPU 96%"), doc=FAKE_DOC, job={})
check("① 대형 메모리 · ATOM 바쁨 · yield(기본) = 이 기기로 낮춤(downgraded) · 법학AI학습 우선", p4["where"] == "local" and p4.get("downgraded")
      and "yield" in p4["why"], p4)
_ap = CMED.conf
CMED.conf = lambda name: "wait" if name == "atom_policy" else _ap(name)
p5 = CMED.place("engineers", "3d", 64, atom_state=dict(busy=True, why="GPU 96%"), doc=FAKE_DOC, job={})
CMED.conf = _ap
check("① atom_policy=wait · 바쁨 = 기다림(wait)", p5["where"] == "wait", p5)
p6 = CMED.place("engineers", "3d", 64, atom_state=dict(busy=False), doc=FAKE_DOC, job=dict(features=dict(placement=False)))
check("① features.placement=false = 배치 끔 → 이 기기", p6["where"] == "local" and p6["host"] == "TESTHOST-R5Q", p6)
check("① features 이름 — /api/ask 가 recipe_memory·placement 를 받음(버리지 않음)",
      m._features_arg(dict(features=dict(recipe_memory=True, placement=False, nope=True))) == dict(recipe_memory=True, placement=False))

# ═════════════════════════════════ ② 가짜 SSH 작업자 ═════════════════════════════════
FAKE_HOME = os.path.join(TMP, "fake_remote_home")
os.makedirs(FAKE_HOME)
FAKE_SSH = os.path.join(TMP, "fake_ssh.py")
with open(FAKE_SSH, "w", encoding="utf-8") as fh:
    fh.write(textwrap.dedent(f"""
        import os, shlex, subprocess, sys
        a = sys.argv[1:]
        while a and a[0] == "-o":
            a = a[2:]
        target, remote = a[0], a[1]
        if target.startswith("down@"):
            sys.stderr.write("ssh: connect to host down port 22: Connection timed out"); sys.exit(255)
        argv = shlex.split(remote)
        argv[0] = sys.executable
        env = dict(os.environ, HOME={FAKE_HOME!r}, USERPROFILE={FAKE_HOME!r})
        p = subprocess.run(argv, stdin=sys.stdin.buffer, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer, env=env)
        sys.exit(p.returncode)
    """))
os.environ["MULTIAI_SSH"] = FAKE_SSH
ab = CMED.atom_busy("fake@atom")
check("② 가짜 SSH — busy 질의(읽기만) · 응답 읽음(reach)", ab.get("reach") is True and "GPU" in ab.get("why", ""), ab)
ab2 = CMED.atom_busy("down@atom")
check("② 접속 실패 = 바쁨으로 봄(안전측 · reach 거짓)", ab2.get("busy") is True and ab2.get("reach") is False, ab2)
wsrc = os.path.join(TMP, "unit_src")
os.makedirs(wsrc)
open(os.path.join(wsrc, "job.py"), "w", encoding="utf-8").write("open('out.txt','w').write('made-on-worker')\nprint('total = 3')\n")
ru = CMED.run_unit(dict(cwd=wsrc, cmd=f'python job.py', timeout=60, run_id="t1", label="u1"),
                   dict(where="remote", host="big-box", ssh="fake@atom"))
check("② 작업자 길 push → run → pull — 산출물이 run 사본으로 돌아옴 · 실행 기기 칸 · rc 0",
      ru.get("ran") and ru.get("rc") == 0 and rd(os.path.join(wsrc, "out.txt")) == "made-on-worker" and ru.get("worker") == "big-box"
      and ru.get("worker_where") == "remote" and "total = 3" in ru.get("out", ""), {k: ru.get(k) for k in ("ran", "rc", "tail", "worker", "pulled")})
ru2 = CMED.run_unit(dict(cwd=wsrc, cmd="x", timeout=5), dict(where="wait", host="big-box", why="ATOM 바쁨 — 기다림"))
check("② 배치 wait·none = 실행하지 않음(ran 거짓 · 사유 줄)", ru2.get("ran") is False and "기다림" in ru2.get("tail", ""), ru2)
del os.environ["MULTIAI_SSH"]

# ═════════════════════════════════ ③ 산출물 기계 점검 ═════════════════════════════════
VID = os.path.join(TMP, "t.mp4")
if FF:
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x320:rate=30:duration=4", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=4", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", VID], capture_output=True, timeout=120)
    BLK = os.path.join(TMP, "black.mp4")
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:size=320x320:rate=30:duration=3", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", BLK], capture_output=True, timeout=120)
    ins = CMED.inspect(VID)
    check("③ inspect — 길이 4s · 320×320 · 프레임 ~120 · 오디오 있음 · 빈 프레임 0", abs((ins.get("duration") or 0) - 4) < 0.2 and ins.get("width") == 320
          and 110 <= (ins.get("frames") or 0) <= 130 and ins.get("audio") and (ins.get("blank_ratio") or 0) < 0.05, ins)
    ok1, bad1 = CMED.judge_media(ins, dict(sec=4, width=320, audio=True))
    ok2, bad2 = CMED.judge_media(ins, dict(sec=10, width=1080, audio=True))
    ok3, bad3 = CMED.judge_media(CMED.inspect(BLK), dict(sec=3, audio=True))
    check("③ 판정 — 맞으면 통과 · 길이·해상도 어긋남 · 검은 화면 + 오디오 없음 = 결함", ok1 and not ok2 and any("길이" in b for b in bad2)
          and any("해상도" in b for b in bad2) and not ok3 and any("빈 프레임" in b for b in bad3) and "오디오 없음" in bad3, (bad1, bad2, bad3))
    fd = os.path.join(TMP, "frames")
    fr = CMED.frames6(VID, fd, "x")
    pv = CMED.preview(VID, fd, "x")
    check("③ 대표 프레임 6장 + 띠 1장 + 저해상 미리보기", len(fr["frames"]) == 6 and fr["strip"] and os.path.isfile(os.path.join(fd, fr["strip"]))
          and pv and CMED.inspect(os.path.join(fd, pv)).get("width") == 480, (fr["frames"], fr["strip"], pv))
else:
    skip("③ 산출물 점검", "ffmpeg 없음")

# ═════════════════════════════════ ④ Engineers 3d · sim (가짜 좌석) ═════════════════════════════════
PROMPTS, SEATCFG = {}, {}
MODE = {}
TARGET = os.path.join(TMP, "render_repo")
os.makedirs(TARGET)
open(os.path.join(TARGET, "README.md"), "w", encoding="utf-8").write("render\n")
RENDER = textwrap.dedent(f"""
    import subprocess
    subprocess.run([{FF!r}, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x320:rate=30:duration={{d}}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "out.mp4"], check=True)
    print("rendered")
""")
SIM = "m1, m2 = 2.0, 3.0\nv1, v2 = 1.0, -1.0\np = m1 * v1 + m2 * v2\nprint('momentum = %.3f' % p)\nprint('energy = %.3f' % (0.5*m1*v1**2 + 0.5*m2*v2**2))\n"


def seat_answer(key, q, c):
    ws = (c or {}).get("_ws") or ""
    if "[익명 코드 리뷰]" in q:
        SEATCFG.setdefault("review_ws", []).append(ws)
        lets = re.findall(r"### 안 ([A-Z])", q)
        return "\n".join(f"### 안 {x}\n- 없음" for x in lets) + "\n가장 나은 안: A — 시험"
    if "[심사 — 익명 전시]" in q:
        SEATCFG.setdefault("judge_ws", []).append(ws)
        lets = re.findall(r"출품 ([A-Z0-9]+): `", q)
        return "\n".join(f"출품 {x} | 적합 4 | 가독 4 | 독창 {3 if x != 'A' else 5} | 일관 4 | 제작 5 | {'리듬' if MODE.get('form') == 'video' else '편집'} 4 | "
                         f"실격 아니오 | 평: {key} 평" for x in lets)
    if "[결선 — 고침 1회]" in q:
        if MODE.get("form") == "pptx":
            return "### 출품 1 — 고친 양식 (고침)\n고친 점: 여백\n```python\n" + PPTX_PY + "\n```"
        return "### 출품 1 — 고친 영상 (고침)\n고친 점: 속도\n```html\n<html><body style='background:#123'>고침</body></html>\n```\n```text\n고친 대본입니다.\n```"
    if "[출품]" in q:
        n = int(re.search(r"출품작 (\d+)점", q).group(1))
        if MODE.get("form") == "pptx":
            return "\n\n".join(f"### 출품 {i + 1} — {key} 양식 {i + 1}\n의도: 단정 · 가정: 흰 바탕\n```python\n{PPTX_PY}\n```" for i in range(n))
        return "\n\n".join(f"### 출품 {i + 1} — {key} 영상 {i + 1}\n의도: 차분 · 가정: 상아색\n```html\n<html><body style='background:#F0EBE1;"
                           f"font-family:Malgun Gothic'>{key}{i}</body></html>\n```\n```text\n합의부 시험 대본 {key} {i}입니다.\n```" for i in range(n))
    if "[과제]" in q:
        if not ws:                                                   # 글만 내는 좌석(작업 폴더 없음) — 앱 폴더에 쓰지 않는다
            return "요지: 글만(패치 없음)"
        if MODE.get("pack") == "sim":
            open(os.path.join(ws, "sim.py"), "w", encoding="utf-8").write(SIM if key != "codex" else SIM.replace("m2 * v2", "m2 * v2 * 0"))
            return "요지: 운동량 보존 시뮬"
        open(os.path.join(ws, "render.py"), "w", encoding="utf-8").write(RENDER.replace("{d}", "4" if key != "codex" else "1"))
        return "요지: 4초 렌더 스크립트"
    return "기타"


def fake_seat(key):
    def fn(q, t, c=None):
        PROMPTS.setdefault(key, []).append(q)
        return True, seat_answer(key, q, c)
    return fn


m.ENGINE_DEFS["claude"]["fn"] = fake_seat("claude")
m.ENGINE_DEFS["codex"]["fn"] = fake_seat("codex")
m.ENGINE_DEFS["gemini"]["fn"] = fake_seat("gemini")
m._ask_pplx_body = fake_seat("pplx")
m.ask_claude = lambda q, t, c=None: (True, "## 1. 결론\n기타")
m.lookup_cases = lambda nos, oc, mcpdir="", routes=None: {}
CMED.doctor_load = lambda: FAKE_DOC

if FF:
    MODE.update(pack="3d")
    st, r3 = ask(question="實錄 인장이 4초 동안 도는 영상을 렌더하라(시험)", kind="engineers", kind_reason="시험", target=TARGET, pack="3d",
                 verify_cmd=f'"{sys.executable}" -B render.py', media_spec=dict(sec=4, width=320, height=320), engines=["claude", "codex", "gemini"],
                 caller=dict(track="TEST"))
    j3 = wait_done((r3 or {}).get("job"), 400) or {}
    eng = j3.get("_eng") or {}
    rows = {r["seat"]: r for r in eng.get("rows") or []}
    check("④ Engineers 3d — 200 · 끝남 · 배치 local(이 기기 · 도구 있음)", st == 200 and j3.get("done")
          and ((eng.get("info") or {}).get("placement") or {}).get("where") == "local", (st, r3, (eng.get("info") or {}).get("placement")))
    rc_ = rows.get("claude") or {}
    rx_ = rows.get("codex") or {}
    check("④ 산출물 점검 — 4초 렌더 = 통과(프레임 6 · 띠 · 미리보기) · 1초 렌더 = 결함 「길이」(검증 rc 0 이어도 불통)",
          rc_.get("pass") and (rc_.get("media") or {}).get("ok") and len(rc_.get("frames") or []) == 6 and (rc_.get("media") or {}).get("strip")
          and (rc_.get("media") or {}).get("preview") and rx_.get("pass") is False and any("길이" in d for d in (rx_.get("media") or {}).get("defects") or []),
          (rc_.get("pass"), rc_.get("media"), rx_.get("pass"), (rx_.get("media") or {}).get("defects")))
    rvq = [q for k in PROMPTS for q in PROMPTS[k] if "[익명 코드 리뷰]" in q]
    check("④ 그림 리뷰 — 리뷰 지시문에 「대표 프레임 6장 띠」 파일 · 리뷰 작업 폴더 = run work/review(작가 이름 없는 안_X.png)",
          rvq and "대표 프레임 6장 띠" in rvq[0] and SEATCFG.get("review_ws") and all(w.endswith(os.path.join("work", "review")) for w in SEATCFG["review_ws"])
          and all(re.fullmatch(r"안_[A-Z]\.png", f) for f in os.listdir(SEATCFG["review_ws"][0])), (len(rvq), SEATCFG.get("review_ws")))
    check("④ 리뷰 지시문·띠 파일 이름에 좌석 이름 없음(익명)", not any(re.search(r"claude|codex|gemini|Claude|Codex|Gemini", f)
                                                         for f in os.listdir(SEATCFG["review_ws"][0])), os.listdir(SEATCFG["review_ws"][0]))
    meta3 = json.loads(rd(os.path.join(j3.get("run_dir") or TMP, "meta.json")) or "{}")
    check("④ meta — host 칸(실행 기기) · r5q(배치·팩·실행 기기)", meta3.get("host") == "TESTHOST-R5Q" and (meta3.get("r5q") or {}).get("pack") == "3d"
          and ((meta3.get("r5q") or {}).get("placement") or {}).get("where") == "local", (meta3.get("host"), meta3.get("r5q")))
    wl = rd(os.path.join(j3.get("run_dir") or TMP, "final.md"))
    check("④ 결과 글 — 검증 줄에 「산출물 통과/결함」 · 실행 기기", "산출물 통과" in wl and "실행 기기 TESTHOST-R5Q" in wl, wl[:1500])
    check("④ 채택 안 원본 렌더 → work/adopted_out.mp4(크기 상한 안)", os.path.isfile(os.path.join(j3.get("run_dir") or TMP, "work", "adopted_out.mp4")),
          os.listdir(os.path.join(j3.get("run_dir") or TMP, "work")) if j3.get("run_dir") else None)
else:
    skip("④ Engineers 3d", "ffmpeg 없음")

MODE.clear()
MODE.update(pack="sim")
PROMPTS.clear()
st, rs = ask(question="두 물체 충돌 전후 운동량 보존 시뮬레이션(시험)", kind="engineers", target=TARGET, pack="sim", verify_cmd=f'"{sys.executable}" -B sim.py',
             verify_expect=[dict(name="momentum", value=-1.0, tol=0.001), dict(name="energy", value=2.5, tol=0.001)], engines=["claude", "codex"],
             caller=dict(track="TEST"))
js_ = wait_done((rs or {}).get("job"), 300) or {}
rows_s = {r["seat"]: r for r in (js_.get("_eng") or {}).get("rows") or []}
check("④ sim — 보존량 맞으면 통과 · 틀린 운동량(codex) 은 불통 · 프레임 칸 없음", (rows_s.get("claude") or {}).get("pass") is True
      and (rows_s.get("codex") or {}).get("pass") is False and not (rows_s.get("claude") or {}).get("frames"),
      {k: (v.get("pass"), v.get("vline")) for k, v in rows_s.items()})
prompt_s = next((q for q in PROMPTS.get("claude", []) if "[과제]" in q), "")
check("④ 도구형 팩 지시문 — 「[도구 — 이 기기 실측]」 줄 · sim 은 산출 기준(영상) 줄 없음", "[도구 — 이 기기 실측]" in prompt_s and "[산출 기준" not in prompt_s,
      prompt_s[:600])

# ═════════════════════════════════ ⑤ Design 영상 · PPT ═════════════════════════════════
REAL_VP = CMED.video_pipeline


def fake_vp(entry, gd, letter, job=None):
    png = f"entry_{letter}_strip.png"
    open(os.path.join(gd, png), "wb").write(b"\x89PNG\r\n\x1a\nfake")
    open(os.path.join(gd, f"entry_{letter}.html"), "w", encoding="utf-8").write(entry["code"])
    open(os.path.join(gd, f"entry_{letter}.mp4"), "wb").write(b"fake-mp4")
    open(os.path.join(gd, f"entry_{letter}_preview.mp4"), "wb").write(b"fake-mp4")
    return dict(file=f"entry_{letter}.html", script=entry.get("script", ""), video=f"entry_{letter}.mp4", preview=f"entry_{letter}_preview.mp4",
                png=png, frames=[png], mok=True, mdefects=[], mcheck="음성 ○ · 자막 cuda 일치 95% · 녹화 ○ · 렌더 ○ · 점검 통과", sec=1.0,
                inspect=dict(duration=10.0, width=1080, height=1080, audio=True))


CMED.video_pipeline = fake_vp
MODE.clear()
MODE.update(form="video")
PROMPTS.clear()
SEATCFG.clear()
st, rv = ask(question="합의부 소개 10초 카드뉴스 영상 — 음성·자막(시험)", kind="design", design_form="video", engines=["claude", "codex", "gemini"],
             entries=1, assumed=["상아색 바탕"], caller=dict(track="TEST"))
jv = wait_done((rv or {}).get("job"), 300) or {}
gjv = json.loads(rd(os.path.join(jv.get("run_dir") or TMP, "work", "gallery.json")) or "{}")
check("⑤ Design 영상 — 200 · 끝남 · 꼴 video · 6항 30점 · 결선 · 최우수", st == 200 and jv.get("done") and gjv.get("form") == "video"
      and gjv.get("scale") == 30 and gjv.get("winner") and gjv.get("finals") and (jv.get("_dsg") or {}).get("scale") == 30, (st, rv, {k: gjv.get(k) for k in ("form", "scale", "winner")}))
wq = [q for k in PROMPTS for q in PROMPTS[k] if "[심사 — 익명 전시]" in q]
check("⑤ 심사 지시문 — 대표 프레임 띠 · 6항(리듬) · 기계 점검 줄 · 심사 작업 폴더 = 전시 폴더", wq and "대표 프레임 6장" in wq[0] and "리듬" in wq[0]
      and "기계 점검:" in wq[0] and SEATCFG.get("judge_ws") and all(w.endswith(os.path.join("work", "gallery")) for w in SEATCFG["judge_ws"]), wq[:1])
ent = gjv.get("entries") or []
check("⑤ 6항 점수 합 /30(평균이 25 넘을 수 있음) · 출품마다 영상·미리보기·기계 점검", ent and all(e.get("video") and e.get("preview") and e.get("mcheck") for e in ent)
      and any(len(v.get("scores") or []) == 6 for e in ent for v in (e.get("by") or {}).values()), [(e.get("letter"), e.get("mean")) for e in ent])
fvd = rd(os.path.join(jv.get("run_dir") or TMP, "final.md"))
check("⑤ 결과 글 — /30 · 「기계 점검(렌더)」 절 · /25 없음", "/30" in fvd and "기계 점검(렌더)" in fvd and "/25" not in fvd,
      [ln for ln in fvd.splitlines() if "/25" in ln or "기계 점검" in ln][:6])
gh = client.get(f"/gallery/{jv.get('id')}").get_data(as_text=True)
check("⑤ 갤러리 — <video> 재생 · 반응 단추(채택·수정·버림) · 30점 · 점수표 링크", "<video" in gh and "채택</button>" in gh and "/30" in gh
      and "/recipes" in gh, gh[:500])
mp = client.get(f"/gallery/{jv.get('id')}/f/{ent[0]['video']}") if ent else None
check("⑤ 갤러리 파일 mp4 = video/mp4", mp is not None and mp.status_code == 200 and mp.mimetype == "video/mp4", mp and mp.mimetype)
rcp = CMED.recipe_read()
check("⑤ 레시피 원장 — 출품마다 1행(도구·길이·색·실행 기기·점수) · 원장 = <볼트>/_state/council/media_recipes.jsonl",
      CMED.recipes_path() == os.path.join(VAULT, "_state", "council", "media_recipes.jsonl")
      and len([r for r in rcp if r.get("run_id") == jv.get("id")]) == len(ent) + len(gjv.get("finals") or [])
      and all(r.get("host") == "TESTHOST-R5Q" and r.get("tool") for r in rcp), rcp[:2])
dr = (jv.get("_r5q") or {}).get("draft") or {}
check("⑤ 최우수 영상 → 브랜딩 초안 폴더 <날짜>_<run>/ 사본 + README(발행 없음)", dr.get("ok") and os.path.isfile(os.path.join(dr.get("dir", ""), "README.md"))
      and any(f.endswith(".mp4") for f in os.listdir(dr.get("dir", TMP))), dr)
CMED.video_pipeline = REAL_VP

# 레시피 반응 · 기억
rr = client.post("/api/recipes/react", json=dict(run_id=jv.get("id"), letter=gjv.get("winner"), reaction="수정", note="글자를 더 크게"))
rbad = client.post("/api/recipes/react", json=dict(run_id=jv.get("id"), letter="A", reaction="좋아요"))
check("⑥ 반응 단추 — 수정(쪽지) 200 · 잘못된 반응 400", rr.status_code == 200 and rbad.status_code == 400, (rr.get_json(), rbad.get_json()))
b0 = CMED.recipe_block(dict(kind="design"), "video")
b1 = CMED.recipe_block(dict(kind="design", features=dict(recipe_memory=True)), "video")
check("⑥ 레시피 기억 끔(기본) = 빈 블록 · 켬 = 참고 블록(상위 레시피 · 최근 사람 수정 쪽지)", b0 == "" and "[참고 — 지난 출품 레시피" in b1
      and "글자를 더 크게" in b1, b1[:300])
pr0 = CMED.media_entry_prompt("", "브리프", 2, "video", [], b0)
pr1 = CMED.media_entry_prompt("", "브리프", 2, "video", [], "")
check("⑥ 레시피 끔 — 출품 지시문 바이트 같음", pr0 == pr1)
bd = CMED.recipe_board()
check("⑥ 점수표 — 반응 붙음 · /recipes 200 · /api/recipes 행", any(x.get("reaction") == "수정" for x in bd)
      and client.get("/recipes").status_code == 200 and (client.get("/api/recipes").get_json() or {}).get("rows"), bd[:1])

# PPT — 실제 python-pptx + LibreOffice
PPTX_PY = textwrap.dedent("""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    p = Presentation(); p.slide_width, p.slide_height = Inches(13.333), Inches(7.5)
    for i in range(5):
        s = p.slides.add_slide(p.slide_layouts[6])
        tb = s.shapes.add_textbox(Inches(1), Inches(1), Inches(10), Inches(1.5))
        r = tb.text_frame.paragraphs[0].add_run(); r.text = f"쪽 {i + 1} 제목"; r.font.size = Pt(40); r.font.name = "Malgun Gothic"
    p.save("deck.pptx")
""").strip()
if CMED.find_tool("soffice"):
    MODE.clear()
    MODE.update(form="pptx")
    PROMPTS.clear()
    st, rp = ask(question="합의부 발표 자료 PPT 양식 5쪽(시험)", kind="design", design_form="pptx", engines=["claude", "codex"], entries=1,
                 assumed=["16:9"], level="review", features=dict(final_round=False), caller=dict(track="TEST"))
    jp = wait_done((rp or {}).get("job"), 400) or {}
    gjp = json.loads(rd(os.path.join(jp.get("run_dir") or TMP, "work", "gallery.json")) or "{}")
    ep = gjp.get("entries") or []
    check("⑤ Design PPT — 실제 deck.pptx → 쪽 그림 5장 · 점검 통과(5쪽 · 글상자) · 6항(편집)", jp.get("done") and gjp.get("form") == "pptx" and ep
          and all(len(e.get("pages") or []) == 5 and e.get("mok") and e.get("pptx") for e in ep),
          [(e.get("letter"), e.get("mcheck"), e.get("err")) for e in ep])
    ghp = client.get(f"/gallery/{jp.get('id')}").get_data(as_text=True)
    check("⑤ 갤러리 PPT 쪽 넘김(◀ ▶) · PPTX 받기", "pg(" in ghp and "PPTX 받기" in ghp, ghp[:300])
    check("⑤ PPT 좌석 스크립트는 Drive 밖 격리 자리에서 실행(run 폴더에 _pptx_ 실행 폴더 없음)",
          not [d for d in os.listdir(os.path.join(jp.get("run_dir") or TMP, "work", "gallery")) if d.startswith("_pptx_")])
else:
    skip("⑤ Design PPT", "LibreOffice 없음")

# ═════════════════════════════════ ⑦ kind 없음 · svg — 바이트 같음 / 색인 · 성적표 ═════════════════════════════════
PROMPTS.clear()
st, r0 = ask(question="소멸시효는?", mode="M1", engines=["claude", "pplx"])
j0 = wait_done((r0 or {}).get("job"), 200) or {}
meta0 = json.loads(rd(os.path.join(j0.get("run_dir") or TMP, "meta.json")) or "{}")
check("⑦ kind 없음 — meta 에 r5q 칸 없음 · job _r5q 없음 · host 칸만 더함", "r5q" not in meta0 and not j0.get("_r5q") and meta0.get("host") == "TESTHOST-R5Q",
      sorted(meta0)[:60])
q_plain = [q for q in PROMPTS.get("claude", [])]
check("⑦ kind 없음 — 좌석 지시문에 5Q 글(도구·레시피·대표 프레임) 없음", q_plain and not any(x in q for q in q_plain for x in ("[도구 — 이 기기", "[참고 — 지난 출품", "대표 프레임")))
MODE.clear()
dsg_svg = dict(id="x", question="로고", _r5m=dict(kind="design", form="svg"))
check("⑦ svg·html Design 지시문 = 5M 그대로(entry_prompt 무변경)", CE.entry_prompt(dsg_svg, 2, "svg", []) == CE.entry_prompt(dict(dsg_svg), 2, "svg", [])
      and "[출품]" in CE.entry_prompt(dsg_svg, 2, "svg", []))
info_s = CE.prepare(dict(question="아이콘 그려줘"), {"kind_used": "design"})[1]
info_v = CE.prepare(dict(question="카드뉴스 영상 만들어줘"), {"kind_used": "design"})[1]
info_p = CE.prepare(dict(question="발표 자료 PPT 양식"), {"kind_used": "design"})[1]
check("⑦ design_form 없으면 브리프 낱말 — 아이콘=svg · 영상=video · PPT=pptx", (info_s.get("form"), info_v.get("form"), info_p.get("form")) == ("svg", "video", "pptx"),
      (info_s.get("form"), info_v.get("form"), info_p.get("form")))
idx = CM.read_index(m.CFG)
check("⑦ 색인 start 행 — host 칸(실행 기기)", any(r.get("host") == "TESTHOST-R5Q" for r in idx), idx[:1])
CM._index_shard_on = lambda: True
os.environ["MULTIAI_MACHINE"] = "OTHER-PC"
CM._index_append(dict(ev="start", run_id="shardrun", at="2026-12-18T23:59:00+09:00", host="OTHER-PC", mode="M1", q="조각"), m.CFG)
os.environ["MULTIAI_MACHINE"] = "TESTHOST-R5Q"
shard = os.path.join(os.path.dirname(CM.index_path(m.CFG)), "index.OTHER-PC.jsonl")
check("⑦ 기기별 조각(값 칸 켬) — index.<기기>.jsonl 에 씀 · 읽기 = 합침(공유 index.jsonl + 조각)", os.path.isfile(shard)
      and any(r["run_id"] == "shardrun" for r in CM.read_index(m.CFG)) and "shardrun" not in rd(CM.index_path(m.CFG)), shard)
CM._index_shard_on = lambda: False
sc = CS.scorecard(write=False, include_test=True)
check("⑦ 성적표 — 「실행 기기」 절(칸 있는 run 만) · html 줄", "## 실행 기기" in sc["md"] and "TESTHOST-R5Q" in sc["md"] and "실행 기기:" in CS.scorecard_html(sc),
      sc["md"][-300:])
check("⑦ agy 미로그인(답 대신 로그인 URL · rc 0) = 실패 판정 · 「재로그인 필요」 = 좌석 전환 분류에 걸림 · 일반 답은 안 걸림",
      bool(m.AGY_LOGIN_RE.search("Authentication required. Please visit the URL to log in:\n  https://accounts.google.com/o/oauth2/auth?x"))
      and not m.AGY_LOGIN_RE.search("민법 제162조 제1항 — 10년") and bool(m.SWITCH_RE.search("[재로그인 필요] Antigravity(agy)")))
check("⑦ codex 0.167 옵션 충돌(--sandbox 와 --approve-for-me) 판정 줄이 실측 stderr 에 걸림 · 일반 오류엔 안 걸림 · 기본은 종전 꼴(둘 다 줌)",
      bool(m.CODEX_APPROVE_CONFLICT_RE.search("error: the argument '--sandbox <SANDBOX_MODE>' cannot be used with '--approve-for-me'"))
      and not m.CODEX_APPROVE_CONFLICT_RE.search("error: unexpected argument '--approve-for-me'") and m._CODEX_APPROVE_ONLY == {"on": False})
check("⑦ codex Windows 샌드박스 — 값 칸 기본 auto · 실행기 안 뜸 판정 줄(runner pipe-in) 걸림 · 일반 줄 안 걸림 · 처음엔 종전 꼴",
      m._codex_win_sandbox() == "auto" and bool(m.CODEX_PIPE_RE.search("Failed to create unified exec process: timed out after 15000ms connecting runner pipe-in"))
      and not m.CODEX_PIPE_RE.search("파일을 읽었습니다") and m._CODEX_UNELEVATED == {"on": False})
mdj = client.get("/api/media_doctor").get_json() or {}
check("⑦ /api/media_doctor — 1줄(도구 n/12) · /api/placement 미리보기(실행 0)", "미디어 도구" in (mdj.get("line") or "")
      and (client.get("/api/placement?kind=engineers&need=3d").get_json() or {}).get("placement", {}).get("where") == "local", mdj.get("line"))

# ═════════════════════════════════ ⑧ 꼴 ═════════════════════════════════
nd = shutil.which("node")
if nd:
    for nm, html_ in (("화면", client.get("/").get_data(as_text=True)), ("갤러리 영상", gh)):
        scr = "\n".join(re.findall(r"<script>(.*?)</script>", html_, re.S))
        jp_ = os.path.join(TMP, "chk.js")
        open(jp_, "w", encoding="utf-8").write(scr)
        pr = subprocess.run([nd, "--check", jp_], capture_output=True, text=True)
        check(f"⑧ {nm} <script> node --check", pr.returncode == 0 and scr.strip(), pr.stderr[-400:])
else:
    skip("⑧ node --check", "node 없음")
dup = {}
for f in ("council_modes.py", "multi_ai_app.py", os.path.join("mcp", "council_mcp.py"), "council_kinds.py", "council.py", "council_eng.py",
          "council_legal.py", "council_scores.py", "council_iso.py", "council_models.py", "council_dates.py", "council_media.py",
          os.path.join("tools", "media_doctor.py")):
    tree = ast.parse(rd(os.path.join(ROOT, f)))
    ns = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    dup[f] = sorted({n for n in ns if ns.count(n) > 1})
check("⑧ 파이썬 최상위 이름 중복 0(council_media·media_doctor 포함)", not any(dup.values()), dup)
mcp_t = rd(os.path.join(ROOT, "mcp", "council_mcp.py"))
check("⑧ MCP — design_form video·pptx · pack sim · media_spec·need_vram_gb 칸 전달", '"video", "pptx"' in mcp_t and '"3d", "sim"' in mcp_t
      and '"media_spec", "need_vram_gb"' in mcp_t)
for name, n in (() if os.environ.get("R5Q_QUICK") else (("test_r5p.py", 53),)):
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join(HERE, name)], capture_output=True, text=True, encoding="utf-8", timeout=12000,
                       env={k: v for k, v in os.environ.items() if k not in ("LEGALVAULT_LOCAL_HOME", "MULTIAI_SAVE_DIR", "MULTIAI_VAULT", "MULTIAI_MACHINE",
                                                                             "MULTIAI_DRAFT_DIR")})
    last = [ln for ln in p.stdout.splitlines() if ln.startswith("합계")]
    check(f"⑧ {name} {n}항 다시 PASS(격리 켬 · 안에서 r5o → … 사슬)",
          p.returncode == 0 and last and f"PASS {n}" in last[-1] and "FAIL 0" in last[-1],
          ((last or [p.stdout[-1500:]])[-1], [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")][:5]))

check("⑧ 회귀가 앱 폴더에 파일을 남기지 않음(render.py·sim.py 0)", not [f for f in ("render.py", "sim.py") if os.path.exists(os.path.join(ROOT, f))])
n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
