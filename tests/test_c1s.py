# -*- coding: utf-8 -*-
"""COUNCIL-1S 회귀 — 새PC = GPU 작업자(윈도 SSH · 부를 때만) · 격리 스위치 켬 · 가짜 SSH · 실호출 0.
실행: python -X utf8 -B tests/test_c1s.py   (Flask 있는 실행기 · settings.json 은 임시 파일로 격리 · 기기 이름은 가상 TOOL-PC·big-box)

항목: ①값 칸(newpc_policy·newpc_busy · hosts 칸 윈도 작업자) · 배치(도구 있음 = 서버 · SSH 0 / 도구 없음 + 새PC 빔 = 새PC · 도구 경로 /
      새PC 바쁨 yield·wait = 기다림 / 기다리다 비면 보냄 / 끝내 바쁨 = 실행 안 함 / use = 바빠도 씀 / 미리보기는 기다리지 않음)
      ②바쁨 판정(가짜 SSH 윈도) — GPU·작업 프로세스·호출 기기 표지·상태판·접속 실패 = 바쁨
      ③윈도 작업자 길 push → run → pull(산출물 돌아옴 · 실행 기기·소요 칸 · 허용 환경) · 보내기 실패 = 오류 문구
      ④Design 파이프라인 작업자(pipe · entry_<안>.* 만 당김) · _media_capture 원격 = 한 번에 1건 · design_remote 끔 = 5Q 그대로
      ⑤ATOM(linux) 길 무변 — REMOTE_PY 해시 · ssh_call 원격 줄 꼴 · atom_busy · 좌석 지시문 도구 경로(작업 기기)
      ⑥/api/placement ?newpc 미지정 = 묻지 않음 · SSH 0
      ⑦protocol.yaml 새 칸 = 내장 파서(mini_yaml)·PyYAML 동치 · hosts 칸 맵 아님 = 없음 · GPU 못 잼 = 바쁨
      ⑧작업자 코드 맞춤 — 빨리 감기만 · 바쁨·고친 파일·따로 만든 커밋·저장소에 없는 판이면 건드리지 않고 드러냄 · 끄면 SSH 0
"""
import hashlib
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
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "multi_ai_app.py")
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="c1s_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")   # 기기 settings.json 과 격리 — 가상 기기 명부(실제 기기 아님)
MARK = os.path.join(TMP, "mark_state.json")
with open(os.environ["MULTIAI_SETTINGS"], "w", encoding="utf-8") as _fh:
    json.dump({"protocol": {"r5q": {
        "placement": {"tool_host": "TOOL-PC", "big_host": "big-box",
                      "hosts": {"big-box": {"ssh": "user@big-box", "os": "linux", "arch": "aarch64", "mem_gb": 121, "unified": True},
                                "TOOL-PC": {"ssh": "user@tool-pc", "os": "windows", "arch": "amd64", "key_file": "",
                                            "python": "python", "multiai": "C:\\fake\\multiai"}}},
        "newpc_busy": {"proc_patterns": ["build_vec"], "caller_marks": {"bg": {"path": MARK, "fresh_min": 15, "label": "배경 색인"}},
                       "board": "_state/board.md", "board_line": "GPU 작업:"}}}}, _fh)
