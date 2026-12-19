# -*- coding: utf-8 -*-
"""회차 5O STEP 1 — 시험 격리 스위치 · 예산 계수기(5N [반증] 1·2 처방).

① 격리 스위치 `MULTIAI_ISOLATE=1`(시험·회귀 전용)
   켜면 좌석이 나가는 모든 길이 가짜 응답으로 돈다(외부 호출 0):
     - CLI 좌석(claude·codex·agy·gemini) — 앱의 `_no_cli` 가 켜진 것으로 본다(종전 MULTIAI_NO_CLI 와 같은 가짜 응답)
     - HTTP 좌석(Perplexity pwm · Gemini API) — `seat_stub()` 가 가짜 응답(False, "[격리 …]")
     - 채점 호출·헤드리스 세션 — 측정 스크립트는 `cli()` 를 거친다 → 가짜 응답(채점 = 고른 점수 JSON)
   ★그물(tripwire): 켜진 채 위 길을 거치지 않고 실제로 나가려 하면 그 자리에서 `IsolationBreach` 예외 + 기록 1줄
     - 프로세스: subprocess.Popen 의 실행 파일 이름이 엔진(claude·codex·agy·gemini·pwm)이면
     - 연결: socket 연결 상대가 루프백이 아니거나, 루프백이라도 좌석 포트(pwm — PPLX_BASE_URL 의 포트 · 기본 8080)이면
   ★운영 8787 은 이 스위치를 읽지 않는다 — 앱이 8787 로 뜨면 `mark_operational(8787)` 로 영구히 끈다(운영에서 Perplexity 빼기 금지 그대로).
② 예산 계수기 `Budget(path)` — 좌석·채점(·종합 비좌석) 호출을 한 파일에 누적
   사전 계산표(`plan` — 대조군 포함) · 상한 90% 경고 · 100% 면 새 호출 거절(`BudgetRefused`) · replay 재사용 = 0(세지 않음).
   앱(시험 8788)은 `MULTIAI_BUDGET=<파일>` 이면 실제 좌석 호출마다 `charge` — 거절이면 그 좌석을 부르지 않고 실패 답.
   보고의 예산 줄은 이 파일 값(`summary()`)으로 쓴다(어림셈 금지).
"""
import json
import os
import socket
import subprocess
import threading
import time
import urllib.parse

ISO_ENV = "MULTIAI_ISOLATE"
LOG_ENV = "MULTIAI_ISO_LOG"
BUDGET_ENV = "MULTIAI_BUDGET"
ENGINE_EXES = ("claude", "codex", "agy", "gemini", "pwm")
OPERATIONAL_PORT = 8787


class IsolationBreach(RuntimeError):
    """격리 스위치가 켜진 채 실제 외부 호출이 나가려 했다."""


class BudgetRefused(RuntimeError):
    """예산 상한 100% — 새 호출 거절."""


_STATE = {"operational": False, "installed": False}
STATS = {"stub": {}, "breach": []}
_LOCK = threading.Lock()


def mark_operational(port):
    """운영 앱(8787)은 격리 스위치를 읽지 않는다 — 뜰 때 한 번 부른다(그 뒤 on() 은 늘 False)."""
    try:
        if int(port) == OPERATIONAL_PORT:
            _STATE["operational"] = True
    except (TypeError, ValueError):
        pass
    return _STATE["operational"]


def on():
    """격리 켬 — 환경 변수 MULTIAI_ISOLATE=1 이고 운영 앱이 아닐 때만."""
    return (not _STATE["operational"]) and os.environ.get(ISO_ENV) == "1"


