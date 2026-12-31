# -*- coding: utf-8 -*-
"""council_media.py — AI 합의부 회차 5Q: 미디어 도구 점검 · 작업 기기 배치(작업자 길) · 산출물 기계 점검 ·
Design 영상·PPT 출품 · 영상 길(브리프→대본→음성→장면→자막→렌더) · 레시피 원장(진화).

한 모듈 = 한 기능 묶음(설계 원칙 3): 좌석 호출·마감은 옛 함수(council_eng.seat · 앱 _finish)를 그대로 거친다.
kind 가 engineers(pack media·3d·sim)·design(form video·pptx) 이 아니면 이 모듈은 불리지 않는다 — 지금과 바이트 같은 동작.

★안전(지시서 5Q 절대 금지):
  · 렌더·실행은 Drive 밖 격리 사본에서만(council_eng.clean_env — 허용 목록 환경 · 가짜 홈 · 인증값 0) · 시간 상한 · 크기 상한.
  · 다른 기기 작업자(SSH)는 단추를 누를 때만 접속(상주 폴러 없음) · 원격에는 별도 폴더(`~/council_worker/<run>`)만 쓴다.
  · AI TOP ATOM(GB10)은 법학AI학습 실험이 앞선다 — 값 칸 r5q.atom_policy = yield(기본): 바쁘면 새PC 로 낮추거나 기다림 표시.
  · 레시피 원장은 덧붙이기만 · 좌석을 빼거나 사람 결정을 대신하지 않는다(읽어서 지시문에 참고로 붙일 뿐 · 값 칸 끔 = 바이트 같음).
"""
import base64
import datetime
import glob
import hashlib
import html
import io
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))


def _cm():
    import council_modes
    return council_modes


def _ce():
    import council_eng
    return council_eng


# ================================================================== 값 칸(protocol.yaml r5q — 없으면 내장 기본)
R5Q_DEFAULT = {
    "codex_win_sandbox": "auto",         # 회차 5Q — auto | config | unelevated(multi_ai_app.ask_codex 가 읽는다)
    "placement": {                       # STEP 5 — 작업 기기 배치
        "enabled": True,
        "tool_host": "",                 # 도구형(렌더·인코딩·받아쓰기·시뮬) 기본 작업자 기기 이름 — 빈 값 = 부른 기기
        "big_host": "",                  # 대형 메모리(이 기기 VRAM 을 넘는 모델·장면) 분담 기기 이름 — 빈 값 = 없음
        "hosts": {},                     # 기기 이름 → {"ssh": "user@host", "os": ..., "arch": ..., "mem_gb": ...} — 다른 기기로
                                         #   보낼 때의 접속 길(SSH · 단추 누를 때만). 기기별 값은 settings.json 의 protocol.r5q.placement
        "vram_gb_fallback": 16,          # media_doctor 가 없을 때 쓰는 GPU 한 장 VRAM(GB)
    },
    "atom_policy": "yield",              # yield(바쁘면 새PC 로 낮춤) · wait(기다림 표시) · use(바빠도 씀 — 사용자 결정 칸)
    "atom_busy": {"gpu_util_pct": 30, "ssh_timeout": 20},
    # COUNCIL-1S(2026-12-20) — 윈도 작업자(새PC · hosts 칸 os=windows) 바쁨 · 정책. ATOM(linux) 길은 이 칸을 읽지 않는다.
    "newpc_policy": {"policy": "yield",  # yield(서버에 도구 있으면 서버로 낮춤 · 없으면 기다림) · wait(기다림) · use(바빠도 씀)
                     "wait_max_s": 600, "wait_step_s": 60, "recheck_s": 60, "design_remote": True,
                     "code_sync": True},   # 작업자의 합의부 코드를 이 기기와 같은 판으로(빨리 감기만 · 끄면 묻지도 않음)
    "newpc_busy": {"gpu_util_pct": 30, "samples": 3, "ssh_timeout": 20,
                   "proc_patterns": [], "ollama_allow": ["bge-m3"], "caller_marks": {},
                   "board": "", "board_line": "GPU 작업:", "board_fresh_min": 60,
                   "round_lock_dirs": [], "round_lock_fresh_min": 10, "round_lock_skip": []},
    "recipe_memory": {"enabled": {"default": False}, "top": 3, "recent_edits": 3},   # STEP 6-2 — 기본 끔(측정 뒤)
    "video_sync": {"enabled": {"default": False},   # 회차 5U — 장면·자막·소리를 실제 말한 때에 맞춤(council_sync.py) · 기본 끔
                   "chars_per_sec": 4.0, "tail": 0.3, "fade": 0.3, "max_rate_pct": 10, "late_ms": 200, "gap_db": -35, "gap_min": 0.25},
    "style_rules": {"enabled": {"default": False}, "file": "style_rules_v1.json"},   # 회차 5U — 스타일 규칙 파일(council_style.py) · 기본 끔
    "render_timeout": 600,               # 렌더 1건 시간 상한(초) · 예산 10분
    "max_mb": 500,                       # 산출물 1건 크기 상한
    "media_check": {"blank_max": 0.5, "dur_tol": 0.6, "preview_px": 480},
    "video": {"sec": 10, "size": 1080, "voice": "ko-KR-SunHiNeural", "whisper_model": "base", "fps": 30},
    "pptx": {"pages": 5, "page_px": 960},
}
R5Q_FEATURES = ("recipe_memory", "placement", "video_sync", "style_rules")      # 호출자 features 로 이번 질의만 덮는 5Q 칸
TOOL_PACKS = ("media", "3d", "sim")                # Engineers 도구형 팩
TOOL_FORMS = ("video", "pptx")                     # Design 도구형 꼴
NEEDS = {"media": ["ffmpeg"], "3d": ["blender", "ffmpeg"], "sim": ["python"],
         "video": ["ffmpeg", "playwright", "edge_tts", "whisper"], "pptx": ["soffice", "python_pptx"],
         "studio": ["comfyui", "ffmpeg"]}               # Design 팀 제작(council_studio) — ComfyUI 자리는 값 칸 studio.comfy.root


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes", "on", "켬", "참") if not isinstance(v, bool) else v


def conf(name):
    try:
        blk = (_cm().load_protocol().get("r5q") or {}).get(name)
    except Exception:
        blk = None
    base = json.loads(json.dumps(R5Q_DEFAULT.get(name))) if isinstance(R5Q_DEFAULT.get(name), (dict, list)) else R5Q_DEFAULT.get(name)
    if isinstance(blk, dict) and isinstance(base, dict):
        for k, v in blk.items():
            base[k] = dict(base[k], **v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
        return base
    return base if blk is None else blk


def on(job, name):
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    c = conf(name)
    en = c.get("enabled") if isinstance(c, dict) else c
    if isinstance(en, dict):
        return _truthy(en.get((job or {}).get("kind") or (job or {}).get("kind_used") or "", en.get("default", False)))
    return _truthy(en)


def host():
    return _cm().run_host().strip().upper()


# ================================================================== STEP 2 — 도구 찾기 · 기기 사양 · 점검
def _which_any(names, extra=()):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for pat in extra:
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    return ""


def find_tool(name):
    la = os.environ.get("LOCALAPPDATA") or ""
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    if name == "comfyui":
        import council_studio
        p = os.path.join(str(council_studio.conf()["comfy"].get("root") or ""), "main.py")
        return p if os.path.isabs(p) and os.path.isfile(p) else ""
    if name == "ffmpeg":
        return _which_any(["ffmpeg"], [os.path.join(la, "Microsoft", "WinGet", "Links", "ffmpeg.exe")])
    if name == "ffprobe":
        return _which_any(["ffprobe"], [os.path.join(la, "Microsoft", "WinGet", "Links", "ffprobe.exe")])
    if name == "blender":
        return _which_any(["blender"], [os.path.join(pf, "Blender Foundation", "Blender *", "blender.exe")])
    if name == "soffice":
        return _which_any(["soffice"], [os.path.join(pf, "LibreOffice", "program", "soffice.exe")])
    if name == "magick":
        return _which_any(["magick"], [os.path.join(pf, "ImageMagick-*", "magick.exe")])
    if name == "node":
        return _which_any(["node"])
    if name == "remotion":
        d = remotion_dir()
        return d if os.path.isdir(os.path.join(d, "node_modules", "@remotion", "cli")) else ""
    if name == "python":
        return sys.executable
    mod = {"edge_tts": "edge_tts", "whisper": "faster_whisper", "python_pptx": "pptx", "playwright": "playwright", "fitz": "fitz"}.get(name)
    if mod:
        import importlib.util
        return sys.executable if importlib.util.find_spec(mod) else ""
    return ""


def local_media_root():
    return os.path.join(os.path.dirname(_ce().local_root()), "council_media")


def remotion_dir():
    return os.environ.get("MULTIAI_REMOTION_DIR") or os.path.join(local_media_root(), "remotion_tpl")


def _run(args, timeout=120, cwd=None, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, cwd=cwd, env=env)
        out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
        return p.returncode, out, round(time.time() - t0, 1)
    except subprocess.TimeoutExpired:
        return None, "시간 초과", round(time.time() - t0, 1)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}", round(time.time() - t0, 1)


