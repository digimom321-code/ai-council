# -*- coding: utf-8 -*-
"""회차 5P STEP 3 — 서기·종합의 날짜 간격 셈 오류 처방(5O 우려 3 · 재현: 5O L1 서기 「거절 약 3개월 뒤 … 카페로 임대」 — 2023. 12. 1. → 2024. 6. = 약 6개월).

① 날짜 뽑기 — 서안·질문 글에서 「2023. 12. 1.」·「2023.12.1」·「2023년 12월 1일」·「2024. 6.」·「2021. 4.~6.」(같은 해 범위) 꼴을 기계로 뽑는다.
② 날짜 표 — 날짜 순 · 사건(서안 문장 앞뒤 발췌) · 앞 날짜와 간격(코드 계산). 서기·종합 지시문에 붙이고 「간격은 이 표 값만 쓴다」 1줄.
③ 결과 검사 — 본문의 「n개월·n일·n년 (뒤·후·만에·전·사이·동안·지나)」 표현이 표의 어느 두 날짜 사이 간격과도 맞지 않고, 서안이 같은 말로 적은 기간도
   아니면 머리 경고 1줄. 경고는 표시일 뿐 본문을 고치지 않는다.
간격 셈 규칙(고정 · 회귀가 잡는다):
  · 둘 다 날짜까지 있으면 날수 = 달력 날수(윤년 반영) · 개월 = 달력 개월(뒤 날짜의 일이 앞 날짜의 일보다 작으면 1 뺀다) + 나머지 일
  · 한쪽이라도 월까지만 있으면 개월 = (연 차 × 12 + 월 차) — 표에는 「약 n개월」(검사도 그 값만 맞음으로 본다)
  · 「약 n개월」 반올림 = 날수 ÷ 30.4375 을 사사오입(0.5 는 올림)
  · 연 = 개월 ÷ 12 의 몫(나머지 개월은 「n년 m개월」로)
값 칸: protocol r5p.date_table.enabled(종류별 · 기본 = 측정으로) · min_dates(다른 종류 · 날짜 2개 이상일 때만) · 호출자 features.date_table 이 이긴다.
★kind 없는 호출은 켜지 않는다(바이트 같음).
"""
import datetime
import json
import re

R5P_DATE_DEFAULT = {
    "enabled": {"legal": True, "decision": False, "default": False},
    "min_dates": 2,
    "max_rows": 30,
    "check": True,
    "why": "3-3 측정(5O L1·L2 서기 재정리 켬/끔) — Legal 만 측정 · Decision·그 밖 종류는 측정 전이라 끔",
}

_Y = r"((?:19|20)\d{2})"
DATE_RE = re.compile(
    _Y + r"\s*(?:\.\s*|년\s*)(1[0-2]|0?[1-9])\s*(?:\.|월)(?:\s*(3[01]|[12]\d|0?[1-9])\s*(?:\.|일))?"
    r"(?:\s*[~～∼\-]\s*(1[0-2]|0?[1-9])\s*(?:\.|월))?")
GAP_RE = re.compile(r"(약\s*)?(\d{1,3})\s*(개월|일|년)\s*(?:간|가량|정도|여)?\s*(뒤|후|만에|만|전|사이|동안|지나|경과|이내|째)?")
_STAT_BEFORE = re.compile(r"(법|조|기간|시효|이내|이상|이하|초과|미만|최소|최대|매|기\s*$|종료|만료|해지|해제)")   # 기간 이름 · 표에 없는 기준일(종료·만료 — 서안이 날짜를 안 준 날)에서 센 간격은 검사 밖


def _truthy(v):
    return str(v).strip().lower() in ("1", "true", "on", "yes", "켬", "y")


