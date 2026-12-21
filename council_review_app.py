"""Bind manuscript Review to the ordinary seats, progress, and run history."""
from __future__ import annotations

import secrets
import threading
import time
from html import escape, unescape

import council_modes as CM
import council_review as review

# Only hashes, nonces and timestamps. A confirmed preview can start one
# review on this server. A new preview is required after restart or expiry.
_OPEN = {}
_TICKET_LOCK = threading.Lock()
TTL = 30 * 60
LEVEL = {"quick": "review", "standard": "deep", "deep": "intensive"}


def _nonce(data, confirm):
    if not confirm:
        return secrets.token_hex(16)
    signature = data.get("review_proof")
    if data.get("review_confirmed") is not True or not isinstance(signature, str):
        raise ValueError("심사 미리보기를 확인한 뒤 실행하세요.")
    with _TICKET_LOCK:
        value = _OPEN.get(signature)
        if value and time.monotonic() - value[0] <= TTL:
            return value[1]
    raise ValueError("유효한 심사 미리보기가 없습니다. 다시 확인하세요.")


def _ticket(signature, confirm, nonce):
    stamp = time.monotonic()
    with _TICKET_LOCK:
        for key, (created, _) in list(_OPEN.items()):
            if stamp - created > TTL:
                _OPEN.pop(key)
        if confirm:
            if _OPEN.pop(signature, None) is None:
                raise ValueError("유효한 심사 미리보기가 없습니다. 다시 확인하세요.")
        else:
            if len(_OPEN) >= 512:
                _OPEN.pop(next(iter(_OPEN)))
            _OPEN[signature] = (stamp, nonce)


def prepare(data, *, confirm=False):
    """Validate before the ordinary ask path can open attachments or start an engine."""
    if not isinstance(data, dict):
        raise ValueError("심사 요청을 확인하세요.")
    forbidden = ("files", "folder", "gate_reports", "ws", "ws_write", "bundle", "bundle_paths",
                 "parent", "target", "verify_cmd", "settings", "legal", "reviewer", "features", "opts")
    if any(data.get(k) for k in forbidden) or data.get("mode") not in (None, "", "M2"):
        raise ValueError("Review는 선택한 글과 추가 요청만 사용합니다. 첨부·작업 폴더·이전 질의는 빼고 요청하세요.")
    cfg = CM.A("parse_seat_cfg")(data.get("seat_cfg"))
    if any(set(v)-{"model", "effort", "context"} for v in cfg.values()):
        raise ValueError("Review 개별 설정은 모델과 사고 수준만 받습니다.")
    for row in cfg.values():
        model = row.get("model", "")
        if len(model) > 128 or model.startswith("-") or any(ord(c) < 32 for c in model):
            raise ValueError("심사 모델 이름을 확인하세요.")
    limit = int((CM.load_protocol().get("limits") or {}).get("seat_calls") or 20)
    req = {k: data[k] for k in ("question", "engines", "review_paragraphs", "review_instruction",
                               "review_field", "review_fields", "review_engines", "review_limit",
                               "review_proof", "review_confirmed", "review_revision", "review_brief_limit", "limits") if k in data}
    if not isinstance(req.get("limits", {}), dict):
        raise ValueError("호출 상한을 확인하세요.")
    cap = req.get("limits", {}).get("seat_calls", limit)
    if type(cap) is not int or cap <= 0:
        raise ValueError("호출 상한은 양의 정수로 지정하세요.")
    req["limits"] = {"seat_calls": min(cap, limit)}
    req["review_depth"] = data.get("review_depth") or {"review": "quick", "deep": "standard",
        "intensive": "deep"}.get(data.get("level") or "deep", "")
    req["seat_cfg"] = cfg
    timeout = data.get("timeout", 1800)
    if type(timeout) is not int or not 1 <= timeout <= 7200:
        raise ValueError("좌석별 제한 시간은 1~7200초 사이로 정하세요.")
    definitions = CM.A("ENGINE_DEFS")
    seats = req.get("engines", list(definitions))
    if not isinstance(seats, list) or any(not isinstance(k, str) or k not in definitions for k in seats):
        raise ValueError("심사 엔진을 확인하세요.")
    opts = {}
    for key in definitions:
        defaults = dict(CM.A("CFG").get(key) or {})
        defaults.update(cfg.get(key) or {})
        opts[key] = {"model": defaults.get("model", ""),
                     "effort": defaults.get("context" if key == "pplx" else "effort", "")
                               or ("medium" if key == "codex" else "")}
    nonce = _nonce(data, confirm)
    req["review_scope"] = {"client": data.get("review_scope"), "seats": opts, "timeout": timeout,
                           "preview_id": nonce}
    plan = review.preview(req, require_pplx=True)
    engines = []
    for step in plan["roles"]:
        key = step["engine"]
        if key not in definitions:
            raise ValueError("선택한 심사 엔진을 사용할 수 없습니다.")
        if key == "pplx" and step["max_chars"] > CM.A("PPLX_INPUT_CAP"):
            raise ValueError("Perplexity에 전달할 글이 깁니다. 문단 수를 줄이거나 종합에 다른 엔진을 선택하세요.")
        if key not in engines:
            engines.append(key)
        step.update(opts[key])
    if confirm and (req.get("review_confirmed") is not True or req.get("review_proof") != plan["proof"]):
        raise ValueError("심사 설정이 바뀌었습니다. 전송할 글과 호출 수를 다시 확인하세요.")
    plan["expires_in"] = TTL
    _ticket(plan["proof"], confirm, nonce)
    if not confirm:
        return plan
    paragraphs = plan["transmission"]["paragraphs"]
    fields = " · ".join(review.FIELDS[field][0] for field in plan["fields"])
    question = (f'합의부 Review · {review.DEPTHS[plan["depth"]][0]} · {fields} · '
                f'{paragraphs[0]["paragraph"]}~{paragraphs[-1]["paragraph"]}문단 · {plan["chars"]:,}자')
    # The subject in the history need not contain the whole manuscript.
    ask = {k: data[k] for k in ("seat_cfg", "caller", "via", "kind_reason", "timeout") if k in data}
    ask.update(kind="review", mode="M2", question=question, level=LEVEL[plan["depth"]],
               engines=engines, verify=True, no_ctx=True, limits={"seat_calls": plan["calls"]},
               exclude_reason={k: "선택한 심사 깊이와 편성" for k in definitions if k not in engines})
    return ask, req, plan