def machine_spec():
    """기기 사양 — GPU(이름·VRAM·쓰는 중) · CPU · RAM · 작업 자리 디스크 여유. 못 읽으면 칸에 사유."""
    s = dict(host=host(), os=sys.platform, arch=os.environ.get("PROCESSOR_ARCHITECTURE") or (os.uname().machine if hasattr(os, "uname") else ""))
    gp = shutil.which("nvidia-smi")
    gpus = []
    if gp:
        rc, out, _ = _run([gp, "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader,nounits"], 20)
        for ln in (out or "").splitlines():
            p = [x.strip() for x in ln.split(",")]
            if len(p) >= 4:
                gpus.append(dict(name=p[0], vram_mb=_num(p[1]), used_mb=_num(p[2]), util=_num(p[3])))
    s["gpus"] = gpus
    s["vram_gb_max"] = round(max([g["vram_mb"] or 0 for g in gpus] or [0]) / 1024, 1)
    try:
        if os.name == "nt":
            rc, out, _ = _run(["powershell", "-NoProfile", "-Command",
                               "$p=Get-CimInstance Win32_Processor|Select -First 1;$c=Get-CimInstance Win32_ComputerSystem;"
                               "Write-Output ($p.Name+'|'+$p.NumberOfLogicalProcessors+'|'+[math]::Round($c.TotalPhysicalMemory/1GB,1))"], 40)
            a = (out or "").strip().splitlines()[-1].split("|")
            s.update(cpu=a[0].strip(), threads=int(a[1]), ram_gb=float(a[2]))
        else:
            s["cpu"] = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.lower().startswith("model name")), "")
            s["threads"] = os.cpu_count()
            s["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
    except Exception as e:
        s["cpu_err"] = f"{type(e).__name__}"
    try:
        r = local_media_root()
        os.makedirs(r, exist_ok=True)
        s["disk_free_gb"] = round(shutil.disk_usage(r).free / 1024 ** 3, 1)
    except Exception:
        pass
    return s


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _ver(name, path):
    if not path:
        return ""
    try:
        if name in ("ffmpeg", "ffprobe"):
            return _run([path, "-version"], 30)[1].splitlines()[0].split(" Copyright")[0].replace(f"{name} version ", "")
        if name == "blender":
            return (_run([path, "--version"], 60)[1].splitlines() or [""])[0].strip()
        if name == "soffice":                 # --version 은 윈도에서 창 없이 멈춘다(12-18 실측 60초 초과) — 설치 폴더 version.ini
            vi = os.path.join(os.path.dirname(path), "version.ini")
            if os.path.isfile(vi):
                t = open(vi, encoding="utf-8", errors="replace").read()
                m = re.search(r"(?m)^MsiProductVersion=(.+)$", t) or re.search(r"(?m)^ProductVersion=(.+)$", t)
                return ("LibreOffice " + m.group(1).strip()) if m else "LibreOffice(판 칸 없음)"
            return (_run([path, "--version"], 60)[1].strip().splitlines() or [""])[-1][:60]
        if name == "magick":
            return (_run([path, "-version"], 30)[1].splitlines() or [""])[0].replace("Version: ", "")[:60]
        if name == "node":
            return _run([path, "--version"], 30)[1].strip()
        if name == "remotion":
            pj = os.path.join(path, "node_modules", "@remotion", "cli", "package.json")
            return json.load(open(pj, encoding="utf-8")).get("version", "")
        if name == "python":
            return sys.version.split()[0]
        import importlib.metadata as md
        return md.version({"edge_tts": "edge-tts", "whisper": "faster-whisper", "python_pptx": "python-pptx",
                           "playwright": "playwright", "fitz": "pymupdf"}[name])
    except Exception as e:
        return f"(판 못 읽음 {type(e).__name__})"


TOOL_ORDER = ("blender", "ffmpeg", "ffprobe", "edge_tts", "whisper", "node", "remotion", "soffice", "python_pptx", "playwright", "magick", "fitz")


def _test_tool(name, path, wd):
    """짧은 동작 시험 → (ok, 쪽지)."""
    os.makedirs(wd, exist_ok=True)
    ff = find_tool("ffmpeg")
    if name == "blender":
        out = os.path.join(wd, "blender_1f.png")
        expr = ("import bpy;s=bpy.context.scene;s.render.engine='BLENDER_WORKBENCH';s.render.resolution_x=64;"
                "s.render.resolution_y=64;s.render.filepath=r'%s';bpy.ops.render.render(write_still=True)" % out)
        rc, o, sec = _run([path, "-b", "--factory-startup", "--python-expr", expr], 180)
        return os.path.isfile(out), f"1프레임 64px {sec}s"
    if name == "ffmpeg":
        out = os.path.join(wd, "ff_3s.mp4")
        rc, o, sec = _run([path, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240:r=24", "-f", "lavfi", "-i",
                           "sine=d=3", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", out], 120)
        ins = inspect(out) if os.path.isfile(out) else {}
        nv = _run([path, "-hide_banner", "-encoders"], 30)[1]
        return bool(ins.get("duration")), f"3초 {ins.get('duration')}s · 오디오 {ins.get('audio')} · NVENC {'h264_nvenc' in nv}"
    if name == "edge_tts":
        out = os.path.join(wd, "tts_ko.mp3")
        rc, o, sec = _run([sys.executable, "-m", "edge_tts", "--voice", conf("video")["voice"], "--text",
                           "합의부 영상 점검입니다. 한국어 한 문장을 읽습니다.", "--write-media", out], 90)
        return os.path.isfile(out) and os.path.getsize(out) > 1000, f"한국어 1문장 {sec}s" + ("" if rc == 0 else f" · {o[-120:]}")
    if name == "whisper":
        src = os.path.join(wd, "tts_ko.mp3")
        if not os.path.isfile(src):
            return False, "시험 음성 없음(edge-tts 실패)"
        r = transcribe(src)
        return bool(r.get("text")), f"{r.get('device')} {r.get('sec')}s · 「{(r.get('text') or r.get('err') or '')[:30]}」"
    if name == "remotion":
        out = os.path.join(wd, "remotion_2s.mp4")
        nd = find_tool("node")
        cli = os.path.join(path, "node_modules", "@remotion", "cli", "remotion-cli.js")
        rc, o, sec = _run([nd, cli, "render", "src/index.ts", "Main", out, "--frames=0-59", "--log=error"], 600, cwd=path)
        ins = inspect(out) if os.path.isfile(out) else {}
        return bool(ins.get("duration")), f"2초 {ins.get('duration')}s {sec}s" + ("" if ins else f" · {o[-160:]}")
    if name == "soffice":
        try:
            from pptx import Presentation
            pr = Presentation()
            sl = pr.slides.add_slide(pr.slide_layouts[0])
            sl.shapes.title.text = "합의부 점검"
            pp = os.path.join(wd, "doctor.pptx")
            pr.save(pp)
        except Exception as e:
            return False, f"python-pptx {type(e).__name__}"
        pages = pptx_pages(pp, os.path.join(wd, "pptx_png"))
        return bool(pages.get("png")), f"PPTX 1장 → PNG {len(pages.get('png') or [])}장 {pages.get('sec')}s" + (f" · {pages.get('err')}" if pages.get("err") else "")
    if name == "playwright":
        rc, o, sec = _run([sys.executable, "-c", "from playwright.sync_api import sync_playwright as s\nwith s() as p:\n b=p.chromium.launch()\n"
                           " pg=b.new_page();pg.set_content('<b>x</b>');print(len(pg.screenshot()));b.close()"], 120)
        return rc == 0, f"헤드리스 캡처 {sec}s" + ("" if rc == 0 else f" · {o[-120:]}")
    if name in ("magick", "node", "ffprobe", "python_pptx", "fitz"):
        return bool(path), "판 확인"
    return bool(path), ""


def doctor(run_tests=True, save=True, wd=None, tools=TOOL_ORDER):
    """STEP 2-2 — 도구별 판·경로·짧은 동작 시험 + 기기 사양 → `_state/media_doctor.json`."""
    t0 = time.time()
    wd = wd or os.path.join(local_media_root(), "_doctor")
    rows = {}
    for n in tools:
        p = find_tool(n)
        r = dict(ok=bool(p), path=p, ver=_ver(n, p))
        if p and run_tests:
            try:
                ok, note = _test_tool(n, p, wd)
            except Exception as e:
                ok, note = False, f"시험 예외 {type(e).__name__}: {e}"[:200]
            r.update(test_ok=ok, test=note)
        rows[n] = r
    d = dict(schema=1, host=host(), at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), sec=round(time.time() - t0, 1),
             spec=machine_spec(), tools=rows, tested=bool(run_tests))
    if save:
        try:
            _cm().write_atomic(doctor_path(), json.dumps(d, ensure_ascii=False, indent=1))
        except Exception:
            pass
    return d


def doctor_path():
    return os.path.join(HERE, "_state", "media_doctor.json")


def doctor_load():
    try:
        with open(doctor_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def doctor_line(d=None):
    """⚙ 1줄 — 「미디어 도구: 있음 n/m · 없음 … · 시험 통과 k · 기기 … VRAM …」."""
    d = d if d is not None else doctor_load()
    if not d:
        return "미디어 도구: 점검 기록 없음(tools/media_doctor.py 로 점검) — 도구형 과제는 도구 있는 기기로 보낸다"
    t = d.get("tools") or {}
    have = [k for k, v in t.items() if v.get("ok")]
    miss = [k for k, v in t.items() if not v.get("ok")]
    tst = [k for k, v in t.items() if v.get("test_ok")]
    sp = d.get("spec") or {}
    g = sp.get("gpus") or []
    return (f"미디어 도구({d.get('host')} · {d.get('at', '')[:16]}): 있음 {len(have)}/{len(t)}" + (f" · 없음 {', '.join(miss)}" if miss else "")
            + (f" · 시험 통과 {len(tst)}" if d.get("tested") else "") + (f" · GPU {len(g)}장 {sp.get('vram_gb_max')}GB" if g else " · GPU 없음"))


def tools_ok(need, d=None):
    """need(NEEDS 키) 의 도구가 이 기기에 다 있는가 → (ok, 없는 것)."""
    if isinstance(d, dict) and "design_missing" in d:
        # Design also checks dependencies such as Chromium recording and ffprobe.
        missing = list(d["design_missing"])
        return not missing, missing
    tl = (d or {}).get("tools") if isinstance(d, dict) else None
    if tl:                                              # 점검 기록이 있으면 그 판정(시험 통과)을 따른다 · 없으면 지금 찾기
        miss = [n for n in NEEDS.get(need, []) if n != "python" and not ((tl[n] or {}).get("ok") if n in tl else find_tool(n))]   # 기록에 없는 도구는 지금 찾기
    else:
        miss = [n for n in NEEDS.get(need, []) if n != "python" and not find_tool(n)]
    return (not miss), miss


def missing_note(need, miss):
    """2-3 — 도구 없는 기기 안내(오류 아님)."""
    th = conf("placement").get("tool_host") or "설정 안 됨 — settings.json protocol.r5q.placement.tool_host"
    return (f"도구 없음({', '.join(miss)}) — 도구 있는 기기({th})로 보냄 / 코딩 팩(pack=coding)으로 바꿔 부를 수 있다 · "
            f"이 기기에 설치하려면 tools/install_node.md 「도구형(선택)」")


# ================================================================== STEP 5 — 작업 기기 배치 · 작업자 길
def place(kind, need="", need_vram_gb=0.0, atom_state=None, doc=None, job=None, here=None, newpc_state=None, wait=True):
    """배치 규칙(값 칸 r5q.placement) → dict(where=local|remote|none|wait, host, ssh, why).
       기본형(글) = 부른 기기 · 도구형 = 도구 있는 기기(새PC 기본) · 대형 메모리 = ATOM(바쁘면 yield).
       COUNCIL-1S: tool_host 가 윈도 작업자(hosts os=windows)면 보내기 전 newpc_busy → newpc_policy(newpc_state = 회귀용 주입 · wait=False = 미리보기)."""
    pc = conf("placement")
    here = here or host()
    if not on(job, "placement") or not need:
        return dict(where="local", host=here, ssh="", why="기본형 — 부른 기기의 앱이 그대로 처리")
    vram = float(((doc or {}).get("spec") or {}).get("vram_gb_max") or pc.get("vram_gb_fallback") or 0)
    big = pc.get("big_host") or ""
    hosts = pc.get("hosts") or {}
    if need_vram_gb and need_vram_gb > vram:
        st = atom_state if atom_state is not None else atom_busy()
        pol = str(conf("atom_policy") or "yield")
        bh = hosts.get(big) or {}
        if not bh.get("ssh"):
            return dict(where="none", host=big, ssh="", why=f"대형 메모리({need_vram_gb}GB > 이 기기 {vram}GB) — ATOM 접속 길 없음")
        if st.get("busy") and pol != "use":
            if pol == "wait":
                return dict(where="wait", host=big, ssh=bh["ssh"], why=f"ATOM 바쁨({st.get('why')}) — 법학AI학습 실험이 앞선다 · 기다림")
            return dict(where="local", host=here, ssh="", why=f"ATOM 바쁨({st.get('why')}) — yield: 이 기기로 낮춤(메모리 부족이면 축소 렌더)",
                        downgraded=True)
        return dict(where="remote", host=big, ssh=bh["ssh"], why=f"대형 메모리({need_vram_gb}GB > {vram}GB) — ATOM 분담" + (" · 비어 있음" if not st.get("busy") else " · use"))
    ok, miss = tools_ok(need, doc)
    if ok:
        return dict(where="local", host=here, ssh="", why=f"도구형 — 이 기기에 도구 있음({', '.join(NEEDS.get(need, []))})")
    th = pc.get("tool_host") or ""
    ssh = (hosts.get(th) or {}).get("ssh") or ""
    if th and th.upper() != here.upper() and ssh:
        w = dict(where="remote", host=th, ssh=ssh, why=f"도구형 — 이 기기에 {', '.join(miss)} 없음 → {th}")
        if _is_win(hosts.get(th)):                      # COUNCIL-1S — 윈도 작업자(새PC GPU): 바쁨 판정 → newpc_policy
            if kind == "design" and not conf("newpc_policy").get("design_remote"):
                return w                                # design_remote 끔 = 5Q 그대로(dsg_run 이 none 으로 바꾼다 · SSH 0)
            w = _newpc_gate(w, hosts.get(th) or {}, job, newpc_state, wait=wait)
        return w
    return dict(where="none", host=here, ssh="", why=missing_note(need, miss), missing=miss)


# --- COUNCIL-1S(2026-12-20) — 윈도 작업자(새PC = GPU 작업자 · SSH · 부를 때만 · 상주물 0)
def host_cfg(name):
    """hosts 칸에서 기기 하나(대소문자 무시) → dict · 없으면 {}."""
    hs = conf("placement").get("hosts") or {}
    for k, v in (hs.items() if isinstance(hs, dict) else ()):
        if str(k).upper() == str(name or "").upper():
            return dict(v) if isinstance(v, dict) else {}       # 파서가 맵으로 못 읽은 칸 = 없음(안전측)
    return {}


def _is_win(hc):
    return str((hc or {}).get("os") or "").lower() == "windows"


def design_remote_ok(where):
    """Design 영상·PPT 를 작업자에서 렌더해도 되는가 — 윈도 작업자(새PC) · multiai 칸 · newpc_policy.design_remote 켬."""
    hc = host_cfg((where or {}).get("host"))
    return bool(_is_win(hc) and hc.get("multiai") and conf("newpc_policy").get("design_remote"))


def _newpc_gate(w, hc, job, state=None, wait=True):
    """도구 없는 서버 일 → 새PC 로 보내기 전 바쁨 판정. 비었으면 remote(+작업자 도구 경로) · 바쁘면 정책(기다림/서버 낮춤) · 사유 meta."""
    np_ = conf("newpc_policy")
    pol = str(((job or {}).get("features") or {}).get("newpc_policy") or np_.get("policy") or "yield").lower()
    st = state if state is not None else newpc_busy(w["host"], hc)
    w = dict(w, policy=pol, busy=_slim(st), tools=st.get("tools") or {}, checked_at=time.time(), why0=w.get("why0") or w["why"])
    if not st.get("busy"):
        return dict(w, why=w["why"] + f" · 새PC 비어 있음({st.get('why')})")
    if pol == "use":
        return dict(w, why=w["why"] + f" · 새PC 바쁨({st.get('why')}) — use: 바빠도 씀")
    mx, step = float(np_.get("wait_max_s") or 0), max(1.0, float(np_.get("wait_step_s") or 60))
    t0 = time.time()
    while wait and state is None and time.time() - t0 + step <= mx:
        time.sleep(step)
        st = newpc_busy(w["host"], hc)
        if not st.get("busy"):
            return dict(w, busy=_slim(st), tools=st.get("tools") or w["tools"], waited_s=round(time.time() - t0), checked_at=time.time(),
                        why=w["why"] + f" · 새PC 바빴다가 비어 {round(time.time() - t0)}초 뒤 보냄")
    waited = round(time.time() - t0)
    return dict(w, where="wait", busy=_slim(st), waited_s=waited, downgraded=False,
                why=f"새PC 바쁨({st.get('why')}) — {pol}: 이 기기에 도구 없음 · " +
                    (f"{waited}초 기다린 뒤에도 바쁨 — 실행 안 함(다른 계산 우선)" if wait and state is None else "기다림(실행 안 함 · 다른 계산 우선)"))


def _slim(st):
    return {k: st.get(k) for k in ("busy", "why", "util", "reach", "procs", "ollama", "marks", "locks") if k in (st or {})}


def _caller_marks(nb):
    """호출 기기 쪽 표지 파일(예: 배경 색인 진행 파일)이 fresh_min 안에 바뀌었으면 사유 1줄씩."""
    out = []
    cm = nb.get("caller_marks") or {}
    for mk in (cm.values() if isinstance(cm, dict) else cm):
        if not isinstance(mk, dict):
            continue
        p = os.path.expandvars(str((mk or {}).get("path") or ""))
        try:
            age = (time.time() - os.path.getmtime(p)) / 60
        except OSError:
            continue
        if age <= float(mk.get("fresh_min") or 15):
            out.append(f"{mk.get('label') or os.path.basename(p)}({age:.0f}분 전 갱신)")
    return out


def _board(nb):
    """상태판(board · 볼트 기준) 「board_line <일>」 줄 — fresh 안이고 「없음」이 아니면 사유."""
    rel = str(nb.get("board") or "").strip()
    if not rel:
        return ""
    try:
        v = _cm().A("vault_dir")(None)
    except Exception:
        v = ""
    p = rel if os.path.isabs(rel) else os.path.join(v or "", rel)
    try:
        if (time.time() - os.path.getmtime(p)) / 60 > float(nb.get("board_fresh_min") or 60):
            return ""
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                if (nb.get("board_line") or "GPU 작업:") in ln:
                    val = ln.split(":", 1)[1].split("·")[0].strip()
                    return "" if val.startswith("없음") else f"상태판 GPU 작업({val[:40]})"
    except OSError:
        return ""
    return ""


def newpc_busy(name=None, hc=None):
    """윈도 작업자가 다른 계산으로 바쁜가(읽기만 · SSH 1회 · 실행 0). ①GPU 사용률 표본 최대 ≥ 기준 ②작업 프로세스(proc_patterns)
       ③Ollama 에 허용 밖 모델 ④호출 기기 표지 파일 ⑤상태판 ⑥접속 실패 = 바쁨(안전측) ⑦작업자의 회차 잠금(CPU 만 쓰는 일). → dict(busy, why, util, reach, tools…)."""
    pc = conf("placement")
    name = name or pc.get("tool_host") or ""
    hc = hc if hc is not None else host_cfg(name)
    nb = conf("newpc_busy")
    if not hc.get("ssh"):
        return dict(busy=True, why="접속 길 없음", reach=False)
    rs = _caller_marks(nb)
    b = _board(nb)
    if b:
        rs.append(b)
    mai = str(hc.get("multiai") or "")
    rc, out, err = ssh_call(hc["ssh"], "busy", dict(samples=int(nb.get("samples") or 3), proc_patterns=nb.get("proc_patterns") or [],
                                                     lock_dirs=nb.get("round_lock_dirs") or [], lock_skip=nb.get("round_lock_skip") or [],
                                                     lock_fresh_min=float(nb.get("round_lock_fresh_min") or 10),
                                                     doctor=(mai.rstrip("\\/") + "\\_state\\media_doctor.json") if mai else ""),
                            timeout=int(nb.get("ssh_timeout") or 20) + 40, hc=hc)
    try:
        if rc != 0:                                     # Codex C9 — SSH·원격 실행이 실패면 응답이 있어도 믿지 않는다(바쁨)
            raise ValueError(f"rc {rc}")
        d = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        return dict(busy=True, why=f"접속 실패({(err or 'rc ' + str(rc))[:80]}) — 바쁨으로 봄", reach=False, marks=rs)
    u, per, th = _num(d.get("util")), "", float(nb.get("gpu_util_pct") or 30)
    cards = [(_num(c[0]), _num(c[1])) for c in (d.get("cards") or []) if len(c) == 2]
    if len(cards) > 1 and all(c[0] is not None for c in cards):     # 카드가 둘 이상 — 한 장이라도 비어 있으면 GPU 로는 바쁘지 않다
        need = float(nb.get("gpu_min_free_mb") or 0)
        free = [i for i, (x, f) in enumerate(cards) if x < th and (f is None or f >= need)]
        per = "(" + " · ".join(f"{i}번 {x:.0f}%" + ("" if f is None else f" 빈 {f:.0f}MB") for i, (x, f) in enumerate(cards)) + ")"
        u = cards[free[0]][0] if free else min(c[0] for c in cards)
        if not free:
            rs.insert(0, f"GPU 카드 모두 바쁨{per}")
    elif u is None:
        rs.insert(0, "GPU 못 잼(nvidia-smi) — 바쁨으로 봄")
        u = 0
    elif u >= th:
        rs.insert(0, f"GPU {u:.0f}%")
    if d.get("procs"):
        rs.append("작업 프로세스 " + "; ".join(d["procs"])[:120])
    if nb.get("round_lock_dirs") and "locks" not in d:
        rs.append("회차 잠금을 못 읽음 — 바쁨으로 봄")
    elif d.get("locks"):
        rs.append("회차 잠금 " + ", ".join(d["locks"])[:120])
    allow = [str(a).lower() for a in (nb.get("ollama_allow") or [])]
    om = [x for x in (d.get("ollama") or []) if not any(str(x).lower().startswith(a) for a in allow)]
    if om:
        rs.append("Ollama 다른 모델 " + ", ".join(om)[:80])
    return dict(busy=bool(rs), why=(" · ".join(rs) if rs else f"GPU {u:.0f}%{per}"), util=u, reach=True, procs=d.get("procs") or [],
                ollama=d.get("ollama") or [], locks=d.get("locks") or [], marks=rs, tools=d.get("tools") or {}, worker=d.get("host"))


# --- 원격 작업자(SSH) — 단추 누를 때만 접속 · 상주 폴러 없음. 원격 쪽은 python3 하나로 push·run·pull·busy 를 한다.
REMOTE_PY = r'''
import sys,os,io,json,tarfile,subprocess,time,shutil
v=sys.argv[1];d=os.path.expanduser(sys.argv[2]) if len(sys.argv)>2 else ""
def gpu():
    try:
        o=subprocess.run(["nvidia-smi","--query-gpu=utilization.gpu,memory.used","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=20).stdout
        a=[x.strip() for x in o.strip().splitlines()[0].split(",")];return a
    except Exception:return ["",""]
if v=="push":
    os.makedirs(d,exist_ok=True);t=tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()),mode="r:")
    try:t.extractall(d,filter="data")
    except TypeError:t.extractall(d)
    print(json.dumps({"ok":True}))
elif v=="run":
    to=int(sys.argv[3]);cmd=sys.argv[4];t0=time.time();peak=[0.0]
    p=subprocess.Popen(cmd,shell=True,cwd=d,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    def poll():
        while p.poll() is None:
            g=gpu()
            try:peak[0]=max(peak[0],float(g[1]))
            except Exception:pass
            time.sleep(2)
    import threading;th=threading.Thread(target=poll,daemon=True);th.start()
    tmo=False
    try:out,_=p.communicate(timeout=to)
    except subprocess.TimeoutExpired:
        tmo=True;os.killpg(p.pid,9);out,_=p.communicate()
    txt=(out or b"").decode("utf-8","replace")
    print(json.dumps({"rc":None if tmo else p.returncode,"sec":round(time.time()-t0,1),"timeout":tmo,"tail":"\n".join(txt.rstrip().splitlines()[-25:])[-3000:],"out":txt[-100000:],"gpu_peak_mb":peak[0] or None}))
elif v=="pull":
    sub=sys.argv[3] if len(sys.argv)>3 else ".";b=io.BytesIO();t=tarfile.open(fileobj=b,mode="w:")
    p=os.path.join(d,sub)
    if os.path.exists(p):t.add(p,arcname=".")
    t.close();sys.stdout.buffer.write(b.getvalue())
elif v=="busy":
    g=gpu();apps=""
    try:apps=subprocess.run(["nvidia-smi","--query-compute-apps=pid,process_name","--format=csv,noheader"],capture_output=True,text=True,timeout=20).stdout.strip()
    except Exception:pass
    print(json.dumps({"util":g[0],"mem":g[1],"apps":apps[:400]}))
'''


# COUNCIL-1S — 윈도 작업자 쪽(새PC). 원격 셸이 cmd 라 인자는 b64 JSON 1개 · 묶음(tar)도 b64 · 모든 쓰기는 dir(~/council_worker/<run>) 안.
REMOTE_PY_WIN = r'''
import sys,os,io,json,base64,tarfile,subprocess,time,threading,re
v=sys.argv[1];A=json.loads(base64.b64decode(sys.argv[2]).decode("utf-8")) if len(sys.argv)>2 else {}
d=os.path.expanduser(A.get("dir") or "")
NW=0x08000000
def out(o):
    sys.stdout.write(json.dumps(o,ensure_ascii=True)+"\n");sys.stdout.flush()
def gpu():
    r=[]
    try:
        o=subprocess.run(["nvidia-smi","--query-gpu=utilization.gpu,memory.used,memory.free","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=20,creationflags=NW).stdout
        for ln in o.strip().splitlines():
            a=[x.strip() for x in ln.split(",")];r.append((float(a[0]),float(a[1]),float(a[2]) if len(a)>2 and a[2].isdigit() else None))
    except Exception:pass
    return r
def per_card(s):
    n=min([len(g) for g in s] or [0])
    return [[max(g[i][0] for g in s),min([g[i][2] for g in s if g[i][2] is not None] or [None])] for i in range(n)]
def sample(k):
    s=[]
    for i in range(max(1,k)):
        if i:time.sleep(1)
        s.append(gpu())
    return s
def alive(pid):
    try:pid=int(pid)
    except (TypeError,ValueError):return False
    if pid<=0:return False
    if os.name=="nt":
        import ctypes
        k=ctypes.windll.kernel32;h=k.OpenProcess(0x1000,False,pid)
        if not h:return k.GetLastError()==5
        c=ctypes.c_ulong();ok=k.GetExitCodeProcess(h,ctypes.byref(c));k.CloseHandle(h)
        return not ok or c.value==259
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    except OSError:pass
    return True
def round_locks(dirs,skip,fresh):
    import datetime,socket
    me=socket.gethostname().lower();skip=[re.compile(x,re.I) for x in skip];got=[]
    for raw in dirs:
        p=os.path.expanduser(os.path.expandvars(str(raw)))
        try:names=sorted(os.listdir(p))
        except OSError:got.append("잠금 자리를 못 엶 "+os.path.basename(p.rstrip("\\/")));continue
        for n in names:
            if not n.lower().endswith(".json"):continue
            f=os.path.join(p,n)
            try:
                j=json.load(open(f,encoding="utf-8-sig"))
                if str(j.get("host") or j.get("hostname") or "").lower()!=me:continue
                label=str(j.get("task") or j.get("track") or n)[:40]
                if any(r.search(label) or r.search(str(j.get("track") or "")) for r in skip):continue
                try:hb=datetime.datetime.fromisoformat(j["heartbeat"]).timestamp()
                except Exception:hb=0
                if alive(j.get("pid")) or time.time()-hb<fresh*60:got.append(label)
            except FileNotFoundError:continue
            except Exception:
                try:
                    if time.time()-os.path.getmtime(f)<fresh*60:got.append("못 읽은 잠금 "+n[:40])
                except OSError:pass
    return got
if v=="push":
    os.makedirs(d,exist_ok=True);t=tarfile.open(fileobj=io.BytesIO(base64.b64decode(sys.stdin.buffer.read())),mode="r:")
    try:t.extractall(d,filter="data")
    except TypeError:t.extractall(d)
    out({"ok":True})
elif v=="run":
    to=int(A.get("timeout") or 600);t0=time.time();peak=[None];stop=[False]
    home=os.path.join(d,".council_tmp","home");tmp=os.path.join(d,".council_tmp","tmp")
    for p in (home,tmp):os.makedirs(p,exist_ok=True)
    env={k:os.environ[k] for k in (A.get("env_pass") or []) if k in os.environ}
    env.update(HOME=home,USERPROFILE=home,APPDATA=os.path.join(home,"AppData","Roaming"),LOCALAPPDATA=os.path.join(home,"AppData","Local"),TEMP=tmp,TMP=tmp,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",MULTIAI_NO_CLI="1")
    b0=sum(x[1] for x in gpu()) or None
    p=subprocess.Popen(A["cmd"],shell=True,cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=0x200|NW)
    def poll():
        while not stop[0]:
            g=gpu()
            if g:peak[0]=max(peak[0] or 0,sum(x[1] for x in g))
            time.sleep(2)
    threading.Thread(target=poll,daemon=True).start()
    tmo=False
    try:o,_=p.communicate(timeout=to)
    except subprocess.TimeoutExpired:
        tmo=True;subprocess.run(["taskkill","/T","/F","/PID",str(p.pid)],capture_output=True,timeout=30,creationflags=NW)
        try:o,_=p.communicate(timeout=20)
        except Exception:o=b""
    stop[0]=True;txt=(o or b"").decode("utf-8","replace")
    g=dict(peak_mb=peak[0],base_mb=b0,delta_mb=round(peak[0]-b0,0)) if peak[0] is not None and b0 is not None else None
    out({"rc":None if tmo else p.returncode,"sec":round(time.time()-t0,1),"timeout":tmo,"tail":"\n".join(txt.rstrip().splitlines()[-25:])[-3000:],"out":txt[-100000:],"gpu_peak_mb":g,"host":os.environ.get("COMPUTERNAME","")})
elif v=="pull":
    sub=A.get("sub") or ".";pre=A.get("prefix") or "";b=io.BytesIO();t=tarfile.open(fileobj=b,mode="w:");p=os.path.join(d,sub)
    if os.path.isdir(p):
        for f in sorted(os.listdir(p)) if pre else ["."]:
            if pre and not (f.startswith(pre) and os.path.isfile(os.path.join(p,f))):continue
            t.add(os.path.join(p,f) if pre else p,arcname=f)
    t.close();sys.stdout.write(base64.b64encode(b.getvalue()).decode()+"\n");sys.stdout.flush()
elif v=="busy":
    s=sample(int(A.get("samples") or 3))
    xs=[x[0] for g in s for x in g];u=max(xs) if xs else None;mem=max([sum(x[1] for x in g) for g in s] or [0])
    procs=[]
    pats=[re.compile(x,re.I) for x in (A.get("proc_patterns") or [])]
    if pats:
        try:
            o=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command","Get-CimInstance Win32_Process | ForEach-Object { [string]$_.ProcessId + ' ' + $_.CommandLine }"],capture_output=True,timeout=30,creationflags=NW).stdout.decode("utf-8","replace")
            me=str(os.getpid())
            for ln in o.splitlines():
                if ln.split(" ",1)[0]==me or "council_worker" in ln:continue
                for r in pats:
                    m=r.search(ln)
                    if m:procs.append(m.group(0)[:60]);break
        except Exception as e:procs.append("프로세스 목록 실패 "+type(e).__name__)
    om=[]
    try:
        import urllib.request
        om=[x.get("name") for x in json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/ps",timeout=3).read().decode()).get("models") or []]
    except Exception:pass
    tools={}
    try:
        dd=json.load(open(A.get("doctor") or "",encoding="utf-8"))
        tools={k:x.get("path") for k,x in (dd.get("tools") or {}).items() if x.get("ok")}
    except Exception:pass
    try:locks=round_locks(A.get("lock_dirs") or [],A.get("lock_skip") or [],float(A.get("lock_fresh_min") or 10))
    except Exception as e:locks=["잠금 확인 실패 "+type(e).__name__]
    out({"util":u,"cards":per_card(s),"mem":mem,"locks":locks,"procs":sorted(set(procs)),"ollama":om,"tools":tools,"host":os.environ.get("COMPUTERNAME","")})
elif v=="sync":
    want=A.get("want") or "";r={"state":"error","want":want,"head":"","host":os.environ.get("COMPUTERNAME","")}
    ev=dict(os.environ,GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="never")
    def git(*a):
        p=subprocess.run(["git","-C",A["multiai"]]+list(a),capture_output=True,timeout=90,env=ev,stdin=subprocess.DEVNULL,creationflags=NW if os.name=="nt" else 0)
        return p.returncode,p.stdout.decode("utf-8","replace").strip()
    def sync():
        c,h=git("rev-parse","HEAD")
        if c or not h:return "no_git"
        r["head"]=h
        if h==want:return "same"
        if not A.get("pull"):return "differs"
        if git("symbolic-ref","--short","HEAD")[1]!="main":return "other_branch"
        c,o=git("status","--porcelain","--untracked-files=no")
        if c:return "error"
        if o:return "local_changes"
        if git("fetch","--quiet","origin","main")[0]:return "fetch_failed"
        if git("merge-base","--is-ancestor",want,"FETCH_HEAD")[0]:return "not_published"
        if git("merge-base","--is-ancestor",h,want)[0]:return "not_behind"
        c,_=git("merge","--ff-only","--quiet",want)
        r["was"]=h;r["head"]=git("rev-parse","HEAD")[1]
        return "updated" if not c and r["head"]==want else "merge_failed"
    try:r["state"]=sync()
    except Exception as ex:r["error"]=type(ex).__name__
    out(r)
elif v=="pipe":
    lh=os.path.join(d,"_local");sp=os.path.join(d,"worker_settings.json")
    json.dump({"local_root":lh,"draft_dir":"","docs_mirror":"","vault":""},open(sp,"w",encoding="utf-8"))
    os.environ["MULTIAI_SETTINGS"]=sp;os.environ["MULTIAI_LOCAL_HOME"]=lh   # 작업자 기기 settings.json 대신 run 폴더 안 설정(쓰기 = 작업자 폴더 안만)
    sys.path.insert(0,A["multiai"]);os.chdir(d)
    # 카드가 둘 이상이면 비어 있는 카드(번호가 앞선 것 먼저)에 받아쓰기를 올린다 — CUDA 를 읽기 전에 정해야 한다
    card=None;cs=per_card(sample(3))
    if len(cs)>1:
        free=[i for i,(u,f) in enumerate(cs) if u<float(A.get("util_pct") or 30) and (f is None or f>=float(A.get("min_free_mb") or 0))]
        if free:card=free[0];os.environ["CUDA_DEVICE_ORDER"]="PCI_BUS_ID";os.environ["CUDA_VISIBLE_DEVICES"]=str(card)
    try:
        import council_media as M
        e=json.load(open(os.path.join(d,"entry.json"),encoding="utf-8"))
        fn=M.video_pipeline if A.get("form")=="video" else M.pptx_pipeline
        r=fn(e,d,A.get("letter") or "A",{"id":A.get("job_id") or "x"})
    except Exception as ex:
        r=dict(err=(type(ex).__name__+": "+str(ex))[:300],mok=False,mdefects=["작업자 예외"])
    r["host"]=os.environ.get("COMPUTERNAME","");r["gpu_card"]=card;out(r)
elif v=="studio":
    sp=os.path.join(d,"worker_settings.json")
    json.dump({"local_root":os.path.join(d,"_local"),"draft_dir":"","docs_mirror":"","vault":""},open(sp,"w",encoding="utf-8"))
    os.environ["MULTIAI_SETTINGS"]=sp;os.environ["MULTIAI_LOCAL_HOME"]=os.path.join(d,"_local")
    sys.path.insert(0,A["multiai"]);os.chdir(d)
    try:
        import council_studio as S
        r=S.worker_main(json.load(open(os.path.join(d,"studio_req.json"),encoding="utf-8")),d)
    except Exception as ex:
        r=dict(ok=False,why=("작업자 예외 "+type(ex).__name__+": "+str(ex))[:300],results={},defects=["작업자 예외"])
    out(r)
'''


def _ssh_exe():
    return os.environ.get("MULTIAI_SSH") or shutil.which("ssh") or "ssh"


def _win_remote(hc, verb, args):
    """윈도 작업자 원격 명령 1줄 — "<python>" -B -X utf8 -c <zlib·b64 REMOTE_PY_WIN> verb <b64 JSON>(cmd 따옴표 문제 0)."""
    code = ("import base64,zlib;exec(zlib.decompress(base64.b64decode('" +
            base64.b64encode(zlib.compress(REMOTE_PY_WIN.encode("utf-8"), 9)).decode() + "')))")
    a = base64.b64encode(json.dumps(args if isinstance(args, dict) else {}, ensure_ascii=False).encode("utf-8")).decode()
    return f'"{hc.get("python") or "python"}" -B -X utf8 -c "{code}" {verb} {a}'   # -B = 작업자 쪽 __pycache__ 0(Codex C11 · pipe 가 multiai 를 import)


def _key_opts(hc):
    k = os.path.expandvars(str((hc or {}).get("key_file") or ""))
    return ["-i", k, "-o", "IdentitiesOnly=yes"] if k and os.path.isfile(k) else []


def ssh_call(target, verb, args=(), stdin=b"", timeout=60, hc=None):
    """원격 1회 — python3 -c <REMOTE_PY> verb args. → (rc, stdout 바이트, stderr 글). MULTIAI_SSH = 가짜 SSH(회귀).
       COUNCIL-1S: hc(hosts 칸)가 os=windows 면 윈도 작업자(_win_remote · args = dict) · hc 없으면 종전과 같다."""
    if _is_win(hc):
        remote = _win_remote(hc, verb, args)
        exe = _ssh_exe()
        cmd = (([sys.executable, exe] if exe.endswith(".py") else [exe]) + _key_opts(hc) +
               ["-o", "BatchMode=yes", "-o", f"ConnectTimeout={int(conf('newpc_busy').get('ssh_timeout') or 20)}", target, remote])
        try:
            p = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout,
                               creationflags=(0x08000000 if os.name == "nt" else 0))
            return p.returncode, p.stdout or b"", (p.stderr or b"").decode("utf-8", "replace")[-500:]
        except subprocess.TimeoutExpired:
            return None, b"", "시간 초과"
        except Exception as e:
            return None, b"", f"{type(e).__name__}: {e}"
    code = "import base64;exec(base64.b64decode('" + base64.b64encode(REMOTE_PY.encode()).decode() + "'))"
    remote = " ".join(shlex.quote(x) for x in ["python3", "-c", code, verb] + [str(a) for a in args])
    exe = _ssh_exe()
    cmd = ([sys.executable, exe] if exe.endswith(".py") else [exe]) + ["-o", "BatchMode=yes", "-o",
                                                                        f"ConnectTimeout={int(conf('atom_busy').get('ssh_timeout') or 20)}", target, remote]
    try:
        p = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout or b"", (p.stderr or b"").decode("utf-8", "replace")[-500:]
    except subprocess.TimeoutExpired:
        return None, b"", "시간 초과"
    except Exception as e:
        return None, b"", f"{type(e).__name__}: {e}"


def atom_busy(target=None):
    """5-3 — GB10 이 법학AI학습 실험으로 바쁜가(읽기만). GPU 사용률 ≥ 기준 또는 계산 프로세스 있음 = 바쁨. 접속 실패 = 바쁨으로 본다(안전측)."""
    pc = conf("placement")
    target = target or ((pc.get("hosts") or {}).get(pc.get("big_host") or "") or {}).get("ssh") or ""
    if not target:
        return dict(busy=True, why="접속 길 없음", reach=False)
    rc, out, err = ssh_call(target, "busy", timeout=int(conf("atom_busy").get("ssh_timeout") or 20) + 15)
    try:
        d = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        return dict(busy=True, why=f"접속 실패({(err or 'rc ' + str(rc))[:80]}) — 바쁨으로 봄", reach=False)
    u = _num(d.get("util")) or 0
    thr = float(conf("atom_busy").get("gpu_util_pct") or 30)
    busy = u >= thr or bool(d.get("apps"))
    return dict(busy=busy, why=f"GPU {u:.0f}%" + (" · 계산 프로세스 있음" if d.get("apps") else ""), util=u, reach=True, apps=d.get("apps", "")[:200])


def _tar_dir(src, skip=(".council_tmp", ".git", "node_modules")):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:") as t:
        for dp, dns, fns in os.walk(src):
            dns[:] = [x for x in dns if x not in skip]
            for f in fns:
                p = os.path.join(dp, f)
                t.add(p, arcname=os.path.relpath(p, src).replace("\\", "/"))
    return b.getvalue()


def run_unit(unit, where):
    """5-2 작업 단위 = dict(cwd, cmd, timeout, out_sub(원격 산출 폴더 · 기본 '.'), run_id, label) → 실행 결과 dict.
       같은 기기면 지금처럼 로컬(council_eng.run_verify) · 다른 기기면 SSH(push → run → pull) · 산출물은 cwd 로 돌아온다."""
    t0 = time.time()
    cwd, cmd, to = unit["cwd"], unit["cmd"], int(unit.get("timeout") or conf("render_timeout"))
    if where.get("where") == "local":
        peak = _gpu_peak_thread()
        v = _ce().run_verify(cmd, cwd, to)
        v.update(worker=host(), worker_where="local", gpu_peak_mb=peak.stop())
        return v
    if where.get("where") != "remote":
        return dict(ran=False, rc=None, sec=0, timeout=False, tail=where.get("why", ""), out="", worker=where.get("host"), worker_where=where.get("where"))
    hc = host_cfg(where.get("host"))
    if _is_win(hc):                                     # COUNCIL-1S — 윈도 작업자(새PC) · 같은 push → run → pull
        with _WIN_SEM:                                  # 작업자 쪽 실행은 한 번에 1건(좌석 동시 전송 0 · 새PC GPU 양보)
            w2 = _recheck(where, hc)
            if w2.get("where") != "remote":
                return dict(ran=False, rc=None, sec=round(time.time() - t0, 1), timeout=False, tail=w2.get("why", ""), out="",
                            worker=w2.get("host"), worker_where=w2.get("where"), placement_recheck=_slim(w2.get("busy") or {}))
            return _run_unit_win(unit, _sync_before(w2, hc), hc, cwd, cmd, to, t0)
    tgt = where["ssh"]
    rdir = f"~/council_worker/{unit.get('run_id') or 'run'}_{unit.get('label') or 'w'}"
    rc, out, err = ssh_call(tgt, "push", [rdir], stdin=_tar_dir(cwd), timeout=300)
    if rc != 0:
        return dict(ran=False, rc=None, sec=round(time.time() - t0, 1), timeout=False, tail=f"작업자 보내기 실패: {err[:200]}", out="",
                    worker=where["host"], worker_where="remote")
    rc, out, err = ssh_call(tgt, "run", [rdir, to, cmd], timeout=to + 60)
    try:
        v = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        v = dict(rc=None, sec=0, timeout=False, tail=f"작업자 실행 응답 못 읽음: {err[:200]}", out="")
    rc2, tb, err2 = ssh_call(tgt, "pull", [rdir, unit.get("out_sub") or "."], timeout=300)
    got = 0
    if rc2 == 0 and tb:
        with tarfile.open(fileobj=io.BytesIO(tb), mode="r:") as t:
            mem = [m for m in t.getmembers() if m.isfile() and not m.name.startswith(("/", "..")) and ".." not in m.name.split("/")]
            for m in mem:
                dst = os.path.join(cwd, unit.get("out_sub") or ".", m.name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with t.extractfile(m) as fh, open(dst, "wb") as fo:
                    fo.write(fh.read())
                got += 1
    v.update(ran=True, worker=where["host"], worker_where="remote", pulled=got, remote_dir=rdir, sec_total=round(time.time() - t0, 1))
    return v


_WIN_SEM = threading.Semaphore(1)


def _recheck(where, hc):
    """보내기 직전 재판정 — 배치 판정이 recheck_s 보다 오래됐으면 newpc_busy 를 다시 묻고 정책대로(기다림 포함). 정책은 배치 때 값."""
    np_ = conf("newpc_policy")
    if time.time() - float(where.get("checked_at") or 0) <= float(np_.get("recheck_s") or 60):
        return where
    base = dict(where, why=where.get("why0") or where.get("why", ""))
    return _newpc_gate(base, hc, dict(features=dict(newpc_policy=where.get("policy") or np_.get("policy"))), None, wait=True)


# --- 작업자 코드 맞춤 — 작업자는 앱을 띄우지 않아 MultiAI.bat 의 git pull 이 돌지 않는다 → 이 기기가 앱을 켤 때와 일을 보내기 직전에 맞춘다.
SYNC_WHY = {"same": "같은 판", "updated": "최신으로 맞춤", "busy": "작업 중이라 맞추지 않음", "differs": "맞추지 않음",
            "local_changes": "작업자에 고친 파일이 있어 덮어쓰지 않음", "other_branch": "작업자가 main 브랜치가 아님",
            "not_published": "이 기기의 판이 공개 저장소에 없음", "not_behind": "작업자에 이 기기에 없는 커밋이 있음",
            "fetch_failed": "저장소에서 받지 못함", "merge_failed": "빨리 감기 실패", "no_git": "작업자 폴더가 git 저장소가 아님",
            "no_local": "이 기기의 판을 읽지 못함", "unreachable": "작업자에 접속하지 못함", "error": "확인 실패"}
_SYNC = {}


def code_head():
    """이 기기에서 도는 합의부 코드의 커밋 — git 저장소가 아니면 ''."""
    try:
        p = subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"], capture_output=True, timeout=20,
                           creationflags=(0x08000000 if os.name == "nt" else 0))
        return p.stdout.decode("ascii", "replace").strip() if p.returncode == 0 else ""
    except Exception:
        return ""


def worker_sync(name, hc, pull=True):
    """윈도 작업자의 합의부 코드를 이 기기의 커밋에 맞춘다(빨리 감기만 · 고친 파일·다른 브랜치·앞선 커밋은 건드리지 않음).
       → dict(ok, state, line, want, head, host, at) · 꺼져 있거나 작업자 코드 칸이 없으면 None. pull=False = 대조만."""
    if not (_is_win(hc) and hc.get("ssh") and hc.get("multiai") and _truthy(conf("newpc_policy").get("code_sync", True))):
        return None
    want, d = code_head(), {}
    if not want:
        d = dict(state="no_local")
    else:
        rc, out, _ = ssh_call(hc["ssh"], "sync", dict(multiai=hc["multiai"], want=want, pull=bool(pull)), timeout=240, hc=hc)
        try:
            d = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1]) if rc == 0 else dict(state="unreachable")
        except Exception:
            d = dict(state="error")
    st = "busy" if d.get("state") == "differs" and not pull else d.get("state")
    ok, head = st in ("same", "updated"), str(d.get("head") or "")
    line = (f"작업자 코드 {want[:7]} — {SYNC_WHY[st]}" if ok else
            f"작업자 코드가 이 기기와 다름(이 기기 {want[:7] or '?'} · 작업자 {head[:7] or '?'}) — {SYNC_WHY.get(st, st)}")
    r = dict(ok=ok, state=st, line=line, want=want, head=head, was=d.get("was") or "", host=name, at=time.strftime("%m-%d %H:%M"))
    _SYNC.clear()
    _SYNC.update(r)
    return r


