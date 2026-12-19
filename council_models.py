# -*- coding: utf-8 -*-
"""회차 5P STEP 1 — 좌석 모델 목록 현행화 · 출처 한 곳(비서 SRV-5 요청 ①②③ · 사용자 12-12 08:51).

① 출처 한 곳 — 판번을 코드에 박지 않고 차례로 읽는다(읽기만 · 비서 파일은 고치지 않는다):
     ㉠ <볼트>/Secretary/_state/model_latest.json(있으면 · 비서가 매일 갱신 — families·roles 칸)
     ㉡ <볼트>/Secretary/config/models.yaml(families.codex.* · external.agy — Claude 판번 칸은 없다)
     ㉢ 내장 표 BUILTIN_LATEST(보급용 — 볼트 없는 노트북)
   계열마다 처음 값이 있는 출처를 쓰고, 「읽은 출처 · 시각」 1줄을 결과 meta(r5p.model_src)와 /api/model_catalog·/api/kinds 에 싣는다.
② 목록 정리 — 좌석마다 같은 계열 「현행 판 + 직전 1개」만(keep_prev · 사용자 「오래된 버전은 지워도 됨」) · 별칭(opus·fable·sonnet·haiku)은 그대로 ·
   목록에서 사라진 판(지금 agy 목록에 없는 gemini-3.x flash·3.1 pro 등)은 뺀다. 화면 목록은 옛 함수 council_modes.model_views 를 거쳐 만든다.
③ 한도 대체 — agy 한도 소진 때의 대체 모델을 같은 출처(agy 현행 · 직전)에서 정하고, 지금 agy 목록에 없는 판은 시도 전에 거른다.
④ Gemini 기본 고정(gemini_pin) — 모델 칸이 비었고 agy 기본(settings.json)이 지금 agy 목록에 없는 판이면 출처의 agy 현행을 --model 로 명시한다
   (값 칸 · 기본은 STEP 6 ③ 측정으로). 목록을 못 읽으면 종전대로(agy 기본).
★좌석 계열 배정(어느 회사 좌석이 몇 개)은 바꾸지 않는다 · Codex 좌석 기본 = sol 계열 최신(공통 헌법 §11-5 — 종전 codex_sol_latest 그대로 · 목록이 없을 때만 이 출처).
"""
import json
import os
import re
import time

R5P_DEFAULT = {
    "models": {
        "keep_prev": 1,             # 같은 계열 현행 + 직전 n개(사용자 12-12 08:51)
        "source": "auto",           # auto = ㉠→㉡→㉢ · builtin = 내장 표만
        "gemini_pin": {"default": False},          # 6③ 측정 PENDING — 12-16 agy 가 고정 켬·끔 모두 611초 무응답(agy 자체 장애) → 효과 미측정 · 5O 동작 그대로(끔)
        "why": "STEP 1 — 비서 SRV-5 요청 ①②③ · gemini_pin 기본 = 6③ 측정(명시 호출이 실제로 그 모델로 답하는가)",
    },
}

