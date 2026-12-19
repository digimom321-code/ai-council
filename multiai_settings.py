# -*- coding: utf-8 -*-
"""multiai_settings.py — 기기별 설정 한 곳(표준 라이브러리만).

이 파일은 저장소에 들어가는 공용 코드다. 사람마다·기기마다 다른 값(경로·서버 주소·기기 이름)은
코드에 두지 않고 설정 파일 하나(settings.json)에 둔다. 견본 = settings.example.json.

찾는 차례
  1) 환경 변수 MULTIAI_SETTINGS 가 가리키는 파일
  2) 앱 폴더의 settings.json
  3) ~/.multiai/settings.json
없으면 DEFAULTS(단독 모드 · 이 기기 127.0.0.1)로 돈다.

두 가지 모드
  standalone(기본) — 이 기기에서 앱을 127.0.0.1 로 돌린다. 명령줄·MCP 가 부를 때 창 없이 켜지고,
                     idle_exit_min 분 동안 일이 없으면 스스로 꺼진다.
  remote           — 다른 기기에서 돌고 있는 합의부 서버를 부른다. server 에 주소만 넣는다
                     (예: https://my-server.example.ts.net:8443). 이 기기에서는 앱을 띄우지 않는다.
환경 변수가 있으면 설정 파일보다 앞선다: MULTIAI_BASE(서버 주소) · MULTIAI_HOST · MULTIAI_PORT · MULTIAI_VAULT.
"""
import json
import os
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    "mode": "standalone",      # standalone | remote
    "server": "",              # remote 모드 서버 주소
    "port": 8787,              # standalone 모드 앱 포트
    "idle_exit_min": 15,       # standalone 모드에서 부를 때 켠 앱이 일 없이 이만큼(분) 지나면 꺼진다 · 0 = 끄지 않음
    "workdir": "",             # Claude 좌석의 작업 폴더(.mcp.json · .env 를 읽는 곳) — 빈 값 = 쓰지 않음
    "vault": "",               # 자료 폴더(선택) — 판례 색인·선례집·결과 사본·모델 목록을 여기서 찾는다
    "env_files": [],           # API 키를 읽을 .env 파일 목록(선택) — 값은 엔진 하위 프로세스에만 넘긴다
    "local_root": "",          # Drive 밖 작업 사본 자리(Engineers·Design) — 빈 값 = %LOCALAPPDATA%\\MultiAI(또는 ~/.multiai)
    "machine": "",             # 이 기기 이름(기록·작업 기기 배치에 쓴다) — 빈 값 = 컴퓨터 이름
    "draft_dir": "",           # Design 영상 최우수작 사본 폴더(선택) — 빈 값 = run 폴더에만
    "docs_mirror": "",         # sync_docs.py 가 문서를 복사할 폴더(선택) — 빈 값 = 복사 안 함
    "protocol": {},            # protocol.yaml 값 칸 덮어쓰기(이 기기만) — 예: {"r5q": {"placement": {"tool_host": "MY-PC"}}}
}

_CACHE = {"path": None, "mtime": None, "data": None}


def path():
    """쓰는 설정 파일 경로(없으면 앱 폴더 settings.json — 아직 없을 수 있다)."""
    p = (os.environ.get("MULTIAI_SETTINGS") or "").strip()
    if p:
        return os.path.abspath(os.path.expanduser(p))
    for cand in (os.path.join(HERE, "settings.json"),
                 os.path.join(os.path.expanduser("~"), ".multiai", "settings.json")):
        if os.path.isfile(cand):
            return cand
    return os.path.join(HERE, "settings.json")


def deep_merge(base, over):
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    """설정 dict(DEFAULTS 위에 파일 값). 파일이 바뀌지 않았으면 다시 읽지 않는다. 깨진 파일은 무시(기본값)."""
    p = path()
    try:
        mt = os.path.getmtime(p)
    except OSError:
        mt = None
    if _CACHE["path"] == p and _CACHE["mtime"] == mt and _CACHE["data"] is not None:
        return _CACHE["data"]
    data = json.loads(json.dumps(DEFAULTS))
    if mt is not None:
        try:
            with open(p, encoding="utf-8-sig") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict):
                data = deep_merge(data, {k: v for k, v in saved.items() if not k.startswith("_")})
        except Exception:
            pass
    _CACHE.update(path=p, mtime=mt, data=data)
    return data


def mtime():
    load()
    return _CACHE["mtime"]


def get(key, default=None):
    v = load().get(key)
    return default if v in (None, "") else v


def expand(p):
    return os.path.normpath(os.path.expandvars(os.path.expanduser(str(p)))) if p else ""


def vault():
    """자료 폴더 — MULTIAI_VAULT > settings.vault > 빈 값."""
    return expand((os.environ.get("MULTIAI_VAULT") or "").strip() or get("vault", ""))


def workdir():
    return expand(get("workdir", ""))


def env_files():
    v = get("env_files", []) or []
    return [expand(x) for x in (v if isinstance(v, list) else [v]) if x]


def protocol_overrides():
    v = get("protocol", {}) or {}
    return v if isinstance(v, dict) else {}


def port():
    try:
        return int(os.environ.get("MULTIAI_PORT") or get("port", 8787))
    except ValueError:
        return 8787


def base_url():
    """부를 주소 — MULTIAI_BASE > (remote 모드의 server) > http://<MULTIAI_HOST 또는 127.0.0.1>:<port>."""
    b = (os.environ.get("MULTIAI_BASE") or "").strip()
    if not b and str(get("mode", "standalone")).lower() == "remote":
        b = str(get("server", "")).strip()
    if not b:
        b = f"http://{os.environ.get('MULTIAI_HOST', '127.0.0.1')}:{port()}"
    return b.rstrip("/")


def is_local(url=None):
    return urllib.parse.urlparse(url or base_url()).hostname in ("127.0.0.1", "localhost", "::1")


def idle_exit_min():
    try:
        return max(0, int(get("idle_exit_min", 15)))
    except (TypeError, ValueError):
        return 15


def local_root():
    """Drive 밖 작업 사본 자리의 바탕 — settings.local_root > MULTIAI_LOCAL_HOME > %LOCALAPPDATA%\\MultiAI(또는 ~/.multiai)."""
    v = get("local_root", "") or os.environ.get("MULTIAI_LOCAL_HOME") or ""
    if v:
        return expand(v)
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return os.path.join(os.environ["LOCALAPPDATA"], "MultiAI")
    return os.path.join(os.path.expanduser("~"), ".multiai")
