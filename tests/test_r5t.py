# -*- coding: utf-8 -*-
"""회차 5T 회귀 — 법령 인용을 법제처 연혁으로 대조 · 인용 주소 뽑기·열기·값 대조 · robots 해제. 가짜 법제처(12-24 실측 값의 축약) · 바깥 연결 0.
   실행: python -X utf8 -B tests/test_r5t.py

항목: ①판 표시 읽기(구 상법(… 개정되기 전의 것) · 구 · 당시) ②당시 판 대조 ③표시 없는 옛 조문 ④사건 날짜 당시 문언 ⑤폐지·개명 법령
      ⑥공포일·시행일 ⑦시행일을 붙여 받기·삭제된 조 ⑧주소 뽑기·보내기 꼴 ⑨열기(HEAD 404 → GET · 없는 자료 화면 · 값 대조 · robots) ⑩모의재판 지우기
      ⑪사전 대조·근거표 연결 ⑫끄기.
"""
import http.server
import io
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="r5t_")
os.environ["MULTIAI_SETTINGS"] = os.path.join(TMP, "settings.json")
os.environ["MULTIAI_LOCAL_HOME"] = os.path.join(TMP, "local")
import council_law as L          # noqa: E402
import council_legal as CL       # noqa: E402
import council_modes as CM       # noqa: E402
import council_url as U          # noqa: E402

RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:700]}"))


CASE_RE = re.compile(r"(\d{4})(다|도|두)(\d+)")
CM.G["_g"] = {"extract_case_numbers": lambda s: [m.group(0) for m in CASE_RE.finditer(s or "")], "CASE_RE": CASE_RE,
              "law_oc_value": lambda cfg=None: "OC", "lookup_cases": lambda *a, **k: {}}

# ═════════════════════════════════ 가짜 법제처 ═════════════════════════════════
# (MST, 시행일, 공포일, 공포번호, 구분, 이름, 코드)
VERS = {"001702": [("58093", "19630101", "19620120", "01000", "제정", "상법", "연혁"), ("58089", "19930101", "19911231", "04470", "일부개정", "상법", "연혁"),
                   ("61157", "20020701", "20011229", "06545", "일부개정", "상법", "연혁"), ("79995", "20080101", "20070803", "08582", "타법개정", "상법", "연혁"),
                   ("79994", "20080804", "20070803", "08581", "일부개정", "상법", "연혁"), ("272919", "20250722", "20250722", "20991", "일부개정", "상법", "연혁"),
                   ("284143", "20260306", "20260306", "21448", "일부개정", "상법", "연혁"), ("272919", "20260723", "20250722", "20991", "일부개정", "상법", "연혁"),
                   ("273629", "20260910", "20250909", "21044", "일부개정", "상법", "현행"), ("272919", "20270101", "20250722", "20991", "일부개정", "상법", "시행예정")],
        "001236": [("39554", "19620115", "19620115", "00966", "제정", "섭외사법", "연혁"), ("8472", "19990806", "19990205", "05809", "타법개정", "섭외사법", "연혁"),
                   ("33789", "20010701", "20010407", "06465", "전부개정", "국제사법", "연혁"), ("179501", "20160119", "20160119", "13759", "일부개정", "국제사법", "연혁"),
                   ("238791", "20220705", "20220104", "18670", "전부개정", "국제사법", "현행")]}


