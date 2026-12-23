# -*- coding: utf-8 -*-
"""회차 5T(2026-12-24) — 법령 인용을 법제처 연혁으로 대조(표준 라이브러리만 · 언어모델 0).

법제처 DRF 실측(2026-12-24)에서 정한 것:
  · 판의 열쇠는 (법령일련번호 MST, 시행일자) 둘이다 — 한 MST 가 시행일을 여러 개 가질 수 있고 본문이 서로 다르다.
    MST 만 주는 target=law 본문은 시행 중인 문언과 다를 수 있다(상법 현행 11개 조가 달랐다) → target=eflaw + efYd 로 받는다.
  · 연혁 목록은 lawSearch target=eflaw&LID=<법령ID>. 개명 전 이름(섭외사법 → 국제사법)도 같은 법령ID 로 함께 나온다.
  · 조문 하나는 lawService target=eflawjosub(약 1~4KB) — 없는 조는 오류 없이 「조문」 묶음이 빠진 채 온다. 삭제된 조는 조문내용이 「제n조 삭제 <날짜>」.
  · 조문별 이력 lsJoHstInf 에는 없어진 사실이 안 나올 수 있다(상법 제789조의2) → 마지막 이력 뒤 언제까지 있었는지는 판을 열어 확인한다.
  · 같은 날 공포된 법률이 둘이면 먼저 시행된 판에 나중 시행분 문언이 앞당겨 실린 예가 있다(상법 2008-01-01 판 제811조) → 표시하고 부칙 확인을 권한다.
판정은 「그 판에 그 조문이 있다」까지다. 경과규정 때문에 어느 판을 적용하는지는 사람이 부칙으로 정한다.
"""
import re
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

DRF = "https://www.law.go.kr/DRF"
_LOCK = threading.Lock()

_D = r"((?:19|20)\d{2})\s*(?:\.|년|-)\s*(\d{1,2})\s*(?:\.|월|-)\s*(\d{1,2})\s*(?:\.|일)?"
_KIND = r"(?:법률|대통령령|총리령|[가-힣]{0,12}부령|[가-힣]{0,12}규칙)"
_NO = r"(?:\s*자)?\s*(?:" + _KIND + r")?\s*(?:제\s*(\d+)\s*호)?"
_BEFORE = re.compile(_D + _NO + r"\s*(?:[가-힣 ]{0,25}?(?:로|에\s*(?:의하여|의해|따라)))?\s*(?:일부|전부|전문|타법)?\s*(?:개정|폐지)(?:되기)?\s*(?:이전|전)")
_BEFORE_EF = re.compile(_D + _NO + r"\s*시행(?:되기)?\s*(?:이전|전)")
_BY = re.compile(_D + _NO + r"\s*(?:[가-힣 ]{0,25}?(?:로|에\s*(?:의하여|의해|따라)))?\s*(?:일부|전부|전문|타법)?\s*(?:개정|제정|공포)(?!\s*(?:되기\s*)?(?:이전|전))")
_ASOF = re.compile(r"시행\s*" + _D + r"|" + _D + _NO + r"\s*(?:당시|현재|시행)")
_PRE_ASOF = re.compile(_D + r"[^\n]{0,14}(?:당시|시행)[^\n.]{0,12}$")
_OLD = re.compile(r"(?:^|[\s(「『\"'“‘,.·:|])구\s*$")
# 조문 앞에 끼는 판 표시 — 「구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것) 제811조」 의 괄호
VER_PAREN = r"(?:\s*[(\[](?=[^()\[\]\n]*(?:개정|시행|공포|폐지|당시|이하))[^()\[\]\n]{2,160}[)\]])?"


class Limit(Exception):
    """질의 하나의 연혁 조회 상한."""


def ymd(a, b, c):
    return f"{int(a):04d}{int(b):02d}{int(c):02d}"


def show(d):
    d = str(d or "")
    return f"{d[:4]}. {int(d[4:6])}. {int(d[6:8])}." if re.fullmatch(r"\d{8}", d) else d


def norm(s):
    return re.sub(r"[\s·ㆍ「」]+", "", s or "")