def sync_state():
    """마지막 코드 대조 결과(화면·API 용) — 아직 없으면 None."""
    return dict(_SYNC) or None


def sync_worker_now():
    """작업자가 비어 있으면 맞추고, 바쁘면 대조만 한다. 대상이 없거나 꺼져 있으면 None."""
    name = conf("placement").get("tool_host") or ""
    hc = host_cfg(name)
    if not name or name.upper() == host() or not _is_win(hc):
        return None
    with _WIN_SEM:
        return worker_sync(name, hc, pull=not newpc_busy(name, hc).get("busy"))


def keep_worker_synced(log, every=1800, wait=time.sleep):
    """앱이 켜져 있는 동안 — 켤 때 1회, 그 뒤 every 초마다. 이미 이 기기의 판과 같으면 접속하지 않고 넘어간다.
       바빠서 못 맞춘 작업자는 비는 대로 따라온다. 같은 사유는 한 번만 적는다. 대상이 없거나 꺼져 있으면 끝낸다."""
    last = None
    while True:
        try:
            if not (_SYNC.get("ok") and _SYNC.get("want") == code_head()):
                r = sync_worker_now()
                if not r:
                    return
                if r["line"] != last:
                    log(("" if r["ok"] else "[주의] ") + r["line"])
                last = r["line"]
        except Exception as e:
            log(f"작업자 코드 맞춤 실패({type(e).__name__}: {e})")
        wait(every)


