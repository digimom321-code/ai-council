#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MultiAI (AI 합의부) v2 — 멀티 AI 동시 질의 데스크톱 웹앱
======================================================================
질문 1개를 Claude / ChatGPT / Gemini / Perplexity에 동시 전송.
v2 추가: ① 보기 모드 3종(그리드·나란히·탭) + 카드 클릭 시 전체화면 확장
        ② 엔진별 '최대 가동' 설정(최상위 모델 + 사고 최대치) — 화면 ⚙에서 수정,
          config.json에 저장되어 재시작 후에도 유지

■ 최대 가동 기본값 (⚙에서 언제든 변경)
    Claude     : --model opus + CLAUDE_CODE_EFFORT_LEVEL=max
                 (최신 Claude Code에서는 모델을 fable로 교체 가능)
    ChatGPT    : Codex CLI 기본값(~/.codex/config.toml의 model·effort)을 그대로 사용
                 예: model = "gpt-5.6-sol" / model_reasoning_effort = "ultra"
    Gemini     : Antigravity CLI(agy). 구 gemini CLI는 2026-06-18 개인 계정 종료.
                 설치: curl -fsSL https://antigravity.google/cli/install.cmd
                       -o install.cmd && install.cmd && del install.cmd
                 (헤드리스 출력 버그 시: pip install pywinpty, 또는 설정에서 backend=api)
    Perplexity : pwm api(본인 웹세션) 경유 perplexity-sonar(Sonar 2) — Pro 구독.
                 ⚙ 「심층 조사」를 켜면 perplexity-research(Deep Research 쿼터)로 질의

■ 실행:  python multi_ai_app.py   (또는 MultiAI.bat 더블클릭)
■ 단독 모드(기본): 이 기기 127.0.0.1 에서 돈다. council.py·MCP 가 부를 때 창 없이 켜고(--no-browser --idle-exit N)
         일이 없으면 N분 뒤 스스로 꺼진다. 기기별 값은 settings.json(견본 settings.example.json).
■ 서버로 쓰기: python multi_ai_app.py --host 0.0.0.0  (사설망·VPN 안에서만 — 다른 기기는 settings.json 의
         mode=remote · server=<주소> 로 부른다)
■ EXE :  pip install pyinstaller && pyinstaller --onefile --name MultiAI multi_ai_app.py
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser

try:
    from flask import Flask, jsonify, request, Response
except ImportError:
    sys.exit("Flask가 필요합니다:  pip install flask")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import multiai_settings as S        # noqa: E402  기기별 설정 한 곳(settings.json · 견본 settings.example.json)


# ------------------------------------------------------------------ 기본 설정
def base_dir():
    if getattr(sys, "frozen", False):          # PyInstaller onefile 대응
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


SAVE_DIR = os.environ.get("MULTIAI_SAVE_DIR",
                          os.path.join(base_dir(), "answers"))
CONFIG_PATH = os.path.join(base_dir(), "config.json")
ENC = dict(text=True, encoding="utf-8", errors="replace")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# pwm(Perplexity Web MCP CLI) 실행 경로 — 기기마다 다르므로 환경변수 PWM_EXE 로 덮어쓸 수 있다.
# (시스템 Python 3.14 미지원 탓에 3.13 전용 가상환경에 설치한다.)
PWM_EXE = os.environ.get("PWM_EXE") or os.path.join(os.path.expanduser("~"), "pwmenv", "Scripts", "pwm.exe")

DEFAULT_CONFIG = {
    # effort 기본 = high(회차 5A · D-6N K6 이식 — 종전 max). 보고서 단계 노력은 아래 report 칸(그대로).
    # mcpdir — Claude 좌석의 작업 폴더(.mcp.json · .env). 기본값 = settings.json 의 workdir(빈 값 = 쓰지 않음).
    "claude": {"model": "opus", "effort": "high", "tools": "research",
               "mcpdir": S.workdir()},
    # mode — 「빠른 답변」(fast, 기본) / 「심층 조사」(deep) (회차 4A). 9/30 시간초과 5건은 조사형 질문에서 Codex 가
    #   스스로 서브에이전트 3~4개·웹검색 26~57회를 돌린 작업량 초과였다(DIAG_codex_20260930). fast 는 스킬 지시·플러그인·
    #   불필요 MCP 를 끄고 「바로 답하라」 지시를 붙인다. plugins — 비우면 mode 를 따른다(fast=끔 · deep=켬), "off" 면 deep 에서도 끔.
    "codex":  {"model": "", "effort": "", "perm": "", "mode": "fast", "plugins": ""},
    # Gemini 권한 기본값 = 「도구 자동승인」(all) — 회차 2(2026-09-29).
    #   공란이면 헤드리스(agy -p)에서 MCP 도구 호출이 자동 거부되어 답이 백지가 된다
    #   (`jetski: mcp 권한 자동 거부`, 회차 1 실측). 앱은 작업 폴더가 있으면 이미
    #   --dangerously-skip-permissions 를 쓰고, 파일 쓰기는 질의별 작업 폴더로 한정한다(결정 12).
    #   「도구마다 확인」은 값 "ask" 로 저장한다 — 공란은 옛 저장값으로 보고 load_config 가 all 로 이행한다.
    # quota_fb — Antigravity CLI 한도 소진(429) 때 대체 모델을 시도할지(회차 3, 기본 on). "off" 면 안내만.
    "gemini": {"backend": "agy", "model": "", "effort": "", "perm": "all", "quota_fb": "on"},
    # research="on" 이면 perplexity-research(Deep Research 쿼터)로 질의한다 — 기본 off.
    "pplx":   {"model": "perplexity-sonar", "context": "high", "research": ""},
    # verify — 「검증·종합보고서」 체크의 기본값("on"/"off", 회차 3). ⚙ 「현재 값을 기본으로 저장」이 함께 저장한다.
    #   끄면 답변 + 법제처 사건번호 조회에서 끝난다(검증대장·보고서·재검토 호출 0회).
    # auto_skip(회차 5B · STEP 6) — 체크가 켜져 있어도 답한 좌석의 답이 모두 같고 법률 근거(사건번호·조문·조약·서지)가 없으면
    #   ③~⑤ 를 건너뛰고 「일치 — 보고서 생략」. 「off」 면 종전처럼 끝까지.
    "report": {"effort": "high", "internal": "on", "verify": "on", "auto_skip": "on"},   # 보고서 단계 — 가볍게 돌린다
    # law_oc — 법제처 OC 수동 덮어쓰기(⚙ 고급 설정). 비우면 볼트 .env 의 LAW_OC 를 쓴다(회차 3).
    #   값은 화면·API 응답 어디에도 싣지 않는다(/api/config 가 가린다).
    "verify": {"law_oc": ""},
    # 「바로 답변」 자동 처리(회차 4A) — soft: 소프트 기한 = 제한시간의 N%(0=끔, 「60s」처럼 초로도) — 이르면 그 엔진에
    #   「바로 답변」을 적용한다. after: 다른 엔진이 모두 끝난 뒤 N분이 지나면 남은 엔진에 적용(0=끔).
    "quick": {"soft": "80", "after": "10"},
    # 모델 목록 한 곳(회차 5A · D-6N K2·K3 이식) — path 빈 값 = <볼트>/Secretary/_state/model_catalog.json(비서가 하루 1번 갱신) ·
    #   「off」 = 앱 내장 목록만. 파일이 없으면(보급용 노트북) 내장 목록으로 돌아가고 ⚙ 에 그렇게 적는다.
    "catalog": {"path": ""},
    # 결과 Drive 사본(회차 5A · 사용자 결정 11-11 「합의부 결과는 모두 Drive 에」) — mirror 빈 값 = <볼트>/_state/council/answers ·
    #   「off」 = 끔 · 그 밖 = 그 폴더. 앱 폴더 answers\ 는 그대로 쓴다(대시보드 「최근 질문」이 읽는다).
    "save": {"mirror": ""},
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))       # deep copy
    try:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            saved = json.load(fh)
        for k, v in saved.items():
            if k in cfg and isinstance(v, dict):
                cfg[k].update({a: b for a, b in v.items() if isinstance(b, str)})
        # 회차 2 이행: 옛 저장값 gemini.perm 공란 → 「도구 자동승인」. 사용자가 고른 다른 값("ask" 등)은 보존.
        gp = saved.get("gemini")
        if isinstance(gp, dict) and "perm" in gp and not str(gp.get("perm") or "").strip():
            cfg["gemini"]["perm"] = "all"
    except Exception:
        pass
    return cfg


def save_config(cfg):
    # 덮어쓰기형 파일 — 임시파일에 다 쓴 뒤 교체한다(반쯤 쓰인 설정이 남지 않게).
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


CFG = load_config()

# 회차 5B — 규약 M1~M9 · run 폴더 · issues.jsonl · M3·M9 · 모델 목록 정리(별도 모듈 · 앱 함수는 bind 로 넘긴다)
sys.path.insert(0, base_dir())
import council_iso as ISO           # noqa: E402  회차 5O — 시험 격리 스위치(MULTIAI_ISOLATE) · 예산 계수기(MULTIAI_BUDGET) · 운영 8787 은 읽지 않음
import council_modes as CM          # noqa: E402
CM.bind(globals())
import council_kinds as CK          # noqa: E402  회차 5L — 종류 틀·호출 판단표·선례집(언어모델 0)
import council_eng as CE            # noqa: E402  회차 5M — Engineers·Design 전용 작업 스레드(kind 없으면 무관)
import council_legal as CL          # noqa: E402  회차 5N — Legal 모의재판·가명화(kind 없으면 무관)
import council_scores as CS         # noqa: E402  회차 5O — 좌석 성적표 · 편성 가중 · 사용량 인지 편성 · 잡음 폭(값 칸 · 끄면 무관)
import council_models as CMOD       # noqa: E402  회차 5P — 좌석 모델 목록 현행화 · 출처 한 곳(비서 model_latest.json → models.yaml → 내장 표)
import council_media as CMED        # noqa: E402  회차 5Q — 미디어 도구 점검 · 작업 기기 배치 · 영상·PPT 출품 · 레시피 원장(도구형 kind 아니면 무관)
import council_graph as CG        # noqa: E402  좌석끼리의 논의 → 그림 자료 · 지식그래프 노트
import council_expert as CX         # noqa: E402  회차 5S — 전문가 팩(experts.yaml) · 꼴별 기계 점검 · 출처 등급(언어모델 0 · 끄면 무관)


# ------------------------------------------------------------------ 회차 5A — 볼트 위치 · 모델 목록 · Drive 사본
def vault_dir(cfg=None):
    """자료 폴더(볼트) 위치 — 환경변수 MULTIAI_VAULT > settings.json 의 vault. 경로를 코드에 박지 않는다. 없으면 빈 값
       (판례 색인·선례집·결과 사본·모델 목록 파일 없이 돈다)."""
    return S.vault()


def catalog_path(cfg=None):
    """모델 목록 파일 경로 — 설정 catalog.path(빈 값 = 볼트 기본 · 「off」 = 쓰지 않음 → 빈 값)."""
    p = (((cfg or CFG).get("catalog") or {}).get("path") or "").strip()
    if p.lower() == "off":
        return ""
    if p:
        return os.path.expanduser(p)
    v = vault_dir(cfg)
    return os.path.join(v, "Secretary", "_state", "model_catalog.json") if v else ""


_CATALOG_CACHE = {"path": None, "mtime": None, "data": None}


def load_catalog(cfg=None):
    """(목록 dict | None, 사유). 수정 시각이 같으면 다시 읽지 않는다. 실패는 예외 없이 사유만."""
    p = catalog_path(cfg)
    if not p:
        return None, "모델 목록 꺼짐(catalog.path=off) — 내장 목록"
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None, "모델 목록 파일 없음 — 내장 목록"
    if _CATALOG_CACHE["path"] == p and _CATALOG_CACHE["mtime"] == mt and _CATALOG_CACHE["data"] is not None:
        return _CATALOG_CACHE["data"], ""
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict) or not isinstance(d.get("agents"), dict):
            raise ValueError("agents 없음")
    except Exception as e:
        return None, f"모델 목록을 못 읽음({type(e).__name__}) — 내장 목록"
    _CATALOG_CACHE.update(path=p, mtime=mt, data=d)
    return d, ""


_SOL_RE = re.compile(r"^gpt-(\d+(?:\.\d+)*)-sol$", re.I)


def codex_sol_latest(cfg=None, catalog=None):
    """모델 목록(codex.models)의 sol 계열 최신 id — 판번을 숫자로 비교(gpt-6.1-sol > gpt-6-sol > gpt-5.6-sol).
       목록이 없거나 sol 이 없으면 빈 값(→ config.toml 기본 · 배지 「기본 모델(목록 없음)」). 값을 코드에 박지 않는다."""
    d = catalog if catalog is not None else load_catalog(cfg)[0]
    best, key = "", None
    for m in (((d or {}).get("agents") or {}).get("codex") or {}).get("models") or []:
        mid = str((m or {}).get("id") or "").strip()
        hit = _SOL_RE.match(mid)
        if not hit:
            continue
        k = tuple(int(x) for x in hit.group(1).split("."))
        k = k + (0,) * (4 - len(k))
        if key is None or k > key:
            best, key = mid, k
    return best


def _r5p_models(job, eng, jobcfg):
    """회차 5P(1-2·1-4) — job["r5p"] = {model_src: 출처 1줄 · gemini_pin: 메모}. 출처를 못 읽어도 질의는 그대로(칸에 사유)."""
    r = {}
    try:
        ml = CMOD.meta_line(vault_dir())
        r["model_src"] = dict(src=ml["src"], line=ml["line"], at=ml["at"])
    except Exception as e:
        r["model_src"] = dict(src="", line=f"모델 출처 못 읽음({type(e).__name__})", at="")
    g = jobcfg.get("gemini") if "gemini" in (eng or []) else None
    if isinstance(g, dict) and not (g.get("model") or "").strip() and (g.get("backend") or "agy") == "agy":
        try:
            pin, why = CMOD.gemini_pin(vault_dir(), load_catalog()[0], _agy_default_model(), job)
        except Exception as e:
            pin, why = "", f"Gemini 기본 고정 판단 실패({type(e).__name__}) — agy 기본 그대로"
        if pin:
            g["model"] = pin
            g["_pin"] = "1"
            job.setdefault("settings", {})["gemini"] = settings_badge("gemini", g)
        if why:
            r["gemini_pin"] = why
    job["r5p"] = r
    return r


def mirror_dir(cfg=None):
    """Drive 사본 폴더 — save.mirror(빈 값 = <볼트>/_state/council/answers · 「off」 = 끔 → 빈 값)."""
    m = (((cfg or CFG).get("save") or {}).get("mirror") or "").strip()
    if m.lower() == "off":
        return ""
    if m:
        return os.path.expanduser(m)
    v = vault_dir(cfg)
    # 볼트가 없는 기기(보급용 노트북)에서는 빈 경로를 만들지 않는다 — 건너뛴다
    return os.path.join(v, "_state", "council", "answers") if v and os.path.isdir(v) else ""


def mirror_files(names, cfg=None, src_dir=None):
    """질의 저장 파일을 Drive 사본 폴더로 복사한다(임시파일 → 교체 · 수정 시각 보존). 실패는 질의를 실패시키지 않는다.
       돌려주는 값 = (복사 수, 알림 문구). 알림은 app.log 와 화면에 싣는다. 업로드 원본·작업 폴더는 복사하지 않는다."""
    dst = mirror_dir(cfg)
    if not dst:
        off = ((((cfg or CFG).get("save") or {}).get("mirror") or "").strip().lower() == "off")
        return 0, ("Drive 사본 꺼짐(save.mirror=off)" if off else "Drive 사본 건너뜀 — 볼트 폴더 없음(save.mirror 로 지정 가능)")
    src_dir = src_dir or SAVE_DIR
    n, errs = 0, []
    try:
        os.makedirs(dst, exist_ok=True)
    except OSError as e:
        return 0, f"Drive 사본 실패 — 폴더를 못 만듦({type(e).__name__})"
    for name in names:
        if not name:
            continue
        sp = os.path.join(src_dir, name)
        if not os.path.isfile(sp):
            continue
        tmp = os.path.join(dst, name + ".tmp")
        try:
            shutil.copyfile(sp, tmp)
            shutil.copystat(sp, tmp)
            os.replace(tmp, os.path.join(dst, name))
            n += 1
        except Exception as e:
            errs.append(f"{name}({type(e).__name__})")
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
    if errs:
        return n, f"Drive 사본 일부 실패 {len(errs)}건 — " + ", ".join(errs[:3])
    return n, f"Drive 사본 {n}건 → {dst}"


def _log(msg):
    """진행 로그 한 줄(시각 포함). 무창 실행(pythonw)에서는 표준출력이 _state/app.log 로 간다(main 참조)."""
    try:
        print(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg, flush=True)
    except Exception:
        pass


# ------------------------------------------------------------------ 하위 프로세스 (회차 3 — 무창 실행)
# 앱은 pythonw(콘솔 없음)로 뜬다. 그대로 두면 claude.CMD·codex·agy·pwm 같은 콘솔 프로그램을 부를 때마다
# 새 콘솔 창이 번쩍 떠서, 모든 하위 프로세스를 CREATE_NO_WINDOW 로 띄운다.
NOWIN = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
_CHILDREN = set()                   # 실행 중인 엔진 CLI — 「종료」 버튼이 트리째 정리한다
_CHILD_LOCK = threading.Lock()


def _kill_tree(pid):
    """pid 와 그 자손을 끝낸다. .CMD 셸(cmd.exe)만 죽이면 node 손자 프로세스가 남는다(Windows)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           timeout=15, stdin=subprocess.DEVNULL, **NOWIN)
        else:
            os.kill(pid, 9)
    except Exception:
        pass


def _no_cli(argv, question=""):
    """회차 5F — 회귀 실호출 0 보증: MULTIAI_NO_CLI=1 이면 엔진 프로세스를 띄우지 않고 기록 파일(MULTIAI_NO_CLI_LOG)에 1줄.
       회차 5O — 격리 스위치(MULTIAI_ISOLATE=1 · 운영 8787 제외)도 같은 가짜 응답으로 돈다."""
    iso = ISO.on()
    if iso:
        ISO.note_stub("cli", os.path.basename(str(argv[0])) if argv else "")
    if os.environ.get("MULTIAI_NO_CLI") != "1" and not iso:
        return False
    try:
        lp = os.environ.get("MULTIAI_NO_CLI_LOG") or ""
        if lp:
            with open(lp, "a", encoding="utf-8") as fh:
                fh.write(f"{os.path.basename(str(argv[0]))}\t{str(question or '')[:80]!r}\n")
    except Exception:
        pass
    return True

def _run(argv, timeout=None, input=None, capture_output=False, **kw):
    """subprocess.run 과 같되 ① 무창 ② 실행 중에는 _CHILDREN 에 등록 ③ 시간초과면 자손까지 끝낸다."""
    if _no_cli(argv, input if isinstance(input, str) else "") and os.path.basename(str(argv[0])).lower().split(".")[0] in ("claude", "codex", "agy", "gemini"):
        return subprocess.CompletedProcess(argv, 1, "", "[실호출 금지] MULTIAI_NO_CLI=1(회귀)")
    if capture_output:
        kw["stdout"] = subprocess.PIPE
        kw["stderr"] = subprocess.PIPE
    if input is not None:
        kw["stdin"] = subprocess.PIPE
    with subprocess.Popen(argv, **NOWIN, **kw) as p:
        with _CHILD_LOCK:
            _CHILDREN.add(p)
        try:
            out, err = p.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(p.pid)
            p.communicate()
            raise
        except BaseException:
            _kill_tree(p.pid)
            raise
        finally:
            with _CHILD_LOCK:
                _CHILDREN.discard(p)
        return subprocess.CompletedProcess(argv, p.returncode, out, err)


# ------------------------------------------------------------------ 실행 컨텍스트 (회차 4A — 바로 답변 · 중지)
# 엔진 호출 하나(질의 × 엔진)마다 RunCtx 하나. 어댑터는 스레드 지역 변수(_CALL.ctx)로 받아
# ① 스트림에서 거둔 부분 답변·세션 ID 를 쌓고 ② 「바로 답변」·「중지」·소프트 기한 요청(stop)을 본다.
# 프로세스는 ctx.procs 에도 등록한다 — 「중지」는 그 질의가 띄운 프로세스 트리만 끈다(다른 질의·pwm api 불간섭).
QUICK_REASONS = {"quick": "바로 답변", "proceed": "바로 답변", "auto": "바로 답변",
                 "soft": "시간초과 시점까지", "timeout": "시간초과 시점까지", "cancel": "중지 시점까지"}
QUICK_PROMPT = "지금까지 조사한 내용으로 즉시 최종 답을 써라. 추가 검색 금지."
QUICK_RESUME_SEC = 120


class RunCtx:
    def __init__(self, job_id="", key=""):
        self.job_id, self.key = job_id, key
        self.stop = threading.Event()
        self.reason = ""            # quick · proceed · auto · soft · cancel
        self.ended = ""             # 마지막 프로세스가 끝난 방식 — ok · timeout · stop
        self.parts = []             # 스트림에서 거둔 답변 조각(순서대로)
        self.buf = ""               # 글자 단위 조각(agy text_delta)을 이어 붙이는 곳
        self.args = {}              # 세션 재개(ⓐ)에 다시 쓸 인자(사고·호출 단위 덮어쓰기)
        self.model = ""             # 스트림 머리(Claude system/init · agy init)가 알려 준 실제 모델
        self.session = ""           # 세션 ID — Codex thread_id · Claude session_id · agy conversation
        self.cwd = None
        self.procs = set()
        self.lock = threading.Lock()
        self.soft_at = None         # 소프트 기한(epoch) — 이르면 request("soft")
        self.stoppable = True       # 프로세스로 도는 엔진인가(Perplexity HTTP 는 끊을 수 없다)
        self.tool_uses = []         # 회차 5I(STEP 4) — Claude 스트림의 도구 호출(이름·입력) — 실제 읽은 줄 범위 계측

    def request(self, reason):
        if not self.stop.is_set():
            self.reason = reason
            self.stop.set()
        return self.reason

    def add(self, s):
        if s:
            with self.lock:
                self.parts.append(s)

    def add_delta(self, s):
        if s:
            with self.lock:
                self.buf += s

    def text(self):
        with self.lock:
            return "\n\n".join(p.strip() for p in self.parts + [self.buf] if p and p.strip()).strip()

    def kill(self):
        with self.lock:
            pids = [p.pid for p in self.procs]
        for pid in pids:
            _kill_tree(pid)
        return len(pids)


def _ctx():
    return getattr(_CALL, "ctx", None)


def _stopped():
    """이 스레드의 호출이 중단·시간초과로 끝났는가 — 어댑터는 이때 모델·옵션 재시도를 하지 않는다."""
    c = _ctx()
    return bool(c and (c.stop.is_set() or c.ended in ("timeout", "stop")))


def _run_stream(argv, timeout, on_line=None, input=None, env=None, cwd=None, stdin=None):
    """_run 과 같되 표준출력을 줄 단위로 읽어 on_line 에 넘긴다(부분 답변·세션 ID 수집).
       이 스레드의 RunCtx 가 stop 되거나 소프트 기한에 이르면 프로세스 트리를 끄고 멈춘다.
       돌려주는 값 = (rc, stdout, stderr, ended) — ended: ok · timeout · stop."""
    if _no_cli(argv, input if isinstance(input, str) else (argv[-1] if argv else "")):
        return 1, "", f"[실호출 금지] MULTIAI_NO_CLI=1 — '{os.path.basename(str(argv[0]))}' 를 띄우지 않음(회귀)", "ok"
    ctx = _ctx()
    kw = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd)
    kw["stdin"] = subprocess.PIPE if input is not None else (stdin if stdin is not None else subprocess.DEVNULL)
    p = subprocess.Popen(argv, **NOWIN, **kw)
    with _CHILD_LOCK:
        _CHILDREN.add(p)
    if ctx:
        with ctx.lock:
            ctx.procs.add(p)
    out, err = [], []

    def rd_out():
        _CALL.ctx = ctx                 # on_line 은 _ctx() 로 RunCtx 를 찾는다 — 리더 스레드에도 같은 것을 둔다
        for raw in iter(p.stdout.readline, b""):
            s = raw.decode("utf-8", "replace")
            out.append(s)
            if on_line:
                try:
                    on_line(s.rstrip("\r\n"))
                except Exception:
                    pass

    def rd_err():
        for raw in iter(p.stderr.readline, b""):
            err.append(raw.decode("utf-8", "replace"))

    ths = [threading.Thread(target=rd_out, daemon=True), threading.Thread(target=rd_err, daemon=True)]
    for th in ths:
        th.start()
    if input is not None:
        def wr():
            try:
                p.stdin.write(input.encode("utf-8"))
                p.stdin.close()
            except Exception:
                pass
        threading.Thread(target=wr, daemon=True).start()
    deadline = time.time() + (timeout or 10 ** 9)
    ended = "ok"
    try:
        while p.poll() is None:
            if ctx and ctx.soft_at and time.time() >= ctx.soft_at:
                ctx.request("soft")
            if ctx and ctx.stop.is_set():
                ended = "stop"
                break
            if time.time() >= deadline:
                ended = "timeout"
                break
            time.sleep(0.2)
        if ended != "ok":
            _kill_tree(p.pid)
        try:
            p.wait(timeout=15)
        except Exception:
            pass
        for th in ths:
            th.join(timeout=5)
    finally:
        with _CHILD_LOCK:
            _CHILDREN.discard(p)
        if ctx:
            with ctx.lock:
                ctx.procs.discard(p)
            ctx.ended = ended
    return p.returncode, "".join(out), "".join(err), ended


# ------------------------------------------------------------------ 엔진 어댑터
STDIN_THRESHOLD = 6000      # cmd.exe 명령줄 한계(8,191자) 대비 — 이보다 길면 표준입력/파일로 전달
# 회차 5B-1 — .exe 직접 실행(agy)의 명령줄 상한. CreateProcess 한도 32,767(UTF-16 단위 · 끝 NUL 포함)에서 여유를 둔다.
# list2cmdline 으로 따옴표·백슬래시 이스케이프까지 센 길이로 비교한다(11-18 실측 — tests/test_r5b1.py 「명령줄 상한」).
ARG_CMDLINE_MAX = 30000


def _cmdline_len(argv):
    """실제로 넘어갈 명령줄 길이(UTF-16 단위) — 한글은 1, 이모지 등 BMP 밖 글자는 2."""
    s = subprocess.list2cmdline(argv)
    return len(s.encode("utf-16-le")) // 2


def _prompt_file(question):
    """긴 프롬프트를 UTF-8 파일로 저장하고 경로를 돌려준다 (Codex용)."""
    pdir = os.path.join(SAVE_DIR, "_prompts")
    os.makedirs(pdir, exist_ok=True)
    path = os.path.join(pdir, f"prompt_{uuid.uuid4().hex[:8]}.md")
    # UTF-8 BOM 을 붙인다(회차 4A) — Codex 가 Windows PowerShell 5.1 `Get-Content -Raw` 로 읽으면 BOM 없는 UTF-8 을
    # 코드페이지 949 로 풀어 한글이 깨졌다(9/30 14:48 내부기록 — 「?�래??같�?」). BOM 이 있으면 UTF-8 로 읽는다.
    with open(path, "w", encoding="utf-8-sig") as fh:
        fh.write(question)
    return path


def run_cli(argv, question, timeout, env=None, stdin_dash=False, long_mode="stdin", cwd=None,
            detail=False, on_line=None):
    """argv 예: ["claude", "-p"]. 짧은 프롬프트는 인자로, 긴 프롬프트는 stdin 또는 파일로.
       cwd 를 주면 그 폴더를 작업 디렉터리로 삼는다(파일 첨부·생성용 작업 폴더).
       long_mode='file' 이면 프롬프트를 파일에 쓰고 '파일을 읽고 답하라'는 짧은 지시만 넘긴다
       (Codex는 Windows .cmd 셸 경유 시 stdin이 첫 빈 줄에서 끊기는 문제가 있음).
       detail=True 이면 (rc, stdout, stderr, 메모) 를 그대로 돌려준다 — 호출부가 stderr 의
       CLI 경고·모델 머리말을 따로 거두고 성공 여부를 직접 판정할 때 쓴다(rc=None 은 실행 자체 실패).
       on_line — 표준출력 한 줄마다 부른다(회차 4A: 스트림에서 부분 답변·세션 ID 를 거둔다).
       시간초과·중단(「바로 답변」·「중지」·소프트 기한)이면 rc=None · 메모 「[시간초과: N초]」·「[중단]」 —
       그때까지의 stdout·stderr 는 버리지 않고 함께 돌려준다(부분 답변 회수용)."""
    exe = shutil.which(argv[0])
    if not exe:
        msg = f"[미설치] '{argv[0]}' 명령을 찾을 수 없습니다. 설치와 PATH를 확인하세요."
        return (None, "", "", msg) if detail else (False, msg)
    base = dict(env) if env else os.environ.copy()
    # 회차 5C(STEP 3 · 비서제작 Q2) — 엔진 CLI 하위 환경에는 법제처 키(ENGINE_ENV_KEYS)만 넘긴다. 앱이 직접 읽는 키
    #   (APP_ENV_KEYS — Perplexity·Gemini API)는 앱 프로세스 환경에 있더라도 하위 환경에서 뺀다.
    for k in APP_ENV_KEYS:
        base.pop(k, None)
    for k, v in EXTRA_ENV.items():
        if k in ENGINE_ENV_KEYS:
            base.setdefault(k, v)
    for k, v in (getattr(_CALL, "acct_env", None) or {}).items():     # 회차 5C(B4) — 좌석 자동 전환의 계정 환경
        if v is None:
            base.pop(k, None)
        else:
            base[k] = v
    for k in (getattr(_CALL, "strip_env", None) or ()):           # 회차 5M — Engineers·Design 좌석: 자격증명처럼 보이는 이름 빼기(그 밖 None = 그대로)
        base.pop(k, None)
    kw = dict(env=base)
    if cwd and os.path.isdir(cwd):
        kw["cwd"] = cwd
    c = _ctx()
    if c is not None:
        c.cwd = kw.get("cwd")
    pfile = None
    try:
        # codex 는 codex.CMD(배치 셸) 경유라, 줄바꿈이 든 인자를 넘기면 cmd.exe 가
        # 첫 줄에서 잘라 버린다(2026-09-18 실측: 첨부 안내만 받고 질문은 못 받음).
        # 그래서 길이와 무관하게 여러 줄이면 파일 경유로 넘긴다.
        if long_mode == "arg_or_file":
            # 회차 5B-1(G1) — agy 1.5.10~ 는 `-p` 뒤 인자가 필수다(표준입력 단독 = 「flag needs an argument: -p」 rc 2 ·
            # 11-18 실측 1.5.11). `--input-format stream-json` 은 표준입력을 받지만 메시지 꼴이 문서에 없다(「event 필드 없음」).
            # → 질문은 `-p` 바로 뒤 인자로. 명령줄이 Windows 한도(32,767자)에 닿으면 질문 전문을 파일로 쓰고 `-p` 에는
            #   「그 파일을 읽고 답하라」 한 줄만(그 폴더는 --add-dir 로 작업 공간에 넣는다). argv 끝은 반드시 -p/--print.
            qa = CM.CTRL_RE.sub("", question)          # 회차 5B D7 — 제어문자(NUL 등) 제거는 인자 방식에도
            head, flag = argv[1:-1], argv[-1]
            full = [exe] + head + [flag, qa]
            m_ = getattr(_CALL, "meta", None)
            if _cmdline_len(full) <= ARG_CMDLINE_MAX:
                if m_ is not None:
                    m_["input_mode"] = f"인자({len(qa):,}자)"
                rc, out, err, ended = _run_stream(full, timeout, on_line, **kw)
            else:
                pfile = _prompt_file(qa)
                wrapper = (f"질문 전문이 파일 {pfile} 에 들어 있다(UTF-8). 반드시 그 파일을 먼저 전부 읽은 뒤, "
                           "파일 안의 지시와 질문에 답하라. 파일 내용을 그대로 되풀이하지 말 것.")
                if m_ is not None:
                    m_["input_mode"] = f"파일 경유({len(qa):,}자 · 명령줄 한도 {ARG_CMDLINE_MAX:,}자 초과)"
                    m_["notes"].append(m_["input_mode"])
                rc, out, err, ended = _run_stream([exe] + head + ["--add-dir", os.path.dirname(pfile), flag, wrapper],
                                                  timeout, on_line, **kw)
        elif long_mode == "file" and (len(question) > STDIN_THRESHOLD
                                    or "\n" in question):
            pfile = _prompt_file(question)
            # 줄바꿈 없는 한 줄로 만든다 — 인자에 줄바꿈이 있으면 잘려서 경로를 잃는다.
            wrapper = (f"질문 전문이 파일 {pfile} 에 들어 있다(UTF-8 — PowerShell 로 읽으면 -Encoding UTF8). "
                       "반드시 그 파일을 먼저 전부 읽은 뒤, 파일 안의 지시와 질문에 답하라. "
                       "파일 내용을 그대로 되풀이하지 말 것.")
            rc, out, err, ended = _run_stream([exe] + argv[1:] + [wrapper], timeout, on_line, **kw)
        elif len(question) > STDIN_THRESHOLD or (
                "\n" in question and exe.lower().endswith((".cmd", ".bat"))):
            # claude 도 npm 의 claude.CMD(배치 셸) 경유라 줄바꿈 든 인자가 첫 줄에서 잘린다
            # (2026-09-29 실측: 인자 → "LINE1 한 줄뿐", stdin → 전문 수신. 첨부 안내·이어서 질문·
            #  여러 줄 질문이 모두 첫 줄만 전달되고 있었다) → 배치 셸 + 여러 줄이면 표준입력으로.
            rc, out, err, ended = _run_stream([exe] + argv[1:] + (["-"] if stdin_dash else []), timeout,
                                              on_line, input=question, **kw)
        else:
            # stdin을 명시적으로 닫아 둔다 — codex exec는 열린 파이프에서 EOF를 기다리며 멈춘다
            rc, out, err, ended = _run_stream([exe] + argv[1:] + [question], timeout, on_line, **kw)
        out = (out or "").strip()
        err = (err or "").strip()
        if ended != "ok":
            msg = f"[시간초과: {timeout}초]" if ended == "timeout" else "[중단]"
            return (None, out, err, msg) if detail else (False, msg)
        if detail:
            return rc, out, err, ""
        if rc != 0 and not out:
            return False, f"[오류 rc={rc}] {err[:2000]}"
        return True, out if out else err
    except Exception as e:
        msg = f"[실행 예외] {e}"
        return (None, "", "", msg) if detail else (False, msg)
    finally:
        if pfile:
            try:
                os.remove(pfile)
            except Exception:
                pass


# ------------------------------------------------------------------ 호출 부가정보 (회차 2)
# 어댑터(ask_*)가 호출부에 넘기는 부가정보 — 실제 모델 · 모델 폴백 · CLI 경고 · 쿼터 메모.
# 반환형 (성공여부, 텍스트)를 바꾸지 않으려고 스레드 지역 변수로 전달한다
# (엔진마다 run_one 스레드가 따로 돌고, 검증·보고서·재검토는 worker 스레드에서 차례로 호출된다).
_CALL = threading.local()
MODEL_FALLBACK_TAG = "[모델 폴백: 기본 모델로 실행]"


def _meta_begin():
    # quota — Gemini(agy) 한도 소진 표기(회차 3). 모델 폴백처럼 카드 배지를 붉게 칠한다.
    # 회차 4A — fallback_from: 폴백 전 설정 모델 · stderr_tail: 폴백 전 1차 호출 stderr 마지막 20줄 ·
    #   net: 네트워크 끊김 분류 · path: 미완 답변 회수 경로(ⓐ·ⓑ·ⓒ) · mode: Codex 빠른 답변/심층 조사
    _CALL.meta = {"model": "", "fallback": "", "notes": [], "warnings": [], "badge": "", "quota": "",
                  "fallback_from": "", "stderr_tail": [], "net": False, "path": "", "mode": "",
                  "input_mode": "", "usage": {}}
    return _CALL.meta


def call_meta():
    """같은 스레드에서 직전에 호출된 ask_* 의 부가정보."""
    m = getattr(_CALL, "meta", None) or _meta_begin()
    return dict(m, notes=list(m["notes"]), warnings=list(m["warnings"]),
                stderr_tail=list(m.get("stderr_tail") or []))


def _stderr_tail(err, n=20):
    """폴백 전 1차 호출 stderr 마지막 n줄(가림 처리) — app.log 와 내부기록에 남긴다(회차 4A · 범위 12)."""
    lines = [_redact(ln.rstrip())[:300] for ln in (err or "").splitlines() if ln.strip()]
    return lines[-n:]


def _note_first_failure(meta, engine, model, err, out=""):
    """모델 폴백 직전 — 1차 호출의 실패 원문을 남긴다(9/30 13:56 gpt-6-sol 건은 원문이 없어 사유 미상이었다)."""
    tail = _stderr_tail(err) or _stderr_tail(out)
    meta["stderr_tail"] = tail
    meta["fallback_from"] = model
    _log(f"[{engine}] 1차 호출 실패(설정 모델 '{model}') — stderr 마지막 {len(tail)}줄:")
    for ln in tail:
        _log("    " + ln)


_REDACT_RE = re.compile(r"eyJ[A-Za-z0-9_.-]{20,}|TOKEN=\S*"
                        r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def _redact(s):
    """기록에 남기는 CLI 출력에서 인증값(JWT·TOKEN=)과 메일 주소를 가린다."""
    return _REDACT_RE.sub("[REDACTED]", s or "")


# 본문 앞뒤에 붙어 나오는 CLI 경고·안내 줄 — 카드 본문에서 떼어 내부기록 「CLI 경고」로 옮긴다.
CLI_WARN_RE = re.compile(
    r"^\s*(\[mcp-sdk\]|\[mcp[^\]]*\]|The claude\.ai .*connector|claude\.ai .*connector"
    r"|warning:|WARN\b|npm (?:warn|WARN)|\(node:\d+\)|Reading additional input from stdin)", re.I)


def _split_cli_warnings(text):
    """본문 **앞뒤**의 CLI 경고 줄만 떼어 낸다(본문 중간의 같은 모양 줄은 답변 내용일 수 있어 그대로 둔다)."""
    lines = (text or "").splitlines()
    head, tail = [], []
    while lines and (not lines[0].strip() or CLI_WARN_RE.match(lines[0])):
        ln = lines.pop(0).strip()
        if ln:
            head.append(ln)
    while lines and (not lines[-1].strip() or CLI_WARN_RE.match(lines[-1])):
        ln = lines.pop().strip()
        if ln:
            tail.insert(0, ln)
    return "\n".join(lines).strip(), [_redact(x)[:300] for x in head + tail]


def _warn_lines(s, pat=None):
    """stderr 등에서 경고성 줄을 거둔다(pat 이 없으면 빈 줄을 뺀 전부). 최대 20줄."""
    out = []
    for ln in (s or "").splitlines():
        ln = ln.strip()
        if ln and (pat is None or pat.match(ln)):
            ln = _redact(ln)[:300]
            if ln not in out:
                out.append(ln)
    return out[:20]


def _drop_opt(args, flag):
    """인자 목록에서 flag 와 그 값 한 개를 뺀다."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a == flag:
            skip = True
            continue
        out.append(a)
    return out


def _mcp_servers(mcpdir):
    """폴더의 .mcp.json을 읽어, 상대경로 인수를 절대경로로 바꾼 사본을 만들어 돌려준다.
       (.mcp.json의 '../LegalVault/...' 같은 경로는 그 폴더에서 실행할 때만 풀리므로)"""
    if not mcpdir:
        return None, []
    path = os.path.join(mcpdir, ".mcp.json")
    if not os.path.isfile(path):
        return None, []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        servers = cfg.get("mcpServers") or {}
        for s in servers.values():
            fixed = []
            for a in s.get("args", []):
                cand = os.path.normpath(os.path.join(mcpdir, a))
                fixed.append(cand if (("/" in a or "\\" in a) and os.path.exists(cand)) else a)
            s["args"] = fixed
        resolved = os.path.join(base_dir(), ".mcp_resolved.json")
        with open(resolved, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": servers}, fh, ensure_ascii=False, indent=2)
        return resolved, list(servers.keys())
    except Exception:
        return path, []


def _read_env_files(mcpdir):
    """작업 폴더(mcpdir)·자료 폴더(vault)·settings.json env_files 의 .env 에서 KEY=VALUE 를 읽는다(앞선 파일이 이긴다).
       (키 값은 이 파일 밖으로 나가지 않고, 하위 CLI 프로세스 환경에만 주입된다.)"""
    out = {}
    cands = [os.path.join(mcpdir, ".env")] if mcpdir else []
    if vault_dir():
        cands.append(os.path.join(vault_dir(), ".env"))
    cands += S.env_files()
    for envp in cands:
        try:
            with open(envp, encoding="utf-8-sig") as fh:
                for line in fh:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip('"').strip("'")
                        if k and v and not v.startswith("여기에"):
                            out.setdefault(k, v)
        except Exception:
            continue
    return out


EXTRA_ENV = {}
# 엔진 CLI 에 넘기는 볼트 .env 키 = 허용 목록만(회차 5A · D-6N K5 이식 — 종전 = 전부). 세 엔진의 MCP 는 래퍼가 .env 를
#   스스로 읽으므로 앱이 쓰는 것은 아래 KEYS_USED 뿐이다. 늘릴 때는 KEYS_USED 한 곳.
_ENV_OTHER = {"n": 0}


def refresh_extra_env(mcpdir):
    allk = _read_env_files(mcpdir)
    EXTRA_ENV.clear()
    EXTRA_ENV.update({k: v for k, v in allk.items() if k in KEYS_USED})
    _ENV_OTHER["n"] = len([k for k in allk if k not in KEYS_USED])
    return sorted(EXTRA_ENV.keys())


def _law_oc_from_env_file(mcpdir):
    """법제처 OC 키 — .env의 LAW_OC 또는 LAW_GO_KR_API_KEY."""
    env = _read_env_files(mcpdir)
    return env.get("LAW_OC") or env.get("LAW_GO_KR_API_KEY") or ""


def law_oc_source(cfg=None):
    """법제처 OC 의 출처(값 없이) — override(⚙ 수동 덮어쓰기) · env(LAW_GO_KR_OC) · vault(볼트 .env) · none.
       우선순위는 law_oc_value 와 같다."""
    cfg = cfg or CFG
    if (cfg.get("verify") or {}).get("law_oc"):
        return "override"
    if os.environ.get("LAW_GO_KR_OC", ""):
        return "env"
    if _law_oc_from_env_file((cfg.get("claude") or {}).get("mcpdir", "")):
        return "vault"
    return "none"


def law_oc_value(cfg=None):
    """법제처 OC — ⚙ 수동 덮어쓰기 > 환경변수 LAW_GO_KR_OC > 볼트 .env 의 LAW_OC(또는 LAW_GO_KR_API_KEY)."""
    cfg = cfg or CFG
    return ((cfg.get("verify") or {}).get("law_oc")
            or os.environ.get("LAW_GO_KR_OC", "")
            or _law_oc_from_env_file((cfg.get("claude") or {}).get("mcpdir", "")))


def _claude_tool_args(c):
    """도구 프리셋 → CLI 인자.
       web      : 웹검색·조회만
       research : 웹 + MCP(법령정보 등) + 파일 읽기 + curl/python (쓰기·수정은 거부)
       all      : 전부 자동 승인 (--dangerously-skip-permissions)
       작업 폴더(_ws)가 있으면 그 폴더에 한해 쓰기 도구를 추가로 연다."""
    preset = c.get("tools") or ""
    ws = c.get("_ws") or ""
    # 회차 5C(STEP 2 · 사용자 결정 A ⓐ) — 「파일 생성 허용」(ws_write)이 참일 때만 쓰기. 거짓(기본)이면 작업 폴더가 있어도
    #   읽기 전용: 쓰기 도구(Write·Edit·MultiEdit·NotebookEdit)와 쓰기 셸(python·pip·mkdir·mv)을 빼고 --disallowedTools 로도 막는다.
    #   ⚙ 「전부 자동 승인」(all)도 허용이 꺼져 있으면 research 목록(읽기 전용)으로 내린다.
    write = bool(ws and c.get("_ws_write"))
    if not preset:
        return []
    mcp_path, servers = _mcp_servers(c.get("mcpdir") or "")
    args = []
    if mcp_path:
        args += ["--mcp-config", mcp_path]
    if preset == "all":
        if write:
            return args + ["--dangerously-skip-permissions"]
        preset = "research"
    allowed = ["WebSearch", "WebFetch"]
    if preset == "research":
        allowed += ["Read", "Grep", "Glob", "Bash(curl:*)"] + (["Bash(python:*)"] if write else [])
        # MCP 허용 규칙 — 버전별 문법 차이를 모두 포함 (남는 항목은 무해)
        allowed += ["mcp", "mcp()"]
        for n in servers:
            allowed += [f"mcp__{n}__*", f"mcp__{n}"]
    if write:                                # 작업 폴더 한정 쓰기 (cwd 기준 상대경로 규칙)
        allowed += list(CLAUDE_WRITE_TOOLS) + ["Bash(python:*)", "Bash(pip:*)", "Bash(mkdir:*)", "Bash(mv:*)"]
        if c.get("_ws_exec"):
            # 회차 5S(12-20 실사용 결함 ④) — Engineers 격리 사본에서는 Claude 좌석도 명령을 돌린다(npm·node·git·ffmpeg·blender …).
            #   도구 이름만 쓰면 그 도구의 모든 명령이 허용된다. Windows 는 PowerShell 도구가 Bash 규칙과 따로라 둘 다 연다
            #   (Claude Code 문서 permissions 「Match all uses of a tool」·「PowerShell」 — 2026-12-23 확인). 다른 좌석(Codex·agy)은 원래 열려 있다.
            allowed += ["Bash", "PowerShell"]
    out = args + ["--allowedTools", ",".join(dict.fromkeys(allowed)), "--permission-mode", "dontAsk"]
    extra = [x.strip() for x in str(c.get("_disallow") or "").split(",") if x.strip()]   # 회차 5F(1-2) — 검증대장(가볍게)이 막는 도구(Agent 등)
    if not write or extra:
        out += ["--disallowedTools", ",".join(dict.fromkeys(([] if write else list(CLAUDE_WRITE_TOOLS)) + extra))]
    return out


CLAUDE_WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


# 설정 모델을 이 계정·CLI 가 못 쓸 때의 메시지(2026-09-29 실측: stdout JSON result =
# "There's an issue with the selected model (…)", stderr = "[claude-code:unrecognized_model] …", rc=1)
CLAUDE_MODEL_ERR_RE = re.compile(
    r"unrecognized_model|issue with the selected model"
    r"|model[^\n]{0,80}(?:not exist|not found|not available|not supported)", re.I)
CLAUDE_OPT_ERR_RE = re.compile(
    r"unknown option|unrecognized option|invalid option|too many arguments|argument"
    r"|permission-mode|allowedtools|mcp-config|output-format", re.I)


def model_matches(want, actual):
    """지정 모델(별칭 opus·fable·sonnet·haiku 또는 전체 ID)과 실제 모델 ID 가 같은 것인가(회차 5B-1).
       claude-opus-5-5[1m] 의 [1m]·날짜 꼬리는 떼고 본다. 별칭은 같은 계열이면 일치(판번은 CLI 가 최신으로 푼다)."""
    w = (want or "").strip().lower()
    a = re.sub(r"\[[^\]]*\]$", "", (actual or "").strip().lower())
    a = a.split(" · ")[0].strip()
    if not w or not a:
        return False
    w = re.sub(r"\[[^\]]*\]$", "", w)
    if w == a or a.startswith(w + "-20") or w.startswith(a + "-20"):
        return True
    if w in ("opus", "fable", "sonnet", "haiku"):
        return a.startswith(f"claude-{w}-")
    return False


SEAT_CAUSES = ("폴백", "한도", "모름")


def seat_model_check(k, c, meta, status=""):
    """좌석 하나의 「지정 · 실제 · 일치」(회차 5B-1 STEP 3). 반환 dict(designated, actual, main, aux, match, cause, line).
       match = 일치 · 불일치 · 모름 · 지정 없음. 「불일치」 = 지정 모델이 실제로 쓰이지 않음 → 좌석 판정 WARN(사용자 결정 D-A ⓑ).
       알 수 없으면 지어내지 않고 「모름」."""
    c = c or {}
    meta = meta or {}
    actual = (meta.get("model") or "").strip()
    usage = meta.get("usage") or {}
    aux = [f"{m} {v.get('out', 0):,}토큰" for m, v in usage.items() if m != actual]
    designated, match, cause = "", "모름", ""
    if k == "claude":
        designated = (c.get("model") or "").strip()
        if not designated:
            match = "지정 없음"
        elif usage:
            hit = [m for m, v in usage.items() if model_matches(designated, m) and v.get("out", 0) > 0]
            match = "일치" if hit else "불일치"
        elif actual:
            match = "일치" if model_matches(designated, actual) else "불일치"
    elif k == "codex":
        designated = (c.get("model") or "").strip() or (codex_sol_latest() or "")
        am = actual.split(" · ")[0].strip()
        if not designated:
            match = "지정 없음"
        elif am:
            match = "일치" if am.lower() == designated.lower() else "불일치"
    elif k == "gemini":
        designated = (c.get("model") or "").strip()
        if not actual and (c.get("backend") or "agy") == "agy":
            dm = _agy_default_model()
            actual = f"agy 기본 = {dm}" if dm else ""
        if not designated:
            match = "지정 없음"
        elif actual and not actual.startswith("agy 기본"):
            match = "일치" if model_matches(designated, actual) else "불일치"
        elif meta.get("fallback") or meta.get("quota"):
            match = "불일치"
    elif k == "pplx":
        designated = ("perplexity-research" if (c.get("research") or "") == "on"
                      else (c.get("model") or "").strip() or "perplexity-sonar")
        match = "모름"                          # pwm 은 요청한 모델명을 그대로 돌려준다(실제 모델 회수 미지원)
    if match == "불일치":
        cause = ("폴백" if meta.get("fallback") else "한도" if meta.get("quota") else "모름")
    if status in ("error", "stopped") and match == "불일치" and not actual:
        match, cause = "모름", ""              # 답이 없는 좌석 — 실제 모델을 알 수 없다(FAIL 은 따로 잡힌다)
    line = ""
    if match == "불일치":
        line = f"⚠ 지정 {designated} 미사용 — 실제 {actual or '모름'}({cause})"
    return dict(designated=designated or "", actual=actual or "모름", main=actual or "", aux=aux,
                match=match, cause=cause, line=line)


def _claude_result(rc, out, err, note, meta, want=""):
    """`claude -p --output-format json` 결과 해석 → (성공여부, 본문).
       실제 모델은 modelUsage 에서 거둔다(2026-09-29 실측: opus→claude-opus-5-5,
       fable→claude-fable-5-1, sonnet→claude-sonnet-5-5, haiku→claude-haiku-4-5-20251001,
       미지정→claude-opus-5-5[1m]). WebFetch 요약 등에 쓰인 보조 모델(haiku)도 함께 찍히므로
       출력 토큰이 가장 많은 것을 주 모델로 본다. JSON 밖에 찍힌 줄과 stderr 는 CLI 경고로 돌린다."""
    if rc is None:
        return False, note
    data, rest = None, []
    for ln in (out or "").splitlines():
        s = ln.strip()
        if s.startswith("{"):
            try:
                d = json.loads(s)
            except ValueError:
                d = None
            if isinstance(d, dict) and d.get("type") == "result" and data is None:
                data = d
                continue
            if isinstance(d, dict) and d.get("type") in CLAUDE_STREAM_TYPES:
                continue                # stream-json 진행 이벤트(회차 4A) — 경고가 아니다
        rest.append(ln)
    meta["warnings"] += _warn_lines(err)
    if data is None:                            # JSON 이 아니면(구버전·옵션 폴백) 텍스트로 본다
        body, w = _split_cli_warnings("\n".join(rest))
        meta["warnings"] += w
        if rc != 0:
            return False, f"[오류 rc={rc}] {(body or err)[:2000]}"
        return (True, body) if body else (False, f"[출력 없음] {err[:2000]}")
    meta["warnings"] += _warn_lines("\n".join(rest))
    usage = data.get("modelUsage")
    if isinstance(usage, dict) and usage:
        # 회차 5B-1(G2) — modelUsage 전체(모델별 입력·출력 토큰)를 남기고, 주 모델은 「지정 모델이 있고 출력 > 0 이면
        # 지정 모델」로 정한다. 11-18 실측(claude -p --model claude-fable-5-2 · WebFetch 1회): fable 출력 168 · 보조
        # claude-haiku-5-5 출력 424 — 옛 규칙(출력 최다)은 WebFetch 요약 보조 모델을 「실제」로 올렸다. 지정이 없으면 종전대로.
        tab = {}
        for k, v in usage.items():
            if isinstance(v, dict):
                tab[k] = {"in": int(v.get("inputTokens") or 0), "out": int(v.get("outputTokens") or 0),
                          "cache_read": int(v.get("cacheReadInputTokens") or 0),
                          "cache_write": int(v.get("cacheCreationInputTokens") or 0)}
        meta["usage"] = tab
        ranked = sorted(tab.items(), key=lambda kv: -kv[1]["out"])
        main = next((k for k, v in ranked if model_matches(want, k) and v["out"] > 0), "") if want else ""
        meta["model"] = main or (ranked[0][0] if ranked else "")
        aux = [(k, v["out"]) for k, v in ranked if k != meta["model"]]
        if aux:
            meta["notes"].append("보조 모델 " + ", ".join(f"{k} 출력 {n:,}토큰" for k, n in aux))
    denied = data.get("permission_denials") or []
    if denied:
        meta["notes"].append(f"도구 권한 거부 {len(denied)}건")
    body = str(data.get("result") or "").strip()
    if data.get("is_error") or rc != 0:
        return False, f"[오류 rc={rc}] {body or data.get('subtype') or err}"[:2000]
    return (True, body) if body else (False, f"[출력 없음] {data.get('subtype') or ''}")


CLAUDE_STREAM_TYPES = {"system", "assistant", "user", "rate_limit_event", "stream_event"}


def _claude_on_line(ln):
    """`claude -p --output-format stream-json --verbose` 한 줄(2026-09-30 실측: system/init → assistant(text·thinking·
       tool_use) → result) — 답변 글 조각과 세션 ID 를 RunCtx 에 쌓는다."""
    c = _ctx()
    if c is None or not ln.startswith("{"):
        return
    d = json.loads(ln)
    if d.get("session_id") and not c.session:
        c.session = str(d["session_id"])
    if d.get("type") == "system" and d.get("model") and not c.model:
        c.model = str(d["model"])
    if d.get("type") == "assistant":
        for blk in (d.get("message") or {}).get("content") or []:
            if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text"):
                c.add(str(blk["text"]))
            elif isinstance(blk, dict) and blk.get("type") == "tool_use" and len(c.tool_uses) < 400:   # 회차 5I(STEP 4)
                c.tool_uses.append(dict(name=str(blk.get("name") or ""), input=blk.get("input") if isinstance(blk.get("input"), dict) else {}))


def ask_claude(q, t, c=None):
    c = c or CFG["claude"]
    meta = _meta_begin()
    model = (c.get("model") or "").strip()
    tool_args = _claude_tool_args(c)
    if c.get("_attach_dir"):                            # 회차 5J — 첨부 전문 파일 폴더(읽기만 · 쓰기 도구는 위 규칙 그대로 막힘)
        tool_args = tool_args + ["--add-dir", c["_attach_dir"]]
        meta["notes"].append("첨부 전문 파일 읽기 — --add-dir " + c["_attach_dir"])
    env = os.environ.copy()
    if c.get("effort"):
        env["CLAUDE_CODE_EFFORT_LEVEL"] = c["effort"]   # low~max, max=사고 상한 없음
    ws = c.get("_ws") or None

    def tail():
        # stream-json — 부분 답변·세션 ID 를 도중에 거둔다(회차 4A · 「바로 답변」). 마지막 result 이벤트는 json 출력과
        # 같은 꼴(modelUsage·is_error·permission_denials)이라 _claude_result 가 그대로 읽는다. -p 에서는 --verbose 필수.
        # 세션 ID 를 미리 정해 넘긴다 — 중간에 끊겨도 `-p --resume <ID>` 로 같은 세션을 이어 쓸 수 있다(2026-09-30 실측).
        sid = str(uuid.uuid4())
        cx = _ctx()
        if cx is not None:
            cx.session = sid
        return ["-p", "--output-format", "stream-json", "--verbose", "--session-id", sid]

    args = ["claude"] + (["--model", model] if model else []) + tool_args
    rc, o, e, n = run_cli(args + tail(), q, t, env=env, cwd=ws, detail=True, on_line=_claude_on_line)
    ok, out = _claude_result(rc, o, e, n, meta, want=model)
    if ok or _stopped():
        return ok, out
    why = (out or "") + "\n" + "\n".join(meta["warnings"])
    if model and CLAUDE_MODEL_ERR_RE.search(why):
        # 설정 모델을 못 쓰면 --model 없이(=CLI 기본 모델) 재시도 — 도구 설정은 그대로 둔다.
        # 배지·내부기록에 폴백을 표시한다(설정 모델명이 그대로 찍히면 교차검증 기록이 틀어진다).
        _note_first_failure(meta, "Claude", model, e, o)
        meta["fallback"] = f"{MODEL_FALLBACK_TAG} 설정 모델 '{model}' 호출 실패"
        meta["model"] = ""
        ok, out = _claude_result(*run_cli(["claude"] + tool_args + tail(), q, t, env=env,
                                          cwd=ws, detail=True, on_line=_claude_on_line), meta)
    elif CLAUDE_OPT_ERR_RE.search(why):
        # 옵션 미지원(구버전 CLI) 대비 — 최소 인자로. 모델·도구·json 설정이 모두 빠진다.
        if model:
            meta["fallback"] = f"{MODEL_FALLBACK_TAG} 옵션 미지원으로 --model·도구 설정 없이 재시도"
        meta["model"] = ""
        ok, out = _claude_result(*run_cli(["claude", "-p"], q, t, env=env, cwd=ws, detail=True),
                                 meta)
    return ok, out


# 설정 모델을 이 계정이 못 쓸 때(2026-09-29 실측: rc=1, stderr "ERROR: {…"The 'X' model is not
# supported when using Codex with a ChatGPT account."}")
CODEX_MODEL_ERR_RE = re.compile(
    r"model is not supported|model[^\n]{0,60}(?:not supported|does not exist|not found)"
    r"|unsupported model|model_not_found", re.I)


CODEX_HOME = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
# 「빠른 답변」 지시(회차 4A · 범위 9) — 질문 끝에 붙인다.
CODEX_FAST_SUFFIX = ("추가 조사원(서브에이전트) 없이, 웹검색은 꼭 필요한 만큼만 하고 바로 답하라. "
                     "확인하지 못한 사실은 '미확인'으로 적어라.")
# 옵션 미지원(구버전 CLI) — clap 오류 꼴만 본다. 옛 판정은 출력 어디든 argument·usage·unknown·invalid·unexpected 가
# 있으면 옵션 미지원으로 보고 -m·사고 설정을 모두 버렸다(9/30 13:56 gpt-6-sol → astra·ultra 로 조용히 바뀜 — DIAG §6).
CODEX_OPT_ERR_RE = re.compile(r"error: (?:unexpected argument|unrecognized (?:subcommand|option)|invalid value"
                              r"|the argument '[^']*' cannot)|^Usage: codex", re.I | re.M)


def _codex_mcp_names():
    """~/.codex/config.toml 의 MCP 서버 이름(읽기만 — 이 파일은 Codex 데스크톱 앱과 공유한다).
       없는 서버에 `-c mcp_servers.X.enabled=false` 를 주면 command 없는 항목이 생겨 오류가 날 수 있어, 있는 것만 끈다."""
    try:
        import tomllib
        with open(os.path.join(CODEX_HOME, "config.toml"), "rb") as fh:
            return set((tomllib.load(fh).get("mcp_servers") or {}).keys())
    except Exception:
        return set()


def _codex_flags(c, attach=False):
    """⚙ 「빠른 답변 / 심층 조사」 → 호출 단위 덮어쓰기 인자(config.toml 은 고치지 않는다 · 회차 4A 실측 0.155.0).
       - 스킬 지시 끔 `-c skills.include_instructions=false` · 플러그인·앱 끔 `--disable plugins --disable apps`
         → 「Skill descriptions were shortened」 경고 소멸, "1+1은?" 입력 22,336 → 14,638토큰. 9/30 팬아웃의 계기였던
         deep-research 스킬 지시가 빠진다.
       - `--disable multi_agent` 는 받지만 gpt-6-astra(multi_agent v2)의 spawn_agent 는 막지 못한다(실측 — multi_agent_v2 ·
         agents.max_depth=0 · max_concurrent_threads_per_session=1 도 같음). 그래서 질문 끝의 지시문이 실제 억제 수단이다.
       - MCP: korean-law 는 config.toml 그대로(켬) · kordoc 은 첨부가 있을 때만 · node_repl 끔."""
    mode = (c.get("mode") or "fast").strip().lower()
    mode = mode if mode in ("fast", "deep") else "fast"
    plug = (c.get("plugins") or "").strip().lower() or ("off" if mode == "fast" else "on")
    out = []
    if plug == "off":
        out += ["--disable", "plugins", "--disable", "apps", "-c", "skills.include_instructions=false"]
    if mode == "fast":
        out += ["--disable", "multi_agent"]
        names = _codex_mcp_names()
        if "node_repl" in names:
            out += ["-c", "mcp_servers.node_repl.enabled=false"]
        if "kordoc" in names and not attach:
            out += ["-c", "mcp_servers.kordoc.enabled=false"]
    return mode, plug, out


def _codex_on_line(ln):
    """`codex exec --json` 한 줄(2026-09-30 실측: thread.started{thread_id} → turn.started → item.completed{item:
       agent_message·error·…} → turn.completed{usage}) — 세션 ID 와 답변 글(진행 메시지 포함)을 RunCtx 에 쌓는다."""
    c = _ctx()
    if c is None or not ln.startswith("{"):
        return
    d = json.loads(ln)
    if d.get("type") == "thread.started" and d.get("thread_id"):
        c.session = str(d["thread_id"])
    it = d.get("item") or {}
    if d.get("type") == "item.completed" and it.get("type") == "agent_message" and it.get("text"):
        c.add(str(it["text"]))


def _codex_events(out):
    """--json 이벤트 → (답변 글 목록, 치명 오류, 경고, thread_id, usage). JSON 줄이 하나도 없으면 None."""
    msgs, errs, warns, tid, usage, found = [], [], [], "", None, False
    for ln in (out or "").splitlines():
        s = ln.strip()
        if not s.startswith("{"):
            continue
        try:
            d = json.loads(s)
        except ValueError:
            continue
        if not isinstance(d, dict) or "type" not in d:
            continue
        found = True
        t, it = d.get("type"), d.get("item") or {}
        if t == "thread.started":
            tid = str(d.get("thread_id") or "")
        elif t == "item.completed" and it.get("type") == "agent_message":
            msgs.append(str(it.get("text") or ""))
        elif t == "item.completed" and it.get("type") == "error":
            warns.append(str(it.get("message") or ""))        # 예: Skill descriptions were shortened …
        elif t in ("turn.failed", "error"):
            e = d.get("error") if isinstance(d.get("error"), dict) else {}
            errs.append(str(e.get("message") or d.get("message") or s)[:600])
        elif t == "turn.completed":
            usage = d.get("usage")
    return (msgs, errs, warns, tid, usage) if found else None


def _codex_result(rc, out, err, note, meta):
    """`codex exec` 결과 해석. --json(회차 4A)이면 마지막 agent_message 가 본문이고, 실제 모델은 세션 기록
       (rollout)의 turn_context 에서 거둔다(--json 에서는 stderr 머리말이 나오지 않는다 — 실측). 텍스트 출력이면
       옛 방식 — stderr 머리말 블록(-------- 사이의 `model: …` · `reasoning effort: …`)."""
    if rc is None:
        return False, note
    m = re.search(r"-{4,}\s*\n(.*?)\n\s*-{4,}", err or "", re.S)
    hdr = dict(re.findall(r"^\s*([a-z ]+):\s*(.+?)\s*$", m.group(1), re.M)) if m else {}
    if hdr.get("model"):
        meta["model"] = hdr["model"] + (f" · {hdr['reasoning effort']}"
                                        if hdr.get("reasoning effort") else "")
    meta["warnings"] += _warn_lines(err, re.compile(r"^(?:warning|WARN)", re.I))
    ev = _codex_events(out)
    if ev is not None:
        msgs, errs, warns, tid, usage = ev
        meta["warnings"] += [_redact(w)[:300] for w in warns if w]
        if tid:
            cx = _ctx()
            if cx is not None and not cx.session:
                cx.session = tid
            if not meta["model"]:
                rm = _codex_rollout_meta(tid)
                if rm.get("model"):
                    meta["model"] = rm["model"] + (f" · {rm['effort']}" if rm.get("effort") else "")
        if usage:
            meta["notes"].append("토큰 " + " · ".join(f"{k} {v:,}" for k, v in usage.items()
                                                    if isinstance(v, int) and v and k in ("input_tokens", "output_tokens")))
        body = next((x for x in reversed(msgs) if x.strip()), "")
        if rc == 0 and body:
            return True, body
        errl = [ln for ln in (err or "").splitlines() if ln.strip().lower().startswith("error")]
        return False, f"[오류 rc={rc}] " + ("\n".join(errs + errl) or (err or "")[-2000:] or "출력 없음")[:2000]
    if rc != 0 and not out:
        errs = []
        for ln in (err or "").splitlines():
            if ln.startswith("ERROR") and ln not in errs:
                errs.append(ln)
        return False, f"[오류 rc={rc}] " + ("\n".join(errs) or err)[-2000:]
    return True, out if out else err


# ── Codex 세션 기록(rollout) — 실제 모델 · 부분 답변 회수(ⓑ) · 주간 사용량 (회차 4A) ─────────────
def _codex_day_dirs(days=3):
    """~/.codex/sessions/YYYY/MM/DD 가운데 최근 days 개(이름 역순)."""
    root = os.path.join(CODEX_HOME, "sessions")
    out = []
    try:
        for y in sorted(os.listdir(root), reverse=True):
            for mo in sorted(os.listdir(os.path.join(root, y)), reverse=True):
                for dd in sorted(os.listdir(os.path.join(root, y, mo)), reverse=True):
                    out.append(os.path.join(root, y, mo, dd))
                    if len(out) >= days:
                        return out
    except OSError:
        pass
    return out


def _codex_rollout_path(tid):
    if not tid or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", tid):
        return ""
    for d in _codex_day_dirs(4):
        try:
            for n in os.listdir(d):
                if n.endswith(f"-{tid}.jsonl"):
                    return os.path.join(d, n)
        except OSError:
            continue
    return ""


def _jsonl(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                try:
                    yield json.loads(ln)
                except ValueError:
                    continue
    except OSError:
        return


def _codex_rollout_meta(tid):
    """rollout 의 첫 turn_context → {model, effort}."""
    for d in _jsonl(_codex_rollout_path(tid)):
        if d.get("type") == "turn_context":
            p = d.get("payload") or {}
            return {"model": str(p.get("model") or ""), "effort": str(p.get("effort") or "")}
    return {}


REPORT_ROLE_RE = re.compile(r"report|writer|final|summar|synth|보고|종합", re.I)


def _codex_sub_rollouts(tid, day_dir):
    """같은 날짜 폴더에서 부모가 tid 인 서브에이전트 rollout 경로들(session_meta.source.subagent.thread_spawn)."""
    out = []
    try:
        names = os.listdir(day_dir)
    except OSError:
        return out
    for n in names:
        p = os.path.join(day_dir, n)
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                first = json.loads(fh.readline() or "{}")
        except (OSError, ValueError):
            continue
        spawn = (((first.get("payload") or {}).get("source") or {}) if isinstance(
            (first.get("payload") or {}).get("source"), dict) else {}).get("subagent") or {}
        spawn = spawn.get("thread_spawn") if isinstance(spawn, dict) else None
        if isinstance(spawn, dict) and spawn.get("parent_thread_id") == tid:
            out.append((p, str(spawn.get("agent_path") or "")))
    return out


def _codex_rollout_answer(tid):
    """ⓑ 세션 기록에서 답을 거둔다 → (본문, 출처 설명). 순서: 루트의 최종 답(phase final_answer · task_complete) →
       서브에이전트 FINAL_ANSWER(보고서 작성 역할 우선) → 서브 rollout 의 task_complete → 루트의 마지막 진행 메시지.
       9/30 14:15 건: 루트가 최종 답을 쓰던 중 끊겼지만 report_writer 의 FINAL_ANSWER 가 14:23:28 에 이미 와 있었다(DIAG §4-1)."""
    root = _codex_rollout_path(tid)
    if not root:
        return "", "세션 기록 없음"
    final, last_note, subs = "", "", []
    for d in _jsonl(root):
        p = d.get("payload") or {}
        if p.get("type") == "message" and p.get("role") == "assistant":
            txt = "".join(c.get("text", "") for c in p.get("content") or [] if isinstance(c, dict))
            if p.get("phase") == "final_answer" and txt.strip():
                final = txt
            elif txt.strip():
                last_note = txt
        elif d.get("type") == "event_msg" and p.get("type") == "task_complete" and p.get("last_agent_message"):
            final = final or str(p["last_agent_message"])
        elif p.get("type") == "agent_message" and str(p.get("recipient") or "") == "/root":
            for cc in p.get("content") or []:
                t = cc.get("text", "") if isinstance(cc, dict) else ""
                if t.startswith("Message Type: FINAL_ANSWER") and "Payload:\n" in t:
                    subs.append((str(p.get("author") or ""), t.split("Payload:\n", 1)[1]))
    if final.strip():
        return final.strip(), "루트 최종 답"
    if not subs:
        for path, agent in _codex_sub_rollouts(tid, os.path.dirname(root)):
            for d in _jsonl(path):
                p = d.get("payload") or {}
                if d.get("type") == "event_msg" and p.get("type") == "task_complete" and p.get("last_agent_message"):
                    subs.append((agent, str(p["last_agent_message"])))
    if subs:
        rep = [s for s in subs if REPORT_ROLE_RE.search(s[0])]
        who, txt = (rep or subs)[-1]
        return txt.strip(), f"서브에이전트 {who or '?'} FINAL_ANSWER"
    if last_note.strip():
        return last_note.strip(), "루트 마지막 진행 메시지"
    return "", "세션 기록에 답 없음"


_CODEX_USAGE = {"ts": 0.0, "data": None}


def codex_usage(max_age=60):
    """Codex 주간 사용량 — 최근 세션 기록(rollout)의 마지막 rate_limits(호출 0회). {used, window_min, resets_at, at}.
       Codex 데스크톱 앱이 쓴 세션도 같은 계정이므로 가장 최근에 갱신된 파일을 본다."""
    if _CODEX_USAGE["data"] is not None and time.time() - _CODEX_USAGE["ts"] < max_age:
        return _CODEX_USAGE["data"]
    files = []
    for d in _codex_day_dirs(3):
        try:
            files += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".jsonl")]
        except OSError:
            continue
    files.sort(key=lambda f: os.path.getmtime(f) if os.path.exists(f) else 0, reverse=True)
    data = {"error": "세션 기록에 rate_limits 없음"}
    for f in files[:40]:
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - 400_000))
                tail = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        for ln in reversed(tail.splitlines()):
            if '"rate_limits"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            rl = ((d.get("payload") or {}).get("rate_limits") or {})
            pr = rl.get("primary") or {}
            if "used_percent" in pr:
                data = {"used": pr.get("used_percent"), "window_min": pr.get("window_minutes"),
                        "resets_at": pr.get("resets_at"), "at": d.get("timestamp", "")}
                break
        if "used" in data:
            break
    _CODEX_USAGE.update(ts=time.time(), data=data)
    return data


# ── 실행 불가 모델 기록(회차 4A · 범위 12) — ⚙ 모델 목록에 경고 ─────────────────────────────
MODEL_FAIL_PATH = os.path.join(base_dir(), "_state", "model_fail.json")


def _bad_models():
    try:
        with open(MODEL_FAIL_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _mark_model(engine, model, reason=None):
    """reason 이 있으면 실행 불가로 기록, None 이면(그 모델로 정상 응답) 기록을 지운다. .tmp → rename."""
    if not model:
        return
    d = _bad_models()
    cur = d.setdefault(engine, {})
    if reason is None:
        if model not in cur:
            return
        cur.pop(model, None)
    else:
        cur[model] = {"at": time.strftime("%m-%d %H:%M"), "reason": _redact(reason)[:200]}
    try:
        os.makedirs(os.path.dirname(MODEL_FAIL_PATH), exist_ok=True)
        tmp = MODEL_FAIL_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, MODEL_FAIL_PATH)
    except OSError:
        pass


def ask_codex(q, t, c=None):
    c = c or CFG["codex"]
    meta = _meta_begin()
    model = (c.get("model") or "").strip()
    if not model:
        # 회차 5A(4A 결정 5 개정 — 지침 v3.14 §8): 모델 칸이 비면 모델 목록의 sol 계열 최신을 -m 으로 명시한다.
        #   목록을 못 읽으면 config.toml 을 따른다(배지 「기본 모델(목록 없음)」). 사용자가 ⚙ 에서 고른 값은 그대로.
        model = codex_sol_latest()
        if model:
            meta["notes"].append(f"모델 칸 빈 값 → 모델 목록의 sol 최신 {model} 명시")
        else:
            meta["notes"].append("기본 모델(목록 없음) — config.toml 따름")
    mode, plug, flags = _codex_flags(c, attach=bool(c.get("_attach")))
    meta["mode"] = mode
    # 빠른 답변에서 사고 칸을 비웠으면 medium(config.toml 은 ultra — 빠른 답변의 뜻과 어긋난다). 심층 조사는 config.toml 따름.
    effort = (c.get("effort") or "").strip() or ("medium" if mode == "fast" else "")
    args = ["codex", "exec", "--skip-git-repo-check", "--json"]
    if model:
        args += ["-m", model]
    if effort:
        args += ["-c", f'model_reasoning_effort="{effort}"']
    args += flags
    _wsb = _codex_win_sandbox() if os.name == "nt" else "config"
    if _wsb == "unelevated" or (_wsb == "auto" and _CODEX_UNELEVATED["on"]):
        args += ["-c", 'windows.sandbox="unelevated"']
        meta["notes"].append("Windows 샌드박스 unelevated(상승 실행기 안 뜸 — 회차 5Q r5q.codex_win_sandbox)")
    ws = c.get("_ws") or None
    # 회차 5C(STEP 2) — 「파일 생성 허용」이 거짓이면 작업 폴더가 있어도 --sandbox read-only(⚙ 권한 칸도 무시 · 재시도도 같음).
    perm = (c.get("perm") or "") if (ws and c.get("_ws_write")) else ""
    if ws and c.get("_ws_write") and not perm:
        perm = "full-auto"                  # 작업 폴더에 쓰려면 workspace-write 필요
    if perm == "full-auto":                 # 작업폴더 쓰기 + 승인 자동
        # codex 0.155.0 실측: `--full-auto` 는 제거됐다.
        # 대체 = workspace-write 샌드박스 + 자동 승인(`--approve-for-me`).
        # 회차 5Q — codex 0.167.0(새PC 실측): `--approve-for-me` 가 workspace-write 를 스스로 뜻해 `--sandbox` 와 함께 주면
        #   「cannot be used with '--approve-for-me'」로 바로 실패한다. 한 번 그 충돌을 본 뒤로는 `--approve-for-me` 만 준다.
        args += (["--approve-for-me"] if _CODEX_APPROVE_ONLY["on"] else ["--sandbox", "workspace-write", "--approve-for-me"])
    elif perm == "all":                     # 샌드박스·승인 전부 해제
        args += ["--dangerously-bypass-approvals-and-sandbox"]
    else:
        # 회차 5A(D-6N K6 이식) — 작업 폴더 없는 질문만 호출 = 읽기 전용을 명시한다(종전 = config.toml 의 샌드박스를 따름).
        #   작업 폴더가 있으면 위에서 workspace-write(4A 결정 12 — 쓰기는 질의별 작업 폴더로 한정)로 갔다.
        args += ["--sandbox", "read-only"]
    if mode == "fast":
        q = q.rstrip() + ("\n\n" if "\n" in q else " ") + CODEX_FAST_SUFFIX
        meta["notes"].append("빠른 답변 — 스킬 지시·플러그인·node_repl 끔 · 「서브에이전트 없이 바로 답하라」 지시")
    elif plug == "off":
        meta["notes"].append("심층 조사 · 플러그인·스킬 지시 끔")
    cx = _ctx()
    if cx is not None:
        cx.args = {"effort": effort, "flags": flags}

    def run(a):
        rc, o, e, n = run_cli(a, q, t, long_mode="file", cwd=ws, detail=True, on_line=_codex_on_line)
        ok, out = _codex_result(rc, o, e, n, meta)
        return ok, out, o, e

    ok, out, o, e = run(args)
    if not ok and not _stopped() and CODEX_APPROVE_CONFLICT_RE.search(e or "") and "--sandbox" in args:
        # 회차 5Q — 옵션 충돌(모델 탓 아님) — 같은 모델·노력으로 `--sandbox workspace-write` 만 빼고 다시(폴백 아님)
        _CODEX_APPROVE_ONLY["on"] = True
        meta["notes"].append("codex 새 판 — --approve-for-me 가 workspace-write 를 겸함(--sandbox 빼고 다시 부름)")
        i = args.index("--sandbox")
        args = args[:i] + args[i + 2:]
        ok, out, o, e = run(args)
    if (not _stopped() and _wsb == "auto" and 'windows.sandbox="unelevated"' not in args      # 이 호출이 옛 꼴이었을 때만(동시 호출 경합 — 5Q 실측)
            and CODEX_PIPE_RE.search((o or "") + "\n" + (e or ""))):
        # 회차 5Q — 상승 샌드박스 실행기가 안 떠 좌석이 파일을 못 읽었다(답은 rc 0 으로 와도 「연결 오류」뿐) — unelevated 로 1회 다시
        _CODEX_UNELEVATED["on"] = True
        meta["notes"].append("Windows 상승 샌드박스 실행기 안 뜸(runner pipe-in) → windows.sandbox=unelevated 로 다시 부름")
        i = args.index("--skip-git-repo-check") + 1
        args = args[:i] + ["-c", 'windows.sandbox="unelevated"'] + args[i:]
        ok, out, o, e = run(args)
    if ok:
        _mark_model("codex", model)             # 이 모델로 답했다 — 실행 불가 기록이 있으면 지운다
    if ok or _stopped():
        return ok, out
    if model and CODEX_MODEL_ERR_RE.search((out or "") + "\n" + (e or "")):
        # 설정 모델을 이 계정이 못 쓰면 -m 없이(=config.toml 모델) 재시도 — 사고·권한 설정은 유지.
        _note_first_failure(meta, "ChatGPT", model, e, o)
        _mark_model("codex", model, (out or "")[:200])
        meta["fallback"] = f"{MODEL_FALLBACK_TAG} 설정 모델 '{model}' 호출 실패"
        meta["model"] = ""
        ok, out, o, e = run(_drop_opt(args, "-m"))
    elif CODEX_OPT_ERR_RE.search(e or ""):
        # 구버전 옵션 대비 — `--skip-git-repo-check` 는 반드시 남긴다.
        # (떨어뜨리면 작업폴더 실행 시 "Not inside a trusted directory" 로 다시 실패한다.)
        _note_first_failure(meta, "ChatGPT", model or "(config.toml)", e, o)
        if model:
            meta["fallback"] = f"{MODEL_FALLBACK_TAG} 옵션 미지원으로 -m·사고 설정 없이 재시도"
        meta["model"] = ""
        # 회차 5A(D-6N K1) — 권한(샌드박스)은 버리지 않는다 · `--full-auto` 는 codex 0.155+ 에 없다(0.166.0 실측).
        old = ["codex", "exec", "--skip-git-repo-check"]
        if perm == "full-auto":
            old += ["--sandbox", "workspace-write"]
        elif perm == "all":
            old += ["--dangerously-bypass-approvals-and-sandbox"]
        else:
            old += ["--sandbox", "read-only"]
        ok, out, o, e = run(old)
    return ok, out


def resume_codex(ctx, cfg, timeout=QUICK_RESUME_SEC):
    """ⓐ 같은 Codex 세션에 「지금까지 조사한 내용으로 즉시 최종 답」 — `codex exec resume <ID> --json`(헤드리스 실측)."""
    a = getattr(ctx, "args", {}) or {}
    argv = ["codex", "exec", "resume", "--skip-git-repo-check", "--json"]
    if a.get("effort"):
        argv += ["-c", f'model_reasoning_effort="{a["effort"]}"']
    argv += list(a.get("flags") or [])
    if not (cfg or {}).get("_ws_write"):        # 회차 5C — 「바로 답변」 재개도 허용이 꺼져 있으면 읽기 전용
        argv += ["-c", 'sandbox_mode="read-only"']
    argv += [ctx.session]
    rc, o, e, n = run_cli(argv, QUICK_PROMPT, timeout, cwd=ctx.cwd, detail=True)
    ev = _codex_events(o) if rc is not None else None
    if not ev:
        return "", n or f"rc={rc}"
    body = next((x for x in reversed(ev[0]) if x.strip()), "")
    return (body, "") if rc == 0 and body else ("", (ev[1] or [f"rc={rc}"])[0])


def resume_claude(ctx, cfg, timeout=QUICK_RESUME_SEC):
    """ⓐ 같은 Claude 세션 — `claude -p --resume <ID> --output-format json`(도구 없음 · 헤드리스 실측)."""
    cfg = cfg or {}
    env = os.environ.copy()
    if cfg.get("effort"):
        env["CLAUDE_CODE_EFFORT_LEVEL"] = cfg["effort"]
    model = (cfg.get("model") or "").strip()
    argv = ["claude"] + (["--model", model] if model else []) + ["-p", "--resume", ctx.session,
                                                                  "--output-format", "json"]
    rc, o, e, n = run_cli(argv, QUICK_PROMPT, timeout, env=env, cwd=ctx.cwd, detail=True)
    ok, out = _claude_result(rc, o, e, n, {"model": "", "notes": [], "warnings": []})
    return (out, "") if ok and out.strip() else ("", out or n)


ANSI_RE = __import__("re").compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
OSC_RESIDUE_RE = __import__("re").compile(
    r"\]0;[^\n]*?(?:\\|\x07)(?=\]0;|\n|\s*[^\x00-\x7f]|\s*[#|*\-\d])")   # ESC 유실 후 남는 제목 찌꺼기


def _clean(s):
    s = ANSI_RE.sub("", s)
    s = OSC_RESIDUE_RE.sub("", s)
    return s.replace("\r\n", "\n").replace("\r", "\n").strip()


# agy 가 모르는 모델명(2026-09-29 실측: rc=1, stderr "error: invalid model selection (--model "X" …):
# model X is not recognized as a known model or custom model in settings")
CODEX_APPROVE_CONFLICT_RE = re.compile(r"'--sandbox <SANDBOX_MODE>' cannot be used with '--approve-for-me'", re.I)   # 회차 5Q
_CODEX_APPROVE_ONLY = {"on": False}                    # 회차 5Q — 그 충돌을 한 번 본 뒤로는 --approve-for-me 만
CODEX_PIPE_RE = re.compile(r"connecting runner pipe-in|windows sandbox failed", re.I)   # 회차 5Q — 상승 샌드박스 실행기 안 뜸(새PC 실측)
_CODEX_UNELEVATED = {"on": False}                      # 회차 5Q — auto 에서 한 번 본 뒤로는 처음부터 unelevated


def _codex_win_sandbox():
    """회차 5Q — 값 칸 r5q.codex_win_sandbox(auto|config|unelevated). 못 읽으면 auto."""
    try:
        import council_media as _CMED
        v = str(_CMED.conf("codex_win_sandbox") or "auto").strip().lower()
    except Exception:
        v = "auto"
    return v if v in ("auto", "config", "unelevated") else "auto"
AGY_MODEL_ERR_RE = re.compile(r"not recognized as a known model", re.I)
AGY_LOGIN_RE = re.compile(r"^\s*(?:Authentication required|Please (?:visit|open) the URL to (?:log ?in|sign in)|Login required)"
                          r"|accounts\.google\.com/o/oauth2/auth", re.I)   # 회차 5Q — agy 미로그인(답 대신 로그인 URL · rc 0)


def _agy_default_model():
    """agy 기본 모델 표시명(settings.json 의 model, 예: 'Gemini 3.1 Pro (High)'). 못 읽으면 ""."""
    p = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity-cli", "settings.json")
    try:
        with open(p, encoding="utf-8-sig") as fh:
            return str(json.load(fh).get("model") or "")
    except Exception:
        return ""


# ── Antigravity CLI 한도 소진 (회차 3) ─────────────────────────────────────────────
# 2026-09-29 실측(agy 1.2.13): 한도를 다 쓰면 rc=3, stderr 에
#   error: Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 96h20m4s.
#   AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): …","status":"RESOURCE_EXHAUSTED","error_code":429,…}
# stream-json 의 result 이벤트는 {"status":"ERROR","response":"","error":"Individual quota reached. … Resets in …"}.
# 이 한도는 Antigravity CLI 전용이다 — 같은 계정의 Gemini 웹·앱은 정상(사용자 확인). 공식 문서
# (antigravity.google/docs/plans): Pro·Ultra 가 아닌 요금제(사용자: Google AI Plus)는 주 1회, Pro·Ultra 는 5시간마다 초기화.
# 옛 코드는 이 오류를 「성공」으로 표시했다 — 가상 터미널 재시도(#76 우회)가 오류문을 답변으로 돌려줬다(09-29 14:52·15:01 기록).
AGY_QUOTA_RE = re.compile(r"RESOURCE_EXHAUSTED|Individual quota reached|\(code 429\)|\"error_code\"\s*:\s*429", re.I)
AGY_RESET_RE = re.compile(r"Resets in\s+(\d+h)?\s*(\d+m)?\s*(\d+s)?", re.I)
# 한도 소진 때 대체 순서 — ① 최상위 Flash(`agy models` 실측). 현 요금제(Plus)에서는 Flash 도 같은 한도라 곧바로
# 429 가 난다(STEP 0 실측) → 그 사실을 초기화 시각까지 기억해 다시 시도하지 않는다(_AGY_SHARED).
# ② Gemini API(backend=api)는 넣지 않았다 — 볼트 GEMINI_API_KEY 는 유료 등급이라 과금이 생긴다 → [사용자 결정 필요].
# 회차 5P(1-3) — 대체 후보는 판번을 박지 않고 출처 한 곳(council_models.agy_fallback — agy 현행·직전 · 지금 agy 목록에 없는 판은 시도 전 거름)
AGY_QUOTA_TAG = "Antigravity CLI 한도 소진(웹·앱과 별도)"
_AGY_SHARED = {}      # 대체 모델 → 같은 한도로 막힌 것이 확인된 초기화 시각(epoch)
_AGY_LAST = {}        # 마지막 한도 소진 관찰 {at, until, result} — 하단 상태줄 안내용


def _agy_quota(out, err):
    """agy 출력이 한도 소진(429)이면 {"secs": 초기화까지 초(모르면 None), "raw": 오류 한 줄}, 아니면 None."""
    txt = (out or "") + "\n" + (err or "")
    if not AGY_QUOTA_RE.search(txt):
        return None
    secs = None
    m = AGY_RESET_RE.search(txt)
    if m and any(m.groups()):
        h, mi, s = (int(g[:-1]) if g else 0 for g in m.groups())
        secs = h * 3600 + mi * 60 + s
    raw = next((ln.strip() for ln in txt.splitlines() if "quota" in ln.lower()), "")
    return {"secs": secs, "raw": _redact(raw)[:300]}


def _left_text(secs):
    """초 → '96시간 20분' · '45분' (모르면 '미상')."""
    if secs is None:
        return "미상"
    h, m = secs // 3600, (secs % 3600) // 60
    return f"{h}시간 {m}분" if h else f"{m}분"


def _agy_quota_fallback(c, args, tried, quota, meta, run):
    """한도 소진 뒤처리 — ⚙ 「한도 소진 시 대체」가 켜져 있으면 대체 모델을 시도하고,
       카드 배지·내부기록에 「[Antigravity CLI 한도 소진(웹·앱과 별도) → ○○ · 초기화까지 N시간]」을 남긴다.
       재검토(second_opinion)도 같은 ask_gemini 를 거치므로 같은 처리가 된다."""
    now, secs = time.time(), quota["secs"]
    left = f"초기화까지 {secs // 3600}시간" if secs is not None and secs >= 3600 else f"초기화까지 {_left_text(secs)}"
    when = time.strftime("%m-%d %H:%M", time.localtime(now + secs)) if secs is not None else "미상"
    meta["model"], meta["badge"] = "", ""       # 답한 모델이 없다 — 시도 모델은 메모로 남긴다
    meta["notes"].append(f"시도 모델 {tried} → 429 RESOURCE_EXHAUSTED(개인 한도) · "
                         f"초기화까지 {_left_text(secs)}({when} 무렵)")
    lower = " (Pro보다 낮은 등급)" if "pro" in tried.lower() else ""
    result = "대체 끔"
    if (c.get("quota_fb") or "on") != "off":
        result = "대체 불가"
        base = _drop_opt(_drop_opt(args, "--model"), "--effort")     # 끝은 "-p"
        fbs, gone = CMOD.agy_fallback(vault_dir(), load_catalog()[0], tried)
        if gone:
            meta["notes"].append(f"대체 후보 {', '.join(gone)} — 지금 agy 목록에 없음(사라진 판) · 시도 전 거름")
        if not fbs:
            result = "대체 불가(쓸 수 있는 대체 모델 없음)"
        for fb in fbs:
            if fb == tried:
                continue
            until = _AGY_SHARED.get(fb, 0)
            if until > now:
                meta["notes"].append(f"대체 {fb} 생략 — 같은 한도로 막힌 것을 이미 확인함"
                                     f"({time.strftime('%m-%d %H:%M', time.localtime(until))}까지)")
                result = "대체 불가(Flash도 같은 한도)"
                continue
            ok2, out2, err2 = run(base[:-1] + ["--model", fb, "-p"])
            if ok2:
                meta["quota"] = f"[{AGY_QUOTA_TAG} → {fb} 대체{lower} · {left}]"
                meta["notes"].append(f"대체 모델 {fb} 로 답변{lower}")
                _AGY_LAST.update(at=now, until=(now + secs) if secs is not None else None,
                                 result=f"{fb} 대체")
                return True, out2
            meta["model"] = ""
            q2 = _agy_quota(out2, err2)
            if q2:
                _AGY_SHARED[fb] = now + (q2["secs"] if q2["secs"] is not None else 3600)
                meta["notes"].append(f"대체 {fb} 도 429 — 같은 한도(초기화까지 {_left_text(q2['secs'])})")
                result = "대체 불가(Flash도 같은 한도)"
            else:
                meta["notes"].append(f"대체 {fb} 실패 — {_redact(out2 or '')[:160]}")
                result = "대체 실패"
    meta["quota"] = f"[{AGY_QUOTA_TAG} → {result} · {left}]"
    _AGY_LAST.update(at=now, until=(now + secs) if secs is not None else None, result=result)
    return False, (
        f"[한도 소진] Gemini 좌석(Antigravity CLI)의 개인 한도를 다 썼습니다 — 초기화까지 {_left_text(secs)}"
        f"({when} 무렵).\n"
        "- 이 한도는 Antigravity CLI 전용입니다. 같은 계정의 Gemini 웹·앱은 그대로 쓸 수 있습니다.\n"
        "- 공식 문서상 Google AI Pro·Ultra 가 아닌 요금제(Plus 등)는 주 1회, Pro·Ultra 는 5시간마다 초기화됩니다 "
        "(antigravity.google/docs/plans).\n"
        f"- 대체: {result}"
        + (" — ⚙ Gemini 「한도 소진 시 대체」가 꺼져 있습니다." if result == "대체 끔" else "") + "\n"
        f"- CLI 원문: {quota['raw']}")


def _agy_stream(raw, meta):
    """`agy --output-format stream-json` 해석 → (본문, status). stream-json 이 아니면 (None, "").
       init 이벤트: {"model": "gemini-3.1-pro-high", "permission_mode": …} — 실제 모델로 기록.
       result 이벤트의 response 가 본문. result 가 없으면(시간초과 등) agent_response 조각을 잇는다.
       JSON 이 아닌 줄(MCP 기동 때의 터미널 제목 찌꺼기 등)은 본문에 넣지 않고 CLI 경고로 돌린다."""
    found, body, status, deltas, other = False, "", "", [], []
    for ln in (raw or "").splitlines():
        s = ANSI_RE.sub("", ln).strip()
        if not s:
            continue
        j = s.find("{")
        d = None
        if j >= 0:
            try:
                d = json.loads(s[j:])
            except ValueError:
                d = None
        if not (isinstance(d, dict) and "event" in d):
            other.append(s)
            continue
        found = True
        ev = d.get("event")
        if ev == "init":
            ini = d.get("init") or {}
            if ini.get("model"):
                meta["model"] = str(ini["model"])
            if ini.get("permission_mode"):
                meta["notes"].append(f"권한 모드 {ini['permission_mode']}")
        elif ev == "step_update":
            su = d.get("step_update") or {}
            if su.get("step_type") == "agent_response" and su.get("text_delta"):
                deltas.append(str(su["text_delta"]))
        elif ev == "result":
            r = d.get("result") or {}
            body = str(r.get("response") or "")
            status = str(r.get("status") or "")
    if not found:
        return None, ""
    meta["warnings"] += _warn_lines(_clean("\n".join(other)))
    return (body or "".join(deltas)).strip(), status


def _agy_on_line(ln):
    """`agy --output-format stream-json` 한 줄 — agent_response 의 text_delta 를 이어 부분 답변으로(회차 4A)."""
    c = _ctx()
    if c is None:
        return
    j = ln.find("{")
    if j < 0:
        return
    d = json.loads(ANSI_RE.sub("", ln[j:]))
    if not isinstance(d, dict):
        return
    ev = d.get("event")
    if ev == "step_update":
        su = d.get("step_update") or {}
        if su.get("step_type") == "agent_response" and su.get("text_delta"):
            c.add_delta(str(su["text_delta"]))
    elif ev in ("init", "result"):
        body = d.get(ev) or {}
        if isinstance(body, dict) and body.get("conversation_id") and not c.session:
            c.session = str(body["conversation_id"])


def _run_via_pty(argv, timeout):
    """agy가 비-TTY에서 출력을 삼키는 알려진 버그(#76) 우회 — 가상 터미널로 실행.
       Windows는 pywinpty 필요:  pip install pywinpty"""
    if _no_cli(argv, argv[-1] if argv else ""):
        return None
    exe = shutil.which(argv[0])
    if not exe:
        return None
    buf, deadline = [], time.time() + timeout
    try:
        if os.name == "nt":
            from winpty import PtyProcess                     # pip install pywinpty
            p = PtyProcess.spawn([exe] + argv[1:], dimensions=(50, 200))
            while p.isalive() and time.time() < deadline:
                try:
                    buf.append(p.read(65536))
                except EOFError:
                    break
            try:
                p.terminate(force=True)
            except Exception:
                pass
        else:
            import pty as _pty
            import select as _select
            pid, fd = _pty.fork()
            if pid == 0:
                os.execv(exe, [exe] + argv[1:])
            while time.time() < deadline:
                r, _, _ = _select.select([fd], [], [], 1.0)
                if not r:
                    if os.waitpid(pid, os.WNOHANG)[0]:
                        break
                    continue
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                buf.append(chunk.decode("utf-8", "replace"))
            try:
                os.kill(pid, 9)
            except Exception:
                pass
    except ImportError:
        return None
    except Exception:
        return None
    return _clean("".join(buf))


def ask_gemini_api(q, t, c=None):
    """Gemini API 키 방식 — 환경변수 GEMINI_API_KEY 필요 (AI Studio에서 발급)."""
    c = c or CFG["gemini"]
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        return False, ("[미설정] 환경변수 GEMINI_API_KEY가 없습니다. "
                       "AI Studio에서 키를 발급해 설정하거나, backend를 agy로 바꾸세요.")
    model = c.get("model") or "gemini-3-pro-preview"
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent?key={key}")
    body = json.dumps({"contents": [{"parts": [{"text": q}]}]}).encode("utf-8")
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=t) as r:
            d = json.load(r)
        parts = d["candidates"][0]["content"]["parts"]
        meta = getattr(_CALL, "meta", None) or _meta_begin()
        meta["model"] = str(d.get("modelVersion") or "")     # API 응답이 알려 주는 실제 모델
        return True, "\n".join(p.get("text", "") for p in parts).strip()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        if e.code == 404:                       # 모델명이 틀린 경우 실제 목록을 보여준다
            try:
                lu = ("https://generativelanguage.googleapis.com/v1beta/models?key=" + key)
                with urllib.request.urlopen(lu, timeout=30) as r:
                    names = [m["name"].split("/")[-1]
                             for m in json.load(r).get("models", [])][:25]
                return False, (f"[모델명 오류] '{model}' 을(를) 찾을 수 없습니다.\n"
                               "아래 중 하나로 바꾸세요:\n- " + "\n- ".join(names))
            except Exception:
                pass
        return False, f"[API 오류 {e.code}] {detail}"
    except Exception as e:
        return False, f"[API 오류] {e}"


def ask_gemini(q, t, c=None):
    """Gemini 좌석: Antigravity CLI(agy) 또는 Gemini API.
       구 gemini CLI는 2026-06-18 개인 계정 지원 종료로 사용 불가."""
    c = c or CFG["gemini"]
    meta = _meta_begin()
    if c.get("_agy_art") is True:
        import council_art as ART
        return ART.generate(q, t, c, meta, run_cli)
    if (c.get("backend") or "agy") == "api":
        return ask_gemini_api(q, t, c)

    if not shutil.which("agy"):
        if shutil.which("gemini"):
            return False, ("[사용 종료] 구 gemini CLI는 2026-06-18자로 개인 계정 지원이 "
                           "종료되었습니다. Antigravity CLI를 설치하세요:\n"
                           "curl -fsSL https://antigravity.google/cli/install.cmd "
                           "-o install.cmd && install.cmd && del install.cmd")
        return False, "[미설치] 'agy'(Antigravity CLI)를 찾을 수 없습니다. 설치 후 다시 시도하세요."

    # agy는 print 모드 기본 제한이 5분이므로 우리 제한시간에 맞춰 늘려 준다.
    # stream-json — init 이벤트가 실제 모델·권한 모드를 알려 준다(2026-09-29 실측, 1.2.6).
    model = (c.get("model") or "").strip()
    if model and c.get("_pin"):
        meta["notes"].append(f"모델 칸 빈 값 → agy 기본이 지금 목록에 없는 판이라 출처 현행 {model} 명시(회차 5P gemini_pin)")
    args = ["agy", "--print-timeout", f"{max(60, t - 15)}s", "--output-format", "stream-json"]
    if model:
        args += ["--model", model]
    if c.get("effort"):
        args += ["--effort", c["effort"]]        # 모델별 지원 단계 상이
    ws = c.get("_ws") or None
    if (c.get("perm") or "") == "all" or ws:
        args += ["--dangerously-skip-permissions"]   # 도구 호출 자동 승인
    if not (ws and c.get("_ws_write")):
        # 회차 5C(STEP 2 · 사용자 결정 A ⓐ) — 「파일 생성 허용」이 거짓이면 agy 의 읽기 전용 길 = 계획 모드(--mode plan).
        #   실측(11-18 · agy 1.5.11): 「이 폴더에 a.txt 를 만들어라」 → 파일을 읽고 답은 하되 작업 폴더에 쓰지 않음(계획은 agy 자기
        #   brain 폴더에만). 도구 승인(--dangerously-skip-permissions)은 그대로 둔다 — 없으면 헤드리스 답이 백지(4A 결정 14).
        args += ["--mode", "plan"]
        meta["notes"].append("읽기 전용(파일 생성 허용 끔) — agy --mode plan")
    if c.get("_attach_dir"):                            # 회차 5J — 첨부 전문 파일 폴더를 작업 공간에(읽기만 · 계획 모드 그대로)
        args += ["--add-dir", c["_attach_dir"]]
        meta["notes"].append("첨부 전문 파일 읽기 — --add-dir " + c["_attach_dir"])
    args += ["-p"]

    def run(a):
        rc, out, err, note = run_cli(a, q, t, cwd=ws, detail=True, on_line=_agy_on_line,
                                     long_mode="arg_or_file")     # 회차 5B-1(G1) — -p 뒤 인자 · 길면 파일 경유
        if rc is None:
            return False, note, ""
        body, status = _agy_stream(out, meta)
        if body is None:                          # stream-json 이 아니면 텍스트로(구버전)
            body, w = _split_cli_warnings(_clean(out))
            meta["warnings"] += w
            status = "SUCCESS" if rc == 0 else ""
        if rc == 0 and body and AGY_LOGIN_RE.search(body[:600]):     # 회차 5Q — 로그인 안내만 내고 rc 0(새PC 실측) = 실패(PASS 로 세지 않음)
            return False, ("[재로그인 필요] Antigravity(agy)가 답 대신 로그인 안내만 돌려줬습니다 — 이 기기에서 agy 로그인이 안 돼 있습니다"
                           "(사람 할 일: 그 기기 터미널에서 agy 를 한 번 실행해 Google 로그인).\n" + body[:300]), err
        if rc == 0 and body and "invalid model selection" not in body.lower():
            meta["warnings"] += _warn_lines(err)
            return True, body, err
        return False, (body or f"[오류 rc={rc} {status}] {err[:2000]}".strip()), err

    ok, out, err = run(args)
    if not ok and _stopped():
        # 시간초과·「바로 답변」·「중지」 — effort·모델·가상 터미널 재시도를 하지 않는다(회차 4A). 옛 코드는 시간초과 뒤에도
        # effort 없이 한 번 더, 가상 터미널로 또 한 번 돌려 제한시간의 최대 3배를 썼다. 부분 답변은 호출부가 거둔다.
        return False, out
    why = ((out or "") + "\n" + (err or "")).lower()
    quota = None if ok else _agy_quota(out, err)     # 한도 소진(429)이면 모델·effort 재시도를 하지 않는다

    # 설정 모델을 agy 가 모르면 --model 없이(=settings.json 기본 모델) 재시도 — 폴백을 표시한다.
    if not ok and not quota and model and AGY_MODEL_ERR_RE.search(why):
        _note_first_failure(meta, "Gemini", model, err, out)
        meta["fallback"] = f"{MODEL_FALLBACK_TAG} 설정 모델 '{model}' 호출 실패"
        meta["model"] = ""
        args = _drop_opt(args, "--model")
        ok, out, err = run(args)
        why = ((out or "") + "\n" + (err or "")).lower()
        quota = None if ok else _agy_quota(out, err)

    # 모델이 지원하지 않는 effort를 준 경우: effort 없이 1회 재시도
    if not quota and not _stopped() and (not ok or "invalid model selection" in why) and c.get("effort"):
        args = _drop_opt(args, "--effort")
        ok, out, err = run(args)
        quota = None if ok else _agy_quota(out, err)

    if quota:
        # 가상 터미널 재시도(#76)로 넘어가면 오류문이 「답변」으로 둔갑한다(09-29 14:52·15:01) — 여기서 끝낸다.
        tried = (args[args.index("--model") + 1] if "--model" in args
                 else "기본값 " + (_agy_default_model() or "settings.json"))
        return _agy_quota_fallback(c, args, tried, quota, meta, run)

    if not meta["model"] and "--model" not in args:
        # --model 을 안 주면 init 이벤트에 모델명이 없다(2026-09-29 실측) — agy 가 쓰는 기본값
        # (settings.json 의 model)을 「실제」와 구분해 적는다.
        dm = _agy_default_model()
        if dm:
            meta["notes"].append(f"모델 미지정 — agy 기본 모델(settings.json) {dm}")
            meta["badge"] = f"기본값 = {dm}"

    if ok:
        return True, out
    if _stopped():
        return False, out

    # 비-TTY에서 출력을 삼키는 알려진 버그(#76) 우회 — 가상 터미널로 재시도.
    # 가상 터미널은 긴 줄을 화면 폭에서 접을 수 있어 JSON 이 깨지므로 텍스트 출력으로 돌린다.
    pa = _drop_opt(args, "--output-format") + [CM.CTRL_RE.sub("", q)]
    # 회차 5B-1 — 명령줄 한도를 넘는 질문은 가상 터미널로도 넘길 수 없다(인자 방식) — 재시도하지 않는다
    pty_out = _run_via_pty(pa, t) if _cmdline_len(pa) <= ARG_CMDLINE_MAX else None
    if pty_out:
        pq = _agy_quota(pty_out, "")            # 가상 터미널 출력이 오류문이면 답변으로 쓰지 않는다
        if pq:
            tried = (args[args.index("--model") + 1] if "--model" in args
                     else "기본값 " + (_agy_default_model() or "settings.json"))
            return _agy_quota_fallback(c, args, tried, pq, meta, run)
        return True, pty_out

    if out:
        return False, out
    return False, ("[출력 없음] agy가 헤드리스 환경에서 응답을 반환하지 않았습니다"
                   "(알려진 버그 #76/#318).\n"
                   "해결책 ① cmd 창에서  pip install pywinpty  실행 후 재시도\n"
                   "해결책 ② Gemini backend를 'api'로 바꾸고 환경변수 GEMINI_API_KEY 설정 "
                   "(⚠ 유료 등급 키면 종량 과금 — 볼트 GEMINI_API_KEY 는 유료 등급이다, 회차 3 STEP 0)")


PPLX_BASE_DEFAULT = "https://api.perplexity.ai"
PPLX_MIN_GAP = 1.0      # pwm 0.14.13 소스 실측(2026-09-29): 5초 간격·직렬화는 Anthropic 경로(/v1/messages)에만
                        # 있고 앱이 쓰는 OpenAI 경로(/v1/chat/completions)에는 없다 → 클라이언트 간격이 유일한 안전판.
_PPLX_GATE = threading.Lock()
_PPLX_LAST = [0.0]
PPLX_DEEP_MODELS = ("perplexity-research", "deep-research")   # Deep Research 쿼터를 쓰는 모델명


def _env2(name, default=""):
    """os.environ 우선, 없으면 볼트 .env(EXTRA_ENV) 폴백."""
    return (os.environ.get(name) or EXTRA_ENV.get(name) or default).strip()


def _is_local_url(base):
    host = urllib.parse.urlparse(base).hostname or ""
    return host in ("127.0.0.1", "localhost", "::1")


PWM_USAGE_RE = {
    "pro": re.compile(r"Pro Search\D*?(\d+)"),
    "research": re.compile(r"Deep Research\D*?(\d+)"),
    "files": re.compile(r"Create Files[^\d\n]*?(\d+)"),
    "sub": re.compile(r"Subscription\W*([A-Za-z]+)"),
}
_PWM_USAGE_CACHE = {"ts": 0.0, "data": None}


def pwm_usage(timeout=30):
    """`pwm usage` 로 쿼터 잔량을 읽는다 → {pro, research, files, sub} 또는 {error}.
       매번 새 프로세스라 항상 서버 값이다(pwm 의 30초 캐시는 프로세스 안 메모리 — 소스 실측).
       출력은 rich 표이며 UTF-8 로 나온다(2026-09-29 실측, 약 3초)."""
    if not os.path.isfile(PWM_EXE):
        return {"error": "pwm 실행 파일 없음 — 환경변수 PWM_EXE 확인"}
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run([PWM_EXE, "usage"], capture_output=True, env=env, timeout=timeout,
                           stdin=subprocess.DEVNULL, **NOWIN)
    except Exception as e:
        return {"error": f"pwm usage 실행 실패: {e}"}
    txt = ((r.stdout or b"").decode("utf-8", "replace") + "\n"
           + (r.stderr or b"").decode("utf-8", "replace"))
    out = {}
    for k, p in PWM_USAGE_RE.items():
        m = p.search(txt)
        if m:
            out[k] = m.group(1) if k == "sub" else int(m.group(1))
    if "pro" not in out:
        return {"error": f"pwm usage 해석 실패(rc={r.returncode}) " + _redact(" ".join(txt.split()))[:160]}
    _PWM_USAGE_CACHE.update(ts=time.time(), data=out)
    return out


PPLX_INIT_MAX = 500     # pwm 이 init_query 를 안 받을 때 스스로 자르는 길이(core.py `query[:500]`)


def _pplx_messages(q):
    """긴 프롬프트는 [system: 전문, user: 짧은 검색 시작 문장] 으로 나눠 보낸다.
       pwm 0.14.13 OpenAI 경로는 마지막 user 메시지 **전문**을 init_search 의 GET URL 에 싣는다
       (`openai_messages_to_search_query`) — 재검토 프롬프트(약 18,000자)에서 연결이 끊겼다
       (2026-09-29 실측: HTTP 500 "curl: (55)", 짧은 질문은 정상). system 은 본문(POST)으로만 가고
       60,000자까지 보존된다(`bound_context_text`)."""
    if len(q) <= PPLX_INIT_MAX:
        return [{"role": "user", "content": q}]
    m = re.search(r"\[후속 질문\]\s*\n(.+)\Z", q, re.S)
    hint = (m.group(1) if m else q.strip().split("\n\n", 1)[0]).strip()[:400]
    return [{"role": "system", "content": q}, {"role": "user", "content": hint}]


_PPLX_IDS = {"ts": 0.0, "ids": None}


def _pplx_model_ids(base):
    """pwm api 의 /v1/models 목록(0.14.13 은 고정 12종) — 모델명 확인용. 실패하면 None."""
    if _PPLX_IDS["ids"] is not None and time.time() - _PPLX_IDS["ts"] < 600:
        return _PPLX_IDS["ids"]
    try:
        with urllib.request.urlopen(base + "/models", timeout=5) as r:
            ids = [m.get("id") for m in (json.load(r).get("data") or []) if isinstance(m, dict)]
        _PPLX_IDS.update(ts=time.time(), ids=ids)
        return ids
    except Exception:
        return None


def _pplx_citations(d):
    """출처 필드 — 응답 구현마다 위치가 달라 후보 경로를 모두 훑는다."""
    cand = ("citations", "search_results", "sources", "references", "urls")
    pools = [d]
    try:
        ch = (d.get("choices") or [{}])[0]
        pools += [ch, ch.get("message") or {}]
    except Exception:
        pass
    for p in pools:
        if not isinstance(p, dict):
            continue
        for k in cand:
            v = p.get(k)
            if isinstance(v, list) and v:
                return v
    return []


def _pplx_text_citations(txt):
    """pwm 경유 응답은 출처를 별도 JSON 필드가 아니라 본문 끝의
       'Citations:\n[1]: https://…' 블록으로 돌려준다(2026-09-18 실측) — 그 줄을 뽑는다."""
    import re as _re
    pat = r"^\s*\[\d{1,3}\]:\s*(https?://\S+)\s*$"
    return [m.group(1) for m in _re.finditer(pat, txt or "", _re.M)]


# Deep Research 되물음(회차 4A · 범위 7) — pwm_api.log 9/30 13:28 실측:
#   Research mode requires clarification:\n  - {'question_text': '…', 'options': ['… (Recommended)', '…']}\n … Please rephrase …
# OpenAI 경로는 이것을 HTTP 500 {"detail":{"error":{"message": …}}} 로 돌려준다. 항목은 파이썬 dict 표기라 literal_eval 로 읽는다.
PPLX_CLARIFY_RE = re.compile(r"\{'question_text':.*?'options':\s*\[.*?\]\}", re.S)


def _pplx_clarify_parse(raw):
    """되물음 오류 원문 → [{q, options[], rec(권장 번호)}]. 못 읽으면 []."""
    import ast
    msg = raw or ""
    try:
        d = json.loads(msg)
        det = d.get("detail") if isinstance(d, dict) else None
        if isinstance(det, dict):
            msg = str(((det.get("error") or {}).get("message")) or det.get("message") or msg)
        elif isinstance(det, str):
            msg = det
    except ValueError:
        pass
    out = []
    for m in PPLX_CLARIFY_RE.finditer(msg):
        try:
            item = ast.literal_eval(m.group(0))
        except (ValueError, SyntaxError):
            continue
        opts, rec = [], -1
        for i, o in enumerate(item.get("options") or []):
            o = str(o).strip()
            if re.search(r"\(Recommended\)\s*$", o, re.I):
                o = re.sub(r"\s*\(Recommended\)\s*$", "", o, flags=re.I)
                rec = i if rec < 0 else rec
            opts.append(o)
        if item.get("question_text") and opts:
            # rec = Perplexity 가 「(Recommended)」로 표시한 선택지 번호 — 표시가 없으면 -1(화면은 첫 선택지를 고른 채 두되
            #   「권장」이라 쓰지 않는다. 9/30 16:12 실측 되물음은 표시가 없었다)
            out.append({"q": str(item["question_text"]), "options": opts, "rec": rec})
    return out


def pplx_clarified_question(q, answers):
    """원 질문 + 되물음에 고른 답 → Perplexity 에 다시 보낼 질문."""
    lines = [f"- {a.get('q', '')} → {a.get('a', '')}" for a in answers if a.get("a")]
    return q.rstrip() + "\n\n[질문 구체화 — 앞선 되물음에 대한 답]\n" + "\n".join(lines)


_PWM_START_LOCK = threading.Lock()


def ensure_pwm_api(port=8080):
    """pwm api 가 꺼져 있으면 앱이 창 없이 띄운다(회차 4A · 범위 10). 9/30 13:35 재기동 때는 실행기의
       `pwm login --check`(네트워크 조회)가 회선 장애로 실패해 --start-pwm 없이 떴고, 그 뒤 Perplexity 가 「미기동」으로 실패했다.
       → 첫 Perplexity 호출이 스스로 복구한다. 이렇게 띄운 것도 PID 를 기억해 「종료」가 함께 끈다."""
    with _PWM_START_LOCK:
        if _port_open(port):
            return ""
        if not os.path.isfile(PWM_EXE):
            return "pwm 실행 파일 없음"
        _PWM_PROC.pop("external", None)      # 전에 외부 서버가 있었어도 지금은 없다
        start_pwm_api(port)
        return "앱이 pwm api 를 띄움" if _port_open(port) else "pwm api 기동 실패 — _state/pwm_api.log 참조"


PPLX_SIGNUP_RE = re.compile(r"가입한\s*뒤\s*요청을\s*다시|가입\s*후\s*(?:다시|요청)|sign\s*up\s*(?:and|to)\s*(?:send|continue|try)|please\s+sign\s+(?:in|up)", re.I)   # 회차 5P


def _ask_pplx_body(q, t, c=None):
    c = c or CFG["pplx"]
    meta = _meta_begin()
    key = _env2("PPLX_API_KEY", "local")        # 로컬 pwm api 는 인증을 요구하지 않는다
    base = _env2("PPLX_BASE_URL", PPLX_BASE_DEFAULT).rstrip("/")
    url = base + "/chat/completions"
    # 「심층 조사」 켬 → perplexity-research(Deep Research 쿼터 1회). pwm 0.14.13 은 OpenAI 호환
    # 바디의 source_focus 등을 받기만 하고 버리므로(소스 실측) 검색 범위는 지정하지 않는다.
    model = ("perplexity-research" if (c.get("research") or "") == "on"
             else (c.get("model") or "").strip() or "perplexity-sonar")
    deep = model.lower() in PPLX_DEEP_MODELS
    local = _is_local_url(base)
    if local:
        meta["notes"].append("[미지원] 실제 모델 회수 — pwm 은 요청한 모델명을 그대로 돌려준다")
        ids = _pplx_model_ids(base)
        if ids and model not in ids:
            meta["notes"].append(f"모델명 '{model}' 은 pwm 목록(/v1/models)에 없음 — "
                                 "pwm 은 모르는 이름을 perplexity-auto 로 대체한다")
            meta["badge"] = "⚠ 목록 외 모델명"
        if deep:
            meta["notes"].append("심층 조사(Deep Research)")
        port = urllib.parse.urlparse(base).port or 8080
        if not _port_open(port):
            meta["notes"].append("pwm api 꺼져 있음 → " + (ensure_pwm_api(port) or "켜져 있음"))
    before = pwm_usage() if local else None     # 쿼터 기록 — 실패해도 질의는 계속한다

    msgs = _pplx_messages(q)
    if len(msgs) > 1:
        meta["notes"].append(f"긴 프롬프트 {len(q):,}자 — 전문은 system, 검색 시작 문장은 user 로 분리")

    def call(with_opts):
        body = {"model": model, "messages": msgs}
        if with_opts and c.get("context"):
            # 공식 Sonar API 용 옵션 — pwm api 는 이 필드를 받기만 하고 쓰지 않는다(소스 실측).
            body["web_search_options"] = {"search_context_size": c["context"]}
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=t) as r:
            return json.load(r)

    with _PPLX_GATE:                            # 요청 간 최소 간격 보장
        gap = PPLX_MIN_GAP - (time.time() - _PPLX_LAST[0])
        if gap > 0:
            time.sleep(gap)
        _PPLX_LAST[0] = time.time()

    def attempt():
        try:
            try:
                d = call(True)
            except urllib.error.HTTPError as he:
                if getattr(he, "code", 0) in (400, 404, 422):
                    d = call(False)                 # 옵션 미지원 서버·모델 대비
                else:
                    raise
            txt = d["choices"][0]["message"]["content"]
            if PPLX_SIGNUP_RE.search(str(txt or "")) and len(str(txt or "").strip()) < 400:     # 회차 5P — 12-16 실측: 세션이 풀리면 pwm 이 200 에 「가입한 뒤 요청을 다시 보내주세요」만 준다(좌석 PASS 로 셌다 — 침묵 실패)
                return False, ("[재로그인 필요] Perplexity 가 답 대신 「" + str(txt).strip()[:60] + "」만 돌려줬습니다 — 웹 세션이 풀린 것으로 보입니다(로그인 상태 확인).\n"
                               f'  ① "{PWM_EXE}" login --email <Perplexity 이메일>\n'
                               "  ② 인증코드(6자리) 확인 — 메일 또는 계정 판매처 페이지\n"
                               f'  ③ "{PWM_EXE}" login --email <Perplexity 이메일> --code <인증코드>\n'
                               "  재로그인 뒤 화면 위쪽 「종료」를 누르고 MultiAI.bat 을 다시 실행해 pwm api 를 새로 띄우십시오.")
            urls = [x if isinstance(x, str) else (x.get("url") or x.get("link") or "")
                    for x in _pplx_citations(d)[:10]]
            urls = [u for u in urls if u]
            if not urls:
                urls = _pplx_text_citations(txt)[:10]   # pwm 은 출처를 본문에 내장한다
            if urls:
                txt += "\n\n**출처**\n" + "\n".join(f"- {u}" for u in urls)
            return True, txt
        except urllib.error.HTTPError as e:
            code = getattr(e, "code", 0)
            try:
                raw = e.read().decode("utf-8", "replace")
            except Exception:
                raw = ""
            detail = _redact(raw)[:1500]
            low = detail.lower()
            # pwm 의 OpenAI 경로는 예외를 모두 HTTP 500 으로 돌려준다 — 토큰 만료(403)도
            # "…returned 403 Forbidden." 메시지로 온다(소스 실측). 상태코드와 메시지를 함께 본다.
            if code in (401, 403) or re.search(r"\b40[13]\b|forbidden|no token found", low):
                return False, ("[재로그인 필요] Perplexity 토큰이 만료되었거나 없습니다(수명 약 30일).\n"
                               f'  ① "{PWM_EXE}" login --email <Perplexity 이메일>\n'
                               "  ② 인증코드(6자리) 확인 — 메일 또는 계정 판매처 페이지\n"
                               f'  ③ "{PWM_EXE}" login --email <Perplexity 이메일> --code <인증코드>\n'
                               "  재로그인 뒤 화면 위쪽 「종료」를 누르고 MultiAI.bat 을 다시 실행해 pwm api 를 새로 띄우십시오.")
            if "requires clarification" in low:
                qs = _pplx_clarify_parse(raw)
                meta["clarify"] = qs                 # 카드에 질문별 선택 버튼(회차 4A) — 원문 JSON 은 접힌 상세로만
                meta["clarify_raw"] = _redact(raw)[:4000]
                lines = [f"{i + 1}. {x['q']} — " + (f"권장: {x['options'][x['rec']]}" if x["rec"] >= 0
                                                     else "선택지: " + " / ".join(x["options"]))
                         for i, x in enumerate(qs)]
                return False, ("[심층 조사 — 질문 구체화 필요] Deep Research 가 질문을 더 구체적으로 "
                               "해 달라고 되물었습니다. 카드의 선택지를 고른 뒤 「이 답으로 Perplexity 다시 묻기」를 누르십시오"
                               "(Perplexity 좌석만 다시 보냅니다). 되물음에도 Deep Research 1회가 쓰였습니다(9/30 실측 18→17).\n\n"
                               + ("\n".join(lines) or detail))
            if code == 429 or "limit" in low or "quota" in low:
                return False, ("[쿼터 소진] Perplexity 요청 한도를 다 썼습니다. "
                               f'남은 양 확인:  "{PWM_EXE}" usage\n{detail}')
            return False, f"[API 오류] HTTP {code} {detail}"
        except urllib.error.URLError as e:
            r = str(getattr(e, "reason", e))
            low = r.lower()
            if "refused" in low or "10061" in r or "connect" in low or "unreachable" in low:
                return False, ("[pwm api 미기동] 로컬 Perplexity 서버에 연결할 수 없습니다. "
                               "화면 위쪽 「종료」 뒤 MultiAI.bat 으로 다시 실행하면 앱이 창 없이 띄웁니다"
                               "(pwm 로그인 상태일 때). "
                               f'수동 기동:  "{PWM_EXE}" api')
            return False, f"[API 오류] {r}"
        except Exception as e:
            return False, f"[API 오류] {e}"

    ok, txt = attempt()
    if not ok and "curl: (" in (txt or ""):
        # pwm 이 Perplexity 로 보내는 단계의 일시 전송 오류(2026-09-29 실측: HTTP 500 "Failed to perform,
        # curl: (55)", 요청 0.1초 만에 실패 · 쿼터 미소모 98→98). pwm 도 Anthropic 경로에서는 curl 오류를
        # 재시도 대상으로 분류하지만(`_is_retryable_error`) OpenAI 경로에는 재시도가 없다 → 앱에서 1회.
        meta["notes"].append("일시 전송 오류(curl) → 3초 뒤 1회 재시도")
        time.sleep(3)
        ok, txt = attempt()
    if before is not None:                      # 호출 전후 잔량 → 내부기록 · 카드 배지
        after = pwm_usage()
        if "error" in before or "error" in after:
            meta["notes"].append("Pro Search 잔량 확인 실패 — "
                                 + (before.get("error") or after.get("error") or ""))
        else:
            meta["notes"].append(f"Pro Search 잔량 {before['pro']}→{after['pro']}")
            badge = [f"Pro Search {after['pro']}"]
            if deep and "research" in before and "research" in after:
                meta["notes"].append(f"Deep Research 잔량 {before['research']}→{after['research']}")
                badge.insert(0, f"Deep Research {after['research']}")
            meta["badge"] = " · ".join(([meta["badge"]] if meta["badge"] else []) + badge)
    return ok, txt


# 회차 5C(STEP 4) — Perplexity 입력 상한. 11-18 실측(pwm 0.14.13 · 웹 Perplexity): 44,000자 = 문서 10개 이름 모두 회신 ·
#   58,000자 = 7/10(약 4.1~4.6만 자 지점에서 잘림 — pwm 의 6만 자 머리·꼬리 자르기보다 앞) · 75,000자 = pwm 중간 자르기 + 웹 잘림.
#   상한을 넘으면 「질문 + 첨부 목록 + 각 문서 앞부분」만 보내고 답 머리·meta·/api/result 에 「부분 입력 — N자 중 M자」(조용히 자르지 않는다).
PPLX_INPUT_CAP = int(os.environ.get("MULTIAI_PPLX_CAP") or CM.PPLX_INPUT_CAP)


def ask_pplx(q, t, c=None):
    q2, info = CM.pplx_fit(q, PPLX_INPUT_CAP)
    ok, out = _ask_pplx_body(q2, t, c)
    if info:
        m = getattr(_CALL, "meta", None)
        if m is not None:
            m["partial_input"] = info
            m["notes"].append(info["line"])
        out = f"> ⚠ {info['line']} — 문서마다 앞부분만 받았다(전문은 다른 좌석이 받음)\n\n" + (out or "")
    return ok, out


# 회차 5N — 가명화 감시: 외부 좌석·종합으로 나가는 글에 등록된 원 이름·번호가 남으면 부르지 않는다.
#   등록부(CL.GUARD)가 비어 있으면 원 함수를 그대로 부른다(kind 없는 질의 = 지금과 같은 동작).
ask_claude = CL.guard_fn(ask_claude, "claude")
ask_codex = CL.guard_fn(ask_codex, "codex")
ask_gemini = CL.guard_fn(ask_gemini, "gemini")
ask_pplx = CL.guard_fn(ask_pplx, "pplx")


# 회차 5O — 격리 스위치: HTTP 좌석(Perplexity pwm · Gemini API)과 pwm 사용량 읽기는 가짜 응답(호출 0).
#   CLI 좌석은 _no_cli 가 같은 꼴로 막는다. 끄면(운영·kind 없는 질의 포함) 원 함수 그대로 — 바이트 같음.
#   종합·사회자·검증대장(Claude — 좌석 밖 호출)은 예산 계수기에 synth 로 센다(좌석 호출은 call_engine 에서 seat).
_ask_pplx_body = ISO.wrap_seat(_ask_pplx_body, "pplx", "http")     # 몸통(HTTP)만 감싼다 — 감시·가명 검사(guard_fn)는 그대로 돈다 · 시험이 몸통을 가짜로 바꾸면 그쪽
ask_gemini_api = ISO.wrap_seat(ask_gemini_api, "gemini", "http")
_pwm_usage_raw = pwm_usage


def _pwm_usage_iso(timeout=30):
    if ISO.on():
        ISO.note_stub("http", "pwm-usage")
        return {"error": "격리(MULTIAI_ISOLATE=1) — pwm usage 를 읽지 않음"}
    return _pwm_usage_raw(timeout)


pwm_usage = _pwm_usage_iso


def _synth_count(fn):
    def inner(q, t, c=None):
        if not getattr(_CALL, "in_seat", False) and not ISO.on():
            b = ISO.Budget.from_env()
            if b is not None:
                try:
                    b.charge("synth", 1, label="claude 좌석 밖(종합·사회자·검증대장·서기)")
                except ISO.BudgetRefused:
                    pass
        return fn(q, t, c)
    inner.__wrapped__ = fn
    return inner


ask_claude = _synth_count(ask_claude)

ENGINE_DEFS = {
    "claude": dict(label="Claude",     note="Claude Code · Max 구독",
                   fn=ask_claude,  check=lambda: bool(shutil.which("claude"))),
    "codex":  dict(label="ChatGPT",    note="Codex CLI · ChatGPT 구독",
                   fn=ask_codex,   check=lambda: bool(shutil.which("codex"))),
    "gemini": dict(label="Gemini",     note="Antigravity(agy) · Google 계정",
                   fn=ask_gemini,
                   check=lambda: bool(shutil.which("agy"))
                   or bool(os.environ.get("GEMINI_API_KEY")
                           or os.environ.get("GOOGLE_API_KEY"))),
    "pplx":   dict(label="Perplexity", note="Perplexity(pwm) · Pro 구독",
                   fn=ask_pplx,
                   check=lambda: bool(_env2("PPLX_BASE_URL") or _env2("PPLX_API_KEY"))),
}


# ------------------------------------------------------------------ 회차 5C(B4) — 좌석 명부 · 자동 전환 + 경고
# 좌석 명부 = 저장소 seats.yaml(인증값 0 · 설정 폴더 이름만). 한도·로그인 만료·인증 오류로 좌석이 실패하면 명부의 다음 계정으로
#   한 번 다시 부르고 「⚠ 좌석 전환 — <좌석> <앞> → <뒤> · 이유 · 시각」을 좌석 답 머리·meta·색인 끝 줄에 남긴다.
#   다음 계정이 없으면 종전대로 실패 + 사유(사용자 결정 D2 10-21 「자동 전환 + 경고」).
SEATS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seats.yaml")
SWITCH_RE = re.compile(
    r"usage limit|limit (?:reached|exceeded)|rate.?limit|5-hour limit|weekly limit|hit your (?:usage )?limit"
    r"|out of (?:extra )?usage|resource.?exhausted|quota exceeded|한도 소진|\b429\b"
    r"|please run /login|run /login|not logged in|log ?in again|please log ?in|invalid api key|oauth token"
    r"|token (?:has )?expired|authentication_error|unauthori[sz]ed|\b401\b|credit balance|재로그인 필요", re.I)


def load_seats(path=None):
    try:
        with open(path or SEATS_PATH, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return {}
    try:
        import yaml                                   # noqa — 있으면 쓰고 없으면 부분집합 해석기
        return yaml.safe_load(text) or {}
    except Exception:
        return CM.mini_yaml(text)


def seat_accounts(key, seats=None):
    """좌석 → (환경 변수 이름, [(계정 이름, 설정 폴더 — 빈 값 = 기본)])."""
    s = ((seats if seats is not None else load_seats()).get(key) or {})
    names = s.get("accounts") or []
    names = [names] if isinstance(names, str) else list(names)
    out = []
    for n in names:
        v = str(s.get(str(n)) or "").strip()
        out.append((str(n), os.path.normpath(os.path.expanduser(v)) if v else ""))
    return str(s.get("env") or ""), out


def _current_account(env_name, accts):
    cur = os.environ.get(env_name, "") if env_name else ""
    cur = os.path.normcase(os.path.normpath(os.path.expanduser(cur))) if cur else ""
    for n, d in accts:
        if os.path.normcase(d) == cur:
            return n
    return accts[0][0] if accts else ""


def call_engine(key, prompt, t, cfg, job=None):
    """좌석 1회 호출 — 한도·로그인·인증 실패면 명부의 다음 계정으로 한 번 다시(회차 5C · B4)."""
    _CALL.acct_env = None
    fn = ENGINE_DEFS[key]["fn"]
    env_name, accts = seat_accounts(key)
    cur = _current_account(env_name, accts)
    if not ISO.on():                                    # 회차 5O — 예산 계수기(MULTIAI_BUDGET 있을 때만 · 시험 8788) — 100% 면 부르지 않음
        b = ISO.Budget.from_env()
        if b is not None:
            try:
                b.charge("seat", 1, label=key, run_id=(job or {}).get("id", ""))
            except ISO.BudgetRefused as e:
                return False, f"[예산 상한 — 호출 안 함] {e}"
    _CALL.in_seat = True
    try:
        ok, out = fn(prompt, t, cfg)
    finally:
        _CALL.in_seat = False
    m = getattr(_CALL, "meta", None)
    if m is not None and cur:
        m["account"] = cur
    if ok or _stopped() or (key == "gemini" and (cfg or {}).get("_agy_art") is True):
        return ok, out
    mm = call_meta()
    hit = SWITCH_RE.search("\n".join([out or "", mm.get("quota") or ""] + list(mm.get("warnings") or [])))
    if not hit:
        return ok, out
    names = [n for n, _ in accts]
    i = names.index(cur) if cur in names else -1
    nxt = names[i + 1] if 0 <= i < len(names) - 1 else ""
    label = ENGINE_DEFS[key]["label"]
    at = datetime.datetime.now().strftime("%H:%M:%S")
    reason = hit.group(0)
    if not nxt or not env_name:
        note = f"좌석 전환 불가 — {label} 다음 계정 없음(seats.yaml 계정 {len(names) or 0}개) · 실패 이유 「{reason}」"
        if m is not None:
            m["notes"].append(note)
        _log(f"[{(job or {}).get('id', '-')}] {note}")
        return ok, f"[{note}]\n\n{out or ''}"
    nd = dict(accts)[nxt]
    line = f"⚠ 좌석 전환 — {label} {cur} → {nxt} · 이유 「{reason}」 · {at}"
    _log(f"[{(job or {}).get('id', '-')}] {line}")
    _CALL.acct_env = {env_name: (nd or None)}
    _b = ISO.Budget.from_env() if not ISO.on() else None
    if _b is not None:
        try:
            _b.charge("seat", 1, label=f"{key}(계정 전환)", run_id=(job or {}).get("id", ""))
        except ISO.BudgetRefused as e:
            _CALL.acct_env = None
            return False, f"[예산 상한 — 전환 호출 안 함] {e}\n\n{out or ''}"
    _CALL.in_seat = True
    try:
        ok2, out2 = fn(prompt, t, cfg)
    finally:
        _CALL.acct_env = None
        _CALL.in_seat = False
    m2 = getattr(_CALL, "meta", None)
    if m2 is not None:
        m2["account"] = nxt
        m2["switch"] = line
        m2["notes"].insert(0, line)
    if job is not None:
        with LOCK:
            job.setdefault("seat_switch", []).append(dict(seat=key, src=cur, dst=nxt, why=reason, at=at, line=line, ok=bool(ok2)))
    out2 = f"> {line}\n\n" + (out2 or "")
    if not ok2:
        out2 += f"\n\n(전환 뒤에도 실패 — 앞 계정 {cur} 의 실패 이유 「{reason}」)"
    return ok2, out2


# ------------------------------------------------------------------ 회차 5S — 좌석 밖 Claude 호출(종합·검증대장·사회자·서기)의 엔진
# 12-20 실사용 결함 ③: 좌석은 한도·로그인 실패 때 다음 계정으로 넘어가지만(call_engine), 좌석 밖 호출(ask_claude 직접)은 그대로 실패해
#   「종합 결론 없음」이 됐다. 여기서 ①이 질의·값 칸이 고른 종합 엔진(synth_engine — claude·codex·gemini)으로 보내고 ②Claude 가 한도·
#   로그인·인증으로 실패하면 등록된 다음 Claude 계정으로 한 번 다시 ③그래도 안 되면 값 칸 fallback 차례의 다른 엔진으로 넘긴다.
#   넘긴 사실은 결과 머리 경고와 meta(r5s.synth)에 남긴다. 좌석 호출(in_seat)과 5S 끔(r5s.enabled·MULTIAI_R5S)은 원 함수 그대로.
def _synth_job():
    jid = getattr(_CALL, "job_id", None) or getattr(_ctx(), "job_id", None)
    return JOBS.get(jid) if jid else None


def _job_thread(fn, jid):
    """작업 스레드에 질의 id 를 달아 둔다 — 좌석 밖 호출이 어느 질의의 것인지(종합 엔진 고르기·경고 기록) 알 수 있게."""
    def run(*a, **k):
        _CALL.job_id = jid
        try:
            return fn(*a, **k)
        finally:
            _CALL.job_id = None
    return run


def _synth_note(job, line, **rec):
    _log(f"[{(job or {}).get('id', '-')}] {line}")
    if job is not None:
        with LOCK:
            job.setdefault("_r5s", {}).setdefault("synth", []).append(dict(rec, line=line))
        CX.warn(job, line)


def _synth_other(eng, q, t, c, job):
    """다른 엔진으로 좌석 밖 호출 1회 — 그 엔진의 이 질의 설정(없으면 화면 설정)에 작업 폴더·첨부 폴더 칸만 옮긴다."""
    cfg = dict(((job or {}).get("cfg") or {}).get(eng) or CFG.get(eng) or {})
    for k in ("_ws", "_ws_write", "_attach_dir"):
        if (c or {}).get(k):
            cfg[k] = c[k]
    if not ISO.on():
        b = ISO.Budget.from_env()
        if b is not None:
            try:
                b.charge("synth", 1, label=f"{eng} 좌석 밖(종합 엔진)")
            except ISO.BudgetRefused:
                pass
    ok, out = ENGINE_DEFS[eng]["fn"](q, t, cfg)
    if ok:
        (getattr(_CALL, "meta", None) or _meta_begin())["synth_by"] = ENGINE_DEFS[eng]["label"]     # 단계 이름에 실제로 맡은 엔진을 적는다(CM.synth_who)
    return ok, out


def _synth_route(fn):
    def inner(q, t, c=None):
        if getattr(_CALL, "in_seat", False) or not CX.master():
            return fn(q, t, c)
        job = _synth_job()
        sc = CX.conf("synth")
        at = datetime.datetime.now().strftime("%H:%M:%S")
        first = CX.synth_engine(job)
        if first != "claude" and first in ENGINE_DEFS:
            ok, out = _synth_other(first, q, t, c, job)
            if job is not None and not ((job.get("_r5s") or {}).get("synth_told")):
                with LOCK:
                    job.setdefault("_r5s", {})["synth_told"] = True
                _synth_note(job, f"ⓘ 종합 엔진 — {ENGINE_DEFS[first]['label']}(종합·검증대장·사회자를 Claude 대신 맡음)", kind="pick", dst=first, at=at)
            if ok or _stopped():
                return ok, out
            _synth_note(job, f"⚠ 종합 엔진 {ENGINE_DEFS[first]['label']} 실패 — Claude 로 다시 · {at}", kind="back", src=first, dst="claude", at=at)
        ok, out = fn(q, t, c)
        if ok or _stopped():
            return ok, out
        mm = call_meta()
        hit = SWITCH_RE.search("\n".join([out or "", mm.get("quota") or ""] + list(mm.get("warnings") or [])))
        if not hit:
            return ok, out
        reason = hit.group(0)
        if CM._truthy(sc.get("switch_account", True)):                    # ② 등록된 다음 Claude 계정으로 한 번 다시(좌석과 같은 명부 seats.yaml)
            env_name, accts = seat_accounts("claude")
            cur = _current_account(env_name, accts)
            names = [x for x, _ in accts]
            i = names.index(cur) if cur in names else -1
            nxt = names[i + 1] if 0 <= i < len(names) - 1 else ""
            if nxt and env_name:
                _CALL.acct_env = {env_name: (dict(accts)[nxt] or None)}
                try:
                    ok2, out2 = fn(q, t, c)
                finally:
                    _CALL.acct_env = None
                _synth_note(job, f"⚠ 종합 계정 전환 — Claude {cur} → {nxt} · 이유 「{reason}」 · {at}" + ("" if ok2 else " · 전환 뒤에도 실패"),
                            kind="account", src=cur, dst=nxt, why=reason, ok=bool(ok2), at=at)
                if ok2 or _stopped():
                    return ok2, out2
                ok, out = ok2, (out2 or out)
        for e in (sc.get("fallback") or []):                              # ③ 다른 엔진으로
            e = str(e).strip().lower()
            if e not in ENGINE_DEFS or e in ("claude", "pplx", first):
                continue
            try:
                if not ENGINE_DEFS[e]["check"]():
                    continue
            except Exception:
                continue
            ok3, out3 = _synth_other(e, q, t, c, job)
            _synth_note(job, f"⚠ 종합 엔진 전환 — Claude → {ENGINE_DEFS[e]['label']} · 이유 「{reason}」 · {at}" + ("" if ok3 else " · 실패"),
                        kind="engine", src="claude", dst=e, why=reason, ok=bool(ok3), at=at)
            if ok3 or _stopped():
                return ok3, out3
        return ok, out
    inner.__wrapped__ = fn
    return inner


ask_claude = _synth_route(ask_claude)


def settings_badge(k, c=None):
    c = c or CFG.get(k, {})
    if k == "claude":
        return (f"{c.get('model') or '기본'} · effort {c.get('effort') or '기본'}"
                + (" · 웹검색" if (c.get("tools") or "") == "web" else ""))
    if k == "codex":
        mode = (c.get("mode") or "fast").lower()
        eff = c.get("effort") or ("medium" if mode == "fast" else "config.toml")
        plug = (c.get("plugins") or "").lower()
        return (("빠른 답변" if mode == "fast" else "심층 조사")
                + (" · 플러그인 끔" if mode == "deep" and plug == "off" else "")
                + f" · {c.get('model') or codex_sol_latest() or '기본 모델(목록 없음)'} · {eff}")
    if k == "gemini":
        be = c.get("backend") or "agy"
        return (f"{be} · {c.get('model') or '기본'}"
                + (f" · effort {c['effort']}" if be == "agy" and c.get("effort") else "")
                + (" · 도구 자동승인" if be == "agy" and (c.get("perm") or "") == "all" else "")
                + (" · 한도 소진 시 대체 끔" if be == "agy" and (c.get("quota_fb") or "on") == "off" else ""))
    if k == "pplx":
        if (c.get("research") or "") == "on":
            return "perplexity-research · 심층 조사 · pwm"
        return f"{c.get('model') or 'perplexity-sonar'} · pwm"
    return ""


def result_badge(k, c, meta):
    """결과가 도착한 뒤의 카드 배지 — 설정값 + 실제 실행(모델 폴백·실제 모델·쿼터 잔량).
       모델 폴백이 났는데 설정 모델명만 찍히면 교차검증 기록이 실제와 달라진다(회차 2 STEP 4)."""
    parts = [settings_badge(k, c)]
    if meta.get("net"):                         # DNS·연결 실패(회차 4A · 범위 11) — 시간초과와 구분
        parts.append("[네트워크 끊김]")
    if meta.get("path"):                        # 미완 답변 회수 경로 ⓐ·ⓑ·ⓒ(회차 4A · 범위 16)
        parts.append("회수 " + meta["path"])
    if meta.get("fallback"):
        parts.append(MODEL_FALLBACK_TAG)
        # 「설정 모델 X → 실제 Y(폴백)」(회차 4A · 범위 12)
        if meta.get("fallback_from"):
            parts.append(f"설정 모델 {meta['fallback_from']} → 실제 {meta.get('model') or '기본 모델'}(폴백)")
    if meta.get("quota"):                       # Gemini 한도 소진 → 대체 모델·초기화까지 N시간(회차 3)
        parts.append(meta["quota"])
    mc = seat_model_check(k, c, meta)
    if mc["line"]:                              # 회차 5B-1 — 지정 모델 미사용 = WARN(D-A ⓑ) · 눈에 띄게 맨 앞쪽에
        parts.insert(1, mc["line"])
    if meta.get("model") and not (meta.get("fallback") and meta.get("fallback_from")):
        parts.append(model_check_text(mc))
    elif k in ("gemini", "pplx") and not meta.get("quota"):
        parts.append(model_check_text(mc))
    if meta.get("badge") and not (k == "gemini" and str(meta["badge"]).startswith("기본값 =")
                                  and "agy 기본" in mc["actual"]):
        parts.append(meta["badge"])
    return " · ".join(p for p in parts if p)


def model_check_text(mc):
    """「지정 X · 주 모델 Y · 보조 Z N토큰 · 일치」 한 줄(회차 5B-1 STEP 3-1)."""
    t = f"지정 {mc['designated'] or '없음(기본)'} · 실제 {mc['actual']}"
    if mc.get("aux"):
        t = f"지정 {mc['designated'] or '없음(기본)'} · 주 모델 {mc['actual']} · 보조 {', '.join(mc['aux'])}"
    return t + f" · {mc['match']}"


def meta_md(m):
    """내부기록 표 한 칸 — 모델 폴백 · 실제 모델 · 메모(쿼터 잔량 등)."""
    if not m:
        return "—"
    parts = []
    if m.get("net"):
        parts.append("[네트워크 끊김]")
    if m.get("path"):
        parts.append("미완 답변 회수 " + m["path"])
    if m.get("fallback"):
        parts.append(m["fallback"])
        if m.get("fallback_from"):
            parts.append(f"설정 모델 {m['fallback_from']} → 실제 {m.get('model') or '기본 모델'}(폴백)")
    if m.get("quota"):
        parts.append(m["quota"])
    parts.append("실제 모델 " + (m.get("model") or "—"))
    parts += m.get("notes") or []
    return " · ".join(parts).replace("|", "/")


# ------------------------------------------------------------------ 판례 자동검증 (법제처 Open API)
import re
import urllib.parse
import xml.etree.ElementTree as ET

# 사건부호 (회차 3) — 대법원 「사건별 부호문자의 부여에 관한 예규」(재일 2003-1) 별표 기준(lawnb.com 사건부호 안내로
# 대조, 2026-09-29) + 옛 부호(다카 — 1990년대 초까지의 대법원 민사상고) + 헌법재판소 부호. 재심은 원 부호 앞에 「재」
# (예규 — 예: 2019재다123). 목록에 없는 부호는 사건번호로 보지 않는다 — 「숫자+한글+숫자」를 모두 잡으면 오탐이 많다.
CASE_CODES_SUPREME = ("다카", "다", "도", "두", "누", "므", "스", "마", "모", "그", "후", "흐", "추",
                      "오", "부", "무", "수", "우")     # 대법원 (누 = 1998. 3. 이전 대법원 행정상고 · 이후 고법 항소)
CASE_CODES_LOWER = ("가합", "가단", "가소", "가", "나", "라", "바", "사", "아", "자", "차", "머", "러",
                    "카합", "카단", "카기", "카명", "카확", "카", "타경", "타채", "타기", "타",
                    "고합", "고단", "고정", "고약", "고", "노", "로", "보", "초", "감", "전", "코",
                    "구합", "구단", "구", "루",
                    "드합", "드단", "드", "르", "브", "너", "느합", "느단", "느", "즈합", "즈단", "즈기", "즈",
                    "허", "회합", "회단", "회확", "회기", "회", "개회", "개확", "간회", "하합", "하단", "하면", "하", "파")
CASE_CODES_CONST = ("헌가", "헌나", "헌다", "헌라", "헌마", "헌바", "헌사", "헌아")
_CASE_CODE_ALT = "|".join(sorted(set(CASE_CODES_SUPREME + CASE_CODES_LOWER + CASE_CODES_CONST),
                                 key=len, reverse=True))          # 긴 부호 먼저 — 「82다카1533」을 「82다」로 자르지 않게
# 연도: 네 자리(19xx·20xx) 또는 두 자리(62~99 — 서기 두 자리 표기는 1962년부터, 2000년부터 네 자리). 회차 2 까지는
# 네 자리만 잡아 76다2914·82다카1533 같은 옛 판결이 자동조회에서 빠졌다.
# 앞에 숫자·영문·「제」가 붙으면 사건번호가 아니다(「제999조」). 뒤에 숫자나 수량·단위 음절이 붙으면 버린다
# (「2030도3000명」 「12월」). 조사(의·을·는…)는 정상 표기라 막지 않는다.
CASE_RE = re.compile(r"(?<![0-9A-Za-z제])((?:19|20)\d{2}|6[2-9]|[7-9]\d)(재?(?:" + _CASE_CODE_ALT + r"))"
                     r"(\d{1,7})(?![0-9명개원건회차호년월일조항목억천])")
_CASE_PARTS = re.compile(r"^(\d{2}|\d{4})(재?)([가-힣]+?)(\d+)$")


def extract_case_numbers(text):
    """본문에서 '2018다249018'·'76다2914'·'82다카1533'·'2004헌마554' 꼴 사건번호를 추출 (순서 유지, 중복 제거)."""
    seen, out = set(), []
    for m in CASE_RE.finditer(text or ""):
        no = m.group(1) + m.group(2) + m.group(3)
        if no not in seen:
            seen.add(no)
            out.append(no)
    return out


def _case_info(no):
    """사건번호 → dict(court=supreme|lower|const, old=2000년 전 사건, year=서기, lookup=법제처 조회용 번호).
       「1996다6240」처럼 네 자리로 쓴 2000년 전 사건은 법제처 표기(96다6240)로 바꿔 조회한다."""
    m = _CASE_PARTS.match(no)
    if not m:
        return dict(court="lower", old=False, year=None, lookup=no)
    y, re_, code, num = m.groups()
    year = int(y) + 1900 if len(y) == 2 else int(y)
    lookup = (y[2:] if len(y) == 4 and year < 2000 else y) + re_ + code + num
    court = ("const" if code in CASE_CODES_CONST else
             "supreme" if code in CASE_CODES_SUPREME else "lower")
    return dict(court=court, old=year < 2000, year=year, lookup=lookup)


def _case_field_nos(field):
    """법제처 사건번호 칸 → 번호 목록. 여러 건이 「2017다360, 2017다377」처럼 붙어 오고,
       하급심은 「서울중앙지방법원-2019-가합-576873」 꼴로 온다(2026-09-29 실측)."""
    out = []
    for part in re.split(r"[,·;/]", (field or "").replace(" ", "")):
        m = re.fullmatch(r".*?-(\d{2,4})-([가-힣]+)-(\d+)", part)
        out.append("".join(m.groups()) if m else part)
    return out


def _drf_search(oc, target, params, timeout=25):
    """법제처 DRF 목록 조회(lawSearch.do) → (행 목록, 오류). target = prec(판례) · detc(헌재결정례).
       행 = {serial, no, date, court, title}. 응답에 결과 블록이 없으면(인증 실패 등) 「없음」이 아니라 오류로 본다
       — 오류를 「미발견」으로 읽으면 실재 판례에 환각 표시가 붙는다."""
    prec = target == "prec"
    q = {"OC": oc, "target": target, "display": "100"}
    q.update(params)
    url = "https://www.law.go.kr/DRF/lawSearch.do?" + urllib.parse.urlencode(q)
    keys = (("판례일련번호", "사건번호", "선고일자", "법원명", "사건명") if prec
            else ("헌재결정례일련번호", "사건번호", "종국일자", "", "사건명"))
    block, item = ("PrecSearch", "prec") if prec else ("DetcSearch", "Detc")

    def row(get):
        return dict(serial=get(keys[0]), no=get(keys[1]), date=get(keys[2]),
                    court=get(keys[3]) if keys[3] else "헌법재판소", title=get(keys[4])[:60])
    err = ""
    try:
        with urllib.request.urlopen(url + "&type=JSON", timeout=timeout) as r:
            d = json.load(r)
        if not isinstance(d, dict) or block not in d:
            raise ValueError("결과 블록 없음 — " + str(d)[:120])
        items = d[block].get(item) or d[block].get(item.lower()) or []
        if isinstance(items, dict):
            items = [items]
        return [row(lambda k, it=it: str(it.get(k, "") or "")) for it in items], None
    except Exception as e:
        err = str(e)
    try:
        with urllib.request.urlopen(url + "&type=XML", timeout=timeout) as r:
            root = ET.fromstring(r.read())
        if root.tag != block:
            raise ValueError("결과 블록 없음(XML)")
        return [row(lambda k, it=it: (it.findtext(k) or "")) for it in root.iter(item)], None
    except Exception as e:
        return [], (f"{err} / {e}").replace(oc, "[OC]")[:200]


def _drf_cites(oc, serial, no, timeout=25):
    """판례일련번호 serial 의 판결문(법제처 lawService)이 사건번호 no 를 그대로 인용하는지 — 참조판례·본문 포함.
       정확 검색에 없는 번호라도 공식 판결문이 인용하면 미간행 판결일 가능성이 높다(환각 아님).
       회차 3 실측: 2009다60763 — 번호 검색에 없고 2017다234217 【참조판례】에 있음."""
    url = ("https://www.law.go.kr/DRF/lawService.do?"
           + urllib.parse.urlencode({"OC": oc, "target": "prec", "ID": serial, "type": "JSON"}))
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            txt = r.read().decode("utf-8", "replace")
    except Exception:
        return False
    return re.search(r"(?<![0-9])" + re.escape(no) + r"(?![0-9])", txt.replace(" ", "")) is not None


def _mcp_spec(mcpdir, name="korean-law"):
    """Claude MCP 폴더의 .mcp.json 에서 서버 정의 하나(절대경로로 푼 것)를 꺼낸다."""
    path, servers = _mcp_servers(mcpdir)
    if not path or name not in servers:
        return None
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return (json.load(fh).get("mcpServers") or {}).get(name)
    except Exception:
        return None


def _mcp_call(spec, tool, arguments, timeout=60):
    """stdio MCP 서버를 띄워 tools/call 1회 → (본문 텍스트, 오류). 끝나면 서버를 자손까지 끝낸다.
       인증값은 서버 래퍼(run_korean_law_mcp.py)가 볼트 .env 에서 스스로 읽는다 — 여기서 넘기지 않는다."""
    exe = shutil.which(spec.get("command") or "")
    if not exe:
        return None, f"MCP 실행 파일 '{spec.get('command')}' 없음"
    env = os.environ.copy()
    env.update(spec.get("env") or {})
    try:
        p = subprocess.Popen([exe] + list(spec.get("args") or []), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, **NOWIN)
    except Exception as e:
        return None, f"MCP 기동 실패: {e}"
    got, lock = {}, threading.Lock()

    def reader():
        for ln in p.stdout:
            try:
                d = json.loads(ln.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(d, dict) and "id" in d:
                with lock:
                    got[d["id"]] = d
    threading.Thread(target=reader, daemon=True).start()

    def send(o):
        p.stdin.write((json.dumps(o, ensure_ascii=False) + "\n").encode("utf-8"))
        p.stdin.flush()

    def wait(i, deadline):
        while time.time() < deadline:
            with lock:
                if i in got:
                    return got[i]
            if p.poll() is not None:
                break
            time.sleep(0.1)
        with lock:
            return got.get(i)
    deadline = time.time() + timeout
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                         "clientInfo": {"name": "multiai", "version": "3"}}})
        if not wait(1, deadline):
            return None, "MCP initialize 응답 없음"
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": tool, "arguments": arguments}})
        r = wait(2, deadline)
        if not r:
            return None, "MCP 응답 없음(시간초과)"
        if r.get("error"):
            return None, "MCP 오류: " + str(r["error"])[:160]
        res = r.get("result") or {}        # isError=True 여도 본문은 온다(환각 탐지 결과 — 실측)
        return "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"), None
    except Exception as e:
        return None, f"MCP 호출 예외: {e}"
    finally:
        _kill_tree(p.pid)


# korean-law MCP legal_analysis(verify_citations) 의 판례 줄(2026-09-29 실측):
#   ✓ 62다102 실존 — 대법원 1962.06.21 손해배상 / ⚠ 2013다6138 — 미확인 (…) / ✗ 2099다99999 — [NOT_FOUND] …
_MCP_OK_RE = re.compile(r"^\s*✓\s*(\S+)\s+실존\s*—\s*(\S+)\s+(\d{4}\.\d{1,2}\.\d{1,2})?\s*(.*)$", re.M)


def _mcp_verify_cases(nos, mcpdir, timeout=60):
    """2차 조회 ② — korean-law MCP 로 사건번호 실존 확인(한 번에). → ({번호: 행}, 오류)."""
    spec = _mcp_spec(mcpdir)
    if not spec:
        return {}, "korean-law MCP 설정 없음(.mcp.json)"
    txt, err = _mcp_call(spec, "legal_analysis",
                         {"mode": "verify_citations", "text": ", ".join(nos),
                          "maxCitations": min(len(nos), 20)}, timeout)
    if err:
        return {}, err
    found = {}
    for m in _MCP_OK_RE.finditer(txt or ""):
        found[m.group(1)] = dict(serial="", no=m.group(1), date=m.group(3) or "",
                                 court=m.group(2), title=(m.group(4) or "").strip()[:60])
    return found, None


def _vault_case_index(mcpdir):
    """2차 조회 ③ — 볼트의 판례 색인. _state/_cases_step1_graded.json(법제처 조회로 만든 115건 중 일련번호가 있는 것)
       + 30_Cases/case_<사건번호>.md 노트(93건). 읽기만 한다. 못 읽으면 빈 dict."""
    root = vault_dir()
    idx = {}
    if not root:
        return idx
    try:
        with open(os.path.join(root, "_state", "_cases_step1_graded.json"), encoding="utf-8") as fh:
            for no, v in (json.load(fh) or {}).items():
                if isinstance(v, dict) and v.get("serial"):
                    idx[no] = dict(serial=str(v["serial"]), no=no, date=str(v.get("date") or ""),
                                   court=str(v.get("court") or ""), title=str(v.get("name") or "")[:60],
                                   route="볼트 판례 색인")
    except Exception:
        pass
    try:
        for fn in os.listdir(os.path.join(root, "30_Cases")):
            m = re.fullmatch(r"case_(.+)\.md", fn)
            if m and m.group(1) not in idx:
                idx[m.group(1)] = dict(serial="", no=m.group(1), date="", court="", title="",
                                       route="볼트 판례 노트")
    except Exception:
        pass
    return idx


# 조회 경로 — 1차 사건번호 검색(nb) → 2차 ① 본문 검색 ② korean-law MCP ③ 볼트 판례 색인. 시험에서 경로를 끌 수 있게 튜플로 둔다.
#   실측(2026-09-29, 회차 2 §6-1 의 24건): nb 24/24 · 본문 검색(회차 2 까지의 유일한 방식) 21/24 — 62다102·75다107·82다카1533 누락.
CASE_ROUTES = ("nb", "body", "mcp", "vault")
CASE_ROUTE_LABEL = {"nb": "법제처 사건번호 검색", "body": "법제처 본문 검색", "mcp": "korean-law MCP"}


def lookup_cases(nos, oc, mcpdir="", routes=CASE_ROUTES):
    """사건번호 목록 → {번호: 판정 행}. 판정 3단계 — 확인(실재) / 미확인(번호 검색 한계 — 옛 판결·하급심 가능성) /
       미발견(환각 후보). 모든 경로가 오류면 「조회실패」(판정이 아니다)."""
    from concurrent.futures import ThreadPoolExecutor
    out, left, errs = {}, [], {}
    now_year = datetime.date.today().year

    def hit_row(no, h, route):
        return dict(no=no, status="확인", route=route, date=h.get("date", ""), court=h.get("court", ""),
                    title=h.get("title", ""), id=h.get("serial", ""), note="",
                    kind="detc" if _case_info(no)["court"] == "const" else "prec")

    exact_miss = set()          # 정확 일치 경로(사건번호 검색·MCP)가 오류 없이 「없음」을 돌려준 번호
    cited_by = {}               # 번호 → 그 번호를 인용한 공식 판결(사건번호) — 미간행 판결 가능성

    def drf(no):
        info = _case_info(no)
        target = "detc" if info["court"] == "const" else "prec"
        ln, e = info["lookup"], []
        if "nb" in routes:
            rows, err = _drf_search(oc, target, {"nb": ln})
            h = next((r for r in rows if ln in _case_field_nos(r["no"])), None)
            if h:
                return hit_row(no, h, CASE_ROUTE_LABEL["nb"]), e
            if err:
                e.append("사건번호 검색: " + err)
            else:
                exact_miss.add(no)
        if "body" in routes:
            rows, err = _drf_search(oc, target, {"search": "2", "query": ln} if target == "prec" else {"query": ln})
            h = next((r for r in rows if ln in _case_field_nos(r["no"])), None)
            if h:
                return hit_row(no, h, CASE_ROUTE_LABEL["body"]), e
            if err:
                e.append("본문 검색: " + err)
            elif target == "prec":
                # 본문 검색이 돌려준 다른 판결(최대 3건)의 원문이 이 번호를 그대로 인용하는가
                for r in rows[:3]:
                    if r.get("serial") and _drf_cites(oc, r["serial"], ln):
                        cited_by[no] = r["no"]
                        break
        return None, e

    todo = []
    for no in nos:
        info = _case_info(no)
        if info["year"] and info["year"] > now_year:
            out[no] = dict(no=no, status="미발견", route="구조 검사", date="", court="", title="", id="",
                           note="사건연도가 미래 — 실존할 수 없는 번호", kind="prec")
        else:
            todo.append(no)
    tried = {no: 0 for no in todo}                  # 오류 없이 「없음」을 받은 경로 수
    if oc and ("nb" in routes or "body" in routes):
        with ThreadPoolExecutor(max_workers=4) as ex:
            for no, (row, e) in zip(todo, ex.map(drf, todo)):
                if row:
                    out[no] = row
                else:
                    left.append(no)
                    errs[no] = e
                    tried[no] += (("nb" in routes) + ("body" in routes)) - len(e)
    else:
        left = list(todo)
        if not oc:
            for no in todo:
                errs[no] = ["OC 키 없음 — 법제처 조회 생략"]
    if left and "mcp" in routes:
        cand = [n for n in left if _case_info(n)["court"] != "const"]    # MCP 판례 검증은 판례(prec)만 본다
        if cand:
            found, err = _mcp_verify_cases([_case_info(n)["lookup"] for n in cand], mcpdir)
            for n in cand:
                h = found.get(_case_info(n)["lookup"])
                if h:
                    out[n] = hit_row(n, h, CASE_ROUTE_LABEL["mcp"])
                elif err:
                    errs.setdefault(n, []).append("MCP: " + err)
                else:
                    tried[n] += 1
                    exact_miss.add(n)
            left = [n for n in left if n not in out]
    if left and "vault" in routes:
        idx = _vault_case_index(mcpdir)
        for n in left:
            h = idx.get(_case_info(n)["lookup"]) or idx.get(n)
            if h:
                out[n] = hit_row(n, h, h["route"])
            else:
                tried[n] += 1 if idx else 0
        left = [n for n in left if n not in out]
    for n in left:
        info = _case_info(n)
        note = "; ".join(errs.get(n) or [])
        if not tried.get(n):
            status, why = "조회실패", note or "조회 경로 없음"
        elif info["court"] == "lower":
            status, why = "미확인", "하급심 — 법제처 미수록 가능성"
        elif info["old"]:
            status, why = "미확인", "번호 검색 한계 — 옛 판결 가능성"
        elif n in cited_by:
            status, why = "미확인", f"공식 판결문(대법원 {cited_by[n]})이 인용 — 미간행 판결 가능성(환각 아님)"
        elif n not in exact_miss:
            # 본문 검색·볼트 색인에서만 없음 — 정확 일치 경로(사건번호 검색·MCP)는 오류였다. 환각이라 단정하지 않는다.
            status, why = "조회실패", "사건번호 정확 검색 경로 오류 — 본문 검색·볼트 색인에서만 없음"
        else:
            status, why = "미발견", "모든 경로에서 없음 — 환각 후보"
        out[n] = dict(no=n, status=status, route="공식 판결문 인용" if n in cited_by else "—",
                      date="", court="", title="", id="",
                      note=why + (f" (일부 경로 오류: {note})" if note and status != "조회실패" else ""),
                      kind="detc" if info["court"] == "const" else "prec")
    return out


def verify_cases(job, oc, extra_text="", extra_label="검증대장", skip=()):
    """각 엔진 답변(또는 extra_text — 검증대장)의 사건번호를 법제처 등과 대조해 판정 표를 만든다.
       skip 에 든 번호(이미 조회한 것)는 다시 조회하지 않는다."""
    cited = {}                                     # 사건번호 → 인용 엔진 목록
    if extra_text:
        for no in extract_case_numbers(extra_text):
            cited.setdefault(no, [extra_label])
    else:
        for key in job["engines"]:
            r = job["results"][key]
            if r["status"] != "done":
                continue
            for no in extract_case_numbers(r["output"]):
                cited.setdefault(no, []).append(ENGINE_DEFS[key]["label"])
    nos = [n for n in cited if n not in set(skip)]
    if not nos:
        return []
    mcpdir = (job["cfg"].get("claude") or {}).get("mcpdir", "")
    res = lookup_cases(nos, oc, mcpdir)
    return [dict(res[n], engines=", ".join(cited[n]) or "종합만") for n in nos]


CASE_MARK = {"확인": "✅ 실재 확인", "미확인": "⚠️ 미확인", "미발견": "❌ **미발견**", "조회실패": "⛔ 조회실패"}


def case_table_md(table):
    """판례 대조표(내부기록·검증대장 입력용). 판정 3단계 + 확인 경로(회차 3)."""
    if not table:
        return "인용된 사건번호가 없습니다."
    lines = ["| 사건번호 | 인용 엔진 | 판정 | 확인 경로 | 선고일 | 법원 | 사건명 · 비고 |",
             "|---|---|---|---|---|---|---|"]
    for r in table:
        mark = CASE_MARK.get(r["status"], r["status"])
        memo = " · ".join(x for x in (r.get("title") or "", r.get("note") or "") if x).replace("|", "/")
        lines.append(f"| {r['no']} | {r['engines']} | {mark} | {r.get('route') or '—'} | {r['date']} "
                     f"| {r['court']} | {memo} |")
    cnt = {k: sum(1 for r in table if r["status"] == k) for k in CASE_MARK}
    lines.append(f"\n실재 확인 {cnt['확인']} · 미확인 {cnt['미확인']} · **미발견 {cnt['미발견']}(환각 후보)**"
                 + (f" · 조회실패 {cnt['조회실패']}" if cnt["조회실패"] else "") + f" / 전체 {len(table)}. "
                 "❌ 미발견은 모든 조회 경로(법제처 사건번호·본문 검색 · korean-law MCP · 볼트 색인)에서 없던 번호다 — "
                 "사건번호 오기·환각 가능성이 높아 본문 인용 금지. ⚠️ 미확인은 부존재가 아니다(옛 판결·하급심·미간행 판결은 "
                 "법제처 번호 검색에 안 잡힐 수 있다) — 원문으로 확인 전 인용 보류. "
                 "✅도 판시 내용은 원문(lawService.do?target=prec&ID=판례일련번호)으로 대조 필요.")
    return "\n".join(lines)


# ------------------------------------------------------------------ 작업 관리
JOBS = {}
LOCK = threading.Lock()


PARTIAL_LABEL = "[미완 답변]"
PARTIAL_NOTE = ("※ 「[미완 답변]」 표시가 붙은 답변은 제한시간·「바로 답변」·「중지」로 조사 도중에 회수한 미완 답변이다 — "
                "미완 답변은 판단 비중을 낮춰라(그 답변만을 근거로 결론을 내리지 말 것).\n\n")


def _bundle(question, ordered_results, cap=None):
    def cut(s):
        if cap and len(s) > cap:
            return s[:cap] + f"\n…(이하 {len(s)-cap:,}자 생략 — 검증대장에 반영됨)"
        return s
    used = [(label, out) for label, ok, out in ordered_results if ok and (out or "").strip()]
    note = PARTIAL_NOTE if any(PARTIAL_LABEL in label for label, _ in used) else ""
    return (f"[질문]\n{question}\n\n[엔진별 답변]\n" + note +
            "\n\n".join(f"### {label}\n{cut(out)}" for label, out in used))


def verify_pass(question, ordered_results, case_md, timeout, claude_cfg=None, prompt=None):
    """2단계: Claude(Max·도구 사용)가 답변 속 검증 대상을 원출처로 직접 확인 → 검증대장.
       prompt 를 주면 그 지시문으로(회차 5F 검증대장 가볍게 — 같은 호출 길 · 회귀가 이 함수를 가짜로 바꾸면 그 가짜를 따른다)."""
    prompt = prompt or (
        "너는 법학 논문의 사실검증 담당이다. 아래는 동일 질문에 대한 여러 AI의 답변과, "
        "법제처 판례 DB 자동조회 결과다.\n\n" + _bundle(question, ordered_results) +
        f"\n\n[법제처 자동조회]\n{case_md}\n\n"
        "작업: 답변들에 등장한 검증 대상(판례 사건번호·선고일·판시요지, 법령 조문번호·문언, "
        "문헌 서지, 수치)을 빠짐없이 목록화하고, 사용 가능한 도구(WebSearch·WebFetch·MCP 법령정보·"
        "curl law.go.kr)로 원출처를 직접 확인하라.\n"
        "- 판례: 자동조회 ✅ 사건은 원문(lawService.do?target=prec&ID=판례일련번호)을 열어 "
        "판시사항·판결요지가 답변 서술과 일치하는지 대조. ❌ 사건은 유사 사건번호·선고일로 재검색해 "
        "오기인지 부존재인지 판정.\n"
        "- 핵심 판결의 【참조조문】·【참조판례】란은 전수 대조한다: 참조조문은 조문마다 현행 문언을 확인하고, "
        "참조판례는 최소한 판시사항을 열어 본건과의 관계를 한 줄로 적는다. 답변이 근거로 든 조문·판례가 "
        "이 란에 없으면 '판결이 원용하지 않은 근거'로 명시한다.\n"
        "- 조문: law.go.kr 현행 법령으로 조문번호·문언·준용관계 확인.\n"
        "- 문헌: 서지 존재만 확인(면수·주장 귀속은 판단 보류).\n"
        "등급: VERIFIED(원문으로 확인) / PARTIAL(존재는 확인, 내용 미확인 또는 일부 불일치) / "
        "REJECTED(부존재 또는 원문과 불일치) / 확인불가(도구로 접근 실패).\n"
        "출력 형식(엄수): 먼저 표 하나 — "
        "| V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거(URL 또는 판례일련번호) |. "
        "그 아래 '확인 불가 사유' 목록. 추측으로 등급을 매기지 말고, 실제 도구로 열어 본 것만 "
        "VERIFIED로 표시하라. 한국어."
    )
    return ask_claude(prompt, timeout, claude_cfg)


REPORT_SPLIT = "<<<내부보고서>>>"
REPORT_BUNDLE_TOTAL = 20000     # 보고서 입력 총량 상한 — 3엔진 시절 15,000자(5,000x3)의 1.33배(<=1.35배)
REPORT_ANSWER_CAP = REPORT_BUNDLE_TOTAL // 4    # 4엔진 기준 엔진당 상한 = 5,000자


def final_report(question, ordered_results, ledger, timeout, claude_cfg=None,
                 thread_note="", report_cfg=None, rebut_md="", guide="", evidence=False, prompt=None, date_md=""):
    """3단계: 검증대장에 근거해 ①사용자용 최종보고서 ②내부 작업보고서를 한 번에 작성.
       도구 없이, 답변 단계보다 가벼운 사고 수준으로 돌린다(정리 작업이므로).
       회차 5G — prompt 를 주면 그 지시문 그대로(다른 종합 · M3 검수 종합이 같은 호출 길을 쓴다 · 도구 끔 · report_cfg.effort)."""
    rc = report_cfg or CFG.get("report", {})
    if prompt is not None:
        pc = dict(claude_cfg or CFG["claude"])
        pc["tools"] = ""
        pc["effort"] = rc.get("effort") or "high"
        ok, out = ask_claude(prompt, timeout, pc)
        return ok, (re.sub(r"^\s*═+[^\n]*═+\s*$", "", out or "", flags=re.M).strip() if ok else out), ""
    want_internal = rc.get("internal", "on") == "on"
    cfg = dict(claude_cfg or CFG["claude"])
    cfg["tools"] = ""                                   # 조회는 끝났다 — 도구 비활성
    cfg["effort"] = rc.get("effort") or "high"          # max보다 가볍게

    prompt = (
        "너는 재판장이다. 아래 자료(질문, 엔진별 답변, 검증대장)만을 바탕으로 "
        + ("보고서 두 편을" if want_internal else "최종보고서를") + " 작성하라.\n\n"
        + guide + thread_note + date_md + _bundle(question, ordered_results, cap=REPORT_ANSWER_CAP) +   # 회차 5P — date_md(날짜 표 · 끄면 빈 글)
        f"\n\n[검증대장]\n{ledger}\n\n"
        + (f"[교차 반박 1바퀴 — 좌석마다 다른 답을 이름 가리고 반박한 결과]\n{rebut_md}\n\n" if rebut_md else "")
        + "# 최종보고서\n"
        "## 1. 결론\n질문에 대한 직접 답변 3~5문장. 단정할 수 있는 것과 유보할 것을 문장 단위로 구분.\n"
        "## 2. 근거와 쟁점\n검증대장에서 VERIFIED를 받은 사실만으로 서술. 판례는 반드시 표준 인용형 "
        "'대법원 2020. 6. 11. 선고 2018다249018 판결'로, 조문은 '상법 제861조'로 쓴다. "
        "쟁점이 여럿이면 | 쟁점 | 결론 | 근거 | 표로 정리.\n"
        "## 3. 유보 사항\n본문에서 제외한 항목을 항목당 한 줄(무엇을·왜)로만.\n"
        "## 4. 인용 시 주의\n| 항목 | 인용 등급(본문 인용 가능 / 존재 인용만 / 인용 금지) | 사유 |\n"
        + ("## 5. 판단이 갈린 항목\n교차 반박 뒤에도 갈린 것만 | 항목 | 갈린 견해 | 판단 또는 유보 사유 | 표로. 반박에서 한쪽이 고쳤거나 "
           "해소된 견해차는 쓰지 말 것. 없으면 「없음」 한 줄.\n" if rebut_md else "")
        + "최종보고서 금지 사항: 판례일련번호·[V#]·엔진 이름·'검증대장' 같은 내부 용어를 쓰지 말 것. "
        "독자는 이 문서만 읽는다.\n\n"
    )
    if evidence:                                        # 회차 5D(Q2) — 앱이 이 표를 기계로 대조해 「주장별 근거 대조표」로 붙인다
        prompt += (f"최종보고서를 마친 뒤 한 줄에 정확히 {CM.EVID_SPLIT} 만 쓰고, 이어서 표 하나 — {CM.EVID_HEAD}. "
                   "주장 = 최종보고서가 기댄 사실 주장 한 줄씩(최대 15) · 말한 좌석 = 그 주장을 낸 엔진 이름(엔진별 답변 표제 그대로 · 여럿이면 쉼표) · "
                   "근거 = 그 주장의 URL·사건번호·조문·서지를 원문 표기 그대로(없으면 「없음」) · 결론 의존 = 「1. 결론」이 이 주장에 기대면 「예」 아니면 「아니오」 · "
                   "반박 다툼 = 교차 반박에서 다툰 주장이면 「예」 아니면 「아니오」. 엔진 이름은 이 표에서만 쓴다.\n\n")
    if want_internal:
        prompt += (
            f"그다음 한 줄에 정확히 {REPORT_SPLIT} 만 쓰고, 이어서\n\n"
            "# 내부보고서\n"
            "## 근거 대조\n최종보고서의 각 사실 ↔ 검증대장 [V#] ↔ 판례일련번호·URL 대응표.\n"
            "## 엔진 간 견해차와 판단\n표: | 쟁점 | 엔진별 주장 | 판단 [V#] |\n"
            "## PARTIAL·REJECTED·확인불가 상세\n감등 사유와 본문 처리 방식.\n"
            "## 총평\n어느 엔진의 어떤 유형 서술이 신뢰할 만했고 무엇이 문제였는지.\n\n")
    prompt += ("공통 규칙: 검증대장에 없는 사실을 새로 만들지 말 것. REJECTED 항목을 근거로 쓰지 말 것. "
               + ("질문이 번호 목록의 판단 묶음이면 「1. 결론」에서 번호마다 답할 것. 모르는 것은 모른다고, 추정은 「추정」으로 표시할 것. " if guide else "")
               + 
               "표제·구분선을 그대로 되풀이하지 말고 바로 본문을 쓸 것. 한국어 ~한다체.")
    ok, out = ask_claude(prompt, timeout, cfg)
    if not ok:
        return ok, out, ""
    strip = lambda s: re.sub(r"^\s*═+[^\n]*═+\s*$", "", s, flags=re.M).strip()   # 지시문 구분자 제거
    if REPORT_SPLIT in out:
        final, internal = out.split(REPORT_SPLIT, 1)
        if evidence and CM.EVID_SPLIT in internal and CM.EVID_SPLIT not in final:     # 근거표를 내부보고서 뒤에 쓴 경우
            internal, ev = internal.split(CM.EVID_SPLIT, 1)
            final = final.rstrip() + "\n" + CM.EVID_SPLIT + ev
        return True, strip(final), strip(internal)
    return True, strip(out), ""            # 구분자 누락 시 전체를 최종보고서로


# 재검토에서 뺄 엔진. 회차 1 은 {"pplx"} 였다 — 무료 계정 쿼터(Pro Search 1일 3회) 탓.
# 회차 2(2026-09-29): Pro 전환(Pro Search 주간 풀 · 실측 잔량 100)으로 그 사유가 해소되어 선택지에 복귀.
# 기본 선택은 아니다(#reviewer 기본 = 재검토 없음). 재검토에는 「심층 조사」를 적용하지 않는다(worker 참조).
REVIEW_EXCLUDED = set()


def second_opinion(engine_key, report, ledger, timeout, cfg):
    """4단계(선택): 고른 엔진 1개(ChatGPT·Gemini·Perplexity)가 보고서를 짧게 재검토 — 쿼터 절약을 위해 요청 1회."""
    if engine_key in REVIEW_EXCLUDED or engine_key not in ENGINE_DEFS:
        return False, f"[재검토 제외] '{engine_key}' 엔진은 재검토에 쓰지 않습니다."
    prompt = (
        "다음 최종보고서와 검증대장을 검토하여 ①사실 오류 ②논리 비약 ③누락된 중요 판례·조문 "
        "④등급 부여의 타당성 의문을 표(| # | 유형 | 지적 | 근거 또는 확인 방법 |)로 최대 5개 지적하라. "
        "새 사실을 단정하지 말고 의문 제기 형태로 쓸 것. 문제가 없으면 '이의 없음'과 이유 한 줄.\n\n"
        f"[최종보고서]\n{report}\n\n[검증대장]\n{ledger}"
    )
    return ENGINE_DEFS[engine_key]["fn"](prompt, timeout, cfg)


# ------------------------------------------------------------------ 작업 폴더 (파일 첨부·생성)
WORK_DIR = os.path.join(SAVE_DIR, "_work")
SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def ws_path(ws_id):
    ws_id = os.path.basename(ws_id or "")
    if not ws_id or not re.fullmatch(r"[0-9a-f]{8,32}", ws_id):
        return None
    p = os.path.join(WORK_DIR, ws_id)
    return p if os.path.isdir(p) else None


def ws_create():
    ws_id = uuid.uuid4().hex[:12]
    p = os.path.join(WORK_DIR, ws_id)
    os.makedirs(p, exist_ok=True)
    return ws_id, p


def ws_list(path):
    out = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for n in sorted(files):
            if n in SKIP_NAMES or n.startswith("."):
                continue
            full = os.path.join(root, n)
            rel = os.path.relpath(full, path).replace("\\", "/")
            try:
                out.append(dict(name=rel, size=os.path.getsize(full),
                                mtime=os.path.getmtime(full)))
            except OSError:
                continue
    return out


def ws_prompt_note(path, files, allow_write):
    if not path:
        return ""
    lines = [f"[작업 폴더] {path}",
             "이 폴더가 현재 작업 디렉터리다. 파일은 상대경로로 열 수 있다."]
    if files:
        lines.append("첨부 파일:")
        lines += [f"  - {f['name']} ({f['size']:,} bytes)" for f in files]
        lines.append("질문과 관련된 첨부 파일은 반드시 먼저 열어 내용을 확인한 뒤 답하라.")
    if allow_write:
        lines.append("결과물 파일(문서·표·코드 등)을 만들 때는 반드시 이 폴더 안에 저장하고, "
                     "답변 끝에 만든 파일의 이름과 용도를 한 줄씩 적어라. "
                     "이 폴더 밖의 파일은 읽지도 수정하지도 말 것.")
    else:                                   # 회차 5C — 「파일 생성 허용」 끔 = 읽기 전용(엔진 쪽도 쓰기 도구를 막는다)
        lines.append("이번 질의는 읽기 전용이다 — 파일을 만들거나 고치지 말고 답변 본문으로만 답하라.")
    return "\n".join(lines) + "\n\n"


# ------------------------------------------------------------------ 재질문(스레드) 맥락
THREAD_ANSWER_CHARS = 6000     # 엔진별 직전 답변 전달 상한 (Plus 쿼터 절약)
THREAD_REPORT_CHARS = 2500     # 직전 최종보고서 결론부 전달 상한


def thread_context(parent, engine_key=None):
    """직전 작업(parent)에서 후속 질문에 필요한 맥락만 추려 프롬프트 머리에 붙일 문자열을 만든다."""
    if not parent:
        return ""
    parts = [f"[이전 질문]\n{parent['question']}"]
    rep = (parent.get("report_output") or "").strip()
    if rep:
        parts.append(f"[이전 최종보고서 (앞부분)]\n{rep[:THREAD_REPORT_CHARS]}")
    if engine_key and engine_key in parent.get("results", {}):
        r = parent["results"][engine_key]
        if r.get("status") == "done":
            parts.append(f"[당신의 이전 답변 (앞부분)]\n{r['output'][:THREAD_ANSWER_CHARS]}")
    return ("아래는 같은 대화의 직전 맥락이다. 후속 질문은 이 맥락을 전제로 답하되, "
            "이전 내용을 반복하지 말고 새로 묻는 것에 집중하라.\n\n"
            + "\n\n".join(parts) + "\n\n[후속 질문]\n")


SKIP_MARK = "검증·보고서 생략"     # 체크 끔 질의의 내부기록 표지 — 지난 기록 목록도 이것으로 가린다(회차 3)
STOP_MARK = "중지됨"               # 「중지」한 질의(회차 4A) — 부분 답변만 저장, 검증·보고서 미실행
NOANS_MARK = "답변 없음 — 검증 생략"  # 모든 엔진 실패·0자(회차 4A · 범위 17) — 검증대장·보고서 호출 0회
STATUS_KO = {"done": "성공", "partial": "미완", "stopped": "중지", "error": "실패", "running": "진행 중"}

# DNS·연결 실패(회차 4A · 범위 11) — 9/30 13:35 Gemini 「dial tcp: lookup …: no such host」가 표본. 시간초과와 구분한다.
NET_RE = re.compile(r"no such host|getaddrinfo|ConnectionRefused|Connection refused|actively refused|curl: \((?:6|7)\)"
                    r"|Could not resolve (?:host|proxy)|Name or service not known|ENOTFOUND|EAI_AGAIN|ECONNREFUSED"
                    r"|ECONNRESET|ENETUNREACH|Network is unreachable|dial tcp|WinError 1006[015]|WinError 11001"
                    r"|failed to lookup address|dns error|Temporary failure in name resolution", re.I)
NET_TAG = "[네트워크 끊김]"


def _net_failure(ok, out):
    """엔진 결과가 네트워크 끊김인가. 실패 결과는 문구만 보고, 「성공」 결과는 짧고 오류문 꼴일 때만(9/30 13:50 Gemini 는
       가상 터미널 재시도가 「error: Eligibility check failed … no such host」를 답변으로 돌려줘 「성공 · 173자」로 찍혔다)."""
    s = (out or "").strip()
    if not s or s.startswith("[pwm api 미기동]") or s.startswith("[시간초과"):
        return False
    if not NET_RE.search(s):
        return False
    return (not ok) or (len(s) < 600 and re.match(r"(?i)^(?:error|\[|fatal|failed|eligibility)", s) is not None)


def _soft_at(job, t0):
    """소프트 기한(epoch) — ⚙ 「진행」 soft: 제한시간의 N%(기본 80) 또는 「60s」 꼴 초. 0·빈값이면 끔."""
    v = str(((job.get("cfg") or {}).get("quick") or {}).get("soft", "80")).strip().lower()
    try:
        sec = float(v[:-1]) if v.endswith("s") else job["timeout"] * float(v or 0) / 100.0
    except ValueError:
        return None
    return t0 + sec if sec > 0 else None


def _after_min(job):
    v = str(((job.get("cfg") or {}).get("quick") or {}).get("after", "10")).strip()
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def _recover(job, key, ctx, cfg, reason):
    """「바로 답변」 회수(회차 4A · 범위 16·18) → (본문, 경로, 메모).
       ⓐ 세션 재개 — Codex `exec resume` · Claude `-p --resume`(헤드리스 실측), 「지금까지 조사한 내용으로 즉시 최종 답」, 120초.
          시간초과(제한시간을 다 쓴 경우)와 「중지」에는 쓰지 않는다 — 더 기다리지 않는다는 뜻이므로.
       ⓑ Codex 세션 기록(rollout) — 루트 최종 답 · 서브에이전트 FINAL_ANSWER(보고서 작성 역할 우선).
       ⓒ 스트림에서 거둔 부분 텍스트."""
    notes = []
    if reason in ("quick", "proceed", "auto", "soft") and ctx.session and key in ("codex", "claude"):
        rctx = RunCtx(job["id"], key + ":resume")
        rctx.cwd, rctx.args, rctx.session = ctx.cwd, ctx.args, ctx.session
        job.setdefault("_ctx", {})[key + ":resume"] = rctx       # 「중지」가 재개 호출도 끈다
        if job.get("cancel"):
            rctx.request("cancel")
        _CALL.ctx = rctx
        try:
            _log(f"[{job['id']}] {ENGINE_DEFS[key]['label']} ⓐ 세션 재개 — {ctx.session}")
            body, why = (resume_codex if key == "codex" else resume_claude)(rctx, cfg)
        except Exception as e:
            body, why = "", f"{type(e).__name__}: {e}"
        finally:
            _CALL.ctx = ctx
        if body.strip() and not rctx.stop.is_set():
            return body.strip(), "ⓐ 세션 재개", notes
        notes.append(f"ⓐ 세션 재개 실패 — {_redact(why or '중단')[:160]}")
    part = ctx.text()
    if key == "codex" and ctx.session:
        body, src = _codex_rollout_answer(ctx.session)
        if body and not (src.startswith("루트 마지막 진행") and part):
            return body, f"ⓑ 세션 기록({src})", notes
        notes.append(f"ⓑ 세션 기록 — {src}")
    if part:
        return part, "ⓒ 스트림 부분 텍스트", notes
    return "", "", notes + ["ⓒ 스트림 부분 텍스트 없음"]


def _usable(r):
    """검증대장·보고서에 넘길 수 있는 답인가 — 성공 또는 본문이 있는 미완·중지(0자면 뺀다)."""
    return bool(r.get("usable"))


def _ordered(job):
    return [(ENGINE_DEFS[k]["label"] + (f" {PARTIAL_LABEL}" if job["results"][k]["status"] in ("partial", "stopped") else ""),
             _usable(job["results"][k]), job["results"][k]["output"]) for k in job["engines"]]


_STAMP_LOCK = threading.Lock()
_STAMPS = set()


def _stamp_reserve(s0, job):
    """회차 5O — 같은 초에 끝난 두 질의가 같은 final_<시각>.md 를 여는 충돌(측정 중 PermissionError · _finish 중단) 막기.
       겹칠 때만 이름 끝에 질의 id 앞 6자 — 안 겹치면 종전 이름 그대로."""
    with _STAMP_LOCK:
        st = s0
        if st in _STAMPS or any(os.path.exists(os.path.join(SAVE_DIR, f"{p}_{st}.md")) for p in ("final", "internal", "answers")):
            st = f"{s0}_{str(job.get('id') or '')[:6]}"
        _STAMPS.add(st)
        return st


def save_markdown(job):
    """질의 결과 저장. 「검증·종합보고서」 체크를 끈 질의는 final_*.md 를 만들지 않고 internal_*.md 만 남긴다
       (회차 3 — 보고서가 없는데 빈 최종보고서가 생기면 보고서가 만들어진 줄 안다). 돌려주는 값 = 화면에 알릴 파일명.
       회차 4A — 「중지」 질의·답변 없음 질의도 final 없음. 「이어서 검증·보고서」로 다시 저장하면 같은 시각 이름을 덮는다."""
    os.makedirs(SAVE_DIR, exist_ok=True)
    ts = datetime.datetime.now()
    stamp = job.get("stamp") or _stamp_reserve(ts.strftime("%Y%m%d_%H%M%S"), job)
    job["stamp"] = stamp
    parent = JOBS.get(job.get("parent") or "")
    stopped, noans = bool(job.get("stopped")), bool(job.get("noanswer"))
    final_name = f"final_{stamp}.md" if job["verify"] and not stopped and not noans else ""

    # ── ① 최종보고서 (사용자용) — 체크 켬일 때만 ─────────────────────
    if final_name:
        fin = [f"# 최종보고서 ({ts:%Y-%m-%d %H:%M})", ""]
        hl = CM.result_head_lines(job)                  # 회차 5B-1 — 지정≠실제 좌석 · Perplexity 자동 추가 · 뺀 좌석
        if hl:
            fin += [f"> **{x}**" for x in hl] + [""]
        if parent:
            fin += [f"> 이전 질문에 이어지는 후속 질의: {parent['question'][:120]}", ""]
        fin += ["## 질문", "", job["question"], ""]
        if job.get("report_output"):
            fin += [job["report_output"], ""]
        else:
            fin += ["(보고서 단계가 실패했습니다. 엔진별 답변은 내부 기록 파일을 참조.)", ""]
        if job.get("review_status") == "done" and job.get("review_output"):
            fin += ["---", "", f"## 재검토 의견 ({job.get('review_by', '')})", "",
                    job["review_output"], ""]
        elif job.get("review_status") == "error":     # 실패 원문(오류문)은 사용자용 문서에 싣지 않는다
            fin += ["---", "", f"## 재검토 의견 ({job.get('review_by', '')})", "",
                    "(재검토 실패 — 내부 기록 참조)", ""]
        with open(os.path.join(SAVE_DIR, final_name), "w", encoding="utf-8") as fh:
            fh.write("\n".join(fin))

    # ── ② 내부 기록 (검증 자료 전부) ────────────────────────────
    if final_name:
        head = f"↔ {final_name}"
    elif job.get("mode") in ("M3", "M9"):          # 회차 5B — 검수 모드(질의 아님) · 결과는 run 폴더
        head = f"· {SKIP_MARK} ({job['mode']} {CM.mode_def(job['mode']).get('name', '')} — 결과 = run 폴더 {job.get('run_dir', '')})"
    elif stopped:
        head = f"· {STOP_MARK} (「중지」 — 그때까지의 부분 답변만 저장 · 검증·보고서 미실행)"
    elif noans:
        head = f"· {NOANS_MARK} (모든 엔진 실패 또는 본문 0자 — 검증대장·보고서 호출 0회)"
    else:
        head = f"· {SKIP_MARK} (「검증·종합보고서」 체크 끔 — 답변 + 법제처 사건번호 조회만)"
    lines = [f"# 내부 기록 ({ts:%Y-%m-%d %H:%M})  {head}", ""]
    hl = CM.result_head_lines(job)
    if hl:
        lines += [f"> **{x}**" for x in hl] + [""]
    lines += ["## 질문", "", job["question"], ""]
    if parent:
        lines += ["## 이전 질문 (스레드)", "", parent["question"], ""]
    # 설정 = 질의 때 고른 값 / 실제 실행 = CLI 출력에서 거둔 실제 모델 · 모델 폴백 · 쿼터 잔량
    stages = [(f"검증대장 ({CM.synth_who(job.get('verify_meta'))})", job.get("verify_meta")),
              (f"보고서 ({CM.synth_who(job.get('report_meta'))})", job.get("report_meta")),
              (f"재검토 ({job.get('review_by', '')})", job.get("review_meta"))]
    lines += ["## 가동 설정", "", "| 엔진 | 설정 | 실제 실행 |", "|---|---|---|"]
    for key in job["engines"]:
        lines.append(f"| {ENGINE_DEFS[key]['label']} | {job['settings'][key]} "
                     f"| {meta_md(job['results'][key].get('meta'))} |")
    for name, m in stages:
        if m:
            lines.append(f"| {name} | — | {meta_md(m)} |")
    warns, tails = [], []                       # 카드 본문에서 떼어 낸 CLI 경고·안내 줄 · 폴백 전 stderr
    for name, m in ([(ENGINE_DEFS[k]["label"], job["results"][k].get("meta")) for k in job["engines"]]
                    + stages):
        seen = []
        for w in (m or {}).get("warnings") or []:
            if w not in seen:
                seen.append(w)
                warns.append(f"- {name}: `{w.replace('`', chr(39))}`")
        if (m or {}).get("stderr_tail"):
            tails += [f"### {name} — 설정 모델 `{m.get('fallback_from', '')}`", "", "```"] + m["stderr_tail"] + ["```", ""]
    if warns:
        lines += ["", "## CLI 경고 (카드 본문에서 분리)", ""] + warns
    if tails:
        lines += ["", "## 모델 폴백 전 1차 호출 stderr (마지막 20줄)", ""] + tails
    lines += ["", "## 요약", "",
              "| 엔진 | 상태 | 응답시간(초) | 분량(자) |",
              "|---|---|---:|---:|"]
    for key in job["engines"]:
        r = job["results"][key]
        lines.append(f"| {ENGINE_DEFS[key]['label']} "
                     f"| {STATUS_KO.get(r['status'], r['status'])} "
                     f"| {r['sec']:.1f} | {len(r['output']):,} |")
    if job.get("stages"):                       # 단계별 호출 여부·소요시간(회차 3 — 체크 끔이면 검증·보고서 0회)
        lines += ["", "## 단계", "", "| 단계 | 실행 | 소요(초) | 비고 |", "|---|---|---:|---|"]
        for s in job["stages"]:
            lines.append(f"| {s['name']} | {s['ran']} | {s.get('sec', 0):.1f} | {s.get('note', '')} |")
    if job.get("internal_output"):
        lines += ["", job["internal_output"], ""]
    if job.get("mode") in ("M3", "M9"):
        lines += ["", f"## {job['mode']} 결과(요약 — 전문은 run 폴더)", "", job.get("final_md") or "(결과 없음)", ""]
    elif not job["verify"]:
        lines += ["", f"## {SKIP_MARK}", "",
                  "「검증·종합보고서」 체크를 끈 질의다 — 검증대장·최종보고서·내부보고서·재검토를 호출하지 않았고 "
                  "final_*.md 도 만들지 않았다. 엔진 답변과 아래 판례 사건번호 조회가 전부다.", ""]
    elif stopped:
        lines += ["", f"## {STOP_MARK}", "",
                  "「중지」를 누른 질의다 — 그 질의가 띄운 엔진 프로세스만 끝냈고, 각 엔진의 그때까지 답(스트림 부분 텍스트·"
                  "Codex 세션 기록)을 아래에 남겼다. 화면의 「이어서 검증·보고서」를 누르면 이 부분 답변으로 ②~④를 진행한다.", ""]
    elif noans:
        lines += ["", f"## {NOANS_MARK}", "",
                  "모든 엔진이 실패했거나 본문이 0자였다 — 빈 입력으로 검증대장·보고서를 부르지 않았다(9/30 14:25 건 재발 방지).", ""]
    if job["verify_output"]:
        lines += ["", "## 검증대장 (Claude 원출처 대조)", "", job["verify_output"], ""]
    if job.get("case_table") is not None:
        lines += ["## 판례 사건번호 자동검증 (법제처 사건번호·본문 검색 · korean-law MCP · 볼트 색인)", "",
                  case_table_md(job["case_table"]), ""]
    if job.get("review_output"):
        lines += [f"## 재검토 의견 ({job.get('review_by', '')})", "",
                  job["review_output"], ""]
    lines += ["## 엔진별 원답변", ""]
    for key in job["engines"]:
        badge = job["results"][key].get("badge") or job["settings"][key]
        lines += [f"### {ENGINE_DEFS[key]['label']}  `{badge}`",
                  "", job["results"][key]["output"], "", "---", ""]
    internal_name = f"internal_{stamp}.md"
    tmp = os.path.join(SAVE_DIR, internal_name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    os.replace(tmp, os.path.join(SAVE_DIR, internal_name))
    return final_name or internal_name


def _synth(job, key, reason):
    """끊을 수 없는 엔진(Perplexity — HTTP 한 번)의 결과를 기다리지 않고 채운다. 늦게 온 응답은 버린다."""
    tag = QUICK_REASONS.get(reason, "바로 답변")
    with LOCK:
        r = job["results"][key]
        if r["status"] != "running":
            return
        cx = (job.get("_ctx") or {}).get(key)
        job["results"][key] = dict(
            status="stopped" if reason == "cancel" else "partial", usable=False,
            output=f"[미완 · {tag}] {ENGINE_DEFS[key]['label']} 는 요청 한 번(HTTP)으로 답하는 좌석이라 부분 답변이 없습니다 — "
                   "응답을 기다리지 않고 넘어갔습니다.",
            sec=round(time.time() - (r.get("t0") or time.time()), 1), end=time.time(),
            badge=job["settings"][key] + " · 응답 기다리지 않음", fallback=True,
            meta=dict(model="", fallback="", notes=["응답을 기다리지 않고 넘어감(" + tag + ")"], warnings=[],
                      badge="", quota="", stderr_tail=[], net=False, path="", mode=""))
    _log(f"[{job['id']}] {ENGINE_DEFS[key]['label']} — 응답 기다리지 않음({tag})")


def worker(job_id):
    job = JOBS[job_id]
    q, t = job["question"], job["timeout"]
    parent = JOBS.get(job.get("parent") or "")
    wsp = ws_path(job.get("ws") or "")
    uploaded = ws_list(wsp) if wsp else []
    before = {f["name"] for f in uploaded}
    ws_note = ws_prompt_note(wsp, uploaded, job.get("ws_write"))
    job.setdefault("_ctx", {})
    job["phase"] = "answer"

    def run_one(key, question=None):
        t0 = time.time()
        head, tail = ws_note, ""
        if key == "pplx" and wsp:
            # pwm 경유 Perplexity 는 파일·이미지 첨부를 받지 못한다 — 텍스트만 보낸다.
            head = ""
            tail = ("\n\n> ⚠ 이 엔진은 파일 첨부를 지원하지 않습니다(웹 세션 경유). "
                    f"첨부 {len(uploaded)}건은 전달되지 않았고 질문 본문만 보냈습니다.")
            if uploaded and CM.r5k_on(job, "pplx_ws_attach"):   # 회차 5K(4-3) — 읽을 수 있는 첨부는 본문에 넣는다 · 못 넣은 것은 지시문
                if "_r5k_pplx_head" not in job:
                    job["_r5k_pplx_head"] = CM.pplx_ws_inline(job, wsp, uploaded)
                head, _miss = job["_r5k_pplx_head"]
                tail = ("" if not _miss else f"\n\n> ⚠ 첨부 {_miss}건은 글로 읽을 수 없어 이 좌석에 전달되지 않았습니다(그 첨부 관련 주장은 근거 부족).")
        ctx_note = "" if job.get("no_ctx") else thread_context(parent, key)
        prompt = CM.guide_head(job) + head + ctx_note + (question or q)     # 작업폴더·맥락을 앞에 붙인다(회차 5D — 공통 4줄 맨 앞)
        prompt = CM.seat_prompt(job, key, prompt)       # 회차 5J — 큰 첨부는 좌석 길대로(파일 전문 · Perplexity 나눠 줄임 · 없으면 그대로)
        cfg = dict(job["cfg"].get(key) or {})
        if uploaded:
            cfg["_attach"] = "1"                        # Codex 빠른 답변 — 첨부가 있을 때만 kordoc MCP 를 켠다
        adir = CM.attach_seat_dir(job, key)
        if adir:
            cfg["_attach_dir"] = adir                   # 회차 5J — Claude·agy 는 --add-dir(첨부 전문 파일 읽기)
        ctx = RunCtx(job_id, key)
        ctx.stoppable = key != "pplx"
        ctx.soft_at = _soft_at(job, t0) if key != "pplx" else None
        with LOCK:
            job["_ctx"][key] = ctx
            job["results"][key]["t0"] = t0
        if job.get("cancel"):
            ctx.request("cancel")
        _CALL.ctx = ctx
        _meta_begin()
        rp = (job.get("_replay") or {}).get(key)
        if rp is not None:                      # 회차 5E — 시험 경로(track=TEST · features.replay) — 저장된 좌석 답을 다시 쓴다(호출 0)
            ok, out = bool(rp["ok"]), rp["output"]
            _CALL.meta.update(model=rp.get("model") or "", replayed=True)
            _CALL.meta["notes"].append(f"재사용 — run {rp.get('run')} 의 좌석 답(시험 경로 · 좌석 호출 0 · 원 소요 {rp.get('sec')}초)")
        else:
            try:
                ok, out = call_engine(key, prompt, t, cfg, job)     # 회차 5C(B4) — 한도·로그인·인증 실패면 다음 계정으로 1회
            except Exception as e:                  # 어댑터 예외가 카드를 '진행 중'에 묶어 두지 않게
                ok, out = False, f"[어댑터 예외] {type(e).__name__}: {e}"
        meta = call_meta()                      # 실제 모델 · 모델 폴백 · CLI 경고 · 쿼터 잔량
        if key == "claude" and rp is None:
            CM.note_claude_read(job, ctx.tool_uses)           # 회차 5I(STEP 4) — 첨부 파일 전문 좌석이면 실제 읽은 줄 · 덮은 비율
        if meta.get("partial_input"):
            CM.note_fit(job, key, meta["partial_input"])      # 회차 5J — Perplexity 문서별 받은 글자
        status, usable = ("done" if ok else "error"), bool(ok and (out or "").strip())
        reason = ctx.reason or ("timeout" if ctx.ended == "timeout" else "")
        if not ok and reason and ctx.stoppable:
            # 「바로 답변」·소프트 기한·자동 처리·「중지」·시간초과 — 그때까지의 답을 살린다(회차 4A · 범위 16·18)
            body, path, notes = _recover(job, key, ctx, cfg, reason)
            tag = QUICK_REASONS.get(reason, "시간초과 시점까지")
            meta["notes"] += notes
            status = "stopped" if reason == "cancel" else "partial"
            if body:
                out, usable, meta["path"] = f"[미완 · {tag}]\n\n{body}", True, path
            else:
                out, usable = f"[미완 · {tag}] 거둔 답이 없습니다. " + (out or ""), False
            if not meta.get("model"):             # 끊긴 호출은 결과 이벤트가 없다 — 스트림 머리·세션 기록에서 채운다
                rm = _codex_rollout_meta(ctx.session) if key == "codex" and ctx.session else {}
                meta["model"] = ctx.model or (rm.get("model", "") + (f" · {rm['effort']}" if rm.get("effort") else ""))
            _log(f"[{job_id}] {ENGINE_DEFS[key]['label']} 미완 회수({tag}) — {path or '없음'} · {len(body):,}자")
        if ctx.session and key in ("codex", "claude"):
            meta["session"] = ctx.session           # 세션 ID — 내부기록에서 CLI 세션 기록(rollout 등)을 찾아갈 수 있게
            meta["notes"].append(f"세션 {ctx.session}")
        if _net_failure(ok, out):
            meta["net"] = True
            status, usable = ("error", False) if status == "done" else (status, usable)
            if not out.startswith(NET_TAG):
                out = f"{NET_TAG} 회선·DNS 연결 실패로 보입니다(시간초과 아님) — 인터넷 연결을 확인한 뒤 다시 질의하십시오.\n\n{out}"
        _CALL.ctx = None
        with LOCK:
            if job["results"][key]["status"] != "running":
                if job["results"][key].get("late"):       # 회차 5D — 늦어 제외된 좌석의 답은 run 폴더에만(종합에는 넣지 않음)
                    CM.save_late(job, key, ok, out, round(time.time() - t0, 1))
                return                              # 기다리지 않고 넘어간 뒤 늦게 온 응답 — 버린다
            mc = seat_model_check(key, cfg, meta, status)     # 회차 5B-1 — 지정 · 실제 · 일치
            job["results"][key] = dict(
                status=status, usable=usable,
                output=(out + tail if tail else out), sec=round(time.time() - t0, 1), end=time.time(),
                badge=result_badge(key, cfg, meta), model_check=mc,
                fallback=bool(meta.get("fallback") or meta.get("quota") or meta.get("net") or mc["match"] == "불일치"
                              or status in ("partial", "stopped")), meta=meta,
                clarify=meta.get("clarify") or [], clarify_raw=meta.get("clarify_raw", ""))
        CM.seat_early(job, key)                 # 회차 5C(STEP 5) — 좌석 답을 검증·종합 전에 run 폴더로(status 가 바로 읽는다)

    job["_run_one"] = run_one                   # Perplexity 되물음 재질의가 같은 질의 안에서 다시 부른다
    threads = [threading.Thread(target=run_one, args=(k,), daemon=True) for k in job["engines"]]
    for th in threads:
        th.start()
    _wait_answers(job)
    job["phase"] = "collect"

    if wsp:                                  # 실행 중 새로 만들어진 파일 목록화
        after = ws_list(wsp)
        with LOCK:
            job["ws_files"] = [dict(f, created=(f["name"] not in before)) for f in after]

    stages = job.setdefault("stages", [])
    stages.append(dict(name="① 답변", ran=f"{len(job['engines'])}엔진",
                       sec=max([job["results"][k]["sec"] for k in job["engines"]] or [0]),
                       note=", ".join(f"{ENGINE_DEFS[k]['label']} {STATUS_KO.get(job['results'][k]['status'], '')}"
                                      for k in job["engines"])))
    _log(f"[{job_id}] ① 답변 완료 — " + stages[-1]["note"])
    if job.get("cancel"):
        job["stopped"] = True
        stages.append(dict(name="②~⑤ 사건번호 조회·검증대장·보고서·재검토", ran="생략", sec=0,
                           note="「중지」 — 호출 0회(「이어서 검증·보고서」로 진행 가능)"))
        _log(f"[{job_id}] {STOP_MARK} — 부분 답변 저장, ②~⑤ 호출 0회")
        _finish(job)
        return
    if job.get("kind_used") and CE.relay_defer(job):     # 회차 5M — 늦은 좌석이 있으면 릴레이를 합류 뒤로(값 칸 r5m.relay_after_late)
        _log(f"[{job_id}] ①' 막힘 릴레이 — 늦은 좌석 합류 뒤로 미룸({', '.join(job['_late_join'])})")
    elif job.get("kind_used"):                     # 회차 5L — Research 막힘 릴레이(kind 없으면 건너뜀 · 끄면 호출 0)
        try:
            ri = CM.r5l_relay(job)
            if ri and ri.get("items") is not None:
                _log(f"[{job_id}] ①' 막힘 릴레이 — " + job['stages'][-1]['note'])
        except Exception as e:
            job["r5l_err"] = f"릴레이 예외 {type(e).__name__}: {e}"[:200]
            _log(f"[{job_id}] {job['r5l_err']}")
    _after_answers(job)


def _wait_answers(job):
    """① 답변 대기 — 「중지」·「지금까지 온 답으로 검증 진행」·자동 처리(다른 엔진이 모두 끝난 뒤 N분)를 여기서 본다."""
    fired, give_up, killed = False, None, set()
    while True:
        with LOCK:
            running = [k for k in job["engines"] if job["results"][k]["status"] == "running"]
            ends = [job["results"][k].get("end") or 0 for k in job["engines"]
                    if job["results"][k]["status"] != "running"]
        if not running:
            return
        stop_all = "cancel" if job.get("cancel") else ("proceed" if job.get("proceed") else "")
        if stop_all:
            for k in running:
                cx = job["_ctx"].get(k)
                if cx is not None:
                    cx.request(stop_all)
                    if stop_all == "cancel" and k not in killed:
                        killed.add(k)
                        cx.kill()
                if cx is None or not cx.stoppable:
                    _synth(job, k, stop_all)
            # 프로세스 엔진은 스스로 끝내고 회수한다(ⓐ 최대 120초). 그래도 안 끝나면 기다리지 않는다.
            give_up = give_up or time.time() + (20 if stop_all == "cancel" else QUICK_RESUME_SEC + 60)
            if time.time() > give_up:
                for k in running:
                    _synth(job, k, stop_all)
        if not stop_all and not job.get("_late_join") and CM.early_start_ok(job) and CM.early_ready(job, running):   # 회차 5F(1-1·1-4)
            job["_late_join"] = list(running)
            job.setdefault("timing", {})["early_start"] = round(time.time(), 1)
            _log(f"[{job['id']}] ① 늦은 좌석 합류 길 — " + ", ".join(ENGINE_DEFS[k]["label"] for k in running)
                 + " 를 기다리지 않고 검증대장·반박을 시작(오는 대로 합류 · 상한까지)")
            return
        if ends and not stop_all and len(ends) == len(job["engines"]) - len(running):   # 회차 5D(Q4-2) — 늦은 좌석 상한
            waited = time.time() - max(ends)
            caps = {k: CM.late_cap_sec(job, k) for k in running}
            if all(c and waited >= c for c in caps.values()):
                for k in running:
                    line = CM.late_line(k, waited, caps[k])
                    with LOCK:
                        job.setdefault("late", []).append(dict(seat=k, waited=round(waited, 1), cap=caps[k], line=line))
                        r = job["results"][k]
                        r.update(status="partial", usable=False, late=True, end=time.time(),
                                 sec=round(time.time() - (r.get("t0") or time.time()), 1),
                                 output=f"[{line}]", badge=job["settings"][k] + " · 늦어 제외", fallback=True,
                                 meta=dict(model="", fallback="", notes=[line], warnings=[], badge="", quota="",
                                           stderr_tail=[], net=False, path="", mode=""))
                    _log(f"[{job['id']}] {line}")
                return
        after = _after_min(job)
        if after > 0 and not fired and ends and not stop_all and time.time() - max(ends) >= after * 60:
            fired = True
            job["auto_fired"] = time.time()
            for k in running:
                cx = job["_ctx"].get(k)
                if cx is not None and cx.stoppable:
                    cx.request("auto")
            _log(f"[{job['id']}] 자동 바로 답변 — 다른 엔진이 끝난 뒤 {after:g}분 경과: "
                 + ", ".join(ENGINE_DEFS[k]["label"] for k in running))
        time.sleep(0.5)


def _after_answers(job):
    """② 법제처 사건번호 조회 → ③ 검증대장 → ④ 보고서 → ⑤ 재검토 → 저장. 「이어서 검증·보고서」도 여기로 온다."""
    job_id = job["id"]
    q, t = job["question"], job["timeout"]
    parent = JOBS.get(job.get("parent") or "")
    job["phase"] = "verify"
    ordered = _ordered(job)
    stages = job.setdefault("stages", [])

    # ② 법제처 사건번호 조회 (검증대장의 입력이 되므로 먼저 수행 — 체크를 꺼도 한다)
    oc = law_oc_value(job["cfg"])
    case_md = "OC 키 미설정 — 자동조회 생략"
    t1 = time.time()
    if oc:
        with LOCK:
            job["case_status"] = "running"
        try:
            table = verify_cases(job, oc)
        except Exception as e:
            table = [dict(no="-", engines="", status="조회실패", route="—", date="", court="",
                          title="", id="", note=str(e).replace(oc, "[OC]"), kind="prec")]
        with LOCK:
            job["case_table"] = table
            job["case_status"] = "done"
        case_md = case_table_md(table)
        stages.append(dict(name="② 법제처 사건번호 조회", ran="실행", sec=time.time() - t1,
                           note=f"사건번호 {len(table)}건" + "".join(
                               f" · {k} {sum(1 for r in table if r['status'] == k)}"
                               for k in CASE_MARK if any(r['status'] == k for r in table))))
    else:
        stages.append(dict(name="② 법제처 사건번호 조회", ran="생략", sec=0, note="OC 키 없음"))
    _log(f"[{job_id}] ② 법제처 사건번호 조회 {stages[-1]['ran']} — {stages[-1]['note']}")

    has_answer = any(ok and (out or "").strip() for _, ok, out in ordered)
    skip, skip_why = (False, "")
    if job["verify"] and has_answer and not job.get("_late_join") and not job.get("kind_used"):   # 회차 5L — 종류 질의는 결과 틀이 몫이라 자동 생략 없음
        try:
            skip, skip_why = CM.auto_skip_check(job)          # 회차 5B · STEP 6 — 쉬운 질문의 종합보고서 자동 생략
        except Exception as e:
            skip, skip_why = False, f"자동 생략 판정 예외({type(e).__name__})"
    if skip:
        msg = (f"## 일치 — 보고서 생략\n\n{skip_why} — 검증대장·최종보고서·재검토를 부르지 않았다"
               "(설정 report.auto_skip · 「off」 면 끝까지 돈다).\n\n**답**: "
               + next((out for _, ok, out in ordered if ok and (out or "").strip()), "").strip()[:2000])
        with LOCK:
            job["auto_skipped"] = True
            job["verify_status"], job["verify_output"] = "done", "일치 — 보고서 생략(검증대장 호출 0회)"
            job["report_status"], job["report_output"] = "done", msg
        stages.append(dict(name="③~⑤ 검증대장·보고서·재검토", ran="생략", sec=0, note="일치 — 보고서 생략 · " + skip_why))
        _log(f"[{job_id}] ③~⑤ 일치 — 보고서 생략({skip_why}) · 호출 0회")
        _finish(job)
        return
    if job["verify"] and not has_answer:
        # 범위 17 — 9/30 14:25 건: ChatGPT 시간초과(유일 엔진)인데 빈 [엔진별 답변]으로 검증대장·보고서를 불렀다.
        job["noanswer"] = True
        stages.append(dict(name="③~⑤ 검증대장·보고서·재검토", ran="생략", sec=0,
                           note=f"{NOANS_MARK} — 모든 엔진 실패 또는 본문 0자, 호출 0회"))
        _log(f"[{job_id}] ③~⑤ {NOANS_MARK} — 호출 0회")
    elif job["verify"] and CM.level_of(job) in ("review", "intensive"):     # 회차 5F — 검토·심층 검토(자기 단계)
        if job.get("kind_used") and CM.level_of(job) == "intensive":       # 회차 5L — 익명 상호 평가(심층 · 켰을 때만)
            try:
                if CM.r5l_peer_pass(job, CM._seat_texts(job)) is not None:
                    stages.append(dict(name="③' 익명 상호 평가", ran="실행", sec=job.get("rebut_sec", 0),
                                       note=f"좌석 {len(job.get('rebut') or {})} · 지적 {sum(len(r.get('rows') or []) for r in (job.get('rebut') or {}).values())}건"))
            except Exception as e:
                job["r5l_err"] = f"상호 평가 예외 {type(e).__name__}"
        try:
            CM.level_path(job, CM.level_of(job), q, t, ordered, case_md, oc)
        except Exception as e:
            job["error"] = f"{CM.level_label(job)} 실패({type(e).__name__}: {e})"[:300]
            _log(f"[{job_id}] {job['error']}")
            with LOCK:
                if job.get("report_status") != "done":
                    job["report_status"] = "error"
        _CALL.ctx = None
    elif job["verify"]:
        ccfg = job["cfg"].get("claude")
        sctx = RunCtx(job_id, "verify")          # 「중지」가 검증대장·보고서 호출도 끈다
        job["_ctx"]["verify"] = sctx
        _CALL.ctx = sctx
        # ③ 검증대장 — Claude(Max)가 도구로 원출처 대조
        with LOCK:
            job["verify_status"] = "running"
        rb_th = None
        rb_on = CM.feature_on(job, "rebut") and not job.get("cancel")
        rb_start = CM.feature_opt(job, "rebut_start") if rb_on else ""      # 회차 5E — parallel(5D) · after_verify
        job["rebut_start_used"] = rb_start
        texts = {k: job["results"][k]["output"] for k in job["engines"]
                 if _usable(job["results"][k]) and not job["results"][k].get("late")}
        if rb_on and rb_start != "after_verify":     # 회차 5D(Q1·Q4-3) — 반박 1바퀴를 검증대장과 나란히
            rb_t0 = time.time()
            rb_th = threading.Thread(target=CM.run_rebut, args=(job, texts, "answer"), daemon=True)
            rb_th.start()
            _log(f"[{job_id}] ③' 교차 반박 1바퀴 시작(검증대장과 나란히) — 좌석 {len(texts)}")
        job["_rebut_texts"] = texts
        lw = CM.late_watch_start(job, oc, ccfg, rebut_on=rb_on) if job.get("_late_join") else None    # 회차 5F(1-4) — 늦은 좌석 합류
        job.setdefault("timing", {})["verify_start"] = round(time.time(), 1)
        _log(f"[{job_id}] ③ 검증대장 호출(Claude)")
        t1 = time.time()
        _meta_begin()
        if job.get("_replay_verify") is not None:          # 회차 5E — 시험 경로(저장된 검증대장 · 호출 0)
            ok, ledger = True, job["_replay_verify"]
            _CALL.meta.update(model="재사용", replayed=True)
        elif CM.r5f_on(job, "verify_light") and CM.light_applies(job):   # 회차 5F(1-2) 기계 검증 먼저 · 5G(5-1) 기계 대조 대상이 적은 질문은 종전
            ok, ledger = CM.verify_light(job, q, ordered, case_md, t, ccfg, oc)
        else:
            ok, ledger = verify_pass(q, ordered, case_md, t, ccfg)
        with LOCK:
            job["verify_status"] = "done" if ok else "error"
            job["verify_output"] = ledger
            job["verify_meta"] = call_meta()
        stages.append(dict(name=f"③ 검증대장 ({CM.synth_who(job['verify_meta'])})", ran="실행", sec=time.time() - t1,
                           note=("성공" if ok else "실패") + CM.verify_light_note(job) + CM.light_rule_note(job)))
        job.setdefault("timing", {})["verify_end"] = round(time.time(), 1)
        if ok and oc:
            # 검증대장이 【참조판례】 등에서 새로 끌어온 사건번호도 같은 방식으로 조회해 표에 붙인다(회차 3).
            try:
                more = verify_cases(job, oc, extra_text=ledger,
                                    skip=[r["no"] for r in (job.get("case_table") or [])])
            except Exception:
                more = []
            if more:
                with LOCK:
                    job["case_table"] = (job.get("case_table") or []) + more
                _log(f"[{job_id}]   검증대장 인용 사건번호 {len(more)}건 추가 조회")
        if rb_on and rb_start == "after_verify" and not job.get("cancel"):   # 회차 5E — 검증대장 끝난 뒤 시작
            rb_t0 = time.time()
            rb_th = threading.Thread(target=CM.run_rebut, args=(job, texts, "answer"), daemon=True)
            rb_th.start()
            _log(f"[{job_id}] ③' 교차 반박 1바퀴 시작(검증대장 끝난 뒤) — 좌석 {len(texts)}")
        if rb_th is not None:
            rb_th.join(max(30.0, float(CM.r5d_conf("rebut").get("timeout") or 600) - (time.time() - rb_t0)))
            reb = job.get("rebut") or {}
            job["issues"] = list(job.get("issues") or []) + CM.rebut_issues(job)
            stages.append(dict(name="③' 교차 반박 1바퀴(" + ("검증대장 끝난 뒤" if rb_start == "after_verify" else "검증대장과 나란히") + ")",
                               ran="실행" if reb else "생략",
                               sec=job.get("rebut_sec", time.time() - rb_t0),
                               note=job.get("rebut_skip") or f"좌석 {len(reb)} · 반박 지적 "
                               f"{sum(len(r.get('rows') or []) for r in reb.values())}건 · 검증대장 끝난 뒤 더 기다린 시간 "
                               f"{max(0.0, round(time.time() - t1 - stages[-1]['sec'], 1))}초"))
            _log(f"[{job_id}] ③' {stages[-1]['note']}")
        if lw is not None and not job.get("cancel"):          # 회차 5F(1-4) — 늦은 좌석: 오는 대로 반박·보충 검증·종합에 합류(상한까지)
            t_lj = time.time()
            ordered, ledger, lj_note = CM.late_join_finish(job, lw, ordered, ledger)
            if ok:
                with LOCK:
                    job["verify_output"] = ledger
            stages.append(dict(name="③'' 늦은 좌석 합류", ran="실행", sec=time.time() - t_lj, note=lj_note or "—"))
            _log(f"[{job_id}] ③'' {lj_note}")
        if job.get("_relay_deferred") and not job.get("cancel"):     # 회차 5M — 미룬 막힘 릴레이(늦은 좌석 합류 뒤 · 종합 전)
            _log(f"[{job_id}] ①' 막힘 릴레이(늦은 좌석 합류 뒤) — " + CE.relay_late(job))
        if job.get("cancel"):
            job["stopped"] = True
        else:
            # ④ 최종보고서 + 내부보고서 — 검증된 사실만으로 결론
            with LOCK:
                job["report_status"] = "running"
            note = ""
            if parent:
                note = (f"[스레드 안내] 이 질문은 직전 질문 「{parent['question'][:200]}」에 이어지는 "
                        "후속 질문이다. 최종보고서는 후속 질문에 답하되 필요한 범위에서만 이전 결론을 언급하라.\n\n")
            if CM.r5g_on(job, "unconfirmed_check"):     # 회차 5G(4-2) — 종합 지시문에만 1줄(지시문 공통 4줄 M2 끔 결정 73 그대로)
                note += "[확인 안 된 값 표기] " + CM.CONFIRM_LINE + "\n\n"
            note += CM.attach_partial_rule(job)         # 회차 5J — 부분만 받은 좌석의 그 첨부 관련 주장 = 근거 부족(없으면 빈 글)
            note += CM.synth_frame_rule(job)            # 회차 5K(1-2) — 보고서 틀(절 순서) · 종합 인자 꼴은 종전 그대로(thread_note 로 · 끄면 빈 글)
            if CS.r5o_on(job, "seat_weight"):          # 회차 5O(2-2) — 좌석 성적표 가중(값 칸 기본 끔 · 끄면 이 줄 없음 = 바이트 같음 · 좌석을 빼지 않음)
                _wl, _wo = CS.weight_line(job, list(job["engines"]))
                if _wl:
                    note += _wl
                    _pos = {k: i for i, k in enumerate(_wo)}
                    ordered = [o for _, o in sorted(zip(job["engines"], ordered), key=lambda z: _pos.get(z[0], 99))]
            _log(f"[{job_id}] ④ 보고서 호출(Claude)")
            t1 = time.time()
            _meta_begin()
            r5d_kw = {k: v for k, v in (("rebut_md", CM.rebut_md_for_report(job) if job.get("rebut") else ""),
                                        ("guide", CM.guide_head(job)), ("evidence", CM.feature_on(job, "evidence")),
                                        ("date_md", CM._r5p_date(job))) if v}   # 회차 5P — 날짜 표(켬·날짜 2개 이상일 때만 인자)
            try:                                    # 받는 쪽이 모르는 인자는 건네지 않는다(옛 꼴로 갈아 끼운 종합 함수 — 앞 회차 회귀의 가짜)
                import inspect
                _ps = inspect.signature(final_report).parameters
                if not any(p.kind == p.VAR_KEYWORD for p in _ps.values()):
                    r5d_kw = {k: v for k, v in r5d_kw.items() if k in _ps}
            except (TypeError, ValueError):
                pass
            ok2, report, internal = final_report(q, ordered, ledger if ok else "(검증 실패)",
                                                 t, ccfg, thread_note=note,
                                                 report_cfg=job["cfg"].get("report"), **r5d_kw)   # 회차 5D — 켠 기능만 인자로(끄면 종전 꼴)
            if ok2 and r5d_kw.get("evidence"):                   # 회차 5D(Q2) — 주장별 근거 대조표 · 결론 머리 「⚠ 근거 미확인 n건」
                report, evid = (report.split(CM.EVID_SPLIT, 1) + [""])[:2]
                t2 = time.time()
                try:
                    rows = CM.machine_check_rows(job, CM.evidence_rows(evid, int(CM.r5d_conf("evidence").get("max_rows") or 15)),
                                                 oc, (ccfg or {}).get("mcpdir", ""))
                except Exception as e:
                    rows = []
                    job["evidence_err"] = f"{type(e).__name__}: {e}".replace(oc or "\x00", "[OC]")[:200]
                job["evidence"] = rows
                job["unverified_n"] = CM.unverified_count(rows)
                if CM.r5e_on(job, "evidence_split"):        # 회차 5E — 「기계 확인 실패 m」(먼저)·「기계 확인 안 됨 n」 · 전부 대조 경로 없음이면 표 대신 1줄
                    job["unverified_split"] = CM.unverified_split(rows)
                    report = CM.warn_head_split(report.rstrip(), job["unverified_split"]) + "\n" + CM.evidence_md_split(rows)
                    _note = (f"주장 {len(rows)} · 기계 확인 실패 {job['unverified_split']['failed']} · 안 됨 {job['unverified_split']['not_checked']}"
                             f" · URL {sum(len(r.get('urls') or []) for r in rows)}")
                else:
                    report = CM.warn_head(report.rstrip(), job["unverified_n"]) + "\n" + CM.evidence_md(rows)
                    _note = f"주장 {len(rows)} · 근거 미확인 {job['unverified_n']}"
                stages.append(dict(name="④' 근거 대조표(기계 검증)", ran="실행", sec=time.time() - t2, note=_note))
            if ok2 and CM.r5f_on(job, "attach_check"):         # 회차 5F(1-5) — 첨부와 어긋난 「확보·보유」 단정
                try:
                    job["attach_mismatch"] = CM.attach_check(job, report, CM._seat_texts(job))
                    report = CM.attach_head(report, job["attach_mismatch"])
                except Exception as e:
                    job["attach_err"] = type(e).__name__
            if ok2 and CM.r5g_on(job, "unconfirmed_check"):     # 회차 5G(4-1) — 미확인 값 단정(결론 머리 맨 앞 · 첨부 대조와 같은 자리)
                try:
                    report = CM.unconfirmed_apply(job, report, ledger if ok else "")
                except Exception as e:
                    job["unconfirmed_err"] = type(e).__name__
            with LOCK:
                job["report_status"] = "done" if ok2 else "error"
                job["report_output"] = report
                job["internal_output"] = internal
                job["report_meta"] = call_meta()
            stages.append(dict(name=f"④ 보고서 ({CM.synth_who(job['report_meta'])})", ran="실행", sec=time.time() - t1,
                               note="성공" if ok2 else "실패"))
            # ⑤ 재검토 — 선택한 엔진 1개, 요청 1회 (Claude 는 이미 검증·보고서를 맡았으므로 제외)
            rv = job.get("reviewer") or ""
            if rv in ENGINE_DEFS and rv != "claude" and ok2 and not job.get("cancel"):
                with LOCK:
                    job["review_status"] = "running"
                rcfg = dict(job["cfg"].get(rv) or CFG.get(rv) or {})
                if rv == "pplx":
                    rcfg["research"] = ""           # 심층 조사는 답변 단계에만 — 재검토는 일반 검색 1회
                _log(f"[{job_id}] ⑤ 재검토 호출({ENGINE_DEFS[rv]['label']})")
                t1 = time.time()
                _meta_begin()
                ok3, rev = second_opinion(rv, report, ledger, t, rcfg)
                rmeta = call_meta()
                with LOCK:
                    job["review_status"] = "done" if ok3 else "error"
                    job["review_output"] = rev
                    job["review_by"] = ENGINE_DEFS[rv]["label"]
                    job["review_meta"] = rmeta
                    job["review_badge"] = result_badge(rv, rcfg, rmeta)   # Gemini 한도 소진 표기 등
                stages.append(dict(name=f"⑤ 재검토 ({ENGINE_DEFS[rv]['label']})", ran="실행",
                                   sec=time.time() - t1, note="성공" if ok3 else "실패"))
            else:
                stages.append(dict(name="⑤ 재검토", ran="생략", sec=0,
                                   note="선택 안 함" if not rv else "보고서 실패"))
        _CALL.ctx = None
        if job.get("cancel"):
            job["stopped"] = True
            stages.append(dict(name="「중지」", ran="—", sec=0, note="검증·보고서 도중 중지"))
    else:
        # 체크 끔 — 검증대장·보고서·재검토를 부르지 않는다(회차 3: 호출 0회를 로그로 남긴다).
        stages.append(dict(name="③~⑤ 검증대장·보고서·재검토", ran="생략", sec=0,
                           note="「검증·종합보고서」 체크 끔 — 호출 0회"))
        _log(f"[{job_id}] ③~⑤ {SKIP_MARK} — 체크 끔, 검증대장·보고서·재검토 호출 0회")
    _finish(job)


def _finish(job):
    try:                                         # 회차 5S(12-20 ③) — 종합이 실패로 끝났으면 결과 머리에 사유 1줄(끔 = 아무것도 안 함)
        if CX.master() and CM._truthy(CX.conf("synth").get("fail_head", True)) and job.get("report_status") == "error":
            _why = next((x.strip() for x in str(job.get("report_output") or job.get("error") or "").splitlines() if x.strip()), "") or "사유 기록 없음"
            CX.warn(job, "✗ 종합 실패 — " + _redact(_why)[:220] + " · 좌석 답은 그대로 있다(좌석별 답 · run 폴더)")
    except Exception:
        pass
    if job.get("kind_req"):                      # 회차 5L — 찾기 원장·미확인 · 결정문 점검 · 선례집(kind 없으면 건너뜀)
        try:
            CM.r5l_finish(job)
        except Exception as e:
            job["r5l_err"] = f"마감 예외 {type(e).__name__}: {e}"[:200]
    fname = save_markdown(job)
    job["file"] = fname                     # 회차 5B-1 — run_finish 가 meta.answers_file 에 적도록 먼저(5B 는 늘 빈 값이었다)
    _log(f"[{job['id']}] 저장 {fname}" + ("" if job["verify"] and not job.get("stopped") and not job.get("noanswer")
                                         else " (final 없음)"))
    # 회차 5A — Drive 사본(끝·중지·부분 답 포함). final_* · internal_*(엔진별 원답변 포함) 만 · 실패는 질의를 실패시키지 않는다.
    st = job.get("stamp") or ""
    try:
        _, mnote = mirror_files([f"final_{st}.md", f"internal_{st}.md"])
    except Exception as e:                  # 사본은 덤 — 어떤 예외도 질의를 깨지 않는다
        mnote = f"Drive 사본 실패({type(e).__name__})"
    _log(f"[{job['id']}] {mnote}")
    try:                                    # 회차 5B — run 폴더(meta·좌석·issues·final·items) + 원장 행
        rnote = CM.run_finish(job)
    except Exception as e:
        rnote = f"run 폴더 실패({type(e).__name__})"
    try:                                    # 회차 5K(3-1) — answers final_*.md 를 내보내기와 같은 글로(결과 머리 + 종합 전문 + 이견 + 부록) · Drive 사본 다시
        if CM.answers_final(job):
            mirror_files([f"final_{st}.md"])
    except Exception as e:
        _log(f"[{job['id']}] answers final 5K 실패({type(e).__name__})")
    if rnote:
        _log(f"[{job['id']}] {rnote}")
    try:                                    # 논의를 지식그래프 노트로 — 비공개 볼트에만. 실패해도 답에는 영향이 없다
        rd = job.get("run_dir") or ""
        if rd and os.path.isfile(os.path.join(rd, "meta.json")):
            with open(os.path.join(rd, "meta.json"), encoding="utf-8") as fh:
                mt = json.load(fh)
            gnote = CG.save_run(vault_dir(), CM.view_payload(rd), mt, CM._truthy((CM.load_protocol().get("graph_notes") or {}).get("enabled", True)))
            if gnote:
                _log(f"[{job['id']}] {gnote}")
    except Exception as e:
        _log(f"[{job['id']}] 지식그래프 노트 실패({type(e).__name__}: {e})"[:300])
    with LOCK:
        job["mirror"] = mnote
        job["file"] = fname
        job["phase"] = "done"
        job["done"] = True


def continue_job(job_id):
    """「이어서 검증·보고서」(회차 4A · 범위 13) — 「중지」한 질의의 부분 답변으로 ②~④(⑤)를 진행하고 같은 이름으로 다시 저장."""
    job = JOBS[job_id]
    with LOCK:
        job.update(cancel=False, proceed=False, stopped=False, done=False, continued=True,
                   verify=True, verify_status="idle", report_status="idle", review_status="idle")
    job["stages"].append(dict(name="「이어서 검증·보고서」", ran="—", sec=0, note="중지 뒤 부분 답변으로 진행"))
    _log(f"[{job_id}] 이어서 검증·보고서 — 부분 답변으로 ②~④ 진행")
    _after_answers(job)


# ------------------------------------------------------------------ 웹 서버
app = Flask(__name__)
_ACTIVITY = {"t": time.time()}      # 마지막 HTTP 요청 시각 — 단독 모드 자동 종료(--idle-exit)가 읽는다


@app.before_request
def _touch_activity():
    if request.path != "/api/ping":            # 살았는지 묻는 것은 일이 아니다
        _ACTIVITY["t"] = time.time()

PAGE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>합의부</title>
<!-- 외부 CDN·글꼴 0: 마크다운·거르개·코드 강조는 /static/vendor, 글꼴은 /static/fonts. 색·단추·입력 칸의 공통 모양은 council_render.css -->
<link rel="stylesheet" href="/static/vendor/hljs-github.min.css">
<link rel="stylesheet" href="/static/council_render.css">
<link rel="stylesheet" href="/static/council_graph.css">
<link rel="stylesheet" href="/static/design_tools.css">
<script src="/static/vendor/marked.min.js"></script>
<script src="/static/vendor/purify.min.js"></script>
<script src="/static/vendor/highlight.min.js"></script>
<script src="/static/council_graph.js"></script>
<script src="/static/council_render.js"></script>
<style>
:root{--navy:var(--acc);--navy-deep:var(--ink);--gold:var(--line);--err:var(--bad);--run:var(--warn)}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 var(--ui);word-break:keep-all;overflow-wrap:break-word;-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}
button,input,select,textarea{font:inherit;color:inherit;letter-spacing:inherit}
button{cursor:pointer}
a{color:var(--acc);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
input[type=text],input[type=password],input[type=number],input:not([type]),select{min-height:44px;border:1px solid var(--line);border-radius:10px;background:var(--panel);padding:0 12px;color:var(--ink);max-width:100%}
input[type=checkbox]{width:19px;height:19px;accent-color:var(--acc);margin:0;flex:none}
select:disabled{opacity:.55;cursor:not-allowed}
.dim,.off{opacity:.5}
.col{max-width:860px;margin:0 auto;padding:0 20px}
.gear{min-height:44px;border:1px solid var(--line);background:var(--panel);border-radius:11px;padding:0 16px;font-weight:500;font-size:15px}
.gear:hover{border-color:var(--sub)}
.ico{min-height:36px;border:1px solid var(--line);background:var(--panel);border-radius:8px;font-size:14px;padding:0 11px;color:var(--dim);flex:none}
.ico:hover{color:var(--ink);border-color:var(--sub)}
.sumline{cursor:pointer;color:var(--dim);font-size:15px;min-height:44px;display:flex;align-items:center;gap:8px;list-style:none;width:fit-content;border:0;background:none;padding:0}
.sumline::-webkit-details-marker{display:none}
.sumline::after{content:"";width:7px;height:7px;border-right:1.6px solid;border-bottom:1.6px solid;transform:translateY(-2px) rotate(45deg)}
details[open]>.sumline::after,.sumline.open::after{transform:translateY(2px) rotate(225deg)}

/* 머리 */
.top{display:flex;align-items:center;gap:4px;padding:10px 24px;border-bottom:1px solid var(--soft)}
.top strong{font-size:18px;font-weight:700}
#seatline{color:var(--sub);font-size:15px;margin:0 auto 0 14px}
#seatline b{font-weight:600}
#newq,#backrun{display:none}
body.staged #newq,body.hasrun:not(.staged) #backrun{display:inline-flex}

/* 질문 */
.ask{padding-top:min(7vh,60px)}
.ask h1{font-size:30px;line-height:1.35;margin:0 0 20px;font-weight:700}
body.staged .ask,body.staged #history,body.staged #foot{display:none}
#kindset{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin:0 0 14px}
.kb{text-align:left;min-height:74px;border:1px solid var(--line);background:transparent;border-radius:12px;padding:11px 12px;line-height:1.4;font-size:16px;font-weight:650}
.kb span{display:block;font-size:14px;font-weight:400;color:var(--sub)}
.kb:hover{background:var(--side)}
.kb.sel{background:var(--panel);border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc);color:var(--acc)}
.kset{display:none;background:var(--side);border-radius:14px;padding:12px 18px;margin-bottom:14px;flex-wrap:wrap;gap:10px 18px;align-items:flex-end;font-size:15px}
.kset label,.kset .f{display:grid;gap:4px;color:var(--dim);font-size:14.5px;max-width:100%}
.kset label.w{flex:1 1 260px}.kset label.w input{width:100%}
.kset .say{flex:1 0 100%;color:var(--sub);margin:0;font-size:15px}
.kset .sub{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:flex-end;flex:1 0 100%}
.ask.kind-decision #kdec,.ask.kind-engineers #keng,.ask.kind-design #kdsg,.ask.kind-legal #klegal{display:flex}
.ask textarea{padding:20px 22px 8px;min-height:132px;font-size:17px;resize:vertical}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:8px 10px 10px 12px}
.row .go{margin-left:auto}
.kseg{display:none;background:var(--panel2);border-radius:10px;padding:3px}
.ask.kindmode .kseg{display:flex}
.kseg button{min-height:44px;border:0;background:transparent;border-radius:8px;font-size:15px;font-weight:500;padding:0 14px;color:var(--dim);white-space:nowrap}
.kseg button.sel{background:var(--on2);color:var(--ink);font-weight:600;box-shadow:0 1px 2px rgb(0 0 0/.12)}
#kinfo{margin:10px 4px 0;color:var(--sub);font-size:15px;min-height:24px}
.flist{font-size:15px;color:var(--sub);overflow-wrap:anywhere}
.flist b{color:var(--ink);font-weight:600}
.fnew{color:var(--ok);font-weight:600}
.vf{display:inline-flex;align-items:center;gap:8px;min-height:44px;font-size:15px;cursor:pointer}
#threadlab{margin:4px}
.tq{color:var(--sub);max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.k-adv{display:none}
.ask.kindadv .k-adv{display:block}
.advp{background:var(--side);border-radius:14px;padding:8px 20px;margin-bottom:10px}
.advp>.ln{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;padding:9px 0;border-top:1px solid var(--soft)}
.advp>.ln:first-child{border:0}
.advp .k{width:104px;color:var(--dim);font-size:15px}
#chips{display:flex;flex-wrap:wrap;gap:6px;flex:1;min-width:0}
.chip{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 10px 0 0;cursor:pointer;font-size:15.5px;border-radius:8px}
.chip input{pointer-events:none}
.chip b{font-weight:600}
.chip:not(.avail){opacity:.6}
.chip .nt{color:var(--sub);font-size:14px}
#vfnote{display:none;color:var(--warn);font-size:15px}
#warnline{display:none;margin:14px 0 0;background:var(--warnbg);border-radius:12px;padding:12px 18px;font-size:15.5px}

/* 좌석별 모델과 사고 수준 */
#tuner{display:none;border-top:1px solid var(--soft);padding:12px 0 6px}
#tuner.open{display:block}
.tune-head{font-size:15px;color:var(--sub);margin-bottom:8px}
.trow{display:grid;grid-template-columns:104px minmax(0,1.5fr) minmax(0,1fr) minmax(0,1.2fr);gap:8px;align-items:center;padding:5px 0}
.trow .en{font-weight:650}
.trow input,.trow select{width:100%;font-size:15px}
.trow .mc,.trow .xs{display:flex;gap:8px;min-width:0;flex-wrap:wrap}
.trow .mc>*,.trow .xs>*{flex:1;min-width:7.5em}
.trow .why{grid-column:2/5;font-size:14.5px;line-height:1.65;color:var(--dim)}
.trow .why .sumline{font-size:14.5px;color:var(--sub);min-height:36px}
.trow.link{border-top:1px solid var(--soft);margin-top:6px;padding-top:12px}
.trow details.adv{grid-column:2/5}
.trow .advrow{display:flex;gap:8px;align-items:center}
.ocst{font-size:15px;align-self:center;grid-column:3/5}
.ocst.ok{color:var(--ok)}.ocst.no{color:var(--err)}
#catline,#mdline{font-size:14px!important;color:var(--sub)!important;line-height:1.6}
.tune-foot{display:flex;flex-wrap:wrap;align-items:center;gap:12px;justify-content:flex-end;margin-top:10px}
#tunemsg{color:var(--ok);margin-right:auto;font-size:15px}

/* 지난 기록 */
#history{padding-bottom:30px}
#history h2{font-size:17px;font-weight:650;margin:38px 0 4px;display:flex;flex-wrap:wrap;align-items:center;gap:0 12px}
#history h2 .tb{margin-left:auto;margin-right:-10px;font-weight:500}
.hist{list-style:none;margin:0;padding:0}
.hist li{border-top:1px solid var(--soft)}
.hist li:first-child{border:0}
.hist button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:13px 4px;line-height:1.5;border-radius:8px}
.hist button:hover b{color:var(--acc)}
.hist b{font-weight:550;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:anywhere}
.hist .s{display:block;color:var(--sub);font-size:14.5px}
.hist p{color:var(--sub);margin:12px 4px}
.htag{display:inline-block;font-size:13.5px;line-height:1.5;color:var(--dim);background:var(--panel2);border-radius:6px;padding:0 7px;margin:2px 4px 0 0}
.htag.warn{background:var(--warnbg);color:var(--warn)}

/* 진행과 좌석 답 */
#stage{display:none}
body:not(.staged) #stage{display:none!important}
#qstrip{padding-top:30px;color:var(--sub);font-size:15px}
#qtext{font-size:23px;line-height:1.45;font-weight:700;color:var(--ink);margin-top:2px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden;overflow-wrap:anywhere}
#crprog{background:transparent}
.acts{display:flex;flex-wrap:wrap;gap:10px;padding:18px 0 10px;border-top:1px solid var(--soft)}
#proceed,#stop{display:none}
#stop{color:var(--err)}
.viewbar{display:flex;align-items:center;gap:10px;padding-block:10px;flex-wrap:wrap}
.viewbar .seg button{padding:0 16px}
#tabstrip{display:none;gap:6px;flex-wrap:wrap}
#tabstrip button{min-height:44px;border:0;border-bottom:2px solid transparent;background:transparent;padding:0 10px;display:inline-flex;gap:7px;align-items:center;color:var(--sub)}
#tabstrip button.sel{border-color:var(--acc);color:var(--ink);font-weight:650}
.tdot{width:7px;height:7px;border-radius:50%;background:var(--run)}
.tdot.done{background:var(--ok)}.tdot.error{background:var(--err)}.tdot.partial{background:var(--warn)}.tdot.stopped{background:var(--sub)}
#rvtog{display:none}
body.hasread #rvtog,body.hasrun #rvtog{display:inline-flex}
#readv{display:none}
body.readmode #readv{display:block}
body.readmode :is(#qstrip,#crprog,.acts,#lstage,#savedline),body:is(.readmode,.runmode) :is(#results,#verdict,#wsout,#internalbar,#internal,.viewbar .seg,#tabstrip){display:none!important}
.wide{max-width:1240px;margin:0 auto;padding:0 20px}
#results{margin-top:6px}
#results.mode-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:16px}
#results.mode-split{display:grid;grid-template-columns:repeat(var(--ncols,4),minmax(0,1fr));gap:12px}
#results.mode-tabs{display:block}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;display:flex;flex-direction:column;min-height:120px;min-width:0}
.mode-grid .bd1{max-height:460px}
.mode-split .card{height:calc(100vh - 190px);min-height:420px}
.mode-split .bd1,.mode-tabs .bd1{flex:1;max-height:none}
.mode-tabs .card{display:none}
.mode-tabs .card.active{display:flex;height:calc(100vh - 230px);min-height:420px}
@media(max-width:1000px){#results.mode-split{grid-template-columns:1fr 1fr}.mode-split .card{height:60vh}}
@media(max-width:640px){#results.mode-split{grid-template-columns:1fr}}
.card-h{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid var(--soft);min-width:0;flex-wrap:wrap}
.card-h .nm{font-weight:650;white-space:nowrap}
.mdl{font-size:13.5px;color:var(--sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
.mdl.fb{color:var(--err)}
.card-h .st{font-size:14px;color:var(--sub);margin-left:auto;display:flex;align-items:center;gap:6px;white-space:nowrap;font-variant-numeric:tabular-nums}
.st.done{color:var(--ok)}.st.error{color:var(--err)}.st.partial{color:var(--run)}.st.stopped{color:var(--sub)}
.pulse{width:8px;height:8px;border-radius:50%;background:var(--run);animation:pu 1.1s ease-in-out infinite}
@keyframes pu{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
.bd1{padding:4px 18px 14px;overflow:auto}
button.qa{color:var(--acc);border-color:var(--acc)}
#verdict,#ireport,#ledger,#casecheck,#review,#wsout{display:none;margin-top:16px;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px 24px}
.sect{font-size:18px;font-weight:700;margin:0 0 8px;line-height:1.5}
#internalbar{display:none;margin-top:18px;align-items:center;gap:12px;flex-wrap:wrap}
.ihint,#savedline,#contbar{font-size:15px;color:var(--sub)}
#internal{display:none}#internal.open{display:block}
#savedline{display:none;margin:14px 0;overflow-wrap:anywhere}
#savedline code{font:14px var(--mono)}
#contbar{display:none;margin-top:12px;align-items:center;gap:12px;flex-wrap:wrap}
#lstage{font-size:15.5px;color:var(--dim);margin:4px 0}
.cards .cr-md{font-size:16px}
.cr-md.cr-in table{border-collapse:collapse;width:100%;font:15px/1.6 var(--ui);margin:0 0 1em}
.cr-md.cr-in :is(th,td){border-bottom:1px solid var(--soft);padding:8px 10px;text-align:left;vertical-align:top}
.cr-md.cr-in pre{background:var(--panel2);border-radius:10px;padding:12px;overflow:auto}
.cr-in{overflow-x:auto}
tr.miss td{background:var(--sel)}
.clar{margin-top:12px;border-top:1px solid var(--line);padding-top:10px;font-family:var(--ui);font-size:16px}
.clar .cqt{font-weight:600;margin:12px 0 6px}
.clar .copts{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.clar .copt{border:1px solid var(--line);background:var(--panel);border-radius:10px;min-height:44px;padding:6px 14px;text-align:left}
.clar .copt.sel{border-color:var(--acc);background:var(--sel);font-weight:600}
.clar summary{cursor:pointer;min-height:44px;display:flex;align-items:center;color:var(--sub);font-size:15px}
.clar pre{white-space:pre-wrap;max-height:220px;overflow:auto;font-size:14px}

/* 지난 기록 열기 */
.overlay{display:none;position:fixed;inset:0;background:var(--bg);z-index:30}
.pane{position:absolute;inset:0;display:flex;flex-direction:column}
.pane-h{display:flex;align-items:center;gap:10px;padding:8px 24px;border-bottom:1px solid var(--soft);font-weight:600}
.pane-h #vwname{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.pane-h .gear{margin-left:auto}
.pane-b{flex:1;overflow:auto;min-height:0}
.pane-b.cr-md{padding:10px max(20px,calc(50% - 400px)) 60px}
#foot{margin-top:10px;font-size:14px;color:var(--sub);border-top:1px solid var(--soft);padding:6px 0 50px}
.stline{margin:4px 0;overflow-wrap:anywhere}.stline b{color:var(--dim);font-weight:600}
.stline .ok{color:var(--ok)}.stline .no{color:var(--err)}
@media (max-width:799px){
 .top{padding:6px 8px 6px 20px}.top .tb{padding:0 10px}#seatline{margin-left:10px;font-size:14px}
 .ask{padding-top:26px}.ask h1{font-size:25px}
 #kindset{grid-template-columns:1fr 1fr}
 .ask textarea{padding:16px 16px 8px}
 .kseg{flex:1 0 100%}.kseg button{flex:1;padding:0 6px}
 .advp{padding:8px 16px}.advp .k{width:100%}
 .trow{grid-template-columns:1fr}.trow>*,.trow .why,.trow details.adv,.ocst{grid-column:1/-1!important}
 .pane-h{padding:6px 12px 6px 20px}
 #verdict,#ireport,#ledger,#casecheck,#review,#wsout{padding:16px}
}
@media print{.top,.viewbar,.pane-h,.ask,#history,#foot{display:none!important}.overlay,.pane,.pane-b{position:static;overflow:visible}}
</style>
</head>
<body>
<header class="top"><strong>합의부</strong><span id="seatline">좌석 확인 중</span>
  <button class="tb" id="newq" type="button">새 질문</button>
  <button class="tb" id="backrun" type="button">보던 질문으로</button>
  <span id="viewmenu"></span>
  <button class="tb" id="quit" type="button" title="앱(8787)과 이 앱이 띄운 Perplexity 서버(pwm api · 8080)를 끕니다">종료</button></header>

<main>
  <section class="ask col">
    <h1>무엇을 물어볼까요?</h1>
    <div class="kindbar" id="kindbar">
      <div id="kindset" role="group" aria-label="종류">
      <button class="kb" data-k="research" type="button" title="출처를 달아 찾고, 막힌 것은 다른 좌석이 이어 찾습니다. 못 찾은 것은 따로 적습니다.">Research<span>자료와 출처 찾기</span></button>
      <button class="kb" data-k="decision" type="button" title="선택지 표, 권고, 반대 의견, 되돌리는 법을 담은 결정문을 씁니다. 다수결로 정하지 않습니다.">Decision<span>선택지 비교, 권고</span></button>
      <button class="kb" data-k="engineers" type="button" title="사본에서 고치고 기계로 검증한 뒤 가장 나은 안을 패치로 냅니다. 원 저장소에는 쓰지 않습니다.">Engineers<span>코드 고치기, 검증</span></button>
      <button class="kb" data-k="design" type="button" title="좌석이 시안을 내고, 이름을 가린 채 심사해 고릅니다.">Design<span>시안 공모, 심사</span></button>
      <button class="kb" data-k="legal" type="button" title="양쪽 대리인과 재판부 3인이 서면 공방과 판결, 항소심까지 되풀이합니다. 결과의 분포는 실제 승소 가능성이 아닙니다.">Legal<span>모의재판, 대응전략</span></button>
      <button class="kb sel" data-k="" type="button"><i style="font-style:normal">직접 설정</i><span>좌석과 단계 고르기</span></button>
      </div>
      <div class="kset" id="kdec">
        <label>되돌릴 수 있나<select id="kd-rev"><option>예</option><option selected>비용 큼</option><option>아니오</option></select></label>
        <label>미치는 범위<select id="kd-scope"><option>파일 1</option><option selected>과제</option><option>여러 창</option><option>사람</option></select></label>
        <label>중요도<select id="kd-stk"><option>낮음</option><option selected>보통</option><option>높음</option></select></label>
        <button class="gear" id="kd-go" type="button" title="언어모델을 부르지 않고 규칙표로 봅니다. 부르지 않음, 선례 따름, 빠른 2좌석, 정식 소집 가운데 하나가 나옵니다.">합의부를 부를 일인지 보기</button></div>
      <div class="kset" id="keng">
        <label class="w">고칠 대상<input id="k-target" placeholder="서버 경로. 비우면 첨부 파일이나 빈 폴더" title="합의부는 사본만 고칩니다. 원 저장소에는 쓰지 않습니다."></label>
        <label class="w">검증 명령<input id="k-vcmd" placeholder="예: python -m pytest -q" title="대상의 맨 위 폴더에서 돕니다. 비우면 분야 기본값을 씁니다."></label>
        <label>분야<select id="k-pack"><option value="coding">코딩</option><option value="analysis">공학 분석</option><option value="media">영상</option></select></label></div>
      <div class="kset" id="kdsg">
        <label>산출 꼴<select id="k-form"><option value="">브리프대로</option><option value="svg">SVG(아이콘·로고)</option><option value="html">HTML(카드·화면 한 장)</option><option value="image">이미지(생성)</option><option value="video">영상</option><option value="pptx">발표 자료(PPTX)</option></select></label>
        <label>방식<select id="k-dmode" title="기획만 = 영상 제안과 반론에서 종료. 생성 없음 · 원화 한 장 = agy 구독으로 새 그림과 독립 검수 · 팀 제작 = 좌석들이 기획·감독·컷 분담·검수를 나눠 맡아 이미지·영상 하나를 함께 만든다(이미지·영상만) · 공모 = 좌석마다 따로 출품해 겨룬다"><option value="">알아서</option><option value="prepro">영상 기획만</option><option value="keyart">agy 원화 한 장</option><option value="team">팀 제작</option><option value="contest">공모</option></select></label>
        <label>비율<select id="k-asp" title="영상 기획, 원화와 팀 제작에서 씁니다."><option value="">알아서</option><option>1:1</option><option>9:16</option><option>16:9</option></select></label>
        <span id="k-contest" class="f">좌석마다 낼 시안<select id="k-ent" aria-label="좌석마다 낼 시안 수"><option>1</option><option selected>2</option><option>3</option></select></span>
        <div id="k-pre" class="sub" hidden>
          <label>전체 길이(초)<input id="k-total" type="number" min="1" max="180" step="0.001" value="10" style="width:7em"></label>
          <label>기획 단계<select id="k-planphase"><option value="pitch">새 기획</option><option value="review">수정안 재심</option></select></label>
          <span id="k-exclude" class="f" hidden>뺄 작성 좌석<input id="k-authors" aria-label="재심에서 제외할 좌석" placeholder="예: claude+codex" style="width:11em"></span>
          <label class="w">공개 조사어<input id="k-topic" maxlength="120" placeholder="선택. 공개해도 되는 낱말만" title="적으면 Perplexity에 이 낱말만 따로 묻습니다. 비공개 정보는 적지 마세요."></label>
          <p class="say">Gemini가 촬영을 설계하고 Perplexity가 반증합니다. 그림과 영상은 만들지 않습니다.</p></div>
        <p id="k-art" class="say" hidden>공개해도 되는 묘사만 적어 주세요. agy 구독으로 1장을 그리고 Claude와 Codex가 확인합니다. 자동으로 채택하지 않습니다.</p></div>
      <div class="kset" id="klegal">
        <label>사건<select id="k-lform"><option value="civil">민사(원고 vs 피고)</option><option value="criminal">형사(검사 vs 변호인)</option><option value="admin">행정(원고 vs 행정청)</option></select></label>
        <label>우리 편<select id="k-lside" title="대응전략을 이 편 기준으로 씁니다."><option value="양쪽">양쪽</option><option value="원고">원고·검사</option><option value="피고">피고·변호인</option></select></label>
        <label>되풀이 횟수<select id="k-lrep" title="역할과 좌석을 돌려 가며 되풀이합니다."><option>1</option><option>2</option><option selected>3</option><option>5</option></select></label>
        <label>심급<select id="k-linst"><option value="appeal" selected>1심+항소심</option><option value="first">1심만</option></select></label>
        <label>검토 방식<select id="k-lmode"><option value="trial">모의재판</option><option value="review">서면 검토(M3·M7·M9 그대로)</option></select></label>
        <label>가명화<select id="k-lpz" title="켜면 외부 좌석에는 가명본만 가고 복원표는 이 기기에만 남습니다."><option value="1" selected>켬</option><option value="0">끔(지어낸 사안만)</option></select></label>
        <p class="say" id="k-lest"></p></div>
    <section id="design-tools" aria-label="Design 도구 준비" hidden>
      <div class="dt-top">
        <strong>도구 준비</strong>
        <select id="dt-task" aria-label="도구 추천 기준" title="추천만 바뀝니다. 제작 방식은 위에서 선택하세요.">
          <option value="auto">작업 자동 판별</option><option value="blog">블로그</option>
          <option value="vlog">촬영 편집</option><option value="promo">홍보 영상</option>
          <option value="post">게시 전 검토</option><option value="general">일반 디자인</option>
        </select>
        <button id="dt-check" type="button" title="현재 설명과 선택 항목만 합의부 서버에서 검사합니다. 자료 첨부나 회의는 없습니다.">입력 내용으로 점검</button>
        <span id="dt-kind">선택 항목만 확인</span>
      </div>
      <details id="dt-details">
        <summary><span id="dt-summary" role="status" aria-live="polite">준비 상태 확인</span></summary>
        <div id="dt-body"></div>
      </details>
    </section>
    <div class="comp">
      <textarea id="q" aria-label="질문" placeholder="예: 선하증권의 물권적 효력에 관한 대법원 판례의 흐름을 정리해 줘"></textarea>
      <div class="row">
        <button class="tb" type="button" onclick="document.getElementById('fin').click()">파일 첨부</button>
        <input type="file" id="fin" multiple hidden onchange="doUpload(this.files)">
        <span class="kseg" id="kdepth" role="group" aria-label="깊이"><button data-d="review" type="button">빠름</button><button data-d="deep" type="button" class="sel">심화</button><button data-d="intensive" type="button">심층</button></span>
        <span id="filelist" class="flist"></span>
        <button class="go" id="go" type="button" title="Ctrl+Enter로도 보냅니다">보내기</button>
      </div>
    </div>
    <label class="vf" id="threadlab" style="display:none">
      <input type="checkbox" id="thread" checked> 앞 질문에 이어서 묻기
      <span id="threadq" class="tq"></span>
      <button class="ico" type="button" onclick="newTopic()" title="앞 질문의 맥락을 버립니다">새 주제로</button></label><span id="threadnone"></span>
    <p id="kinfo" role="status"></p>
    <button class="sumline" id="kmore" type="button" aria-expanded="false" aria-controls="advp">좌석과 모델 고르기</button>
    </div>
    <div class="k-adv"><div class="advp" id="advp">
      <div class="ln"><span class="k">좌석</span><span id="chips"></span></div>
      <div class="ln"><label class="k" for="level">검토 수준</label><select id="level" title="종류를 고르면 깊이 단추를 따릅니다.">
        <option value="">심화 검토(기본)</option>
        <option value="review">검토(빠른 판단)</option>
        <option value="intensive">심층 검토(다회 토의)</option>
      </select></div>
      <div class="ln"><label class="k" for="reviewer">재검토</label><select id="reviewer" title="종합 답변을 고른 좌석이 한 번 더 봅니다. 그 좌석의 사용량을 1회 씁니다.">
        <option value="">없음</option>
        <option value="codex">ChatGPT</option>
        <option value="gemini">Gemini</option>
        <option value="pplx">Perplexity</option>
      </select></div>
      <div class="ln"><label class="k" for="timeout">제한 시간</label><select id="timeout" title="ChatGPT가 15분을 넘긴 일이 있어 30분이 기본입니다.">
        <option value="300">5분</option>
        <option value="600">10분</option>
        <option value="900">15분</option>
        <option value="1800" selected>30분</option>
      </select></div>
      <div class="ln"><span class="k">그 밖</span>
        <label class="vf" title="끄면 답변과 법제처 사건번호 조회만 합니다."><input type="checkbox" id="verify" checked>검증과 종합 보고서</label>
        <label class="vf"><input type="checkbox" id="wswrite">파일 생성 허용</label>
        <button class="gear" id="gear" type="button">좌석별 모델과 사고 수준</button>
        <span id="vfnote">검증과 보고서를 건너뜁니다. 답변과 사건번호 조회만 합니다.</span></div>
      <div id="tuner">
        <div class="tune-head">이번 질문에 쓸 설정입니다. 좌석마다 다르게 정할 수 있습니다.</div>
        <div id="tunerows"></div>
        <div class="why" id="catline"></div>
        <div class="tune-foot"><span id="tunemsg" role="status"></span>
          <button class="gear" type="button" onclick="saveAsDefault()">지금 값을 기본으로 저장</button></div>
      </div>
    </div></div>
  </section>

  <div id="stage">
    <div class="col">
      <div id="qstrip">질문<div id="qtext"></div></div>
      <div id="warnline"></div>
      <div id="crprog"></div>
      <div class="acts">
        <button class="ghost" id="proceed" type="button" title="아직 답하는 좌석에 지금까지 조사한 것으로 답하게 하고 검증과 종합으로 넘어갑니다">지금까지 온 답으로 검증 진행</button>
        <button class="ghost" id="stop" type="button" title="이 질문이 띄운 엔진만 끕니다. 그때까지의 답은 내부 기록에 남습니다">중지</button>
      </div>
    </div>
    <div class="viewbar col">
      <div class="seg" role="group" aria-label="좌석 답 배치">
        <button type="button" data-v="grid">그리드</button>
        <button type="button" data-v="split">나란히</button>
        <button type="button" data-v="tabs">탭</button>
      </div>
      <div id="tabstrip"></div>
      <button class="tb" id="rvtog" type="button" onclick="toggleRead()">좌석 비교 보기</button>
    </div>
    <div id="readv"></div>
    <div class="wide cards">
    <div id="results" class="mode-grid"></div>
    <section id="wsout">
      <h2 class="sect">작업 폴더 파일</h2>
      <div class="cr-md cr-in" id="wsbody"></div>
    </section>
    <section id="verdict">
      <h2 class="sect">종합 답변</h2>
      <div class="cr-md cr-in" id="rbody">기다리는 중</div>
    </section>
    <div id="internalbar">
      <button class="gear" id="intbtn" type="button" onclick="toggleInternal()">내부 자료 보기</button>
      <span class="ihint" id="ihint"></span>
    </div>
    <div id="internal">
    <section id="ireport">
      <h2 class="sect">내부 보고서: 근거 대조와 좌석 간 견해차</h2>
      <div class="cr-md cr-in" id="ibody">기다리는 중</div>
    </section>
    <section id="ledger">
      <h2 class="sect">검증대장: 원출처 대조</h2>
      <div class="cr-md cr-in" id="vbody">기다리는 중</div>
    </section>
    <section id="casecheck">
      <h2 class="sect">판례 사건번호 확인: 법제처, korean-law MCP, 볼트 색인</h2>
      <div class="cr-md cr-in" id="cbody">기다리는 중</div>
    </section>
    <section id="review">
      <h2 class="sect" id="rvtitle">재검토 의견</h2>
      <div class="cr-md cr-in" id="rvbody">기다리는 중</div>
    </section>
    </div>
    <div id="savedline">저장한 파일: <code id="savedfile"></code></div>
    <div id="contbar"><button class="gear" id="contbtn" type="button" onclick="continueJob()">이어서 검증·보고서</button>
      <span>중지한 질문입니다. 그때까지 온 답으로 사건번호 조회와 검증, 보고서를 이어서 할 수 있습니다.</span></div>
    </div>
  </div>

  <section id="history" class="col">
    <h2>지난 기록 <button class="tb" type="button" id="histsw" onclick="loadFiles()">저장된 파일로 보기</button></h2>
    <ul class="hist" id="histbody"></ul>
  </section>
  <div class="col"><details id="foot"><summary class="sumline">연결과 기동 상태</summary><div id="footin"></div></details></div>
</main>

<div id="viewer" class="overlay" role="dialog" aria-modal="true" aria-labelledby="vwname"><div class="pane">
  <div class="pane-h"><span id="vwname"></span><span class="mdl" id="vwmdl"></span>
    <button class="gear" type="button" id="vwclose" onclick="closeOv('viewer')">닫기</button></div>
  <div class="pane-b" id="vwbody"></div>
</div></div>

<script>
const $=s=>document.querySelector(s);
const esc=t=>t.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const md=t=>(window.CR?CR.md(t):'<pre style="white-space:pre-wrap">'+esc(String(t||''))+'</pre>');   // 회차 5K — 거른 HTML(DOMPurify) · 부품 없으면 글자 그대로
let ENG={},jobId=null,timer=null,jobStart=0,curEngines=[],BADGE={},VIEW='grid',TAB=null;
let LAST=null;   // 직전 완료 작업 {id, question} — 이어서 질문의 부모
let WS=null;     // 현재 작업 폴더 id
// 회차 5K — 읽기 보기(끝난 뒤 기본 · 고른 보기는 브라우저에 기억)
function readPref(){try{return localStorage.getItem('cr_view')||'read'}catch(e){return 'read'}}
function rvLabel(){const c=document.body.classList;$('#rvtog').textContent=jobId?(c.contains('runmode')?'좌석 답 자세히 보기':'진행만 보기'):(c.contains('readmode')?'좌석 비교 보기':'결과로 돌아가기');}
function applyRead(on){document.body.classList.remove('runmode');document.body.classList.toggle('readmode',on);rvLabel();}
function toggleRead(){if(jobId){document.body.classList.toggle('runmode');rvLabel();return;}     // 도는 중에는 진행 ↔ 좌석 답
  const on=!document.body.classList.contains('readmode');try{localStorage.setItem('cr_view',on?'read':'compare')}catch(e){}applyRead(on);}
// 읽기 화면의 「이어서 묻기」. 지금 도는 질문이 없으면 이 화면에서 새 질문의 진행을 바로 보인다.
function appFollow(rid,q,cb){fetch('/api/followup/'+encodeURIComponent(rid),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,caller:{via:'screen',window:'읽기 화면'}})})
  .then(r=>r.json()).then(async d=>{if(!d.job||jobId)return cb(d);let j={};try{j=await (await fetch('/api/status/'+d.job)).json()}catch(e){}
    cb(d);closeOv('viewer');startStage(d.job,Object.keys(j.results||{}).filter(k=>ENG[k]),q,true,{},'');window.scrollTo(0,0);},()=>cb({error:'통신 실패'}));}
function crLabels(){const o={};for(const[k,v]of Object.entries(ENG||{}))o[k]=(v&&v.label)||k;return o;}
async function showRead(id){
  if(!window.CR)return;
  const el=$('#readv');
  const v=await CR.load(el,id,{menu:false,onFollow:appFollow,onResynth:(rid,btn)=>{fetch('/api/resynth/'+rid,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
      .then(r=>r.json()).then(d=>{if(d.job){btn.textContent='다시 종합하고 있습니다. 끝나면 지난 기록에 나옵니다.';loadHistory();}else btn.textContent='다시 종합하지 못했습니다: '+(d.error||'');});}});
  if(!v){document.body.classList.remove('hasread');applyRead(false);return;}
  document.body.classList.add('hasread');applyRead(readPref()==='read');
}
let SHOWN=null;  // 화면에 보이는 작업 id(끝난 뒤에도 — 「이어서 검증·보고서」·되물음 재질의용) · 회차 4A
let BAD={},CXU=null,PQ=null,CLAR={};   // 실행 불가 모델 · Codex 주간 사용량 · Perplexity 잔량 · 되물음 선택

async function doUpload(files){
  if(!files||!files.length)return;
  const fd=new FormData();
  for(const f of files)fd.append('files',f);
  if(WS)fd.append('ws',WS);
  $('#filelist').textContent='업로드 중…';
  try{
    const r=await fetch('/api/upload',{method:'POST',body:fd});
    const d=await r.json();WS=d.ws;renderFiles(d.files);
    if(d.files.length&&!$('#wswrite').checked)$('#wswrite').checked=true;
  }catch(e){$('#filelist').textContent='업로드 실패';}
  $('#fin').value='';
}
function renderFiles(files){
  const el=$('#filelist');
  if(!files||!files.length){el.textContent='';return}
  el.innerHTML='첨부 <b>'+files.length+'</b>건: '+
    files.map(f=>esc(f.name)).join(', ')+
    ' &nbsp;<button class="ico" onclick="clearWs()">비우기</button>';
}
function clearWs(){WS=null;$('#filelist').textContent='';$('#wswrite').checked=false;}
function wsTable(files,ws){
  const made=files.filter(f=>f.created),kept=files.filter(f=>!f.created);
  let h='';
  if(made.length){
    h+='<p><span class="fnew">새로 생성된 파일 '+made.length+'건</span></p><ul>';
    for(const f of made)h+=`<li><a href="/api/wsfile?ws=${encodeURIComponent(ws)}&name=${encodeURIComponent(f.name)}">${esc(f.name)}</a> — ${(f.size/1024).toFixed(1)} KB</li>`;
    h+='</ul>';
  }
  if(kept.length){
    h+='<p>첨부 파일 '+kept.length+'건</p><ul>';
    for(const f of kept)h+=`<li><a href="/api/wsfile?ws=${encodeURIComponent(ws)}&name=${encodeURIComponent(f.name)}">${esc(f.name)}</a> — ${(f.size/1024).toFixed(1)} KB</li>`;
    h+='</ul>';
  }
  return h||'<p>파일 없음</p>';
}
try{VIEW=localStorage.getItem('maiview')||'grid'}catch(e){}

// Codex 주간 사용량(%) — 세션 기록의 rate_limits(호출 0회) · 회차 4A
function cxuText(u){
  if(!u||u.used==null)return '';
  const r=u.resets_at?new Date(u.resets_at*1000):null;
  return `주간 ${Math.round(u.used)}%`+(r?` (초기화 ${r.getMonth()+1}/${r.getDate()} ${String(r.getHours()).padStart(2,'0')}:${String(r.getMinutes()).padStart(2,'0')})`:'');
}
function chipUsage(){
  const c=$('#cu-codex');if(c){c.textContent=CXU&&CXU.used!=null?' · '+cxuText(CXU):'';}
  const p=$('#cu-pplx');if(p){p.textContent=PQ&&!PQ.error?` · Pro Search ${PQ.pro} · DR ${PQ.research??'?'}`:'';}
  const w=$('#cxu');if(w)w.textContent=CXU&&CXU.used!=null?cxuText(CXU):'확인 불가 — '+((CXU||{}).error||'세션 기록 없음');
}
async function init(){
  const r=await fetch('/api/engines');const d=await r.json();ENG=d.engines;
  BAD=d.bad_models||{};CXU=d.codex_usage||null;
  const box=$('#chips');box.innerHTML='';let avail=0;
  for(const[k,e]of Object.entries(ENG)){
    const lab=document.createElement('label');
    lab.className='chip'+(e.available?' avail on':'');lab.tabIndex=0;
    lab.innerHTML=`<input type="checkbox" value="${k}" tabindex="-1" ${e.available?'checked':''}>
      <b>${e.label}</b><span class="nt">${e.note}<span class="usage" id="cu-${k}"></span></span>`;
    lab.title=e.available?'사용 가능':'미설치 또는 미설정';
    lab.onclick=ev=>{ev.preventDefault();const c=lab.querySelector('input');
      c.checked=!c.checked;lab.classList.toggle('on',c.checked);markTuner();};
    lab.onkeydown=ev=>{if(ev.key===' '||ev.key==='Enter'){ev.preventDefault();lab.click();}};
    box.appendChild(lab);if(e.available)avail++;
  }
  $('#seatline').innerHTML=avail===Object.keys(ENG).length?`좌석 ${avail}개 모두 쓸 수 있음`:`좌석 ${Object.keys(ENG).length}개 중 <b>${avail}개</b> 쓸 수 있음`;
  chipUsage();
  if(ENG.pplx&&ENG.pplx.available)loadPplxQuota();
  renderFoot(d);
  document.querySelectorAll('.viewbar .seg button').forEach(b=>{
    b.classList.toggle('sel',b.dataset.v===VIEW);
    b.onclick=()=>setView(b.dataset.v);});
  loadConfigForm();loadHistory();
}

// 하단 상태줄(회차 3) — 실행기(MultiAI.bat)의 4엔진 점검 결과(창이 닫히므로 여기에) + 자원별 쓰이는 단계
function renderFoot(d){
  const L=d.launch||null,R=d.resources||[];
  let h='';
  if(L&&L.lines&&L.lines.length){
    h+=`<div class="stline"><b>기동 점검</b> (MultiAI.bat · ${esc(L.at||'')}): `
      +L.lines.map(x=>`<span class="${x.ok?'ok':'no'}">${x.ok?'✓':'✗'}</span> ${esc(x.text)}`).join(' · ')+'</div>';
  }else{
    h+='<div class="stline"><b>기동 점검</b>: 기록 없음 — MultiAI.bat 으로 띄우면 4엔진 로그인 상태가 여기에 보입니다.</div>';
  }
  if(d.gemini_quota)h+=`<div class="stline"><span class="no">⚠</span> ${esc(d.gemini_quota)}</div>`;
  h+='<div class="stline"><b>자원 연동</b> — 각 자원이 쓰이는 단계 (① 답변 · ② 법제처 사건번호 조회 · ③ 검증대장 · ④ 보고서 · ⑤ 재검토)</div>';
  for(const x of R)h+=`<div class="stline">· <span class="${x.ok===false?'no':'ok'}">${x.ok===false?'✗':(x.ok?'✓':'–')}</span> <b>${esc(x.name)}</b> — ${esc(x.use)}</div>`;
  h+=`<div class="stline">저장 위치: ${esc(d.save_dir||'')}</div>`;
  $('#footin').innerHTML=h;
}
function selected(){return [...document.querySelectorAll('#chips input:checked')].map(i=>i.value)}

function setView(v){
  VIEW=v;try{localStorage.setItem('maiview',v)}catch(e){}
  document.querySelectorAll('.viewbar .seg button').forEach(b=>b.classList.toggle('sel',b.dataset.v===v));
  const res=$('#results');
  res.className='mode-'+v;
  res.style.setProperty('--ncols',curEngines.length||4);
  $('#tabstrip').style.display=v==='tabs'?'inline-flex':'none';
  if(v==='tabs'&&curEngines.length){activateTab(TAB&&curEngines.includes(TAB)?TAB:curEngines[0]);}
  else document.querySelectorAll('#results .card').forEach(c=>c.classList.remove('active'));
}
function activateTab(k){
  TAB=k;
  document.querySelectorAll('#tabstrip button').forEach(b=>b.classList.toggle('sel',b.dataset.k===k));
  document.querySelectorAll('#results .card').forEach(c=>c.classList.toggle('active',c.id==='c-'+k));
}

async function go(){
  const q=$('#q').value.trim();const eng=selected();
  if(!q){$('#q').focus();return}
  if(!eng.length){alert('엔진을 하나 이상 선택하세요.');return}
  $('#go').disabled=true;$('#go').textContent='답하는 중';
  const body0={question:q,engines:eng,settings:collectTuner(),
      parent:(LAST&&$('#thread').checked)?LAST.id:'',
      ws:WS||'', ws_write:$('#wswrite').checked,
      verify:$('#verify').checked,reviewer:$('#verify').checked?$('#reviewer').value:'',
      level:$('#verify').checked?$('#level').value:'',
      timeout:+$('#timeout').value,via:'화면'};
  if(KIND){delete body0.verify;delete body0.reviewer;Object.assign(body0,{kind:KIND,kind_reason:'화면 — 사용자가 고름',level:KDEPTH});}   // 회차 5L
  if(KIND==='engineers'){const tg=$('#k-target').value.trim(),vc=$('#k-vcmd').value.trim();   // 회차 5M — 대상(경로 · 비우면 첨부) · 검증 명령 · 분야 팩
    if(tg)body0.target=tg;if(vc)body0.verify_cmd=vc;body0.pack=$('#k-pack').value;}
  if(KIND==='design'){if($('#k-form').value)body0.design_form=$('#k-form').value;body0.entries=+$('#k-ent').value;
    if($('#dt-task').value!=='auto')body0.design_task=$('#dt-task').value;
    if($('#k-dmode').value)body0.design_mode=$('#k-dmode').value;if($('#k-asp').value)body0.studio={aspect:$('#k-asp').value};
    if(body0.design_mode==='keyart'){
      body0.design_form='image';delete body0.entries;delete body0.parent;
    }
    if(body0.design_mode==='prepro'){
      body0.design_form='video';body0.studio={...body0.studio,total:+$('#k-total').value};
      if($('#k-planphase').value==='review'){
        body0.studio.phase='review';body0.studio.authors=$('#k-authors').value.trim();
      }
      const topic=$('#k-topic').value.trim();
      if(topic)body0.studio.topic=topic;
      delete body0.entries;delete body0.parent;
    }
  }
  if(KIND==='legal'){body0.legal={form:$('#k-lform').value,side:$('#k-lside').value,repeats:+$('#k-lrep').value,   // 회차 5N
      instance:$('#k-linst').value,track:$('#k-lmode').value,pseudo:$('#k-lpz').value==='1'};
    if(!body0.legal.pseudo)body0.legal.pseudo_off_reason='화면 — 사용자가 끔(지어낸 사안)';
    const e=legalEstN();if(body0.legal.legal_mode==='trial'&&e.calls>=30&&!confirm(legalEstLine()+'\n무거운 설정입니다 — 무인으로 돌립니다(창을 닫아도 서버에서 끝까지 돈다 · 지난 기록에서 결과). 계속할까요?')){
      $('#go').disabled=false;$('#go').textContent='보내기';return}}
  const r=await fetch('/api/ask',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body0)});
  const d=await r.json();
  if(d.design_tools&&KIND==='design')window.designTools?.submitted(d.design_tools);
  if(d.error){alert(d.error);$('#go').disabled=false;$('#go').textContent='보내기';return}
  // 심층 조사 + 제한 30분 미만이면 경고 한 줄(차단은 하지 않음) — 회차 4A
  const tsec=+$('#timeout').value,cm=($('#t-codex-mode')||{}).value||'fast';
  let warn=(eng.includes('codex')&&cm==='deep'&&tsec<1800)
    ?`⚠ ChatGPT 「심층 조사」는 10~20분 걸립니다 — 제한 ${tsec/60}분이면 끝나기 전에 끊길 수 있습니다(소프트 기한에 「바로 답변」으로 미완 답변을 회수합니다).`:'';
  // 회차 5B-1 — 좌석은 서버가 정한다(Perplexity 는 빼도 서버가 넣는다 · 사용자 결정)
  if(d.pplx_auto)warn=(warn?warn+' · ':'')+'Perplexity 자동 추가 — 호출자가 뺌(사용자 결정 · 합의부는 Perplexity 를 빼지 않습니다)';
  if(d.kind_note)warn=(warn?warn+' · ':'')+d.kind_note;
  if(KIND==='design')warn=(warn?warn+' · ':'')+'ⓘ 끝나면 갤러리 — /gallery/'+d.job;                                  // 회차 5M
  if(KIND==='engineers')warn=(warn?warn+' · ':'')+'ⓘ 결과 = 패치(run 폴더 work/adopted.diff) — 원 저장소에는 쓰지 않음';
  if(KIND==='legal')warn=(warn?warn+' · ':'')+'ⓘ 모의재판 분포는 실제 승소 가능성이 아님 · '+legalEstLine()+($('#k-lpz').value==='1'?' · 가명화 켬(복원본은 결과의 「복원본(로컬)」 — /legal/restored/'+d.job+')':'');   // 회차 5N
  startStage(d.job,(d.seats&&d.seats.length)?d.seats:eng,q,KIND?true:$('#verify').checked,d.settings||{},warn);
}

// 질의 화면 세우기 — go() 와 Perplexity 되물음 재질의(새 질의)가 함께 쓴다(회차 4A)
function startStage(id,eng,q,v,settings,warn){
  if(timer)clearInterval(timer);
  jobId=id;SHOWN=id;jobStart=Date.now();curEngines=eng;BADGE=settings||{};
  document.body.classList.remove('readmode','hasread');document.body.classList.add('staged','hasrun','runmode');rvLabel();$('#readv').innerHTML='';$('#crprog').innerHTML='';$('#lstage')?.remove();$('#lrestore')?.remove();   // 회차 5K — 진행 중엔 좌석 카드
  $('#go').disabled=true;$('#go').textContent='답하는 중';
  $('#stop').style.display='inline-flex';$('#stop').disabled=false;$('#stop').textContent='중지';
  $('#proceed').style.display=eng.length>0?'inline-flex':'none';$('#proceed').disabled=false;
  $('#contbar').style.display='none';
  $('#warnline').style.display=warn?'block':'none';$('#warnline').textContent=warn||'';
  $('#stage').style.display='block';
  $('#qtext').textContent=q;
  // 체크 끔 — 최종보고서 칸·검증대장 항목은 회색으로 남겨 「생략」을 보이고, 법제처 대조표는 그대로 연다(회차 3)
  $('#verdict').style.display='block';$('#verdict').classList.toggle('dim',!v);
  $('#rbody').textContent=v?'검증대장 완성 후 작성합니다…'
    :'검증·보고서를 생략했습니다(「검증·종합보고서」 체크 끔) — 답변과 법제처 사건번호 조회만 합니다. 최종보고서 파일(final_*.md)도 만들지 않습니다.';
  $('#internalbar').style.display='flex';
  $('#ihint').textContent=v?'내부보고서 · 검증대장 · 법제처 대조표 · 재검토 의견 — 근거를 추적할 때만 펼치십시오'
    :'법제처 사건번호 대조표 — 검증대장·내부보고서·재검토는 생략했습니다(체크 끔)';
  $('#ireport').style.display=v?'block':'none';$('#ibody').textContent='최종보고서와 함께 작성됩니다…';
  $('#ledger').style.display='block';$('#ledger').classList.toggle('dim',!v);
  $('#vbody').textContent=v?'엔진 답변 취합 후 진행합니다…':'검증대장 생략 — 「검증·종합보고서」 체크 끔';
  $('#review').style.display='none';$('#rvbody').textContent='대기 중…';
  $('#casecheck').style.display='none';$('#cbody').textContent='대기 중…';
  $('#wsout').style.display='none';$('#wsbody').innerHTML='';
  $('#savedline').style.display='none';
  const res=$('#results');res.innerHTML='';
  const ts=$('#tabstrip');ts.innerHTML='';
  for(const k of eng){
    res.insertAdjacentHTML('beforeend',
     `<div class="card" id="c-${k}">
        <div class="card-h">
          <span class="nm" onclick="expandCard('${k}')" title="클릭하면 전체화면">${ENG[k].label}</span>
          <span class="mdl" id="md-${k}" title="${esc(BADGE[k]||'')}">${esc(BADGE[k]||'')}</span>
          <button class="ico qa" id="qa-${k}" onclick="quickAnswer('${k}')" style="display:none"
            title="지금까지 조사한 내용으로 바로 답하게 합니다 — ⓐ 같은 세션에 즉시 최종 답 요청(최대 2분) → ⓑ 세션 기록 → ⓒ 부분 텍스트">바로 답변</button>
          <button class="ico" onclick="expandCard('${k}')" title="전체화면">⤢</button>
          <button class="ico" onclick="copyOut('${k}')" title="원문 복사">복사</button>
          <span class="st" id="st-${k}"><span class="pulse"></span><span id="tk-${k}">0초</span></span>
        </div>
        <div class="bd1 cr-md cr-in" id="bd-${k}">답변 대기 중…</div></div>`);
    ts.insertAdjacentHTML('beforeend',
     `<button data-k="${k}" onclick="activateTab('${k}')">
        <span class="tdot" id="td-${k}"></span>${ENG[k].label}</button>`);
  }
  setView(VIEW);
  timer=setInterval(poll,1500);tick();
}

function tick(){
  document.querySelectorAll('[id^="tk-"]').forEach(el=>{
    const k=el.id.slice(3);const st=$('#st-'+k);
    if(st&&!st.classList.contains('done')&&!st.classList.contains('error'))
      el.textContent=((Date.now()-jobStart)/1000).toFixed(0)+'초';
  });
  if(jobId)setTimeout(tick,1000);
}

const ST_ICON={done:'✓ ',partial:'◐ 미완 ',stopped:'■ 중지 ',error:'✗ '};
async function poll(){
  if(!jobId)return;
  const r=await fetch('/api/status/'+jobId);if(!r.ok)return;
  const j=await r.json();
  const live=j.live||{};
  if(window.CR)CR.progress($('#crprog'),j,crLabels(),{live:live,quick:quickAnswer,clarify:k=>{document.body.classList.remove('runmode','readmode');rvLabel();$('#clar-'+k)?.scrollIntoView({block:'center'});}});      // 회차 5K — 진행 띠(좌석 답 → 검증대장 → 반박·토의 → 종합)
  if(j.legal_stage){let ls=$('#lstage');if(!ls){const cp=$('#crprog');if(cp){cp.insertAdjacentHTML('afterend','<div id="lstage"></div>');ls=$('#lstage');}}
    if(ls)ls.textContent='모의재판 — '+j.legal_stage;}                                                  // 회차 5N — 진행 띠(단계 · 반복)
  if(j.kind_used==='legal'&&j.done&&!$('#lrestore')){const cp=$('#crprog');if(cp)cp.insertAdjacentHTML('afterend',
    '<div id="lrestore" style="font-size:12px;margin:4px 0"><a class="gear" href="'+CR.base+'/legal/restored/'+jobId+'" target="_blank" rel="noopener" title="이 서버 기기에서만 열림 — 원 이름은 로컬 복원표로 화면에서만 · 외부로 보내지 마십시오">복원본(로컬)</a></div>');}
  for(const[k,v]of Object.entries(j.results)){
    const st=$('#st-'+k),bd=$('#bd-'+k),td=$('#td-'+k),qa=$('#qa-'+k);if(!st)continue;
    if(v.status==='running'&&st.dataset.f){        // 되물음 재질의 — 같은 카드를 다시 진행 중으로
      delete st.dataset.f;st.className='st';st.innerHTML=`<span class="pulse"></span><span id="tk-${k}">0초</span>`;
      bd.textContent='다시 묻는 중…';if(td)td.className='tdot';
    }
    if(v.status==='running'){
      const L=live[k];
      if(qa){qa.style.display=(L&&L.stoppable)?'':'none';
        if(L&&L.requested){qa.disabled=true;qa.textContent='회수 중…';}}
      const pe=$('#pl-'+k),tk=$('#tk-'+k);
      if(L&&tk){let x=$('#pl-'+k);if(!x){tk.insertAdjacentHTML('afterend',`<span id="pl-${k}"></span>`);x=$('#pl-'+k);}
        x.textContent=(L.partial?` · 부분 ${L.partial.toLocaleString()}자`:'')+(L.soft_in!=null&&L.soft_in>0&&L.soft_in<600?` · 소프트 기한 ${L.soft_in}초`:'');}
    }
    if(v.status!=='running'&&!st.dataset.f){
      st.dataset.f=1;st.classList.add(v.status);
      if(qa)qa.style.display='none';
      st.innerHTML=(ST_ICON[v.status]||'✗ ')+v.sec.toFixed(1)+'초 · '
        +v.output.length.toLocaleString()+'자';
      bd.innerHTML=md(v.output);bd.dataset.raw=v.output;
      const ap=(j.attach_partial||[]).filter(x=>x.seat===k);   // 회차 5J — 첨부 부분 전달(이 좌석이 원문 전체를 받지 못한 첨부)
      if(ap.length)bd.insertAdjacentHTML('afterbegin','<div class="htag warn">⚠ 첨부 부분 전달 — '+esc(ap.map(x=>x.name+' '+(x.sent||0).toLocaleString()+'/'+(x.orig||0).toLocaleString()+'자').join(' · '))+'</div>');
      if(v.clarify&&v.clarify.length)bd.insertAdjacentHTML('beforeend',clarifyBox(k,v));
      if(td)td.classList.add(v.status);
      if(v.badge){BADGE[k]=v.badge;const mb=$('#md-'+k);   // 실제 모델·모델 폴백·쿼터 잔량·회수 경로
        if(mb){mb.textContent=v.badge;mb.title=v.badge;mb.classList.toggle('fb',!!v.fallback);}}
    }
  }
  const anyRun=Object.values(j.results).some(v=>v.status==='running');
  $('#proceed').style.display=(anyRun&&!j.cancel&&!j.proceed)?'inline-flex':'none';
  if(j.proceed&&anyRun){$('#proceed').style.display='inline-flex';$('#proceed').disabled=true;$('#proceed').textContent='미완 답변 회수 중…';}
  if(j.verify&&j.verify_status!=='idle'){
    if(j.verify_status==='running')$('#vbody').textContent='Claude가 원출처를 도구로 대조하는 중… (수 분 소요)';
    else $('#vbody').innerHTML=md(j.verify_output);
  }
  if(j.ws&&j.ws_files&&j.ws_files.length){
    $('#wsout').style.display='block';
    $('#wsbody').innerHTML=wsTable(j.ws_files,j.ws);
  }
  if(j.report_status&&j.report_status!=='idle'){
    if(j.report_status==='running'){$('#rbody').textContent='재판장(Claude)이 최종보고서를 작성 중…';}
    else{$('#rbody').innerHTML=md(j.report_output);
         if(j.internal_output){$('#ireport').style.display='block';$('#ibody').innerHTML=md(j.internal_output);}
         else{$('#ireport').style.display='none';}}
  }
  if(j.review_status&&j.review_status!=='idle'){
    $('#review').style.display='block';
    $('#rvtitle').textContent='재검토 의견'+(j.review_by?' — '+j.review_by:'')
      +(j.review_badge&&/한도 소진|모델 폴백/.test(j.review_badge)?' · '+j.review_badge:'');
    if(j.review_status==='running')$('#rvbody').textContent='재검토 중…';
    else $('#rvbody').innerHTML=md(j.review_output);
  }
  if(j.case_status&&j.case_status!=='idle'){
    $('#casecheck').style.display='block';
    if(j.case_status==='running')$('#cbody').textContent='법제처 판례 DB 대조 중…';
    else $('#cbody').innerHTML=caseTable(j.case_table||[]);
  }
  if(j.done){
    clearInterval(timer);jobId=null;if(j.stopped||j.noanswer)document.body.classList.remove('runmode');rvLabel();
    $('#go').disabled=false;$('#go').textContent='보내기';
    $('#stop').style.display='none';$('#proceed').style.display='none';
    if(j.noanswer){$('#rbody').textContent='답변 없음 — 검증 생략: 모든 엔진이 실패했거나 본문이 0자라 검증대장·보고서를 부르지 않았습니다(호출 0회).';
      $('#vbody').textContent='검증 생략 — 답변 없음';}
    if(j.stopped){$('#contbar').style.display='flex';
      if(j.verify_status==='idle'){$('#rbody').textContent='중지했습니다 — 그때까지의 부분 답변만 내부 기록에 저장했습니다. 아래 「이어서 검증·보고서」로 진행할 수 있습니다.';
        $('#vbody').textContent='중지 — 검증대장 미실행';}}
    if(j.file){$('#savedline').style.display='block';
      $('#savedfile').textContent=(j.stopped?j.file+' — 중지됨(부분 답변만 · 최종보고서 파일 없음)'
        :j.noanswer?j.file+' — 답변 없음(검증 생략 · 최종보고서 파일 없음)'
        :j.verify?(j.file+' (내부 기록: internal_…)')
        :(j.file+' — 검증·보고서 생략(최종보고서 파일 없음)'))+(j.mirror?' · '+j.mirror:'');}
    loadCodexUsage();
    if(!j.stopped&&!j.noanswer)showRead(j.id);              // 회차 5K — 끝나면 읽기 보기(기본)
    LAST={id:j.id,question:j.question};
    $('#threadlab').style.display='inline-flex';$('#threadnone').style.display='none';
    $('#thread').checked=true;$('#threadq').textContent='← '+j.question;
    $('#q').value='';$('#q').placeholder='후속 질문을 입력하세요 (이전 맥락 유지)';
    loadHistory();
    if($('#tuner').classList.contains('open'))loadPplxQuota();
  }
}
// 「바로 답변」·「지금까지 온 답으로 검증 진행」·「중지」·「이어서 검증·보고서」 (회차 4A · 범위 13·16·18)
async function quickAnswer(k){
  if(!jobId)return;const b=$('#qa-'+k);if(b){b.disabled=true;b.textContent='회수 중…';}
  try{await fetch(`/api/quick/${jobId}/${k}`,{method:'POST'});}catch(e){}
}
$('#proceed').onclick=async()=>{
  if(!jobId)return;
  if(!confirm('아직 답하는 엔진에 「바로 답변」을 적용하고(최대 2분) 지금까지 온 답으로 검증대장·보고서를 진행할까요?\n미완 답변은 표지를 붙여 판단 비중을 낮춥니다.'))return;
  $('#proceed').disabled=true;$('#proceed').textContent='미완 답변 회수 중…';
  try{await fetch('/api/proceed/'+jobId,{method:'POST'});}catch(e){}
};
$('#stop').onclick=async()=>{
  if(!jobId)return;
  if(!confirm('이 질의를 중지할까요?\n이 질의가 띄운 엔진 프로세스만 끕니다(다른 질의·Perplexity 서버는 그대로).\n그때까지의 부분 답변은 내부 기록에 저장되고, 나중에 「이어서 검증·보고서」로 진행할 수 있습니다.'))return;
  $('#stop').disabled=true;$('#stop').textContent='중지 중…';
  try{await fetch('/api/cancel/'+jobId,{method:'POST'});}catch(e){}
};
async function continueJob(){
  if(!SHOWN)return;
  const d=await (await fetch('/api/continue/'+SHOWN,{method:'POST'})).json();
  if(!d.ok){alert(d.message||'진행할 수 없습니다');return}
  jobId=SHOWN;$('#contbar').style.display='none';
  $('#go').disabled=true;$('#go').textContent='답하는 중';$('#stop').style.display='inline-flex';
  $('#stop').disabled=false;$('#stop').textContent='중지';
  $('#verdict').style.display='block';$('#verdict').classList.remove('dim');$('#rbody').textContent='검증대장 완성 후 작성합니다…';
  $('#ledger').style.display='block';$('#ledger').classList.remove('dim');$('#vbody').textContent='부분 답변으로 원출처 대조를 시작합니다…';
  $('#ireport').style.display='block';$('#savedline').style.display='none';
  timer=setInterval(poll,1500);
}
// Perplexity Deep Research 되물음 — 질문별 선택 버튼(권장 표시) · 원문 JSON 은 접어 둔다(회차 4A · 범위 7)
function clarifyBox(k,v){
  const def=c=>(c.rec!=null&&c.rec>=0)?c.rec:0;      // 권장 표시가 없으면 첫 선택지를 고른 채로(「권장」이라 쓰지는 않음)
  CLAR[k]={job:SHOWN,items:v.clarify,pick:v.clarify.map(def)};
  let h='<div class="clar" id="clar-'+k+'"><p><b>Perplexity 가 질문을 구체화해 달라고 되물었습니다.</b> 답을 고르면 원 질문에 붙여 <b>Perplexity 좌석만</b> 다시 보냅니다(다른 엔진은 다시 부르지 않음). <b>되물음에도 Deep Research 1회가 쓰였고</b>(9/30 실측 18→17), 다시 묻기는 1회를 더 씁니다.</p>';
  v.clarify.forEach((c,i)=>{
    h+=`<div class="cq"><div class="cqt">${i+1}. ${esc(c.q)}</div><div class="copts">`
      +c.options.map((o,jj)=>`<button type="button" class="copt${jj===def(c)?' sel':''}" data-k="${k}" data-i="${i}" data-j="${jj}" onclick="pickOpt(this)">${esc(o)}${jj===c.rec?' <small>(권장)</small>':''}</button>`).join('')
      +'</div></div>';
  });
  h+=`<button class="gear" onclick="clarifySend('${k}')">이 답으로 Perplexity 다시 묻기</button>`;
  h+=`<details><summary>되물음 원문(JSON)</summary><pre>${esc(v.clarify_raw||'')}</pre></details></div>`;
  return h;
}
function pickOpt(b){
  const k=b.dataset.k,i=+b.dataset.i,jj=+b.dataset.j;
  CLAR[k].pick[i]=jj;
  b.parentNode.querySelectorAll('.copt').forEach(x=>x.classList.toggle('sel',x===b));
}
async function clarifySend(k){
  const C=CLAR[k];if(!C)return;
  const answers=C.items.map((c,i)=>({q:c.q,a:c.options[C.pick[i]]}));
  const d=await (await fetch('/api/pplx_clarify/'+C.job,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({answers,verify:$('#verify').checked,timeout:+$('#timeout').value})})).json();
  if(d.error){alert(d.error);return}
  if(d.mode==='same'){const bd=$('#bd-'+k);if(bd)bd.textContent='고른 답을 붙여 다시 묻는 중…';return}
  // 원 질의가 이미 검증 단계로 넘어갔다 — 원 질의를 부모로 한 새 질의(Perplexity 1엔진)로 연다
  startStage(d.job,['pplx'],d.question,$('#verify').checked,d.settings||{},
    '앞선 질의의 Perplexity 되물음에 답을 붙여 다시 물었습니다 — 부모 질의와 스레드로 이어집니다.');
}
function newTopic(){
  LAST=null;$('#threadlab').style.display='none';$('#threadnone').style.display='';
  $('#q').placeholder='질문을 입력하세요.';$('#q').focus();
}
function toggleInternal(){
  const o=$('#internal').classList.toggle('open');
  $('#intbtn').textContent=o?'내부 자료 닫기':'내부 자료 보기';
}

function copyOut(k){navigator.clipboard.writeText($('#bd-'+k).dataset.raw||'')}
// 판정 3단계(회차 3) — 실재 확인 / 미확인(번호 검색 한계: 옛 판결·하급심) / 미발견(환각 후보, 강조)
function caseTable(rows){
  if(!rows.length)return '<p>인용된 사건번호가 없습니다.</p>';
  const mark={'확인':'<span style="color:var(--ok)">✅ 실재 확인</span>',
              '미확인':'<span style="color:var(--run)">⚠️ 미확인</span>',
              '미발견':'<b style="color:var(--err)">❌ 미발견 — 환각 후보</b>',
              '조회실패':'<span style="color:var(--sub)">⛔ 조회실패</span>'};
  const n=k=>rows.filter(r=>r.status===k).length;
  let h='<table><thead><tr><th>사건번호</th><th>인용 엔진</th><th>판정</th><th>확인 경로</th><th>선고일</th><th>법원</th><th>사건명 · 비고</th></tr></thead><tbody>';
  for(const r of rows){
    const tgt=r.kind==='detc'?'detc':'prec';
    const link=r.id?`<a href="https://www.law.go.kr/DRF/lawService.do?target=${tgt}&ID=${esc(r.id)}&type=HTML" target="_blank">${esc(r.no)}</a>`:esc(r.no);
    h+=`<tr${r.status==='미발견'?' class="miss"':''}><td>${link}</td><td>${esc(r.engines||'')}</td><td>${mark[r.status]||esc(r.status)}</td>
         <td>${esc(r.route||'—')}</td><td>${esc(r.date||'')}</td><td>${esc(r.court||'')}</td>
         <td>${esc(r.title||'')}${r.note?' <small>'+esc(r.note)+'</small>':''}</td></tr>`;
  }
  h+=`</tbody></table><p><b>실재 확인 ${n('확인')} · 미확인 ${n('미확인')} · <span style="color:var(--err)">미발견 ${n('미발견')}</span>`
    +(n('조회실패')?` · 조회실패 ${n('조회실패')}`:'')+` / 전체 ${rows.length}.</b> `
    +'❌ 미발견은 모든 조회 경로(법제처 사건번호·본문 검색 · korean-law MCP · 볼트 색인)에서 없던 번호입니다 — 오기·환각 가능성이 높아 본문 인용 금지. '
    +'⚠️ 미확인은 부존재가 아닙니다(옛 판결·하급심·미간행 판결은 번호 검색에 안 잡힐 수 있음) — 원문 확인 전 인용 보류. ✅도 판시 내용은 원문으로 대조하십시오(사건번호 클릭).</p>';
  return h;
}
function expandCard(k){
  $('#vwname').textContent=ENG[k].label;
  $('#vwmdl').textContent=BADGE[k]||'';
  plainView().innerHTML=md($('#bd-'+k).dataset.raw||'아직 답변이 도착하지 않았습니다.');
  openOv();
}
function closeOv(id){$('#'+id).style.display='none';document.body.style.overflow='';if(BACK&&BACK.isConnected)BACK.focus();BACK=null;}
document.querySelectorAll('.overlay').forEach(o=>{
  o.onclick=e=>{if(e.target===o)closeOv(o.id)}});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&$('#viewer').style.display==='block')closeOv('viewer')});

// 별칭·기본값 → 실제 모델 (회차 2 실측 2026-09-29 — HANDOFF §4-2). ⚙ 모델 목록 표시에만 쓴다 — 갱신은 여기 한 곳.
// 키 '' = 모델 칸을 비웠을 때(각 CLI 기본값).
const RESOLVE={
 claude:{'':'CLI 기본 → claude-opus-5-5[1m]',opus:'claude-opus-5-5',fable:'claude-fable-5-2',
         sonnet:'claude-sonnet-5-5',haiku:'claude-haiku-5-5'},   // 회차 5P — 서버 목록(별칭 줄 「(→ …)」)이 있으면 그 값이 이긴다 · 이 줄은 목록이 없을 때만
 codex:{'':'config.toml 따름'},
 gemini:{'':'agy 기본'},     // 회차 5B — 낡은 고정 표기 제거(settings.json 값이 최신 계열과 다르면 서버 view 가 괄호로 붙인다)
 pplx:{'':'기본 → perplexity-sonar'}
};
const CUSTOM='__custom__';     // 모델 선택의 「직접 입력…」
const attr=t=>esc(String(t==null?'':t)).replace(/"/g,'&quot;');
// 엔진별 선택지 — 모델 칸은 전체 목록 드롭다운 + 「직접 입력…」(회차 3 — 입력값으로 목록이 걸러지던 datalist 교체)
const SPEC={
 claude:{label:'Claude',
   models:['opus','fable','sonnet','haiku',
           'claude-opus-5-5','claude-opus-5','claude-fable-5-2','claude-fable-5-1','claude-sonnet-5-5','claude-sonnet-5','claude-haiku-5-5','claude-haiku-4-5-20251001'],   // 회차 5P — council_models.BUILTIN 과 같은 값(현행 + 직전 1개)
   ef:{field:'effort',label:'사고',opts:[['','CLI 기본'],['low','low'],['medium','medium'],
        ['high','high'],['xhigh','xhigh'],['max','max (최고)']]},
   extras:[{field:'tools',label:'도구',opts:[['research','연구 도구 (웹+MCP+읽기)'],
        ['web','웹검색만'],['all','전체 자동승인 ⚠'],['','도구 없음']]}],
   why:'<b>모델 목록(회차 5B)</b>: 계열(opus·fable·sonnet·haiku)마다 최신 판 1개만 보이고 별칭 줄(「opus (→ 실제 판)」)이 같은 판의 전체 ID 줄을 대신합니다 — 옛 판은 「이전 판…」을 누르면 펼쳐집니다. 별칭이 가리키는 판은 모델 목록에서 풀어 씁니다. 비우면 CLI 기본. 별칭은 CLI 가 새 모델로 옮겨 가므로 고정하려면 정식 ID 를 쓰십시오. 카드 배지의 「실제」는 응답 뒤 CLI 가 보고한 모델이고, 설정 모델을 못 쓰면 <b>[모델 폴백]</b>이 뜹니다. <b>연구 도구</b>=WebSearch·WebFetch + 아래 폴더의 .mcp.json 서버(법령정보 등) + 파일 읽기 + curl/python. 쓰기·수정은 자동 거부. <b>전체 자동승인</b>은 파일 수정까지 묻지 않고 실행하므로 필요할 때만.'},
 codex:{label:'ChatGPT',
   models:['gpt-6.3-astra','gpt-6.2-astra','gpt-6.2-sol','gpt-6.1-sol','gpt-6.1-terra','gpt-6-luna','gpt-5.6-luna'],
   ef:{field:'effort',label:'사고',opts:[['','config.toml 따름'],['low','low'],
        ['medium','medium'],['high','high'],['xhigh','xhigh'],['max','max'],['ultra','ultra (최고)']]},
   extras:[{field:'mode',label:'방식',opts:[['fast','빠른 답변 (기본)'],['deep','심층 조사 — 10~20분']]},
           {field:'perm',label:'권한',opts:[['','읽기 전용 (질문만 · 작업 폴더가 있으면 그 폴더만 쓰기)'],['full-auto','full-auto (쓰기 허용)'],
        ['all','전체 해제 ⚠']]}],
   why:'<b>방식</b> — 「빠른 답변」은 ChatGPT 앱처럼 바로 답합니다(스킬 지시·플러그인·node_repl 을 이번 호출에서만 끄고 「서브에이전트 없이, 웹검색은 꼭 필요한 만큼만」 지시 · 사고 칸이 비면 medium). 「심층 조사」는 Codex 가 조사원(서브에이전트)을 여럿 띄워 10~20분 조사합니다 — 제한시간 30분 권장. <b>주간 사용량 <span id="cxu">확인 중…</span></b>(최근 세션 기록 · 호출 없음). 모델 목록 = 비서 모델 목록 한 곳(없으면 앱 내장 목록). <b>모델 칸을 비우면 목록의 sol 계열 최신을 명시해 부릅니다</b>(회차 5A — 목록이 없으면 config.toml 기본). luna 계열은 ultra 없음. 목록은 계열마다 현행 + 직전 1개만(회차 5P). ⚠ 표시 모델은 이 계정에서 실행에 실패한 기록이 있는 모델입니다. 기본 샌드박스에서 MCP 호출이 막히면 <b>full-auto</b>로.'},
 gemini:{label:'Gemini',
   models:['gemini-4-neon-xhigh','gemini-4-neon-high','gemini-4-neon-medium','gemini-4-neon-low',
           'gemini-4-carbon-high','gemini-4-carbon-medium','gemini-4-carbon-low',
           'gemini-4-hydrogen-xhigh','gemini-4-hydrogen-high','gemini-4-hydrogen-medium','gemini-4-hydrogen-low'],
   ef:{field:'effort',label:'사고',opts:[['','모델 기본 (권장)'],['low','low'],['medium','medium (Flash)'],['high','high']]},
   extras:[{field:'backend',label:'방식',opts:[['agy','agy (구독)'],['api','api (키 · 유료면 과금)']]},
           {field:'perm',label:'권한',opts:[['all','도구 자동승인 (기본)'],['ask','도구마다 확인 ⚠']]},
           {field:'quota_fb',label:'한도 소진 시',opts:[['on','한도 소진 시 대체 켬 (기본)'],['off','한도 소진 시 대체 끔 — 안내만']]}],
   why:'목록은 비서 모델 목록(<code>agy models</code> 매일 실측) · 없으면 내장 표(회차 5P 2026-12-16 — 계열마다 현행 + 직전 1개). 모델 칸을 비웠는데 agy 기본(settings.json)이 지금 목록에 없는 판이면 출처의 현행 판을 명시해 부릅니다(회차 5P). 모델 ID 에 사고 단계가 들어 있으므로(-high·-low) 사고 칸은 비워 두는 것이 안전합니다. agy 목록의 Claude·GPT-OSS 모델은 다른 좌석과 겹쳐 뺐습니다. 계열(argon·flash 등)마다 최신 판 × 노력만 보이고 옛 판은 「이전 판…」(회차 5B). 비우면 agy 기본(settings.json 값 — 목록의 최신 계열과 다르면 첫 줄 괄호에 적습니다). <b>권한 기본값 = 도구 자동승인</b> — 「도구마다 확인」이면 헤드리스에서 MCP 도구가 자동 거부되어 답이 백지가 됩니다. <b>한도 소진 시 대체</b>: Antigravity CLI 한도(Gemini 웹·앱과 별도 · Google AI Plus 는 주 1회 초기화)가 소진되면 비서 모델 출처의 agy 현행·직전 판(지금 agy 목록에 있는 것만)으로 1회 대체를 시도하고 배지에 「대체」와 「초기화까지 N시간」을 적습니다. 현 요금제에서는 Flash 도 같은 한도라(2026-09-29 실측) 대체가 되지 않을 수 있고, 그때는 안내만 합니다. Gemini API 대체는 과금 가능성이 있어 넣지 않았습니다. 구 gemini CLI는 2026-06-18 종료.'},
 pplx:{label:'Perplexity',
   models:['perplexity-sonar','grok-4.5','kimi-k2.6','glm-5.2','nemotron-3-ultra'],
   ef:{field:'context',label:'검색량',opts:[['low','low'],['medium','medium'],['high','high (최대)']]},
   extras:[{field:'research',label:'검색 방식',opts:[['','Pro Search (기본)'],['on','Deep Research']]}],
   why:'로컬 <code>pwm api</code> 서버를 거쳐 Perplexity 웹 세션(<b>Pro 구독</b>)으로 질의합니다(별도 API 키 없음). <b id="pplxq">잔량 조회 전</b>. <b>일반 질의 = Pro Search 1회 소모</b>(Sonar 포함 — 회차 3 실측 3회 질의에 97→94). 무료 검색(Pro Search 미소모)은 pwm 의 OpenAI 호환 경로에 없고, MCP 경로(model=auto)는 Pro 계정에서 「model selection」 오류라 넣지 않았습니다(회차 4A 실측). 기본 <b>perplexity-sonar</b>(Sonar 2 — Perplexity 자체 모델). 목록에서 뺀 것: 다른 좌석과 계열이 겹치는 gpt·claude·gemini(같은 모델이 두 좌석에 앉으면 교차검증이 무의미), 실제 모델을 알 수 없는 perplexity-auto(라우터), Max 전용 gpt-5.6-sol·claude-opus-4-8. <b>심층 조사</b>를 켜면 perplexity-research 로 질의해 Deep Research 쿼터 1회를 씁니다(수 분 소요 · 재검토에는 적용 안 함). 검색 범위(학술 등)는 pwm 의 OpenAI 호환 경로가 받지 않아 두지 않았고, 검색량도 공식 Sonar API 에서만 적용됩니다. 파일 첨부는 지원하지 않습니다(텍스트만 전송).'}
};

// 모델 드롭다운 — 회차 5B(STEP 1): 첫 줄(CLI 기본) + 계열별 최신 판 1개씩 + 「이전 판…」(누르면 숨긴 판이 펼쳐짐 · 삭제 0) +
// 「직접 입력…」. 계열·판번은 서버(/api/model_catalog 의 view)가 모델 ID 에서 풀어 준다 — 새 판이 목록에 들어오면 저절로 바뀐다.
// view 가 없으면(조회 실패) 종전처럼 전체 목록. 저장값이 숨긴 판이면 펼친 상태로 그 값을 보여준다(값을 바꾸지 않는다).
const OLDER='__older__';let MVIEW=null;const EXPAND={};const MPREV={};
function viewIds(k){const v=(MVIEW||{})[k];return v?[...v.latest,...v.older].map(x=>x[0]):null;}
function modelOpts(k,s){
  const R=RESOLVE[k]||{},B=BAD[k]||{};
  const warn=m=>B[m]?` ⚠ 실행 불가(${B[m].at})`:'';     // 회차 4A — 실행 실패 기록이 있는 모델
  const v=(MVIEW||{})[k];
  if(!v)return [['',R['']||'기본값']]
    .concat(s.models.map(m=>[m,(R[m]?`${m} (→ ${R[m]})`:m)+warn(m)]))
    .concat([[CUSTOM,'직접 입력…']]);
  const out=[['',v.first||R['']||'기본값']].concat(v.latest.map(([id,l])=>[id,l+warn(id)]));
  if(v.older.length){
    if(EXPAND[k])out.push(['','── 이전 판 ──','sep'],...v.older.map(([id,l])=>[id,l+warn(id)]));
    else out.push([OLDER,`이전 판… (${v.older.length})`]);
  }
  return out.concat([[CUSTOM,'직접 입력…']]);
}
function optHtml(k,s){return modelOpts(k,s).map(([v,l,sep])=>sep?`<option disabled>${esc(l)}</option>`:`<option value="${attr(v)}">${esc(l)}</option>`).join('');}
function modelSel(k){
  const sel=$('#t-'+k+'-msel'),inp=$('#t-'+k+'-model');if(!sel||!inp)return;
  if(sel.value===OLDER){                      // 「이전 판…」 — 숨긴 판을 펼치고 고르던 값은 그대로 둔다
    EXPAND[k]=true;const keep=MPREV[k]||'';
    sel.innerHTML=optHtml(k,SPEC[k]);sel.value=keep;return;}
  MPREV[k]=sel.value;
  const custom=sel.value===CUSTOM;
  inp.style.display=custom?'':'none';
  if(custom){inp.focus();}
}
function buildTuner(cfg){
  const box=$('#tunerows');box.innerHTML='';
  const sel=(o,cur)=>o.map(([v,l])=>
    `<option value="${attr(v)}" ${v===(cur||'')?'selected':''}>${l}</option>`).join('');
  for(const[k,s]of Object.entries(SPEC)){
    const c=cfg[k]||{};
    const ids=viewIds(k)||s.models,cur=c.model||'',inList=cur===''||ids.includes(cur);
    const vv=(MVIEW||{})[k];if(vv&&vv.older.some(x=>x[0]===cur))EXPAND[k]=true;   // 저장값이 숨긴 판 → 펼친 상태
    MPREV[k]=inList?cur:CUSTOM;
    const extras=s.extras.map(x=>
      `<select id="t-${k}-${x.field}" title="${x.label}">${sel(x.opts,c[x.field])}</select>`).join('');
    box.insertAdjacentHTML('beforeend',
      `<div class="trow" id="tr-${k}"><span class="en">${s.label}</span>
         <span class="mc"><select id="t-${k}-msel" title="모델" onchange="modelSel('${k}')">
             ${optHtml(k,s)}</select>
           <input type="text" id="t-${k}-model" value="${attr(inList?'':cur)}" placeholder="모델 ID 직접 입력"
             style="display:${inList?'none':''}"></span>
         <select id="t-${k}-${s.ef.field}" title="${s.ef.label}">${sel(s.ef.opts,c[s.ef.field])}</select>
         <span class="xs">${extras}</span></div>
       <div class="trow"><details class="why"><summary class="sumline">설명</summary>${s.why}</details></div>`);
    $('#t-'+k+'-msel').value=inList?cur:CUSTOM;
  }
  const cl=cfg.claude||{},rp=cfg.report||{},qk=cfg.quick||{};
  box.insertAdjacentHTML('beforeend',
    `<div class="trow link" id="tr-report"><span class="en">보고서</span>
       <span class="xs">
         <select id="t-report-effort" title="보고서 단계 사고 수준">
           ${sel([['low','사고 low — 가장 빠름'],['medium','사고 medium'],
                  ['high','사고 high (권장)'],['xhigh','사고 xhigh'],['max','사고 max — 가장 느림']],
                 rp.effort||'high')}
         </select>
         <select id="t-report-internal" title="내부보고서 동시 작성">
           ${sel([['on','내부보고서 작성'],['','최종보고서만 (더 빠름)']], rp.internal===''?'':'on')}
         </select></span>
       <span></span><span></span></div>
     <div class="trow" id="tr-report-why"><details class="why"><summary class="sumline">설명</summary>보고서 단계는 이미 검증된 사실을 정리하는 작업이라 도구 없이 돌아갑니다. 느리면 <b>사고 low·medium</b>으로 낮추거나 <b>최종보고서만</b>으로 두십시오. 검증대장 단계는 이 설정과 무관하게 Claude 도구를 그대로 씁니다. <b>「검증·종합보고서」 체크를 끄면</b> 이 줄은 쓰이지 않습니다(회색).</details></div>
     <div class="trow link" id="tr-quick"><span class="en">진행</span>
       <span class="xs">
         <select id="t-quick-soft" title="소프트 기한 — 이 시점에 그 엔진에 「바로 답변」을 적용">
           ${sel([['80','소프트 기한 = 제한시간 80% (기본)'],['90','소프트 기한 90%'],['70','소프트 기한 70%'],['50','소프트 기한 50%'],['0','소프트 기한 끔']],qk.soft||'80')}
         </select>
         <select id="t-quick-after" title="다른 엔진이 모두 끝난 뒤 N분이 지나면 남은 엔진에 「바로 답변」">
           ${sel([['10','다른 엔진 끝난 뒤 10분 → 자동 바로 답변 (기본)'],['5','5분 뒤 자동'],['20','20분 뒤 자동'],['0','자동 처리 끔']],qk.after||'10')}
         </select></span><span></span><span></span></div>
     <div class="trow"><details class="why"><summary class="sumline">설명</summary><b>「바로 답변」</b> — 오래 걸리는 엔진을 앱·웹의 「바로 답변」처럼 멈추고 그때까지의 조사로 답을 받습니다: ⓐ 같은 세션에 「지금까지 조사한 내용으로 즉시 최종 답을 써라. 추가 검색 금지」(ChatGPT·Claude · 최대 2분) → ⓑ Codex 세션 기록(최종 답·조사원 보고서) → ⓒ 그때까지 받은 부분 텍스트. 결과에는 「[미완 · 바로 답변]」 또는 「[미완 · 시간초과 시점까지]」 표지가 붙고, 검증대장·보고서는 미완 답변의 판단 비중을 낮춥니다. 카드마다 「바로 답변」 단추가 있고, 소프트 기한·자동 처리는 이 줄에서 정합니다.</details></div>
     <div class="trow link"><span class="en">연동</span>
       <span><input type="text" id="t-claude-mcpdir" value="${attr(cl.mcpdir||'')}"
          placeholder="Claude MCP 폴더 (.mcp.json이 있는 폴더)"></span>
       <span class="ocst" id="ocst">법제처 OC 확인 중…</span><span></span>
       <details class="adv"><summary class="sumline">법제처 OC 직접 넣기</summary>
         <div class="advrow"><input type="password" id="t-verify-law_oc" autocomplete="off"
             placeholder="새 OC 값 — 비워 두면 지금 쓰는 값을 그대로 씁니다">
           <button class="ico" onclick="clearOc()" title="수동 덮어쓰기를 지우고 볼트 .env 로 돌아갑니다">덮어쓰기 지우기</button></div>
       </details></div>
     <div class="trow"><details class="why"><summary class="sumline">설명</summary>판례 사건번호 조회(검증 체크와 무관하게 실행)는 <b>볼트 .env 의 LAW_OC</b> 로 법제처 Open API 를 부릅니다 — 값은 화면에 보이지 않습니다. 다른 OC 를 잠깐 쓰려면 고급 설정에 넣으십시오(이번 질문에 적용, 「현재 값을 기본으로 저장」을 누르면 저장).</details></div>`);
  // 저장값을 확실히 반영 (selected 속성만으로는 어긋나는 경우가 있음)
  for(const[k,s]of Object.entries(SPEC)){
    const c=cfg[k]||{};
    const put=(f)=>{const el=$('#t-'+k+'-'+f);if(!el)return;
      const val=c[f]||'';
      el.value=[...el.options].some(o=>o.value===val)?val:el.options[0].value;};
    put(s.ef.field); s.extras.forEach(x=>put(x.field));
  }
  showOc(cfg._oc||{});
  markTuner();applyVerifyUI();chipUsage();
  if(PQ)pplxQuotaLabels();
}
// 법제처 OC 상태 — 값은 받지도 보이지도 않는다(출처만)
function showOc(o){
  const el=$('#ocst');if(!el)return;
  const t={vault:['볼트 .env 의 LAW_OC 사용 중 ✓','ok'],override:['⚙ 수동 덮어쓰기 값 사용 중 ✓ (볼트 .env 보다 우선)','ok'],
           env:['환경변수 LAW_GO_KR_OC 사용 중 ✓','ok'],none:['볼트 .env 에 LAW_OC 없음 — 판례 자동검증 꺼짐','no']}[o.source||'none'];
  el.textContent=t[0];el.className='ocst '+t[1];
}
async function clearOc(){
  await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({verify:{law_oc:''}})});
  $('#t-verify-law_oc').value='';
  const r=await fetch('/api/config');showOc(((await r.json())._oc)||{});
  $('#tunemsg').textContent='OC 수동 덮어쓰기를 지웠습니다.';
  setTimeout(()=>{$('#tunemsg').textContent=''},2500);
}
// 「검증·종합보고서」 체크 연동(회차 3) — 끄면 재검토 선택·⚙ 보고서 줄을 회색 비활성, 켜면 원래 값 복원
let REV_SAVED='';
function applyVerifyUI(){
  const v=$('#verify').checked,rv=$('#reviewer');
  if(!v&&!rv.disabled){REV_SAVED=rv.value;rv.value='';rv.disabled=true;}
  else if(v&&rv.disabled){rv.disabled=false;rv.value=REV_SAVED;}
  rv.classList.toggle('dim',!v);
  $('#vfnote').style.display=v?'none':'inline';
  for(const id of ['tr-report','tr-report-why']){const r=$('#'+id);if(r)r.classList.toggle('off',!v);}
  document.querySelectorAll('#tr-report select').forEach(s=>s.disabled=!v);
}
$('#verify').addEventListener('change',applyVerifyUI);
function markTuner(){
  const on=selected();
  for(const k of Object.keys(SPEC)){
    const r=$('#tr-'+k);if(r)r.classList.toggle('off',!on.includes(k));
  }
}
function collectTuner(){
  const out={};
  for(const[k,s]of Object.entries(SPEC)){
    const ms=$('#t-'+k+'-msel');
    const o={model:(ms&&ms.value===CUSTOM?(($('#t-'+k+'-model')||{}).value||'').trim():(ms?ms.value:''))};
    o[s.ef.field]=($('#t-'+k+'-'+s.ef.field)||{}).value||'';
    s.extras.forEach(x=>{o[x.field]=($('#t-'+k+'-'+x.field)||{}).value||''});
    out[k]=o;
  }
  out.claude.mcpdir=($('#t-claude-mcpdir')||{}).value||'';
  // OC 는 새로 넣었을 때만 보낸다 — 안 보내면 서버가 지금 값(수동 덮어쓰기 또는 볼트 .env)을 그대로 쓴다
  const oc=(($('#t-verify-law_oc')||{}).value||'').trim();
  if(oc)out.verify={law_oc:oc};
  out.report={effort:($('#t-report-effort')||{}).value||'high',
              internal:($('#t-report-internal')||{}).value||'',
              verify:$('#verify').checked?'on':'off'};       // 「검증·종합보고서」 체크 — 기본값 저장에 포함
  out.quick={soft:($('#t-quick-soft')||{}).value??'80',after:($('#t-quick-after')||{}).value??'10'};
  return out;
}
async function saveAsDefault(){
  await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(collectTuner())});
  $('#tunemsg').textContent='기본값으로 저장했습니다.';
  setTimeout(()=>{$('#tunemsg').textContent=''},2500);
}
// 회차 5A(D-6N K2·K3 이식) — 모델 목록 한 곳. 못 읽으면 위 SPEC 의 내장 목록 그대로 + 「내장 목록」 표시.
let CATALOG=null;
async function loadCatalog(){
  try{CATALOG=await (await fetch('/api/model_catalog')).json();}catch(e){CATALOG={ok:false,msg:'모델 목록 조회 실패 — 내장 목록',agents:{}}}
  const A=(CATALOG&&CATALOG.ok&&CATALOG.agents)||{};
  const take=(k,ag,filt)=>{const L=(A[ag]||{}).models||[];const ids=L.map(m=>m.id).filter(filt||(()=>true));
    if(!ids.length)return;SPEC[k].models=ids;
    for(const m of L)if(m.target)RESOLVE[k][m.id]=m.target;};
  take('claude','claude');
  take('codex','codex');
  take('gemini','agy',id=>/^gemini/i.test(id));     // 다른 좌석과 계열이 겹치는 claude·gpt-oss 는 뺀다(4A 원칙)
  RESOLVE.codex['']=CATALOG&&CATALOG.codex_default?('목록의 sol 최신 → '+CATALOG.codex_default):'기본 모델(목록 없음) → config.toml';
  MVIEW=(CATALOG&&CATALOG.view)||null;              // 회차 5B — 계열별 최신 + 이전 판(목록 없음 = 내장 목록에 같은 규칙)
  if(MVIEW&&MVIEW.gemini)RESOLVE.gemini['']=MVIEW.gemini.first;
}
function catalogLine(){
  const el=$('#catline');if(!el)return;
  if(CATALOG&&CATALOG.ok){const A=CATALOG.agents||{};
    el.textContent='모델 목록 = 비서 모델 목록 한 곳 ('+['claude','codex','agy'].filter(a=>A[a]).map(a=>a+' '+A[a].state).join(' · ')+')';}
  else el.textContent='모델 목록 = 앱 내장 목록 ('+((CATALOG||{}).msg||'목록 없음')+')';
  fetch('/api/media_doctor').then(r=>r.json()).then(j=>{let m=document.getElementById('mdline');                        // 회차 5Q — 미디어 도구 1줄
    if(!m){m=document.createElement('div');m.id='mdline';m.style.cssText='font-size:12px;color:#667';el.after(m);}m.textContent=j.line||'';}).catch(()=>{});
}
async function loadConfigForm(){
  const r=await fetch('/api/config');const cfg=await r.json();
  $('#verify').checked=((cfg.report||{}).verify||'on')!=='off';   // 저장된 체크 기본값
  await loadCatalog();
  buildTuner(cfg);catalogLine();
}
// Perplexity 쿼터 잔량 — ⚙ 를 열 때와 질의가 끝났을 때 pwm usage 로 새로 읽는다(약 3초)
async function loadPplxQuota(){
  const el=$('#pplxq');
  if(el)el.textContent='잔량 조회 중…';
  try{const d=await (await fetch('/api/pplx_usage')).json();PQ=d;
    if(el)el.textContent=d.error?('잔량 확인 실패 — '+d.error)
      :`잔량 Pro Search ${d.pro} · Deep Research ${d.research??'?'} (${d.sub||'?'})`;
    pplxQuotaLabels();chipUsage();
  }catch(e){if(el)el.textContent='잔량 확인 실패';}
}
// 「Pro Search(기본 · 잔량 N) / Deep Research(잔량 N)」 — 회차 4A · 범위 7
function pplxQuotaLabels(){
  const s=$('#t-pplx-research');if(!s||!PQ||PQ.error)return;
  for(const o of s.options){
    if(o.value==='')o.textContent=`Pro Search (기본 · 잔량 ${PQ.pro})`;
    if(o.value==='on')o.textContent=`Deep Research (잔량 ${PQ.research??'?'})`;
  }
}
async function loadCodexUsage(){
  try{CXU=await (await fetch('/api/codex_usage')).json();}catch(e){}
  chipUsage();
}
$('#gear').onclick=()=>{if($('#tuner').classList.toggle('open')){loadPplxQuota();loadCodexUsage();}};

// 회차 5L — 종류 띠: 고르면 입력 1 + 깊이 3단 + 첨부(좌석·모델·검토·제한시간은 「자세히」 안) · 「직접 설정」 = 지금 동작 그대로
let KIND='',KDEPTH='deep';
function kindSet(k){
  KIND=k;const a=$('.ask');a.classList.toggle('kindmode',!!k);a.classList.toggle('kind-decision',k==='decision');
  a.classList.toggle('kind-engineers',k==='engineers');a.classList.toggle('kind-design',k==='design');   // 회차 5M
  a.classList.toggle('kind-legal',k==='legal');if(k==='legal')legalEst();                                 // 회차 5N
  document.querySelectorAll('#kindbar .kb').forEach(b=>{b.classList.toggle('sel',b.dataset.k===k);b.setAttribute('aria-pressed',b.dataset.k===k);});
  $('#level').disabled=!!k;
  window.designTools?.select(k==='design');
  kindInfo();
}
async function kindInfo(){
  const el=$('#kinfo');if(!KIND){el.textContent='고른 좌석이 답하고 서로 검증한 뒤 종합합니다. 좌석과 단계는 아래에서 바꿀 수 있습니다.';return}
  if(KIND==='design'){
    const mode=$('#k-dmode').value;
    el.textContent=({
      prepro:'기획과 반론을 글로 검토합니다. 그림·영상·음향을 만들지 않습니다.',
      keyart:'별도 의뢰한 원화 한 장만 그립니다. 검수 전 자동 채택하지 않습니다.',
      team:'팀 제작은 실제 생성과 검수를 포함합니다. 기획만 하려면 방식을 바꾸세요.',
      contest:'좌석별 출품과 심사를 진행합니다. 출품 형식과 자동 채택 설정을 확인하세요.'
    })[mode]||'산출 꼴과 방식은 브리프에 따라 정합니다. 제작 전 기획은 「영상 기획만」을 선택하세요.';
    return;
  }
  const requested=KIND;
  try{const d=await (await fetch('/api/kinds?kind='+KIND+'&depth='+KDEPTH)).json();
    if(KIND!==requested)return;
    const x=(d.kinds||[]).find(v=>v.kind===KIND)||{};
    el.textContent=({
      research:'좌석마다 출처를 달아 찾고, 막힌 것은 다른 좌석이 다른 길로 찾습니다. 못 찾은 것은 따로 적습니다.',
      decision:'선택지의 장단과 되돌리는 비용을 견주고 서로 반박한 뒤 결정문을 씁니다. 다수결로 정하지 않습니다.',
      engineers:'좌석마다 사본에서 고치고 기계로 검증한 뒤 가장 나은 안을 패치로 냅니다. 원 저장소에는 쓰지 않습니다.',
      legal:'양쪽 대리인과 재판부 3인을 좌석이 돌아가며 맡습니다. 결과의 분포는 실제 승소 가능성이 아닙니다.'
    })[KIND]||x.desc||'';
    el.title=x.desc||'';if(d.estimate&&KIND!=='legal')el.append(document.createElement('br'),d.estimate.replace(/^예상 — /,'예상: '));
    if(d.r5s&&d.r5s.pseudo_default===false&&!window._r5sPz){window._r5sPz=1;const s=$('#k-lpz');   // 회차 5S — 가명화 기본값을 규약 값(끔)에 맞춘다(한 번만 · 그 뒤 고른 값 유지)
      if(s){s.value='0';s.title='기본 끔 — 켜면 외부 좌석에는 가명본만 가고 복원표는 이 기기에 남는다';if(s.options[1])s.options[1].textContent='끔';}}
  }catch(e){if(KIND===requested)el.textContent='예상 — 읽기 실패';}
}
// 회차 5N — Legal 예상 1줄(첫 실행 — 계산값 · 서버 council_legal.estimate 와 같은 셈)
function syncDesignMode(){
  const mode=$('#k-dmode').value, planning=mode==='prepro', drawing=mode==='keyart';
  $('#k-pre').hidden=!planning;
  $('#k-art').hidden=!drawing;
  $('#k-exclude').hidden=$('#k-planphase').value!=='review';
  $('#k-contest').hidden=planning||drawing;
  const form=$('#k-form');
  if(planning||drawing){
    if(!form.disabled)form.dataset.before=form.value;
    form.value=planning?'video':'image';
  }else if(form.disabled){form.value=form.dataset.before||'';}
  form.disabled=planning||drawing;
  if(KIND==='design'){kindInfo();window.designTools?.preview();}
}
$('#k-dmode').addEventListener('change',syncDesignMode);
$('#k-planphase').addEventListener('change',syncDesignMode);
syncDesignMode();
</script>
<script src="/static/design_tools.js"></script>
<script>
window.designTools.select(KIND==='design');
function legalEstN(){const rep=+$('#k-lrep').value,ap=$('#k-linst').value==='appeal';
  if($('#k-lmode').value==='review')return{calls:3,lo:5,hi:15};
  const calls=1+rep*(8+(ap?4:0))+1,st=1+(5+(ap?2:0))*Math.max(1,Math.floor((rep+1)/2))+1;return{calls,lo:Math.round(st*3*0.6),hi:Math.round(st*3*1.4)};}
function legalEstLine(){const e=legalEstN();return '예상: 좌석을 약 '+e.calls+'번 부르고 '+e.lo+'~'+e.hi+'분 걸립니다(계산값).';}
function legalEst(){const el=$('#k-lest');if(el)el.textContent=legalEstLine();}
['#k-lrep','#k-linst','#k-lmode'].forEach(s=>{const x=$(s);if(x)x.onchange=legalEst;});
function kindDepth(dv){KDEPTH=dv;document.querySelectorAll('#kdepth button').forEach(x=>x.classList.toggle('sel',x.dataset.d===dv));kindInfo();}
document.querySelectorAll('#kindbar .kb').forEach(b=>b.onclick=()=>{
  if(b.classList.contains('soon')){$('#kinfo').textContent='ⓘ '+b.textContent+' 준비 중 — '+b.title.replace(/^준비 중 — /,'');return;}
  kindSet(b.dataset.k);});
document.querySelectorAll('#kdepth button').forEach(b=>b.onclick=()=>kindDepth(b.dataset.d));
$('#kmore').onclick=()=>{const on=$('.ask').classList.toggle('kindadv');$('#kmore').classList.toggle('open',on);$('#kmore').setAttribute('aria-expanded',on);};
$('#kd-go').onclick=async()=>{
  try{const r=await fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({reversible:$('#kd-rev').value,scope:$('#kd-scope').value,stakes:$('#kd-stk').value,question:$('#q').value})});
    const d=await r.json();$('#kinfo').textContent='판단표 — '+(d.line||d.out||'');
    if(d.level)kindDepth(d.level);}catch(e){$('#kinfo').textContent='판단표 — 읽기 실패';}
};

// 회차 5B-1(STEP 6) — 지난 기록 = 합의부 색인(최신순). 진행 중이면 누를 때 좌석 카드를 실시간으로(다른 세션이 부른 질의도).
const SEAT_KO={claude:'Claude',codex:'ChatGPT',gemini:'Gemini',pplx:'Perplexity'};
function hhmm(iso){if(!iso)return'';const t=new Date(iso);if(isNaN(t))return iso;
  const p=n=>String(n).padStart(2,'0');return `${t.getMonth()+1}월 ${t.getDate()}일 ${p(t.getHours())}:${p(t.getMinutes())}`;}
function fmtSec(x){x=+x||0;return x>=60?Math.round(x/60)+'분':Math.round(x)+'초';}
async function loadHistory(){
  let d;try{d=await (await fetch('/api/runs?limit=100')).json();}catch(e){return loadFiles();}
  const tb=$('#histbody');tb.innerHTML='';const sw=$('#histsw');sw.textContent='저장된 파일로 보기';sw.onclick=loadFiles;
  if(!d.runs||!d.runs.length){tb.innerHTML='<li><p>아직 기록이 없습니다.</p></li>';return}
  for(const r of d.runs){
    const e=r.end||{},c=r.caller||{};
    const who=[r.via||'모름',c.track,c.round,c.window].filter(Boolean).join(' · ');
    const seats=(r.seats||[]).map(k=>{const st=(r.live||{})[k]||(e.seats||{})[k]||'';
      const mm=(e.mismatch||[]).includes(k);
      return (SEAT_KO[k]||k)+(st?' '+st:'')+(mm?' (지정≠실제)':'')+(k==='pplx'&&r.pplx_auto?' (자동 추가)':'');}).join(', ')||'—';
    const LVK={review:'빠름',deep:'심화',intensive:'심층'},KDK={research:'Research',decision:'Decision',engineers:'Engineers',design:'Design',legal:'Legal'};
    const notes=(r.level==='intensive'&&e.rounds!=null?'<span class="htag">토의 '+e.rounds+'바퀴, '+(e.converged?'수렴':'남은 쟁점 '+(e.left||0))+'</span>':'')
      +((e.mismatch||[]).length?'<span class="htag warn">지정한 모델과 다른 좌석 있음</span>':'')
      +(e.attach_n?'<span class="htag warn">첨부와 어긋남 '+e.attach_n+'</span>':'')
      +(r.notes||[]).map(n=>'<span class="htag">'+esc(n)+'</span>').join('')
      +((e.switch||[]).length?'<span class="htag warn" title="'+esc((e.switch||[]).join(' / '))+'">좌석 전환</span>':'')
      +(e.pplx_partial?'<span class="htag warn" title="'+esc(e.pplx_partial)+'">Perplexity 부분 입력</span>':'')
      +(e.attach_partial?'<span class="htag warn" title="'+esc(e.attach_partial)+'">첨부 부분 전달</span>':'')   // 회차 5J
      +(e.quality_first?'<span class="htag" title="MCP·검토 호출 품질 우선 기본값(심화 이상·반박 뒤·종합 xhigh)">품질 우선</span>':'')
      ;
    const st=r.live?'진행 중':(e.state||'끝 기록 없음');
    const rs=r.res,iss=rs&&rs.n?`서로 검토 ${rs.n}건`+((rs['채택']||rs['기각']||rs['보류'])?` (채택 ${rs['채택']||0}, 기각 ${rs['기각']||0}, 보류 ${rs['보류']||0}, 미정 ${rs['미정']||0})`:''):'';
    const li=document.createElement('li'),line=[[KDK[r.kind]||r.kind||r.mode,LVK[r.level]].filter(Boolean).join(' '),hhmm(r.started_at||r.at),r.live?'':fmtSec(e.sec),/^(끝|완료|done|PASS)$/.test(st)?'':st,iss].filter(Boolean).join(', ');
    li.innerHTML=`<button type="button" title="부른 곳: ${attr(who)}&#10;좌석: ${attr(seats)}${r.host?'&#10;기기: '+attr(r.host):''}&#10;방식: ${attr(r.mode||'—')}"><b>${esc(r.q||'(질문 없음)')}</b><span class="s">${esc(line)}</span><span class="s">${esc(who)}${r.host?', '+esc(r.host):''}</span>${notes}</button>`;
    li.firstChild.onclick=()=>r.live?watchRun(r):openRun(r.run_id);tb.appendChild(li);
  }
}
function watchRun(r){
  if(jobId&&jobId!==r.run_id&&!confirm('지금 화면에서 보는 질의가 있습니다 — 이 질의 화면으로 바꿀까요?(그 질의는 계속 돕니다)'))return;
  startStage(r.run_id,r.seats||[],r.question_full||r.q||'',!!r.verify,{},'다른 곳('+(r.via||'모름')+')에서 부른 질의를 보고 있습니다 — 좌석 카드가 실시간으로 바뀝니다.');
  window.scrollTo(0,0);
}
let BACK=null;
function openOv(){BACK=document.activeElement;$('#viewer').style.display='block';$('#vwbody').scrollTop=0;document.body.style.overflow='hidden';$('#vwclose').focus();}
function plainView(){const vb=$('#vwbody');vb.classList.add('cr-md');vb.classList.remove('cr');return vb;}
async function openRun(id){
  $('#vwname').textContent='지난 기록';$('#vwmdl').textContent='';
  const vb=$('#vwbody');
  if(window.CR&&/^[0-9a-f]{6,16}$/.test(id)){              // 회차 5K — 지난 기록도 같은 읽기 화면(결과 머리 · 종합 본문 · 접는 구획)
    const rv=await fetch('/api/view/'+encodeURIComponent(id));
    if(rv.ok){vb.classList.remove('cr-md');CR.render(vb,await rv.json(),{onFollow:appFollow});openOv();return;}
  }
  const r=await fetch('/api/run/'+encodeURIComponent(id));const d=await r.json();
  plainView();
  vb.innerHTML=d.md?md(d.md):esc(d.error||'읽지 못함');
  openOv();
}
async function loadFiles(){
  const r=await fetch('/api/history');const d=await r.json();
  const sw=$('#histsw');sw.textContent='질문 기록으로 보기';sw.onclick=loadHistory;
  const tb=$('#histbody');tb.innerHTML='';
  if(!d.files.length){tb.innerHTML='<li><p>아직 저장된 파일이 없습니다.</p></li>';return}
  for(const f of d.files){
    const li=document.createElement('li');
    li.innerHTML=`<button type="button"><b>${esc(f.name)}</b><span class="s">${f.mtime}, ${(f.size/1024).toFixed(1)}KB</span>${f.note?'<span class="htag">'+esc(f.note)+'</span>':''}</button>`;
    li.firstChild.onclick=()=>openFile(f.name);tb.appendChild(li);
  }
}
async function openFile(name){
  const r=await fetch('/api/file?name='+encodeURIComponent(name));
  $('#vwname').textContent=name;$('#vwmdl').textContent='';
  plainView().innerHTML=md(await r.text());
  openOv();
}

$('#go').onclick=go;
$('#q').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))go();});
// 「종료」(회차 3) — 창 없이 도는 앱을 끄는 유일한 단추. 확인 뒤 Flask 와 이 앱이 띄운 pwm api(8080)를 끈다.
$('#quit').onclick=async()=>{
  const busy=!!jobId;
  if(!confirm((busy?'진행 중인 질의가 있습니다 — 종료하면 중단되고 저장되지 않습니다.\n\n':'')
      +'AI 합의부를 종료할까요?\n앱(8787)과 이 앱이 띄운 Perplexity 서버(pwm api · 8080)를 끕니다.\n'
      +'앱이 띄우지 않은 8080 프로그램은 건드리지 않습니다.'))return;
  let msg='';
  try{const d=await (await fetch('/api/shutdown',{method:'POST'})).json();msg=d.message||'';}catch(e){}
  if(timer)clearInterval(timer);
  document.body.innerHTML=`<div style="max-width:560px;margin:18vh auto;padding:0 20px;font:16px/1.7 var(--ui);color:var(--ink)">
    <h2>AI 합의부를 종료했습니다</h2>
    <p>${esc(msg)}</p><p>다시 쓰려면 <b>MultiAI.bat</b> 을 실행하십시오. 이 탭은 닫으셔도 됩니다.</p></div>`;
};
$('#viewmenu').replaceWith(CR.viewMenu());
$('#newq').onclick=()=>{document.body.classList.remove('staged');window.scrollTo(0,0);$('#q').focus();};
$('#backrun').onclick=()=>{document.body.classList.add('staged');window.scrollTo(0,0);};
kindSet('');
init();
</script>
</body>
</html>"""

# 회차 5K — 독립 읽기 화면(/view/<run> · 실록 대시보드 iframe·새 탭) — 그리기 부품은 앱 화면과 같은 파일
VIEW_PAGE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>합의부 결과 __RID__</title>
<link rel="stylesheet" href="/static/vendor/hljs-github.min.css">
<link rel="stylesheet" href="/static/council_render.css">
<link rel="stylesheet" href="/static/council_graph.css">
<script src="/static/vendor/marked.min.js"></script>
<script src="/static/vendor/purify.min.js"></script>
<script src="/static/vendor/highlight.min.js"></script>
<script src="/static/council_graph.js"></script>
<script src="/static/council_render.js"></script>
<style>html,body{margin:0;background:var(--bg)}#v{min-height:100vh}</style>
</head><body><main id="v" class="cr"><p class="cr-msg">불러오는 중입니다.</p></main>
<script>CR.load(document.getElementById('v'),'__RID__').then(function(d){if(d&&d.ui&&d.ui.title)document.title=d.ui.title+' - 합의부';});</script>
</body></html>"""


def inline_page(page, up=""):
    """화면 파일(/static 의 꾸밈·스크립트)을 글 안에 넣어 한 장으로 보낸다. 대시보드가 이 앱을 /council/ 아래로 중계할 때
       /static 주소는 닿지 않고, 바깥 기기 화면의 보안 규칙은 안에 적힌 스크립트만 허용한다. 글꼴은 상대 주소(up = 위로 가는 경로)로 부르고
       못 받으면 기기 글꼴로 보인다."""
    def rd(u):
        with open(os.path.join(app.static_folder, *u.split("/")), encoding="utf-8") as fh:
            return fh.read()

    def css(m):
        return "<style>\n" + rd(m.group(1)).replace("url(/static/", f"url({up}static/") + "\n</style>"

    def js(m):                                          # 글 안에서는 </script 와 <!-- 가 스크립트를 끊는다
        t = re.sub(r"</(script)", r"<\\/\1", rd(m.group(1)), flags=re.I).replace("<!--", "<\\x21--")
        return "<script>\n" + t + "\n</script>"
    page = re.sub(r'<link rel="stylesheet" href="/static/([\w./-]+)">', css, page)
    return re.sub(r'<script src="/static/([\w./-]+)"></script>', js, page)


@app.get("/")
def index():
    return Response(inline_page(PAGE), mimetype="text/html")


LAUNCH_CHECK = os.path.join(base_dir(), "_state", "launch_check.txt")   # MultiAI.bat 이 쓰는 4엔진 점검 결과


def launch_check():
    """실행기(MultiAI.bat)의 기동 점검 결과 — 창이 닫히므로 앱 하단 상태줄에 보인다(회차 3).
       파일 형식: 한 줄에 「OK 내용」 또는 「X 내용」. 시각은 파일 수정 시각."""
    try:
        st = os.stat(LAUNCH_CHECK)
        with open(LAUNCH_CHECK, encoding="utf-8-sig", errors="replace") as fh:
            lines = [ln.strip() for ln in fh if ln.strip()]
    except OSError:
        st, lines = None, []
    out = []
    for ln in lines[:12]:
        tag, _, text = ln.partition(" ")
        out.append(dict(ok=tag.upper() == "OK", text=_redact(" ".join(text.split()))[:160]))
    ws = CMED.sync_state()                            # 작업자(새PC) 코드 판 대조 — 어긋나면 상태줄에 드러난다
    if ws:
        out.append(dict(ok=ws["ok"], text=_redact(f"{ws['line']} ({ws['at']})")[:160]))
    if not out:
        return None
    return dict(at=time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)) if st else ws["at"], lines=out)


# 자원 → 쓰이는 단계 (① 답변 · ② 법제처 사건번호 조회 · ③ 검증대장 · ④ 보고서 · ⑤ 재검토). 회차 3 STEP 6.
MCP_USE = {
    "korean-law": "법령·판례 조회 도구 — ① Claude 답변 · ③ 검증대장(Claude 도구) · ② 판례 2차 조회(번호 검색 미발견 때)",
    "assembly-api": "국회 의안·회의록 도구 — ① Claude 답변 · ③ 검증대장(Claude 도구)",
}
# 회차 5C(STEP 3 · 합의부 창 판단 · 비서제작 Q2) — 볼트 .env 에서 읽는 키를 두 목록으로 가른다.
#   ENGINE_ENV_KEYS = 엔진 CLI 하위 환경에 넣는 키 — 연구 도구의 law.go.kr 조회용 법제처 키만.
#   APP_ENV_KEYS    = 앱이 직접 읽는 키(_env2) — Perplexity pwm 주소·키 · Gemini API(⚙ 방식 api 일 때만). 엔진에는 넘기지 않는다.
ENGINE_ENV_KEYS = {"LAW_OC", "LAW_GO_KR_API_KEY"}
APP_ENV_KEYS = {"PPLX_BASE_URL", "PPLX_API_KEY", "GEMINI_API_KEY"}
KEYS_USED = ENGINE_ENV_KEYS | APP_ENV_KEYS        # 볼트 .env 에서 읽어 두는 키(EXTRA_ENV) — 그 밖의 키는 읽지도 않는다


def resource_lines(cfg=None):
    """하단 상태줄 「자원 연동」 — 각 자원이 어느 단계에서 쓰이는지 한 줄씩. 값은 싣지 않는다(이름·유무만)."""
    cfg = cfg or CFG
    mcpdir = (cfg.get("claude") or {}).get("mcpdir", "")
    keys = set(EXTRA_ENV)
    _, servers = _mcp_servers(mcpdir)
    src = law_oc_source(cfg)
    out = [dict(ok=src != "none",
                name="법제처 OC — " + {"vault": "볼트 .env 의 LAW_OC", "override": "⚙ 수동 덮어쓰기",
                                     "env": "환경변수 LAW_GO_KR_OC", "none": "없음"}[src],
                use=("② 법제처 사건번호 조회(앱이 직접 · 「검증·종합보고서」 체크와 무관)"
                     if src != "none" else "판례 자동검증 꺼짐 — 볼트 .env 에 LAW_OC 를 넣으십시오"))]
    for s in servers:
        out.append(dict(ok=True, name=f"MCP {s} (Claude)", use=MCP_USE.get(s, "① Claude 답변 · ③ 검증대장(Claude 도구)")))
    if not servers:
        out.append(dict(ok=False, name="Claude MCP", use="MCP 폴더(.mcp.json) 없음 — ① 답변·③ 검증대장이 법령 도구 없이 돈다"))
    out.append(dict(ok=None, name="Codex·Gemini(agy) MCP", use="각자 설정 파일(korean-law·kordoc) — ① ChatGPT·Gemini 답변"))
    pp = bool(_env2("PPLX_BASE_URL") or _env2("PPLX_API_KEY"))
    out.append(dict(ok=pp, name="Perplexity pwm (PPLX_BASE_URL)",
                    use="① Perplexity 답변 · ⑤ 재검토(고른 때)" if pp else "없음 — Perplexity 좌석 비활성"))
    if "GEMINI_API_KEY" in keys:
        out.append(dict(ok=None, name="GEMINI_API_KEY",
                        use="쓰지 않음 — 유료 등급 키(과금). Gemini 좌석은 agy 구독(⚙ 방식 api 를 고를 때만 — 비권장)"))
    if _ENV_OTHER["n"]:                   # 회차 5A — 이름은 싣지 않는다(개수만) · 엔진에 넘기지도 않는다
        out.append(dict(ok=None, name=f"그 밖의 볼트 키 {_ENV_OTHER['n']}개",
                        use="합의부가 쓰지 않음 — 엔진 CLI 에도 넘기지 않음(허용 목록 밖)"))
    return out


@app.get("/api/engines")
def api_engines():
    keys = refresh_extra_env((CFG.get("claude") or {}).get("mcpdir", ""))
    _, servers = _mcp_servers((CFG.get("claude") or {}).get("mcpdir", ""))
    gq = ""
    if _AGY_LAST.get("until") and _AGY_LAST["until"] > time.time():
        gq = (f"Gemini(agy) {AGY_QUOTA_TAG} — 초기화까지 {_left_text(int(_AGY_LAST['until'] - time.time()))}"
              f"({time.strftime('%m-%d %H:%M', time.localtime(_AGY_LAST['until']))} 무렵) · "
              f"마지막 확인 {time.strftime('%H:%M', time.localtime(_AGY_LAST['at']))} · {_AGY_LAST.get('result', '')}")
    return jsonify(dict(
        engines={k: dict(label=v["label"], note=v["note"], available=v["check"]())
                 for k, v in ENGINE_DEFS.items()},
        env_keys_n=len(keys), mcp_servers=servers,          # 회차 5A — 키 이름 목록은 내보내지 않는다(개수만)
        launch=launch_check(), resources=resource_lines(), gemini_quota=gq,
        codex_usage=codex_usage(), bad_models=_bad_models(),     # 회차 4A — 호출 0회(세션 기록·저장 파일)
        save_dir=os.path.abspath(SAVE_DIR)))


@app.get("/api/model_catalog")
def api_model_catalog():
    """회차 5A(D-6N K2·K3 이식) — ⚙ 모델 칸의 목록 = 비서 모델 목록 한 곳(Claude Models API · codex debug models · agy models).
       목록이 없으면 ok=False + 사유 → 화면은 내장 목록으로 돌아가고 그렇게 적는다. codex_default = 모델 칸을 비웠을 때 쓸 sol 최신."""
    d, why = load_catalog()
    # 회차 5P(1-1·1-2) — 화면 목록 = 계열마다 현행 + 직전 1개(사라진 판 뺌) · 옛 함수 model_views 를 거쳐 · 출처 1줄(model_src)
    if d is None:       # 회차 5B — 목록 파일이 없는 기기(보급용)도 내장 목록에 같은 규칙(계열별 최신 + 이전 판)을 적용한 view 를 준다
        _v, _src, _tb = CMOD.views(None, vault=vault_dir(), agy_default=_agy_default_model())
        return jsonify(dict(ok=False, msg=why, agents={}, codex_default="", view=_v, model_src=_src["line"], pruned=_tb))
    out = {}
    for ag, v in (d.get("agents") or {}).items():
        ms = []
        for m in (v or {}).get("models") or []:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            if ag == "agy" and m.get("efforts") and m.get("join"):
                ms += [dict(id=f"{m['id']}-{e}", label=f"{m.get('label') or m['id']} · {e}") for e in m["efforts"]]
            else:
                ms.append(dict(id=m["id"], label=m.get("label") or m["id"], target=m.get("target") or ""))
        st = ("갱신 " + str((v or {}).get("at") or "")[:16].replace("T", " ")
              + ("" if (v or {}).get("ok", True) else " · 최근 갱신 실패"))
        out[ag] = dict(models=ms, state=st)
    cd = codex_sol_latest(catalog=d)
    _v, _src, _tb = CMOD.views(d, vault=vault_dir(), agy_default=_agy_default_model(), codex_default=cd)
    return jsonify(dict(ok=True, at=d.get("at"), agents=out, codex_default=cd, view=_v, model_src=_src["line"], pruned=_tb))


@app.get("/api/codex_usage")
def api_codex_usage():
    """Codex 주간 사용량(%) — 최근 세션 기록의 rate_limits 에서 읽는다(Codex 호출 0회)."""
    return jsonify(codex_usage(max_age=15))


@app.get("/api/ping")
def api_ping():
    """실행기가 8787 에 떠 있는 것이 이 앱인지 확인할 때 쓴다(중복 기동 방지)."""
    return jsonify(app="multiai", pid=os.getpid())


@app.get("/api/config")
def api_config_get():
    # 법제처 OC 수동 덮어쓰기 값은 내보내지 않는다 — 출처만(_oc.source). 화면에 값이 보이면 안 된다(회차 3).
    out = json.loads(json.dumps(CFG))
    out.setdefault("verify", {})["law_oc"] = ""
    out["_oc"] = {"source": law_oc_source()}
    return jsonify(out)


@app.get("/api/pplx_usage")
def api_pplx_usage():
    """Perplexity 쿼터 잔량(⚙ 표시용). pwm usage 1회 약 3초 — 20초 안의 재요청은 직전 값을 쓴다."""
    d = _PWM_USAGE_CACHE.get("data")
    if d is None or time.time() - _PWM_USAGE_CACHE["ts"] > 20:
        d = pwm_usage()
    return jsonify(d)


@app.post("/api/config")
def api_config_set():
    d = request.get_json(force=True) or {}
    for k in DEFAULT_CONFIG:
        if k in d and isinstance(d[k], dict):
            for field in DEFAULT_CONFIG[k]:
                if field in d[k] and isinstance(d[k][field], str):
                    CFG[k][field] = d[k][field].strip()
    save_config(CFG)
    return jsonify(ok=True)


@app.post("/api/ask")
def api_ask():
    d = request.get_json(force=True) or {}
    # 회차 5L — 종류(kind): 종류 기본값(모드·수준·좌석·기능)을 호출자가 주지 않은 칸에만 · kind 없으면 d 그대로(바이트 같은 동작)
    try:
        d, _kinfo = CK.apply_kind(d)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    _kprec = []
    _r5s = {}
    if _kinfo.get("kind_used"):
        _krole = CK.kind_role(_kinfo["kind_used"])
        if _kinfo["kind_used"] == "decision" and CM.r5l_on(dict(mode=d.get("mode"), features=_features_arg(d)), "precedent"):
            try:
                _pc = CM.r5l_conf("precedent")
                _vd = vault_dir(CFG)
                _kprec = CK.find_precedents(d.get("question") or "", CK.prec_load(CK.prec_path(_vd)),
                                            track=str((d.get("caller") or {}).get("track") or "") if isinstance(d.get("caller"), dict) else "",
                                            k=int(_pc.get("k") or 3), thr=float(_pc.get("thr") or 0.25), ledger=CK.ledger_read(_vd))
            except Exception:
                _kprec = []
            if _kprec:
                _krole = (_krole + "\n\n" + CK.precedent_block(_kprec)).strip()
        if _kinfo["kind_used"] in ("research", "decision"):               # 회차 5S — 전문가 팩(질문 낱말·호출 칸 expert) · 끄면 빈 dict = 5R 지시문 그대로
            _r5s = CX.prepare(d, _kinfo)
            _xb = CX.block(_kinfo["kind_used"], _r5s.get("expert"), "seat") if _r5s else ""
            if _xb:
                _krole = (_krole + "\n\n" + _xb).strip()
        if _krole:
            d = dict(d, _kind_role=_krole)
    try:                                                                  # 회차 5M — engineers·design: 대상·첨부 묶음·검증 명령·출품 꼴(그 밖 = 빈 dict)
        d, _r5m = CE.prepare(d, _kinfo)
        d, _r5n = CL.prepare(d, _kinfo)                                   # 회차 5N — legal: 가명화(외부 좌석에 보내기 전) · 편성(그 밖 = 빈 dict)
    except (ValueError, OSError) as e:
        return jsonify(error=f"{_kinfo.get('kind_used')} — {e}"), 400
    if _kinfo.get("kind_used") in ("engineers", "design", "legal"):       # 회차 5S — 전문가 팩(분야 팩 + 대상 폴더 기술 묶음 · 꼴 + 세부 · 사건 꼴 + 법률 분야)
        _r5s = CX.prepare(d, _kinfo, _r5m, _r5n)
        if _r5s and (_r5n or {}).get("mode") == "review" and d.get("_kind_role"):   # Legal 서면 검토(M3·M7·M9 그대로) — 그 사건 꼴의 서면 기준 + 분야 점검을 역할 글 뒤에
            _xb = CX.block("legal", _r5s.get("expert"), "brief")
            if _xb:
                d = dict(d, _kind_role=(str(d["_kind_role"]).rstrip() + "\n\n" + _xb).strip())
        if (_r5n or {}).get("pz_default_off") and d.get("_kind_role"):                # 가명화하지 않은 서안(기본 끔) — 서면 검토 역할 글의 「서안의 가명 …」 문장을 싣지 않는다
            d = dict(d, _kind_role=re.sub(r"[ \t]*서안의 가명\([^)\n]*\)은 그대로 쓰고 실제 이름을 추측하지 않는다\.", "", str(d["_kind_role"])))
    q = (d.get("question") or "").strip()
    # 회차 5B — 호출 계약 v1(docs/호출계약_v1.md): 선택 필드 mode·files·folder·caller·author_company·limits·gate_reports.
    #   새 필드를 보내지 않으면 종전과 똑같이 동작한다(mode = 체크 상태에 따라 M1/M2).
    try:
        mx = _ask_contract(d, q)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    q, eng = mx["question"], mx["engines"]
    if not q or not eng:
        return jsonify(error="질문과 엔진을 확인하세요."), 400

    # 이번 질문에만 적용할 설정 — 보내지 않은 항목은 저장된 기본값을 따른다
    over = d.get("settings") or {}
    jobcfg = {}
    for k in eng:
        base = dict(CFG.get(k, {}))
        if isinstance(over.get(k), dict):
            for f, v in over[k].items():
                if f in base and isinstance(v, str):
                    base[f] = v.strip()
        jobcfg[k] = base
    if "claude" not in jobcfg:                      # 교차검증용
        jobcfg["claude"] = dict(CFG["claude"])
    for blk in ("verify", "report", "quick"):
        base = dict(CFG.get(blk, {}))
        if isinstance(over.get(blk), dict):
            for f, v in over[blk].items():
                if f in base and isinstance(v, str):
                    base[f] = v.strip()
        jobcfg[blk] = base
    # 회차 5B-1(R1·G3) — 좌석별 덮어쓰기 seat_cfg: 준 좌석·준 칸만 바꾸고(빈 값은 덮지 않는다) 나머지는 config.json 기본.
    seat_src = {}
    for k, sc in mx["seat_cfg"].items():
        if k not in jobcfg:
            continue
        src = {f: "기본값" for f in ("model", "effort")}
        for f, v in sc.items():
            jobcfg[k][f] = v
            src["model" if f == "model" else "effort" if f in ("effort", "context") else f] = "호출자"
        seat_src[k] = src
    for k in eng:
        seat_src.setdefault(k, {"model": "기본값", "effort": "기본값"})
    _design_tools = None
    if _kinfo.get("kind_used") == "design":
        # Re-evaluate on the server before creating a job. A preview is never authority.
        import council_design_tools as DT
        try:
            _design_tools = DT.prepare(d, _r5m, dict(kind="design", engines=eng, cfg=jobcfg,
                                                       limits=mx["limits"], features=mx["features"]))
        except (ValueError, TypeError):
            return jsonify(error="Design 작업과 호출 한도를 확인하세요."), 400
        # Existing key-art requests with too few reviewers keep their no-call hold report.
        if _design_tools["blocked"] and _design_tools["missing"] != ["art_seats"]:
            return jsonify(error=_design_tools["summary"] + " · " + " ".join(_design_tools["fixes"]),
                           design_tools=_design_tools), 409
    refresh_extra_env((jobcfg.get("claude") or {}).get("mcpdir", ""))

    ws_id = d.get("ws") or ""
    wsp = ws_path(ws_id)
    ws_write = bool(d.get("ws_write")) and bool(wsp)     # 회차 5C — 기본 거짓(MCP·명령줄·API) · 화면 체크 기본값은 그대로
    if wsp:
        for k in eng:
            jobcfg[k]["_ws"] = wsp           # 각 엔진을 이 폴더에서 실행
        jobcfg["claude"]["_ws"] = wsp
    for k in list(jobcfg):
        if k in ENGINE_DEFS or k == "claude":
            jobcfg[k]["_ws_write"] = "1" if ws_write else ""

    job_id = uuid.uuid4().hex[:10]
    verify = mx["verify"]
    JOBS[job_id] = dict(
        id=job_id, question=q, engines=eng,
        verify=verify, timeout=int(d.get("timeout", 1800)),   # 기본 30분(회차 2)
        cfg=jobcfg,
        ws=(ws_id if wsp else ""), ws_write=ws_write, ws_files=[],
        settings={k: settings_badge(k, jobcfg[k]) for k in eng},
        results={k: dict(status="running", output="", sec=0.0) for k in eng},
        verify_status="idle", verify_output="",
        report_status="idle", report_output="", internal_output="",
        review_status="idle", review_output="", review_by="", review_badge="",
        reviewer=((d.get("reviewer") or "") if verify else ""),   # 체크 끔이면 재검토도 없다(회차 3)
        parent=(d.get("parent") if d.get("parent") in JOBS else ""),
        case_status="idle", case_table=None, stages=[],
        no_ctx=bool(d.get("no_ctx")), phase="answer", _ctx={},
        file="", done=False,
        mode=mx["mode"], files=mx["files"], folder=mx["folder"], caller=mx["caller"],
        author_company=mx["author_company"], limits=mx["limits"], gate_reports=mx["gate_reports"],
        post_5c=mx["post_5c"], criteria=mx["criteria"], issues=[], seat_calls=[],
        via=mx["via"], pplx_auto=mx["pplx_auto"], excluded=mx["excluded"], seat_cfg=mx["seat_cfg"],
        seat_cfg_src=seat_src, features=mx["features"], attach_info=mx["attach_info"])
    JOBS[job_id]["features_on"] = CM.features_snapshot(JOBS[job_id])     # 회차 5D — 이 질의에서 켜진 기능(meta·결과에)
    if _kinfo:                                                              # 회차 5L — 종류 · 고른 까닭 · 붙은 기본값(kind 없으면 칸 없음)
        JOBS[job_id].update(kind=_kinfo["kind"], kind_req=_kinfo["kind_req"], kind_used=_kinfo.get("kind_used") or "",
                            kind_reason=_kinfo["kind_reason"], kind_note=_kinfo["note"], kind_applied=_kinfo["applied"],
                            _kind_qhead=((d["_kind_role"].strip() + "\n\n[질문]\n") if d.get("_kind_role") else ""), _r5l_prec=_kprec)
    if _r5m:
        JOBS[job_id]["_r5m"] = _r5m
    if _design_tools:
        JOBS[job_id]["_design_tools"] = _design_tools
    if _r5n:
        CL.attach(JOBS[job_id], _r5n)
    _so = CX.synth_opt(d) if CX.master() else ""                          # 회차 5S — 종합·검증대장·사회자를 맡을 엔진(호출 칸 synth_engine · 빈 값 = 값 칸 r5s.synth.engine = Claude)
    if _r5s or _so:
        JOBS[job_id]["_r5s"] = dict(_r5s, **({"synth_engine": _so} if _so else {}))
    JOBS[job_id]["opts"] = mx.get("opts") or {}                           # 회차 5E — 값 칸(rebut_start · report_effort · 시험 경로 replay)
    JOBS[job_id]["level"] = mx.get("level") or ""                         # 회차 5F — 검토 3단계(빈 값 = 규약 기본 = 심화 검토)
    JOBS[job_id]["level_src"] = "호출자" if mx.get("level") else "기본값"
    # 회차 5J(STEP 3) — MCP 로 부른 질의 + M3·M7·M9 = 품질 우선 기본값(호출자 값 우선 · 화면 M1·M2 는 그대로)
    _raw_f = d.get("features") if isinstance(d.get("features"), dict) else {}
    JOBS[job_id]["quality_first"] = CM.apply_quality_first(JOBS[job_id], _raw_f, mx.get("level") or "", seat_src)
    if JOBS[job_id]["quality_first"]:
        JOBS[job_id]["features_on"] = CM.features_snapshot(JOBS[job_id])
        JOBS[job_id]["settings"] = {k: settings_badge(k, jobcfg[k]) for k in eng}
    _r5o_usage(JOBS[job_id], eng, jobcfg)                                 # 회차 5O(STEP 3) — 사용량 인지 편성(값 칸 · 기본 decision 만 · 끄면 칸 없음)
    _r5p_models(JOBS[job_id], eng, jobcfg)                                # 회차 5P(STEP 1) — 모델 출처 1줄 · Gemini 기본이 사라진 판이면 출처 현행 명시(값 칸)
    # 회차 5J(STEP 1·2) — 첨부 좌석 대체 · M3 문서 블록(미리 — council_ask 응답부터 부분 전달 경고) · Perplexity 받을 글 미리 재기
    JOBS[job_id]["_attach_subs"] = mx.get("attach_subs") or []
    if mx["mode"] == "M3" and CM.r5j_attach_on("M3"):
        _inp = CM.collect_inputs(mx["files"], mx["folder"])
        _body, _infos, _subs = CM.m3_attach(JOBS[job_id], _inp["docs"], eng)
        JOBS[job_id].update(_m3_inp=_inp, _m3_body=_body, attach_info=_infos, _attach_subs=_subs)
    if JOBS[job_id]["_attach_subs"]:
        if mx["mode"] == "M3":
            CM.precheck_fit(JOBS[job_id], CM.guide_head(JOBS[job_id]) + "\n\n".join(JOBS[job_id]["_m3_body"]))
        else:
            CM.precheck_fit(JOBS[job_id])
    JOBS[job_id]["r5f_on"] = CM.r5f_snapshot(JOBS[job_id])
    JOBS[job_id]["r5g_on"] = CM.r5g_snapshot(JOBS[job_id])                # 회차 5G — 이 질의에서 켜진 5G 기능
    JOBS[job_id]["r5h_on"] = CM.r5h_snapshot(JOBS[job_id])                # 회차 5H — 표적 토의·결론 기호·바퀴 상한 전 닫음·보충 상한·M3 이유 칸
    if CM.level_of(JOBS[job_id]) == "review":                            # 검토 — 좌석 시간 상한(설정 r5f.review.seat_sec)
        JOBS[job_id]["timeout"] = min(JOBS[job_id]["timeout"], int(CM.r5f_conf("review").get("seat_sec") or 600))
    _eff = CM.feature_opt(JOBS[job_id], "report_effort")
    if _eff:
        JOBS[job_id]["cfg"]["report"] = dict(JOBS[job_id]["cfg"].get("report") or CFG.get("report", {}), effort=_eff)
    if JOBS[job_id]["opts"].get("replay"):
        try:
            CM.load_replay(JOBS[job_id], CFG)
        except Exception as e:
            JOBS.pop(job_id, None)
            return jsonify(error=f"replay — {e}"), 400
    if mx["mode"] in ("M3", "M9"):
        JOBS[job_id]["cfg"].setdefault("report", dict(CFG.get("report", {})))
    CM.run_start(JOBS[job_id])
    _log(f"[{job_id}] 질의 개시 — {mx['mode']} · 엔진 {','.join(eng)} · 검증·보고서 {'켬' if verify else '끔'}"
         f" · 재검토 {JOBS[job_id]['reviewer'] or '없음'} · 질문 {len(q)}자"
         + (f" · 입력 파일 {len(mx['files'])}" + (" · 폴더" if mx["folder"] else "") if mx["files"] or mx["folder"] else "")
         + (f" · 호출자 {mx['caller'].get('track', '')}" if mx["caller"] else "")
         + f" · 경로 {mx['via']}" + (" · Perplexity 자동 추가(호출자가 뺌)" if mx["pplx_auto"] else "")
         + (f" · 좌석별 지정 {json.dumps(mx['seat_cfg'], ensure_ascii=False)}" if mx["seat_cfg"] else "")
         + (f" · ChatGPT {jobcfg['codex'].get('mode') or 'fast'}" if "codex" in eng else "")
         + (f" · 수준 {CM.level_label(JOBS[job_id])}({JOBS[job_id]['level_src']})" if CM.level_of(JOBS[job_id]) else ""))
    _cew = CE.worker_of(JOBS[job_id]) or CL.worker_of(JOBS[job_id])     # 회차 5M·5N — engineers·design·legal 모의재판 전용 작업 스레드(그 밖 None = 지금 그대로)
    target = _cew or (CM.mode_worker if mx["mode"] in ("M3", "M9") else worker)
    threading.Thread(target=(_job_thread(target, job_id) if CX.master() else target),    # 회차 5S — 스레드에 질의 id(좌석 밖 호출의 종합 엔진·경고 기록용)
                     args=(JOBS[job_id],) if (_cew or mx["mode"] in ("M3", "M9")) else (job_id,),
                     daemon=True).start()
    _ul = ((JOBS[job_id].get("r5o") or {}).get("usage") or {}).get("line") or ""
    if _ul:                                                                    # 회차 5O — 부르기 전 응답에도 1줄(조정이 있을 때만 칸)
        JOBS[job_id]["_usage_line"] = _ul
    return jsonify(job=job_id, settings=JOBS[job_id]["settings"], mode=mx["mode"],
                   **({"design_tools": _design_tools} if _design_tools else {}),
                   **({"usage_line": _ul} if _ul else {}),
                   level=CM.level_of(JOBS[job_id]), level_ko=CM.level_label(JOBS[job_id]),
                   run_dir=JOBS[job_id].get("run_dir", ""), seats=eng,
                   pplx_auto=mx["pplx_auto"], excluded=mx["excluded"],
                   seat_cfg={k: CM.seat_designations(JOBS[job_id]).get(k) for k in eng},
                   attach_partial_line=CM.attach_partial_line(JOBS[job_id]),                     # 회차 5J — 응답 머리부터
                   attach=CM.r5j_meta(JOBS[job_id]).get("attach") or [],
                   quality_first=JOBS[job_id].get("quality_first") or {},
                   **({} if not _kinfo else dict(kind=_kinfo["kind"], kind_req=_kinfo["kind_req"], kind_reason=_kinfo["kind_reason"],
                                                 kind_note=_kinfo["note"], kind_applied=_kinfo["applied"],
                                                 precedents=[dict(run_id=p["run_id"], overlap=p["overlap"], reversed=p["reversed"]) for p in _kprec])),
                   note=("Perplexity 자동 추가 — 호출자가 뺌(사용자 결정 · 서버가 넣음)" if mx["pplx_auto"] else ""))


def _resolve_path(p):
    """호출 계약의 경로 — 절대경로 그대로 · 상대경로는 볼트의 상위(…/Claude) 기준(없으면 현재 폴더)."""
    p = os.path.expanduser(str(p).strip())
    if os.path.isabs(p):
        return os.path.normpath(p)
    v = vault_dir()
    base = os.path.dirname(os.path.normpath(v)) if v and os.path.isdir(v) else os.getcwd()
    return os.path.normpath(os.path.join(base, p))


def _ask_contract(d, q):
    """/api/ask 새 필드 해석(회차 5B). 반환 dict(mode, question, engines, verify, files, folder, caller, author_company,
       limits, gate_reports, post_5c). 잘못된 값은 ValueError(400)."""
    proto = CM.load_protocol()
    mode = str(d.get("mode") or "").strip().upper()
    if mode and mode not in CM.MODES:
        raise ValueError(f"mode 는 M1~M9 중 하나 — 받은 값 {mode!r}")
    if not mode:
        mode = "M2" if d.get("verify") else "M1"
    files = [_resolve_path(x) for x in (d.get("files") or []) if str(x).strip()]
    bad = [f for f in files if not os.path.isfile(f)]
    if bad:
        raise ValueError("files 에 없는 파일: " + ", ".join(bad[:3]))
    folder = _resolve_path(d["folder"]) if str(d.get("folder") or "").strip() else ""
    if folder and not os.path.isdir(folder):
        raise ValueError("folder 가 없는 폴더: " + folder)
    gates = [_resolve_path(x) for x in (d.get("gate_reports") or []) if str(x).strip()]
    caller = {k: str(v)[:120] for k, v in (d.get("caller") or {}).items()} if isinstance(d.get("caller"), dict) else {}
    author = str(d.get("author_company") or "").strip().lower()
    lim = dict(proto.get("limits") or {"seat_calls": 20, "items": 300})
    for k, v in ((d.get("limits") or {}) if isinstance(d.get("limits"), dict) else {}).items():
        if k in ("seat_calls", "items"):
            try:
                lim[k] = max(1, int(v))
            except (TypeError, ValueError):
                raise ValueError(f"limits.{k} 는 정수")
    md = CM.mode_def(mode, proto)
    eng = [e for e in d.get("engines", []) if e in ENGINE_DEFS]
    post_5c = False
    attach_info = []
    if mode in ("M3", "M9"):
        if not files and not folder:
            raise ValueError(f"{mode} 는 files 또는 folder 가 필요합니다")
        eng = CM.seats_for(mode, author, eng or None, proto)
        verify = False
    else:
        if md.get("run") == "m2_with_role":            # M4~M8 — M2 경로에 역할 지시문(전용 후처리 5C)
            post_5c = True
            if md.get("seats") == "exclude_author_2":
                eng = CM.seats_for(mode, author, eng or None, proto)
            q = (md.get("role") or "").strip() + "\n\n[입력]\n" + q if q else q
        if d.get("_kind_role") and q:                 # 회차 5L — 종류 역할 지시문(+ Decision 선례) · kind 없으면 이 줄 없음
            q = d["_kind_role"].strip() + "\n\n[질문]\n" + q
        verify = mode in ("M2",) or post_5c
        if files and not CM.r5j_attach_on(mode):        # 회차 5J 끔(규약 r5j.attach.enabled) — 종전: 파일당 앞 2만 자
            parts = []
            use_cache = CM.feature_on(dict(mode=mode, features=_features_arg(d)), "attach_cache")   # 회차 5D(Q4-1)
            for f in files:
                t, err, info = CM.cached_extract(f, 20000, use_cache)
                attach_info.append(info)
                parts.append(f"=== 첨부: {os.path.basename(f)} ===\n" + (t if not err else f"(읽지 못함 — {err})"))
            q = q + "\n\n" + "\n\n".join(parts) if q else ""
    # 회차 5B-1(STEP 5) — Perplexity 좌석은 모든 모드에서 빼지 못한다(사용자 결정 10-21 · 11-17 재확인). 받은 engines 에
    #   pplx 가 없으면 서버가 더한다(뺀 이유 문구는 받지 않는다). 예외 = exclude_author_2 모드에서 작성 회사가 perplexity.
    pplx_auto = False
    rule = md.get("seats") or "all"
    if "pplx" not in eng and not (rule == "exclude_author_2" and author == "perplexity"):
        eng = list(eng) + ["pplx"]
        pplx_auto = True
    # 회차 5B-1(R3) — 네 좌석 중 빠진 좌석 · 이유(호출자가 준 글 · exclude_reason {좌석: 글}). 규약이 뺀 좌석은 규약 이유.
    why = d.get("exclude_reason") if isinstance(d.get("exclude_reason"), dict) else {}
    excluded = []
    for k in ENGINE_DEFS:
        if k in eng:
            continue
        if rule == "exclude_author_2" and CM.company_of(k, proto) == (author or "unknown"):
            excluded.append(dict(seat=k, why=f"규약 — 작성 회사({author or '모름'}) 좌석 제외", by="규약"))
        elif rule == "exclude_author_2" and str(why.get(k) or "").strip() == "":
            excluded.append(dict(seat=k, why="규약 — 작성 회사 제외 2좌석(seat_order)", by="규약"))
        else:
            excluded.append(dict(seat=k, why=str(why.get(k) or "").strip()[:200], by="호출자"))
    attach_subs = []
    if files and mode not in ("M3", "M9") and CM.r5j_attach_on(mode):
        # 회차 5J(STEP 1) — 첨부 전문 전달: 좌석이 받는 글 = 좌석 길(파일 전문 · Perplexity 나눠 줄임) · 질문 사본(검증·종합 단계) = 종전 길이 + 전달 방식 1줄
        use_cache = CM.feature_on(dict(mode=mode, features=_features_arg(d)), "attach_cache")
        txt, attach_info, attach_subs = CM.build_attach(files, mode, eng, use_cache)
        q = q + "\n\n" + txt if q else ""
    seat_cfg = parse_seat_cfg(d.get("seat_cfg"))
    via = str(d.get("via") or "").strip()
    via = via if via in ("화면", "API", "명령줄", "MCP") else "API"
    criteria = ""
    if mode in ("M3", "M9"):                            # 질문 칸 = 검수 기준(선택) · 비면 이름표만
        criteria = q
        n_in = len(files) + (1 if folder else 0)
        q = q or f"{mode} {md.get('name', '')} — 입력 {n_in}건"
    return dict(mode=mode, question=q, criteria=criteria,
                engines=eng, verify=verify, files=files, folder=folder, caller=caller, author_company=author,
                limits=lim, gate_reports=gates, post_5c=post_5c,
                pplx_auto=pplx_auto, excluded=excluded, seat_cfg=seat_cfg, via=via,
                features=_features_arg(d), attach_info=attach_info, opts=CM.opts_arg(d, caller),
                level=CM.level_arg(d), attach_subs=attach_subs)


def _r5o_usage(job, eng, jobcfg, dry=False):
    """회차 5O(STEP 3) — 질의 시작 때 잔량 1번 읽기 → 낮은 좌석 조정(①노력 ②반복·바퀴 ③같은 회사 다른 길 · 빼지 않음).
       값 칸 r5o.usage(종류별 · 기본 decision 만) · 호출자 features.usage_aware. 못 읽는 좌석 = 「모름」 · 조정 없음. → 머리 1줄(없으면 빈 글)."""
    if not CS.r5o_on(job, "usage", kind=job.get("kind") or ""):
        return ""
    try:
        pc = _PWM_USAGE_CACHE.get("data") if time.time() - float(_PWM_USAGE_CACHE.get("ts") or 0) < 1800 else None
        lim = CS.recent_limit_hits(os.path.join(os.path.dirname(CM.runs_root(CFG)), "ledger_rows.jsonl"))
        use = CS.read_usage(pwm=pc, recent_limits=lim)
        adj, line = CS.usage_adjust(job, use, eng, cfg=jobcfg)
    except Exception as e:
        if not dry:
            job.setdefault("r5o", {})["usage"] = dict(on=True, error=f"{type(e).__name__}: {e}"[:200], line="")
        return ""
    if not dry:
        job.setdefault("r5o", {})["usage"] = dict(on=True, read={k: (v.get("state"), v.get("why")) for k, v in use.items()},
                                                 adj=adj, line=line, at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
        if adj:
            job["settings"] = {k: settings_badge(k, jobcfg[k]) for k in eng if k in jobcfg}
            _log(f"[{job.get('id', '-')}] {line}")
    return line


def _features_arg(d):
    """회차 5D — 호출자 features {기능: 참/거짓}(이번 질의만 · 전후 비교용). 모르는 기능 이름은 버린다."""
    f = d.get("features") if isinstance(d.get("features"), dict) else {}
    return {k: CM._truthy(v) for k, v in f.items()
            if k in CM.FEATURES or k in getattr(CM, "R5F_FEATURES", ()) or k in getattr(CM, "R5G_FEATURES", ())
            or k in getattr(CM, "R5H_FEATURES", ()) or k in getattr(CM, "R5I_FEATURES", ()) or k in getattr(CM, "R5K_FEATURES", ())
            or k in getattr(CM, "R5L_FEATURES", ()) or k in getattr(CE, "R5M_FEATURES", ()) or k in getattr(CS, "R5O_FEATURES", ())
            or k in getattr(CMOD, "R5P_FEATURES", ())                     # 회차 5P — gemini_pin · date_table
            or k in getattr(CMED, "R5Q_FEATURES", ())                     # 회차 5Q — recipe_memory · placement
            or (k in getattr(CX, "R5S_FEATURES", ())                       # 회차 5S — expert · apply · review_full · design_lint · source_tiers …
                and not (k == "expert" and isinstance(v, str) and v.strip().lower() not in CX._ON + CX._OFF))}   # expert=<팩 이름>(글)은 몸통 칸으로 읽는다


SEAT_CFG_FIELDS = {"claude": ("model", "effort"), "codex": ("model", "effort", "mode"),
                   "gemini": ("model", "effort"), "pplx": ("model", "effort", "research")}
EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")


def parse_seat_cfg(raw):
    """회차 5B-1 — seat_cfg {좌석: {model, effort, deep(bool)|mode, research}} → 좌석별 덮어쓸 칸만(빈 값 제외).
       pplx 의 effort 는 검색 문맥 크기(context: low·medium·high)로 옮긴다. 잘못된 좌석·칸·값 = ValueError(400)."""
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("seat_cfg 는 {좌석: {model, effort, …}} 꼴")
    out = {}
    for k, v in raw.items():
        if k not in SEAT_CFG_FIELDS:
            raise ValueError(f"seat_cfg 좌석 {k!r} — claude·codex·gemini·pplx 중 하나")
        if not isinstance(v, dict):
            raise ValueError(f"seat_cfg.{k} 는 {{model, effort, …}} 꼴")
        c = {}
        for f, x in v.items():
            if f == "deep":
                if x is True or str(x).lower() in ("1", "true", "on", "deep"):
                    c["mode"] = "deep"
                continue
            if f not in SEAT_CFG_FIELDS[k]:
                raise ValueError(f"seat_cfg.{k}.{f} — 받는 칸: {', '.join(SEAT_CFG_FIELDS[k])}" + (", deep" if k == "codex" else ""))
            x = str(x if x is not None else "").strip()
            if not x:
                continue                                # 빈 칸은 기본값 유지(빈값으로 덮지 않는다)
            if f == "effort":
                if k == "pplx":
                    if x not in ("low", "medium", "high"):
                        raise ValueError("seat_cfg.pplx.effort 는 low·medium·high(검색 문맥 크기)")
                    c["context"] = x
                    continue
                if x not in EFFORTS:
                    raise ValueError(f"seat_cfg.{k}.effort 는 {'·'.join(EFFORTS)} 중 하나")
            if f == "mode" and x not in ("fast", "deep"):
                raise ValueError("seat_cfg.codex.mode 는 fast·deep")
            if f == "research":
                x = "on" if x.lower() in ("on", "1", "true") else ""
            c[f] = x
        if c:
            out[k] = c
    return out


def _job_ctxs(job):
    return list((job.get("_ctx") or {}).items())


@app.post("/api/quick/<job_id>/<key>")
def api_quick(job_id, key):
    """「바로 답변」(회차 4A · 범위 16) — 그 엔진만 지금까지 조사한 내용으로 답하게 한다(ⓐ 세션 재개 → ⓑ 세션 기록 → ⓒ 부분 텍스트)."""
    job = JOBS.get(job_id)
    if not job or key not in (job.get("engines") or []):
        return jsonify(error="없는 작업·엔진"), 404
    if job["results"][key]["status"] != "running":
        return jsonify(ok=False, message="이미 끝난 엔진입니다")
    cx = (job.get("_ctx") or {}).get(key)
    if cx is None or not cx.stoppable:
        _synth(job, key, "quick")
        return jsonify(ok=True, message=f"{ENGINE_DEFS[key]['label']} 는 부분 답변이 없어 기다리지 않고 넘어갑니다")
    cx.request("quick")
    _log(f"[{job_id}] 「바로 답변」 요청 — {ENGINE_DEFS[key]['label']}")
    return jsonify(ok=True, message="바로 답변을 요청했습니다 — 세션 재개(최대 2분) 또는 부분 답변 회수")


@app.post("/api/proceed/<job_id>")
def api_proceed(job_id):
    """「지금까지 온 답으로 검증 진행」 — 미완 엔진 모두에 바로 답변을 적용하고 ③ 이후로 넘어간다."""
    job = JOBS.get(job_id)
    if not job:
        return jsonify(error="없는 작업"), 404
    job["proceed"] = True
    n = 0
    for k, cx in _job_ctxs(job):
        if k in job["engines"] and job["results"][k]["status"] == "running":
            cx.request("proceed")
            n += 1
    _log(f"[{job_id}] 「지금까지 온 답으로 검증 진행」 — 진행 중 {n}엔진에 바로 답변")
    return jsonify(ok=True, running=n)


@app.post("/api/cancel/<job_id>")
def api_cancel(job_id):
    """「중지」(회차 4A · 범위 13) — 그 질의가 띄운 프로세스 트리만 끝낸다(taskkill /T). 다른 질의·pwm api 는 건드리지 않는다.
       부분 답변은 internal_*.md 에 「중지됨」으로 저장된다."""
    job = JOBS.get(job_id)
    if not job:
        return jsonify(error="없는 작업"), 404
    if job.get("done"):
        return jsonify(ok=False, message="이미 끝난 질의입니다")
    job["cancel"] = True
    killed = 0
    for k, cx in _job_ctxs(job):
        cx.request("cancel")
        killed += cx.kill()
    _log(f"[{job_id}] 「중지」 — 이 질의의 프로세스 트리 {killed}개 종료")
    return jsonify(ok=True, killed=killed)


@app.post("/api/continue/<job_id>")
def api_continue(job_id):
    """「이어서 검증·보고서」 — 중지한 질의의 부분 답변으로 ②~④ 진행."""
    job = JOBS.get(job_id)
    if not job:
        return jsonify(error="없는 작업"), 404
    if not (job.get("done") and job.get("stopped")):
        return jsonify(ok=False, message="중지된 질의에만 쓸 수 있습니다")
    threading.Thread(target=continue_job, args=(job_id,), daemon=True).start()
    return jsonify(ok=True, job=job_id)


@app.post("/api/pplx_clarify/<job_id>")
def api_pplx_clarify(job_id):
    """Perplexity Deep Research 되물음에 고른 답을 붙여 **Perplexity 좌석만** 다시 보낸다(회차 4A · 범위 7).
       원 질의가 아직 ① 답변 단계면 같은 질의 안에서 다시 돌리고(검증대장에 함께 들어간다), 이미 넘어갔으면
       원 질의를 부모로 한 새 질의(Perplexity 1엔진)를 만든다."""
    job = JOBS.get(job_id)
    d = request.get_json(force=True) or {}
    if not job or "pplx" not in job.get("engines", []):
        return jsonify(error="Perplexity 좌석이 없는 작업"), 404
    answers = [dict(q=str(a.get("q", ""))[:300], a=str(a.get("a", ""))[:300]) for a in (d.get("answers") or [])]
    q2 = pplx_clarified_question(job["question"], answers)
    _log(f"[{job_id}] Perplexity 되물음 답 {len(answers)}개로 다시 묻기")
    run_one = job.get("_run_one")
    if job.get("phase") == "answer" and run_one:
        with LOCK:
            job["results"]["pplx"] = dict(status="running", output="", sec=0.0, t0=time.time())
            job["pplx_clarified"] = answers
        threading.Thread(target=run_one, args=("pplx", q2), daemon=True).start()
        return jsonify(ok=True, mode="same", job=job_id)
    nid = uuid.uuid4().hex[:10]
    cfg = {"pplx": dict(job["cfg"].get("pplx") or CFG["pplx"]), "claude": dict(job["cfg"].get("claude") or CFG["claude"])}
    for blk in ("verify", "report", "quick"):
        cfg[blk] = dict(job["cfg"].get(blk) or CFG.get(blk) or {})
    verify = bool(d.get("verify"))
    JOBS[nid] = dict(
        id=nid, question=q2, engines=["pplx"], verify=verify, timeout=int(d.get("timeout") or job["timeout"]),
        cfg=cfg, ws="", ws_write=False, ws_files=[], settings={"pplx": settings_badge("pplx", cfg["pplx"])},
        results={"pplx": dict(status="running", output="", sec=0.0)},
        verify_status="idle", verify_output="", report_status="idle", report_output="", internal_output="",
        review_status="idle", review_output="", review_by="", review_badge="", reviewer="",
        parent=job_id, no_ctx=True, pplx_clarified=answers,
        case_status="idle", case_table=None, stages=[], phase="answer", _ctx={}, file="", done=False)
    _log(f"[{nid}] 질의 개시 — Perplexity 되물음 재질의(부모 {job_id}) · 검증·보고서 {'켬' if verify else '끔'}")
    threading.Thread(target=worker, args=(nid,), daemon=True).start()
    return jsonify(ok=True, mode="child", job=nid, question=q2, settings=JOBS[nid]["settings"])


@app.post("/api/upload")
def api_upload():
    """파일 첨부 — 작업 폴더를 만들고 파일을 넣는다. ws가 오면 그 폴더에 추가."""
    ws_id = request.form.get("ws") or ""
    p = ws_path(ws_id)
    if not p:
        ws_id, p = ws_create()
    saved = []
    for f in request.files.getlist("files"):
        name = os.path.basename((f.filename or "").replace("\\", "/")).strip()
        name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name)
        if not name or name.startswith("."):
            continue
        f.save(os.path.join(p, name))
        saved.append(name)
    return jsonify(ws=ws_id, saved=saved, files=ws_list(p))


@app.get("/api/ws")
def api_ws():
    p = ws_path(request.args.get("ws", ""))
    if not p:
        return jsonify(error="작업 폴더 없음"), 404
    return jsonify(ws=os.path.basename(p), path=p, files=ws_list(p))


@app.get("/api/wsfile")
def api_wsfile():
    p = ws_path(request.args.get("ws", ""))
    name = (request.args.get("name") or "").replace("\\", "/")
    if not p or ".." in name or name.startswith("/"):
        return "not found", 404
    full = os.path.normpath(os.path.join(p, name))
    if not (full.startswith(os.path.normpath(p)) and os.path.isfile(full)):
        return "not found", 404
    with open(full, "rb") as fh:
        data = fh.read()
    return Response(data, mimetype="application/octet-stream", headers={
        "Content-Disposition":
            "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(full))})


@app.get("/api/status/<job_id>")
def api_status(job_id):
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify(error="없는 작업"), 404
        out = {k: v for k, v in job.items() if not k.startswith("_")}   # _ctx·_run_one 은 내부용
        if (out.get("cfg") or {}).get("verify", {}).get("law_oc"):      # OC 수동 덮어쓰기 값은 내보내지 않는다(회차 3)
            out["cfg"] = dict(out["cfg"], verify=dict(out["cfg"]["verify"], law_oc="[가림]"))
        # 진행 중 엔진의 실시간 정보(회차 4A) — 부분 답변 글자 수 · 세션 확보 여부 · 바로 답변 가능 여부 · 소프트 기한까지 초
        live = {}
        for k, cx in (job.get("_ctx") or {}).items():
            if k in job.get("engines", []) and job["results"].get(k, {}).get("status") == "running":
                live[k] = dict(partial=len(cx.text()), session=bool(cx.session), stoppable=cx.stoppable,
                               requested=cx.reason,
                               soft_in=(round(cx.soft_at - time.time()) if cx.soft_at else None))
        out["live"] = live
        out["answers"] = CM.seat_answers(job)    # 회차 5C(STEP 5) — 좌석 답이 끝나는 대로(검증·종합을 기다리지 않는다)
        out["seat_switch"] = [x.get("line", "") for x in job.get("seat_switch") or []]
        out["attach_partial_line"] = CM.attach_partial_line(job)       # 회차 5J — 첨부 부분 전달(없으면 빈 값)
        out["attach_partial"] = CM.attach_partial(job)
        return jsonify(out)


@app.get("/api/result/<job_id>")
def api_result(job_id):
    """회차 5B(호출 계약 v1) — 상태 · run 폴더 · final·issues·items 경로 · 요지(앞 1,000자). 앱을 다시 띄운 뒤에도
       run 폴더(meta.json)에서 찾아 준다. 진행 중이면 state=running."""
    with LOCK:
        job = JOBS.get(job_id)
    d = CM.result_payload(job_id, job)
    if d is None:
        return jsonify(error="없는 작업"), 404
    return jsonify(d)


@app.get("/api/runs")
def api_runs():
    """회차 5B-1(STEP 6) — 합의부 색인(index.jsonl) 최신순. 진행 중(이 앱의 JOBS)이면 live 좌석 상태를 붙인다."""
    try:
        lim = max(1, min(500, int(request.args.get("limit", "100"))))
    except ValueError:
        lim = 100
    rows = CM.read_index(CFG)[:lim]
    with LOCK:
        for r in rows:
            j = JOBS.get(r["run_id"])
            if j and not j.get("done"):
                r["live"] = {k: (j["results"].get(k) or {}).get("status") for k in j.get("engines") or []}
                r["question_full"] = (j.get("question") or "")[:4000]
                r["verify"] = bool(j.get("verify"))
    return jsonify(runs=rows, index=CM.index_path(CFG))


@app.post("/api/resolve")
def api_resolve():
    """회차 5C(STEP 1-2) — 이견 판정 덧붙이기. 몸통 {run_id, issues: [번호·id…] 또는 "전부", status: 채택|기각|보류,
       why: 120자 이내, caller: {track, round, window, host}}. 없는 run·번호·잘못된 값 = 400. 원본 issues.jsonl 무수정."""
    d = request.get_json(force=True, silent=True) or {}
    if d.get("accept") not in (None, ""):          # 회차 5L — 결정문 받아들임(받아들임만 원장 1줄) · 이견 번호가 없으면 받아들임만
        acc_out = None
        try:
            if d.get("issues") not in (None, "", []) or d.get("which") not in (None, "", []):
                acc_out = CM.resolve(d.get("run_id"), d.get("issues") if d.get("issues") not in (None, "") else d.get("which"),
                                     d.get("status"), d.get("why"), by=d.get("caller") or d.get("by"), cfg=CFG)
            acc = CM.r5l_accept(d.get("run_id"), d.get("accept"), d.get("why"), by=d.get("caller") or d.get("by"), cfg=CFG)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        _log(f"[{acc['run_id']}] 결정문 {acc['accept']} — {acc['why'][:60]}"
             + (f" · 원장 {acc['ledger'].get('id') or acc['ledger'].get('error') or ''}" if acc.get("ledger") else ""))
        return jsonify(dict(acc_out or {"run_id": acc["run_id"]}, accept=acc))
    try:
        out = CM.resolve(d.get("run_id"), d.get("issues") if d.get("issues") not in (None, "") else d.get("which"),
                         d.get("status"), d.get("why"), by=d.get("caller") or d.get("by"), cfg=CFG)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    _log(f"[{out['run_id']}] 이견 판정 {out['status']} {out['applied']}건 — {out['why'][:60]}"
         + (f" · {json.dumps(out['by'], ensure_ascii=False)}" if out["by"] else ""))
    return jsonify(out)


@app.get("/api/kinds")
def api_kinds():
    """회차 5L — 종류 목록(읽기 전용 · 언어모델 0): 쓸 수 있는지 · 종류별 최근 소요 통계 · 깊이 선택지 · 고르기 표.
       ?suggest=<질문> 이면 낱말 규칙 후보 1~2개(참고용) · ?depth=&kind= 이면 화면 「예상」 1줄."""
    kinds = CK.load_kinds()
    rows = CM.read_index(CFG)
    st = CK.kind_stats(rows)
    out = dict(kinds=CK.kind_list(kinds), stats=st, depths=[dict(v=k, ko=CK.DEPTH_KO[k]) for k in CK.DEPTHS],
               table=CK.kind_table_md(kinds, st), src=kinds.get("_src", ""), guide=CK.kind_table_plain(),
               level_stats=CK.level_stats(rows))
    try:
        out["model_src"] = CMOD.source(vault_dir())["line"]               # 회차 5P(1-2) — 좌석 모델 판번을 어디서 읽었나 1줄
    except Exception as e:
        out["model_src"] = f"모델 출처 못 읽음({type(e).__name__})"
    if CX.master():                                                       # 회차 5S — 화면이 기본값을 맞출 값(끄면 칸 없음)
        out["r5s"] = dict(pseudo_default=bool(CX.val("legal", "pseudo_default", default=True)),
                          apply=bool(CX.val("eng", "apply", "enabled", default=False)),
                          expert=bool(CX.on({}, "expert")), synth_engine=str(CX.val("synth", "engine", default="") or ""))
    q = request.args.get("suggest")
    if q:
        out["suggest"] = CK.suggest(q)
    if request.args.get("kind"):
        out["estimate"] = CK.estimate_line(CK.norm_kind(request.args.get("kind")) or "research", request.args.get("depth") or "deep", rows)
        _k = CK.norm_kind(request.args.get("kind")) or "research"
        if CS.r5o_on({"kind": _k}, "usage", kind=_k):                     # 회차 5O — 예상 1줄에 사용량 조정 미리보기(조정이 있을 때만)
            try:
                _pre = _r5o_usage(dict(kind=_k, features={}), list(ENGINE_DEFS), {k: dict(CFG.get(k) or {}) for k in ENGINE_DEFS}, dry=True)
                if _pre:
                    out["estimate"] += " · " + _pre
            except Exception:
                pass
    return jsonify(out)


@app.post("/api/decide")
def api_decide():
    """회차 5L — 호출 판단표(decide --check · 언어모델 0): 되돌림·범위·중요도·노력 + 질문 → 부르지 않음 / 선례 따름 / 빠른 2좌석 / 정식 소집."""
    d = request.get_json(force=True, silent=True) or {}
    vd = vault_dir(CFG)
    try:
        led = CK.ledger_read(vd, days=int(d.get("days") or 180))
    except Exception:
        led = []
    pc = CM.r5l_conf("precedent")
    out = CK.decide_check(d.get("reversible", ""), d.get("scope", ""), d.get("stakes", ""), d.get("effort", ""), d.get("question", ""),
                          ledger=led, precedents=CK.prec_load(CK.prec_path(vd)), usage=CM.r5l_usage(),
                          track=str(d.get("track") or ""), thr=float(pc.get("thr") or 0.25) + 0.09)
    return jsonify(out)


@app.get("/api/stats")
def api_stats():
    """회차 5C(STEP 1-4) — 측정 표(모드·트랙·좌석·이견 채택률). ?since=YYYY-MM-DD · ?write=0 이면 파일을 쓰지 않는다."""
    try:
        out = CM.stats(request.args.get("since", ""), CFG, write=request.args.get("write", "1") != "0")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(out)


@app.get("/api/seats")
def api_seats():
    """회차 5O(STEP 2-1) — 좌석 성적표(기록만 읽음 · 좌석 호출 0). ?write=0 이면 파일을 쓰지 않는다 · ?by=mode 면 종류 × 모드."""
    by = ("kind", "mode") if request.args.get("by") == "mode" else ("kind",)
    it = (request.args.get("test") == "1") or None                 # 회차 5P — ?test=1 = 시험 포함(없으면 값 칸 · 기본 제외)
    return jsonify(CS.scorecard(write=request.args.get("write", "1") != "0", by=by, cfg=CFG, include_test=it))


@app.get("/seats")
def seats_page():
    """회차 5O — 화면 「좌석 성적표」(390px 에서 가로 넘김)."""
    it = (request.args.get("test") == "1") or None                 # 회차 5P — ?test=1 = 시험 포함
    return Response(CS.scorecard_html(CS.scorecard(write=False, cfg=CFG, include_test=it)), mimetype="text/html; charset=utf-8")


@app.get("/api/runfile/<run_id>/<name>")
def api_runfile(run_id, name):
    """회차 5C(STEP 7) — 다른 기기의 MCP 가 run 폴더 파일을 HTTP 로 읽는다(Drive 동기화를 기다리지 않게). 정해진 이름만."""
    if not re.fullmatch(r"[0-9a-f]{6,16}", run_id or "") or not re.fullmatch(
            r"(seat_[a-z]+|final|verify|items|question)\.md|(issues|resolutions)\.jsonl|meta\.json", name or ""):
        return jsonify(error="잘못된 run_id·파일 이름"), 400
    d = CM.find_run(run_id, CFG)
    p = os.path.join(d, name) if d else ""
    if not p or not os.path.isfile(p):
        return jsonify(error="없는 파일"), 404
    with open(p, encoding="utf-8", errors="replace") as fh:
        return Response(fh.read(), mimetype="text/plain; charset=utf-8")


# ---------- 회차 5K — 내보내기 · 읽기 보기 JSON · 독립 읽기 화면(실록 그리기 부품) · 늦은 답 재종합
def _r5k_dir(run_id):
    if not re.fullmatch(r"[0-9a-f]{6,16}", run_id or ""):
        return None, (jsonify(error="잘못된 run_id"), 400)
    d = CM.find_run(run_id, CFG)
    if not d or not os.path.isfile(os.path.join(d, "meta.json")):
        return None, (jsonify(error="없는 기록 또는 끝나지 않은 질의"), 404)
    return d, None


@app.get("/api/export/<run_id>")
def api_export(run_id):
    """내보내기 — fmt=md|txt · 결과 머리 + 질문 + 종합보고서 전문 + 좌석 간 이견 + 부록(좌석 답 전문 · 검증대장 · 검증 행 · 작업 파일)."""
    d, err = _r5k_dir(run_id)
    if err:
        return err
    fmt = request.args.get("fmt", "md")
    txt = CM.export_txt(d) if fmt == "txt" else CM.export_md(d)
    name = f"합의부_{os.path.basename(d)}.{'txt' if fmt == 'txt' else 'md'}"
    return Response(txt, mimetype=("text/plain" if fmt == "txt" else "text/markdown") + "; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(name)})


@app.get("/api/view/<run_id>")
def api_view(run_id):
    """읽기 보기 JSON(화면·지난 기록 뷰어·실록 그리기 부품 공용) — 결과 머리 구조 · 종합 본문 · 좌석 답 · 검증대장 · 이견 · 작업 파일."""
    d, err = _r5k_dir(run_id)
    if err:
        return err
    return jsonify(CM.view_payload(d))


@app.get("/api/work/<run_id>/<path:name>")
def api_work(run_id, name):
    """run 폴더 work/ 복사본 내려받기(상대 경로 링크의 화면 쪽)."""
    d, err = _r5k_dir(run_id)
    if err:
        return err
    base = os.path.realpath(os.path.join(d, "work"))
    p = os.path.realpath(os.path.join(base, name))
    if not p.startswith(base + os.sep) or not os.path.isfile(p):
        return jsonify(error="없는 파일"), 404
    with open(p, "rb") as fh:
        return Response(fh.read(), mimetype="application/octet-stream",
                        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(p))})


@app.get("/api/eng/applied")
def api_eng_applied():
    """회차 5S — Engineers 가 원 대상에 반영한 기록 목록(최근 먼저 · 읽기 전용) — run · 시각 · 상태(applied·rolled_back …) · 대상 · 파일 수."""
    try:
        rows = CE._ap().listing(CE.applied_root())
    except Exception as e:
        return jsonify(error=f"{type(e).__name__}: {e}"[:200]), 500
    return jsonify(applied=rows, store=CE.applied_root(), on=bool(CX.val("eng", "apply", "enabled", default=False)))


@app.post("/api/eng/rollback")
def api_eng_rollback():
    """회차 5S — 반영 되돌리기 {run_id, force} — 고친·뺀 파일은 반영 전 사본으로 되살리고 더한 파일은 보관 자리로 옮긴다(지우지 않음).
       반영 뒤 사람이 다시 고친 파일은 건드리지 않고 conflicts 에 적는다(force=true 면 그 파일의 지금 내용을 보관 자리에 두고 되살림)."""
    d = request.get_json(force=True, silent=True) or {}
    rid = str(d.get("run_id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", rid):
        return jsonify(error="run_id 가 필요합니다"), 400
    try:
        out = CE.rollback(rid, force=bool(d.get("force")))
    except Exception as e:
        return jsonify(error=f"{type(e).__name__}: {e}"[:300]), 500
    if not out.get("state") and not out.get("ok"):
        return jsonify(dict(out, error=out.get("why") or "반영 기록 없음")), 404
    _log(f"[5S] 반영 되돌림 run {rid} — {out.get('state')} · 되살린 파일 {out.get('restored')} · 충돌 {len(out.get('conflicts') or [])}"
         + (" · force" if d.get("force") else ""))
    return jsonify(out)


@app.get("/gallery/<run_id>")
def gallery_page(run_id):
    """회차 5M — 합의부 Design 갤러리(나란히 · 점수 · 심사평 · 원본 열기 · 결선 전/후)."""
    d, err = _r5k_dir(run_id)
    if err:
        return err
    h = CE.gallery_html(d, run_id)
    if h is None:
        return "갤러리 없음(Design 질의가 아님)", 404
    return Response(h, mimetype="text/html; charset=utf-8")


@app.get("/legal/restored/<run_id>")
def legal_restored(run_id):
    """회차 5N — Legal 결과의 복원본(원 이름) — 이 서버 기기 화면에서만(루프백 요청만 · 복원표는 Drive 밖 로컬 · 내려받기·run 기록 없음)."""
    if (request.remote_addr or "") not in ("127.0.0.1", "::1", "localhost"):
        return "복원본은 서버 기기 화면에서만 엽니다(루프백 요청만)", 403
    d, err = _r5k_dir(run_id)
    if err:
        return err
    t = CL.restored_text(d, run_id)
    if t is None:
        return "복원본 없음(가명화한 Legal 질의가 아니거나 로컬 복원표가 이 기기에 없음)", 404
    return Response("# 복원본(로컬 · 원 이름) — 외부로 보내지 마십시오\n\n" + t, mimetype="text/plain; charset=utf-8",
                    headers={"Cache-Control": "no-store"})


@app.get("/gallery/<run_id>/f/<path:name>")
def gallery_file(run_id, name):
    d, err = _r5k_dir(run_id)
    if err:
        return err
    got = CE.gallery_file(d, name)
    if not got:
        return jsonify(error="없는 파일"), 404
    return Response(got[0], mimetype=got[1])


@app.post("/api/design_tools")
def api_design_tools():
    """Read-only. Never pass a submitted path, command, URL or project into a check."""
    import council_design_tools as DT
    if (request.content_length or 0) > 100000:
        return jsonify(error="준비 확인에는 짧은 설명만 보낼 수 있습니다."), 413
    try:
        return jsonify(DT.preview(request.get_json(silent=True)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/media_doctor")
def api_media_doctor():
    """회차 5Q(2-2) — 미디어 도구 점검 기록 + ⚙ 1줄. ?run=1 = 지금 다시 점검(짧은 동작 시험 · 1~2분) · ?run=1&quick=1 = 판·경로만."""
    if request.args.get("run"):
        d = CMED.doctor(run_tests=not request.args.get("quick"))
    else:
        d = CMED.doctor_load()
    return jsonify(dict(d, line=CMED.doctor_line(d)))


@app.get("/api/placement")
def api_placement():
    """회차 5Q(5-1) — 배치 판정 미리보기(실행 0): ?kind=engineers&need=3d&vram=24 · ATOM 바쁨은 ?atom=1 일 때만 SSH 로 묻는다(단추 누를 때만).
       COUNCIL-1S: 새PC 작업자 바쁨은 ?newpc=1 일 때만 묻는다 · 미리보기는 기다리지 않는다(wait=False)."""
    st = CMED.atom_busy() if request.args.get("atom") else dict(busy=False, why="묻지 않음(?atom=1)")
    try:
        vr = float(request.args.get("vram") or 0)
    except ValueError:
        vr = 0.0
    nst = CMED.newpc_busy() if str(request.args.get("newpc") or "").lower() in ("1", "true", "yes", "on") else dict(busy=False, why="새PC 바쁨은 묻지 않음 — ?newpc=1", asked=False)   # COUNCIL-1S — 새PC 작업자 바쁨(SSH 1회 · 실행 0)
    p = CMED.place(request.args.get("kind") or "", request.args.get("need") or "", vr, atom_state=st, doc=CMED.doctor_load(),
                   newpc_state=nst, wait=False)
    return jsonify(placement=p, atom=st, policy=CMED.conf("atom_policy"), newpc=nst, newpc_policy=CMED.conf("newpc_policy"),
                   code_sync=CMED.sync_state())


@app.get("/recipes")
def recipes_page():
    """회차 5Q(6-2) — 미디어 레시피 점수표(출품 · 심사 점수 · 사람 반응)."""
    return Response(CMED.recipes_html(), mimetype="text/html; charset=utf-8")


@app.get("/api/recipes")
def api_recipes():
    return jsonify(rows=CMED.recipe_board(form=request.args.get("form") or ""), path=CMED.recipes_path())


@app.post("/api/recipes/react")
def api_recipes_react():
    """갤러리 단추 — 사람 반응(채택·수정·버림) 1행 덧붙임(레시피 원장에만 · 좌석·결정 대신 0)."""
    d = request.get_json(silent=True) or {}
    try:
        row = CMED.recipe_react(str(d.get("run_id") or "")[:40], str(d.get("letter") or "")[:4], str(d.get("reaction") or ""), d.get("note") or "")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, row=row)


@app.get("/view/<run_id>")
def view_page(run_id):
    """독립 읽기 화면 — 실록 대시보드가 iframe·새 탭으로 연다(그리기 부품 /static/council_render.js·css)."""
    if not re.fullmatch(r"[0-9a-f]{6,16}", run_id or ""):
        return "잘못된 run_id", 400
    return Response(inline_page(VIEW_PAGE, "../").replace("__RID__", run_id), mimetype="text/html; charset=utf-8")


def start_resynth(run_id, by=None):
    """늦게 온 PASS 답을 그 좌석 답으로 바꿔 종합만 다시(좌석 호출 0) — 새 run · 원 run 은 그대로. → 새 job id."""
    d = CM.find_run(run_id, CFG)
    if not d:
        raise ValueError("없는 run")
    plan = CM.resynth_plan(d)
    if not plan["late"]:
        raise ValueError("늦게 온 PASS 답 없음 — 다시 종합할 것이 없다")
    body = dict(question=plan["question"], mode=plan["mode"], engines=plan["seats"], verify=True, files=plan["files"],
                level=plan["level"], caller=dict(track="RESYNTH", round=run_id, window=str((by or {}).get("window") or ""),
                                                  via=str((by or {}).get("via") or "screen")),
                features=dict(resynth_of=run_id, replay_late=plan["late"], replay_upto=plan["upto"]))
    with app.test_request_context("/api/ask", method="POST", json=body):
        resp = api_ask()
    r = resp[0] if isinstance(resp, tuple) else resp
    j = r.get_json() or {}
    if not j.get("job"):
        raise ValueError(j.get("error") or "재종합 시작 실패")
    nj = JOBS.get(j["job"])
    if nj is not None:
        nj.update(resynth_of=run_id, late_in=plan["late"])
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
            is5k = "r5k" in json.load(fh)
        if is5k:                                       # 5K 이후 run 에만 연결 파일(지난 run 폴더는 읽기만)
            CM.write_atomic(os.path.join(d, "resynth.json"), json.dumps(dict(run_id=j["job"], late=plan["late"], upto=plan["upto"],
                            at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), by=by or {}), ensure_ascii=False))
    except Exception:
        pass
    _log(f"[{run_id}] 늦은 답 재종합 시작 → {j['job']} · 반영 {','.join(plan['late'])} · 다시 씀 {plan['upto']}")
    return j["job"]


@app.post("/api/resynth/<run_id>")
def api_resynth(run_id):
    """「늦은 답 반영해 다시 종합」 — 화면 단추 · MCP council_resynth."""
    d = request.get_json(force=True, silent=True) or {}
    try:
        jid = start_resynth(run_id, by=d.get("caller") or {"via": "screen"})
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(job=jid, resynth_of=run_id)


def start_followup(run_id, question, by=None):
    """회차 5O(6-2 ②) — 이어 묻기: 앞 run 의 질문·결론 요지를 맥락으로 붙여 새 run(같은 모드·수준·좌석) · 새 run meta 에 앞 run(follow_of)."""
    d = CM.find_run(run_id, CFG)
    if not d:
        raise ValueError("없는 run")
    q = str(question or "").strip()
    if not q:
        raise ValueError("물을 것이 비었다")
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        raise ValueError("meta.json 없음 — 끝나지 않은 run")
    try:
        pv = CM.view_payload(d)
    except Exception:
        pv = {}
    concl = "\n".join("- " + x for x in ((pv.get("head") or {}).get("conclusion") or [])[:6])
    prevq = (pv.get("question") or "")[:1500]
    body = (f"[이어 묻기 — 앞 run {meta.get('run_id') or run_id}]\n앞 질문(요지):\n{prevq}\n\n앞 결론(요지):\n{concl or '(결론 없음)'}\n\n"
            f"[이번 질문]\n{q}")
    mode = meta.get("mode") or "M2"
    if mode not in ("M1", "M2"):
        mode = "M2"
    req = dict(question=body, mode=mode, engines=list((meta.get("seats") or {}).keys()) or list(ENGINE_DEFS), verify=mode == "M2",
               level=meta.get("level") or "", caller=dict(track="FOLLOWUP", round=meta.get("run_id") or run_id,
                                                         window=str((by or {}).get("window") or ""), via=str((by or {}).get("via") or "screen")))
    if meta.get("kind") in ("research", "decision"):
        req["kind"] = meta["kind"]
    with app.test_request_context("/api/ask", method="POST", json=req):
        resp = api_ask()
    r = resp[0] if isinstance(resp, tuple) else resp
    j = r.get_json() or {}
    if not j.get("job"):
        raise ValueError(j.get("error") or "이어 묻기 시작 실패")
    nj = JOBS.get(j["job"])
    if nj is not None:
        nj.setdefault("r5o", {})["follow_of"] = meta.get("run_id") or run_id
    _log(f"[{run_id}] 이어 묻기 → 새 run {j['job']}")
    return j["job"]


@app.post("/api/followup/<run_id>")
def api_followup(run_id):
    """회차 5O — 「이어 묻기」(화면) — 새 run · 앞 run 링크."""
    d = request.get_json(force=True, silent=True) or {}
    try:
        jid = start_followup(run_id, d.get("question"), by=d.get("caller") or {"via": "screen"})
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(job=jid, follow_of=run_id)


@app.get("/api/run/<run_id>")
def api_run(run_id):
    """지난 기록 한 줄 — 질문 전문 · 좌석별 답 · 검증대장 · 이견 목록 · 종합보고서 경로(md)."""
    if not re.fullmatch(r"(ans:\d{8}_\d{6}|[0-9a-f]{6,16})", run_id or ""):
        return jsonify(error="잘못된 run_id"), 400
    text = CM.run_detail_md(run_id, CFG)
    if not text:
        return jsonify(error="없는 기록"), 404
    return jsonify(run_id=run_id, md=text)


@app.get("/api/history")
def api_history():
    files = []
    if os.path.isdir(SAVE_DIR):
        for n in os.listdir(SAVE_DIR):
            if n.endswith(".md"):
                p = os.path.join(SAVE_DIR, n)
                note = ""
                if n.startswith("internal_"):       # 체크 끔 질의 — 내부기록 첫 줄의 표지로 가린다(회차 3)
                    try:
                        with open(p, encoding="utf-8", errors="replace") as fh:
                            first = fh.readline()
                        note = next((mk for mk in (STOP_MARK, NOANS_MARK, SKIP_MARK) if f"· {mk}" in first), "")
                    except OSError:
                        pass
                files.append(dict(
                    name=n, size=os.path.getsize(p), note=note,
                    mtime=datetime.datetime.fromtimestamp(
                        os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")))
    files.sort(key=lambda f: f["name"], reverse=True)
    return jsonify(files=files[:50])


@app.post("/api/shutdown")
def api_shutdown():
    """「종료」 — 응답을 보낸 뒤 ① 실행 중인 엔진 CLI ② 이 앱이 띄운 pwm api(8080)를 자손까지 끝내고 앱을 끝낸다.
       앱이 띄우지 않은 8080 프로세스(외부 pwm 등)는 건드리지 않는다 — PID 를 기억한 것만 끈다(회차 3)."""
    with _CHILD_LOCK:
        kids = [p.pid for p in _CHILDREN]
    pwm = _PWM_PROC.get("proc")
    msg = [f"실행 중이던 엔진 CLI {len(kids)}개 정리" if kids else "실행 중인 엔진 CLI 없음"]
    if pwm is not None and pwm.poll() is None:
        msg.append(f"이 앱이 띄운 pwm api(PID {pwm.pid}) 종료")
    elif _PWM_PROC.get("external"):
        msg.append("8080 은 앱이 띄운 것이 아니라 그대로 둠")
    _log("「종료」 요청 — " + " · ".join(msg))

    def bye():
        time.sleep(0.6)                                   # 응답이 브라우저에 닿을 틈
        _exit_now(kids, pwm)
    threading.Thread(target=bye, daemon=True).start()
    return jsonify(ok=True, message=" · ".join(msg))


def _exit_now(kids=None, pwm=None):
    """엔진 CLI·이 앱이 띄운 pwm api 를 자손까지 끝내고 앱을 끝낸다(「종료」 버튼 · 자동 종료 공통)."""
    if kids is None:
        with _CHILD_LOCK:
            kids = [p.pid for p in _CHILDREN]
    if pwm is None:
        pwm = _PWM_PROC.get("proc")
    for pid in kids:
        _kill_tree(pid)
    if pwm is not None and pwm.poll() is None:
        _kill_tree(pwm.pid)
    _log("앱 종료")
    try:
        sys.stdout.flush()
    except Exception:
        pass
    os._exit(0)


def _busy():
    """일하는 중인가 — 엔진 CLI 가 돌거나, 끝나지 않은(중지하지 않은) 질의가 있거나, 검증·보고서·재검토 단계가 도는 중."""
    with _CHILD_LOCK:
        if _CHILDREN:
            return True
    with LOCK:
        for j in JOBS.values():
            if any(j.get(k) == "running" for k in ("verify_status", "report_status", "review_status", "case_status")):
                return True
            if not j.get("done") and not j.get("stopped"):
                return True
    return False


def _idle_watch(minutes):
    """단독 모드 자동 종료 — 일이 없고 HTTP 요청도 없이 minutes 분이 지나면 앱을 끝낸다(30초마다 본다)."""
    limit = minutes * 60
    while True:
        time.sleep(30)
        if _busy():
            _ACTIVITY["t"] = time.time()
            continue
        if time.time() - _ACTIVITY["t"] >= limit:
            _log(f"자동 종료 — 일 없이 {minutes}분 지남(--idle-exit)")
            _exit_now()


@app.get("/api/file")
def api_file():
    name = os.path.basename(request.args.get("name", ""))
    path = os.path.join(SAVE_DIR, name)
    if not (name.endswith(".md") and os.path.isfile(path)):
        return "not found", 404
    with open(path, encoding="utf-8") as fh:
        return Response(fh.read(), mimetype="text/plain; charset=utf-8")


# ------------------------------------------------------------------ 무창 실행 (회차 3)
APP_LOG = os.path.join(base_dir(), "_state", "app.log")          # git 제외(_state/*)
APP_LOG_LIMIT = 2_000_000       # 넘으면 app.log → app.log.1 → app.log.2 로 밀어낸다(2세대 보관)
PWM_API_LOG = os.path.join(base_dir(), "_state", "pwm_api.log")
_PWM_PROC = {}                  # 이 앱이 띄운 pwm api {proc} · 이미 떠 있던 8080 이면 {external: True}


class _RotatingLog:
    """표준출력·오류를 받는 크기 제한 로그. pythonw 는 콘솔이 없어 print·예외가 사라지므로 여기로 모은다."""

    def __init__(self, path, limit=APP_LOG_LIMIT, keep=2):
        self.path, self.limit, self.keep = path, limit, keep
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fh = open(path, "a", encoding="utf-8", errors="replace", buffering=1)

    def _rotate(self):
        self.fh.close()
        for i in range(self.keep, 0, -1):
            src = self.path if i == 1 else f"{self.path}.{i - 1}"
            if os.path.exists(src):
                try:
                    os.replace(src, f"{self.path}.{i}")
                except OSError:
                    pass
        self.fh = open(self.path, "a", encoding="utf-8", errors="replace", buffering=1)

    def write(self, s):
        with self.lock:
            try:
                self.fh.write(s)
                if self.fh.tell() > self.limit:
                    self._rotate()
            except Exception:
                pass
        return len(s)

    def flush(self):
        with self.lock:
            try:
                self.fh.flush()
            except Exception:
                pass

    def isatty(self):
        return False

    def fileno(self):
        return self.fh.fileno()

    encoding = "utf-8"


def _port_open(port, host="127.0.0.1"):
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def start_pwm_api(port=8080):
    """pwm api(Perplexity 로컬 서버, 127.0.0.1:8080)를 창 없이 띄우고 PID 를 기억한다 — 「종료」가 이것만 끈다.
       8080 이 이미 떠 있으면(앞선 실행·사용자가 띄운 것) 띄우지도 끄지도 않는다. 옛 실행기는 최소화 콘솔 창으로 띄웠다."""
    if _port_open(port):
        _PWM_PROC["external"] = True
        _log("pwm api: 8080 이 이미 떠 있음 — 외부 서버로 보고 띄우지 않음(「종료」도 건드리지 않음)")
        return
    if not os.path.isfile(PWM_EXE):
        _log(f"pwm api: 실행 파일 없음 — {PWM_EXE} (환경변수 PWM_EXE 확인)")
        return
    try:
        if os.path.isfile(PWM_API_LOG) and os.path.getsize(PWM_API_LOG) > APP_LOG_LIMIT:
            os.replace(PWM_API_LOG, PWM_API_LOG + ".1")
        logf = open(PWM_API_LOG, "a", encoding="utf-8", errors="replace")
        env = os.environ.copy()
        env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        p = subprocess.Popen([PWM_EXE, "api"], stdin=subprocess.DEVNULL, stdout=logf,
                             stderr=subprocess.STDOUT, env=env, **NOWIN)
    except Exception as e:
        _log(f"pwm api 기동 실패: {e}")
        return
    _PWM_PROC["proc"] = p
    for _ in range(30):                                   # 최대 15초 — 뜨면 곧바로 알린다
        if _port_open(port) or p.poll() is not None:
            break
        time.sleep(0.5)
    _log(f"pwm api 기동 PID {p.pid} — {port} " + ("열림" if _port_open(port) else
                                              f"안 열림(rc={p.poll()}) — {PWM_API_LOG} 참조"))


# ------------------------------------------------------------------ 시작
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1",
                    help="0.0.0.0 지정 시 사설망(Tailscale 등)에서 접속 가능")
    ap.add_argument("--port", type=int, default=S.port())
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--idle-exit", type=int, default=0, metavar="MIN",
                    help="일 없이 MIN 분이 지나면 스스로 꺼진다(단독 모드에서 명령줄·MCP 가 켤 때 · 0 = 끄지 않음)")
    ap.add_argument("--log", nargs="?", const=APP_LOG, default=None,
                    help="표준출력·오류를 크기 제한 로그로(값 없으면 _state/app.log). pythonw 로 뜨면 자동")
    ap.add_argument("--start-pwm", action="store_true",
                    help="pwm api(8080)를 창 없이 띄운다 — 8080 이 이미 떠 있으면 건드리지 않음")
    a = ap.parse_args()
    if a.log or sys.stdout is None:                   # pythonw — 콘솔이 없다
        sys.stdout = sys.stderr = _RotatingLog(a.log or APP_LOG)
    if ISO.mark_operational(a.port) and os.environ.get(ISO.ISO_ENV) == "1":   # 회차 5O — 운영 8787 은 격리 스위치를 읽지 않는다
        _log(f"[격리 스위치 무시] 운영 포트 {a.port} — {ISO.ISO_ENV}=1 을 읽지 않음(Perplexity 등 좌석 그대로)")
    elif ISO.on():
        _log(f"[격리 켬] {ISO.ISO_ENV}=1 — 좌석·HTTP·채점 외부 호출 0(시험 전용 · 포트 {a.port})")

    os.makedirs(SAVE_DIR, exist_ok=True)
    url = f"http://127.0.0.1:{a.port}"
    if _port_open(a.port):
        _log(f"포트 {a.port} 가 이미 사용 중 — 중복 기동을 멈춤(브라우저에서 {url} 을 여십시오)")
        sys.exit(3)
    _log(f"▶ AI 합의부 가동: {url} (PID {os.getpid()} · {os.path.basename(sys.executable)})")
    _log(f"  저장: {os.path.abspath(SAVE_DIR)} | 설정: {CONFIG_PATH}")
    if a.start_pwm:
        threading.Thread(target=start_pwm_api, daemon=True).start()

    def _backfill():                                  # 회차 5B-1 — 색인 없는 옛 run·answers 를 색인에(원본 읽기만)
        try:
            n = CM.index_backfill(CFG)
            _log(f"지난 기록 색인 — 옛 기록 {n}건 메움 · {CM.index_path(CFG)}" if n else "지난 기록 색인 — 메울 옛 기록 없음")
        except Exception as e:
            _log(f"지난 기록 색인 메우기 실패({type(e).__name__}: {e})")
    threading.Thread(target=_backfill, daemon=True).start()

    if not ISO.on():                                  # 작업자 코드 맞춤 — 켤 때와 30분마다(이미 같으면 접속 0)
        threading.Thread(target=CMED.keep_worker_synced, args=(_log,), daemon=True).start()
    if a.idle_exit > 0:
        _log(f"자동 종료 켬 — 일 없이 {a.idle_exit}분이면 꺼짐")
        threading.Thread(target=_idle_watch, args=(a.idle_exit,), daemon=True).start()
    if not a.no_browser:
        def open_browser():
            try:
                ok = webbrowser.open(url)
            except Exception as e:
                ok = f"예외 {e}"
            _log(f"브라우저 열기 — {'성공' if ok is True else ok}")
        threading.Timer(1.0, open_browser).start()
    app.run(host=a.host, port=a.port, threaded=True, debug=False)


if __name__ == "__main__":
    main()