# ---------------------------------------------------------------- 판 표시 읽기
def _parse(s):
    """괄호 안 글 → dict(kind before·before_ef·by·asof, d, no) 또는 None."""
    for kind, rx in (("before", _BEFORE), ("before_ef", _BEFORE_EF), ("by", _BY)):
        m = rx.search(s or "")
        if m:
            return dict(kind=kind, d=ymd(*m.group(1, 2, 3)), no=(m.group(4) or "").lstrip("0"))
    m = _ASOF.search(s or "")
    if m:
        g = m.group(1, 2, 3) if m.group(1) else m.group(4, 5, 6)
        return dict(kind="asof", d=ymd(*g), no="")
    return None


def marker(text, start, end, law):
    """조문 인용(text[start:end])이 가리키는 판 → dict(kind, d, no) · 「구」만 있으면 dict(kind='old') · 표시 없음 = None.
       같은 글 앞쪽에서 「구 상법(… 개정되기 전의 것, 이하 같다)」로 정한 판은 뒤의 「구 상법 제n조」에도 쓴다."""
    text = text or ""
    frag, pre = text[start:end], text[max(0, start - 60):start]
    p = re.search(r"[(\[]([^()\[\]\n]{2,160})[)\]]", frag)
    v = _parse(p.group(1)) if p else None
    if v:
        return v
    old = bool(_OLD.search(pre)) or bool(re.match(r"「?\s*구\s", frag))
    if old:
        name = r"\s*".join(re.escape(c) for c in norm(re.sub(r"^\s*구\s+", "", law or "")))
        defs = [_parse(m.group(1)) for m in re.finditer(r"구\s*「?\s*" + name + r"\s*」?\s*[(\[]([^()\[\]\n]{2,200})[)\]]", text)]
        defs = {(d["kind"], d["d"], d["no"]): d for d in defs if d}
        if len(defs) == 1:
            return next(iter(defs.values()))
        return dict(kind="old", d="", no="")
    m = _PRE_ASOF.search(pre)
    return dict(kind="asof", d=ymd(*m.group(1, 2, 3)), no="") if m else None


def ver_label(v):
    if not v:
        return ""
    return {"before": f"{show(v['d'])} 개정 전", "before_ef": f"{show(v['d'])} 시행 전", "by": f"{show(v['d'])} 개정",
            "asof": f"{show(v['d'])} 당시"}.get(v["kind"], "구법")


_EVENT = re.compile(_D + r"(?:\s*경)?[^\n.]{0,40}?(사고|충돌|침몰|좌초|화재|발생|범행|행위|처분|부과|통지|체결|계약|선적|인도|양륙|발행|취득|위반|해고|사망|판정|송금|매수|매도)")


def event_dates(text, cap=2):
    """질문·서안에서 사건 날짜(사고·처분·계약 …) → 이른 것과 늦은 것(최대 cap). 판결 선고일·법 개정일 문장은 뺀다."""
    ds = set()
    for m in _EVENT.finditer(text or ""):
        near = text[m.start():m.end() + 12]
        if re.search(r"선고|개정|공포|법률\s*제|시행", near):
            continue
        ds.add(ymd(*m.group(1, 2, 3)))
    ds = sorted(ds)
    return ds if len(ds) <= cap else [ds[0], ds[-1]][:cap]


# ---------------------------------------------------------------- 법제처 조회(같은 질의 안 캐시)
def _get(path, q, oc, cache, timeout, limit):
    key = "#" + path + "?" + urllib.parse.urlencode(sorted(q.items()))
    if key in cache:
        return cache[key]
    with _LOCK:
        n = cache.get("#calls", 0)
        if n >= limit:
            raise Limit("연혁 조회 상한")
        cache["#calls"] = n + 1
    with urllib.request.urlopen(f"{DRF}/{path}?" + urllib.parse.urlencode(dict(q, OC=oc, type="XML")), timeout=timeout) as r:
        root = ET.fromstring(r.read())
    cache[key] = root
    return root