def attach(job, req, plan):
    job["_review"] = req
    job["review_plan"] = {k: plan[k] for k in ("calls", "chars", "depth", "fields", "same_family", "proof",
                                               "max_input_chars", "brief_limit")}
    job["review_plan"]["roles"] = [{k: v for k, v in s.items() if k != "prompt"} for s in plan["roles"]]
    job["review_stage"] = "심사 준비"
    job["review_calls"] = 0
    for key in job["engines"]:
        cfg = job["cfg"][key]
        cfg.update(_review_single=True, _ws_write=False, _ws="", perm="", tools="", mode="fast", research="")
        settings = req["review_scope"]["seats"][key]
        cfg["model"] = settings["model"]
        cfg["context" if key == "pplx" else "effort"] = settings["effort"]
        job["settings"][key] = CM.A("settings_badge")(key, cfg)


def _plain(text):
    """Make supplied text literal in Markdown exports, including embedded links."""
    import re
    return re.sub(r"([\\\x60*_{}\[\]()#+.!|~-])", r"\\\1", escape(str(text), quote=False)).replace("\n", "  \n")


def as_text(markdown):
    """Remove only the presentation escapes added by this module."""
    import re
    text = re.sub(r"^#{1,3} ", "", markdown, flags=re.MULTILINE).replace("**", "")
    return unescape(re.sub(r"\\([\\\x60*_{}\[\]()#+.!|~-])", r"\1", text))


def result_head(meta):
    """Use the same grounded counts as the reader for the generic result contract."""
    result = meta["review"]
    disputed = len(result["disagreement"])
    same = len(result["agreement"])
    counts = {"n": disputed, "채택": 0, "기각": 0, "보류": 0, "가려짐": 0, "근거부족": 0,
              "미정": disputed, "verify_rows": 0}
    line = f"같은 수정안 {same}건 · 이견 {disputed}건 · 세부 의견 {len(result['items'])}건"
    state = "완료" if result["complete"] else "중단" if result["stopped"] else "부분 결과"
    title = (f"합의부 Review · {review.DEPTHS[result['depth']][0]} · {state} · "
             f"호출 {result['calls']}/{result['planned']}회")
    alerts = [result["warning"], *result["brief_notes"]]
    alerts += [f"{v['role']} · {v['reason']}" for v in result["errors"]]
    return dict(verdict=meta.get("verdict", "PENDING"), verdict_line=title,
                conclusion=[_plain(result["summary"] or "종합 총평 없음")], conclusion_src="review",
                agree=dict(kind="심사", line=line, issues=disputed, agree=same, split=disputed, counts=counts, rows=[]),
                decide=[{"issue": _plain(v), "state": "직접 비교"} for v in result["disagreement"][:6]],
                warns=[_plain(v) for v in alerts if v])