# ㉢ 내장 표(보급용) — 2026-12-16 서버 실측(비서 model_latest.json 04:15 · model_catalog.json 12:45 · agy 1.5.31 `agy models`)
BUILTIN_LATEST = {
    "claude:opus": "claude-opus-5-5", "claude:fable": "claude-fable-5-2", "claude:sonnet": "claude-sonnet-5-5",
    "claude:haiku": "claude-haiku-5-5", "codex:sol": "gpt-6.2-sol", "codex:astra": "gpt-6.3-astra", "agy": "gemini-4-neon-high",
}
R5P_FEATURES = ("gemini_pin", "date_table")      # 회차 5P — 호출자 features 로 받는 이름(앱 _features_arg 목록 · date_table 은 council_dates 가 읽는다)
BUILTIN_AT = "2026-12-16"
# 좌석 화면 내장 목록(현행 + 직전 1개 · 1-1 기준) — council_modes.BUILTIN 이 이 표를 가리킨다
BUILTIN = {
    "claude": ["opus", "fable", "sonnet", "haiku", "claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1",
               "claude-sonnet-5-5", "claude-sonnet-5", "claude-haiku-5-5", "claude-haiku-4-5-20251001"],
    "codex": ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-luna", "gpt-5.6-luna"],
    "gemini": ["gemini-4-neon-xhigh", "gemini-4-neon-high", "gemini-4-neon-medium", "gemini-4-neon-low",
               "gemini-4-carbon-high", "gemini-4-carbon-medium", "gemini-4-carbon-low",
               "gemini-4-hydrogen-xhigh", "gemini-4-hydrogen-high", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-low"],
    "pplx": ["perplexity-sonar", "grok-4.5", "kimi-k2.6", "glm-5.2", "nemotron-3-ultra"],
}
SRC_NAMES = {"latest": "비서 model_latest.json", "yaml": "비서 models.yaml", "builtin": "앱 내장 표"}
_CACHE = {}


def _cm():
    import council_modes
    return council_modes


def conf():
    """protocol r5p.models 가 내장 기본을 덮는다(없으면 내장)."""
    out = json.loads(json.dumps(R5P_DEFAULT["models"]))
    try:
        blk = ((_cm().load_protocol().get("r5p") or {}).get("models"))
    except Exception:
        blk = None
    if isinstance(blk, dict):
        for k, v in blk.items():
            out[k] = dict(out[k], **v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "on", "yes", "켬", "y")


# ---------------------------------------------------------------- ① 출처 읽기
def _read_json(p):
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None, "", "없음"
    key = ("j", p)
    if _CACHE.get(key, (None,))[0] == mt:
        return _CACHE[key][1], _CACHE[key][2], ""
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            raise ValueError("dict 아님")
    except Exception as e:
        return None, "", f"깨짐({type(e).__name__})"
    at = str(d.get("updated") or time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(mt)))
    _CACHE[key] = (mt, d, at)
    return d, at, ""


def _read_yaml(p):
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None, "", "없음"
    key = ("y", p)
    if _CACHE.get(key, (None,))[0] == mt:
        return _CACHE[key][1], _CACHE[key][2], ""
    try:
        with open(p, encoding="utf-8") as fh:
            txt = fh.read()
        try:
            import yaml
            d = yaml.safe_load(txt)
        except ImportError:
            d = _cm().mini_yaml(txt)
        if not isinstance(d, dict):
            raise ValueError("dict 아님")
    except Exception as e:
        return None, "", f"깨짐({type(e).__name__})"
    at = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(mt))
    _CACHE[key] = (mt, d, at)
    return d, at, ""


def _from_latest(d):
    out = {}
    for k, v in ((d or {}).get("families") or {}).items():
        if isinstance(v, dict) and v.get("model"):
            out[str(k)] = str(v["model"])
    agy = (((d or {}).get("roles") or {}).get("agy") or {})
    if isinstance(agy, dict) and agy.get("model"):
        out["agy"] = str(agy["model"])
    return out


def _from_yaml(d):
    out, prev = {}, {}
    for fam, v in ((((d or {}).get("families") or {}).get("codex")) or {}).items():
        if isinstance(v, dict) and v.get("model"):
            out[f"codex:{fam}"] = str(v["model"])
            if v.get("prev"):
                prev[f"codex:{fam}"] = str(v["prev"])
    agy = ((((d or {}).get("external") or {}).get("agy")) or {})
    if isinstance(agy, dict) and agy.get("model"):
        out["agy"] = str(agy["model"])
        if agy.get("prev"):
            prev["agy"] = str(agy["prev"])
    return out, prev


