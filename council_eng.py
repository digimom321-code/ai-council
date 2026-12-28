# -*- coding: utf-8 -*-
"""council_eng.py — AI 합의부 회차 5M: 합의부 Engineers · 합의부 Design 전용 작업 스레드.

한 모듈 = 한 기능(설계 원칙 3): 좌석 호출은 council_modes.seat_call(옛 함수 — 계정 자동 전환·상한·기록 그대로)을 거치고,
마감은 앱의 _finish(answers 내부기록 · run 폴더 · 결과 머리 · 색인)를 거친다. kind 가 engineers·design 이 아니면
이 모듈은 아무것도 하지 않는다(worker_of → None · r5m_meta → {} — 지금과 바이트 같은 동작).

★안전(지시서 5M 절대 금지):
  · 원 대상(서버 경로·첨부 묶음)에 쓰기 0 — 좌석은 Drive 밖 격리 사본(`<local>/council_eng/<run>/<좌석>`)에서만 고친다.
    결과는 run 폴더 work/ 의 .diff 로만 돌려준다(반영은 부른 쪽). 원 대상 해시를 전·후로 재서 결과에 적는다.
  · 격리 사본은 지우지 않는다 — 끝나면 보관 폴더(`.../_keep/<run>`)로 옮긴다(보관 상한 넘으면 경고만).
  · 좌석이 만든 코드를 실행(검증 명령)할 때 환경은 허용 목록만(인증값·.env·사용자 프로필 토큰 0) + 가짜 홈 + 시간 상한.
  · 좌석 CLI 하위 환경에서도 자격증명처럼 보이는 이름(…KEY·…TOKEN·…SECRET·…PASSWORD·LAW_…)을 뺀다(이 질의만).
  · 사본에 .env·*.bak·키 파일·.git 을 복사하지 않는다(복사는 읽기다 — 열람 금지 대상은 아예 건너뜀).
  · Design 시험 산출물은 채택·등록하지 않는다 — run 폴더에만 둔다.

★회차 5S(2026-12-23 · 값 칸 r5s — 끄면 위 5M 동작 그대로): 사용자 12-18 결정으로 위 가운데 세 줄이 바뀐다 —
  · 검증을 통과한 채택 안은 원 대상에 반영한다(반영 전후 해시 · 파일별 백업 · 되돌리기 — council_apply.py).
  · 사본에서 .env·키 파일 이름을 뺄지는 값 칸 r5s.eng.copy_secrets(기본 false = 5M 제외 목록 그대로 · 사람이 정한다).
  · Design 최우수작은 체계가 채택한다(run 폴더 adopted/ · 값 칸 r5s.design.out 이 있으면 그 폴더에도).
  그 밖에 전문가 팩(council_expert.py)의 단계별 기준을 좌석 지시문에 붙이고, 리뷰에 소스 diff 전부를 싣고, 패치에서 바이너리·캐시를 가른다.
"""
import datetime
import hashlib
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
G = {}


def _cm():
    import council_modes                      # 같은 폴더
    return council_modes


def A(name):
    return _cm().A(name)


# ---------- 회차 5S 고리 — 모듈이 없거나 전체 스위치(r5s.enabled · MULTIAI_R5S)가 꺼져 있으면 모두 「끔」(5R 동작 그대로)
def _cx():
    import council_expert                     # 전문가 팩 · 값 칸 r5s(같은 폴더 · 표준 라이브러리만)
    return council_expert


def _ap():
    import council_apply                      # 패치 가르기 · 원 대상 반영 · 되돌리기
    return council_apply


def x_on(job, name):
    try:
        return bool(_cx().on(job, name))
    except Exception:
        return False


def x_val(*path, default=None):
    try:
        return _cx().val(*path, default=default)
    except Exception:
        return default


def _xb(job, stage):
    """이 질의에 고른 전문가 팩의 단계 글(없으면 '')."""
    try:
        return _cx().job_block(job, kind5m(job), stage)
    except Exception:
        return ""


# ================================================================== 값 칸(protocol.yaml r5m — 없으면 내장 기본)
R5M_DEFAULT = {
    "relay_after_late": {"enabled": {"default": False}, "wait_cap_sec": 900},
    "concl_cut": {"enabled": {"default": True}},
    "eng": {
        "copy_root": "", "keep_max": 40, "verify_timeout": 300, "copy_max_mb": 300, "copy_max_files": 20000,
        "merge": {"enabled": {"default": False, "intensive": True}},
        "review": {"enabled": {"default": True, "review": False}},
        "seats_by_depth": {"review": 2, "deep": 4, "intensive": 4},
        "text_ctx_chars": 40000,
        "copy_ignore": [".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", "*.pyc",
                        "answers", "_runs", "dist", "build"],
        "secret_ignore": [".env", ".env.*", "*.bak", "*.bak_*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "*credential*",
                          "*secret*", "token*.json", "auth.json"],
        "env_pass": ["SystemRoot", "SystemDrive", "WINDIR", "COMSPEC", "PATHEXT", "PATH", "NUMBER_OF_PROCESSORS",
                     "PROCESSOR_ARCHITECTURE", "OS"],
        "packs": {
            "coding": {"desc": "테스트·린트·타입·빌드 — 검증 명령의 종료코드 0 = 통과", "default_cmd": ""},
            "analysis": {"desc": "기준 수치·보존량·단위 — 검증 명령 출력의 「이름 = 값」을 기대값·허용 오차와 대조", "default_cmd": ""},
            "media": {"desc": "영상 — 검증 명령이 만든 영상에서 프레임 3장 캡처(ffmpeg) · 3D(blender)는 수단 없으면 준비 중", "default_cmd": ""},
            "3d": {"desc": "Blender 헤드리스 렌더 — 산출 영상 기계 점검 + 대표 프레임 6장(회차 5Q · council_media)", "default_cmd": ""},
            "sim": {"desc": "시뮬레이션 코드 — 실행 출력의 「이름 = 값」을 기대값·허용 오차와 대조(회차 5Q)", "default_cmd": ""},
        },
    },
    "design": {
        "entries_per_seat": 2, "entries_max": 3, "final_round": {"enabled": {"default": True}},
        "size": 512, "small": 32, "judges": ["claude", "codex", "gemini"], "capture_timeout": 120,
        "dq_rule": "any_copy",
    },
}
R5M_FEATURES = ("relay_after_late", "merge", "review", "final_round")     # 호출자 features 로 이번 질의만 덮는 5M 칸
CRED_RE = re.compile(r"(?:API_?KEY|_KEY$|TOKEN|SECRET|PASSW|PASSWORD|^LAW_|CREDENTIAL|_OC$|COOKIE|SESSION_KEY)", re.I)
CRED_KEEP = {"CLAUDE_CONFIG_DIR", "CODEX_HOME", "CLAUDE_CODE_ENTRYPOINT"}


def _truthy(v):
    return _cm()._truthy(v)


