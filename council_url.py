# -*- coding: utf-8 -*-
"""회차 5T(2026-12-24) — 인용 주소 다루기(표준 라이브러리만 · 언어모델 0).

① 뽑기 extract — 마크다운 「[주소](주소)」 를 두 주소로 · 짝이 맞는 괄호가 든 주소(…/판례/(2018다248909) · …/Foo_(bar))는 끝까지 ·
   뒤에 붙은 문장부호와 한국어 조사(「…/a.pdf에서」)는 뗀다.
② 보내기 꼴 to_uri — 한글 주소를 퍼센트 인코딩(그대로 보내면 urllib 가 UnicodeEncodeError) · 이미 인코딩된 것은 그대로.
③ 법제처 주소 law_article — 「/법령/민법/제162조」 → (민법, 162, None). 이 화면은 없는 조문도 200 으로 열리므로 조문은 DRF 로 대조해야 한다(12-24 실측).
④ 없는 자료 화면 not_found_page — 법제처는 없는 법령·판례도 200 으로 답한다. 짧은 안내 화면의 문구로 가린다.
⑤ 글·값 page_text · match_values — 연 쪽에 주장의 날짜·수치·권호가 실제로 있는지.
"""
import html
import io
import re
import urllib.parse

_START = re.compile(r"https?://", re.I)
_STOP = set("|<>\"「」『』【】〈〉《》“”‘’`[]{}\\^")
_PAIR = {")": "(", "）": "（"}
_TAIL = ".,;:!?…·*_~'、。，"
_JOSA = ("에서는", "에서도", "으로는", "에서", "에는", "으로", "까지", "부터", "이며", "이고", "이다", "에게", "처럼", "보다",
         "에", "의", "을", "를", "은", "는", "이", "가", "와", "과", "로", "도")


def _trim(u):
    while True:
        v = u.rstrip(_TAIL)
        for c, o in _PAIR.items():
            while v.endswith(c) and v.count(c) > v.count(o):
                v = v[:-1]
        for j in _JOSA:                               # ASCII 바로 뒤에 붙은 조사만 — 「/법령/민법」 같은 한글 경로는 건드리지 않는다
            if v.endswith(j) and re.search(r"[A-Za-z0-9=)/]$" if len(j) > 1 else r"[A-Za-z0-9=)]$", v[:-len(j)]):
                v = v[:-len(j)]
                break
        if v == u:
            return v
        u = v


def extract(text):
    """글 → 주소 목록(나온 차례 · 중복 그대로)."""
    t, out, i = str(text or ""), [], 0
    while True:
        m = _START.search(t, i)
        if not m:
            return out
        k, depth = m.end(), 0
        while k < len(t):
            c = t[k]
            if c.isspace() or c in _STOP:
                break
            if c == "(":
                depth += 1
            elif c == ")":
                if not depth:
                    break
                depth -= 1
            elif c in ",;" and _START.match(t, k + 1):    # 「주소,주소」
                break
            k += 1
        u = _trim(t[m.start():k])
        if len(u) > len(m.group(0)):
            out.append(u)
        i = max(k, m.end())


def to_uri(url):
    """보낼 수 있는 꼴(ASCII) — 호스트는 IDNA · 경로·질의는 퍼센트 인코딩(있는 %XX 는 그대로)."""
    p = urllib.parse.urlsplit(url)
    net = p.netloc
    if not net.isascii():
        h = p.hostname or ""
        net = net.replace(h, h.encode("idna").decode("ascii")) if h in net else net.encode("idna").decode("ascii")
    path = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", p.path)
    query = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", p.query)
    return urllib.parse.urlunsplit((p.scheme, net, urllib.parse.quote(path, safe="/%:@!$&'()*+,;=~-._"),
                                    urllib.parse.quote(query, safe="/?%:@!$&'()*+,;=~-._"), ""))


def is_law_host(url):
    h = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    return h == "law.go.kr" or h.endswith(".law.go.kr")


