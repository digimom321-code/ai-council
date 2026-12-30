"""Read-only Design preparation. No prompts, file paths, process output or device IDs in reports.

Only a fixed, isolated self-test is executed. Never install, render, contact a service, or
probe another machine here. The regular worker owns all permission and placement decisions.
"""
import importlib.util
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

import council_media as media
import council_studio as studio
from tools import design_runtime as runtime

TASKS = {"general": "일반 디자인", "blog": "블로그", "vlog": "촬영 편집",
         "promo": "홍보 영상", "post": "게시 전 검토"}
FORMS = {"html": "HTML", "svg": "SVG", "video": "영상", "image": "이미지", "pptx": "발표 자료"}
MODES = {"prepro": "기획만", "keyart": "원화 한 장", "contest": "공모", "team": "팀 제작"}
TASK_WORDS = (
    ("vlog", r"\b(?:f2|vlog|vlogs?)\b|브이로그|촬영본|실사 편집|무음 (?:편집|제거)"),
    ("post", r"\b(?:f4|post|publishing)\b|게시 전|발행 전|업로드|게시물|동시 게시"),
    ("blog", r"\b(?:f1|blog)\b|블로그|네이버 글"),
    ("promo", r"\b(?:f3|promo|reels?|shorts)\b|홍보|릴스|쇼츠|광고|트레일러"),
)
QA = {"scenedetect": "PySceneDetect", "opencv-python": "OpenCV", "numpy": "NumPy",
      "pymediainfo": "MediaInfo", "opentimelineio": "OpenTimelineIO", "pysubs2": "pysubs2",
      "fonttools": "fontTools", "pillow": "Pillow"}
LABEL = {
    "ffmpeg": "FFmpeg", "ffprobe": "ffprobe", "playwright": "Playwright",
    "browser": "Edge 또는 Chromium", "record": "Chromium 녹화 도구",
    "python_pptx": "python-pptx", "soffice": "LibreOffice", "fitz": "PyMuPDF",
    "edge_tts": "edge-tts", "whisper": "faster-whisper", "comfyui": "ComfyUI",
    "model_image": "이미지 모델", "model_video": "동영상 모델", "comfy_python": "ComfyUI Python",
    "magick": "ImageMagick", "blender": "Blender", "node": "Node.js", "remotion": "Remotion",
    "hyperframes": "HyperFrames", "resolve": "DaVinci Resolve", "obs": "OBS Studio",
    "unreal": "Unreal Editor", "auto_editor": "Auto-Editor", "caption": "로컬 자막 도구",
    "voxcpm": "VoxCPM", "agy": "agy", "codex": "Codex", "claude": "Claude",
    "qa": "독립 검수 환경", "art_seats": "원화 작성과 독립 검수", "pil": "Pillow (합의부)",
}
GUIDE = {
    "ffmpeg": "FFmpeg와 ffprobe를 실행 경로에 함께 연결한다.",
    "ffprobe": "FFmpeg와 ffprobe를 실행 경로에 함께 연결한다.",
    "playwright": "합의부 Python에 Playwright와 Chromium을 준비한다.",
    "browser": "Edge 또는 Playwright용 Chromium을 확인한다.",
    "record": "Playwright용 Chromium과 녹화용 FFmpeg를 함께 설치한다.",
    "python_pptx": "합의부 Python에 python-pptx를 설치한다.",
    "fitz": "합의부 Python에 PyMuPDF를 설치한다.",
    "soffice": "LibreOffice를 설치하거나 HTML 공모로 전환할 수 있다.",
    "edge_tts": "edge-tts의 설치와 온라인 음성 사용 허용 여부를 확인한다.",
    "whisper": "faster-whisper와 사용할 음성 인식 모델을 준비한다.",
    "comfyui": "로컬 스튜디오를 연결하거나 허용된 작업자 설정을 확인한다.",
    "comfy_python": "ComfyUI 가상환경의 Python을 확인한다.",
    "model_image": "연결한 스튜디오의 이미지 모델 3개를 확인한다.",
    "model_video": "연결한 스튜디오의 동영상 모델 6개를 확인한다.",
    "agy": "agy 구독 좌석과 실행 경로를 확인한다. 다른 생성기로 넘기지 않는다.",
    "claude": "검수에 쓸 Claude 실행 경로를 확인한다.",
    "codex": "Codex 실행 경로와 그림 도구 사용 권한을 확인한다.",
    "art_seats": "agy와 서로 다른 검수 좌석 두 곳 및 호출 세 번이 필요하다.",
    "pil": "합의부 Python에 Pillow를 준비한다.",
    "qa": "독립 검수 환경을 확인한다. 합의부 기본 환경과 분리해 둔다.",
}
# Fixed capability queries can be used at a plugin directory. No user text is forwarded.
SEARCH = {
    "blog": ("문서 조판·도판", "document layout", ["Canva", "Adobe Express"]),
    "vlog": ("발화 중심 편집", "transcript video editing", ["Descript"]),
    "promo": ("스토리보드 공동 편집", "storyboard design", ["Figma", "Canva"]),
    "post": ("채널별 검토", "social media review", ["Planable", "Metricool"]),
    "general": ("벡터·공동 편집", "vector design", ["Figma", "Adobe Express"]),
}
STATES = {"tested": "자체 시험 통과", "found": "설치 확인", "missing": "찾지 못함",
          "failed": "시험 실패", "unknown": "미확인"}
