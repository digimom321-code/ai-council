# -*- coding: utf-8 -*-
"""회차 5O STEP 2·3·4 — 좌석 성적표 · 편성 가중 · 사용량 인지 편성 · 잡음 폭 값 칸(언어모델 0 · 좌석 호출 0).

■ 좌석 성적표(STEP 2-1) — 기록만 읽는다(run 폴더 · issues.jsonl · resolutions.jsonl · 색인 accept · 좌석 호출 기록 ledger_rows.jsonl ·
  출품회 gallery.json · Engineers 채택 · 회차 채점 파일). 종류(research·decision·engineers·design·legal·kind 없음) × 모드 × 좌석마다
  ①채택률(이견 판정 채택/(채택+기각) · council_resolve 채택 연결) + 결론 언급률(종합 앞부분에 그 좌석 이름) ②검증대장·법제처 FAIL 중 그 좌석을 가리킨 행
  ③채점·익명 상호 평가에서 그 좌석 답이 이긴 비율 ④소요(중앙값)·오류율·한도 걸림 ⑤표본 수. 표본 5 미만 칸 = 「표본 부족」(판단에 안 씀).
■ 편성 가중(STEP 2-2 · 값 칸 r5o.seat_weight 기본 끔): 켜면 종합 지시문의 좌석 답 순서를 성적표 순으로 · 「좌석 성적(참고)」 1줄 — ★좌석을 빼지 않는다.
■ 성적표 갱신(STEP 2-3): council_resolve·accept 가 들어올 때마다 `seat_scores.jsonl` 에 그 run 의 좌석 칸 1줄씩 덧붙임(지난 run 폴더 무수정).
■ 사용량 인지 편성(STEP 3 · 값 칸 r5o.usage — 기본 decision 만 켬): 질의 시작 때 잔량을 1번 읽고(비서 seat_usage.json · pwm 캐시 · 최근 한도 걸림)
  낮은 좌석은 ①노력 낮춤 ②반복·바퀴 줄임 ③같은 회사 다른 길(CLI↔HTTP)로 — 빼지 않는다(Perplexity 항상 포함) · 못 읽는 좌석 = 「모름」·조정 없음.
■ 잡음 폭(STEP 4-1 · 값 칸 r5o.noise.use_rerun): 「차 < 잡음 폭 = 같음」의 잡음 폭 = 채점 잡음(Codex 0.18 · Claude 0.25) — 켜면 재실행 흔들림과 큰 값.
"""
import datetime
import glob
import json
import os
import re
import statistics
import threading

SEATS = ("claude", "codex", "gemini", "pplx")
LABEL = {"claude": "Claude", "codex": "ChatGPT", "gemini": "Gemini", "pplx": "Perplexity"}
LABEL_RE = {"claude": re.compile(r"Claude|클로드", re.I), "codex": re.compile(r"ChatGPT|Codex|GPT", re.I),
            "gemini": re.compile(r"Gemini|제미니", re.I), "pplx": re.compile(r"Perplexity|퍼플렉시티", re.I)}
KINDS = ("research", "decision", "engineers", "design", "legal", "-")
MIN_N = 5
CONCL_RE = re.compile(r"(?m)^#{1,4}\s*(?:\d+\.\s*)?(?:결론|권고|결정)[^\n]*\n(.*?)(?=^#{1,3}\s|\Z)", re.S)
RUN_DIR_RE = re.compile(r"^\d{8}_\d{6}_[0-9a-f]{6,16}$")
LIMIT_RE = re.compile(r"usage limit|limit (?:reached|exceeded)|rate.?limit|weekly limit|hit your (?:usage )?limit|out of (?:extra )?usage"
                      r"|resource.?exhausted|quota exceeded|한도 소진|\b429\b|한도", re.I)