def _sync_before(where, hc):
    """일을 보내기 직전(한 번에 1건 잠금 안) — 어긋나도 일은 보내고 사유 줄에 드러낸다."""
    r = worker_sync(where.get("host"), hc, pull=not (where.get("busy") or {}).get("busy"))
    return dict(where, code_sync=r, why=(where.get("why") or "") + (" · " if r["ok"] else " · ⚠ ") + r["line"]) if r else where


def _untar_b64(out, dst_dir):
    """윈도 작업자 pull 응답(b64 tar 1줄) → dst_dir 에 풀기(절대경로·.. 거부) → 받은 파일 수."""
    try:
        tb = base64.b64decode(out.decode("ascii", "replace").strip().splitlines()[-1])
    except Exception:
        return 0
    got = 0
    with tarfile.open(fileobj=io.BytesIO(tb), mode="r:") as t:
        for m in t.getmembers():
            if not m.isfile() or m.name.startswith(("/", "..", "\\")) or ".." in re.split(r"[\\/]", m.name) or ":" in m.name:
                continue
            dst = os.path.join(dst_dir, m.name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with t.extractfile(m) as fh, open(dst, "wb") as fo:
                fo.write(fh.read())
            got += 1
    return got


def _run_unit_win(unit, where, hc, cwd, cmd, to, t0):
    tgt = where["ssh"]
    rdir = f"~/council_worker/{unit.get('run_id') or 'run'}_{unit.get('label') or 'w'}"
    base = dict(worker=where["host"], worker_where="remote", remote_dir=rdir, placement_why=where.get("why", ""))
    if where.get("code_sync"):
        base["code_sync"] = where["code_sync"]
    rc, out, err = ssh_call(tgt, "push", dict(dir=rdir), stdin=base64.b64encode(_tar_dir(cwd)), timeout=300, hc=hc)
    if rc != 0:
        return dict(base, ran=False, rc=None, sec=round(time.time() - t0, 1), timeout=False, tail=f"작업자 보내기 실패: {err[:200]}", out="")
    env_pass = (_ce().r5m_conf("eng") or {}).get("env_pass") or []
    rc, out, err = ssh_call(tgt, "run", dict(dir=rdir, timeout=to, cmd=cmd, env_pass=env_pass), timeout=to + 90, hc=hc)
    try:
        v = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        v = dict(rc=None, sec=0, timeout=False, tail=f"작업자 실행 응답 못 읽음: {err[:200]}", out="")
    rc2, tb, err2 = ssh_call(tgt, "pull", dict(dir=rdir, sub=unit.get("out_sub") or "."), timeout=300, hc=hc)
    got = _untar_b64(tb, os.path.join(cwd, unit.get("out_sub") or ".")) if rc2 == 0 else 0
    v.update(base, ran=True, pulled=got, sec_total=round(time.time() - t0, 1))
    if rc2 != 0 or not got:                             # 당겨오기 실패 = 통과로 세지 않음(산출물이 서버에 없다)
        v.update(rc=v.get("rc") if v.get("rc") not in (0,) else None,
                 tail=(v.get("tail") or "") + f"\n[작업자 당겨오기 실패 — rc {rc2} · {str(err2)[:160]}]")
    return v


def remote_pipeline(form, entry, gd, letter, job, where):
    """Design 영상·PPT 출품 1건을 윈도 작업자(새PC)의 같은 파이프라인(새PC MultiAI 의 video/pptx_pipeline)으로 →
       산출 entry_<안>.* 를 gallery(gd)로 당김 → 파이프라인 결과 dict(+worker·sec_total). 작업자 쓰기 = ~/council_worker/<run> 안."""
    t0 = time.time()
    hc = host_cfg(where.get("host"))
    jid = str((job or {}).get("id") or "x")
    base = dict(worker=where.get("host"), worker_where="remote")
    if not (_is_win(hc) and where.get("where") == "remote" and hc.get("multiai")):
        return dict(base, err="작업자 길 없음(hosts 칸 os=windows·multiai)", mok=False, mdefects=["작업자 길 없음"])
    with _WIN_SEM:
        w2 = _recheck(where, hc)
        if w2.get("where") != "remote":
            return dict(base, worker_where=w2.get("where"), err=w2.get("why", ""), mok=False, mdefects=["새PC 바쁨 — 렌더 안 함"])
        w2 = _sync_before(w2, hc)
        if form == "video" and on(job, "video_sync"):   # 회차 5U — 값 칸을 실어 보냄(작업자는 호출 칸을 모른다)
            entry = dict(entry, sync=_sync_conf(job))
        r = _remote_pipeline(form, entry, gd, letter, jid, w2, hc, base, t0)
        if w2.get("code_sync"):
            r["code_sync"] = w2["code_sync"]
        return r


def _remote_pipeline(form, entry, gd, letter, jid, where, hc, base, t0):
    st = os.path.join(local_media_root(), "remote_in", f"{jid}_{letter}")
    os.makedirs(st, exist_ok=True)
    _ce()._w(os.path.join(st, "entry.json"), json.dumps(dict(code=entry.get("code") or "", script=entry.get("script") or "",
                                                             **({"sync": entry["sync"]} if entry.get("sync") else {})), ensure_ascii=False))
    rdir = f"~/council_worker/{jid}_{letter}_{form}"
    rc, out, err = ssh_call(where["ssh"], "push", dict(dir=rdir), stdin=base64.b64encode(_tar_dir(st)), timeout=300, hc=hc)
    if rc != 0:
        return dict(base, err=f"작업자 보내기 실패: {err[:200]}", mok=False, mdefects=["작업자 보내기 실패"], sec_total=round(time.time() - t0, 1))
    rc, out, err = ssh_call(where["ssh"], "pipe", dict(dir=rdir, form=form, letter=letter, job_id=jid, multiai=hc["multiai"],
                                                    util_pct=conf("newpc_busy").get("gpu_util_pct"), min_free_mb=conf("newpc_busy").get("gpu_min_free_mb")),
                            timeout=int(conf("render_timeout") or 600) + 180, hc=hc)
    try:
        r = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        r = dict(err=f"작업자 응답 못 읽음: {(err or '')[:200]}", mok=False, mdefects=["작업자 응답 없음"])
    rc2, tb, err2 = ssh_call(where["ssh"], "pull", dict(dir=rdir, sub=".", prefix=f"entry_{letter}"), timeout=300, hc=hc)
    got = _untar_b64(tb, gd) if rc2 == 0 else 0
    r.update(base, pulled=got, remote_dir=rdir, sec_total=round(time.time() - t0, 1))
    miss = [r.get(x) for x in ("video", "pptx", "png") if r.get(x) and not os.path.isfile(os.path.join(gd, str(r.get(x))))]
    if rc2 != 0 or not got or miss:                     # 당겨오기 실패 = 통과로 세지 않음
        r.update(mok=False, mdefects=list(r.get("mdefects") or []) + ["작업자 당겨오기 실패"],
                 err=(r.get("err") or "") + f" 당겨오기 실패(rc {rc2} · 없음 {miss[:3]} · {str(err2)[:120]})")
    return r


class _gpu_peak_thread:
    """로컬 실행 동안 GPU 메모리 최고치(모든 장 합 · MB) — nvidia-smi 2초 간격 · 없으면 None."""
    def __init__(self):
        self.peak, self.base, self._stop = None, None, threading.Event()
        self.gp = shutil.which("nvidia-smi")
        if self.gp:
            self.base = self._read()
            self.th = threading.Thread(target=self._loop, daemon=True)
            self.th.start()

    def _read(self):
        rc, out, _ = _run([self.gp, "--query-gpu=memory.used", "--format=csv,noheader,nounits"], 10)
        try:
            return sum(float(x) for x in (out or "").split())
        except ValueError:
            return None

    def _loop(self):
        while not self._stop.wait(2):
            v = self._read()
            if v is not None:
                self.peak = max(self.peak or 0, v)

    def stop(self):
        self._stop.set()
        if self.peak is None or self.base is None:
            return None
        return dict(peak_mb=self.peak, base_mb=self.base, delta_mb=round(self.peak - self.base, 0))


# ================================================================== STEP 3·4 — 산출물 기계 점검 · 대표 프레임 · 미리보기
MEDIA_EXT = (".mp4", ".webm", ".mov", ".mkv", ".gif", ".avi")


def inspect(path):
    """ffprobe — 길이·해상도·프레임 수·오디오 유무 + 빈(검은) 프레임 비율 + 디코드 오류 줄. 못 하면 err."""
    fp, ff = find_tool("ffprobe"), find_tool("ffmpeg")
    if not fp or not os.path.isfile(path):
        return dict(err="ffprobe 없음" if not fp else "파일 없음")
    rc, out, _ = _run([fp, "-v", "error", "-show_streams", "-show_format", "-count_packets", "-of", "json", path], 120)
    try:
        j = json.loads(out[out.index("{"):])
    except Exception:
        return dict(err=f"ffprobe 읽기 실패 {out[-120:]}")
    vs = [s for s in j.get("streams") or [] if s.get("codec_type") == "video"]
    au = [s for s in j.get("streams") or [] if s.get("codec_type") == "audio"]
    dur = _num((j.get("format") or {}).get("duration")) or _num((vs[0] if vs else {}).get("duration"))
    r = dict(duration=round(dur, 2) if dur else None, width=(vs[0] if vs else {}).get("width"), height=(vs[0] if vs else {}).get("height"),
             frames=int((vs[0] if vs else {}).get("nb_read_packets") or 0), audio=bool(au), size_mb=round(os.path.getsize(path) / 1048576, 2),
             vcodec=(vs[0] if vs else {}).get("codec_name"))
    if ff and dur:
        rc, o, _ = _run([ff, "-v", "info", "-hide_banner", "-i", path, "-vf", "blackdetect=d=0.04:pix_th=0.06", "-an", "-f", "null", "-"], 300)
        bl = sum(_num(m) or 0 for m in re.findall(r"black_duration:([\d.]+)", o or ""))
        r["blank_ratio"] = round(min(1.0, bl / dur), 3)
        r["err_lines"] = len([l for l in (o or "").splitlines() if re.search(r"\berror\b|corrupt|invalid data", l, re.I)])
    return r


def judge_media(ins, spec=None):
    """산출물 점검 판정 — spec {sec, tol, width, height, audio} 와 대조 → (ok, 결함 목록)."""
    spec = spec or {}
    mc = conf("media_check")
    bad = []
    if ins.get("err"):
        return False, [ins["err"]]
    if not ins.get("duration"):
        bad.append("길이 0")
    if spec.get("sec") and ins.get("duration") and abs(ins["duration"] - float(spec["sec"])) > float(spec.get("tol") or mc.get("dur_tol") or 0.6):
        bad.append(f"길이 {ins['duration']}s ≠ {spec['sec']}s")
    if spec.get("width") and (ins.get("width"), ins.get("height")) != (spec["width"], spec.get("height") or spec["width"]):
        bad.append(f"해상도 {ins.get('width')}×{ins.get('height')} ≠ {spec['width']}×{spec.get('height') or spec['width']}")
    if spec.get("audio") and not ins.get("audio"):
        bad.append("오디오 없음")
    if (ins.get("blank_ratio") or 0) > float(mc.get("blank_max") or 0.5):
        bad.append(f"빈 프레임 {ins['blank_ratio']:.0%}")
    if ins.get("err_lines"):
        bad.append(f"디코드 오류 {ins['err_lines']}줄")
    if (ins.get("size_mb") or 0) > float(conf("max_mb") or 500):
        bad.append(f"크기 {ins['size_mb']}MB > 상한")
    if spec.get("sync"):                                # 회차 5U — 말 잘림 · 자막 시각 어긋남 · 자막 잔존
        import council_sync
        y = spec["sync"]
        ins["sync"], b2 = council_sync.check(ins.get("duration"), y["speech"], y["cue"], y.get("starts"), y.get("conf"))
        bad += b2
    return (not bad), bad


def frames6(path, out_dir, label, n=6):
    """대표 프레임 6장(고른 간격) + 한 장짜리 띠(contact sheet) → dict(frames=[파일명], strip=파일명)."""
    ff = find_tool("ffmpeg")
    ins = inspect(path)
    dur = ins.get("duration") or 0
    os.makedirs(out_dir, exist_ok=True)
    got = []
    if ff and dur:
        for i in range(n):
            t = max(0.0, min(dur - 0.05, dur * (i + 0.5) / n))
            dst = os.path.join(out_dir, f"{label}_f{i + 1}.jpg")
            _run([ff, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4", dst], 60)
            if os.path.isfile(dst):
                got.append(os.path.basename(dst))
    strip = ""
    if got:
        try:
            from PIL import Image
            ims = [Image.open(os.path.join(out_dir, g)).convert("RGB") for g in got]
            w, h = ims[0].size
            cols = 3
            sheet = Image.new("RGB", (w * cols, h * ((len(ims) + cols - 1) // cols)), (255, 255, 255))
            for i, im in enumerate(ims):
                sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
            strip = f"{label}_strip.png"
            sheet.save(os.path.join(out_dir, strip))
        except Exception:
            strip = ""
    return dict(frames=got, strip=strip, inspect=ins)


def preview(path, out_dir, label):
    """저해상 미리보기(480px · h264 · 소리 유지) → 파일명 또는 ''."""
    ff = find_tool("ffmpeg")
    if not ff:
        return ""
    px = int(conf("media_check").get("preview_px") or 480)
    dst = os.path.join(out_dir, f"{label}_preview.mp4")
    _run([ff, "-y", "-loglevel", "error", "-i", path, "-vf", f"scale={px}:-2", "-c:v", "libx264", "-crf", "32", "-preset", "veryfast",
          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k", dst], 300)
    return os.path.basename(dst) if os.path.isfile(dst) else ""


def find_media(root, since=0.0):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if x not in (".git", ".council_tmp", "node_modules")]
        for f in fns:
            p = os.path.join(dp, f)
            if f.lower().endswith(MEDIA_EXT) and os.path.getmtime(p) >= since:
                out.append(p)
    return sorted(out, key=os.path.getmtime, reverse=True)


def eng_media_eval(cwd, work_dir, label, spec, since):
    """Engineers media·3d — 좌석 사본에서 새로 생긴 영상 → 점검 + 대표 프레임 6장 + 미리보기 → dict(ok, defects, ...)."""
    vids = find_media(cwd, since)
    if not vids:
        return dict(ok=False, defects=["산출 영상 없음"], file="", frames=[], strip="", preview="")
    v = vids[0]
    fr = frames6(v, work_dir, f"eng_{label}")
    ok, bad = judge_media(fr["inspect"], spec)
    return dict(ok=ok, defects=bad, file=os.path.relpath(v, cwd).replace("\\", "/"), frames=["work/" + x for x in fr["frames"]],
                strip=("work/" + fr["strip"]) if fr["strip"] else "", preview=("work/" + preview(v, work_dir, f"eng_{label}")) if v else "",
                inspect=fr["inspect"])


def sim_eval(out, expect):
    """Engineers sim — 출력의 「이름 = 값」을 기대값·허용 오차와 대조(보존량 포함) → (ok, rows)."""
    rows = _ce().check_expect(out, expect)
    return (bool(rows) and all(r["ok"] for r in rows)), rows


# ================================================================== STEP 4 — Design 영상·PPT 출품
_MBLK = re.compile(r"(?ms)^#{2,4}\s*출품\s*(\d+)\s*[—\-–:]?\s*(.*?)\n(.*?)(?=^#{2,4}\s*출품\s*\d+|\Z)")


def parse_media_entries(text, form, cap):
    """video = ```html(움직이는 장면) + ```text(대본 — 음성·자막) · pptx = ```python(python-pptx 로 deck.pptx 를 만드는 스크립트)."""
    out = []
    for m in _MBLK.finditer(text or ""):
        body = m.group(3)
        codes = dict((k.lower(), v.strip()) for k, v in re.findall(r"```(\w+)?\s*\n(.*?)```", body, re.S))
        intent = re.sub(r"\s+", " ", re.sub(r"```.*?```", "", body, flags=re.S)).strip()[:300]
        if form == "video" and codes.get("html") and "<" in codes["html"]:
            out.append(dict(title=m.group(2).strip()[:80] or f"출품 {m.group(1)}", intent=intent, code=codes["html"],
                            script=codes.get("text") or codes.get("txt") or ""))
        elif form == "pptx" and (codes.get("python") or codes.get("py")):
            out.append(dict(title=m.group(2).strip()[:80] or f"출품 {m.group(1)}", intent=intent, code=codes.get("python") or codes.get("py")))
    return out[:cap]


def media_entry_prompt(role, task, n, form, assumed, recipe_block="", extra=""):
    vc = conf("video")
    pc = conf("pptx")
    if form == "video":
        spec = (f"{vc['sec']}초 정사각 {vc['size']}×{vc['size']} 카드뉴스 영상. 장면 = HTML 하나(인라인 CSS·JS 애니메이션 · 외부 파일·네트워크 없이 · "
                f"시스템 글꼴 — 'Malgun Gothic' 등) — 페이지를 연 순간부터 {vc['sec']}초 동안 움직인다(기계가 그대로 녹화). "
                "대본 = 한국어 내레이션 2~4문장(기계가 음성으로 읽고 받아쓰기로 자막을 붙인다 · 길이는 영상 길이 안)")
        fmt = "```html\n<장면 HTML 전문>\n```\n```text\n<대본>\n```"
    else:
        spec = (f"PPT 양식 {pc['pages']}쪽 — python-pptx 스크립트(같은 폴더에 deck.pptx 를 만든다 · 16:9 · 글상자는 편집 가능하게 — 글을 그림으로 굽지 않는다 · "
                "외부 파일·네트워크 없이 · 색·서체·여백이 쪽마다 일관)")
        fmt = "```python\n<deck.pptx 를 만드는 스크립트 전문>\n```"
    return ((role + "\n\n") if role else "") + (
        f"[브리프]\n{task}\n\n" + ("[가정한 것 — 브리프에 없어서 정함]\n" + "\n".join("- " + a for a in assumed) + "\n\n" if assumed else "")
        + (recipe_block + "\n\n" if recipe_block else "")
        + (extra + "\n\n" if extra else "")
        + f"[출품] 이 브리프에 맞는 출품작 {n}점을 낸다 — 꼴: {spec}. 서로 다른 방향으로.\n"
        "★기존 로고·캐릭터·작품·브랜드를 본뜨지 않는다(본뜸은 실격). 브리프가 정하지 않은 것은 스스로 정하고 「가정:」 한 줄로 밝힌다.\n"
        "[내는 꼴 — 기계가 읽는다] 출품마다:\n### 출품 1 — <제목>\n<의도 한두 줄 · 가정: …>\n" + fmt
        + "\n(파일을 만들 필요 없다 — 답 글의 코드 블록만 기계가 거둔다.)")


MEDIA_JUDGE_EXTRA = {"video": ("리듬", "움직임·리듬(컷·속도·음성과 맞물림)"), "pptx": ("편집", "양식 일관성·편집 가능성(쪽마다 같은 틀 · 글이 글상자로 남는가)")}


def media_judge_prompt(role, task, items, form):
    ex, exd = MEDIA_JUDGE_EXTRA[form]
    L = [((role + "\n\n") if role else ""),
         "[심사 — 익명 전시] 작업 폴더에 출품작 그림(PNG)이 있다. " + ("영상은 대표 프레임 6장을 한 장에 모은 띠다(시간 순 · 왼→오른, 위→아래)."
                                                         if form == "video" else "PPT 는 쪽 그림을 한 장에 모은 띠다(쪽 순).")
         + " 작가는 가려져 있고 순서는 무작위다. 각 파일을 직접 열어 보고 채점하라.\n", f"[브리프]\n{task}\n\n[출품]\n"]
    for x in items:
        L.append(f"- 출품 {x['letter']}: `{x['png']}`" + (f" · 기계 점검: {x['mcheck']}" if x.get("mcheck") else "")
                 + (f" · 의도: {x['intent'][:160]}" if x.get("intent") else "") + "\n")
    L.append(f"\n[채점 6항 — 각 1~5] 적합 · 가독 · 독창 · 일관 · 제작 · {ex}({exd}). 실격 = 본뜸 또는 브리프 위반(이유 필수).\n"
             f"[내는 꼴 — 기계가 읽는다] 출품마다 한 줄:\n출품 A | 적합 4 | 가독 5 | 독창 3 | 일관 4 | 제작 5 | {ex} 4 | 실격 아니오 | 평: <한 줄>\n"
             "(실격이면 「실격 예 — 본뜸: <무엇>」 또는 「실격 예 — 위반: <무엇>」) · 그림을 열지 못했으면 「출품 A | 열지 못함」.")
    return "".join(L)


_MJL = re.compile(r"출품\s*([A-Z]\d?)\s*\|\s*적합\s*(\d)\s*\|\s*가독\s*(\d)\s*\|\s*독창\s*(\d)\s*\|\s*일관\s*(\d)\s*\|\s*제작\s*(\d)\s*\|\s*(?:리듬|편집)\s*(\d)"
                  r"\s*\|\s*실격\s*(예|아니오)([^|]*)\|?\s*(?:평\s*[:：]\s*(.*))?")


def parse_media_judge(text):
    out = {}
    for m in _MJL.finditer(text or ""):
        sc = [int(m.group(i)) for i in range(2, 8)]
        out[m.group(1)] = dict(scores=sc, total=sum(sc), dq=(m.group(8) == "예"),
                               dq_why=re.sub(r"\s+", " ", m.group(9) or "").lstrip("—- ").strip()[:200], note=re.sub(r"\s+", " ", m.group(10) or "").strip()[:240])
    return out


def media_fix_prompt(role, task, g, form, notes, extra=""):
    """결선 고침 1회 — 같은 꼴(영상 = html + 대본 · PPT = python)로 다시 낸다."""
    code = g.get("code") or ""
    blk = (f"```html\n{code}\n```\n```text\n{g.get('script', '')}\n```" if form == "video" else f"```python\n{code}\n```")
    fmt = ("```html\n<장면 HTML 전문>\n```\n```text\n<대본>\n```" if form == "video" else "```python\n<deck.pptx 를 만드는 스크립트 전문>\n```")
    return ((role + "\n\n") if role else "") + (
        f"[결선 — 고침 1회] 네 출품 「{g['title']}」이 결선에 올랐다. 아래 심사평·기계 점검을 반영해 한 번 고쳐 낸다(방향은 유지).\n[브리프]\n{task}\n"
        + (extra + "\n" if extra else "") +
        f"[심사평]\n{notes}\n[기계 점검]\n{g.get('mcheck') or '—'}\n[원 출품]\n{blk}\n"
        f"[내는 꼴] ### 출품 1 — {g['title']} (고침)\n<고친 점 한 줄>\n{fmt}")


def draft_export(job, gd, win, gj):
    """6-1 끝 — 최우수 영상을 초안 폴더 `<draft_dir>/<날짜>_<run>/` 로 사본(발행·업로드 없음). → 경로 또는 사유.
       초안 폴더 = 환경 변수 MULTIAI_DRAFT_DIR > settings.json draft_dir · 없으면 run 폴더에만 둔다."""
    base = os.environ.get("MULTIAI_DRAFT_DIR") or _cm()._S().expand(_cm()._S().get("draft_dir", ""))
    if not base or not os.path.isdir(base):
        return dict(ok=False, why=f"초안 폴더 없음({base or 'settings.json draft_dir 빈 값'}) — run 폴더에만")
    d = os.path.join(base, f"{datetime.date.today():%Y%m%d}_{gj.get('run_id')}")
    os.makedirs(d, exist_ok=True)
    got = []
    for k in ("video", "preview", "png"):
        f = win.get(k)
        if f and os.path.isfile(os.path.join(gd, f)):
            shutil.copy2(os.path.join(gd, f), os.path.join(d, f))
            got.append(f)
    note = [f"# 합의부 Design 영상 초안 — run {gj.get('run_id')}", "", "> ★초안(발행 없음 · 브랜드 자산 등록 아님) · 사람이 눈으로 확인한 뒤 쓸지 정한다", "",
            f"- 출품 {win.get('letter')} 「{win.get('title')}」 · 평균 {win.get('mean')}/30 · 기계 점검 {win.get('mcheck') or '—'}",
            f"- 실행 기기 {host()} · 갤러리 `/gallery/{gj.get('run_id')}`", "", "## 대본", "", win.get("script") or "(없음)", ""]
    with open(os.path.join(d, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(note))
    return dict(ok=True, dir=d, files=got)


def align_script(script, segs):
    """자막 글은 대본에서(맞춤법 그대로) · 시각은 받아쓰기에서 — 문장마다 글자 수 비례로 말한 구간에 나눈다."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?。…])\s+|\n+", script or "") if s.strip()]
    if not sents or not segs:
        return segs
    t0, t1 = segs[0]["start"], segs[-1]["end"]
    tot = sum(len(s) for s in sents) or 1
    out, cur = [], t0
    for s in sents:
        dur = (t1 - t0) * len(s) / tot
        out.append(dict(start=round(cur, 2), end=round(cur + dur, 2), text=s))
        cur += dur
    return out


def tts(script, out_mp3, voice=None, rate=""):
    """edge-tts(무료 · 온라인) → mp3. → (ok, sec, 쪽지)."""
    rc, o, sec = _run([sys.executable, "-m", "edge_tts", "--voice", voice or conf("video")["voice"]]
                      + ([f"--rate={rate}"] if rate else []) + ["--text", script, "--write-media", out_mp3], 120)
    return (rc == 0 and os.path.isfile(out_mp3)), sec, o[-160:]


_WH = {}


def _cuda_dlls():
    """윈도 — pip 묶음 nvidia-cublas-cu12·nvidia-cudnn-cu12 의 bin 을 DLL 경로에(없으면 그대로 · CPU 로 떨어진다)."""
    if os.name != "nt":
        return
    try:
        import nvidia
        for root in list(nvidia.__path__):
            for b in glob.glob(os.path.join(root, "*", "bin")):
                try:
                    os.add_dll_directory(b)
                except OSError:
                    pass
                if b not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass


def transcribe(path, model=None, words=False):
    """faster-whisper — GPU(cuda · int8_float16) 먼저, 안 되면 CPU(int8). → dict(text, segments, device, sec)."""
    t0 = time.time()
    model = model or conf("video").get("whisper_model") or "base"
    _cuda_dlls()
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        return dict(err=f"faster-whisper 없음 {type(e).__name__}")
    audio = path
    ff = find_tool("ffmpeg")
    if ff:                                  # PyAV 19 은 faster-whisper 1.2.1 의 metadata_errors 인자를 없앴다(12-18 실측) — ffmpeg 로 16kHz 파형을 직접
        try:
            import numpy as np
            p = subprocess.run([ff, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=120)
            if p.returncode == 0 and p.stdout:
                audio = np.frombuffer(p.stdout, dtype=np.float32).copy()
        except Exception:
            audio = path
    last = ""
    for dev, ct in (("cuda", "int8_float16"), ("cpu", "int8")):
        try:
            key = (model, dev)
            if key not in _WH:
                _WH[key] = WhisperModel(model, device=dev, compute_type=ct)
            segs, info = _WH[key].transcribe(audio, language="ko", vad_filter=False, **(dict(word_timestamps=True) if words else {}))
            if words:                                   # 회차 5U — 단어 시각도
                segs = list(segs)
                wl = [(round(float(w.start), 3), round(float(w.end), 3), w.word) for s in segs for w in (s.words or [])]
            segs = [dict(start=round(s.start, 2), end=round(s.end, 2), text=s.text.strip()) for s in segs]
            return dict(text=" ".join(s["text"] for s in segs).strip(), segments=segs, device=dev, sec=round(time.time() - t0, 1),
                        **(dict(words=wl) if words else {}))
        except Exception as e:
            last = (last + " / " if last else "") + f"{dev}: {type(e).__name__}: {str(e)[:120]}"
            continue
    return dict(err=last, sec=round(time.time() - t0, 1))


def _srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(segments):
    return "\n".join(f"{i + 1}\n{_srt_time(s['start'])} --> {_srt_time(s['end'])}\n{s['text']}\n" for i, s in enumerate(segments))


def similar(a, b):
    """대본 ↔ 받아쓰기 글자 일치율(공백·문장부호 빼고) — 0~1."""
    import difflib
    n = lambda s: re.sub(r"[\s\W_]+", "", s or "")
    a, b = n(a), n(b)
    return round(difflib.SequenceMatcher(None, a, b).ratio(), 3) if a and b else 0.0


def record_html(html_path, out_webm_dir, sec, size, timeout=180):
    """Playwright 로 HTML 장면을 sec 초 녹화(별도 프로세스) → webm 경로 또는 ''."""
    code = ("import sys,os\nfrom playwright.sync_api import sync_playwright as s\nh,o,sec,sz=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4])\n"
            "with s() as p:\n b=p.chromium.launch()\n c=b.new_context(viewport={'width':sz,'height':sz},record_video_dir=o,record_video_size={'width':sz,'height':sz})\n"
            " pg=c.new_page();pg.goto('file:///'+h.replace(os.sep,'/'));pg.wait_for_timeout(int(sec*1000)+400);pg.close();c.close();b.close()\n")
    os.makedirs(out_webm_dir, exist_ok=True)
    before = set(os.listdir(out_webm_dir))
    rc, o, _ = _run([sys.executable, "-c", code, html_path, out_webm_dir, str(sec), str(size)], timeout)
    new = [f for f in os.listdir(out_webm_dir) if f not in before and f.endswith(".webm")]
    return os.path.join(out_webm_dir, new[0]) if new else ""


SUB_STYLE = "FontName=Malgun Gothic,FontSize=13,PrimaryColour=&H00F0EBE1,OutlineColour=&H00232A29,BorderStyle=1,Outline=2,MarginV=28"


def compose_video(webm, mp3, srt_path, out_mp4, sec, fps=30):
    """녹화 + 음성 + 자막(번인) → mp4(h264 · 첫 0.4초 로딩 잘라냄). 자막 필터가 안 되면 자막 없이 다시."""
    ff = find_tool("ffmpeg")
    if not ff:
        return False, "ffmpeg 없음"
    base = [ff, "-y", "-loglevel", "error", "-ss", "0.4", "-i", webm] + (["-i", mp3] if mp3 else [])
    tail = ["-t", str(sec), "-r", str(fps), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20"] + (["-c:a", "aac", "-b:a", "128k", "-af", "apad"] if mp3 else []) + [out_mp4]
    if srt_path and os.path.isfile(srt_path):
        d, f = os.path.split(srt_path)
        sty = SUB_STYLE
        rc, o, _ = _run(base + ["-vf", f"subtitles={f}:force_style='{sty}'"] + tail, 600, cwd=d)
        if rc == 0 and os.path.isfile(out_mp4):
            return True, "자막 번인"
    rc, o, _ = _run(base + tail, 600)
    return (rc == 0 and os.path.isfile(out_mp4)), ("자막 없이" if srt_path else "") + ("" if rc == 0 else f" · {o[-160:]}")


def entry_extra(job, form):
    """출품·고침 지시문에 덧붙이는 글(회차 5U) — 시각 맞춤 + 스타일 규칙. 둘 다 끄면 ''(바이트 같음)."""
    out = []
    if form == "video" and on(job, "video_sync"):
        import council_sync
        out.append(council_sync.brief(float(conf("video")["sec"]), _sync_conf(job)))
    if form == "video" and on(job, "style_rules"):
        import council_style
        out.append(council_style.block(council_style.load(conf("style_rules").get("file"))))
    return "\n\n".join(x for x in out if x)


def style_check(job, gd, r):
    """회차 5U — 스타일 규칙 파일로 출품을 잰 값(결함으로 세지 않고 심사 글에도 싣지 않는다 · gallery.json 의 style 칸에만)."""
    import council_style
    d = council_style.load(conf("style_rules").get("file"))
    fit = ((r.get("check") or {}).get("scenes") or {}).get("fitted")
    srt_p = os.path.join(gd, os.path.splitext(r["video"])[0] + ".srt")
    return council_style.check(d, council_style.measure(os.path.join(gd, r["video"]), srt_p, float(conf("video_sync")["fade"]) if fit else None))


def _sync_conf(job):
    import council_sync
    return council_sync.resolve(job)


def video_pipeline(entry, gd, letter, job=None):
    """6-1 영상 길 — 대본 → 음성(edge-tts) → 장면 녹화(HTML · Playwright) → 받아쓰기 자막(faster-whisper · 대본 대조) → 렌더(ffmpeg) → 점검."""
    sy = entry.get("sync") or (on(job, "video_sync") and _sync_conf(job))
    if sy:                                              # 회차 5U — 시각 맞춤 길(기본 끔)
        import council_sync
        return council_sync.pipeline(entry, gd, letter, job, sy)
    vc = conf("video")
    sec, size = float(vc["sec"]), int(vc["size"])
    t0 = time.time()
    st = []
    hp = os.path.join(gd, f"entry_{letter}.html")
    _ce()._w(hp, entry["code"])
    mp3 = os.path.join(gd, f"entry_{letter}.mp3")
    srt_p = os.path.join(gd, f"entry_{letter}.srt")
    r = dict(file=os.path.basename(hp), script=entry.get("script", ""))
    if entry.get("script"):
        ok, s, note = tts(entry["script"], mp3)
        st.append(f"음성 {'○' if ok else '✕'} {s}s")
        if ok:
            tr = transcribe(mp3)
            if tr.get("segments"):
                _ce()._w(srt_p, srt(align_script(entry["script"], tr["segments"])))
                r.update(asr_sim=similar(entry["script"], tr.get("text")), asr_device=tr.get("device"))
                st.append(f"자막 {tr.get('device')} 일치 {r['asr_sim']:.0%}")
            else:
                st.append(f"자막 ✕ {tr.get('err', '')[:60]}")
        else:
            mp3 = ""
    else:
        mp3 = ""
        st.append("대본 없음 — 소리 없이")
    webm = record_html(hp, os.path.join(local_media_root(), "rec", f"{(job or {}).get('id') or 'x'}_{letter}"), sec, size)   # 녹화 중간 파일 = Drive 밖
    st.append(f"녹화 {'○' if webm else '✕'}")
    out = os.path.join(gd, f"entry_{letter}.mp4")
    if webm:
        ok, note = compose_video(webm, mp3 if mp3 and os.path.isfile(mp3) else "", srt_p if os.path.isfile(srt_p) else "", out, sec, int(vc["fps"]))
        st.append(f"렌더 {'○' if ok else '✕'} {note}")
    if os.path.isfile(out):
        fr = frames6(out, gd, f"entry_{letter}")
        ok, bad = judge_media(fr["inspect"], dict(sec=sec, width=size, audio=bool(entry.get("script"))))
        r.update(video=os.path.basename(out), png=fr["strip"], frames=fr["frames"], preview=preview(out, gd, f"entry_{letter}"),
                 inspect=fr["inspect"], mok=ok, mdefects=bad)
    else:
        r.update(err="렌더 실패 — " + " · ".join(st), mok=False, mdefects=["렌더 실패"])
    r["mcheck"] = " · ".join(st) + (f" · 점검 {'통과' if r.get('mok') else '결함 ' + ', '.join(r.get('mdefects') or [])}")
    r["sec"] = round(time.time() - t0, 1)
    return r


_SOFFICE_LOCK = threading.Lock()


def pptx_pages(pptx, out_dir, px=None):
    """LibreOffice(헤드리스) PPTX → PDF → 쪽별 PNG(PyMuPDF). → dict(png=[파일명], pdf, sec, err)."""
    t0 = time.time()
    so = find_tool("soffice")
    os.makedirs(out_dir, exist_ok=True)
    if not so:
        return dict(png=[], err="LibreOffice 없음", sec=0)
    prof = "file:///" + os.path.join(local_media_root(), "_lo_profile").replace("\\", "/")
    with _SOFFICE_LOCK:                                 # LibreOffice 는 같은 프로필로 동시에 두 개 돌면 한쪽이 조용히 실패한다(회귀 실측) — 한 번에 하나
        rc, o, _ = _run([so, f"-env:UserInstallation={prof}", "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx], 300)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if not os.path.isfile(pdf):
        return dict(png=[], err=f"PDF 변환 실패 {o[-160:]}", sec=round(time.time() - t0, 1))
    out = []
    try:
        import fitz
        doc = fitz.open(pdf)
        px = px or int(conf("pptx").get("page_px") or 960)
        for i, pg in enumerate(doc):
            pm = pg.get_pixmap(matrix=fitz.Matrix(px / pg.rect.width, px / pg.rect.width))
            fn = os.path.splitext(os.path.basename(pptx))[0] + f"_p{i + 1}.png"
            pm.save(os.path.join(out_dir, fn))
            out.append(fn)
    except Exception as e:
        return dict(png=out, pdf=os.path.basename(pdf), err=f"쪽 그림 실패 {type(e).__name__}", sec=round(time.time() - t0, 1))
    return dict(png=out, pdf=os.path.basename(pdf), sec=round(time.time() - t0, 1))


def pptx_check(pptx):
    """python-pptx 기계 점검 — 쪽 수 · 글상자(편집 가능) 수 · 그림만 쪽 · 쓴 서체 수."""
    try:
        from pptx import Presentation
        pr = Presentation(pptx)
    except Exception as e:
        return dict(err=f"열기 실패 {type(e).__name__}")
    pages, txt_shapes, pic_only, fonts = 0, 0, 0, set()
    for sl in pr.slides:
        pages += 1
        t = [s for s in sl.shapes if getattr(s, "has_text_frame", False) and s.text_frame.text.strip()]
        txt_shapes += len(t)
        if not t:
            pic_only += 1
        for s in t:
            for p in s.text_frame.paragraphs:
                for r in p.runs:
                    if r.font.name:
                        fonts.add(r.font.name)
    return dict(pages=pages, text_boxes=txt_shapes, picture_only=pic_only, fonts=sorted(fonts)[:8], w=pr.slide_width, h=pr.slide_height)


def pptx_pipeline(entry, gd, letter, job=None):
    """PPT 출품 — 좌석 스크립트를 격리 사본에서 실행(허용 환경 · 시간 상한) → deck.pptx → 쪽 PNG → 띠 · 기계 점검."""
    t0 = time.time()
    wd = os.path.join(local_media_root(), "pptx_work", f"{(job or {}).get('id') or 'x'}_{letter}")   # 좌석 스크립트 실행 = Drive 밖 격리 자리
    if os.path.isdir(wd):
        shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd, exist_ok=True)
    sp = os.path.join(wd, "make_deck.py")
    _ce()._w(sp, entry["code"])
    _ce()._w(os.path.join(gd, f"entry_{letter}.py"), entry["code"])
    v = _ce().run_verify(f'"{sys.executable}" -X utf8 make_deck.py', wd, 120)
    cand = [os.path.join(wd, f) for f in os.listdir(wd) if f.lower().endswith(".pptx")]
    r = dict(file=f"entry_{letter}.py", run_rc=v.get("rc"), run_tail=(v.get("tail") or "")[-400:])
    if not cand:
        r.update(err="deck.pptx 없음 — " + (v.get("tail") or "")[-200:], mok=False, mdefects=["pptx 없음"], mcheck=f"스크립트 rc {v.get('rc')} · pptx 없음")
        return r
    dst = os.path.join(gd, f"entry_{letter}.pptx")
    shutil.copy2(cand[0], dst)
    pg = pptx_pages(dst, gd)
    ck = pptx_check(dst)
    strip = ""
    if pg.get("png"):
        try:
            from PIL import Image
            ims = [Image.open(os.path.join(gd, f)).convert("RGB") for f in pg["png"][:9]]
            w, h = 320, int(320 * ims[0].size[1] / ims[0].size[0])
            cols = 3
            sheet = Image.new("RGB", (w * cols, h * ((len(ims) + cols - 1) // cols)), (255, 255, 255))
            for i, im in enumerate(ims):
                sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
            strip = f"entry_{letter}_strip.png"
            sheet.save(os.path.join(gd, strip))
        except Exception:
            strip = ""
    want = int(conf("pptx").get("pages") or 5)
    bad = []
    if ck.get("pages") != want:
        bad.append(f"쪽 {ck.get('pages')} ≠ {want}")
    if ck.get("picture_only"):
        bad.append(f"글상자 없는 쪽 {ck['picture_only']}")
    if not pg.get("png"):
        bad.append("쪽 그림 실패")
    r.update(pptx=os.path.basename(dst), pages=pg.get("png") or [], png=strip, check=ck, mok=not bad, mdefects=bad,
             mcheck=f"{ck.get('pages')}쪽 · 글상자 {ck.get('text_boxes')} · 서체 {len(ck.get('fonts') or [])}" + (f" · 결함 {', '.join(bad)}" if bad else " · 통과"),
             sec=round(time.time() - t0, 1))
    return r


# ================================================================== STEP 6-2 — 레시피 원장(진화)
def recipes_path():
    try:
        v = _cm().A("vault_dir")(None)
    except Exception:
        v = ""
    if v and os.path.isdir(v):
        return os.path.join(v, "_state", "council", "media_recipes.jsonl")
    return os.path.join(HERE, "_runs", "media_recipes.jsonl")


def recipe_append(row, path=None):
    p = path or recipes_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    row = dict(row, at=row.get("at") or datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    with open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def recipe_read(path=None):
    rows = []
    try:
        with open(path or recipes_path(), encoding="utf-8") as fh:
            for ln in fh:
                try:
                    rows.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


def recipe_rows_from_gallery(job, gj, form):
    """Design 출품 → 레시피 행(도구·길이·색·서체·컷 리듬·음성·실행 기기 + 심사 점수). 사람 반응은 갤러리 단추가 뒤에 덧붙인다."""
    out = []
    for g in (gj.get("entries") or []) + (gj.get("finals") or []):
        code = ""
        try:
            with open(os.path.join(os.path.dirname(gj.get("_gd") or ""), "gallery", g.get("file") or ""), encoding="utf-8") as fh:
                code = fh.read()
        except OSError:
            pass
        cols = sorted(set(re.findall(r"#[0-9A-Fa-f]{6}\b", code)))[:8]
        fonts = sorted(set(m.strip(" '\"") for m in re.findall(r"font-family\s*:\s*([^;\"}<>\n]+)", code)))[:4]
        out.append(dict(kind="design", form=form, run_id=gj.get("run_id"), letter=g["letter"], seat=g.get("seat"), title=g.get("title"),
                        tool=("html+playwright+edge-tts+whisper+ffmpeg" if form == "video" else "python-pptx+libreoffice"),
                        sec=(g.get("inspect") or {}).get("duration"), colors=cols, fonts=fonts, voice=conf("video")["voice"] if form == "video" else "",
                        cuts=len(re.findall(r"@keyframes", code)), host=host(), score=g.get("mean"), dq=g.get("dq", False),
                        winner=(g["letter"] == gj.get("winner")), mok=g.get("mok"), intent=(g.get("intent") or "")[:160], ev="출품"))
    return out


def recipe_react(run_id, letter, reaction, note="", path=None):
    """사람 반응(채택·수정·버림) 1행 덧붙임 — 갤러리 단추."""
    if reaction not in ("채택", "수정", "버림"):
        raise ValueError("반응은 채택·수정·버림 중 하나")
    return recipe_append(dict(ev="반응", run_id=run_id, letter=letter, reaction=reaction, note=str(note or "")[:300], host=host()), path)


def recipe_board(path=None, form=""):
    """점수표 — 출품 행 + 반응을 합쳐 레시피별(run·출품) 점수·반응. 최신 반응이 이긴다."""
    rows = recipe_read(path)
    react = {}
    for r in rows:
        if r.get("ev") == "반응":
            react[(r.get("run_id"), r.get("letter"))] = r
    board = []
    for r in rows:
        if r.get("ev") != "출품" or (form and r.get("form") != form):
            continue
        rr = react.get((r.get("run_id"), r.get("letter")))
        board.append(dict(r, reaction=(rr or {}).get("reaction", ""), reaction_note=(rr or {}).get("note", "")))
    rank = {"채택": 2, "수정": 1, "": 0, "버림": -2}
    board.sort(key=lambda x: (-(rank.get(x.get("reaction"), 0)), -(x.get("score") or 0)))
    return board


def recipe_block(job, form, path=None):
    """다음 출품 지시문 머리 — 「상위 레시피 3 · 최근 사람 수정 3 · 스타일 레퍼런스 요지」. 값 칸 끔이면 ''(바이트 같음)."""
    if not on(job, "recipe_memory"):
        return ""
    c = conf("recipe_memory")
    b = [x for x in recipe_board(path, form) if not x.get("dq") and x.get("reaction") != "버림"][:int(c.get("top") or 3)]
    ed = [x for x in reversed(recipe_read(path)) if x.get("ev") == "반응" and x.get("reaction") == "수정"][:int(c.get("recent_edits") or 3)]
    if not b and not ed:
        return ""
    L = ["[참고 — 지난 출품 레시피(사람 반응·심사 점수 순 · 따를 의무 없음 · 본뜨지 말 것)]"]
    for x in b:
        L.append(f"- {x.get('title')}: 색 {' '.join(x.get('colors') or [])} · 서체 {', '.join(x.get('fonts') or []) or '—'} · 길이 {x.get('sec') or '—'}s · "
                 f"점수 {x.get('score')} · 반응 {x.get('reaction') or '없음'} · 의도 {x.get('intent', '')[:80]}")
    for x in ed:
        L.append(f"- 최근 사람 수정({x.get('run_id')}/{x.get('letter')}): {x.get('note') or '(쪽지 없음)'}")
    sr = style_ref()
    if sr:
        L.append("- 스타일 레퍼런스 요지: " + sr)
    return "\n".join(L)


def style_ref():
    """볼트 영상노트 _주간증류 의 ⓒ「스타일 레퍼런스」 절 요지(팔레트·컷 리듬 첫 줄들) — 없으면 ''."""
    try:
        v = _cm().A("vault_dir")(None)
        fs = sorted(glob.glob(os.path.join(v, "영상노트", "_주간증류_*.md")))
        if not fs:
            return ""
        t = open(fs[-1], encoding="utf-8").read()
        m = re.search(r"##\s*ⓒ\s*스타일 레퍼런스(.*?)(?=\n##\s)", t, re.S)
        if not m:
            return ""
        lines = [re.sub(r"\(출처:.*?\)", "", l).strip("- ").strip() for l in m.group(1).splitlines() if l.startswith("- ")]
        return " / ".join(lines[:3])[:300]
    except Exception:
        return ""


def recipes_html(path=None):
    e = html.escape
    b = recipe_board(path)
    rows = "".join(f"<tr><td>{e(str(x.get('run_id')))}</td><td>{e(str(x.get('letter')))}</td><td>{e(str(x.get('form')))}</td><td>{e(str(x.get('title') or ''))}</td>"
                   f"<td>{x.get('score') if x.get('score') is not None else '—'}</td><td>{e(x.get('reaction') or '')}</td><td>{e(' '.join(x.get('colors') or []))}</td>"
                   f"<td>{e(', '.join(x.get('fonts') or []))}</td><td>{x.get('sec') or '—'}</td><td>{e(str(x.get('host') or ''))}</td></tr>" for x in b)
    return ("<!doctype html><html lang=ko><meta charset=utf-8><title>합의부 레시피 점수표</title><style>body{font-family:'Malgun Gothic',sans-serif;margin:24px}"
            "table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ccd;padding:4px 8px}</style><h2>미디어 레시피 점수표</h2>"
            f"<p>원장 `{e(recipes_path() if path is None else path)}` · 출품 {len(b)}행 · 반응(채택·수정·버림)은 갤러리 단추 · 다음 출품 지시문 참고는 값 칸 r5q.recipe_memory(기본 끔)</p>"
            "<table><tr><th>run</th><th>출품</th><th>꼴</th><th>제목</th><th>점수</th><th>반응</th><th>색</th><th>서체</th><th>길이</th><th>실행 기기</th></tr>"
            + rows + "</table></html>")


# ================================================================== meta 칸
def r5q_meta(job):
    """meta.json 칸 — 5Q 길을 탔을 때만(그 밖 빈 dict · 바이트 같음)."""
    r = job.get("_r5q") or {}
    return {"r5q": json.loads(json.dumps(r, ensure_ascii=False, default=str))} if r else {}


if __name__ == "__main__":
    print("council_media.py — 합의부 5Q 모듈(앱이 불러 쓴다) · 점검은 tools/media_doctor.py")