CLIENTS = {"ocr": "OCRDesk", "video": "Video Understanding", "image": "ImageGen",
           "blender": "Blender MCP", "sound": "Sound", "higgsfield": "Higgsfield",
           "hyperframes": "HyperFrames"}
_MUTEX = threading.Lock()
_LAST = {}


def task_of(value, question):
    if not isinstance(value, str) or value not in ("", "auto", *TASKS):
        raise ValueError("작업은 auto, general, blog, vlog, promo, post 중 하나입니다.")
    if value in TASKS:
        return value
    return next((k for k, p in TASK_WORDS if re.search(p, question, re.I)), "general")


def discovery(task, form):
    """Only allowlisted names from a recent optional client snapshot. No client text or URIs."""
    capability, query, names = SEARCH[task]
    result = dict(capability=capability, query=query, candidates=[], clients=[], checked="",
                  note="필요한 기능이 남으면 이 검색어로 도구 목록을 확인한다. 후보의 연결·권한·비용은 미확인이다.")
    path = runtime.profile_file().with_name("client-tools.json")
    try:
        if path.stat().st_size > 16384:
            return result
        d = json.loads(path.read_text(encoding="utf-8-sig"))
        checked = date.fromisoformat(d["checked"])
        clients, directory = d["clients"], d["directory"]
        if (not isinstance(clients, dict) or not isinstance(directory, list)
                or not 0 <= (date.today() - checked).days <= 30):
            return result
    except (OSError, TypeError, KeyError, ValueError):
        return result
    result["checked"] = checked.isoformat()
    result["candidates"] = [n for n in names if n in directory]
    keys = ["ocr", "image"]
    if task in ("promo", "vlog", "post") or form == "video":
        keys += ["video", "hyperframes"]
    if form in ("image", "video") or task == "promo":
        keys += ["blender", "sound", "higgsfield"]
    for key in keys:
        level = clients.get(key)
        if level in ("registered", "reachable"):
            result["clients"].append(dict(name=CLIENTS[key],
                                          evidence="응답 확인" if level == "reachable" else "등록 확인"))
    return result