def body(lid, ef, jo):
    """→ (제목, 내용) 또는 None."""
    if lid == "001702":
        if jo == "081100":
            return (("선박소유자의 채권의 시효", "제811조(선박소유자의 채권의 시효) 1년") if ef < "19930101" else
                    ("운송인의 채권ㆍ채무의 소멸", "제811조(운송인의 채권ㆍ채무의 소멸) 인도한 날부터 1년내에 재판상 청구가 없으면 소멸한다") if ef < "20080101" else
                    ("법정사유로 인한 해제 등", "제811조(법정사유로 인한 해제 등) 항해 또는 운송이 법령을 위반하게 되는 경우"))
        if jo == "078902":
            return ("책임의 한도", "제789조의2(책임의 한도)") if "19930101" <= ef < "20080101" else None
        if jo == "081400":
            return ("운송인의 채권·채무의 소멸", "제814조(운송인의 채권·채무의 소멸) ① 1년") if ef >= "20080101" else None
        if jo == "034103":
            return ("자기주식의 권리제한 등", "제341조의3(자기주식의 권리제한 등) 새 글") if ef >= "20260306" else ("자기주식의 질취", "제341조의3(자기주식의 질취) 옛 글")
        if jo == "000300":
            return ("일방적 상행위", "제3조(일방적 상행위) 같은 글")
        if jo == "043600":
            return ("", "제436조 삭제 <2015.2.3>") if ef >= "20250722" else ("옛 제목", "제436조(옛 제목) 글")
    if lid == "001236" and jo == "002500":
        return (("혼인", "제25조(옛) 섭외") if ef < "20010701" else ("당사자 자치", "제25조(당사자 자치) 계약은 당사자가 선택한 법") if ef < "20220705" else
                ("사원 등에 대한 소의 특별관할", "제25조(사원 등에 대한 소의 특별관할) 법원"))
    if lid == "001236" and jo == "004500":
        return ("당사자 자치", "제45조(당사자 자치)") if ef >= "20220705" else None
    return None


JOS = {"001702": ("000300", "034103", "043600", "078902", "081100", "081400"), "001236": ("002500", "004500")}
NET, FAIL_HIST = [], [False]


def unit(jo, b):
    n, br = int(jo[:4]), int(jo[4:])
    item = "<항><항번호>①</항번호><항내용>①500계산단위</항내용></항>" if jo == "078902" else ""
    return (f"<조문단위><조문번호>{n}</조문번호>" + (f"<조문가지번호>{br}</조문가지번호>" if br else "") + "<조문여부>조문</조문여부>"
            + (f"<조문제목>{b[0]}</조문제목>" if b[0] else "") + f"<조문내용>{b[1].replace('<', '&lt;')}</조문내용>{item}</조문단위>")


def law_xml(lid, v):
    return (f"<law><법령일련번호>{v[0]}</법령일련번호><현행연혁코드>{v[6]}</현행연혁코드><법령명한글>{v[5]}</법령명한글><법령ID>{lid}</법령ID>"
            f"<공포일자>{v[2]}</공포일자><공포번호>{v[3]}</공포번호><제개정구분명>{v[4]}</제개정구분명><시행일자>{v[1]}</시행일자></law>")