def conf():
    out = json.loads(json.dumps(R5P_DATE_DEFAULT))
    try:
        import council_modes as CM
        blk = ((CM.load_protocol().get("r5p") or {}).get("date_table"))
    except Exception:
        blk = None
    if isinstance(blk, dict):
        for k, v in blk.items():
            out[k] = dict(out[k], **v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# ---------------------------------------------------------------- ① 뽑기
def extract(text):
    """→ [dict(y, m, d|None, raw, pos, ctx)] — 나온 차례 · 같은 날짜(y,m,d)는 처음 것만."""
    out, seen = [], set()
    t = text or ""
    for mt in DATE_RE.finditer(t):
        y, m = int(mt.group(1)), int(mt.group(2))
        d = int(mt.group(3)) if mt.group(3) else None
        if d is not None:
            try:
                datetime.date(y, m, d)
            except ValueError:
                d = None
        items = [(y, m, d)]
        if mt.group(4) and not mt.group(3):           # 「2021. 4.~6.」 — 같은 해 범위의 끝 달
            m2 = int(mt.group(4))
            if m2 > m:
                items.append((y, m2, None))
        a, b = mt.start(), mt.end()
        s0 = max(t.rfind(".", 0, max(0, a - 1)), t.rfind("\n", 0, a), a - 60)
        ctx = re.sub(r"\s+", " ", t[max(0, s0 + 1):min(len(t), b + 50)]).strip()
        for it in items:
            if it in seen:
                continue
            seen.add(it)
            out.append(dict(y=it[0], m=it[1], d=it[2], raw=mt.group(0).strip(), pos=a, ctx=ctx[:110]))
    return out


def fmt(x):
    return f"{x['y']}. {x['m']}. {x['d']}." if x.get("d") else f"{x['y']}. {x['m']}."


# ---------------------------------------------------------------- 간격 셈
def gap(a, b):
    """a → b(앞 → 뒤) → dict(days|None, months, rem_days|None, approx(bool), about_months)."""
    months = (b["y"] - a["y"]) * 12 + (b["m"] - a["m"])
    if a.get("d") and b.get("d"):
        da, db = datetime.date(a["y"], a["m"], a["d"]), datetime.date(b["y"], b["m"], b["d"])
        days = (db - da).days
        mo = months - (1 if b["d"] < a["d"] else 0)
        # 나머지 일 = a 에서 mo 개월 더한 날부터 b 까지
        yy, mm = a["y"] + (a["m"] - 1 + mo) // 12, (a["m"] - 1 + mo) % 12 + 1
        dd = min(a["d"], _mdays(yy, mm))
        rem = (db - datetime.date(yy, mm, dd)).days
        about = int(days / 30.4375 + 0.5) if days >= 0 else -int(-days / 30.4375 + 0.5)
        return dict(days=days, months=mo, rem_days=rem, approx=False, about_months=about)
    return dict(days=None, months=months, rem_days=None, approx=True, about_months=months)


def _mdays(y, m):
    nxt = datetime.date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - datetime.timedelta(days=1)).day


def gap_text(g):
    mo = g["months"]
    if mo < 0:
        return "(앞 날짜보다 이름)"
    ym = (f"{mo // 12}년 {mo % 12}개월" if mo % 12 else f"{mo // 12}년") if mo >= 12 else f"{mo}개월"
    if g["approx"]:
        return f"약 {ym}"
    if mo == 0:
        return f"{g['days']}일"
    return f"{ym}" + (f" {g['rem_days']}일" if g["rem_days"] else "") + f"({g['days']:,}일 · 약 {g['about_months']}개월)"


def _key(x):
    return (x["y"], x["m"], x["d"] or 0)


def table(text, max_rows=30):
    """→ (rows[dict(date, ctx, gap)], md) — 날짜 순 · 2개 미만이면 ([], "")."""
    ds = sorted(extract(text), key=_key)[:max_rows]
    if len(ds) < 2:
        return [], ""
    rows, prev = [], None
    for x in ds:
        rows.append(dict(date=fmt(x), ctx=x["ctx"], gap=(gap_text(gap(prev, x)) if prev else "—")))
        prev = x
    md = ("[날짜 표 — 서안의 날짜를 기계로 뽑아 간격을 코드가 셈한 것]\n| 날짜 | 사건(서안 발췌) | 앞 날짜와 간격 |\n|---|---|---|\n"
          + "\n".join(f"| {r['date']} | {r['ctx'].replace('|', '·')} | {r['gap']} |" for r in rows)
          + "\n★날짜 사이 간격(○개월·○일·○년)은 이 표의 값만 쓴다 — 표에 없는 두 날짜의 간격이 필요하면 표의 날짜로 셈하고, "
            "표에 없는 날짜(예: 계약 종료일)를 기준으로 셈했으면 그 기준일을 함께 적는다. 어림하지 않는다.\n")
    return rows, md