def source(vault="", mode=None):
    """→ dict(families{계열: 현행 id}, prev{계열: 직전}, src(첫 출처 키), used{계열: 출처 키}, at{출처 키: 시각}, tried[(출처, 상태)], line).
       계열마다 ㉠→㉡→㉢ 중 처음 값이 있는 출처. mode=builtin 이면 내장 표만."""
    mode = mode or conf().get("source") or "auto"
    fams, prev, used, at, tried = {}, {}, {}, {}, []
    sec = os.path.join(vault, "Secretary") if vault else ""
    if mode != "builtin" and sec:
        d, a, why = _read_json(os.path.join(sec, "_state", "model_latest.json"))
        tried.append(("latest", why or "읽음"))
        if d is not None:
            for k, v in _from_latest(d).items():
                fams.setdefault(k, v)
                used.setdefault(k, "latest")
            at["latest"] = a
        y, a2, why2 = _read_yaml(os.path.join(sec, "config", "models.yaml"))
        tried.append(("yaml", why2 or "읽음"))
        if y is not None:
            f2, p2 = _from_yaml(y)
            for k, v in f2.items():
                if k not in fams:
                    fams[k] = v
                    used[k] = "yaml"
            for k, v in p2.items():
                prev.setdefault(k, v)
            at["yaml"] = a2
    elif mode != "builtin":
        tried.append(("latest", "볼트 없음"))
    for k, v in BUILTIN_LATEST.items():
        if k not in fams:
            fams[k] = v
            used[k] = "builtin"
    at.setdefault("builtin", BUILTIN_AT)
    order = [s for s in ("latest", "yaml", "builtin") if s in used.values()]
    src = order[0] if order else "builtin"
    parts = [f"{SRC_NAMES[s]}({str(at.get(s, ''))[:16].replace('T', ' ')})" for s in order]
    line = "모델 출처: " + " → ".join(parts) + (" · 못 읽음 " + ", ".join(f"{SRC_NAMES[s]} {w}" for s, w in tried if w not in ("읽음",))
                                                 if any(w != "읽음" for _, w in tried) else "")
    return dict(families=fams, prev=prev, src=src, used=used, at=at, tried=tried, line=line)


def meta_line(vault=""):
    """결과 meta·응답에 싣는 1줄 dict(r5p.model_src)."""
    s = source(vault)
    return dict(src=s["src"], line=s["line"], at=s["at"].get(s["src"], ""), families=s["families"])


# ---------------------------------------------------------------- ② 목록 정리
def prune(seat, ids, src=None, keep_prev=None):
    """→ (남긴 ids, 뺀 ids) — 계열마다 현행 판 + 직전 keep_prev 개(같은 판의 노력 줄은 함께 남김) · 별칭·못 푼 이름은 그대로.
       현행 = 출처가 그 계열에 준 판이 목록에 있으면 그 판, 없으면 목록의 가장 높은 판."""
    CM = _cm()
    kp = int(conf().get("keep_prev", 1) if keep_prev is None else keep_prev)
    fams_cur = {}
    for k, v in ((src or {}).get("families") or {}).items():
        if k == "agy" and seat == "gemini":
            f, ver, _ = CM.parse_model("gemini", v)
            fams_cur[f] = ver
        elif k.startswith(seat + ":") or (seat == "claude" and k.startswith("claude:")):
            f, ver, _ = CM.parse_model(seat, v)
            fams_cur[f] = ver
    groups, keep, drop = {}, [], []
    for mid in ids:
        fam, ver, eff = CM.parse_model(seat, mid)
        if eff == "alias" or not ver:
            continue
        groups.setdefault(fam, set()).add(ver)
    allowed = {}
    for fam, vers in groups.items():
        vs = sorted(vers, reverse=True)
        cur = fams_cur.get(fam) if fams_cur.get(fam) in vers else vs[0]
        i = vs.index(cur)
        allowed[fam] = set(vs[i:i + 1 + max(0, kp)])
    for mid in ids:
        fam, ver, eff = CM.parse_model(seat, mid)
        if eff == "alias" or not ver or ver in allowed.get(fam, ()):
            keep.append(mid)
        else:
            drop.append(mid)
    return keep, drop


def _ids_from_catalog(catalog, seat):
    ag = (catalog or {}).get("agents") or {}
    src = {"claude": "claude", "codex": "codex", "gemini": "agy"}.get(seat)
    ids = []
    for mm in ((ag.get(src) or {}).get("models") or []) if src else []:
        if not isinstance(mm, dict) or not mm.get("id"):
            continue
        if seat == "gemini":
            if not re.match(r"^gemini", mm["id"], re.I):
                continue
            if mm.get("join") and mm.get("efforts"):
                ids += [f"{mm['id']}-{e}" for e in mm["efforts"]]
                continue
        ids.append(mm["id"])
    return ids


