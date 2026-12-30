# -*- coding: utf-8 -*-
"""council.py — AI 합의부 명령줄(회차 5B · 호출 계약 v1 · 표준 라이브러리만).

  python council.py ask --mode M3 --files <경로…> --track <트랙> [--wait]
  python council.py ask --mode M1 -q "2+3은? 숫자만" [--engines claude,codex,gemini,pplx] [--wait]
  python council.py ask --mode M9 --folder <폴더> --author anthropic --limit-calls 16 --wait
  python council.py ask --mode M2 -q "…" --seat-cfg claude=claude-fable-5-2:high,codex=:high:deep,pplx=:high
  python council.py ask --mode M1 -q "…" --engines claude,codex --exclude-reason gemini=한도  (Perplexity 는 서버가 더한다)
  python council.py status <id>            (회차 5C — 끝난 좌석의 답 앞 4,000자 + 전문 경로를 먼저)
  python council.py result <id>
  python council.py resolve <id> --issues 1,3 --status 채택 --why "원문 대조 일치" --track SPORTS-1   (회차 5C — 이견 판정)
  python council.py resolve <id> --issues 전부 --status 보류 --why "낡음"
  python council.py seats --report         (회차 5O — 좌석 성적표 → <볼트>/_state/council/seat_scorecard.md)
  python council.py ask --kind engineers --target <폴더> --verify-cmd "python -m pytest -q" -q "…" --wait   (회차 5S — 대상·검증 명령 칸)
  python council.py ask --kind research -q "…" --expert law_kr+maritime --synth-engine codex   (회차 5S — 전문가 팩 · 종합 엔진)
  python council.py applied                (회차 5S — Engineers 가 원 대상에 반영한 기록)
  python council.py rollback <id> [--force]   (회차 5S — 그 반영을 되돌림 · 지우지 않고 보관 자리로)
  python council.py stats [--since 2026-11-01]   (회차 5C — 측정 표 → <볼트>/_state/council/stats_<날짜>.md)

단독 모드(기본): 앱 포트가 비어 있으면 창 없이 앱을 띄운 뒤 부른다
  (python -X utf8 multi_ai_app.py --host 127.0.0.1 --port <port> --no-browser --idle-exit <idle_exit_min>)
  — 일이 없으면 idle_exit_min 분 뒤 앱이 스스로 꺼진다.
원격 모드: settings.json 에 mode=remote · server=<서버 주소>(또는 환경 변수 MULTIAI_BASE) — 앱을 띄우지 않고 서버를 부른다.
종료 코드 = 0(끝) · 2(진행 중 반환 — --wait 없이 또는 --wait-max 초과) · 1(실패). 쓰는 법 = README.md.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import multiai_settings as S        # noqa: E402  기기별 설정(settings.json)
HOST = os.environ.get("MULTIAI_HOST", "127.0.0.1")
PORT = S.port()
BASE = S.base_url()                 # MULTIAI_BASE > remote 모드 server > http://127.0.0.1:<port>
HOSTNAME = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "").upper()
ALL_ENGINES = ["claude", "codex", "gemini", "pplx"]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _http(method, path, body=None, timeout=30):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            return e.code, {"error": f"HTTP {e.code}"}


def _alive():
    try:
        st, d = _http("GET", "/api/ping", timeout=3)
        return st == 200 and d.get("app") == "multiai"
    except Exception:
        return False


def ensure_app(wait=40):
    """8787 이 이 앱이면 그대로 · 비어 있으면 대시보드와 같은 명령으로 띄운다(창 없음). 다른 프로그램이 쥐고 있으면 실패."""
    if _alive():
        return True, "이미 떠 있음"
    if not S.is_local(BASE):
        return False, f"서버({BASE})에 닿지 않음 — 원격 모드에서는 이 기기에서 앱을 띄우지 않는다(서버 쪽에서 앱을 켠다)"
    with socket.socket() as s:
        s.settimeout(0.5)
        busy = s.connect_ex((HOST, PORT)) == 0
    if busy:
        return False, f"{PORT} 를 다른 프로그램이 쓰고 있음(합의부 아님)"
    flags = {"creationflags": 0x08000000 | 0x00000008} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, "multi_ai_app.py"),
                      "--host", "127.0.0.1", "--port", str(PORT), "--no-browser",
                      "--idle-exit", str(S.idle_exit_min()), "--log"],
                     cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
    t0 = time.time()
    while time.time() - t0 < wait:
        if _alive():
            return True, f"띄움({time.time() - t0:.0f}초)"
        time.sleep(1)
    return False, f"{wait}초 안에 뜨지 않음"


def _abs(p):
    return os.path.abspath(os.path.expanduser(p))


def parse_seat_cfg(text):
    """「claude=claude-fable-5-2:high,codex=:high:deep,pplx=:high」 → {좌석: {model, effort, deep}} — 빈 칸은 넣지 않는다
       (서버가 config.json 기본값을 쓴다). 꼴: 좌석=모델:노력[:deep] · 모델·노력은 비워도 된다."""
    out = {}
    for part in [x.strip() for x in (text or "").split(",") if x.strip()]:
        if "=" not in part:
            raise ValueError(f"--seat-cfg 조각 {part!r} — 좌석=모델:노력[:deep] 꼴")
        k, v = part.split("=", 1)
        k = k.strip().lower()
        if k not in ALL_ENGINES:
            raise ValueError(f"--seat-cfg 좌석 {k!r} — {', '.join(ALL_ENGINES)} 중 하나")
        bits = v.split(":")
        c = {}
        if bits and bits[0].strip():
            c["model"] = bits[0].strip()
        if len(bits) > 1 and bits[1].strip():
            c["effort"] = bits[1].strip()
        if any(b.strip().lower() == "deep" for b in bits[2:]):
            c["deep"] = True
        out.setdefault(k, {}).update(c)
    return out


def parse_kv(text):
    out = {}
    for part in [x.strip() for x in (text or "").split(",") if x.strip()]:
        k, _, v = part.partition("=")
        out[k.strip().lower()] = v.strip()
    return out


def cmd_ask(a):
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    kind = (getattr(a, "kind", "") or "").strip()
    if not kind:
        a.mode = a.mode or "M1"
    body = {"question": a.question or "", "mode": a.mode, "verify": a.mode == "M2",
            "engines": [e.strip() for e in (a.engines or ",".join(ALL_ENGINES)).split(",") if e.strip()],
            "timeout": a.timeout, "via": "명령줄"}
    if kind:                                    # 회차 5L — 종류: 모드·좌석은 준 것만(나머지는 서버가 종류 기본값으로 · 준 값이 이긴다)
        body["kind"] = kind
        if a.kind_reason:
            body["kind_reason"] = a.kind_reason
        if getattr(a, "legal", ""):             # 회차 5N — legal 칸(JSON 객체 · 계약 v14 §1)
            try:
                body["legal"] = json.loads(a.legal)
            except ValueError as e:
                print(f"[실패] --legal 은 JSON 객체 — {e}", file=sys.stderr)
                return 2
        if not a.mode:
            body.pop("mode")
            body.pop("verify")
        if a.engines is None:
            body.pop("engines")
    if a.seat_cfg:
        body["seat_cfg"] = parse_seat_cfg(a.seat_cfg)
    if a.exclude_reason:
        body["exclude_reason"] = parse_kv(a.exclude_reason)
    if a.engines is not None and "pplx" not in body["engines"] and a.author.lower() != "perplexity":
        print("[안내] --engines 에 pplx 가 없습니다 — 서버가 더합니다(Perplexity 좌석은 빼지 못함 · 사용자 결정).",
              file=sys.stderr)
    if a.files:
        body["files"] = [_abs(p) for p in a.files]
    if a.folder:
        body["folder"] = _abs(a.folder)
    if a.gate_reports:
        body["gate_reports"] = [_abs(p) for p in a.gate_reports]
    caller = {k: v for k, v in (("track", a.track), ("round", a.round), ("window", a.window)) if v}
    caller["host"] = HOSTNAME                  # 회차 5C — 부른 기기 이름(색인 start 줄)
    body["caller"] = caller
    if a.author:
        body["author_company"] = a.author
    lim = {k: v for k, v in (("seat_calls", a.limit_calls), ("items", a.limit_items)) if v}
    if lim:
        body["limits"] = lim
    if a.level:
        body["level"] = a.level                 # 회차 5F — 서버가 확인(모르는 값 = 400)
    for arg, key in (("expert", "expert"), ("synth_engine", "synth_engine"), ("target", "target"), ("verify_cmd", "verify_cmd"),
                     ("pack", "pack"), ("design_form", "design_form"), ("design_mode", "design_mode"),
                     ("design_task", "design_task"), ("design_out", "design_out")):
        v = (getattr(a, arg, "") or "").strip()
        if v:
            body[key] = _abs(v) if key in ("target", "design_out") else v
    if getattr(a, "studio", ""):
        body["studio"] = parse_kv(a.studio)
    if getattr(a, "features", ""):
        ft = {}
        for k, v in parse_kv(a.features).items():
            lv = str(v).strip().lower()
            ft[k] = True if lv in ("1", "true", "on", "yes", "켬") else False if lv in ("0", "false", "off", "no", "끔") else v
        if ft:
            body["features"] = ft
    if a.mode in ("M3", "M9"):
        if a.engines is None:
            body.pop("engines", None)           # 좌석은 규약(작성 회사 제외 2좌석)이 정한다
    st, d = _http("POST", "/api/ask", body)
    if st != 200 or not d.get("job"):
        print(f"[실패] /api/ask {st} — {d.get('error') or d}", file=sys.stderr)
        return 1
    jid = d["job"]
    print(json.dumps({"id": jid, "mode": d.get("mode"), "seats": d.get("seats"), "run_dir": d.get("run_dir"),
                      "pplx_auto": d.get("pplx_auto"), "seat_cfg": d.get("seat_cfg"), "excluded": d.get("excluded"),
                      **({"design_tools": d["design_tools"]} if d.get("design_tools") else {})},
                     ensure_ascii=False))
    if not a.wait:
        return 2
    t0 = time.time()
    while time.time() - t0 < a.wait_max:
        time.sleep(3)
        st, r = _http("GET", f"/api/result/{jid}")
        if st == 200 and r.get("state") == "done":
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return 1 if r.get("error") else 0
    print(f"[진행 중] {a.wait_max}초 안에 끝나지 않음 — python council.py result {jid}", file=sys.stderr)
    return 2


def cmd_status(a):
    if not _alive():
        print("[실패] 합의부 앱이 떠 있지 않음", file=sys.stderr)
        return 1
    st, d = _http("GET", f"/api/status/{a.id}")
    if st != 200:
        st2, r = _http("GET", f"/api/result/{a.id}")      # 앱을 다시 띄운 뒤 — run 폴더에서
        if st2 == 200:
            print(json.dumps({"id": a.id, "state": r.get("state"), "run_dir": r.get("run_dir")}, ensure_ascii=False))
            return 0 if r.get("state") == "done" else 2
        print(f"[실패] {d.get('error') or st}", file=sys.stderr)
        return 1
    out = {"id": a.id, "mode": d.get("mode"), "phase": d.get("phase"), "done": d.get("done"),
           "seats": {k: v.get("status") for k, v in (d.get("results") or {}).items()},
           "answers": d.get("answers") or {},           # 회차 5C — 끝난 좌석의 답(앞 4,000자 + 전문 경로)
           "seat_switch": d.get("seat_switch") or [],
           "run_dir": d.get("run_dir"), "file": d.get("file")}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if d.get("done") else 2


def cmd_result(a):
    if not _alive():
        ok, why = ensure_app()
        if not ok:
            print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
            return 1
    st, d = _http("GET", f"/api/result/{a.id}")
    if st != 200:
        print(f"[실패] {d.get('error') or st}", file=sys.stderr)
        return 1
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0 if d.get("state") == "done" and not d.get("error") else (2 if d.get("state") != "done" else 1)


def cmd_resolve(a):
    """회차 5C — 이견 판정(채택·기각·보류 + 이유 120자 이내). 종료 코드 0(적음) · 1(실패 — 없는 run·번호 = 400)."""
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    caller = {k: v for k, v in (("track", a.track), ("round", a.round), ("window", a.window)) if v}
    caller.update(host=HOSTNAME, via="명령줄")
    issues = (a.issues or "").strip()
    if not getattr(a, "accept", "") and (not issues or not a.status):
        print("[실패] --issues · --status 가 필요합니다(결정문 받아들임만 적을 때는 --accept)", file=sys.stderr)
        return 1
    body = {"run_id": a.id, "issues": issues if issues in ("전부", "all", "*") else [x for x in issues.split(",") if x.strip()],
            "status": a.status, "why": a.why, "caller": caller}
    if getattr(a, "accept", ""):                # 회차 5L — 결정문 받아들임·다르게 정함·보류(받아들임만 원장 1줄)
        body["accept"] = a.accept
    st, d = _http("POST", "/api/resolve", body)
    if st != 200:
        print(f"[실패] /api/resolve {st} — {d.get('error') or d}", file=sys.stderr)
        return 1
    print(json.dumps(d, ensure_ascii=False))
    return 0


def cmd_applied(a):
    """회차 5S — Engineers 가 원 대상에 반영한 기록(최근 먼저)."""
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    st, d = _http("GET", "/api/eng/applied")
    if st != 200:
        print(f"[실패] /api/eng/applied {st} — {d.get('error') or d}", file=sys.stderr)
        return 1
    rows = d.get("applied") or []
    if getattr(a, "json", False):
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    print(f"반영 기록 {len(rows)}건 · 보관 자리 {d.get('store')}" + ("" if d.get("on") else " · (지금은 반영 끔)"))
    for r in rows:
        c = r.get("counts") or {}
        print(f"  {r.get('run_id')}  {r.get('at')}  {r.get('state')}  더함 {c.get('A', 0)}·고침 {c.get('M', 0)}·뺌 {c.get('D', 0)}  {r.get('target')}")
    return 0


def cmd_rollback(a):
    """회차 5S — 반영 되돌리기(지우지 않음 · 반영 뒤 사람이 고친 파일은 --force 없이는 그대로 둔다)."""
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    st, d = _http("POST", "/api/eng/rollback", {"run_id": a.id, "force": bool(a.force)})
    print(json.dumps(d, ensure_ascii=False, indent=1))
    if st != 200:
        return 1
    return 0 if d.get("ok") else 2              # 2 = 일부만 되돌림(충돌 파일은 conflicts — --force 로 다시)


def _kinds_mod():
    sys.path.insert(0, HERE)
    import council_kinds                        # 같은 폴더(표준 라이브러리만)
    return council_kinds


def _app_up():
    try:
        st, _ = _http("GET", "/api/ping", timeout=3)
        return st == 200
    except Exception:
        return False


def cmd_precedents(a):
    """회차 5L — 선례집 보기 · 옛 run 메우기(로컬 — 볼트 파일만 · 언어모델 0)."""
    import council_kinds as CK
    if a.backfill:
        r = CK.prec_backfill(write=not a.no_write)
        print(json.dumps({k: r[k] for k in ("seen", "decision_like", "added", "skipped")}, ensure_ascii=False))
        for x in r["rows"]:
            print(f"  + {x['run_id']} [{x['track']}] {x['q']} → {x['decision']}")
        return 0
    rows = CK.prec_load()
    print(f"선례 {len(rows)}건 — {CK.prec_path()}")
    for x in rows[-20:]:
        print(f"  {x['run_id']} [{x.get('track', '')}] {str(x.get('q', ''))[:50]} → {str(x.get('decision', ''))[:50]}"
              + (f" · 받아들임 {x.get('ledger_id')}" if x.get("accept") else ""))
    return 0


def cmd_kinds(a):
    """회차 5L — 종류 목록(서버가 켜져 있으면 최근 소요 통계 포함) · --suggest = 낱말 규칙 후보(참고용 · 언어모델 0)."""
    CK = _kinds_mod()
    d = None
    if _app_up():
        st, d = _http("GET", "/api/kinds" + ("?suggest=" + urllib.parse.quote(a.suggest) if a.suggest else ""))
        d = d if st == 200 else None
    if d is None:
        d = dict(kinds=CK.kind_list(), table=CK.kind_table_md(), src="로컬 kinds.yaml(앱 꺼짐 — 통계 없음)")
        if a.suggest:
            d["suggest"] = CK.suggest(a.suggest)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    if a.suggest:
        for x in d.get("suggest") or []:
            print(f"후보 {x['kind'] or '(부르지 않음)'} — {x['why']}" + (f" · {x['note']}" if x.get("note") else ""))
        return 0
    print(d.get("table") or "")
    return 0


def cmd_decide(a):
    """회차 5L — 호출 판단표. 앱이 켜져 있으면 서버(사용량 포함) · 꺼져 있으면 로컬(원장·선례집 읽기만 · 사용량 모름). 출력 = JSON 1줄 + 판단 1줄."""
    CK = _kinds_mod()
    body = dict(reversible=a.reversible, scope=a.scope, stakes=a.stakes, effort=a.effort, question=a.question, track=a.track)
    d = None
    if _app_up():
        st, d = _http("POST", "/api/decide", body)
        d = d if st == 200 else None
    if d is None:
        v = CK._vault()
        d = CK.decide_check(a.reversible, a.scope, a.stakes, a.effort, a.question, ledger=CK.ledger_read(v, days=180),
                            precedents=CK.prec_load(CK.prec_path(v)), usage=None, track=a.track)
    print(json.dumps({k: v for k, v in d.items() if k != "line"}, ensure_ascii=False))
    print(d.get("line") or d.get("out"))
    return 0


def cmd_stats(a):
    """회차 5C — 측정 표(모드·트랙·좌석·이견 채택률)를 <볼트>/_state/council/stats_<날짜>.md 로(서버 앱이 쓴다)."""
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    q = "?since=" + a.since if a.since else ""
    if a.no_write:
        q += ("&" if q else "?") + "write=0"
    st, d = _http("GET", "/api/stats" + q, timeout=120)
    if st != 200:
        print(f"[실패] /api/stats {st} — {d.get('error') or d}", file=sys.stderr)
        return 1
    print(d.get("md", ""))
    if d.get("path"):
        print(f"[파일] {d['path']}", file=sys.stderr)
    return 0


def cmd_seats(a):
    """회차 5O — 좌석 성적표(기록만 읽음 · 좌석 호출 0) → <볼트>/_state/council/seat_scorecard.md(서버 앱이 쓴다)."""
    ok, why = ensure_app()
    if not ok:
        print(f"[실패] 합의부 앱 — {why}", file=sys.stderr)
        return 1
    q = "?write=" + ("0" if a.no_write else "1") + ("&by=mode" if a.by_mode else "")
    st, d = _http("GET", "/api/seats" + q, timeout=120)
    if st != 200:
        print(f"[실패] /api/seats {st} — {d.get('error') or d}", file=sys.stderr)
        return 1
    print(d.get("md", ""))
    if d.get("path"):
        print(f"[파일] {d['path']}", file=sys.stderr)
    return 0


def cmd_design_tools(a):
    """The default preview stays on this computer, including when the server is remote."""
    import council_design_tools as DT
    data = dict(design_form=a.design_form, design_mode=a.design_mode, design_task=a.design_task)
    if a.server:
        if a.question:
            print("서버 점검에는 설명을 보내지 않습니다. 작업과 방식만 선택하세요.", file=sys.stderr)
            return 1
        if a.phase or a.aspect:
            print("기획 단계와 화면 비율은 --server를 빼고 이 기기에서 점검하세요.", file=sys.stderr)
            return 1
        if not _alive():
            print("실행 중인 합의부 서버가 없습니다. --server를 빼면 이 기기에서만 확인합니다.", file=sys.stderr)
            return 1
        status, d = _http("POST", "/api/design_tools", data)
        if status != 200:
            print(d.get("error") or "서버의 도구 점검 기능을 확인하세요.", file=sys.stderr)
            return 1
    else:
        d = DT.preview(dict(data, question=a.question, phase=a.phase, aspect=a.aspect))
    if a.json:
        print(json.dumps(d, ensure_ascii=False))
    else:
        print(d["summary"])
        for point in d.get("review_points", []):
            print("  " + point["title"] + " · " + point["test"])
        if d.get("screening_points"):
            print("실물에서 확인할 것 · 시사 전")
            for point in d["screening_points"]:
                print("  " + point["title"] + " · " + point["test"])
        for required, label in ((True, "필수"), (False, "선택")):
            group = [r["name"] + " (" + r["label"] + ")" for r in d["tools"] if r["required"] == required]
            if group:
                print(label, " · ".join(group))
        for line in d["fixes"] + d["notes"] + d["examples"]:
            print("  " + line)
        gap = d["discovery"]
        if gap["clients"]:
            print("작업 창 확인 기록", gap["checked"], "·",
                  ", ".join(c["name"] + " (" + c["evidence"] + ")" for c in gap["clients"]))
        print("추가 탐색", " · ".join([gap["query"], *gap["candidates"], gap["note"]]))
    return 3 if d["blocked"] else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="council", description="AI 합의부 명령줄(호출 계약 v1)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ask", help="질의·검수 보내기")
    p.add_argument("--mode", default=None, type=str.upper, choices=[f"M{i}" for i in range(1, 10)],
                   help="모드(비우면 M1 · --kind 를 주면 종류 기본 모드)")
    p.add_argument("--kind", default="", help="종류 — research(찾기) · decision(결정) · design(시안 공모 · 5M) · engineers(5M — 대상·검증 명령은 --target·--verify-cmd) · legal(모의재판 · 5N — 칸은 --legal) · 비우면 직접 설정(--mode)")
    p.add_argument("--legal", default="", help='(회차 5N · --kind legal) 칸 JSON — 예 {"form":"civil","side":"원고","repeats":3,"instance":"appeal"} · 비우면 민사·양쪽·반복 3·항소심 · 가명화는 규약 값(회차 5S 기본 끔 — 켜려면 "pseudo":true)')
    p.add_argument("--kind-reason", default="", help="이 kind 를 고른 까닭 1줄(지난 기록에 남음)")
    p.add_argument("-q", "--question", default="")
    p.add_argument("--files", nargs="*", default=[])
    p.add_argument("--folder", default="")
    p.add_argument("--gate-reports", nargs="*", default=[])
    p.add_argument("--engines", default=None, help="쉼표 구분(claude,codex,gemini,pplx) — M3·M9 는 비우면 규약이 정함")
    p.add_argument("--author", default="", help="검수 대상 작성 회사(anthropic·openai·google) — 그 회사 좌석 제외")
    p.add_argument("--seat-cfg", default="", help="좌석별 모델·노력 — claude=claude-fable-5-2:high,codex=:high:deep,pplx=:high")
    p.add_argument("--exclude-reason", default="", help="뺀 좌석의 이유 — gemini=한도,codex=… (pplx 는 빼지 못함)")
    p.add_argument("--track", default="")
    p.add_argument("--round", default="")
    p.add_argument("--window", default="")
    p.add_argument("--limit-calls", type=int, default=0)
    p.add_argument("--limit-items", type=int, default=0)
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--level", default="", help="검토 수준(회차 5F) — review(검토 · 빠른 판단) · deep(심화 검토 · 기본) · intensive(심층 검토 · 다회 토의)"
                                               " · 한국어 검토·심화·심층도 받음 · 비우면 기본(심화 검토)")
    p.add_argument("--expert", default="", help="(회차 5S) 전문가 팩 — 예 law_kr · law_intl+maritime · coding · svg · civil(비우면 질문 낱말·종류 칸으로 고름 · experts.yaml)")
    p.add_argument("--synth-engine", default="", help="(회차 5S) 종합·검증대장·사회자를 맡을 엔진 — claude·codex·gemini(비우면 규약 r5s.synth.engine → claude)")
    p.add_argument("--target", default="", help="(회차 5M · engineers) 대상 폴더·파일(서버 기준 경로)")
    p.add_argument("--verify-cmd", default="", help="(회차 5M · engineers) 검증 명령 — 비우면 기술 묶음 기본값(회차 5S)")
    p.add_argument("--pack", default="", help="(engineers) 분야 팩 — coding·analysis·media·3d·sim")
    p.add_argument("--design-form", default="", help="(design) 산출 꼴 — svg·html·video·pptx·image")
    p.add_argument("--design-task", choices=("auto", "blog", "vlog", "promo", "post", "general"),
                   default="", help="(design) 도구 추천 기준. 제작 방식은 바꾸지 않는다.")
    p.add_argument("--design-mode", default="", help="(design · image·video) prepro(영상 기획만, 미디어 생성 없음) · keyart(agy 원화 한 장, 텍스트 입력만) · team(팀 제작 — 좌석들이 나눠 맡아 함께) · contest(공모)")
    p.add_argument("--studio", default="", help="(design) 기획만 aspect=9:16,total=9.5 · 재심은 phase=review,authors=claude+codex 추가 · 공개 주제는 topic=낱말 · 팀 제작 aspect=9:16,shots=4,sec=4")
    p.add_argument("--design-out", default="", help="(회차 5S · design) 최우수작 채택본을 더 둘 폴더(있는 파일은 덮지 않음)")
    p.add_argument("--features", default="", help="이번 질의만 기능 켬·끔 — 예 apply=false,expert=off,review_full=on")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--wait-max", type=int, default=3600)
    p.set_defaults(fn=cmd_ask)
    p = sub.add_parser("design-tools", help="Design 시작 전 도구 확인 · 회의나 제작 없음")
    p.add_argument("--task", "--design-task", dest="design_task", default="auto",
                   choices=("auto", "blog", "vlog", "promo", "post", "general"))
    p.add_argument("--design-form", "--form", default="", choices=("svg", "html", "image", "video", "pptx"))
    p.add_argument("--design-mode", "--mode", default="", choices=("prepro", "keyart", "team", "contest"))
    p.add_argument("--phase", default="", choices=("pitch", "review"), help="기획안 또는 수정안 재심 점검")
    p.add_argument("--aspect", default="", choices=("9:16", "16:9", "1:1"), help="영상 기획·팀 영상 비율 점검")
    p.add_argument("-q", "--question", default="", help="이 기기에서만 분류할 짧은 설명")
    p.add_argument("--server", action="store_true", help="실행 중인 서버의 도구만 확인")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_design_tools)
    p = sub.add_parser("applied", help="회차 5S — Engineers 가 원 대상에 반영한 기록(최근 먼저)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_applied)
    p = sub.add_parser("rollback", help="회차 5S — 반영 되돌리기(반영 전 사본으로 되살림 · 지우지 않음)")
    p.add_argument("id")
    p.add_argument("--force", action="store_true", help="반영 뒤 사람이 다시 고친 파일도 되살린다(그 파일의 지금 내용은 보관 자리에 둔다)")
    p.set_defaults(fn=cmd_rollback)
    p = sub.add_parser("status", help="진행 상태")
    p.add_argument("id")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("result", help="결과(run 폴더 · 요지)")
    p.add_argument("id")
    p.set_defaults(fn=cmd_result)
    p = sub.add_parser("resolve", help="이견 판정(채택·기각·보류) — 회차 5C")
    p.add_argument("id")
    p.add_argument("--issues", default="", help="번호 목록 1,3 · 이견 id · 또는 전부(--accept 만 적을 때는 비워도 됨)")
    p.add_argument("--status", default="", choices=["", "채택", "기각", "보류"])
    p.add_argument("--accept", default="", choices=["", "받아들임", "다르게 정함", "보류"],
                   help="회차 5L — Decision 결정문을 받아들였는지(받아들임만 원장 1줄 · --window = 부른 창)")
    p.add_argument("--why", required=True, help="이유(120자 이내)")
    p.add_argument("--track", default="")
    p.add_argument("--round", default="")
    p.add_argument("--window", default="")
    p.set_defaults(fn=cmd_resolve)
    p = sub.add_parser("kinds", help="회차 5L — 종류 목록·최근 소요 · --suggest \"<질문>\" = 후보 1~2개(언어모델 0)")
    p.add_argument("--suggest", default=None, help="고를 질문")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_kinds)
    p = sub.add_parser("decide", help="회차 5L — 호출 판단표(--check · 언어모델 0): 부르지 않음·선례 따름·빠른 2좌석·정식 소집")
    p.add_argument("--check", action="store_true", required=True)
    p.add_argument("--reversible", default="", help="예 · 아니오 · 비용 큼")
    p.add_argument("--scope", default="", help="파일 1 · 과제 · 여러 창 · 사람")
    p.add_argument("--stakes", default="", help="낮음 · 보통 · 높음")
    p.add_argument("--effort", default="", help="지금 노력(low·medium·high·xhigh)")
    p.add_argument("--track", default="")
    p.add_argument("-q", "--question", default="")
    p.set_defaults(fn=cmd_decide)
    p = sub.add_parser("precedents", help="회차 5L — 선례집(precedents.jsonl) 보기 · --backfill = 옛 run 메우기(색인의 결정 성격 run 만 읽기)")
    p.add_argument("--backfill", action="store_true")
    p.add_argument("--no-write", action="store_true", help="메우기를 쓰지 않고 셈만")
    p.set_defaults(fn=cmd_precedents)
    p = sub.add_parser("seats", help="회차 5O — 좌석 성적표(종류×모드×좌석 · 채택률·틀린 근거·이긴 비율·소요·오류·한도 · 표본 5 미만 = 표본 부족)")
    p.add_argument("--report", action="store_true", help="표를 찍고 파일 1개로 남긴다(run 폴더 밖)")
    p.add_argument("--by-mode", action="store_true", help="종류 × 모드로")
    p.add_argument("--no-write", action="store_true")
    p.set_defaults(fn=cmd_seats)
    p = sub.add_parser("stats", help="측정 표 — 회차 5C")
    p.add_argument("--since", default="", help="YYYY-MM-DD")
    p.add_argument("--no-write", action="store_true", help="파일을 쓰지 않고 표만")
    p.set_defaults(fn=cmd_stats)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except Exception as e:
        print(f"[실패] {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