R5O_DEFAULT = {
    "seat_weight": {"enabled": {"default": False}, "min_n": MIN_N,
                    "why": "STEP 2-2 측정 전 기본 끔 — 표본 부족이면 끔 유지(표본 쌓이면 다시)"},
    "usage": {"enabled": {"decision": True, "default": False}, "low_used_pct": 85, "stale_hours": 24,
              "order": ["effort", "rounds", "path"], "seat_usage_file": "",
              "why": "계획 v2 §5 「Decision 사용량 낮으면 낮춤」만 기본 켬 — 그 밖 종류는 측정 뒤"},
    "relay_ledger": {"style": "full", "cap": 8, "why": "6-1 측정 — 꼴 full(5L 그대로) · compact(찾음만) · contra(틀린 출처 한 줄)"},
    "noise": {"codex": 0.18, "claude": 0.25, "use_rerun": True, "rerun": {"codex": 0.44, "claude": 0.19},
              "why": "5I 채점 잡음 폭 · 5O 4-1 재실행 흔들림(같은 설정 M2 재실행 · 두 기준선 · 쌍 4 · 차이 평균) — 큰 값을 쓴다(Codex 0.44 · Claude 0.25)"},
}

_LOCK = threading.Lock()
R5O_FEATURES = ("seat_weight", "usage_aware", "assume_mark")    # 호출자 features(이번 질의만 · 참/거짓)


def _cm():
    import council_modes
    return council_modes


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "on", "yes", "켬", "y")