def report(result):
    lines = ["# 합의부 Review", "", " · ".join([review.DEPTHS[result["depth"]][0],
             " / ".join(review.FIELDS[k][0] for k in result["fields"]),
             f'좌석 호출 {result["calls"]}/{result["planned"]}회',
             "완료" if result["complete"] else "중단" if result["stopped"] else "부분 결과"]), ""]
    if result["warning"]:
        lines.extend([result["warning"], ""])
    for note in result["brief_notes"]:
        lines.extend([_plain(note), ""])
    lines.extend(["## 총평", "", _plain(result["summary"] or "종합 총평을 받지 못했습니다. 아래 개별 의견을 확인하세요."), ""])
    for title, key in (("우선 확인할 곳", "priorities"), ("같은 수정안", "agreement"), ("이견", "disagreement")):
        lines.extend(["## "+title, ""])
        lines.extend(["- "+_plain(x) for x in result[key]] or ["표시할 항목이 없습니다."])
        lines.append("")
    lines.extend(["## 세부 수정사항", ""])
    for row in sorted(result["items"], key=lambda v: (v["paragraph"] or 10_000_001,
                                                       v["start"] if v["anchored"] else 30_001, v["reader"])):
        position = str(row["paragraph"])+"문단" if row["paragraph"] else "위치 확인"
        label = ("이견" if row["conflict"] else "직접 확인" if row["hold"] else "같은 수정안" if row["shared"]
                 else "우선 수정" if row["verdict"] == "FAIL" else "개선 제안")
        lines.extend([f'### {row["id"]} · {position} · {label} · {row["role"]} · {row["engine"]}', "",
                      ("**수정 전** " if row["anchored"] else "**위치 미확인 구절** ")
                      +_plain(row["before"] or "지정하지 않음"), "",
                      "**수정안** "+_plain(row["after"] or "직접 확인"), "",
                      "**이유** "+_plain(row["reason"]), ""])
        if row["hold"]:
            lines.extend([_plain(row["hold"]), ""])
    if not result["items"]:
        lines.extend(["받은 세부 의견이 없습니다.", ""])
    lines.extend(["## 심사자별 의견", ""])
    for op in result["opinions"]:
        lines.extend([f'### {op["role"]} · {op["engine"]}', "", _plain(op["error"] or op["summary"]), ""])
    lines.append("심사한 문단의 문구를 대조했습니다. 출전과 사실은 자료 원본을 확인하세요. 원고는 변경하지 않았습니다.")
    return "\n".join(lines)


def worker(job):
    start = time.monotonic()

    def invoke(step, prompt):
        key = step["engine"]
        ok, out, meta = CM.seat_call(job, key, prompt, "review_"+step["phase"], step["role"])
        if not ok or meta.get("partial_input"):
            raise ValueError("응답 실패 또는 부분 입력")
        return out

    def progress(event):
        with CM.A("LOCK"):
            job["review_stage"] = event["role"]
            job["review_calls"] = event["calls"]
            job["phase"] = "report" if event["phase"] == "synthesis" else "answer"
            if event["state"] == "error" and event["opinion"]["called"]:
                oks = job["results"][event["engine"]].get("_oks")
                if oks:
                    oks[-1] = False

    try:
        result = review.run(job["_review"], invoke, require_pplx=True, progress=progress,
                            stopped=lambda: bool(job.get("cancel")))
        job["review"] = result
        job["stopped"] = result["stopped"]
        job["review_stage"] = "완료" if result["complete"] else "중단" if result["stopped"] else "부분 결과"
        job["report_output"] = job["final_md"] = report(result)
        job["report_status"] = "done" if result["complete"] else "partial"
        job["verify_status"] = "skipped"
        job["items_n"] = len(result["items"])
        job["stages"].append(dict(name="합의부 Review", ran=job["review_stage"],
                                  sec=round(time.monotonic()-start, 1),
                                  note=f'좌석 호출 {result["calls"]}회 · 의견 {job["items_n"]}건'))
    except Exception as exc:
        job["error"] = "심사를 끝내지 못했습니다. 입력과 호출 기록을 확인하세요."
        CM.A("_log")(f'[{job["id"]}] Review {type(exc).__name__}')
        job["report_status"] = "error"
        job["noanswer"] = True
    finally:
        job.pop("_review", None)
        try:
            for key in job["engines"]:
                CM._seat_finish(job, key)
            CM.A("_finish")(job)
        except Exception as exc:
            # A full drive must not leave the user waiting for an active job.
            CM.A("_log")(f'[{job["id"]}] Review save {type(exc).__name__}')
            job.update(error="심사 저장에 실패했습니다. 화면에 남은 의견을 확인하세요.", done=True, phase="done")