VAULT = os.path.join(TMP, "vault")
os.makedirs(os.path.join(VAULT, "_state", "ledger", "w"))
os.makedirs(os.path.join(VAULT, "Secretary", "_state"))
os.environ["MULTIAI_ISOLATE"] = "1"
os.environ["MULTIAI_ISO_LOG"] = os.path.join(TMP, "iso.log")
os.environ["MULTIAI_SAVE_DIR"] = os.path.join(TMP, "answers")
os.environ["MULTIAI_VAULT"] = VAULT
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
os.environ["MULTIAI_NO_CLI"] = "1"
os.environ["MULTIAI_NO_CLI_LOG"] = os.path.join(TMP, "nocli.log")
os.environ["MULTIAI_MACHINE"] = "TESTHOST-C1S"
for k in ("PPLX_BASE_URL", "PPLX_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "MULTIAI_BASE", "MULTIAI_BUDGET", "MULTIAI_SEAT_USAGE",
          "GEMINI_API_KEY", "GOOGLE_API_KEY", "MULTIAI_SSH"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("mai", APP)
m = importlib.util.module_from_spec(spec)
sys.argv = [APP]
spec.loader.exec_module(m)
CM, CE, CMED = m.CM, m.CE, m.CMED
m.MODEL_FAIL_PATH = os.path.join(TMP, "model_fail.json")
m.CONFIG_PATH = os.path.join(TMP, "config.json")
m.CFG.clear()
m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
m.vault_dir = lambda cfg=None: VAULT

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


TOOLS_ALL = {n: dict(ok=True, path=f"C:/fake/{n}") for n in CMED.TOOL_ORDER}
DOC_ALL = dict(tools=TOOLS_ALL, spec=dict(vram_gb_max=12))
DOC_NONE = dict(tools={n: dict(ok=(n in ("ffmpeg", "ffprobe"))) for n in CMED.TOOL_ORDER}, spec=dict(vram_gb_max=12))   # 서버 실측 꼴(ffmpeg 만)
IDLE = dict(busy=False, why="GPU 3%", util=3.0, reach=True, tools={"blender": r"C:\B\blender.exe", "ffmpeg": r"C:\F\ffmpeg.exe"})
BUSY = dict(busy=True, why="GPU 96% · 배경 색인(2분 전 갱신)", util=96.0, reach=True, tools={"blender": r"C:\B\blender.exe"})

# ═════════════════════════════════ ① 값 칸 · 배치 ═════════════════════════════════
pc = CMED.conf("placement")
hn = CMED.host_cfg("tool-pc")
check("① hosts 칸(settings.json) — 윈도 작업자(ssh·python·multiai · 이름 대소문자 무시) · 대형 메모리 칸 유지",
      hn.get("os") == "windows" and hn.get("ssh") == "user@tool-pc" and hn.get("python") and hn.get("multiai")
      and (pc.get("hosts") or {}).get("big-box", {}).get("ssh") == "user@big-box", hn)
np_, nb = CMED.conf("newpc_policy"), CMED.conf("newpc_busy")
check("① 값 칸 newpc_policy(yield · 기다림 상한 · design_remote 켬) · newpc_busy(30% · 표본 3 · bge-m3 허용 · 표지 · 상태판)",
      np_.get("policy") == "yield" and float(np_.get("wait_max_s")) > 0 and np_.get("design_remote") is True
      and float(nb.get("gpu_util_pct")) == 30 and nb.get("ollama_allow") == ["bge-m3"] and (nb.get("caller_marks") or {}).get("bg") and nb.get("board"), (np_, nb))
_py = rd(os.path.join(ROOT, "protocol.yaml"))
check("① protocol.yaml 에 기기 값 0(hosts·기기 이름·IP·개인 경로 — 기기 값은 settings.json)",
      not re.search(r"^\s+hosts:", _py, re.M) and not re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", _py) and "key_file:" not in _py
      and "TOOL-PC" not in _py and "big-box" not in _py, "")

calls = []
_real_nb = CMED.newpc_busy
CMED.newpc_busy = lambda *a, **k: calls.append(1) or dict(BUSY)
p1 = CMED.place("engineers", "media", 0, doc=DOC_ALL, job={})
check("① 도구 있음(서버) = 서버(local) · 새PC SSH 0", p1["where"] == "local" and not calls, (p1, calls))
p0 = CMED.place("research", "", job={})
check("① 기본형 = 부른 기기 · SSH 0", p0["where"] == "local" and not calls, p0)
CMED.newpc_busy = _real_nb

p2 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job={}, newpc_state=IDLE)
check("① 도구 없음 + 새PC 빔 = 새PC(remote) · 작업자 도구 경로 · 사유", p2["where"] == "remote" and p2["host"] == "TOOL-PC"
      and p2["tools"].get("blender") and "비어 있음" in p2["why"] and p2["ssh"] == "user@tool-pc", p2)
p3 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job={}, newpc_state=BUSY)
check("① 새PC 바쁨 · yield · 서버 도구 없음 = 기다림(실행 안 함) · 사유 meta(다른 계산)", p3["where"] == "wait" and "yield" in p3["why"]
      and "배경 색인" in p3["why"] and p3["busy"]["busy"], p3)
p4 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job=dict(features=dict(newpc_policy="use")), newpc_state=BUSY)
check("① features.newpc_policy=use = 바빠도 씀(remote · 사유에 use)", p4["where"] == "remote" and "use" in p4["why"], p4)
p5 = CMED.place("design", "pptx", 0, doc=DOC_NONE, job={}, newpc_state=IDLE)
check("① Design pptx · 서버 soffice 없음 = 새PC", p5["where"] == "remote" and p5["host"] == "TOOL-PC", p5)
p6 = CMED.place("engineers", "sim", 0, doc=DOC_NONE, job={})
check("① sim(python 만) = 서버", p6["where"] == "local", p6)

# 카드 둘 — 한 장이라도 비어 있으면 GPU 로는 바쁘지 않다 · 빈 메모리도 본다
_real_ssh = CMED.ssh_call
def _cards(c):
    CMED.ssh_call = lambda *a, **k: (0, json.dumps(dict(util=max(x[0] for x in c), cards=c, locks=[], procs=[], ollama=[])).encode(), "")
    st = CMED.newpc_busy("TOOL-PC", dict(ssh="user@tool-pc", os="windows"))
    return [m for m in st.get("marks", []) if m.startswith("GPU")], st
_a, _b = _cards([[4, 15000], [35, 9000]]), _cards([[35, 9000], [4, 15000]])
_c, _d = _cards([[35, 9000], [40, 15000]]), _cards([[2, 100], [35, 15000]])
check("① 카드 둘 — 한 장이 비면 GPU 사유 없음(0번·1번 어느 쪽이든)", not _a[0] and not _b[0] and _a[1]["util"] == 4 and _b[1]["util"] == 4, (_a, _b))
check("① 카드 둘 — 둘 다 바쁘거나 남은 카드의 빈 메모리가 모자라면 바쁨 · 사유에 카드별 값",
      _c[0] == ["GPU 카드 모두 바쁨(0번 35% 빈 9000MB · 1번 40% 빈 15000MB)"] and len(_d[0]) == 1, (_c, _d))
CMED.ssh_call = _real_ssh