def _log(line):
    lp = os.environ.get(LOG_ENV) or ""
    if lp:
        try:
            with open(lp, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(time.strftime("%Y-%m-%dT%H:%M:%S") + "\t" + line + "\n")
        except OSError:
            pass


def note_stub(path, key):
    """가짜 응답 1건 — 길(path)·좌석(key)별로 센다(외부 호출 0)."""
    with _LOCK:
        k = f"{path}:{key}"
        STATS["stub"][k] = STATS["stub"].get(k, 0) + 1
    _log(f"stub\t{path}\t{key}")


def _breach(what):
    with _LOCK:
        STATS["breach"].append(what)
    _log(f"BREACH\t{what}")
    raise IsolationBreach(f"[격리 위반] MULTIAI_ISOLATE=1 인데 실제 외부 호출 — {what}")


def seat_stub(key, path="http"):
    """HTTP 좌석 가짜 응답 — (ok, 글). CLI 가짜 응답(앱 _no_cli)과 같은 꼴(실패 + 사유)."""
    note_stub(path, key)
    return False, f"[실호출 금지] {ISO_ENV}=1 — {key} {path} 좌석을 부르지 않음(격리 · 가짜 응답)"


def wrap_seat(fn, key, path="http"):
    """좌석 함수 감싸기 — 격리 켬이면 가짜 응답(호출 0), 아니면 원 함수(그대로). 예산은 앱 call_engine 이 센다(여기서 세면 겹침)."""
    def inner(q, t, c=None):
        if on():
            return seat_stub(key, path)
        return fn(q, t, c)
    inner.__wrapped__ = fn
    inner.__name__ = getattr(fn, "__name__", "seat")
    return inner


# ---------------------------------------------------------------- 그물(tripwire)
def _exe_name(args):
    a = args
    if isinstance(a, (list, tuple)):
        a = a[0] if a else ""
    s = str(a or "").strip().strip('"')
    if not isinstance(args, (list, tuple)):
        s = s.split()[0].strip('"') if s.split() else ""
    b = os.path.basename(s).lower()
    return b.split(".")[0]


_ORIG_POPEN_INIT = subprocess.Popen.__init__
_ORIG_CONNECT = socket.socket.connect
_ORIG_CONNECT_EX = socket.socket.connect_ex


def _popen_init(self, args, *a, **kw):
    if on() and _exe_name(args) in ENGINE_EXES:
        _breach(f"프로세스 {_exe_name(args)}")
    return _ORIG_POPEN_INIT(self, args, *a, **kw)


def seat_ports():
    ps = {8080}
    for k in ("PPLX_BASE_URL",):
        v = os.environ.get(k) or ""
        if v:
            try:
                p = urllib.parse.urlparse(v).port
                if p:
                    ps.add(int(p))
            except ValueError:
                pass
    return ps


def _addr_ok(address):
    try:
        host, port = address[0], int(address[1])
    except (TypeError, ValueError, IndexError):
        return True                                       # 유닉스 소켓 등 — 해당 없음
    h = str(host).lower()
    loop = h in ("localhost", "::1") or h.startswith("127.")
    if not loop:
        return False
    return port not in seat_ports()


def _connect(self, address):
    if on() and not _addr_ok(address):
        _breach(f"연결 {address[0]}:{address[1]}")
    return _ORIG_CONNECT(self, address)


def _connect_ex(self, address):
    if on() and not _addr_ok(address):
        _breach(f"연결 {address[0]}:{address[1]}")
    return _ORIG_CONNECT_EX(self, address)


import urllib.error                                     # noqa: E402
import urllib.request                                   # noqa: E402
_ORIG_URLOPEN = urllib.request.urlopen


def _urlopen(url, *a, **kw):
    """격리 켬 — 바깥 주소(출처 열기·법제처·doi·robots·HTTP 좌석)는 열지 않고 「못 엶」 가짜 응답(URLError) · 루프백 시험 앱은 그대로."""
    if on():
        u = url.full_url if hasattr(url, "full_url") else str(url)
        p = urllib.parse.urlparse(u)
        addr = (p.hostname or "", p.port or (443 if p.scheme == "https" else 80))
        if not _addr_ok(addr):
            note_stub("net", addr[0])
            raise urllib.error.URLError(f"격리({ISO_ENV}=1) — {addr[0]} 를 열지 않음(가짜 응답)")
    return _ORIG_URLOPEN(url, *a, **kw)


def install():
    """그물 걸기(여러 번 불러도 한 번) — 끄면 원 함수 그대로 지나간다(on() 을 부를 때마다 본다)."""
    if _STATE["installed"]:
        return False
    subprocess.Popen.__init__ = _popen_init
    socket.socket.connect = _connect
    socket.socket.connect_ex = _connect_ex
    urllib.request.urlopen = _urlopen
    _STATE["installed"] = True
    return True


def installed():
    return _STATE["installed"]


# ---------------------------------------------------------------- 측정 스크립트의 바깥 CLI(채점·헤드리스 세션)
FAKE_GRADE = '{"A": {"평균": 3}, "B": {"평균": 3}, "C": {"평균": 3}, "D": {"평균": 3}, "이유": "격리 가짜 채점"}'


def cli(argv, input=None, timeout=900, kind="grade", label="", budget=None, **kw):
    """채점·헤드리스 세션 호출 — 격리 켬 = 가짜 응답(호출 0) · 아니면 예산 계수기 charge 뒤 실제 실행.
       돌려줌 = subprocess.CompletedProcess(text)."""
    if on():
        note_stub(kind, _exe_name(argv))
        out = FAKE_GRADE if kind == "grade" else "결정: 안 부름 · kind=없음 · 까닭=격리 가짜 세션"
        return subprocess.CompletedProcess(argv, 0, out, "")
    b = budget or Budget.from_env()
    if b is not None:
        b.charge(kind if kind in Budget.CAPS else "grade", 1, label=label)
    return subprocess.run(argv, input=input, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, **kw)


# ---------------------------------------------------------------- 예산 계수기
class Budget:
    """누적 계수기 1개(JSON 파일) — kinds: seat(좌석) · grade(채점) · synth(종합·서기 — 비좌석, 기록만).
       plan(측정, seat=, grade=, synth=, detail=) → 사전 계산표 · charge(kind, n) → 90% 경고 · 100% 거절."""
    CAPS = {"seat": 100, "grade": 40, "synth": 0}       # 0 = 상한 없음(기록만)
    WARN_AT = 0.9

    def __init__(self, path, caps=None):
        self.path = path
        self.caps = dict(self.CAPS, **(caps or {}))
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls):
        p = os.environ.get(BUDGET_ENV) or ""
        return cls(p) if p else None

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            d = {}
        d.setdefault("schema", 1)
        d.setdefault("caps", self.caps)
        d.setdefault("used", {})
        d.setdefault("plans", [])
        d.setdefault("events", [])
        d.setdefault("refused", [])
        d.setdefault("warned", {})
        return d

    def _save(self, d):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        for i in range(5):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.2 * (i + 1))
        os.replace(tmp, self.path)

    def _xlock(self):
        """프로세스 사이 잠금(앱 8788 과 측정 스크립트가 같은 파일을 쓴다) — O_EXCL 잠금 파일."""
        lp = self.path + ".lock"
        for _ in range(300):
            try:
                fd = os.open(lp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                return lp
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(lp) > 30:
                        os.replace(lp, lp + ".stale")      # 30초 넘은 잠금 = 죽은 프로세스 — 옮기고 다시(지우지 않음)
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        raise RuntimeError("예산 계수기 잠금 30초 넘게 못 잡음")

    def _unlock(self, lp):
        try:
            os.replace(lp, lp + ".done")
        except OSError:
            pass

    def plan(self, name, seat=0, grade=0, synth=0, detail=""):
        """사전 계산 1행(대조군 포함) — 누적 사용 + 계획이 상한을 넘는지 함께 돌려준다."""
        with self._lock:
            lp = self._xlock()
            try:
                d = self._load()
                row = dict(name=name, seat=int(seat), grade=int(grade), synth=int(synth), detail=detail,
                           at=time.strftime("%Y-%m-%dT%H:%M:%S"))
                d["plans"].append(row)
                self._save(d)
            finally:
                self._unlock(lp)
        return self.fits(seat=seat, grade=grade)

    def fits(self, seat=0, grade=0):
        d = self._load()
        out = {}
        for k, n in (("seat", seat), ("grade", grade)):
            cap = int(d["caps"].get(k) or 0)
            used = int(d["used"].get(k) or 0)
            out[k] = dict(used=used, need=int(n), cap=cap, ok=(not cap) or used + int(n) <= int(cap * self.WARN_AT))
        out["ok"] = all(v["ok"] for v in out.values())
        return out

    def charge(self, kind, n=1, label="", run_id="", replay=False):
        """호출 n 건 — replay 재사용은 0(기록만). 상한 100% = BudgetRefused(새 호출 거절). 90% = warned 1줄."""
        if replay:
            n = 0
        with self._lock:
            lp = self._xlock()
            try:
                d = self._load()
                cap = int(d["caps"].get(kind) or 0)
                used = int(d["used"].get(kind) or 0)
                if cap and used + n > cap:
                    d["refused"].append(dict(kind=kind, label=label, run_id=run_id, at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                                             used=used, cap=cap))
                    self._save(d)
                    raise BudgetRefused(f"{kind} 상한 {cap} — 이미 {used} · 새 호출 거절({label})")
                d["used"][kind] = used + n
                d["events"].append(dict(kind=kind, n=n, label=label, run_id=run_id, at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                                        replay=bool(replay)))
                warn = ""
                if cap and d["used"][kind] >= cap * self.WARN_AT and not d["warned"].get(kind):
                    d["warned"][kind] = time.strftime("%Y-%m-%dT%H:%M:%S")
                    warn = f"⚠ 예산 {kind} {d['used'][kind]}/{cap} — 90% 닿음 · 남은 실호출 측정은 멈추고 PENDING"
                self._save(d)
            finally:
                self._unlock(lp)
        if warn:
            _log("BUDGET\t" + warn)
        return dict(used=d["used"][kind], cap=cap, warn=warn)

    def warned(self, kind="seat"):
        return bool(self._load()["warned"].get(kind))

    def summary(self):
        d = self._load()
        plan = {k: sum(int(p.get(k) or 0) for p in d["plans"]) for k in ("seat", "grade", "synth")}
        return dict(used={k: int(d["used"].get(k) or 0) for k in ("seat", "grade", "synth")}, caps=d["caps"], planned=plan,
                    refused=len(d["refused"]), warned=d["warned"], plans=d["plans"])

    def table_md(self):
        s = self.summary()
        rows = ["| 측정 | 좌석 | 채점 | 종합(비좌석) | 내역 |", "|---|---|---|---|---|"]
        for p in s["plans"]:
            rows.append(f"| {p['name']} | {p['seat']} | {p['grade']} | {p['synth']} | {p.get('detail') or ''} |")
        rows.append(f"| **사전 계산 합** | {s['planned']['seat']} | {s['planned']['grade']} | {s['planned']['synth']} | |")
        rows.append(f"| **계수기(실제)** | {s['used']['seat']} / {s['caps'].get('seat')} | {s['used']['grade']} / {s['caps'].get('grade')} | "
                    f"{s['used']['synth']} | 거절 {s['refused']} · 90% 경고 {', '.join(s['warned']) or '없음'} |")
        return "\n".join(rows)


if os.environ.get(ISO_ENV) == "1":
    install()