def _self_test():
    """Cached for bursts of UI previews only. Never use a request-provided argument."""
    try:
        py = runtime.python_path()
        if not py.is_file():
            return "missing"
        key = (py, py.stat().st_mtime_ns, runtime.CHECK.stat().st_mtime_ns)
        with _MUTEX:
            if _LAST.get("key") == key and _LAST["until"] > time.monotonic():
                return _LAST["status"]
            # Keep the interpreter isolated from the project, plugins and CLI credentials.
            keep = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE",
                    "LANG", "LC_ALL", "LOCALAPPDATA", "PATH"}
            env = {k: v for k, v in os.environ.items() if k.upper() in keep}
            try:
                p = subprocess.run(runtime.command("--self-test"), cwd=str(runtime.HERE),
                                   env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, timeout=12,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                d = json.loads(p.stdout) if p.returncode == 0 else {}
                result = d.get("result") if isinstance(d, dict) else None
                ok = isinstance(result, dict) and d.get("ok") is True and all(result.get(k) for k in QA)
            except (OSError, ValueError, subprocess.SubprocessError):
                ok = False
            state = "tested" if ok else "failed"
            _LAST.update(key=key, status=state, until=time.monotonic() + (90 if ok else 10))
            return state
    except (OSError, ValueError):
        return "unknown"


def _browser(record):
    """Use the installed driver's revisions. No browser launch or package download."""
    if not record and sys.platform == "win32":
        for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            root = os.getenv(env)
            if root and (Path(root) / "Microsoft/Edge/Application/msedge.exe").is_file():
                return True
    if not record and (shutil.which("microsoft-edge") or
                       Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge").is_file()):
        return True
    spec = importlib.util.find_spec("playwright")
    if not spec or not spec.origin:
        return False
    driver = Path(spec.origin).parent / "driver" / "package"
    manifest = json.loads((driver / "browsers.json").read_text(encoding="utf8"))
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if base == "0":
        cache = driver / ".local-browsers"
    elif base:
        cache = Path(base)
    elif sys.platform == "win32":
        cache = Path(os.environ["LOCALAPPDATA"]) / "ms-playwright"
    elif sys.platform == "darwin":
        cache = Path.home() / "Library/Caches/ms-playwright"
    else:
        cache = Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache")) / "ms-playwright"
    revisions = {b["name"]: str(b["revision"]) for b in manifest["browsers"]}
    shell = cache / ("chromium_headless_shell-" + revisions["chromium-headless-shell"])
    ok = any(p.is_file() for pat in ("*/chrome-headless-shell*", "*/headless_shell*")
             for p in shell.glob(pat) if p.suffix in ("", ".exe"))
    if record:
        ff = cache / ("ffmpeg-" + revisions["ffmpeg"])
        ok = ok and any(p.is_file() and p.suffix in ("", ".exe") for p in ff.glob("ffmpeg*"))
    return ok


def _matches(root, pattern):
    return bool(root and any(p.is_file() for p in Path(root).glob(pattern)))


def _desktop(name, linked):
    pf = os.getenv("ProgramFiles")
    la = os.getenv("LOCALAPPDATA")
    if name == "obs":
        return shutil.which("obs") or _matches(pf, "obs-studio/bin/64bit/obs64.exe")
    if name == "resolve":
        return shutil.which("resolve") or _matches(pf, "Blackmagic Design/DaVinci Resolve/Resolve.exe")
    if name == "unreal":
        pat = "Epic Games/UE_*/Engine/Binaries/Win64/UnrealEditor.exe"
        return (shutil.which("UnrealEditor") or _matches(pf, pat)
                or _matches(linked.parent if linked else None, pat))
    if name == "hyperframes":
        return (shutil.which("hyperframes") or
                _matches(la, "npm-cache/_npx/*/node_modules/hyperframes/bin/hyperframes.mjs"))
    if name == "remotion":
        return (media.find_tool(name) or
                _matches(linked, "motion/remotion/node_modules/@remotion/cli/package.json"))
    if not linked:
        return False
    scripts = ".venv/Scripts" if os.name == "nt" else ".venv/bin"
    python = "python.exe" if os.name == "nt" else "python"
    if name == "auto_editor":
        return (linked / "edit" / scripts / ("auto-editor.exe" if os.name == "nt" else "auto-editor")).is_file()
    folder, script = {"voxcpm": ("voice", "narrate.py"), "caption": ("edit", "caption.py")}[name]
    return (linked / folder / scripts / python).is_file() and (linked / folder / script).is_file()


def _models(config, video):
    root = Path(config["root"]) / "models"
    names = config["models"]
    prefix = "i2v_" if video else "image_"
    files = {k: v for k, v in names.items() if k.startswith(prefix)}
    if len(files) != (6 if video else 3):
        return False
    for k, v in files.items():
        folders = (["loras"] if "lora" in k else ["text_encoders", "clip"] if k.endswith("clip")
                   else ["vae"] if k.endswith("vae") else ["diffusion_models", "unet"])
        if not any((root / folder / v).is_file() for folder in folders):
            return False
    return True


def _present(name, linked, cfg):
    if name in ("browser", "record"):
        return _browser(name == "record")
    if name in ("agy", "codex", "claude"):
        return shutil.which(name)
    if name == "pil":
        return importlib.util.find_spec("PIL")
    if name in ("model_image", "model_video"):
        return _models(cfg["comfy"], name == "model_video")
    if name == "comfy_python":
        py = cfg["comfy"].get("python")
        return (Path(py) if py else Path(cfg["comfy"]["root"]) / ".venv" /
                ("Scripts/python.exe" if os.name == "nt" else "bin/python")).is_file()
    if name in ("resolve", "obs", "unreal", "hyperframes", "remotion", "caption", "voxcpm", "auto_editor"):
        return _desktop(name, linked)
    return media.find_tool(name)


def _state(name, linked, cfg):
    try:
        if name == "qa":
            return _self_test()
        return "found" if _present(name, linked, cfg) else "missing"
    except (ImportError, KeyError, TypeError, ValueError, AttributeError, OSError):
        return "unknown"

def _remote_possible(job, need):
    """Only check static routing rules. media.place() may contact a worker even in preview."""
    if not need or not media.on(job, "placement"):
        return False
    p = media.conf("placement")
    target = p.get("tool_host") or ""
    return bool(target and target.upper() != media.host().upper()
                and ((p.get("hosts") or {}).get(target) or {}).get("ssh")
                and media.design_remote_ok(dict(host=target)))


def _checks(task, form, mode, cfg, question):
    """Describe the selected pipeline, separately from suggestions for the next stage."""
    must, useful = [], ["qa"]
    if mode == "keyart":
        must = ["agy", "claude", "codex"]
    elif mode == "team":
        must = ["comfyui"]
        if form == "video":
            must += ["ffmpeg", "ffprobe"]
            useful += ["whisper", "edge_tts"]
        if cfg.get("codex_image"):
            useful.append("codex")
    elif mode == "contest":
        must = {"svg": ["playwright", "browser"], "html": ["playwright", "browser"],
                "pptx": ["python_pptx", "soffice", "fitz", "pil"],
                "video": ["ffmpeg", "ffprobe", "playwright", "record", "whisper", "edge_tts"]}[form]
    if mode == "prepro" or task in ("promo", "vlog") or form == "video":
        useful += ["ffmpeg", "ffprobe", "whisper", "caption", "resolve"]
    if task == "vlog":
        useful += ["auto_editor", "obs"]
    if task == "promo" or form == "video" or re.search(r"모션|motion|애니메이션", question, re.I):
        useful += ["node", "hyperframes", "remotion", "voxcpm", "obs", "comfyui"]
    if task == "promo" or form == "image" or re.search(r"\b3d\b|입체|공간|전시|박물관|블렌더", question, re.I):
        useful += ["blender", "unreal"]
    if form != "video" or task in ("post", "blog", "promo"):
        useful += ["magick", "fitz"]
    if task in ("post", "blog") or form == "pptx":
        useful += ["playwright", "browser", "soffice", "python_pptx"]
    if task == "post":
        useful += ["ffprobe"]
    return must, [k for k in dict.fromkeys(useful) if k not in must]


def _usage(task, form, mode, question):
    commands = ["--image cover.png", '--font title.ttf --text "가나다 ABC"']
    qa = ["pillow", "fonttools"]
    if form == "video" or task in ("vlog", "post", "promo") or re.search(r"자막|subtitle", question, re.I):
        qa += ["pymediainfo", "scenedetect", "opencv-python", "numpy", "pysubs2", "opentimelineio"]
        commands += ["--review --video draft.mp4 --image cover.png --subtitle captions.srt --font title.ttf",
                     "--subtitle captions.srt", "--video draft.mp4",
                     "--video draft.mp4 --timeline candidates.otio"]
    checks = {
        "blog": "도판과 글꼴을 대조하고 모바일에서 본문·출처가 잘리는지 확인한다.",
        "vlog": "촬영본의 장면·무음 후보와 자막 시점을 비교한다. 원본은 그대로 둔다.",
        "promo": "컷, 자막, 표장, 음향을 따로 확인한다. 기획 승인과 제작 승인을 구분한다.",
        "post": "규격과 비공개 정보, 권리, 채널별 문구를 대조한다. 게시에는 별도 승인이 필요하다.",
        "general": "원본과 작은 화면을 대조하고 글자 누락과 잘림을 확인한다.",
    }
    notes = [checks[task]]
    if mode == "prepro":
        notes.insert(0, "글로만 기획한다. 제작·검수 도구가 없어도 기획을 시작할 수 있다.")
    if mode == "keyart":
        notes.append("agy 원화 한 장과 독립 검수만 진행한다. 실패해도 재생성하거나 도구를 바꾸지 않는다.")
    if form == "video" and mode != "prepro":
        notes.append("음성의 온라인 처리 허용, 모델과 GPU 상태는 제작 직전에 확인한다.")
    elif mode == "team":
        notes.append("그림 도구 권한과 GPU 상태는 제작 직전에 확인한다.")
    if task == "promo" or form == "video":
        notes.append("Higgsfield는 별도 제작 승인과 잔액·견적 확인 후에만 사용한다.")
    return notes, [QA[k] for k in qa], ["python tools/design_runtime.py " + s for s in commands]


def prepare(data, info, job=None):
    """Use the same resolved mode as the worker. Treat all input except enums as text only."""
    started = time.monotonic()
    job = job or {}
    question = str(data.get("question") or "")[:12000]
    task = task_of(data.get("design_task", ""), question)
    mode = info.get("design_mode") or "contest"
    requested = info.get("form") or "svg"
    form = "svg" if mode == "contest" and requested == "image" else requested
    cfg = studio.conf()
    linked, _ = runtime.studio_link()
    must, useful = _checks(task, form, mode, cfg, question)
    # Explicitly linked studio = known layout. Ordinary worker settings may point at an
    # already running service with a custom environment or external models.
    if linked and Path(cfg["comfy"].get("root") or "") == linked / "comfyui":
        if "comfyui" in must:
            must += ["comfy_python", "model_image"]
            if form == "video":
                must += ["model_video"]
        elif "comfyui" in useful:
            useful += ["comfy_python", "model_image", "model_video"]
    states = {k: _state(k, linked, cfg) for k in must + useful}
    if mode == "keyart" and job.get("engines") is not None:
        import council_art
        if ("gemini" not in job["engines"] or len(council_art._judges(job)) < 2
                or ((job.get("cfg") or {}).get("gemini", {}).get("backend") or "agy") != "agy"
                or int((job.get("limits") or {}).get("seat_calls") or 20) < 3):
            must.append("art_seats")
            states["art_seats"] = "missing"
    missing = [k for k in must if states[k] not in ("tested", "found")]
    need = "studio" if mode == "team" else form if mode == "contest" and form in ("video", "pptx") else ""
    # A remote rule is not evidence of an available machine. Never probe it here.
    remote = bool(missing and _remote_possible(job, need))
    alternate = bool(missing and mode == "team" and form == "image" and states.get("codex") == "found"
                     and "codex" in job.get("engines", ["codex"]))
    blocked = bool(missing and not (remote or alternate))
    notes, kit, examples = _usage(task, form, mode, question)
    review_points, screening_points = [], []
    spec = info.get("studio") or {}
    if mode == "prepro" or (mode == "team" and form == "video"):
        from council_video_review import select, screening
        points = select(question, revision=spec.get("phase") == "review", aspect=spec.get("aspect"))
        if mode == "prepro":
            review_points = list(points.values())
        screening_points = list(screening(points).values())
    if requested != form:
        notes.insert(0, "이미지 공모는 기존 규칙에 따라 SVG로 처리한다.")
    if remote:
        notes.insert(0, "허용된 작업자 경로가 있다. 접속과 실제 준비 여부는 작업 배치 때 확인한다.")
    if alternate:
        notes.insert(0, "팀 이미지의 기존 Codex 경로를 사용할 수 있다. 내장 그림 권한은 미확인이다.")
    if mode == "keyart" and not job.get("engines"):
        notes.insert(0, "실제 요청에서 agy와 검수 좌석 두 곳, 호출 한도를 다시 확인한다.")
    if states.get("qa") != "tested":
        notes.append("독립 검수는 선택 사항이다. 설치와 자체 시험은 로컬에서만 한다.")
    status = "blocked" if blocked else "plan" if mode == "prepro" else "conditional" if missing else "ready"
    action = {"blocked": "시작 보류", "plan": "기획 가능", "conditional": "다른 경로 확인 필요",
              "ready": "필수 도구 확인"}[status]
    summary = f"{TASKS[task]} · {FORMS[form]} {MODES[mode]} · {action}"
    if missing:
        summary += " · 이 기기에 필요한 도구 " + ", ".join(LABEL[k] for k in missing)
    fixes = list(dict.fromkeys(GUIDE[k] for k in missing))
    if blocked and form == "video":
        fixes.append("영상 기획만 선택하면 제작 없이 검토할 수 있다.")
    if states.get("qa") != "tested":
        fixes.append("python tools/design_runtime.py " + ("--install" if states["qa"] == "missing" else "--self-test"))
    catalog = discovery(task, form)
    return dict(schema=1, task=task, mode=mode, form=form, status=status, blocked=blocked,
                elapsed_ms=round((time.monotonic() - started) * 1000),
                summary=summary, missing=missing, remote_possible=remote, alternate=alternate,
                tools=[dict(id=k, name=LABEL[k], required=k in must, state=s, label=STATES[s])
                       for k, s in states.items()],
                notes=notes, fixes=fixes, kit=kit, examples=examples if states["qa"] == "tested" else [],
                discovery=catalog, review_points=review_points, screening_points=screening_points)


def preview(data):
    """Only a short brief and enum choices. Never forward authors, public queries, files or settings."""
    import council_eng
    fields = {"design_mode": MODES, "design_form": FORMS, "design_task": (*TASKS, "auto"),
              "phase": ("pitch", "review"), "aspect": ("9:16", "16:9", "1:1")}
    if not isinstance(data, dict) or set(data) - {*fields, "question"}:
        raise ValueError("도구 확인에는 방식·산출물·작업·단계·비율과 짧은 설명만 입력할 수 있습니다.")
    for k, keys in fields.items():
        if not isinstance(data.get(k, ""), str) or data.get(k, "") not in ("", *keys):
            raise ValueError("작업, 방식 또는 산출물 선택을 확인하세요.")
    q = data.get("question", "")
    if not isinstance(q, str) or len(q) > 12000:
        raise ValueError("설명은 12,000자 이내로 입력하세요.")
    # A blank preview is not a request for a deliverable.
    if not q.strip() and not data.get("design_form") and data.get("design_mode") not in ("prepro", "keyart"):
        if data.get("design_task") in ("promo", "vlog"):
            q = "영상"
        elif data.get("design_mode") == "team":
            q = "이미지"
    fields = {k: data[k] for k in ("design_mode", "design_form", "design_task") if k in data}
    opts = {k: data[k] for k in ("phase", "aspect") if data.get(k)}
    mode = data.get("design_mode")
    if "phase" in opts and mode != "prepro":
        raise ValueError("기획 단계는 영상 기획만 선택했을 때 쓸 수 있습니다.")
    if "aspect" in opts and not (mode == "prepro" or mode == "team" and data.get("design_form") == "video"):
        raise ValueError("이 점검에서 비율은 영상 기획이나 팀 영상에만 씁니다.")
    if opts:
        fields["studio"] = opts
    fields["question"] = q.strip() or "시안"
    _, info = council_eng.prepare(fields, {"kind_used": "design"})
    return prepare(data, info, dict(kind="design"))


def placement_doc(job, need):
    """Feed the actual worker the local discoveries, not a possibly stale doctor snapshot."""
    report = job.get("_design_tools")
    if not report:
        return media.doctor_load()
    tools = {k: {"ok": True} for k in media.NEEDS[need]}
    for row in report["tools"]:
        if row["id"] in tools:
            tools[row["id"]]["ok"] = row["state"] in ("found", "tested")
    return {"tools": tools, "design_missing": list(report["missing"])}


def summary_md(report):
    lines = ["", "## 시작 전 도구 확인", "", report["summary"]]
    lines += ["", *["- " + s for s in report["notes"] + report["fixes"]]]
    if report["examples"]:
        lines += ["- 로컬 검수 도구 " + ", ".join(report["kit"])]
    return "\n".join(lines) + "\n"