def _rows(root):
    out = []
    for e in root.iter("law"):
        t = lambda k: (e.findtext(k) or "").strip()             # noqa: E731
        out.append(dict(mst=t("법령일련번호"), ef=t("시행일자"), pub=t("공포일자"), no=t("공포번호").lstrip("0"), kind=t("제개정구분명"),
                        name=t("법령명한글"), code=t("현행연혁코드"), lid=t("법령ID")))
    return out


class History:
    """법령ID 하나의 연혁. cache 는 질의 하나가 끝나면 버려진다."""

    def __init__(self, lid, oc, cache, timeout=25, limit=120):
        self.lid, self.oc, self.cache, self.timeout, self.limit = lid, oc, cache, timeout, limit

    def get(self, path, **q):
        return _get(path, q, self.oc, self.cache, self.timeout, self.limit)

    def versions(self):
        """시행일 → 공포일 순(이른 것부터)."""
        k = f"#ver:{self.lid}"
        if k not in self.cache:
            rows, page = [], 1
            while page <= 10:
                root = self.get("lawSearch.do", target="eflaw", LID=self.lid, display="100", page=str(page))
                got = _rows(root)
                rows += [r for r in got if r["lid"].lstrip("0") == str(self.lid).lstrip("0") and r["mst"] and re.fullmatch(r"\d{8}", r["ef"])]
                total = int(root.findtext("totalCnt") or 0)
                if not got or page * 100 >= total:
                    break
                page += 1
            if not rows:
                raise ValueError("연혁 목록 없음")
            self.cache[k] = sorted(rows, key=lambda r: (r["ef"], r["pub"], int(r["no"] or 0)))
        return self.cache[k]

    def article(self, v, art, br=None):
        """그 판의 조문 → dict(title, text) · 없거나 「삭제」면 None."""
        root = self.get("lawService.do", target="eflawjosub", MST=v["mst"], efYd=v["ef"], JO=f"{int(art):04d}{int(br or 0):02d}")
        if root.tag != "법령":
            raise ValueError("조문 응답 아님")
        for u in root.iter("조문단위"):
            if (u.findtext("조문여부") or "조문").strip() != "조문":
                continue
            text = unit_text(u)
            return None if is_deleted(text) else dict(title=(u.findtext("조문제목") or "").strip(), text=text)
        return None

    def pick(self, ver):
        """판 표시 → (판, 덧붙임). 판을 못 정하면 (None, 까닭)."""
        vs = self.versions()
        k, d, no = ver["kind"], ver["d"], ver.get("no") or ""
        if k in ("before", "by"):
            hit = [v for v in vs if v["pub"] == d and (not no or v["no"] == no)]
            if not hit:
                near = sorted({v["pub"] for v in vs if v["pub"][:4] == d[:4]})
                same = [v for v in vs if no and v["no"] == no]
                why = (f"제{no}호의 공포일은 {show(same[0]['pub'])}" if same else
                       "그해 공포일은 " + ", ".join(show(x) for x in near) if near else "그해 공포된 개정 없음")
                return None, f"{show(d)}{' 제' + no + '호' if no else ''} 공포 개정이 법제처 연혁에 없음({why})"
            if k == "by":
                return hit[0], ""
            prev = [v for v in vs if v["pub"] < d and v["ef"] < max(h["ef"] for h in hit)]
            return (prev[-1], "") if prev else (None, "그 개정 앞의 판이 연혁에 없음")
        prev = [v for v in vs if (v["ef"] < d if k == "before_ef" else v["ef"] <= d)]
        if not prev:
            return None, f"{show(d)}에 시행 중인 판이 연혁에 없음"
        return prev[-1], ""

    def ahead(self, v, d):
        """판 v 가 시행 중이던 날 d 에, 같은 날 공포됐지만 아직 시행 전이던 다른 법률 — 그 문언이 v 에 앞당겨 실렸을 수 있다.
           먼저 공포된 것은 보지 않는다: 나중에 시행된 그 판에는 v 의 문언도 들어 있어 거짓 경고가 된다(상법 2026-03-06 판 제341조의3 · 12-24 실물)."""
        xs = [x for x in self.versions() if x["mst"] != v["mst"] and x["pub"] == v["pub"] and x["ef"] > d]
        return min(xs, key=lambda x: (x["ef"], x["pub"])) if xs else None

    def at(self, ver, art, br=None):
        """날짜로 고른 판의 조문 → (판, 조문|None, 다른 문언|None, 까닭). 다른 문언 = dict(v, a, x): 시행 전 개정 x 의 문언이 앞당겨 실린 것으로 보일 때
           그 개정 앞의 판 v 와 조문 a. 어느 쪽이 시행됐는지는 부칙으로만 정해진다(상법 2008-01-01 판 · 부칙 원문으로 확인 12-24)."""
        v, why = self.pick(ver)
        if not v:
            return None, None, None, why
        a = self.article(v, art, br)
        if ver["kind"] not in ("asof", "before_ef"):
            return v, a, None, ""
        x = self.ahead(v, ver["d"])
        prev = [p for p in self.versions() if x and p["pub"] < x["pub"] and p["ef"] < v["ef"]]
        if not prev:
            return v, a, None, ""
        old, new = self.article(prev[-1], art, br), self.article(x, art, br)
        eq = lambda m, n: (m is None and n is None) or bool(m and n and same_text(m["text"], n["text"]))      # noqa: E731
        return v, a, (dict(v=prev[-1], a=old, x=x) if eq(a, new) and not eq(a, old) else None), ""

    def last_seen(self, art, br=None, differs_from=None):
        """현행에 없는(또는 현행과 다른 — differs_from=현행 글) 조문이 마지막으로 있던 판 → (판, 조문, 다음 판|None) · 이력 자체가 없으면 None."""
        root = self.get("lawService.do", target="lsJoHstInf", ID=self.lid, JO=f"{int(art):04d}{int(br or 0):02d}")
        hist = []
        for e in root.iter("법령정보"):
            hist.append(((e.findtext("법령일련번호") or "").strip(), (e.findtext("시행일자") or "").strip()))
        vs = self.versions()
        idx = {(v["mst"], v["ef"]): i for i, v in enumerate(vs)}
        by_mst = {}
        for i, v in enumerate(vs):
            by_mst.setdefault(v["mst"], i)
        at = sorted({idx.get(h, by_mst.get(h[0])) for h in hist} - {None})
        for n in range(len(at) - 1, -1, -1):
            lo = at[n]
            a = self.article(vs[lo], art, br)
            if not a or (differs_from is not None and same_text(a["text"], differs_from)):
                continue
            hi = at[n + 1] if n + 1 < len(at) else len(vs)       # [lo, hi) 안에서 있다가 없어진 자리
            a2, b2 = lo, hi
            while b2 - a2 > 1:
                mid = (a2 + b2) // 2
                x = self.article(vs[mid], art, br)
                if x and (differs_from is None or not same_text(x["text"], differs_from)):
                    a2, a = mid, x
                else:
                    b2 = mid
            return vs[a2], a, (vs[b2] if b2 < len(vs) else None)
        return None