def pruned_catalog(catalog, src=None):
    """목록 dict → 계열마다 현행 + 직전만 남긴 새 dict(원본은 고치지 않음) + 좌석별 (남김, 뺌). 목록이 없으면 내장 표로."""
    out = json.loads(json.dumps(catalog or {"agents": {}}))
    ag = out.setdefault("agents", {})
    table = {}
    for seat, key in (("claude", "claude"), ("codex", "codex"), ("gemini", "agy")):
        ids = _ids_from_catalog(catalog, seat) or list(BUILTIN[seat])
        keep, drop = prune(seat, ids, src)
        table[seat] = dict(kept=keep, dropped=drop, from_list=bool(_ids_from_catalog(catalog, seat)))
        ms = (ag.get(key) or {}).get("models") or []
        if not ms:
            ag[key] = dict((ag.get(key) or {}), models=[{"id": i} for i in keep])
            continue
        kept = set(keep)
        new = []
        for mm in ms:
            if not isinstance(mm, dict) or not mm.get("id"):
                continue
            if seat == "gemini" and mm.get("join") and mm.get("efforts"):
                effs = [e for e in mm["efforts"] if f"{mm['id']}-{e}" in kept]
                if effs:
                    new.append(dict(mm, efforts=effs))
                continue
            if mm["id"] in kept or (seat == "gemini" and not re.match(r"^gemini", mm["id"], re.I)):
                new.append(mm)
        ag[key] = dict(ag[key], models=new)
    table["pplx"] = dict(kept=list(BUILTIN["pplx"]), dropped=[], from_list=False)
    return out, table


def views(catalog=None, vault="", agy_default="", codex_default=""):
    """화면 view — 정리한 목록으로 옛 함수 council_modes.model_views 를 부른다(+ 출처 1줄 · 정리 표)."""
    src = source(vault)
    pc, table = pruned_catalog(catalog, src)
    v = _cm().model_views(pc, agy_default=agy_default, codex_default=codex_default)
    return v, src, table


# ---------------------------------------------------------------- ③ 한도 대체 · ④ Gemini 기본 고정
def agy_available(catalog):
    """지금 agy 목록의 gemini id(노력 붙인 꼴) — 목록이 없으면 None(= 거르지 않음)."""
    ids = _ids_from_catalog(catalog, "gemini")
    return set(ids) if ids else None


def agy_fallback(vault="", catalog=None, tried=""):
    """한도 대체 후보 — 출처의 agy 현행 · 직전(지금 목록에 없는 판은 거름 · 방금 시도한 판 제외). → (후보 튜플, 거른 판 목록)."""
    s = source(vault)
    cand = [x for x in (s["families"].get("agy"), s["prev"].get("agy")) if x]
    avail = agy_available(catalog)
    out, gone = [], []
    for x in dict.fromkeys(cand):
        if x == tried:
            continue
        if avail is not None and x not in avail:
            gone.append(x)
            continue
        out.append(x)
    return tuple(out), gone


def gemini_pin(vault="", catalog=None, agy_default_name="", job=None):
    """모델 칸이 빈 Gemini 좌석 — agy 기본(settings.json)이 지금 목록에 없으면 출처 현행을 명시. → (모델 | "", 메모)."""
    ov = ((job or {}).get("features") or {})
    if "gemini_pin" in ov:
        on = _truthy(ov["gemini_pin"])
    else:
        en = conf().get("gemini_pin")
        on = _truthy(en.get((job or {}).get("kind") or "", en.get("default", False))) if isinstance(en, dict) else _truthy(en)
    if not on:
        return "", ""
    avail = agy_available(catalog)
    if avail is None:
        return "", ""
    did = _cm()._agy_name_to_id(agy_default_name) if agy_default_name else ""
    if did and did in avail:
        return "", ""
    cur = source(vault)["families"].get("agy") or ""
    if not cur or cur not in avail:
        return "", ""
    return cur, f"agy 기본 {agy_default_name or '(settings.json 없음)'} 은 지금 agy 목록에 없음 → 출처 현행 {cur} 명시"


def change_table(catalog, vault=""):
    """보고용 — 좌석 · 뺀 판 · 남긴 판 · 출처."""
    src = source(vault)
    _, table = pruned_catalog(catalog, src)
    return [dict(seat=k, kept=v["kept"], dropped=v["dropped"], list_src=("비서 model_catalog.json" if v["from_list"] else "앱 내장 표"),
                 cur_src=src["line"]) for k, v in table.items()]
