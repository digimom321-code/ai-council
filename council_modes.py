# -*- coding: utf-8 -*-
"""council_modes.py — AI 합의부 회차 5B: 규약(protocol.yaml) · run 폴더 · issues.jsonl · M3 교차 검수 · M9 사실 검수 ·
쉬운 질문 자동 생략 · 모델 목록 정리(계열별 최신) · 모델 원장 행.

multi_ai_app.py 가 import 하고 bind(globals()) 로 앱 함수(엔진 호출·사건번호 조회·OC)를 넘긴다. 앱 함수는 호출 때마다
그 dict 에서 꺼내 쓴다(시험이 모듈 속성을 바꿔 끼우면 그대로 따른다). 이 모듈은 검수 대상 파일을 읽기만 한다 — 쓰는 곳은 run 폴더뿐.
"""
import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
G = {}                                   # 앱 globals — bind() 가 채운다


def bind(g):
    G["_g"] = g


def A(name):
    """앱 함수·값을 호출 시점에 꺼낸다(시험의 monkeypatch 반영)."""
    return G["_g"][name]


# ================================================================== 규약 파일
PROTOCOL_PATH = os.path.join(HERE, "protocol.yaml")
_PROTO = {"mtime": None, "data": None, "path": None, "src": ""}


def _S():
    """기기별 설정(settings.json) — multiai_settings 모듈(같은 폴더)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import multiai_settings
    return multiai_settings
DEFAULT_PROTOCOL = {
    "schema_version": 1,
    "companies": {"claude": "anthropic", "codex": "openai", "gemini": "google", "pplx": "perplexity"},
    "seat_order": {"anthropic": ["codex", "gemini"], "openai": ["claude", "gemini"], "google": ["claude", "codex"],
                   "perplexity": ["codex", "gemini"], "unknown": ["codex", "gemini"]},
    "limits": {"seat_calls": 20, "items": 300},
    "report": {"auto_skip": True},
    "modes": {k: {"name": n, "seats": s, "run": r, "rounds_max": 0, "role": ""} for k, n, s, r in (
        ("M1", "빠른 질의", "all", "native"), ("M2", "종합 보고", "all", "native"),
        ("M3", "교차 검수", "exclude_author_2", "native"), ("M4", "근거 사냥", "all", "m2_with_role"),
        ("M5", "공백 반증", "all", "m2_with_role"), ("M6", "역어 합의", "all", "m2_with_role"),
        ("M7", "자문", "exclude_author_2", "m2_with_role"), ("M8", "심사자 모의", "all", "m2_with_role"),
        ("M9", "사실 검수", "exclude_author_2", "native"))},
}
MODES = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9")


def _scalar(v):
    v = v.strip()
    if v == "":
        return ""
    if (v[0] == v[-1]) and v[0] in "\"'" and len(v) >= 2:
        return v[1:-1]
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in inner.split(",")] if inner else []
    low = v.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def mini_yaml(text):
    """PyYAML 이 없는 기기용 — protocol.yaml 이 쓰는 부분집합만(주석 · 들여쓰기 맵 · [a, b] 목록 · 「|」 블록 문자열)."""
    lines = text.splitlines()
    root, stack = {}, [(-1, None)]       # (들여쓰기, 담을 dict)
    stack[0] = (-1, root)
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        s = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not s.strip():
            continue
        ind = len(s) - len(s.lstrip())
        key, _, val = s.strip().partition(":")
        while stack and stack[-1][0] >= ind:
            stack.pop()
        cur = stack[-1][1]
        val = val.strip()
        if val == "|":
            block, bind_ = [], None
            while i < len(lines):
                nxt = lines[i]
                if nxt.strip() == "":
                    block.append("")
                    i += 1
                    continue
                nind = len(nxt) - len(nxt.lstrip())
                if nind <= ind:
                    break
                bind_ = nind if bind_ is None else bind_
                block.append(nxt[bind_:])
                i += 1
            while block and block[-1] == "":
                block.pop()
            cur[key.strip()] = "\n".join(block) + "\n"
        elif val == "":
            d = {}
            cur[key.strip()] = d
            stack.append((ind, d))
        else:
            cur[key.strip()] = _scalar(val)
    return root


_PROTO_OV = {"key": None, "data": None}


def load_protocol(path=None):
    """protocol.yaml → dict, 그 위에 settings.json 의 protocol 덮어쓰기(이 기기만 · 기본 규약 파일일 때만)."""
    d = _load_protocol_file(path)
    if path and os.path.normcase(os.path.abspath(path)) != os.path.normcase(PROTOCOL_PATH):
        return d
    try:
        S = _S()
        ov = S.protocol_overrides()
        key = (id(d), S.mtime())
    except Exception:
        return d
    if not ov:
        return d
    if _PROTO_OV["key"] != key or _PROTO_OV["data"] is None:
        m = S.deep_merge(d, ov)
        m["_src"] = f"{d.get('_src', '')} + settings.json"
        _PROTO_OV.update(key=key, data=m)
    return _PROTO_OV["data"]


def _load_protocol_file(path=None):
    """protocol.yaml → dict. 수정 시각이 같으면 다시 읽지 않는다. 없거나 깨지면 내장 기본값(사유 src 에)."""
    p = path or PROTOCOL_PATH
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return dict(DEFAULT_PROTOCOL, _src="내장 기본값(protocol.yaml 없음)")
    if _PROTO["path"] == p and _PROTO["mtime"] == mt and _PROTO["data"] is not None:
        return _PROTO["data"]
    try:
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        try:
            import yaml                 # noqa — 있으면 정식 파서
            d = yaml.safe_load(text)
            src = "protocol.yaml(PyYAML)"
        except ImportError:
            d = mini_yaml(text)
            src = "protocol.yaml(내장 파서)"
        if not isinstance(d, dict) or not isinstance(d.get("modes"), dict):
            raise ValueError("modes 없음")
    except Exception as e:
        return dict(DEFAULT_PROTOCOL, _src=f"내장 기본값(protocol.yaml 읽기 실패 {type(e).__name__})")
    d["_src"] = src
    _PROTO.update(path=p, mtime=mt, data=d)
    return d


def mode_def(mode, proto=None):
    proto = proto or load_protocol()
    return dict((proto.get("modes") or {}).get(mode) or DEFAULT_PROTOCOL["modes"].get(mode) or {})


def company_of(engine, proto=None):
    proto = proto or load_protocol()
    return ((proto.get("companies") or {}).get(engine) or "unknown")


def seats_for(mode, author_company="", engines=None, proto=None):
    """좌석 규칙 → 엔진 목록. exclude_author_2 = 작성 회사 좌석을 빼고 seat_order 의 2좌석(모르면 unknown 줄)."""
    proto = proto or load_protocol()
    md = mode_def(mode, proto)
    rule = md.get("seats") or "all"
    if rule == "all":
        return [e for e in (engines or []) if e]
    ac = (author_company or "").strip().lower() or "unknown"
    order = list((proto.get("seat_order") or {}).get(ac) or (proto.get("seat_order") or {}).get("unknown")
                 or ["codex", "gemini"])
    comp = proto.get("companies") or {}
    order = [e for e in order if comp.get(e, "") != ac]
    if engines:                                         # 호출자가 좌석을 골랐으면 그중에서 작성 회사만 뺀다
        order = [e for e in engines if comp.get(e, "") != ac] or order
    return order[:2]


# ================================================================== run 폴더
def runs_root(cfg=None):
    """<볼트>/_state/council/runs (볼트 없는 기기 = 앱 폴더 _runs)."""
    v = A("vault_dir")(cfg)
    if v and os.path.isdir(v):
        return os.path.join(v, "_state", "council", "runs")
    return os.path.join(HERE, "_runs")


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def run_start(job):
    """질의 시작 — run 폴더를 만들고 question.md 를 남긴다. 실패해도 질의는 계속(사유는 job['run_err'])."""
    try:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        job.setdefault("stamp_run", stamp)
        d = os.path.join(runs_root(job.get("cfg")), f"{stamp}_{job['id']}")
        q = [f"# 질문 — {job.get('mode', '')} {mode_def(job.get('mode', 'M1')).get('name', '')}", "",
             job.get("question") or "", ""]
        if job.get("files") or job.get("folder"):
            q += ["## 입력(읽기만)", ""] + [f"- {p}" for p in job.get("files") or []]
            if job.get("folder"):
                q.append(f"- 폴더: {job['folder']}")
            q.append("")
        if job.get("caller"):
            q += ["## 호출자", "", "```json", json.dumps(job["caller"], ensure_ascii=False), "```", ""]
        write_atomic(os.path.join(d, "question.md"), "\n".join(q))
        job["run_dir"] = d
    except Exception as e:                  # 덤 — 질의를 깨지 않는다
        job["run_err"] = f"run 폴더 실패({type(e).__name__}: {e})"
    index_start(job)


V5 = {"done": "PASS", "partial": "WARN", "stopped": "PENDING", "error": "FAIL", "running": "PENDING"}


def _seat_label(k):
    try:
        return A("ENGINE_DEFS")[k]["label"]
    except Exception:
        return k


def ledger_rows(job):
    """좌석 호출 1회 = 1행(STEP 7). 원장 명령이 외부 행을 받지 않아 run 폴더 meta.json 과 council/ledger_rows.jsonl 에 남긴다."""
    rows = []
    at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    mode = job.get("mode", "")
    for c in job.get("seat_calls") or []:            # M3·M9 — 호출마다 기록돼 있다
        rows.append(dict(c, run_id=job["id"], mode=mode, cost_kind="구독"))
    if not job.get("seat_calls"):
        for k in job.get("engines") or []:
            r = (job.get("results") or {}).get(k) or {}
            m = r.get("meta") or {}
            mc = r.get("model_check") or {}
            rows.append(dict(at=at, run_id=job["id"], mode=mode, seat=k, model=m.get("model") or "",
                             designated=mc.get("designated", ""), actual=mc.get("actual", ""), match=mc.get("match", ""),
                             effort=((job.get("cfg") or {}).get(k) or {}).get("effort", ""),
                             sec=r.get("sec", 0), ok=r.get("status") == "done", review_phase="answer",
                             cost_kind="구독", **({"replayed": True} if m.get("replayed") else {})))     # 회차 5E — 시험 경로 재사용(호출 0)
        for ph, mk, st in (("verify", "verify_meta", "verify_status"), ("report", "report_meta", "report_status"),
                           ("review", "review_meta", "review_status")):
            m = job.get(mk)
            if m:
                sec = next((s.get("sec", 0) for s in job.get("stages") or []
                            if s["name"].startswith({"verify": "③", "report": "④", "review": "⑤"}[ph])), 0)
                seat = "claude" if ph != "review" else next(
                    (k for k, v in A("ENGINE_DEFS").items() if v["label"] == job.get("review_by")), "")
                rows.append(dict(at=at, run_id=job["id"], mode=mode, seat=seat, model=m.get("model") or "",
                                 effort=(((job.get("cfg") or {}).get("report") or {}).get("effort", "")
                                         if ph == "report" else ""),
                                 sec=round(sec, 1), ok=job.get(st) == "done", review_phase=ph, cost_kind="구독",
                                 **({"replayed": True} if m.get("replayed") else {})))
    for c in job.get("rebut_calls") or []:          # 회차 5D — 교차 반박 1바퀴(review_phase=rebut)
        if not c.get("pending"):
            rows.append(dict(c, run_id=job["id"], mode=mode, cost_kind="구독"))
    ms = job.get("m3_synth")
    if ms:                                          # 회차 5G — M3 심화 검수 종합(Claude 1회)
        rows.append(dict(at=at, run_id=job["id"], mode=mode, seat="claude", model=ms.get("model") or "", effort=ms.get("effort") or "",
                         sec=ms.get("sec", 0), ok=bool(ms.get("ok")), review_phase="report", label="M3 검수 종합", cost_kind="구독"))
    return rows


def run_finish(job):
    """질의 끝 — meta.json · seat_<엔진>.md · issues.jsonl · final.md · items.md 를 run 폴더에. 원장 행 덧붙이기."""
    d = job.get("run_dir")
    if not d:
        return ""
    notes = []
    try:
        mcs = seat_checks(job)
        for k in job.get("engines") or []:
            r = (job.get("results") or {}).get(k) or {}
            badge = r.get("badge") or (job.get("settings") or {}).get(k, "")
            mc = mcs.get(k) or {}
            head = (f"> 지정 {mc.get('designated') or '없음(기본)'} · 주 모델 {mc.get('actual', '모름')}"
                    + (f" · 보조 {', '.join(mc['aux'])}" if mc.get("aux") else "") + f" · {mc.get('match', '모름')}\n"
                    + (f"> **{mc['line']}** — 좌석 판정 WARN(답은 종합에 넣음 · 사용자 결정 D-A ⓑ)\n" if mc.get("line") else "")
                    + ("> Perplexity 자동 추가 — 호출자가 뺌(사용자 결정 · 서버가 넣음)\n" if k == "pplx" and job.get("pplx_auto") else "")
                    + "".join(f"> **{x['line']}**\n" for x in job.get("seat_switch") or [] if x.get("seat") == k)
                    + (f"> **⚠ {((r.get('meta') or {}).get('partial_input') or {}).get('line')}**\n"
                       if ((r.get("meta") or {}).get("partial_input") or {}).get("line") else "")
                    + "".join(f"> **⚠ 첨부 부분 전달 — {x['name']} {x['sent']:,}/{x['orig']:,}자**\n"      # 회차 5J
                              for x in attach_partial(job) if x["seat"] == k))
            write_atomic(os.path.join(d, f"seat_{k}.md"),
                         f"# {_seat_label(k)} — {seat_verdict(r, mc)} · {r.get('sec', 0)}초\n\n"
                         f"`{badge}`\n\n{head}\n{r.get('output') or ''}\n")
        if job.get("verify_output"):
            write_atomic(os.path.join(d, "verify.md"), "# 검증대장\n\n" + job["verify_output"] + "\n")
        issues = r5k_issues(job)                        # 회차 5K — 종류 칸(seat_dispute·verify_row) · 한 번만 만든다
        if issues:
            write_atomic(os.path.join(d, "issues.jsonl"),
                         "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in issues))
        fin = job.get("final_md")
        if not fin and job.get("report_output"):
            fin = f"# 최종보고서 — {job.get('mode', '')}\n\n## 질문\n\n{job.get('question', '')}\n\n{job['report_output']}\n"
        if fin and "date_check" not in (job.get("r5p") or {}):
            try:                                        # 회차 5P(STEP 3) — 종합 글의 날짜 간격 검사(켬일 때만 · kind 없음 = 끔)
                import council_dates as _CD
                _CD.check(job, fin)
            except Exception:
                pass
        if fin:
            warn = result_head_lines(job, mcs)
            if warn:                                    # 회차 5B-1 — 종합보고서 머리에 지정≠실제 좌석
                parts = fin.split("\n", 1)
                fin = parts[0] + "\n\n" + "\n".join(f"> **{w}**" for w in warn) + "\n" + (parts[1] if len(parts) > 1 else "")
            write_atomic(os.path.join(d, "final.md"), fin)
        if job.get("items_md"):
            write_atomic(os.path.join(d, "items.md"), job["items_md"])
        rows = ledger_rows(job) + debate_ledger_rows(job)        # 회차 5F — 토의 바퀴·사회자 행
        res = {}
        for k in job.get("engines") or []:
            r = (job.get("results") or {}).get(k) or {}
            mc = mcs.get(k) or {}
            res[k] = dict(status=seat_verdict(r, mc), model=((r.get("meta") or {}).get("model") or ""),
                          sec=r.get("sec", 0), designated=mc.get("designated", ""), actual=mc.get("actual", ""),
                          aux=mc.get("aux", []), match=mc.get("match", ""), cause=mc.get("cause", ""),
                          mismatch=mc.get("line", ""), usage=((r.get("meta") or {}).get("usage") or {}),
                          input_mode=((r.get("meta") or {}).get("input_mode") or ""),
                          cfg=(job.get("seat_cfg_src") or {}).get(k) or {},
                          partial_input=((r.get("meta") or {}).get("partial_input") or {}),
                          account=((r.get("meta") or {}).get("account") or ""),
                          switch=[x["line"] for x in job.get("seat_switch") or [] if x.get("seat") == k])
        vals = [v["status"] for v in res.values()]
        overall = ("FAIL" if vals and all(v == "FAIL" for v in vals) else
                   "WARN" if any(v in ("FAIL", "WARN") for v in vals) else
                   "PENDING" if any(v == "PENDING" for v in vals) else "PASS")
        meta = dict(schema=1, run_id=job["id"], mode=job.get("mode"), mode_name=mode_def(job.get("mode", "M1")).get("name"),
                    caller=job.get("caller") or {}, author_company=job.get("author_company") or "",
                    seats=res, verdict=overall, started=job.get("stamp_run"),
                    ended=datetime.datetime.now().strftime("%Y%m%d_%H%M%S"),
                    end_state="outputs_ready" if fin or job.get("items_md") or issues else "process_exited",
                    files=job.get("files") or [], folder=job.get("folder") or "",
                    limits=job.get("limits") or {}, limit_hit=job.get("limit_hit") or [],
                    auto_skipped=bool(job.get("auto_skipped")), protocol=load_protocol().get("_src", ""),
                    post_5c=bool(job.get("post_5c")), stages=job.get("stages") or [],
                    issues_n=len(issues), items_n=job.get("items_n", 0), ledger_rows=rows,
                    ledger_note="모델 원장(model_ledger.py)이 외부 행을 받지 않음 — 이 meta 와 council/ledger_rows.jsonl 에만(PENDING · 개선 창 요청서)",
                    answers_file=job.get("file") or "", answers_stamp=job.get("stamp") or "",
                    via=job.get("via") or "", pplx_auto=bool(job.get("pplx_auto")),
                    excluded=job.get("excluded") or [], seat_cfg=job.get("seat_cfg") or {},
                    mismatch=mismatch_lines(job, mcs),
                    ws_write=bool(job.get("ws_write")), seat_switch=job.get("seat_switch") or [],
                    pplx_partial=((((job.get("results") or {}).get("pplx") or {}).get("meta") or {}).get("partial_input") or {}))
        meta["host"] = run_host()                      # 회차 5Q(1-2) — 실행 기기(여러 기기가 같은 Drive run 폴더에 쓴다)
        meta.update(r5d_meta(job))
        meta.update(r5f_meta(job))
        if job.get("_r5q"):                            # 회차 5Q — 도구형 길(배치·작업자·레시피)을 탔을 때만 칸
            meta["r5q"] = json.loads(json.dumps(job["_r5q"], ensure_ascii=False, default=str))
        meta.update(r5j_meta(job))                     # 회차 5J — 첨부 좌석별 전달(orig·sent·mode) · 부분 전달 · 품질 우선 기본값
        meta.update(r5g_meta(job)); meta.update(r5h_meta(job)); meta.update(r5i_meta(job)); meta.update(r5k_meta(job)); meta.update(r5l_meta(job)); meta.update(_r5m_meta(job)); meta.update(_r5o_meta(job)); meta.update(_r5p_meta(job)); meta.update(_r5s_meta(job))   # 회차 5S(전문가 팩·반영·출처 등급 — 한 일이 없으면 빈 dict) · 회차 5M(engineers·design·릴레이 미룸 — 그 밖 빈 dict) · 회차 5H — 표적 토의·선택지·상한 전 닫음·종합 노력·보충 길이·M3 이유 칸                      # 회차 5G — 결론 칸 수렴(합의·갈림 확정) · 쟁점 id 바꿈 · 미확인 값 단정 · M3 검수 종합 · 가볍게 적용 규칙                      # 회차 5F — 수준 · 토의 바퀴·수렴 · 검증대장(가볍게) · 늦은 좌석 합류 · 첨부 대조 · 시각                      # 회차 5D — 켜진 기능 · 반박 · 늦은 좌석 · 근거 대조표 · 첨부 캐시 · 종합 모델·노력
        if job.get("post_5c"):
            meta["note"] = "M4~M8 — M2 경로에 역할 지시문을 넣어 돌림 · 전용 후처리 5C"
        write_atomic(os.path.join(d, "meta.json"), json.dumps(meta, ensure_ascii=False, indent=1))
        try:
            lp = os.path.join(os.path.dirname(os.path.normpath(d)), os.pardir, "ledger_rows.jsonl")
            lp = os.path.normpath(lp)
            with open(lp, "a", encoding="utf-8", newline="\n") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        except Exception as e:
            notes.append(f"원장 행 실패({type(e).__name__})")
        job["_r5k_fin"] = r5k_finalize(job, d)          # 회차 5K — 작업 파일 복사 · final.md 결과 머리(meta.json 뒤 · 기계 조립)
        if job["_r5k_fin"].get("head_err"):
            notes.append("결과 머리 실패(" + job["_r5k_fin"]["head_err"][:80] + ")")
        job["run_note"] = "run 폴더 " + d + ("" if not notes else " · " + " · ".join(notes))
        index_end(job, meta)
    except Exception as e:
        job["run_note"] = f"run 폴더 기록 실패({type(e).__name__}: {e})"
    return job.get("run_note", "")


# ================================================================== 회차 5B-1 — 좌석 판정 · 지정≠실제 · 색인(지난 기록)
def seat_checks(job):
    """좌석마다 지정 · 실제 · 일치(앱 seat_model_check) — 카드에 이미 있으면 그것을 쓴다."""
    out = {}
    for k in job.get("engines") or []:
        r = (job.get("results") or {}).get(k) or {}
        mc = r.get("model_check")
        if not mc:
            try:
                mc = A("seat_model_check")(k, (job.get("cfg") or {}).get(k) or {}, r.get("meta") or {}, r.get("status", ""))
            except Exception:
                mc = {}
        out[k] = mc or {}
    return out


def seat_verdict(r, mc):
    """좌석 5값 — 지정 모델 미사용(불일치)이면 성공이라도 WARN(사용자 결정 D-A ⓑ · FAIL 로 바꾸지 않는다)."""
    v = V5.get((r or {}).get("status"), "PENDING")
    if v == "PASS" and (mc or {}).get("match") == "불일치":
        return "WARN"
    return v


def mismatch_lines(job, mcs=None):
    mcs = mcs if mcs is not None else seat_checks(job)
    return [f"{_seat_label(k)} — {mc['line'].lstrip('⚠ ').strip()}" for k, mc in mcs.items() if (mc or {}).get("line")]


def result_head_lines(job, mcs=None):
    """결과 머리 줄 — (회차 5J) 첨부 부분 전달(맨 앞) · 지정≠실제 좌석(WARN) · Perplexity 자동 추가 · 호출자가 뺀 좌석(이유 없으면 「이유 없음」)."""
    ap = attach_partial_line(job)
    L = ([ap] if ap else []) + ["⚠ " + x for x in mismatch_lines(job, mcs)]
    L += [x.get("line", "") for x in job.get("seat_switch") or []]          # 회차 5C — 좌석 전환
    pp = ((((job.get("results") or {}).get("pplx") or {}).get("meta") or {}).get("partial_input") or {})
    if pp.get("line"):
        L.append("⚠ " + pp["line"])                                          # 회차 5C — Perplexity 부분 입력
    if job.get("pplx_auto"):
        L.append("Perplexity 자동 추가 — 호출자가 뺌(사용자 결정 · 서버가 넣음)")
    for x in job.get("excluded") or []:
        if x.get("by") == "호출자":
            L.append(f"{_seat_label(x.get('seat', ''))} 제외 — {x.get('why') or '이유 없음'}")
    L += [x.get("line", "") for x in job.get("late") or []]                 # 회차 5D — ⏱ 늦어 제외
    _dl = (((job.get("r5p") or {}).get("date_check") or {}).get("line") or "")
    if _dl:
        L.append(_dl)                                                        # 회차 5P(STEP 3) — 날짜 간격이 날짜 표와 다름(켬·어긋남 있을 때만)
    if str(job.get("mode") or "") == "M1":                                   # 회차 5S — M1 은 결과 머리(경고 구획)가 없어 5S 경고(그림 첨부를 못 받은 좌석)를 여기 싣는다
        L += list((job.get("_r5s") or {}).get("warns") or [])
    return L


_INDEX_LOCK = __import__("threading").Lock()


def index_path(cfg=None):
    """<볼트>/_state/council/runs/index.jsonl (볼트 없는 기기 = 앱 _runs/index.jsonl)."""
    return os.path.join(runs_root(cfg), "index.jsonl")


def run_host():
    """회차 5Q(1-2) — 실행 기기 이름(MULTIAI_MACHINE 으로 덮어씀 · 시험용 — MULTIAI_HOST 는 MCP 접속 주소라 쓰지 않음)."""
    return (os.environ.get("MULTIAI_MACHINE") or _S().get("machine", "") or os.environ.get("COMPUTERNAME")
            or __import__("socket").gethostname() or "?").upper()


def _index_shard_on():
    """회차 5Q(1-2) — 값 칸 r5q.index_shard: 켜면 기기별 조각 index.<기기>.jsonl 에 쓴다(여러 기기가 같은 Drive 파일에 덧붙이지 않게).
       읽기는 켜든 끄든 index.jsonl + 조각을 합친다."""
    try:
        return bool(((load_protocol().get("r5q") or {}).get("index_shard") or {}).get("enabled", {}).get("default", False))
    except Exception:
        return False


def index_files(cfg=None):
    p = index_path(cfg)
    d = os.path.dirname(p)
    try:
        sh = sorted(os.path.join(d, f) for f in os.listdir(d) if f.startswith("index.") and f.endswith(".jsonl") and f != "index.jsonl")
    except OSError:
        sh = []
    return [p] + sh


def _index_append(row, cfg=None):
    try:
        p = index_path(cfg)
        if _index_shard_on():
            p = os.path.join(os.path.dirname(p), f"index.{re.sub(r'[^A-Za-z0-9_-]', '_', run_host())}.jsonl")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with _INDEX_LOCK, open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def _first_line(q, n=80):
    for ln in (q or "").splitlines():
        t = ln.strip().lstrip("#").strip()
        if t:
            return t[:n]
    return ""


def seat_designations(job):
    """좌석별 지정 모델·노력(+ 출처: 호출자/기본값) — 색인 시작 줄·meta 용."""
    out = {}
    src = job.get("seat_cfg_src") or {}
    for k in job.get("engines") or []:
        c = (job.get("cfg") or {}).get(k) or {}
        d = {"model": c.get("model", ""), "effort": c.get("effort", "")}
        if k == "codex":
            d["mode"] = c.get("mode", "") or "fast"
        if k == "pplx":
            d = {"model": ("perplexity-research" if (c.get("research") or "") == "on" else c.get("model", "")),
                 "effort": c.get("context", "")}
        if src.get(k):
            d["from"] = src[k]
        out[k] = d
    return out


def index_start(job):
    q = job.get("criteria") if job.get("mode") in ("M3", "M9") and job.get("criteria") else job.get("question")
    row = dict(ev="start", run_id=job.get("id"), at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
               via=job.get("via") or "API", caller=job.get("caller") or {}, mode=job.get("mode", ""),
               q=_first_line(q), seats=list(job.get("engines") or []), seat_cfg=seat_designations(job),
               pplx_auto=bool(job.get("pplx_auto")), excluded=job.get("excluded") or [],
               folder=bool(job.get("folder") or job.get("ws")),
               run_dir=os.path.basename(job.get("run_dir") or ""), host=run_host())   # 회차 5Q — 실행 기기
    if level_of(job):                               # 회차 5F — 검토 수준
        row["level"] = level_of(job)
    if job.get("kind_req"):                         # 회차 5L — 종류 · 고른 까닭(없으면 칸 없음)
        row["kind"] = job.get("kind") or job["kind_req"]
        if job.get("kind_reason"):
            row["kind_reason"] = job["kind_reason"]
    job["_index_t0"] = time.time()
    _index_append(row, job.get("cfg"))


def index_end(job, meta=None):
    meta = meta or {}
    seats = meta.get("seats") or {}
    vals = [v.get("status") for v in seats.values()]
    state = ("중지" if job.get("stopped") or job.get("cancel") else
             "실패" if job.get("error") or (vals and all(v == "FAIL" for v in vals)) else "끝")
    row = dict(ev="end", run_id=job.get("id"), at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
               state=state, sec=round(time.time() - job.get("_index_t0", time.time()), 1),
               seats={k: v.get("status") for k, v in seats.items()},
               mismatch=[k for k, v in seats.items() if v.get("match") == "불일치"],
               issues_n=meta.get("issues_n", 0), report=bool(meta.get("end_state") == "outputs_ready"),
               verdict=meta.get("verdict", ""))
    if job.get("seat_switch"):                      # 회차 5C(B4) — 「⚠ 좌석 전환 — 좌석 앞 → 뒤 · 이유 · 시각」
        row["switch"] = [x.get("line", "") for x in job["seat_switch"]]
    if meta.get("pplx_partial"):
        row["pplx_partial"] = meta["pplx_partial"].get("line", "")
    if meta.get("attach_partial_line"):                # 회차 5J — 첨부 부분 전달(지난 기록 줄)
        row["attach_partial"] = meta["attach_partial_line"]
    if (meta.get("quality_first") or {}).get("on"):
        row["quality_first"] = True
    if job.get("late"):                             # 회차 5D — ⏱ 늦어 제외 · 근거 미확인 · 반박 지적 수
        row["late"] = [x.get("line", "") for x in job["late"]]
    if meta.get("unverified_n") is not None:
        row["unverified_n"] = meta["unverified_n"]
    if meta.get("unverified"):                      # 회차 5E — 기계 확인 실패 · 안 됨
        row["unverified"] = meta["unverified"]
    if (meta.get("rebut") or {}).get("seats"):
        row["rebut_n"] = meta["rebut"].get("issues_n", 0)
    if meta.get("level"):                           # 회차 5F — 수준 · 바퀴 n · 수렴/남은 쟁점 m · 첨부와 어긋남
        row["level"] = meta["level"]
    if meta.get("debate"):
        row.update(rounds=meta.get("rounds", 0), converged=bool(meta.get("converged")), left=(meta.get("debate") or {}).get("left", 0))
    if meta.get("attach_mismatch_n"):
        row["attach_n"] = meta["attach_mismatch_n"]
    if meta.get("unconfirmed_n"):                   # 회차 5G — 미확인 값 단정 · 갈림 확정
        row["unconfirmed_n"] = meta["unconfirmed_n"]
    if (meta.get("converge") or {}).get("split"):
        row["split"] = len(meta["converge"]["split"])
    if meta.get("dispute_n") is not None:            # 회차 5K — 좌석 간 이견 · 검증 행(새 run 만 · issues_n 뜻은 그대로)
        row.update(dispute_n=meta["dispute_n"], verify_row_n=meta.get("verify_row_n", 0))
    _index_append(row, job.get("cfg"))


def read_index(cfg=None):
    """색인 → run_id 별 합친 행(시작 + 끝) · 최신순."""
    rows = {}
    lines = []
    for ip in index_files(cfg):                     # 회차 5Q — index.jsonl + 기기별 조각(없으면 index.jsonl 만 · 종전과 같음)
        try:
            with open(ip, encoding="utf-8") as fh:
                lines += list(fh)
        except OSError:
            pass
    if len(lines) and len(index_files(cfg)) > 1:    # 조각이 있으면 시각순으로 합친다(같은 run 의 start·end 순서 보존)
        def _at(ln):
            try:
                return json.loads(ln).get("at") or ""
            except ValueError:
                return ""
        lines.sort(key=_at)
    try:
        for ln in lines:
            if True:
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                rid = d.get("run_id")
                if not rid:
                    continue
                cur = rows.setdefault(rid, {"run_id": rid})
                if d.get("ev") == "start":
                    cur.update({k: v for k, v in d.items() if k != "ev"})
                    cur["started_at"] = d.get("at")
                elif d.get("ev") == "end":
                    cur.update(end={k: v for k, v in d.items() if k not in ("ev", "run_id")})
                elif d.get("ev") == "resolve":            # 회차 5C — 판정 줄(같은 이견은 뒤 줄이 이긴다)
                    rs = cur.setdefault("_res", {})
                    for i in d.get("ids") or []:
                        rs[i] = d.get("status")
                    cur["resolved_at"] = d.get("at")
    except OSError:
        pass
    for cur in rows.values():
        rs = cur.pop("_res", {})
        n = (cur.get("end") or {}).get("issues_n") or 0
        if n or rs:
            c = {"n": max(n, len(rs)), "채택": 0, "기각": 0, "보류": 0}
            for v in rs.values():
                if v in c:
                    c[v] += 1
            c["미정"] = c["n"] - c["채택"] - c["기각"] - c["보류"]
            cur["res"] = c
            cur["res_label"] = res_label(c)
        e = cur.get("end") or {}
        if e.get("dispute_n") is not None:             # 회차 5K — 새 run 의 「이견 n」 = 좌석 간 이견만(꼴·칸 그대로) · 검증 행은 새 칸 dispute_label
            c = dict(cur.get("res") or {"채택": 0, "기각": 0, "보류": 0})
            c["n"] = max(e["dispute_n"], c["채택"] + c["기각"] + c["보류"])
            c["미정"] = c["n"] - c["채택"] - c["기각"] - c["보류"]
            if c["n"] or cur.get("res"):
                cur["res"], cur["res_label"] = c, res_label(c)
            cur["dispute_label"] = f"좌석 간 이견 {e['dispute_n']} · 검증 행 {e.get('verify_row_n', 0)}(따로)"
    return sorted(rows.values(), key=lambda r: r.get("started_at") or r.get("at") or "", reverse=True)


_STAMP_RE = re.compile(r"(\d{8})_(\d{6})")


def _iso_from_stamp(st):
    try:
        return datetime.datetime.strptime(st, "%Y%m%d_%H%M%S").astimezone().isoformat(timespec="seconds")
    except Exception:
        return ""


def _stamp_near(stp, sec=3):
    try:
        t = datetime.datetime.strptime(stp, "%Y%m%d_%H%M%S")
    except Exception:
        return {stp}
    return {(t + datetime.timedelta(seconds=d)).strftime("%Y%m%d_%H%M%S") for d in range(-sec, sec + 1)}


def _q_from_md(text):
    lines = (text or "").splitlines()
    for i, ln in enumerate(lines):
        if ln.strip() == "## 질문":
            return _first_line("\n".join(lines[i + 1:i + 12]))
    return _first_line("\n".join(l for l in lines[1:12] if not l.startswith("# ")))


def index_backfill(cfg=None, save_dir=None, cutoff="20261118_180000"):
    """옛 기록 메우기(STEP 6-3) — 색인에 없는 run 폴더와 answers 의 final_·internal_·answers_*.md 를 훑어 색인 줄을 만든다.
       원본은 읽기만(옮기지도 고치지도 않는다). 부른 곳을 모르면 「모름」. 여러 번 불러도 같은 run_id 는 한 번만."""
    have = {r["run_id"] for r in read_index(cfg)}
    root = runs_root(cfg)
    added, used_answers, used_stamps = 0, set(), set()
    try:
        names = sorted(os.listdir(root))
    except OSError:
        names = []
    for n in names:
        d = os.path.join(root, n)
        m = re.fullmatch(r"(\d{8}_\d{6})_([0-9a-f]{6,})", n)
        if not m or not os.path.isdir(d):
            continue
        meta = {}
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        except Exception:
            meta = {}
        if meta.get("answers_file"):
            used_answers.add(os.path.basename(meta["answers_file"]).split(" ")[0])
        # 5B 의 meta 는 answers_file 이 늘 비어 있었다(_finish 가 run_finish 뒤에 채움 — 5B-1 고침) → answers 이름의
        #   시각(= 질의 끝 시각)으로도 짝을 짓는다: answers_stamp(5B-1~) · 없으면 ended(±3초)
        for stp in (meta.get("answers_stamp"), meta.get("ended")):
            if stp:
                used_stamps.update(_stamp_near(stp))
        rid = m.group(2)
        if rid in have:
            continue
        if not meta:
            try:                                # meta 없음 + 3시간 안 = 아직 도는 질의일 수 있다(옛 앱이 돌리는 중) — 다음에 메운다
                if time.time() - os.path.getmtime(d) < 3 * 3600:
                    continue
            except OSError:
                continue
        q = ""
        try:
            with open(os.path.join(d, "question.md"), encoding="utf-8") as fh:
                qt = fh.read(4000)
            q = _first_line("\n".join(qt.splitlines()[1:]))
        except OSError:
            pass
        seats = meta.get("seats") or {}
        notes = []
        if m.group(1) < cutoff:
            if "pplx" not in seats and seats:
                notes.append("Perplexity 없음(5B-1 이전)")
            g = seats.get("gemini") or {}
            if g and g.get("status") in ("FAIL", "WARN", "PENDING"):
                body = ""
                try:
                    with open(os.path.join(d, "seat_gemini.md"), encoding="utf-8") as fh:
                        body = fh.read(6000)
                except OSError:
                    pass
                if "flag needs an argument" in body or "needs an argument: -p" in body:
                    notes.append("Gemini FAIL(인자 오류 · 5B-1 이전)")
            if "claude" in seats and "designated" not in (seats.get("claude") or {}):
                notes.append("실제 모델 판정 이전")
        started = _iso_from_stamp(m.group(1))
        _index_append(dict(ev="start", run_id=rid, at=started, via="모름", caller=meta.get("caller") or {},
                           mode=meta.get("mode", ""), q=q, seats=list(seats) if seats else [], seat_cfg={},
                           pplx_auto=False, excluded=[], folder=bool(meta.get("folder")), run_dir=n,
                           backfill=True, notes=notes), cfg)
        st = meta.get("end_state")
        vals = [v.get("status") for v in seats.values()]
        state = ("끝 기록 없음" if not meta else "실패" if vals and all(v == "FAIL" for v in vals) else
                 "중지" if any("중지" in (s.get("note") or "") for s in meta.get("stages") or []) else "끝")
        sec = 0.0
        if meta.get("started") and meta.get("ended"):
            try:
                a = datetime.datetime.strptime(meta["started"], "%Y%m%d_%H%M%S")
                b = datetime.datetime.strptime(meta["ended"], "%Y%m%d_%H%M%S")
                sec = (b - a).total_seconds()
            except Exception:
                pass
        _index_append(dict(ev="end", run_id=rid, at=_iso_from_stamp(meta.get("ended") or m.group(1)), state=state,
                           sec=sec, seats={k: v.get("status") for k, v in seats.items()}, mismatch=[],
                           issues_n=meta.get("issues_n", 0), report=st == "outputs_ready", verdict=meta.get("verdict", ""),
                           backfill=True), cfg)
        have.add(rid)
        added += 1
    sd = save_dir or A("SAVE_DIR")
    groups = {}
    try:
        for n in sorted(os.listdir(sd)):
            if not n.endswith(".md") or n in used_answers:
                continue
            m = _STAMP_RE.search(n)
            if not m or not n.startswith(("final_", "internal_", "answers_")):
                continue
            groups.setdefault(m.group(0), []).append(n)
    except OSError:
        pass
    for st, files in groups.items():
        if any(f in used_answers for f in files) or st in used_stamps:
            continue
        rid = "ans:" + st
        if rid in have:
            continue
        main = next((f for f in files if f.startswith("final_")), files[0])
        try:
            with open(os.path.join(sd, main), encoding="utf-8", errors="replace") as fh:
                q = _q_from_md(fh.read(6000))
        except OSError:
            q = ""
        _index_append(dict(ev="start", run_id=rid, at=_iso_from_stamp(st), via="모름", caller={}, mode="",
                           q=q, seats=[], seat_cfg={}, pplx_auto=False, excluded=[], folder=False, run_dir="",
                           answers=files, backfill=True, notes=["옛 기록(run 폴더 이전) — answers 파일만"]), cfg)
        _index_append(dict(ev="end", run_id=rid, at=_iso_from_stamp(st), state="끝(옛 기록)", sec=0, seats={},
                           mismatch=[], issues_n=0, report=any(f.startswith("final_") for f in files), backfill=True), cfg)
        have.add(rid)
        added += 1
    return added


def run_detail_md(run_id, cfg=None, save_dir=None):
    """지난 기록 한 줄을 눌렀을 때 — 질문 전문 · 좌석별 답 · 검증대장 · 이견 목록 · 종합보고서 경로(md 한 장)."""
    if run_id.startswith("ans:"):
        sd = save_dir or A("SAVE_DIR")
        row = next((r for r in read_index(cfg) if r["run_id"] == run_id), {})
        parts = [f"# 옛 기록 {run_id[4:]}", "", "> run 폴더 이전 기록 — answers 파일 원문(읽기만)", ""]
        for f in row.get("answers") or []:
            try:
                with open(os.path.join(sd, f), encoding="utf-8", errors="replace") as fh:
                    parts += [f"## 파일 {f}", "", fh.read()]
            except OSError:
                parts.append(f"- {f} (읽지 못함)")
        return "\n".join(parts)
    d = find_run(run_id, cfg)
    if not d:
        return ""

    def rd(n, cap=400000):
        try:
            with open(os.path.join(d, n), encoding="utf-8", errors="replace") as fh:
                return fh.read(cap)
        except OSError:
            return None
    meta = {}
    try:
        meta = json.loads(rd("meta.json") or "{}")
    except ValueError:
        meta = {}
    L = [f"# 합의부 기록 {os.path.basename(d)}", "",
         f"- run 폴더: `{d}`",
         f"- 모드 {meta.get('mode', '—')} · 판정 {meta.get('verdict', '진행 중/끝 기록 없음')} · 부른 곳 {meta.get('via') or '모름'}"
         + (f" · 호출자 {json.dumps(meta.get('caller'), ensure_ascii=False)}" if meta.get("caller") else "")]
    if meta.get("pplx_auto"):
        L.append("- **Perplexity 자동 추가 — 호출자가 뺌**(사용자 결정 · 서버가 넣음)")
    for w in meta.get("mismatch") or []:
        L.append(f"- **⚠ {w}**")
    for x in meta.get("excluded") or []:
        L.append(f"- 뺀 좌석: {x.get('seat')} — {x.get('why') or '이유 없음'}")
    fp = os.path.join(d, "final.md")
    L.append(f"- 종합보고서: `{fp}`" if os.path.isfile(fp) else "- 종합보고서: 없음(생략·중지·M1)")
    L += ["", "## 질문 전문", "", rd("question.md") or "(question.md 없음)", ""]
    for n in sorted(os.listdir(d)):
        if n.startswith("seat_") and n.endswith(".md"):
            L += [f"## 좌석 답 — {n[5:-3]}", "", rd(n) or "", ""]
    v = rd("verify.md")
    L += ["## 검증대장", "", v if v else ("(검증대장 파일 없음 — 5B-1 이전 run 은 answers 의 internal_ 파일에 있다: "
                                         + (meta.get("answers_file") or "모름") + ")"), ""]
    sts = issue_states(d, claim_cap=300)
    L += ["## 이견 목록", ""]
    if sts:
        L += [f"> {res_label(res_counts(sts))} — 판정은 `council_resolve`(MCP) · `council.py resolve` · `POST /api/resolve`", "",
              "| # | 좌석 | 유형 | 심각도 | 좌석 판정 | 상태 | 내용 | 판정 이유 |", "|---|---|---|---|---|---|---|---|"]
        for x in sts:
            L.append(f"| {x['n']} | {x['seat']} | {x['type']} | {x['severity']} | {x['verdict']} | {x['status']} | "
                     + x["claim"].replace("|", "/").replace("\n", " ") + " | " + str(x.get("why") or "").replace("|", "/") + " |")
    else:
        L.append("(이견 없음 또는 issues.jsonl 없음)")
    return "\n".join(L) + "\n"


def find_run(job_id, cfg=None):
    root = runs_root(cfg)
    try:
        for n in sorted(os.listdir(root), reverse=True):
            if n.endswith("_" + job_id) and os.path.isdir(os.path.join(root, n)):
                return os.path.join(root, n)
    except OSError:
        pass
    return ""


def result_payload(job_id, job=None, cfg=None):
    """GET /api/result/<id> — 상태 · run 폴더 · final·issues·items 경로 · 요지(앞 1,000자)."""
    d = (job or {}).get("run_dir") or find_run(job_id, cfg)
    if job is None and not d:
        return None
    meta = {}
    if d and os.path.isfile(os.path.join(d, "meta.json")):
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        except Exception:
            meta = {}
    done = bool(job.get("done")) if job else bool(meta)
    paths = {k: (os.path.join(d, f) if d and os.path.isfile(os.path.join(d, f)) else "")
             for k, f in (("final", "final.md"), ("issues", "issues.jsonl"), ("items", "items.md"),
                          ("meta", "meta.json"), ("question", "question.md"))}
    summ = ""
    for k in ("final", "items"):
        if paths[k]:
            try:
                with open(paths[k], encoding="utf-8") as fh:
                    summ = fh.read(1000)
                break
            except OSError:
                pass
    if not summ and job:
        summ = "\n\n".join(f"[{_seat_label(k)}] {((job.get('results') or {}).get(k) or {}).get('output', '')[:300]}"
                           for k in job.get("engines") or [])[:1000]
    state = ("done" if done else "running")
    # 회차 5B-1 — 좌석별 지정 · 주 모델 · 보조 · 일치 · 답 파일 · 지정≠실제 줄 · Perplexity 자동 추가 · 뺀 좌석
    seats = {}
    if meta.get("seats"):
        for k, v in meta["seats"].items():
            seats[k] = dict(v, answer=(os.path.join(d, f"seat_{k}.md") if d and os.path.isfile(os.path.join(d, f"seat_{k}.md")) else ""))
    elif job:
        mcs = seat_checks(job)
        for k in job.get("engines") or []:
            r = (job.get("results") or {}).get(k) or {}
            mc = mcs.get(k) or {}
            seats[k] = dict(status=(seat_verdict(r, mc) if r.get("status") != "running" else "running"),
                            designated=mc.get("designated", ""), actual=mc.get("actual", ""), aux=mc.get("aux", []),
                            match=mc.get("match", ""), mismatch=mc.get("line", ""), sec=r.get("sec", 0), answer="")
    # 회차 5C — 이견마다 현재 상태(제기·채택·기각·보류 · 이유 · 판정한 곳 · 시각) · 묶음 수
    sts = issue_states(d, claim_cap=300) if d and paths["issues"] else []
    cnt = res_counts(sts)
    sw_lines = [x.get("line", "") for x in (meta.get("seat_switch") or (job or {}).get("seat_switch") or [])]
    pp_line = (meta.get("pplx_partial") or {}).get("line", "")
    return dict(id=job_id, state=state, end_state=meta.get("end_state") or ("running" if not done else ""),
                issues=sts, issue_counts=cnt, issue_label=res_label(cnt), seat_switch=sw_lines,
                pplx_partial=pp_line, ws_write=bool(meta.get("ws_write") if meta else (job or {}).get("ws_write")),
                mode=(job or {}).get("mode") or meta.get("mode"), verdict=meta.get("verdict", ""),
                run_dir=d, paths=paths, summary=summ[:1000], issues_n=meta.get("issues_n"),
                items_n=meta.get("items_n"), auto_skipped=meta.get("auto_skipped"),
                phase=(job or {}).get("phase", ""), error=(job or {}).get("error", ""),
                seats=seats, mismatch=meta.get("mismatch") or (mismatch_lines(job) if job else []),
                pplx_auto=bool(meta.get("pplx_auto") if meta else (job or {}).get("pplx_auto")),
                excluded=meta.get("excluded") or (job or {}).get("excluded") or [],
                head=(result_head_lines(job) if job else (([meta["attach_partial_line"]] if meta.get("attach_partial_line") else [])
                      + ["⚠ " + x for x in meta.get("mismatch") or []]
                      + sw_lines + (["⚠ " + pp_line] if pp_line else [])
                      + [x.get("line", "") for x in meta.get("late") or []]
                      + (["Perplexity 자동 추가 — 호출자가 뺌(사용자 결정 · 서버가 넣음)"] if meta.get("pplx_auto") else [])
                      + [f"{_seat_label(x.get('seat', ''))} 제외 — {x.get('why') or '이유 없음'}"
                         for x in meta.get("excluded") or [] if x.get("by") == "호출자"])),
                unverified_n=(meta.get("unverified_n") if meta else (job or {}).get("unverified_n")),
                unverified=(meta.get("unverified") if meta else (job or {}).get("unverified_split")),     # 회차 5E
                opts=(meta.get("opts") if meta else (job or {}).get("opts")) or {},
                late=[x.get("line", "") for x in (meta.get("late") or (job or {}).get("late") or [])],
                rebut=(meta.get("rebut") or {}), features=(meta.get("features") or (job or {}).get("features_on") or {}),
                level=(meta.get("level") if meta else level_of(job or {})) or "",                        # 회차 5F
                level_ko=(meta.get("level_ko") if meta else level_label(job or {})) or "",
                rounds=meta.get("rounds"), converged=meta.get("converged"),
                debate=({k: (meta.get("debate") or {}).get(k) for k in ("issues", "rounds", "converged", "left", "limit", "skip")}
                        if meta.get("debate") else {}),
                attach_mismatch_n=meta.get("attach_mismatch_n"), verify_light=meta.get("verify_light") or {},
                late_join=meta.get("late_join") or [], timing=meta.get("timing") or {}, r5f=meta.get("r5f") or {},
                r5g=meta.get("r5g") or {}, unconfirmed_n=meta.get("unconfirmed_n"), converge=meta.get("converge") or {},   # 회차 5G
                m3_synth=meta.get("m3_synth") or {}, light_rule=meta.get("light_rule") or {},
                r5h=meta.get("r5h") or {}, targeted=meta.get("targeted") or [], capped=meta.get("capped") or [],    # 회차 5H
                m3_reason=meta.get("m3_reason") or {}, synth_effort=meta.get("synth_effort") or "",
                **_r5j_payload(job, meta),                                                                   # 회차 5J
                **_r5i_payload(job, meta),                                                                   # 회차 5I
                **_r5k_payload(d, meta, done),                                                               # 회차 5K
                **({"r5s": meta["r5s"]} if meta.get("r5s") else {}),                                        # 회차 5S — 전문가 팩·반영·채택 갈림·종합 엔진(한 일이 없으면 칸 없음)
                note="좌석 답은 단서다 — 확정은 호출 창이 원출처로 대조한다.")


def _r5k_payload(d, meta, done):
    """result 의 5K 칸(칸 추가만 · 기존 칸 뜻 그대로) — result_head(구조) · result_head_md · decide_now · dispute_counts · 내보내기 · 늦은 답."""
    if not (d and done and meta and os.path.isfile(os.path.join(d, "final.md"))):
        return dict(result_head={}, result_head_md="", decide_now=[], dispute_counts=None, dispute_label="", export={}, late_answers=[],
                    resynth={}, work_files=[])
    try:
        hd = head_data(d)
        hs = head_struct(hd)
    except Exception as e:
        return dict(result_head={}, result_head_md="", decide_now=[], dispute_counts=None, dispute_label="", export={}, late_answers=[],
                    resynth={}, work_files=[], r5k_err=f"{type(e).__name__}")
    rid = meta.get("run_id") or os.path.basename(d).rsplit("_", 1)[-1]
    dc = dispute_counts(hd["states"])
    return dict(result_head=hs, result_head_md=head_md(hs), decide_now=hs["decide"], dispute_counts=dc, dispute_label=dispute_label(dc),
                export={"md": f"/api/export/{rid}?fmt=md", "txt": f"/api/export/{rid}?fmt=txt", "view": f"/view/{rid}"},
                late_answers=[k for k, v in hd["late"].items() if v.get("ok")], resynth=hd["resynth"] or {},
                work_files=(hd["work"] or {}).get("files") or [])


def _r5i_payload(job, meta):
    """result 의 5I 칸 — 심층 입력 좌석 답 줄임 · Claude 좌석 실제 읽은 줄 · Perplexity 출처 몫 · 반대 논증 건너뛰기(진행 중이면 job)."""
    src = r5i_meta(job) if job else meta
    return dict(answer_fit=src.get("answer_fit") or {}, claude_read=src.get("claude_read") or {},
                pplx_role=bool(src.get("pplx_role")), devil_skipped=src.get("devil_skipped") or [])


def _r5j_payload(job, meta):
    """result·status 의 5J 칸 — 진행 중이면 job, 끝났으면 meta."""
    src = r5j_meta(job) if job else meta
    return dict(attach=src.get("attach") or [], attach_partial=src.get("attach_partial") or [],
                attach_partial_n=src.get("attach_partial_n") or 0, attach_partial_line=src.get("attach_partial_line") or "",
                quality_first=src.get("quality_first") or {})


# ================================================================== issues.jsonl
ISSUE_TYPES = ("사건번호", "조문", "조약", "서지", "수치", "인용", "번역누락", "번역추가", "수치변경", "부정반전",
               "고유명사", "논리", "형식")
_seq = {"n": 0}
_seq_lock = threading.Lock()


def make_issue(job, seat, typ, claim, target=None, severity="중", evidence=None, verdict="WARN"):
    with _seq_lock:
        _seq["n"] += 1
        n = _seq["n"]
    typ = typ if typ in ISSUE_TYPES else norm_type(typ)
    return dict(id=f"{job['id']}#{n:04d}", run_id=job["id"], mode=job.get("mode", ""), seat=seat,
                target=target or {}, type=typ, severity=severity if severity in ("상", "중", "하") else norm_sev(severity),
                claim=(claim or "")[:600], evidence=evidence or {}, verdict=verdict, status="제기")


def norm_type(t):
    t = (t or "").replace(" ", "")
    for key, val in (("사건", "사건번호"), ("판례", "사건번호"), ("조문", "조문"), ("법령", "조문"), ("조약", "조약"),
                     ("협약", "조약"), ("서지", "서지"), ("문헌", "서지"), ("DOI", "서지"), ("누락", "번역누락"),
                     ("추가", "번역추가"), ("수치변경", "수치변경"), ("수치", "수치"), ("숫자", "수치"), ("날짜", "수치"),
                     ("금액", "수치"), ("부정", "부정반전"), ("반전", "부정반전"), ("고유", "고유명사"), ("인명", "고유명사"),
                     ("인용", "인용"), ("형식", "형식"), ("표기", "형식"), ("논리", "논리"), ("모순", "논리"),
                     ("사실", "논리"), ("근거", "논리")):
        if key.lower() in t.lower():
            return val
    return "논리"


def norm_sev(s):
    s = (s or "").strip().lower()
    if s in ("상", "high", "h", "높음", "심각", "치명"):
        return "상"
    if s in ("하", "low", "l", "낮음", "경미"):
        return "하"
    return "중"


_LEDGER_GRADE = {"VERIFIED": "PASS", "PARTIAL": "WARN", "REJECTED": "FAIL", "확인불가": "PENDING"}
_CASE_V = {"확인": "PASS", "미발견": "FAIL", "미확인": "WARN", "조회실패": "PENDING"}


def table_rows(md):
    """마크다운 표의 데이터 행 → 칸 목록(머리·구분 줄 제외)."""
    out = []
    for ln in (md or "").splitlines():
        s = ln.strip()
        if not (s.startswith("|") and s.count("|") >= 3):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        out.append(cells)
    return out


def issues_from_m2(job):
    """M2 — 법제처 사건번호 판정표 + 검증대장(Claude) 표를 이견 항목 꼴로(종합보고서 본문은 그대로)."""
    out = []
    for r in job.get("case_table") or []:
        if r.get("no") in ("-", None):
            continue
        out.append(make_issue(job, "법제처(기계)", "사건번호", f"{r['no']} — {r.get('status')} · {r.get('note') or r.get('title') or ''}",
                              target={"file": "답변", "위치": r.get("engines", "")},
                              severity="상" if r.get("status") == "미발견" else "하",
                              evidence={"url": (f"https://www.law.go.kr/DRF/lawService.do?target={r.get('kind', 'prec')}&ID={r['id']}"
                                                if r.get("id") else ""), "면·조": r.get("date", ""),
                                        "client": "law_go_kr" if "MCP" not in (r.get("route") or "") else "korean-law-mcp"},
                              verdict=_CASE_V.get(r.get("status"), "PENDING")))
    for cells in table_rows(job.get("verify_output") or ""):
        if len(cells) < 5 or cells[0] in ("V#",) or not re.match(r"V?\d+", cells[0]):
            continue
        grade = next((v for k, v in _LEDGER_GRADE.items() if k in cells[3].upper() or k in cells[3]), "PENDING")
        url = (re.search(r"https?://\S+", cells[4]) or [""])[0]
        out.append(make_issue(job, "검증대장(Claude)", norm_type(cells[1]), f"{cells[1]} — {cells[4]}"[:600],
                              target={"file": "답변", "위치": cells[2]}, severity="상" if grade == "FAIL" else "하",
                              evidence={"url": url.rstrip(").,"), "면·조": "", "client": "claude-tools"},
                              verdict=grade))
    return out


# ================================================================== 쉬운 질문 자동 생략 (STEP 6)
import council_law as CLAW   # noqa: E402  회차 5T — 법제처 연혁(시행일 기준 판 · 옛 조문 · 공포일·시행일)

_URL_RE = re.compile(r"https?://\S+")
_CITE_RE = re.compile(r"\[\d+(?:[,\-–]\s*\d+)*\]")
STATUTE_RE = re.compile(r"(「([^」]{2,40})」|((?:[가-힣]{1,25}(?:법|법률|령|규칙))(?:\s*시행령|\s*시행규칙)?))" + CLAW.VER_PAREN + r"\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")
# 회차 5E — 띄어 쓴 긴 법령명 후보용(「…에 관한 법률 제N조」 의 「법률」 처럼 법령명 끝 낱말이 「법률」·「법」 한 낱말이어도 잡는다 · 후보 확정은 DRF)
STATUTE_RE2 = re.compile(r"(「([^」]{2,40})」|((?:[가-힣]{0,25}(?:법|법률|령|규칙))(?:\s*시행령|\s*시행규칙)?))" + CLAW.VER_PAREN + r"\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")
ART_ANY_RE = re.compile(r"제\s*\d+\s*조")
TREATY_RE = re.compile(r"(?:「[^」]{2,60}(?:협약|조약|의정서|협정)」|[가-힣A-Za-z·\s]{2,40}(?:협약|조약|의정서|협정)(?=[\s,.)」]|$)"
                       r"|\b(?:Convention|Treaty|Protocol|Agreement)\s+(?:on|for|of|relating\s+to|between|concerning)\s+[A-Z][^.;:)\n]{3,80})")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>)\]]+")
BIB_RE = re.compile(r"(?:\b[A-Z][A-Za-z'\-]+(?:\s+(?:et\s+al\.|and|&)\s*[A-Z]?[A-Za-z'\-]*)?,?\s+\((?:19|20)\d{2}[a-z]?\))"
                    r"|(?:[가-힣]{2,5}\s*,\s*「[^」]{2,80}」\s*,)")


def normalize_answer(s):
    s = _URL_RE.sub("", s or "")
    # 출처 머리줄 — 「출처: …」 꼴과, 앱이 Perplexity 답 끝에 붙이는 「**출처**」(콜론 없음 · 굵게) 꼴 둘 다(실호출 11-12 17:40 적발)
    s = "\n".join(ln for ln in s.splitlines()
                  if not re.match(r"[\s#>*_\-]*(?:출처|참고\s*자료|참고|sources?|references?|citations?)[\s*_]*(?:[:：]|$)",
                                  ln, re.I))
    s = _CITE_RE.sub("", s)
    s = re.sub(r"[\s\W_]+", "", s, flags=re.UNICODE)
    return s.lower()


def has_legal_refs(text):
    t = text or ""
    if A("extract_case_numbers")(t):
        return True
    return bool(ART_ANY_RE.search(t) or TREATY_RE.search(t) or DOI_RE.search(t) or BIB_RE.search(t))


def auto_skip_check(job):
    """(생략 여부, 사유). ① 답한 좌석(2개 이상)의 정규화 답이 모두 같고 ② 질문·답에 사건번호·조문·조약·서지가 없을 때만 True."""
    v = str(((job.get("cfg") or {}).get("report") or {}).get("auto_skip", "on")).strip().lower()
    if v in ("off", "false", "0", "no"):
        return False, "report.auto_skip 꺼짐"
    if not job.get("verify") or job.get("mode") not in ("", None, "M2"):
        return False, ""
    outs = [(k, (job["results"][k].get("output") or "")) for k in job.get("engines") or []
            if job["results"][k].get("status") == "done" and (job["results"][k].get("output") or "").strip()]
    if len(outs) < 2:
        return False, "답한 좌석 2개 미만"
    norm = {normalize_answer(o) for _, o in outs}
    if len(norm) != 1 or not next(iter(norm)):
        return False, "좌석 답이 다름"
    if has_legal_refs(job.get("question", "")) or any(has_legal_refs(o) for _, o in outs):
        return False, "법률 근거(사건번호·조문·조약·서지) 있음"
    return True, f"{len(outs)}좌석 답 일치 · 법률 근거 없음"


# ================================================================== 모델 목록 정리 (STEP 1)
_CL_RE = re.compile(r"^claude-([a-z]+)-(\d+(?:-\d+)*?)(?:-(\d{8}))?$")
_GPT_RE = re.compile(r"^gpt-(\d+(?:\.\d+)*)(?:-([a-z]+))?$")
_GEM_RE = re.compile(r"^gemini-(\d+(?:\.\d+)*)-([a-z]+)(?:-(minimal|low|medium|high|xhigh|max))?$")
import council_url as CU   # noqa: E402  회차 5T — 인용 주소(뽑기·보내기 꼴·글·값 대조)
import council_models as _CMOD   # noqa: E402  회차 5P — 내장 표 한 곳(현행 + 직전 1개 · 1-1)
BUILTIN = _CMOD.BUILTIN     # 목록 파일이 없을 때(보급용) — 회차 5P 에서 현행화(옛 판·사라진 판 줄 정리 — 값은 council_models 한 곳)
_EFF_ORDER = {"max": 0, "xhigh": 1, "high": 2, "medium": 3, "low": 4, "minimal": 5}


def _ver(s, sep):
    return tuple(int(x) for x in s.split(sep) if x.isdigit())


def parse_model(seat, mid):
    """→ (계열, 판번 튜플, 노력) · 못 풀면 (mid, (), '') — 그 자체가 한 계열."""
    if seat == "claude":
        m = _CL_RE.match(mid)
        if m:
            return m.group(1), _ver(m.group(2), "-"), ""
        if re.fullmatch(r"[a-z]+", mid):
            return mid, (), "alias"
    elif seat == "codex":
        m = _GPT_RE.match(mid)
        if m:
            return (m.group(2) or "gpt"), _ver(m.group(1), "."), ""
    elif seat == "gemini":
        m = _GEM_RE.match(mid)
        if m:
            return m.group(2), _ver(m.group(1), "."), m.group(3) or ""
    return mid, (), ""


def _agy_name_to_id(name):
    """'Gemini 3.1 Pro (High)' → 'gemini-3.1-pro-high'."""
    s = (name or "").strip().lower().replace("(", " ").replace(")", " ")
    return "-".join(s.split())


def model_view(seat, ids, aliases=None, agy_default="", codex_default=""):
    """계열별 최신 1개씩(Gemini 는 그 판의 노력 전부) + 숨긴 판. aliases = {별칭: 대상 id}(없으면 계열 최신으로 푼다).
       돌려줌 dict(first, latest=[[id,label]], older=[[id,label]])."""
    aliases = dict(aliases or {})
    if seat == "pplx":
        return dict(first="기본 → perplexity-sonar", latest=[[m, m] for m in ids], older=[])
    fams, order = {}, []
    alias_ids = []
    for mid in ids:
        fam, ver, eff = parse_model(seat, mid)
        if eff == "alias":
            alias_ids.append(mid)
            continue
        if fam not in fams:
            fams[fam] = []
            order.append(fam)
        fams[fam].append((ver, eff, mid))
    latest, older = [], []
    best = {}
    for fam in order:
        vs = fams[fam]
        top = max(v for v, _, _ in vs)
        best[fam] = top
        for ver, eff, mid in vs:
            (latest if ver == top else older).append((fam, ver, eff, mid))
    # 별칭: 대상을 계열 최신으로(목록이 대상을 주면 그 값) — 별칭 줄이 있으면 같은 판 전체 ID 줄은 숨긴다
    alias_rows, hidden = [], set()
    for a in alias_ids:
        tgt = aliases.get(a)
        if not tgt:
            fl = [x for x in latest if x[0] == a]
            tgt = fl[0][3] if fl else ""
        alias_rows.append([a, f"{a} (→ {tgt})" if tgt else a])
        if tgt:
            hidden.add(tgt)
    lat_rows, old_rows = [], []
    fam_rank = {f: i for i, f in enumerate([a for a in alias_ids] + order)}
    for fam, ver, eff, mid in sorted(latest, key=lambda x: (fam_rank.get(x[0], 99), _EFF_ORDER.get(x[2], 9))):
        (old_rows if mid in hidden else lat_rows).append([mid, mid])
    for fam, ver, eff, mid in sorted(older, key=lambda x: (fam_rank.get(x[0], 99), tuple(-n for n in x[1]),
                                                           _EFF_ORDER.get(x[2], 9))):
        old_rows.append([mid, mid])
    first = {"claude": "CLI 기본",
             "codex": (("목록의 sol 최신 → " + codex_default) if codex_default else "기본 모델(목록 없음) → config.toml"),
             "gemini": "agy 기본"}.get(seat, "기본값")
    if seat == "gemini" and agy_default:
        did = _agy_name_to_id(agy_default)
        lat_ids = {x[0] for x in lat_rows}
        if did not in lat_ids:
            first += f" (settings.json: {agy_default})"
    return dict(first=first, latest=alias_rows + lat_rows, older=old_rows)


def model_views(catalog=None, agy_default="", codex_default=""):
    """모델 목록 dict(비서 model_catalog.json) 또는 None(내장 목록) → 좌석별 view."""
    ag = (catalog or {}).get("agents") or {}
    out = {}
    for seat, src in (("claude", "claude"), ("codex", "codex"), ("gemini", "agy"), ("pplx", None)):
        ids, aliases = [], {}
        for mm in ((ag.get(src) or {}).get("models") or []) if src else []:
            if not isinstance(mm, dict) or not mm.get("id"):
                continue
            if seat == "gemini":
                if not re.match(r"^gemini", mm["id"], re.I):
                    continue                     # 다른 좌석과 계열이 겹치는 claude·gpt-oss 는 뺀다(4A 원칙)
                if mm.get("join") and mm.get("efforts"):
                    ids += [f"{mm['id']}-{e}" for e in mm["efforts"]]
                    continue
            ids.append(mm["id"])
            if mm.get("alias") and mm.get("target"):
                aliases[mm["id"]] = mm["target"]
        if not ids:
            ids = list(BUILTIN[seat])
        out[seat] = model_view(seat, ids, aliases, agy_default=agy_default, codex_default=codex_default)
    return out


# ================================================================== 입력 읽기 (M3·M9 — 읽기만)
TEXT_EXT = (".md", ".txt", ".markdown")


def read_text(path):
    """md·txt·docx·pdf·json(번역 산출물) → (텍스트, 오류)."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in TEXT_EXT:
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                return fh.read(), ""
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                x = z.read("word/document.xml").decode("utf-8", "replace")
            x = re.sub(r"</w:p>", "\n\n", x)
            return re.sub(r"<[^>]+>", "", x), ""
        if ext == ".pdf":
            try:
                import fitz                     # PyMuPDF
                with fitz.open(path) as doc:
                    return "\n\n".join(f"[p.{i + 1}]\n" + pg.get_text() for i, pg in enumerate(doc)), ""
            except ImportError:
                from pypdf import PdfReader
                rd = PdfReader(path)
                return "\n\n".join(f"[p.{i + 1}]\n" + (pg.extract_text() or "") for i, pg in enumerate(rd.pages)), ""
        if ext == ".json":
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            _t = (d.get("translated_text") or d.get("body") or d.get("text") or "") if isinstance(d, dict) else ""
            if not _t and _r5s_attach("more_text"):         # 회차 5S — 번역 산출물 꼴이 아닌 JSON 은 원문 그대로(끔 = 종전: 빈 글)
                return _read_any_text(path)
            return _t, ""
        if _r5s_attach("more_text"):                         # 회차 5S(12-20 ⑤) — 코드·svg·csv·yaml·html … 글 파일과 한글 hwpx(끔 = 종전: 지원하지 않는 형식)
            if os.path.basename(path).lower().startswith(".env"):   # .env 계열 이름은 넓힌 글 읽기로도 읽지 않는다(.env.yaml 같은 이름 포함)
                return "", "지원하지 않는 형식"
            if ext == ".hwpx":
                return _hwpx_text(path), ""
            if ext in MORE_TEXT_EXT:
                return _read_any_text(path)
    except Exception as e:
        return "", f"{type(e).__name__}: {e}"
    return "", "지원하지 않는 형식"


# ---------- 회차 5S — 첨부 형식 넓히기(값 칸 r5s.attach · 끔 = 위 종전 길 그대로)
MORE_TEXT_EXT = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".java", ".kt", ".kts", ".swift", ".go", ".rs", ".c", ".h", ".cc", ".cpp", ".hpp",
                 ".cs", ".rb", ".php", ".sh", ".bash", ".ps1", ".bat", ".cmd", ".sql", ".r", ".dart", ".lua", ".pl", ".html", ".htm", ".css",
                 ".scss", ".svg", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".csv", ".tsv", ".log", ".tex", ".bib", ".rst",
                 ".srt", ".vtt", ".diff", ".patch", ".jsonl", ".gradle", ".properties")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def _r5s_attach(name):
    try:
        return bool(_truthy(_cx().val("attach", name, default=False)))
    except Exception:
        return False


def _read_any_text(path):
    """글 파일 → (글, 오류) — UTF-8(BOM 포함) 먼저, 안 되면 CP949(옛 한글 csv·txt), 그래도 안 되면 깨진 글자를 바꿔 읽는다. NUL 이 있으면 바이너리로 본다."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if b"\x00" in raw[:4096]:
        return "", "지원하지 않는 형식(바이너리)"
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc), ""
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), ""


def _hwpx_text(path):
    """한글 hwpx(OWPML · zip) 본문 글 — Contents/section*.xml 의 문단(hp:p)·글(hp:t). 표·각주 글도 문서 순서대로 나온다(모양은 버림)."""
    import html as _html
    out = []
    with zipfile.ZipFile(path) as z:
        names = sorted((x for x in z.namelist() if re.match(r"(?i)^Contents/section\d+\.xml$", x)),
                       key=lambda x: int(re.search(r"(\d+)", os.path.basename(x)).group(1)))
        if not names:
            raise ValueError("hwpx 본문(Contents/section*.xml) 없음")
        for nm in names:
            x = z.read(nm).decode("utf-8", "replace")
            x = re.sub(r"<hp:lineBreak\s*/>", "\n", x)
            x = re.sub(r"<hp:tab\b[^>]*/>", "\t", x)
            x = re.sub(r"</hp:p>", "\n", x)
            x = re.sub(r"<[^>]+>", "", x)
            out.append(_html.unescape(x))
    t = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", t).strip() + "\n"


def hangul_ratio(s):
    s = re.sub(r"\s", "", s or "")
    if not s:
        return 0.0
    return sum(1 for c in s if "가" <= c <= "힣") / len(s)


CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")     # 줄바꿈·탭·CR 을 뺀 제어문자


def split_paras(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


def collect_inputs(files, folder):
    """→ dict(docs=[{path, text}], pairs=[{id, src, tgt, path}], pending=[사유], errors=[...]).
       짝 규칙 ① 폴더에 chunks/ 와 translated/ 가 있으면(번역 파이프라인 산출물) 같은 id 끼리 ② files 2개가 한쪽 비한글·
       한쪽 한글이면 원문·역문 — 빈 줄 문단 수가 같을 때만 문단 짝, 다르면 PENDING."""
    docs, pairs, pending, errors = [], [], [], []
    if folder:
        cdir, tdir = os.path.join(folder, "chunks"), os.path.join(folder, "translated")
        if os.path.isdir(cdir) and os.path.isdir(tdir):
            ids = sorted(f[:-5] for f in os.listdir(tdir) if f.endswith(".json"))
            for i in ids:
                sp, tp = os.path.join(cdir, i + ".json"), os.path.join(tdir, i + ".json")
                if not os.path.isfile(sp):
                    pending.append(f"{i}: 원문 chunks/{i}.json 없음 — 짝 못 지음")
                    continue
                try:
                    with open(sp, encoding="utf-8") as fh:
                        s = json.load(fh)
                    with open(tp, encoding="utf-8") as fh:
                        t = json.load(fh)
                except Exception as e:
                    errors.append(f"{i}: {type(e).__name__}")
                    continue
                src = s.get("body") or s.get("text") or ""
                tgt = (t.get("translated_text") or "") + ("\n\n" + "\n".join(
                    x.get("text", "") if isinstance(x, dict) else str(x) for x in t.get("footnotes_translated") or [])
                    if t.get("footnotes_translated") else "")
                pairs.append(dict(id=i, src=src, tgt=tgt, path=os.path.relpath(tp, folder)))
        else:
            for dp, _, fns in os.walk(folder):
                for fn in sorted(fns):
                    if os.path.splitext(fn)[1].lower() in TEXT_EXT + (".docx", ".pdf"):
                        files = list(files or []) + [os.path.join(dp, fn)]
    texts = []
    for p in files or []:
        t, err = read_text(p)
        if err:
            errors.append(f"{os.path.basename(p)}: {err}")
            continue
        texts.append((p, t))
    if len(texts) == 2 and not pairs:
        (pa, ta), (pb, tb) = texts
        ra, rb = hangul_ratio(ta), hangul_ratio(tb)
        if (ra < 0.2) != (rb < 0.2):
            (sp_, st), (tp_, tt) = ((pa, ta), (pb, tb)) if ra < rb else ((pb, tb), (pa, ta))
            ps, pt = split_paras(st), split_paras(tt)
            if len(ps) == len(pt):
                pairs += [dict(id=f"문단{i + 1}", src=a, tgt=b, path=os.path.basename(tp_)) for i, (a, b) in enumerate(zip(ps, pt))]
            else:
                pending.append(f"원문 문단 {len(ps)} ≠ 역문 문단 {len(pt)} — 짝 못 지음(문단 짝 PENDING)")
            docs.append(dict(path=tp_, text=tt))
            return dict(docs=docs, pairs=pairs, pending=pending, errors=errors)
    for p, t in texts:
        docs.append(dict(path=p, text=t))
    return dict(docs=docs, pairs=pairs, pending=pending, errors=errors)


# ================================================================== M9 뽑기
def _loc(text, pos):
    line = text.count("\n", 0, pos) + 1
    para = len(re.findall(r"\n\s*\n", text[:pos])) + 1
    pg = None
    for m in re.finditer(r"\[p\.(\d+)\]", text[:pos]):
        pg = m.group(1)
    return dict(줄=line, 문단=para, **({"쪽": pg} if pg else {}))


def _para_at(text, pos, cap=1200):
    s = text.rfind("\n\n", 0, pos)
    e = text.find("\n\n", pos)
    seg = text[(s + 2 if s >= 0 else 0):(e if e >= 0 else len(text))].strip()
    if len(seg) > cap:
        k = max(0, pos - (s + 2 if s >= 0 else 0) - cap // 2)
        seg = seg[k:k + cap]
    return seg


_NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(만|억|조)?\s*(%|퍼센트|원|달러|명|건|억|개|년|월|일|배|회)?")
_DATE_RE = re.compile(r"(?:19|20)\d{2}\s*(?:년|\.)\s*\d{1,2}\s*(?:월|\.)\s*\d{1,2}\s*(?:일|\.)?")
_QUOTE_RE = re.compile(r"“([^”]{15,300})”|\"([^\"\n]{15,300})\"|「([^」]{15,300})」")
_LAWLIKE = re.compile(r"(법|법률|령|규칙|협약|조약|의정서|협정|규정|고시|훈령)$")


def num_values(text):
    """수치 토큰 → 정규화 값 집합(쉼표 제거 · 만/억 환산)."""
    out = set()
    for m in _NUM_RE.finditer(text or ""):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        mult = {"만": 1e4, "억": 1e8, "조": 1e12}.get(m.group(2) or "", 1)
        out.add(round(v * mult, 6))
        out.add(round(v, 6))
    return out


def extract_items(doc_path, text, translation=False):
    """원고 한 편 → 항목 목록. 유형 = 사건번호·조문·조약·서지(DOI 포함)·수치·인용. 번역 역문은 수치·인용을 짝 대조로 돌린다."""
    items, seen = [], set()

    def add(typ, pos, frag, **kw):
        key = (typ, frag)
        if key in seen:
            return
        seen.add(key)
        items.append(dict(type=typ, file=doc_path, loc=_loc(text, pos), text=frag[:200],
                          context=_para_at(text, pos), **kw))
    for m in A("CASE_RE").finditer(text):
        add("사건번호", m.start(), m.group(1) + m.group(2) + m.group(3), key=m.group(1) + m.group(2) + m.group(3))
    for m, law, cands in statute_hits(text):           # 회차 5E — 띄어 쓴 긴 법령명 후보(법제처 DRF 로 확정)
        if not law or law in ("같은 법", "동법", "이 법", "법") or (law in ("법률", "령", "규칙") and len(cands) < 2):
            continue
        add("조문", m.start(), m.group(0).strip(), law=law, art=int(m.group(4)),
            branch=int(m.group(5)) if m.group(5) else None, law_cands=cands, ver=CLAW.marker(text, m.start(), m.end(), law))
    for m in TREATY_RE.finditer(text):
        frag = m.group(0).strip()
        if len(frag) >= 4:
            add("조약", m.start(), frag)
    for m in DOI_RE.finditer(text):
        # 다른 주소 속 경로(예: jstor.org/stable/10.2307/…)는 DOI 주장이 아니다 — doi.org·「doi:」 표기만 DOI 로(실호출 11-12 적발)
        tok = re.split(r"\s", text[max(0, m.start() - 200):m.start()])[-1]
        if "://" in tok and "doi" not in tok.lower():
            continue
        add("서지", m.start(), m.group(0).rstrip(".,;"), doi=m.group(0).rstrip(".,;"))
    for m in BIB_RE.finditer(text):
        add("서지", m.start(), m.group(0).strip())
    if not translation:
        for m in _DATE_RE.finditer(text):
            add("수치", m.start(), m.group(0).strip())
        for m in _NUM_RE.finditer(text):
            if m.group(3) or m.group(2) or "," in m.group(1):
                frag = m.group(0).strip()
                if re.fullmatch(r"(?:19|20)\d{2}\s*년", frag):
                    continue
                add("수치", m.start(), frag)
        for m in _QUOTE_RE.finditer(text):
            q = next(g for g in m.groups() if g)
            if _LAWLIKE.search(q.strip()):
                continue
            add("인용", m.start(), q.strip())
    return items


# ================================================================== M9 기계 검증
_DRF = "https://www.law.go.kr/DRF"


def _norm_law(s):
    return re.sub(r"[\s·ㆍ「」]+", "", s or "")


R5T_DEFAULT = {"law_history": {"enabled": True, "max_calls": 120, "event_dates": 2}, "law_dates": {"enabled": True, "max_items": 30}}


def r5t_conf(name):
    out = dict(R5T_DEFAULT.get(name) or {})
    blk = (load_protocol().get("r5t") or {}).get(name)
    if isinstance(blk, dict):
        out.update(blk)
    return out


def _art_ko(art, br):
    return f"제{art}조" + (f"의{br}" if br else "")


def _ver_ko(v):
    return f"{CLAW.show(v['ef'])} 시행 · 제{v['no']}호" if v.get("no") else f"{CLAW.show(v['ef'])} 시행"


def check_statutes(items, oc, cache=None, timeout=25):
    """조문 항목 → 법제처 DRF 로 법령·조문 존재 대조(시행 중인 판의 문언 · 회차 5T 부터 옛 조문은 그 당시 판으로).
       PASS = 가리킨 판(표시가 없으면 현행)에 그 조문 있음(뒷받침 여부는 정독 몫)
       WARN = 가리킨 판에 없음 · 표시가 없는데 현행에도 연혁에도 없음(오기 가능)
       machine None + old = 표시 없는 옛 조문(현행에 없고 연혁에 있음 · 「구」만 있어 판을 모름) — 적용 시점은 사람이 정한다
       machine None = 법령명을 못 찾음·조회 실패 → 좌석으로 넘김.
       항목 칸: ver = council_law.marker 의 판 표시 · events = 질문의 사건 날짜(그때 문언이 현행과 다르면 알린다)."""
    cache = cache if cache is not None else {}
    for it in items:
        if it["type"] != "조문" or not oc:
            continue
        law = re.sub(r"^\s*구\s+", "", it["law"])
        key = _norm_law(law)
        try:
            cands = [c for c in (it.get("law_cands") or [law]) if " 구 " not in " " + c] or [law]
            for cand in cands:                               # 회차 5E — 긴 법령명 후보를 긴 것부터 · 정확 일치가 나오면 그것으로 확정
                ck = _norm_law(cand)
                if ck not in cache:
                    _drf_law(cand, ck, oc, cache, timeout)
                if cache[ck].get("found"):
                    if ck != key:
                        it["law"], it["law_long"] = cache[ck]["name"], True
                        it["text"] = f"{cache[ck]['name']} {_art_ko(it['art'], it.get('branch'))}"
                    law, key = cand, ck
                    break
            if key not in cache:
                _drf_law(law, key, oc, cache, timeout)
            _judge_statute(it, cache[key], cands, law, oc, cache, timeout)
        except Exception as e:
            it["machine"] = None
            it["machine_note"] = f"법제처 조회 실패({type(e).__name__})"
            cache.setdefault(key + "#err", str(e).replace(oc, "[OC]")[:120])
    return items


def _judge_statute(it, c, cands, law, oc, cache, timeout):
    """찾은 법령(또는 폐지·개명된 이름) 하나와 조문 하나 → it 에 machine·machine_note·url·art_text."""
    art, br, ver, ko = it["art"], it.get("branch"), it.get("ver"), _art_ko(it["art"], it.get("branch"))
    hc = r5t_conf("law_history")
    hist_on, lim = _truthy(hc.get("enabled", True)), int(hc.get("max_calls") or 120)
    chars = int(r5k_conf("verify_bundle").get("art_chars") or 600)
    renamed = ""
    if not c.get("found"):
        old = CLAW.find_old_name(cands, oc, cache, timeout, lim) if hist_on and "cands" in c else None
        if not old:
            it["machine"] = None
            it["machine_note"] = "법제처에서 법령명 정확 일치 없음" + (f"(후보 {', '.join(c['cands'])})" if c.get("cands") else "")
            return
        if _norm_law(old["name"]) != _norm_law(it["law"]):
            it["law"], it["law_long"], it["text"] = old["name"], True, f"{old['name']} {ko}"
        renamed, lid, ttl, cur_txt = old["name"], old["lid"], None, None
    else:
        lid, ttl, cur_txt = c.get("lid"), c["arts"].get((art, br)), (c.get("txt") or {}).get((art, br))
    name = renamed or c["name"]
    url = f"https://www.law.go.kr/법령/{name}/{ko}"
    h = CLAW.History(lid, oc, cache, timeout, lim) if hist_on and lid else None

    def done(machine, note, text=None, **kw):
        it.update(machine=machine, machine_note=note, url=url, client="law_go_kr", **kw)
        if text:
            it["art_text"] = text
    ti = lambda t: f"({t})" if t else ""                     # noqa: E731
    if h and renamed and not (ver and ver["kind"] != "old"):   # 폐지·개명 전 이름 — 그 이름을 쓰던 마지막 판
        vs = [v for v in h.versions() if _norm_law(v["name"]) == _norm_law(renamed)]
        a = h.article(vs[-1], art, br)
        now = h.versions()[-1]["name"]
        tail = f"「{renamed}」은 {'지금 「' + now + '」' if _norm_law(now) != _norm_law(renamed) else '현행 법령에 없음'}"
        if a:
            return done("PASS", f"옛 법령 「{renamed}」({_ver_ko(vs[-1])}) {ko}{ti(a['title'])} 실재 · {tail}",
                        f"[{_ver_ko(vs[-1])} 판 「{renamed}」] {a['text'][:chars]}")
        return done("WARN", f"옛 법령 「{renamed}」 마지막 판({_ver_ko(vs[-1])})에 {ko} 없음 · {tail}")
    if h and ver and ver["kind"] != "old":                   # 판 표시가 있음 — 그 판으로
        v, a, alt, why = h.at(ver, art, br)
        if not v:
            return done("WARN" if ver["kind"] in ("before", "by") and "법제처 연혁에 없음" in why else None,
                        f"「{name}」 {why}" + (f" · 현행에는 {ko}{ti(ttl)} 있음" if ttl is not None else ""))
        if not a and alt:
            return done(None, _alt_note(alt, ko), f"[{_ver_ko(alt['v'])} 판] {alt['a']['text'][:chars]}", old=True)
        if not a:
            return done("WARN", f"당시 법령 「{v['name']}」({_ver_ko(v)})에 {ko} 없음" + (f" · 현행에는 {ko}{ti(ttl)} 있음" if ttl is not None else ""))
        cmp_ = (" · 현행에는 없음" if ttl is None else
                "" if not cur_txt or CLAW.same_text(a["text"][:len(cur_txt)], cur_txt) else f" · 현행 {ko}{ti(ttl)}와 문언이 다름")
        return done("PASS", f"당시 법령 「{v['name']}」({_ver_ko(v)}) {ko}{ti(a['title'])} 실재{cmp_}" + (f" · ⚠ {_alt_note(alt, ko)}" if alt else ""),
                    f"[{_ver_ko(v)} 판] {a['text'][:chars]}" + _alt_text(alt, chars))
    if h and ver:                                            # 「구」만 있음 — 현행과 다른 마지막 판
        got = h.last_seen(art, br, cur_txt) if ttl is None or cur_txt is None or len(cur_txt) < chars else h.last_seen(art, br, h.article(_cur_ver(h, c), art, br)["text"])
        if got:
            v, a, nx = got
            return done(None, f"「구」 판 표시가 없음 — 현행과 다른 마지막 판({_ver_ko(v)}) {ko}{ti(a['title'])}" + _until(h, nx) + " · 어느 때 법인지 개정일을 적을 것",
                        f"[{_ver_ko(v)} 판] {a['text'][:chars]}", old=True)
        if ttl is None:
            return done("WARN", f"법제처 현행·연혁 「{name}」 어디에도 {ko} 없음 — 오기 가능")
        return done("PASS", f"법제처 「{name}」 {ko}{ti(ttl)} 실재 · 「구」라고 했으나 문언이 바뀐 적 없음", cur_txt)
    if ttl is not None:
        note, text = f"법제처 현행 「{name}」 {ko}{ti(ttl)} 실재", cur_txt
        for d in (it.get("events") or []) if h and cur_txt else []:       # 사건 날짜 당시 문언
            if d >= (c.get("ef") or "0"):
                continue
            v, a, alt, _ = h.at(dict(kind="asof", d=d, no=""), art, br)
            if alt:
                note += f" · ⚠ 사건 날짜 {CLAW.show(d)} — {_alt_note(alt, ko)}"
                text += _alt_text(alt, chars)
            elif v and not a:
                note += f" · ⚠ 사건 날짜 {CLAW.show(d)} 당시 판({_ver_ko(v)})에는 {ko} 없음 — 적용 법령 확인"
            elif a and not CLAW.same_text(a["text"][:len(cur_txt)], cur_txt):
                note += f" · ⚠ 사건 날짜 {CLAW.show(d)} 당시 판({_ver_ko(v)})은 문언이 다름{ti(a['title'])} — 적용 법령 확인"
                text = f"{text} ‖ [{_ver_ko(v)} 판] {a['text'][:chars]}"
        return done("PASS", note, text)
    if not h:
        return done("WARN", f"법제처 현행 「{name}」 에 {ko} 없음 — 옛 조문·오기 가능(연혁 미확인)")
    for d in reversed(it.get("events") or []):               # 현행에 없음 — 사건 날짜 당시 판에 있으면 그 판으로
        v, a, alt, _ = h.at(dict(kind="asof", d=d, no=""), art, br)
        if alt and alt["a"]:
            return done(None, f"현행에는 없는 옛 조문 · 사건 날짜 {CLAW.show(d)} — {_alt_note(alt, ko)}",
                        f"[{_ver_ko(alt['v'])} 판] {alt['a']['text'][:chars]}", old=True)
        if a:
            return done("PASS", f"사건 날짜 {CLAW.show(d)} 당시 법령 「{v['name']}」({_ver_ko(v)}) {ko}{ti(a['title'])} 실재 · 현행에는 없음 — 옛 조문임을 적을 것"
                        + (f" · ⚠ {_alt_note(alt, ko)}" if alt else ""), f"[{_ver_ko(v)} 판] {a['text'][:chars]}")
    got = h.last_seen(art, br)
    if got:
        v, a, nx = got
        return done(None, f"현행에는 없는 옛 조문 — 「{v['name']}」({_ver_ko(v)}) {ko}{ti(a['title'])}" + _until(h, nx) + " · 적용 시점 확인",
                    f"[{_ver_ko(v)} 판] {a['text'][:chars]}", old=True)
    return done("WARN", f"법제처 현행·연혁 「{name}」 어디에도 {ko} 없음 — 오기 가능")


def _until(h, nx):
    if not nx:
        return ""
    x = h.ahead(nx, nx["ef"])
    return (f" · {CLAW.show(nx['ef'])} 시행 판부터 없거나 바뀜"
            + (f"(⚠ {CLAW.show(x['ef'])} 시행 개정이 앞당겨 실렸을 수 있음 — 부칙 확인)" if x else ""))


def _alt_note(alt, ko):
    """시행 전 개정의 문언이 앞당겨 실린 판 — 어느 쪽도 단정하지 않는다."""
    v, a, x = alt["v"], alt["a"], alt["x"]
    return (f"법제처 자료에는 {CLAW.show(x['ef'])} 시행 개정(제{x['no']}호)의 문언이 앞당겨 실렸을 수 있음 — 그 앞 판({_ver_ko(v)})에는 {ko}"
            + ((f"({a['title']})" if a["title"] else "") + " 다른 문언이 있음" if a else " 없음") + " · 부칙 확인")


def _alt_text(alt, chars):
    return f" ‖ [{_ver_ko(alt['v'])} 판] {alt['a']['text'][:chars]}" if alt and alt["a"] else ""


def _cur_ver(h, c):
    return next((v for v in h.versions() if v["mst"] == c.get("mst") and v["ef"] == c.get("ef")), h.versions()[-1])


def _drf_law(law, key, oc, cache, timeout=25):
    """법령명 하나 → cache[key](found · name · mst · lid · ef · arts · txt) — 현행 판. 본문은 시행일을 붙여 받는다
       (회차 5T — MST 만 주면 시행 중인 문언과 다를 수 있다: 상법 현행 11개 조 · 12-24 실측). 「삭제」된 조는 없는 조로 본다."""
    url = f"{_DRF}/lawSearch.do?" + urllib.parse.urlencode(
        {"OC": oc, "target": "law", "type": "XML", "display": "100", "query": law})
    with urllib.request.urlopen(url, timeout=timeout) as r:
        root = ET.fromstring(r.read())
    if root.tag != "LawSearch":
        raise ValueError("결과 블록 없음")
    rows = list(root.iter("law"))
    nm = lambda e: e.findtext("법령명한글") or ""               # noqa: E731
    ex = [e for e in rows if _norm_law(nm(e)) == key and (e.findtext("현행연혁코드") or "현행") == "현행"] or \
         [e for e in rows if _norm_law(nm(e)) == key]
    if not ex:
        cache[key] = dict(err="", found=False, cands=[nm(e) for e in rows[:3]])
        return cache[key]
    mst, ef = ex[0].findtext("법령일련번호") or "", (ex[0].findtext("시행일자") or "").strip()
    q = {"OC": oc, "target": "eflaw", "type": "XML", "MST": mst, "efYd": ef} if re.fullmatch(r"\d{8}", ef) else \
        {"OC": oc, "target": "law", "type": "XML", "MST": mst}
    with urllib.request.urlopen(f"{_DRF}/lawService.do?" + urllib.parse.urlencode(q), timeout=60) as r:
        lroot = ET.fromstring(r.read())
    if lroot.tag != "법령":
        raise ValueError("법령 본문 아님")
    txt = law_article_texts(lroot, int(r5k_conf("verify_bundle").get("art_chars") or 600))     # 회차 5K — 조문 원문(같은 호출)
    arts = {}
    for u in lroot.iter("조문단위"):
        if (u.findtext("조문여부") or "조문").strip() != "조문":
            continue
        no = (u.findtext("조문번호") or "").strip()
        br = (u.findtext("조문가지번호") or "").strip()
        k = (int(no) if no.isdigit() else no, int(br) if br.isdigit() else None)
        if CLAW.is_deleted(txt.get(k)):
            continue
        arts[k] = (u.findtext("조문제목") or "").strip()
    cache[key] = dict(err="", found=True, name=nm(ex[0]), mst=mst, lid=(ex[0].findtext("법령ID") or "").strip(), ef=ef, arts=arts, txt=txt)
    return cache[key]


def check_law_dates(texts, oc, cache, timeout=25):
    """{좌석: 글} 의 「○○법은 2016. 5. 29. 공포 · 2016. 11. 30. 시행」 → [dict(key, seats, state, note)] — 법제처 연혁의 공포일·공포번호·시행일과 대조.
       법령명이 확인되지 않은 것은 항목으로 만들지 않는다(「방법은 … 시행」 같은 헛걸림)."""
    c = r5t_conf("law_dates")
    if not oc or not _truthy(c.get("enabled", True)):
        return []
    lim = int(r5t_conf("law_history").get("max_calls") or 120)
    out = {}
    for seat, t in texts.items():
        for it in CLAW.date_claims(t, _LAW_WORDS_RE)[:int(c.get("max_items") or 30)]:
            try:
                hit = None
                for cand in it["names"]:
                    ck = _norm_law(cand)
                    if ck not in cache:
                        _drf_law(cand, ck, oc, cache, timeout)
                    if cache[ck].get("found"):
                        hit = dict(name=cache[ck]["name"], lid=cache[ck].get("lid"))
                        break
                if not hit and len(it["names"]) == 1:
                    hit = CLAW.find_old_name(it["names"], oc, cache, timeout, lim)
                if not hit or not hit.get("lid"):
                    continue
                key = f"{hit['name']} {CLAW.show(it['d'])}" + (f" 제{it['no']}호" if it["no"] else "") + f" {it['what']}"
                if key not in out:
                    st, note = CLAW.check_date(CLAW.History(hit["lid"], oc, cache, timeout, lim), it)
                    out[key] = dict(kind="법령 날짜", key=key, seats=[], state=st, note=note)
                out[key]["seats"].append(seat)
            except Exception as e:
                cache.setdefault("#date_err", type(e).__name__)
    for x in out.values():
        x["seats"] = list(dict.fromkeys(x["seats"]))
    return list(out.values())


def check_cases(items, oc, mcpdir=""):
    nos = [it["key"] for it in items if it["type"] == "사건번호"]
    if not nos:
        return items
    res = A("lookup_cases")(nos, oc, mcpdir) if (oc or mcpdir) else {}
    for it in items:
        if it["type"] != "사건번호":
            continue
        r = res.get(it["key"])
        if not r:
            it.update(machine=None, machine_note="사건번호 조회 경로 없음")
            continue
        st = r["status"]
        url = (f"https://www.law.go.kr/DRF/lawService.do?target={r.get('kind', 'prec')}&ID={r['id']}" if r.get("id") else "")
        note = f"{st} · {r.get('route') or ''} · {r.get('date') or ''} {r.get('court') or ''} {r.get('note') or ''}".strip()
        if st == "확인":
            it.update(machine="PASS", machine_note=note, url=url, client="law_go_kr")
        elif st == "미발견":
            it.update(machine="FAIL", machine_note=note, url=url, client="law_go_kr")
        else:                                 # 미확인·조회실패 → 좌석으로
            it.update(machine=None, machine_note=note)
    return items


def check_dois(items, timeout=15):
    for it in items:
        if it.get("doi") is None:
            continue
        try:
            with urllib.request.urlopen("https://doi.org/api/handles/" + urllib.parse.quote(it["doi"], safe="/"),
                                        timeout=timeout) as r:
                d = json.load(r)
            if d.get("responseCode") == 1:
                it.update(machine="PASS", machine_note="doi.org 핸들 실재(서지 존재만)", url="https://doi.org/" + it["doi"],
                          client="doi.org")
            else:
                it.update(machine=None, machine_note=f"doi.org 응답 {d.get('responseCode')}")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                it.update(machine="FAIL", machine_note="doi.org 핸들 없음(404)", url="https://doi.org/" + it["doi"],
                          client="doi.org")
            else:
                it.update(machine=None, machine_note=f"doi.org 조회 실패 HTTP {e.code}")
        except Exception as e:
            it.update(machine=None, machine_note=f"doi.org 조회 실패({type(e).__name__})")
    return items


def check_pair_numbers(pair):
    """역문의 수치가 원문 수치 집합에 있는가 — 없으면 의심(수치변경 후보) 목록."""
    sv = num_values(pair["src"])
    sus = []
    for m in _NUM_RE.finditer(pair["tgt"]):
        try:
            v = float(m.group(1).replace(",", "")) * {"만": 1e4, "억": 1e8, "조": 1e12}.get(m.group(2) or "", 1)
        except ValueError:
            continue
        if round(v, 6) not in sv and round(float(m.group(1).replace(",", "")), 6) not in sv:
            frag = m.group(0).strip()
            if frag not in sus:
                sus.append(frag)
    return sus


# ================================================================== 좌석 호출 (M3·M9)
def seat_call(job, key, prompt, phase, label=""):
    """좌석 1회 호출 → (ok, out, meta). 앱의 엔진 어댑터를 그대로 쓴다(Codex 는 작업 폴더 없음 = read-only)."""
    rp = (job.get("_replay") or {}).get(key) if phase == "m3" else None
    if rp is not None:                                  # 회차 5G — M3 시험 경로(track=TEST · features.replay) — 저장된 지적 표(좌석 호출 0)
        out = rp.get("output") or ""
        if label and out.lstrip().startswith(f"## {label}"):
            out = out.lstrip()[len(f"## {label}"):].lstrip("\n")
        A("_meta_begin")()
        A("_CALL").meta.update(model=rp.get("model") or "", replayed=True)
        A("_CALL").meta["notes"].append(f"재사용 — run {rp.get('run')} 의 좌석 답(시험 경로 · 좌석 호출 0 · 원 소요 {rp.get('sec')}초)")
        meta = A("call_meta")()
        ok = bool(rp.get("ok"))
        job.setdefault("seat_calls", []).append(dict(
            at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key, model=meta.get("model") or "",
            effort="", sec=0.0, ok=ok, review_phase=phase, label=(label or "") + "(재사용)", chars_in=len(prompt),
            chars_out=len(out), replayed=True))
        with A("LOCK"):
            r = job["results"][key]
            r["output"] = (r.get("output") or "") + (f"\n\n## {label}\n\n" if label else "") + out
            r["meta"] = meta
            r.setdefault("_oks", []).append(ok)
        return ok, out, meta
    lim = int((job.get("limits") or {}).get("seat_calls") or 20)
    with A("LOCK"):
        n = job.setdefault("_calls_n", 0)
        if n >= lim:
            job.setdefault("limit_hit", []).append(f"좌석 호출 상한 {lim}회 도달 — {key} {label} 생략")
            return False, "[상한 도달 — 호출 생략]", {}
        job["_calls_n"] = n + 1
    prompt = seat_prompt(job, key, prompt)              # 회차 5J — 큰 첨부·문서는 좌석 길대로(파일 전문 · Perplexity 나눠 줄임)
    # 제어문자(NUL 등) 제거 — PDF 추출본의 \x00 이 agy 표준입력을 그 자리에서 끊었다(실호출 11-12 17:46 · Gemini 가 「원문이 잘렸다」)
    prompt = CTRL_RE.sub("", prompt)
    ctx = A("RunCtx")(job["id"], f"{key}:{phase}:{n}")
    job.setdefault("_ctx", {})[f"{key}:{phase}:{n}"] = ctx
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    t0 = time.time()
    cfg = dict((job.get("cfg") or {}).get(key) or {})
    adir = attach_seat_dir(job, key)
    if adir:
        cfg["_attach_dir"] = adir
    try:
        ok, out = A("call_engine")(key, prompt, job.get("timeout", 1800), cfg, job)     # 회차 5C — 좌석 자동 전환 포함
    except Exception as e:
        ok, out = False, f"[어댑터 예외] {type(e).__name__}: {e}"
    meta = A("call_meta")()
    if meta.get("partial_input"):
        note_fit(job, key, meta["partial_input"])
    A("_CALL").ctx = None
    sec = round(time.time() - t0, 1)
    job.setdefault("seat_calls", []).append(dict(
        at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key,
        model=meta.get("model") or "", effort=cfg.get("effort", ""), sec=sec, ok=bool(ok),
        review_phase=phase, label=label, chars_in=len(prompt), chars_out=len(out or "")))
    with A("LOCK"):
        r = job["results"][key]
        r["output"] = (r.get("output") or "") + (f"\n\n## {label}\n\n" if label else "") + (out or "")
        r["sec"] = round(r.get("sec", 0) + sec, 1)
        r["meta"] = meta
        r.setdefault("_oks", []).append(bool(ok))
    return ok, out or "", meta


def _seat_finish(job, key):
    with A("LOCK"):
        r = job["results"][key]
        if r.get("late"):                                   # 회차 5D — 늦어 제외된 좌석: 판정·seat_<좌석>.md 를 바꾸지 않고 _late.md 로만
            oks = r.pop("_oks", [])
            late_out, late_sec = r.get("output") or "", r.get("sec", 0)
        else:
            late_out = None
    if late_out is not None:
        save_late(job, key, any(oks), late_out, late_sec)
        return
    with A("LOCK"):
        r = job["results"][key]
        oks = r.pop("_oks", [])
        r["status"] = "done" if oks and all(oks) else ("partial" if any(oks) else "error")
        r["usable"] = any(oks)
        r["end"] = time.time()
        cfg = (job.get("cfg") or {}).get(key) or {}
        r["badge"] = A("result_badge")(key, cfg, r.get("meta") or {})
        r["model_check"] = A("seat_model_check")(key, cfg, r.get("meta") or {}, r["status"])   # 회차 5B-1
        if r["model_check"]["match"] == "불일치":
            r["fallback"] = True
    seat_early(job, key)                                    # 회차 5C — 좌석 답을 검증·종합 전에 run 폴더로


def _parallel(job, fn, late=False):
    """좌석 병렬 실행. late=True 면 회차 5D 늦은 좌석 상한 — 나머지 좌석이 다 끝난 뒤 상한(초)을 넘긴 좌석은 기다리지 않는다
       (그 좌석은 「⏱ 늦어 제외」 · 결과 판정에서 뺌 · 답이 나중에 와도 종합에는 넣지 않음)."""
    ths = {k: threading.Thread(target=fn, args=(k,), daemon=True) for k in job["engines"]}
    for th in ths.values():
        th.start()
    if not late:
        for th in ths.values():
            th.join()
        return
    ends = {}
    while True:
        alive = [k for k, th in ths.items() if th.is_alive()]
        now = time.time()
        for k, th in ths.items():
            if not th.is_alive():
                ends.setdefault(k, now)
        if not alive:
            return
        if len(alive) < len(ths):
            waited = now - max(ends.values())
            gone = [(k, late_cap_sec(job, k)) for k in alive]
            if all(cap and waited >= cap for _, cap in gone):
                for k, cap in gone:
                    line = late_line(k, waited, cap)
                    with A("LOCK"):
                        job.setdefault("late", []).append(dict(seat=k, waited=round(waited, 1), cap=cap, line=line))
                        r = job["results"][k]
                        r.update(late=True, usable=False, status="partial", end=now,
                                 output=(r.get("output") or "") + f"\n\n[{line}]")
                    A("_log")(f"[{job['id']}] {line}")
                return
        time.sleep(0.5)


# ------------------------------------------------------------------ M3 교차 검수
M3_HEAD = "| 위치 | 유형 | 심각도 | 지적 | 원문 구절 | 근거 |"


def m3_worker(job):
    md = mode_def("M3")
    inp = job.pop("_m3_inp", None) or collect_inputs(job.get("files") or [], job.get("folder") or "")
    job["phase"] = "answer"
    if job.get("_m3_body") is not None:                 # 회차 5J — api_ask 가 미리 만든 문서 블록·좌석 대체(council_ask 응답부터 경고)
        body = job.pop("_m3_body")
    else:
        body, infos, subs = m3_attach(job, inp["docs"], job.get("engines") or [])
        job["attach_info"], job["_attach_subs"] = infos, subs
    if not body:
        job["error"] = "읽을 문서 없음 — " + "; ".join(inp["errors"] + inp["pending"])
    prompt = guide_head(job) + (md.get("role") or "") + "\n" + (("[검수 기준]\n" + job["criteria"] + "\n\n") if job.get("criteria") else "") + \
        "출력 형식(엄수): 마크다운 표 하나 — " + M3_HEAD + " (유형 = 사건번호·조문·조약·서지·수치·인용·논리·형식 중 하나 · 심각도 = 상·중·하).\n\n" + \
        "\n\n".join(body)

    def one(k):
        if body:
            seat_call(job, k, prompt, "m3", "교차 검수")
        _seat_finish(job, k)
    _parallel(job, one, late=True)
    issues = []
    for k in job["engines"]:
        out = (job["results"][k].get("output") or "")
        for cells in table_rows(out):
            if len(cells) < 4 or cells[0] in ("위치",) or cells[3] in ("지적",):
                continue
            cells += [""] * (6 - len(cells))
            url = (re.search(r"https?://[^\s)|]+", cells[5]) or [""])[0]
            issues.append(make_issue(job, k, norm_type(cells[1]), cells[3] + (f" — 원문: «{cells[4]}»" if cells[4] else ""),
                                     target={"file": os.path.basename((inp["docs"] or [{"path": ""}])[0]["path"]),
                                             "위치": cells[0]},
                                     severity=norm_sev(cells[2]),
                                     evidence={"url": url, "면·조": "", "client": k}, verdict="WARN"))
    # 회차 5D(Q1) — 교차 반박 1바퀴: 좌석마다 다른 좌석 지적(이름 가림 A·B)을 보고 틀린·근거 없는 지적 · 자기 지적 철회·수정 · 남는 이견
    if feature_on(job, "rebut") and not job.get("cancel") and level_of(job) == "deep":     # 회차 5F — 반박 1바퀴는 심화 검토만
        ready = [k for k in job["engines"] if job["results"][k].get("usable") and not job["results"][k].get("late")]
        texts, by_seat = issues_numbered(issues)
        texts = {k: (texts.get(k) or "지적 없음") for k in ready}
        job["phase"] = "rebut"
        run_rebut(job, texts, "issues")
        issues += rebut_issues(job, by_seat)
        job.setdefault("stages", []).append(dict(name="M3 교차 반박 1바퀴", ran="실행" if job.get("rebut") else "생략",
                                                 sec=job.get("rebut_sec", 0),
                                                 note=job.get("rebut_skip") or f"좌석 {len(job.get('rebut') or {})} · 반박 지적 "
                                                 f"{sum(1 for x in issues if x.get('review_phase') == 'rebut')}건"))
    job["issues"] = issues
    by = {}
    for x in issues:
        if x.get("review_phase") == "rebut":
            continue
        by.setdefault(x["seat"], []).append(x)
    lines = [f"# M3 교차 검수 결과 — {', '.join(os.path.basename(d['path']) for d in inp['docs'])}", "",
             f"> 작성 회사 {job.get('author_company') or '모름'} → 검수 좌석 {', '.join(_seat_label(k) for k in job['engines'])} · "
             "판정 = 좌석 의견(원문 대조 전) → 전부 WARN · 상태 「제기」 · 대상 파일은 고치지 않았다 · 조정 바퀴 0회(5B — 제기까지)", "",
             "| 좌석 | 이견 수 | 상 | 중 | 하 |", "|---|---:|---:|---:|---:|"]
    for k in job["engines"]:
        xs = by.get(k, [])
        lines.append(f"| {_seat_label(k)} | {len(xs)} | " + " | ".join(str(sum(1 for x in xs if x['severity'] == s)) for s in "상중하") + " |")
    reb = job.get("rebut") or {}
    base = [x for x in issues if x.get("review_phase") != "rebut"]
    if reb:                                             # 회차 5D — 반박 칸(다툼 = 다른 좌석이 틀렸다/근거 없다 · 철회·수정 = 제기 좌석 스스로)
        lines += ["", "## 이견 목록(교차 반박 1바퀴 뒤)", "", "| # | 좌석 | 위치 | 유형 | 심각도 | 지적 | 반박 |",
                  "|---|---|---|---|---|---|---|"]
    else:
        lines += ["", "## 이견 목록", "", "| # | 좌석 | 위치 | 유형 | 심각도 | 지적 |", "|---|---|---|---|---|---|"]
    for i, x in enumerate(sorted(base, key=lambda x: "상중하".index(x["severity"])), 1):
        row = (f"| {i} | {_seat_label(x['seat'])} | {x['target'].get('위치', '')} | {x['type']} | {x['severity']} | "
               + x["claim"].replace("|", "/").replace("\n", " ")[:300] + " |")
        if reb:
            tag = " · ".join(([f"다툼({', '.join(_seat_label(s) for s in x['rebut_by'])})"] if x.get("rebut_by") else [])
                             + ([f"스스로 {x['rebut_self']}"] if x.get("rebut_self") else [])) or "—"
            row += " " + tag.replace("|", "/") + " |"
        lines.append(row)
    if reb:
        split = [(k, s) for k, r in reb.items() for s in r.get("split") or []]
        still = [x for x in base if x.get("rebut_by") and not x.get("rebut_self")]
        lines += ["", "## 판단이 갈린 항목(반박 뒤에도 갈린 것만)", ""]
        if not still and not split:
            lines.append("- 없음")
        for x in still:
            lines.append(f"- {x['id']} {_seat_label(x['seat'])} 지적 — 다툼 {', '.join(_seat_label(s) for s in x['rebut_by'])}: "
                         + x["claim"].replace("\n", " ")[:200])
        for k, s in split:
            lines.append(f"- ({_seat_label(k)}) " + relabel_refs(s, k, reb.get(k, {}).get("letters") or {}, by).replace("\n", " ")[:300])
        wd = [x for x in base if (x.get("rebut_self") or "").startswith("철회")]
        lines += ["", f"> 반박 1바퀴: 좌석 {len(reb)} · 반박 지적 {sum(len(r.get('rows') or []) for r in reb.values())}건 · "
                  f"철회 {len(wd)}건 · 반박 원문 = run 폴더 rebut_<좌석>.md"]
    if inp["errors"] or inp["pending"]:
        lines += ["", "## 읽지 못한 입력", ""] + [f"- {e}" for e in inp["errors"] + inp["pending"]]
    job["final_md"] = "\n".join(lines) + "\n"
    if level_of(job) == "deep" and reb and r5g_on(job, "m3_synth") and not job.get("cancel"):     # 회차 5G(3-1) — 반박 뒤 짧은 검수 종합
        try:
            job["final_md"] = insert_before(job["final_md"], "\n## 이견 목록", m3_synth(job, base))
        except Exception as e:
            job["final_md"] += f"\n> ⚠ 검수 종합 실패({type(e).__name__}: {str(e)[:200]})\n"
    lv = level_of(job)                                  # 회차 5F — 검토(반박 없음) · 심층 검토(지적 목록 토의 + 재판부식 종합)
    if lv == "review":
        job["final_md"] += "\n> ⓘ 검토(빠른 판단) — 교차 반박 없음 · 중요·어려운 결정은 심층 검토\n"
    elif lv == "intensive" and not job.get("cancel") and any(job["results"][k].get("usable") for k in job["engines"]):
        try:
            job["final_md"] += m3_level_after(job, [x for x in issues if x.get("review_phase") != "rebut"])
        except Exception as e:
            job["final_md"] += f"\n> ⚠ 심층 검토 실패({type(e).__name__}: {str(e)[:200]})\n"


# ------------------------------------------------------------------ M9 사실 검수
M9_ITEM_HEAD = "| 항목 | 판정 | 유형 | 지적 | 근거 |"
PPLX_ROLE_M9 = ("[Perplexity 좌석의 몫 — 근거·출처 찾기] 아래 항목의 사건번호·조문·서지가 실재하는지 웹에서 찾아라. "
                "찾은 공식 출처 URL 을 근거 칸에 적고, 찾지 못하면 판정 칸에 「확인불가」. 실재를 확인했으면 「문제없음」, "
                "다르게 적혀 있으면 「의심」. 판정은 원문·기계 대조가 정한다(다수결 금지) — 너의 답은 단서다.")
M9_PAIR_HEAD = "| 짝 | 유형 | 원문 구절 | 역문 구절 | 지적 | 심각도 |"


def _gate_known(paths):
    """gate_reports — 이미 판정한 게이트 보고에 나온 사건번호·조문 문자열(넘겨받고 다시 하지 않는다)."""
    known = {}
    for p in paths or []:
        t, err = read_text(p)
        if err:
            continue
        for no in A("extract_case_numbers")(t):
            known.setdefault(("사건번호", no), os.path.basename(p))
        for m in STATUTE_RE.finditer(t):
            known.setdefault(("조문", m.group(0).strip()), os.path.basename(p))
    return known


def m9_worker(job):
    md = mode_def("M9")
    lim_items = int((job.get("limits") or {}).get("items") or 300)
    inp = collect_inputs(job.get("files") or [], job.get("folder") or "")
    job["phase"] = "extract"
    items = []
    translation = bool(inp["pairs"])
    for d in inp["docs"]:
        items += extract_items(d["path"], d["text"], translation=False)
    for pr in inp["pairs"]:
        for it in extract_items(pr["path"], pr["tgt"], translation=True):
            it["pair"] = pr["id"]
            it["loc"] = dict(짝=pr["id"], **it["loc"])
            items.append(it)
    if len(items) > lim_items:
        job.setdefault("limit_hit", []).append(f"항목 상한 {lim_items}개 도달 — {len(items)}개 중 앞 {lim_items}개만")
        items = items[:lim_items]
    known = _gate_known(job.get("gate_reports") or [])
    for it in items:
        g = known.get((it["type"], it.get("key") or it["text"]))
        if g:
            it.update(machine="SKIP", machine_note=f"게이트 보고 {g} 에서 판정됨 — 넘겨받음(다시 하지 않음)")
    # ② 기계 검증 먼저
    job["phase"] = "verify"
    oc = A("law_oc_value")(job.get("cfg"))
    mcpdir = ((job.get("cfg") or {}).get("claude") or {}).get("mcpdir", "")
    todo = [it for it in items if it.get("machine") != "SKIP"]
    check_cases(todo, oc, mcpdir)
    if oc:
        check_statutes(todo, oc)
    else:
        for it in todo:
            if it["type"] == "조문":
                it.update(machine=None, machine_note="법제처 OC 없음 — 조문 기계 대조 경로 없음(WARN)")
    check_dois(todo)
    # 번역 짝 — 기계 FAIL 이어도 원문에 같은 표기가 있으면 번역 환각이 아니다(원문 자체의 표기) → WARN 으로 낮추고 사유를 적는다
    srcs = {pr["id"]: pr["src"] for pr in inp["pairs"]}
    for it in todo:
        if it.get("pair") and it.get("machine") == "FAIL" and it["text"] in srcs.get(it["pair"], ""):
            it.update(machine="WARN", machine_note=it.get("machine_note", "") + " · 원문에도 같은 표기 — 번역 환각 아님(원문 자체 확인 필요)")
    pair_sus = {pr["id"]: check_pair_numbers(pr) for pr in inp["pairs"]}
    for it in todo:
        it.setdefault("machine", None)
    # ③ 좌석 — 기계로 안 된 항목만 · 문단·항목만(파일 통째 금지)
    for i, it in enumerate(items, 1):
        it["id"] = f"M9-{i:03d}"
    seat_items = [it for it in items if it.get("machine") is None]
    batches, cur, size = [], [], 0
    for it in seat_items:
        blk = (f"[항목 {it['id']}] 유형: {it['type']} · 위치: {json.dumps(it['loc'], ensure_ascii=False)}\n"
               f"문단: «{it['context']}»\n구절: «{it['text']}»" + (f"\n기계 조회 메모: {it['machine_note']}" if it.get("machine_note") else ""))
        if cur and (size + len(blk) > 12000 or len(cur) >= 25):
            batches.append(cur)
            cur, size = [], 0
        cur.append(blk)
        size += len(blk)
    if cur:
        batches.append(cur)
    pbatches, cur, size = [], [], 0
    for pr in inp["pairs"]:
        hint = (f"\n기계 대조 — 원문에서 찾지 못한 역문 수치: {', '.join(pair_sus[pr['id']][:20])}" if pair_sus[pr["id"]] else "")
        blk = f"[짝 {pr['id']}]{hint}\n<원문>\n{pr['src'][:14000]}\n</원문>\n<역문>\n{pr['tgt'][:14000]}\n</역문>"
        if cur and size + len(blk) > 24000:
            pbatches.append(cur)
            cur, size = [], 0
        cur.append(blk)
        size += len(blk)
    if cur:
        pbatches.append(cur)
    job["phase"] = "answer"
    head = (md.get("role") or "") + "\n출력 형식(엄수): 마크다운 표 하나 — " + M9_ITEM_HEAD + \
        " (판정 = 문제없음·의심·오류·확인불가 · 근거 = 직접 연 URL·조문·면, 없으면 빈칸). 항목 ID 를 그대로 써라.\n\n"
    phead = (md.get("role_translation") or "") + "\n출력 형식(엄수): 마크다운 표 하나 — " + M9_PAIR_HEAD + \
        " (유형 = 누락·추가·수치변경·부정반전·고유명사 · 심각도 = 상·중·하). 문제가 없으면 「지적 없음」 한 줄.\n\n"

    proh = (load_protocol().get("pplx_role_m9") or PPLX_ROLE_M9).strip() + "\n\n"

    def one(k):
        if k == "pplx":                 # 회차 5B-1 — Perplexity 의 몫 = 근거·출처 찾기(번역 짝 대조는 하지 않는다)
            for i, b in enumerate(batches, 1):
                seat_call(job, k, proh + head + "\n\n".join(b), "m9", f"근거·출처 찾기 {i}/{len(batches)}")
            _seat_finish(job, k)
            return
        for i, b in enumerate(pbatches, 1):
            seat_call(job, k, phead + "\n\n".join(b), "m9", f"번역 짝 대조 {i}/{len(pbatches)}")
        for i, b in enumerate(batches, 1):
            seat_call(job, k, head + "\n\n".join(b), "m9", f"항목 대조 {i}/{len(batches)}")
        _seat_finish(job, k)
    _parallel(job, one)
    # ④ 판정 — 다수결 금지: 기계(원문·공식 출처)만 PASS/FAIL · 좌석 의견 = WARN(지적) / PENDING(지적 없음·무응답)
    byid = {it["id"]: it for it in items}
    issues, pair_flags = [], {}
    for k in job["engines"]:
        out = job["results"][k].get("output") or ""
        for cells in table_rows(out):
            cells += [""] * (6 - len(cells))
            if re.fullmatch(r"M9-\d{3}", cells[0]):
                it = byid.get(cells[0])
                if not it:
                    continue
                verdict_txt = cells[1]
                it.setdefault("seat_notes", []).append(f"{_seat_label(k)}: {verdict_txt} — {cells[3]}".strip(" —"))
                if any(w in verdict_txt for w in ("의심", "오류")):
                    it.setdefault("flagged_by", []).append(k)
                    url = (re.search(r"https?://[^\s)|]+", cells[4]) or [""])[0]
                    issues.append(make_issue(job, k, it["type"], f"{it['text']} — {cells[3]}",
                                             target={"file": os.path.basename(it["file"]), "위치": it["loc"]},
                                             severity="상" if "오류" in verdict_txt else "중",
                                             evidence={"url": url, "면·조": "", "client": k}, verdict="WARN"))
            elif cells[0].startswith(("page_", "문단")) or any(cells[0] == p["id"] for p in inp["pairs"]):
                if cells[1] in ("유형",) or "지적 없음" in " ".join(cells):
                    continue
                typ = {"누락": "번역누락", "추가": "번역추가", "수치변경": "수치변경", "수치": "수치변경",
                       "부정반전": "부정반전", "부정": "부정반전", "고유명사": "고유명사"}.get(cells[1].replace(" ", ""), norm_type(cells[1]))
                pair_flags.setdefault(cells[0], []).append(k)
                issues.append(make_issue(job, k, typ, f"{cells[4]} — 원문 «{cells[2][:200]}» / 역문 «{cells[3][:200]}»",
                                         target={"file": next((p["path"] for p in inp["pairs"] if p["id"] == cells[0]), ""),
                                                 "위치": {"짝": cells[0]}},
                                         severity=norm_sev(cells[5]), evidence={"url": "", "면·조": cells[0], "client": k},
                                         verdict="WARN"))
    for it in items:
        m = it.get("machine")
        if m in ("PASS", "FAIL", "SKIP"):
            it["verdict"] = m
        elif m == "WARN":
            it["verdict"] = "WARN"
        elif it.get("flagged_by"):
            it["verdict"] = "WARN"
        else:
            it["verdict"] = "PENDING"
        if m in ("FAIL", "WARN"):
            issues.append(make_issue(job, "기계(" + (it.get("client") or "법제처") + ")", it["type"],
                                     f"{it['text']} — {it.get('machine_note', '')}",
                                     target={"file": os.path.basename(it["file"]), "위치": it["loc"]},
                                     severity="상" if m == "FAIL" else "중",
                                     evidence={"url": it.get("url", ""), "면·조": "", "client": it.get("client", "")},
                                     verdict=m))
    pair_rows = []
    for pr in inp["pairs"]:
        fl = pair_flags.get(pr["id"], [])
        pair_rows.append(dict(id=pr["id"], verdict="WARN" if fl else "PENDING", by=fl, sus=pair_sus[pr["id"]]))
    job["issues"] = issues
    job["items_n"] = len(items) + len(pair_rows)
    cnt = {v: sum(1 for it in items if it["verdict"] == v) + sum(1 for p in pair_rows if p["verdict"] == v)
           for v in ("PASS", "FAIL", "WARN", "PENDING", "SKIP")}
    L = [f"# M9 사실 검수 — 항목 표", "",
         f"> 입력: {', '.join(job.get('files') or []) or job.get('folder')} · 작성 회사 {job.get('author_company') or '모름'} → 좌석 "
         f"{', '.join(_seat_label(k) for k in job['engines'])} · 대상 파일은 고치지 않았다(읽기만).",
         "> 판정 규칙: 다수결 금지 — 원문·공식 출처(법제처·doi.org)로 확인된 것만 PASS/FAIL · 좌석이 지적하면 WARN · 지적 없음·무응답 = PENDING "
         "(좌석 의견은 원문 확인이 아니다). 조문 PASS = 현행 법령에 그 조문이 있다는 뜻(뒷받침 여부는 정독 몫). 사건번호 PASS = 실재(판시 내용 대조 아님).", "",
         "| 판정 | 건수 |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in cnt.items()] + [""]
    if job.get("limit_hit"):
        L += ["**상한 도달**: " + " · ".join(job["limit_hit"]), ""]
    if inp["pending"] or inp["errors"]:
        L += ["## 짝·읽기 미완(PENDING)", ""] + [f"- {x}" for x in inp["pending"] + inp["errors"]] + [""]
    if pair_rows:
        L += ["## 번역 짝(원문↔역문)", "", "| 짝 | 판정 | 원문에 없는 역문 수치(기계) | 제기 좌석 |", "|---|---|---|---|"]
        for p in pair_rows:
            L.append(f"| {p['id']} | {p['verdict']} | {', '.join(p['sus'][:12]) or '—'} | {', '.join(_seat_label(k) for k in p['by']) or '—'} |")
        L.append("")
    L += ["## 항목", "", "| # | 위치 | 유형 | 원문 | 판정 | 근거 URL·면 | 제기 좌석 |", "|---|---|---|---|---|---|---|"]
    for it in items:
        loc = " · ".join(f"{k} {v}" for k, v in it["loc"].items())
        ev = (it.get("url") or "") + ((" — " + it["machine_note"]) if it.get("machine_note") else "")
        L.append(f"| {it['id']} | {os.path.basename(it['file'])} {loc} | {it['type']} | {it['text'][:120].replace('|', '/')} | "
                 f"{it['verdict']} | {ev.replace('|', '/')[:200]} | {', '.join(_seat_label(k) for k in it.get('flagged_by', [])) or '—'} |")
    sl = [it for it in items if it.get("seat_notes")]
    if sl:
        L += ["", "## 좌석 의견(원문 확인 아님)", ""]
        for it in sl:
            L.append(f"- {it['id']}: " + " / ".join(n.replace("\n", " ")[:200] for n in it["seat_notes"]))
    job["items_md"] = "\n".join(L) + "\n"
    issues_n = len(issues)
    job["final_md"] = (f"# M9 사실 검수 요약\n\n- 항목 {len(items)}개 + 번역 짝 {len(pair_rows)}개 · "
                       + " · ".join(f"{k} {v}" for k, v in cnt.items()) + f"\n- 이견(issues.jsonl) {issues_n}건 · 좌석 호출 "
                       f"{len(job.get('seat_calls') or [])}회\n- 항목 표 = items.md\n"
                       + ("- 상한 도달: " + " · ".join(job["limit_hit"]) + "\n" if job.get("limit_hit") else ""))


def mode_worker(job):
    """M3·M9 작업 스레드 — 끝나면 앱의 _finish(answers 내부기록 · Drive 사본 · run 폴더)."""
    t0 = time.time()
    try:
        (m3_worker if job["mode"] == "M3" else m9_worker)(job)
    except Exception as e:
        job["error"] = f"{type(e).__name__}: {e}"
        A("_log")(f"[{job['id']}] {job['mode']} 예외 — {job['error']}")
        for k in job.get("engines") or []:
            if job["results"][k].get("status") == "running":
                job["results"][k].update(status="error", output=(job["results"][k].get("output") or "") + f"\n[예외] {job['error']}")
    job.setdefault("stages", []).append(dict(name=f"{job['mode']} {mode_def(job['mode']).get('name', '')}", ran="실행",
                                             sec=round(time.time() - t0, 1),
                                             note=f"좌석 호출 {len(job.get('seat_calls') or [])}회 · 이견 {len(job.get('issues') or [])}건"))
    A("_finish")(job)


# ================================================================== 회차 5C — 이견 판정 · 측정 · 중간 결과 · Perplexity 부분 입력 · 좌석 전환
#   ① 이견 판정은 issues.jsonl(원본)을 고치지 않고 같은 run 폴더 resolutions.jsonl 에 덧붙인다 — 같은 이견의 뒤 줄이 현재 상태.
#      색인(index.jsonl)에도 ev="resolve" 줄을 덧붙인다(끝 줄 다음). 「누가(by) · 언제(at) · 왜(why)」를 한 줄에 함께 남긴다.
#   ② stats = 색인 + run 폴더(meta·issues·resolutions)만 읽어 모드·트랙·좌석·이견 채택률 표를 만든다(언어모델 0).
#   ③ 중간 결과 = 좌석이 끝나는 대로 seat_<좌석>.md 를 run 폴더에 먼저 쓴다(run_finish 가 끝에 같은 이름으로 다시 쓴다).
#   ④ Perplexity 부분 입력 = 상한을 넘으면 「질문 + 첨부 목록 + 각 문서 앞부분」만 보내고 그 사실을 어디에나 적는다.
RES_STATES = {"채택": "채택", "기각": "기각", "보류": "보류",
              "adopt": "채택", "adopted": "채택", "accept": "채택", "accepted": "채택",
              "reject": "기각", "rejected": "기각", "hold": "보류", "defer": "보류", "deferred": "보류"}
RES_WHY_MAX = 120
RES_ALL = ("전부", "all", "*")
_RES_LOCK = threading.Lock()


def load_issues(run_dir):
    out = []
    try:
        with open(os.path.join(run_dir, "issues.jsonl"), encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def load_resolutions(run_dir):
    """resolutions.jsonl → {이견 id: 최신 판정 줄}(덧붙인 차례 = 시간 차례 · 뒤 줄이 이긴다)."""
    cur = {}
    try:
        with open(os.path.join(run_dir, "resolutions.jsonl"), encoding="utf-8") as fh:
            for ln in fh:
                try:
                    x = json.loads(ln)
                except ValueError:
                    continue
                if x.get("issue"):
                    cur[x["issue"]] = x
    except OSError:
        pass
    return cur


def _issue_key(x, i):
    return x.get("id") or f"#{i:04d}"


def issue_states(run_dir, issues=None, claim_cap=600):
    """이견마다 현재 상태 — n(issues.jsonl 줄 차례 · 1부터) · id · 좌석 · 유형 · 심각도 · 좌석 판정 · 내용 · 상태(제기/채택/기각/보류)
       · 이유 · 판정한 곳 · 시각."""
    issues = load_issues(run_dir) if issues is None else issues
    res = load_resolutions(run_dir)
    out = []
    for i, x in enumerate(issues, 1):
        r = res.get(_issue_key(x, i)) or {}
        out.append(dict(n=i, id=_issue_key(x, i), seat=x.get("seat", ""), type=x.get("type", ""),
                        severity=x.get("severity", ""), verdict=x.get("verdict", ""),
                        claim=str(x.get("claim", ""))[:claim_cap], target=x.get("target") or {},
                        evidence=x.get("evidence") or {},
                        status=r.get("status") or x.get("status") or "제기", why=r.get("why", ""),
                        by=r.get("by") or {}, at=r.get("at", ""),
                        **{k: x[k] for k in ("kind", "settled", "settled_by") if x.get(k)}))     # 회차 5K — 종류·가려짐(칸 추가만)
    return out


def res_counts(states):
    c = {"n": len(states), "채택": 0, "기각": 0, "보류": 0}
    for s in states:
        if s.get("status") in c:
            c[s["status"]] += 1
    c["미정"] = c["n"] - c["채택"] - c["기각"] - c["보류"]
    return c


def res_label(c):
    """「이견 n(채택 a · 기각 r · 미정 u)」 — 보류가 있으면 끼운다."""
    if not c or not c.get("n"):
        return "이견 0"
    mid = f"채택 {c['채택']} · 기각 {c['기각']}" + (f" · 보류 {c['보류']}" if c.get("보류") else "") + f" · 미정 {c['미정']}"
    return f"이견 {c['n']}({mid})"


def _norm_caller(by):
    by = by if isinstance(by, dict) else ({"window": str(by)} if by else {})
    return {k: str(by[k])[:80] for k in ("track", "round", "window", "host", "via") if by.get(k)}


def resolve(run_id, which, status, why, by=None, cfg=None):
    """이견 판정 덧붙이기(입구 3개 — MCP council_resolve · council.py resolve · POST /api/resolve 가 모두 여기로).
       which = 번호(1부터 · issues.jsonl 줄 차례)·이견 id 의 목록, 또는 「전부」. 없는 run·번호·잘못된 상태·이유 = ValueError(400).
       원본 issues.jsonl 은 고치지 않는다 — resolutions.jsonl 과 색인에 덧붙이기만."""
    rid = str(run_id or "").strip()
    if not re.fullmatch(r"[0-9a-f]{6,16}", rid):
        raise ValueError(f"run_id 꼴이 아님 — {rid!r}")
    d = find_run(rid, cfg)
    if not d:
        raise ValueError(f"없는 run — {rid}")
    st = RES_STATES.get(str(status or "").strip()) or RES_STATES.get(str(status or "").strip().lower())
    if not st:
        raise ValueError(f"상태는 채택·기각·보류 중 하나 — 받은 값 {status!r}")
    why = re.sub(r"\s+", " ", str(why or "")).strip()
    if not why:
        raise ValueError("이유가 필요합니다(120자 이내 — 누가·언제·왜 중 「왜」)")
    if len(why) > RES_WHY_MAX:
        raise ValueError(f"이유는 {RES_WHY_MAX}자 이내 — 받은 길이 {len(why)}자")
    issues = load_issues(d)
    if not issues:
        raise ValueError(f"이 run 에는 이견(issues.jsonl)이 없습니다 — {rid}")
    keys = [_issue_key(x, i) for i, x in enumerate(issues, 1)]
    if isinstance(which, (str, int)):
        which = [str(which)] if str(which).strip().lower() in RES_ALL else [w for w in re.split(r"[,\s]+", str(which)) if w]
    which = list(which or [])
    if not which:
        raise ValueError("이견 번호 목록 또는 「전부」가 필요합니다")
    if any(str(w).strip().lower() in RES_ALL for w in which):
        picks = list(range(1, len(issues) + 1))
    else:
        picks, bad = [], []
        for w in which:
            s = str(w).strip()
            if re.fullmatch(r"\d+", s) and 1 <= int(s) <= len(issues):
                picks.append(int(s))
            elif s in keys:
                picks.append(keys.index(s) + 1)
            elif re.fullmatch(r"#\d{1,4}", s) and f"{rid}#{int(s[1:]):04d}" in keys:
                picks.append(keys.index(f"{rid}#{int(s[1:]):04d}") + 1)
            else:
                bad.append(s)
        if bad:
            raise ValueError(f"없는 이견 번호 {', '.join(bad[:5])} — 이 run 의 이견은 1~{len(issues)}")
        picks = sorted(set(picks))
    by = _norm_caller(by)
    at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    prev = load_resolutions(d)
    rows = [dict(schema=1, run_id=rid, issue=keys[n - 1], n=n, status=st, why=why, by=by, at=at,
                 prev=(prev.get(keys[n - 1]) or {}).get("status") or issues[n - 1].get("status") or "제기")
            for n in picks]
    with _RES_LOCK:
        with open(os.path.join(d, "resolutions.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    _index_append(dict(ev="resolve", run_id=rid, at=at, status=st, why=why, by=by,
                       ids=[r["issue"] for r in rows], n=picks), cfg)
    try:                                                  # 회차 5O(2-3) — 좌석 성적표 원장에 그 run 의 좌석 칸 덧붙임(run 폴더 밖 · 덧붙이기만)
        import council_scores
        council_scores.append_resolve(d, [dict(r, seat=issues[r["n"] - 1].get("seat") or "") for r in rows], cfg)
    except Exception:
        pass
    c = res_counts(issue_states(d, issues))
    return dict(run_id=rid, run_dir=d, applied=len(rows), status=st, why=why, by=by, at=at, numbers=picks,
                counts=c, label=res_label(c))


def _median(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _fmt_sec(x):
    if x is None:
        return "—"
    return f"{x / 60:.1f}분" if x >= 90 else f"{x:.0f}초"


def _loc_key(x):
    t = x.get("target") or {}
    loc = re.sub(r"\s+", "", str(t.get("위치") or t.get("loc") or ""))[:60]
    return (str(t.get("file") or ""), loc, x.get("type") or "")


def stats(since="", cfg=None, write=True, today=None):
    """측정(계획 §7) — 모드별·트랙별 호출 수 · 소요 중앙값 · 좌석별 실패율 · 이견 채택률 · 좌석별 「혼자 잡은 채택 이견」.
       색인과 run 폴더만 읽는다. write=True 면 <볼트>/_state/council/stats_<날짜>.md 로 쓴다(.tmp → 교체)."""
    since = (since or "").strip()
    if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
        raise ValueError(f"since 는 YYYY-MM-DD — 받은 값 {since!r}")
    rows = [r for r in read_index(cfg) if not str(r.get("run_id", "")).startswith("ans:")
            and (not since or (r.get("started_at") or r.get("at") or "")[:10] >= since)]
    by_mode, by_track, seat_n, seat_fail, switches = {}, {}, {}, {}, 0
    tot = {"n": 0, "채택": 0, "기각": 0, "보류": 0}
    solo = {}
    for r in rows:
        e = r.get("end") or {}
        for key, bucket in ((r.get("mode") or "모름", by_mode), ((r.get("caller") or {}).get("track") or "모름", by_track)):
            b = bucket.setdefault(key, {"n": 0, "sec": [], "끝": 0})
            b["n"] += 1
            if e.get("sec"):
                b["sec"].append(float(e["sec"]))
            if e.get("state") == "끝":
                b["끝"] += 1
        for k, v in (e.get("seats") or {}).items():
            seat_n[k] = seat_n.get(k, 0) + 1
            if v == "FAIL":
                seat_fail[k] = seat_fail.get(k, 0) + 1
        switches += len(e.get("switch") or [])
        d = os.path.join(runs_root(cfg), r["run_dir"]) if r.get("run_dir") else ""
        if not d or not os.path.isdir(d):
            continue
        sts = issue_states(d)
        c = res_counts(sts)
        for k in tot:
            tot[k] += c[k]
        locs = {}
        for s in sts:
            locs.setdefault(_loc_key(s), set()).add(s["seat"])
        for s in sts:
            if s["status"] == "채택" and locs.get(_loc_key(s)) == {s["seat"]}:
                solo[s["seat"]] = solo.get(s["seat"], 0) + 1
    tot["미정"] = tot["n"] - tot["채택"] - tot["기각"] - tot["보류"]
    judged = tot["채택"] + tot["기각"]
    today = today or datetime.date.today().strftime("%Y%m%d")
    L = [f"# 합의부 측정 — {today[:4]}-{today[4:6]}-{today[6:]}" + (f" (since {since})" if since else ""), "",
         f"> 색인 `{index_path(cfg)}` · run {len(rows)}건(옛 answers 기록 제외) · 언어모델 호출 0 · 생성 `council.py stats`(회차 5C)", "",
         "## 모드별", "", "| 모드 | 호출 수 | 끝 | 소요 중앙값 |", "|---|---:|---:|---:|"]
    for k in sorted(by_mode):
        b = by_mode[k]
        L.append(f"| {k} | {b['n']} | {b['끝']} | {_fmt_sec(_median(b['sec']))} |")
    L += ["", "## 트랙별(부른 곳)", "", "| 트랙 | 호출 수 | 소요 중앙값 |", "|---|---:|---:|"]
    for k in sorted(by_track, key=lambda k: -by_track[k]["n"]):
        b = by_track[k]
        L.append(f"| {k} | {b['n']} | {_fmt_sec(_median(b['sec']))} |")
    L += ["", "## 좌석별", "", "| 좌석 | 참여 | FAIL | 실패율 | 혼자 잡은 채택 이견 |", "|---|---:|---:|---:|---:|"]
    for k in sorted(set(seat_n) | set(solo)):
        n = seat_n.get(k, 0)
        f = seat_fail.get(k, 0)
        L.append(f"| {_seat_label(k)} | {n} | {f} | {(f / n * 100 if n else 0):.0f}% | {solo.get(k, 0)} |")
    L += ["", "## 이견", "",
          f"- 제기 {tot['n']} · 채택 {tot['채택']} · 기각 {tot['기각']} · 보류 {tot['보류']} · 미정 {tot['미정']}",
          "- 채택률(판정한 것 중 채택 ÷ (채택+기각)) = " + (f"{tot['채택'] / judged * 100:.0f}%" if judged else "— (판정 0)"),
          f"- 좌석 전환(⚠) {switches}회",
          "- 「혼자 잡은 채택 이견」 = 채택된 이견 중 같은 run 에서 같은 (파일 · 위치 · 유형)을 다른 좌석이 제기하지 않은 것(계획 §7).",
          "- ★판정을 적지 않은 이견은 「미정」으로 남는다 — 합의부 답으로 결정했으면 `council_resolve` 로 채택·기각을 적는다.", ""]
    md = "\n".join(L)
    path = ""
    if write:
        path = os.path.join(os.path.dirname(os.path.normpath(runs_root(cfg))), f"stats_{today}.md")
        write_atomic(path, md)
    return dict(md=md, path=path, runs=len(rows), issues=tot, adopt_rate=(round(tot["채택"] / judged, 3) if judged else None),
                by_mode={k: {"n": v["n"], "median_sec": _median(v["sec"])} for k, v in by_mode.items()},
                by_track={k: {"n": v["n"], "median_sec": _median(v["sec"])} for k, v in by_track.items()},
                seats={k: {"n": seat_n.get(k, 0), "fail": seat_fail.get(k, 0), "solo_adopted": solo.get(k, 0)}
                       for k in set(seat_n) | set(solo)}, switches=switches)


SEAT_HEAD_CAP = 4000


def seat_early(job, k):
    """좌석이 끝나는 대로 seat_<좌석>.md 를 run 폴더에(검증·종합보고서를 기다리지 않는다). 실패해도 질의는 계속."""
    d = job.get("run_dir")
    r = (job.get("results") or {}).get(k) or {}
    if not d or r.get("status") in (None, "running"):
        return ""
    p = os.path.join(d, f"seat_{k}.md")
    try:
        write_atomic(p, f"# {_seat_label(k)} — {V5.get(r.get('status'), 'PENDING')} · {r.get('sec', 0)}초 · 중간 저장(검증·종합 전)\n\n"
                        f"{r.get('output') or ''}\n")
    except Exception:
        return ""
    return p


def seat_answers(job, cap=SEAT_HEAD_CAP):
    """status 용 — 끝난 좌석의 답(앞 cap 자) · 글자 수 · 전문 경로 · 좌석 5값. 진행 중 좌석은 넣지 않는다."""
    out = {}
    d = job.get("run_dir") or ""
    for k in job.get("engines") or []:
        r = (job.get("results") or {}).get(k) or {}
        if r.get("status") in (None, "running"):
            continue
        o = r.get("output") or ""
        p = os.path.join(d, f"seat_{k}.md") if d else ""
        out[k] = dict(status=V5.get(r.get("status"), "PENDING"), chars=len(o), head=o[:cap], truncated=len(o) > cap,
                      path=(p if p and os.path.isfile(p) else ""), sec=r.get("sec", 0))
    return out


PPLX_INPUT_CAP = 40000          # 11-18 실측(5C STEP 4): 44,000자 = 10문서 전부 · 58,000자 = 7/10(약 4.1~4.6만 자에서 잘림)
_DOC_HEAD_RE = re.compile(r"^=== (?:문서|첨부): (.+?) ===$", re.M)      # 회차 5D — M1·M2 첨부 머리도(5C 는 M3 꼴만 알아봤다)


def pplx_fit(prompt, cap=PPLX_INPUT_CAP):
    """Perplexity 입력 상한 — 넘으면 「질문(머리) + 첨부 목록 + 각 문서 앞부분」만(문서 머리 「=== 문서: … ===」를 알아본다 ·
       없으면 앞부분만). 반환 (보낼 글, 정보 dict 또는 None). 조용히 자르지 않는다 — 머리 첫 줄에 「부분 입력」을 적는다."""
    n = len(prompt or "")
    if not cap or n <= cap:
        return prompt, None
    ms = list(_DOC_HEAD_RE.finditer(prompt))
    tag = "[Perplexity 부분 입력 — 전체 {n:,}자 중 {m:,}자(상한 {cap:,}자) · 각 문서 앞부분만 · 전문은 다른 좌석이 받았다]\n\n"
    room = cap - len(tag.format(n=n, m=cap, cap=cap)) - 20
    if ms:
        pre = prompt[:ms[0].start()]
        docs = []
        for i, mm in enumerate(ms):
            end = ms[i + 1].start() if i + 1 < len(ms) else len(prompt)
            docs.append((mm.group(0), mm.group(1), prompt[mm.end():end].strip("\n")))
        listing = "[첨부 목록 — 받은 문서 전부]\n" + "\n".join(f"- {nm} ({len(b):,}자)" for _, nm, b in docs) + "\n\n"
        if len(pre) > room // 3:
            pre = pre[:room // 3] + "\n…(질문 앞부분까지)\n\n"
        budget = room - len(pre) - len(listing) - sum(len(h) + 60 for h, _, _ in docs)
        left, alloc = max(0, budget), {}
        rest = sorted(range(len(docs)), key=lambda i: len(docs[i][2]))
        while rest:                                   # 짧은 문서는 전문 · 남는 몫을 긴 문서에 고루(물 채우기)
            share = left // len(rest)
            i = rest[0]
            if len(docs[i][2]) <= share:
                alloc[i] = len(docs[i][2])
                left -= alloc[i]
                rest.pop(0)
            else:
                for j in rest:
                    alloc[j] = share
                rest = []
        parts, per_doc = [], []
        for i, (h, nm, b) in enumerate(docs):
            k = alloc.get(i, 0)
            parts.append(f"{h}\n{b[:k]}" + (f"\n…(앞 {k:,}자까지 — 전체 {len(b):,}자 · Perplexity 입력 상한)" if len(b) > k else ""))
            per_doc.append(dict(name=re.sub(r"\s+\([\d,]+자[^)]*\)$", "", nm), sent=min(k, len(b)), orig=len(b)))   # 회차 5J — 문서별 받은 글자
        body = pre + listing + "\n\n".join(parts)
    else:
        per_doc = []
        keep = room - 80
        body = prompt[:keep] + f"\n\n…(앞 {keep:,}자까지 — 전체 {n:,}자 · Perplexity 입력 상한)"
    body = body[:room]
    out = tag.format(n=n, m=len(body), cap=cap) + body
    return out, dict(total=n, sent=len(body), cap=cap, docs=len(ms), per_doc=per_doc,
                     line=f"Perplexity 부분 입력 — {n:,}자 중 {len(body):,}자(상한 {cap:,}자)")


# ================================================================== 회차 5D — 답 품질·속도(전후 비교로 채택)
#   ① 교차 반박 1바퀴(Q1) — 좌석 답이 모두 오면 각 좌석에 「다른 좌석 답(이름 가림 A·B·C) + 자기 답」을 주고
#      ①틀렸거나 근거 없는 주장 ②자기 답에서 고칠 것 ③그래도 갈리는 점을 짧게 받는다(1바퀴만 · 계획 §3 「조정 최대 2바퀴」 안).
#      M2 계열은 검증대장과 나란히 돈다(총 소요를 늘리지 않으려고 — Q4-3). 지적은 issues.jsonl 새 항목(review_phase=rebut).
#   ② 근거 대조표(Q2) — 종합보고서 끝 「주장별 근거 대조표」 · 기계 검증 = 법제처 사건번호 · DRF 조문 · doi.org(5B M9 경로 재사용) ·
#      그 밖 = 「미검증」 · 결론이 기대는 주장 중 미검증·FAIL 이 있으면 결론 머리 「⚠ 근거 미확인 n건」 · result 의 unverified_n.
#   ③ 지시문 공통 4줄(Q3) — 좌석 지시문·종합 지시문 머리.
#   ④ 첨부 발췌 재사용(Q4-1) — 같은 파일(SHA-256)은 한 번 뽑은 발췌를 <볼트>/_state/council/cache/ 에 두고 다시 쓴다
#      (M1·M2 첨부 = 파일당 앞 2만 자 발췌가 쓰이는 길만 · M3·M9 는 종전대로 원문 전문).
#   ⑤ 늦은 좌석 상한(Q4-2) — 나머지 좌석이 다 끝난 뒤 기다리는 시간 상한 · 넘으면 그 좌석 없이 다음 단계 · 「⏱ <좌석> 늦어 제외 — n초」.
#   켬·끔 = protocol.yaml 「r5d」 블록(모드별). 호출자는 /api/ask 「features」 로 이번 질의만 덮을 수 있다(전후 비교용).
#   좋아지지 않은 기능은 설정으로 끄고 코드는 남긴다(지시서 5D 6-4). M1(빠른 질의)·자동 생략 대상의 반박은 늘 끔(1-3).
FEATURES = ("rebut", "evidence", "guide", "attach_cache", "late_cap")
R5D_DEFAULT = {        # protocol.yaml 에 r5d 블록이 없을 때(보급용 옛 규약) — 전부 끔(종전 동작)
    "rebut": {"enabled": {}, "answer_cap": 3000, "out_cap": 1500, "timeout": 600},
    "evidence": {"enabled": {}, "max_rows": 15},
    "guide": {"enabled": {}},
    "attach_cache": {"enabled": {}},
    "late_cap": {"enabled": {}, "sec": {}, "deep_factor": 2},
}


def r5d_conf(name):
    blk = ((load_protocol().get("r5d") or {}).get(name))
    out = dict(R5D_DEFAULT.get(name) or {})
    if isinstance(blk, dict):
        out.update(blk)
    return out


def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "on", "yes", "켬")
    return bool(v)


def feature_on(job, name):
    """기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5d.<기능>.enabled.<모드>(없으면 default) ③끔.
       반박은 M1·자동 생략 대상에서 늘 끔(1-3)."""
    mode = (job.get("mode") or "M1").upper()
    if name == "rebut" and (mode == "M1" or job.get("auto_skipped")):
        return False
    ov = job.get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    qf = job.get("qf_features") or {}                  # 회차 5J — 품질 우선 기본값(호출자 값 다음 · 규약 앞)
    if name in qf:
        return _truthy(qf[name])
    en = r5d_conf(name).get("enabled")
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def features_snapshot(job):
    return {f: feature_on(job, f) for f in FEATURES}


# ---------- ③ 지시문 공통 4줄
GUIDE_LINES = (
    "[답하는 방식 — 공통 4줄]\n"
    "1. 모르면 모른다고 쓴다. 추정한 것은 그 문장 앞에 「추정」이라고 밝힌다.\n"
    "2. 사건번호·조문·서지(저자·제목·연도·DOI)는 직접 확인한 것만 그대로 쓰고, 확인하지 못한 것은 뒤에 「확인 필요」를 붙인다.\n"
    "3. 결론을 먼저 쓰고, 근거는 번호([1], [2] …)로 달아 결론 뒤에 모은다.\n"
    "4. 질문이 번호 목록으로 된 판단 묶음이면 번호마다 따로 답한다(빠뜨리는 번호 없이 · 질문의 번호를 그대로).\n\n")


def guide_head(job):
    return GUIDE_LINES if feature_on(job, "guide") else ""


# ---------- ④ 첨부 발췌 재사용
def cache_dir(cfg=None):
    return os.path.join(os.path.dirname(os.path.normpath(runs_root(cfg))), "cache")


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cached_extract(path, cap=20000, use_cache=True, cfg=None):
    """첨부 1개 → (발췌, 오류, 정보). 발췌 = read_text 의 앞 cap 자. use_cache 면 SHA-256 으로 cache/<sha>_<cap>.txt 를 먼저 본다.
       정보 = name · sha16 · hit · chars · bytes · ms(이 파일을 준비하는 데 든 시간)."""
    t0 = time.time()
    info = dict(name=os.path.basename(path), sha16="", hit=False, chars=0, bytes=0, ms=0, cached=bool(use_cache))
    try:
        info["bytes"] = os.path.getsize(path)
    except OSError:
        pass
    cp = ""
    if use_cache:
        try:
            sha = _sha256(path)
            info["sha16"] = sha[:16]
            cp = os.path.join(cache_dir(cfg), f"{sha}_{cap}.txt")
            if os.path.isfile(cp):
                with open(cp, encoding="utf-8") as fh:
                    t = fh.read()
                info.update(hit=True, chars=len(t), ms=round((time.time() - t0) * 1000, 1))
                return t, "", info
        except Exception as e:                      # 캐시는 덤 — 실패하면 종전대로 읽는다
            info["cache_err"] = type(e).__name__
            cp = ""
    t, err = read_text(path)
    t = (t or "")[:cap]
    if cp and not err:
        try:
            write_atomic(cp, t)
        except Exception as e:
            info["cache_err"] = type(e).__name__
    info.update(chars=len(t), ms=round((time.time() - t0) * 1000, 1))
    return t, err, info


# ---------- ① 교차 반박 1바퀴
_SELF_NAME_RE = re.compile(r"\b(?:Claude|ChatGPT|Codex|Gemini|Perplexity|Antigravity|sonar[\w.\-]*|gpt-[\w.\-]+|claude-[\w.\-]+|"
                           r"gemini-[\w.\-]+)\b|클로드|챗GPT|챗지피티|코덱스|제미나이|퍼플렉시티", re.I)


def mask_names(s):
    """반박 입력 — 좌석 이름 가림: 머리 인용 줄(좌석 전환·부분 입력·지정≠실제 표시)을 빼고 엔진·모델 이름을 「[좌석]」으로."""
    s = re.sub(r"(?m)^>.*\n?", "", s or "")
    return _SELF_NAME_RE.sub("[좌석]", s)


REBUT_HEAD_M2 = "| 답 | 주장(짧게) | 문제(틀림 / 근거 없음) | 근거(URL·사건번호·조문·서지 — 없으면 빈칸) |"
REBUT_HEAD_M3 = "| 지적 번호 | 문제(틀림 / 근거 없음) | 근거(URL·사건번호·조문·서지 — 없으면 빈칸) |"


def rebut_prompt(job, me, texts, kind="answer"):
    """좌석 me 에게 줄 반박 지시문 → (지시문, {좌석: 글자}). kind = answer(M2 계열 · 답 글) / issues(M3 · 번호 붙은 지적 목록)."""
    c = r5d_conf("rebut")
    cap, out_cap = int(c.get("answer_cap") or 3000), int(c.get("out_cap") or 1500)
    others = [k for k in texts if k != me]
    letters = {k: "ABCDEFG"[i] for i, k in enumerate(others)}
    q = job.get("criteria") if kind == "issues" else job.get("question")
    q = (q or job.get("question") or "").strip()
    qhead = q[:2500] + (f"\n…(질문 이하 {len(q) - 2500:,}자 생략 — 첨부 전문은 이미 받았다)" if len(q) > 2500 else "")
    parts = []
    for k in others:
        t = mask_names(texts[k]).strip()
        if kind == "issues":
            t = re.sub(r"(?m)^내-(\d+)", lambda m, L=letters[k]: f"{L}-{m.group(1)}", t)
        parts.append(f"### 답 {letters[k]}\n" + t[:cap] + (f"\n…(이하 {len(t) - cap:,}자 생략)" if len(t) > cap else ""))
    mine = mask_names(texts[me]).strip()
    mine = mine[:cap * 2] + (f"\n…(이하 {len(mine) - cap * 2:,}자 생략)" if len(mine) > cap * 2 else "")
    if kind == "issues":
        task = ("[교차 반박 1바퀴] 같은 문서를 다른 검수자들도 검수했다(이름을 가리고 A·B 로 적었다). 아래 지적 목록과 너의 지적 목록을 보고 "
                f"짧게 세 가지만 답하라 — 전체 {out_cap:,}자 이내 · 새 조사는 꼭 필요한 것만.\n\n"
                "## ① 다른 검수자의 지적 중 틀렸거나 근거 없는 것\n" + REBUT_HEAD_M3 + " (지적 번호는 「A-3」 꼴 그대로). 없으면 「없음」.\n"
                "## ② 내 지적에서 고칠 것\n- 「내-2 철회 — 이유」 또는 「내-2 수정 — 고친 내용」 한 줄씩(없으면 「없음」).\n"
                "## ③ 그래도 갈리는 점\n- 쟁점 한 줄 · 누가 어떻게 보는지(없으면 「없음」).\n\n")
        body = "[다른 검수자 지적 — 이름 가림]\n" + "\n\n".join(parts) + "\n\n[너의 지적]\n" + mine
    else:
        task = ("[교차 반박 1바퀴] 같은 질문에 다른 좌석들이 낸 답(이름을 가리고 A·B·C 로 적었다)과 너의 답이 있다. "
                f"짧게 세 가지만 답하라 — 전체 {out_cap:,}자 이내 · 새 조사는 꼭 필요한 것만.\n\n"
                "## ① 다른 답에서 틀렸거나 근거 없는 주장\n" + REBUT_HEAD_M2 + ". 없으면 「없음」.\n"
                "## ② 내 답에서 고칠 것\n- 한 줄씩(없으면 「없음」).\n"
                "## ③ 그래도 갈리는 점\n- 쟁점 한 줄 · 어느 답이 어떻게 보는지(없으면 「없음」).\n\n")
        body = "[다른 좌석 답 — 이름 가림]\n" + "\n\n".join(parts) + "\n\n[너의 답]\n" + mine
        task = r5l_rebut_task(job, task)              # 회차 5L — 교차 출처 열기(Research) · 익명 상호 평가(켰을 때) · 해당 없으면 그대로
    return guide_head(job) + task + "[질문(앞부분)]\n" + qhead + "\n\n" + body, letters


def _sections(text):
    """반박 답 → {"1": 글, "2": 글, "3": 글} — 「## ①」·「①」·「1.」 머리로 가른다."""
    out, cur = {"1": "", "2": "", "3": ""}, None
    for ln in (text or "").splitlines():
        m = re.match(r"\s*#{0,4}\s*(?:([①②③])|([123])[.)])\s*", ln)
        if m:
            cur = {"①": "1", "②": "2", "③": "3"}.get(m.group(1) or "", m.group(2) or cur)
            continue
        if cur:
            out[cur] += ln + "\n"
    return out


def _bullets(s):
    """글머리표(-·*·•·「1.」) 줄만 — 실호출(5D STEP 6)에서 각주·출처 목록 줄이 「갈리는 점」에 섞였다. 「근거」·「출처」·「[1]」 머리는 뺀다."""
    out = []
    for ln in (s or "").splitlines():
        m = re.match(r"^\s*(?:[-*·•]|\d+[.)])\s+(.*)$", ln)
        if not m:
            continue
        x = m.group(1).strip()
        if not x or x.strip("「」. *") == "없음" or x.startswith("|") or re.match(r"^(?:\*\*)?(?:근거|출처|참고)\b|^\[\d+\]", x):
            continue
        out.append(x)
    return out


def parse_rebut(text, letters, kind="answer"):
    """→ dict(rows=[{target, ref, claim, problem, basis}], fixes=[…], split=[…]). target = 실제 좌석 키(글자를 되돌림)."""
    back = {v: k for k, v in letters.items()}
    sec = _sections(text)
    rows = []
    src = sec["1"] if sec["1"].strip() else text
    for cells in table_rows(src):
        if not cells or cells[0] in ("답", "지적 번호") or any(c.startswith(("주장(짧게)", "문제(틀림")) for c in cells):
            continue
        ref = cells[0].replace("답", "").strip()
        let = (re.match(r"([A-G])", ref) or [""])[0] if ref else ""
        if let not in back:
            continue
        if kind == "issues":
            cells += [""] * (3 - len(cells))
            rows.append(dict(target=back[let], ref=ref, claim="", problem=cells[1], basis=cells[2]))
        else:
            cells += [""] * (4 - len(cells))
            rows.append(dict(target=back[let], ref=ref, claim=cells[1], problem=cells[2], basis=cells[3]))
    return dict(rows=rows, fixes=_bullets(sec["2"]), split=_bullets(sec["3"]))


def _rebut_call(job, key, prompt):
    """반박 1회 — 좌석 답(results)을 덮지 않고 job['rebut_calls'] 에 기록. Claude 는 도구 없이 · Perplexity 는 심층 조사 끔 · Codex 는 빠른 답변."""
    lim = int((job.get("limits") or {}).get("seat_calls") or 20)
    with A("LOCK"):
        used = (len(job.get("seat_calls") or []) if job.get("seat_calls") else len(job.get("engines") or [])) \
            + len(job.get("rebut_calls") or [])
        if used >= lim:
            job.setdefault("limit_hit", []).append(f"좌석 호출 상한 {lim}회 도달 — {key} 반박 생략")
            return False, "[상한 도달 — 반박 생략]", {}, 0.0
        job.setdefault("rebut_calls", []).append(dict(seat=key, pending=True))
        slot = len(job["rebut_calls"]) - 1
    prompt = CTRL_RE.sub("", prompt)
    ctx = A("RunCtx")(job["id"], f"{key}:rebut")
    job.setdefault("_ctx", {})[f"{key}:rebut"] = ctx
    if job.get("cancel"):
        ctx.request("cancel")
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    cfg = dict((job.get("cfg") or {}).get(key) or {})
    cfg.pop("_attach", None)
    if key == "claude":
        cfg["tools"] = ""
    if key == "pplx":
        cfg["research"] = ""
    if key == "codex":
        cfg["mode"] = "fast"
    t0 = time.time()
    try:
        ok, out = A("call_engine")(key, prompt, int(r5d_conf("rebut").get("timeout") or 600), cfg, job)
    except Exception as e:
        ok, out = False, f"[어댑터 예외] {type(e).__name__}: {e}"
    meta = A("call_meta")()
    A("_CALL").ctx = None
    sec = round(time.time() - t0, 1)
    with A("LOCK"):
        job["rebut_calls"][slot] = dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key,
                                        model=meta.get("model") or "", effort=cfg.get("effort", ""), sec=sec, ok=bool(ok),
                                        review_phase="rebut", label="교차 반박 1바퀴", chars_in=len(prompt),
                                        chars_out=len(out or ""))
    return ok, out or "", meta, sec


def run_rebut(job, texts, kind="answer", deadline=None):
    """좌석마다 반박 1회(병렬) → job['rebut'] = {좌석: dict(ok, out, sec, letters, rows, fixes, split)}.
       답한 좌석 2개 미만이면 하지 않는다(사유를 job['rebut_skip'] 에). deadline(epoch)을 넘긴 좌석은 기다리지 않는다."""
    keys = [k for k, t in texts.items() if (t or "").strip()]
    if len(keys) < 2:
        job["rebut_skip"] = f"답한 좌석 {len(keys)}개 — 반박 1바퀴 생략"
        job["rebut"] = {}
        return {}
    res = {}
    t0 = time.time()
    rp = job.get("_replay_rebut")

    def one(k):
        if rp is not None:                          # 회차 5E — 시험 경로(저장된 반박 답을 다시 파싱 · 호출 0)
            res.update(replay_rebut(job, [k], kind))
            return
        p, letters = rebut_prompt(job, k, {x: texts[x] for x in keys}, kind)
        ok, out, meta, sec = _rebut_call(job, k, p)
        parsed = parse_rebut(out, letters, kind) if ok else dict(rows=[], fixes=[], split=[])
        res[k] = dict(ok=ok, out=out, sec=sec, letters=letters, model=meta.get("model") or "", **parsed)
    ths = {k: threading.Thread(target=one, args=(k,), daemon=True) for k in keys}
    for t in ths.values():
        t.start()
    for k, t in ths.items():
        left = None if deadline is None else max(0.0, deadline - time.time())
        t.join(left)
    for k, t in ths.items():
        if t.is_alive() or k not in res:
            res[k] = dict(ok=False, out=f"[반박 늦어 제외 — {round(time.time() - t0)}초]", sec=round(time.time() - t0, 1),
                          letters={}, model="", rows=[], fixes=[], split=[], late=True)
    job["rebut"] = dict(res)
    job["rebut_sec"] = round(time.time() - t0, 1)
    d = job.get("run_dir")
    if d:
        for k, r in list(res.items()):
            try:
                write_atomic(os.path.join(d, f"rebut_{k}.md"),
                             f"# {_seat_label(k)} — 교차 반박 1바퀴 · {r['sec']}초 · {'PASS' if r['ok'] else 'FAIL'}\n\n"
                             "> 가린 이름: " + ", ".join(f"{v}={_seat_label(x)}" for x, v in (r.get("letters") or {}).items())
                             + "\n\n" + (r.get("out") or "") + "\n")
            except Exception:
                pass
    return res


def rebut_issues(job, issues_by_seat=None):
    """반박 ① 표 → issues.jsonl 새 항목(review_phase=rebut · 유형·근거 칸은 기존과 같은 꼴). M3 면 대상 지적에 rebut_by 표시."""
    out = []
    for k, r in (job.get("rebut") or {}).items():
        for row in r.get("rows") or []:
            tgt = row["target"]
            if issues_by_seat is not None:          # M3 — 「A-3」 → 대상 좌석의 3번째 지적
                m = re.search(r"-(\d+)", row["ref"])
                lst = issues_by_seat.get(tgt) or []
                if m and 0 < int(m.group(1)) <= len(lst):
                    tx = lst[int(m.group(1)) - 1]
                    tx.setdefault("rebut_by", []).append(k)
                    claim = f"[반박 → {_seat_label(tgt)} 지적 {tx['id']}] {row['problem']} — 대상: {tx['claim'][:200]}"
                    typ = tx["type"]
                else:
                    claim, typ = f"[반박 → {_seat_label(tgt)} {row['ref']}] {row['problem']}", norm_type(row["problem"])
            else:
                claim = f"[반박 → {_seat_label(tgt)}] {row['claim']} — {row['problem']}"
                typ = norm_type(row["claim"] + " " + row["problem"])
            url = (re.search(r"https?://[^\s)|]+", row.get("basis") or "") or [""])[0]
            x = make_issue(job, k, typ, claim, target={"file": "답변", "위치": _seat_label(tgt), "좌석": tgt},
                           severity="상" if "틀" in row["problem"] else "중",
                           evidence={"url": url.rstrip(").,"), "면·조": (row.get("basis") or "")[:120] if not url else "",
                                     "client": k}, verdict="WARN")
            x["review_phase"] = "rebut"
            out.append(x)
        if issues_by_seat is not None:
            for f in r.get("fixes") or []:
                m = re.match(r"내-(\d+)\s*(철회|수정)", f)
                lst = issues_by_seat.get(k) or []
                if m and 0 < int(m.group(1)) <= len(lst):
                    lst[int(m.group(1)) - 1]["rebut_self"] = f"{m.group(2)} — {f[m.end():].strip(' —-:')[:200]}"
    return out


def rebut_md_for_report(job, cap=2000):
    """종합보고서 입력용 — 좌석마다 반박 원문(앞 cap 자). 이 블록은 엔진 이름을 그대로 둔다(종합은 누가 말했는지 안다)."""
    L = []
    for k, r in (job.get("rebut") or {}).items():
        if not r.get("ok"):
            continue
        name_map = ", ".join(f"답 {v} = {_seat_label(x)}" for x, v in (r.get("letters") or {}).items())
        t = (r.get("out") or "").strip()
        L.append(f"### {_seat_label(k)} 의 반박({name_map})\n" + t[:cap] + (f"\n…(이하 {len(t) - cap:,}자 생략)" if len(t) > cap else ""))
    return "\n\n".join(L)


def issues_numbered(issues):
    """M3 반박 입력 — 좌석별 지적을 「내-n」 번호로 → (좌석별 글, 좌석별 지적 목록)."""
    by = {}
    for x in issues:
        by.setdefault(x["seat"], []).append(x)
    texts = {}
    for k, xs in by.items():
        texts[k] = "\n".join(f"내-{i} [{x['target'].get('위치', '')}] {x['type']}·{x['severity']} — {x['claim'][:400]}"
                             for i, x in enumerate(xs, 1))
    return texts, by


# ---------- ② 근거 대조표
EVID_SPLIT = "<<<근거표>>>"
EVID_HEAD = "| 주장 | 말한 좌석 | 근거 | 결론 의존 | 반박 다툼 |"


def evidence_rows(md, max_rows=15):
    rows = []
    for cells in table_rows(md):
        if not cells or cells[0] in ("주장", "#") or "말한 좌석" in cells:
            continue
        cells += [""] * (5 - len(cells))
        rows.append(dict(claim=cells[0], seats=cells[1], basis=cells[2],
                         dep=cells[3].startswith("예") or cells[3].lower().startswith("y"),
                         disputed=cells[4].startswith("예") or cells[4].lower().startswith("y")))
        if len(rows) >= max_rows:
            break
    return rows


_CASE_STATE = {"확인": "PASS", "미발견": "FAIL"}


def machine_check_rows(job, rows, oc="", mcpdir=""):
    """근거 칸의 사건번호(법제처 — 질의의 판정표 재사용 · 없으면 새로 조회) · 조문(DRF 현행 실재) · DOI(doi.org) 를 기계로 대조.
       행마다 check = 「기계 PASS — …」 / 「기계 FAIL — …」 / 「미검증 — 사유」 / 「미검증」."""
    known = {r.get("no"): r for r in (job.get("case_table") or []) if r.get("no")}
    ext = A("extract_case_numbers")
    new = sorted({no for r in rows for no in ext(r["basis"]) if no not in known})
    if new and (oc or mcpdir):
        try:
            for no, r in (A("lookup_cases")(new, oc, mcpdir) or {}).items():
                known[no] = dict(r, no=no)
        except Exception:
            pass
    st_items, doi_items = [], []
    evs = CLAW.event_dates(job.get("question") or "", int(r5t_conf("law_history").get("event_dates") or 0))
    for i, r in enumerate(rows):
        for m, law, cands in statute_hits(r["basis"]):          # 회차 5E — 띄어 쓴 긴 법령명(DRF 로 확정)
            if law and law not in ("같은 법", "동법", "이 법", "법") and not (law in ("법률", "령", "규칙") and len(cands) < 2):
                st_items.append(dict(type="조문", row=i, text=m.group(0).strip(), law=law, art=int(m.group(4)),
                                     branch=int(m.group(5)) if m.group(5) else None, law_cands=cands,
                                     ver=CLAW.marker(r["basis"], m.start(), m.end(), law), events=evs))
        for la in dict.fromkeys(CU.law_article(u) for u in row_urls(r["basis"])):      # 회차 5T — 법제처 조문 주소는 없는 조문도 200 → DRF 로
            if la and not any(x["row"] == i and _norm_law(x["law"]) == _norm_law(la[0]) and (x["art"], x["branch"]) == la[1:] for x in st_items):
                st_items.append(dict(type="조문", row=i, text=f"{la[0]} {_art_ko(*la[1:])}", law=la[0], art=la[1], branch=la[2], law_cands=[la[0]]))
        for m in DOI_RE.finditer(r["basis"]):
            doi_items.append(dict(type="서지", row=i, doi=m.group(0).rstrip(".,;"), text=m.group(0)))
    if st_items and oc:
        try:
            check_statutes(st_items, oc, job.setdefault("_drf_cache", {}))
        except Exception:
            pass
    dates = {}
    for i, r in enumerate(rows):
        try:
            dates[i] = check_law_dates({"": f"{r['claim']}\n{r['basis']}"}, oc, job.setdefault("_drf_cache", {}))
        except Exception:
            dates[i] = []
    if doi_items:
        try:
            check_dois(doi_items)
        except Exception:
            pass
    url_res = {}
    if r5e_on(job, "url_check"):                        # 회차 5E — 근거 칸 URL 이 열리는지만(본문 판단 0)
        allu = [u for r in rows for u in row_urls(r["basis"])]
        if allu:
            want = {}
            for r in rows:                              # 회차 5T — 그 행 주장의 날짜·수치·권호가 연 쪽에 있는지
                for u in row_urls(r["basis"]):
                    want.setdefault(u, set()).update(v for v in uv_values(r["claim"]) if not v.startswith("c:"))
            try:
                url_res = _check_urls_want(allu, r5e_conf("url_check"), job.setdefault("_url_cache", {}), want)
            except Exception as e:
                job["url_check_err"] = type(e).__name__
    for i, r in enumerate(rows):
        r["urls"] = [dict(url=u, **url_res[u]) for u in dict.fromkeys(row_urls(r["basis"])) if u in url_res]
        r["route"] = bool(ext(r["basis"]) or any(it["row"] == i for it in st_items) or any(it["row"] == i for it in doi_items) or dates.get(i))
        res = []
        for no in ext(r["basis"]):
            c = known.get(no)
            v = _CASE_STATE.get((c or {}).get("status"), None)
            res.append((v, f"{no} {'실재' if v == 'PASS' else '없음' if v == 'FAIL' else '조회 안 됨'}"))
        for it in st_items:
            if it["row"] == i:
                v = "PASS" if it.get("machine") == "PASS" else ("FAIL" if it.get("machine") == "WARN" else None)
                note = str(it.get("machine_note") or "")
                word = "현행 실재" if v == "PASS" else "현행본에 없음" if v == "FAIL" else "조회 안 됨"
                if it.get("old") or it.get("ver") or "⚠" in note or "당시" in note or "옛 " in note or "어디에도" in note:
                    word = note                          # 회차 5T — 옛 조문·당시 판은 어느 판에서 확인했는지 그대로
                res.append((v, f"{it['text']} {word}"))
        for it in doi_items:
            if it["row"] == i:
                v = it.get("machine") if it.get("machine") in ("PASS", "FAIL") else None
                res.append((v, f"DOI {it['doi']} {'실재' if v == 'PASS' else '없음' if v == 'FAIL' else '조회 안 됨'}"))
        res += [(x["state"], f"{x['key']}: {x['note']}") for x in dates.get(i) or []]
        if any(v == "FAIL" for v, _ in res):
            r["check"] = "기계 FAIL — " + " · ".join(t for v, t in res if v == "FAIL")
        elif res and all(v == "PASS" for v, _ in res):
            r["check"] = "기계 PASS — " + " · ".join(t for _, t in res)
        elif res:
            r["check"] = "미검증 — " + " · ".join(t for _, t in res)
        else:
            r["check"] = "미검증"
    return rows


def unverified_count(rows):
    return sum(1 for r in rows if r.get("dep") and not str(r.get("check", "")).startswith("기계 PASS"))


def evidence_md(rows):
    def cl(s):
        return str(s or "").replace("|", "/").replace("\n", " ")
    L = ["", "## 주장별 근거 대조표", "",
         "> 기계 검증 = 법제처 사건번호 · 법제처 DRF 조문(현행 또는 인용이 가리킨 당시 판에 실재) · doi.org(핸들 실재)만 · URL·서지·그 밖 = 「미검증」 · "
         "「결론 의존」 = 1. 결론이 기대는 주장 · 「반박 다툼」 = 교차 반박에서 다툰 주장", "",
         "| # | 주장 | 말한 좌석 | 근거 | 기계 검증 | 결론 의존 | 반박 다툼 |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        L.append(f"| {i} | {cl(r['claim'])[:200]} | {cl(r['seats'])} | {cl(r['basis'])[:200] or '없음'} | "
                 f"{cl(r.get('check', '미검증'))[:200]} | {'예' if r.get('dep') else '아니오'} | {'예' if r.get('disputed') else '—'} |")
    if not rows:
        L.append("| — | (종합 단계가 대조표를 내지 않았다) | | | 미검증 | | |")
    return "\n".join(L) + "\n"


def warn_head(report, n):
    """결론 머리(「## 1. 결론」 바로 아래)에 「⚠ 근거 미확인 n건」 1줄 · 결론 머리가 없으면 맨 앞."""
    if n <= 0:
        return report
    line = f"> ⚠ 근거 미확인 {n}건 — 결론이 기대는 주장 중 기계 검증이 안 됐거나 실패한 것(끝의 「주장별 근거 대조표」)\n"
    m = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", report or "")
    if m:
        return report[:m.end()] + "\n" + line + report[m.end():]
    return line + "\n" + (report or "")


# ---------- ⑤ 늦은 좌석 상한
def late_cap_sec(job, key):
    """나머지 좌석이 다 끝난 뒤 이 좌석을 기다리는 상한(초) · 0 = 끔. 심층 조사(Codex deep · Perplexity research)를 켠 좌석은 deep_factor 배."""
    if not feature_on(job, "late_cap"):
        return 0.0
    c = r5d_conf("late_cap")
    secs = c.get("sec") or {}
    mode = (job.get("mode") or "M1").upper()
    try:
        s = float(secs.get(mode, secs.get("default", 0)) or 0) if isinstance(secs, dict) else float(secs or 0)
    except (TypeError, ValueError):
        s = 0.0
    cfg = (job.get("cfg") or {}).get(key) or {}
    deep = (key == "codex" and str(cfg.get("mode") or "").lower() == "deep") or \
           (key == "pplx" and _truthy(cfg.get("research")))
    if deep:
        s *= float(c.get("deep_factor") or 2)
    return s


def late_line(key, waited, cap):
    return f"⏱ {_seat_label(key)} 늦어 제외 — {round(waited)}초(상한 {round(cap)}초 · 답이 오면 run 폴더 seat_{key}_late.md · 종합에는 넣지 않음)"


def save_late(job, key, ok, out, sec):
    """늦어 제외된 좌석의 답이 나중에 오면 run 폴더에만 저장(종합에는 넣지 않는다)."""
    d = job.get("run_dir")
    for x in job.get("late") or []:
        if x.get("seat") == key:
            x.update(arrived=True, arrived_sec=sec, ok=bool(ok))
    if not d:
        return ""
    p = os.path.join(d, f"seat_{key}_late.md")
    try:
        write_atomic(p, f"# {_seat_label(key)} — 늦게 온 답 · {sec}초 · {'PASS' if ok else 'FAIL'} · 종합에 넣지 않음\n\n{out or ''}\n")
    except Exception:
        return ""
    if ok and (out or "").strip() and r5k_on(job, "late_resynth") and not job.get("resynth_of"):   # 회차 5K(4-2 ⓑ①) — 자동 재종합(기본 끔)
        def _auto(job=job):
            for _ in range(7200):
                if job.get("done"):
                    break
                time.sleep(1)
            try:
                A("start_resynth")(job["id"], by={"via": "auto"})
            except Exception as e:
                job["resynth_err"] = f"{type(e).__name__}: {e}"[:200]
        threading.Thread(target=_auto, daemon=True).start()
    return p


def r5d_meta(job):
    """run 폴더 meta.json 의 회차 5D 칸."""
    reb = job.get("rebut") or {}
    out = dict(features=job.get("features_on") or features_snapshot(job), features_caller=job.get("features") or {})
    out["rebut"] = dict(seats={k: dict(ok=r.get("ok"), sec=r.get("sec"), rows=len(r.get("rows") or []),
                                       fixes=len(r.get("fixes") or []), split=len(r.get("split") or []), late=bool(r.get("late")))
                               for k, r in reb.items()},
                        sec=job.get("rebut_sec"), skip=job.get("rebut_skip", ""),
                        issues_n=sum(1 for x in job.get("issues") or [] if x.get("review_phase") == "rebut"),
                        new_disputes=sum(len(r.get("split") or []) for r in reb.values()))
    out["late"] = job.get("late") or []
    if job.get("opts"):
        out["opts"] = {k: v for k, v in job["opts"].items()}          # 회차 5E — 값 칸(rebut_start·report_effort·replay)
    out["rebut_start"] = job.get("rebut_start_used", "")
    if job.get("evidence") is not None:
        out["evidence_n"] = len(job.get("evidence") or [])
        out["unverified_n"] = job.get("unverified_n", 0)
        if job.get("unverified_split") is not None:                   # 회차 5E — 기계 확인 실패 m · 안 됨 n
            out["unverified"] = job["unverified_split"]
        out["evidence"] = [dict(claim=r["claim"][:200], seats=r["seats"], basis=r["basis"][:200], check=r.get("check", ""),
                                dep=r.get("dep"), disputed=r.get("disputed"), route=r.get("route"),
                                urls=[dict(url=u["url"][:200], state=u["state"], code=u.get("code"), note=u.get("note", ""))
                                      for u in r.get("urls") or []]) for r in job["evidence"]]
    if job.get("evidence_err"):
        out["evidence_err"] = job["evidence_err"]
    ai = job.get("attach_info") or []
    if ai:
        out["attach_cache"] = dict(files=ai, hits=sum(1 for x in ai if x.get("hit")),
                                   chars=sum(x.get("chars", 0) for x in ai), ms=round(sum(x.get("ms", 0) for x in ai), 1))
    rm = job.get("report_meta") or {}
    if rm or job.get("report_status") not in (None, "idle"):
        out["report_model"] = dict(model=rm.get("model", ""),
                                   effort=(((job.get("cfg") or {}).get("report") or {}).get("effort") or "high"),
                                   designated=(((job.get("cfg") or {}).get("claude") or {}).get("model") or ""))
    return out


def relabel_refs(s, me, letters, by_seat):
    """M3 반박 글의 「A-3」(다른 좌석 3번째 지적)·「내-2」(자기 2번째 지적)를 실제 지적 id(「<run>#0012」)로 — 읽는 사람이 이견 목록과 맞춰 보게."""
    back = {v: k for k, v in (letters or {}).items()}

    def ref(seat, n):
        lst = by_seat.get(seat) or []
        return f"{_seat_label(seat)} {lst[n - 1]['id']}" if 0 < n <= len(lst) else None

    s = re.sub(r"(?<![A-Za-z])([A-G])-(\d+)", lambda m: ref(back.get(m.group(1), ""), int(m.group(2))) or m.group(0), s or "")
    return re.sub(r"내-(\d+)", lambda m: ref(me, int(m.group(1))) or m.group(0), s)


# ================================================================== 회차 5E — 반박 시작 위치 · 종합 노력 · 근거 문구 · URL 기계 확인 · 긴 법령명
#   ① rebut.start — M2 계열 교차 반박을 검증대장과 「나란히」(5D) 또는 「검증대장 끝난 뒤」. 규약 r5e.rebut_start.value.<모드> · 호출자 features.rebut_start.
#   ② report_effort — 종합 단계 노력(이번 질의만 · 호출자 features.report_effort · 규약 r5e.report_effort.value.<모드> · 비면 config report.effort).
#   ③ 근거 문구 — 「⚠ 근거 미확인 n건」을 「기계 확인 실패 m(없는 번호·조문·DOI)」·「기계 확인 안 됨 n(대조 경로 없음·조회 안 됨)」으로 나눈다.
#      실패가 있으면 결론 머리에 먼저. 표의 모든 주장이 대조 경로 없음이면 표 대신 1줄.
#   ④ URL 기계 확인 — 근거 칸 URL 이 열리는지(HEAD → 안 되면 GET · 같은 URL 한 번 · 시간 상한 · 내부 주소·사설망 제외 ·
#      봇 확인 응답은 「확인 안 함 — 차단」) · 회차 5T: 같은 행 주장의 날짜·수치·권호가 그 쪽에 있는지까지. 「열림」·「값 있음」 ≠ 「주장이 맞다」.
#   ⑤ 긴 법령명 — 띄어 쓴 법령명(「상고심절차에 관한 특례법 제4조」)은 앞 낱말을 붙인 후보를 긴 것부터 법제처 DRF 법령명 조회로 확정
#      (5B M9 조문 길 extract_items·check_statutes 와 근거 대조표가 같은 함수).
#   ⑥ 시험 경로 replay — 호출자 track=TEST 이고 features.replay=<run id> 이면 그 run 의 좌석 답(·반박·검증대장)을 다시 쓴다(좌석 호출 0 ·
#      전후 비교에서 종합 단계만 바꿔 재는 데 쓴다). 운영 질의에는 받지 않는다.
R5E_DEFAULT = {
    "rebut_start": {"value": {}},                     # 비면 parallel(5D 동작)
    "report_effort": {"value": {}},                   # 비면 config report.effort
    "evidence_split": {"enabled": {"default": True}},
    "url_check": {"enabled": {"default": True}, "timeout": 20, "budget": 120, "max_urls": 60, "workers": 8, "per_host": 2,
                  "values": True, "body_mb": 8, "blocked_hosts": [], "robots": False},
}
OPTS = ("rebut_start", "report_effort", "replay", "replay_upto", "synth_effort", "targeted_rule", "replay_fresh")
REBUT_STARTS = ("parallel", "after_verify")
REPORT_EFFORTS = ("low", "medium", "high", "xhigh", "max")
REPLAY_UPTO = ("answers", "rebut", "verify", "debate", "issues")      # 회차 5G — debate = 쟁점·검증대장·토의 바퀴까지 재사용(종합만 새로) · 5H issues = 쟁점·검증대장까지(토의부터 새로)


def r5e_conf(name):
    blk = ((load_protocol().get("r5e") or {}).get(name))
    out = dict(R5E_DEFAULT.get(name) or {})
    if isinstance(blk, dict):
        out.update(blk)
    return out


def opts_arg(d, caller=None):
    """호출자 features 의 값 칸(5E) → {이름: 값}. 모르는 값은 버린다. replay 는 track=TEST 일 때만."""
    f = d.get("features") if isinstance(d.get("features"), dict) else {}
    out = {}
    v = str(f.get("rebut_start") or "").strip()
    if v in REBUT_STARTS:
        out["rebut_start"] = v
    v = str(f.get("report_effort") or "").strip().lower()
    if v in REPORT_EFFORTS:
        out["report_effort"] = v
    v = str(f.get("synth_effort") or "").strip().lower()       # 회차 5H — 심층 재판부식 종합 노력(이번 질의만)
    if v in REPORT_EFFORTS:
        out["synth_effort"] = v
    v = str(f.get("targeted_rule") or "").strip().lower()      # 회차 5H — 표적 토의 대표 규칙(active · one)
    if v in ("active", "one"):
        out["targeted_rule"] = v
    rp = str(f.get("replay") or "").strip()
    if rp and re.fullmatch(r"[0-9a-f]{10}", rp) and str((caller or {}).get("track") or "").upper() == "TEST":
        out["replay"] = rp
        up = str(f.get("replay_upto") or "answers").strip()
        out["replay_upto"] = up if up in REPLAY_UPTO else "answers"
        fr = [k for k in _as_list(f.get("replay_fresh")) if k in ("claude", "codex", "gemini", "pplx")]   # 회차 5I — 이 좌석만 새로 부른다(시험 경로)
        if fr:
            out["replay_fresh"] = fr
    if str((caller or {}).get("track") or "").upper() == "TEST":     # 회차 5K — 시험: 늦은 좌석 대기 상한(짧게 주면 늦은 좌석이 생긴다)
        try:
            if f.get("r5k_join_cap") not in (None, ""):
                out["r5k_join_cap"] = max(1.0, float(f.get("r5k_join_cap")))
        except (TypeError, ValueError):
            pass
    rs = str(f.get("resynth_of") or "").strip()                       # 회차 5K(4-2 ⓑ) — 늦은 답 재종합(저장된 답·검증대장으로 종합만 · 좌석 호출 0)
    if rs and re.fullmatch(r"[0-9a-f]{10}", rs) and not out.get("replay"):
        lt = [k for k in _as_list(f.get("replay_late")) if k in ("claude", "codex", "gemini", "pplx")]
        d0 = find_run(rs)
        if d0 and lt and all(late_files(d0).get(k, {}).get("ok") for k in lt):
            up = str(f.get("replay_upto") or "answers").strip()
            out.update(replay=rs, replay_upto=up if up in REPLAY_UPTO else "answers", replay_late=lt, resynth_of=rs)
    v = str(f.get("verify_case_url") or "").strip()                   # 회차 5K(4-5) — V41 사건 식별값 URL(이번 질의만)
    if v in ("model", "allow", "block"):
        out["verify_case_url"] = v
    return out


def feature_opt(job, name):
    """값 칸 — ①호출자(이번 질의만) ②규약 r5e.<이름>.value.<모드>(없으면 default) ③기본(rebut_start = parallel · report_effort = 빈 값)."""
    ov = job.get("opts") or {}
    if ov.get(name):
        return ov[name]
    mode = (job.get("mode") or "M1").upper()
    val = r5e_conf(name).get("value")
    v = (val.get(mode, val.get("default", "")) if isinstance(val, dict) else val) or ""
    v = str(v).strip()
    if name == "rebut_start":
        return v if v in REBUT_STARTS else "parallel"
    if name == "report_effort":
        return v.lower() if v.lower() in REPORT_EFFORTS else ""
    return v


def r5e_on(job, name):
    en = r5e_conf(name).get("enabled")
    mode = (job.get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


# ---------- ⑥ 시험 경로 replay
_LABEL_KEY = {"Claude": "claude", "ChatGPT": "codex", "Gemini": "gemini", "Perplexity": "pplx"}


def _seat_body(text):
    """run 폴더 seat_<좌석>.md(run_finish 꼴) → 답 본문. 머리 = 「# …」 · 빈 줄 · 배지 줄 · 빈 줄 · 「>」 줄들 · 빈 줄."""
    lines = (text or "").split("\n")
    i = 0
    if i < len(lines) and lines[i].startswith("# "):
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("`"):
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    while i < len(lines) and lines[i].startswith(">"):
        i += 1
    if i < len(lines) and not lines[i].strip():
        i += 1
    body = "\n".join(lines[i:])
    return body[:-1] if body.endswith("\n") else body


def _rebut_file(text):
    """rebut_<좌석>.md → dict(ok, sec, letters, out)."""
    lines = (text or "").split("\n")
    head = lines[0] if lines else ""
    ok = "PASS" in head.rsplit("·", 1)[-1]
    m = re.search(r"·\s*([\d.]+)초", head)
    letters = {}
    out_i = 1
    for j, ln in enumerate(lines[1:6], 1):
        if ln.startswith("> 가린 이름:"):
            for part in ln.split(":", 1)[1].split(","):
                if "=" in part:
                    let, lab = [x.strip() for x in part.split("=", 1)]
                    try:
                        lk = dict(_LABEL_KEY, **{v["label"]: k for k, v in A("ENGINE_DEFS").items()})
                    except Exception:
                        lk = dict(_LABEL_KEY)
                    if lab in lk:
                        letters[lk[lab]] = let
            out_i = j + 1
            break
    out = "\n".join(lines[out_i:]).strip("\n")
    return dict(ok=ok, sec=float(m.group(1)) if m else 0.0, letters=letters, out=out)


def load_replay(job, cfg=None):
    """features.replay(run id) → job['_replay'](좌석 답) · ['_replay_rebut'] · ['_replay_verify']. 실패 = 예외(호출자에 400)."""
    o = job.get("opts") or {}
    rid = o.get("replay")
    if not rid:
        return False
    d = find_run(rid, cfg)
    if not d or not os.path.isdir(d):
        raise ValueError(f"replay run 없음: {rid}")
    meta = {}
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except Exception:
        pass
    rep = {}
    fresh = set(o.get("replay_fresh") or [])              # 회차 5I — 새로 부를 좌석(재사용하지 않음)
    for k in job.get("engines") or []:
        if k in fresh:
            continue
        p = os.path.join(d, f"seat_{k}.md")
        if not os.path.isfile(p):
            raise ValueError(f"replay run {rid} 에 seat_{k}.md 없음")
        with open(p, encoding="utf-8") as fh:
            t = fh.read()
        sm = (meta.get("seats") or {}).get(k) or {}
        mdl = sm.get("actual") or sm.get("model") or ""
        rep[k] = dict(output=_seat_body(t), ok=sm.get("status", "PASS") != "FAIL", sec=sm.get("sec", 0),
                      model="" if mdl == "모름" else mdl, run=rid)     # 회차 5K — 「모름」 글자를 실제 모델로 읽지 않는다(불일치 WARN 오판)
    for k in o.get("replay_late") or []:                 # 회차 5K — 재종합: 늦게 온 답을 그 좌석 답으로(좌석 호출 0)
        lb = late_body(d, k)
        if lb and k in rep:
            rep[k].update(output=lb, ok=True, late=True)
    job["_replay"] = rep
    up = o.get("replay_upto") or "answers"
    if up in ("rebut", "verify"):
        rb = {}
        for k in job.get("engines") or []:
            p = os.path.join(d, f"rebut_{k}.md")
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as fh:
                    rb[k] = _rebut_file(fh.read())
        job["_replay_rebut"] = rb
    if up == "verify":
        p = os.path.join(d, "verify.md")
        if not os.path.isfile(p):
            raise ValueError(f"replay run {rid} 에 verify.md 없음")
        with open(p, encoding="utf-8") as fh:
            t = fh.read()
        job["_replay_verify"] = t[len("# 검증대장\n\n"):].rstrip("\n") if t.startswith("# 검증대장\n\n") else t
    if up in ("debate", "issues"):                      # 회차 5G — 심층: 쟁점 목록 · 검증대장 · 토의 바퀴 답을 다시 쓴다(종합만 새로 · 좌석 호출 0) · 5H issues = 토의 바퀴는 새로
        p = os.path.join(d, "verify.md")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                t = fh.read()
            job["_replay_verify"] = t[len("# 검증대장\n\n"):].rstrip("\n") if t.startswith("# 검증대장\n\n") else t
        rpd = dict(issues_out=None, rounds={} if up == "debate" else None)
        p = os.path.join(d, "debate_issues.md")
        if not os.path.isfile(p):
            raise ValueError(f"replay run {rid} 에 debate_issues.md 없음")
        with open(p, encoding="utf-8") as fh:
            parts = fh.read().split("\n\n", 2)
        rpd["issues_out"] = parts[2].rstrip("\n") if len(parts) > 2 else ""
        for r in range(1, 10 if up == "debate" else 1):
            p = os.path.join(d, f"debate_r{r}.md")
            if not os.path.isfile(p):
                break
            with open(p, encoding="utf-8") as fh:
                secs = re.split(r"(?m)^## (Claude|ChatGPT|Gemini|Perplexity)\([A-G]\) — [\d.]+초 · (PASS|FAIL)[^\n]*\n", fh.read())
            for i in range(1, len(secs) - 2, 3):
                k = _LABEL_KEY.get(secs[i])
                if k:
                    rpd["rounds"].setdefault(r, {})[k] = (secs[i + 1] == "PASS", secs[i + 2].strip("\n"))
        p = os.path.join(d, "debate_options.md")          # 회차 5H — 선택지 붙이기 결과(있으면 다시 씀 · 호출 0)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                parts = fh.read().split("\n\n", 2)
            rpd["options"] = parts[2].rstrip("\n") if len(parts) > 2 else ""
        job["_replay_debate"] = rpd
    return True


def replay_rebut(job, keys, kind="answer"):
    """run_rebut 의 시험 경로 — 저장된 반박 답을 다시 파싱(호출 0)."""
    rb = job.get("_replay_rebut") or {}
    res = {}
    for k in keys:
        r = rb.get(k)
        if not r:
            continue
        parsed = parse_rebut(r["out"], r["letters"], kind) if r["ok"] else dict(rows=[], fixes=[], split=[])
        res[k] = dict(ok=r["ok"], out=r["out"], sec=r["sec"], letters=r["letters"], model="재사용", replayed=True, **parsed)
    return res


# ---------- ③ 근거 문구 둘로
def unverified_split(rows):
    """결론 의존 주장 중 → dict(failed=기계 확인 실패 m · not_checked=기계 확인 안 됨 n)."""
    dep = [r for r in rows if r.get("dep")]
    failed = sum(1 for r in dep if str(r.get("check", "")).startswith("기계 FAIL"))
    nc = sum(1 for r in dep if not str(r.get("check", "")).startswith(("기계 PASS", "기계 FAIL")))
    return dict(failed=failed, not_checked=nc)


def warn_head_split(report, sp):
    """결론 머리(「## 1. 결론」 바로 아래) — 실패 m 이 있으면 먼저 · 다음 「기계 확인 안 됨 n」. 둘 다 0 이면 그대로."""
    m, n = int(sp.get("failed") or 0), int(sp.get("not_checked") or 0)
    lines = []
    if m:
        lines.append(f"> ⚠ 기계 확인 실패 {m}건 — 결론이 기대는 주장의 사건번호·조문·DOI 가 법제처·doi.org 에 없다(끝의 「주장별 근거 대조표」)\n")
    if n:
        lines.append(f"> ⓘ 기계 확인 안 됨 {n}건 — 대조 경로 없음(사건번호·조문·DOI 없음) 또는 조회 안 됨 · 원문을 확인하지 않았다는 뜻이 아니라 "
                     "기계가 대조하지 못했다는 뜻\n")
    if not lines:
        return report
    blk = "".join(lines)
    mm = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", report or "")
    if mm:
        return report[:mm.end()] + "\n" + blk + report[mm.end():]
    return blk + "\n" + (report or "")


def evidence_md_split(rows):
    """근거 대조표 — 행마다 「기계 검증」 칸에 URL 확인 결과를 덧붙인다. 모든 주장이 대조 경로 없음이면 표 대신 1줄."""
    def cl(s):
        return str(s or "").replace("|", "/").replace("\n", " ")
    ust = {"열림": 0, "안 열림": 0, "확인 안 함": 0}
    for r in rows:
        for u in r.get("urls") or []:
            ust[u["state"]] = ust.get(u["state"], 0) + 1
    url_line = (f"URL 열림 {ust['열림']} · 안 열림 {ust['안 열림']} · 확인 안 함 {ust['확인 안 함']}"
                if any(ust.values()) else "URL 없음")
    if rows and not any(r.get("route") for r in rows):
        return ("\n## 주장별 근거 대조표\n\n"
                f"> 주장 {len(rows)}건 — 모두 기계 대조 경로 없음(사건번호·조문·DOI 없음) · {url_line} — "
                "「열림」은 주소가 열렸다는 것이지 주장이 맞다는 뜻이 아니다 · 근거는 본문 각주·URL 로 직접 확인\n")
    L = ["", "## 주장별 근거 대조표", "",
         "> 기계 검증 = 법제처 사건번호 · 법제처 DRF 조문(현행 또는 인용이 가리킨 당시 판에 실재) · 법령 공포일·시행일 · doi.org(핸들 실재) · URL = 열리는지와 주장 값이 그 쪽에 있는지(「열림」·「값 있음」은 주장 확인이 아니다) · "
         "「결론 의존」 = 1. 결론이 기대는 주장 · 「반박 다툼」 = 교차 반박에서 다툰 주장", "",
         "| # | 주장 | 말한 좌석 | 근거 | 기계 검증 | 결론 의존 | 반박 다툼 |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        chk = cl(r.get("check", "미검증"))[:200]
        if r.get("urls"):
            chk += " · " + " · ".join(f"URL {u['state']}" + (f"({u['note']})" if u.get("note") else "") for u in r["urls"][:3])
        L.append(f"| {i} | {cl(r['claim'])[:200]} | {cl(r['seats'])} | {cl(r['basis'])[:200] or '없음'} | "
                 f"{chk[:320]} | {'예' if r.get('dep') else '아니오'} | {'예' if r.get('disputed') else '—'} |")
    if not rows:
        L.append("| — | (종합 단계가 대조표를 내지 않았다) | | | 미검증 | | |")
    L += ["", f"> {url_line}"]
    return "\n".join(L) + "\n"


# ---------- ④ URL 기계 확인
URL_UA = "Mozilla/5.0 (compatible; MultiAI-council-linkcheck/1.0)"


def _host_internal(host):
    import ipaddress
    import socket
    h = (host or "").strip("[]").lower()
    if not h or h == "localhost" or h.endswith((".local", ".internal", ".lan", ".localhost", ".home.arpa")) or "." not in h and ":" not in h:
        return True
    try:
        ips = [ipaddress.ip_address(h)]
    except ValueError:
        try:
            ips = [ipaddress.ip_address(x[4][0].split("%")[0]) for x in socket.getaddrinfo(h, None)]
        except Exception:
            return False                       # 이름을 못 풀면 요청도 실패한다 — 「안 열림」으로 남긴다
    return any(ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified
               for ip in ips)


def _host_blocked(host, blocked):
    h = (host or "").lower().rstrip(".")
    if isinstance(blocked, str):                    # 규약에 쉼표 글로 적는다(내장 파서는 목록 꼴을 못 읽는다)
        blocked = [x.strip() for x in blocked.split(",")]
    return any(h == b or h.endswith("." + b) for b in (x.lower().strip(".") for x in blocked or []) if b)


_ROBOTS = {}


def _robots_ok(url, timeout):
    """robots.txt(호스트당 한 번) — 못 읽으면 허용(표준 관행)."""
    import urllib.robotparser
    p = urllib.parse.urlsplit(url)
    base = f"{p.scheme}://{p.netloc}"
    rp = _ROBOTS.get(base)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": URL_UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                ctype = r.headers.get("Content-Type", "")
                raw = r.read(200000).decode("utf-8", "replace")
            rp.parse([] if "html" in ctype.lower() else raw.splitlines())
        except Exception:
            rp.parse([])
        _ROBOTS[base] = rp
    try:
        return rp.can_fetch(URL_UA, url)
    except Exception:
        return True


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        h = urllib.parse.urlsplit(newurl).hostname or ""
        if _host_internal(h):
            raise urllib.error.URLError("내부 주소로 넘김")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_once(url, timeout):
    """HEAD 1회 · 열리지 않으면 GET 1회(본문은 읽지 않음) → (상태 코드, 최종 주소, 봇 확인 응답 여부).
       회차 5T — HEAD 에 404·403 을 주고 GET 은 여는 곳이 있다(law.go.kr 은 모든 HEAD 가 404 · 12-24 실측) → 4xx·5xx 면 GET 으로 다시."""
    op = urllib.request.build_opener(_SafeRedirect)
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(CU.to_uri(url), method=method, headers={"User-Agent": URL_UA, "Accept": "*/*"})
        try:
            with op.open(req, timeout=timeout) as r:
                return r.status, r.geturl(), False
        except urllib.error.HTTPError as e:
            bot = _bot_response(e)
            if method == "HEAD" and not bot and e.code != 429:
                continue
            return e.code, e.geturl() if hasattr(e, "geturl") else url, bot
    return 0, url, False


def _bot_response(e):
    h = e.headers or {}
    return h.get("cf-mitigated", "") == "challenge" or (e.code in (403, 429, 503) and "cloudflare" in str(h.get("Server", "")).lower())


def _fetch_page(url, timeout, cap):
    """GET 1회 · 본문까지(앞 cap 바이트) → (상태 코드, 최종 주소, 봇 확인 응답 여부, 형식, 본문)."""
    op = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(CU.to_uri(url), headers={"User-Agent": URL_UA, "Accept": "*/*"})
    try:
        with op.open(req, timeout=timeout) as r:
            return r.status, r.geturl(), False, r.headers.get("Content-Type") or "", r.read(cap)
    except urllib.error.HTTPError as e:
        return e.code, e.geturl() if hasattr(e, "geturl") else url, _bot_response(e), "", b""


def _value_note(found, miss):
    return (f"주장 값 {len(found)}/{len(found) + len(miss)} 있음" + (f" · 쪽에서 못 찾음 {', '.join(_uv_show(v) for v in miss[:3])}" if miss else ""))


def check_urls(urls, conf=None, cache=None, want=None):
    """URL 목록 → {url: dict(state 열림/안 열림/확인 안 함, code, final, note[, found, miss])} · 같은 URL 한 번 · 시간 상한.
       want = {url: 주장의 값 열쇠 집합}(회차 5T) — 그 쪽 글에 날짜·수치·권호가 실제로 있는지까지 본다. 있어도 「주장이 맞다」는 아니다."""
    import concurrent.futures
    c = dict(R5E_DEFAULT["url_check"])
    c.update(conf or {})
    cache = cache if cache is not None else {}
    want = {u: v for u, v in (want or {}).items() if v and not CU.is_law_host(u)} if _truthy(c.get("values", True)) else {}
    timeout, budget = float(c.get("timeout") or 20), float(c.get("budget") or 120)
    cap = int(float(c.get("body_mb") or 8) * 1024 * 1024)
    todo, gates = [], {}
    for u in urls:
        if (u in cache and not (want.get(u) and cache[u].get("state") == "열림" and "found" not in cache[u])) or u in todo:
            continue
        p = urllib.parse.urlsplit(u)
        host = p.hostname or ""
        if p.scheme not in ("http", "https") or not host:
            cache[u] = dict(state="확인 안 함", code=0, final="", note="주소 꼴 아님")
        elif _host_blocked(host, c.get("blocked_hosts")):
            cache[u] = dict(state="확인 안 함", code=0, final="", note="차단 — 열지 않을 사이트 목록")
        elif _host_internal(host):
            cache[u] = dict(state="확인 안 함", code=0, final="", note="내부 주소")
        elif len(todo) >= int(c.get("max_urls") or 60):
            cache[u] = dict(state="확인 안 함", code=0, final="", note="URL 수 상한")
        else:
            todo.append(u)
            gates.setdefault(host, threading.Semaphore(max(1, int(c.get("per_host") or 2))))
    t0 = time.time()

    def one(u):
        with gates[urllib.parse.urlsplit(u).hostname or ""]:      # 한 사이트에 몰리지 않게
            return _one(u)

    def _one(u):
        if time.time() - t0 > budget:
            return u, dict(state="확인 안 함", code=0, final="", note="시간 상한")
        if _truthy(c.get("robots", False)) and not _robots_ok(u, min(timeout, 5.0)):
            return u, dict(state="확인 안 함", code=0, final="", note="차단 — robots")
        ctype, body = "", b""
        read = bool(want.get(u)) or CU.is_law_host(u)
        try:
            if read:
                code, final, bot, ctype, body = _fetch_page(u, timeout, cap)
            else:
                code, final, bot = _open_once(u, timeout)
        except Exception as e:
            return u, dict(state="안 열림", code=0, final="", note=f"연결 실패({type(e).__name__})")
        if bot:
            return u, dict(state="확인 안 함", code=code, final=final, note=f"차단 — 봇 확인 응답 {code}")
        if not 200 <= code < 400:
            return u, dict(state="안 열림", code=code, final=final, note=f"{code}")
        if CU.not_found_page(u, body):
            return u, dict(state="안 열림", code=code, final=final, note="법제처에 그 자료 없음")
        res = dict(state="열림", code=code, final=final, note=(f"{code}" + (" → 다른 주소" if final and final not in (u, CU.to_uri(u)) else "")))
        if CU.law_article(u):
            res["note"] += " · 없는 조문도 열리는 주소 — 조문 항목의 판정을 볼 것"
        if want.get(u):
            txt = CU.page_text(body, ctype)
            if len(re.sub(r"\s+", "", txt)) < 300:
                res["note"] += " · 쪽 글을 읽지 못해 값 대조 못 함"
            else:
                res["found"], res["miss"] = CU.match_values(want[u], txt, uv_values)
                res["note"] += " · " + _value_note(res["found"], res["miss"])
        return u, res
    if todo:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=int(c.get("workers") or 8))
        try:
            futs = [ex.submit(one, u) for u in todo]
            for f in concurrent.futures.as_completed(futs, timeout=budget + timeout + 10):
                u, r = f.result()
                cache[u] = r
        except concurrent.futures.TimeoutError:
            pass                                               # 끝난 것까지만 — 나머지는 아래에서 「시간 상한」
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    for u in todo:
        cache.setdefault(u, dict(state="확인 안 함", code=0, final="", note="시간 상한"))
    return cache


def _check_urls_want(urls, conf, cache, want):
    """check_urls 를 값 대조와 함께 — 회귀가 세 인자짜리 가짜로 바꿔 끼우면 그 가짜를 그대로."""
    import inspect
    fn = check_urls
    if "want" in inspect.signature(fn).parameters:
        return fn(urls, conf, cache, want=want)
    return fn(urls, conf, cache)


def row_urls(basis):
    return CU.extract(basis)


def url_values(text):
    """주소마다 같은 문장(표는 같은 행)의 값 열쇠 → {url: 집합}. 주소 글자 안의 숫자는 세지 않는다."""
    out = {}
    for ln in re.split(r"\n+", text or ""):
        us = CU.extract(ln)
        if not us:
            continue
        for s in ([ln] if ln.strip().startswith("|") else re.split(r"(?<=[다요음함]\.)\s+(?!https?://|\(|\[)", ln)):
            su = CU.extract(s)
            bare = s
            for u in sorted(set(su), key=len, reverse=True):
                bare = bare.replace(u, " ")
            for u in su:
                out.setdefault(u, set()).update(v for v in uv_values(bare) if not v.startswith("c:"))
    return out


# ---------- ⑤ 긴 법령명
_LAW_WORDS_RE = re.compile(r"((?:[가-힣0-9·ㆍ]+ ){1,8})$")


def statute_hits(text):
    """STATUTE_RE 매치마다 → (매치, 법령명, 후보[긴 것부터]). 「」 없이 띄어 쓴 법령명이면 앞 낱말(최대 8개)을 붙인 후보를 더한다.
       확정은 check_statutes 가 법제처 DRF 법령명 정확 일치로(없으면 종전 = 마지막 낱말)."""
    out = []
    for m in STATUTE_RE2.finditer(text or ""):
        law = (m.group(2) or m.group(3) or "").strip()
        cands = [law]
        if m.group(3) and not m.group(2):
            mm = _LAW_WORDS_RE.search((text or "")[max(0, m.start() - 120):m.start()])
            if mm:
                ws = mm.group(1).split()
                cands = [" ".join(ws[i:]) + " " + law for i in range(len(ws))] + [law]
        out.append((m, law, cands))
    return out


# ================================================================== 회차 5F — 속도 · 검토 3단계(검토 · 심화 검토 · 심층 검토)
#   속도(심화 검토 = 지금 기본 동작 그대로 + 아래 고침 · 같은 수준 안에서 품질 비하락 — 전후 블라인드 비교로 채택):
#     early_start   — 좌석 n-1 이 끝나면 검증대장·반박을 시작 · 늦은 좌석은 오는 대로 반박·보충 검증·종합에 합류(상한까지 · 근거 좌석을 빼지 않음)
#     verify_light  — 기계 검증(사건번호·조문·DOI·URL)을 먼저 · 언어모델 검증대장은 기계로 못 본 주장·단독 주장만 · 도구 호출·시간 상한
#     attach_check  — 종합·좌석 답의 「확보/보유」 단정을 첨부의 「미확보·대기」 표지와 기계로 대조 → 결론 머리 「⚠ 첨부와 어긋남 n건」
#   검토 3단계(level): review(검토 — 좌석 답 → 기계 검증 → 간결 종합) · deep(심화 검토 — 지금 기본) · intensive(심층 검토 — 다회 토의)
#   ★수준을 주지 않으면 deep(지금과 같은 동작) — 기본 수준(D-L1)·자동 선택(D-L2)은 사용자 결정 전.
LEVELS = ("review", "deep", "intensive")
LEVEL_KO = {"review": "검토", "deep": "심화 검토", "intensive": "심층 검토"}
LEVEL_ALIAS = {"review": "review", "검토": "review", "빠른검토": "review",
               "deep": "deep", "심화": "deep", "심화검토": "deep",
               "intensive": "intensive", "심층": "intensive", "심층검토": "intensive", "debate": "intensive"}
LEVEL_MODES = ("M2", "M3", "M4", "M5", "M6", "M7", "M8")       # M1 = 수준 없음 · M9 = 지금 길 그대로(기계 판정 우선)
R5F_FEATURES = ("early_start", "verify_light", "attach_check")
R5F_DEFAULT = {
    "level": {"default": "deep"},
    "early_start": {"enabled": {"default": True}, "min_seats": 3, "join_cap": 180},
    "verify_light": {"enabled": {"default": True}, "cap": 14000, "head": 1200, "line_cap": 300, "lines_max": 60,
                     "tool_cap": 25, "sec": 420, "disallow": "Agent,Task"},
    "attach_check": {"enabled": {"default": True}},
    "review": {"seat_sec": 600, "answer_cap": 4000, "report_effort": "high"},
    "intensive": {"rounds_max": 3, "issues_max": 8, "out_cap": 1500, "summary_cap": 3000, "answer_cap": 3500,
                  "seat_calls": 24, "sec": 2400, "report_effort": "xhigh", "moderator_effort": "high"},
}


def r5f_conf(name):
    blk = ((load_protocol().get("r5f") or {}).get(name))
    out = dict(R5F_DEFAULT.get(name) or {})
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5f_on(job, name):
    """5F 기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5f.<기능>.enabled.<모드>(없으면 default) ③R5F_DEFAULT."""
    ov = job.get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5f_conf(name).get("enabled")
    mode = (job.get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5f_snapshot(job):
    return {f: r5f_on(job, f) for f in R5F_FEATURES}


def level_arg(d):
    """/api/ask level 칸 → review·deep·intensive 또는 빈 값(=기본). 한국어(검토·심화·심층) 받음 · 모르는 값 = ValueError(400)."""
    raw = d.get("level") if isinstance(d, dict) else d
    if raw in (None, ""):
        return ""
    v = LEVEL_ALIAS.get(re.sub(r"\s+", "", str(raw)).lower()) or LEVEL_ALIAS.get(re.sub(r"\s+", "", str(raw)))
    if not v:
        raise ValueError(f"level 은 review(검토)·deep(심화 검토)·intensive(심층 검토) 중 하나 — 받은 값 {raw!r}")
    return v


def level_of(job):
    """이 질의의 수준 — M1·M9 = 빈 값(수준 없음) · 호출자 값 · 없으면 규약 r5f.level.default(= deep · 지금 동작)."""
    mode = (job.get("mode") or "M1").upper()
    if mode not in LEVEL_MODES:
        return ""
    lv = job.get("level") or ""
    if lv in LEVELS:
        return lv
    d = str(r5f_conf("level").get("default") or "deep").strip()
    return d if d in LEVELS else "deep"


def level_label(job):
    lv = level_of(job)
    return LEVEL_KO.get(lv, "")


# ---------- 기계 검증 먼저(좌석 답 전체 · 언어모델 0)
def _has_ref(s):
    return bool(A("extract_case_numbers")(s) or ART_ANY_RE.search(s) or DOI_RE.search(s) or _URL_RE.search(s)
                or TREATY_RE.search(s) or BIB_RE.search(s))


def claim_lines(text, line_cap=300):
    """답 글 → 검증 대상 문장(사건번호·조문·DOI·URL·조약·서지가 들어 있는 줄·문장) — 표 구분 줄·빈 줄 제외."""
    out = []
    for para in re.split(r"\n+", text or ""):
        p = para.strip()
        if not p or re.fullmatch(r"[|:\-\s]+", p) or p.startswith(">"):
            continue
        sents = re.split(r"(?<=[.。!?])\s+", p) if not p.startswith("|") else [p]      # 문장 단위(표 행은 한 줄 그대로)
        for s in sents:
            s = s.strip()
            if len(s) >= 8 and _has_ref(s):
                out.append(s[:line_cap])
    return list(dict.fromkeys(out))


_SKIP_LAW = ("같은 법", "동법", "이 법", "법")


def pre_check(job, texts, oc="", conf=None):
    """좌석 답 {좌석: 글} → 기계 대조 항목 [dict(kind, key, seats, state PASS/FAIL/None, note, url)] — 사건번호(② 판정표 재사용) ·
       조문(DRF 현행 실재) · DOI(doi.org) · URL(열리는지만 · 5E url_check 설정). 언어모델 0."""
    ext = A("extract_case_numbers")
    known = {r.get("no"): r for r in (job.get("case_table") or []) if r.get("no")}
    items = {}
    for k, t in texts.items():
        for no in ext(t or ""):
            items.setdefault(("사건번호", no), dict(kind="사건번호", key=no, seats=[]))["seats"].append(k)
        for m, law, cands in statute_hits(t or ""):
            if not law or law in _SKIP_LAW or (law in ("법률", "령", "규칙") and len(cands) < 2):
                continue
            ver = CLAW.marker(t, m.start(), m.end(), law)
            key = (f"{law} 제{m.group(4)}조" + (f"의{m.group(5)}" if m.group(5) else "") + (f"({CLAW.ver_label(ver)})" if ver else ""))
            it = items.setdefault(("조문", key), dict(kind="조문", key=key, seats=[], law=law, art=int(m.group(4)),
                                                     branch=int(m.group(5)) if m.group(5) else None, law_cands=cands,
                                                     text=m.group(0).strip(), ver=ver))
            it["seats"].append(k)
        for m in DOI_RE.finditer(t or ""):
            d = m.group(0).rstrip(".,;")
            items.setdefault(("DOI", d), dict(kind="DOI", key=d, seats=[]))["seats"].append(k)
        for u in dict.fromkeys(row_urls(t or "")):
            items.setdefault(("URL", u), dict(kind="URL", key=u, seats=[]))["seats"].append(k)
            la = CU.law_article(u)                      # 회차 5T — 법제처 조문 주소는 없는 조문도 열리므로 조문 항목으로도
            if la:
                key = f"{la[0]} {_art_ko(*la[1:])}"
                items.setdefault(("조문", key), dict(kind="조문", key=key, seats=[], law=la[0], art=la[1], branch=la[2],
                                                    law_cands=[la[0]], text=key, ver=None))["seats"].append(k)
    for it in items.values():
        it["seats"] = list(dict.fromkeys(it["seats"]))
    rows = list(items.values())
    for it in rows:
        if it["kind"] == "사건번호":
            c = known.get(it["key"]) or {}
            st = c.get("status")
            it["state"] = "PASS" if st == "확인" else ("FAIL" if st == "미발견" else None)
            it["note"] = f"법제처 {st}" if st else "조회 안 됨"
    evs = CLAW.event_dates(job.get("question") or "", int(r5t_conf("law_history").get("event_dates") or 0))
    st_items = [dict(type="조문", row=i, text=it["text"], law=it["law"], art=it["art"], branch=it["branch"],
                     law_cands=it["law_cands"], ver=it.get("ver"), events=evs) for i, it in enumerate(rows) if it["kind"] == "조문"]
    if st_items and oc:
        try:
            check_statutes(st_items, oc, job.setdefault("_drf_cache", {}))
        except Exception as e:
            job["pre_check_err"] = type(e).__name__
    for s in st_items:
        it = rows[s["row"]]
        it["state"] = "OLD" if s.get("old") else "PASS" if s.get("machine") == "PASS" else ("FAIL" if s.get("machine") == "WARN" else None)
        it["note"] = s.get("machine_note") or ("법제처 키 없음 — 조회 안 함" if not oc else "조회 안 됨")
        if s.get("law_long"):
            it["key"] = s["text"] + (f"({CLAW.ver_label(it['ver'])})" if it.get("ver") else "")
        if s.get("art_text"):
            it["art_text"] = s["art_text"]
    rows += check_law_dates(texts, oc, job.setdefault("_drf_cache", {}))
    doi_items = [dict(type="서지", row=i, doi=it["key"], text=it["key"]) for i, it in enumerate(rows) if it["kind"] == "DOI"]
    if doi_items:
        try:
            check_dois(doi_items)
        except Exception:
            pass
        for s in doi_items:
            it = rows[s["row"]]
            it["state"] = s.get("machine") if s.get("machine") in ("PASS", "FAIL") else None
            it["note"] = s.get("machine_note") or "조회 안 됨"
    urls = [it["key"] for it in rows if it["kind"] == "URL"]
    if urls and r5e_on(job, "url_check"):
        c = dict(r5e_conf("url_check"))
        try:
            want = {}
            for t in texts.values():
                for u, vs in url_values(t).items():
                    want.setdefault(u, set()).update(vs)
            res = _check_urls_want(urls, c, job.setdefault("_url_cache", {}), want)
        except Exception as e:
            res = {}
            job["url_check_err"] = type(e).__name__
        for it in rows:
            if it["kind"] == "URL":
                r = res.get(it["key"]) or {}
                it["state"] = "OPEN" if r.get("state") == "열림" else ("CLOSED" if r.get("state") == "안 열림" else None)
                it["note"] = "URL " + (r.get("state") or "확인 안 함") + (f"({r['note']})" if r.get("note") else "")
    for it in rows:
        it.setdefault("state", None)
        it.setdefault("note", "조회 안 됨")
    return rows


_STATE_KO = {"PASS": "✅ 존재 확인", "OLD": "🕘 옛 조문(적용 시점 확인)", "FAIL": "❌ 없음", "OPEN": "URL 열림(주장 확인 아님)", "CLOSED": "URL 안 열림", None: "기계 대조 못 함"}


def pre_check_md(rows, cap=None, seat_label=None):
    lab = seat_label or _seat_label
    L = ["| 항목 | 종류 | 말한 좌석 | 기계 결과 |", "|---|---|---|---|"]
    for it in rows:
        L.append(f"| {str(it['key']).replace('|', '/')[:160]} | {it['kind']} | {', '.join(lab(s) for s in it['seats'])} | "
                 f"{_STATE_KO.get(it['state'], '기계 대조 못 함')} — {str(it.get('note', '')).replace('|', '/')[:260]} |")
    if not rows:
        L.append("| — | — | — | 대조할 사건번호·조문·DOI·URL 없음 |")
    s = "\n".join(L)
    return s[:cap] if cap and len(s) > cap else s


def pre_counts(rows):
    c = {"pass": 0, "fail": 0, "none": 0, "url_open": 0, "url_closed": 0}
    for it in rows:
        if it["kind"] == "URL":
            c["url_open" if it["state"] == "OPEN" else "url_closed" if it["state"] == "CLOSED" else "none"] += 1
        else:
            c["pass" if it["state"] == "PASS" else "fail" if it["state"] == "FAIL" else "none"] += 1
    return c


# ---------- 1-2 검증대장 가볍게
def _seat_texts(job, keys=None):
    out = {}
    for k in (keys or job.get("engines") or []):
        r = (job.get("results") or {}).get(k) or {}
        if r.get("usable") and not r.get("late") and (r.get("output") or "").strip():
            out[k] = r["output"]
    return out


def verify_light_prompt(job, question, texts, pre_rows, case_md, issues_md=""):
    c = r5f_conf("verify_light")
    cap, head = int(c.get("cap") or 14000), int(c.get("head") or 1200)
    line_cap, lines_max = int(c.get("line_cap") or 300), int(c.get("lines_max") or 60)
    tool_cap = int(c.get("tool_cap") or 25)
    q = (question or "").strip()
    bmd = bundle_md(job, pre_rows)                      # 회차 5K(4-4 ⓐ) — 조문 원문 묶음(법령마다 한 호출) · 끄면 빈 글
    qh = q[:3000] + (f"\n…(질문·첨부 이하 {len(q) - 3000:,}자 생략)" if len(q) > 3000 else "")
    heads = "\n\n".join(f"### {_seat_label(k)}\n" + t.strip()[:head] + (f"\n…(이하 {len(t.strip()) - head:,}자 — 아래 검증 대상 문장에 반영)"
                                                                         if len(t.strip()) > head else "")
                        for k, t in texts.items())
    passed = {(it["kind"], it["key"]) for it in pre_rows if it["state"] in ("PASS",)}
    lines = []
    for k, t in texts.items():
        for s in claim_lines(t, line_cap):
            lines.append((k, s))
    seen, uniq = {}, []
    for k, s in lines:
        key = re.sub(r"\s+", "", s)[:120]
        if key in seen:
            seen[key]["seats"].append(k)
            continue
        seen[key] = dict(text=s, seats=[k])
        uniq.append(seen[key])

    def only_passed(s):                                  # 그 문장의 근거가 전부 기계 확인됨 — 뒤로
        nos = A("extract_case_numbers")(s)
        sts = [f"{law} 제{m.group(4)}조" + (f"의{m.group(5)}" if m.group(5) else "") for m, law, _ in statute_hits(s)]
        keys = [("사건번호", n) for n in nos] + [("조문", x) for x in sts]
        return bool(keys) and all(kk in passed for kk in keys)
    uniq.sort(key=lambda x: (only_passed(x["text"]), len(x["seats"]) > 1))     # 기계로 못 본 것 · 단독 주장 먼저
    claim_md = "\n".join(f"- ({'·'.join(_seat_label(s) for s in x['seats'])}{' · 단독' if len(x['seats']) == 1 else ''}) {x['text']}"
                         for x in uniq[:lines_max])
    base_cap = tool_cap
    tool_cap = r5k_tool_cap(job, pre_rows, min(len(uniq), lines_max), base_cap)   # 회차 5K(4-4 ⓑ) — 법률 질의는 대상 수에 맞춰
    if tool_cap != base_cap:
        job["_r5k_cap"] = dict(tool_cap=tool_cap, base=base_cap, targets=min(len(uniq), lines_max))
    body = ("너는 법학 논문의 사실검증 담당이다. 아래는 같은 질문에 대한 여러 AI 답의 앞부분, 답에서 앱이 뽑은 「검증 대상 문장」, "
            "앱이 먼저 기계로 대조한 결과(법제처 사건번호·조문 · doi.org · URL 열림)다.\n\n"
            f"[질문(앞부분)]\n{qh}\n\n" + (f"[쟁점 목록 — 이 순서로 우선 검증]\n{issues_md}\n\n" if issues_md else "")
            + f"[엔진별 답 — 앞 {head:,}자씩]\n{heads}\n\n"
            "[기계 대조 결과 — 앱이 이미 확인함]\n" + pre_check_md(pre_rows, cap=4000) + "\n\n"
            f"[검증 대상 문장 — 기계로 못 본 것 · 한 좌석만 말한 것 먼저]\n{claim_md or '- (없음)'}\n\n"
            f"[법제처 자동조회]\n{case_md}\n\n" + bmd)
    task = ("작업: 검증 대상 문장의 사실(판례 판시요지·선고일, 조문 문언·준용관계, 문헌 서지, 수치)을 도구(WebSearch·WebFetch·MCP 법령정보·"
            "curl law.go.kr)로 원출처에서 확인하라.\n"
            "- 기계 대조 「✅ 존재 확인」 항목은 존재를 다시 조회하지 마라 — 결론이 그 판례의 판시나 조문 문언에 기대는 경우만 원문을 한 번 열어 대조.\n"
            "- 「❌ 없음」 항목은 오기인지 부존재인지 재검색해 판정.\n"
            "- 「🕘 옛 조문」·「⚠ 사건 날짜 당시」 항목은 문제 된 행위·처분이 언제인지와 부칙 경과규정을 보고 그 조문을 적용하는 것이 맞는지 판정.\n"
            "- 여러 좌석이 다르게 말한 것 · 한 좌석만 말한 것을 먼저 본다.\n"
            f"- 도구 호출은 모두 합쳐 {tool_cap}회 이내. 서브에이전트(Agent)는 쓰지 마라. 상한 안에 못 본 항목은 등급 「확인불가」 · 사유 「상한」.\n"
            "- 학술 문헌 원문의 보유 여부·검증 상태는 ur(attach_check·voice_report)·urscope(discover) MCP 도구로 확인할 수 있다. 판정은 검증대장이 한다.\n"
            + (BUNDLE_TASK if r5k_on(job, "verify_bundle") else "") + CASE_URL_RULE.get(verify_case_url(job), "") +
            "등급: VERIFIED(원문으로 확인) / PARTIAL(존재는 확인, 내용 미확인 또는 일부 불일치) / REJECTED(부존재 또는 원문과 불일치) / "
            "확인불가(도구로 접근 실패·상한).\n"
            "출력 형식(엄수): 먼저 표 하나 — | V# | 항목 | 주장 엔진 | 등급 | 확인 내용·근거(URL 또는 판례일련번호) |. "
            "기계 대조로 존재가 확인된 항목도 표에 넣되 등급은 네가 원문을 열어 본 경우만 VERIFIED, 아니면 PARTIAL(기계 존재 확인). "
            "그 아래 '확인 불가 사유' 목록. 추측으로 등급을 매기지 말 것. 한국어.")
    p = body + task
    if len(p) > cap + len(task):
        p = body[:cap] + "\n…(입력 상한 — 이하 생략)\n\n" + task
    return p


def verify_light(job, question, ordered, case_md, timeout, claude_cfg=None, oc="", keys=None, issues_md="", label="verify"):
    """③ 검증대장(가볍게) — 기계 검증 먼저 → 언어모델은 못 본 주장만 · 도구 호출·시간 상한(넘으면 그때까지 결과 + 「검증 일부」).
       → (ok, ledger). job['verify_light'] 에 입력 크기·기계 결과 수·상한 도달 여부."""
    c = r5f_conf("verify_light")
    texts = _seat_texts(job, keys)
    t0 = time.time()
    pre = pre_check(job, texts, oc)
    pre_sec = round(time.time() - t0, 1)
    prompt = verify_light_prompt(job, question, texts, pre, case_md, issues_md)
    cfg = dict(claude_cfg or (job.get("cfg") or {}).get("claude") or {})
    cfg["_disallow"] = str(c.get("disallow") or "")
    sec_cap = int(c.get("sec") or 420)
    if job.get("_r5k_cap"):                              # 회차 5K — 도구 상한을 늘린 만큼 시간 상한도(최대 sec_max)
        sec_cap = r5k_sec_cap(job, sec_cap, job["_r5k_cap"]["base"], job["_r5k_cap"]["tool_cap"])
        job["_r5k_cap"]["sec"] = sec_cap
    ctx = A("RunCtx")(job["id"], label)
    job.setdefault("_ctx", {})[label] = ctx
    if job.get("cancel"):
        ctx.request("cancel")
    prev = getattr(A("_CALL"), "ctx", None)
    A("_CALL").ctx = ctx
    t1 = time.time()
    vp = A("verify_pass")                               # 같은 호출 길(앱 verify_pass) — 회귀가 가짜로 바꿔 끼우면 그 가짜(prompt 인자 모름)를 그대로
    try:
        import inspect
        takes = "prompt" in inspect.signature(vp).parameters
    except (TypeError, ValueError):
        takes = False
    try:
        tmo = min(int(timeout or 1800), sec_cap)
        ok, out = (vp(question, ordered or [], case_md, tmo, cfg, prompt=prompt) if takes
                   else vp(question, ordered or [], case_md, tmo, cfg))
    finally:
        A("_CALL").ctx = prev
    partial = False
    if not ok and (ctx.ended == "timeout" or "시간초과" in (out or "")):
        got = ctx.text()
        if got.strip():
            ok, out, partial = True, got + f"\n\n> ⚠ 검증 일부 — 시간 상한 {sec_cap}초에서 끊음(그때까지 결과 · 표에 없는 항목은 확인 안 됨)", True
    info = dict(chars_in=len(prompt), pre_n=len(pre), pre_sec=pre_sec, pre=pre_counts(pre), sec=round(time.time() - t1, 1),
                partial=partial, cap_sec=sec_cap, tool_cap=(job.get("_r5k_cap") or {}).get("tool_cap") or int(c.get("tool_cap") or 25),
                disallow=cfg["_disallow"])
    job.setdefault("verify_light", {})[label] = info
    job.setdefault("_pre_rows", {})[label] = pre
    return ok, out


# ---------- 1-1·1-4 단계 겹치기 · 늦은 좌석 합류
def early_start_ok(job):
    """먼저 시작 — 심화 검토 · M2 길 · 시험 경로 replay 아님 · 늦은 좌석 상한(5D late_cap — 늦은 좌석을 빼는 길)을 켜지 않은 질의만."""
    return (level_of(job) == "deep" and r5f_on(job, "early_start") and not job.get("_replay")
            and (job.get("mode") or "") not in ("M3", "M9") and not feature_on(job, "late_cap"))


def early_ready(job, running):
    c = r5f_conf("early_start")
    eng = job.get("engines") or []
    if len(eng) < int(c.get("min_seats") or 3) or len(running) != 1:
        return False
    done = [k for k in eng if k not in running and (job["results"][k].get("usable"))]
    if len(done) < 2:
        return False
    g = _r5m_early_grace()          # 회차 5M(3-3) — 마지막으로 끝난 좌석 뒤 유예(초)가 지나야 먼저 시작 · 1~2초 차 스레드 순서로 길이 갈리던 경합(회귀 흔들림 원인) 막음
    return not g or time.time() - max(float(job["results"][k].get("end") or 0) for k in done) >= g


def _r5m_early_grace():
    """회차 5M(3-3) — protocol r5m.early_grace_sec(기본 2초 · 0 = 끔 = 5F 동작 그대로)."""
    try:
        v = (load_protocol().get("r5m") or {}).get("early_grace_sec")
        return max(0.0, float(2.0 if v in (None, "") else v))
    except (TypeError, ValueError):
        return 2.0


def late_watch_start(job, oc="", claude_cfg=None, rebut_on=True):
    """늦은 좌석이 오면 — ①사건번호 추가 조회 ②반박 1회(늦은 좌석이 다른 답을 반박) ③보충 검증대장(늦은 답만 · 가볍게)을 나란히.
       결과는 job['_late_rebut'] · ['_late_ledger'] 에(본 반박·검증대장과 경합하지 않게 따로) · 스레드를 돌려준다."""
    keys = list(job.get("_late_join") or [])
    job["late_join"] = [dict(seat=k, started=round(time.time(), 1)) for k in keys]

    def watch():
        while True:
            with A("LOCK"):
                pend = [k for k in keys if job["results"][k]["status"] == "running" and not job["results"][k].get("late")]
            if not pend or job.get("cancel") or job.get("_late_closed"):
                break
            time.sleep(0.5)
        for k in keys:
            r = job["results"][k]
            x = next((x for x in job["late_join"] if x["seat"] == k), {})
            if r.get("late") or r["status"] == "running":
                x["arrived"] = False
                continue
            x.update(arrived=True, at=round(time.time(), 1), usable=bool(r.get("usable")), sec=r.get("sec"))
            if not r.get("usable") or job.get("cancel"):
                continue
            if oc:
                try:
                    more = A("verify_cases")(job, oc, extra_text=r.get("output") or "",
                                             skip=[c.get("no") for c in (job.get("case_table") or [])])
                    if more:
                        with A("LOCK"):
                            job["case_table"] = (job.get("case_table") or []) + more
                except Exception:
                    pass
            ths = []
            if rebut_on:
                def rb(k=k):
                    texts = dict(job.get("_rebut_texts") or {}, **{k: r["output"]})
                    if len(texts) < 2:
                        return
                    p, letters = rebut_prompt(job, k, texts, "answer")
                    ok, out, meta, sec = _rebut_call(job, k, p)
                    parsed = parse_rebut(out, letters, "answer") if ok else dict(rows=[], fixes=[], split=[])
                    job.setdefault("_late_rebut", {})[k] = dict(ok=ok, out=out, sec=sec, letters=letters,
                                                                model=meta.get("model") or "", late_join=True, **parsed)
                ths.append(threading.Thread(target=rb, daemon=True))
            if job.get("verify"):
                def vf(k=k):
                    if (job.get("light_rule") or {}).get("light") is False:      # 회차 5M(3-3) — 5G light_rule 이 본 검증대장을 종전으로 돌린 질문은 보충 검증도 종전(옛 함수 그대로)
                        ok, led = A("verify_pass")(job.get("question") or "", [(A("ENGINE_DEFS")[k]["label"], True, job["results"][k].get("output") or "")],
                                                   "(보충 검증 — 늦게 온 좌석만)", job.get("timeout", 1800), claude_cfg)
                        job.setdefault("_late_ledger", {})[k] = (ok, led)
                        return
                    ok, led = verify_light(job, job.get("question") or "", None, "(보충 검증 — 늦게 온 좌석만)", job.get("timeout", 1800),
                                           claude_cfg, oc, keys=[k], label=f"verify_late_{k}")
                    job.setdefault("_late_ledger", {})[k] = (ok, led)
                ths.append(threading.Thread(target=vf, daemon=True))
            for th in ths:
                th.start()
            for th in ths:
                th.join()
    th = threading.Thread(target=watch, daemon=True)
    th.start()
    return th


def late_join_finish(job, th, ordered, ledger):
    """④ 종합 직전 — 늦은 좌석을 상한(join_cap 초)까지 더 기다린다. 오면 답·반박·보충 검증을 합치고, 안 오면 5D 꼴 「⏱ 늦어 제외」
       (답은 나중에 와도 run 폴더 seat_<좌석>_late.md · 종합에 넣지 않음). → (ordered, ledger, 무대 메모)."""
    cap = r5k_join_cap(job, float(r5f_conf("early_start").get("join_cap") or 180))     # 회차 5K(4-2 ⓐ) — 품질 우선·심층은 넉넉히
    t0 = time.time()
    th.join(cap)
    waited = round(time.time() - t0, 1)
    job["_late_closed"] = True
    notes = []
    for x in job.get("late_join") or []:
        k = x["seat"]
        r = job["results"][k]
        x["waited_after_verify"] = waited
        if r["status"] == "running" or not x.get("arrived"):
            line = f"⏱ {_seat_label(k)} 늦어 제외 — 검증대장 뒤 {round(waited)}초 더 기다림(상한 {round(cap)}초 · 답이 오면 run 폴더 seat_{k}_late.md · 종합에는 넣지 않음)"
            with A("LOCK"):
                job.setdefault("late", []).append(dict(seat=k, waited=waited, cap=cap, line=line))
                r.update(status="partial", usable=False, late=True, end=time.time(),
                         sec=round(time.time() - (r.get("t0") or time.time()), 1), output=f"[{line}]",
                         badge=(job.get("settings") or {}).get(k, "") + " · 늦어 제외", fallback=True,
                         meta=dict(model="", fallback="", notes=[line], warnings=[], badge="", quota="",
                                   stderr_tail=[], net=False, path="", mode=""))
            notes.append(line)
            continue
        lr = (job.get("_late_rebut") or {}).get(k)
        if lr:
            job.setdefault("rebut", {})[k] = lr
            job["issues"] = list(job.get("issues") or []) + rebut_issues(dict(job, rebut={k: lr}))
            d = job.get("run_dir")
            if d:
                try:
                    write_atomic(os.path.join(d, f"rebut_{k}.md"),
                                 f"# {_seat_label(k)} — 교차 반박 1바퀴(늦게 합류) · {lr['sec']}초 · {'PASS' if lr['ok'] else 'FAIL'}\n\n"
                                 "> 가린 이름: " + ", ".join(f"{v}={_seat_label(y)}" for y, v in (lr.get("letters") or {}).items())
                                 + "\n\n" + (lr.get("out") or "") + "\n")
                except Exception:
                    pass
        ll = (job.get("_late_ledger") or {}).get(k)
        if ll and ll[0]:
            ledger = (ledger or "") + f"\n\n[보충 검증대장 — 늦게 합류한 {_seat_label(k)} 답]\n" + ll[1]
        notes.append(f"{_seat_label(k)} 합류 — 검증대장 시작 뒤 도착 · 반박 {'1' if lr else '0'} · 보충 검증 {'있음' if ll and ll[0] else '없음'}")
    ordered = A("_ordered")(job)
    return ordered, ledger, " · ".join(notes)


# ---------- 1-5 첨부 대조 검사
_DOC_N = r"(?:판결문|결정문|판결서|결정서|판결\s*원문|결정\s*원문|원문|정본|계약서|회의록|녹취록|진술서|의견서|공문|등본|증명서|사본|원본)"
_QUAL = {"항소심": "2심", "제2심": "2심", "2심": "2심", "고등법원": "2심", "고법": "2심", "제1심": "1심", "1심": "1심", "지방법원": "1심",
         "지법": "1심", "상고심": "3심", "대법원": "3심", "파기환송심": "환송", "환송심": "환송", "재심": "재심", "헌재": "헌재", "헌법재판소": "헌재"}
_NEG_MARK = re.compile(r"미확보|미입수|미수령|확보\s*(?:뒤|후|전|대기)|입수\s*(?:뒤|후|전)|확보하지\s*못|입수하지\s*못|확보되지\s*않|입수되지\s*않|"
                       r"보유하지\s*않|받지\s*못|구하지\s*못|열람하지\s*못|대기\s*자료|보강\s*대기|원문\s*없음|보유\s*원문\s*없음|미수록|NOT_FOUND|확보\s*안\s*됨")
_POS_MARK = re.compile(r"(?:이미\s*)?(?:확보(?:되어|돼|됐|되었|된|했|하였|한|하고|해\s*두|하여)|보유(?:하고|한|중|했|하였|하여)|입수(?:했|하였|한|된|되어)|"
                       r"갖고\s*있|가지고\s*있|손에\s*넣)")


def _attach_blocks(question):
    """질문 뒤에 붙은 첨부(「=== 첨부: 이름 ===」) → [(이름, 글)]."""
    out = []
    parts = re.split(r"(?m)^=== (?:첨부|문서): (.+?) ===$", question or "")
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i].strip(), parts[i + 1]))
    return out


def _keys_of(s):
    """→ (사건번호, 심급 갈래(1심·2심·3심 …), 문서 낱말) — 심급 낱말은 갈래로 모은다(항소심 = 고등법원 = 제2심)."""
    nos = set(A("extract_case_numbers")(s))
    quals = {v for q, v in _QUAL.items() if q in s}
    docs = {re.sub(r"\s+", "", m.group(0)) for m in re.finditer(_DOC_N, s)}
    return nos, quals, docs


def attach_negatives(question):
    """첨부에서 「미확보·대기·원문 없음」 표지가 붙은 줄 → [dict(file, line_no, text, nos, quals, docs)]."""
    out = []
    for name, body in _attach_blocks(question):
        for i, ln in enumerate((body or "").splitlines(), 1):
            if not _NEG_MARK.search(ln):
                continue
            subj = ln
            if ln.strip().startswith("|"):                 # 표 행 — 문서·사건번호가 든 칸만 대상(다른 칸의 「1심 판단만 서술」 같은 낱말은 대상 아님)
                cells = [c for c in ln.strip().strip("|").split("|")]
                subj = " ".join(c for c in cells if re.search(_DOC_N, c) or A("extract_case_numbers")(c)) or ln
            nos, quals, docs = _keys_of(subj)
            if nos or docs:
                out.append(dict(file=name, line_no=i, text=ln.strip()[:300], nos=nos, quals=quals, docs=docs))
    return out


def _sentences(text):
    for para in re.split(r"\n+", text or ""):
        for s in re.split(r"(?<=[.。!?])\s+|(?<=다\.)\s*|(?<=다)\s*(?=[-·•]\s)", para):
            s = s.strip()
            if s:
                yield s


def attach_check(job, report="", texts=None):
    """종합(report) · 좌석 답(texts {좌석: 글}) 의 「확보·보유」 단정을 첨부의 부재 표지와 대조 → [dict(where, seat, text, file, line_no, attach,
       why)]. 어긋남 = 같은 사건번호 · 또는 같은 심급 낱말 + 같은 문서 낱말(판결문 등). 언어모델 0."""
    neg = attach_negatives(job.get("question") or "")
    if not neg:
        return []
    out = []
    srcs = [("종합", "", report)] + [("좌석 답", k, t) for k, t in (texts or {}).items()]
    for where, seat, text in srcs:
        for s in _sentences(text):
            m = _POS_MARK.search(s)
            if not m:
                continue
            if re.search(r"(?:않|못|없|아니|전까지|뒤에|후에)\s*[^\s]{0,4}$", s[m.end():m.end() + 12]):
                continue
            nos, quals, docs = _keys_of(s)
            if not (nos or docs):
                continue
            for n in neg:
                hit_no = nos & n["nos"]
                hit_q = (quals & n["quals"]) and (docs & n["docs"])
                if hit_no or hit_q:
                    why = (f"사건번호 {', '.join(sorted(hit_no))}" if hit_no else
                           f"{'·'.join(sorted(quals & n['quals']))} {'·'.join(sorted(docs & n['docs']))}")
                    out.append(dict(where=where, seat=seat, text=s[:240], file=n["file"], line_no=n["line_no"],
                                    attach=n["text"][:200], why=why))
                    break
    seen, uniq = set(), []
    for x in out:
        key = (x["where"], x["seat"], x["text"][:80])
        if key not in seen:
            seen.add(key)
            uniq.append(x)
    return uniq


def attach_head(report, rows):
    """결론 머리(「## 1. 결론」 바로 아래 · 없으면 맨 앞)에 「⚠ 첨부와 어긋남 n건」 1줄 + 끝에 대조표. 0건이면 그대로."""
    if not rows:
        return report
    a = sum(1 for x in rows if x["where"] == "종합")
    b = len(rows) - a
    line = (f"> ⚠ 첨부와 어긋남 {len(rows)}건(보고서 {a} · 좌석 답 {b}) — 첨부가 「미확보·대기·원문 없음」이라 적은 자료를 「확보·보유」로 단정한 문장"
            "(끝의 「첨부 대조」 · 기계 대조 — 사람 확인 몫)\n")
    mm = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", report or "")
    head = (report[:mm.end()] + "\n" + line + report[mm.end():]) if mm else (line + "\n" + (report or ""))
    L = ["", "## 첨부 대조", "", "> 앱이 기계로 대조 — 보고서·좌석 답의 「확보·보유·입수」 단정 ↔ 첨부의 「미확보·대기·원문 없음」 표지(같은 사건번호 · 또는 같은 심급+문서 낱말)", "",
         "| # | 어디 | 문장 | 첨부(파일·줄) | 첨부 표지 | 겹친 것 |", "|---|---|---|---|---|---|"]
    for i, x in enumerate(rows, 1):
        w = x["where"] + (f"({_seat_label(x['seat'])})" if x["seat"] else "")
        L.append(f"| {i} | {w} | {x['text'].replace('|', '/')} | {x['file']} · {x['line_no']}줄 | {x['attach'].replace('|', '/')} | {x['why']} |")
    return head.rstrip() + "\n" + "\n".join(L) + "\n"


# ---------- 2-1 검토(review) — 좌석 답 → 기계 검증 → 간결 종합
def review_prompt(job, question, ordered, pre_rows, att_rows):
    c = r5f_conf("review")
    cap = int(c.get("answer_cap") or 4000)
    used = [(lab, out) for lab, ok, out in ordered if ok and (out or "").strip()]
    ans = "\n\n".join(f"### {lab}\n" + out.strip()[:cap] + (f"\n…(이하 {len(out.strip()) - cap:,}자 생략)" if len(out.strip()) > cap else "")
                      for lab, out in used)
    att = ("\n\n[첨부 대조 — 앱이 기계로 찾은 어긋남]\n" + "\n".join(f"- {x['text']} ↔ 첨부 {x['file']} {x['line_no']}줄: {x['attach']}" for x in att_rows)
           if att_rows else "")
    return ("너는 재판장이다. 빠른 판단(검토)용 짧은 종합보고서를 쓴다. 언어모델 검증대장·교차 반박은 거치지 않았고, 앱이 사건번호·조문·DOI·URL 만 "
            "기계로 대조했다. 아래 자료만으로 쓴다.\n\n"
            f"[질문]\n{question}\n\n[엔진별 답변]\n{ans}\n\n[기계 대조 결과]\n{pre_check_md(pre_rows, cap=5000)}{att}\n\n"
            "# 최종보고서\n## 1. 결론\n질문에 대한 직접 답 3~5문장(질문이 번호 목록이면 번호마다). 단정할 것과 유보할 것을 문장으로 구분.\n"
            "## 2. 근거\n결론을 받치는 근거를 | 주장 | 근거(사건번호·조문·URL·서지) | 기계 대조 | 표로 — 기계 대조 칸은 위 결과(존재 확인·없음·대조 못 함)를 그대로.\n"
            "## 3. 갈린 점\n엔진 사이에 갈린 판단만 한 줄씩(없으면 「없음」).\n"
            "## 4. 확인 필요\n기계 대조로 존재가 확인되지 않은 근거 · 엔진 하나만 말한 사실 · 원문을 열어 봐야 할 것을 한 줄씩.\n"
            "규칙: 엔진 답에 없는 사실을 새로 만들지 말 것 · 기계 대조 「없음」 근거로 결론을 세우지 말 것 · 검증대장·판례일련번호 같은 내부 용어 금지 · "
            "짧게(전체 2,500자 이내) · 한국어 ~한다체." + ((" " + CONFIRM_LINE) if r5g_on(job, "unconfirmed_check") else ""))


def review_path(job, q, t, ordered, case_md, oc):
    """검토(review) — 언어모델 검증대장·반박 없음. 기계 검증(사건번호 ② · 조문 · DOI · URL · 첨부 대조) → 간결 종합(Claude · 도구 끔)."""
    stages = job.setdefault("stages", [])
    t1 = time.time()
    texts = _seat_texts(job)
    pre = pre_check(job, texts, oc)
    att = attach_check(job, "", texts) if r5f_on(job, "attach_check") else []
    pc = pre_counts(pre)
    job["_pre_rows"] = {"review": pre}
    with A("LOCK"):
        job["verify_status"] = "done"
        job["verify_output"] = ("(검토 — 언어모델 검증대장 없음 · 앱 기계 대조만)\n\n" + pre_check_md(pre))
    stages.append(dict(name="③ 기계 대조(검토)", ran="실행", sec=time.time() - t1,
                       note=f"항목 {len(pre)} · 존재 확인 {pc['pass']} · 없음 {pc['fail']} · 대조 못 함 {pc['none']} · URL 열림 {pc['url_open']}"
                            + (f" · 첨부 어긋남 {len(att)}" if att else "")))
    for it in pre:
        if it["state"] == "FAIL":
            x = make_issue(job, "기계(검토)", {"사건번호": "사건번호", "조문": "조문", "DOI": "서지"}.get(it["kind"], "논리"),
                           f"{it['key']} — {it['note']}", target={"file": "답변", "위치": ", ".join(_seat_label(s) for s in it["seats"])},
                           severity="상", evidence={"url": "", "면·조": "", "client": "machine"}, verdict="FAIL")
            x["review_phase"] = "review"
            job.setdefault("issues", []).append(x)
    with A("LOCK"):
        job["report_status"] = "running"
    cfg = dict((job.get("cfg") or {}).get("claude") or {})
    cfg["tools"] = ""
    cfg["effort"] = str(r5f_conf("review").get("report_effort") or "high")
    sctx = A("RunCtx")(job["id"], "report")
    job.setdefault("_ctx", {})["report"] = sctx
    A("_CALL").ctx = sctx
    A("_meta_begin")()
    t2 = time.time()
    ok, out = A("ask_claude")(review_prompt(job, q, ordered, pre, att) + ("\n\n" + synth_frame_rule(job) if synth_frame_rule(job) else ""), t, cfg)   # 회차 5K — 절 순서
    rmeta = A("call_meta")()
    A("_CALL").ctx = None
    rep = re.sub(r"^\s*═+[^\n]*═+\s*$", "", out or "", flags=re.M).strip() if ok else out
    if ok:
        head = (f"> ⓘ 검토(빠른 판단) — 언어모델 검증대장·교차 반박 없음 · 기계 대조만: 존재 확인 {pc['pass']} · 없음 {pc['fail']} · "
                f"대조 못 함 {pc['none']} · URL 열림 {pc['url_open']}(열림 ≠ 주장 확인) · 중요·어려운 결정은 심층 검토\n")
        mm = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", rep)
        rep = (rep[:mm.end()] + "\n" + head + rep[mm.end():]) if mm else head + "\n" + rep
        if att:
            rep = attach_head(rep, att)
        rep = rep.rstrip() + "\n\n## 기계 대조 결과\n\n" + pre_check_md(pre) + "\n"
        if r5g_on(job, "unconfirmed_check"):             # 회차 5G(4-1)
            rep = unconfirmed_apply(job, rep, "")
    job["attach_mismatch"] = att
    with A("LOCK"):
        job["report_status"] = "done" if ok else "error"
        job["report_output"] = rep
        job["internal_output"] = ""
        job["report_meta"] = rmeta
        job["review_status"] = "idle"
    stages.append(dict(name=f"④ 간결 종합 ({synth_who(rmeta)})", ran="실행", sec=time.time() - t2, note="성공" if ok else "실패"))
    stages.append(dict(name="⑤ 재검토", ran="생략", sec=0, note="검토 수준 — 없음"))


# ---------- 2-3 심층 검토(intensive) — 다회 토의
_ISSUE_HEAD = "| 쟁점 id | 쟁점(한 줄) | 입장별 답 |"
_DEBATE_HEAD = "| 쟁점 id | 입장(유지/바꿈/양보) | 지금 입장(한 줄) | 근거(URL·사건번호·조문 — 새 근거면 앞에 「새」) | 상대 근거의 약점 |"


def _letters(keys):
    return {k: "ABCDEFG"[i] for i, k in enumerate(keys)}


def moderator_prompt(job, texts, letters, kind="answer"):
    c = r5f_conf("intensive")
    cap, nmax = int(c.get("answer_cap") or 3500), int(c.get("issues_max") or 8)
    q = (job.get("criteria") if kind == "issues" else job.get("question")) or job.get("question") or ""
    q = q.strip()
    qh = q[:2500] + (f"\n…(이하 {len(q) - 2500:,}자 생략)" if len(q) > 2500 else "")
    parts = "\n\n".join(f"### 답 {letters[k]}\n" + fit_seat_answer(job, mask_names(t).strip(), cap, "moderator", letters[k])     # 회차 5I(3-1) — 표면 결정별 줄임
                          for k, t in texts.items())
    what = "검수자들의 지적 목록" if kind == "issues" else "답"
    return ("[심층 검토 — 사회자] 너는 토의 사회자다. 어느 회사·어느 답의 편도 들지 않고, 결론을 내지 않는다. 아래 "
            f"{what}(이름을 가리고 A·B·C 로 적었다)에서 판단이 갈리거나 근거가 엇갈리는 쟁점만 뽑아라 — 최대 {nmax}개 · 중요한 것부터.\n"
            "모두 같은 말을 하는 것은 쟁점이 아니다. 한 답만 말했고 다른 답이 다루지 않은 중요한 주장은 쟁점으로 넣어도 된다.\n\n"
            f"출력 형식(엄수): 표 하나 — {_issue_head(job)} (쟁점 id = I1, I2 … · 입장별 답 = 「A·C: 한 줄 / B: 한 줄」 꼴). "
            "갈린 것이 없으면 표 없이 「쟁점 없음」 한 줄.\n\n" + _options_rule(job) +           # 회차 5H(1-2) — 선택지 칸
            f"[질문(앞부분)]\n{qh}\n\n[{what} — 이름 가림]\n{parts}")


def parse_issues(text, nmax=8):
    out = []
    for cells in table_rows(text or ""):
        if not cells or cells[0] in ("쟁점 id", "id") or cells[0].startswith("쟁점"):
            continue
        m = re.match(r"I?\s*(\d+)", cells[0])
        if not m:
            continue
        cells += [""] * (3 - len(cells))
        x = dict(id=f"I{int(m.group(1))}", text=cells[1].strip()[:300], sides=cells[2].strip()[:400])
        if len(cells) > 3:                                  # 회차 5H(1-2) — 선택지 칸(4열)
            o = parse_options(cells[3])
            if o:
                x["options"] = o
        out.append(x)
        if len(out) >= nmax:
            break
    return out


def debate_prompt(job, me, r, issues, letters, prev_md, texts, ledger_md, devil=False, kind="answer"):
    c = r5f_conf("intensive")
    out_cap = int(c.get("out_cap") or 1500)
    mine = mask_names(texts.get(me) or "").strip()[:1500]
    iss = "\n".join(f"- {x['id']} {x['text']} — {x['sides']}" + opt_str(x) for x in issues)     # 회차 5H — 선택지(없으면 종전과 같음)
    p = (f"[심층 토의 — 바퀴 {r}] 같은 질문을 여러 좌석이 토의한다(이름을 가리고 A·B·C 로 적었다 · 너는 「{letters.get(me, '?')}」). "
         f"남은 쟁점마다 표 한 줄로 답하라 — 전체 {out_cap:,}자 이내 · 새 조사는 꼭 필요한 것만.\n"
         "입장 = 유지(근거가 여전히 낫다) / 바꿈(상대 근거가 낫다 — 바뀐 입장을 적는다) / 양보(일부 인정). "
         "판단은 근거로 한다 — 다수가 그렇게 말한다는 것은 근거가 아니다.\n\n"
         f"출력 형식(엄수): 표 하나 — {_debate_head(job)}\n\n" + _converge_rule(job))     # 회차 5G — 결론 칸(정해진 꼴)
    if devil:
        p += ("[반대 논증 담당 — 이번 바퀴 너의 의무] 쟁점마다 다수 입장(가장 많은 좌석이 선 쪽)에 대해 가장 강한 반대 논증을 쓴다. "
              "너의 진짜 입장은 「지금 입장」 칸에 그대로 적고, 반대 논증은 「상대 근거의 약점」 칸에 「반대 논증:」으로 시작해 쓴다. "
              "근거 없는 반대는 쓰지 마라.\n\n")
    p += f"[남은 쟁점]\n{iss}\n\n"
    if ledger_md:
        p += f"[검증대장 요약 — 원출처로 확인한 결과(기계 대조 포함)]\n{ledger_md}\n\n"
    if prev_md:
        p += f"[이전 바퀴 요약]\n{prev_md}\n\n"
    if r == 1:
        p += f"[너의 처음 답(앞부분)]\n{mine}\n\n"
    q = (job.get("criteria") if kind == "issues" else job.get("question")) or job.get("question") or ""
    p += "[질문(앞부분)]\n" + q.strip()[:1500]
    return guide_head(job) + p


def parse_debate(text, ids):
    rows = []
    for cells in table_rows(text or ""):
        if not cells or cells[0].startswith("쟁점"):
            continue
        m = re.match(r"I?\s*(\d+)", cells[0])
        if not m or f"I{int(m.group(1))}" not in ids:
            continue
        key = None
        if len(cells) >= 6:                                 # 회차 5G — 결론 칸(정해진 꼴)이 있는 꼴: id · 입장 · 결론 · 지금 입장 · 근거 · 약점
            key = cells[2].strip()[:60]
            cells = cells[:2] + cells[3:]
        cells += [""] * (5 - len(cells))
        st = cells[1].strip()
        stance = "바꿈" if "바꿈" in st or "변경" in st else ("양보" if "양보" in st else "유지")
        basis = cells[3].strip()
        rows.append(dict(issue=f"I{int(m.group(1))}", stance=stance, pos=cells[2].strip()[:300], basis=basis[:300],
                         new=bool(re.match(r"^\s*[「\[(]?새", basis)), weak=cells[4].strip()[:300], key=key))
    return rows


def _debate_call(job, key, prompt, r):
    """토의 1회 — 좌석 호출 상한(질의 limits.seat_calls · intensive.seat_calls 중 작은 값)을 센다 · review_phase = debate_r<n>."""
    lim = min(int((job.get("limits") or {}).get("seat_calls") or 20), int(r5f_conf("intensive").get("seat_calls") or 24))
    rpd = (job.get("_replay_debate") or {}).get("rounds")
    if rpd is not None:                                  # 회차 5G — 시험 경로(replay_upto=debate) — 저장된 토의 답을 다시 쓴다(좌석 호출 0)
        got = (rpd.get(r) or {}).get(key)
        with A("LOCK"):
            job.setdefault("debate_calls", []).append(dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key,
                                                           model="재사용", effort="", sec=0.0, ok=bool(got and got[0]),
                                                           review_phase=f"debate_r{r}", label=f"심층 토의 바퀴 {r}(재사용)",
                                                           chars_in=len(prompt), chars_out=len((got or (0, ""))[1]), replayed=True))
        if not got:
            return False, "[재사용 없음 — 토의 생략]", {}, 0.0
        return bool(got[0]), got[1], {"model": "재사용"}, 0.0
    with A("LOCK"):
        used = len(job.get("engines") or []) + len(job.get("rebut_calls") or []) + len([c for c in job.get("debate_calls") or [] if not c.get("replayed")])
        if used >= lim:
            job.setdefault("limit_hit", []).append(f"좌석 호출 상한 {lim}회 도달 — {key} 토의 바퀴 {r} 생략")
            return False, "[상한 도달 — 토의 생략]", {}, 0.0
        job.setdefault("debate_calls", []).append(dict(seat=key, pending=True))
        slot = len(job["debate_calls"]) - 1
    prompt = CTRL_RE.sub("", prompt)
    ctx = A("RunCtx")(job["id"], f"{key}:debate{r}")
    job.setdefault("_ctx", {})[f"{key}:debate{r}"] = ctx
    if job.get("cancel"):
        ctx.request("cancel")
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    cfg = dict((job.get("cfg") or {}).get(key) or {})
    cfg.pop("_attach", None)
    if key == "claude":
        cfg["tools"] = ""
    if key == "pplx":
        cfg["research"] = ""
    if key == "codex":
        cfg["mode"] = "fast"
    cfg = r5i_debate_cfg(job, key, cfg)                  # 회차 5I(2-1) — 토의 바퀴만 모델·노력 값 칸(빈 값 = 그대로)
    t0 = time.time()
    try:
        ok, out = A("call_engine")(key, prompt, int(r5d_conf("rebut").get("timeout") or 600), cfg, job)
    except Exception as e:
        ok, out = False, f"[어댑터 예외] {type(e).__name__}: {e}"
    meta = A("call_meta")()
    A("_CALL").ctx = None
    sec = round(time.time() - t0, 1)
    with A("LOCK"):
        job["debate_calls"][slot] = dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key,
                                         model=meta.get("model") or "", effort=cfg.get("effort", ""), sec=sec, ok=bool(ok),
                                         review_phase=f"debate_r{r}", label=f"심층 토의 바퀴 {r}", chars_in=len(prompt),
                                         chars_out=len(out or ""))
    return ok, out or "", meta, sec


def _devil_seat(keys, r):
    """바퀴 2부터 반대 논증 담당 — 사회자(Claude)와 다른 회사 좌석을 돌아가며(없으면 전 좌석에서)."""
    pool = [k for k in keys if k != "claude"] or list(keys)
    return pool[(r - 2) % len(pool)] if r >= 2 and pool else ""


def summarize_round(rows_by_seat, letters, issues, cap=3000):
    L = []
    for x in issues:
        L.append(f"- {x['id']} {x['text'][:120]}")
        for k, rows in rows_by_seat.items():
            for rw in rows:
                if rw["issue"] == x["id"]:
                    L.append(f"  - {letters.get(k, '?')} {rw['stance']}" + (" (쉼 — 직전 그대로)" if rw.get("rested") else "")     # 회차 5H
                             + (f" [결론 {str(rw['key'])[:30]}]" if rw.get("key") else "")
                             + f" — {rw['pos'][:160]}" + (f" · 근거 {rw['basis'][:100]}" if rw["basis"] else "")
                             + (f" · 약점 {rw['weak'][:100]}" if rw["weak"] else ""))
    s = "\n".join(L)
    return s[:cap] + ("\n…(요약 상한)" if len(s) > cap else "")


_SYN_HEAD = "| 쟁점 | 결론 | 이긴 근거 | 진 근거와 이유 | 남은 이견 |"


def intensive_report_prompt(job, ordered, ledger, deb, att_rows, kind="answer"):
    c = r5f_conf("intensive")
    rd = r5g_on(job, "readable")                                         # 회차 5G — 읽기 쉬움 · 미확인 값 「확인 필요」 1줄(M2 만 — M3 종합은 문서 본문을 받지 않음)
    uc = r5g_on(job, "unconfirmed_check") and (kind != "issues" or _truthy(r5g_conf("m3_synth").get("confirm_line")))
    cap = int(c.get("answer_cap") or 3500)
    used = [(lab, out) for lab, ok, out in ordered if ok and (out or "").strip()]
    ans = "\n\n".join(f"### {lab}\n" + fit_seat_answer(job, out.strip(), cap, "synth", lab) for lab, out in used)     # 회차 5I(3-1)
    letters = deb.get("letters") or {}
    iss = "\n".join(f"- {x['id']} {x['text']} — 처음 입장: {x['sides']}" + opt_str(x) for x in deb.get("issues") or []) or "- (쟁점 없음)"
    names = ", ".join(f"{v} = {_seat_label(k)}" for k, v in letters.items())
    rounds = "\n".join(f"- 바퀴 {x['r']}: 바뀐 입장 {x['changed']} · 새 근거 {x['new']} · 다음 바퀴로 {len(x['left'])}쟁점"
                       + (f" · 반대 논증 {letters.get(x['devil'], '')}" if x.get("devil") else "") for x in deb.get("rounds") or [])
    att = ("\n[첨부 대조 — 앱이 기계로 찾은 어긋남]\n" + "\n".join(f"- {x['text']} ↔ 첨부 {x['file']} {x['line_no']}줄: {x['attach']}" for x in att_rows) + "\n"
           if att_rows else "")
    q = (job.get("criteria") if kind == "issues" else job.get("question")) or job.get("question") or ""
    cmd = converge_md(deb)
    if rd:
        sec2 = (f"## 2. 쟁점별 판단\n표 하나 — {_SYN_HEAD_5G} — 쟁점마다 한 줄. 「질문 번호·쟁점」 칸 = 질문이 번호 목록이면 그 번호(예: 「결정 4」)와 "
                "쟁점 이름을 짧게(10자 안팎) — ★쟁점 id(I1·I2 …)는 쓰지 않는다 · 표의 줄은 질문 번호 순서로(한 번호에 쟁점이 여럿이면 줄을 나눔 · "
                "쟁점이 없는 번호도 한 줄). 「좌석별 견해」 칸 = 좌석마다 마지막 결론을 「A: 한 줄」로, 좌석 사이는 「<br>」로 잇는다(이름 가림 글자 그대로 · "
                "회사·모델 이름 금지). 「이긴 근거」에는 사건번호·조문·URL·서지를 원문 표기 그대로(없으면 「없음」) · 「진 근거와 이유」는 왜 졌는지 · "
                "「남은 이견」은 토의 뒤에도 갈린 것(갈림 확정 쟁점은 반드시 · 없으면 「없음」). 확신 정도 칸은 앱이 근거의 기계 확인으로 붙인다 — 쓰지 마라. "
                "★칸마다 두 문장 이내 — 더 필요한 설명은 표 바로 아래 「### 쟁점별 보충」에 질문 번호를 앞에 붙여 문단으로 쓴다(회차 5G 2-1~2-3 — 채점자 지적 "
                "「내부 쟁점 번호와 긴 표 칸으로 읽기 어렵고 좌석별 견해차를 드러내지 못했다」 고침).\n")
        who = "본문에서 쟁점 id(I1 …) 대신 질문 번호·쟁점 이름으로 말하고, 좌석 글자(A·B·C)는 「좌석별 견해」 칸에서만 쓸 것"
        sec2 += synth_cap_rule(job)                     # 회차 5H(2-2) — 「쟁점별 보충」 상한(끄면 빈 글)
    else:
        sec2 = (f"## 2. 쟁점별 판단\n표 하나 — {_SYN_HEAD} — 쟁점마다 한 줄 · 「이긴 근거」에는 사건번호·조문·URL·서지를 원문 표기 그대로(없으면 「없음」) · "
                "「진 근거와 이유」는 왜 졌는지 · 「남은 이견」은 토의 뒤에도 갈린 것(없으면 「없음」). 확신 정도 칸은 앱이 근거의 기계 확인으로 붙인다 — 쓰지 마라. "
                "★질문이 번호 목록이면 표의 줄을 질문 번호 순서로 놓고 쟁점 칸 앞에 그 번호를 적는다(한 번호에 쟁점이 여럿이면 줄을 나눔 · 쟁점이 없는 번호도 한 줄) · "
                "칸마다 두 문장 이내(회차 5F 3-3 — 읽기 쉬움 감점 「질문 번호 순이 아니고 칸이 빽빽」 고침).\n")
        who = "「A·B」 글자 대신 쟁점 id 와 근거로 말할 것"
    return ("너는 재판장이다. 심층 검토(다회 토의)의 판결문 꼴 종합보고서를 쓴다. 판단은 근거로 한다 — 다수결로 정하지 않는다. "
            "아래 자료만으로 쓴다.\n\n"
            f"[질문]\n{q}\n\n[엔진별 처음 답변]\n{ans}\n\n[검증대장]\n{ledger or '(없음)'}\n\n"
            f"[쟁점(사회자)]\n{iss}\n\n[토의 경과]\n{rounds or '- (토의 0바퀴)'}\n\n{cmd}[마지막 바퀴 입장 — {names}]\n{deb.get('prev_md') or '(없음)'}\n{att}\n"
            "# 최종보고서\n## 1. 결론\n질문에 대한 직접 답 3~5문장(질문이 번호 목록이면 번호마다). 단정할 것과 유보할 것을 문장으로 구분.\n"
            + sec2 +
            "## 3. 사람이 확인할 것\n원문을 열어 봐야 하는 근거 · 검증대장에서 확인되지 않은 사실 · 첨부와 어긋나는 서술을 한 줄씩.\n"
            "## 4. 유보 사항\n본문에서 뺀 것을 한 줄씩(무엇을·왜).\n"
            f"규칙: 검증대장·토의에 없는 사실을 새로 만들지 말 것 · REJECTED 를 근거로 쓰지 말 것 · {who} · "
            "판례일련번호·[V#]·「검증대장」 같은 내부 용어는 표 밖 본문에 쓰지 말 것 · 1~4절 앞뒤로 같은 근거를 되풀이하지 말 것 · 한국어 ~한다체."
            + ((" " + CONFIRM_LINE) if uc else ""))


def _confidence(basis, job, oc):
    """확신 정도 — 근거 칸의 기계 확인으로만(숫자 0): 높음 = 사건번호·조문·DOI 가 있고 전부 기계 존재 확인 · 낮음 = 근거 없음·기계 확인 실패 ·
       보통 = 그 밖(대조 경로 없음 · URL 만 · 조회 안 됨)."""
    b = (basis or "").strip()
    if not b or b in ("없음", "-", "—"):
        return "낮음", "근거 없음"
    rows = pre_check(job, {"_": b}, oc)
    route = [x for x in rows if x["kind"] != "URL"]
    if any(x["state"] == "FAIL" for x in route):
        return "낮음", "기계 확인 실패 — " + ", ".join(x["key"] for x in route if x["state"] == "FAIL")
    if route and all(x["state"] == "PASS" for x in route):
        return "높음", "기계 존재 확인 — " + ", ".join(x["key"] for x in route)
    return "보통", ("기계 대조 경로 없음" if not route else "조회 안 됨") + (" · URL " + "·".join(
        "열림" if x["state"] == "OPEN" else "안 열림" if x["state"] == "CLOSED" else "확인 안 함" for x in rows if x["kind"] == "URL")
        if any(x["kind"] == "URL" for x in rows) else "")


def add_confidence(report, job, oc):
    """「## 2. 쟁점별 판단」 표에 「확신 정도」 칸을 앱이 붙인다(근거의 기계 확인으로만)."""
    out, conf, bi = [], [], 2
    for ln in (report or "").splitlines():
        s = ln.strip()
        if s.startswith("|") and s.count("|") >= 6:
            cells = [x.strip() for x in s.strip("|").split("|")]
            if cells and (cells[0] == "쟁점" or "이긴 근거" in cells):        # 회차 5G — 「이긴 근거」 칸 자리를 머리에서 읽는다(좌석별 견해 칸)
                bi = cells.index("이긴 근거") if "이긴 근거" in cells else 2
                out.append(ln.rstrip().rstrip("|") + "| 확신 정도(기계) |")
                continue
            if all(re.fullmatch(r":?-{2,}:?", x) for x in cells if x):
                out.append(ln.rstrip().rstrip("|") + "|---|")
                continue
            if len(cells) >= 5:
                lvl, why = _confidence(cells[bi] if bi < len(cells) else "", job, oc)
                conf.append(dict(issue=cells[0][:60], level=lvl, why=why))
                out.append(ln.rstrip().rstrip("|") + f"| {lvl} — {why[:120]} |")
                continue
        out.append(ln)
    job["confidence"] = conf
    return "\n".join(out)


def intensive_path(job, q, t, ordered, case_md, oc):
    """심층 검토 — ① 좌석 답 → ② 쟁점(사회자) → ⑤ 기계 검증 먼저 + 검증대장(쟁점별 · 반박·토의보다 먼저 — 5E after_verify)
       → ③④ 토의 바퀴(수렴 검사 · 반대 논증 돌림) → ⑥ 재판부식 종합(xhigh) + 확신 정도(기계) + 첨부 대조."""
    stages = job.setdefault("stages", [])
    c = r5f_conf("intensive")
    texts = _seat_texts(job)
    keys = list(texts)
    letters = _letters(keys)
    # ② 사회자 — 쟁점만 먼저(토의 바퀴는 검증대장 뒤 · 5E after_verify)
    job["phase"] = "verify"
    t1 = time.time()
    cfg = dict((job.get("cfg") or {}).get("claude") or {})
    with A("LOCK"):
        job["verify_status"] = "running"
    deb_holder = {}

    def moderator_only():
        mc = dict(cfg)
        mc["tools"] = ""
        mc["effort"] = str(c.get("moderator_effort") or "high")
        ctx = A("RunCtx")(job["id"], "moderator")
        job.setdefault("_ctx", {})["moderator"] = ctx
        A("_CALL").ctx = ctx
        A("_meta_begin")()
        tm = time.time()
        ok, out = A("ask_claude")(moderator_prompt(job, texts, letters), t, mc)
        job["moderator_meta"] = A("call_meta")()
        A("_CALL").ctx = None
        deb_holder.update(ok=ok, out=out, sec=round(time.time() - tm, 1))
    rpd = job.get("_replay_debate") or {}
    if rpd.get("issues_out") is not None:                # 회차 5G — 시험 경로(replay_upto=debate) — 저장된 쟁점 목록(호출 0)
        deb_holder.update(ok=True, out=rpd["issues_out"], sec=0.0)
        job["moderator_meta"] = dict(model="재사용")
    else:
        moderator_only()
    issues = parse_issues(deb_holder.get("out") if deb_holder.get("ok") else "", int(c.get("issues_max") or 8))
    stages.append(dict(name="② 쟁점 목록(사회자 · Claude)", ran="실행", sec=deb_holder.get("sec", 0),
                       note=f"쟁점 {len(issues)}" if deb_holder.get("ok") else "실패"))
    d = job.get("run_dir")
    if d:
        try:
            write_atomic(os.path.join(d, "debate_issues.md"),
                         f"# 심층 검토 — 쟁점 목록(사회자 · Claude · 도구 끔) · {deb_holder.get('sec', 0)}초\n\n> 가린 이름: "
                         + ", ".join(f"{v}={_seat_label(k)}" for k, v in letters.items()) + "\n\n" + (deb_holder.get("out") or "") + "\n")
        except Exception:
            pass
    if r5h_on(job, "symbol_key") and issues:         # 회차 5H(1-2) — 선택지 없는 쟁점(옛 쟁점 목록 재사용 · 사회자가 빠뜨림)에 선택지
        attach_options(job, issues, t)
    else:                                            # 끄면 사회자가 스스로 낸 선택지 칸도 버린다(종전과 같은 지시문)
        for x in issues:
            x.pop("options", None)
    # ⑤ 검증대장 — 기계 먼저 · 쟁점 순서로
    issues_md = "\n".join(f"- {x['id']} {x['text']}" for x in issues)
    sctx = A("RunCtx")(job["id"], "verify")
    job["_ctx"]["verify"] = sctx
    A("_CALL").ctx = sctx
    A("_meta_begin")()
    t2 = time.time()
    if job.get("_replay_verify") is not None:
        ok, ledger = True, job["_replay_verify"]
    else:
        ok, ledger = verify_light(job, q, ordered, case_md, t, cfg, oc, issues_md=issues_md)
    with A("LOCK"):
        job["verify_status"] = "done" if ok else "error"
        job["verify_output"] = ledger
        job["verify_meta"] = A("call_meta")()
    A("_CALL").ctx = None
    stages.append(dict(name="③ 검증대장 (Claude · 쟁점별 · 기계 먼저)", ran="실행", sec=time.time() - t2, note="성공" if ok else "실패"))
    # ③④ 토의 바퀴 — 사회자 결과를 넘겨받아 바퀴만
    job["phase"] = "rebut"
    t3 = time.time()
    deb = debate_rounds(job, texts, letters, issues, ledger_summary(ledger if ok else "", 3000))
    deb.update(moderator_sec=deb_holder.get("sec", 0), moderator_ok=bool(deb_holder.get("ok")))
    stages.append(dict(name="③' 심층 토의", ran="실행" if deb.get("rounds") else "생략", sec=time.time() - t3,
                       note=deb.get("skip") or f"바퀴 {len(deb['rounds'])} · " + ("수렴" if deb["converged"] else f"남은 쟁점 {deb['left']}")
                       + (f" · {deb['limit']}" if deb.get("limit") else "")))
    if job.get("cancel"):
        job["stopped"] = True
        return
    # ⑥ 재판부식 종합(xhigh)
    att = attach_check(job, "", texts) if r5f_on(job, "attach_check") else []
    job["phase"] = "report"
    with A("LOCK"):
        job["report_status"] = "running"
    rc = dict(cfg)
    rc["tools"] = ""
    rc["effort"] = synth_effort(job) or str(c.get("report_effort") or "xhigh")     # 회차 5H(2-1) — 종합 노력 값 칸
    job["synth_effort_used"] = rc["effort"]
    rctx = A("RunCtx")(job["id"], "report")
    job["_ctx"]["report"] = rctx
    A("_CALL").ctx = rctx
    A("_meta_begin")()
    t4 = time.time()
    ok2, out = A("ask_claude")(attach_partial_rule(job) + _r5p_date(job) + intensive_report_prompt(job, ordered, ledger if ok else "(검증 실패)", deb, att)
                               + ("\n\n" + synth_frame_rule(job) if synth_frame_rule(job) else ""), t, rc)   # 회차 5J — 부분 전달 1줄 · 5K 절 순서
    rmeta = A("call_meta")()
    A("_CALL").ctx = None
    rep = re.sub(r"^\s*═+[^\n]*═+\s*$", "", out or "", flags=re.M).strip() if ok2 else out
    if ok2:
        rep = add_confidence(rep, job, oc)
        job["supp_chars"] = supp_chars(rep)             # 회차 5H(2-2) — 「쟁점별 보충」 글자 수(계측)
        if r5g_on(job, "readable"):                     # 회차 5G(2-1) — 본문에 남은 쟁점 id → 쟁점 이름
            rep, job["ids_replaced"] = strip_issue_ids(rep, deb.get("issues"))
        conv = conv_label(deb)
        head = (f"> ⓘ 심층 검토 — 쟁점 {len(deb.get('issues') or [])} · 토의 바퀴 {len(deb.get('rounds') or [])} · {conv}"
                + (f" · ⚠ 상한 도달({deb['limit']})" if deb.get("limit") else "")
                + " · 확신 정도 = 근거의 기계 확인으로만(높음 = 사건번호·조문·DOI 존재 확인 · 보통 = 대조 경로 없음 · 낮음 = 근거 없음·확인 실패)\n")
        mm = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", rep)
        rep = (rep[:mm.end()] + "\n" + head + rep[mm.end():]) if mm else head + "\n" + rep
        if att:
            rep = attach_head(rep, att)
        if r5g_on(job, "unconfirmed_check"):             # 회차 5G(4-1) — 미확인 값 단정(결론 머리 맨 앞)
            rep = unconfirmed_apply(job, rep, ledger if ok else "")
    job["attach_mismatch"] = att
    with A("LOCK"):
        job["report_status"] = "done" if ok2 else "error"
        job["report_output"] = rep
        job["internal_output"] = ""
        job["report_meta"] = rmeta
    stages.append(dict(name=f"④ 재판부식 종합 ({synth_who(rmeta)} · " + rc["effort"] + ")", ran="실행", sec=time.time() - t4, note="성공" if ok2 else "실패"))
    stages.append(dict(name="⑤ 재검토", ran="생략", sec=0, note="심층 검토 — 토의로 갈음"))


def ledger_summary(ledger, cap=3000):
    """검증대장 → 토의 입력용 요약(표 행만 · 앞 cap 자)."""
    rows = [ln for ln in (ledger or "").splitlines() if ln.strip().startswith("|") and not re.fullmatch(r"[|:\-\s]+", ln.strip())]
    s = "\n".join(rows) if rows else (ledger or "")
    return s[:cap] + ("\n…(이하 생략)" if len(s) > cap else "")


def debate_rounds(job, texts, letters, issues, ledger_md="", kind="answer"):
    """토의 바퀴(쟁점은 사회자가 이미 뽑음) — 바퀴마다 수렴 검사 · 남은 쟁점만 다음 바퀴로 · 바퀴 2부터 반대 논증 돌림 · 시간·좌석 호출 상한.
       회차 5H — symbol_key(결론 칸 = 선택지 기호 · 5G converge 판정) · targeted(바퀴 2부터 결론이 같은 좌석 묶음은 한 좌석만 · 쉰 좌석은 직전 결론 그대로) ·
       round_cap(마지막 바퀴 앞에서 남은 쟁점이 적으면 갈림 확정으로 닫음) — 셋 다 끄면 종전과 같은 흐름."""
    c = r5f_conf("intensive")
    keys = list(letters)
    deb = dict(issues=issues, rounds=[], converged=False, left=0, limit="", letters=letters, sec=0.0)
    job["debate"] = deb
    t0 = time.time()
    if len(keys) < 2:
        deb["skip"] = f"답한 좌석 {len(keys)}개 — 토의 생략"
        return deb
    if not issues:
        deb["converged"] = True
        deb["skip"] = "쟁점 없음 — 토의 0바퀴"
        return deb
    left, prev_md = list(issues), ""
    rmax, sec_cap = int(c.get("rounds_max") or 3), float(c.get("sec") or 2400)
    d = job.get("run_dir")
    sym, tg, rcap = r5h_on(job, "symbol_key"), r5h_on(job, "targeted"), r5h_on(job, "round_cap")     # 회차 5H
    opts_by = {x["id"]: x.get("options") or [] for x in issues}
    for r in range(1, rmax + 1):
        if job.get("cancel"):
            deb["limit"] = "중지"
            break
        if time.time() - t0 > sec_cap:
            deb["limit"] = f"시간 상한 {int(sec_cap)}초 도달 — 바퀴 {r} 생략"
            break
        devil = r5i_devil(job, deb, keys, r)              # 회차 5I(2-2) — 지난 바퀴 가장 늦은 좌석 건너뛰기(끄면 _devil_seat 그대로)
        res = {}
        if tg and r >= 2:                                # 회차 5H(1-1) — 표적 토의: 부를 좌석·쟁점
            tconf = dict(r5h_conf("targeted"))
            if (job.get("opts") or {}).get("targeted_rule"):
                tconf["rep_rule"] = job["opts"]["targeted_rule"]
            deb["rep_rule"] = str(tconf.get("rep_rule") or "active")
            assign, rest = targeted_assign(deb, left, keys, devil, tconf)
        else:
            assign, rest = {k: list(left) for k in keys}, {}
        call_keys = [k for k in keys if assign.get(k)]

        def one(k, r=r, prev_md=prev_md, devil=devil):
            mine_l = assign[k]
            ids = {x["id"] for x in mine_l}
            p = debate_prompt(job, k, r, mine_l, letters, prev_md, texts, ledger_md, devil=(k == devil), kind=kind)
            ok, out, meta, sec = _debate_call(job, k, p, r)
            rows = parse_debate(out, ids) if ok else []
            if sym:                                      # 회차 5H(1-2) — 결론 칸 → 선택지 기호(선택지 없는 쟁점은 5G 꼴 그대로)
                for rw in rows:
                    if opts_by.get(rw["issue"]) and rw.get("key") is not None:
                        rw["key_raw"] = rw["key"]
                        rw["key"] = sym_key(rw["key"], opts_by[rw["issue"]], rw.get("pos"))
            res[k] = dict(ok=ok, out=out, sec=sec, rows=rows, model=meta.get("model") or "")
        ths = [threading.Thread(target=one, args=(k,), daemon=True) for k in call_keys]
        tr = time.time()
        for th in ths:
            th.start()
        for th in ths:
            th.join(max(30.0, sec_cap - (time.time() - t0)))
        for k in call_keys:
            res.setdefault(k, dict(ok=False, out="[토의 늦어 제외]", sec=round(time.time() - tr, 1), rows=[], model=""))
        if any(str(v.get("out", "")).startswith("[상한 도달") for v in res.values()):
            deb["limit"] = f"좌석 호출 상한 도달 — 바퀴 {r}"
        if not any(v["ok"] for v in res.values()):          # 그 바퀴에 답한 좌석 0(상한·실패) — 바퀴로 세지 않고 수렴으로 보지 않는다(5F 실측 I2_5d24)
            deb["limit"] = deb["limit"] or f"바퀴 {r} 답한 좌석 0"
            break
        if rest:                                         # 회차 5H(1-1) — 쉰 좌석·쟁점은 직전 결론 그대로(호출 0)
            last = deb.get("_last_rows") or {}
            for k, iids in rest.items():
                carry = [dict(last[f"{k}|{i}"], stance="유지", new=False, rested=True) for i in iids if f"{k}|{i}" in last]
                if k in res:
                    res[k]["rows"] = list(res[k]["rows"]) + carry
                else:
                    res[k] = dict(ok=True, out="", sec=0.0, rows=carry, model="쉼", rested=True)
        rows_by = {k: v["rows"] for k, v in res.items()}
        cv = r5g_on(job, "converge") or sym              # 회차 5G(1-1·1-2) — 결론 칸 변화 기준 · 5H 결론 기호도 같은 판정
        moved, newb = {}, {}
        for k, rows in rows_by.items():
            for rw in rows:
                if rw["stance"] in ("바꿈", "양보"):
                    moved[rw["issue"]] = moved.get(rw["issue"], 0) + 1
                if rw["new"]:
                    newb[rw["issue"]] = newb.get(rw["issue"], 0) + 1
        still = [x for x in left if moved.get(x["id"]) or newb.get(x["id"])]
        closed, kchg = {}, None
        if cv:
            still, closed, kchg = converge_judge(deb, r, left, res, letters)
        capped = []
        if rcap and r == rmax - 1 and 0 < len(still) <= int(r5h_conf("round_cap").get("small_left") or 2):    # 회차 5H(1-4)
            capped = [x["id"] for x in still]
            st5 = deb.setdefault("issue_state", {}) if cv else None
            for i in capped:
                raw = ((st5 or {}).get(i) or {}).get("keys") or {}
                cores = {core_key(v) for v in raw.values() if v}
                sv = "합의" if len(cores) == 1 else "갈림 확정"     # 결론(기호)이 이미 하나면 합의 · 둘 이상이면 갈림 확정(남은 이견)
                closed[i] = sv
                if st5 is not None:
                    st5[i] = dict(st5.get(i) or {}, state=sv, r=r, why="바퀴 상한 전 닫음" + ("" if sv == "합의" else "(남은 이견)"))
            deb["capped"] = capped
            still = []
        rinfo = dict(r=r, devil=devil, sec=round(time.time() - tr, 1), issues=[x["id"] for x in left],
                     changed=sum(moved.values()), new=sum(newb.values()), left=[x["id"] for x in still],
                     seats={k: dict(ok=v["ok"], sec=v["sec"], rows=len(v["rows"]), model=v["model"], **({"rested": True} if v.get("rested") else {}))
                            for k, v in res.items()})
        if tg and r >= 2:
            rinfo.update(called={k: [x["id"] for x in v] for k, v in assign.items() if v}, rested=rest)
        if capped:
            rinfo["capped"] = capped
        if cv:
            rinfo.update(key_changed=kchg, closed=closed, agreed=sum(1 for s in closed.values() if s in ("합의", "수렴")),
                         split=sum(1 for s in closed.values() if s == "갈림 확정"))
        deb["rounds"].append(rinfo)
        for k, v in res.items():
            for rw in v["rows"]:
                if rw.get("rested"):
                    continue
                x = make_issue(job, k, "논리", f"[토의 바퀴 {r} · {rw['issue']}] {rw['stance']} — {rw['pos']}"
                               + (f" · 근거 {rw['basis']}" if rw["basis"] else "") + (f" · 약점 {rw['weak']}" if rw["weak"] else ""),
                               target={"file": "토의", "위치": rw["issue"], "좌석": k}, severity="중",
                               evidence={"url": ((re.search(r"https?://[^\s)|]+", rw["basis"]) or [""])[0]), "면·조": "", "client": k},
                               verdict="WARN")
                x["review_phase"] = f"debate_r{r}"
                job.setdefault("issues", []).append(x)
        if tg:
            remember_rows(deb, res)
        if d:
            try:
                L = [f"# 심층 토의 — 바퀴 {r} · {rinfo['sec']}초 · 바뀐 입장 {rinfo['changed']} · 새 근거 {rinfo['new']} · "
                     f"다음 바퀴로 {len(still)}쟁점" + (f" · 반대 논증 담당 {_seat_label(devil)}" if devil else "")
                     + (f" · 결론 바뀜 {kchg} · 닫힘 합의 {rinfo['agreed']} · 갈림 확정 {rinfo['split']}" if cv else "")
                     + (f" · 바퀴 상한 전 닫음 {len(capped)}" if capped else ""), "",
                     "> 가린 이름: " + ", ".join(f"{v}={_seat_label(k)}" for k, v in letters.items()), "",
                     "> 쟁점: " + " · ".join(f"{x['id']} {x['text'][:80]}" for x in left), ""]
                if rest:
                    L += ["> 쉼(표적 토의 — 직전 결론 그대로): " + " · ".join(f"{letters.get(k)} {'·'.join(v)}" for k, v in rest.items()), ""]
                for k, v in res.items():
                    if v.get("rested"):
                        continue
                    L += [f"## {_seat_label(k)}({letters.get(k)}) — {v['sec']}초 · {'PASS' if v['ok'] else 'FAIL'}"
                          + (" · 반대 논증 담당" if k == devil else ""), "", v["out"] or "", ""]
                write_atomic(os.path.join(d, f"debate_r{r}.md"), "\n".join(L) + "\n")
            except Exception:
                pass
        prev_md = summarize_round(rows_by, letters, left, int(c.get("summary_cap") or 3000))
        left = still
        if not left:
            deb["converged"] = not deb.get("capped")
            break
        if deb["limit"]:
            break
    deb["left"] = len(left)
    deb["left_ids"] = [x["id"] for x in left]
    deb.pop("_keys", None)
    deb.pop("_last_rows", None)
    deb["sec"] = round(time.time() - t0, 1)
    deb["prev_md"] = prev_md
    return deb


def level_path(job, lv, q, t, ordered, case_md, oc):
    if lv == "review":
        return review_path(job, q, t, ordered, case_md, oc)
    return intensive_path(job, q, t, ordered, case_md, oc)


# ---------- M3 — 검토(반박 없음) · 심층(지적 목록으로 토의 + 종합)
def m3_level_after(job, issues):
    """M3 심층 검토 — 좌석 지적 목록(「내-n」)을 토의 입력으로 · 사회자 쟁점 → 토의 바퀴 → 재판부식 종합(xhigh) → final_md 뒤에."""
    c = r5f_conf("intensive")
    texts, by = issues_numbered(issues)
    ready = [k for k in job["engines"] if job["results"][k].get("usable") and not job["results"][k].get("late")]
    texts = {k: (texts.get(k) or "지적 없음") for k in ready}
    letters = _letters(list(texts))
    cfg = dict((job.get("cfg") or {}).get("claude") or {})
    cfg["tools"] = ""
    cfg["effort"] = str(c.get("moderator_effort") or "high")
    ctx = A("RunCtx")(job["id"], "moderator")
    job.setdefault("_ctx", {})["moderator"] = ctx
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    tm = time.time()
    rpd = job.get("_replay_debate") or {}
    if rpd.get("issues_out") is not None:                # 회차 5G — 시험 경로(replay_upto=debate)
        ok, mout = True, rpd["issues_out"]
    else:
        ok, mout = A("ask_claude")(moderator_prompt(job, texts, letters, "issues"), job.get("timeout", 1800), cfg)
    job["moderator_meta"] = A("call_meta")()
    A("_CALL").ctx = None
    issues_l = parse_issues(mout if ok else "", int(c.get("issues_max") or 8))
    job.setdefault("stages", []).append(dict(name="M3 쟁점 목록(사회자 · Claude)", ran="실행", sec=round(time.time() - tm, 1),
                                             note=f"쟁점 {len(issues_l)}" if ok else "실패"))
    d = job.get("run_dir")
    if d:
        try:
            write_atomic(os.path.join(d, "debate_issues.md"), f"# 심층 검토 — 쟁점 목록(M3 · 사회자)\n\n> 가린 이름: "
                         + ", ".join(f"{v}={_seat_label(k)}" for k, v in letters.items()) + "\n\n" + (mout or "") + "\n")
        except Exception:
            pass
    if r5h_on(job, "symbol_key") and issues_l:       # 회차 5H(1-2) — M3 심층도 같음
        attach_options(job, issues_l, job.get("timeout", 1800), "issues")
    else:
        for x in issues_l:
            x.pop("options", None)
    job["phase"] = "rebut"
    t3 = time.time()
    deb = debate_rounds(job, texts, letters, issues_l, "", kind="issues")
    deb.update(moderator_sec=round(time.time() - tm, 1), moderator_ok=bool(ok))
    job["stages"].append(dict(name="M3 심층 토의", ran="실행" if deb.get("rounds") else "생략", sec=round(time.time() - t3, 1),
                              note=deb.get("skip") or f"바퀴 {len(deb['rounds'])} · " + ("수렴" if deb["converged"] else f"남은 쟁점 {deb['left']}")
                              + (f" · {deb['limit']}" if deb.get("limit") else "")))
    rc = dict(cfg)
    rc["effort"] = synth_effort(job) or str(c.get("report_effort") or "xhigh")     # 회차 5H(2-1) — 종합 노력 값 칸
    job["synth_effort_used"] = rc["effort"]
    ordered = [(_seat_label(k), True, texts[k]) for k in texts]
    ctx = A("RunCtx")(job["id"], "report")
    job["_ctx"]["report"] = ctx
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    t4 = time.time()
    ok2, out = A("ask_claude")(attach_partial_rule(job) + intensive_report_prompt(job, ordered, "(M3 — 검증대장 없음 · 지적 목록 토의)", deb, [], "issues"),
                               job.get("timeout", 1800), rc)
    job["report_meta"] = A("call_meta")()
    A("_CALL").ctx = None
    job["report_status"] = "done" if ok2 else "error"
    job["stages"].append(dict(name=f"M3 재판부식 종합 ({synth_who(job['report_meta'])} · " + rc["effort"] + ")", ran="실행", sec=round(time.time() - t4, 1),
                              note="성공" if ok2 else "실패"))
    if ok2:
        rep = add_confidence(re.sub(r"^\s*═+[^\n]*═+\s*$", "", out or "", flags=re.M).strip(), job, "")
        job["supp_chars"] = supp_chars(rep)             # 회차 5H(2-2)
        if r5g_on(job, "readable"):                     # 회차 5G(2-1)
            rep, job["ids_replaced"] = strip_issue_ids(rep, deb.get("issues"))
        conv = conv_label(deb)
        return ("\n## 심층 검토 — 토의 종합\n\n> ⓘ 심층 검토 — 쟁점 " + str(len(issues_l)) + f" · 토의 바퀴 {len(deb.get('rounds') or [])} · {conv}"
                + (f" · ⚠ 상한 도달({deb['limit']})" if deb.get("limit") else "") + " · 토의 원문 = run 폴더 debate_r<n>.md\n\n"
                + re.sub(r"(?m)^#\s*최종보고서\s*$", "", rep).strip() + "\n")
    return "\n## 심층 검토 — 토의 종합\n\n> ⚠ 종합 실패 — 토의 원문 = run 폴더 debate_r<n>.md\n"


# ---------- meta · 결과 · 색인 칸
def r5f_meta(job):
    out = dict(level=level_of(job), level_ko=level_label(job), level_src=job.get("level_src") or ("기본값" if level_of(job) else ""),
               r5f=job.get("r5f_on") or r5f_snapshot(job))
    if job.get("verify_light"):
        out["verify_light"] = job["verify_light"]
    if job.get("late_join"):
        out["late_join"] = job["late_join"]
    tmm = timing_meta(job)
    if tmm:
        out["timing"] = tmm
    if job.get("attach_mismatch") is not None:
        out["attach_mismatch_n"] = len(job.get("attach_mismatch") or [])
        out["attach_mismatch"] = [dict(x) for x in job.get("attach_mismatch") or []][:30]
    deb = job.get("debate")
    if deb:
        out["debate"] = dict(issues=[dict(id=x["id"], text=x["text"][:200]) for x in deb.get("issues") or []],
                             rounds=[{k: v for k, v in x.items() if k != "rows"} for x in deb.get("rounds") or []],
                             converged=bool(deb.get("converged")), left=deb.get("left", 0), limit=deb.get("limit", ""),
                             skip=deb.get("skip", ""), sec=deb.get("sec"), moderator_sec=deb.get("moderator_sec"),
                             letters=deb.get("letters") or {})
        out["rounds"] = len(deb.get("rounds") or [])
        out["converged"] = bool(deb.get("converged"))
    if job.get("confidence"):
        out["confidence"] = job["confidence"]
    return out


def debate_ledger_rows(job):
    mode = job.get("mode", "")
    rows = [dict(c, run_id=job["id"], mode=mode, cost_kind="구독") for c in job.get("debate_calls") or [] if not c.get("pending")]
    m = job.get("moderator_meta")
    if m:
        rows.append(dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), run_id=job["id"], mode=mode,
                         seat="claude", model=m.get("model") or "", effort=str(r5f_conf("intensive").get("moderator_effort") or "high"),
                         sec=(job.get("debate") or {}).get("moderator_sec", 0), ok=True, review_phase="moderator", cost_kind="구독"))
    om = job.get("options_meta")
    if om:                                              # 회차 5H — 선택지 붙이기(Claude 1회 · 좌석 호출 아님)
        rows.append(dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), run_id=job["id"], mode=mode,
                         seat="claude", model=om.get("model") or "", effort=om.get("effort") or "", sec=om.get("sec", 0),
                         ok=bool((job.get("options_attach") or {}).get("ok")), review_phase="moderator", label="선택지 붙이기", cost_kind="구독"))
    return rows


def verify_light_note(job, label="verify"):
    x = (job.get("verify_light") or {}).get(label)
    if not x:
        return ""
    p = x.get("pre") or {}
    return (f" · 가볍게(입력 {x['chars_in']:,}자 · 기계 대조 {x['pre_n']}건 — 존재 확인 {p.get('pass', 0)} · 없음 {p.get('fail', 0)} · "
            f"도구 상한 {x['tool_cap']}회 · 시간 상한 {x['cap_sec']}초" + (" · ⚠ 검증 일부" if x.get("partial") else "") + ")")


def timing_meta(job):
    """속도 계측 칸 — 질의 시작 기준 초: 먼저 시작(n-1 좌석 끝) · 검증대장 시작 · 마지막 좌석 끝 · 겹친 시간(= 마지막 좌석 끝 − 검증대장 시작)."""
    t0 = job.get("_index_t0")
    tm = dict(job.get("timing") or {})
    if not t0 or not tm:
        return {}
    ends = [((job.get("results") or {}).get(k) or {}).get("end") for k in job.get("engines") or []]
    ends = [e for e in ends if e]
    out = {k: round(v - t0, 1) for k, v in tm.items() if isinstance(v, (int, float))}
    if ends:
        out["last_seat_end"] = round(max(ends) - t0, 1)
    if "verify_start" in out and "last_seat_end" in out:
        out["overlap_sec"] = round(max(0.0, out["last_seat_end"] - out["verify_start"]), 1)
    return out



# ================================================================== 회차 5G (2026-11-22 · 보고 _state/ROUND5G_20261122.md)
#   converge          — 심층 토의 수렴을 「표지(유지/바꿈/양보)」가 아니라 쟁점별 결론(결론 칸 · 정해진 꼴)의 변화로 판정 · 갈림 확정
#   readable          — 심층 종합 본문에 내부 쟁점 id 금지(질문 번호·쟁점 이름) · 좌석별 견해 칸 · 칸당 두 문장(긴 설명은 표 아래)
#   m3_synth          — M3 심화 검토(교차 반박 뒤)에 짧은 「검수 종합」(기계 판정 > 근거 있는 지적 > 근거 없는 지적 · 다수결 금지)
#   unconfirmed_check — 근거 대조표·검증대장이 확인하지 못한 값(날짜·발행월·권호·번호·수치)을 확정 꼴로 쓴 문장 → 결론 머리 「⚠ 미확인 값 단정 n건」
#   light_rule        — 기계 대조 대상(사건번호·조문·DOI)이 min_route 미만인 질문(규정 해석형)은 검증대장 가볍게 대신 종전 검증대장
R5G_FEATURES = ("converge", "readable", "m3_synth", "unconfirmed_check", "light_rule")
R5G_DEFAULT = {
    "converge": {"enabled": {"default": False}, "key_cap": 40},          # 5G STEP 1 — 채택 안 함(점수 하락 · 코드 보존 · features 로 켬)
    "readable": {"enabled": {"default": True}, "name_cap": 24},
    "m3_synth": {"enabled": {"default": True}, "cap": 1500, "effort": "high", "items_cap": 9000, "confirm_line": False},
    "unconfirmed_check": {"enabled": {"default": True}},
    "light_rule": {"enabled": {"default": True}, "min_route": 2},
}
CONFIRM_LINE = ("대조표(검증대장·기계 대조·근거 대조)에서 확인되지 않은 값(날짜·발행월·권호·번호·수치)은 문장에 「확인 필요」 표지를 붙여 쓴다 — "
                "「~이다」·「확인했다」·「확정」 꼴로 쓰지 않는다.")


def r5g_conf(name):
    blk = ((load_protocol().get("r5g") or {}).get(name))
    out = dict(R5G_DEFAULT.get(name) or {})
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5g_on(job, name):
    """5G 기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5g.<기능>.enabled.<모드>(없으면 default) ③R5G_DEFAULT."""
    ov = job.get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5g_conf(name).get("enabled")
    mode = (job.get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5g_snapshot(job):
    return {f: r5g_on(job, f) for f in R5G_FEATURES}


# ---------- 1-1·1-2 결론 변화 기준 수렴
_DEBATE_HEAD_5G = ("| 쟁점 id | 입장(유지/바꿈/양보) | 결론(정해진 꼴) | 지금 입장(한 줄) | 근거(URL·사건번호·조문 — 새 근거면 앞에 「새」) | "
                   "상대 근거의 약점 |")
CONVERGE_RULE = ("결론 칸 = 그 쟁점에 대한 너의 지금 결론을 정해진 꼴로 적는다 — 쟁점이 선택지(A/B/C · 예/아니오 · 동의/다른 선택지/보류 등)를 "
                 "묻으면 그 값 하나만, 아니면 결론의 핵심 낱말 12자 이내(예: 「3년」·「PENDING」·「그대로」). 직전 바퀴와 결론이 같으면 "
                 "결론 칸을 글자 그대로 똑같이 적는다(바꿔 말하지 않는다). 「양보」(일부 인정)여도 결론이 같으면 결론 칸은 같다. "
                 "근거 칸의 「새」는 이전 바퀴에 없던 근거일 때만 붙인다.\n\n")


def _debate_head(job):
    if r5h_on(job, "symbol_key"):                       # 회차 5H(1-2) — 결론 칸 = 선택지 기호 하나
        return _DEBATE_HEAD_5H
    return _DEBATE_HEAD_5G if r5g_on(job, "converge") else _DEBATE_HEAD


def _converge_rule(job):
    if r5h_on(job, "symbol_key"):
        return SYMBOL_RULE
    return CONVERGE_RULE if r5g_on(job, "converge") else ""


_CORE_RE = re.compile(r"^\s*(?:\*\*)?\s*([ⓐ-ⓩ①-⑳㉠-㉭]|[A-Ea-e](?=안?(?![A-Za-z가-힣]))|예|아니오|아니요|동의|다른\s*선택지|판단\s*보류|보류|그대로|삭제|PENDING)")


def core_key(s, cap=40):
    """결론 칸의 앞머리 — 선택지 기호(ⓐ·A·①·㉠) · 예/아니오 · 동의/다른 선택지/보류 · 그대로 · 삭제 · PENDING 이면 그것만(덧붙인 조건은 버림), 아니면 결론 칸 전체."""
    m = _CORE_RE.match(re.sub(r"\*\*|__|`|[「」『』\"']", "", str(s or "")))
    return norm_key(m.group(1), cap) if m else norm_key(s, cap)


def norm_key(s, cap=40):
    """결론 칸 → 비교용 열쇠(굵게·따옴표·괄호·구두점·공백 제거 · 소문자)."""
    t = re.sub(r"\*\*|__|`", "", str(s or ""))
    t = re.sub(r"[\s「」『』\"'“”‘’·,.:;()\[\]{}<>~\-—–_/]+", "", t).lower()
    return t[:cap]


def converge_judge(deb, r, left, res, letters):
    """5G 1-1·1-2 — 쟁점별 「결론 칸」 변화로 수렴 판정(언어모델 0).
       좌석 수렴 = 결론이 직전 바퀴와 같고(직전 결론 칸이 없으면 표지로 — 바꿈이 아니면 같음) 「새」 근거가 없음.
       모든 좌석이 수렴 → 닫음(결론이 하나 = 합의 · 둘 이상 = 갈림 확정). 바퀴 2부터 결론이 둘 이상으로 갈린 채 모든 좌석이 직전과
       같으면 「새」 근거가 있어도 갈림 확정(더 돌려도 바뀌지 않음). 반대 논증 담당의 「반대 논증:」 칸은 결론이 아니다(그 좌석도 결론 칸·「새」로만 센다).
       → (still, closed {id: 상태}, 결론 바뀐 좌석×쟁점 수)."""
    cap = int(r5g_conf("converge").get("key_cap") or 40)
    keys = deb.setdefault("_keys", {})
    states = deb.setdefault("issue_state", {})
    still, closed, kchg = [], {}, 0
    for x in left:
        i = x["id"]
        seats = []
        for k, v in res.items():
            if not v.get("ok"):
                continue
            rw = next((y for y in v.get("rows") or [] if y["issue"] == i), None)
            if rw is not None:
                seats.append((k, rw))
        raw = {letters.get(k, "?"): str(rw.get("key") or "").strip()[:40] for k, rw in seats}
        if len(seats) < 2:
            still.append(x)
            states[i] = dict(state="남음", r=r, keys=raw, why="답한 좌석 2 미만")
            continue
        cur, same_all, by_key, newb = {}, True, True, False
        for k, rw in seats:
            nk = norm_key(rw.get("key"), cap) if rw.get("key") else ""
            pk = keys.get(f"{k}|{i}") or ""
            if nk and pk:
                same = nk == pk
            else:
                same = rw["stance"] != "바꿈"
                by_key = False
            if not same:
                kchg += 1
            same_all = same_all and same
            newb = newb or bool(rw.get("new"))
            if nk:
                cur[k] = nk
        for k, nk in cur.items():
            keys[f"{k}|{i}"] = nk
        distinct = set(cur.values())
        full = len(cur) == len(seats)
        cores = {core_key(rw.get("key"), cap) for k, rw in seats if rw.get("key")}      # 합의/갈림 표지 = 앞머리 비교(표현 차이는 갈림 아님)
        if same_all and not newb:
            st = "합의" if (len(cores) == 1 and full) else ("갈림 확정" if len(cores) > 1 else "수렴")
        elif r >= 2 and same_all and by_key and full and len(distinct) > 1:
            st = "합의" if len(cores) == 1 else "갈림 확정"
        else:
            still.append(x)
            states[i] = dict(state="남음", r=r, keys=raw)
            continue
        closed[i] = st
        states[i] = dict(state=st, r=r, keys=raw)
    return still, closed, kchg


def conv_label(deb):
    """심층 머리 「수렴 / 남은 쟁점 n」 — 5G(결론 칸 판정)면 합의·갈림 확정 수를 붙인다."""
    base = "수렴" if deb.get("converged") else f"남은 쟁점 {deb.get('left', 0)}"
    st = deb.get("issue_state")
    if not st:
        return base + (f"(바퀴 상한 전 닫음 {len(deb['capped'])})" if deb.get("capped") else "")
    a = sum(1 for v in st.values() if v.get("state") in ("합의", "수렴"))
    b = sum(1 for v in st.values() if v.get("state") == "갈림 확정")
    cp = len(deb.get("capped") or [])                    # 회차 5H(1-4) — 바퀴 상한 전 닫음
    return base + f"(합의 {a} · 갈림 확정 {b}" + (f" — 그중 바퀴 상한 전 닫음 {cp}" if cp else "") + ")"


def converge_md(deb):
    """종합 입력 — 쟁점별 토의 결과(앱이 결론 칸으로 기계 판정)."""
    st = deb.get("issue_state") or {}
    if not st:
        return ""
    L = []
    for x in deb.get("issues") or []:
        s = st.get(x["id"]) or {}
        kv = " / ".join(f"{a}: {v or '—'}" for a, v in (s.get("keys") or {}).items()) or "—"
        L.append(f"- {x['id']} {x['text'][:120]} — {s.get('state', '남음')}" + (f"(바퀴 {s['r']})" if s.get("r") else "")
                 + (f" · {s['why']}" if s.get("why") and s.get("state") != "남음" else "") + f" · 결론 칸: {kv}" + opt_str(x))     # 회차 5H — 선택지·닫은 까닭
    return ("[쟁점별 토의 결과 — 앱이 좌석의 결론 칸으로 기계 판정 · 합의 = 결론 칸 앞머리(선택지 기호 등)가 같고 더 움직이지 않음 · "
            "갈림 확정 = 결론 칸이 서로 다른 채 더 움직이지 않음(표현 차이인지 실질 갈림인지는 이유로 판단) · 남음 = 상한까지 움직임]\n" + "\n".join(L) + "\n\n")


# ---------- 2-1 심층 종합 본문의 쟁점 id → 쟁점 이름
_SYN_HEAD_5G = "| 질문 번호·쟁점 | 좌석별 견해(A·B·C 한 줄씩) | 결론 | 이긴 근거 | 진 근거와 이유 | 남은 이견 |"


def strip_issue_ids(report, issues, cap=None):
    """종합 본문에 남은 내부 쟁점 id(I1 …) → 「쟁점 이름」. 기록 파일(debate_*.md)·issues.jsonl 은 그대로. → (글, 바꾼 수)."""
    cap = int(cap or r5g_conf("readable").get("name_cap") or 24)
    names = {}
    for x in issues or []:
        t = re.sub(r"[「」『』*]", "", x.get("text") or "").strip()
        names[x["id"]] = (t[:cap].rstrip() + ("…" if len(t) > cap else "")) or x["id"]
    n = [0]

    def rep(m):
        i = m.group(1)
        if i not in names:
            return m.group(0)
        n[0] += 1
        return f"「{names[i]}」"
    out = re.sub(r"(?<![A-Za-z0-9_#])(I\d{1,2})(?![0-9A-Za-z_])", rep, report or "")
    return out, n[0]


# ---------- 3-1 M3 심화 검토 — 짧은 검수 종합
M3_SYNTH_HEAD = "| 결정·항목 | 최종 판정 | 이유(기계 판정 > 근거 있는 지적 > 근거 없는 지적) |"


def m3_synth_prompt(job, base, pre, letters, uc=False):
    c = r5g_conf("m3_synth")
    cap, icap = int(c.get("cap") or 1500), int(c.get("items_cap") or 9000)
    if r5h_on(job, "m3_reason") and m3_bundle(job):      # 회차 5H(3-2) — 결정마다 부작용·사람이 정할 것 칸 → 글자 상한 늘림
        cap = int(r5h_conf("m3_reason").get("bundle_cap") or 2500)
    crit = (job.get("criteria") or job.get("question") or "").strip()
    crit = crit[:2500] + (f"\n…(이하 {len(crit) - 2500:,}자 생략)" if len(crit) > 2500 else "")
    st = {(it["kind"], it["key"]): it for it in pre}
    L = []
    for i, x in enumerate(sorted(base, key=lambda x: "상중하".index(x["severity"]) if x["severity"] in "상중하" else 1), 1):
        url = (x.get("evidence") or {}).get("url") or ""
        has_ref = bool(url or _has_ref(x["claim"]))
        mach = []
        for (kind, key), it in st.items():
            if key and key in x["claim"] and it["state"] in ("PASS", "FAIL"):
                mach.append(f"{key} {_STATE_KO.get(it['state'])}")
        tag = " · ".join(([f"다툼({', '.join(letters.get(s, '?') for s in x['rebut_by'])})"] if x.get("rebut_by") else [])
                         + ([f"스스로 {x['rebut_self']}"] if x.get("rebut_self") else []))
        L.append(f"- [{letters.get(x['seat'], '?')}] {x['target'].get('위치', '')} · {x['type']}·{x['severity']} · 근거 {'있음' if has_ref else '없음'}"
                 + (f" · 기계 {'; '.join(mach)}" if mach else "") + (f" · 반박 {tag}" if tag else "")
                 + " — " + re.sub(r"\s+", " ", x["claim"])[:260])
    items = ""
    for ln in L:
        if len(items) + len(ln) > icap:
            items += f"\n…(지적 {len(L)}건 중 이하 생략 — 입력 상한)"
            break
        items += ln + "\n"
    reb = job.get("rebut") or {}
    split = "\n".join(f"- ({letters.get(k, '?')}) " + re.sub(r"\s+", " ", s)[:240] for k, r in reb.items() for s in r.get("split") or []) or "- 없음"
    return ("[검수 종합 — 교차 검수(심화) 뒤] 너는 재판장이다. 아래는 여러 검수자(이름을 가리고 A·B·C 로 적었다)가 문서를 검수한 지적 목록, "
            "교차 반박 결과, 앱의 기계 대조 결과다. 짧은 검수 종합을 쓴다.\n"
            "판정 순서(엄수): ① 기계 판정(앱이 법제처·doi.org 로 대조한 결과) ② 근거(원문 구절·조문·URL)가 있는 지적 ③ 근거 없는 지적. "
            "여러 검수자가 같은 말을 했다는 것은 근거가 아니다 — 다수결로 정하지 않는다. 반박에서 다툰 지적·스스로 철회한 지적은 그 이유를 본다.\n\n"
            f"[검수 기준(앞부분)]\n{crit}\n\n[지적 목록 — 심각도 순]\n{items or '- 없음'}\n[교차 반박 뒤에도 갈린 점]\n{split}\n\n"
            f"[기계 대조]\n{pre_check_md(pre, cap=3000, seat_label=lambda s: letters.get(s, '?'))}\n\n"
            f"출력(엄수 · 전체 {cap:,}자 이내 · 한국어 ~한다체 · 머리말 없이 바로):\n"
            + m3_table_spec(job) +                         # 회차 5H(3-1·3-2) — 끄면 5G 글 그대로
            "### 2. 남은 이견\n반박 뒤에도 근거로 가려지지 않은 것만 한 줄씩(없으면 「없음」).\n"
            "### 3. 사람이 볼 것\n원문을 열어 봐야 할 것 · 사람 결정이 필요한 것을 한 줄씩(최대 5).\n"
            "규칙: 지적 목록·기계 대조에 없는 사실을 새로 만들지 말 것 · 검수자 글자(A·B·C)는 표 밖 본문에 쓰지 말 것."
            + ((" " + CONFIRM_LINE) if uc else ""))


def m3_synth(job, base):
    """M3 심화 검토 — 교차 반박 뒤 「검수 종합」(Claude · 도구 끔 · high · 1,500자 이내). → final_md 에 넣을 절."""
    c = r5g_conf("m3_synth")
    try:
        oc = A("law_oc_value")(job.get("cfg"))
    except Exception:
        oc = ""
    by = {}
    for x in base:
        by.setdefault(x["seat"], []).append(x["claim"])
    pre = pre_check(job, {k: "\n".join(v) for k, v in by.items()}, oc)
    letters = _letters([k for k in job.get("engines") or [] if k in by] or list(by))
    prompt = m3_synth_prompt(job, base, pre, letters,                     # 「확인 필요」 1줄 — M3 종합은 문서 본문을 받지 않아 기본 끔(5G H3B)
                             uc=r5g_on(job, "unconfirmed_check") and _truthy(c.get("confirm_line")))
    prompt = attach_partial_rule(job) + prompt                            # 회차 5J — 부분 전달 1줄(없으면 빈 글 · 바이트 같음)
    cfg = dict((job.get("cfg") or {}).get("claude") or {})
    cfg["tools"] = ""
    cfg["effort"] = str((job.get("opts") or {}).get("report_effort") or c.get("effort") or "high")     # 회차 5J — 종합 노력 값 칸(품질 우선 = xhigh)
    ctx = A("RunCtx")(job["id"], "report")
    job.setdefault("_ctx", {})["report"] = ctx
    if job.get("cancel"):
        ctx.request("cancel")
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    t0 = time.time()
    fr = A("final_report")                              # 같은 호출 길(앱 final_report(prompt=…)) — 회귀가 가짜로 바꿔 끼우면 그 가짜를 그대로
    try:
        import inspect
        _ps = inspect.signature(fr).parameters
        takes = "prompt" in _ps or any(p.kind == p.VAR_KEYWORD for p in _ps.values())
    except (TypeError, ValueError):
        takes = False
    try:
        if takes:
            ok, out, _ = fr("", [], "", job.get("timeout", 1800), cfg, report_cfg=dict(effort=cfg["effort"]), prompt=prompt)
        else:
            ok, out, _ = fr(job.get("criteria") or job.get("question") or "", [], "(M3 검수 종합)", job.get("timeout", 1800), cfg)
    finally:
        job["report_meta"] = A("call_meta")()
        A("_CALL").ctx = None
    sec = round(time.time() - t0, 1)
    body = re.sub(r"^\s*═+[^\n]*═+\s*$", "", out or "", flags=re.M).strip() if ok else ""
    body = re.sub(r"(?m)^#{1,2}\s*(?:최종보고서|검수 종합)\s*$\n?", "", body).strip()
    if ok and r5h_on(job, "m3_reason"):                 # 회차 5H(3-1) — 판정·근거 종류 낱말 맞춤 · 「논리만」 받아들임에 이유 없음 ⚠
        body, job["m3_reason"] = m3_reason_fix(body, m3_bundle(job))
    job["m3_synth"] = dict(ok=bool(ok), sec=sec, chars_in=len(prompt), chars_out=len(body), pre_n=len(pre), effort=cfg["effort"],
                           model=(job.get("report_meta") or {}).get("model") or "")
    job.setdefault("stages", []).append(dict(name=f"M3 검수 종합 ({synth_who(job.get('report_meta'))} · {cfg['effort']})", ran="실행", sec=sec,
                                             note=(f"성공 · {len(body):,}자 · 기계 대조 {len(pre)}건" if ok else "실패")))
    if not ok:
        return "\n## 검수 종합\n\n> ⚠ 검수 종합 실패 — 아래 지적 목록·반박 표는 그대로\n"
    return ("\n## 검수 종합\n\n> ⓘ 검수 종합(Claude · 도구 끔 · " + cfg["effort"] + ") — 판정 순서 = 기계 판정 > 근거 있는 지적 > 근거 없는 지적 · "
            "다수결 아님 · 지적 원문·반박은 아래 표\n\n" + body + "\n")


def insert_before(text, anchor, block):
    i = (text or "").find(anchor)
    return (text[:i] + block + text[i:]) if i >= 0 else (text or "") + block


# ---------- 4-1 미확인 값 단정(기계 · 언어모델 0)
_UV_DATE = re.compile(r"((?:19|20)\d{2})\s*(?:\.|년|-|/)\s*(\d{1,2})\s*(?:\.|월|-|/)?(?:\s*(\d{1,2})\s*(?:\.|일))?")
_UV_VOL = re.compile(r"제?\s*(\d{1,3})\s*권\s*제?\s*(\d{1,3})\s*호|(?<![\d.\-A-Za-z])(\d{1,3})-(\d{1,2})(?![\d\-])")
_UV_JIP = re.compile(r"제\s*(\d{1,4})\s*집")
_UV_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(%|퍼센트|건|명|만\s*원|억\s*원|원|개국|곳)")
_UV_HEDGE = re.compile(r"확인\s*필요|미확인|확인하지\s*(?:못|않)|확인\s*못|확인되지\s*않|확인\s*안\s*[됨되함]|대조하지\s*못|대조\s*못|대조\s*막|열지\s*못|"
                       r"판독하지\s*못|PENDING|추정|보인다|보이나|로\s*보인|단서|가능성|불분명|미상|확인\s*전|확인\s*(?:뒤|후)|차단|robots|"
                       r"미검증|열리지\s*않|확인할\s*것|열어\s*봐야")
_UV_DEF = re.compile(r"확인(?:했|하였|됐|되었|된|됨|한|해\s*두|해\s*둔)|확정|(?:이|였)다(?=[\s.。」』)\]]|$)|명시(?:했|하였|돼|되어|된)|적혀\s*있")
_UV_SKIP_SEC = re.compile(r"주장별 근거 대조표|첨부 대조|미확인 값 단정|기계 대조 결과|유보|확인할 것|확인 필요|사람이 볼 것|^질문$")


def uv_values(s, month_too=False):
    """글 → 값 열쇠 {d:연-월(-일) · v:권-호 · j:집 · q:수치+단위 · c:사건번호}."""
    out = set()
    s = s or ""
    for m in _UV_DATE.finditer(s):
        y, mo, d = m.group(1), int(m.group(2)), m.group(3)
        if not 1 <= mo <= 12:
            continue
        if d and 1 <= int(d) <= 31:
            out.add(f"d:{y}-{mo}-{int(d)}")
            if month_too:
                out.add(f"d:{y}-{mo}")
        else:
            out.add(f"d:{y}-{mo}")
    for m in _UV_VOL.finditer(s):
        a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.add(f"v:{int(a)}-{int(b)}")
    for m in _UV_JIP.finditer(s):
        out.add(f"j:{int(m.group(1))}")
    for m in _UV_NUM.finditer(s):
        out.add("q:" + m.group(1).replace(",", "") + re.sub(r"\s+", "", m.group(2)))
    for no in A("extract_case_numbers")(s):
        out.add("c:" + no)
    return out


def _url_backs(u):
    """열린 URL 이 값을 받치는가 — 값을 대조했는데 하나도 못 찾았으면 받치지 않는다(회차 5T · 대조하지 못했으면 종전대로 열림만으로)."""
    return u.get("state") == "열림" and not (u.get("miss") and not u.get("found"))


def uv_sources(job, ledger=""):
    """확인되지 않은 값의 원천 → [dict(claim, state, values, src)]:
       ①근거 대조표 행 — 기계 PASS 아님 + 열린 URL 없음(대조 막힘 = robots·403·안 열림 / 기계 확인 안 됨 / 기계 확인 실패)
       ②검증대장 표 행 — 등급 「확인불가」 ③검토(review) — 기계 대조 못 한 사건번호."""
    out = []
    for r in job.get("evidence") or []:
        chk = str(r.get("check") or "")
        if chk.startswith("기계 PASS"):
            continue
        urls = r.get("urls") or []
        if any(_url_backs(u) for u in urls):
            continue
        bl = sorted({("robots" if "robots" in str(u.get("note") or "") else (re.search(r"\b(40\d|5\d\d)\b", str(u.get("note") or "")) or [None])[0]
                      or "안 열림") for u in urls if u.get("state") == "안 열림" or re.search(r"차단|robots|40\d|5\d\d", str(u.get("note") or ""))})
        st = (f"대조 막힘({'·'.join(bl)})" if bl else "열린 쪽에 그 값 없음" if any(u.get("state") == "열림" for u in urls) else ("기계 확인 실패" if chk.startswith("기계 FAIL") else "기계 확인 안 됨"))
        vals = uv_values(r.get("claim") or "")
        if vals:
            out.append(dict(claim=r.get("claim") or "", state=st, values=vals, src="근거 대조표"))
    for cells in table_rows(ledger or ""):
        if len(cells) >= 4 and re.search(r"확인\s*불가", cells[3] or ""):
            vals = uv_values(cells[1])
            if vals:
                out.append(dict(claim=cells[1], state="확인 필요(검증 확인불가)", values=vals, src="검증대장"))
    for it in ((job.get("_pre_rows") or {}).get("review") or []):
        if it.get("kind") == "사건번호" and it.get("state") is None:
            out.append(dict(claim=it["key"], state="기계 대조 못 함", values={"c:" + it["key"]}, src="기계 대조"))
    ok = {"c:" + c["no"] for c in job.get("case_table") or [] if c.get("no") and c.get("status") == "확인"}      # 기계로 이미 확인된 값은 뺀다
    for rows in (job.get("_pre_rows") or {}).values():
        ok |= {"c:" + it["key"] for it in rows or [] if it.get("kind") == "사건번호" and it.get("state") == "PASS"}
    for r in job.get("evidence") or []:
        if str(r.get("check") or "").startswith("기계 PASS"):
            ok |= {v for v in uv_values(r.get("claim") or "") if v.startswith("c:")}
        if any(_url_backs(u) for u in r.get("urls") or []):      # 같은 값을 열린 URL 행이 받치면 미확인으로 세지 않음(5G 실측 77373 1973. 5. 9.)
            ok |= uv_values(r.get("claim") or "")
    for s in out:
        s["values"] = {v for v in s["values"] if v not in ok}
    return [s for s in out if s["values"]]


def _uv_sents(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    return [p.strip() for p in re.split(r"\n+|(?<=다\.)\s+|(?<=[음됨함]\.)\s+|(?<=\)\.)\s+", s) if p and p.strip()]


def unconfirmed_find(report, srcs):
    """보고서 문장(표 행은 행 하나 — 유보 표지 문장은 뺌) 중 확인 안 된 값 + 확정 꼴 → [dict(where, text, values, state, claim, src)]."""
    U = {}
    for s in srcs:
        for v in s["values"]:
            U.setdefault(v, s)
    if not U:
        return []
    hits, sec = [], ""
    for ln in (report or "").splitlines():
        h = re.match(r"^#{1,4}\s*(.+?)\s*$", ln)
        if h:
            sec = re.sub(r"^\d+\.\s*", "", h.group(1))
            continue
        s = ln.strip()
        if not s or s.startswith(">") or _UV_SKIP_SEC.search(sec):
            continue
        if s.startswith("|"):
            if re.fullmatch(r"[|:\-\s]+", s):
                continue
            parts = [p for c in s.strip("|").split("|") for p in _uv_sents(c)]
            units = [" ".join(p for p in parts if not _UV_HEDGE.search(p))]
        else:
            units = [p for p in _uv_sents(s) if not _UV_HEDGE.search(p)]
        for u in units:
            if not u.strip() or not _UV_DEF.search(u):
                continue
            hit = sorted(v for v in uv_values(u, month_too=True) if v in U)
            if hit:
                src = U[hit[0]]
                hits.append(dict(where=sec[:40], text=u[:240], values=hit, state=src["state"], claim=src["claim"][:200], src=src["src"]))
    return hits


def _uv_show(v):
    k, x = v.split(":", 1)
    if k == "d":
        return ". ".join(x.split("-")) + "."
    if k == "v":
        a, b = x.split("-")
        return f"제{a}권 제{b}호"
    if k == "j":
        return f"제{x}집"
    return x


def unconfirmed_apply(job, report, ledger=""):
    """④ 결론 머리(맨 앞) 「⚠ 미확인 값 단정 n건」 · 근거 대조표 칸 표시 「⚠ 단정 —」 · 끝 「## 미확인 값 단정」 표. 0건이면 그대로."""
    rows = unconfirmed_find(report, uv_sources(job, ledger))
    job["unconfirmed"] = rows
    if not rows:
        return report
    line = (f"> ⚠ 미확인 값 단정 {len(rows)}건 — 근거 대조표·검증대장이 확인하지 못한 값(대조 막힘·기계 확인 안 됨·확인불가)을 확정 꼴로 쓴 문장"
            "(끝의 「미확인 값 단정」 · 기계 대조 — 사람 확인 몫 · 그 값은 「확인 필요」로 읽는다)\n")
    mm = re.search(r"(?m)^#{1,3}\s*1\.\s*결론[^\n]*\n", report or "")
    head = (report[:mm.end()] + "\n" + line + report[mm.end():]) if mm else (line + "\n" + (report or ""))
    cl = lambda s: str(s or "").replace("|", "/").replace("\n", " ")
    marked, out, in_ev = set(), [], False
    for ln in head.splitlines():
        if re.match(r"^#{1,3}\s", ln):
            in_ev = "주장별 근거 대조표" in ln
        elif in_ev and ln.startswith("|"):
            for x in rows:
                c = cl(x["claim"])[:60]
                if x["src"] == "근거 대조표" and c and ("| " + c) in ln and c not in marked:
                    ln = ln.replace("| " + c, "| ⚠ 단정 — " + c, 1)
                    marked.add(c)
        out.append(ln)
    L = ["", "## 미확인 값 단정", "",
         "> 앱이 기계로 대조 — 보고서 문장의 값(날짜·발행월·권호·번호·수치) ↔ 근거 대조표·검증대장이 확인하지 못한 값 · 확정 꼴(「~이다」·「확인했다」·「확정」) · "
         "「확인 필요」 등 유보 표지가 붙은 문장은 세지 않는다", "",
         "| # | 어디 | 문장 | 값 | 대조표 상태 | 대조표 주장 |", "|---|---|---|---|---|---|"]
    for i, x in enumerate(rows, 1):
        L.append(f"| {i} | {cl(x['where'])} | {cl(x['text'])} | {', '.join(_uv_show(v) for v in x['values'])} | {x['state']}({x['src']}) | {cl(x['claim'])} |")
    return "\n".join(out).rstrip() + "\n" + "\n".join(L) + "\n"


# ---------- 5-1 검증대장 가볍게 적용 규칙
def route_count(texts):
    """좌석 답 → 기계 대조 경로가 있는 대상 수(사건번호·조문·DOI · 겹치면 하나) — URL 은 열리는지만이라 세지 않는다(STEP 0 분포 근거)."""
    ext = A("extract_case_numbers")
    seen = set()
    for t in (texts or {}).values():
        for no in ext(t or ""):
            seen.add(("c", no))
        for m, law, cands in statute_hits(t or ""):
            if not law or law in _SKIP_LAW or (law in ("법률", "령", "규칙") and len(cands) < 2):
                continue
            seen.add(("a", law, m.group(4), m.group(5)))
        for m in DOI_RE.finditer(t or ""):
            seen.add(("d", m.group(0).rstrip(".,;")))
    return len(seen)


def light_applies(job):
    """검증대장 가볍게를 쓸지 — light_rule 끔이면 늘 씀 · 켬이면 기계 대조 대상(사건번호·조문·DOI)이 min_route 이상일 때만."""
    if not r5g_on(job, "light_rule"):
        return True
    mn = int(r5g_conf("light_rule").get("min_route") or 2)
    n = route_count(_seat_texts(job))
    job["light_rule"] = dict(route=n, min_route=mn, light=n >= mn)
    return n >= mn


def light_rule_note(job):
    x = job.get("light_rule")
    if not x or x.get("light"):
        return ""
    return f" · 가볍게 안 씀(기계 대조 대상 {x['route']} < {x['min_route']} — 규정 해석형 · 종전 검증대장)"


# ---------- meta
def r5g_meta(job):
    out = dict(r5g=job.get("r5g_on") or r5g_snapshot(job))
    deb = job.get("debate") or {}
    st = deb.get("issue_state")
    if st:
        out["converge"] = dict(issue_state=st, agreed=[i for i, v in st.items() if v.get("state") in ("합의", "수렴")],
                               split=[i for i, v in st.items() if v.get("state") == "갈림 확정"],
                               left=[i for i, v in st.items() if v.get("state") == "남음"],
                               key_changed=[x.get("key_changed") for x in deb.get("rounds") or []])
    if job.get("ids_replaced") is not None:
        out["ids_replaced"] = job["ids_replaced"]
    if job.get("unconfirmed") is not None:
        out["unconfirmed_n"] = len(job["unconfirmed"])
        out["unconfirmed"] = [dict(x) for x in job["unconfirmed"]][:30]
    if job.get("m3_synth"):
        out["m3_synth"] = job["m3_synth"]
    if job.get("light_rule"):
        out["light_rule"] = job["light_rule"]
    return out


# ================================================================== 회차 5H (2026-11-22 · 보고 _state/ROUND5H_20261122.md)
#   symbol_key — 심층 토의 결론 칸 = 쟁점에 붙은 선택지 기호(ⓐ·ⓑ·ⓒ·ⓓ · 「기타」) 하나만 · 조건·보완·덧붙임은 「지금 입장」 칸 ·
#                사회자가 쟁점마다 선택지 2~4개(재사용한 옛 쟁점 목록에 없으면 「선택지 붙이기」 1회) · 5G 결론 칸 수렴(converge)을 이 꼴로 다시 잰다
#   targeted   — 바퀴 2부터 남은 쟁점마다 결론(기호)이 같은 좌석 묶음에서 한 좌석만 부른다(직전 바퀴에 결론을 바꿨거나 「새」 근거를 낸 좌석은 모두 ·
#                아니면 rep_order 순 첫 좌석 — 0-4 실측 좌석 응답 중앙값 순) · 반대 논증 담당은 그대로 모든 남은 쟁점 · 쉰 좌석의 직전 결론은 그대로 센다
#   round_cap  — 마지막 바퀴 앞에서 남은 쟁점이 small_left 이하면 그 바퀴를 돌리지 않고 갈림 확정으로 닫는다(남은 이견으로 종합에)
#   synth_cap  — 심층 종합 「쟁점별 보충」 전체 글자 상한(지시문 · supp_cap)
#   synth_effort — 심층 재판부식 종합 노력(값 칸 · 빈 값 = r5f.intensive.report_effort)
#   m3_reason  — M3 검수 종합 판정 표를 정해진 낱말로(판정 = 받아들임/받아들이지 않음/보류 · 근거 종류 = 기계 판정/근거 있는 지적/논리만(근거 없음)) ·
#                「논리만」인데 받아들이면 이유 필수 · 판단 묶음(결정 단위 질문)이면 결정마다 「부작용 · 사람이 정할 것」 칸
R5H_FEATURES = ("symbol_key", "targeted", "round_cap", "synth_cap", "m3_reason")
R5H_DEFAULT = {
    "symbol_key": {"enabled": {"default": True}, "attach_effort": "medium", "options_max": 4},
    "targeted": {"enabled": {"default": True}, "rep_order": ["pplx", "codex", "claude", "gemini"], "rep_rule": "one"},
    "round_cap": {"enabled": {"default": False}, "small_left": 2},
    "synth_cap": {"enabled": {"default": False}, "supp_cap": 1200},
    "synth_effort": {"value": {"default": ""}},
    "m3_reason": {"enabled": {"default": True}, "bundle_cap": 2500},
}


def r5h_conf(name):
    blk = ((load_protocol().get("r5h") or {}).get(name))
    out = dict(R5H_DEFAULT.get(name) or {})
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5h_on(job, name):
    """5H 기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5h.<기능>.enabled.<모드>(없으면 default) ③R5H_DEFAULT."""
    ov = job.get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5h_conf(name).get("enabled")
    mode = (job.get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5h_snapshot(job):
    return {f: r5h_on(job, f) for f in R5H_FEATURES}


def synth_effort(job):
    """심층 종합 노력 — ①호출자 opts.synth_effort ②규약 r5h.synth_effort.value.<모드>(없으면 default) ③빈 값(= r5f.intensive.report_effort)."""
    v = str((job.get("opts") or {}).get("synth_effort") or "").strip().lower()
    if v in REPORT_EFFORTS:
        return v
    val = r5h_conf("synth_effort").get("value")
    mode = (job.get("mode") or "M1").upper()
    v = (val.get(mode, val.get("default", "")) if isinstance(val, dict) else val) or ""
    v = str(v).strip().lower()
    return v if v in REPORT_EFFORTS else ""


# ---------- 1-2 결론 기호
SYMS = "ⓐⓑⓒⓓ"
_ISSUE_HEAD_5H = "| 쟁점 id | 쟁점(한 줄) | 입장별 답 | 선택지(2~4개) |"
OPTIONS_RULE = ("선택지 칸 = 그 쟁점에서 좌석이 고를 결론 2~4개를 「ⓐ … / ⓑ … / ⓒ …」 꼴로 적는다 — 질문·답에 선택지 표기가 있으면 그 표기 그대로"
                "(예: 「ⓐ C / ⓑ B / ⓒ A」 · 「ⓐ 동의 / ⓑ 다른 선택지 권고 / ⓒ 판단 보류」 · 「ⓐ 예 / ⓑ 아니오」), 없으면 입장별 답에서 갈린 결론을 하나씩 "
                "12자 안팎으로. 조건·보완을 붙인 같은 결론은 같은 선택지다(조건은 선택지가 아니다).\n\n")
_DEBATE_HEAD_5H = ("| 쟁점 id | 입장(유지/바꿈/양보) | 결론(선택지 기호 하나) | 지금 입장(한 줄 — 조건·보완·덧붙임은 여기) | "
                   "근거(URL·사건번호·조문 — 새 근거면 앞에 「새」) | 상대 근거의 약점 |")
SYMBOL_RULE = ("결론 칸 = 쟁점에 붙은 선택지 기호 하나만(ⓐ·ⓑ·ⓒ·ⓓ) — 글·조건·보완·덧붙임은 결론 칸에 쓰지 않는다(그것은 「지금 입장」 칸에). "
               "조건을 붙여 같은 선택지를 고르면 같은 기호다(「ⓐ 보완」이 아니라 「ⓐ」). 어느 선택지에도 맞지 않으면 「기타」라 쓰고 지금 입장 칸에 무엇인지 적는다. "
               "「양보」(일부 인정)여도 고른 선택지가 같으면 같은 기호. 근거 칸의 「새」는 이전 바퀴에 없던 근거일 때만 붙인다.\n\n")


def _issue_head(job):
    return _ISSUE_HEAD_5H if r5h_on(job, "symbol_key") else _ISSUE_HEAD


def _options_rule(job):
    return OPTIONS_RULE if r5h_on(job, "symbol_key") else ""


def parse_options(cell, nmax=4):
    """사회자 「선택지」 칸 「ⓐ 유지 / ⓑ 변경 / ⓒ 보류」 → [(ⓐ, 유지), …] — 기호를 차례로 다시 붙인다 · 2개 미만 = []."""
    s = re.sub(r"\*\*|`", "", str(cell or "")).strip()
    if not s or s in ("—", "-", "없음"):
        return []
    parts = [p for p in re.split(r"\s+/\s+|<br>|\n|;\s*", s) if p.strip()]        # 「 / 」 먼저 — 선택지 글 안의 기호(「ⓑ 조건 없이 ⓐ 성립」)를 자르지 않게(5H 실판 5d24)
    if len(parts) < 2 and len(re.findall(r"[ⓐ-ⓓ]", s)) >= 2:                     # 「 / 」 없이 붙여 쓴 「ⓐ 예ⓑ 아니오」 꼴만 기호로 자른다
        parts = [p for p in re.split(r"(?=[ⓐ-ⓓ])", s) if p.strip()]
    out = []
    for p in parts:
        lab = re.sub(r"^\s*(?:[ⓐ-ⓓ]|[A-Da-d][.:)\]]|\(?[A-Da-d]\))\s*", "", p).strip(" /·,;")
        if lab:
            out.append(lab[:60])
        if len(out) >= nmax:
            break
    return [(SYMS[i], t) for i, t in enumerate(out)] if len(out) >= 2 else []


def opt_str(x):
    o = x.get("options") or []
    return (" · 선택지: " + " / ".join(f"{a} {b}" for a, b in o)) if o else ""


def sym_key(s, options=None, pos=""):
    """결론 칸 → 선택지 기호 하나(ⓐ~ⓓ) · 선택지 글을 그대로 쓴 것도 그 기호로 · A~D 글자·①~④ 는 같은 자리 기호로 · 아니면 「기타:<지금 입장 앞 12자>」
       (「기타」끼리 합의로 세지 않게)."""
    t = re.sub(r"\*\*|__|`|[「」『』\"'“”‘’]", "", str(s or "")).strip()
    if not t:
        return ""
    m = re.match(r"^\s*([ⓐ-ⓓ])", t)
    if m:
        return m.group(1)
    nt = norm_key(t, 60)
    for a, lab in options or []:
        nl = norm_key(lab, 60)
        if nl and (nt == nl or (len(nl) >= 2 and nt.startswith(nl))):
            return a
    m = re.match(r"^\s*([A-Da-d])(?![A-Za-z가-힣])", t)
    if m:
        return SYMS["abcd".index(m.group(1).lower())]
    m = re.match(r"^\s*([①-④])", t)
    if m:
        return SYMS["①②③④".index(m.group(1))]
    return "기타:" + norm_key(pos or t, 12)


def attach_prompt(job, issues, kind="answer"):
    q = ((job.get("criteria") if kind == "issues" else job.get("question")) or job.get("question") or "").strip()
    q = q[:2500] + (f"\n…(이하 {len(q) - 2500:,}자 생략)" if len(q) > 2500 else "")
    iss = "\n".join(f"- {x['id']} {x['text']} — {x['sides']}" for x in issues)
    return ("[심층 검토 — 사회자 · 선택지 붙이기] 너는 토의 사회자다. 결론을 내지 않는다. 아래 쟁점마다 좌석이 고를 결론 선택지를 붙여라.\n"
            + OPTIONS_RULE + "출력 형식(엄수): 표 하나 — | 쟁점 id | 선택지(2~4개) | — 쟁점마다 한 줄.\n\n"
            f"[쟁점 — 입장별 답]\n{iss}\n\n[질문(앞부분)]\n{q}")


def attach_options(job, issues, t, kind="answer"):
    """선택지 없는 쟁점(재사용한 옛 쟁점 목록 · 사회자가 빠뜨림)에 선택지를 붙인다 — Claude 1회(도구 끔 · attach_effort).
       재사용 run 에 debate_options.md 가 있으면 호출 0. → 붙인 쟁점 수."""
    need = [x for x in issues if not x.get("options")]
    if not need:
        return 0
    c = r5h_conf("symbol_key")
    saved = (job.get("_replay_debate") or {}).get("options")
    tm = time.time()
    if saved is not None:
        ok, out, src = True, saved, "재사용"
    else:
        cfg = dict((job.get("cfg") or {}).get("claude") or {})
        cfg["tools"] = ""
        cfg["effort"] = str(c.get("attach_effort") or "medium")
        ctx = A("RunCtx")(job["id"], "options")
        job.setdefault("_ctx", {})["options"] = ctx
        A("_CALL").ctx = ctx
        A("_meta_begin")()
        try:
            ok, out = A("ask_claude")(attach_prompt(job, need, kind), t, cfg)
        except Exception as e:
            ok, out = False, f"[예외] {type(e).__name__}: {e}"
        job["options_meta"] = dict(A("call_meta")() or {}, effort=cfg["effort"])
        A("_CALL").ctx = None
        src = "호출"
    sec = round(time.time() - tm, 1)
    got = {}
    for cells in table_rows(out if ok else ""):
        if not cells or cells[0].startswith("쟁점"):
            continue
        m = re.match(r"I?\s*(\d+)", cells[0])
        if m and len(cells) >= 2:
            got[f"I{int(m.group(1))}"] = parse_options(cells[1], int(c.get("options_max") or 4))
    n = 0
    for x in need:
        if got.get(x["id"]):
            x["options"] = got[x["id"]]
            n += 1
    job["options_attach"] = dict(need=len(need), got=n, sec=sec, src=src, ok=bool(ok))
    if job.get("options_meta"):
        job["options_meta"]["sec"] = sec
    job.setdefault("stages", []).append(dict(name="②' 선택지 붙이기(사회자 · Claude)", ran="실행" if src == "호출" else "재사용", sec=sec,
                                             note=f"선택지 없는 쟁점 {len(need)} → 붙임 {n}"))
    d = job.get("run_dir")
    if d and src == "호출":
        try:
            write_atomic(os.path.join(d, "debate_options.md"), f"# 심층 검토 — 선택지 붙이기(사회자 · Claude · 도구 끔) · {sec}초\n\n> 회차 5H\n\n" + (out or "") + "\n")
        except Exception:
            pass
    return n


# ---------- 1-1 표적 토의
def targeted_assign(deb, left, keys, devil, conf):
    """바퀴 2부터 — 쟁점마다 부를 좌석(언어모델 0). 직전 결론(기호 앞머리)이 같은 좌석 묶음에서: 직전 바퀴에 결론을 바꿨거나 「새」 근거를 낸 좌석은 모두,
       아니면 rep_order 순 첫 좌석 하나 · 직전 결론이 없는 좌석(실패·빠짐)은 부름 · 반대 논증 담당은 모든 남은 쟁점에 부름(그 좌석은 자기 묶음의 대표도 겸함).
       ★rep_rule = "one"(5H 2차) — 움직인 좌석도 모두 부르지 않고 묶음마다 한 좌석만(반대 논증 담당이 있으면 그 좌석 · 없으면 움직인 좌석 중 rep_order 첫 좌석 ·
       움직인 좌석이 없으면 rep_order 첫 좌석) — 「이미 같은 결론인 좌석은 쉬게 함」을 글자 그대로. 기본 "active"(움직인 좌석 모두).
       → ({좌석: [쟁점 dict]}, {좌석: [쉬는 쟁점 id]})."""
    ro = list(conf.get("rep_order") or [])
    order = [k for k in ro if k in keys] + [k for k in keys if k not in ro]
    last = deb.get("_last_rows") or {}
    if str(conf.get("rep_rule") or "active") == "one":
        assign, rest = {}, {}
        for x in left:
            i = x["id"]
            call, groups = set(), {}
            for k in keys:
                rw = last.get(f"{k}|{i}")
                if not rw or not rw.get("key"):
                    call.add(k)
                    continue
                groups.setdefault(core_key(rw["key"]), []).append(k)
            for mem in groups.values():
                if devil in mem:
                    continue
                act = [k for k in order if k in mem and (last[f"{k}|{i}"].get("kmoved") or last[f"{k}|{i}"].get("new"))]
                call.add(act[0] if act else next(k for k in order if k in mem))
            if devil:
                call.add(devil)
            for k in keys:
                if k in call:
                    assign.setdefault(k, []).append(x)
                else:
                    rest.setdefault(k, []).append(i)
        return assign, rest
    assign, rest = {}, {}
    for x in left:
        i = x["id"]
        call, groups = set(), {}
        for k in keys:
            rw = last.get(f"{k}|{i}")
            if not rw or not rw.get("key"):
                call.add(k)
                continue
            groups.setdefault(core_key(rw["key"]), []).append(k)
        for mem in groups.values():
            act = [k for k in mem if last[f"{k}|{i}"].get("kmoved") or last[f"{k}|{i}"].get("new")]
            call.update(act)
            if devil in mem:
                call.add(devil)
            elif not act:
                call.add(next(k for k in order if k in mem))
        if devil:
            call.add(devil)
        for k in keys:
            if k in call:
                assign.setdefault(k, []).append(x)
            else:
                rest.setdefault(k, []).append(i)
    return assign, rest


def remember_rows(deb, res):
    """표적 토의 — 좌석×쟁점의 마지막 행(결론 기호)을 기억 · kmoved = 직전과 결론 앞머리가 다름(직전 결론 없음 = 표지 「바꿈」)."""
    last = deb.setdefault("_last_rows", {})
    for k, v in res.items():
        for rw in v.get("rows") or []:
            kk = f"{k}|{rw['issue']}"
            pk = last.get(kk)
            if rw.get("rested"):
                last[kk] = dict(pk or rw, kmoved=False, new=False, rested=False)
                continue
            if pk and pk.get("key") and rw.get("key"):
                km = core_key(rw["key"]) != core_key(pk["key"])
            else:
                km = rw.get("stance") == "바꿈"
            last[kk] = dict(rw, kmoved=km)


# ---------- 2-2 「쟁점별 보충」 길이
def supp_chars(report):
    m = re.search(r"(?m)^#{2,4}\s*쟁점별 보충[^\n]*\n(.*?)(?=^#{1,4}\s|\Z)", report or "", re.S)
    return len(m.group(1).strip()) if m else 0


def synth_cap_rule(job):
    if not r5h_on(job, "synth_cap"):
        return ""
    cap = int(r5h_conf("synth_cap").get("supp_cap") or 1200)
    return (f"★「쟁점별 보충」은 전체 {cap:,}자 이내 — 표 칸(두 문장)으로 충분한 번호는 보충을 쓰지 않고, 쓰는 번호도 표 칸을 되풀이하지 않는다"
            "(회차 5H 2-2 — 채점 이유 「길다」).\n")


# ---------- 3-1·3-2 M3 검수 종합 이유 칸
M3_VERDICTS = ("받아들임", "받아들이지 않음", "보류")
M3_BASES = ("기계 판정", "근거 있는 지적", "논리만(근거 없음)")


def m3_bundle(job):
    """결정 단위 질문(판단 묶음)인가 — 검수 기준에 「판단 묶음」·「결정 n건」·「결정마다」·「결정 단위」 또는 서로 다른 「결정 n」 2개 이상."""
    s = (job.get("criteria") or job.get("question") or "")
    return bool(re.search(r"판단\s*묶음|결정\s*\d+\s*건|결정마다|결정\s*단위", s)) or len(set(re.findall(r"결정\s*(\d+)", s))) >= 2


def m3_head_5h(bundle):
    return "| 결정·항목 | 최종 판정 | 근거 종류 | 이유 |" + (" 부작용 | 사람이 정할 것 |" if bundle else "")


def m3_table_spec(job):
    """M3 검수 종합 「1. 결정·항목별 최종 판정」 지시문 — m3_reason 끄면 5G 글 그대로."""
    if not r5h_on(job, "m3_reason"):
        return (f"### 1. 결정·항목별 최종 판정\n표 하나 — {M3_SYNTH_HEAD} — 검수 기준이 결정·항목 번호 목록이면 번호마다 한 줄(번호 순 · 지적이 없는 번호는 "
                "「지적 없음」), 아니면 중요한 지적부터 최대 10줄 · 최종 판정 = 받아들임 / 기각 / 판단 보류 · 이유 칸 한 문장(어느 순위의 근거로 정했는지).\n")
    b = m3_bundle(job)
    return (f"### 1. 결정·항목별 최종 판정\n표 하나 — {m3_head_5h(b)} — 검수 기준이 결정·항목 번호 목록이면 번호마다 한 줄(번호 순 · 지적이 없는 번호는 "
            "「지적 없음」), 아니면 중요한 지적부터 최대 10줄. 「최종 판정」 = 받아들임 / 받아들이지 않음 / 보류 중 하나(낱말 그대로 · 권고·창 판단을 받아들이는지). "
            "「근거 종류」 = 기계 판정 / 근거 있는 지적 / 논리만(근거 없음) 중 하나(낱말 그대로 — 그 판정을 정한 가장 높은 순위의 근거). "
            "「이유」 = 한 문장 — 근거 종류 낱말(「근거 없는 지적이다」 등)을 이유 칸에 되풀이하지 않는다. ★근거 종류가 「논리만(근거 없음)」인데 받아들이면 "
            "왜 받아들이는지(검수 기준 몇 번과 맞는지 · 반박에서 다투지 않았는지 등)를 이유 칸에 반드시 적는다."
            + (" 「부작용」 = 권고를 실행하면 생길 부작용(작업량·일관성·이용 조건·다른 결정과의 충돌) 한 문장(없으면 「없음」) · "
               "「사람이 정할 것」 = 「예 — 무엇을(한 구절)」 또는 「아니오」." if b else "") + "\n")


_M3_V_NORM = (("받아들이지 않음", r"받아들이지\s*않|기각|불채택|거부"), ("보류", r"보류|유보|판단\s*보류"), ("받아들임", r"받아들|채택|동의|수용"))
_M3_B_NORM = (("기계 판정", r"기계"), ("근거 있는 지적", r"근거\s*있"), ("논리만(근거 없음)", r"논리|근거\s*없"))


def m3_reason_fix(body, bundle=False):
    """M3 검수 종합 판정 표 — 판정·근거 종류 칸을 정해진 낱말로 맞추고(언어모델 0) 「논리만인데 받아들임 + 이유 없음」 행에 ⚠ 를 단다.
       → (글, 통계 {rows, normalized, contra, no_reason, side_cols})."""
    st = dict(rows=0, normalized=0, contra=0, no_reason=0, side_cols=0, bundle=bool(bundle))
    lines = (body or "").split("\n")
    hi = next((i for i, ln in enumerate(lines) if ln.strip().startswith("|") and "최종 판정" in ln and "근거 종류" in ln), None)
    if hi is None:
        return body, st
    head = [c.strip() for c in lines[hi].strip().strip("|").split("|")]
    ix = {n: head.index(n) for n in ("최종 판정", "근거 종류", "이유") if n in head}
    st["side_cols"] = sum(1 for n in ("부작용", "사람이 정할 것") if n in head)
    if len(ix) < 3:
        return body, st
    for j in range(hi + 1, len(lines)):
        ln = lines[j]
        if not ln.strip().startswith("|"):
            break
        if re.fullmatch(r"[|:\-\s]+", ln.strip()):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < len(head):
            cells += [""] * (len(head) - len(cells))
        st["rows"] += 1
        ch = False
        for col, table in (("최종 판정", _M3_V_NORM), ("근거 종류", _M3_B_NORM)):
            v = cells[ix[col]]
            if v in (M3_VERDICTS if col == "최종 판정" else M3_BASES) or v == "지적 없음":
                continue
            for word, pat in table:
                if re.search(pat, v):
                    cells[ix[col]] = word
                    ch = True
                    break
        if ch:
            st["normalized"] += 1
        why = re.sub(r"\s+", " ", cells[ix["이유"]]).strip()
        if cells[ix["최종 판정"]] == "받아들임" and re.search(r"근거\s*없는\s*지적", why):
            st["contra"] += 1
        if cells[ix["최종 판정"]] == "받아들임" and cells[ix["근거 종류"]] == M3_BASES[2] and \
                (not why or re.fullmatch(r"(?:\(?근거\s*없는\s*지적(?:이다)?\)?[.。]?\s*)+", why)):
            st["no_reason"] += 1
            cells[ix["이유"]] = "⚠ 받아들인 이유 없음(논리만) — " + why if why else "⚠ 받아들인 이유 없음(논리만)"
            ch = True
        if ch:
            lines[j] = "| " + " | ".join(cells) + " |"
    return "\n".join(lines), st


# ---------- meta
def r5h_meta(job):
    out = dict(r5h=job.get("r5h_on") or r5h_snapshot(job))
    deb = job.get("debate") or {}
    tg = [dict(r=x["r"], called=x.get("called"), rested=x.get("rested")) for x in deb.get("rounds") or [] if x.get("called") is not None]
    if tg:
        out["targeted"] = tg
    if deb.get("capped"):
        out["capped"] = deb["capped"]
    if deb.get("rep_rule"):
        out["rep_rule"] = deb["rep_rule"]
    if job.get("options_attach"):
        out["options_attach"] = job["options_attach"]
    opts = {x["id"]: x.get("options") for x in deb.get("issues") or [] if x.get("options")}
    if opts:
        out["options"] = opts
    if job.get("synth_effort_used"):
        out["synth_effort"] = job["synth_effort_used"]
    if job.get("supp_chars") is not None:
        out["supp_chars"] = job["supp_chars"]
    if job.get("m3_reason") is not None:
        out["m3_reason"] = job["m3_reason"]
    return out


# ================================================================== 회차 5J — 첨부 전문 전달 · 부분 전달 표시 · MCP·검토 품질 우선 기본값
#   ① 첨부 전문(요청서 §2-1 · 사용자 11-25 「앞부분만 보내는 방식은 쓰지 않는다」) — 첨부마다 전문을 뽑아 앱 저장 폴더 _attach/att_<sha16>.txt 에 두고
#      좌석 길(seat_mode)대로 보낸다: file = 그 파일 경로를 주고 끝까지 읽게(Claude·ChatGPT·Gemini — 파일을 읽는 도구가 있다 · Claude·agy 는 --add-dir) ·
#      inline = 질문 안에 전문 · fit = 질문 안에 전문을 넣고 Perplexity 입력 상한(pplx_fit)이 문서마다 나눠 줄인다(5C) · cap:N = 앞 N자 + 그 좌석에만 절단 표시.
#      inline_max(모드별) 이하 첨부는 종전처럼 질문 안에 전문(바이트 같음). 검증대장·종합 단계가 쓰는 질문 사본(job.question)은 종전과 같은 길이(앞 stage_excerpt 자)
#      + 「원본 N자 · 좌석 전달 방식」 1줄 — 좌석이 받는 글만 바뀐다(단계 지시문 길이·소요는 그대로).
#   ② 부분 전달 표시(§2-2) — 좌석×첨부마다 orig_chars·sent_chars·mode(full_file·full_inline·split·truncated) · 원문 전체가 닿지 않은 좌석이 있으면
#      결과 머리(final.md · /api/result · council_result · council_ask 응답 · /api/status) 맨 앞 「⚠ 첨부 부분 전달 n건 — <좌석>: <파일> M/N자」 ·
#      종합 지시문 1줄(부분만 받은 좌석의 그 첨부 관련 주장 = 근거 부족).
#   ③ 품질 우선 기본값(사용자 11-28) — MCP 로 부른 모든 질의 + M3·M7·M9(경로 무관): 수준 심화 이상 · 반박 켬·「뒤」 시작 · 종합 노력 xhigh · 좌석 노력 high 이상.
#      호출자가 준 값은 그대로(덮어쓰지 않는다). 화면에서 사람이 묻는 M1·M2 는 그대로(속도).
R5J_DEFAULT = {
    "attach": {"enabled": {"default": True}, "inline_max": {"default": 20000, "M3": 60000},
               "stage_excerpt": {"default": 20000, "M3": 60000},
               "seat_mode": {"claude": "file", "codex": "file", "gemini": "file", "pplx": "fit"}},
    "quality_first": {"enabled": {"default": True}, "via": ["MCP"], "modes": ["M3", "M7", "M9"], "level": "deep", "rebut": True,
                      "rebut_start": "after_verify", "report_effort": "xhigh", "synth_effort": "xhigh", "seat_effort_floor": "high",
                      "seats": ["claude", "codex", "gemini"]},
}
ATTACH_MODE_KO = {"full_file": "파일 전문", "full_inline": "질문 안 전문", "split": "나눠 줄임(Perplexity 상한)", "truncated": "앞부분만"}
_R5J_EFF = ("minimal", "low", "medium", "high", "xhigh", "max")


def r5j_conf(name):
    blk = ((load_protocol().get("r5j") or {}).get(name))
    out = json.loads(json.dumps(R5J_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        out.update(blk)
    return out


def _by_mode(v, mode, dflt):
    if isinstance(v, dict):
        v = v.get(mode, v.get("default", dflt))
    try:
        return int(v)
    except (TypeError, ValueError):
        return dflt


def _as_list(v):
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def r5j_attach_on(mode):
    en = r5j_conf("attach").get("enabled")
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", True)))
    return _truthy(en)


def attach_dir(save_dir=None):
    return os.path.join(save_dir or A("SAVE_DIR"), "_attach")


def attach_prepare(path, save_dir=None):
    """첨부 1개 → (전문, 오류, 정보). 전문을 <저장 폴더>/_attach/att_<sha16>.txt 에 둔다(같은 파일이면 다시 쓰지 않음 · 경로는 ASCII —
       좌석 셸이 한글 경로를 다루다 막히지 않게). 정보 = name · sha16 · bytes · orig_chars · lines · full_path · ms."""
    t0 = time.time()
    info = dict(name=os.path.basename(path), sha16="", bytes=0, orig_chars=0, lines=0, full_path="", ms=0)
    try:
        info["bytes"] = os.path.getsize(path)
    except OSError:
        pass
    if os.path.splitext(path)[1].lower() in IMAGE_EXT and _r5s_attach("images"):    # 회차 5S(12-20 ⑤) — 그림은 글로 풀지 않고 파일째 건넨다
        return _attach_image(path, save_dir, info, t0)
    t, err = read_text(path)
    t = t or ""                                          # 질문 안 전문은 종전 read_text 그대로(바이트 같음) · 파일 사본만 제어문자 제거
    info.update(orig_chars=len(t), lines=t.count("\n") + (1 if t else 0))
    if not err:
        try:
            info["sha16"] = _sha256(path)[:16]
            fp = os.path.join(attach_dir(save_dir), f"att_{info['sha16']}.txt")
            clean = CTRL_RE.sub("", t)
            if not (os.path.isfile(fp) and os.path.getsize(fp) == len(clean.encode("utf-8"))):
                os.makedirs(os.path.dirname(fp), exist_ok=True)
                write_atomic(fp, clean)
            info["full_path"] = fp
        except Exception as e:                          # 파일 전문 길이 막히면 그 좌석은 질문 안 전문(조용히 넘어가지 않는다 — why 칸)
            info["full_err"] = f"{type(e).__name__}: {e}"[:200]
    info["ms"] = round((time.time() - t0) * 1000, 1)
    return t, err, info


def _attach_image(path, save_dir, info, t0):
    """그림 첨부 → ("", 오류, 정보) — 사본을 <저장 폴더>/_attach/img_<sha16><확장자> 에 둔다(경로 ASCII · 좌석이 그 파일을 직접 연다)."""
    import shutil
    cap = 20.0
    try:
        cap = float(_cx().val("attach", "image_max_mb", default=20) or 20)
    except Exception:
        pass
    if info.get("bytes", 0) > cap * 1048576:
        info["ms"] = round((time.time() - t0) * 1000, 1)
        return "", f"그림이 상한 {cap:g}MB 를 넘음", info
    try:
        info["sha16"] = _sha256(path)[:16]
        fp = os.path.join(attach_dir(save_dir), f"img_{info['sha16']}{os.path.splitext(path)[1].lower()}")
        if not (os.path.isfile(fp) and os.path.getsize(fp) == info.get("bytes", -1)):
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            shutil.copyfile(path, fp)
        info.update(full_path=fp, image=True)
    except Exception as e:
        info["ms"] = round((time.time() - t0) * 1000, 1)
        return "", f"그림 사본 실패 — {type(e).__name__}: {e}"[:200], info
    info["ms"] = round((time.time() - t0) * 1000, 1)
    return "", "", info


def _image_blocks(nm, info, seats):
    """그림 첨부의 단계 사본·좌석 블록·좌석 칸 — 그림 보는 좌석(값 칸 r5s.attach.image_seats)은 파일 경로, 그 밖은 「받지 못함」."""
    try:
        vis = [str(x) for x in (_cx().val("attach", "image_seats", default=["claude", "codex", "gemini"]) or [])]
    except Exception:
        vis = ["claude", "codex", "gemini"]
    kb = max(1, int(info.get("bytes", 0)) // 1024)
    got = [k for k in seats if k in vis]
    miss = [k for k in seats if k not in vis]
    stage = (f"=== 첨부(그림): {nm} ===\n[그림 파일 {kb:,}KB — " + (", ".join(_seat_label(k) for k in got) or "없음") + " 좌석은 파일을 직접 열어 봤다"
             + (" · " + ", ".join(_seat_label(k) for k in miss) + " 좌석은 받지 못했다(그 좌석의 그림 관련 주장은 근거 부족)" if miss else "") + "]")
    blocks, st = {}, {}
    for k in seats:
        if k in vis:
            blocks[k] = (f"=== 첨부(그림): {nm} ===\n[이 첨부는 글이 아니라 그림이다 — 아래 경로의 파일을 그림으로 직접 열어 보고 답한다. "
                         f"열지 못했으면 「그림을 열지 못함」이라고 적고 그림 내용을 짐작하지 않는다]\n경로: {info['full_path']}")
            st[k] = dict(mode="image_file", sent_chars=0)
        else:
            blocks[k] = (f"=== 첨부(그림): {nm} ===\n[이 좌석은 그림을 받지 못했다 — 그림 내용에 관한 주장은 하지 말고 「그림 못 봄」이라고 적는다]")
            st[k] = dict(mode="image_none", sent_chars=0)
    return stage, blocks, st


def _seat_modes(seats):
    sm = r5j_conf("attach").get("seat_mode") or {}
    return {k: str(sm.get(k) or ("fit" if k == "pplx" else "file")).strip().lower() for k in seats}


def _mode_label(seat_modes):
    by = {}
    for k, v in seat_modes.items():
        by.setdefault(v, []).append(_seat_label(k))
    ko = {"file": "파일 전문", "inline": "질문 안 전문", "fit": "Perplexity 상한 안에서 나눠 줄임"}
    return " / ".join((ko.get(v) or (f"앞 {v[4:]}자" if v.startswith("cap:") else v)) + "(" + "·".join(n) + ")" for v, n in by.items())


def file_block(name, info, head="첨부"):
    return (f"=== {head}: {name} ===\n"
            f"[{head} 전문 — 파일로 전달 · 원본 {info['orig_chars']:,}자 · {info['lines']:,}줄]\n"
            f"이 {head}의 전문은 파일 {info['full_path']} 에 있다(UTF-8 텍스트 · 읽기만). 답하기 전에 반드시 그 파일을 처음부터 끝까지 전부 읽어라 — "
            "길면 줄 범위로 여러 번 나눠 마지막 줄까지 읽는다(앞부분만 읽고 답하지 말 것). 끝까지 읽지 못했으면 답 머리에 「첨부 일부만 읽음 — 어디까지」를 밝혀라.")


def _seat_block(k, md, nm, t, info, n, sx, mode, stage, head="첨부"):
    """좌석 k 의 블록과 칸(mode·sent_chars)."""
    if md == "file" and info.get("full_path"):
        return file_block(nm, info, head), dict(mode="full_file", sent_chars=n)
    if md in ("inline", "fit", "file"):
        st = dict(mode="full_inline", sent_chars=n)     # fit 은 좌석 호출 때 pplx_fit 이 줄이면 split 으로 고친다(note_fit)
        if md == "file":
            st["why"] = "파일 전문 길 막힘(" + (info.get("full_err") or "경로 없음") + ") — 질문 안 전문"
        return f"=== {head}: {nm} ===\n" + t, st
    if md.startswith("cap:"):
        cap = _by_mode(md[4:], mode, sx)
        return ((f"=== {head}: {nm} ===\n" + t[:cap] + (f"\n…(앞 {cap:,}자까지 — 원본 {n:,}자 · 이 좌석 입력 한도)" if n > cap else "")),
                dict(mode="truncated" if n > cap else "full_inline", sent_chars=min(n, cap)))
    return stage, dict(mode="truncated", sent_chars=min(n, sx))


def build_attach(files, mode, seats, use_cache=False, save_dir=None):
    """M1·M2·M4~M8 첨부 → (질문에 붙일 글(단계 사본), 첨부 정보 목록, 좌석 대체 [(단계 블록, {좌석: 좌석 블록})]).
       inline_max 이하 = 종전과 같은 블록(전문) · 넘으면 단계 사본 = 머리 1줄 + 앞 stage_excerpt 자 + 끝 표지 · 좌석 블록 = seat_mode 대로."""
    c = r5j_conf("attach")
    imax = _by_mode(c.get("inline_max"), mode, 20000)
    sx = _by_mode(c.get("stage_excerpt"), mode, 20000)
    smodes = _seat_modes(seats)
    parts, infos, subs = [], [], []
    for f in files:
        t, err, info = attach_prepare(f, save_dir)
        info["cached"] = bool(use_cache)
        nm = os.path.basename(f)
        if err:
            info.update(chars=0, seats={})
            parts.append(f"=== 첨부: {nm} ===\n(읽지 못함 — {err})")
            infos.append(info)
            continue
        if info.get("image"):                           # 회차 5S — 그림: 좌석마다 「파일 경로」 또는 「받지 못함」 블록
            stage, blocks, st = _image_blocks(nm, info, seats)
            info.update(chars=0, seats=st, deliver="그림 파일(" + "·".join(_seat_label(k) for k, v in st.items() if v["mode"] == "image_file") + ")")
            parts.append(stage)
            infos.append(info)
            subs.append((stage, blocks))
            continue
        n = len(t)
        if n <= imax:
            info.update(chars=n, seats={k: dict(mode="full_inline", sent_chars=n) for k in seats})
            parts.append(f"=== 첨부: {nm} ===\n" + t)
            infos.append(info)
            continue
        info["deliver"] = _mode_label(smodes)
        stage = (f"=== 첨부: {nm} ===\n[원본 {n:,}자 · 좌석 전달 방식: {info['deliver']} · 아래는 사람이 읽는 사본 — 앞 {sx:,}자]\n"
                 + t[:sx] + f"\n…(앞 {sx:,}자까지 — 원본 {n:,}자 · 좌석은 위 방식으로 전문을 받았다)")
        blocks, st = {}, {}
        for k in seats:
            blocks[k], st[k] = _seat_block(k, smodes[k], nm, t, info, n, sx, mode, stage)
        info.update(chars=sx, seats=st)
        parts.append(stage)
        infos.append(info)
        subs.append((stage, blocks))
    return "\n\n".join(parts), infos, subs


def m3_attach(job, docs, seats):
    """M3 — 문서마다 inline_max(기본 60,000) 넘으면 좌석 길대로(파일 전문 · Perplexity 나눠 줄임). → (단계 블록 목록, 정보, 대체).
       inline_max 이하·끄면 종전 블록 그대로(바이트 같음)."""
    c = r5j_conf("attach")
    imax = _by_mode(c.get("inline_max"), "M3", 60000)
    smodes = _seat_modes(seats)
    on = r5j_attach_on("M3")
    body, infos, subs = [], [], []
    for d in docs:
        t = d["text"]
        n = len(t)
        nm = os.path.basename(d["path"])
        stage = f"=== 문서: {nm} ({n:,}자{' · 앞 ' + format(imax, ',') + '자만' if n > imax else ''}) ===\n{t[:imax]}"
        body.append(stage)
        info = dict(name=nm, orig_chars=n, chars=min(n, imax), seats={})
        if n <= imax or not on:
            info["seats"] = {k: dict(mode="full_inline" if n <= imax else "truncated", sent_chars=min(n, imax)) for k in seats}
            infos.append(info)
            continue
        _, err, ai = attach_prepare(d["path"])
        info.update(full_path=("" if err else ai.get("full_path", "")), sha16=ai.get("sha16", ""), lines=ai.get("lines", 0) or t.count("\n") + 1,
                    deliver=_mode_label(smodes))
        if ai.get("full_err"):
            info["full_err"] = ai["full_err"]
        blocks = {}
        for k in seats:
            b, s = _seat_block(k, smodes[k], nm, t, dict(info, orig_chars=n), n, imax, "M3", stage, head="문서")
            if s["mode"] == "full_inline" and smodes[k] in ("inline", "fit", "file"):
                b = f"=== 문서: {nm} ({n:,}자) ===\n{t}"
            blocks[k], info["seats"][k] = b, s
        infos.append(info)
        subs.append((stage, blocks))
    return body, infos, subs


def seat_prompt(job, key, prompt):
    """좌석 key 가 받을 글 — 단계 사본의 큰 첨부 블록을 그 좌석 블록으로 바꾼다(없으면 그대로 · 바이트 같음)."""
    for stage, blocks in job.get("_attach_subs") or []:
        b = blocks.get(key)
        if b is not None and stage in prompt:
            prompt = prompt.replace(stage, b, 1)
    prompt = claude_fullread_prompt(job, key, prompt)   # 회차 5I(4-2 ⓐ) — 끄면 그대로
    prompt = pplx_role_prompt(job, key, prompt)         # 회차 5I(5-1) — 부분만 받은 Perplexity 의 몫(끄면·전문이면 그대로)
    return prompt


def attach_seat_dir(job, key):
    """파일 전문 좌석에 줄 읽기 폴더(--add-dir) — 없으면 빈 값."""
    for x in job.get("attach_info") or []:
        if ((x.get("seats") or {}).get(key) or {}).get("mode") in ("full_file", "image_file") and x.get("full_path"):   # image_file = 회차 5S 그림 첨부
            return os.path.dirname(x["full_path"])
    return ""


def note_fit(job, key, info):
    """fit 좌석 — pplx_fit 정보(per_doc)로 그 좌석의 첨부 칸을 split(받은 글자)로 고친다."""
    sent = {d["name"]: d["sent"] for d in (info or {}).get("per_doc") or []}
    if not sent:
        return
    for x in job.get("attach_info") or []:
        s = (x.get("seats") or {}).get(key)
        if s is None:
            continue
        v = sent.get(x.get("name"))
        if v is not None and v < (x.get("orig_chars") or 0):
            s.update(mode="split", sent_chars=v)


def precheck_fit(job, prompt=None):
    """질의 시작 때 Perplexity 좌석이 받을 글을 미리 재 본다(pplx_fit 은 결정적) — council_ask 응답부터 경고가 뜨게."""
    if "pplx" not in (job.get("engines") or []) or not job.get("attach_info"):
        return
    try:
        p = seat_prompt(job, "pplx", prompt if prompt is not None else guide_head(job) + (job.get("question") or ""))
        _, info = pplx_fit(p, A("PPLX_INPUT_CAP"))
        note_fit(job, "pplx", info)
    except Exception as e:
        job.setdefault("attach_notes", []).append(f"Perplexity 미리 재기 실패({type(e).__name__})")


def attach_partial(job):
    """원문 전체가 닿지 않은 좌석×첨부 → [dict(seat, name, sent, orig, mode)]."""
    out = []
    eng = (job or {}).get("engines") or []
    for x in (job or {}).get("attach_info") or []:
        n = x.get("orig_chars") or 0
        for k, s in (x.get("seats") or {}).items():
            if eng and k not in eng:
                continue
            if s.get("mode") in ("split", "truncated") or (s.get("sent_chars") or 0) < n:
                out.append(dict(seat=k, name=x.get("name", ""), sent=s.get("sent_chars") or 0, orig=n, mode=s.get("mode", "")))
    return out


def attach_partial_line(job=None, rows=None):
    rows = attach_partial(job) if rows is None else rows
    extra = r5i_extra_line(job) if job is not None else ""     # 회차 5I — 심층 입력 잘림(결정 n) · Claude 좌석 일부 읽음(같은 자리)
    if not rows:
        return extra
    base = f"⚠ 첨부 부분 전달 {len(rows)}건 — " + " · ".join(
        f"{_seat_label(r['seat'])}: {r['name']} {r['sent']:,}/{r['orig']:,}자" for r in rows)
    return base + (" · " + extra if extra else "")


ATTACH_PARTIAL_RULE = ("[첨부 부분 전달] 아래 좌석은 첨부 원문을 일부만 받았다 — {who}. 그 좌석이 그 첨부(특히 받지 못한 뒷부분)에 대해 한 주장은 "
                       "근거 부족으로 다룬다(전문을 받은 좌석의 답·원문 대조가 이긴다).\n\n")


def attach_partial_rule(job):
    rows = attach_partial(job)
    if not rows:
        return ""
    return (ATTACH_PARTIAL_RULE.format(who=" · ".join(f"{_seat_label(r['seat'])}: {r['name']} {r['sent']:,}/{r['orig']:,}자" for r in rows))
            + (PPLX_ROLE_SYNTH if pplx_role_on(job) else ""))          # 회차 5I(5-1) — 끄면 종전 글 그대로


# ---------- ③ 품질 우선 기본값
def quality_first_on(mode, via):
    c = r5j_conf("quality_first")
    en = c.get("enabled")
    if isinstance(en, dict):
        en = en.get(mode, en.get("default", True))
    if not _truthy(en):
        return False
    return (via in _as_list(c.get("via"))) or (mode in _as_list(c.get("modes")))


def _eff_ge(a, b):
    a, b = (a or "").lower(), (b or "").lower()
    return a in _R5J_EFF and b in _R5J_EFF and _R5J_EFF.index(a) >= _R5J_EFF.index(b)


def apply_quality_first(job, caller_features, caller_level, seat_src):
    """job(api_ask 가 막 만든)에 품질 우선 기본값을 붙인다 — 호출자가 준 칸은 그대로. 반환 = meta 칸(dict) · 대상 아니면 {}."""
    mode = (job.get("mode") or "M1").upper()
    via = job.get("via") or ""
    if not quality_first_on(mode, via):
        return {}
    c = r5j_conf("quality_first")
    vias, modes = _as_list(c.get("via")), _as_list(c.get("modes"))
    why = " · ".join(x for x in (("MCP 호출" if via in vias else ""), (f"모드 {mode}" if mode in modes else "")) if x)
    applied, kept = {}, []
    cf = caller_features or {}
    if mode in LEVEL_MODES:
        if caller_level:
            kept.append(f"수준 {LEVEL_KO.get(caller_level, caller_level)}(호출자)")
        else:
            lv = str(c.get("level") or "deep")
            lv = lv if lv in LEVELS else "deep"
            if LEVELS.index(level_of(job)) < LEVELS.index(lv):
                job["level"] = lv
                job["level_src"] = "품질 우선"
            applied["level"] = level_of(job)
    if mode not in ("M1", "M9"):
        if "rebut" in cf:
            kept.append("반박(호출자)")
        elif _truthy(c.get("rebut", True)):
            job.setdefault("qf_features", {})["rebut"] = True          # 호출자 features 와 따로(meta features_caller 를 흐리지 않게)
            applied["rebut"] = True
    opts = job.setdefault("opts", {})
    for name in ("rebut_start", "report_effort", "synth_effort"):
        if mode in ("M1",) or (name == "rebut_start" and mode in ("M3", "M9")):
            continue                                    # M1 = 종합 없음 · M3·M9 = 검증대장이 없어 반박 시작 위치가 없다
        if str(cf.get(name) or "").strip():
            kept.append(f"{name}(호출자)")
            continue
        v = str(c.get(name) or "").strip().lower()
        if v:
            opts[name] = v
            applied[name] = v
    floor = str(c.get("seat_effort_floor") or "").lower()
    if floor:
        bumped = {}
        for k in _as_list(c.get("seats")):
            sc = (job.get("cfg") or {}).get(k)
            if k not in (job.get("engines") or []) or not isinstance(sc, dict):
                continue
            if ((seat_src or {}).get(k) or {}).get("effort") == "호출자":
                kept.append(f"{k} 노력(호출자)")
                continue
            cur = (sc.get("effort") or "").lower()
            if not _eff_ge(cur, floor):
                sc["effort"] = floor
                bumped[k] = f"{cur or '기본'}→{floor}"
        applied["seat_effort"] = bumped or f"모두 이미 {floor} 이상"
    return dict(on=True, why=why, applied=applied, caller_kept=kept)


def r5j_meta(job):
    out = {}
    if job.get("attach_info"):
        out["attach"] = [{k: x.get(k) for k in ("name", "orig_chars", "chars", "lines", "sha16", "full_path", "deliver", "seats", "full_err")
                          if x.get(k) not in (None, "", {})} for x in job["attach_info"]]
        rows = attach_partial(job)
        out["attach_partial_n"] = len(rows)
        if rows:
            out["attach_partial"] = rows
            out["attach_partial_line"] = attach_partial_line(rows=rows)
    apl = attach_partial_line(job)                     # 회차 5I — 5I 줄이 있으면 같은 칸에(없으면 위와 같은 값)
    if apl:
        out["attach_partial_line"] = apl
    if job.get("quality_first"):
        out["quality_first"] = job["quality_first"]
    return out


# ================================================================== 회차 5I — 심층 입력 좌석 답 줄임(결정별) · 토의 모델 값 칸 · 반대 논증 늦은 좌석 건너뛰기 · Claude 전 문서 읽기 · Perplexity 출처 몫
#   ① answer_fit(STEP 3 · 0-5 실측) — 심층 사회자·재판부식 종합이 좌석 답을 앞 answer_cap(3,500)자만 받아 판단 묶음 뒤쪽 결정(8f87 결정 12·13)이 빠졌다.
#      상한을 넘는 답이 표(판단 묶음·지적 목록)이면 상한을 bundle_cap 으로 넓히고 표 줄마다 고르게 줄인다(줄마다 앞부분 — 판정 칸이 앞에 온다) ·
#      그래도 못 담은 줄은 「⚠ 잘림 — 결정 n」으로 그 좌석 답 끝에 적고 meta answer_fit 에 남긴다. 상한 이하 답은 종전과 바이트 같음.
#   ② debate_model(STEP 2-1) — 토의 바퀴에서만 좌석별 모델·노력을 바꿀 수 있는 값 칸(처음 답은 그대로) · 호출자가 seat_cfg 로 준 값이 이긴다 ·
#      기본 = 빈 값(0-4 실측 — Gemini 빠른 후보 없음: gemini-3.8-flash-high 가 기본보다 1.7~2.2배 느림).
#   ③ devil_skip_slow(STEP 2-2) — 반대 논증 담당 차례가 지난 바퀴 응답이 가장 늦었던 좌석이면, 다른 회사 좌석이 남아 있을 때 다음 좌석에게 넘긴다.
#   ④ claude_fullread(STEP 4) — Claude 좌석 지시문 강화(Read offset 을 늘려 마지막 줄까지 · 검색은 확인용 · 끝에 읽은 범위) · 실제 읽은 줄 범위를
#      스트림의 도구 호출(Read offset/limit)로 기계로 재어 meta claude_read 에 · 덮은 비율이 show_below(%) 미만이면 부분 전달 경고와 같은 자리에 표시.
#   ⑤ pplx_partial_role(STEP 5) — Perplexity 가 첨부를 부분만 받으면 그 좌석 지시문을 「출처·사실 찾기 전용」으로 · 종합 지시문 1줄(그 좌석 첨부 내용 주장 = 근거 부족).
R5I_FEATURES = ("answer_fit", "devil_skip_slow", "claude_fullread", "pplx_partial_role")
R5I_DEFAULT = {
    "answer_fit": {"enabled": {"default": True}, "bundle_cap": 7000, "bundle_rows": 6, "head_share": 0.12, "row_min": 160},
    "debate_model": {"claude": {}, "codex": {}, "gemini": {}, "pplx": {}},
    "devil_skip_slow": {"enabled": {"default": False}},
    "claude_fullread": {"enabled": {"default": True}, "show": True, "show_below": 95},      # 5I 채택 — 켬(4-3)
    "pplx_partial_role": {"enabled": {"default": True}, "skip_modes": ["M9"]},             # 5I 채택 — 켬(5-3)
}


def r5i_conf(name):
    blk = ((load_protocol().get("r5i") or {}).get(name))
    out = json.loads(json.dumps(R5I_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5i_on(job, name):
    """5I 기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5i.<기능>.enabled.<모드>(없으면 default) ③R5I_DEFAULT."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5i_conf(name).get("enabled")
    mode = ((job or {}).get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5i_snapshot(job):
    return {f: r5i_on(job, f) for f in R5I_FEATURES}


# ---------- ① 심층 입력 좌석 답 줄임
_SEP_ROW_RE = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")
_ROW_NO_RE = re.compile(r"#\s*(\d{1,3})\b|(?:결정|항목|번호)\s+(\d{1,3})\b")     # 「표 #12」를 먼저(「보류결정13건」의 13 을 결정 번호로 읽지 않게)
_ITEM_RE = re.compile(r"^\s*(?:\||내-\d+\b|\d{1,3}[.)]\s|[-*•]\s)")             # 표 줄 · M3 지적 목록(내-n) · 번호·글머리 목록


def _row_label(ln):
    s = ln.strip()
    cells = [c.strip() for c in s.strip("|").split("|")] if s.startswith("|") else [s]
    for c in cells[:2]:
        m = _ROW_NO_RE.search(c)
        if m:
            return "결정 " + (m.group(1) or m.group(2))
        m = re.match(r"^\**\s*(\d{1,3})\s*\**$", c)
        if m:
            return "결정 " + m.group(1)
    return (cells[0] if cells else ln)[:24]


def fit_answer(text, cap, conf=None):
    """좌석 답 1개를 심층 입력 상한에 맞춘다 → (글, 정보 또는 None). 상한 이하면 그대로(None)."""
    t = text or ""
    if len(t) <= cap:
        return t, None
    c = conf or r5i_conf("answer_fit")
    lines = t.split("\n")
    rows = [i for i, ln in enumerate(lines) if _ITEM_RE.match(ln)]
    if len(rows) < int(c.get("bundle_rows") or 6):          # 표·목록이 아니면 종전과 같은 앞부분 + 표지
        out = t[:cap]
        return out + f"\n…(좌석 답 앞 {cap:,}자 — 원문 {len(t):,}자 · 심층 입력 상한)", dict(kind="head", orig=len(t), cap=cap, sent=len(out))
    cap2 = max(cap, int(c.get("bundle_cap") or cap))
    first, last = rows[0], rows[-1]
    head = "\n".join(lines[:first]).strip()
    tail = "\n".join(lines[last + 1:]).strip()
    head_s = head[:int(cap2 * float(c.get("head_share") or 0.12))]
    body = [lines[i] for i in range(first, last + 1) if lines[i].strip()]
    data = [ln for ln in body if not _SEP_ROW_RE.match(ln)]
    room = cap2 - len(head_s) - 240
    if len(t) <= cap2:                                       # 넓힌 상한에 다 들어가면 줄이지 않는다
        return t, dict(kind="bundle_full", orig=len(t), cap=cap, cap2=cap2, sent=len(t), rows=len(data))
    per = max(int(c.get("row_min") or 160), room // max(1, len(body)) - 12)     # 줄임 표지·줄바꿈 몫(12자)을 뺀다 — 마지막 줄이 밀려나지 않게
    kept, dropped, used, trimmed = [], [], 0, 0
    for ln in body:
        s = ln
        if len(ln) > per and not _SEP_ROW_RE.match(ln):
            s, trimmed = ln[:per].rstrip() + (" …(줄임) |" if ln.lstrip().startswith("|") else " …(줄임)"), trimmed + 1
        if used + len(s) + 1 > room:
            if not _SEP_ROW_RE.match(ln):
                dropped.append(_row_label(ln))
            continue
        kept.append(s)
        used += len(s) + 1
    out = (head_s + "\n\n" if head_s else "") + "\n".join(kept)
    if tail and room - used > 120:
        out += "\n\n" + tail[:room - used - 40]
    note = (f"\n> 좌석 답 줄임(심층 입력 상한 {cap2:,}자) — 원문 {len(t):,}자 · 표 {len(data)}줄 · 줄마다 앞 {per:,}자"
            + (f" · ⚠ 잘림 — {', '.join(dropped)}" if dropped else ""))
    return out + note, dict(kind="rows", orig=len(t), cap=cap, cap2=cap2, sent=len(out), rows=len(data), per_row=per,
                            trimmed=trimmed, dropped=dropped)


def fit_seat_answer(job, text, cap, stage, who):
    """심층 사회자·종합의 좌석 답 자리 — answer_fit 끄면 종전 [:cap] 그대로."""
    if not r5i_on(job, "answer_fit"):
        return (text or "")[:cap]
    out, info = fit_answer(text, cap)
    if info:
        with A("LOCK"):
            job.setdefault("answer_fit", {}).setdefault(stage, {})[str(who)] = info
    return out


def answer_fit_line(job):
    """잘린 결정이 있으면 결과 머리 1줄(부분 전달 경고와 같은 자리) — 없으면 빈 값."""
    rows = []
    for stage, d in ((job or {}).get("answer_fit") or {}).items():
        for who, x in d.items():
            if x.get("dropped"):
                rows.append(f"{who}: {', '.join(x['dropped'])}")
    return ("⚠ 심층 입력 좌석 답 잘림 — " + " · ".join(rows)) if rows else ""


# ---------- ② 토의 모델 값 칸
def r5i_debate_cfg(job, key, cfg):
    """토의 바퀴 좌석 설정 — protocol r5i.debate_model.<좌석>{model, effort}(빈 값 = 지금 값) · 호출자 seat_cfg 칸이 이긴다."""
    dm = (r5i_conf("debate_model") or {}).get(key) or {}
    if not isinstance(dm, dict) or not dm:
        return cfg
    src = ((job.get("seat_cfg_src") or {}).get(key) or {})
    used = {}
    for f in ("model", "effort"):
        v = str(dm.get(f) or "").strip()
        if not v:
            continue
        if src.get(f) == "호출자":
            used[f] = f"호출자 값 유지({cfg.get(f) or '기본'})"
            continue
        cfg[f] = v
        used[f] = v
    if used:
        with A("LOCK"):
            job.setdefault("debate_model_used", {})[key] = used
    return cfg


# ---------- ③ 반대 논증 담당 — 늦은 좌석 건너뛰기
def r5i_devil(job, deb, keys, r):
    d0 = _devil_seat(keys, r)
    if not d0 or not r5i_on(job, "devil_skip_slow"):
        return d0
    rounds = deb.get("rounds") or []
    if not rounds:
        return d0
    secs = {}                                            # 좌석마다 마지막으로 답한 바퀴의 응답 시간(쉰 좌석은 그 전 바퀴 값 — 표적 토의로 쉰 늦은 좌석도 잡힌다 · 5I 측정 [반증])
    for x in rounds:
        for k, v in (x.get("seats") or {}).items():
            if v.get("ok") and not v.get("rested"):
                secs[k] = float(v.get("sec") or 0)
    if not secs:
        return d0
    slow = max(secs, key=secs.get)
    if d0 != slow:
        return d0
    base = [k for k in keys if k != "claude"] or list(keys)
    if len([k for k in base if k != slow]) == 0:             # 다른 회사 좌석이 남아 있지 않으면 그대로
        return d0
    i = base.index(d0) if d0 in base else 0
    for j in range(1, len(base) + 1):
        k = base[(i + j) % len(base)]
        if k != slow:
            deb.setdefault("devil_skipped", []).append(dict(r=r, slow=slow, sec=round(secs[slow], 1), to=k))
            return k
    return d0


# ---------- ④ Claude 전 문서 읽기
_FILE_BLOCK_TAIL = "끝까지 읽지 못했으면 답 머리에 「첨부 일부만 읽음 — 어디까지」를 밝혀라."
CLAUDE_FULLREAD_RULE = ("\n[Claude 좌석 — 전 문서 차례 읽기] 위 파일은 Read 도구로 offset 을 1부터 늘려 가며(한 번에 limit 2,000줄 이하) 마지막 줄까지 "
                        "차례로 모두 읽어라 — 검색(Grep)은 읽은 뒤 확인용으로만 쓰고 읽기를 대신하지 않는다. 답 맨 끝에 「읽은 범위: a~b줄(전체 N줄)」 한 줄을 적어라.")


def claude_fullread_prompt(job, key, prompt):
    if key != "claude" or not r5i_on(job, "claude_fullread") or _FILE_BLOCK_TAIL not in prompt:
        return prompt
    return prompt.replace(_FILE_BLOCK_TAIL, _FILE_BLOCK_TAIL + CLAUDE_FULLREAD_RULE)


def note_claude_read(job, tool_uses):
    """Claude 좌석 스트림의 도구 호출(Read offset/limit · Grep) → 첨부 파일별 실제 읽은 줄 · 덮은 비율 %(기계 · 자기 진술과 따로)."""
    files = [x for x in job.get("attach_info") or []
             if ((x.get("seats") or {}).get("claude") or {}).get("mode") == "full_file" and x.get("full_path")]
    if not files or not tool_uses:                       # 도구 호출 기록이 없으면(가짜 좌석·스트림 끊김) 잴 수 없음 — 표시하지 않는다
        return
    out = {}
    for x in files:
        base = os.path.basename(x["full_path"])
        n = int(x.get("lines") or 0) or 1
        cov, reads, greps = set(), [], 0
        for tu in tool_uses or []:
            inp = tu.get("input") or {}
            fp = str(inp.get("file_path") or inp.get("path") or "")
            if base not in fp.replace("\\", "/").split("/")[-1] and base not in fp:
                continue
            if tu.get("name") == "Read":
                off = int(inp.get("offset") or 1)
                lim = int(inp.get("limit") or 2000)
                reads.append([off, lim])
                cov.update(range(max(1, off), min(n, off + lim - 1) + 1))
            elif tu.get("name") == "Grep":
                greps += 1
        out[x.get("name") or base] = dict(lines=n, covered=len(cov), pct=round(100.0 * len(cov) / n, 1), reads=reads[:40], greps=greps)
    with A("LOCK"):
        job["claude_read"] = out


def claude_read_line(job):
    c = r5i_conf("claude_fullread")
    if not _truthy(c.get("show", True)):
        return ""
    lim = float(c.get("show_below") or 95)
    rows = [f"{nm} 읽은 줄 {v['covered']:,}/{v['lines']:,}({v['pct']}%)" + (f" · 검색 {v['greps']}회" if v.get("greps") else "")
            for nm, v in ((job or {}).get("claude_read") or {}).items() if v.get("pct", 100) < lim]
    return ("⚠ Claude 좌석 일부 읽음 — " + " · ".join(rows)) if rows else ""


# ---------- ⑤ Perplexity 출처 몫
PPLX_ROLE_RULE = ("[Perplexity 좌석의 몫 — 출처·사실 찾기 전용] 너는 첨부의 일부만 받았다(입력 상한). 첨부 전체를 평가하거나 결론을 내지 마라. "
                  "받은 부분과 질문에서 확인이 필요한 사실(판례·조문·조약·서지·통계·기관 현황)을 뽑아, 사실마다 외부 공개 출처(URL)를 찾아 "
                  "표 하나로 대라 — | 사실 | 확인 결과(확인됨/어긋남/못 찾음) | 출처 URL |. 받지 못한 부분에 대한 추측은 쓰지 마라.\n\n")
PPLX_ROLE_SYNTH = "Perplexity 는 출처 몫(일부만 받음) — 그 좌석의 첨부 내용 주장은 근거 부족으로 다루고, 그 좌석이 댄 외부 출처·사실 확인만 쓴다.\n\n"


def _pplx_partial(job):
    return any(r.get("seat") == "pplx" for r in attach_partial(job))


def pplx_role_on(job):
    if not r5i_on(job, "pplx_partial_role"):
        return False
    if (job.get("mode") or "").upper() in [m.upper() for m in _as_list(r5i_conf("pplx_partial_role").get("skip_modes"))]:
        return False
    return _pplx_partial(job)


def pplx_role_prompt(job, key, prompt):
    if key != "pplx" or not pplx_role_on(job) or prompt.startswith(PPLX_ROLE_RULE):
        return prompt
    with A("LOCK"):
        job["pplx_role"] = True
    return PPLX_ROLE_RULE + prompt


def r5i_meta(job):
    out = dict(r5i=r5i_snapshot(job))
    for k in ("answer_fit", "debate_model_used", "claude_read", "pplx_role"):
        if job.get(k):
            out[k] = job[k]
    deb = job.get("debate") or {}
    if deb.get("devil_skipped"):
        out["devil_skipped"] = deb["devil_skipped"]
    ln = r5i_extra_line(job)
    if ln:
        out["r5i_line"] = ln
    return out


def r5i_extra_line(job):
    """결과 머리 줄(부분 전달 경고와 같은 자리) — 심층 입력 잘림(결정 n) · Claude 좌석 일부 읽음. 없으면 빈 값."""
    if not job:
        return ""
    return " · ".join(x for x in (answer_fit_line(job), claude_read_line(job)) if x)


# ---------- STEP 1 — 측정 잣대(보고·회귀 공용 · 언어모델 0): 같은 판 두 번 채점의 잡음 폭 · 잡음 폭 판정 규칙
def noise_width(pairs):
    """[(1회 점수, 2회 점수)] → 두 회 차이 평균(= 잡음 폭). 빈 목록이면 None."""
    ds = [abs(float(a) - float(b)) for a, b in pairs or [] if a is not None and b is not None]
    return round(sum(ds) / len(ds), 3) if ds else None


def judge_noise(new, old, noise):
    """채택 규칙 ㉠·㉡의 「같거나 높고」 판정 — 점수 차가 잡음 폭보다 작으면 「같음」 · 아니면 「높음」/「낮음」."""
    d = float(new) - float(old)
    if noise is not None and abs(d) < float(noise):
        return "같음"
    return "높음" if d > 0 else ("낮음" if d < 0 else "같음")


# ================================================================== 회차 5K (2026-12-11 · 보고 _state/ROUND5K_20261211.md)
#   result_head   — final.md·/api/result·MCP council_result·내보내기가 같은 머리로 시작(기계 조립 · 종합 좌석 글은 바꾸지 않고 앞에 붙임)
#                   ① 판정 1줄 ② 결론 3~5줄 ③ 좌석 합의도 ④ 지금 정해야 할 것 ⑤ 경고 — 머리 끝 표지 HEAD_END(읽는 쪽이 본문과 가른다)
#   synth_frame   — 종합 지시문에 절 순서만(결론 → 근거 → 좌석별 견해 → 남은 이견 → 검증 결과 → 부록 · 제목 ##·### · 표 6칸 이하)
#   issue_kind    — issues 종류 칸(seat_dispute · verify_row) · 「이견 n」 = 좌석 간 이견만(새 run 부터) · 검증으로 가려짐 · 근거 부족
#   pplx_ws_attach— 화면 업로드(작업 폴더) 첨부를 Perplexity 본문에 넣음(읽을 수 있는 글만 · 못 넣은 첨부는 「받지 못했다」 지시문 + 5I 출처 몫)
#   verify_bundle — 조문 원문을 법령마다 한 번에(DRF lawService 한 호출 = 그 법령 전 조문) 받아 검증대장 입력에 · 「내용 대조」/「존재만」 표지
#   verify_cap_scale — 법률 질의(사건번호·조문 대상 많은 질의)의 검증대장 도구·시간 상한을 대상 수에 맞춰 늘림 · 상한 걸린 V# = 결과 머리 경고
#   work_copy     — 좌석이 만든 작업 파일(answers/_work/<ws>)을 run 폴더 work/ 로 복사(원본 그대로) · 결과·내보내기 링크 = run 폴더 상대 경로
#   late_resynth  — 늦게 온 PASS 답이 오면 자동 재종합(좌석 호출 0) · ★기본 끔(측정 뒤 결정) · 화면 단추·MCP council_resynth 는 늘 됨
#   late.join_cap_quality — 품질 우선 호출(MCP·M3·M7·M9)·심층의 늦은 좌석 대기 상한(초) · verify_case_url — 사건 식별값 URL 외부 조회(V41 · 기본 = 지금 동작)
R5K_FEATURES = ("result_head", "synth_frame", "issue_kind", "pplx_ws_attach", "verify_bundle", "verify_cap_scale", "work_copy", "late_resynth")
R5K_DEFAULT = {
    "result_head": {"enabled": {"default": True}, "concl_lines": 5, "concl_chars": 700, "seat_line": 90, "decide_max": 6},
    "synth_frame": {"enabled": {"default": True}},
    "issue_kind": {"enabled": {"default": True}},
    "pplx_ws_attach": {"enabled": {"default": True}},
    "verify_bundle": {"enabled": {"default": True}, "art_chars": 600, "total_chars": 12000},
    "verify_cap_scale": {"enabled": {"default": True}, "legal_min": 5, "per_target": 0.5, "max": 60, "sec_max": 900},
    "work_copy": {"enabled": {"default": True}, "max_files": 60, "max_bytes": 30000000},
    "late_resynth": {"enabled": {"default": False}},
    "late": {"join_cap_quality": 600},
    "verify_case_url": {"value": "model"},
}
HEAD_END = "<!-- r5k:head:end -->"
VERIFY_SEATS = ("법제처(기계)", "검증대장(Claude)")
SYNTH_FRAME = ("[보고서 틀 — 절 순서만(내용 지시는 아래 「# 최종보고서」 지시 그대로)] 절을 이 순서로 낸다: 결론(맨 앞 「## 1. 결론」 3~5줄) → 근거(쟁점별) → 좌석별 견해 → "
               "남은 이견 → 검증 결과(인용 시 주의·유보·사람이 확인할 것) → 부록. 지시문이 정한 절이 이 순서와 다르면 그 절의 이름·내용은 살리고 "
               "순서만 이 차례로 옮긴다(위에 없는 절은 새로 만들지 않는다). 제목 단계는 ##·### 만 · 표는 6칸 이하 · 긴 인용은 인용 블록(> ).\n\n")


def r5k_conf(name):
    blk = ((load_protocol().get("r5k") or {}).get(name))
    out = json.loads(json.dumps(R5K_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5k_on(job, name):
    """5K 기능 켬 여부 — ①호출자 features(이번 질의만) ②protocol.yaml r5k.<기능>.enabled.<모드>(없으면 default) ③R5K_DEFAULT."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5k_conf(name).get("enabled")
    mode = ((job or {}).get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5k_snapshot(job):
    return {f: r5k_on(job, f) for f in R5K_FEATURES}


def synth_frame_rule(job):
    fr = r5l_frame(job) if job is not None else ""     # 회차 5L — 종류 결과 틀(kind 없으면 빈 글 → 종전 그대로)
    if fr:
        return fr
    return SYNTH_FRAME if job is not None and r5k_on(job, "synth_frame") else ""


# ---------- 4-1 이견 종류 · 검증으로 가려짐 · 근거 부족
def issue_kind_of(x):
    s = str(x.get("seat") or "")
    return "verify_row" if (s in VERIFY_SEATS or s.startswith("검증대장") or s.startswith("법제처")) else "seat_dispute"


def _claim_keys(s):
    """이견·검증 행 글 → 대조 열쇠(사건번호 · 「법령#조」) — 언어모델 0."""
    keys = set()
    try:
        keys |= {("사건번호", n) for n in A("extract_case_numbers")(s or "")}
    except Exception:
        pass
    for m, law, _ in statute_hits(s or ""):
        if law and law not in _SKIP_LAW:
            keys.add(("조문", _norm_law(law) + f"#{m.group(4)}" + (f"-{m.group(5)}" if m.group(5) else "")))
    return keys


def classify_issues(job, issues):
    """issues 에 kind(seat_dispute·verify_row) · settled(검증으로 가려짐 · 근거 부족) 칸을 붙인다(원 칸은 그대로 · 다수결 0 — 기계 판정·원문만)."""
    if not r5k_on(job, "issue_kind"):
        return issues
    decided = [(x, _claim_keys(x.get("claim"))) for x in issues
               if issue_kind_of(x) == "verify_row" and x.get("verdict") in ("PASS", "FAIL")]
    pp = _pplx_partial(job) or bool(job.get("_r5k_pplx_none"))
    for x in issues:
        x["kind"] = issue_kind_of(x)
        if x["kind"] != "seat_dispute":
            continue
        cl = str(x.get("claim") or "")
        if pp and (x.get("seat") == "pplx" or "→ Perplexity" in cl[:40]):
            x["settled"] = "근거 부족 — Perplexity 는 첨부를 다 받지 못함"
            continue
        ks = _claim_keys(cl)
        hit = [v for v, vk in decided if ks and vk and (ks & vk)]
        if hit:
            x["settled"] = "검증으로 가려짐"
            x["settled_by"] = [v.get("id") for v in hit][:5]
    return issues


def r5k_issues(job):
    """run 폴더 issues — 한 번만 만든다(make_issue 일련번호가 두 번 돌지 않게 · run_finish 가 부른다)."""
    if job.get("_r5k_issues") is not None:
        return job["_r5k_issues"]
    issues = list(job.get("issues") or [])
    if job.get("mode") in ("M2",) or (job.get("verify") and job.get("mode") not in ("M3", "M9")):
        issues += issues_from_m2(job)
    job["_r5k_issues"] = classify_issues(job, issues)
    return job["_r5k_issues"]


def dispute_counts(states):
    """좌석 간 이견만 센다(새 run — kind 칸이 있을 때) · 없으면 None(옛 run = 종전 셈 그대로)."""
    if not any(s.get("kind") for s in states or []):
        return None
    ds = [s for s in states if s.get("kind") == "seat_dispute"]
    c = {"n": len(ds), "채택": 0, "기각": 0, "보류": 0, "가려짐": 0, "근거부족": 0}
    for s in ds:
        if s.get("status") in ("채택", "기각", "보류"):
            c[s["status"]] += 1
        elif str(s.get("settled") or "").startswith("검증"):
            c["가려짐"] += 1
        elif s.get("settled"):
            c["근거부족"] += 1
    c["미정"] = c["n"] - c["채택"] - c["기각"] - c["보류"] - c["가려짐"] - c["근거부족"]
    c["verify_rows"] = sum(1 for s in states if s.get("kind") == "verify_row")
    return c


def dispute_label(c):
    if not c:
        return ""
    if not c.get("n"):
        return f"좌석 간 이견 0 · 검증 행 {c.get('verify_rows', 0)}"
    mid = " · ".join(x for x in (f"검증으로 가려짐 {c['가려짐']}" if c["가려짐"] else "", f"근거 부족 {c['근거부족']}" if c["근거부족"] else "",
                                  f"채택 {c['채택']}" if c["채택"] else "", f"기각 {c['기각']}" if c["기각"] else "",
                                  f"보류 {c['보류']}" if c["보류"] else "", f"미정 {c['미정']}") if x)
    return f"좌석 간 이견 {c['n']}({mid}) · 검증 행 {c.get('verify_rows', 0)}(따로)"


# ---------- 4-2 늦은 좌석
def r5k_join_cap(job, default):
    """늦은 좌석 대기 상한(초) — ①호출자 features.r5k_join_cap(시험 경로) ②품질 우선(MCP·M3·M7·M9)·심층 = late.join_cap_quality ③종전 값."""
    ov = (job.get("opts") or {}).get("r5k_join_cap")
    if ov is not None:
        return float(ov)
    if (job.get("quality_first") or {}).get("on") or level_of(job) == "intensive":
        try:
            return max(float(default), float(r5k_conf("late").get("join_cap_quality") or default))
        except (TypeError, ValueError):
            return float(default)
    return float(default)


def late_files(run_dir):
    """run 폴더의 늦게 온 답 — {좌석: dict(path, ok)} (seat_<좌석>_late.md 머리 「· PASS」)."""
    out = {}
    try:
        for n in os.listdir(run_dir):
            m = re.fullmatch(r"seat_(\w+?)_late\.md", n)
            if m:
                with open(os.path.join(run_dir, n), encoding="utf-8", errors="replace") as fh:
                    first = fh.readline()
                out[m.group(1)] = dict(path=os.path.join(run_dir, n), ok="· PASS" in first)
    except OSError:
        pass
    return out


def resynth_info(run_dir):
    try:
        with open(os.path.join(run_dir, "resynth.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def resynth_plan(run_dir):
    """재종합 계획 — 원 run 의 질문·모드·수준·좌석 + replay_upto(심층 = debate · 검증대장 있으면 verify · 반박 있으면 rebut · 아니면 answers)."""
    try:
        with open(os.path.join(run_dir, "meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        raise ValueError("meta.json 없음 — 끝나지 않은 run")
    try:
        with open(os.path.join(run_dir, "question.md"), encoding="utf-8") as fh:
            qt = fh.read()
    except OSError:
        raise ValueError("question.md 없음")
    body = qt.split("\n", 2)[2] if qt.startswith("# 질문") and qt.count("\n") >= 2 else qt
    body = re.split(r"\n## (?:입력\(읽기만\)|호출자)\n", body)[0].strip("\n")
    if (meta.get("mode") or "") in ("M4", "M5", "M6", "M7", "M8") and "\n\n[입력]\n" in body:    # 역할 지시문은 모드가 다시 붙인다
        body = body.split("\n\n[입력]\n", 1)[1]
    lv = meta.get("level") or ""
    names = set(os.listdir(run_dir))
    if lv == "intensive" and "debate_issues.md" in names:
        up = "debate"
    elif "verify.md" in names:
        up = "verify"
    elif any(n.startswith("rebut_") for n in names):
        up = "rebut"
    else:
        up = "answers"
    lf = late_files(run_dir)
    return dict(question=body, mode=meta.get("mode") or "M2", level=lv, seats=list((meta.get("seats") or {}).keys()),
                files=meta.get("files") or [], upto=up, late=[k for k, v in lf.items() if v["ok"]], job=meta.get("run_id") or "",
                via=meta.get("via") or "")


def late_body(run_dir, key):
    try:
        with open(os.path.join(run_dir, f"seat_{key}_late.md"), encoding="utf-8") as fh:
            t = fh.read()
    except OSError:
        return ""
    return t.split("\n\n", 1)[1].rstrip("\n") if "\n\n" in t else t


# ---------- 4-4 검증대장 묶음 · 상한
def law_article_texts(lroot, cap=600):
    """lawService XML → {(조, 가지): 「제n조(제목) 본문 · ①… · 1.…」(앞 cap 자)} — 한 호출이 그 법령 전 조문."""
    out = {}
    for u in lroot.iter("조문단위"):
        if (u.findtext("조문여부") or "조문").strip() != "조문":
            continue
        no = (u.findtext("조문번호") or "").strip()
        br = (u.findtext("조문가지번호") or "").strip()
        parts = [(u.findtext("조문내용") or "").strip()]
        for h in u.iter("항"):
            parts.append((h.findtext("항내용") or "").strip())
            for ho in h.iter("호"):
                parts.append((ho.findtext("호내용") or "").strip())
        txt = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
        out[(int(no) if no.isdigit() else no, int(br) if br.isdigit() else None)] = txt[:cap]
    return out


def bundle_md(job, pre_rows):
    """검증대장 입력 — 기계가 받아 둔 조문 원문(법령마다 한 번) · 없으면 빈 글."""
    if not r5k_on(job, "verify_bundle"):
        return ""
    tot = int(r5k_conf("verify_bundle").get("total_chars") or 12000)
    have = [it for it in pre_rows or [] if it.get("kind") == "조문" and it.get("art_text")]
    L, n = [], 0
    for i, it in enumerate(have):
        s = f"- {it['key']}: {it['art_text']}"
        if n + len(s) > tot:
            L.append(f"- …(조문 원문 상한 {tot:,}자 — 나머지 {len(have) - i}조는 넣지 못함)")
            break
        L.append(s)
        n += len(s)
    if not L:
        return ""
    job["_r5k_bundle"] = dict(n=sum(1 for x in L if not x.startswith("- …")), laws=len({it["key"].split(" 제")[0] for it in have}))
    return ("[조문 원문 — 앱이 법령마다 한 번에 받아 둔 문언(법제처 · 「[… 판]」 표시가 있으면 그때 시행되던 판, 없으면 현행) · 이 조문들의 내용 대조는 이것으로 하고 다시 열지 마라 · "
            "연혁(옛 조문)이 쟁점이면 그때만 원문을 연다]\n" + "\n".join(L) + "\n\n")


BUNDLE_TASK = "- 조문 항목은 확인 내용 칸 앞에 표지를 단다 — 문언을 읽고 주장과 맞춰 봤으면 「[내용 대조]」, 존재만 확인했으면 「[존재만]」.\n"
CASE_URL_RULE = {"allow": "- 질문자 본인 사건이다 — 사건 식별값(운송장·판매글·전화번호 등)이 든 URL 도 열어 확인해도 된다.\n",
                 "block": "- 사건 식별값(운송장·판매글·전화번호·계좌 등)이 든 URL 은 외부로 조회하지 마라 — 확인불가 · 사유 「사건 식별값」.\n"}


def verify_case_url(job):
    v = str((job.get("opts") or {}).get("verify_case_url") or r5k_conf("verify_case_url").get("value") or "model").strip()
    return v if v in ("model", "allow", "block") else "model"


def r5k_tool_cap(job, pre_rows, n_lines, base):
    """법률 질의(사건번호·조문 기계 대조 대상 ≥ legal_min)면 도구 상한 = (기계가 못 본 대상 + 언어모델 몫 줄) × per_target(최소 base · 최대 max)."""
    if not r5k_on(job, "verify_cap_scale"):
        return base
    c = r5k_conf("verify_cap_scale")
    legal = sum(1 for it in pre_rows or [] if it.get("kind") in ("사건번호", "조문"))
    if legal < int(c.get("legal_min") or 5):
        return base
    need = sum(1 for it in pre_rows or [] if it.get("state") != "PASS" and it.get("kind") != "URL") + int(n_lines or 0)
    return int(min(int(c.get("max") or 60), max(base, -(-need * float(c.get("per_target") or 0.5) // 1))))


def r5k_sec_cap(job, base_sec, base_cap, cap):
    if cap <= base_cap:
        return base_sec
    return int(min(int(r5k_conf("verify_cap_scale").get("sec_max") or 900), round(base_sec * cap / max(1, base_cap))))


_CAP_ROW_RE = re.compile(r"^\|\s*(V\d+)\s*\|([^|]*)\|[^|]*\|\s*확인\s*불가\s*\|([^|]*)\|", re.M)


def verify_capped(ledger):
    """검증대장 표에서 사유에 「상한」 이 든 확인불가 행 → [(V#, 항목)] · 조문 표지 셈(내용 대조 · 존재만)."""
    rows = [(m.group(1), m.group(2).strip()[:60]) for m in _CAP_ROW_RE.finditer(ledger or "") if "상한" in m.group(3)]
    # 회차 5M(3-3) — 늦은 좌석 보충 검증대장이 같은 항목을 다시 적으면 한 번만 센다(항목 글 기준 · 표 줄이 같으면 표지도 한 번)
    seen, uniq = set(), []
    for v, item in rows:
        if item not in seen:
            seen.add(item)
            uniq.append((v, item))
    body = "\n".join(dict.fromkeys(ln.strip() for ln in (ledger or "").splitlines() if ln.strip()))    # 같은 줄은 한 번(본 대장만이면 종전과 같은 셈)
    return uniq, dict(content=len(re.findall(r"\[내용 대조\]", body)), exist=len(re.findall(r"\[존재만\]", body)))


# ---------- 4-3 화면 업로드 첨부 → Perplexity 본문
def pplx_ws_inline(job, wsp, uploaded):
    """작업 폴더 첨부(화면 업로드)를 Perplexity 가 받을 글로 — 읽을 수 있는 글은 「=== 첨부: 이름 ===」 블록,
       못 읽는 첨부는 「받지 못했다」 지시문. attach_info 에 좌석 pplx 칸(full_inline · none)을 더한다 → 5J 부분 전달 표시 · 5I 출처 몫이 그대로 걸린다.
       → (본문 앞에 붙일 글, 못 받은 첨부 수)."""
    blocks, miss = [], []
    for f in uploaded or []:
        p = os.path.join(wsp, f["name"])
        t, err = read_text(p)
        if not err and (t or "").strip():
            t = CTRL_RE.sub("", t).strip()
            blocks.append(f"=== 첨부: {f['name']} ===\n{t}")
            job.setdefault("attach_info", []).append(dict(name=f["name"], orig_chars=len(t), src="ws",
                                                          seats={"pplx": dict(mode="full_inline", sent_chars=len(t))}))
        else:
            miss.append(f["name"])
            job.setdefault("attach_info", []).append(dict(name=f["name"], orig_chars=max(1, int(f.get("size") or 1)), src="ws",
                                                          seats={"pplx": dict(mode="none", sent_chars=0)}))
    head = ""
    if blocks:
        head += ("[첨부 — 이 좌석은 파일을 열 수 없어 앱이 첨부 글을 본문에 넣었다 · 질문과 관련된 첨부는 먼저 읽고 답하라]\n\n"
                 + "\n\n".join(blocks) + "\n\n")
    if miss:
        head += ("[받지 못한 첨부] " + ", ".join(miss) + " — 이 좌석은 이 첨부를 받지 못했다(글로 읽을 수 없는 형식). 그 내용을 아는 것처럼 쓰지 말고, "
                 "필요하면 「첨부를 받지 못했다」고 밝힌 뒤 질문 본문만으로 답하라.\n\n")
        job["_r5k_pplx_none"] = miss
    return head, len(miss)


# ---------- 3-2 작업 파일 복사 · 상대 경로
def _ws_id_of(job):
    w = str(job.get("ws") or "")
    return w if re.fullmatch(r"[0-9a-f]{8,32}", w) else ""


def work_copy(job, run_dir):
    """좌석이 만든 작업 파일(이번 질의에 새로 생긴 것) → run 폴더 work/ (복사 · 원본 그대로) · work_files.json. → 목록."""
    if not r5k_on(job, "work_copy") or not run_dir:
        return []
    ws = _ws_id_of(job)
    if not ws:
        return []
    import shutil
    src = os.path.join(A("WORK_DIR"), ws)
    made = [f for f in job.get("ws_files") or [] if f.get("created")]
    c = r5k_conf("work_copy")
    out, total = [], 0
    for f in made[:int(c.get("max_files") or 60)]:
        s = os.path.join(src, f["name"])
        if not os.path.isfile(s):
            continue
        sz = os.path.getsize(s)
        if total + sz > int(c.get("max_bytes") or 30000000):
            out.append(dict(name=f["name"], size=sz, rel="", note="복사 상한 넘음 — 원본 경로만"))
            continue
        dst = os.path.join(run_dir, "work", f["name"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(s, dst)
        total += sz
        out.append(dict(name=f["name"], size=sz, rel="work/" + f["name"].replace("\\", "/")))
    if out:
        write_atomic(os.path.join(run_dir, "work_files.json"),
                     json.dumps(dict(ws=ws, src=src, files=out), ensure_ascii=False, indent=1))
    return out


def work_list(run_dir):
    try:
        with open(os.path.join(run_dir, "work_files.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def rel_links(text, wl):
    """글 속 작업 폴더 절대 경로(슬래시·역슬래시·file:///·%인코딩) → run 폴더 상대 경로(work/…) — 복사된 파일만."""
    if not text or not wl or not wl.get("ws"):
        return text
    try:
        wd = os.path.normpath(A("WORK_DIR"))            # 앱의 작업 폴더(실제 경로) — 구분자 어느 쪽이든
        base = r"[\\/]".join(re.escape(x) for x in re.split(r"[\\/]", wd))
    except Exception:
        base = ""
    lead = r"(?:file:///)?(?:" + (base + "|" if base else "") + r"[A-Za-z]:[\\/][^\s()<>\[\]`'\"|]*?[\\/]_work)"
    pat = re.compile(lead + r"[\\/]" + re.escape(wl["ws"]) + r"[\\/]([^\s)<>\]`'\"|]+)")
    have = {f["name"].replace("\\", "/"): f.get("rel") for f in wl.get("files") or [] if f.get("rel")}

    def sub(m):
        name = urllib.parse.unquote(m.group(1)).replace("\\", "/").rstrip(".,;")
        return have.get(name) or m.group(0)
    return pat.sub(sub, text)


# ---------- 1-1 결과 머리(기계 조립)
def _rd(d, n, cap=2000000):
    try:
        with open(os.path.join(d, n), encoding="utf-8", errors="replace") as fh:
            return fh.read(cap)
    except OSError:
        return ""


def split_head(final_text):
    """final.md → (머리, 본문). 머리 표지가 없으면 ("", 전체)."""
    t = final_text or ""
    if HEAD_END in t:
        a, b = t.split(HEAD_END, 1)
        return a, b.lstrip("\n")
    return "", t


def _plain(s):
    s = re.sub(r"`([^`]*)`", r"\1", s or "")
    s = re.sub(r"\*\*|__", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.strip()


_SENT_SPLIT = re.compile(r"(?<=[가-힣A-Za-z)\]」』\"'%][.。!?])\s+(?=\S)")     # 「2026. 6. 30.」 같은 날짜 점에서는 자르지 않는다


CONCL_MORE = "…(전문 보기 — 본문 「결론」 절)"


def conclusion_lines_whole(body, nmax=5, cmax=700):
    """회차 5M(3-2) — 결론 절을 쓰인 차례대로(문단은 문장 · 목록은 항목) 문장 끝·줄 끝에서만 자르고, 남으면 「…(전문 보기)」 한 줄.
       옛 conclusion_lines 는 목록 항목이 둘 이상이면 항목만 뽑아 앞 문단(권고 문장)을 잃고 목록 가운데서 끊었다(5L 결정문 ad03f03b55)."""
    res0, src = conclusion_lines(body, 10 ** 6, 10 ** 9)          # 절 찾기·첫 문단 폴백은 옛 함수 그대로(옛 함수를 거친다)
    lines = (body or "").splitlines()
    seg = []
    if src == "section":
        start = next((i + 1 for i, ln in enumerate(lines) if re.match(r"^#{1,3}\s*(?:\d+\s*[.)]\s*)?결론(?:\s|$)", ln.strip())), None)
        for ln in lines[start:] if start is not None else []:
            if re.match(r"^#{1,3}\s", ln):
                break
            seg.append(ln)
    units = []
    if seg:
        para = []
        for x in seg + [""]:
            s = x.strip()
            if not s or s.startswith((">", "|", "<!--")) or re.match(r"^\s*(?:[-*•]|\d+[.)])\s", x):
                if para:
                    units += [t.strip() for t in _SENT_SPLIT.split(" ".join(_plain(p) for p in para)) if t.strip()]
                    para = []
                if s and re.match(r"^\s*(?:[-*•]|\d+[.)])\s", x):
                    units.append(_plain(re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", x)))
                continue
            para.append(s)
    else:
        units = res0
    out, n = [], 0
    for s in units:
        if len(out) >= nmax or (n + len(s) > cmax and out):
            out.append(CONCL_MORE)
            break
        out.append(s)
        n += len(s)
    return out, src


def conclusion_lines(body, nmax=5, cmax=700):
    """종합 본문의 결론 절(「## 1. 결론」·「## 결론」) → 3~5줄 · 없으면 첫 문단(기계). → (줄 목록, 출처 'section'|'first')."""
    lines = (body or "").splitlines()
    start, src = None, "section"
    for i, ln in enumerate(lines):
        if re.match(r"^#{1,3}\s*(?:\d+\s*[.)]\s*)?결론(?:\s|$)", ln.strip()):
            start = i + 1
            break
    seg = []
    if start is not None:
        for ln in lines[start:]:
            if re.match(r"^#{1,3}\s", ln):
                break
            seg.append(ln)
    if not "".join(seg).strip():
        src, seg = "first", []
        for ln in lines:
            s = ln.strip()
            if not s:
                if seg:
                    break
                continue
            if s.startswith(("#", ">", "|", "---", "<!--")):
                continue
            seg.append(s)
    keep = [x for x in seg if x.strip() and not x.strip().startswith((">", "|", "<!--"))]
    items = [_plain(re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", x)) for x in keep if re.match(r"^\s*(?:[-*•]|\d+[.)])\s", x)]
    if len(items) >= 2:
        out = items[:nmax]
    else:
        txt = " ".join(_plain(x.strip()) for x in keep)
        out = [s.strip() for s in _SENT_SPLIT.split(txt) if s.strip()][:nmax]
    res, n = [], 0
    for s in out:
        if n + len(s) > cmax and res:
            break
        res.append(s)
        n += len(s)
    return res, src


_META_LINE = re.compile(r"(?:작성했습니다|정리했습니다|아래와 같습니다|다음과 같습니다|아래에 정리|다음과 같이 정리)")


def _weak_line(s):
    """한 줄 입장으로 못 쓰는 줄 — 링크만(「조문: https…」) · 코드·정규식 · 「아래와 같습니다」류 머리말."""
    if "http" in s and len(re.sub(r"https?://\S+", "", s).strip(" :·-—")) < 12:
        return True
    if len(re.findall(r"[\\\[\]{}()^$*+?|<>=]", s)) > max(4, len(s) * 0.12):
        return True
    return bool(_META_LINE.search(s))


def seat_one_line(text, cap=90):
    """좌석 답 → 한 줄 입장 — 첫 본문 문장(머리·인용·제목·링크만·코드·머리말 제외) · 표가 먼저면 첫 데이터 행(칸을 「·」로)."""
    lines, fence = (text or "").splitlines(), False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("```"):
            fence = not fence
            continue
        if fence or not s or s.startswith(("#", ">", "`", "---", "[⏱", "[미완", "<!--")):
            continue
        if s.startswith("|"):
            if re.match(r"^\|[\s:\-|]+\|?$", s) or (i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|?\s*$", lines[i + 1])):
                continue                                    # 구분 줄 · 머리 줄(바로 아래가 구분 줄)
            cells = [_plain(c).strip() for c in s.strip("|").split("|")]
            s = " · ".join(c for c in cells if c)
        else:
            s = _plain(re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", s))
            s = _SENT_SPLIT.split(s)[0]
        if len(s) < 6 or _weak_line(s):
            continue
        return s[:cap] + ("…" if len(s) > cap else "")
    return ""


def _sec_ko(x):
    try:
        x = float(x or 0)
    except (TypeError, ValueError):
        return ""
    return f"{int(x // 60)}분 {int(x % 60)}초" if x >= 60 else f"{round(x)}초"


def _section_lines(body, head_pat):
    lines = (body or "").splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"^#{2,3}\s", ln) and re.search(head_pat, ln):
            out = []
            for x in lines[i + 1:]:
                if re.match(r"^#{1,3}\s", x):
                    break
                out.append(x)
            return out
    return []


def head_data(run_dir, job=None):
    """결과 머리 재료 — run 폴더 파일(meta·final·issues·seat·verify)에서(지난 run 도 같은 길 · 지난 run 폴더는 읽기만)."""
    try:
        meta = json.loads(_rd(run_dir, "meta.json") or "{}")
    except ValueError:
        meta = {}
    _, body = split_head(_rd(run_dir, "final.md"))
    sl = int(r5k_conf("result_head").get("seat_line") or 90)
    seats = {k: dict(status=v.get("status", ""), sec=v.get("sec", 0), label=_seat_label(k),
                     line=seat_one_line(_seat_body(_rd(run_dir, f"seat_{k}.md")), sl))
             for k, v in (meta.get("seats") or {}).items()}
    sts = issue_states(run_dir, claim_cap=300) if os.path.isfile(os.path.join(run_dir, "issues.jsonl")) else []
    return dict(meta=meta, body=body, seats=seats, states=sts, verify=_rd(run_dir, "verify.md"), run_dir=run_dir,
                late=late_files(run_dir), resynth=resynth_info(run_dir), work=work_list(run_dir), job=job)


def _decide_items(hd, nmax):
    """④ 지금 정해야 할 것 — ①심층: 갈림 확정·남은 쟁점(좌석별 결론 칸) ②종합 본문의 「판단이 갈린 항목·남은 이견·사람이 정할 것」 절 표·목록
       ③미정 좌석 간 이견(심각도 상 · 검증으로 가려지지 않은 것). 사람 결정이 필요한 이견만 · 다수결 0."""
    meta, body = hd["meta"], hd["body"]
    out = []
    st = (meta.get("converge") or {}).get("issue_state") or {}
    rev = {v: k for k, v in ((meta.get("debate") or {}).get("letters") or {}).items()}
    if st:
        texts = {x.get("id"): x.get("text", "") for x in (meta.get("debate") or {}).get("issues") or []}
        for iid, s in st.items():
            if s.get("state") in ("갈림 확정", "남음"):
                pos = " · ".join(f"{_seat_label(rev.get(a, a))} {v or '—'}" for a, v in sorted((s.get("keys") or {}).items()))
                out.append(dict(issue=_plain(texts.get(iid, iid))[:160], positions=pos, state=s.get("state"), src="토의"))
    if not out:
        pat = r"판단이 갈린|남은 이견|사람이 (?:정|결정)|지금 정해야|결정이 필요"
        sec = _section_lines(body, pat)
        for x in sec:
            s = x.strip()
            if s.startswith("|") and not re.fullmatch(r"\|[\s:\-|]+\|", s):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) >= 2 and cells[0] not in ("항목", "쟁점", "질문 번호·쟁점") \
                        and not re.fullmatch(r"(?:없음|—|-)", " ".join(cells[1:]).strip()):
                    out.append(dict(issue=_plain(cells[0])[:160], positions=_plain(" / ".join(cells[1:3]))[:240], state="갈림", src="종합"))
            elif re.match(r"^(?:[-*•]|\d+[.)])\s", s) and "없음" not in s[:8]:
                out.append(dict(issue=_plain(re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", s))[:200], positions="", state="갈림", src="종합"))
    if not out:
        for s in hd["states"]:
            if s.get("kind") == "seat_dispute" and not s.get("settled") and s.get("status") in ("", "제기") and s.get("severity") == "상":
                out.append(dict(issue=_plain(s.get("claim", ""))[:200], positions=_seat_label(s.get("seat", "")) + " 제기",
                                state="미정", src="이견", n=s.get("n")))
    return out[:nmax]


def _r5o_relay_style(job):
    """회차 5O(6-1) — 찾기 원장 꼴 값 칸(호출자 features.relay_ledger · protocol r5o.relay_ledger.style) · full 이면 빈 dict(옛 호출 그대로)."""
    try:
        import council_scores
        c = council_scores.r5o_conf("relay_ledger")
    except Exception:
        return {}
    st = str(((job or {}).get("features") or {}).get("relay_ledger") or c.get("style") or "full")
    return {} if st not in ("compact", "contra") else dict(style=st, cap=int(c.get("cap") or 8))


def _r5p_date(job):
    """회차 5P(STEP 3) — 종합 지시문 머리의 날짜 표(끄거나 날짜 2개 미만 = 빈 글 = 바이트 같음)."""
    try:
        import council_dates as _CD
        return _CD.block(job)
    except Exception:
        return ""


def _r5p_meta(job):
    """회차 5P — 모델 출처 1줄 · Gemini 기본 고정 메모 · 날짜 표(있을 때만 · 없으면 빈 dict)."""
    r = job.get("r5p") or {}
    return {"r5p": json.loads(json.dumps(r, ensure_ascii=False, default=str))} if r else {}


def _r5o_meta(job):
    """회차 5O — 사용량 조정·성적표 가중 기록(켰을 때만 칸 · kind 없는 기본 질의 = 빈 dict)."""
    r = job.get("r5o") or {}
    return {"r5o": json.loads(json.dumps(r, ensure_ascii=False, default=str))} if r else {}


def _warn_lines(hd):
    """⑤ 경고 — 부분 전달 · 좌석 실패·늦음 · 미확인 단정 · 검증 상한 · 늦은 답 반영 여부(지금 있는 ⚠ 줄을 한 구획으로)."""
    meta, body = hd["meta"], hd["body"]
    W = list(meta.get("r5l_warns") or [])            # 회차 5L — 미확인 n건 · 사람 결정 필요 · 준비 중 안내(없으면 빈 목록)
    W += list(meta.get("r5s_warns") or [])           # 회차 5S — 채택 갈림 · 반영·되돌림 · 출처 등급 · 종합 실패 사유(없으면 빈 목록)
    _ul = ((meta.get("r5o") or {}).get("usage") or {}).get("line") or ""   # 회차 5O — 「사용량 때문에 낮춤: 좌석·무엇」(조정 있을 때만)
    if _ul:
        W.insert(0, "⚠ " + _ul)
    _dl = (((meta.get("r5p") or {}).get("date_check") or {}).get("line") or "")
    if _dl:
        W.append(_dl)                                    # 회차 5P(STEP 3) — 날짜 간격 어긋남
    if meta.get("attach_partial_line"):
        W.append(meta["attach_partial_line"])
    W += ["⚠ " + x for x in meta.get("mismatch") or []]
    W += [x.get("line", "") if isinstance(x, dict) else str(x) for x in meta.get("seat_switch") or []]
    pp = (meta.get("pplx_partial") or {}).get("line", "")
    if pp:
        W.append("⚠ " + pp)
    if meta.get("pplx_none"):
        W.append("⚠ Perplexity 첨부 못 받음 — " + ", ".join(meta["pplx_none"]) + "(그 좌석의 첨부 관련 주장은 근거 부족)")
    for k, v in (meta.get("seats") or {}).items():
        if v.get("status") == "FAIL":
            W.append(f"✗ {_seat_label(k)} 실패" + (f" — {v.get('cause')}" if v.get("cause") else ""))
    for x in meta.get("late") or []:
        W.append(x.get("line", "") if isinstance(x, dict) else str(x))
    rs = hd.get("resynth") or {}
    for k, v in (hd.get("late") or {}).items():
        if not v.get("ok"):
            continue
        if rs.get("run_id") and k in (rs.get("late") or []):
            W.append(f"↻ {_seat_label(k)} 늦은 답 반영됨 — 재종합 run {rs['run_id']}")
        else:
            W.append(f"⏱ {_seat_label(k)} 늦은 답 미반영 — run 폴더 seat_{k}_late.md · 「늦은 답 반영해 다시 종합」(화면 단추 · MCP council_resynth)")
    if meta.get("resynth_of"):
        W.append(f"↻ 재종합 — 원 run {meta['resynth_of']} · 늦은 답 반영: "
                 + (", ".join(_seat_label(k) for k in meta.get("late_in") or []) or "없음") + " · 좌석 호출 0")
    for ln in body.splitlines()[:40]:                      # 종합 머리의 ⚠·ⓘ 줄(기계 확인 실패 · 미확인 값 단정 · 첨부와 어긋남 …)
        s = ln.strip()
        if s.startswith(">") and re.search(r"[⚠ⓘ✗]", s):
            W.append(_plain(s.lstrip("> ").strip()))
    cap, marks = verify_capped(hd.get("verify") or "")
    tc = (meta.get("verify_cap") or {}).get("tool_cap") or ((meta.get("verify_light") or {}).get("verify") or {}).get("tool_cap")
    if cap:
        W.append(f"⚠ 검증대장 상한 — 확인 못 한 항목 {len(cap)}건(" + " · ".join(v for v, _ in cap[:10]) + ")" + (f" · 도구 상한 {tc}회" if tc else ""))
    if marks["content"] or marks["exist"]:
        W.append(f"ⓘ 조문 — 내용 대조 {marks['content']} · 존재만 {marks['exist']}")
    seen, out = set(), []
    for w in W:
        w = (w or "").strip()
        if w and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def head_struct(hd):
    """결과 머리 구조(화면·API·MCP 공용) — verdict · verdict_line · conclusion · agree · decide · warns."""
    meta = hd["meta"]
    c = r5k_conf("result_head")
    seats = hd["seats"]
    ok_n = sum(1 for v in seats.values() if v.get("status") in ("PASS", "WARN"))
    try:
        sec = (datetime.datetime.strptime(meta.get("ended") or "", "%Y%m%d_%H%M%S")
               - datetime.datetime.strptime(meta.get("started") or "", "%Y%m%d_%H%M%S")).total_seconds()
    except ValueError:
        sec = None
    lv = meta.get("level_ko") or LEVEL_KO.get(meta.get("level") or "", "")
    vline = " · ".join(x for x in (f"판정 {meta.get('verdict') or 'PENDING'}", f"{meta.get('mode', '')} {meta.get('mode_name') or ''}".strip(),
                                    (((_ck().kind_def(meta["kind"]).get("name") or meta["kind"])
                                      + (f"(팩 {((meta.get('r5s') or {}).get('expert') or {}).get('label')})"       # 회차 5S — 고른 전문가 팩(없으면 붙지 않음)
                                         if ((meta.get("r5s") or {}).get("expert") or {}).get("label") else ""))
                                     if meta.get("kind") else ""),   # 회차 5L — 종류(없으면 빈 글)
                                    lv, f"좌석 {ok_n}/{len(seats)} 성공" if seats else "", f"소요 {_sec_ko(sec)}" if sec else "") if x)
    _cl = conclusion_lines_whole if (meta.get("kind") and _r5m_cut_on()) else conclusion_lines   # 회차 5M(3-2) — 종류 질의만(kind 없으면 옛 꼴 그대로)
    concl, src = _cl(hd["body"], int(c.get("concl_lines") or 5), int(c.get("concl_chars") or 700))
    st = (meta.get("converge") or {}).get("issue_state") or {}
    dc = dispute_counts(hd["states"])
    ag5m = _r5m_agree(meta)                                   # 회차 5M — Engineers 검증 · Design 심사 점수 갈림(그 밖 None)
    if ag5m:
        agree = ag5m
    elif st:
        agree = dict(kind="토의", issues=len(st), agree=sum(1 for v in st.values() if v.get("state") in ("합의", "수렴")),
                     split=sum(1 for v in st.values() if v.get("state") == "갈림 확정"),
                     left=sum(1 for v in st.values() if v.get("state") == "남음"))
    elif dc is not None:
        agree = dict(kind="반박", issues=dc["n"], agree=dc["가려짐"], split=dc["미정"] + dc["보류"], left=dc["근거부족"], counts=dc)
    else:
        agree = dict(kind="옛 기록", issues=sum(1 for s in hd["states"] if issue_kind_of(s) == "seat_dispute"), agree=None, split=None, left=None)
    agree["rows"] = [dict(seat=k, label=v["label"], status=v["status"], sec=v.get("sec"), line=v["line"]) for k, v in seats.items()]
    return dict(verdict=meta.get("verdict") or "PENDING", verdict_line=vline, conclusion=concl, conclusion_src=src, agree=agree,
                decide=_decide_items(hd, int(c.get("decide_max") or 6)), warns=_warn_lines(hd))


def head_md(hs):
    """결과 머리 마크다운(final.md·내보내기·MCP summary 공용) — ① 판정 ② 결론 ③ 좌석 합의도 ④ 지금 정해야 할 것 ⑤ 경고."""
    L = [f"> **{hs['verdict_line']}**", "", "## 결과 머리", "", "### 결론", ""]
    L += [f"- {x}" for x in hs["conclusion"]] or ["- (종합 결론 없음)"]
    if hs.get("conclusion_src") == "first" and hs["conclusion"]:
        L.append("- ⓘ 종합에 결론 절이 없어 첫 문단을 옮김")
    a = hs["agree"]
    L += ["", "### 좌석 합의도", ""]
    if a.get("kind") in ("검증", "심사", "재판"):            # 회차 5M · 5N(재판)
        L.append(a.get("line") or "")
    elif a.get("kind") == "토의":
        L.append(f"쟁점 {a['issues']} · 합의 {a['agree']} · 갈림 {a['split']}" + (f" · 남음 {a['left']}" if a.get("left") else ""))
    elif a.get("kind") == "반박":
        L.append(f"좌석 간 이견 {a['issues']} · 검증으로 가려짐 {a['agree']} · 남은 갈림 {a['split']}"
                 + (f" · 근거 부족 {a['left']}" if a.get("left") else "") + f" · (검증 행 {a['counts'].get('verify_rows', 0)}건은 따로)")
    else:
        L.append(f"좌석 간 이견 {a['issues']}" + ("(옛 기록 — 종류 칸 없음)" if a.get("issues") else ""))   # 5L — 이견 0 인 새 run(빠름 등)에 「옛 기록」 붙던 것
    if a.get("rows"):
        L += ["", "| 좌석 | 판정 | 한 줄 입장 |", "|---|---|---|"]
        for r in a["rows"]:
            L.append(f"| {r['label']} | {r['status']} · {_sec_ko(r.get('sec'))} | {(r['line'] or '—').replace('|', '/')} |")
    L += ["", "### 지금 정해야 할 것", ""]
    if hs["decide"]:
        for x in hs["decide"]:
            L.append(f"- **{x['issue'].replace(chr(10), ' ')}**" + (f" — {x['positions']}" if x.get("positions") else "")
                     + (f" ({x['state']})" if x.get("state") else ""))
    else:
        L.append("- 없음")
    L += ["", "### 경고", ""]
    L += [f"- {w}" for w in hs["warns"]] or ["- 없음"]
    return "\n".join(L) + "\n"


def r5k_finalize(job, run_dir):
    """run_finish 끝(meta.json 뒤) — 작업 파일 복사 · final.md 앞에 결과 머리(기계 조립)를 붙임 · 원 종합 본문은 그대로(머리 끝 표지로 가른다)."""
    if not run_dir:
        return {}
    info = {}
    try:
        wl = work_copy(job, run_dir)
        if wl:
            info["work_n"] = len(wl)
    except Exception as e:
        info["work_err"] = type(e).__name__
    fp = os.path.join(run_dir, "final.md")
    if not (r5k_on(job, "result_head") and os.path.isfile(fp)):
        return info
    try:
        hd = head_data(run_dir, job)
        hs = head_struct(hd)
        b = hd["body"]
        title, rest = (b.split("\n", 1) + [""])[:2] if b.startswith("# ") else (f"# 최종보고서 — {job.get('mode', '')}", b)
        write_atomic(fp, title + "\n\n" + head_md(hs) + "\n" + HEAD_END + "\n\n" + rel_links(rest.lstrip("\n"), work_list(run_dir)))
        job["_r5k_head"] = hs
        info.update(head=True, decide_n=len(hs["decide"]), warns_n=len(hs["warns"]))
    except Exception as e:
        info["head_err"] = f"{type(e).__name__}: {e}"[:200]
    return info


# ---------- 3-1 내보내기 · answers final
def _q_body(run_dir):
    q = _rd(run_dir, "question.md")
    return (q.split("\n", 2)[2] if q.startswith("# 질문") and q.count("\n") >= 2 else q).strip()


def _body_wo_title(b):
    b = b.split("\n", 1)[1] if b.startswith("# ") and "\n" in b else b
    return re.sub(r"(?ms)^## 질문[ \t]*\n.*?(?=^#{1,2} |\Z)", "", b, count=1)   # 종합 글 앞 질문 사본(첨부 포함)은 내보내기 「## 질문」과 겹친다


def export_md(run_dir, appendix=True):
    """내보내기(.md·.txt) = 결과 머리 + 질문 + 종합보고서 본문 전문 + 좌석 간 이견 + (부록) 좌석 답 전문 · 검증대장 · 검증 행 · 작업 파일."""
    hd = head_data(run_dir)
    hs = head_struct(hd)
    wl = hd["work"]
    L = [f"# 합의부 결과 — {os.path.basename(run_dir)}", "", head_md(hs), "## 질문", "", _q_body(run_dir), "",
         "## 종합보고서", "", rel_links(_body_wo_title(hd["body"]).strip(), wl) or "(종합보고서 없음 — 생략·중지·M1)", ""]
    ds = [s for s in hd["states"] if (s.get("kind") or issue_kind_of(s)) == "seat_dispute"]
    vr = [s for s in hd["states"] if (s.get("kind") or issue_kind_of(s)) == "verify_row"]
    L += [f"## 좌석 간 이견 ({len(ds)})", ""]
    if ds:
        L += ["| # | 제기 좌석 | 유형 | 심각도 | 상태 | 내용 |", "|---|---|---|---|---|---|"]
        for s in ds:
            stt = s.get("status") if s.get("status") not in ("", "제기") else (s.get("settled") or "미정")
            L.append(f"| {s['n']} | {_seat_label(s['seat'])} | {s['type']} | {s['severity']} | {stt} | "
                     + _plain(s["claim"]).replace("|", "/").replace("\n", " ") + " |")
    else:
        L.append("없음")
    if appendix:
        L += ["", "---", "", "# 부록", "", "## 부록 1. 좌석 답 전문", ""]
        for n in sorted(os.listdir(run_dir)):
            if n.startswith("seat_") and n.endswith(".md"):
                L += [rel_links(re.sub(r"^# ", "### ", _rd(run_dir, n), count=1).rstrip(), wl), ""]
        L += ["## 부록 2. 검증대장", "", (hd["verify"] or "(없음)").replace("# 검증대장\n\n", "", 1).strip(), ""]
        L += [f"## 부록 3. 검증 행 ({len(vr)}) — 이견 목록에서 가른 검증대장·법제처 행", ""]
        if vr:
            L += ["| # | 출처 | 판정 | 내용 |", "|---|---|---|---|"]
            for s in vr:
                L.append(f"| {s['n']} | {s['seat']} | {s['verdict']} | " + _plain(s["claim"]).replace("|", "/").replace("\n", " ") + " |")
        else:
            L.append("없음")
        L += ["", "## 부록 4. 작업 파일(run 폴더 기준 상대 경로)", ""]
        L += [f"- {f.get('rel') or f['name']} ({f.get('size', 0):,} bytes)" + (f" — {f['note']}" if f.get("note") else "")
              for f in (wl or {}).get("files") or []] or ["없음"]
        L += ["", f"> run 폴더: {os.path.basename(run_dir)}"]
    return "\n".join(L) + "\n"


def export_txt(run_dir):
    """.txt — 마크다운 표지만 덜어 낸 같은 글(내용 동일)."""
    t = export_md(run_dir)
    t = re.sub(r"^#{1,4}\s*", "", t, flags=re.M)
    t = re.sub(r"\*\*", "", t)
    return re.sub(r"^\|[\s:\-|]+\|\s*$\n", "", t, flags=re.M)


def answers_final(job):
    """answers/final_<시각>.md 를 내보내기와 같은 글로 — 「## 질문」 제목·종합의 「## 1. 결론」 은 그대로(실록 질문 보기가 이 둘을 읽는다)."""
    st, d = job.get("stamp") or "", job.get("run_dir") or ""
    p = os.path.join(A("SAVE_DIR"), f"final_{st}.md")
    if not (st and d and os.path.isfile(p) and os.path.isfile(os.path.join(d, "final.md")) and r5k_on(job, "result_head")):
        return ""
    old = _rd(os.path.dirname(p), os.path.basename(p))
    rv = re.search(r"\n## (?:재검토|2차 검토|재검토 의견)[^\n]*\n.*", old, re.S)       # 종전 파일 끝의 재검토 절은 살린다
    write_atomic(p, export_md(d) + (("\n" + rv.group(0).lstrip("\n")) if rv else ""))
    return p


def view_payload(run_dir):
    """화면 읽기 보기·지난 기록 뷰어·실록 그리기 부품 공용 JSON."""
    hd = head_data(run_dir)
    hs = head_struct(hd)
    meta, wl = hd["meta"], hd["work"]
    seats = []
    for n in sorted(os.listdir(run_dir)):
        m = re.fullmatch(r"seat_(\w+?)(_late)?\.md", n)
        if m:
            k = m.group(1)
            sm = (meta.get("seats") or {}).get(k) or {}
            seats.append(dict(key=k, label=_seat_label(k) + (" — 늦게 온 답" if m.group(2) else ""), late=bool(m.group(2)),
                              status=sm.get("status", ""), sec=sm.get("sec", 0), md=rel_links(_seat_body(_rd(run_dir, n)), wl)))
    urls = {}
    for it in ((meta.get("verify_light") or {}).get("pre_rows") or []):
        if isinstance(it, dict) and it.get("kind") == "URL" and it.get("key"):
            urls[it["key"]] = it.get("state") or ""
    vrows = []
    for s in hd["states"]:
        if (s.get("kind") or issue_kind_of(s)) != "verify_row":
            continue
        vrows.append(s)
        u = (s.get("evidence") or {}).get("url")
        if u:
            urls.setdefault(u, s.get("verdict") or "")
    for m in re.finditer(r"^\|\s*(V\d+)\s*\|[^\n]*?(https?://[^\s|)]+)[^\n]*$", hd["verify"] or "", re.M):
        g = re.search(r"\|\s*(VERIFIED|PARTIAL|REJECTED|확인\s*불가)\s*\|", m.group(0))
        if g:
            urls.setdefault(m.group(2).rstrip(".,"), _LEDGER_GRADE.get(g.group(1).replace(" ", ""), "PENDING") + "|" + m.group(1))
    ds = [s for s in hd["states"] if (s.get("kind") or issue_kind_of(s)) == "seat_dispute"]
    out = dict(run_id=meta.get("run_id") or os.path.basename(run_dir).rsplit("_", 1)[-1], folder=os.path.basename(run_dir),
                head=hs, head_md=head_md(hs), body_md=rel_links(_body_wo_title(hd["body"]).strip(), wl), question=_q_body(run_dir),
                seats=seats, verify_md=(hd["verify"] or "").replace("# 검증대장\n\n", "", 1), disputes=ds, verify_rows=vrows,
                dispute_counts=dispute_counts(hd["states"]), work=(wl or {}).get("files") or [], url_states=urls,
                late=[k for k, v in (hd["late"] or {}).items() if v.get("ok")], resynth=hd["resynth"] or {},
                mode=meta.get("mode", ""), verdict=meta.get("verdict", ""), level=meta.get("level", ""),
                timing=meta.get("timing") or {}, stages=meta.get("stages") or [],
                **({"follow_of": (meta.get("r5o") or {}).get("follow_of")} if (meta.get("r5o") or {}).get("follow_of") else {}))   # 회차 5O — 이어 묻기 앞 run
    import council_graph                       # 같은 폴더 · 표준 라이브러리만
    out["graph"] = council_graph.graph_data(out)
    out["ui"] = _view_ui(meta, council_graph.title_of(out["question"]))
    return out


def _view_ui(meta, title):
    """화면 머리에 쓸 값(제목 · 종류 · 수준 · 시작 · 걸린 초). 판정 줄의 글을 화면이 다시 쪼개지 않게 따로 준다."""
    t = {}
    for k in ("started", "ended"):
        try:
            t[k] = datetime.datetime.strptime(meta.get(k) or "", "%Y%m%d_%H%M%S")
        except ValueError:
            pass
    kd = meta.get("kind") or ""
    return dict(title=title, kind=kd, kind_ko=(_ck().kind_def(kd).get("name") or kd).replace("합의부 ", "") if kd else "",
                level_ko={"review": "빠름", "deep": "심화", "intensive": "심층"}.get(meta.get("level") or "", ""),
                started=t["started"].strftime("%Y-%m-%d %H:%M") if "started" in t else "",
                sec=(t["ended"] - t["started"]).total_seconds() if len(t) == 2 else None)


def r5k_meta(job):
    out = dict(r5k=r5k_snapshot(job))
    for k in ("late_in", "resynth_of"):
        if job.get(k):
            out[k] = job[k]
    if job.get("_r5k_pplx_none"):
        out["pplx_none"] = list(job["_r5k_pplx_none"])
    if job.get("_r5k_bundle"):
        out["verify_bundle"] = job["_r5k_bundle"]
    if job.get("_r5k_cap"):
        out["verify_cap"] = job["_r5k_cap"]
    iss = job.get("_r5k_issues")
    if iss is not None and r5k_on(job, "issue_kind"):
        out["dispute_n"] = sum(1 for x in iss if x.get("kind") == "seat_dispute")
        out["verify_row_n"] = sum(1 for x in iss if x.get("kind") == "verify_row")
    out["verify_case_url"] = verify_case_url(job)
    return out


# ================================================================== 회차 5L — 종류 틀 · Research 막힘 릴레이 · Decision 결정문 · 익명 상호 평가
# 보고 _state/ROUND5L_20261211.md · 규칙 계산·글 해석은 council_kinds.py(언어모델 0) — 여기는 엔진 호출·job 연결만.
# kind 없음 = 이 절의 함수는 모두 빈 값·그대로 → 지금과 바이트 같은 동작(시험 tests/test_r5l.py ①).
#   relay       — Research: 좌석 「못 찾음」 항목을 다른 좌석에 구조 요청(심화 1바퀴 · 심층 2바퀴 + 기계 수단) · 값 칸 r5l.relay
#   precedent   — Decision: 선례집(precedents.jsonl)에서 가까운 지난 결정을 좌석·종합에 보이고, 끝나면 이 결정을 선례집에 덧붙임
#   peer_review — 익명 상호 평가(처음 답 이름 가림 · 「틀렸거나 근거가 약한 주장」) · 기본 끔 · 켜도 Research 심층 · Decision 정식에만
#   kind_frame  — 종류별 결과 틀(Research 결론→근거→미확인→찾기 원장 · Decision 결정문)을 종합 지시문에(5K 보고서 틀 대신)
#   decision_check — 결정문 기계 점검: 좌석 권고가 갈리면 「사람 결정 필요 = 예」(다수결 금지)
R5L_FEATURES = ("relay", "precedent", "peer_review", "kind_frame", "decision_check")
R5L_DEFAULT = {
    "relay": {"enabled": {"default": False}, "rounds": {"review": 0, "deep": 1, "intensive": 2}, "max_items": 8,
              "timeout": 600, "machine": True},
    "precedent": {"enabled": {"default": False}, "thr": 0.25, "k": 3},
    "peer_review": {"enabled": {"default": False}},
    "kind_frame": {"enabled": {"default": True}},
    "decision_check": {"enabled": {"default": True}},
}


def _ck():
    import council_kinds                       # 같은 폴더 · 표준 라이브러리만
    return council_kinds


def _r5m_meta(job):
    """회차 5M — council_eng.r5m_meta(engineers·design·릴레이 미룸이 아니면 빈 dict · 모듈 없으면 빈 dict). 회차 5N — legal 칸(그 밖 빈 dict)."""
    out = {}
    if job.get("_legal"):
        import council_legal
        out.update(council_legal.r5n_meta(job))
    if not (job.get("_eng") or job.get("_dsg") or job.get("_relay_deferred")):
        return out
    import council_eng
    return dict(council_eng.r5m_meta(job), **out)


def _r5m_cut_on():
    """값 칸 r5m.concl_cut.enabled.default(없으면 켬)."""
    blk = ((load_protocol().get("r5m") or {}).get("concl_cut") or {}).get("enabled")
    if isinstance(blk, dict):
        return _truthy(blk.get("default", True))
    return True if blk is None else _truthy(blk)


def _r5m_agree(meta):
    if meta.get("legal"):                       # 회차 5N — 모의재판 분포(그 밖 None)
        import council_legal
        return council_legal.head_agree(meta)
    if not (meta.get("engineers") or meta.get("design")):
        return None
    import council_eng
    return council_eng.head_agree(meta)


def r5l_conf(name):
    blk = ((load_protocol().get("r5l") or {}).get(name))
    out = json.loads(json.dumps(R5L_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        out.update(blk)
    return out


def r5l_on(job, name):
    """5L 기능 켬 여부 — ①호출자 features(kind 기본값 포함 · 이번 질의만) ②protocol.yaml r5l.<기능>.enabled.<모드> ③R5L_DEFAULT."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    en = r5l_conf(name).get("enabled")
    mode = ((job or {}).get("mode") or "M1").upper()
    if isinstance(en, dict):
        return _truthy(en.get(mode, en.get("default", False)))
    return _truthy(en)


def r5l_snapshot(job):
    return {f: r5l_on(job, f) for f in R5L_FEATURES}


def kind_of(job):
    """이 질의가 실제로 쓰는 종류(준비 중 종류는 대신 쓴 종류) — kind 없음 = 빈 값."""
    return str((job or {}).get("kind_used") or "")


def _strip_role(q, job):
    """종류 역할 지시문을 앞에 붙인 질문 → 원 질문(선례집·색인 글)."""
    r = (job or {}).get("_kind_qhead") or ""
    return q[len(r):] if r and str(q or "").startswith(r) else str(q or "")


# ---------- 2-3 막힘 릴레이 — 구조 요청 호출
def _relay_call(job, key, prompt, timeout):
    """구조 요청 1회 — 좌석 답을 덮지 않고 job['relay_calls'] 에 기록. ★웹 검색이 몫이라 도구를 끄지 않는다(Claude 기본 도구 ·
       Perplexity 일반 검색 · Codex 빠른 답변). 좌석 호출 상한(limits.seat_calls)에 함께 센다."""
    lim = int((job.get("limits") or {}).get("seat_calls") or 20)
    with A("LOCK"):
        used = (len(job.get("seat_calls") or []) if job.get("seat_calls") else len(job.get("engines") or [])) \
            + len(job.get("rebut_calls") or []) + len(job.get("relay_calls") or [])
        if used >= lim:
            job.setdefault("limit_hit", []).append(f"좌석 호출 상한 {lim}회 도달 — {key} 막힘 릴레이 생략")
            return False, "[상한 도달 — 릴레이 생략]", {}, 0.0
        job.setdefault("relay_calls", []).append(dict(seat=key, pending=True))
        slot = len(job["relay_calls"]) - 1
    prompt = CTRL_RE.sub("", prompt)
    ctx = A("RunCtx")(job["id"], f"{key}:relay")
    job.setdefault("_ctx", {})[f"{key}:relay"] = ctx
    if job.get("cancel"):
        ctx.request("cancel")
    A("_CALL").ctx = ctx
    A("_meta_begin")()
    cfg = dict((job.get("cfg") or {}).get(key) or {})
    cfg.pop("_attach", None)
    if key == "pplx":
        cfg["research"] = ""
    if key == "codex":
        cfg["mode"] = "fast"
    t0 = time.time()
    try:
        ok, out = A("call_engine")(key, prompt, int(timeout), cfg, job)
    except Exception as e:
        ok, out = False, f"[어댑터 예외] {type(e).__name__}: {e}"
    meta = A("call_meta")()
    A("_CALL").ctx = None
    sec = round(time.time() - t0, 1)
    with A("LOCK"):
        job["relay_calls"][slot] = dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), seat=key,
                                        model=meta.get("model") or "", effort=cfg.get("effort", ""), sec=sec, ok=bool(ok),
                                        review_phase="relay", label="막힘 릴레이", chars_in=len(prompt), chars_out=len(out or ""))
    return ok, out or "", meta, sec


def _relay_strict(job):
    """회차 5N — 릴레이 「찾음」 좁히기 켬?(features.relay_strict > protocol.yaml r5n.relay_strict > 기본 켬)."""
    try:
        import council_legal
        return council_legal.r5n_on(job, "relay_strict")
    except Exception:
        return False


def _relay_value(job, row, fetch=None):
    try:
        import council_legal
        f = fetch or job.get("_relay_fetch")
        if f is None and (os.environ.get("MULTIAI_NO_CLI") == "1" or bool(getattr(sys.modules.get("council_iso"), "on", lambda: False)())):
            f = lambda u: (None, "시험 환경 — 출처를 열지 않음")     # 회귀는 바깥 연결 0
        return council_legal.value_in_source(row, f)
    except Exception as e:
        return None, f"값 대조 예외 {type(e).__name__}"


def relay_rounds(job):
    c = r5l_conf("relay").get("rounds") or {}
    try:
        return int(c.get(level_of(job) or "deep", 0))
    except (TypeError, ValueError):
        return 0


def r5l_relay(job, call=None, check=None, fetch=None):
    """Research 막힘 릴레이 — 좌석 답(job results)의 「## 못 찾음」 항목을 다른 좌석에 구조 요청 → 찾은 값은 기계 대조.
       call(job, key, prompt, timeout) · check(job, rows) 는 시험이 가짜로 바꿔 끼우는 자리(기본 = 실제 호출·machine_check_rows).
       결과 job['_r5l_relay'] = dict(rounds, rows, notfound_by_seat, calls, sec, skip). 아무 일도 안 하면 None."""
    if kind_of(job) != "research" or not r5l_on(job, "relay") or job.get("cancel"):
        return None
    CK = _ck()
    rounds = relay_rounds(job)
    texts = _seat_texts(job)
    t0 = time.time()
    info = dict(rounds=rounds, rounds_done=0, rows=[], notfound_by_seat={}, calls=0, sec=0.0, skip="", machine=[])
    job["_r5l_relay"] = info
    if rounds <= 0:
        info["skip"] = f"수준 {level_of(job) or 'deep'} — 릴레이 0바퀴"
        return info
    items = []
    for k, t in texts.items():
        nf = CK.parse_notfound(t)
        info["notfound_by_seat"][k] = None if nf is None else len(nf)
        for x in nf or []:
            items.append(dict(x, frm=k))
    cap = int(r5l_conf("relay").get("max_items") or 8)
    if len(items) > cap:
        info["cut"] = len(items) - cap
        items = items[:cap]
    for i, x in enumerate(items, 1):
        x["no"] = i
    if not items:
        info["skip"] = "못 찾음 항목 0 — 릴레이 호출 0"
        info["sec"] = round(time.time() - t0, 1)
        return info
    if len(texts) < 2:
        info["skip"] = f"답한 좌석 {len(texts)}개 — 구조 요청할 다른 좌석 없음"
        for x in items:
            info["rows"].append(dict(no=x["no"], item=x["item"], tried=x.get("tried", ""), frm=x["frm"], from_label=_seat_label(x["frm"]),
                                     round=0, helper_label="—", result="못 찾음", final="못 찾음", source="", check=""))
        return info
    call = call or _relay_call
    to = float(r5l_conf("relay").get("timeout") or 600)
    mach = _truthy(r5l_conf("relay").get("machine", True))
    try:
        oc = A("law_oc_value")(job.get("cfg"))
    except Exception:
        oc = ""
    mcpdir = ((job.get("cfg") or {}).get("claude") or {}).get("mcpdir", "")
    pending = {x["no"]: x for x in items}
    rows = info["rows"]
    for rnd in range(1, rounds + 1):
        if not pending or job.get("cancel"):
            break
        extra = ""
        if rnd >= 2 and mach:                      # 심층 2바퀴째 — 기계 수단(서고 대장·Zotero 색인 · 읽기만)을 단서로 함께 준다
            libs = []
            for no, x in pending.items():
                hits = CK.library_search([x["item"], x.get("need", "")], vault=A("vault_dir")(job.get("cfg")))
                for h in hits:
                    libs.append(f"- 항목 {no} 후보 — {h['where']}: {h['line']}")
                    info["machine"].append(dict(no=no, where=h["where"], line=h["line"]))
            if libs:
                extra = "[기계 수단 — 우리 서고·Zotero 색인에서 제목 낱말이 겹친 자료(단서일 뿐 — 원문을 열어 확인하라)]\n" + "\n".join(libs[:12])
        helpers = list(texts)
        res = {}

        def one(h, rnd=rnd, extra=extra):
            its = [x for x in pending.values() if x["frm"] != h]
            if not its:
                return
            p = guide_head(job) + CK.relay_prompt(_strip_role(job.get("question"), job), its, rnd, extra=extra)
            ok, out, _m, sec = call(job, h, p, to)
            res[h] = dict(ok=ok, out=out, sec=sec, nos=[x["no"] for x in its])
        ths = [threading.Thread(target=one, args=(h,), daemon=True) for h in helpers]
        for th in ths:
            th.start()
        for th in ths:
            th.join(to + 60)
        info["calls"] += len(res)
        cand = []
        for h, r in res.items():
            got = CK.parse_relay(r["out"], set(r["nos"])) if r["ok"] else {}
            for no in r["nos"]:
                g = got.get(no)
                x = pending.get(no)
                if x is None:
                    continue
                row = dict(no=no, item=x["item"], tried=x.get("tried", ""), frm=x["frm"], from_label=_seat_label(x["frm"]),
                           round=rnd, helper=h, helper_label=_seat_label(h), result=("찾음" if g and g["found"] else "못 찾음"),
                           value=(g or {}).get("value", ""), source=(g or {}).get("source", ""), tried_more=(g or {}).get("path", ""),
                           check="", final="")
                rows.append(row)
                if g and g["found"]:
                    cand.append(row)
        if cand:
            crow = [dict(claim=r["item"], seats=r["helper_label"], basis=f"{r['source']} {r['value']}", dep=True, disputed=False) for r in cand]
            try:
                checked = (check or (lambda j, rs: machine_check_rows(j, rs, oc, mcpdir)))(job, crow)
            except Exception as e:
                checked = [dict(r, check=f"미검증 — 기계 대조 예외 {type(e).__name__}") for r in crow]
            for r, c in zip(cand, checked):
                r["check"] = str(c.get("check") or "미검증")
                r["kinds"] = CK.source_kinds(r["source"])
        for r in rows:
            if r.get("round") != rnd:
                continue
            if r["result"] == "찾음" and r["check"].startswith("기계 PASS") and _relay_strict(job):   # 회차 5N STEP 4-1 — 출처 안에 값까지
                ok, note = _relay_value(job, r, fetch)
                r["value_check"] = note
                if ok:
                    r["final"] = "찾음"
                    pending.pop(r["no"], None)
                else:
                    r["final"] = "틀린 출처" if ok is False else "미확인(출처 안 열림)"     # 「찾음」 = 출처 열림 + 값 — 못 열면 찾음이 아님(5N 채점 V2 — 깨진 링크를 「찾음」 출처로 실어 감점)
            elif r["result"] == "찾음" and r["check"].startswith("기계 PASS"):
                r["final"] = "찾음"
                pending.pop(r["no"], None)
            elif r["result"] == "찾음" and r["check"].startswith("기계 FAIL"):
                r["final"] = "틀린 출처"
            elif r["result"] == "찾음":
                r["final"] = "찾음(기계 대조 못 함)"
            else:
                r["final"] = "못 찾음"
        info["rounds_done"] = rnd
    for no, x in pending.items():                 # 끝까지 못 찾음(기계 확인된 값이 없는 항목) — 미확인 구획으로
        if not any(r["no"] == no for r in rows):
            rows.append(dict(no=no, item=x["item"], tried=x.get("tried", ""), frm=x["frm"], from_label=_seat_label(x["frm"]),
                             round=0, helper_label="—", result="못 찾음", final="못 찾음", source="", check=""))
    found = {r["no"] for r in rows if r.get("final") == "찾음"}
    for r in rows:
        if r["no"] in found and r.get("final") != "찾음":
            r["final_item"] = "찾음"
    info.update(found=len(found), items=len(items), wrong=sum(1 for r in rows if r.get("final") == "틀린 출처"),
                sec=round(time.time() - t0, 1))
    d = job.get("run_dir")
    if d:
        try:
            write_atomic(os.path.join(d, "relay.json"), json.dumps(info, ensure_ascii=False, indent=1))
            write_atomic(os.path.join(d, "relay.md"), "# 막힘 릴레이 — 찾기 원장\n\n" + CK.ledger_md(rows) + "\n"
                         + "\n\n".join(f"## {_seat_label(c['seat'])} 구조 답 · {c.get('sec')}초" for c in job.get("relay_calls") or []) + "\n")
        except Exception:
            pass
    job.setdefault("stages", []).append(dict(name="①' 막힘 릴레이", ran="실행", sec=info["sec"],
                                             note=f"못 찾음 {len(items)} · 찾음(기계 확인) {len(found)} · 틀린 출처 {info['wrong']} · "
                                                  f"바퀴 {info['rounds_done']}/{rounds} · 구조 요청 {info['calls']}"))
    return info


def relay_note(job):
    """종합 지시문에 넣을 릴레이 결과 — 기계 PASS 만 근거로 · 그 밖은 미확인 절로."""
    info = job.get("_r5l_relay") or {}
    rows = info.get("rows") or []
    if not rows:
        return ""
    L = ["[막힘 릴레이 결과 — 좌석이 못 찾은 항목을 다른 좌석이 찾아 준 것 · 기계 대조 결과 붙음]",
         "기계 대조 「기계 PASS」인 값만 근거 절에 쓸 수 있다. 「찾음(기계 대조 못 함)」·「틀린 출처」·「못 찾음」은 미확인 절로 옮겨라."]
    for r in rows:
        if r.get("round", 0) == 0 and r.get("final") == "못 찾음":
            L.append(f"- 항목 {r['no']} {r['item'][:160]} — 끝까지 못 찾음")
            continue
        L.append(f"- 항목 {r['no']} {r['item'][:160]} — {r['round']}바퀴 {r.get('helper_label', '')}: {r.get('final') or r.get('result')}"
                 + (f" · 값 {r.get('value', '')[:200]}" if r.get("value") else "") + (f" · 출처 {r.get('source', '')[:200]}" if r.get("source") else "")
                 + (f" · 기계 대조 {r.get('check', '')[:120]}" if r.get("check") else ""))
    return "\n".join(L) + "\n\n"


# ---------- 2-4·STEP 4 반박 지시문 덧붙임(교차 출처 열기 · 익명 상호 평가)
PEER_HEAD = ("## ① [익명 상호 평가] 어느 답의 어느 주장이 틀렸거나 근거가 약한가 — 답마다 가장 약한 주장을 적어도 1개 짚는다"
             "(정말 없으면 「없음 — 까닭」) · 문제 칸 = 틀림 / 근거 없음 / 근거 약함\n")
CROSS_LINE = ("[교차 확인 — 합의부 Research] 다른 답이 결론을 떠받치려고 든 핵심 출처(1~3개)를 직접 열어, 그 출처가 실제로 그 주장을 말하는지 확인하라. "
              "말하지 않으면 ① 표 문제 칸에 「출처 불일치」라고 적는다.\n\n")


def peer_scope_ok(job):
    """익명 상호 평가가 걸리는 자리 — Research 심층 · Decision 정식(심화·심층). 호출자가 features.peer_review 를 직접 주면 그 값(측정 길)."""
    if "peer_review" in ((job or {}).get("features") or {}):
        return r5l_on(job, "peer_review")
    if not r5l_on(job, "peer_review"):
        return False
    k, lv = kind_of(job), level_of(job)
    return (k == "research" and lv == "intensive") or (k == "decision" and lv in ("deep", "intensive"))


def r5l_rebut_task(job, task):
    """rebut_prompt(answer) 의 과제 글 → 5L 덧붙임. 해당 없으면 그대로(바이트 같음)."""
    if job is None:
        return task
    out = task
    if peer_scope_ok(job):
        out = re.sub(r"## ① 다른 답에서 틀렸거나 근거 없는 주장\n", lambda m: PEER_HEAD, out, count=1)
        job["_r5l_peer"] = "rebut"
    if kind_of(job) == "research" and level_of(job) in ("deep", "intensive"):
        out = CROSS_LINE + out
    return out


def r5l_peer_pass(job, texts):
    """심층(반박 1바퀴가 없는 길)의 익명 상호 평가 1바퀴 — 반박과 같은 길(run_rebut)로 · 지적은 이견(issues)에."""
    if not peer_scope_ok(job) or level_of(job) != "intensive" or job.get("cancel") or job.get("rebut"):
        return None
    run_rebut(job, texts, "answer")
    job["_r5l_peer"] = "intensive"
    try:
        job["issues"] = list(job.get("issues") or []) + rebut_issues(job)
    except Exception:
        pass
    return job.get("rebut")


# ---------- 단계 이름에 적을 엔진
def synth_who(meta):
    """좌석 밖 호출(종합·검증대장)을 실제로 맡은 엔진 이름 — 회차 5S 종합 엔진 고르기·전환이 다른 엔진에 맡겼으면 그 이름 · 아니면 Claude."""
    return str((meta or {}).get("synth_by") or "Claude")


# ---------- 결과 틀(종합 지시문)
def r5l_frame(job):
    """종류 결과 틀 + 릴레이 결과 + 선례 + (심층 상호 평가 표) — kind 없음·끔 = 빈 글(5K 보고서 틀 그대로)."""
    k = kind_of(job)
    if not k or not r5l_on(job, "kind_frame"):
        return ""
    fr = _ck().kind_frame(k)
    if not fr:
        return ""
    out = fr.rstrip("\n") + "\n\n"
    _xb = _r5s_block(job, k, "synth")                # 회차 5S — 전문가 팩의 종합 기준(Research·Decision · 끔·팩 없음 = 빈 글)
    if _xb:
        out += _xb + "\n\n"
    if k == "research":
        out += relay_note(job)
    if k == "decision" and job.get("_r5l_prec"):
        out += _ck().precedent_block(job["_r5l_prec"])
    if job.get("_r5l_peer") == "intensive" and job.get("rebut"):
        out += "[익명 상호 평가 — 좌석이 서로 짚은 틀림·근거 약함(이름 가림 → 여기서는 좌석 이름)]\n" + rebut_md_for_report(job, 1500) + "\n\n"
    return out


# ---------- 마감(_finish 앞) — 찾기 원장·미확인 · 결정문 점검 · 선례집 · 결과 머리 경고
def r5l_finish(job):
    """job['report_output'] 에 종류별 기계 구획을 붙이고 meta 재료(job['_r5l_out'])를 만든다. kind 없음 = 아무것도 안 함."""
    k = kind_of(job)
    if not k:
        if job.get("kind_note"):                    # 준비 중 종류를 직접 설정 모드로 돌린 질의 — 안내 1줄만
            job["_r5l_out"] = dict(warns=[job["kind_note"]])
        return None
    CK = _ck()
    out = dict(kind=k, warns=[])
    body = job.get("report_output") or ""
    done = job.get("report_status") == "done" and body.strip()
    if job.get("kind_note"):
        out["warns"].append(job["kind_note"])
    if k == "research":
        info = job.get("_r5l_relay") or {}
        rows = info.get("rows") or []
        n_body = CK.count_unconfirmed(body) if done else 0       # 종합의 「미확인」 절만 센다(기계가 붙이는 「끝까지 못 찾음」 표와 겹쳐 세지 않음 — 5L 실측)
        n_relay = len(CK.unresolved_nos(rows)) if rows else 0
        if done and rows:
            _rl = _r5o_relay_style(job)                                # 회차 5O(6-1) — 찾기 원장 꼴(값 칸 · 기본 full = 5L 그대로)
            body = body.rstrip("\n") + "\n\n" + CK.unresolved_md(rows) + "\n" + (CK.ledger_md(rows, **_rl) if _rl else CK.ledger_md(rows))
        out.update(unconfirmed_n=n_body, relay=dict((x, info.get(x)) for x in ("rounds", "rounds_done", "items", "found", "wrong", "calls", "sec", "skip", "cut")
                                                     if info.get(x) is not None))
        nf = info.get("notfound_by_seat") or {}
        miss = [s for s, v in nf.items() if v is None]
        if miss:
            out["warns"].append("ⓘ 「못 찾음」 구획 없는 좌석 — " + ", ".join(_seat_label(s) for s in miss) + "(지시를 따르지 않음 · 릴레이 대상에서 빠짐)")
        out["relay_unresolved"] = n_relay
        if n_body or n_relay:
            out["warns"].insert(0, f"⚠ 미확인 {n_body}건 — 결과 「미확인」 절(시도 경로 포함)"
                                + (f" · 릴레이로도 못 찾은 항목 {n_relay}" if n_relay else ""))
        if done:
            _r5s_sources(job, body)                 # 회차 5S — 결론 글 URL 의 출처 등급(기계 분류) 1줄 · 끔 = 아무것도 안 함
    if k == "decision":
        recs = {s: CK.parse_recommend(t) for s, t in _seat_texts(job).items()}
        dc = CK.decision_check(recs, body) if r5l_on(job, "decision_check") else {}
        out["decision"] = dict(recs=recs, **{x: dc.get(x) for x in ("split", "counts", "human_needed", "final_says", "override", "line")}) if dc else dict(recs=recs)
        if dc and done and (dc["override"] or (dc["human_needed"] and dc["final_says"] is None)):
            body = "> " + dc["line"] + "\n\n" + body.lstrip("\n")
        if dc:
            out["warns"].insert(0, dc["line"])
        prec = job.get("_r5l_prec") or []
        if prec:
            out["precedents"] = [dict(run_id=p["run_id"], overlap=p["overlap"], reversed=p.get("reversed")) for p in prec]
            for p in prec:
                if p.get("reversed"):
                    out["warns"].append(f"ⓘ 가까운 선례 {p['run_id']} 는 원장에서 뒤집힘({p.get('reversed_by') or '변경·철회'})")
        if done and r5l_on(job, "precedent") and (job.get("caller") or {}).get("track") != "TEST" and not job.get("_replay"):   # 시험·재사용 run 은 선례집에 넣지 않음
            q0 = _strip_role(job.get("question"), job)
            row = dict(ev="run", run_id=job.get("id"), at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                       q=_first_line(q0, 200), decision=CK.decision_summary(body, 200), track=(job.get("caller") or {}).get("track", ""),
                       window=(job.get("caller") or {}).get("window", ""), human_needed=bool((dc or {}).get("human_needed")),
                       recs={s: v.get("rec") for s, v in recs.items()}, run_dir=os.path.basename(job.get("run_dir") or ""))
            try:
                out["prec_added"] = CK.prec_add(row, CK.prec_path(A("vault_dir")(job.get("cfg"))))
            except Exception as e:
                out["prec_err"] = type(e).__name__
        d = job.get("run_dir")
        if d:
            try:
                write_atomic(os.path.join(d, "decision.json"), json.dumps(out.get("decision") or {}, ensure_ascii=False, indent=1))
            except Exception:
                pass
    if k == "legal" and job.get("_legal"):          # 회차 5N — 경고 · 서면 검토는 Legal 결과 틀로 감쌈(원 모드 본문 그대로)
        import council_legal
        body = council_legal.finish_hook(job, out, body, done)
    if job.get("_r5l_peer"):
        out["peer_review"] = job["_r5l_peer"]
    if done:
        with A("LOCK"):
            job["report_output"] = body
    job["_r5l_out"] = out
    return out


# ---------- 회차 5S — 전문가 팩(council_expert.py) 고리: 모듈이 없거나 꺼져 있으면 모두 빈 값(5R 과 바이트 같음)
def _cx():
    import council_expert                      # 같은 폴더 · 표준 라이브러리만
    return council_expert


def _r5s_block(job, kind, stage):
    try:
        return _cx().job_block(job, kind, stage)
    except Exception:
        return ""


def _r5s_meta(job):
    try:
        imgs = [x for x in job.get("attach_info") or [] if x.get("image")]
        if imgs:                                         # 그림 첨부 — 어느 좌석이 못 받았는지 결과 머리에 1줄
            miss = sorted({k for x in imgs for k, v in (x.get("seats") or {}).items() if v.get("mode") == "image_none"})
            got = sorted({k for x in imgs for k, v in (x.get("seats") or {}).items() if v.get("mode") == "image_file"})
            _cx().warn(job, (f"⚠ 그림 첨부 {len(imgs)}건 — " + ", ".join(_seat_label(k) for k in miss) + " 좌석은 받지 못함(그 좌석의 그림 관련 주장은 근거 부족)"
                             if miss else f"ⓘ 그림 첨부 {len(imgs)}건 — ") + (" · " if miss else "")
                       + (", ".join(_seat_label(k) for k in got) + " 좌석은 파일을 직접 엶" if got else "그림을 받은 좌석 없음"))
        return _cx().meta(job)
    except Exception:
        return {}


def _r5s_sources(job, body):
    """Research — 종합 글의 URL 을 등급으로 갈라 결과 머리에 1줄(법령·조약·통계 팩인데 공식·1차 출처가 없으면 ⚠)."""
    try:
        CX = _cx()
        if not CX.on(job, "source_tiers"):
            return
        line, _bad, st = CX.source_line(body, CX.job_pick(job))
        if not line:
            return
        job.setdefault("_r5s", {})["sources"] = dict(total=st["total"], by={k: v for k, v in st["by"].items() if v}, warn=bool(_bad))
        CX.warn(job, line)
    except Exception:
        pass


def r5l_meta(job):
    """meta.json 칸 — kind 없음·5L 기능 모두 기본값이면 빈 dict(바이트 같음)."""
    if not job.get("kind_req") and not job.get("_r5l_relay") and not job.get("_r5l_peer"):
        return {}
    out = dict(r5l=r5l_snapshot(job))
    for x in ("kind", "kind_req", "kind_reason", "kind_note"):
        if job.get(x):
            out[x] = job[x]
    if job.get("kind_applied"):
        out["kind_applied"] = job["kind_applied"]
    o = job.get("_r5l_out") or {}
    for x in ("unconfirmed_n", "relay", "decision", "precedents", "peer_review", "prec_added"):
        if o.get(x) is not None:
            out["r5l_" + x if x in ("relay", "decision") else x] = o[x]
    if o.get("warns"):
        out["r5l_warns"] = o["warns"]
    return out


# ---------- 3-3 결정문 받아들임 → 원장 1줄(받아들였을 때만) · 선례집에 받아들임 줄
def _run_ledger(argv, timeout=60):
    """ledger.py add 실행 → (rc, 출력 끝 600자). 시험은 runner 로 가짜를 넣는다(실제 쓰기 0)."""
    import subprocess
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, env=env)
        out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
        return p.returncode, out[-600:]
    except Exception as e:
        return 99, f"{type(e).__name__}: {e}"[:300]


def r5l_accept(run_id, accept, why, by=None, cfg=None, runner=None):
    """council_resolve accept — 받아들임·다르게 정함·보류. 받아들임만 원장(ledger.py add --kind 결정)에 1줄.
       --window = 부른 창(by.window → run 의 caller.window → 「합의부」). 선례집에 ev=accept 줄 · 색인에 ev=accept 줄."""
    CK = _ck()
    acc = CK.norm_accept(accept)
    if not acc:
        raise ValueError(f"accept 는 받아들임·다르게 정함·보류 중 하나 — 받은 값 {accept!r}")
    rid = str(run_id or "").strip()
    if not re.fullmatch(r"[0-9a-f]{6,16}", rid):
        raise ValueError(f"run_id 꼴이 아님 — {rid!r}")
    d = find_run(rid, cfg)
    if not d:
        raise ValueError(f"없는 run — {rid}")
    why = re.sub(r"\s+", " ", str(why or "")).strip()
    if not why:
        raise ValueError("이유가 필요합니다(120자 이내)")
    why = why[:RES_WHY_MAX]
    try:
        meta = json.loads(_rd(d, "meta.json") or "{}")
    except ValueError:
        meta = {}
    _, body = split_head(_rd(d, "final.md"))
    caller = dict(meta.get("caller") or {})
    by = by if isinstance(by, dict) else ({"by": str(by)} if by else {})
    if by.get("window"):
        caller["window"] = by["window"]
    if by.get("track") and not caller.get("track"):
        caller["track"] = by["track"]
    vault = A("vault_dir")(cfg)
    summary = CK.decision_summary(body) or _first_line(meta.get("question") or "", 100)
    led = {}
    row = dict(ev="accept", run_id=rid, at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), accept=acc, why=why,
               by=by, kind=meta.get("kind", ""))
    if acc == "받아들임":
        argv = CK.ledger_cmd(d, caller, summary, track=caller.get("track", ""), vault=vault, python=__import__("sys").executable) + ["--json"]
        led = dict(window=argv[argv.index("--window") + 1], summary=argv[argv.index("--summary") + 1],
                   source=argv[argv.index("--source") + 1])
        rc, out = (runner or _run_ledger)(argv)
        led.update(rc=rc, out=out[-300:])
        m = re.search(r'"id"\s*:\s*"([^"]+)"', out or "")
        if rc == 0 and m:
            led["id"] = m.group(1)
            row["ledger_id"] = m.group(1)
        elif rc != 0:
            led["error"] = "원장 쓰기 실패 — 출력 끝을 보라"
    row["ledger"] = {k: led.get(k) for k in ("id", "rc", "window") if led.get(k) is not None}
    try:
        CK.prec_add(row, CK.prec_path(vault))
    except Exception:
        pass
    _index_append(dict(ev="accept", run_id=rid, at=row["at"], accept=acc, why=why, ledger_id=row.get("ledger_id", "")), cfg)
    try:                                                  # 회차 5O(2-3) — 받아들임도 좌석 칸 1줄씩(PASS 좌석)
        import council_scores
        _ps = [k for k, v in (meta.get("seats") or {}).items() if (v or {}).get("status") in ("PASS", "WARN")]
        council_scores.append_resolve(d, [dict(seat=k, accept=acc, ev="accept") for k in _ps], cfg)
    except Exception:
        pass
    return dict(run_id=rid, accept=acc, why=why, ledger=led, kind=meta.get("kind", ""))


def r5l_usage():
    """호출 판단표의 사용량 재료 — ChatGPT 주간 % · Perplexity 잔량(앱 함수 · 호출 0 · 못 읽으면 빈 칸). Claude 잔량은 읽는 길 없음(모름)."""
    out = {}
    try:
        cu = A("codex_usage")(max_age=60) or {}
        if cu.get("used") is not None:
            out["codex"] = dict(used=cu.get("used"))
    except Exception:
        pass
    try:
        pc = A("_PWM_USAGE_CACHE").get("data") or {}
        if pc.get("pro") is not None:
            out["pplx"] = dict(pro=pc.get("pro"), research=pc.get("research"))
    except Exception:
        pass
    return out