def unit_text(u):
    parts = [(u.findtext("조문내용") or "").strip()]
    for h in u.iter("항"):
        parts.append((h.findtext("항내용") or "").strip())
        for ho in h.iter("호"):
            parts.append((ho.findtext("호내용") or "").strip())
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


def is_deleted(text):
    return bool(re.match(r"\s*제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:\([^)]*\)\s*)?삭제\b", text or ""))


def same_text(a, b):
    f = lambda s: re.sub(r"<[^>]*>|\[[^\]]*\]|[\s·ㆍ]+", "", s or "")     # noqa: E731
    return f(a) == f(b)


def find_old_name(names, oc, cache, timeout=25, limit=120):
    """현행 법령에 없는 이름 — 연혁에서 정확 일치(폐지·개명) → dict(name, lid) 또는 None."""
    for nm in names:
        root = _get("lawSearch.do", dict(target="eflaw", query=nm, display="100"), oc, cache, timeout, limit)
        for r in _rows(root):
            if norm(r["name"]) == norm(nm) and r["lid"]:
                return dict(name=r["name"], lid=r["lid"])
    return None


# ---------------------------------------------------------------- 공포일·시행일 주장
_NOTLAW = re.compile(r"(?:방|위|불|입|사|헌|문|용|기|적|합|탈|편|준|해|공|국)법$")
_CLAIM = re.compile(_D + _NO + r"\s*(?:로|으로|에)?\s*(?:일부|전부|전문|타법)?\s*(공포|시행|개정|제정)(?!\s*(?:되기\s*)?(?:이전|전))")