class _R(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_REAL = CM.urllib.request.urlopen


def fake_open(url, timeout=None):
    u = url if isinstance(url, str) else url.full_url
    p = urllib.parse.urlsplit(u)
    q = dict(urllib.parse.parse_qsl(p.query))
    if p.hostname == "127.0.0.1":
        return _REAL(url, timeout=timeout)
    if p.hostname != "www.law.go.kr":
        raise OSError("시험 — 바깥 연결 차단")
    NET.append(q)
    t = q["target"]
    if FAIL_HIST[0] and t in ("eflaw", "eflawjosub", "lsJoHstInf") and "lawSearch" in p.path:
        raise TimeoutError("시험")
    if "lawSearch" in p.path:
        rows = [(lid, v) for lid, vs in VERS.items() for v in vs if (q.get("LID") in (None, lid))
                and (t == "eflaw" and ("query" not in q or q["query"] in v[5]) or t == "law" and v[6] == "현행" and
                     (q["query"] in v[5] or any(q["query"] in x[5] for x in vs)))]
        return _R(f"<LawSearch><totalCnt>{len(rows)}</totalCnt>{''.join(law_xml(a, b) for a, b in reversed(rows))}</LawSearch>".encode())
    if t == "lsJoHstInf":
        lid, prev, L_ = q["ID"], None, []
        for v in VERS[lid]:
            b = body(lid, v[1], q["JO"])
            if b and b != prev and v[6] != "시행예정":     # 없어진 사실은 나오지 않는다(실측)
                L_.append(f"<law><법령정보><법령일련번호>{v[0]}</법령일련번호><시행일자>{v[1]}</시행일자></법령정보></law>")
                prev = b
        return _R(f"<LawService><totalCnt>{len(L_)}</totalCnt>{''.join(L_)}</LawService>".encode())
    lid = next(a for a, vs in VERS.items() if any(v[0] == q["MST"] for v in vs))
    if (q["MST"], q.get("efYd")) not in {(v[0], v[1]) for v in VERS[lid]}:
        return _R("<Law>일치하는 법령이 없습니다</Law>".encode())
    if t == "eflawjosub":
        b = body(lid, q["efYd"], q["JO"])
        return _R(f"<법령><기본정보/>{'<조문>' + unit(q['JO'], b) + '</조문>' if b else ''}</법령>".encode())
    return _R(f"<법령><조문>{''.join(unit(j, body(lid, q['efYd'], j)) for j in JOS[lid] if body(lid, q['efYd'], j))}</조문></법령>".encode())


CM.urllib.request.urlopen = fake_open


def one(text, events=None, cache=None):
    its = [it for it in CM.extract_items("d.md", text) if it["type"] == "조문"]
    for it in its:
        it["events"] = events or []
    CM.check_statutes(its, "OC", {} if cache is None else cache)
    return its[0] if len(its) == 1 else its


# ═════════════════════════════════ ① 판 표시 ═════════════════════════════════
def mk(t):
    h = CM.statute_hits(t)
    return L.marker(t, h[-1][0].start(), h[-1][0].end(), h[-1][1])


OLD811 = "구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것, 이하 같다) 제811조"
check("① 「(… 법률 제n호로 개정되기 전의 것)」 = 공포일·번호 · 조문까지 한 인용으로 잡음",
      mk(OLD811) == dict(kind="before", d="20070803", no="8581") and "제811조" in CM.statute_hits(OLD811)[0][0].group(0), mk(OLD811))
check("① 「국제사법으로 전부 개정되기 전」 · 「개정된 것」 · 「시행되기 전」 · 「[시행 …]」 · 「당시 시행되던」 · 표시 없음",
      mk("구 섭외사법(2001. 4. 7. 법률 제6465호 국제사법으로 전부 개정되기 전의 것) 제25조")["kind"] == "before"
      and mk("상법(2007. 8. 3. 법률 제8581호로 개정된 것) 제814조")["kind"] == "by" and mk("상법(2008. 8. 4. 시행되기 전의 것) 제811조")["kind"] == "before_ef"
      and mk("상법[시행 2002. 7. 1.] 제811조") == dict(kind="asof", d="20020701", no="") and mk("2005. 3. 1. 당시 시행되던 상법 제811조")["kind"] == "asof"
      and mk("상법 제811조") is None and mk("구 상법 제811조")["kind"] == "old")
check("① 앞에서 정한 판을 뒤의 「구 상법 제n조」가 이어받음 · 「강남구 조례」 같은 글자는 「구」가 아님",
      mk(OLD811 + "를 본다. 그리고 구 상법 제789조의2")["d"] == "20070803" and mk("강남구 상법 제811조") is None)

# ═════════════════════════════════ ② 당시 판 ═════════════════════════════════
a = one(OLD811)
check("② 개정 전 판 = 그 공포일보다 앞서 공포된 마지막 판(같은 날 공포되어 먼저 시행된 20080101 판이 아님) · 당시 제목·문언 · 현행과 다름 표시",
      a["machine"] == "PASS" and "2002. 7. 1. 시행" in a["machine_note"] and "운송인의 채권" in a["machine_note"] and "문언이 다름" in a["machine_note"]
      and "1년내에 재판상 청구" in a["art_text"], a)
a = one("구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것) 제789조의2")
check("② 현행에 없는 옛 조문도 당시 판에 있으면 PASS · 항의 글까지", a["machine"] == "PASS" and "현행에는 없음" in a["machine_note"] and "500계산단위" in a["art_text"], a)
a = one("구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것) 제814조")
check("② 당시 판에 없던 조문 = WARN(현행에는 있다고 알림)", a["machine"] == "WARN" and "당시 법령" in a["machine_note"] and "현행에는 제814조" in a["machine_note"], a)
a = one("구 상법(2007. 8. 13. 법률 제8581호로 개정되기 전의 것) 제811조")
check("② 틀린 개정일 = WARN · 옳은 공포일을 알려 줌", a["machine"] == "WARN" and "제8581호의 공포일은 2007. 8. 3." in a["machine_note"], a)
a = one("상법[시행 2008. 3. 1.] 제811조")
check("② 같은 날 공포·나중 시행분이 앞당겨 실린 구간은 부칙 확인을 권함", a["machine"] == "PASS" and "부칙 확인" in a["machine_note"], a)

a = one("상법(2008. 3. 1. 시행) 제789조의2에 따라")
check("② 앞당겨 실린 판에서 사라진 조문 = 「없음(틀림)」이 아니라 부칙 확인(12-24 실물에서 드러난 오판)",
      a["machine"] is None and a.get("old") and "제8581호" in a["machine_note"] and "부칙 확인" in a["machine_note"] and "500계산단위" in a["art_text"], a)
a = one("상법 제811조에 따라", ["20080301"])
check("② 사건 날짜가 그 구간이면 현행과 같아 보여도 알림 · 앞 판 문언을 함께", a["machine"] == "PASS" and "부칙 확인" in a["machine_note"] and "1년내에" in a["art_text"], a)
a = one("상법 제789조의2에 따라", ["20080301"])
check("② 현행에 없는 조문 + 그 구간의 사건 날짜 = 옛 조문 + 부칙 확인", a.get("old") and "사건 날짜 2008. 3. 1." in a["machine_note"], a)
a = one("상법 제3조에 따라", ["20080301"])
check("② 그 구간이라도 문언이 그대로인 조문에는 경고하지 않음", a["machine"] == "PASS" and "⚠" not in a["machine_note"], a)
a = one("상법 제341조의3에 따라", ["20260401"])
check("② 먼저 공포되고 나중 시행되는 개정이 있어도 이미 시행된 문언에는 거짓 경고 없음(12-24 실물)", a["machine"] == "PASS" and "⚠" not in a["machine_note"], a)
a = one("상법[시행 2025. 8. 1.] 제3조")
check("② 한 법률의 시행일이 나뉜 것(같은 MST)은 앞당겨 실린 것으로 보지 않음", a["machine"] == "PASS" and "부칙" not in a["machine_note"], a)

# ═════════════════════════════════ ③ 표시 없는 옛 조문 ═════════════════════════════════
a = one("상법 제789조의2에 따라")
check("③ 현행에 없고 연혁에 있음 = 「틀림」이 아니라 옛 조문(old) · 언제부터 없는지", a["machine"] is None and a.get("old") and "2008. 1. 1. 시행 판부터" in a["machine_note"]
      and "2008. 8. 4. 시행 개정이 앞당겨" in a["machine_note"], a)
a = one("상법 제9999조에 따라")
check("③ 현행·연혁 어디에도 없음 = WARN", a["machine"] == "WARN" and "어디에도" in a["machine_note"], a)
a = one("구 상법 제811조에 따라")
check("③ 「구」만 있음 = 현행과 다른 마지막 판을 보여 주고 판을 적으라고 함", a.get("old") and "운송인의 채권" in a["machine_note"] and "개정일을 적을 것" in a["machine_note"], a)
a = one("구 상법 제3조에 따라")
check("③ 「구」라고 했으나 바뀐 적 없는 조문 = PASS + 알림", a["machine"] == "PASS" and "바뀐 적 없음" in a["machine_note"], a)
FAIL_HIST[0] = True
a = one("상법 제789조의2에 따라")
FAIL_HIST[0] = False
check("③ 연혁 조회가 실패하면 「없음」으로 단정하지 않음(machine None · 옛 조문 표시도 없음)", a["machine"] is None and not a.get("old") and "조회 실패" in a["machine_note"], a)

# ═════════════════════════════════ ④ 사건 날짜 ═════════════════════════════════
Q = "선박 충돌 사건이다. 2005. 3. 1. 충돌 사고가 발생하였고 2006. 5. 2. 처분을 받았다. 대법원 2010. 1. 1. 선고 판결도 있다."
ev = L.event_dates(Q)
check("④ 질문에서 사건 날짜만(선고일 제외)", ev == ["20050301", "20060502"], ev)
a = one("상법 제811조에 따라", ev)
check("④ 현행에 있어도 사건 날짜 당시 문언이 다르면 알리고 두 문언을 함께", a["machine"] == "PASS" and "사건 날짜 2005. 3. 1. 당시" in a["machine_note"] and "‖" in a["art_text"], a)
a = one("상법 제3조에 따라", ev)
check("④ 문언이 같으면 아무 말도 하지 않음", a["machine"] == "PASS" and "⚠" not in a["machine_note"], a)
a = one("상법 제814조에 따라", ev)
check("④ 사건 날짜 당시에는 없던 조문이면 알림", a["machine"] == "PASS" and "당시 판(2002. 7. 1. 시행 · 제6545호)에는 제814조 없음" in a["machine_note"], a)
a = one("상법 제789조의2에 따라", ev)
check("④ 현행에 없고 사건 날짜 당시 판에 있음 = PASS(옛 조문임을 적으라고 함)", a["machine"] == "PASS" and "옛 조문임을 적을 것" in a["machine_note"], a)

# ═════════════════════════════════ ⑤ 폐지·개명 ═════════════════════════════════
a = one("섭외사법 제25조에 따라")
check("⑤ 옛 이름(섭외사법) = 그 이름의 마지막 판 · 지금 이름을 알림", a["machine"] == "PASS" and "지금 「국제사법」" in a["machine_note"] and "1999. 8. 6." in a["machine_note"], a)
a = one("구 국제사법(2022. 1. 4. 법률 제18670호로 전부개정되기 전의 것) 제25조")
check("⑤ 전부개정으로 조 번호가 옮겨 간 법 — 당시 제25조 = 당사자 자치", a["machine"] == "PASS" and "당사자 자치" in a["machine_note"] and "문언이 다름" in a["machine_note"], a)
a = one("없는이름법 제3조에 따라")
check("⑤ 없는 법령명 = machine None(종전 동작)", a["machine"] is None and "정확 일치 없음" in a["machine_note"], a)

# ═════════════════════════════════ ⑥ 공포일·시행일 ═════════════════════════════════
def dt(t):
    return {x["key"]: x["state"] for x in CM.check_law_dates({"a": t}, "OC", {})}


d = dt("국제사법은 2022. 1. 4. 법률 제18670호로 전부개정되어 2022. 7. 5. 시행되었다.")
check("⑥ 공포일·공포번호·시행일이 맞으면 PASS 2건", list(d.values()) == ["PASS", "PASS"], d)
d = dt("국제사법은 2022. 1. 14. 공포되었다. 상법은 2008. 8. 5. 시행되었다.")
check("⑥ 틀린 공포일 = FAIL · 연혁에 없는 시행일 = 단정하지 않음(조문별 시행일 가능)", list(d.values()) == ["FAIL", None], d)
check("⑥ 법령이 아닌 낱말(방법·입법)·법령 둘인 문장은 만들지 않음",
      dt("이 방법은 2022. 1. 4. 시행되었다. 상법과 국제사법은 2022. 1. 4. 개정되었다.") == {})

# ═════════════════════════════════ ⑦ 받는 길 ═════════════════════════════════
c = {}
CM._drf_law("상법", "상법", "OC", c)
last = [q for q in NET if q["target"] == "eflaw" and "MST" in q][-1]
check("⑦ 현행 본문은 target=eflaw + efYd(MST 만 주는 target=law 는 시행 문언과 다를 수 있음)", last["MST"] == "273629" and last["efYd"] == "20260910", last)
check("⑦ 「제436조 삭제 <…>」 는 없는 조로 · 연혁에서 옛 조문으로", (436, None) not in c["상법"]["arts"] and one("상법 제436조에 따라").get("old"))
n0 = len(NET)
cc = {}
one("상법 제789조의2에 따라", cache=cc)
n1 = len(NET)
one("상법 제789조의2에 따라", cache=cc)
check("⑦ 같은 질의 안에서는 다시 묻지 않음", len(NET) == n1 and n1 > n0, (n0, n1, len(NET)))

# ═════════════════════════════════ ⑧ 주소 ═════════════════════════════════
ex = CM.row_urls
check("⑧ 「[주소](주소)」 는 두 주소로(하나로 이어 읽지 않음)", ex("[https://a.kr/x](https://a.kr/x)") == ["https://a.kr/x"] * 2)
check("⑧ 짝 맞는 괄호는 살리고 바깥 괄호·문장부호·조사는 뗌",
      ex("(https://en.wikipedia.org/wiki/Foo_(bar)). https://www.law.go.kr/판례/(2018다248909)에 있다. https://a.kr/b.pdf에서")
      == ["https://en.wikipedia.org/wiki/Foo_(bar)", "https://www.law.go.kr/판례/(2018다248909)", "https://a.kr/b.pdf"])
check("⑧ 한글 경로는 그대로 · 보낼 때 퍼센트 인코딩 · 이미 인코딩된 것은 두 번 하지 않음",
      ex("| https://www.law.go.kr/법령/민법/제162조 |") == ["https://www.law.go.kr/법령/민법/제162조"]
      and U.to_uri("https://www.law.go.kr/법령/민법") == "https://www.law.go.kr/%EB%B2%95%EB%A0%B9/%EB%AF%BC%EB%B2%95" == U.to_uri(U.to_uri("https://www.law.go.kr/법령/민법")))

# ═════════════════════════════════ ⑨ 열기(로컬 시험 서버) ═════════════════════════════════
HITS = []


class Srv(http.server.BaseHTTPRequestHandler):
    def go(self, send):
        HITS.append((self.command, self.path))
        if self.path == "/robots.txt":
            b, code = b"User-agent: *\nDisallow: /", 200
        elif self.command == "HEAD":
            b, code = b"", 404
        elif self.path == "/none":
            b, code = b"x", 404
        else:
            b, code = ("<html><script>2001. 1. 1.</script><p>발행일 2023-02-15, 표본 1,204 명, 비율 37.5 %, March 2, 2019</p>" + "가나다" * 200 + "</html>").encode(), 200
        self.send_response(code)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        if send:
            self.wfile.write(b)

    def do_GET(self):
        self.go(True)

    def do_HEAD(self):
        self.go(False)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{srv.server_port}"
_int = CM._host_internal
CM._host_internal = lambda h: False
r = CM.check_urls([B + "/ok", B + "/none", B + "/한글"], CM.r5e_conf("url_check"))
check("⑨ HEAD 404 여도 GET 이 열리면 열림 · 둘 다 404 면 안 열림 · 한글 주소도 열림",
      [r[B + x]["state"] for x in ("/ok", "/none", "/한글")] == ["열림", "안 열림", "열림"], r)
check("⑨ robots.txt 를 읽지도 따르지도 않음(값 칸 기본) · true 로 켜면 종전 동작",
      not any(p == "/robots.txt" for _, p in HITS) and CM.check_urls([B + "/z"], dict(robots=True))[B + "/z"]["note"] == "차단 — robots")
t = f"표본은 1,204명이고 비율은 37.5%이며 2023. 2. 15. 나왔고 2019. 3. 2. 고쳤으며 2001. 1. 1. 자료는 아니다 {B}/v"
w = CM.url_values(t)
r = CM.check_urls([B + "/v"], {}, {}, want=w)[B + "/v"]
check("⑨ 주장의 날짜·수치가 그 쪽에 있는지(영문 날짜·단위 앞 띄움 포함) · 스크립트 안 글자는 세지 않음",
      len(r["found"]) == 4 and r["miss"] == ["d:2001-1-1"] and "주장 값 4/5 있음" in r["note"], r)
j = dict(evidence=[dict(claim="2001. 1. 1. 나왔다", check="미검증", urls=[dict(url=B, state="열림", note="200", found=[], miss=["d:2001-1-1"])]),
                   dict(claim="2002. 1. 1. 나왔다", check="미검증", urls=[dict(url=B, state="열림", note="200")])])
s = CM.uv_sources(j)
check("⑨ 열렸어도 값이 하나도 없으면 「열린 쪽에 그 값 없음」으로 남김 · 대조하지 못한 쪽은 종전대로", len(s) == 1 and s[0]["state"] == "열린 쪽에 그 값 없음", s)
check("⑨ 법제처 「없음」 화면(200) = 안 열림 · 큰 화면의 스크립트 문구에는 속지 않음",
      U.not_found_page("https://www.law.go.kr/판례/(2099다1)", "해당 한글주소명을 찾을 수 없습니다".encode())
      and not U.not_found_page("https://www.law.go.kr/판례/(2018다1)", ("해당 판례가 존재하지 않습니다" + "x" * 30000).encode()))
c = CM.r5e_conf("url_check")
check("⑨ 값 칸 — 상한 60 · robots 끔 · 차단 목록 빔", int(c["max_urls"]) == 60 and not CM._truthy(c["robots"]) and not CM._host_blocked("lawprofessors.or.kr", c["blocked_hosts"]), c)
srv.shutdown()

# ═════════════════════════════════ ⑩ 모의재판 ═════════════════════════════════
job = dict(cfg={}, question="")
T = "상법 제789조의2와 구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것) 제811조, 상법 제9999조를 든다."
cache = {}
CL.verify_items(job, CL.cite_items(T), cache)
clean, n = CL.scrub(T, cache)
check("⑩ 옛 조문은 판결 이유에서 지우지 않고 없는 조문만 지움", n == 1 and "제789조의2" in clean and "제811조" in clean and "제9999조" not in clean, (clean, cache))
check("⑩ 검증대장에 「통과 — 옛 조문(적용 시점 확인)」", "통과 — 옛 조문(적용 시점 확인)" in CL.ledger_md(cache) and "없음(틀림)" in CL.ledger_md(cache))
T2 = "구 상법 제814조는 없다. 상법 제814조는 있다."
cache = {}
CL.verify_items(job, CL.cite_items(T2), cache)
check("⑩ 「구 상법 제n조」와 「상법 제n조」는 따로 판정", len(cache) == 2, cache)

# ═════════════════════════════════ ⑪ 연결 ═════════════════════════════════
CM.check_urls = lambda urls, conf=None, cache=None: {u: dict(state="열림", code=200, final=u, note="200") for u in urls}
job = dict(mode="M2", case_table=[], question=Q)
rows = CM.pre_check(job, {"claude": "상법 제789조의2 · https://www.law.go.kr/법령/상법/제9999조\n국제사법은 2022. 1. 14. 공포되었다."}, "OC")
by = {x["key"]: x for x in rows}
check("⑪ 사전 대조 — 사건 날짜 당시 판 · 법제처 조문 주소를 조문 항목으로(없는 조문 FAIL) · 공포일 FAIL",
      by["상법 제789조의2"]["state"] == "PASS" and by["상법 제9999조"]["state"] == "FAIL" and by["국제사법 2022. 1. 14. 공포"]["state"] == "FAIL", by)
rr = CM.machine_check_rows(dict(mode="M2", case_table=[]), [dict(claim="x", basis=OLD811, dep=True, disputed=False),
                                                            dict(claim="y", basis="상법 제789조의2", dep=True, disputed=False),
                                                            dict(claim="z", basis="https://www.law.go.kr/법령/상법/제9999조", dep=True, disputed=False)], "OC")
check("⑪ 근거표 — 당시 판 PASS · 표시 없는 옛 조문은 「기계 FAIL」이 아니라 미검증 + 까닭 · 없는 조문 주소는 FAIL",
      rr[0]["check"].startswith("기계 PASS") and rr[1]["check"].startswith("미검증 — ") and "옛 조문" in rr[1]["check"] and rr[2]["check"].startswith("기계 FAIL"),
      [x["check"] for x in rr])

# ═════════════════════════════════ ⑫ 끄기 ═════════════════════════════════
_c = CM.r5t_conf
CM.r5t_conf = lambda n: dict(_c(n), enabled=False)
a = one("상법 제789조의2에 따라")
check("⑫ law_history 끔 = 현행만(종전 WARN) · law_dates 끔 = 항목 0", a["machine"] == "WARN" and not a.get("old") and dt("국제사법은 2022. 1. 14. 공포되었다.") == {}, a)
CM.r5t_conf = _c

shutil.rmtree(TMP, ignore_errors=True)
n_ok = sum(1 for _, ok in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP 0")
sys.exit(0 if n_ok == len(RES) else 1)