def law_article(url):
    """법제처 한글 주소의 조문 → (법령명, 조, 가지|None) · 조문 주소가 아니면 None. 특정 연혁을 가리킨 주소(「/(번호,날짜)/」)도 None."""
    if not is_law_host(url):
        return None
    seg = [s for s in urllib.parse.unquote(urllib.parse.urlsplit(url).path).split("/") if s]
    if len(seg) != 3 or seg[0] != "법령":
        return None
    m = re.fullmatch(r"제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?.*", seg[2])
    return (seg[1].strip(), int(m.group(1)), int(m.group(2)) if m.group(2) else None) if m else None


_NF = ("해당 한글주소명을 찾을 수 없습니다", "해당 법령이 존재하지 않습니다", "해당 판례가 존재하지 않습니다")


def not_found_page(url, body):
    """법제처의 「없음」 안내 화면인가. 있는 자료 화면의 스크립트에도 비슷한 문구가 있어 짧은 응답(20KB 미만)만 본다."""
    if not is_law_host(url) or not body or len(body) >= 20000:
        return False
    t = body.decode("utf-8", "replace")
    return any(s in t for s in _NF)


def page_text(body, ctype=""):
    """응답 몸통 → 글. 못 읽는 형식이면 빈 글."""
    ct = (ctype or "").lower()
    if body[:4] == b"%PDF":
        try:
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(body)).pages[:120])
        except Exception:
            return ""
    if ct and not re.search(r"text|html|xml|json", ct):
        return ""
    m = re.search(r"charset=[\"']?([\w-]+)", ct) or re.search(r"charset=[\"']?([\w-]+)", body[:3000].decode("ascii", "ignore"), re.I)
    enc = (m.group(1) if m else "utf-8").lower()
    try:
        t = body.decode({"ks_c_5601-1987": "cp949", "euc-kr": "cp949"}.get(enc, enc), "replace")
    except LookupError:
        t = body.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1>", " ", t)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_EN1 = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(?:(\d{1,2})(?:st|nd|rd|th)?,?\s+)?((?:19|20)\d{2})\b", re.I)
_EN2 = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+((?:19|20)\d{2})\b", re.I)
_ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})[-/.](0?[1-9]|1[0-2])[-/.](3[01]|[12]\d|0?[1-9])(?!\d)")
_D8 = re.compile(r"(?<!\d)((?:19|20)\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)")


def match_values(values, text, extract_values):
    """주장의 값 열쇠(uv_values 꼴) ↔ 쪽 글 → (있음, 없음). extract_values = council_modes.uv_values."""
    have = set(extract_values(text, month_too=True))
    for m in _EN1.finditer(text):
        mo = _MON[m.group(1)[:3].lower()]
        have |= {f"d:{m.group(3)}-{mo}"} | ({f"d:{m.group(3)}-{mo}-{int(m.group(2))}"} if m.group(2) else set())
    for m in _EN2.finditer(text):
        mo = _MON[m.group(2)[:3].lower()]
        have |= {f"d:{m.group(3)}-{mo}", f"d:{m.group(3)}-{mo}-{int(m.group(1))}"}
    for m in _ISO.finditer(text):
        have |= {f"d:{m.group(1)}-{int(m.group(2))}-{int(m.group(3))}"}
    for m in _D8.finditer(text):
        have |= {f"d:{m.group(1)}-{int(m.group(2))}", f"d:{m.group(1)}-{int(m.group(2))}-{int(m.group(3))}"}
    bare = {x.replace(",", "") for x in re.findall(r"(?<![\d.])\d[\d,]*(?:\.\d+)?", text)}
    found, miss = [], []
    for v in sorted(values):
        ok = v in have
        if not ok and v.startswith("q:"):             # 표 안 수치처럼 단위가 떨어져 있으면 숫자만으로 — 두 자리 이하 정수는 우연히 맞기 쉬워 뺀다
            n = re.match(r"q:([\d.]+)", v)
            ok = bool(n) and ("." in n.group(1) or len(n.group(1)) >= 3) and n.group(1) in bare
        (found if ok else miss).append(v)
    return found, miss