def date_claims(text, words_re):
    """「중재법은 2016. 5. 29. 공포되어 2016. 11. 30. 시행」 → [dict(names[긴 것부터], d, no, what, text)]. 한 문장에 법령이 하나일 때만."""
    out, seen = [], set()
    for s in re.split(r"\n+|(?<=[다요음함]\.)\s+", text or ""):
        cl = list(_CLAIM.finditer(s))
        if not cl:
            continue
        names = {}
        for m in re.finditer(r"「([^」]{2,40})」|([가-힣]{0,25}(?:법률|법|시행령|시행규칙))(?=은|는|이|의|을|를|에|도|과|와|및|\s|[,.·(\[]|$)", s):
            nm = (m.group(1) or m.group(2)).strip()
            if not re.search(r"(법|법률|령|규칙)$", nm) or (m.group(2) and _NOTLAW.search(nm) and len(nm) <= 3) or nm in ("법", "이 법", "같은 법", "동법"):
                continue
            c = [nm]
            if m.group(2):
                if re.match(r"\s*제\s*\d+\s*호", s[m.end():]):       # 「법률 제14176호」
                    continue
                w = words_re.search(s[max(0, m.start() - 120):m.start()])
                ws = w.group(1).split() if w else []
                c = [x for x in [" ".join(ws[i:]) + " " + nm for i in range(len(ws))] if " 구 " not in " " + x] + ([nm] if nm != "법률" else [])
            if c:
                names[norm(nm) if nm != "법률" else norm(c[0])] = c
        if len(names) != 1:
            continue
        c = next(iter(names.values()))
        for m in cl:
            it = dict(names=c, d=ymd(*m.group(1, 2, 3)), no=(m.group(4) or "").lstrip("0"), what=m.group(5))
            k = (norm(c[-1]), it["d"], it["no"], it["what"])
            if k not in seen:
                seen.add(k)
                out.append(it)
    return out


def check_date(h, it):
    """→ (PASS·FAIL·None, 메모)."""
    vs = h.versions()
    d, no, what = it["d"], it["no"], it["what"]
    lab = f"{show(d)}{' 제' + no + '호' if no else ''} {what}"
    if d < min(v["pub"] for v in vs):
        return None, f"{lab} — 법제처 연혁의 첫 판보다 앞"
    if what == "시행":
        if any(v["ef"] == d and (not no or v["no"] == no) for v in vs):
            return "PASS", f"{lab} — 법제처 연혁과 같음"
        near = sorted({v["ef"] for v in vs if v["ef"][:4] == d[:4]})
        return None, f"{lab} — 연혁의 시행일에 없음" + (f"(그해 시행일 {', '.join(show(x) for x in near)})" if near else "") + " · 조문별 시행일은 부칙 확인"
    if any(v["pub"] == d and (not no or v["no"] == no) for v in vs):
        return "PASS", f"{lab} — 법제처 연혁과 같음"
    if not no and what in ("개정", "제정") and any(v["ef"] == d for v in vs):
        return "PASS", f"{lab} — 그 날은 시행일(법제처 연혁)"
    same = [v for v in vs if no and v["no"] == no]
    near = sorted({v["pub"] for v in vs if v["pub"][:4] == d[:4]})
    return "FAIL", f"{lab} — 법제처 연혁에 없음" + (f"(제{no}호 공포일은 {show(same[0]['pub'])})" if same else
                                                f"(그해 공포일 {', '.join(show(x) for x in near)})" if near else "(그해 공포된 개정 없음)")