def r5o_conf(name):
    try:
        blk = ((_cm().load_protocol().get("r5o") or {}).get(name))
    except Exception:
        blk = None
    out = json.loads(json.dumps(R5O_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        for k, v in blk.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = dict(out[k], **v)
            else:
                out[k] = v
    return out


def r5o_on(job, name, kind=None):
    """값 칸 켬 — ①호출자 features ②protocol r5o ③내장 기본 · enabled 가 dict 면 종류(kind)별 · 없으면 default."""
    ov = (job or {}).get("features") or {}
    key = {"seat_weight": "seat_weight", "usage": "usage_aware"}.get(name, name)
    if key in ov:
        return _truthy(ov[key])
    en = r5o_conf(name).get("enabled")
    if isinstance(en, dict):
        k = kind or (job or {}).get("kind") or ""
        return _truthy(en.get(k, en.get("default", False)))
    return _truthy(en)


# ================================================================== 성적표
# ================================================================== 회차 5P(STEP 4) — 시험·회차 측정 run 은 성적표에서 기본 제외
R5P_SCORE_DEFAULT = {"include_test": False,
                     "why": "회차 측정 run(track TEST · 합의부 회차 5x)이 좌석 표본을 부풀린다(5O 실측 — 293 run 중 시험 77) · 「시험 포함」 = 값 칸"}
TEST_TRACK_RE = re.compile(r"^(TEST|5[A-Z])$", re.I)
TEST_WIN_RE = re.compile(r"(합의부\s*회차\s*5[A-Z]|합의부5[A-Z]|·\s*측정|전후 비교)")


def r5p_score_conf():
    out = dict(R5P_SCORE_DEFAULT)
    try:
        blk = ((_cm().load_protocol().get("r5p") or {}).get("scorecard"))
    except Exception:
        blk = None
    if isinstance(blk, dict):
        out.update(blk)
    return out


def is_test_run(meta):
    """시험·회차 측정 run 인가 — caller.track = TEST 또는 합의부 회차 표지(5A~5Z) · 창 칸에 「합의부 회차 5x」·「· 측정」·「전후 비교」."""
    cl = (meta or {}).get("caller") or {}
    if not isinstance(cl, dict):
        return False
    if TEST_TRACK_RE.match(str(cl.get("track") or "").strip()):
        return True
    return bool(TEST_WIN_RE.search(str(cl.get("window") or "")))


def _runs_root(cfg=None):
    try:
        return _cm().runs_root(cfg)
    except Exception:
        return ""


def _jl(p):
    out = []
    try:
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    try:
                        out.append(json.loads(ln))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def _js(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _seats_in(text):
    return [k for k in SEATS if LABEL_RE[k].search(text or "")]


def _cell():
    return dict(runs=0, ok=0, fail=0, limit=0, secs=[], res_adopt=0, res_reject=0, res_hold=0, mention=0, mention_n=0,
                bad_src=0, wins=0, contests=0, accept=0)


def collect(root=None, grade_files=(), include_test=None, stats=None):
    """→ {(kind, mode, seat): 셀} · 기록만 읽음. 회차 5P — include_test(None = 값 칸 r5p.scorecard.include_test · 기본 False)가 거짓이면
       시험·회차 측정 run(is_test_run)을 뺀다 · stats(dict)를 주면 excluded·excluded_ids·included 를 채운다."""
    root = root or _runs_root()
    cells = {}
    if include_test is None:
        include_test = bool(r5p_score_conf().get("include_test"))
    st_ = stats if isinstance(stats, dict) else {}
    st_.update(excluded=0, excluded_ids=[], included=0, include_test=bool(include_test))

    def cell(kind, mode, seat):
        return cells.setdefault((kind, mode, seat), _cell())

    accepts = {}
    for r in _jl(os.path.join(root, "index.jsonl")):
        if r.get("ev") == "accept" and r.get("accept") in ("받아들임", "accept", "adopt"):
            accepts[str(r.get("run_id"))] = True
    runs = {}
    for d in sorted(glob.glob(os.path.join(root, "*"))):
        n = os.path.basename(d)
        if not RUN_DIR_RE.match(n) or not os.path.isdir(d):
            continue
        m = _js(os.path.join(d, "meta.json"))
        if not isinstance(m, dict):
            continue
        if not include_test and is_test_run(m):                # 회차 5P — 시험·회차 측정 run 제외(seat_scores.jsonl 은 그대로)
            st_["excluded"] += 1
            st_["excluded_ids"].append(str(m.get("run_id") or n))
            continue
        st_["included"] += 1
        if m.get("host"):                                     # 회차 5Q(1-2) — 실행 기기 열(옛 run 은 칸 없음 → 세지 않음)
            hh = st_.setdefault("hosts", {})
            hh[str(m["host"])] = hh.get(str(m["host"]), 0) + 1
        kind = str(m.get("kind") or "-")
        kind = kind if kind in KINDS else "-"
        mode = str(m.get("mode") or "-")
        rid = str(m.get("run_id") or n.rsplit("_", 1)[-1])
        runs[rid] = (kind, mode)
        seats = m.get("seats") or {}
        try:
            fin = open(os.path.join(d, "final.md"), encoding="utf-8").read()
        except OSError:
            fin = ""
        mc = CONCL_RE.search(fin)
        concl = mc.group(1)[:2500] if mc else ""
        fin = fin[:4000]
        for k in SEATS:
            if k not in seats:
                continue
            s = seats[k] or {}
            c = cell(kind, mode, k)
            c["runs"] += 1
            st = str(s.get("status") or "")
            if st in ("PASS", "WARN"):
                c["ok"] += 1
            elif st:
                c["fail"] += 1
            if LIMIT_RE.search(" ".join([str(s.get("cause") or ""), " ".join(map(str, s.get("switch") or []))])):
                c["limit"] += 1
            try:
                sec = float(s.get("sec") or 0)
            except (TypeError, ValueError):
                sec = 0
            if sec >= 1:                                     # 재사용(replay) 좌석 답은 소요 0 — 소요에 넣지 않음
                c["secs"].append(sec)
            if concl and st in ("PASS", "WARN"):
                c["mention_n"] += 1
                if LABEL_RE[k].search(concl):
                    c["mention"] += 1
            if accepts.get(rid) and st in ("PASS", "WARN"):
                c["accept"] += 1
        for sw in m.get("seat_switch") or []:
            k = sw.get("seat") if isinstance(sw, dict) else None
            if k in SEATS:
                cell(kind, mode, k)["limit"] += 1
        # 이견 판정 · 검증대장 FAIL
        iss = _jl(os.path.join(d, "issues.jsonl"))
        if iss:
            res = {}
            for r in _jl(os.path.join(d, "resolutions.jsonl")):
                res[r.get("issue")] = r.get("status")
            for i, r in enumerate(iss, 1):
                seat = r.get("seat")
                key = r.get("id") or f"{rid}#{i:04d}"
                if seat in SEATS:
                    stt = res.get(key)
                    c = cell(kind, mode, seat)
                    if stt == "채택":
                        c["res_adopt"] += 1
                    elif stt == "기각":
                        c["res_reject"] += 1
                    elif stt == "보류":
                        c["res_hold"] += 1
                elif r.get("verdict") == "FAIL" and str(seat or "").startswith(("검증대장", "법제처")):
                    pos = (r.get("target") or {}).get("위치") if isinstance(r.get("target"), dict) else ""
                    for k in _seats_in(str(pos or "")):
                        cell(kind, mode, k)["bad_src"] += 1
        # 출품회(Design) · Engineers 채택
        g = _js(os.path.join(d, "work", "gallery.json"))
        if isinstance(g, dict) and g.get("entries"):
            ws = (m.get("design") or {}).get("winner_seat") or ""
            for k in {e.get("seat") for e in g["entries"] if e.get("seat") in SEATS}:
                c = cell(kind, mode, k)
                c["contests"] += 1
                c["wins"] += int(k == ws)
        eng = (m.get("engineers") or {}).get("rows") if isinstance(m.get("engineers"), dict) else None
        if eng:
            mm = re.search(r"채택[^\n]{0,40}?\b([A-H])\b", fin)
            letter = mm.group(1) if mm else ""
            for r in eng:
                k = r.get("seat")
                if k in SEATS:
                    c = cell(kind, mode, k)
                    c["contests"] += 1
                    c["wins"] += int(bool(letter) and r.get("letter") == letter)
    # 회차 채점 파일(좌석 답끼리 비교한 줄만 — 5N Engineers 채택 재현)
    for gf in grade_files or ():
        dd = _js(gf)
        if isinstance(dd, dict) and dd.get("order_5n") and dd.get("run") in runs:
            kind, mode = runs[dd["run"]]
            ad = dd.get("adopted_5n")
            for row in dd["order_5n"]:
                if len(row) > 1 and row[1] in SEATS and row[0] != "-":
                    c = cell(kind, mode, row[1])
                    c["contests"] += 1
                    c["wins"] += int(row[0] == ad)
    return cells


def _rate(a, b):
    return (a / b) if b else None


def rows(cells, by=("kind", "mode")):
    """셀 → 표 행(종류 × 모드 × 좌석 · 또는 종류 × 좌석)."""
    agg = {}
    for (kind, mode, seat), c in cells.items():
        key = (kind, mode if "mode" in by else "*", seat)
        a = agg.setdefault(key, _cell())
        for f, v in c.items():
            if isinstance(v, list):
                a[f] = a[f] + v
            else:
                a[f] += v
    out = []
    for (kind, mode, seat), c in sorted(agg.items()):
        resd = c["res_adopt"] + c["res_reject"]
        out.append(dict(kind=kind, mode=mode, seat=seat, n=c["runs"],
                        adopt=_rate(c["res_adopt"], resd), adopt_n=resd,
                        mention=_rate(c["mention"], c["mention_n"]), mention_n=c["mention_n"],
                        bad_src=c["bad_src"], win=_rate(c["wins"], c["contests"]), win_n=c["contests"],
                        sec=(round(statistics.median(c["secs"]), 1) if c["secs"] else None),
                        err=_rate(c["fail"], c["runs"]), limit=c["limit"], accept=c["accept"]))
    return out


def _pct(v, n):
    if v is None:
        return "—"
    if n < MIN_N:
        return f"표본 부족({n})"
    return f"{round(v * 100)}%({n})"


def report_md(root=None, grade_files=(), by=("kind",), include_test=None, stats=None):
    stats = stats if isinstance(stats, dict) else {}
    cells = collect(root, grade_files, include_test=include_test, stats=stats)
    rs = rows(cells, by=by)
    head = ("| 종류 | " + ("모드 | " if "mode" in by else "") + "좌석 | 표본(run) | ①채택률(판정) | ①결론 언급률 | ②틀린 근거 | ③이긴 비율 | "
            "④소요 중앙값(초) | ④오류율 | ④한도 걸림 | ⑤받아들임 |")
    sep = "|" + "---|" * (head.count("|") - 1)
    lines = [head, sep]
    for r in rs:
        small = r["n"] < MIN_N
        lines.append("| " + " | ".join(
            [r["kind"]] + ([r["mode"]] if "mode" in by else []) +
            [LABEL[r["seat"]], str(r["n"]) + (" ·표본 부족" if small else ""), _pct(r["adopt"], r["adopt_n"]),
             _pct(r["mention"], r["mention_n"]), str(r["bad_src"]), _pct(r["win"], r["win_n"]),
             ("—" if r["sec"] is None else str(r["sec"])), _pct(r["err"], r["n"]), str(r["limit"]), str(r["accept"])]) + " |")
    n_runs = sum(1 for _ in glob.glob(os.path.join(root or _runs_root(), "*", "meta.json")))
    note = (f"\n\n> 표본 {MIN_N} 미만 칸 = 「표본 부족(n)」 — 판단에 쓰지 않는다. 기록만 읽음(좌석 호출 0) · run {n_runs} · "
            f"①채택률 = 그 좌석이 낸 이견 중 판정 「채택」/(채택+기각) · 결론 언급률 = 종합의 「결론·권고·결정」 절에 좌석 이름(절 없는 run 은 세지 않음) · "
            f"②= 검증대장·법제처 FAIL 행이 가리킨 좌석 · ③= 출품회 우승·Engineers 채택·회차 채점 · ⑤= council_resolve accept 받아들임 run 에 PASS 로 참여")
    return "\n".join(lines) + note, rs


def weight_order(kind, seats, root=None, min_n=None):
    """종류별 좌석 순서(가중 켬일 때 종합 지시문 순서) — 표본 부족이면 원 순서 그대로(빼지 않음)."""
    min_n = min_n or int(r5o_conf("seat_weight").get("min_n") or MIN_N)
    cells = collect(root)
    rs = {r["seat"]: r for r in rows(cells, by=("kind",)) if r["kind"] == (kind or "-")}

    def score(k):
        r = rs.get(k)
        if not r or r["n"] < min_n:
            return None
        parts = [v for v, n in ((r["adopt"], r["adopt_n"]), (r["win"], r["win_n"]), (r["mention"], r["mention_n"])) if v is not None and n >= min_n]
        if not parts:
            return None
        return sum(parts) / len(parts) - 0.02 * r["bad_src"] / max(1, r["n"])
    sc = {k: score(k) for k in seats}
    if all(v is None for v in sc.values()):
        return list(seats), sc, "표본 부족 — 순서 그대로(표본 쌓이면 다시)"
    order = sorted(seats, key=lambda k: (-(sc[k] if sc[k] is not None else -1), list(seats).index(k)))
    return order, sc, "성적표 순 — " + " > ".join(f"{LABEL[k]}{'' if sc[k] is None else f'({sc[k]:.2f})'}" for k in order)


def weight_line(job, seats):
    """종합 지시문 머리 1줄(켬일 때만) — 좌석을 빼지 않는다."""
    if not r5o_on(job, "seat_weight"):
        return "", list(seats)
    order, sc, why = weight_order(job.get("kind") or "-", seats)
    if why.startswith("표본 부족"):
        job.setdefault("r5o", {})["seat_weight"] = dict(on=True, applied=False, why=why)
        return "", list(seats)
    job.setdefault("r5o", {})["seat_weight"] = dict(on=True, applied=True, why=why, order=order)
    return f"\n[좌석 성적(참고 — 다수결 아님 · 좌석을 빼지 않음)] {why} — 좌석 답의 무게를 정할 때 참고만 하라.\n", order


def append_resolve(run_dir, rows_, cfg=None):
    """STEP 2-3 — council_resolve/accept 가 들어올 때 그 run 의 좌석 칸 1줄씩 덧붙임(run 폴더 밖 seat_scores.jsonl · 덧붙이기만)."""
    try:
        m = _js(os.path.join(run_dir, "meta.json")) or {}
        iss = {(r.get("id") or ""): r for r in _jl(os.path.join(run_dir, "issues.jsonl"))}
        p = os.path.join(os.path.dirname(_runs_root(cfg) or os.path.dirname(run_dir)), "seat_scores.jsonl")
        at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        out = []
        for r in rows_ or []:
            seat = (iss.get(r.get("issue")) or {}).get("seat") or r.get("seat") or ""
            out.append(dict(schema=1, at=at, run_id=m.get("run_id") or "", kind=m.get("kind") or "-", mode=m.get("mode") or "",
                            seat=seat, issue=r.get("issue") or "", status=r.get("status") or r.get("accept") or "",
                            ev=r.get("ev") or "resolve"))
        with _LOCK, open(p, "a", encoding="utf-8", newline="\n") as fh:
            for x in out:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
        return p, len(out)
    except Exception as e:
        return "", f"{type(e).__name__}: {e}"


# ================================================================== 사용량 인지 편성(STEP 3)
def _seat_usage_path():
    p = str(r5o_conf("usage").get("seat_usage_file") or "").strip() or os.environ.get("MULTIAI_SEAT_USAGE") or ""
    if p:
        return p
    try:
        vd = _cm().A("vault_dir")()
        if vd:
            return os.path.join(vd, "_state", "seat_usage.json")
    except Exception:
        pass
    rr = _runs_root()                                     # <볼트>/_state/council/runs → <볼트>/_state/seat_usage.json
    return os.path.join(os.path.dirname(os.path.dirname(rr)), "seat_usage.json") if rr else ""


def _age_h(at):
    try:
        t = datetime.datetime.fromisoformat(str(at))
        if t.tzinfo is None:
            t = t.astimezone()
        return (datetime.datetime.now().astimezone() - t).total_seconds() / 3600
    except (TypeError, ValueError):
        return None


def read_usage(data=None, pwm=None, recent_limits=None):
    """좌석별 잔량 1번 읽기 → {좌석: dict(state=낮음|보통|모름, used_pct, src, at, why)}.
       data = seat_usage.json(비서) · pwm = 앱 pwm 사용량 캐시 · recent_limits = {좌석: 최근 한도 걸림 시각}. 못 읽으면 「모름」."""
    conf = r5o_conf("usage")
    low = float(conf.get("low_used_pct") or 85)
    stale = float(conf.get("stale_hours") or 24)
    if data is None:
        p = _seat_usage_path()
        data = _js(p) if p else None
    groups = {}
    for s in (data or {}).get("seats") or []:
        groups[str(s.get("agent") or "")] = groups.get(str(s.get("agent") or "")) or []
        groups[str(s.get("agent") or "")].append(s)
    out = {}
    for k, agent in (("claude", "claude"), ("codex", "codex"), ("gemini", "agy")):
        best = None
        for s in groups.get(agent) or []:
            u = (s.get("usage") or {}).get("seven_day")
            if isinstance(u, dict) and u.get("pct") is not None:
                age = _age_h(u.get("at"))
                if age is None or age > stale:
                    continue
                if best is None or float(u["pct"]) < best[0]:      # 계정이 둘이면 남은 쪽(덜 쓴 쪽) 기준 — 좌석 자동 전환이 그쪽으로 간다
                    best = (float(u["pct"]), u.get("src") or "", u.get("at") or "", s.get("seat_id"))
        if best is None:
            out[k] = dict(state="모름", why="잔량 기록 없음 또는 낡음(>" + str(int(stale)) + "시간)")
        else:
            out[k] = dict(state="낮음" if best[0] >= low else "보통", used_pct=best[0], src=best[1], at=best[2], acct=best[3],
                          why=f"주간 {best[0]:.0f}% 씀")
    if isinstance(pwm, dict) and pwm.get("pro") is not None:
        pro = int(pwm.get("pro") or 0)
        out["pplx"] = dict(state="낮음" if pro <= 5 else "보통", left=pro, src="pwm usage", why=f"Pro 질의 남음 {pro}")
    else:
        out["pplx"] = dict(state="모름", why="pwm 사용량 캐시 없음(질의 시작 때 새로 부르지 않음)")
    for k, at in (recent_limits or {}).items():
        if k in out and at:
            out[k] = dict(out[k], state="낮음", why=(out[k].get("why") or "") + f" · 최근 한도 걸림 {at}")
    return out


def recent_limit_hits(ledger_rows_path, hours=6):
    """좌석 호출 기록에서 최근 n시간 한도 걸림 — 좌석 → 마지막 시각(못 읽으면 빈 dict)."""
    out = {}
    for r in _jl(ledger_rows_path)[-400:]:
        if r.get("ok") is False and LIMIT_RE.search(str(r.get("label") or "") + str(r.get("cause") or "")):
            a = _age_h(r.get("at"))
            if a is not None and a <= hours:
                out[r.get("seat")] = str(r.get("at"))[:16]
    return out


EFFORT_DOWN = {"max": "xhigh", "xhigh": "high", "high": "medium", "medium": "low"}
PATH_SWITCH = {"gemini": ("backend", "agy", "api")}      # 같은 회사 다른 길 — Gemini agy(CLI) ↔ API(키 있을 때만)


def usage_adjust(job, usage, seats, cfg=None, env=None):
    """잔량 낮은 좌석 조정 — 순서 ①노력 낮춤 ②반복·바퀴 줄임 ③같은 회사 다른 길. 좌석을 빼지 않는다.
       → (조정 목록, 머리 1줄). cfg = 좌석별 설정 dict(이 질의 사본 — 고쳐 돌려준다)."""
    env = os.environ if env is None else env
    adj = []
    cfg = cfg if cfg is not None else {}
    for k in seats:
        u = usage.get(k) or {}
        if u.get("state") != "낮음":
            continue
        c = cfg.setdefault(k, {})
        done = ""
        e = str(c.get("effort") or "").lower()
        if e in EFFORT_DOWN:
            c["effort"] = EFFORT_DOWN[e]
            done = f"노력 {e}→{c['effort']}"
        elif k == "pplx" and (c.get("research") or "") == "on":
            c["research"] = "off"
            done = "심층 조사 끔"
        if not done:
            lg = job.get("_legal") or {}
            if lg.get("repeats", 0) > 1:
                lg["repeats"] = lg["repeats"] - 1
                done = f"모의재판 반복 {lg['repeats'] + 1}→{lg['repeats']}"
            elif int(job.get("rounds_cap") or 0) > 1:
                job["rounds_cap"] = int(job["rounds_cap"]) - 1
                done = f"토의 바퀴 상한 {job['rounds_cap'] + 1}→{job['rounds_cap']}"
        if not done and k in PATH_SWITCH:
            f, a, b = PATH_SWITCH[k]
            if (c.get(f) or a) == a and (env.get("GEMINI_API_KEY") or env.get("GOOGLE_API_KEY")):
                c[f] = b
                done = f"길 {a}→{b}"
        if not done:
            done = "낮출 것 없음(이미 가장 낮음 — 그대로 부름)"
        adj.append(dict(seat=k, what=done, why=u.get("why") or ""))
    line = ""
    if adj:
        line = "사용량 때문에 낮춤: " + " · ".join(f"{LABEL.get(a['seat'], a['seat'])} {a['what']}" for a in adj)
    return adj, line


# ================================================================== 잡음 폭(STEP 4-1)
def noise_width(grader, conf=None):
    c = conf or r5o_conf("noise")
    base = float(c.get(grader) or 0.25)
    if _truthy(c.get("use_rerun")):
        rr = c.get("rerun") or {}
        try:
            return max(base, float(rr.get(grader) or 0))
        except (TypeError, ValueError):
            return base
    return base


def same_or_diff(a, b, grader, conf=None):
    w = noise_width(grader, conf)
    d = round(float(a) - float(b), 3)
    return ("같음" if abs(d) < w else ("앞섬" if d > 0 else "뒤짐")), d, w


# ================================================================== 산출(화면 · 명령줄 · 파일 1개)
def excluded_line(stats):
    """회차 5P — 표 머리 1줄."""
    if (stats or {}).get("include_test"):
        return "시험 포함 — 시험·회차 측정 run 도 셈(값 칸 「시험 포함」 켬)"
    return f"뺀 run {int((stats or {}).get('excluded') or 0)}건 — 시험·회차 측정 run(track TEST · 합의부 회차 5x) · 넣으려면 「시험 포함」(?test=1 · 값 칸 r5p.scorecard.include_test)"


def scorecard(write=True, by=("kind",), grade_files=None, cfg=None, include_test=None):
    """성적표 md·행 → 파일 1개 `<볼트>/_state/council/seat_scorecard.md`(run 폴더 밖 · 원자 쓰기). 좌석 호출 0.
       회차 5P — 시험·회차 측정 run 기본 제외(include_test · 값 칸) · 머리 「뺀 run n건」 1줄."""
    root = _runs_root(cfg)
    if grade_files is None:
        here = os.path.dirname(os.path.abspath(__file__))
        grade_files = sorted(glob.glob(os.path.join(here, "_state", "r5n_eng_grade_replay.json")))
    stats = {}
    md, rs = report_md(root, grade_files=grade_files, by=by, include_test=include_test, stats=stats)
    md2, _ = report_md(root, grade_files=grade_files, by=("kind", "mode"), include_test=include_test)
    at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    full = (f"# 좌석 성적표 — {at}\n\n> {excluded_line(stats)}\n\n> 기록만 읽음 · 좌석 호출 0 · 다수결·좌석 빼기에 쓰지 않는다(가중·순서·노력 참고만)\n\n"
            f"## 종류별\n\n{md}\n\n## 종류 × 모드\n\n{md2}\n")
    if stats.get("hosts"):                                   # 회차 5Q — 실행 기기별 run 수(칸 있는 run 만)
        full += "\n## 실행 기기\n\n| 실행 기기 | run |\n|---|---|\n" + "".join(f"| {h} | {n} |\n" for h, n in sorted(stats["hosts"].items()))
    path = ""
    if write and root:
        path = os.path.join(os.path.dirname(root), "seat_scorecard.md")
        _cm().write_atomic(path, full)
    return dict(md=full, rows=rs, path=path, at=at, min_n=MIN_N, excluded=stats.get("excluded", 0),
                excluded_line=excluded_line(stats), include_test=bool(stats.get("include_test")), hosts=stats.get("hosts") or {})


def scorecard_html(sc):
    import html as _h
    head = ("<tr><th>종류</th><th>좌석</th><th>표본</th><th>①채택률</th><th>①결론 언급</th><th>②틀린 근거</th><th>③이긴 비율</th>"
            "<th>④소요 중앙값</th><th>④오류율</th><th>④한도</th><th>⑤받아들임</th></tr>")
    body = []
    for r in sc["rows"]:
        small = r["n"] < MIN_N
        tds = [r["kind"], LABEL[r["seat"]], f"{r['n']}" + (" · 표본 부족" if small else ""), _pct(r["adopt"], r["adopt_n"]),
               _pct(r["mention"], r["mention_n"]), str(r["bad_src"]), _pct(r["win"], r["win_n"]),
               "—" if r["sec"] is None else f"{r['sec']}초", _pct(r["err"], r["n"]), str(r["limit"]), str(r["accept"])]
        body.append("<tr" + (' class="small"' if small else "") + ">" + "".join(f"<td>{_h.escape(x)}</td>" for x in tds) + "</tr>")
    return ("<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>좌석 성적표</title><style>body{font:14px/1.5 system-ui,sans-serif;margin:12px;color:#222}"
            "table{border-collapse:collapse;width:100%;overflow-x:auto;display:block}td,th{border:1px solid #ccc;padding:4px 6px;white-space:nowrap}"
            "th{background:#f2f2f2}tr.small td{color:#999}.note{color:#555;font-size:13px}</style>"
            f"<h2>좌석 성적표</h2><p class=note><b>{_h.escape(sc.get('excluded_line') or '')}</b></p><p class=note>{_h.escape(sc['at'])} · 기록만 읽음(좌석 호출 0) · 표본 {MIN_N} 미만 칸 = 「표본 부족」(회색 · 판단에 안 씀) · "
            "다수결·좌석 빼기에 쓰지 않는다 — 가중·순서·노력 참고만"
            + (f" · 파일 {_h.escape(os.path.basename(sc['path']))}" if sc.get("path") else "") + "</p>"
            f"<table>{head}{''.join(body)}</table>"
            + (("<p class=note>실행 기기: " + " · ".join(f"{_h.escape(h)} {n}" for h, n in sorted(sc["hosts"].items())) + "</p>") if sc.get("hosts") else "")
            + "</html>")