def r5m_conf(name):
    blk = ((_cm().load_protocol().get("r5m") or {}).get(name))
    out = json.loads(json.dumps(R5M_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        for k, v in blk.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = dict(out[k], **v)
            else:
                out[k] = v
    return out


def _en(en, job, level=""):
    ov = (job or {}).get("features") or {}
    if isinstance(en, dict):
        return _truthy(en.get(level, en.get((job or {}).get("mode") or "", en.get("default", False))))
    return _truthy(en)


def r5m_on(job, name):
    """5M 기능 켬 — ①호출자 features ②protocol.yaml r5m.<기능>.enabled ③내장 기본."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    return _en(r5m_conf(name).get("enabled"), job)


def eng_on(job, name):
    """Engineers·Design 하위 값 칸(merge·review·final_round) — 호출자 features 가 이긴다 · 수준별 기본."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    blk = r5m_conf("design" if name == "final_round" else "eng").get(name) or {}
    return _en(blk.get("enabled") if isinstance(blk, dict) else blk, job, _cm().level_of(job or {}) or "deep")


def local_root():
    """Drive 밖 격리 자리 — 값 칸 eng.copy_root 또는 settings.json local_root(빈 값 = %LOCALAPPDATA%\\MultiAI) 아래 council_eng."""
    c = str(r5m_conf("eng").get("copy_root") or "").strip()
    if c:
        return os.path.normpath(os.path.expandvars(os.path.expanduser(c)))
    return os.path.join(_cm()._S().local_root(), "council_eng")


def in_drive(p):
    """Drive 미러 안인가(격리 사본 금지 자리) — 경로에 「내 드라이브」·「My Drive」·「Google Drive」."""
    s = os.path.normcase(os.path.abspath(p))
    return any(x.lower() in s for x in ("내 드라이브", "my drive", "google drive", "googledrive"))


# ================================================================== 입구 — api_ask 고리
KINDS = ("engineers", "design")


def kind5m(job_or_d):
    k = str((job_or_d or {}).get("kind_used") or "")
    return k if k in KINDS else ""


def worker_of(job):
    """api_ask 고리 — engineers·design 이면 전용 작업 스레드(인자 job) · 그 밖 None(지금 그대로)."""
    return eng_worker if kind5m(job) else None


def _safe_rel(name):
    n = str(name or "").replace("\\", "/").lstrip("/")
    if not n or re.match(r"^[A-Za-z]:", n) or any(p in ("..", "") for p in n.split("/")):
        raise ValueError(f"첨부 묶음 이름이 안전하지 않음 — {name!r}(절대 경로·.. 금지)")
    return n


def unpack_bundle(bundle, dest, max_mb=60):
    """첨부 묶음 → dest(격리 자리) — {"zip_b64": …} 또는 [{"name": 상대경로, "text": … | "b64": …}]. → (파일 수, 바이트)."""
    import base64
    import io
    import zipfile
    os.makedirs(dest, exist_ok=True)
    n = total = 0
    cap = int(max_mb) * 1024 * 1024
    if isinstance(bundle, dict) and bundle.get("zip_b64"):
        raw = base64.b64decode(bundle["zip_b64"])
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for zi in zf.infolist():
                if zi.is_dir():
                    continue
                rel = _safe_rel(zi.filename)
                total += zi.file_size
                if total > cap:
                    raise ValueError(f"첨부 묶음이 상한 {max_mb}MB 를 넘음")
                p = os.path.join(dest, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with zf.open(zi) as src, open(p, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                n += 1
        return n, total
    if isinstance(bundle, dict):
        bundle = bundle.get("files") or []
    if not isinstance(bundle, list) or not bundle:
        raise ValueError("bundle 은 {zip_b64} 또는 [{name, text|b64}] 목록")
    for f in bundle:
        if not isinstance(f, dict):
            raise ValueError("bundle 항목은 {name, text|b64}")
        rel = _safe_rel(f.get("name"))
        data = base64.b64decode(f["b64"]) if f.get("b64") is not None else str(f.get("text") or "").encode("utf-8")
        total += len(data)
        if total > cap:
            raise ValueError(f"첨부 묶음이 상한 {max_mb}MB 를 넘음")
        p = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        n += 1
    return n, total


def prepare(d, kinfo):
    """api_ask 고리(1) — engineers·design 몸통 검사 · 첨부 묶음 풀기(Drive 밖). → (몸통, 정보 dict). 아니면 (d, {})."""
    k = str((kinfo or {}).get("kind_used") or "")
    studio = d.get("studio") if isinstance(d.get("studio"), dict) else {}
    mode = str(d.get("design_mode") or "").strip().lower()
    if mode == "keyart":
        if k != "design":
            raise ValueError("원화 한 장은 kind=design 전용입니다.")
        import council_art as ART
        return d, dict(kind=k, form="image", design_mode="keyart", studio=ART.prepare(d))
    plan_only = mode == "prepro"
    if k == "design" and not plan_only and {"phase", "total", "authors", "topic"}.intersection(studio):
        raise ValueError("영상 기획 전용 항목입니다. design_mode=prepro로 보내 주세요.")
    if plan_only:
        if k != "design":
            raise ValueError("기획만은 kind=design 전용입니다.")
        import council_preproduction as PRE
        return d, dict(kind=k, form="video", design_mode="prepro", studio=PRE.prepare(d))
    if k not in KINDS:
        return d, {}
    info = dict(kind=k)
    if k == "engineers":
        tgt = str(d.get("target") or "").strip()
        bundle = d.get("bundle")
        if bundle:
            tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + hashlib.sha1(os.urandom(8)).hexdigest()[:6]
            dest = os.path.join(local_root(), "_bundles", tag)
            if in_drive(dest):
                raise ValueError("격리 자리가 Drive 안 — 값 칸 r5m.eng.copy_root 를 Drive 밖으로")
            n, b = unpack_bundle(bundle, dest)
            info.update(target=dest, target_src="첨부 묶음", bundle_files=n, bundle_bytes=b)
        elif tgt:
            p = os.path.abspath(os.path.expanduser(tgt))
            if not os.path.exists(p):
                raise ValueError(f"대상 경로가 서버에 없음 — {tgt} · 다른 기기에서 부를 때는 bundle(첨부 묶음)로 보낸다")
            info.update(target=p, target_src="서버 경로")
        elif d.get("ws") and A("ws_path")(d.get("ws")):            # 화면 첨부(작업 폴더) — 그 폴더가 대상(사본만 고친다)
            info.update(target=A("ws_path")(d.get("ws")), target_src="화면 첨부(작업 폴더)")
        else:
            info.update(target="", target_src="없음 — 빈 폴더에서 새로 짓기")
        info["verify_cmd"] = str(d.get("verify_cmd") or "").strip()[:2000]
        pack = str(d.get("pack") or "coding").strip().lower()
        if pack not in ("coding", "analysis", "media", "3d", "sim"):
            raise ValueError("pack 은 coding·analysis·media·3d·sim 중 하나")
        info["pack"] = pack
        if pack in ("media", "3d", "sim"):                               # 회차 5Q — 도구형 팩: 산출물 점검 기준 · 대형 메모리 요구(배치)
            ms = d.get("media_spec") if isinstance(d.get("media_spec"), dict) else {}
            info["media_spec"] = {k: ms[k] for k in ("sec", "tol", "width", "height", "audio") if k in ms}
            try:
                info["need_vram_gb"] = float(d.get("need_vram_gb") or 0)
            except (TypeError, ValueError):
                info["need_vram_gb"] = 0.0
        ex = d.get("verify_expect") or []
        if ex and not isinstance(ex, list):
            raise ValueError("verify_expect 는 [{name, value, tol}] 목록")
        info["verify_expect"] = [dict(name=str(x.get("name")), value=float(x.get("value")), tol=float(x.get("tol") or 0))
                                 for x in ex if isinstance(x, dict) and x.get("name") is not None]
    else:
        form = str(d.get("design_form") or "").strip().lower()
        q = str(d.get("question") or "")
        if form not in ("svg", "html", "image", "video", "pptx"):
            form = ("svg" if re.search(r"svg|아이콘|icon|로고|logo", q, re.I) else
                    "video" if re.search(r"영상|동영상|video|릴스|쇼츠|shorts|애니메이션 영상", q, re.I) else      # 회차 5Q — 영상 낱말
                    "image" if re.search(r"이미지|일러스트|삽화|실사 ?(?:사진|그림)|사진(?:을|처럼| 한 장)|그림(?:을|체| 한 장)", q) and not re.search(r"카드 ?뉴스|포스터|화면", q) else
                    "pptx" if re.search(r"pptx?|파워포인트|프레젠테이션|슬라이드 양식|발표 자료", q, re.I) else "html")
        import council_studio as CST                                     # 팀 제작 — 이미지·영상을 좌석들이 나눠 맡아 함께 만든다(공모와 다른 길)
        if CST.wants(d, form) == "team":
            info.update(design_mode="team", studio=CST.prepare(d, form))
        info["form"] = form
        try:
            info["entries"] = max(1, min(int(r5m_conf("design").get("entries_max") or 3),
                                         int(d.get("entries") or r5m_conf("design").get("entries_per_seat") or 2)))
        except (TypeError, ValueError):
            info["entries"] = 2
        info["assumed"] = [str(x)[:200] for x in (d.get("assumed") or [])][:10] if isinstance(d.get("assumed"), list) else []
        if str(d.get("design_out") or "").strip():                       # 회차 5S — 채택본을 더 둘 폴더(호출 칸 · 없으면 값 칸 r5s.design.out)
            info["design_out"] = str(d.get("design_out")).strip()[:500]
    return d, info


# ================================================================== 공통 — 좌석 호출(자격증명 이름 빼기) · 섞기
_TL = threading.local()


def strip_names(env=None):
    env = env if env is not None else os.environ
    return sorted(k for k in env if CRED_RE.search(k) and k not in CRED_KEEP)


def seat(job, key, prompt, phase, label=""):
    """옛 함수 seat_call 을 그대로 거친다 — 이 스레드의 좌석 CLI 하위 환경에서 자격증명처럼 보이는 이름만 뺀다(run_cli 고리)."""
    call = A("_CALL")
    call.strip_env = strip_names()
    try:
        return _cm().seat_call(job, key, prompt, phase, label)
    finally:
        call.strip_env = None


def shuffled(keys, seed):
    ks = list(keys)
    random.Random(seed).shuffle(ks)
    return ks


def letters(n):
    return [chr(ord("A") + i) if i < 26 else f"Z{i}" for i in range(n)]


def _sec(t0):
    return round(time.time() - t0, 1)


# ================================================================== Engineers — 격리 사본 · 해시 · 검증 실행
def _ignore(extra=None):
    c = r5m_conf("eng")
    sec = [] if x_val("eng", "copy_secrets", default=False) else list(c.get("secret_ignore") or [])   # 회차 5S — 값 칸 r5s.eng.copy_secrets 가 true 일 때만 비밀 계열 이름을 빼지 않는다(기본 false = 5M 목록)
    pats = list(c.get("copy_ignore") or []) + sec + list(extra or [])
    return shutil.ignore_patterns(*pats)


def tree_hash(root, ignore=None):
    """원 대상 해시(내용 sha256 · 무시 목록 제외 · .git 제외) → (hex, 파일 수). 없거나 빈 값이면 ('', 0)."""
    if not root or not os.path.exists(root):
        return "", 0
    h = hashlib.sha256()
    n = 0
    ig = ignore or _ignore()
    if os.path.isfile(root):
        with open(root, "rb") as fh:
            h.update(fh.read())
        return h.hexdigest(), 1
    for dp, dns, fns in os.walk(root):
        skip = ig(dp, dns + fns)
        dns[:] = sorted(x for x in dns if x not in skip)
        for f in sorted(fns):
            if f in skip:
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root).replace("\\", "/")
            h.update(rel.encode("utf-8") + b"\0")
            try:
                if os.path.getsize(p) > 64 * 1024 * 1024:
                    st = os.stat(p)
                    h.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
                else:
                    with open(p, "rb") as fh:
                        for blk in iter(lambda: fh.read(1 << 20), b""):
                            h.update(blk)
            except OSError:
                h.update(b"?")
            n += 1
    return h.hexdigest(), n


def count_skipped(root):
    """사본에서 뺀 비밀 계열 이름 수(값은 읽지 않음)."""
    if not root or not os.path.isdir(root) or x_val("eng", "copy_secrets", default=False):
        return 0
    sig = shutil.ignore_patterns(*(r5m_conf("eng").get("secret_ignore") or []))
    cig = shutil.ignore_patterns(*(r5m_conf("eng").get("copy_ignore") or []))
    n = 0
    for dp, dns, fns in os.walk(root):
        cs = cig(dp, dns + fns)
        dns[:] = [x for x in dns if x not in cs]
        n += len(sig(dp, fns))
    return n


def _git(args, cwd, timeout=120):
    g = shutil.which("git")
    if not g:
        return 127, "", "git 없음"
    env = clean_env(cwd)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    try:
        p = subprocess.run([g, "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "-c", "user.name=council",
                            "-c", "user.email=council@localhost", "-c", "commit.gpgsign=false"] + args,
                           cwd=cwd, capture_output=True, timeout=timeout, env=env)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except Exception as e:
        return 99, "", f"{type(e).__name__}: {e}"


def make_copy(src, dst):
    """격리 사본 — 무시·비밀 목록 빼고 복사 → 사본 안에서만 git init + 기준 커밋(Drive 밖 · 원 저장소의 .git 은 건드리지 않음)."""
    if in_drive(dst):
        raise ValueError("격리 사본은 Drive 밖에만")
    c = r5m_conf("eng")
    if src and os.path.isdir(src):
        shutil.copytree(src, dst, ignore=_ignore(), dirs_exist_ok=False)
    elif src and os.path.isfile(src):
        os.makedirs(dst, exist_ok=False)
        shutil.copy2(src, os.path.join(dst, os.path.basename(src)))
    else:
        os.makedirs(dst, exist_ok=False)
    tot = nf = 0
    for dp, _, fns in os.walk(dst):
        for f in fns:
            nf += 1
            try:
                tot += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    if tot > int(c.get("copy_max_mb") or 300) * 1024 * 1024 or nf > int(c.get("copy_max_files") or 20000):
        raise ValueError(f"대상이 사본 상한을 넘음 — {nf}파일 {tot // 1048576}MB")
    with open(os.path.join(dst, ".gitignore_council"), "w", encoding="utf-8") as fh:
        fh.write(_ap().ignore_text(dst, more=bool(x_val("eng", "diff_text_only", default=False)),     # 회차 5S — 캐시·백업·빌드 산출을 패치에서 뺌(끄면 5M 세 줄)
                                   extra=x_val("eng", "diff_ignore", default=None)))
    _git(["init", "-q"], dst)
    _git(["config", "core.excludesFile", ".gitignore_council"], dst)
    _git(["add", "-A"], dst)
    rc, _, err = _git(["commit", "-q", "--allow-empty", "-m", "council base"], dst)
    return dict(files=nf, bytes=tot, git=rc == 0, err=err[-200:] if rc else "")


def copy_diff(dst):
    """사본의 기준 대비 바뀐 것 → (통합 diff, 더한 줄, 뺀 줄, 바뀐 파일 수)."""
    _git(["add", "-A"], dst)
    _, diff, _ = _git(["diff", "--cached", "--binary", "HEAD"], dst)
    _, ns, _ = _git(["diff", "--cached", "--numstat", "HEAD"], dst)
    add = dele = nf = 0
    for ln in ns.splitlines():
        p = ln.split("\t")
        if len(p) >= 3:
            nf += 1
            add += int(p[0]) if p[0].isdigit() else 0
            dele += int(p[1]) if p[1].isdigit() else 0
    return diff, add, dele, nf


_DIFF_RE = re.compile(r"```(?:diff|patch)\s*\n(.*?)```", re.S)


def extract_diff(text):
    """글로 낸 답에서 통합 diff(```diff 블록 · 없으면 '--- a/' 로 시작하는 덩어리)."""
    m = _DIFF_RE.findall(text or "")
    if m:
        return "\n".join(x.rstrip("\n") for x in m) + "\n"
    i = (text or "").find("--- a/")
    if i < 0:
        i = (text or "").find("diff --git ")
    return (text[i:].rstrip("\n") + "\n") if i >= 0 else ""


def apply_diff(dst, diff):
    """사본에 통합 diff 적용 — git apply(-p1 → -p0 · --recount). → (적용됨, 사유)."""
    if not diff.strip():
        return False, "diff 없음"
    pf = os.path.join(dst, ".council_tmp", "in.diff")
    os.makedirs(os.path.dirname(pf), exist_ok=True)
    with open(pf, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(diff.replace("\r\n", "\n"))
    errs = []
    # 회차 5N STEP 4-3 실측 — 글로 낸 diff 는 뒤 문맥 줄이 앞보다 적은 덩어리가 흔하다(git 은 그것을 「파일 끝에 붙은 덩어리」로 읽어 거절).
    # 엄격한 차례(-p1 → -p0)가 다 실패하면 문맥 1줄로 낮춰 다시 해 본다(-C1) — 맞는지는 뒤의 기계 검증이 가른다 · 어느 길로 붙었는지 사유에 적는다.
    for extra in (["-p1"], ["-p0"], ["-p1", "-C1"], ["-p0", "-C1"]):
        rc, _, err = _git(["apply", "--recount", "--whitespace=nowarn"] + extra + [pf], dst)
        if rc == 0:
            return True, "적용됨(" + " ".join(extra) + ("" if len(extra) == 1 else " — 문맥 1줄로 낮춤") + ")"
        errs.append(" ".join(extra) + ": " + err.strip().splitlines()[0][:140] if err.strip() else " ".join(extra) + ": (사유 없음)")
    return False, "적용 실패 — " + " / ".join(errs[:2])


def clean_env(cwd):
    """검증 실행 환경 — 허용 목록 이름만 + 가짜 홈(사본 안 .council_tmp/home) · 인증값·.env·프로필 토큰 0."""
    c = r5m_conf("eng")
    env = {k: os.environ[k] for k in (c.get("env_pass") or []) if k in os.environ}
    home = os.path.join(cwd, ".council_tmp", "home") if cwd else os.path.join(local_root(), "_home")
    tmp = os.path.join(cwd, ".council_tmp", "tmp") if cwd else os.path.join(local_root(), "_tmp")
    for p in (home, tmp):
        os.makedirs(p, exist_ok=True)
    env.update(HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
               LOCALAPPDATA=os.path.join(home, "AppData", "Local"), TEMP=tmp, TMP=tmp,
               PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", MULTIAI_NO_CLI="1")
    return env


def _kill_tree(pid):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30)
        else:
            os.killpg(pid, 9)
    except Exception:
        pass


def run_verify(cmd, cwd, timeout, env=None):
    """검증 명령 실행(사본 안 · 허용 환경 · 시간 상한) → dict(rc, sec, timeout, tail, out). env = 회차 5S 반영 뒤 재검증(원 대상 안에 가짜 홈을 만들지 않게 밖의 홈)."""
    if not cmd:
        return dict(rc=None, sec=0, timeout=False, tail="(검증 명령 없음)", out="", ran=False)
    env = env or clean_env(cwd)
    t0 = time.time()
    kw = dict(cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=True)
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(cmd, **kw)
    to = False
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        to = True
        _kill_tree(p.pid)
        try:
            out, _ = p.communicate(timeout=20)
        except Exception:
            out = b""
    txt = (out or b"").decode("utf-8", "replace")
    tail = "\n".join(txt.rstrip().splitlines()[-25:])
    return dict(rc=(None if to else p.returncode), sec=_sec(t0), timeout=to, tail=tail[-3000:], out=txt[-200000:], ran=True,
                env_names=sorted(env), env_cred=[k for k in env if CRED_RE.search(k)])


def check_expect(out, expect):
    """공학 분석 팩 — 출력의 「이름 = 값」(또는 이름: 값)을 기대값·허용 오차와 대조 → [{name, got, value, tol, ok}]."""
    rows = []
    for e in expect or []:
        m = re.search(r"(?mi)^\s*" + re.escape(e["name"]) + r"\s*[=:]\s*([-+]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?)", out or "")
        got = float(m.group(1).replace(",", "")) if m else None
        rows.append(dict(name=e["name"], got=got, value=e["value"], tol=e["tol"],
                         ok=(got is not None and abs(got - e["value"]) <= e["tol"])))
    return rows


def default_cmd(pack, root):
    c = (((r5m_conf("eng").get("packs") or {}).get(pack)) or {}).get("default_cmd") or ""
    if c:
        return c
    if pack == "coding" and root and os.path.isdir(root):
        if os.path.isdir(os.path.join(root, "tests")) or any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(root)):
            return f'"{sys.executable}" -B -m pytest -q -x'
        if os.path.isfile(os.path.join(root, "package.json")):
            return "npm test --silent"
    return ""


def media_frames(cwd, work_dir, label):
    """영상 팩 — 사본에서 새로 생긴 영상 파일 → 프레임 3장(ffmpeg). → [상대 경로]."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return []
    out = []
    for dp, dns, fns in os.walk(cwd):
        dns[:] = [x for x in dns if x not in (".git", ".council_tmp")]
        for f in fns:
            if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv", ".gif", ".avi")):
                src = os.path.join(dp, f)
                for i, t in enumerate(("0.5", "50%", "-0.5")):
                    dst = os.path.join(work_dir, f"frame_{label}_{os.path.splitext(f)[0]}_{i + 1}.png")
                    ss = ["-sseof", t] if t.startswith("-") else ["-ss", "0.5"] if t == "0.5" else []
                    args = [ff, "-y", "-loglevel", "error"] + ss + ["-i", src] + (["-vf", "select=eq(n\\,0)"] if not ss else []) + ["-frames:v", "1", dst]
                    if t == "50%":
                        args = [ff, "-y", "-loglevel", "error", "-i", src, "-vf", "thumbnail", "-frames:v", "1", dst]
                    try:
                        subprocess.run(args, capture_output=True, timeout=60)
                    except Exception:
                        continue
                    if os.path.isfile(dst):
                        out.append("work/" + os.path.basename(dst))
                if len(out) >= 6:
                    return out
    return out


# ---------- 좌석 지시문
def _role(job, stage=""):
    """종류 역할 글 — stage 를 주면 회차 5S 전문가 팩의 그 단계 기준을 뒤에 붙인다(팩 없음·끔 = 역할 글 그대로)."""
    base = str(_cm()._ck().kind_role(kind5m(job)) or "").strip()
    xb = _xb(job, stage) if stage else ""
    if xb and stage in ("review", "judge"):               # 리뷰·심사 좌석에 「구현·출품 지시」가 그대로 붙던 것(5M)을 그 단계 역할 글로 — 자료에 없으면 종전 그대로
        try:
            base = _cx().stage_role(kind5m(job), stage) or base
        except Exception:
            pass
    return (base + "\n\n" + xb).strip() if xb else base


def _task(job):
    return _cm()._strip_role(job.get("question") or "", job).strip()


def _file_list(root, cap=400):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(x for x in dns if x not in (".git", ".council_tmp"))
        for f in sorted(fns):
            if f == ".gitignore_council":
                continue
            out.append(os.path.relpath(os.path.join(dp, f), root).replace("\\", "/"))
            if len(out) >= cap:
                return out
    return out


def _text_ctx(root, task, verify, cap):
    """글만 내는 좌석(Perplexity)용 — 파일 목록 + 과제·검증 명령에 이름이 나온 파일 전문(상한)."""
    files = _file_list(root)
    named = [f for f in files if os.path.basename(f) in (task + " " + verify) or f in (task + " " + verify)]
    if not named and len(files) <= 6:
        named = files
    out, used = [], 0
    for f in named:
        try:
            with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
                t = fh.read()
        except OSError:
            continue
        if used + len(t) > cap:
            ex = _py_excerpt(t, task, cap - used) if f.endswith(".py") else ""     # 5M STEP 6 ① 실측 — 큰 파일은 과제에 이름이 나온 함수만(원 줄 번호 표시)
            if ex:
                used += len(ex)
                out.append(f"### {f}\n(전문 {len(t):,}자 — 상한 넘어 과제에 이름이 나온 최상위 함수만 발췌 · 원문 그대로 · diff 의 앞뒤 줄은 이 발췌에서 그대로 쓴다)\n{ex}")
            else:
                out.append(f"### {f}\n(상한 넘어 생략 — {len(t):,}자)")
            continue
        used += len(t)
        out.append(f"### {f}\n```\n{t}\n```")
    return "파일 목록:\n" + "\n".join("- " + f for f in files[:200]) + "\n\n" + "\n\n".join(out)


def _py_excerpt(src, task, room):
    """파이썬 파일에서 과제 글에 이름이 나온 최상위 함수·클래스(+ 그 함수가 부르는 같은 파일 최상위 함수 1단계)를 원문 그대로 · 줄 번호 머리와 함께. 못 하면 ""."""
    import ast
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return ""
    lines = src.splitlines()
    tops = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", task))
    pick = [n for name, n in tops.items() if name in words]
    for n in list(pick):
        for c in ast.walk(n):
            if isinstance(c, ast.Name) and c.id in tops and tops[c.id] not in pick:
                pick.append(tops[c.id])
    out, used = [], 0
    for n in sorted(pick, key=lambda x: x.lineno):
        a = (n.decorator_list[0].lineno if getattr(n, "decorator_list", None) else n.lineno)
        b = getattr(n, "end_lineno", None) or a
        body = "\n".join(lines[a - 1:b])
        piece = f"줄 {a}~{b}:\n```python\n{body}\n```"
        if used + len(piece) > room:
            break
        used += len(piece)
        out.append(piece)
    return "\n".join(out)


def impl_prompt(job, key, ws, info, text_only):
    vc = info.get("verify_cmd_used") or "(없음 — 스스로 확인할 길을 찾되 원 경로는 건드리지 않는다)"
    _rl = _role(job, "impl")
    head = (_rl + "\n\n" if _rl else "") + "[과제]\n" + _task(job) + "\n\n"
    if info.get("pack") in ("media", "3d", "sim"):                     # 회차 5Q — 도구형 팩: 도구 경로 · 산출 기준(그 밖 팩은 바이트 같음)
        import council_media as CMED
        pl = info.get("placement") or {}
        wt = (pl.get("tools") or {}) if (pl.get("where") == "remote" and "tools" in pl) else None   # COUNCIL-1S — 윈도 작업자(새PC)면 그 기기 도구 경로 · ATOM 은 5Q 그대로
        tl = " · ".join(f"{n} = {((wt.get(n) or '없음') if n != 'python' else 'python') if wt is not None else (CMED.find_tool(n) or '없음')}"
                        for n in ("blender", "ffmpeg", "ffprobe", "python") if n in (CMED.NEEDS.get(info["pack"], []) + ["ffprobe", "python"]))
        ms = info.get("media_spec") or {}
        head += (f"[도구 — {'작업 기기 ' + str(pl.get('host')) if wt is not None else '이 기기'} 실측] {tl}\n" + (f"[산출 기준 — 기계가 잰다] 길이 {ms.get('sec')}초 · {ms.get('width')}×{ms.get('height') or ms.get('width')} · "
                                                f"오디오 {'필요' if ms.get('audio') else '없어도 됨'} · 빈(검은) 프레임 절반 미만 · 결과 영상은 작업 폴더 안에 mp4 로\n"
                                                if ms and info["pack"] != "sim" else "")
                 + "[실행 환경] 검증 명령은 인증값 없는 허용 환경 · 가짜 홈 · 시간 상한 안에서 돈다(네트워크·GPU 를 전제하지 말 것 — 렌더는 CPU 로도 상한 안에 끝나게).\n\n")
    if text_only:
        return (head + f"[검증 명령] {vc}\n\n[작업 대상 — 읽기 전용 사본의 내용]\n"
                + _text_ctx(ws, _task(job), vc, int(r5m_conf("eng").get("text_ctx_chars") or 40000))
                + "\n\n[내는 꼴] 고친 내용을 통합 diff 하나로 낸다 — ```diff 블록 · 경로는 a/<상대경로> b/<상대경로> · 새 파일은 --- /dev/null. "
                  "diff 앞에 바꾼 요지 3줄 이내.")
    return (head + f"[작업 폴더] 지금 작업 폴더가 이 과제 전용 격리 사본이다 — 여기서만 파일을 고치고 만든다. 이 폴더 밖 경로에는 쓰지 않는다.\n"
            f"[검증 명령] {vc} — 고친 뒤 가능하면 작업 폴더에서 직접 돌려 통과를 확인한다(안 되면 그 사실을 적는다).\n"
            "[내는 꼴] 파일을 실제로 고친 뒤 답에는 바꾼 요지 3~6줄 · 남은 위험 1~3줄만. diff 는 기계가 사본에서 만든다(답에 붙이지 않아도 된다).")


def review_prompt(job, items, info):
    _rl = _role(job, "review")
    L = [(_rl + "\n\n" if _rl else ""), "[익명 코드 리뷰] 아래 과제에 대해 여러 안(작가 이름 가림)이 낸 패치와 기계 검증 결과다. "
         "안마다 결함(틀린 동작 · 과제 미충족 · 회귀 위험 · 불필요한 변경)을 짚어라. 순위·투표가 아니라 결함 목록이다.\n",
         "[과제]\n" + _task(job) + "\n"]
    for x in items:
        L.append(f"\n### 안 {x['letter']}\n검증: {x['vline']}\n" + (f"산출 영상 대표 프레임 6장 띠: `{x['png']}`(작업 폴더에서 직접 열어 본다 — 빈 화면·잘림·움직임 결함도 결함)\n"
                                                                if x.get("png") else "") + (x.get("extra") or "")
                 + f"```diff\n{x['diff_show'] if x.get('diff_show') is not None else x['diff'][:12000]}\n```\n")   # 회차 5S — diff_show = 소스 diff 전부(상한 넘으면 파일마다 고르게)
    L.append("\n[내는 꼴 — 기계가 읽는다] 안마다 「### 안 X」 제목 아래 결함을 한 줄씩 「- [상|중|하] 내용」으로 적는다. "
             "결함이 없으면 「- 없음」 한 줄. 마지막에 「가장 나은 안: X — 이유 한 줄」.")
    return "".join(L)


def parse_review(text, lets):
    """리뷰 글 → {letter: [(심각도, 내용)]} (「- 없음」 = 빈 목록 · 제목 없는 안 = None)."""
    out = {x: None for x in lets}
    cur = None
    for ln in (text or "").splitlines():
        m = re.match(r"^\s*#{2,4}\s*안\s*([A-Z])\b", ln)
        if m:
            cur = m.group(1) if m.group(1) in out else None
            if cur:
                out[cur] = out[cur] or []
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*[-*•]\s*\[(상|중|하)\]\s*(.+)", ln)
        if m:
            out[cur].append((m.group(1), m.group(2).strip()[:300]))
    return out


_NOM = re.compile(r"가장\s*나은\s*안\s*[:：]?\s*(?:안\s*)?\**\s*([A-Z])\b")


def parse_nominee(text, lets):
    """리뷰 글의 「가장 나은 안: X」 → X(그 좌석이 본 안 가운데 하나일 때만) · 없으면 ''."""
    got = [m.group(1) for m in _NOM.finditer(text or "")]
    got = [x for x in got if x in (lets or [])]
    return got[-1] if got else ""


def split_of(best, reviews, lab=None):
    """회차 5S — 규칙으로 고른 안과 리뷰 좌석이 지명한 안이 갈리는가(다수결이 아니라 「갈렸다」는 표시만).
       그 리뷰 좌석이 채택 안을 실제로 봤을 때만 센다(자기 회사 안은 보지 않으므로). → dict(split, best, noms, line) 또는 {}."""
    if not best or not reviews:
        return {}
    noms = {r["by"]: r.get("nom") or "" for r in reviews if r.get("nom")}
    bl = best.get("letter")
    diff = {by: x for by, x in noms.items() if x != bl and any(bl in (r.get("letters") or []) for r in reviews if r["by"] == by)}
    lab = lab or (lambda x: x)
    line = ""
    if diff:
        line = (f"⚠ 채택 갈림 — 규칙(검증 통과 → [상] 결함 → 결함 가중 → 바뀐 줄)은 안 {bl}, 리뷰 좌석 "
                + " · ".join(f"{lab(by)} 는 안 {x}" for by, x in sorted(diff.items())) + " 를 가장 낫다고 봄(결과 「3. 리뷰 요지」 — 사람이 볼 것)")
    return dict(split=bool(diff), best=bl, noms=noms, diff=diff, line=line)


def best_order(rows, grade=None):
    """최적안 규칙 — 검증 통과 먼저 → (회차 5N 값 칸 r5n.eng_grade · 기본 켬) [상] 결함 수 적은 것 → 리뷰 결함 가중 합(상 3·중 2·하 1) 적은 것
       → 바뀐 줄 적은 것 → 안 기호. grade=False 면 5M 규칙 그대로."""
    if grade is None:
        try:
            import council_legal
            grade = council_legal.r5n_on({}, "eng_grade")
        except Exception:
            grade = False

    def key(r):
        ds = r.get("defects") or []
        w = sum({"상": 3, "중": 2, "하": 1}.get(s, 1) for s, _ in ds)
        hi = sum(1 for s, _ in ds if s == "상") if grade else 0
        return (0 if r.get("pass") else 1, 0 if r.get("applied") else 1, hi, w, (r.get("add", 0) + r.get("del", 0)) or 10 ** 6, r["letter"])
    return sorted(rows, key=key)


def _vline(v, ex=None):
    if not v.get("ran"):
        return "검증 안 함(명령 없음)"
    s = ("시간 초과" if v.get("timeout") else f"종료코드 {v.get('rc')}") + f" · {v.get('sec')}초"
    if ex:
        s += " · 기대값 " + " · ".join(f"{e['name']} {e['got']}≈{e['value']}±{e['tol']} {'○' if e['ok'] else '×'}" for e in ex)
    return s


def _mvline(r):
    """회차 5Q — 도구형 팩 산출물 점검 1줄(없으면 '' · 바이트 같음)."""
    m = (r or {}).get("media")
    w = (r or {}).get("worker")
    s = ""
    if m:
        i = m.get("inspect") or {}
        s += (f" · 산출물 {'통과' if m.get('ok') else '결함 ' + ', '.join(m.get('defects') or [])} "
              f"({i.get('duration')}s {i.get('width')}×{i.get('height')} {i.get('frames')}프레임 · 오디오 {'있음' if i.get('audio') else '없음'} · 빈 {i.get('blank_ratio')})")
    if w and w.get("host"):
        g = w.get("gpu") or {}
        s += f" · 실행 기기 {w['host']}" + (f" · GPU 최고 +{g.get('delta_mb'):.0f}MB" if isinstance(g, dict) and g.get("delta_mb") is not None else "")
    return s


def _passed(v, ex):
    if not v.get("ran"):
        return None
    return (v.get("rc") == 0 and not v.get("timeout")) and all(e["ok"] for e in ex or [])


# ---------- Engineers 작업 스레드 본체
def pick_seats(job, lv):
    """깊이별 좌석 수(값 칸 eng.seats_by_depth — 빠름 2 · 심화 4 · 심층 4) · Perplexity 는 빼지 않는다(사용자 결정 · 서버 강제) —
       줄인 좌석은 job.engines 에서 빼고 excluded 에 「깊이」로 적는다(결과 판정에 안 들어감)."""
    n = int((r5m_conf("eng").get("seats_by_depth") or {}).get(lv) or 4)
    has_p = "pplx" in job["engines"]
    non = [k for k in job["engines"] if k != "pplx"]
    seats = non[:max(1, n - (1 if has_p else 0))] + (["pplx"] if has_p else [])
    drop = [k for k in job["engines"] if k not in seats]
    if drop:
        with A("LOCK"):
            job["engines"] = seats
            for k in drop:
                job["results"].pop(k, None)
            job["excluded"] = list(job.get("excluded") or []) + [
                dict(seat=k, why=f"Engineers {_cm().LEVEL_KO.get(lv, lv)} {n}좌석 편성", by="깊이") for k in drop]
    return seats


def eng_run(job):
    info = job.get("_r5m") or {}
    t0 = time.time()
    lv = _cm().level_of(job) or "deep"
    rid = job["id"]
    root = os.path.join(local_root(), rid)
    if in_drive(root):
        raise ValueError("격리 자리가 Drive 안")
    os.makedirs(root, exist_ok=True)
    tgt = info.get("target") or ""
    h0, n0 = tree_hash(tgt)
    seats = pick_seats(job, lv)
    pack = info.get("pack") or "coding"
    vt = int(r5m_conf("eng").get("verify_timeout") or 300)
    job["phase"] = "copy"
    base = os.path.join(root, "_base")
    cinfo = make_copy(tgt, base)
    vcmd = info.get("verify_cmd") or default_cmd(pack, base)
    if not info.get("verify_cmd") and x_on(job, "auto_verify"):          # 회차 5S — 호출자가 검증 명령을 주지 않았을 때: 무엇으로 쟀는지 밝히고, 없는 도구로 재지 않는다
        try:
            if vcmd and "-m pytest" in vcmd and not _cx()._has_mod("pytest"):
                vcmd = ""                                                # 5M 기본(pytest)인데 이 기기 파이썬에 pytest 가 없다 — 전 안 FAIL 대신 검증 SKIP
                _cx().warn(job, "ⓘ 기본 시험 명령(pytest)을 쓰지 않음 — 이 기기 파이썬에 pytest 없음(검증 SKIP · verify_cmd 를 주면 그 명령으로 잰다)")
            elif vcmd:
                info["verify_cmd_src"] = "분야 팩 기본 명령"
            elif pack == "coding":                                       # 기술 묶음의 기본 시험 명령(그 도구가 이 기기에 있을 때만)
                _st = (_cx().job_pick(job).get("stack") or _cx().stack_of(base))
                vcmd = _cx().default_verify(base, _st)
                if vcmd:
                    info["verify_cmd_src"] = f"기술 묶음 기본({_st})"
        except Exception:
            pass
    info["verify_cmd_used"] = vcmd
    info["copy"] = cinfo
    info["skipped_secret"] = count_skipped(tgt) if tgt and os.path.isdir(tgt) else 0
    tool = pack in ("media", "3d", "sim")                                # 회차 5Q — 도구형 팩: 배치(작업 기기) · 산출물 점검
    where = dict(where="local")
    wd0 = os.path.join(job.get("run_dir") or root, "work")
    if tool:
        import council_media as CMED
        vt = min(vt, int(CMED.conf("render_timeout") or 600))
        where = CMED.place("engineers", pack, info.get("need_vram_gb") or 0, doc=CMED.doctor_load(), job=job)
        info["placement"] = where
        job["_r5q"] = dict(job.get("_r5q") or {}, placement=where, pack=pack, host=CMED.host())
    bv = (run_verify(vcmd, base, vt) if vcmd and where.get("where") == "local" else
          dict(ran=False, tail=where.get("why", "")) if vcmd else dict(ran=False))
    info["baseline"] = dict(rc=bv.get("rc"), timeout=bv.get("timeout"), sec=bv.get("sec"), tail=bv.get("tail", "")[-800:],
                            passed=_passed(bv, check_expect(bv.get("out", ""), info.get("verify_expect"))))
    copies = {}
    for k in seats:
        d = os.path.join(root, k)
        shutil.copytree(base, d)
        copies[k] = d
        c = dict((job.get("cfg") or {}).get(k) or {})
        if k != "pplx":
            c.update(_ws=d, _ws_write="1")
            if x_on(job, "claude_exec"):
                c["_ws_exec"] = "1"                                       # 회차 5S — 격리 사본 안에서 Claude 좌석도 명령 실행(_claude_tool_args · 다른 좌석은 원래 열려 있음)
        job["cfg"][k] = c
    job["phase"] = "answer"
    out_rows = {}
    text_only_on = bool(x_val("eng", "diff_text_only", default=False))    # 회차 5S — 패치는 글 파일만 · 바이너리는 목록으로

    def one(k):
        if k not in seats:
            with A("LOCK"):
                job["results"][k].update(status="error", output="(이 깊이에서 쓰지 않는 좌석)", usable=False)
            return
        text_only = (k == "pplx")
        ok, out, meta = seat(job, k, impl_prompt(job, k, copies[k], info, text_only), "eng_impl", "구현")
        d = copies[k]
        diff, add, dele, nf = copy_diff(d)
        how = "좌석이 사본을 직접 고침"
        applied = bool(diff.strip())
        if not applied:
            dx = extract_diff(out)
            if dx:
                applied, how = apply_diff(d, dx)
                how = ("글로 낸 diff — " + how)
                diff, add, dele, nf = copy_diff(d)
                applied = applied and bool(diff.strip())
            else:
                how = "바뀐 것 없음"
        if tool and vcmd and applied:                                    # 회차 5Q — 작업자 길(같은 기기 = 로컬 run_verify · 다른 기기 = SSH)
            v = (CMED.run_unit(dict(cwd=d, cmd=vcmd, timeout=vt, run_id=rid, label=hashlib.sha1((rid + k).encode()).hexdigest()[:6]), where)
                 if where.get("where") in ("local", "remote") else dict(ran=False, tail=where.get("why", "")))
        else:
            v = run_verify(vcmd, d, vt) if (vcmd and applied) else dict(ran=False, tail="(적용된 패치 없음 — 검증 생략)" if not applied else "")
        ex = check_expect(v.get("out", ""), info.get("verify_expect")) if v.get("ran") else []
        me = None
        if tool and pack in ("media", "3d") and v.get("ran"):
            me = CMED.eng_media_eval(d, wd0, hashlib.sha1((rid + k).encode()).hexdigest()[:6], info.get("media_spec"), 0)
            frames = me["frames"]
        else:
            frames = media_frames(d, wd0, k) if (pack == "media" and v.get("ran")) else []
        ps = _passed(v, ex)
        if me is not None and ps is not None:
            ps = ps and me["ok"]
        out_rows[k] = dict(seat=k, ok=ok, applied=applied, how=how, diff=diff, add=add, dele=dele, files=nf,
                           verify=v, expect=ex, passed=ps, frames=frames)
        if text_only_on and applied:                                     # 회차 5S — 바이너리 덩어리는 패치에서 빼고 이름만(전체 패치는 diff_full)
            td, bins = _ap().text_only(diff)
            if bins:
                out_rows[k].update(diff=td, diff_full=diff, bins=bins)
        if me is not None:
            out_rows[k]["media"] = {x: me.get(x) for x in ("ok", "defects", "file", "strip", "preview", "inspect")}
        if tool and v.get("ran"):
            out_rows[k]["worker"] = dict(host=v.get("worker"), where=v.get("worker_where"), sec=v.get("sec"), gpu=v.get("gpu_peak_mb"))
            if v.get("code_sync"):
                out_rows[k]["worker"]["code_sync"] = v["code_sync"]
        _cm()._seat_finish(job, k)

    _cm()._parallel(job, one)
    # 익명 리뷰(다른 회사 좌석 · 이름 가린 diff + 검증 결과)
    order = shuffled([k for k in seats if out_rows.get(k, {}).get("applied")], rid)
    lets = dict(zip(order, letters(len(order))))
    rows = []
    for k in seats:
        r = out_rows.get(k) or dict(seat=k, applied=False, how="좌석 실패", diff="", add=0, dele=0, files=0, verify={}, expect=[], passed=None)
        rows.append(dict(r, letter=lets.get(k, "-"), add=r.get("add", 0), **{"del": r.get("dele", 0)},
                         vline=_vline(r.get("verify") or {}, r.get("expect")) + _mvline(r), pass_=r.get("passed"), defects=[], reviewed_by=[]))
    for r in rows:
        r["pass"] = bool(r.pop("pass_"))
    rvdir = ""
    if tool and any((out_rows.get(s) or {}).get("media", {}).get("strip") for s in order):     # 회차 5Q — 그림 리뷰: 안 기호 이름으로 띠 사본(작가 가림)
        rvdir = os.path.join(wd0, "review")
        os.makedirs(rvdir, exist_ok=True)
        for s in order:
            st = ((out_rows.get(s) or {}).get("media") or {}).get("strip") or ""
            if st and os.path.isfile(os.path.join(job.get("run_dir") or root, st)):
                shutil.copy2(os.path.join(job.get("run_dir") or root, st), os.path.join(rvdir, f"안_{lets[s]}.png"))
                out_rows[s]["review_png"] = f"안_{lets[s]}.png"
    reviews = []
    rfull = {}
    if eng_on(job, "review") and len(order) >= 1 and lv != "review" and x_on(job, "review_full"):
        # 회차 5S — 리뷰 좌석에 소스 diff 전부: 상한(값 칸 review_diff_chars) 안이면 지시문에 다 싣고, 넘으면 파일마다 고르게 나눠 싣되
        #   전문을 리뷰 폴더의 「안_X.diff」로 두어 좌석이 직접 열어 보게 한다(작업 폴더 = 리뷰 폴더 · 읽기 전용 — 그림 리뷰와 같은 꼴)
        rvdir = rvdir or os.path.join(wd0, "review")
        os.makedirs(rvdir, exist_ok=True)
        _cap = int(x_val("eng", "review_diff_chars", default=60000) or 60000)
        for s_ in order:
            fn_ = f"안_{lets[s_]}.diff"
            _w(os.path.join(rvdir, fn_), out_rows[s_]["diff"])
            shown, fi = _ap().fit(out_rows[s_]["diff"], _cap, fn_)
            bins_ = out_rows[s_].get("bins") or []
            ex_ = (f"패치 전문: `{fn_}`(작업 폴더에서 직접 열어 본다 — {fi['total']:,}자 · 파일 {fi['files']}개"
                   + (f" · 아래에는 {fi['cut_files']}개 파일을 줄여 실었다" if fi["cut_files"] else " · 아래가 전부다") + ")\n"
                   + (f"바이너리 {len(bins_)}개(패치에서 뺌 — 이름만): " + ", ".join(bins_[:12]) + (" …" if len(bins_) > 12 else "") + "\n" if bins_ else ""))
            rfull[s_] = dict(show=shown, extra=ex_, info=fi)
        info["review_full"] = dict(cap=_cap, cut={lets[s_]: rfull[s_]["info"]["cut_files"] for s_ in order if rfull[s_]["info"]["cut_files"]},
                                   chars={lets[s_]: rfull[s_]["info"]["total"] for s_ in order})
    if eng_on(job, "review") and len(order) >= 1 and lv != "review":
        comp = {k: _cm().company_of(k) for k in job["engines"]}
        revs = [k for k in ("claude", "codex", "gemini") if k in seats][:2] or [k for k in seats if k != "pplx"][:1]
        job["phase"] = "rebut"

        def rv(k):
            items = [dict(letter=lets[s], diff=out_rows[s]["diff"], vline=_vline(out_rows[s]["verify"], out_rows[s]["expect"]) + _mvline(out_rows[s]),
                          png=out_rows[s].get("review_png", ""))
                     | (dict(diff_show=rfull[s]["show"], extra=rfull[s]["extra"]) if s in rfull else {})
                     for s in order if comp.get(s) != comp.get(k)]
            items.sort(key=lambda x: x["letter"])
            if not items:
                return
            if rvdir:                                                    # 그림을 볼 수 있게 — 작업 폴더 = 리뷰 띠 폴더(읽기 전용 · judge_round 와 같은 꼴)
                c = dict((job.get("cfg") or {}).get(k) or {})
                c.update(_ws=rvdir, _ws_write="")
                with A("LOCK"):
                    saved = job["cfg"].get(k)
                    job["cfg"][k] = c
                try:
                    ok, out, _ = seat(job, k, review_prompt(job, items, info), "eng_review", "익명 코드 리뷰")
                finally:
                    with A("LOCK"):
                        job["cfg"][k] = saved
            else:
                ok, out, _ = seat(job, k, review_prompt(job, items, info), "eng_review", "익명 코드 리뷰")
            pr = parse_review(out, [x["letter"] for x in items])
            reviews.append(dict(by=k, letters=[x["letter"] for x in items], parsed=pr, text=out[-6000:], ok=ok,
                                nom=parse_nominee(out, [x["letter"] for x in items])))
        ths = [threading.Thread(target=rv, args=(k,), daemon=True) for k in revs]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        for rw in reviews:
            for r in rows:
                got = rw["parsed"].get(r["letter"])
                if got is not None:
                    r["defects"] = list(r["defects"]) + got
                    r["reviewed_by"].append(rw["by"])
    ranked = best_order([r for r in rows if r.get("applied")])
    best = ranked[0] if ranked else None
    merged = None
    if best and len(ranked) >= 2 and eng_on(job, "merge") and "claude" in job["engines"]:
        merged = merge_pass(job, root, base, ranked[:2], vcmd, vt, info)
        if merged and merged.get("pass") and not best.get("pass"):
            best = merged
    if x_val("eng", "split_flag", default=False) and best and best is not merged:     # 회차 5S — 채택 갈림(규칙 ≠ 리뷰 지명)
        sp = split_of(best, reviews, _cm()._seat_label)
        if sp:
            info["split"] = {x: sp[x] for x in ("split", "best", "noms", "diff")}
            if sp.get("line"):
                info["split"]["line"] = sp["line"]
                _cx().warn(job, sp["line"])
    ap = None
    if x_on(job, "apply"):                                               # 회차 5S — 검증을 통과한 채택 안을 원 대상에 반영(사용자 12-18)
        try:
            ap = apply_best(job, info, best, root, tgt, h0, vcmd, vt, tool)
        except Exception as e:
            ap = dict(done=False, why=f"반영 예외 — {type(e).__name__}: {e}"[:240])
        info["apply"] = ap
        _cx().warn(job, ("ⓘ 원 대상에 반영함 — " + ap.get("line", "") if ap.get("done") else
                         ("⚠ " if ap.get("rolled_back") else "ⓘ ") + "원 대상에 반영하지 않음 — " + str(ap.get("why") or "")))
        job.setdefault("_r5s", {})["apply"] = {x: ap.get(x) for x in ("done", "why", "counts", "rolled_back", "manifest") if ap.get(x) is not None}
    # work/ — 안마다 .diff · 채택 패치(머리 1줄)
    wd = os.path.join(job.get("run_dir") or root, "work")
    os.makedirs(wd, exist_ok=True)
    wfiles = []
    hdr = ("# 원 저장소에 쓰지 않음 — 반영은 부른 쪽(`git apply --check adopted.diff` 뒤 `git apply adopted.diff`) · 합의부 Engineers run "
           + rid + "\n")
    if ap is not None:
        hdr = (("# 원 대상에 반영함 — " + ap.get("line", "") + f" · 되돌리기: python council.py rollback {rid}") if ap.get("done") else
               ("# 원 대상에 반영하지 않음 — " + str(ap.get("why") or "") + " · 손으로 반영: `git apply --check adopted.diff` 뒤 `git apply adopted.diff`")
               ) + " · 합의부 Engineers run " + rid + "\n"
    for r in rows:
        if r.get("applied"):
            fn = f"eng_{r['letter']}_{r['seat']}.diff"
            _w(os.path.join(wd, fn), r["diff"])
            wfiles.append(dict(name=fn, rel="work/" + fn, size=len(r["diff"].encode("utf-8"))))
    if merged and merged.get("diff"):
        _w(os.path.join(wd, "eng_merged.diff"), merged["diff"])
        wfiles.append(dict(name="eng_merged.diff", rel="work/eng_merged.diff", size=len(merged["diff"].encode("utf-8"))))
    if best:
        _w(os.path.join(wd, "adopted.diff"), hdr + best["diff"])
        wfiles.append(dict(name="adopted.diff", rel="work/adopted.diff", size=len((hdr + best["diff"]).encode("utf-8"))))
        if best.get("diff_full"):                                        # 회차 5S — 바이너리까지 든 전체 패치(글 패치와 따로)
            _w(os.path.join(wd, "adopted.full.diff"), hdr + best["diff_full"])
            wfiles.append(dict(name="adopted.full.diff", rel="work/adopted.full.diff", size=len((hdr + best["diff_full"]).encode("utf-8"))))
    if rfull and os.path.isdir(os.path.join(wd, "review")):               # 리뷰 좌석이 본 패치 전문(안 기호 이름)
        for s_ in order:
            wfiles.append(dict(name=f"review/안_{lets[s_]}.diff", rel=f"work/review/안_{lets[s_]}.diff", size=0))
    for r in rows:
        for fr in r.get("frames") or []:
            wfiles.append(dict(name=os.path.basename(fr), rel=fr, size=0))
        for x in ("strip", "preview"):                                   # 회차 5Q — 대표 프레임 띠 · 저해상 미리보기
            fr = (r.get("media") or {}).get(x)
            if fr:
                wfiles.append(dict(name=os.path.basename(fr), rel=fr, size=0))
    if tool and best and (best.get("media") or {}).get("file"):          # 채택 안의 원본 렌더 → work/(크기 상한 안에서만)
        bsrc =os.path.join(local_root(), rid, best["seat"], best["media"]["file"])
        try:
            if os.path.isfile(bsrc) and os.path.getsize(bsrc) <= float(CMED.conf("max_mb") or 500) * 1048576:
                dst = os.path.join(wd, "adopted_" + os.path.basename(bsrc))
                shutil.copy2(bsrc, dst)
                wfiles.append(dict(name=os.path.basename(dst), rel="work/" + os.path.basename(dst), size=os.path.getsize(dst)))
        except OSError:
            pass
    h1, n1 = tree_hash(tgt)
    keep = keep_copies(root, rid)
    info.update(hash_before=h0, hash_after=h1, hash_files=n0, hash_same=(h0 == h1), keep=keep, sec=_sec(t0),
                seats=seats, best=(best or {}).get("letter"), best_seat=(best or {}).get("seat"))
    job["_eng"] = dict(rows=[{x: r.get(x) for x in ("seat", "letter", "applied", "how", "add", "del", "files", "pass", "vline",
                                                     "defects", "reviewed_by", "expect", "frames") + (("media", "worker") if tool else ())
                              + (("bins",) if r.get("bins") else ())}
                             | dict(tail=(r.get("verify") or {}).get("tail", "")[-1200:]) for r in rows],
                       reviews=[dict(by=x["by"], letters=x["letters"], ok=x["ok"]) | (dict(nom=x["nom"]) if x.get("nom") and "split" in info else {})
                                for x in reviews],
                       merged=({x: merged.get(x) for x in ("pass", "vline", "add", "del")} if merged else None),
                       info={x: info.get(x) for x in ("target_src", "pack", "verify_cmd_used", "baseline", "copy", "skipped_secret",
                                                       "hash_before", "hash_after", "hash_files", "hash_same", "keep", "sec", "seats",
                                                       "best", "best_seat", "bundle_files") + (("placement", "media_spec", "need_vram_gb") if tool else ())
                             + tuple(x for x in ("apply", "split", "verify_cmd_src", "review_full") if x in info)},
                       env_names=next(((r.get("verify") or {}).get("env_names") for r in rows if (r.get("verify") or {}).get("ran")),
                                      bv.get("env_names") or sorted(clean_env(base))),
                       strip_names=strip_names())
    _write_work_list(job, wfiles)
    job["final_md"] = eng_final_md(job, rows, reviews, best, merged, info)
    job["report_output"] = job["final_md"].split("\n", 1)[1] if "\n" in job["final_md"] else job["final_md"]
    job["report_status"] = "done"


def merge_pass(job, root, base, top2, vcmd, vt, info):
    """합친 패치 — 1위 안을 적용한 새 사본에서 Claude 가 2위 안의 좋은 점을 합친다 → 다시 검증."""
    d = os.path.join(root, "merge")
    shutil.copytree(base, d)
    ok_a, _ = apply_diff(d, top2[0].get("diff_full") or top2[0]["diff"])
    if not ok_a:
        return None
    _git(["add", "-A"], d)
    _git(["commit", "-q", "-m", "top1"], d)
    c = dict((job.get("cfg") or {}).get("claude") or {})
    c.update(_ws=d, _ws_write="1")
    if x_on(job, "claude_exec"):
        c["_ws_exec"] = "1"
    saved = job["cfg"].get("claude")
    job["cfg"]["claude"] = c
    _rl = _role(job, "merge")
    _mcap = int(x_val("eng", "review_diff_chars", default=15000) or 15000) if x_on(job, "review_full") else 15000
    p = ((_rl + "\n\n") if _rl else "") + ("[합친 패치] 작업 폴더에는 1위 안이 이미 적용돼 있다. 아래 2위 안에서 1위 안에 없는 좋은 점만 골라 "
         "작업 폴더 파일에 합쳐라(나쁜 점·충돌은 버린다). 이 폴더 밖에는 쓰지 않는다.\n[과제]\n" + _task(job)
         + f"\n[검증 명령] {vcmd}\n\n[2위 안]\n```diff\n{top2[1]['diff'][:_mcap]}\n```\n\n답에는 합친 요지 3줄.")
    try:
        seat(job, "claude", p, "eng_merge", "합친 패치")
    finally:
        job["cfg"]["claude"] = saved
    _git(["reset", "-q", "--soft", "HEAD~1"], d)
    diff, add, dele, _ = copy_diff(d)
    v = run_verify(vcmd, d, vt) if vcmd else dict(ran=False)
    ex = check_expect(v.get("out", ""), info.get("verify_expect")) if v.get("ran") else []
    out = dict(seat="합침", letter="합침", diff=diff, add=add, **{"del": dele}, pass_=None, vline=_vline(v, ex),
               **{"pass": bool(_passed(v, ex))}, applied=bool(diff.strip()), defects=[])
    if x_val("eng", "diff_text_only", default=False) and out["applied"]:   # 회차 5S — 합친 패치도 글 파일만(전체는 diff_full)
        td, bins = _ap().text_only(diff)
        if bins:
            out.update(diff=td, diff_full=diff, bins=bins)
    return out


def applied_root():
    """반영 기록 자리 — <격리 자리>/_applied/<run>/(manifest.json · before/ · after/) · Drive 밖."""
    return os.path.join(local_root(), "_applied")


def apply_best(job, info, best, root, tgt, h0, vcmd, vt, tool=False):
    """회차 5S — 검증을 통과한 채택 안을 원 대상에 반영한다(사용자 12-18 결정 · 설계도 v1.3 §6-1).
       조건: 채택 안이 기계 검증 통과(SKIP 은 통과가 아니다) · 대상이 이 기기의 경로 · 사본을 뜬 뒤 원 대상이 바뀌지 않음.
       어긋나면 반영하지 않고 사유만 — 채택 패치는 work/adopted.diff 에 그대로 있다. → dict(done, why | line, counts, files, manifest, verify_after, rolled_back)."""
    AP = _ap()
    src = info.get("target_src") or ""
    why = ""
    if not best:
        why = "채택 안 없음"
    elif not best.get("pass"):
        why = ("채택 안이 검증을 통과하지 못함" if info.get("verify_cmd_used") else
               "검증 명령 없음(SKIP 은 통과가 아니다) — verify_cmd 를 주면 통과한 안을 반영한다")
    elif not tgt or not os.path.exists(tgt):
        why = "원 대상 없음(빈 폴더에서 새로 지음) — 결과는 run 폴더 work/"
    elif src == "첨부 묶음":
        why = "첨부 묶음으로 부름 — 원본이 부른 기기에 있어 여기서 반영할 수 없다(부른 쪽이 work/adopted.diff 적용)"
    else:
        h_now, _ = tree_hash(tgt)
        if h_now != h0:
            why = "원 대상이 사본을 뜬 뒤 바뀜 — 덮어쓰지 않음"
    if why:
        return dict(done=False, why=why)
    copy_dir = os.path.join(root, "merge" if best.get("seat") == "합침" else best["seat"])
    rows = AP.changed(copy_dir, _git)
    cfg = x_val("eng", "apply", default={}) or {}
    bins = set(best.get("bins") or [])
    held = []
    if bins and not _truthy(cfg.get("binaries", False)):                  # 바이너리는 리뷰 좌석이 내용을 보지 못한 것 — 기본은 반영하지 않는다(값 칸 apply.binaries)
        held = [p for _, p in rows if p in bins]
        rows = [(st, p) for st, p in rows if p not in bins]
    man = AP.apply_copy(copy_dir, tgt, job["id"], applied_root(), rows, max_mb=cfg.get("max_mb") or 200,
                        note=f"합의부 Engineers 안 {best.get('letter')}({best.get('seat')})")
    if not man.get("ok"):
        return dict(done=False, why=str(man.get("why") or man.get("state") or "반영 실패"), skipped=man.get("skipped") or [])
    cnt = man.get("counts") or {}
    out = dict(done=True, counts=cnt, files=[f["path"] for f in man.get("files") or []][:200], n=len(man.get("files") or []),
               skipped=(man.get("skipped") or []) + [dict(path=p, why="바이너리 — 반영하지 않음(work/adopted.full.diff · 보관 사본)") for p in held],
               manifest=man.get("manifest"), at=man.get("at"))
    out["line"] = (f"파일 {out['n']}개(더함 {cnt.get('A', 0)} · 고침 {cnt.get('M', 0)} · 뺌 {cnt.get('D', 0)})"
                   + (f" · 바이너리 {len(held)}개는 반영하지 않음" if held else ""))
    if _truthy(cfg.get("verify_after", True)) and vcmd and not tool:      # 원 대상에서 같은 검증 명령을 다시 — 실패하면 스스로 되돌림
        cwd = tgt if os.path.isdir(tgt) else os.path.dirname(tgt)
        venv_ = clean_env(None)
        venv_["PYTHONDONTWRITEBYTECODE"] = "1"                            # 원 대상에 찌꺼기를 남기지 않는다(__pycache__ · .pytest_cache)
        venv_["PYTEST_ADDOPTS"] = (str(venv_.get("PYTEST_ADDOPTS") or "") + " -p no:cacheprovider").strip()
        v = run_verify(vcmd, cwd, vt, env=venv_)
        ex = check_expect(v.get("out", ""), info.get("verify_expect")) if v.get("ran") else []
        okv = _passed(v, ex)
        out["verify_after"] = dict(passed=okv, line=_vline(v, ex), tail=(v.get("tail") or "")[-800:])
        out["line"] += " · 반영 뒤 원 대상 검증 " + ("통과" if okv else "실패")
        if okv is False:
            rb = AP.rollback(job["id"], applied_root(), why="반영 뒤 원 대상 검증 실패")
            out.update(done=False, rolled_back=True, rollback={x: rb.get(x) for x in ("ok", "state", "restored", "conflicts")},
                       why="반영 뒤 원 대상에서 검증 실패 — 스스로 되돌림(" + _vline(v, ex) + ")"
                           + ("" if rb.get("ok") else " · ★되돌리지 못한 파일 " + str(len(rb.get("conflicts") or []))))
    elif tool:
        out["line"] += " · 반영 뒤 재검증 생략(도구형 팩 — 렌더를 다시 돌리지 않음)"
    return out


def rollback(run_id, force=False):
    """회차 5S — 반영 되돌리기(화면·CLI·MCP 공용) → dict(ok, state, restored, conflicts, target)."""
    return _ap().rollback(str(run_id), applied_root(), force=bool(force), why="사람이 되돌림")


def keep_copies(root, rid):
    """격리 사본 → 보관 폴더로 옮김(삭제 0) · 보관 상한 넘으면 경고만."""
    kr = os.path.join(local_root(), "_keep")
    os.makedirs(kr, exist_ok=True)
    dst = os.path.join(kr, rid)
    moved, err = False, None
    for i in range(5):                          # 회차 5N — Windows 에서 방금 끝난 git·검증 프로세스·검색 색인이 손잡이를 잠깐 쥐면 PermissionError(사슬 실측 1회) → 1초 간격 다시
        try:
            shutil.move(root, dst)
            moved = True
            break
        except PermissionError as e:
            err = e
            time.sleep(1)
        except Exception as e:
            err = e
            break
    if not moved:
        dst = f"옮기기 실패({type(err).__name__}) — 그 자리 {root}"
    n = len([x for x in os.listdir(kr) if os.path.isdir(os.path.join(kr, x))])
    cap = int(r5m_conf("eng").get("keep_max") or 40)
    return dict(path=dst, moved=moved, kept=n, cap=cap, over=max(0, n - cap))


def _w(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _write_work_list(job, files):
    d = job.get("run_dir")
    if not d or not files:
        return
    cur = _cm().work_list(d) or {}
    have = {f["name"]: f for f in cur.get("files") or []}
    for f in files:
        have[f["name"]] = f
    _cm().write_atomic(os.path.join(d, "work_files.json"),
                       json.dumps(dict(ws="", src="r5m", files=list(have.values())), ensure_ascii=False, indent=1))


def _cell(s):
    return str(s if s is not None else "—").replace("|", "/").replace("\n", " ")


def eng_final_md(job, rows, reviews, best, merged, info):
    lab = _cm()._seat_label
    passed = [r for r in rows if r.get("pass")]
    L = ["# 최종보고서 — 합의부 Engineers", "", "## 질문", "", _task(job), "", "## 1. 결론", ""]
    if best:
        L.append(f"- 채택: 안 {best['letter']}({lab(best['seat']) if best['seat'] in job['engines'] else best['seat']}) — "
                 + ("검증 통과" if best.get("pass") else "검증 통과 못 함(통과 안 없음 — 가장 나은 안)")
                 + f" · 리뷰 결함 {len(best.get('defects') or [])} · 바뀐 줄 +{best.get('add', 0)}/-{best.get('del', 0)}")
    else:
        L.append("- 채택할 패치 없음 — 어느 좌석도 적용되는 변경을 내지 못함")
    L.append(f"- 검증 통과 {len(passed)}/{len(rows)}안 · 검증 명령 `{info.get('verify_cmd_used') or '없음'}` · 기준(고치기 전) "
             + ("통과" if (info.get("baseline") or {}).get("passed") else "실패" if (info.get("baseline") or {}).get("passed") is False else "안 돌림"))
    ap = info.get("apply")                                               # 회차 5S — 원 대상 반영(값 칸 r5s.eng.apply · 끄면 None = 5M 글 그대로)
    if ap is None:
        L.append("- 원 대상 쓰기 0 — " + ("해시 전·후 같음" if info.get("hash_same") else "★해시 전·후 다름(다른 프로세스가 고쳤을 수 있음 — 안전 부록)")
                 + " · 채택 패치는 run 폴더 `work/adopted.diff`(반영은 부른 쪽)")
    elif ap.get("done"):
        L.append("- 원 대상에 반영함 — " + ap.get("line", "") + f" · 되돌리기 `python council.py rollback {job.get('id')}`(반영 전 원본 보관)")
    else:
        L.append("- 원 대상에 반영하지 않음 — " + str(ap.get("why") or "") + " · 채택 패치는 run 폴더 `work/adopted.diff`"
                 + ("" if info.get("hash_same") else " · ★원 대상 해시 전·후 다름(안전 부록)"))
    if (info.get("split") or {}).get("line"):
        L.append("- " + info["split"]["line"].lstrip("⚠ "))
    if info.get("verify_cmd_src"):
        L.append(f"- 검증 명령은 호출자가 주지 않아 {info['verify_cmd_src']}을 썼다: `{info.get('verify_cmd_used') or ''}`")
    if merged:
        L.append(f"- 합친 패치: {merged.get('vline')} · " + ("채택" if best is merged else "채택 안 함(1위 안이 통과)"))
    L += ["", "## 2. 검증표", "", "| 안 | 좌석 | 적용됨 | 통과 | 검증 | 실패 꼬리 | 바뀐 줄 | 리뷰 결함 |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda x: x["letter"]):
        tail = "" if r.get("pass") else (((r.get("verify") or {}).get("tail") or "").strip().splitlines() or [""])[-1][:160]
        L.append(f"| {r['letter']} | {lab(r['seat'])} | {'예 — ' + r['how'] if r.get('applied') else '아니오 — ' + r['how']} | "
                 f"{'○' if r.get('pass') else '×' if r.get('applied') else '—'} | {_cell(r.get('vline'))} | {_cell(tail)} | "
                 f"+{r.get('add', 0)}/-{r.get('del', 0)} | {len(r.get('defects') or [])} |")
    L += ["", "## 3. 리뷰 요지", ""]
    if not reviews:
        L.append("- 리뷰 안 함(빠름 · 또는 적용된 안 없음 · 값 칸 eng.review 끔)")
    for r in sorted(rows, key=lambda x: x["letter"]):
        if r.get("defects"):
            L.append(f"- 안 {r['letter']}: " + " / ".join(f"[{s}] {t}" for s, t in r["defects"][:6]))
    if reviews:
        L.append("- 리뷰 좌석: " + ", ".join(f"{lab(x['by'])}(안 {'·'.join(x['letters'])} — 자기 회사 안 제외)" for x in reviews)
                 + " · 순위·투표 아님 — 결함 목록만")
    L += ["", "## 4. 채택 패치", ""]
    if best:
        L += [("`work/adopted.diff` — 머리 1줄: 「원 저장소에 쓰지 않음 — 반영은 부른 쪽」" if ap is None else
               "`work/adopted.diff` — 머리 1줄에 반영 여부·되돌리는 명령"
               + (f" · 바이너리 {len(best.get('bins') or [])}개는 패치에서 빼고 `work/adopted.full.diff` 에(이름: " + ", ".join((best.get("bins") or [])[:8]) + ")"
                  if best.get("bins") else "")), "", "```diff",
              "\n".join(best["diff"].splitlines()[:150]) + ("\n… (전문은 work/adopted.diff)" if best["diff"].count("\n") > 150 else ""), "```"]
    else:
        L.append("- 없음")
    if ap is None:
        L += ["", "## 5. 반영하는 법", "",
              "1. run 폴더 `work/adopted.diff` 를 원 저장소 뿌리에 두고 `git apply --check adopted.diff` 로 먼저 확인한다(머리 1줄은 주석이라 무시된다).",
              "2. 통과하면 `git apply adopted.diff` → 같은 검증 명령을 원 저장소에서 다시 돌린다.",
              "3. 반영 여부는 부른 쪽이 정한다 — 합의부는 원 저장소에 쓰지 않았다.", "",
              "## 지금 정해야 할 것", ""]
        L.append(f"- 채택 패치(안 {best['letter']})를 원 저장소에 반영할지 — 부른 쪽" if best else "- 패치 없음 — 과제를 다시 쓰거나 검증 명령을 고쳐 다시 부를지")
    elif ap.get("done"):
        va = ap.get("verify_after") or {}
        L += ["", "## 5. 반영 기록 · 되돌리는 법", "",
              f"- 반영: {ap.get('line', '')} · 기록 `{ap.get('manifest') or ''}`(파일마다 앞·뒤 sha256 · 덮어쓰기 전 원본은 같은 폴더 before/)",
              "- 반영한 파일: " + ", ".join(f"`{x}`" for x in (ap.get("files") or [])[:30]) + (" …" if (ap.get("n") or 0) > 30 else ""),
              ("- 반영 뒤 원 대상 검증: " + str(va.get("line") or "")) if va else "- 반영 뒤 원 대상 검증: 안 돌림",
              f"- 되돌리기: `python council.py rollback {job.get('id')}` 또는 `POST /api/eng/rollback {{\"run_id\": \"{job.get('id')}\"}}` — "
              "반영 뒤 사람이 다시 고친 파일은 건드리지 않고 「충돌」로 알린다(force 로만 덮음)."]
        if ap.get("skipped"):
            L.append("- 반영에서 뺀 것: " + " / ".join(f"{x.get('path')}({x.get('why')})" for x in ap["skipped"][:10]))
        L += ["", "## 지금 정해야 할 것", "", "- 없음 — 검증을 통과한 채택 안을 원 대상에 반영했다(마음에 들지 않으면 위 되돌리기)"
              + (" · 다만 채택 갈림이 있다 — 리뷰 좌석이 지명한 안을 볼 것" if (info.get("split") or {}).get("split") else "")]
    else:
        L += ["", "## 5. 반영하는 법", "",
              f"- 반영하지 않은 사유: {ap.get('why')}",
              "1. run 폴더 `work/adopted.diff` 를 원 저장소 뿌리에 두고 `git apply --check adopted.diff` 로 먼저 확인한다(머리 1줄은 주석이라 무시된다).",
              "2. 통과하면 `git apply adopted.diff` → 같은 검증 명령을 원 저장소에서 다시 돌린다.", "",
              "## 지금 정해야 할 것", ""]
        L.append((f"- 채택 패치(안 {best['letter']})를 손으로 반영할지 — 위 사유를 먼저 볼 것") if best else "- 패치 없음 — 과제를 다시 쓰거나 검증 명령을 고쳐 다시 부를지")
    L += ["", "## 6. 미확인·위험", ""]
    risk = []
    if not info.get("verify_cmd_used"):
        risk.append("검증 명령이 없어 기계 검증을 하지 못했다 — 통과 판정 없음(PENDING)")
    if info.get("pack") == "3d":
        risk.append("3D 팩은 준비 중(blender 없음) — 가까운 길 코딩 팩으로 돌렸다")
    if info.get("pack") == "media" and not shutil.which("ffmpeg"):
        risk.append("영상 팩 — ffmpeg 없음 · 프레임 캡처 못 함")
    if not passed and rows:
        risk.append("통과한 안이 없다 — 채택 패치는 「가장 나은 안」일 뿐 검증되지 않았다")
    for r in rows:
        if r.get("expect"):
            bad = [e for e in r["expect"] if not e["ok"]]
            if bad and r.get("applied"):
                risk.append(f"안 {r['letter']} 기대값 벗어남 — " + ", ".join(f"{e['name']} {e['got']} (기대 {e['value']}±{e['tol']})" for e in bad))
    L += [f"- {x}" for x in risk] or ["- 없음(검증·리뷰 범위 안)"]
    kp = info.get("keep") or {}
    L += ["", "## 안전 부록(기계 기록)", "",
          f"- 격리 위치: `{(kp.get('path') or '')}`(Drive 밖 · 끝난 뒤 보관 폴더로 옮김 · 삭제 0 · 보관 {kp.get('kept')}/{kp.get('cap')}"
          + (f" · ★상한 넘음 {kp['over']} — 사람이 정리" if kp.get("over") else "") + ")",
          f"- 대상: {info.get('target_src')}" + (f" · 첨부 묶음 {info.get('bundle_files')}파일" if info.get("bundle_files") else "")
          + f" · 사본 {((info.get('copy') or {}).get('files'))}파일"
          + (f" · 사본에서 뺀 비밀 계열 이름 {info.get('skipped_secret', 0)}개(.env·*.bak·키 — 열지 않음)" if not x_val("eng", "copy_secrets", default=False) else ""),
          f"- 원 대상 해시 전 `{(info.get('hash_before') or '')[:16]}` · 후 `{(info.get('hash_after') or '')[:16]}` · 파일 {info.get('hash_files')} · "
          + ("같음" if info.get("hash_same") else ("다름(반영함)" if (ap or {}).get("done") else "다름")),
          "- 검증 실행 환경 변수(이름만): " + ", ".join((job.get("_eng") or {}).get("env_names") or []) + " · 인증값 0",
          "- 좌석 CLI 하위 환경에서 뺀 이름(이 질의만): " + (", ".join((job.get("_eng") or {}).get("strip_names") or []) or "없음"),
          f"- 시간 상한: 검증 {int(r5m_conf('eng').get('verify_timeout') or 300)}초 · 좌석 {job.get('timeout')}초 · 소요 {info.get('sec')}초"]
    return "\n".join(L) + "\n"


# ================================================================== Design — 출품 · 익명 전시 · 캡처 · 심사 · 결선
_BLK = re.compile(r"(?ms)^#{2,4}\s*출품\s*(\d+)\s*[—\-–:]?\s*(.*?)\n(.*?)```(svg|html|xml)?\s*\n(.*?)```")


def parse_entries(text, form, cap):
    """좌석 글 → [{title, intent, code}] — 「### 출품 n — 제목」 + 의도 + ```svg|html 블록. 제목 없으면 코드 블록만."""
    out = []
    for m in _BLK.finditer(text or ""):
        code = m.group(5).strip()
        if form == "svg" and "<svg" not in code:
            continue
        if form == "html" and "<" not in code:
            continue
        out.append(dict(title=m.group(2).strip()[:80] or f"출품 {m.group(1)}", intent=_plain(m.group(3))[:300], code=code))
    if not out:
        for i, m in enumerate(re.finditer(r"```(svg|html|xml)?\s*\n(.*?)```", text or "", re.S)):
            code = m.group(2).strip()
            if (form == "svg" and "<svg" in code) or (form == "html" and "<" in code):
                out.append(dict(title=f"출품 {i + 1}", intent="", code=code))
    return out[:cap]


def _plain(s):
    return re.sub(r"\s+", " ", re.sub(r"[#*`>]", "", s or "")).strip()


def entry_prompt(job, n, form, assumed):
    sz = "1080×1080 한 장(HTML 하나 · 외부 파일 없이 인라인 CSS · 웹 글꼴은 시스템 글꼴로)" if form == "html" else "정사각 SVG(viewBox 0 0 64 64 권장 · 단색)"
    _rl = _role(job, "entry")
    return ((_rl + "\n\n") if _rl else "") + (
        f"[브리프]\n{_task(job)}\n\n"
        + ("[가정한 것 — 브리프에 없어서 정함]\n" + "\n".join("- " + a for a in assumed) + "\n\n" if assumed else "")
        + f"[출품] 이 브리프에 맞는 출품작 {n}점을 낸다 — 꼴: {sz}. 서로 다른 방향으로.\n"
        "★기존 로고·캐릭터·작품·브랜드를 본뜨지 않는다(본뜸은 실격). 브리프가 정하지 않은 것은 스스로 정하고 「가정:」 한 줄로 밝힌다.\n"
        "[내는 꼴 — 기계가 읽는다] 출품마다:\n### 출품 1 — <제목>\n<의도 한두 줄 · 가정: …>\n```" + ("html" if form == "html" else "svg")
        + "\n<코드 전문>\n```\n(파일을 만들 필요 없다 — 답 글의 코드 블록만 기계가 거둔다.)")


def judge_prompt(job, items, form, small):
    _rl = _role(job, "judge")
    L = [((_rl + "\n\n") if _rl else ""),
         "[심사 — 익명 전시] 작업 폴더에 출품작 그림(PNG)이 있다. 작가는 가려져 있고 순서는 무작위다. 각 파일을 직접 열어 보고 채점하라.\n",
         f"[브리프]\n{_task(job)}\n\n[출품]\n"]
    for x in items:
        L.append(f"- 출품 {x['letter']}: `{x['png']}`" + (f" · 작은 크기 `{x['png_small']}`({small}px)" if x.get("png_small") else "")
                 + (f" · 의도: {x['intent'][:160]}" if x.get("intent") else "")
                 + (f" · 기계 점검: {x['lint']}" if x.get("lint") else "") + "\n")        # 회차 5S — 코드에서 잰 사실(끔 = 칸 없음)
    L.append("\n[채점 5항 — 각 1~5] 적합(브리프 적합) · 가독(가독성" + (f" — {small}px 에서도 읽히는가" if form == "svg" else "") + ") · 독창(독창성) · "
             "일관(일관성) · 제작(제작 가능성). 실격 = 기존 로고·캐릭터·작품 본뜸 또는 브리프 위반(이유 필수).\n"
             "[내는 꼴 — 기계가 읽는다] 출품마다 한 줄:\n출품 A | 적합 4 | 가독 5 | 독창 3 | 일관 4 | 제작 5 | 실격 아니오 | 평: <한 줄>\n"
             "(실격이면 「실격 예 — 본뜸: <무엇>」 또는 「실격 예 — 위반: <무엇>」) · 그림을 열지 못했으면 「출품 A | 열지 못함」.")
    return "".join(L)


_JL = re.compile(r"출품\s*([A-Z]\d?)\s*\|\s*적합\s*(\d)\s*\|\s*가독\s*(\d)\s*\|\s*독창\s*(\d)\s*\|\s*일관\s*(\d)\s*\|\s*제작\s*(\d)\s*\|\s*실격\s*(예|아니오)([^|]*)\|?\s*(?:평\s*[:：]\s*(.*))?")


def parse_judge(text):
    out = {}
    for m in _JL.finditer(text or ""):
        sc = [int(m.group(i)) for i in range(2, 7)]
        out[m.group(1)] = dict(scores=sc, total=sum(sc), dq=(m.group(7) == "예"), dq_why=_plain(m.group(8)).lstrip("—- ").strip()[:200],
                               note=_plain(m.group(9) or "")[:240])
    return out


def capture(entries, out_dir, form, size, small, timeout):
    """출품 → 같은 크기 PNG(Playwright + Edge · 별도 프로세스 · 시간 상한) · SVG 는 작은 크기도. → {letter: {png, png_small, err}}."""
    job = dict(entries=[dict(letter=e["letter"], src=e["src"]) for e in entries], out=out_dir, form=form, size=size, small=small)
    jp = os.path.join(out_dir, "_capture_job.json")
    _w(jp, json.dumps(job, ensure_ascii=False))
    env = clean_env(out_dir)
    env.pop("MULTIAI_NO_CLI", None)
    for k in ("PLAYWRIGHT_BROWSERS_PATH",):
        if k in os.environ:
            env[k] = os.environ[k]
    env["LOCALAPPDATA"] = os.environ.get("LOCALAPPDATA", env["LOCALAPPDATA"])     # Playwright 브라우저 자리
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", os.path.abspath(__file__), "--capture", jp], capture_output=True,
                           timeout=timeout, env=env, cwd=out_dir)
        res_p = os.path.join(out_dir, "_capture_res.json")
        if os.path.isfile(res_p):
            with open(res_p, encoding="utf-8") as fh:
                return json.load(fh)
        return {"_err": (p.stderr or b"").decode("utf-8", "replace")[-500:]}
    except Exception as e:
        return {"_err": f"{type(e).__name__}: {e}"}


_MEDIA_KEYS = ("video", "preview", "frames", "pages", "pptx", "pdf", "script", "asr_sim", "asr_device", "inspect", "check", "mok", "mdefects",
               "mcheck", "sec_render", "style")


def _media_capture(items, gd, form, job, where):
    """회차 5Q — 영상·PPT 출품 → 렌더·기계 점검·대표 그림(띠) → {letter: {png(띠), video|pptx, …}} · 배치가 이 기기가 아니면 err."""
    import council_media as CMED
    remote = where.get("where") == "remote"                              # COUNCIL-1S — 윈도 작업자(새PC)의 같은 파이프라인
    if where.get("where") != "local" and not remote:
        return {g["letter"]: dict(err=where.get("why", "도구 없음")) for g in items}
    out = {}

    def one(g):
        try:
            fn = ((lambda e, d, L, j: CMED.remote_pipeline(form, e, d, L, j, where)) if remote else
                  CMED.video_pipeline if form == "video" else CMED.pptx_pipeline)
            r = fn(dict(code=g.get("code") or _rd(g["src"]), script=g.get("script", "")), gd, g["letter"], job)
            r["sec_render"] = r.pop("sec", None)
            if form == "video" and r.get("video") and CMED.on(job, "style_rules"):   # 회차 5U — 규칙 점검(기록만)
                r["style"] = CMED.style_check(job, gd, r)
            if r.get("code_sync"):                                       # 작업자 코드 판 대조 — meta 와 보고서 우려 줄로
                job["_r5q"] = dict(job.get("_r5q") or {}, code_sync=r.pop("code_sync"))
            out[g["letter"]] = r
        except Exception as ex:
            out[g["letter"]] = dict(err=f"{type(ex).__name__}: {ex}"[:300], mok=False, mdefects=["렌더 예외"])
    sem = threading.Semaphore(1 if remote else 3)                         # 작업자 쪽은 한 번에 1건(LibreOffice 같은 프로필 충돌 · 새PC GPU 양보)

    def guarded(g):
        with sem:
            one(g)
    ths = [threading.Thread(target=guarded, args=(g,), daemon=True) for g in items]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    return out


def _capture_main(jp):
    with open(jp, encoding="utf-8") as fh:
        J = json.load(fh)
    out, form, size, small = J["out"], J["form"], int(J["size"]), int(J["small"])
    res = {}
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch(channel="msedge", headless=True)
        except Exception:
            br = pw.chromium.launch(headless=True)
        for e in J["entries"]:
            L = e["letter"]
            try:
                src = e["src"]
                if form == "svg":
                    pg = br.new_page(viewport={"width": size, "height": size})
                    wrap = os.path.join(out, f"_wrap_{L}.html")
                    with open(wrap, "w", encoding="utf-8") as fh:
                        fh.write(f'<html><body style="margin:0;background:#fff"><img src="{os.path.basename(src)}" '
                                 f'style="width:{size}px;height:{size}px;object-fit:contain;display:block"></body></html>')
                    pg.goto("file:///" + wrap.replace("\\", "/"), timeout=20000)
                    pg.wait_for_timeout(300)
                    png = os.path.join(out, f"entry_{L}.png")
                    pg.screenshot(path=png)
                    pg.set_viewport_size({"width": small, "height": small})
                    with open(wrap, "w", encoding="utf-8") as fh:
                        fh.write(f'<html><body style="margin:0;background:#fff"><img src="{os.path.basename(src)}" '
                                 f'style="width:{small}px;height:{small}px;display:block"></body></html>')
                    pg.goto("file:///" + wrap.replace("\\", "/"), timeout=20000)
                    pg.wait_for_timeout(200)
                    pngs = os.path.join(out, f"entry_{L}_{small}px.png")
                    pg.screenshot(path=pngs)
                    pg.close()
                    res[L] = dict(png=os.path.basename(png), png_small=os.path.basename(pngs))
                else:
                    pg = br.new_page(viewport={"width": 1080, "height": 1080})
                    pg.goto("file:///" + src.replace("\\", "/"), timeout=20000)
                    pg.wait_for_timeout(800)
                    full = os.path.join(out, f"entry_{L}_1080.png")
                    pg.screenshot(path=full)
                    pg.close()
                    png = os.path.join(out, f"entry_{L}.png")
                    try:
                        from PIL import Image
                        Image.open(full).resize((size, size)).save(png)
                    except Exception:
                        shutil.copy2(full, png)
                    res[L] = dict(png=os.path.basename(png), png_full=os.path.basename(full))
            except Exception as ex:
                res[L] = dict(err=f"{type(ex).__name__}: {ex}"[:300])
        br.close()
    with open(os.path.join(out, "_capture_res.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)


def dsg_run(job):
    import council_design_tools as DT
    info = job.get("_r5m") or {}
    ready = job.get("_design_tools")
    if ready is None:
        ready = job["_design_tools"] = DT.prepare(job, info, job)
    job.setdefault("stages", []).append(dict(name="Design 도구 준비", ran="확인", sec=ready["elapsed_ms"] / 1000,
                                             note=ready["summary"]))
    if ready["blocked"] and ready["missing"] != ["art_seats"]:
        raise ValueError(ready["summary"] + " · " + " ".join(ready["fixes"]))
    _dsg_run_prepared(job)
    if job.get("final_md"):
        job["final_md"] = job["final_md"].rstrip() + "\n" + DT.summary_md(ready)


def _dsg_run_prepared(job):
    info = job.get("_r5m") or {}
    if info.get("design_mode") == "keyart":
        import council_art as ART
        return ART.run(job)
    if info.get("design_mode") == "prepro":
        import council_preproduction as PRE
        return PRE.run(job)
    if info.get("design_mode") == "team":
        import council_studio as CST
        return CST.run(job)
    t0 = time.time()
    rid = job["id"]
    form = info.get("form") or "svg"
    if form == "image":
        form = "svg"
        info["form_note"] = "공모에서는 이미지(래스터)를 SVG 로 돌림 — 실제 그림은 팀 제작(design_mode=team)으로 만든다"
    c = r5m_conf("design")
    size, small = int(c.get("size") or 512), int(c.get("small") or 32)
    n = int(info.get("entries") or 2)
    wd = os.path.join(job.get("run_dir") or os.path.join(local_root(), rid), "work")
    gd = os.path.join(wd, "gallery")
    os.makedirs(gd, exist_ok=True)
    assumed = info.get("assumed") or []
    media = form in ("video", "pptx")                                     # 회차 5Q — 도구형 꼴(영상·PPT) · 그 밖 꼴은 바이트 같음
    if media:
        import council_media as CMED
        from council_design_tools import placement_doc
        where = CMED.place("design", form, doc=placement_doc(job, form), job=job)
        if where.get("where") == "remote" and not CMED.design_remote_ok(where):   # COUNCIL-1S — 윈도 작업자(새PC)면 그 기기의 같은 파이프라인
            where = dict(where, where="none", why=where.get("why", "") + " — Design 렌더는 부른 기기에서만(다른 기기 렌더 = Engineers 작업자 길)")
        rb = CMED.recipe_block(job, form)
        xb = CMED.entry_extra(job, form)                                  # 회차 5U — 시각 맞춤·스타일 규칙(기본 끔 = '')
        job["_r5q"] = dict(job.get("_r5q") or {}, placement=where, form=form, host=CMED.host(), recipe_memory=bool(rb), recipe_chars=len(rb))
        if xb:
            job["_r5q"].update(extra_chars=len(xb), extra_sha256=hashlib.sha256(xb.encode("utf-8")).hexdigest(),
                               video_sync=CMED.on(job, "video_sync"), style_rules=CMED.on(job, "style_rules"))
        if where.get("where") != "local":
            info["form_note"] = where.get("why", "")
    job["phase"] = "answer"
    ents = {}

    def one(k):
        if media:
            ok, out, _ = seat(job, k, CMED.media_entry_prompt(_role(job, "entry"), _task(job), n, form, assumed, rb, xb), "dsg_entry", "출품")
            ents[k] = CMED.parse_media_entries(out, form, n)
        else:
            ok, out, _ = seat(job, k, entry_prompt(job, n, form, assumed), "dsg_entry", "출품")
            ents[k] = parse_entries(out, form, n)
        _cm()._seat_finish(job, k)
    _cm()._parallel(job, one)
    flat = [dict(e, seat=k) for k in job["engines"] for e in ents.get(k) or []]
    order = shuffled(range(len(flat)), rid + "g")
    lets = letters(len(flat))
    gal = []
    for L, i in zip(lets, order):
        e = flat[i]
        ext = "svg" if form == "svg" else "py" if form == "pptx" else "html"
        fn = f"entry_{L}.{ext}"
        _w(os.path.join(gd, fn), e["code"])
        gal.append(dict(letter=L, seat=e["seat"], title=e["title"], intent=e["intent"], src=os.path.join(gd, fn), file=fn, round=1)
                   | (dict(code=e["code"], script=e.get("script", "")) if media else {}) | _lint(job, form, e["code"]))
    job["phase"] = "verify"
    cap = (_media_capture(gal, gd, form, job, where) if media else
           capture(gal, gd, form, size, small, int(c.get("capture_timeout") or 120))) if gal else {}
    for g in gal:
        r = cap.get(g["letter"]) or {}
        g.update(png=r.get("png"), png_small=r.get("png_small"), cap_err=r.get("err") or (cap.get("_err") if not r else ""))
        if media:
            g.update({x: r.get(x) for x in _MEDIA_KEYS if x in r})
    judges = [k for k in (c.get("judges") or []) if k in job["engines"]]
    comp = {k: _cm().company_of(k) for k in job["engines"]}
    scores = judge_round(job, gal, judges, comp, gd, form, small, "dsg_judge", "심사")
    for g in gal:
        _agg(g, scores)
    ranked = sorted([g for g in gal if g.get("png") and not g.get("dq")], key=lambda g: (-(g.get("mean") or 0), g["letter"]))
    pre_top = ranked[0] if ranked else None
    finals = []
    if eng_on(job, "final_round") and len(ranked) >= 1:
        job["phase"] = "rebut"
        top2 = ranked[:2]
        fin = {}

        def fix(g):
            notes = "\n".join(f"- {_cm()._seat_label(j)}: {s.get('note') or ''} (합 {s.get('total')}/{30 if media else 25})" for j, s in (g.get("by") or {}).items())
            if media:                                                    # 회차 5Q — 영상·PPT 결선 고침(같은 꼴로 다시 냄)
                p = CMED.media_fix_prompt(_role(job, "fix"), _task(job), g, form, notes, xb)
                ok, out, _ = seat(job, g["seat"], p, "dsg_final", "결선 고침")
                got = CMED.parse_media_entries(out, form, 1)
                if got:
                    fin[g["letter"]] = got[0]
                return
            _rl = _role(job, "fix")
            p = ((_rl + "\n\n") if _rl else "") + (
                f"[결선 — 고침 1회] 네 출품 「{g['title']}」이 결선에 올랐다. 아래 심사평을 반영해 한 번 고쳐 낸다(방향은 유지).\n[브리프]\n{_task(job)}\n"
                + (f"[기계 점검 — 코드에서 잰 사실] {g['lint']}\n" if g.get("lint") else "") +
                f"[심사평]\n{notes}\n[원 코드]\n```{'html' if form == 'html' else 'svg'}\n{g['code'] if 'code' in g else _rd(g['src'])}\n```\n"
                f"[내는 꼴] ### 출품 1 — {g['title']} (고침)\n<고친 점 한 줄>\n```{'html' if form == 'html' else 'svg'}\n<코드 전문>\n```")
            ok, out, _ = seat(job, g["seat"], p, "dsg_final", "결선 고침")
            got = parse_entries(out, form, 1)
            if got:
                fin[g["letter"]] = got[0]
        ths = [threading.Thread(target=fix, args=(g,), daemon=True) for g in top2]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        for g in top2:
            e = fin.get(g["letter"])
            if not e:
                continue
            L2 = g["letter"] + "2"
            fn = f"entry_{L2}.{'svg' if form == 'svg' else 'py' if form == 'pptx' else 'html'}"
            _w(os.path.join(gd, fn), e["code"])
            finals.append(dict(letter=L2, seat=g["seat"], title=e["title"], intent=e["intent"], src=os.path.join(gd, fn), file=fn, round=2,
                               of=g["letter"]) | (dict(code=e["code"], script=e.get("script", "")) if media else {}) | _lint(job, form, e["code"]))
        if finals:
            cap2 = (_media_capture(finals, gd, form, job, where) if media else
                    capture(finals, gd, form, size, small, int(c.get("capture_timeout") or 120)))
            for g in finals:
                r = cap2.get(g["letter"]) or {}
                g.update(png=r.get("png"), png_small=r.get("png_small"), cap_err=r.get("err") or "")
                if media:
                    g.update({x: r.get(x) for x in _MEDIA_KEYS if x in r})
            sc2 = judge_round(job, finals, judges, comp, gd, form, small, "dsg_judge2", "결선 심사")
            for g in finals:
                _agg(g, sc2)
    pool = [g for g in finals if g.get("png") and not g.get("dq") and g.get("mean") is not None] or ranked
    pool = sorted(pool, key=lambda g: (-(g.get("mean") or 0), g["letter"]))
    win = pool[0] if pool else None
    second = pool[1] if len(pool) > 1 else (ranked[1] if len(ranked) > 1 and ranked[1] is not win else None)
    for g in gal + finals:
        g.pop("code", None)
        g["src"] = os.path.basename(g["src"])
    gj = dict(run_id=rid, form=form, size=size, small=small, entries=gal, finals=finals, winner=(win or {}).get("letter"),
              second=(second or {}).get("letter"), pre_top=(pre_top or {}).get("letter"), judges=judges,
              assumed=assumed, final_round=eng_on(job, "final_round"), sec=_sec(t0))
    if media:
        gj["scale"] = 30
        gj["extra"] = CMED.MEDIA_JUDGE_EXTRA[form][0]
    _w(os.path.join(wd, "gallery.json"), json.dumps(gj, ensure_ascii=False, indent=1))
    files = [dict(name="gallery.json", rel="work/gallery.json", size=0)]
    for g in gal + finals:
        for f in (g.get("file"), g.get("png"), g.get("png_small")) + ((g.get("video"), g.get("preview"), g.get("pptx")) if media else ()):
            if f:
                files.append(dict(name="gallery/" + f, rel="work/gallery/" + f, size=0))
    _write_work_list(job, files)
    if media:                                                             # 회차 5Q — 레시피 원장(덧붙이기만) · 영상은 브랜딩 _draft 로 사본(발행 없음)
        try:
            rows_r = CMED.recipe_rows_from_gallery(job, dict(gj, _gd=os.path.join(wd, "gallery.json")), form)
            for rr in rows_r:
                CMED.recipe_append(rr)
            job["_r5q"]["recipes"] = len(rows_r)
        except Exception as ex:
            job["_r5q"]["recipe_err"] = f"{type(ex).__name__}: {ex}"[:200]
        if form == "video" and win and win.get("video"):
            job["_r5q"]["draft"] = CMED.draft_export(job, gd, win, gj)
    adopt = None
    if x_on(job, "adopt"):                                               # 회차 5S — 최우수작을 체계가 채택(사용자 12-18 · 끄면 5M: run 폴더에만)
        try:
            adopt = adopt_winner(job, info, wd, gd, win, gj, form)
        except Exception as ex:
            adopt = dict(done=False, why=f"{type(ex).__name__}: {ex}"[:200])
        gj["adopted"] = adopt
        _w(os.path.join(wd, "gallery.json"), json.dumps(gj, ensure_ascii=False, indent=1))
        if adopt.get("done"):
            for f in adopt.get("files") or []:
                files.append(dict(name="adopted/" + f, rel="work/adopted/" + f, size=0))
            _write_work_list(job, files)
        job.setdefault("_r5s", {})["adopt"] = {x: adopt.get(x) for x in ("done", "why", "letter", "out") if adopt.get(x) is not None}
    spread = _spread(gal)
    job["_dsg"] = dict(form=form, n_entries=len(gal), n_finals=len(finals), winner=gj["winner"], second=gj["second"],
                       pre_top=gj["pre_top"], judges=judges, spread=spread, sec=gj["sec"], final_round=gj["final_round"],
                       dq=[g["letter"] for g in gal if g.get("dq")], cap_err=[g["letter"] for g in gal + finals if g.get("cap_err")],
                       winner_seat=(win or {}).get("seat"), form_note=info.get("form_note", ""))
    if media:
        job["_dsg"].update(scale=30, mcheck={g["letter"]: dict(ok=g.get("mok"), defects=g.get("mdefects") or [], line=g.get("mcheck", ""))
                                             for g in gal + finals})
    if adopt is not None:
        job["_dsg"]["adopt"] = adopt
    if any(g.get("lint") for g in gal + finals):
        job["_dsg"]["lint"] = {g["letter"]: g.get("lint_defects") or [] for g in gal + finals if g.get("lint")}
    job["final_md"] = dsg_final_md(job, gj, gal, finals, win, second, spread)
    job["report_output"] = job["final_md"].split("\n", 1)[1]
    job["report_status"] = "done"


def _rd(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _lint(job, form, code):
    """회차 5S — 출품 코드의 사실 점검(벡터·한 장 화면만 · 영상·PPT 는 렌더 점검이 따로 있다) → dict(lint, lint_defects) 또는 {}."""
    if form not in ("svg", "html") or not x_on(job, "design_lint"):
        return {}
    try:
        r = _cx().design_lint(form, code)
    except Exception:
        return {}
    return dict(lint=r["line"], lint_defects=r["defects"]) if r.get("line") else {}


def adopt_winner(job, info, wd, gd, win, gj, form):
    """회차 5S — 최우수작 채택본: run 폴더 work/adopted/(원본 + 그림 + adopted.json) · 값 칸 r5s.design.out(또는 호출 칸 design_out)이 있으면 그 폴더에도.
       심사 점수가 없으면(심사 좌석 0) 채택하지 않는다 — 그때의 「최우수」는 순위가 아니라 출품 순서다. → dict(done, why | letter, files, out)."""
    if not win:
        return dict(done=False, why="최우수 없음")
    if win.get("mean") is None:
        return dict(done=False, why="심사 점수 없음 — 순위가 아니라 출품 순서라 채택하지 않음")
    ad = os.path.join(wd, "adopted")
    os.makedirs(ad, exist_ok=True)
    got = []
    for key, base in (("file", "adopted"), ("png", "adopted"), ("video", "adopted"), ("pptx", "adopted"), ("preview", "adopted_preview")):
        f = win.get(key)
        if not f:
            continue
        src = os.path.join(gd, os.path.basename(f) if key in ("file", "png") else f)
        if os.path.isfile(src):
            dst = base + os.path.splitext(src)[1].lower()
            if dst in got:
                dst = base + "_" + key + os.path.splitext(src)[1].lower()
            shutil.copy2(src, os.path.join(ad, dst))
            got.append(dst)
    if not got:
        return dict(done=False, why="최우수 출품 파일을 찾지 못함")
    rec = dict(run_id=gj.get("run_id"), letter=win.get("letter"), title=win.get("title"), seat=win.get("seat"), mean=win.get("mean"),
               scale=gj.get("scale") or 25, form=form, judges=gj.get("judges"), files=got,
               at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), lint=win.get("lint") or "")
    _w(os.path.join(ad, "adopted.json"), json.dumps(rec, ensure_ascii=False, indent=1))
    out = dict(done=True, letter=win.get("letter"), files=got + ["adopted.json"])
    od = str(info.get("design_out") or x_val("design", "out", default="") or "").strip()
    if od:
        od = os.path.normpath(os.path.expandvars(os.path.expanduser(od)))
        try:
            os.makedirs(od, exist_ok=True)
            tag = datetime.datetime.now().strftime("%Y%m%d") + "_" + str(gj.get("run_id") or "")[-8:]
            for f in got + ["adopted.json"]:
                dst = os.path.join(od, f"{tag}_{f}")
                if not os.path.exists(dst):                               # 덮어쓰지 않는다
                    shutil.copy2(os.path.join(ad, f), dst)
            out["out"] = od
        except OSError as e:
            out["out_err"] = f"{type(e).__name__}: {e}"[:160]
    return out


def judge_round(job, items, judges, comp, gd, form, small, phase, label):
    """심사 1바퀴 — 그림을 볼 수 있는 좌석만 · 자기 회사 출품 제외 · 작업 폴더 = 전시 폴더(읽기 전용)."""
    res = {}

    def jd(k):
        its = [g for g in items if g.get("png") and comp.get(g["seat"]) != comp.get(k)]
        if not its:
            return
        c = dict((job.get("cfg") or {}).get(k) or {})
        c.update(_ws=gd, _ws_write="")
        with A("LOCK"):
            saved = job["cfg"].get(k)
            job["cfg"][k] = c
        media = form in ("video", "pptx")                                 # 회차 5Q — 영상·PPT 심사 6항(움직임·리듬 / 편집 가능성)
        if media:
            import council_media as CMED
        try:
            ok, out, _ = seat(job, k, CMED.media_judge_prompt(_role(job, "judge"), _task(job), its, form) if media else judge_prompt(job, its, form, small),
                              phase, label)
        finally:
            with A("LOCK"):
                job["cfg"][k] = saved
        res[k] = CMED.parse_media_judge(out) if media else parse_judge(out)
    ths = [threading.Thread(target=jd, args=(k,), daemon=True) for k in judges]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    return res


def _agg(g, scores):
    by = {j: s[g["letter"]] for j, s in scores.items() if g["letter"] in s}
    g["by"] = by
    tots = [v["total"] for v in by.values()]
    g["mean"] = round(sum(tots) / len(tots), 2) if tots else None
    g["n_judges"] = len(tots)
    dqs = [v for v in by.values() if v.get("dq")]
    g["dq_votes"] = len(dqs)
    g["dq_why"] = "; ".join(v.get("dq_why") or "" for v in dqs)[:300]
    # 실격 = 본뜸 지적 1건이라도(본뜸은 무겁다) · 위반은 심사 좌석 모두가 지적할 때 — 투표 결론이 아니라 기계 규칙(값 칸 design.dq_rule)
    g["dq"] = bool(dqs) and (any("본뜸" in (v.get("dq_why") or "") for v in dqs) or len(dqs) == len(by))


def _spread(gal):
    """심사 점수 갈림 — 출품마다 심사 좌석 합계의 최대-최소 · 갈림(차 ≥ 6/25) 수."""
    rows = []
    for g in gal:
        t = [v["total"] for v in (g.get("by") or {}).values()]
        if len(t) >= 2:
            rows.append(max(t) - min(t))
    return dict(n=len(rows), max=(max(rows) if rows else 0), split=sum(1 for x in rows if x >= 6))


def dsg_final_md(job, gj, gal, finals, win, second, spread):
    lab = _cm()._seat_label
    rid = gj["run_id"]
    L = ["# 최종보고서 — 합의부 Design", "", "## 질문", "", _task(job), "", "## 1. 결론", ""]
    if win:
        L.append(f"- 최우수: 출품 {win['letter']} 「{win['title']}」({lab(win['seat'])}) — 평균 {win.get('mean')}/25 · 심사 좌석 {win.get('n_judges')}")
        if win.get("mean") is None:          # 회차 5Q — 심사 좌석 0(새PC Codex 실측) — 「최우수」는 순위가 아니라 출품 순서다
            L[-1] = (L[-1].replace("평균 None/25", "평균 —/25")
                     + " · ★심사 점수 없음 — 순위가 아니라 출품 순서(사람이 갤러리에서 고른다)")
    else:
        L.append("- 최우수 없음 — 심사를 통과한 출품이 없다(캡처 실패·실격·좌석 실패)")
    if second:
        L.append(f"- 차점: 출품 {second['letter']} 「{second['title']}」({lab(second['seat'])}) — 평균 {second.get('mean')}/25")
        if second.get("mean") is None:
            L[-1] = L[-1].replace("평균 None/25", "평균 —/25")
    L.append(f"- 출품 {len(gal)}점 · 결선 " + (f"{len(finals)}점(심사평 반영 고침 1회)" if gj.get("final_round") else "끔")
             + f" · 실격 {sum(1 for g in gal + finals if g.get('dq'))} · 갤러리 `/gallery/{rid}`")
    ad = (job.get("_dsg") or {}).get("adopt")                            # 회차 5S — 자동 채택(값 칸 r5s.design.adopt · 끄면 None = 5M 글 그대로)
    if ad is None:
        L.append("- ★시험 브리프 산출물은 실제 브랜드 자산으로 채택·등록하지 않는다(run 폴더에만)")
    elif ad.get("done"):
        L.append(f"- 채택: 출품 {ad.get('letter')} — 채택본 `work/adopted/`(원본·그림·adopted.json)"
                 + (f" · 사본 `{ad['out']}`" if ad.get("out") else "") + (f" · ★사본 실패 {ad['out_err']}" if ad.get("out_err") else ""))
    else:
        L.append(f"- 채택하지 않음 — {ad.get('why')}")
    L += ["", "## 2. 갤러리", "", "| 출품 | 판 | 제목 | 작가 | 평균 | 적합 | 가독 | 독창 | 일관 | 제작 | 실격 | 그림 | 원본 |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in sorted(gal + finals, key=lambda x: (-(x.get("mean") or -1), x["letter"])):
        by = list((g.get("by") or {}).values())
        av = [round(sum(v["scores"][i] for v in by) / len(by), 1) if by else "—" for i in range(5)]
        L.append(f"| {g['letter']} | {'결선' if g.get('round') == 2 else '예선'} | {_cell(g['title'])} | {lab(g['seat'])} | {g.get('mean') if g.get('mean') is not None else '—'} | "
                 + " | ".join(str(x) for x in av) + f" | {'예 — ' + _cell(g.get('dq_why')) if g.get('dq') else ('의견 ' + str(g['dq_votes']) if g.get('dq_votes') else '아니오')} | "
                 + (f"work/gallery/{g['png']}" if g.get("png") else "캡처 실패") + f" | work/gallery/{g['file']} |")
    if any(g.get("lint") for g in gal + finals):                         # 회차 5S — 코드에서 잰 사실(심사 좌석에도 같은 줄을 건넸다)
        L += ["", "## 2-1. 기계 점검(코드)", "", "| 출품 | 점검 | 결함 |", "|---|---|---|"]
        for g in sorted(gal + finals, key=lambda x: x["letter"]):
            if g.get("lint"):
                L.append(f"| {g['letter']} | {_cell(g['lint'].split(' → 결함:')[0])} | {_cell(', '.join(g.get('lint_defects') or []) or '없음')} |")
    L += ["", "## 3. 심사평", ""]
    for g in sorted(gal + finals, key=lambda x: x["letter"]):
        for j, v in (g.get("by") or {}).items():
            if v.get("note"):
                L.append(f"- 출품 {g['letter']} · {lab(j)}: {v['note']}")
    L += ["", "## 지금 정해야 할 것", ""]
    if win and (ad or {}).get("done"):
        L.append(f"- 없음 — 최우수 출품 {win['letter']} 「{win['title']}」을 채택본으로 두었다(다른 출품을 쓰려면 갤러리에서 고른다)")
    elif win:
        L.append(f"- 최우수 출품 {win['letter']} 「{win['title']}」 — 쓸지(사람이 고른다)")
    if second:
        L.append(f"- 차점 출품 {second['letter']} 「{second['title']}」 — 대안으로 둘지")
    if not win:
        L.append("- 브리프를 고쳐 다시 부를지")
    L += ["", "## 4. 미확인·위험", ""]
    risk = []
    if gj.get("assumed"):
        risk.append("브리프에 없어 가정한 것: " + " / ".join(gj["assumed"]))
    else:
        risk.append("브리프 되물음 없이 돌림(MCP·무인) — 좌석이 출품 의도 줄에 「가정:」을 적었다")
    if (job.get("_dsg") or {}).get("form_note"):
        risk.append(job["_dsg"]["form_note"])
    ce = [g["letter"] for g in gal + finals if g.get("cap_err")]
    if ce:
        risk.append("캡처 실패 — 출품 " + ", ".join(ce) + "(심사에서 빠짐)")
    cs = (job.get("_r5q") or {}).get("code_sync")
    if cs and not cs.get("ok"):
        risk.append(cs["line"])
    risk.append(f"심사 점수 갈림 — 비교 {spread['n']}점 · 최대 차 {spread['max']}/25 · 갈림(차 ≥ 6) {spread['split']}")
    risk.append("Perplexity 는 그림을 보지 못해 심사에서 빠짐(출품만)")
    L += [f"- {x}" for x in risk]
    if gj.get("scale") == 30:                                             # 회차 5Q — 영상·PPT: 6항(30점) · 기계 점검(렌더) 절
        ex = gj.get("extra") or ""
        M = ["", f"## 2-2. 기계 점검(렌더) · {ex}", "", f"| 출품 | 점검 | {ex} 평균 | 결함 | 산출물 |", "|---|---|---|---|---|"]
        for g in sorted(gal + finals, key=lambda x: x["letter"]):
            by = list((g.get("by") or {}).values())
            e6 = round(sum(v["scores"][5] for v in by if len(v.get("scores") or []) > 5) / len(by), 1) if by else "—"
            M.append(f"| {g['letter']} | {'통과' if g.get('mok') else '결함'} | {e6} | {_cell(', '.join(g.get('mdefects') or []) or '없음')} | "
                     + " · ".join(f"work/gallery/{g[x]}" for x in ("video", "preview", "pptx") if g.get(x)) + f" |\n")
            M[-1] = M[-1].rstrip("\n")
            if g.get("mcheck"):
                M.append(f"|  | {_cell(g['mcheck'])} |  |  |  |")
        out = "\n".join(L) + "\n"
        out = out.replace("/25", "/30").replace("## 3. 심사평", "\n".join(M).lstrip("\n") + "\n\n## 3. 심사평", 1)
        return out
    return "\n".join(L) + "\n"


# ================================================================== 3-1 막힘 릴레이를 늦은 좌석 합류 뒤로(값 칸 r5m.relay_after_late)
def relay_defer(job):
    """worker 고리 — Research 릴레이가 켜져 있고 늦은 좌석(먼저 시작)이 있으면 미룬다(job['_relay_deferred'] 기록) → 참.
       늦은 좌석이 없거나 값 칸이 끔이면 거짓(지금 그대로 — 그 자리에서 릴레이)."""
    cm = _cm()
    if cm.kind_of(job) != "research" or not job.get("_late_join") or not cm.r5l_on(job, "relay"):
        return False
    if not job.get("verify") or (cm.level_of(job) or "deep") != "deep":    # 늦은 좌석 합류(late_join_finish)가 도는 자리 = 심화 + 검증 켬뿐
        return False
    if not r5m_on(job, "relay_after_late"):
        return False
    job["_relay_deferred"] = dict(late=list(job["_late_join"]), at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                  ran=False)
    return True


def relay_late(job):
    """late_join_finish 뒤(종합 전) — 미룬 릴레이를 돌린다(옛 함수 r5l_relay 그대로) → 로그 1줄."""
    t0 = time.time()
    info = job.get("_relay_deferred") or {}
    try:
        ri = _cm().r5l_relay(job)
        info.update(ran=True, sec=_sec(t0), joined=[k for k in info.get("late") or []
                                                    if ((job.get("results") or {}).get(k) or {}).get("usable")
                                                    and not ((job.get("results") or {}).get(k) or {}).get("late")])
        job["_relay_deferred"] = info
        return (job.get("stages") or [{}])[-1].get("note", "") if ri else "건너뜀"
    except Exception as e:
        job["r5l_err"] = f"릴레이 예외 {type(e).__name__}: {e}"[:200]
        info.update(ran=False, err=job["r5l_err"])
        job["_relay_deferred"] = info
        return job["r5l_err"]


# ================================================================== 작업 스레드 · meta · 결과 머리 · 갤러리 화면
def eng_worker(job):
    """engineers·design 작업 스레드 — 끝나면 앱의 _finish(answers 내부기록 · run 폴더 · 결과 머리 · 색인)."""
    t0 = time.time()
    k = kind5m(job)
    try:
        (eng_run if k == "engineers" else dsg_run)(job)
    except Exception as e:
        job["error"] = f"{type(e).__name__}: {e}"
        A("_log")(f"[{job['id']}] {k} 예외 — {job['error']}")
        for s in job.get("engines") or []:
            r = job["results"][s]
            if r.get("status") == "running":
                r.update(status="error", output=(r.get("output") or "") + f"\n[예외] {job['error']}")
        job["final_md"] = (f"# 최종보고서 — 합의부 {'Engineers' if k == 'engineers' else 'Design'}\n\n## 1. 결론\n\n"
                           f"- 실패 — {job['error']}\n\n## 미확인·위험\n\n- 작업 스레드 예외 · 격리 자리 {local_root()}\n")
        job["report_output"] = job["final_md"]
        job["report_status"] = "error"
    job.setdefault("stages", []).append(dict(name=f"5M {k}", ran="실행", sec=_sec(t0),
                                             note=f"좌석 호출 {len(job.get('seat_calls') or [])}회"))
    A("_finish")(job)


def r5m_meta(job):
    """meta.json 칸 — engineers·design 이 아니면 빈 dict(바이트 같음)."""
    out = {}
    if job.get("_eng"):
        out["engineers"] = job["_eng"]
    if job.get("_dsg"):
        out["design"] = job["_dsg"]
    if job.get("_design_tools"):
        out["design_tools"] = job["_design_tools"]
    if job.get("_relay_deferred"):
        out["relay_after_late"] = job["_relay_deferred"]
    return out


def head_agree(meta):
    """결과 머리 「좌석 합의도」 — Engineers = 검증 통과·리뷰 결함 · Design = 심사 점수 갈림. 그 밖 None(5K 꼴 그대로)."""
    if meta.get("design"):
        d = meta["design"]
        if d.get("mode") == "keyart":
            return dict(kind="원화", issues=len(d.get("notes") or []), agree=0, split=0, left=None,
                        line=f"agy 원화 {d.get('status')} · {d.get('n_entries', 0)}장 · 독립 검수 {d.get('n_reviews', 0)}/2 · 채택 안 함")
        if d.get("mode") == "prepro":
            return dict(kind="기획", issues=len(d.get("notes") or []), agree=0, split=0, left=None,
                        line=f"영상 기획만 · {d.get('status')} · 제안 {d.get('n_entries', 0)} · 독립 반론 {d.get('n_reviews', 0)} · 제작 안 함")
        if d.get("mode") == "team":
            return dict(kind="검수", issues=d.get("n_shots", 0), agree=0, split=0, left=None,
                        line=f"팀 제작 {d.get('status')} — 컷 {d.get('n_shots', 0)} · 후보 {d.get('n_entries', 0)} · 고른 컷 평균 "
                             f"{d['mean'] if d.get('mean') is not None else '채점 없음'}/15")
        sp = d.get("spread") or {}
        return dict(kind="심사", issues=sp.get("n", 0), agree=sp.get("n", 0) - sp.get("split", 0), split=sp.get("split", 0), left=None,
                    line=f"심사 점수 갈림 — 비교 {sp.get('n', 0)}점 · 최대 차 {sp.get('max', 0)}/{d.get('scale') or 25} · 갈림(차 ≥ 6) {sp.get('split', 0)} · "
                         f"최우수 {d.get('winner') or '없음'} · 차점 {d.get('second') or '없음'}")
    if meta.get("engineers"):
        rows = meta["engineers"].get("rows") or []
        p = sum(1 for r in rows if r.get("pass"))
        return dict(kind="검증", issues=len(rows), agree=p, split=len(rows) - p, left=None,
                    line=f"검증 통과 {p}/{len(rows)}안 · 리뷰 결함 " + " · ".join(f"{r['letter']} {len(r.get('defects') or [])}"
                                                                         for r in sorted(rows, key=lambda x: x['letter']) if r.get("applied"))
                         + f" · 채택 {(meta['engineers'].get('info') or {}).get('best') or '없음'}"
                         + ((" · 원 대상 반영 " + ("함" if ((meta["engineers"].get("info") or {}).get("apply") or {}).get("done") else "안 함"))
                            if (meta["engineers"].get("info") or {}).get("apply") is not None else ""))   # 회차 5S(값 칸 끔 = 칸 없음 = 5M 줄 그대로)
    return None


def gallery_html(run_dir, rid):
    """갤러리 화면 — 나란히 · 점수 · 심사평 · 원본 열기 · 결선 전/후."""
    try:
        with open(os.path.join(run_dir, "work", "gallery.json"), encoding="utf-8") as fh:
            g = json.load(fh)
    except (OSError, ValueError):
        return None
    if g.get("mode") in ("team", "keyart"):
        import council_studio as CST
        return CST.gallery_html(g, rid)
    lab = _cm()._seat_label
    e = html.escape

    def card(x):
        by = x.get("by") or {}
        sc = "".join(f"<li>{e(lab(j))} {v['total']}/25 — {e(v.get('note') or '')}" + (f" <b>실격: {e(v.get('dq_why') or '')}</b>" if v.get("dq") else "") + "</li>"
                     for j, v in by.items())
        badge = ("최우수" if x["letter"] == g.get("winner") else "차점" if x["letter"] == g.get("second") else "")
        img = (f'<img src="/gallery/{rid}/f/{e(x["png"])}" alt="출품 {e(x["letter"])}">' if x.get("png") else '<div class="nocap">캡처 실패</div>')
        small = (f'<img class="sm" src="/gallery/{rid}/f/{e(x["png_small"])}" title="{g.get("small")}px">' if x.get("png_small") else "")
        if g.get("scale") == 30:                                          # 회차 5Q — 영상 재생 · PPT 쪽 넘김 · 기계 점검 · 사람 반응 단추
            sc = sc.replace("/25 —", "/30 —")
            if x.get("video") or x.get("preview"):
                img = (f'<video controls preload="metadata" poster="/gallery/{rid}/f/{e(x.get("frames", [""])[0] if x.get("frames") else "")}" '
                       f'src="/gallery/{rid}/f/{e(x.get("preview") or x.get("video"))}"></video>'
                       + (f'<a href="/gallery/{rid}/f/{e(x["video"])}" target="_blank">원본 영상</a> · ' if x.get("video") else "")
                       + (f'<img class="strip" src="/gallery/{rid}/f/{e(x["png"])}">' if x.get("png") else ""))
            elif x.get("pages"):
                pid = "p" + re.sub(r"\W", "", x["letter"])
                imgs = "".join(f'<img class="pg" data-i="{i}" style="display:{"block" if i == 0 else "none"}" src="/gallery/{rid}/f/{e(p)}">'
                               for i, p in enumerate(x["pages"]))
                img = (f'<div id="{pid}" class="deck">{imgs}<div class="nav"><button onclick="pg(\'{pid}\',-1)">◀</button> '
                       f'<span>1/{len(x["pages"])}</span> <button onclick="pg(\'{pid}\',1)">▶</button>'
                       + (f' · <a href="/gallery/{rid}/f/{e(x["pptx"])}">PPTX 받기</a>' if x.get("pptx") else "") + "</div></div>")
            small = f'<div class="mc">기계 점검: {e(x.get("mcheck") or "—")}</div>'
            react = "".join(f'<button onclick="re(\'{e(x["letter"])}\',\'{r}\')">{r}</button> ' for r in ("채택", "수정", "버림"))
            small += f'<div class="re">사람 반응(레시피 원장): {react}<span id="re_{e(x["letter"])}"></span></div>'
        return (f'<div class="card{" win" if badge == "최우수" else ""}"><div class="h"><b>출품 {e(x["letter"])}</b> {"<span class=b>" + badge + "</span>" if badge else ""}'
                f' {"결선" if x.get("round") == 2 else ""} · {e(x.get("title") or "")} · 평균 {x.get("mean") if x.get("mean") is not None else "—"}</div>'
                f'{img}{small}<div class="who">작가 {e(lab(x["seat"]))}</div><ul>{sc}</ul>'
                f'<a href="/gallery/{rid}/f/{e(x["file"])}" target="_blank">원본 열기</a></div>')
    pre = "".join(card(x) for x in sorted(g.get("entries") or [], key=lambda x: (-(x.get("mean") or -1), x["letter"])))
    if g.get("scale") == 30:
        js = ("<style>.card{width:420px}.card video{width:400px;height:400px;background:#000}.card img.strip{width:400px;height:auto}"
              ".deck img.pg{width:400px;height:auto;border:1px solid #eee}.mc,.re{font-size:12px;margin:4px 0}</style><script>"
              "function pg(id,d){var r=document.getElementById(id),a=r.querySelectorAll('img.pg'),i=0;a.forEach(function(x,k){if(x.style.display!='none')i=k});"
              "i=(i+d+a.length)%a.length;a.forEach(function(x,k){x.style.display=k==i?'block':'none'});r.querySelector('span').textContent=(i+1)+'/'+a.length}"
              "function re(L,r){var n=r=='수정'?prompt('무엇을 고쳤는지(레시피 원장에 남김)',''):'';fetch('/api/recipes/react',{method:'POST',"
              "headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:'" + e(rid) + "',letter:L,reaction:r,note:n||''})})"
              ".then(function(x){return x.json()}).then(function(j){document.getElementById('re_'+L).textContent=j.error?(' ✕ '+j.error):(' ✓ '+r)})}</script>")
        fin = "".join(card(x) for x in g.get("finals") or [])
        return ("<!doctype html><html lang=ko><meta charset=utf-8><title>합의부 Design 갤러리 " + e(rid) + "</title><style>"
                "body{font-family:Pretendard,'Malgun Gothic',sans-serif;margin:24px;background:#f6f6f2;color:#1f2a44}"
                ".row{display:flex;flex-wrap:wrap;gap:16px}.card{background:#fff;border:1px solid #d8dbe2;border-radius:8px;padding:10px}"
                ".card.win{border:2px solid #1f3a6e}.h{font-size:13px;margin-bottom:6px}.b{background:#1f3a6e;color:#fff;border-radius:4px;padding:0 6px}"
                ".who{font-size:12px;color:#667}ul{font-size:12px;padding-left:18px}.nocap{height:280px;display:flex;align-items:center;justify-content:center;color:#a33}"
                "</style>" + js + "<h2>합의부 Design 갤러리 — run " + e(rid) + "</h2><p>꼴 " + e(g.get("form") or "") + " · 심사 6항(30점 · "
                + e(g.get("extra") or "") + ") · 심사 좌석 " + e(", ".join(lab(j) for j in g.get("judges") or []))
                + " · 작가는 심사 때 가려졌다 · " + ("최우수 출품을 채택본으로 두었다(work/adopted/)" if (g.get("adopted") or {}).get("done") else "시험 산출물은 채택·등록·발행하지 않는다")
                + " · 반응 단추는 레시피 원장에만 쓴다(<a href='/recipes'>점수표</a>)</p>"
                + (f"<h3>결선(심사평 반영 고침 뒤)</h3><div class=row>{fin}</div>" if fin else "")
                + f"<h3>예선 전시(점수 순)</h3><div class=row>{pre}</div><p><a href='/view/{e(rid)}'>결과 읽기 화면</a></p></html>")
    fin = "".join(card(x) for x in g.get("finals") or [])
    return ("<!doctype html><html lang=ko><meta charset=utf-8><title>합의부 Design 갤러리 " + e(rid) + "</title><style>"
            "body{font-family:Pretendard,'Malgun Gothic',sans-serif;margin:24px;background:#f6f6f2;color:#1f2a44}"
            ".row{display:flex;flex-wrap:wrap;gap:16px}.card{background:#fff;border:1px solid #d8dbe2;border-radius:8px;padding:10px;width:300px}"
            ".card.win{border:2px solid #1f3a6e}.card img{width:280px;height:280px;object-fit:contain;background:#fff;border:1px solid #eee}"
            ".card img.sm{width:auto;height:auto;border:none;margin-left:6px}.h{font-size:13px;margin-bottom:6px}.b{background:#1f3a6e;color:#fff;border-radius:4px;padding:0 6px}"
            ".who{font-size:12px;color:#667}ul{font-size:12px;padding-left:18px}.nocap{height:280px;display:flex;align-items:center;justify-content:center;color:#a33}"
            "</style><h2>합의부 Design 갤러리 — run " + e(rid) + "</h2><p>꼴 " + e(g.get("form") or "") + f" · 같은 크기 {g.get('size')}px 캡처 · 심사 좌석 "
            + e(", ".join(lab(j) for j in g.get("judges") or [])) + " · 작가는 심사 때 가려졌다(여기서만 보인다) · "
            + ("최우수 출품을 채택본으로 두었다(work/adopted/)" if (g.get("adopted") or {}).get("done") else "시험 산출물은 채택·등록하지 않는다") + "</p>"
            + (f"<h3>결선(심사평 반영 고침 뒤)</h3><div class=row>{fin}</div>" if fin else "")
            + f"<h3>예선 전시(점수 순)</h3><div class=row>{pre}</div><p><a href='/view/{e(rid)}'>결과 읽기 화면</a></p></html>")


def gallery_file(run_dir, name):
    """갤러리 파일(그림·원본) → (바이트, mimetype) · 밖으로 나가는 경로는 None."""
    base = os.path.realpath(os.path.join(run_dir, "work", "gallery"))
    p = os.path.realpath(os.path.join(base, name))
    if not p.startswith(base + os.sep) or not os.path.isfile(p):
        return None
    mt = {".png": "image/png", ".svg": "image/svg+xml", ".html": "text/plain; charset=utf-8",
          ".jpg": "image/jpeg", ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".py": "text/plain; charset=utf-8", ".srt": "text/plain; charset=utf-8",
          ".pdf": "application/pdf",
          ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}.get(os.path.splitext(p)[1].lower(),
                                                                                                   "application/octet-stream")
    with open(p, "rb") as fh:
        return fh.read(), mt


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--capture":
        _capture_main(sys.argv[2])
    else:
        print("council_eng.py — 합의부 5M 모듈(앱이 불러 쓴다) · 단독 실행은 --capture <job.json> 만")