# ---------------------------------------------------------------- 켬 판단 · 지시문 블록
def on(job):
    """이 질의에 날짜 표를 붙이나 — ①호출자 features.date_table ②종류별 값 칸 ③다른 종류는 날짜 min_dates 개 이상 + 기본값. kind 없음 = 끔."""
    job = job or {}
    ov = job.get("features") or {}
    if "date_table" in ov:
        return _truthy(ov["date_table"])
    kind = str(job.get("kind_used") or job.get("kind") or ((job.get("_legal") and "legal") or ""))
    if not kind:
        return False
    c = conf()
    en = c.get("enabled")
    if isinstance(en, dict):
        if kind in en:
            return _truthy(en[kind])
        if not _truthy(en.get("default", False)):
            return False
        return len(extract(_source(job))) >= int(c.get("min_dates", 2))
    return _truthy(en)


def _source(job):
    return str((job or {}).get("question") or "")


def block(job, text=None):
    """지시문에 붙일 블록(끄거나 날짜 2개 미만이면 빈 글 — 바이트 같음)."""
    if not on(job):
        return ""
    _, md = table(text if text is not None else _source(job), int(conf().get("max_rows", 30)))
    if md:
        job.setdefault("r5p", {})["date_table"] = dict(n=md.count("\n| ") , applied=True)
    return ("\n" + md + "\n") if md else ""


# ---------------------------------------------------------------- ③ 결과 검사
def _allowed(ds):
    mon, day, yr = set(), set(), set()
    for i, a in enumerate(ds):
        for b in ds[i + 1:]:
            x, y = (a, b) if _key(a) <= _key(b) else (b, a)
            g = gap(x, y)
            m = g["months"]
            if g["approx"]:
                mon |= {m}                            # 월까지만 아는 짝 = 달 차 그대로(±1 을 주면 「2021. 4.~6.」 같은 짧은 짝이 틀린 3개월을 통과시킨다 — 5O L1 실측)
            else:
                mon |= {m, m + (1 if g["rem_days"] else 0), g["about_months"]}
                day |= {g["days"] - 1, g["days"], g["days"] + 1}
            yr |= {m // 12, (m + 11) // 12}
    return mon, day, yr


def _dir(w):
    w = w or ""
    return "전" if w == "전" else "후" if w in ("뒤", "후", "만에", "만", "지나", "경과", "째") else "간" if w in ("사이", "동안") else ""


def issues(body, source):
    """본문 간격 표현 중 표와 어긋나는 것 → [dict(text, n, unit, why)] · 날짜 2개 미만이면 []."""
    ds = extract(source)
    if len(ds) < 2:
        return []
    mon, day, yr = _allowed(ds)
    stated = set()
    for mt in GAP_RE.finditer(source or ""):
        stated.add((int(mt.group(2)), mt.group(3), _dir(mt.group(4))))
    out = []
    for mt in GAP_RE.finditer(body or ""):
        n, unit, w = int(mt.group(2)), mt.group(3), mt.group(4)
        if not w:                                     # 「3개월 뒤」처럼 사건 사이 간격을 말할 때만 본다(「5년 임대차」 같은 기간 이름은 뺌)
            continue
        pre = (body or "")[max(0, mt.start() - 12):mt.start()]
        if _STAT_BEFORE.search(pre):
            continue
        if (n, unit, _dir(w)) in stated:
            continue
        ok = (n in mon) if unit == "개월" else (n in day or not day) if unit == "일" else (n in yr)
        if ok:
            continue
        s0 = max((body or "").rfind("\n", 0, mt.start()), mt.start() - 70)
        out.append(dict(text=re.sub(r"\s+", " ", (body or "")[s0 + 1:mt.end() + 30]).strip()[:140], n=n, unit=unit,
                        why=f"표의 어느 두 날짜 사이도 {n}{unit}가 아님"))
    return out


def check(job, body):
    """결과 검사 → job['r5p']['date_check'] = {n, items, line} (켜졌고 날짜 2개 이상일 때만 · 어긋남 0 이면 line 빈 값)."""
    if not on(job) or not _truthy(conf().get("check", True)):
        return None
    src = _source(job)
    if len(extract(src)) < 2:
        return None
    its = issues(body, src)
    line = (f"⚠ 날짜 간격 {len(its)}곳이 날짜 표와 다름 — " + " · ".join(f"「{x['text'][:50]}」" for x in its[:3])
            + " (서안 날짜로 다시 셈할 것)") if its else ""
    r = dict(n=len(its), items=its[:10], line=line)
    job.setdefault("r5p", {})["date_check"] = r
    return r