# 실제 기다림 고리 — 처음 바쁨 → 다음 확인 때 빔 = 보냄(waited_s)
seq = [dict(BUSY), dict(IDLE)]
CMED.newpc_busy = lambda *a, **k: seq.pop(0) if seq else dict(IDLE)
_conf = CMED.conf
CMED.conf = lambda name: dict(_conf(name), wait_max_s=3, wait_step_s=1) if name == "newpc_policy" else _conf(name)
t0 = time.time()
p7 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job={})
check("① 기다림 — 바빴다가 비면 보냄(remote · waited_s · 사유)", p7["where"] == "remote" and p7.get("waited_s") is not None
      and "비어" in p7["why"] and time.time() - t0 < 10, p7)
CMED.newpc_busy = lambda *a, **k: dict(BUSY)
p8 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job={})
check("① 기다림 상한 넘도록 바쁨 = 실행 안 함(wait · 기다린 초)", p8["where"] == "wait" and "기다린 뒤에도 바쁨" in p8["why"], p8)
t0 = time.time()
p9 = CMED.place("engineers", "3d", 0, doc=DOC_NONE, job={}, wait=False)
check("① 미리보기(wait=False)는 기다리지 않음", p9["where"] == "wait" and time.time() - t0 < 2, p9)
CMED.conf = _conf
CMED.newpc_busy = _real_nb

# ═════════════════════════════════ ② 가짜 SSH(윈도 작업자) · 바쁨 판정 ═════════════════════════════════
FAKE_HOME = os.path.join(TMP, "fakehome")
os.makedirs(FAKE_HOME)
FAKE_SSH = os.path.join(TMP, "fake_ssh_win.py")
with open(FAKE_SSH, "w", encoding="utf-8") as fh:
    fh.write(textwrap.dedent(f"""
        import os, shlex, subprocess, sys
        a = sys.argv[1:]
        open({os.path.join(TMP, 'ssh_argv.log')!r}, "a", encoding="utf-8").write(repr(a[:6]) + "\\n")
        while a and a[0] in ("-o", "-i"):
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
HC = dict(CMED.host_cfg("TOOL-PC"), ssh="fake@newpc", key_file="", multiai=os.path.join(TMP, "fake_mai"))
nb0 = CMED.newpc_busy("TOOL-PC", dict(HC))
check("② 가짜 SSH 윈도 busy — 응답 읽음(reach) · GPU 칸 · 실행 기기", nb0.get("reach") is True and "util" in nb0, nb0)
nbd = CMED.newpc_busy("TOOL-PC", dict(HC, ssh="down@newpc"))
check("② 접속 실패 = 바쁨으로 봄(안전측 · reach 거짓)", nbd.get("busy") is True and nbd.get("reach") is False and "접속 실패" in nbd["why"], nbd)
nbn = CMED.newpc_busy("X", dict(HC, ssh=""))
check("② 접속 길 없음 = 바쁨", nbn.get("busy") is True and nbn.get("reach") is False, nbn)

dummy = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(40)", "build_vec_c1s_dummy"])
try:
    time.sleep(1)
    nbp = CMED.newpc_busy("TOOL-PC", dict(HC))
finally:
    dummy.kill()
check("② 작업 프로세스(settings.json proc_patterns · 색인 빌더 꼴 build_vec) = 바쁨 · 사유", nbp.get("busy") is True and any("build_vec" in x for x in nbp.get("procs") or []), nbp)

mark = MARK
open(mark, "w").write("{}")
CMED.conf = lambda name: dict(_conf(name), proc_patterns=[], gpu_util_pct=101, board="") if name == "newpc_busy" else _conf(name)   # 표지는 settings.json 칸 그대로
nbm = CMED.newpc_busy("TOOL-PC", dict(HC))
os.utime(mark, (time.time() - 3600, time.time() - 3600))
nbm2 = CMED.newpc_busy("TOOL-PC", dict(HC))
check("② 호출 기기 표지 파일(settings.json caller_marks 맵) 15분 안 갱신 = 바쁨 · 오래되면 바쁨 아님", nbm.get("busy") and "배경 색인" in nbm["why"] and not nbm2.get("busy"), (nbm, nbm2))
bd = os.path.join(VAULT, "_state")
os.makedirs(bd, exist_ok=True)
open(os.path.join(bd, "board.md"), "w", encoding="utf-8").write("# 상태판\n- GPU 작업: 실험 w03 생성 · CPU 작업: 없음\n")
CMED.conf = lambda name: dict(_conf(name), caller_marks={}, proc_patterns=[], gpu_util_pct=101) if name == "newpc_busy" else _conf(name)
nbb = CMED.newpc_busy("TOOL-PC", dict(HC))
open(os.path.join(bd, "board.md"), "w", encoding="utf-8").write("# 상태판\n- GPU 작업: 없음 · CPU 작업: 없음\n")
nbb2 = CMED.newpc_busy("TOOL-PC", dict(HC))
check("② 상태판 「GPU 작업: <일>」 = 바쁨 · 「없음」 = 바쁨 아님",
      nbb.get("busy") and "상태판" in nbb["why"] and not nbb2.get("busy"), (nbb, nbb2))
CMED.conf = _conf

# 회차 잠금 — GPU 를 쓰지 않는 일도 바쁨(작업자 기기의 살아 있는 잠금만)
import datetime as _dt
import socket as _sk
ld = os.path.join(TMP, "locks")
os.makedirs(ld)


def _lock(name, pid, age_min=0, host=None, task=None):
    hb = (_dt.datetime.now() - _dt.timedelta(minutes=age_min)).isoformat(timespec="seconds")
    with open(os.path.join(ld, name + ".json"), "w", encoding="utf-8") as fh:
        json.dump(dict(host=host or _sk.gethostname(), pid=pid, heartbeat=hb, task=task or name), fh)


def _busy_locks(**kw):
    CMED.conf = lambda name: dict(_conf(name), caller_marks={}, proc_patterns=[], gpu_util_pct=101, board="",
                                  round_lock_dirs=kw.get("dirs", [ld]), round_lock_skip=kw.get("skip", [])) if name == "newpc_busy" else _conf(name)
    try:
        return CMED.newpc_busy("TOOL-PC", dict(HC))
    finally:
        CMED.conf = _conf


dead = subprocess.Popen([sys.executable, "-c", "pass"])
dead.wait()
def _no_lock(st):                       # GPU 를 못 재는 기기(리눅스)에서도 잠금 판정만 잰다
    return st.get("locks") == [] and "회차 잠금" not in st["why"]


nl0 = _busy_locks()
check("② 회차 잠금 폴더가 비어 있으면 잠금 사유 없음", _no_lock(nl0), nl0)
_lock("OLD", dead.pid, age_min=90)
_lock("ELSE", os.getpid(), host="other-pc")
nl1 = _busy_locks()
check("② 끝난 프로세스의 오래된 잠금 · 다른 기기 잠금 = 세지 않음", _no_lock(nl1), nl1)
_lock("RUN-PID", os.getpid(), age_min=90)
_lock("RUN-BEAT", None, age_min=1)
nl2 = _busy_locks()
check("② 살아 있는 pid · 새 heartbeat 잠금 = 바쁨(GPU 를 쓰지 않아도)",
      nl2.get("busy") and sorted(nl2.get("locks") or []) == ["RUN-BEAT", "RUN-PID"] and "회차 잠금" in nl2["why"], nl2)
nl3 = _busy_locks(skip=["^RUN-"])
check("② round_lock_skip 에 맞는 작업은 세지 않음", _no_lock(nl3), nl3)
nl4 = _busy_locks(dirs=[os.path.join(TMP, "no-such-locks")])
check("② 잠금 폴더를 못 열면 바쁨으로 봄", nl4.get("busy") and "못 엶" in nl4["why"], nl4)

# ═════════════════════════════════ ③ 윈도 작업자 길 push → run → pull ═════════════════════════════════
_hc = CMED.host_cfg
CMED.host_cfg = lambda name: dict(HC) if str(name).upper() == "TOOL-PC" else _hc(name)
wsrc = os.path.join(TMP, "unit_src")
os.makedirs(wsrc)
open(os.path.join(wsrc, "job.py"), "w", encoding="utf-8").write(
    "import os\nopen('out.txt','w').write('made-on-worker')\nprint('total = 3')\nprint('home=' + os.environ.get('USERPROFILE',''))\n"
    "print('cred=' + str(any(k.endswith('API_KEY') for k in os.environ)))\n")
os.environ["FAKE_C1S_API_KEY"] = "x"
W = dict(where="remote", host="TOOL-PC", ssh="fake@newpc", why="도구형 — 이 기기에 blender 없음 → TOOL-PC",
         checked_at=time.time() + 3600, policy="yield")        # 방금 판정한 꼴(보내기 직전 재판정 생략) — 재판정은 ③-2 에서 따로
ru = CMED.run_unit(dict(cwd=wsrc, cmd=f'"{sys.executable}" job.py', timeout=60, run_id="c1s", label="u1"), W)
os.environ.pop("FAKE_C1S_API_KEY", None)
check("③ 윈도 작업자 push → run → pull — 산출물이 run 사본으로 · 실행 기기 · 소요 · rc 0",
      ru.get("ran") and ru.get("rc") == 0 and rd(os.path.join(wsrc, "out.txt")) == "made-on-worker" and ru.get("worker") == "TOOL-PC"
      and ru.get("worker_where") == "remote" and "total = 3" in ru.get("out", "") and ru.get("sec_total") is not None and ru.get("pulled", 0) >= 2,
      {k: ru.get(k) for k in ("ran", "rc", "tail", "worker", "pulled", "sec_total")})
check("③ 작업자 실행 = 허용 환경(가짜 홈 · 인증값 0) · 작업자 폴더 안", "council_worker" in ru.get("out", "") and "cred=False" in ru.get("out", ""),
      ru.get("out", "")[-400:])
# ③-2 보내기 직전 재판정(F1) — 배치 판정이 오래됐고 지금 바쁨 = 보내지 않음 · 지금 빔 = 보냄 · 한 번에 1건
CMED.conf = lambda name: dict(_conf(name), wait_max_s=0) if name == "newpc_policy" else _conf(name)
CMED.newpc_busy = lambda *a, **k: dict(BUSY)
rr = CMED.run_unit(dict(cwd=wsrc, cmd=f'"{sys.executable}" job.py', timeout=60, run_id="c1s", label="r1"), dict(W, checked_at=0))
check("③ 보내기 직전 재판정 — 배치 뒤 새PC 가 바빠지면 보내지 않음(ran 거짓 · 바쁨 사유)", rr.get("ran") is False and "바쁨" in rr.get("tail", "")
      and rr.get("worker_where") == "wait", rr)
CMED.newpc_busy = lambda *a, **k: dict(IDLE)
rr2 = CMED.run_unit(dict(cwd=wsrc, cmd=f'"{sys.executable}" job.py', timeout=60, run_id="c1s", label="r2"), dict(W, checked_at=0))
check("③ 보내기 직전 재판정 — 지금 비어 있으면 보냄(rc 0)", rr2.get("ran") and rr2.get("rc") == 0, {k: rr2.get(k) for k in ("ran", "rc", "tail")})
CMED.newpc_busy = _real_nb
CMED.conf = _conf
live2, peak2 = [0], [0]
_ruw = CMED._run_unit_win


def _slow(*a, **k):
    live2[0] += 1
    peak2[0] = max(peak2[0], live2[0])
    time.sleep(0.3)
    live2[0] -= 1
    return dict(ran=True, rc=0)


CMED._run_unit_win = _slow
ths = [threading.Thread(target=CMED.run_unit, args=(dict(cwd=wsrc, cmd="x", timeout=5, run_id="c1s", label=f"s{i}"), W)) for i in range(3)]
[t.start() for t in ths]
[t.join() for t in ths]
CMED._run_unit_win = _ruw
check("③ 작업자 쪽 실행 = 한 번에 1건(좌석 3개 동시 → 최대 1)", peak2[0] == 1, peak2)
ru2 = CMED.run_unit(dict(cwd=wsrc, cmd="x", timeout=5, run_id="c1s", label="u2"), dict(W, ssh="down@newpc"))
check("③ SSH 실패 = 오류 문구(작업자 보내기 실패) · 실행 안 됨", ru2.get("ran") is False and "작업자 보내기 실패" in ru2.get("tail", ""), ru2)
ru3 = CMED.run_unit(dict(cwd=wsrc, cmd="x", timeout=5), dict(where="wait", host="TOOL-PC", why="새PC 바쁨 — 기다림"))
check("③ wait = 실행 0 · 사유 줄", ru3.get("ran") is False and "바쁨" in ru3.get("tail", ""), ru3)
argv_log = rd(os.path.join(TMP, "ssh_argv.log"))
check("③ 원격 줄 = \"<python>\" -B -X utf8 -c … verb b64(cmd 따옴표 · shlex 아님 · 작업자 __pycache__ 0)", "-B -X utf8" in argv_log and "fake@newpc" in argv_log, argv_log[-300:])

# ═════════════════════════════════ ④ Design 파이프라인 작업자 ═════════════════════════════════
fm = HC["multiai"]
os.makedirs(fm)
open(os.path.join(fm, "council_media.py"), "w", encoding="utf-8").write(textwrap.dedent("""
    import os, json
    def _mk(e, gd, L, ext):
        open(os.path.join(gd, f"entry_{L}.{ext}"), "w").write("x")
        open(os.path.join(gd, f"entry_{L}_strip.png"), "w").write("png")
        open(os.path.join(gd, "not_pulled.tmp"), "w").write("tmp")
        return dict(file=f"entry_{L}.{ext}", png=f"entry_{L}_strip.png", mok=True, mdefects=[], mcheck="통과", sec=1.0,
                    seen_local=os.environ.get("MULTIAI_LOCAL_HOME", "") + "|" + os.environ.get("MULTIAI_SETTINGS", ""), code_len=len(e.get("code", "")))
    def video_pipeline(e, gd, L, job=None):
        return _mk(e, gd, L, "mp4")
    def pptx_pipeline(e, gd, L, job=None):
        return _mk(e, gd, L, "pptx")
"""))
gd = os.path.join(TMP, "gallery")
os.makedirs(gd)
rp = CMED.remote_pipeline("pptx", dict(code="print(1)", script=""), gd, "B", dict(id="j1"), W)
check("④ Design pptx 작업자(pipe) — 결과 dict · entry_<안>.* 만 당김 · 작업자 로컬 자리 = 작업자 폴더 안",
      rp.get("mok") and os.path.isfile(os.path.join(gd, "entry_B.pptx")) and os.path.isfile(os.path.join(gd, "entry_B_strip.png"))
      and not os.path.exists(os.path.join(gd, "not_pulled.tmp")) and "council_worker" in str(rp.get("seen_local"))
      and rp.get("worker") == "TOOL-PC" and rp.get("code_len") == 8, rp)
rpd = CMED.remote_pipeline("video", dict(code="x"), gd, "C", dict(id="j1"), dict(W, ssh="down@newpc"))
check("④ Design 작업자 SSH 실패 = 오류 · mok 거짓", rpd.get("mok") is False and "보내기 실패" in rpd.get("err", ""), rpd)
_sc = CMED.ssh_call
CMED.ssh_call = lambda tgt, verb, *a, **k: ((255, b"", "pull 끊김") if verb == "pull" else _sc(tgt, verb, *a, **k))
rpp = CMED.remote_pipeline("pptx", dict(code="print(1)", script=""), os.path.join(TMP, "gallery2"), "D", dict(id="j1"), W)
CMED.ssh_call = _sc
check("④ 당겨오기 실패 = 통과로 세지 않음(원격 mok 참이어도 mok 거짓 · 사유)", rpp.get("mok") is False and "당겨오기 실패" in (rpp.get("err") or ""), rpp)
check("④ design_remote_ok — 윈도 작업자 = 참 · ATOM = 거짓", CMED.design_remote_ok(W) and not CMED.design_remote_ok(dict(host="big-box")), "")
CMED.conf = lambda name: dict(_conf(name), design_remote=False) if name == "newpc_policy" else _conf(name)
calls3 = []
CMED.newpc_busy = lambda *a, **k: calls3.append(1) or dict(BUSY)
pdr = CMED.place("design", "video", 0, doc=DOC_NONE, job={})
CMED.newpc_busy = _real_nb
check("④ design_remote 끔 = 5Q 그대로(부른 기기에서만 · 바쁨 SSH·기다림 0)", not CMED.design_remote_ok(W) and not calls3
      and pdr["where"] == "remote" and "busy" not in pdr, (pdr, calls3))
CMED.conf = _conf
live, peak = [0], [0]
_rp = CMED.remote_pipeline


def _fake_rp(form, e, d, L, j, where):
    live[0] += 1
    peak[0] = max(peak[0], live[0])
    time.sleep(0.3)
    live[0] -= 1
    return dict(mok=True, sec=0.3, worker="TOOL-PC")


CMED.remote_pipeline = _fake_rp
cap = CE._media_capture([dict(letter=L, code="c", src="") for L in "ABC"], gd, "video", dict(id="j2"), W)
CMED.remote_pipeline = _rp
check("④ _media_capture 원격 = 작업자 파이프라인 · 한 번에 1건 · sec → sec_render", peak[0] == 1 and all(cap[L].get("mok") for L in "ABC")
      and cap["A"].get("sec_render") == 0.3, (peak, cap))
cap2 = CE._media_capture([dict(letter="A", code="c", src="")], gd, "video", dict(id="j3"), dict(where="wait", why="새PC 바쁨"))
check("④ _media_capture wait = 오류(사유) · 렌더 0", "바쁨" in (cap2["A"].get("err") or ""), cap2)
CMED.host_cfg = _hc

# ═════════════════════════════════ ⑤ ATOM 길 무변 ═════════════════════════════════
H_REMOTE_PY = hashlib.sha256(CMED.REMOTE_PY.encode("utf-8")).hexdigest()[:16]
check("⑤ ATOM 작업자 코드(REMOTE_PY) 5Q 와 바이트 같음", H_REMOTE_PY == "ab77fe9b192243ab", H_REMOTE_PY)
got = []
_sr = subprocess.run
CMED.subprocess.run = lambda cmd, **kw: got.append(cmd) or subprocess.CompletedProcess(cmd, 0, b'{"util":"1","mem":"1","apps":""}\n', b"")
ab = CMED.atom_busy()
CMED.subprocess.run = _sr
c0 = got[0] if got else []
check("⑤ ATOM busy — 원격 줄 = python3 -c …(shlex) · -i 없음 · 대상 user@big-box · 판정 그대로",
      c0 and c0[-2] == "user@big-box" and c0[-1].startswith("python3 -c ") and "-i" not in c0 and ab.get("reach") and not ab.get("busy"), (c0[:6], ab))
pa = CMED.place("engineers", "3d", 64, atom_state=dict(busy=True, why="GPU 96%"), doc=DOC_ALL, job={})
check("⑤ 대형 메모리 · ATOM 바쁨 yield = 이 기기로 낮춤(5Q 그대로)", pa["where"] == "local" and pa.get("downgraded"), pa)
ws = os.path.join(TMP, "ws")
os.makedirs(ws)
open(os.path.join(ws, "a.py"), "w").write("print(1)\n")
info = dict(pack="3d", verify_cmd_used="python render.py", media_spec=dict(sec=3, width=320, audio=False),
            placement=dict(where="remote", host="TOOL-PC", tools={"blender": r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
                                                                      "ffmpeg": r"C:\F\ffmpeg.exe", "ffprobe": r"C:\F\ffprobe.exe"}))
job = dict(question="렌더", kind="engineers")
try:
    ip = CE.impl_prompt(job, "claude", ws, info, True)
except Exception as e:
    ip = f"예외 {type(e).__name__}: {e}"
check("⑤ 좌석 지시문 — 작업자에서 돌면 작업 기기 도구 경로(새PC blender)", "작업 기기 TOOL-PC" in ip and "Blender 5.3" in ip, ip[:600])
info2 = dict(info, placement=dict(where="local"))
try:
    ip2 = CE.impl_prompt(job, "claude", ws, info2, True)
except Exception as e:
    ip2 = f"예외 {e}"
check("⑤ 좌석 지시문 — 서버에서 돌면 종전대로 「이 기기 실측」", "[도구 — 이 기기 실측]" in ip2, ip2[:300])
info3 = dict(info, placement=dict(where="remote", host="big-box", ssh="user@big-box", why="대형 메모리 — ATOM 분담"))
ip3 = CE.impl_prompt(job, "claude", ws, info3, True)
check("⑤ 좌석 지시문 — ATOM 배치(tools 칸 없음)는 5Q 문구 그대로(「이 기기 실측」)", "[도구 — 이 기기 실측]" in ip3 and "big-box" not in ip3, ip3[:300])

# ═════════════════════════════════ ⑥ /api/placement ═════════════════════════════════
calls2 = []
CMED.newpc_busy = lambda *a, **k: calls2.append(1) or dict(IDLE)
client = m.app.test_client()
r1 = client.get("/api/placement?kind=engineers&need=3d").get_json()
r0 = client.get("/api/placement?kind=engineers&need=3d&newpc=0").get_json()
check("⑥ /api/placement ?newpc=0 = 묻지 않음(SSH 0 · Codex C15)", not calls2 and "묻지 않음" in r0["newpc"]["why"], (calls2, r0.get("newpc")))
r2 = client.get("/api/placement?kind=engineers&need=3d&newpc=1").get_json()
CMED.newpc_busy = _real_nb
check("⑥ /api/placement — ?newpc 없음 = 묻지 않음(SSH 0) · ?newpc=1 = 1회 물음 · 정책 칸", "묻지 않음" in r1["newpc"]["why"]
      and len(calls2) == 1 and r2["newpc"]["busy"] is False and r2.get("newpc_policy", {}).get("policy") == "yield", (r1, r2, calls2))

# ═════════════════════════════════ ⑦ 내장 파서(PyYAML 없는 실행기) · 못 재면 바쁨 ═════════════════════════════════
mini = CM.mini_yaml(rd(os.path.join(ROOT, "protocol.yaml"))).get("r5q") or {}
try:
    import yaml
    full = (yaml.safe_load(rd(os.path.join(ROOT, "protocol.yaml"))) or {}).get("r5q") or {}
    check("⑦ protocol.yaml r5q 새 칸 — 내장 파서 = PyYAML(newpc_policy · newpc_busy · placement)",
          all(mini.get(k) == full.get(k) for k in ("newpc_policy", "newpc_busy", "placement")), (mini.get("newpc_busy"), full.get("newpc_busy")))
except ImportError:
    skip("⑦ 내장 파서 = PyYAML", "PyYAML 없음 — 아래 내장 파서 단독 검사만")
hm = (CMED.conf("placement").get("hosts") or {})
check("⑦ 기기 명부는 settings.json(JSON 맵)에서 — hosts·caller_marks 가 맵(내장 파서 무관)", isinstance(hm.get("big-box"), dict)
      and isinstance(hm.get("TOOL-PC"), dict) and isinstance((CMED.conf("newpc_busy").get("caller_marks") or {}).get("bg"), dict), hm)
CMED.conf = lambda name: dict(_conf(name), hosts=dict(_conf(name)["hosts"], BAD="문자열")) if name == "placement" else _conf(name)
check("⑦ hosts 칸이 맵이 아니면 없음으로(예외 0 · 안전측)", CMED.host_cfg("BAD") == {}, CMED.host_cfg("BAD"))
CMED.conf = _conf
_sc = CMED.ssh_call
CMED.ssh_call = lambda *a, **k: (0, b'{"util": null, "procs": [], "ollama": [], "tools": {}}\n', "")
CMED.conf = lambda name: dict(_conf(name), caller_marks={}, board="") if name == "newpc_busy" else _conf(name)
nbu = CMED.newpc_busy("TOOL-PC", dict(HC))
CMED.conf = _conf
CMED.ssh_call = _sc
check("⑦ GPU 를 못 재면(nvidia-smi 실패) 바쁨으로 봄(배경 색인 gpu_guard 와 같음)", nbu.get("busy") and "못 잼" in nbu["why"], nbu)
CMED.ssh_call = lambda *a, **k: (1, b'{"util": 2, "procs": [], "ollama": [], "tools": {}}\n', "원격 실패")
CMED.conf = lambda name: dict(_conf(name), caller_marks={}, board="") if name == "newpc_busy" else _conf(name)
nbr = CMED.newpc_busy("TOOL-PC", dict(HC))
CMED.conf = _conf
CMED.ssh_call = _sc
check("⑦ SSH rc≠0 이면 응답 JSON 이 비어 보여도 바쁨(Codex C9)", nbr.get("busy") and nbr.get("reach") is False, nbr)

# ═════════════════════════════════ ⑧ 작업자 코드 맞춤(진짜 git · 가짜 SSH · 앱 안 띄움) ═════════════════════════════════
def _git(d, *a):
    r = subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"] + list(a),
                       capture_output=True, text=True)
    return r.stdout.strip()


def _commit(d, txt):
    with open(os.path.join(d, "code.txt"), "w") as fh:
        fh.write(txt)
    _git(d, "add", "code.txt")
    _git(d, "commit", "-qm", txt)
    return _git(d, "rev-parse", "HEAD")


GO, GS, GW = (os.path.join(TMP, x) for x in ("g_origin", "g_server", "g_worker"))
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", GO])
subprocess.run(["git", "init", "-q", "-b", "main", GS])
_git(GS, "remote", "add", "origin", GO)
v1 = _commit(GS, "v1")
_git(GS, "push", "-q", "origin", "main")
subprocess.run(["git", "clone", "-q", GO, GW])
v2 = _commit(GS, "v2")
_git(GS, "push", "-q", "origin", "main")
HG = dict(HC, multiai=GW)
_ch, _nb8, _hc8 = CMED.code_head, CMED.newpc_busy, CMED.host_cfg
CMED.code_head = lambda: _git(GS, "rev-parse", "HEAD")
wh = lambda: _git(GW, "rev-parse", "HEAD")
s1 = CMED.worker_sync("TOOL-PC", HG, pull=False)
check("⑧ 작업자 바쁨 = 대조만(당기지 않음) · 판 다름이 드러남", not s1["ok"] and s1["state"] == "busy" and wh() == v1 and v2[:7] in s1["line"] and v1[:7] in s1["line"], s1)
lc = m.launch_check()
check("⑧ 앱 하단 상태줄 · /api/placement 에 어긋남 표시", lc and any(not x["ok"] and "작업자 코드가 이 기기와 다름" in x["text"] for x in lc["lines"])
      and m.app.test_client().get("/api/placement").get_json()["code_sync"]["state"] == "busy", lc)
with open(os.path.join(GW, "code.txt"), "w") as fh:
    fh.write("local edit")
s2 = CMED.worker_sync("TOOL-PC", HG)
check("⑧ 작업자에 고친 파일 = 덮어쓰지 않음 · 사유", s2["state"] == "local_changes" and wh() == v1 and rd(os.path.join(GW, "code.txt")) == "local edit", s2)
_git(GW, "checkout", "-q", "--", "code.txt")
with open(os.path.join(GW, "settings.json"), "w") as fh:
    fh.write("mine")
CMED.host_cfg = lambda name: dict(HG) if str(name).upper() == "TOOL-PC" else _hc8(name)
CMED.newpc_busy = lambda *a, **k: dict(BUSY)
s3 = CMED.sync_worker_now()
check("⑧ 앱 켤 때 — 작업자가 바쁘면 맞추지 않음", s3["state"] == "busy" and wh() == v1, s3)
CMED.newpc_busy = lambda *a, **k: dict(IDLE)
s4 = CMED.sync_worker_now()
check("⑧ 앱 켤 때 — 비어 있으면 이 기기의 커밋으로 빨리 감기 · 추적 안 되는 설정 파일 그대로", s4["ok"] and s4["state"] == "updated" and wh() == v2
      and s4["was"] == v1 and rd(os.path.join(GW, "settings.json")) == "mine", s4)
check("⑧ 다시 물으면 같은 판", CMED.worker_sync("TOOL-PC", HG)["state"] == "same", CMED.sync_state())
_git(GW, "reset", "-q", "--hard", v1)
CMED._SYNC.clear()
_log8, _busy8, _n8 = [], [dict(BUSY), dict(BUSY), dict(IDLE)], []


class _Stop(Exception):
    pass


def _wait8(sec):
    _n8.append((sec, len(rd(os.path.join(TMP, "ssh_argv.log")))))
    if len(_n8) == 5:
        raise _Stop


CMED.newpc_busy = lambda *a, **k: _busy8.pop(0)
try:
    CMED.keep_worker_synced(_log8.append, wait=_wait8)
except _Stop:
    pass
CMED.newpc_busy = lambda *a, **k: dict(IDLE)
check("⑧ 주기 확인 — 바쁘면 기다렸다가 비는 대로 맞춤 · 같은 사유는 한 번만 적음", wh() == v2 and len(_log8) == 2 and _log8[0].startswith("[주의]")
      and "최신으로 맞춤" in _log8[1] and _n8[0][0] == 1800, (_log8, _n8))
check("⑧ 주기 확인 — 이미 같은 판이면 SSH 0", _n8[2][1] == _n8[3][1] == _n8[4][1] and _n8[1][1] < _n8[2][1], _n8)
v3 = _commit(GS, "v3")
s5 = CMED.worker_sync("TOOL-PC", HG)
check("⑧ 이 기기의 판이 공개 저장소에 없으면 맞추지 않고 드러냄", s5["state"] == "not_published" and wh() == v2, s5)
_git(GS, "push", "-q", "origin", "main")
_seen = []
_rp8 = CMED._remote_pipeline
CMED._remote_pipeline = lambda *a, **k: _seen.append(wh()) or dict(mok=True, mdefects=[])
r6 = CMED.remote_pipeline("pptx", dict(code="x"), gd, "S", dict(id="j8"), dict(W, busy=dict(IDLE)))
CMED._remote_pipeline = _rp8
check("⑧ 일을 보내기 직전에 맞춘 뒤 보냄 · 심사에 가는 결함 줄은 그대로", _seen == [v3] and r6["code_sync"]["state"] == "updated" and r6["mdefects"] == [], (r6, _seen))
_git(GW, "commit", "-q", "--allow-empty", "-m", "worker only")
v4 = _commit(GS, "v4")
_git(GS, "push", "-q", "origin", "main")
s7 = CMED.worker_sync("TOOL-PC", HG)
check("⑧ 작업자에 따로 만든 커밋 = 건드리지 않음", s7["state"] == "not_behind" and wh() not in (v3, v4), s7)
s8 = CMED.worker_sync("TOOL-PC", dict(HG, ssh="down@newpc"))
check("⑧ 접속 실패 = 드러냄(예외 0)", s8["state"] == "unreachable" and not s8["ok"], s8)
_n = len(rd(os.path.join(TMP, "ssh_argv.log")))
CMED.conf = lambda name: dict(_conf(name), code_sync=False) if name == "newpc_policy" else _conf(name)
off = CMED.worker_sync("TOOL-PC", HG)
CMED.conf = _conf
CMED.conf = lambda name: dict(_conf(name), code_sync=False) if name == "newpc_policy" else _conf(name)
CMED.keep_worker_synced(_log8.append, wait=_wait8)          # 꺼져 있으면 기다리지 않고 끝난다
CMED.conf = _conf
check("⑧ code_sync 끔 · linux 작업자 = SSH 0 · 주기 확인도 끝남", off is None and len(_n8) == 5 and CMED.worker_sync("big-box", dict(HG, os="linux")) is None
      and len(rd(os.path.join(TMP, "ssh_argv.log"))) == _n, off)
CMED.code_head, CMED.newpc_busy, CMED.host_cfg = _ch, _nb8, _hc8

del os.environ["MULTIAI_SSH"]
shutil.rmtree(TMP, ignore_errors=True)
n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
sys.exit(0 if n_ok == len(RES) else 1)
