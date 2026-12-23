# -*- coding: utf-8 -*-
"""council_legal.py — AI 합의부 회차 5N: 합의부 Legal(모의재판 · 심급 · 반복) · 가명화(외부 좌석에 보내기 전).

한 모듈 = 한 기능(설계 원칙 3): 좌석 호출은 council_eng.seat(→ council_modes.seat_call — 계정 자동 전환·상한·기록 그대로)을 거치고,
마감은 앱의 _finish(answers 내부기록 · run 폴더 · 결과 머리 · 색인)를 거친다. kind 가 legal 이 아니면 이 모듈은 아무것도 하지 않는다
(prepare → (d, {}) · worker_of → None · r5n_meta → {} · guard_fn 감싸개 = 등록부가 비면 그대로 부름 — 지금과 바이트 같은 동작).

★안전(지시서 5N 절대 금지):
  · 실제 사건 자료 원본을 외부 좌석에 보내지 않는다 — 서안은 api_ask 고리(prepare)에서 곧바로 가명 처리되고, 그 뒤 앱의 질의·run 폴더·
    로그·원장에는 가명본만 남는다. 원 이름·번호 ↔ 가명 복원표는 Drive 밖 로컬(`<local>/council_legal/<표>/restore.json`)에만.
  · 외부로 나가는 글 전부(좌석 호출 · 검증 · 종합 · 재검토)는 엔진 함수 감싸개(guard_fn)가 원 이름·번호 목록과 대조한다 — 1건이라도
    있으면 그 호출을 하지 않는다(머리 경고). 가명화를 끄는 값 칸은 부른 쪽이 명시할 때만(기본 켬).
  · 판결 이유에는 기계 검증(검증대장 — 법제처 DRF 조문 · 판례)을 통과한 근거만 남긴다(통과 못 한 근거는 기계가 지운다).
  · 판결은 다수결로 결론 내지 않는다 — 재판관마다 주문·이유를 그대로 두고 갈리면 다수·소수 의견과 갈린 쟁점을 표시한다.
  · 모의재판 분포를 「실제 승소 가능성」으로 단정하는 문장은 기계가 지운다(표지 1줄은 늘 붙는다).
"""
import datetime
import hashlib
import json
import os
import re
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _cm():
    import council_modes
    return council_modes


def _ce():
    import council_eng
    return council_eng


def A(name):
    return _cm().A(name)


# ================================================================== 값 칸(protocol.yaml r5n — 없으면 내장 기본)
R5N_DEFAULT = {
    "legal": {
        "mode": "trial",                 # trial 모의재판 · review 서면 검토(M3·M7·M9 그대로 감쌈)
        "repeats": 3,                    # 기본 반복 수(STEP 3-2 측정으로 — 보고서 [결정])
        "repeats_max": 5,
        "appeal": {"enabled": {"default": True}},          # 항소심(STEP 3-3 측정으로)
        "appeal_reply": {"enabled": {"default": False}},   # 항소심 피항소인 답변서(좌석 호출 +1/반복 — 예산 때문에 기본 끔)
        "panel": "rotate",              # rotate 겹친 재판관을 양쪽에 번갈아(재판장 안 함) · allow 고정 편성(STEP 3-4 측정으로)
        "tempers": ["엄격 해석(문언·요건 중시)", "형평 중시(구체적 타당성)", "절차 중시(증명책임·절차 원칙)"],
        "temper_vary": True,
        "review_default": "M7",          # 서면 검토: 파일이 있으면 M3 · 없으면 M7 · 부른 쪽이 M9 를 고를 수 있다
        "per_seat_serial": True,         # 반복을 나란히 돌리되 같은 좌석은 한 번에 하나(Perplexity 등)
        "sec_per_stage": 180,            # 첫 실행 예상 계산값(단계당 초)
    },
    "pz": {
        "enabled": {"default": True},
        "keep_public": True,             # 공공기관·법원·검찰 이름은 그대로(가명 안 함)
        "restore_root": "",              # 비우면 <local_home>/council_legal — ★Drive 밖만
        "places": True,                  # 회차 5O(5-4) — 건물·상호 「○○빌·○○상사·○○아파트·○○식당」(공공기관·법원·법령 그대로 · 측정 뒤 기본값)
    },
    "assume_mark": {"enabled": {"default": True}},       # 회차 5O(5-1) — 서기 지시문 「(모의재판 가정)」 표시 줄(5N 그대로 = 켬 · 끄면 그 줄 없음)
    "relay_strict": {"enabled": {"default": True}},      # STEP 4-1 — 「찾음」 = 출처 열림 + 그 출처 안에 값
    "eng_grade": {"enabled": {"default": True}},         # STEP 4-2 — 리뷰 결함 등급 [상]·[중]·[하] 가중
}
KIND = "legal"
LEGAL_FEATURES = ("appeal", "appeal_reply", "pz", "relay_strict", "eng_grade", "assume_mark")


def _truthy(v):
    return _cm()._truthy(v)


def r5n_conf(name):
    blk = ((_cm().load_protocol().get("r5n") or {}).get(name))
    out = json.loads(json.dumps(R5N_DEFAULT.get(name) or {}))
    if isinstance(blk, dict):
        for k, v in blk.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = dict(out[k], **v)
            else:
                out[k] = v
    return out


def _en(en, job, level=""):
    if isinstance(en, dict):
        return _truthy(en.get(level, en.get((job or {}).get("mode") or "", en.get("default", False))))
    return _truthy(en)


def r5n_on(job, name):
    """5N 값 칸 켬 — ①호출자 features ②protocol.yaml r5n ③내장 기본. appeal·appeal_reply 는 legal 블록 안."""
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    if name in ("appeal", "appeal_reply"):
        blk = r5n_conf("legal").get(name) or {}
    else:
        blk = r5n_conf(name)
    lv = ""
    try:
        lv = _cm().level_of(job or {}) or "deep"
    except Exception:
        pass
    return _en(blk.get("enabled") if isinstance(blk, dict) else blk, job, lv)


def local_root():
    """Drive 밖 자리 — 값 칸 pz.restore_root 또는 council_eng.local_root() 와 같은 바탕 아래 council_legal."""
    c = str(r5n_conf("pz").get("restore_root") or "").strip()
    if c:
        return os.path.normpath(os.path.expandvars(os.path.expanduser(c)))
    return os.path.join(os.path.dirname(_ce().local_root()), "council_legal")


# ================================================================== 가명화 (STEP 2)
SURNAMES = ("김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예봉경사부"
            "빈피가간감견단당대독돈두라뢰묵미범복빙삼상섭순승시아애야엽영온요운웅음자점좌즙증창초춘탄태판팽평포풍필학해혁형호화환후흥")
SURNAMES2 = ("남궁", "황보", "제갈", "선우", "독고", "사공", "서문", "동방")
ROLE_WORDS = ("공인중개사", "중개사", "점주", "관리인", "건물주", "집주인", "세입자", "위탁자", "수탁자", "시행사", "시공사", "분양자", "망인", "일행", "지인", "친구", "동료", "공범", "손님", "상대방", "약혼자", "동거인", "연인", "업소 직원", "고소인", "피고소인", "참가인", "보조참가인", "피고인", "피해자", "원고", "피고", "증인", "참고인", "신청인", "피신청인", "채권자", "채무자", "청구인", "피청구인",
              "소외", "망", "대표이사", "대표자", "변호인", "변호사", "운전자", "매도인", "매수인", "임대인", "임차인", "상속인",
              "배우자", "모친", "부친", "아들", "딸", "이사", "감사", "직원", "종업원", "업주", "운영자", "게시자", "공소외", "성명", "이름",
              "사업주", "근로자", "수분양자", "보증인", "의뢰인", "당사자", "부인", "남편", "아내", "형", "동생", "누나", "오빠", "언니")
ROLE_LABEL = {"원고": "원고", "피고": "피고", "피고인": "피고인", "피해자": "피해자", "증인": "증인", "참고인": "참고인", "신청인": "신청인",
              "피신청인": "피신청인", "채권자": "채권자", "채무자": "채무자", "청구인": "청구인", "피청구인": "피청구인", "소외": "소외",
              "공소외": "공소외", "망": "망인", "망인": "망인", "고소인": "고소인", "참가인": "참가인", "변호인": "변호인", "변호사": "변호사", "대표이사": "대표이사", "대표자": "대표자"}
NAME_STOP = {"지위", "자격", "신분", "권리", "의무", "권한", "승계", "주장", "소송", "대리", "대리인", "본인", "전부", "일부", "승소", "패소", "청구", "항소", "상고", "신청", "소유", "명의", "회사", "법인",
             "진술", "증언", "주식", "사이", "간의", "이를", "이에", "측은", "측의", "들은", "들이", "들의", "등은", "등의", "등이", "에게", "으로",
             "부터", "까지", "모두", "각각", "공동", "또는", "그리고", "한편", "이하", "주소", "성명", "이름", "명의로", "소유의", "대표", "직원",
             "운영", "사망", "생존", "상속", "기여", "특별", "수익", "초과", "지분", "법정", "구체", "유류", "부담", "책임", "과실", "고의", "손해",
             "배상", "계약", "해제", "해지", "매매", "분양", "임대", "임차", "보증", "채무", "채권", "변제", "이행", "지연", "이자", "원금", "금액",
             "제출", "인정", "부인", "모름", "증거", "입증", "증명", "석명", "주문", "이유", "결론", "판결", "판단", "법원", "재판", "사실", "사건",
             "경위", "동기", "목적", "의사", "의도", "행위", "결과", "효력", "무효", "취소", "처분", "위반", "적법", "위법", "정당", "부당", "이익",
             "불법", "행사", "고지", "통지", "송달", "확인", "조사", "수사", "기소", "공소", "공판", "선고", "형량", "벌금", "징역", "유죄", "무죄",
             "하였다", "한다", "했다", "이다", "였다", "에서", "에서는", "에는", "로서", "로써", "와의", "과의", "보다", "처럼", "만큼", "조차",
             "도로", "주점", "가게", "회사의", "측과", "측이", "측에", "에게서", "한테", "께서", "성별", "지역", "정당", "후보", "선거", "정보",
             "차량", "자동차", "연락처", "전화", "계좌", "주소지", "주민", "가족", "자녀", "부모", "명의", "소유자", "운전", "사무실", "매장", "식당",
             "라고", "라는", "이라", "이며", "이고", "로서", "로써", "라며", "대리", "측", "들", "등", "본건", "사건", "이건", "변론", "신청", "답변", "상고", "항소", "피해", "가해", "증거", "기록", "부분", "전부"}
_ALIAS_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_ALIAS_PLAIN = "갑을병정무기경신임계"
_CO_LETTERS = "가나다라마바사아자차카타파하"

RE_RRN = re.compile(r"(?<!\d)\d{6}\s?-\s?[1-4]\d{6}(?!\d)")
RE_PHONE = re.compile(r"(?<![\d-])(?:0(?:1[016789]|2|[3-6][1-5]|70))[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])")
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_BIZ = re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{5}(?![\d-])")
RE_ACCT_CTX = re.compile(r"((?:계좌|계좌번호|예금|은행|통장)[^\n\d]{0,14})(\d{2,6}-\d{2,8}(?:-\d{1,8}){0,3})")
RE_ACCT = re.compile(r"(?<![\d-])\d{3,6}-\d{2,6}-\d{4,8}(?:-\d{1,6})?(?![\d-])")
RE_CAR = re.compile(r"(?<![\d가-힣])\d{2,3}\s?[가나다라마거너더러머버서어저고노도로모보소오조구누두루무부수우주아바사자배하허호육해공국합]\s?\d{4}(?!\d)")
RE_CASENO = re.compile(r"(?<![0-9])((?:19|20)\d{2}|\d{2})\s?(가합|가단|가소|나|고합|고단|고정|고약|노|구합|구단|누|드합|드단|르|느합|느단|브|카합|카단|"
                       r"카기|머|라|즈|초기|타경|하합|하단|회합|회단|다|도|두|므|스|마|그|카|헌가|헌바|헌마|헌라)\s?(\d{1,7})(?![0-9])")
SUPREME_CODES = {"다", "도", "두", "므", "스", "마", "그", "카", "헌가", "헌바", "헌마", "헌라"}
RE_ADDR = re.compile(r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주|충청북|충청남|전라북|전라남|경상북|경상남)"
                     r"[가-힣]{0,6}(?:특별시|광역시|특별자치시|특별자치도|도)?\s+[가-힣]{1,6}(?:시|군|구))"
                     r"((?:\s+[가-힣]{1,6}(?:구|군))?(?:\s+[가-힣0-9]{1,12}(?:로|길|동|읍|면|리|가)(?:\s*\d+(?:번?길)?)?)+(?:\s*\d+(?:-\d+)?(?:번지)?)?"
                     r"(?:,?\s*[가-힣A-Za-z0-9]{0,12}(?:아파트|빌라|오피스텔|빌딩|타워|상가|맨션))?(?:,?\s*\d{1,4}동)?(?:,?\s*\d{1,5}호)?(?:,?\s*\d{1,3}층)?)")
RE_CO = re.compile(r"(?:주식회사|유한회사|유한책임회사|합자회사|합명회사|사단법인|재단법인|\(주\)|㈜|\(유\))\s?([가-힣A-Za-z0-9]{2,15})")
RE_CO2 = re.compile(r"(?<![가-힣A-Za-z0-9])([가-힣A-Za-z0-9]{2,15})\s?(?:주식회사|\(주\)|㈜)")
PUBLIC_RE = re.compile(r"(법원|검찰청|경찰서|경찰청|구청|시청|군청|도청|위원회|공단|공사|청$|부$|처$|원$|국회|정부|국가|대한민국|은행|선거관리)")
DATE_RE = re.compile(r"\d{4}\s?\.\s?\d{1,2}\s?\.\s?\d{1,2}\s?\.|\d{4}년\s?\d{1,2}월\s?\d{1,2}일")
COURT_RE = re.compile(r"[가-힣]{2,8}(?:지방법원|고등법원|가정법원|행정법원|대법원|지원)")
ARTICLE_RE = re.compile(r"제\s?\d+\s?조(?:의\s?\d+)?(?:\s?제\s?\d+\s?항)?(?:\s?제\s?\d+\s?호)?")


PLACE_SUFFIX = ("공인중개사사무소", "중개사무소", "노래연습장", "오피스텔", "편의점", "노래방", "미용실", "한의원", "정비소", "공업사", "부동산",
                "아파트", "빌라", "빌딩", "타워", "맨션", "상가", "상사", "상회", "식당", "마트", "슈퍼", "카페", "호텔", "모텔", "여관", "펜션",
                "약국", "학원", "주점", "치과", "의원", "단지", "빌")
RE_PLACE = re.compile(r"(?<![가-힣A-Za-z0-9])([가-힣A-Za-z0-9]{1,10}?)(" + "|".join(PLACE_SUFFIX) + r")(?:(\d{1,3})차)?(?=[\s,.)」』'\"·:;!?]|[은는이가을를의에와과도로]|$)")
PLACE_GENERIC = {"유흥", "일반", "단란", "휴게", "대형", "소형", "인근", "해당", "같은", "동네", "근처", "공동", "임대", "분양", "재건축", "신축", "고급",
                 "공공", "국민", "국회", "지방", "주상복합", "근린", "복합", "전통", "무인", "동물", "종합", "대학", "산업", "공업", "농공", "물류",
                 "아파트", "주택", "상업", "업무", "위", "이", "그", "저", "본", "각", "타", "모", "한", "두", "새", "옛", "전", "현", "다른", "어느",
                 "시", "도", "구", "군", "시의", "도의", "구의", "군의", "구청", "시청", "기초", "광역", "지역", "비례", "전국", "청년", "임시"}


PLACE_PUBLIC_RE = re.compile(r"(법원|검찰|경찰|구청|시청|군청|도청|위원회|공단|공사|국회|정부|국가|대한민국|선거관리|국립|공립|시립|도립|구립|군립)")


def _place_ok(pre, suf, keep_public=True):
    """건물·상호 후보인가 — 앞말이 일반 낱말·공공기관이면 아니다(「유흥주점」·「국회의원」·「아파트단지」 그대로)."""
    if not pre or pre in PLACE_GENERIC or pre in NAME_STOP or pre in ROLE_WORDS:
        return False
    if suf == "의원" and (len(pre) < 2 or re.search(r"(국회|시|도|구|군|의회|지방)$", pre)):
        return False
    if suf == "빌" and len(pre) < 2:
        return False
    if keep_public and (PUBLIC_RE.search(pre) or PLACE_PUBLIC_RE.search(pre + suf)):   # 「학원·한의원」 끝 「원」은 공공기관 꼬리(…원)로 보지 않는다
        return False
    if re.fullmatch(r"\d+", pre):
        return False
    return True


def _is_name(s):
    if not s or s in NAME_STOP:
        return False
    if any(s.startswith(x) for x in SURNAMES2) and 3 <= len(s) <= 4:
        return s[2:] not in NAME_STOP
    if len(s) not in (2, 3) or s[0] not in SURNAMES:
        return False
    if len(s) == 3:                                     # 한국 이름 대부분은 세 글자 — 끝 글자가 「은·이」여도 이름(다은·하은·지이)
        return s[1:] not in NAME_STOP and s[:2] not in NAME_STOP
    return s[1:] not in NAME_STOP and not re.search(r"[은는이가을를의에와과도만]$", s)


class PZ:
    """가명 표 — orig → alias(같은 실체는 끝까지 같은 가명). kind = 인명·주민번호·전화·이메일·사업자번호·계좌·차량·사건번호·주소·회사."""

    def __init__(self, keep_public=True):
        self.keep_public = keep_public
        self.rows = []              # dict(orig, alias, kind)
        self._by = {}
        self._n = {}
        self._role_n = {}

    def alias(self, orig, kind, label=""):
        o = orig.strip()
        if not o:
            return orig
        if o in self._by:
            return self._by[o]["alias"]
        if kind == "인명":
            role = ROLE_LABEL.get(label, "")
            i = self._role_n.get(role, 0)
            self._role_n[role] = i + 1
            if role:
                a = f"{role} {_ALIAS_LETTERS[i] if i < len(_ALIAS_LETTERS) else 'Z' + str(i)}"
            else:
                a = _ALIAS_PLAIN[i] if i < len(_ALIAS_PLAIN) else f"인물{i + 1}"
        elif kind == "회사":
            i = self._n.get(kind, 0)
            a = f"{_CO_LETTERS[i] if i < len(_CO_LETTERS) else str(i + 1)}회사"
        elif kind == "상호":                             # 회차 5O — 「○○식당」·「○○빌」(같은 꼬리 둘째부터 번호)
            i = self._n.get(kind + label, 0)
            self._n[kind + label] = i + 1
            a = f"○○{label}" + (str(i + 1) if i else "")
        elif kind == "주소":
            i = self._n.get(kind, 0)
            a = f"{label} 〔주소{i + 1}〕" if label else f"〔주소{i + 1}〕"
        else:
            i = self._n.get(kind, 0)
            a = f"〔{kind}{i + 1}〕"
        self._n[kind] = self._n.get(kind, 0) + 1
        row = dict(orig=o, alias=a, kind=kind)
        self.rows.append(row)
        self._by[o] = row
        return a

    def originals(self):
        return [r["orig"] for r in self.rows]

    def to_json(self):
        return dict(schema=1, rows=self.rows, keep_public=self.keep_public)

    @classmethod
    def from_json(cls, d):
        p = cls(bool((d or {}).get("keep_public", True)))
        for r in (d or {}).get("rows") or []:
            p.rows.append(dict(r))
            p._by[r["orig"]] = p.rows[-1]
        return p


def _case_is_own(text, m):
    """사건번호가 이 사건 자기 번호(가림)인가 · 판례 인용(그대로)인가."""
    code = m.group(2)
    before = text[max(0, m.start() - 24):m.start()]
    if re.search(r"대법원|헌법재판소|선고|결정|판결\s*\(|참조", before) and not re.search(r"사건번호|이 사건|원심|제1심|1심", before[-12:]):
        return False
    if re.search(r"사건번호|사건\s*:|이 사건|원심|제1심|1심|항소심|본안|관련 사건|관련 소송|심판", before):
        return True
    return code not in SUPREME_CODES


def pz_build(text, extra_terms=None, keep_public=True, pz=None, places=None):
    """서안 글 → (가명본, PZ). 같은 PZ 를 다시 주면 같은 실체는 같은 가명(문서 사이·반복 사이 일관).
       회차 5O — places(None = 값 칸 r5n.pz.places) 켜면 건물·상호도 「○○식당」 꼴로."""
    pz = pz or PZ(keep_public)
    t = str(text or "")
    if places is None:
        try:
            places = _truthy(r5n_conf("pz").get("places", True))
        except Exception:
            places = True
    for term in sorted({str(x).strip() for x in (extra_terms or []) if str(x).strip()}, key=len, reverse=True):
        pz.alias(term, "지정어" if not _is_name(term) else "인명")
    for m in RE_RRN.finditer(t):
        pz.alias(m.group(0), "주민번호")
    for m in RE_EMAIL.finditer(t):
        pz.alias(m.group(0), "이메일")
    for m in RE_BIZ.finditer(t):
        pz.alias(m.group(0), "사업자번호")
    for m in RE_PHONE.finditer(t):
        pz.alias(m.group(0), "전화")
    for m in RE_ACCT_CTX.finditer(t):
        pz.alias(m.group(2), "계좌")
    for m in RE_ACCT.finditer(t):
        if m.group(0) not in pz._by and not RE_PHONE.fullmatch(m.group(0)):
            pz.alias(m.group(0), "계좌")
    for m in RE_CAR.finditer(t):
        pz.alias(m.group(0), "차량")
    for m in RE_CASENO.finditer(t):
        if _case_is_own(t, m):
            pz.alias(m.group(0), "사건번호")
    for m in RE_ADDR.finditer(t):
        if len(m.group(2).strip()) >= 3:
            pz.alias(m.group(0), "주소", label=re.sub(r"\s+", " ", m.group(1)))
    for rx in (RE_CO, RE_CO2):
        for m in rx.finditer(t):
            nm = (m.group(1) or "").strip()
            whole = m.group(0)
            cut = re.sub(r"(?:으로|에게|에서|과|와|은|는|이|가|을|를|의|에|도|로)$", "", nm) if rx is RE_CO else nm
            if cut != nm and len(cut) >= 2:              # 「주식회사 새봄개발과」 → 「주식회사 새봄개발」(조사 떼기)
                whole, nm = whole[:len(whole) - (len(nm) - len(cut))], cut
            if not nm or nm in ROLE_WORDS or nm in NAME_STOP or any(nm.endswith(w) for w in ROLE_WORDS if len(w) >= 2) \
                    or (keep_public and PUBLIC_RE.search(nm)):
                continue
            if any(whole in r["orig"] for r in pz.rows if r["kind"] == "회사"):
                continue
            a = pz.alias(whole, "회사")
            if len(nm) >= 3 and nm not in pz._by:      # 회사 이름만 따로 쓴 자리도 같은 가명(「새봄개발의 분양 광고」)
                pz.rows.append(dict(orig=nm, alias=a, kind="회사"))
                pz._by[nm] = pz.rows[-1]
    if places:                                          # 회차 5O(5-4) — 건물·상호(회사 뒤 · 인명 앞)
        for m in RE_PLACE.finditer(t):
            pre, suf = m.group(1), m.group(2)
            whole = pre + suf + (m.group(3) + "차" if m.group(3) else "")
            if not _place_ok(pre, suf, keep_public) or any(whole in r["orig"] for r in pz.rows if r["kind"] != "주소"):   # 주소 안 건물도 따로(뒤에 홀로 나오면 가림)
                continue
            pz.alias(whole, "상호", label=suf)
    # 인명 — 역할 낱말 바로 뒤 · 「성명:」 뒤 · 「이름(나이세」 꼴
    role_alt = "|".join(sorted(ROLE_WORDS, key=len, reverse=True))
    for m in re.finditer(r"(?<![가-힣])(" + role_alt + r")\s*\)?\s*(?:[:：]\s*)?(?=([가-힣]{2,4})(?:[\s,.)·(」'\"은는이가을를의에와과도]|$))", t):
        nm = m.group(2)
        if keep_public and re.search(r"(?:시|군|구|도)(?:장|청)?$|장관|청장|교육감|위원|공단|공사|법원|검찰|경찰", nm):
            continue                                   # 공공기관·기관장(춘천시장 등)은 값 칸 keep_public 이면 그대로
        if re.match(r"(?:주식|유한|사단|재단|합자|합명|주식회사)", nm) or any(m.end() < len(t) and t.startswith(c, m.end()) for c in ("(주)", "㈜")):
            continue
        for cand in (nm, nm[:3], nm[:2]):
            if cand in ROLE_WORDS or any(cand.startswith(w) for w in ROLE_WORDS if len(w) >= 2):
                break
            if _is_name(cand) and len(cand) >= 2 and cand[0] in SURNAMES + "".join(s[0] for s in SURNAMES2):
                if len(cand) == 2 and cand != nm and nm[2:] and nm[2:] not in ("은", "는", "이", "가", "을", "를", "의", "에", "와", "과", "도"):
                    continue
                pz.alias(cand, "인명", label=m.group(1))
                break
    for m in re.finditer(r"(?<![가-힣])(?:처|부|모|형|매형|처남|며느리|사위|조카|손자|손녀)\s+([가-힣]{2,4})(?=[\s,.)·(」'\"은는이가을를의에와과도]|$)", t):   # 회차 5O — 「원고의 처 마세린」(한 글자 관계어는 띄어 쓴 뒤 이름만)
        nm = m.group(1)
        for cand in (nm, nm[:3]):
            if _is_name(cand) and cand not in ROLE_WORDS and len(cand) == 3:
                pz.alias(cand, "인명")
                break
    for m in re.finditer(r"(?<![가-힣])([가-힣]{2,4})\s*(?:\(\s*(?:\d{2}\s*세|만\s*\d{2}\s*세|\d{4}\s*\.|\d{6}|남|여)|씨(?=[\s,.은는이가을를의에와과도])|님(?=[\s,.은는이가을를의에와과도]))", t):
        nm = m.group(1)
        for cand in (nm, nm[:3]):
            if _is_name(cand) and cand not in ROLE_WORDS:
                pz.alias(cand, "인명")
                break
    _pz_lists(t, pz)
    return pz_apply(t, pz), pz


def _pz_lists(t, pz):
    """나열 퍼뜨림 — 「최지훈 · 최지영 · 최지수」처럼 가운뎃점·쉼표로 이어진 목록에서 한 항목이 이미 잡힌 이름이면 나머지 세 글자 이름도 잡는다."""
    for _ in range(4):
        new = 0
        for m in re.finditer(r"(?<![가-힣])([가-힣]{3})\s*[·ㆍ,]\s*(?:[가-힣]{1,4}\s)?([가-힣]{3})(?![가-힣])", t):
            a, b = m.group(1), m.group(2)
            ka, kb = a in pz._by, b in pz._by
            for nm, known in ((b, ka), (a, kb)):
                if known and nm not in pz._by and _is_name(nm) and nm not in ROLE_WORDS:
                    pz.alias(nm, "인명")
                    new += 1
        if not new:
            break


def pz_apply(text, pz):
    """원 이름·번호 → 가명(긴 것부터 · 역할 낱말 + 이름 은 「역할 A」 한 번만)."""
    t = str(text or "")
    rows = sorted(pz.rows, key=lambda r: len(r["orig"]), reverse=True)
    for r in rows:
        o, a = r["orig"], r["alias"]
        if r["kind"] == "인명":
            if " " in a:
                role = a.split(" ")[0]
                for rw in dict.fromkeys([k for k, v in ROLE_LABEL.items() if v == role] + [role]):
                    t = re.sub(r"(?<![가-힣])" + re.escape(rw) + r"\s*" + re.escape(o), a, t)
            t = re.sub(r"(?<![가-힣])" + re.escape(o), a, t)       # 이름은 낱말 머리에서만(「이민」이 「이민법」 안에서 가려지지 않게 — 뒤는 조사가 붙는다)
        else:
            t = t.replace(o, a)
    return _josa_fix(t, {r["alias"] for r in pz.rows})


JOSA = (("은", "는"), ("이", "가"), ("을", "를"), ("과", "와"), ("으로", "로"))


def _has_batchim(ch):
    """끝 글자 받침 — 한글은 음절표로 · 영문 대문자 가명(A·B …)은 읽는 소리(L·M·N·R 만 받침)."""
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    return ch.upper() in "LMNR"


def _josa_fix(t, aliases):
    """가명 바로 뒤에 붙은 조사를 가명의 받침에 맞춘다(「한지수는」 → 「갑는」 → 「갑은」 · 8788 C3 실측). 괄호로 끝나는 가명(〔전화1〕)은 그대로."""
    for a in sorted(aliases, key=len, reverse=True):
        if not a or not re.search(r"[가-힣A-Za-z]$", a):
            continue
        bat = _has_batchim(a[-1])
        for x, y in JOSA:
            want, other = (x, y) if bat else (y, x)
            if x == "으로":                                 # 「ㄹ」 받침은 「로」 — 가명에 드묾 · 받침 있으면 「으로」
                t = re.sub(re.escape(a) + r"(으로|로)(?![가-힣])", lambda m: a + ("으로" if bat else "로"), t)
                continue
            t = re.sub(re.escape(a) + re.escape(other) + r"(?=[\s,.)」』·:;!?]|$)", a + want, t)
    return t


def pz_restore(text, pz):
    """가명 → 원 이름(읽기용 — 역할 가명 「원고 A」는 「원고 김OO」 꼴로 되돌린다 · 바이트 같은 복원을 약속하지 않는다)."""
    t = str(text or "")
    for r in sorted(pz.rows, key=lambda r: len(r["alias"]), reverse=True):
        a = r["alias"]
        if r["kind"] == "인명" and " " in a:
            t = re.sub(re.escape(a) + r"(?![A-Za-z0-9])", a.split(" ")[0] + " " + r["orig"], t)
        elif r["kind"] == "주소" and " 〔" in a:
            t = t.replace(a, r["orig"])
        else:
            t = re.sub(re.escape(a) + (r"(?![A-Za-z0-9])" if re.search(r"[A-Za-z0-9]$", a) else ""), r["orig"], t)
    return t


def pz_residual(text, pz=None):
    """원 목록 밖의 잔여 번호 꼴(주민번호·전화·이메일·사업자번호) — 가명화를 빠져나간 것. 인명은 잔여 꼴을 세지 않는다(오탐)."""
    out = []
    for kind, rx in (("주민번호", RE_RRN), ("전화", RE_PHONE), ("이메일", RE_EMAIL), ("사업자번호", RE_BIZ)):
        for m in rx.finditer(text or ""):
            out.append(dict(kind=kind, text=m.group(0)))
    return out


def pz_leaks(text, originals):
    """나가는 글에 원 이름·번호가 남았나 → 남은 원어 목록(0 이어야 보냄)."""
    t = text or ""
    return [o for o in originals if o and o in t]


def pz_overmask(orig, masked):
    """지나친 가림 — 원문의 조문 번호·법원명·날짜가 가명본에서 사라진 수."""
    out = {}
    for nm, rx in (("조문", ARTICLE_RE), ("법원명", COURT_RE), ("날짜", DATE_RE)):
        a = [re.sub(r"\s+", "", x) for x in rx.findall(orig or "")]
        b = [re.sub(r"\s+", "", x) for x in rx.findall(masked or "")]
        miss = 0
        for x in set(a):
            miss += max(0, a.count(x) - b.count(x))
        out[nm] = miss
    return out


# ------------------------------------------------------------------ 나가는 글 감시 — 엔진 함수 감싸개(앱이 ask_* 를 감싼다)
GUARD = {}              # 등록 키 → dict(orig=[…], aliases=[…], checked=0, blocked=[…])
GUARD_LOCK = threading.Lock()


def guard_register(key, pz):
    with GUARD_LOCK:
        GUARD[key] = dict(orig=[o for o in pz.originals() if len(o) >= 2], aliases=[r["alias"] for r in pz.rows], checked=0, blocked=[])


def guard_unregister(key):
    with GUARD_LOCK:
        return GUARD.pop(key, None)


_GUARD_TL = threading.local()          # 회차 5O — 지금 이 스레드가 부르는 Legal 질의(CL._call 이 표시)


def guard_check(prompt):
    """→ (막을 등록 키 목록, 원어 목록). 등록부가 비면 ([], []) — 지금 동작 그대로.
       회차 5O — 등록부는 프로세스 하나라 다른 질의(Legal 아님)의 글까지 막던 것(8788 측정 실측 — 「지위를」이 인명으로 잡힌 사안이 다른 질의 종합을 막음):
       그 Legal 질의의 호출(스레드 표시) 이거나 그 질의의 가명이 들어 있는 글만 대조한다."""
    if not GUARD:
        return [], []
    hit_keys, hits = [], []
    cur = getattr(_GUARD_TL, "key", None)
    with GUARD_LOCK:
        for k, g in GUARD.items():
            mine = any(a in prompt for a in g["aliases"][:200]) if g["aliases"] else False
            if cur != k and not mine:
                continue
            lk = pz_leaks(prompt, g["orig"])
            if mine or lk:
                g["checked"] += 1
            if lk:
                g["blocked"].append(dict(at=datetime.datetime.now().isoformat(timespec="seconds"), n=len(lk), kinds=len(lk)))
                hit_keys.append(k)
                hits.extend(lk)
    return hit_keys, hits


def guard_fn(fn, key):
    """엔진 함수 감싸개 — 등록부가 비어 있으면 그대로 부른다(바이트 같은 동작). 원어가 남은 글이면 부르지 않는다."""
    def wrapped(q, t, c=None):
        if GUARD:
            ks, hits = guard_check(q if isinstance(q, str) else str(q))
            if ks:
                try:
                    A("_log")(f"[가명화 누락] {key} 호출 안 함 — 원어 {len(hits)}건(목록은 남기지 않음)")
                except Exception:
                    pass
                return False, f"[가명화 누락 — 호출 안 함 · 원 이름·번호 {len(hits)}건이 나가는 글에 남음]"
        return fn(q, t, c)
    wrapped.__wrapped__ = fn
    wrapped.__name__ = getattr(fn, "__name__", "ask")
    return wrapped


def restore_save(pz, tag):
    """복원표 → Drive 밖 로컬(원자 쓰기). 반환 경로."""
    root = local_root()
    if _ce().in_drive(root):
        raise ValueError("복원표 자리가 Drive 안 — 값 칸 r5n.pz.restore_root 를 Drive 밖으로")
    d = os.path.join(root, tag)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "restore.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(pz.to_json(), fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return p


def restore_load(path):
    with open(path, encoding="utf-8") as fh:
        return PZ.from_json(json.load(fh))


# ================================================================== 입구 — api_ask 고리
FORMS = {"civil": ("원고", "피고"), "criminal": ("검사", "피고인(변호인)"), "admin": ("원고", "피고(행정청)")}
FORM_ALIAS = {"민사": "civil", "civil": "civil", "형사": "criminal", "criminal": "criminal", "행정": "admin", "admin": "admin",
              "스포츠": "civil", "sports": "civil"}
SIDE_ALIAS = {"원고": "P", "검사": "P", "청구인": "P", "신청인": "P", "plaintiff": "P", "prosecutor": "P", "p": "P",
              "피고": "D", "피고인": "D", "변호인": "D", "피청구인": "D", "피신청인": "D", "defendant": "D", "defense": "D", "d": "D",
              "양쪽": "both", "both": "both", "": "both"}


def kind_legal(job_or_d):
    return str((job_or_d or {}).get("kind_used") or "") == KIND


def _lg(d):
    """호출 몸통의 legal 칸 — d['legal'] dict 또는 위 칸(form·side·repeats·instance·legal_mode·pseudo …)."""
    g = dict(d.get("legal") or {}) if isinstance(d.get("legal"), dict) else {}
    for k in ("form", "side", "repeats", "instance", "legal_mode", "track", "pseudo", "pz_terms", "panel", "review_as", "keep_public", "unattended"):
        if k in d and k not in g:
            g[k] = d[k]
    if "legal_mode" in g and "mode" not in g:
        g["mode"] = g.pop("legal_mode")
    if "track" in g and "mode" not in g:              # 화면 몸통은 「track」(trial|review) — 5B 「go() 에 mode 칸 없음」 회귀와 겹치지 않게
        g["mode"] = g.pop("track")
    return g


def estimate(repeats, appeal, reply=False, mode="trial"):
    """좌석 호출 수·소요(첫 실행 계산값) — 쟁점 1 + 반복마다 [공방 1회 2 + 증명책임·석명 1 + 공방 2회 2 + 판결 3] + 항소심 [항소이유 1 (+답변 1) + 판결 3] + 정리 1."""
    if mode == "review":
        return dict(calls=3, line="서면 검토(M3·M7·M9 그대로) — 좌석 호출 약 3 · 약 5~15분")
    per = 8 + ((4 + (1 if reply else 0)) if appeal else 0)
    calls = 1 + repeats * per + 1
    stages = 1 + (5 + (2 if appeal else 0)) * max(1, (repeats + 1) // 2) + 1
    sec = int(r5n_conf("legal").get("sec_per_stage") or 180)
    lo, hi = stages * sec * 0.6 / 60, stages * sec * 1.4 / 60
    return dict(calls=calls, line=f"모의재판 반복 {repeats} · {'1심+항소심' if appeal else '1심만'} — 좌석 호출 약 {calls} · 약 {round(lo)}~{round(hi)}분"
                                  f"(첫 실행 — 계산값)", stages=stages)


def prepare(d, kinfo):
    """api_ask 고리 — legal 몸통 검사 · 가명화(외부 좌석에 보내기 전) · 편성. → (몸통, 정보). legal 아니면 (d, {})."""
    if str((kinfo or {}).get("kind_used") or "") != KIND:
        return d, {}
    g = _lg(d)
    c = r5n_conf("legal")
    mode = str(g.get("mode") or c.get("mode") or "trial").strip().lower()
    if mode not in ("trial", "review"):
        raise ValueError("legal.mode 는 trial(모의재판) · review(서면 검토)")
    form = FORM_ALIAS.get(str(g.get("form") or "civil").strip().lower(), "")
    if not form:
        raise ValueError("legal.form 은 civil(민사) · criminal(형사) · admin(행정)")
    side = SIDE_ALIAS.get(str(g.get("side") or "").strip().lower(), "")
    if not side:
        raise ValueError("legal.side 는 원고·피고·검사·변호인·양쪽 중 하나")
    try:
        rep = int(g.get("repeats") or c.get("repeats") or 3)
    except (TypeError, ValueError):
        raise ValueError("legal.repeats 는 정수")
    rep = max(1, min(int(c.get("repeats_max") or 5), rep))
    inst = str(g.get("instance") or "").strip().lower()
    feats = dict(d.get("features") or {}) if isinstance(d.get("features"), dict) else {}
    if inst in ("first", "1심", "1"):
        feats["appeal"] = False
    elif inst in ("appeal", "항소심", "2"):
        feats["appeal"] = True
    pseudo = g.get("pseudo")
    _pz_dflt = _x_val("legal", "pseudo_default", default=True)            # 회차 5S — 가명화 기본값(사용자 12-18: 끔 · 값 칸 r5s.legal.pseudo_default · 5S 끔 = 5N 그대로 켬)
    _pz_asked = pseudo not in (None, "")
    pseudo = _truthy(_pz_dflt) if not _pz_asked else _truthy(pseudo)
    info = dict(kind=KIND, mode=mode, form=form, side=side, repeats=rep, pseudo=pseudo,
                panel=str(g.get("panel") or c.get("panel") or "rotate"), unattended=_truthy(g.get("unattended")))
    if info["panel"] not in ("rotate", "allow"):
        raise ValueError("legal.panel 은 rotate · allow")
    out = dict(d)
    if mode == "trial":
        out.pop("_kind_role", None)                # 모의재판은 단계마다 자기 역할 지시문 · 서면 검토는 종류 역할 1줄 + 모드(M3·M7·M9) 역할 그대로
    if feats:
        out["features"] = feats
    q = str(out.get("question") or "")
    if not pseudo and not _truthy(_pz_dflt):
        info["pz_default_off"] = True                                    # 회차 5S — 기본이 끔이면 이유를 묻지도 경고하지도 않는다(가명화는 pseudo=true 로 켠다)
    elif not pseudo and not g.get("pseudo_off_reason"):
        info["pz_off_note"] = "가명화 끔 — 부른 쪽이 명시(이유 없음)"
    elif not pseudo:
        info["pz_off_note"] = "가명화 끔 — 부른 쪽 이유: " + str(g.get("pseudo_off_reason"))[:120]
    texts = []
    if mode == "trial":
        for f in out.get("files") or []:          # 모의재판 첨부 = 서안에 붙임(가명본만)
            try:
                t, err, _i = _cm().cached_extract(str(f), 60000, False)
                if t:
                    texts.append((os.path.basename(str(f)), t))
            except Exception:
                pass
        out.pop("files", None)
    pz = None
    if pseudo:
        keep = r5n_conf("pz").get("keep_public", True) if g.get("keep_public") is None else _truthy(g.get("keep_public"))
        terms = [str(x) for x in (g.get("pz_terms") or []) if str(x).strip()] if isinstance(g.get("pz_terms"), list) else []
        q2, pz = pz_build(q, terms, keep)
        tx2 = []
        for nm, t in texts:
            t2, pz = pz_build(t, None, keep, pz)
            tx2.append((nm, t2))
        q2 = pz_apply(q, pz)                      # 첨부에서 새로 잡힌 이름까지 서안에 다시 적용(문서 사이 일관)
        texts = [(nm, pz_apply(t, pz)) for nm, t in tx2]
        if mode == "review" and (out.get("files") or out.get("folder")):
            out["files"], info["pz_files"] = _pz_files(out.get("files") or [], out.get("folder") or "", pz)
            out.pop("folder", None)
        out["question"] = q2
        tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + hashlib.sha1(os.urandom(8)).hexdigest()[:6]
        info["restore_path"] = restore_save(pz, tag)
        info["pz_n"] = len(pz.rows)
        info["pz_kinds"] = {}
        for r in pz.rows:
            info["pz_kinds"][r["kind"]] = info["pz_kinds"].get(r["kind"], 0) + 1
        info["pz_tag"] = tag
        info["_pz"] = pz
        lk = pz_leaks(q2 + "".join(t for _, t in texts), pz.originals())
        info["pz_leak_prepare"] = len(lk)
        info["pz_residual"] = len(pz_residual(q2 + "".join(t for _, t in texts)))
    if texts:
        out["question"] = out["question"] + "".join(f"\n\n[첨부 — {nm}]\n{t}" for nm, t in texts)
    if mode == "review":
        rv = str(g.get("review_as") or "").upper() or ("M3" if (out.get("files") or out.get("folder")) else str(c.get("review_default") or "M7"))
        if rv not in ("M3", "M7", "M9"):
            raise ValueError("legal.review_as 는 M3 · M7 · M9")
        if rv in ("M3", "M9") and not out.get("files"):
            raise ValueError(f"서면 검토 {rv} 는 files 가 필요 — 서안만이면 M7")
        if (kinfo.get("applied") or {}).get("mode") or not out.get("mode"):
            out["mode"] = rv
        if (kinfo.get("applied") or {}).get("engines"):
            out.pop("engines", None)
        if rv == "M7":
            out["verify"] = True
        info["review_as"] = out["mode"]
        info["estimate"] = estimate(rep, False, mode="review")
    else:
        ap = r5n_on(dict(features=out.get("features") or {}, mode="M2"), "appeal")
        rp = r5n_on(dict(features=out.get("features") or {}, mode="M2"), "appeal_reply")
        info.update(appeal=ap, appeal_reply=rp, estimate=estimate(rep, ap, rp))
        lim = dict(out.get("limits") or {}) if isinstance(out.get("limits"), dict) else {}
        if not lim.get("seat_calls"):
            lim["seat_calls"] = info["estimate"]["calls"] + 4
            out["limits"] = lim
        info["tempers"] = list(c.get("tempers") or [])
    return out, info


def _pz_files(files, folder, pz):
    """서면 검토의 첨부 → 가명본(Drive 밖 로컬 · .md) 경로 목록."""
    srcs = list(files)
    if folder and os.path.isdir(folder):
        for n in sorted(os.listdir(folder))[:40]:
            p = os.path.join(folder, n)
            if os.path.isfile(p):
                srcs.append(p)
    root = os.path.join(local_root(), "_files", datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + hashlib.sha1(os.urandom(6)).hexdigest()[:6])
    os.makedirs(root, exist_ok=True)
    out = []
    for i, f in enumerate(srcs, 1):
        try:
            t, err, _i = _cm().cached_extract(str(f), 400000, False)
        except Exception as e:
            t, err = "", type(e).__name__
        if not t:
            raise ValueError(f"서면 검토 첨부를 글로 못 읽음(가명화 불가 — 보내지 않음): {os.path.basename(str(f))} {err or ''}".strip())
        _t2, pz = pz_build(t, None, pz.keep_public, pz)
        p = os.path.join(root, f"doc{i}_pz.md")
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(pz_apply(t, pz))
        out.append(p)
    return out, dict(n=len(out), at=root)


def attach(job, info):
    """api_ask 고리(job 생성 뒤 · 스레드 시작 전) — 감시 등록 · job 칸."""
    pz = info.pop("_pz", None)
    job["_legal"] = info
    job["_legal_pz"] = pz
    if pz is not None and pz.rows:
        guard_register(job["id"], pz)
    if info.get("mode") == "trial":
        job["legal_stage"] = "대기"


def worker_of(job):
    """legal 모의재판이면 전용 작업 스레드 · 서면 검토는 None(지금 모드 길 그대로)."""
    return legal_worker if (kind_legal(job) and (job.get("_legal") or {}).get("mode") == "trial") else None


# ================================================================== 역할 배정 · 회전 (STEP 1-3 ⑦ · 3-4)
def assign(seats, repeats, policy="rotate", tempers=None, company=None):
    """→ [dict(r, P, D, judges, presiding, overlap, tempers, app_judges, app_presiding, app_overlap)].
       재판부 3인은 서로 다른 회사(좌석 4개면 겹침 1자리는 피할 수 없다) · rotate = 겹친 재판관을 양쪽에 번갈아 · 겹친 재판관은 재판장을 맡지 않는다."""
    company = company or (lambda k: _cm().company_of(k))
    tempers = list(tempers or R5N_DEFAULT["legal"]["tempers"])
    ss = list(dict.fromkeys(seats))
    n = len(ss)
    if n < 2:
        raise ValueError("모의재판은 좌석 2개 이상")
    out = []
    for r in range(repeats):
        if policy == "allow":
            P, D = ss[0], ss[1]
        else:
            P, D = ss[r % n], ss[(r + 1) % n]
        others = [s for s in ss if s not in (P, D)]
        if policy == "allow":
            ov = P
        else:
            ov = D if r % 2 == 0 else P
        J = _panel(others, ov, P, D, company)
        ov_real = [j for j in J if company(j) in (company(P), company(D))]
        pres = next((j for j in J if j not in ov_real), J[0])
        tp = [tempers[(r + i) % len(tempers)] for i in range(len(J))]
        ov2 = P if ov == D else D
        JA = _panel(others, ov2, P, D, company)
        ov2_real = [j for j in JA if company(j) in (company(P), company(D))]
        pres2 = next((j for j in JA if j not in ov2_real and j != pres), next((j for j in JA if j not in ov2_real), JA[0]))
        out.append(dict(r=r + 1, P=P, D=D, judges=J, presiding=pres, overlap=ov_real, tempers=tp,
                        app_judges=JA, app_presiding=pres2, app_overlap=ov2_real,
                        app_tempers=[tempers[(r + i + 1) % len(tempers)] for i in range(len(JA))]))
    return out


def _panel(others, ov, P, D, company):
    J = []
    for s in others:
        if company(s) not in [company(x) for x in J]:
            J.append(s)
    for s in (ov, D if ov == P else P):
        if len(J) >= 3:
            break
        if company(s) not in [company(x) for x in J]:
            J.append(s)
    if len(J) < 3:                                 # 좌석이 모자라면 회사 겹침을 허용(그 사실은 overlap 으로 남음)
        for s in others + [ov]:
            if len(J) >= 3:
                break
            if s not in J:
                J.append(s)
    return J[:3]


# ================================================================== 프롬프트
def _side_ko(form, s):
    a, b = FORMS[form]
    return a if s == "P" else b


def _x_val(*path, default=None):
    """회차 5S 값 칸(r5s) — 모듈이 없거나 전체 스위치가 꺼져 있으면 default(5N 동작 그대로)."""
    try:
        import council_expert
        return council_expert.val(*path, default=default)
    except Exception:
        return default


def _xb(job, stage):
    """회차 5S — 이 사건 꼴·단계의 전문가 기준 + 법률 분야 점검(팩 없음·끔 = '')."""
    try:
        import council_expert
        return council_expert.job_block(job, KIND, stage)
    except Exception:
        return ""


def _hdr(job, stage=""):
    lg = job.get("_legal") or {}
    form = lg.get("form") or "civil"
    xb = _xb(job, stage) if stage else ""
    return (f"[합의부 Legal — 모의재판 · {'민사' if form == 'civil' else '형사' if form == 'criminal' else '행정'}]\n"
            + ("" if lg.get("pz_default_off") else                         # 회차 5S — 가명화하지 않은 서안에는 가명 안내 줄을 싣지 않는다
               "★서안의 가명(원고 A·피고 B·갑·을·가회사·〔주소1〕 등)은 그대로 쓴다 — 실제 이름을 추측하지 않는다.\n") +
            "★근거 꼬리표: 주장마다 「〔근거: 민법 제543조〕」·「〔근거: 대법원 2010. 11. 11. 선고 2010다26769 판결〕」 꼴. 확실하지 않은 판례·조문은 쓰지 말고 "
            "「〔근거: 없음 — 법리 주장〕」으로 적는다(기억으로 사건번호·조문 번호를 지어내지 않는다 — 서기가 기계로 대조해 통과 못 한 근거는 판결에서 지운다).\n"
            "★서안에 없는 사실을 만들지 않는다 — 필요한 사실은 「입증 계획」·「석명 요청」으로 적는다.\n"
            + (xb + "\n" if xb else ""))


def _q(job):
    return str(job.get("question") or "")


def issues_prompt(job):
    return (_hdr(job, "issues") + "너는 이 사건 재판부의 재판장이다. 변론 전 쟁점 정리를 한다.\n"
            "1. 「## 쟁점표」 표 | 번호 | 쟁점 | 요건사실 | 증명책임(누가) | — 쟁점 3~7개 · 번호는 1부터.\n"
            "2. 「## 양쪽 확인 사항」 — 원고(검사)·피고(피고인) 각각에게 확인할 점 2~4개.\n결론·승패를 미리 말하지 않는다.\n\n[서안]\n" + _q(job))


def brief_prompt(job, cfg, side, rnd, issues_md, opp1="", mid=""):
    form = (job.get("_legal") or {}).get("form") or "civil"
    me, you = _side_ko(form, side), _side_ko(form, "D" if side == "P" else "P")
    head = _hdr(job, "brief") + f"너는 이 사건 {me}의 소송대리인(형사면 검사 또는 변호인)이다. 네 편에 가장 유리하게, 그러나 사실을 지어내지 말고 쓴다.\n"
    if rnd == 1:
        body = ("[서면 공방 1회 — 주장]\n「## 주장 요지」(3~6줄) → 「## 쟁점별 주장」 표 | 쟁점 번호 | 주장 | 근거 꼬리표 | 증거 | → 「## 입증 계획」.\n")
        return head + body + f"\n[쟁점표 — 재판부]\n{issues_md}\n\n[서안]\n{_q(job)}"
    body = ("[서면 공방 2회 — 반박 · 석명 답 · 변론]\n「## 반박」(상대 주장 쟁점별) → 「## 증거 인부」 표 | 상대 증거 | 인정/부인/모름 | 이유 | → "
            "「## 석명 사항에 대한 답」 → 「## 상대의 가장 센 반대 논증과 그에 대한 답」(상대가 쓸 수 있는 가장 강한 논증을 먼저 정직하게 적고 답한다).\n")
    return head + body + (f"\n[쟁점표]\n{issues_md}\n\n[재판부 — 증명책임 표 · 석명]\n{mid}\n\n[상대({you}) 1회 서면]\n{opp1[:16000]}\n\n[서안]\n{_q(job)}")


def mid_prompt(job, issues_md, b1p, b1d):
    form = (job.get("_legal") or {}).get("form") or "civil"
    return (_hdr(job, "mid") + "너는 재판장이다. 양쪽 1회 서면을 읽고 변론 준비를 한다.\n"
            "1. 「## 증명책임 표」 | 요건사실 | 누가 증명 | 낸 증거 | 다툼(있음/없음 + 한 줄) |\n"
            f"2. 「## 석명 사항」 — {_side_ko(form, 'P')}에게 · {_side_ko(form, 'D')}에게 각 1~3개(번호).\n"
            "3. 「## 양쪽의 가장 센 논증」 — 각 편 1줄씩(재판부가 본 가장 강한 논거).\n결론·승패를 말하지 않는다.\n\n"
            f"[쟁점표]\n{issues_md}\n\n[{_side_ko(form, 'P')} 1회 서면]\n{b1p[:14000]}\n\n[{_side_ko(form, 'D')} 1회 서면]\n{b1d[:14000]}\n\n[서안]\n{_q(job)}")


CONCL_WORDS = {"civil": "원고 승 | 원고 일부 승 | 피고 승 | 각하", "admin": "원고 승 | 원고 일부 승 | 피고 승 | 각하",
               "criminal": "유죄 | 일부 유죄 | 무죄"}


def judge_prompt(job, temper, issues_md, mid, briefs, ledger_md, appeal_ctx=""):
    form = (job.get("_legal") or {}).get("form") or "civil"
    pa, pb = _side_ko(form, "P"), _side_ko(form, "D")
    return (_hdr(job, "judge") + f"너는 이 사건 재판부의 판사다(성향: {temper}). 다른 판사와 상의하지 않고 혼자 판결한다.\n"
            "★판결 이유에는 아래 검증대장에서 「통과」한 조문·판례만 근거로 쓴다 — 통과 못 했거나 대장에 없는 사건번호·조문 번호는 쓰지 않는다(서기가 기계로 지운다).\n"
            "★승소 가능성·확률은 쓰지 않는다.\n"
            f"출력: 「## 주문」 → 「## 쟁점별 판단」 표 | 쟁점 번호 | 판단 | 이긴 쪽({pa}/{pb}) | 근거 | → 「## 이유」 → 맨 끝 한 줄 「결론: <{CONCL_WORDS[form]}>」.\n"
            + (f"\n[항소심 — 아래 1심 판결들과 항소이유를 보고 판결한다 · 결론 줄은 사건 자체의 결론으로]\n{appeal_ctx}\n" if appeal_ctx else "")
            + f"\n[쟁점표]\n{issues_md}\n\n[증명책임 표 · 석명]\n{mid}\n\n[서면 공방 — 양쪽 1·2회]\n{briefs}\n\n[검증대장]\n{ledger_md}\n\n[서안]\n{_q(job)}")


def appeal_prompt(job, side, judgments_md):
    form = (job.get("_legal") or {}).get("form") or "civil"
    return (_hdr(job, "appeal") + f"너는 1심에서 진 {_side_ko(form, side)}의 대리인이다. 「## 항소이유」를 쓴다 — 1심 다수 의견의 사실인정·법리 잘못을 "
            "쟁점 번호별로 짚고 소수 의견이 있으면 활용한다. 새 사실을 지어내지 않는다.\n\n"
            f"[1심 판결들]\n{judgments_md[:24000]}\n\n[서안]\n{_q(job)}")


def reply_prompt(job, side, appeal_md):
    form = (job.get("_legal") or {}).get("form") or "civil"
    return (_hdr(job, "reply") + f"너는 피항소인 {_side_ko(form, side)}의 대리인이다. 아래 항소이유에 「## 답변」을 쓴다(쟁점 번호별).\n\n[항소이유]\n{appeal_md[:16000]}\n\n[서안]\n{_q(job)}")


def synth_prompt(job, digest):
    lg = job.get("_legal") or {}
    form = lg.get("form") or "civil"
    side = lg.get("side") or "both"
    who = (f"{_side_ko(form, side)} 편" if side in ("P", "D") else f"{_side_ko(form, 'P')}·{_side_ko(form, 'D')} 양쪽")
    return (_hdr(job, "synth") + f"너는 서기다. 모의재판 기록 요약을 보고 {who}의 대응전략을 정리한다.\n"
            "★「승소 가능성」·「이길 확률」·「승소율」 같은 말을 쓰지 않는다 — 모의재판 분포는 실제 승소 가능성이 아니다.\n"
            "★근거 꼬리표는 검증대장에서 통과한 것만 옮긴다.\n"
            + ("★모의재판 안에서 좌석이 지어낸 사실·절차(공소장 변경 · 예비적 청구·공소사실 추가 · 증인 신문 · 상대가 냈다고 가정한 증거 등)는 "
               "서안에 없으면 「(모의재판 가정)」을 붙이고 실제로 있었던 일처럼 쓰지 않는다(5N 채점 — 정확 항목 감점 원인).\n"
               if r5n_on(job, "assume_mark") else "")      # 회차 5O(5-1) — 값 칸 assume_mark(기본 켬 = 5N 그대로)
            + 
            f"출력(이 세 절만): 「## 1. 결론」 — {who}의 최선 대응전략 3~5줄(양쪽이면 편마다 2~3줄) · "
            "「## 3. 쟁점별 표」 | 번호 | 쟁점 | 우리 약점 | 상대의 가장 센 공격 | (번호는 쟁점표 번호 그대로) · "
            "「## 4. 보강할 증거」 | 무엇 | 왜 | 어느 쟁점 |.\n" + _date_block(job) + "\n[모의재판 기록 요약]\n" + digest)


def _date_block(job):
    """회차 5P(STEP 3) — 서안 날짜 표(값 칸 r5p.date_table · 끄거나 날짜 2개 미만 = 빈 글 = 5O 지시문과 바이트 같음)."""
    try:
        import council_dates as CD
        return CD.block(job)
    except Exception:
        return ""


# ================================================================== 파싱 · 검증대장 · 지우기
_CONCL = re.compile(r"(?m)^\s*\**\s*결론\s*\**\s*[:：]\s*\**\s*(원고\s*일부\s*승|원고\s*승|피고\s*승|각하|일부\s*유죄|유죄|무죄|항소\s*기각|청구\s*기각|청구\s*인용)")


def parse_concl(text):
    """판결 끝 「결론: …」 → ('P'|'D'|'Ppart'|None, 원문)."""
    ms = list(_CONCL.finditer(text or ""))
    if not ms:
        return None, ""
    w = re.sub(r"\s+", " ", ms[-1].group(1)).strip()
    if w in ("원고 승", "유죄", "청구 인용"):
        return "P", w
    if w in ("원고 일부 승", "일부 유죄"):
        return "Ppart", w
    if w in ("피고 승", "무죄", "각하", "청구 기각"):
        return "D", w
    return None, w


def parse_issue_votes(text, form):
    """「## 쟁점별 판단」 표 → {쟁점 번호: 'P'|'D'}."""
    pa, pb = _side_ko(form, "P"), _side_ko(form, "D")
    out = {}
    for cells in _cm().table_rows(text or ""):
        if len(cells) < 3 or not re.match(r"^\s*\d+", cells[0]):
            continue
        no = int(re.match(r"^\s*(\d+)", cells[0]).group(1))
        w = cells[2]
        if re.search(r"원고|검사|청구인", w) and not re.search(r"피고", w):
            out[no] = "P"
        elif re.search(r"피고|변호|각하|기각|무죄", w):
            out[no] = "D"
        elif pa in w:
            out[no] = "P"
        elif pb in w:
            out[no] = "D"
    return out


def parse_issues(md):
    rows = []
    for cells in _cm().table_rows(md or ""):
        if len(cells) >= 2 and re.match(r"^\s*\d+\s*$", cells[0]):
            rows.append(dict(no=int(cells[0]), issue=cells[1], req=cells[2] if len(cells) > 2 else "", burden=cells[3] if len(cells) > 3 else ""))
    return rows


TAG_RE = re.compile(r"〔\s*근거\s*[:：]\s*([^〕]{2,200})〕")


def cite_items(text):
    """글의 근거 — 사건번호(판례) · 조문 → 항목 목록(key 로 중복 제거)."""
    cm = _cm()
    out, seen = [], set()
    for no in A("extract_case_numbers")(text or ""):
        k = ("판례", no)
        if k not in seen:
            seen.add(k)
            out.append(dict(type="사건번호", key=no, text=no))
    for m, law, cands in cm.statute_hits(text or ""):
        if not law or law in ("같은 법", "동법", "이 법", "법") or (law in ("법률", "령", "규칙") and len(cands) < 2):
            continue
        ver = cm.CLAW.marker(text or "", m.start(), m.end(), law)
        k = ("조문", cm._norm_law(law), int(m.group(4)), int(m.group(5)) if m.group(5) else None) + ((cm.CLAW.ver_label(ver),) if ver else ())
        if k not in seen:
            seen.add(k)
            out.append(dict(type="조문", text=m.group(0).strip(), law=law, art=int(m.group(4)),
                            branch=int(m.group(5)) if m.group(5) else None, law_cands=cands, key=k, ver=ver))
    return out


def verify_items(job, items, cache):
    """검증대장 — 판례(법제처 사건번호 조회) · 조문(DRF 현행 실재). 결과는 cache[key] = PASS|FAIL|미검증 + 메모."""
    cm = _cm()
    todo = [it for it in items if str(it["key"]) not in cache]
    if not todo:
        return
    try:
        oc = A("law_oc_value")(job.get("cfg"))
    except Exception:
        oc = ""
    mcpdir = ((job.get("cfg") or {}).get("claude") or {}).get("mcpdir", "")
    cases = [it for it in todo if it["type"] == "사건번호"]
    evs = cm.CLAW.event_dates(job.get("question") or "", int(cm.r5t_conf("law_history").get("event_dates") or 0))
    sts = [dict(it, events=evs) for it in todo if it["type"] == "조문"]        # 회차 5T — 사건 날짜 당시 판과도 대조
    if cases:
        try:
            cm.check_cases(cases, oc, mcpdir)
        except Exception as e:
            for it in cases:
                it.update(machine=None, machine_note=f"조회 예외 {type(e).__name__}")
    if sts and oc:
        try:
            cm.check_statutes(sts, oc, job.setdefault("_legal_stcache", {}))
        except Exception as e:
            for it in sts:
                it.update(machine=None, machine_note=f"조회 예외 {type(e).__name__}")
    for it in cases + sts:
        m = it.get("machine")
        st = "옛 조문" if it.get("old") else "PASS" if m == "PASS" else ("FAIL" if m in ("FAIL", "WARN") else "미검증")
        note = it.get("machine_note") or ("법제처 키 없음 — 조문 검증 불가" if it["type"] == "조문" and not oc else "")
        cache[str(it["key"])] = dict(status=st, type=it["type"], text=it["text"], note=str(note)[:300])


def scrub(text, cache):
    """판결 이유에서 검증 통과 못 한 근거(사건번호·조문)를 지운다 → (새 글, 지운 수)."""
    t = text or ""
    n = 0
    for it in cite_items(t):
        c = cache.get(str(it["key"]))
        if c and c["status"] in ("PASS", "옛 조문"):       # 옛 조문 = 연혁에서 실재 확인(어느 때 법인지는 대장 메모)
            continue
        pat = re.escape(it["text"])
        if it["type"] == "조문":                               # 「상법 제811조」 와 「구 상법 제811조」 는 판정이 따로다 — 서로의 글자를 지우지 않는다
            v = it.get("ver")
            pat = (r"(?<!구)(?<!구 )" if not v else r"(?:(?<=구)|(?<=구 ))" if v["kind"] == "old" else "") + pat
        t, k = re.subn(pat, "〔검증 못 한 근거 — 판결 이유에서 뺌〕", t)
        n += k
    return t, n


PROB_RE = re.compile(r"[^\n.。]*?(?:승소\s*(?:가능성|확률|율)|이길\s*(?:확률|가능성)|패소\s*(?:가능성|확률)|승산(?:은|이)?\s*\d+)[^\n.。]*[.。]?")


def scrub_prob(text):
    t, n = PROB_RE.subn("〔지움 — 모의재판 분포는 실제 승소 가능성이 아님〕", text or "")
    return t, n


def ledger_md(cache, by_side=None):
    by_side = by_side or {}
    rows = sorted(cache.items(), key=lambda x: (x[1]["status"] != "FAIL", x[1]["status"] != "미검증", x[1]["text"]))
    L = ["| 근거 | 종류 | 낸 쪽 | 판정 | 메모 |", "|---|---|---|---|---|"]
    for k, v in rows:
        L.append(f"| {v['text']} | {'판례' if v['type'] == '사건번호' else '조문'} | {by_side.get(k, '')} | "
                 f"{'통과' if v['status'] == 'PASS' else '통과 — 옛 조문(적용 시점 확인)' if v['status'] == '옛 조문' else '없음(틀림)' if v['status'] == 'FAIL' else '미검증'} | {v.get('note', '')} |")
    return "\n".join(L) if len(L) > 2 else "(근거 꼬리표 없음)"


def panel_state(votes, form="civil"):
    """재판관 표결 → 합의 꼴(다수결 결론 아님 — 갈리면 다수·소수를 그대로). form = 편 이름(형사 = 검사·피고인).
       판정 못 한 판사(호출 실패·결론 줄 없음 = None)가 있으면 「전원」이라 하지 않고 「판정 못 함 n」을 붙인다(8789 세션 실측 — 1표를 「전원」으로 적음)."""
    ps, ds = FORMS.get(form) or FORMS["civil"]             # 편 이름 정본 = FORMS(dist_md 가 이 이름을 그대로 쓴다)
    vs = [v for v in votes if v]
    miss = len(votes) - len(vs)
    p = sum(1 for v in vs if v in ("P", "Ppart"))
    d = sum(1 for v in vs if v == "D")
    x = sum(1 for v in vs if v == "Ppart")
    if not vs:
        return dict(label="판정 없음", unanimous=False, p=0, d=0, part=0, split=False, lean=None, missing=miss)
    tail = f" · 판정 못 함 {miss}" if miss else ""
    if d == 0:
        lab = (f"전원 {ps} 쪽" if not miss else f"{ps} 쪽 {p}") + (f"(일부 {x})" if x else "") + tail
        return dict(label=lab, unanimous=not miss, p=p, d=0, part=x, split=False, lean="P", missing=miss)
    if p == 0:
        return dict(label=(f"전원 {ds} 쪽" if not miss else f"{ds} 쪽 {d}") + tail, unanimous=not miss, p=0, d=d, part=0, split=False, lean="D", missing=miss)
    return dict(label=f"갈림({ps} 쪽 {p} · {ds} 쪽 {d}){tail}", unanimous=False, p=p, d=d, part=x, split=True,
                lean="P" if p > d else "D" if d > p else None, missing=miss)


# ================================================================== 작업 스레드 (STEP 1)
STAGES = ("① 쟁점 정리", "② 서면 공방 1회", "③ 증거 인부·증명책임 표 · ④ 석명", "② 서면 공방 2회 · ④ 변론(가장 센 반대 논증)",
          "⑤ 검증대장", "⑥ 판결(재판부 3인 · 합의)", "⑦ 항소", "⑦ 항소심 판결", "정리")


def _stage(job, name, r=None):
    job["legal_stage"] = name + (f" · 반복 {r}/{(job.get('_legal') or {}).get('repeats')}" if r else "")
    job.setdefault("_legal_trace", []).append(dict(stage=name, r=r, at=round(time.time(), 1)))


def _call(job, key, prompt, phase, label):
    """좌석 호출 — 같은 좌석은 한 번에 하나(값 칸) · 나가는 글 가명화 대조(0 이어야 보냄)."""
    pz = job.get("_legal_pz")
    lg = job["_legal"]
    if pz is not None and pz.rows:
        lk = pz_leaks(prompt, pz.originals())
        lg["sent_checked"] = lg.get("sent_checked", 0) + 1
        if lk:
            lg.setdefault("blocked", []).append(dict(seat=key, phase=phase, n=len(lk)))
            return False, "[가명화 누락 — 호출 안 함]", {}
    if job.get("cancel"):
        return False, "[중지]", {}
    lock = None
    if _truthy(r5n_conf("legal").get("per_seat_serial", True)):
        with A("LOCK"):
            lock = job.setdefault("_legal_locks", {}).setdefault(key, threading.Lock())
    _GUARD_TL.key = job.get("id")                       # 회차 5O — 감시를 이 질의 등록부로 좁힌다
    try:
        if lock:
            with lock:
                return _ce().seat(job, key, prompt, phase, label)
        return _ce().seat(job, key, prompt, phase, label)
    finally:
        _GUARD_TL.key = None


def _par(fns):
    res = [None] * len(fns)

    def run(i, f):
        try:
            res[i] = f()
        except Exception as e:
            res[i] = (False, f"[예외 {type(e).__name__}: {e}]", {})
    ths = [threading.Thread(target=run, args=(i, f), daemon=True) for i, f in enumerate(fns)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return res


def one_repeat(job, cfg, issues_md, cache, appeal, reply):
    form = job["_legal"]["form"]
    r = cfg["r"]
    P, D = cfg["P"], cfg["D"]
    rec = dict(r=r, roles=cfg, briefs={}, judgments=[], app=None)
    _stage(job, STAGES[1], r)
    b1 = _par([lambda: _call(job, P, brief_prompt(job, cfg, "P", 1, issues_md), "legal_b1", f"반복{r} 1회 서면({_side_ko(form, 'P')})"),
               lambda: _call(job, D, brief_prompt(job, cfg, "D", 1, issues_md), "legal_b1", f"반복{r} 1회 서면({_side_ko(form, 'D')})")])
    rec["briefs"]["P1"], rec["briefs"]["D1"] = b1[0][1], b1[1][1]
    _stage(job, STAGES[2], r)
    ok, mid, _ = _call(job, cfg["presiding"], mid_prompt(job, issues_md, rec["briefs"]["P1"], rec["briefs"]["D1"]), "legal_mid",
                       f"반복{r} 증명책임 표·석명(재판장)")
    rec["mid"] = mid if ok else "(재판장 정리 실패)"
    _stage(job, STAGES[3], r)
    b2 = _par([lambda: _call(job, P, brief_prompt(job, cfg, "P", 2, issues_md, rec["briefs"]["D1"], rec["mid"]), "legal_b2",
                             f"반복{r} 2회 서면({_side_ko(form, 'P')})"),
               lambda: _call(job, D, brief_prompt(job, cfg, "D", 2, issues_md, rec["briefs"]["P1"], rec["mid"]), "legal_b2",
                             f"반복{r} 2회 서면({_side_ko(form, 'D')})")])
    rec["briefs"]["P2"], rec["briefs"]["D2"] = b2[0][1], b2[1][1]
    _stage(job, STAGES[4], r)
    side_of = {}
    for sk, txt in rec["briefs"].items():
        for it in cite_items(txt):
            side_of.setdefault(str(it["key"]), set()).add(_side_ko(form, sk[0]))
    items = [it for sk, txt in rec["briefs"].items() for it in cite_items(txt)]
    verify_items(job, items, cache)
    led = ledger_md({k: v for k, v in cache.items() if k in side_of}, {k: "·".join(sorted(v)) for k, v in side_of.items()})
    rec["ledger"] = led
    rec["ledger_keys"] = sorted(side_of)
    briefs_md = "\n\n".join(f"### {_side_ko(form, k[0])} {k[1]}회 서면\n{v[:12000]}" for k, v in sorted(rec["briefs"].items(), key=lambda x: (x[0][1], x[0][0])))
    _stage(job, STAGES[5], r)
    rec["judgments"] = _judge_panel(job, cfg["judges"], cfg["tempers"], issues_md, rec["mid"], briefs_md, led, cache, "legal_judge",
                                    f"반복{r} 1심 판결", form)
    rec["state"] = panel_state([j["vote"] for j in rec["judgments"]], form)
    if appeal and not job.get("cancel"):
        st = rec["state"]
        loser = "D" if st["lean"] == "P" else "P" if st["lean"] == "D" else None
        if loser is None:
            rec["app"] = dict(skipped="1심 표결이 판정 불가 또는 동수 — 항소 없음")
        else:
            _stage(job, STAGES[6], r)
            jm = "\n\n".join(f"### 판사 {i + 1}({'재판장' if j['seat'] == cfg['presiding'] else '배석'} · {j['temper']}) — 결론 {j['concl'] or '판정 불가'}\n{j['text'][:9000]}"
                             for i, j in enumerate(rec["judgments"]))
            cs = cfg[loser]
            ok, ap, _ = _call(job, cs, appeal_prompt(job, loser, jm), "legal_appeal", f"반복{r} 항소이유({_side_ko(form, loser)})")
            rp_txt = ""
            if reply:
                ok2, rp_txt, _ = _call(job, cfg["D" if loser == "P" else "P"], reply_prompt(job, "D" if loser == "P" else "P", ap), "legal_reply",
                                       f"반복{r} 항소 답변")
            for it in cite_items(ap + rp_txt):
                side_of.setdefault(str(it["key"]), set()).add(_side_ko(form, loser))
            verify_items(job, cite_items(ap + rp_txt), cache)
            led2 = ledger_md({k: v for k, v in cache.items() if k in side_of}, {k: "·".join(sorted(v)) for k, v in side_of.items()})
            _stage(job, STAGES[7], r)
            actx = f"[1심 판결들]\n{jm[:20000]}\n\n[항소이유 — {_side_ko(form, loser)}]\n{ap[:12000]}" + (f"\n\n[답변]\n{rp_txt[:8000]}" if rp_txt else "")
            js = _judge_panel(job, cfg["app_judges"], cfg["app_tempers"], issues_md, rec["mid"], briefs_md, led2, cache, "legal_app_judge",
                              f"반복{r} 항소심 판결", form, appeal_ctx=actx)
            rec["app"] = dict(appellant=loser, appellant_seat=cs, brief=ap, reply=rp_txt, judgments=js,
                              state=panel_state([j["vote"] for j in js], form), ledger=led2)
    return rec


def _judge_panel(job, judges, tempers, issues_md, mid, briefs_md, led, cache, phase, label, form, appeal_ctx=""):
    fns = []
    for i, (s, tp) in enumerate(zip(judges, tempers)):
        fns.append(lambda s=s, tp=tp, i=i: _call(job, s, judge_prompt(job, tp, issues_md, mid, briefs_md, led, appeal_ctx), phase,
                                                 f"{label} — 판사 {i + 1}"))
    res = _par(fns)
    out = []
    for (s, tp), (ok, txt, _m) in zip(zip(judges, tempers), res):
        verify_items(job, cite_items(txt), cache)           # 판사가 새로 든 근거도 대조(통과하면 남김)
        clean, n = scrub(txt, cache)
        clean, n2 = scrub_prob(clean)
        v, w = parse_concl(clean)
        out.append(dict(seat=s, company=_cm().company_of(s), temper=tp, ok=bool(ok), text=clean, vote=v, concl=w,
                        issue_votes=parse_issue_votes(clean, form), scrubbed=n, prob_scrubbed=n2))
    return out


def legal_run(job):
    lg = job["_legal"]
    t0 = time.time()
    seats = [s for s in job["engines"]]
    cfgs = assign(seats, lg["repeats"], lg.get("panel") or "rotate", lg.get("tempers"))
    lg["roles"] = [{k: v for k, v in c.items()} for c in cfgs]
    form = lg["form"]
    job["phase"] = "answer"
    _stage(job, STAGES[0])
    pres0 = cfgs[0]["presiding"]
    ok, issues_out, _ = _call(job, pres0, issues_prompt(job), "legal_issues", "쟁점 정리(재판장)")
    issues = parse_issues(issues_out) if ok else []
    issues_md = issues_out if ok else "(쟁점 정리 실패 — 서안에서 직접 쟁점을 잡을 것)"
    cache = {}
    recs = []
    appeal, reply = bool(lg.get("appeal")), bool(lg.get("appeal_reply"))
    ths = []
    res = {}

    def run(c):
        try:
            res[c["r"]] = one_repeat(job, c, issues_md, cache, appeal, reply)
        except Exception as e:
            res[c["r"]] = dict(r=c["r"], roles=c, error=f"{type(e).__name__}: {e}", judgments=[], briefs={}, state=panel_state([]))
    for c in cfgs:
        th = threading.Thread(target=run, args=(c,), daemon=True)
        th.start()
        ths.append(th)
    for th in ths:
        th.join()
    recs = [res[c["r"]] for c in cfgs]
    _stage(job, STAGES[8])
    digest = trial_digest(job, issues_md, recs, cache)
    syn_seat = "claude" if "claude" in seats else next((s for s in seats if s != "pplx"), seats[0])
    ok, syn, _ = _call(job, syn_seat, synth_prompt(job, digest), "legal_synth", "서기 정리")
    syn = syn if ok else "## 1. 결론\n\n- (서기 정리 실패 — 아래 분포·쟁점 표·판결문을 직접 볼 것)\n"
    syn, nprob = scrub_prob(syn)
    try:                                                          # 회차 5P(STEP 3) — 서기 글의 날짜 간격 검사(켬일 때만 · 머리 경고 1줄)
        import council_dates as CD
        CD.check(job, syn)
    except Exception:
        pass
    lg["sec"] = round(time.time() - t0, 1)
    lg["issues"] = issues
    lg["records"] = recs
    lg["cache"] = cache
    lg["prob_scrubbed_synth"] = nprob
    lg["synth"] = syn
    job["final_md"] = final_md(job, issues, recs, cache, syn)
    job["report_output"] = job["final_md"].split("\n", 1)[1] if "\n" in job["final_md"] else job["final_md"]
    job["report_status"] = "done"
    _write_work(job, issues_md, recs, cache)


def trial_digest(job, issues_md, recs, cache):
    form = job["_legal"]["form"]
    L = [f"[쟁점표]\n{issues_md[:5000]}", "[분포]\n" + dist_md(job, recs), "[쟁점별 갈린 정도]\n" + split_md(job, recs)]
    for rec in recs:
        L.append(f"[반복 {rec['r']}] {_side_ko(form, 'P')} 쪽 대리 {_cm()._seat_label(rec['roles']['P'])} · {_side_ko(form, 'D')} 쪽 대리 {_cm()._seat_label(rec['roles']['D'])}")
        for sk in ("P2", "D2"):
            t = rec["briefs"].get(sk) or ""
            m = re.search(r"##\s*상대의 가장 센 반대 논증[^\n]*\n(.*?)(?=\n##\s|\Z)", t, re.S)
            if m:
                L.append(f"- {_side_ko(form, sk[0])} 서면이 적은 상대의 가장 센 논증: {m.group(1).strip()[:1500]}")
        for j in rec["judgments"]:
            L.append(f"- 1심 판사({j['temper']}) 결론 {j['concl'] or '판정 불가'} — 이유 발췌: {_reason(j['text'])[:1200]}")
        if (rec.get("app") or {}).get("judgments"):
            for j in rec["app"]["judgments"]:
                L.append(f"- 항소심 판사({j['temper']}) 결론 {j['concl'] or '판정 불가'} — 이유 발췌: {_reason(j['text'])[:1000]}")
    L.append("[검증대장 — 통과한 근거만 전략에 쓸 것]\n" + ledger_md(cache))
    return "\n\n".join(L)[:60000]


def _demote(t):
    """부록에 넣는 좌석 글 — 제목 단계를 셋 내린다(「## 주장 요지」 → 「##### 주장 요지」) · 보고서 맨 위 절(## 1. 결론 …)과 섞이지 않게(8788 C3 실측)."""
    return re.sub(r"(?m)^(#{1,3})(\s)", lambda m: "#" * min(6, len(m.group(1)) + 3) + m.group(2), t or "")


def _reason(t):
    m = re.search(r"##\s*이유[^\n]*\n(.*?)(?=\n결론\s*[:：]|\Z)", t or "", re.S)
    return re.sub(r"\s+", " ", (m.group(1) if m else t or "")).strip()


DISCLAIMER = "※ 모의재판 분포 — **실제 승소 가능성이 아님**(좌석 4개가 역할을 돌아가며 맡은 시뮬레이션 · 약점·전략을 찾는 도구)"


def dist_md(job, recs):
    form = job["_legal"]["form"]
    pa, pb = _side_ko(form, "P"), _side_ko(form, "D")
    L = [DISCLAIMER, "", f"| 심급 | 반복 | 재판부(판사 · 성향 · 결론) | 합의 꼴 |", "|---|---|---|---|"]
    tally = {"1심": {}, "항소심": {}}
    lab = _cm()._seat_label
    for rec in recs:
        js = rec.get("judgments") or []
        st = rec.get("state") or panel_state([])
        L.append(f"| 1심 | {rec['r']} | " + " · ".join(f"{lab(j['seat'])}({j['temper'].split('(')[0]}) {j['concl'] or '판정 불가'}" for j in js)
                 + f" | {st['label']} |")
        tally["1심"][st["label"]] = tally["1심"].get(st["label"], 0) + 1
        ap = rec.get("app") or {}
        if ap.get("judgments"):
            s2 = ap["state"]
            L.append(f"| 항소심({_side_ko(form, ap['appellant'])} 항소) | {rec['r']} | "
                     + " · ".join(f"{lab(j['seat'])}({j['temper'].split('(')[0]}) {j['concl'] or '판정 불가'}" for j in ap["judgments"])
                     + f" | {s2['label']} |")
            tally["항소심"][s2["label"]] = tally["항소심"].get(s2["label"], 0) + 1
        elif ap.get("skipped"):
            L.append(f"| 항소심 | {rec['r']} | — | {ap['skipped']} |")
    L.append("")
    for k, v in tally.items():
        if v:
            L.append(f"- {k} {sum(v.values())}회: " + " · ".join(f"{a} {b}" for a, b in v.items()))
    return "\n".join(L)


def split_tally(recs):
    t = {}
    for rec in recs:
        for j in (rec.get("judgments") or []) + (((rec.get("app") or {}).get("judgments")) or []):
            for no, v in (j.get("issue_votes") or {}).items():
                x = t.setdefault(no, {"P": 0, "D": 0})
                x[v] += 1
    return t


def split_md(job, recs):
    form = job["_legal"]["form"]
    t = split_tally(recs)
    if not t:
        return "(쟁점별 판단 표를 읽지 못함)"
    return "\n".join(f"- 쟁점 {no}: {_side_ko(form, 'P')} {v['P']} · {_side_ko(form, 'D')} {v['D']} — {_split_word(v)}" for no, v in sorted(t.items()))


def _split_word(v):
    a, b = v["P"], v["D"]
    if a + b == 0:
        return "판단 없음"
    m = min(a, b) / (a + b)
    return "일치" if m == 0 else "조금 갈림" if m < 0.25 else "크게 갈림"


def _add_split_col(table_md, tally, form):
    out = []
    for ln in (table_md or "").splitlines():
        s = ln.strip()
        if s.startswith("|") and s.count("|") >= 4:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if re.fullmatch(r"\s*\d+\s*", cells[0] or ""):
                v = tally.get(int(cells[0]))
                ln = s.rstrip("|") + f"| {(_side_ko(form, 'P') + ' ' + str(v['P']) + ' · ' + _side_ko(form, 'D') + ' ' + str(v['D']) + ' — ' + _split_word(v)) if v else '판단 없음'} |"
            elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                ln = s.rstrip("|") + "|---|"
            else:
                ln = s.rstrip("|") + "| 재판부가 갈린 정도 |"
        out.append(ln)
    return "\n".join(out)


def _sec_of(md, head):
    m = re.search(r"(?ms)^##\s*" + re.escape(head) + r"[^\n]*\n(.*?)(?=^##\s|\Z)", md or "")
    return m.group(1).strip() if m else ""


def final_md(job, issues, recs, cache, syn):
    lg = job["_legal"]
    form = lg["form"]
    lab = _cm()._seat_label
    warns = legal_warns(job)
    concl = _sec_of(syn, "1. 결론") or _sec_of(syn, "결론") or "- (결론 없음)"
    table = _sec_of(syn, "3. 쟁점별 표") or _sec_of(syn, "쟁점별 표")
    evid = _sec_of(syn, "4. 보강할 증거") or _sec_of(syn, "보강할 증거") or "(목록 없음)"
    tally = split_tally(recs)
    table = _add_split_col(table, tally, form) if table else split_md(job, recs)
    minority = []
    for rec in recs:
        for inst, js, st in (("1심", rec.get("judgments") or [], rec.get("state") or {}),
                             ("항소심", ((rec.get("app") or {}).get("judgments") or []), ((rec.get("app") or {}).get("state") or {}))):
            if not st.get("split"):
                continue
            lean = st.get("lean")
            for j in js:
                if j["vote"] and ((lean == "P" and j["vote"] == "D") or (lean == "D" and j["vote"] in ("P", "Ppart"))):
                    minority.append(f"- 반복 {rec['r']} {inst} — {lab(j['seat'])}({j['temper']}) 결론 {j['concl']}: {_reason(j['text'])[:700]}")
    passed = sum(1 for v in cache.values() if v["status"] == "PASS")
    failed = sum(1 for v in cache.values() if v["status"] == "FAIL")
    olds = sum(1 for v in cache.values() if v["status"] == "옛 조문")
    unv = len(cache) - passed - failed - olds
    scr = sum(j.get("scrubbed", 0) for rec in recs for j in (rec.get("judgments") or []) + (((rec.get("app") or {}).get("judgments")) or []))
    roles = ["| 반복 | " + _side_ko(form, "P") + " 대리 | " + _side_ko(form, "D") + " 대리 | 1심 재판부(재판장*) | 회사 겹침 | 항소심 재판부 |",
             "|---|---|---|---|---|---|"]
    for c in lg.get("roles") or []:
        roles.append(f"| {c['r']} | {lab(c['P'])} | {lab(c['D'])} | " + " · ".join(lab(j) + ("*" if j == c["presiding"] else "") for j in c["judges"])
                     + f" | {', '.join(lab(x) for x in c['overlap']) or '없음'} | " + " · ".join(lab(j) + ("*" if j == c["app_presiding"] else "") for j in c["app_judges"]) + " |")
    briefs, judgs = [], []
    for rec in recs:
        for k in ("P1", "D1", "P2", "D2"):
            if rec["briefs"].get(k):
                briefs.append(f"### 반복 {rec['r']} — {_side_ko(form, k[0])} {k[1]}회 서면({lab(rec['roles'][k[0]])})\n\n{_demote(rec['briefs'][k])}")
        if rec.get("mid"):
            briefs.append(f"### 반복 {rec['r']} — 재판장 증명책임 표·석명({lab(rec['roles']['presiding'])})\n\n{_demote(rec['mid'])}")
        for j in rec.get("judgments") or []:
            judgs.append(f"### 반복 {rec['r']} 1심 — {lab(j['seat'])}({j['temper']}) · 결론 {j['concl'] or '판정 불가'}\n\n{_demote(j['text'])}")
        ap = rec.get("app") or {}
        if ap.get("brief"):
            briefs.append(f"### 반복 {rec['r']} — 항소이유({_side_ko(form, ap['appellant'])} · {lab(ap['appellant_seat'])})\n\n{_demote(ap['brief'])}")
        for j in ap.get("judgments") or []:
            judgs.append(f"### 반복 {rec['r']} 항소심 — {lab(j['seat'])}({j['temper']}) · 결론 {j['concl'] or '판정 불가'}\n\n{_demote(j['text'])}")
    pz = ""
    if lg.get("pseudo"):
        pz = (f"- 가명 {lg.get('pz_n', 0)}개(" + " · ".join(f"{k} {v}" for k, v in (lg.get("pz_kinds") or {}).items()) + ") · 복원표 = 로컬(Drive 밖) "
              f"`{lg.get('restore_path', '')}` · 외부 좌석에 나간 글 대조 {lg.get('sent_checked', 0)}회 · 막은 호출 {len(lg.get('blocked') or [])}\n"
              f"- 복원본 보기(이 서버 화면에서만): `/legal/restored/{job['id']}`")
    else:
        pz = "- " + ("가명화하지 않음(기본값 — 켜려면 호출 칸 pseudo=true)" if lg.get("pz_default_off") else (lg.get("pz_off_note") or "가명화 끔"))
    head = ["# 최종보고서 — 합의부 Legal(모의재판)", ""]
    head += [f"> {w}" for w in warns] + ([""] if warns else [])
    body = [
        "## 1. 결론", "", concl, "",
        "## 2. 승패 분포", "", dist_md(job, recs), "",
        "## 3. 쟁점별 표", "", table or "(표 없음)", "",
        "## 4. 보강할 증거", "", evid, "",
        "## 5. 소수 의견", "", "\n".join(minority) or "없음(갈린 재판부 없음)", "",
        "## 6. 검증대장 요지", "", f"- 근거 {len(cache)}건 — 통과 {passed} · 없음(틀림) {failed} · 옛 조문 {olds} · 미검증 {unv} · 판결 이유에서 지운 근거 {scr}회", "",
        ledger_md(cache), "",
        "## 부록 A. 역할 배정표", "", "\n".join(roles), "",
        f"- 편성 = {'회전(겹친 재판관을 양쪽에 번갈아 · 재판장 안 함)' if lg.get('panel') == 'rotate' else '고정(같은 회사 재판관 허용)'} · 좌석 4개·자리 5개라 회사 겹침 1자리는 피할 수 없다", "",
        "## 부록 B. 가명화", "", pz, "",
        "## 부록 C. 서면 공방 전문", "", "\n\n".join(briefs) or "(없음)", "",
        "## 부록 D. 판결문들", "", "\n\n".join(judgs) or "(없음)", "",
    ]
    return "\n".join(head + body)


def legal_warns(job):
    lg = job.get("_legal") or {}
    W = [DISCLAIMER.replace("※ ", "ⓘ ").replace("**", "")]      # 굵게 없이 — 머리 경고가 본문 「> ⓘ」 줄(굵게 뺀 꼴)과 같은 글로 겹쳐 지워지게
    if lg.get("blocked"):
        W.insert(0, f"⚠ 가명화 누락 {len(lg['blocked'])}회 — 그 좌석 호출 안 함(나가는 글에 원 이름·번호가 남음)")
    g = GUARD.get(job.get("id")) or {}
    if g.get("blocked"):
        W.insert(0, f"⚠ 가명화 누락(엔진 감시) {len(g['blocked'])}회 — 호출 안 함")
    if lg.get("pz_off_note"):
        W.append("ⓘ " + lg["pz_off_note"])
    if (job.get("limit_hit") or []):
        W.append("⚠ " + job["limit_hit"][0])
    return W


def _write_work(job, issues_md, recs, cache):
    d = job.get("run_dir")
    if not d:
        return
    wd = os.path.join(d, "work")
    os.makedirs(wd, exist_ok=True)
    lg = job["_legal"]
    rec = dict(schema=2, form=lg["form"], side=lg["side"], repeats=lg["repeats"], appeal=lg.get("appeal"), panel=lg.get("panel"),
               roles=lg.get("roles"), issues=lg.get("issues"), cache=cache,
               records=[dict(r=x["r"], state=x.get("state"), error=x.get("error"), roles=x.get("roles"),
                             briefs=x.get("briefs") or {}, mid=x.get("mid") or "",                 # schema 2(5N) — 서기 정리를 기록에서 다시 할 수 있게(가명본 글)
                             judgments=[{k: j.get(k) for k in ("seat", "company", "temper", "vote", "concl", "issue_votes", "scrubbed", "prob_scrubbed", "text")}
                                        for j in x.get("judgments") or []],
                             app=({k: (x["app"].get(k) if k != "judgments" else
                                       [{kk: j.get(kk) for kk in ("seat", "company", "temper", "vote", "concl", "issue_votes", "scrubbed", "text")} for j in x["app"].get("judgments") or []])
                                   for k in ("appellant", "appellant_seat", "state", "skipped", "judgments", "brief", "reply")} if x.get("app") else None))
                        for x in recs],
               trace=job.get("_legal_trace"), sec=lg.get("sec"))
    _cm().write_atomic(os.path.join(wd, "legal_record.json"), json.dumps(rec, ensure_ascii=False, indent=1))
    _cm().write_atomic(os.path.join(wd, "legal_issues.md"), issues_md or "")


def resynth(rec_json, keep=None, appeal=True, call=None, features=None, question=None):
    """측정용(STEP 3-2·3-3) — 저장된 기록(schema 2)으로 서기 정리만 다시: keep = 남길 반복 번호 · appeal=False 면 항소심을 뺀 1심만.
       좌석 호출 = 서기 1(call(prompt) → 글 · 기본 = Claude 좌석 함수). 가명본 글만 쓴다. → (본문 md, 분포 md)."""
    recs = [dict(x) for x in rec_json.get("records") or [] if keep is None or x.get("r") in keep]
    if not appeal:
        for x in recs:
            x["app"] = None
    job = dict(_legal=dict(form=rec_json.get("form") or "civil", side=rec_json.get("side") or "both", repeats=len(recs)), engines=[],
               features=dict(features or {}))                 # 회차 5O — 측정용 값 칸(assume_mark 등 · 비우면 기본)
    if question:
        job["question"] = question                            # 회차 5P — 서안(날짜 표의 원천 · 주지 않으면 날짜 표 없음 = 5O 그대로)
    issues_md = "\n".join(f"{i + 1}. {x}" if isinstance(x, str) else f"{i + 1}. {x.get('issue') or x}" for i, x in enumerate(rec_json.get("issues") or []))
    top_roles = {r.get("r"): r for r in (rec_json.get("roles") or []) if isinstance(r, dict)}
    for x in recs:
        x.setdefault("briefs", {})
        x["judgments"] = x.get("judgments") or []
        if not x.get("roles") and top_roles.get(x.get("r")):       # 회차 5O — schema 1 기록(반복별 roles 없음)은 머리 roles 로
            x["roles"] = top_roles[x["r"]]
    dg = trial_digest(job, issues_md, recs, rec_json.get("cache") or {})
    prompt = synth_prompt(job, dg)
    out = (call or (lambda p: A("ask_claude")(p, 1200)))(prompt)        # 회차 5O — 옛 기본은 두 번째 인자(시간 상한) 자리에 dict 를 넘겨 실행 예외(측정은 늘 call 을 줘서 드러나지 않았음)
    syn = out[1] if isinstance(out, tuple) else out
    syn, _ = scrub_prob(str(syn or ""))
    return syn, dist_md(job, recs)


def legal_worker(job):
    """legal 모의재판 작업 스레드 — 끝나면 앱의 _finish."""
    t0 = time.time()
    try:
        legal_run(job)
    except Exception as e:
        job["error"] = f"{type(e).__name__}: {e}"
        A("_log")(f"[{job['id']}] legal 예외 — {job['error']}")
        job["final_md"] = (f"# 최종보고서 — 합의부 Legal(모의재판)\n\n## 1. 결론\n\n- 실패 — {job['error']}\n\n## 미확인·위험\n\n- 작업 스레드 예외\n")
        job["report_output"] = job["final_md"]
        job["report_status"] = "error"
    for s in job.get("engines") or []:
        r = job["results"].get(s) or {}
        if r.get("status") == "running":
            if r.get("_oks"):
                _cm()._seat_finish(job, s)
            else:
                with A("LOCK"):
                    r.update(status="error", usable=False, output=(r.get("output") or "") + "\n(이 모의재판에서 부르지 않은 좌석)")
    job.setdefault("stages", []).append(dict(name="5N legal", ran="실행", sec=round(time.time() - t0, 1),
                                             note=f"좌석 호출 {len(job.get('seat_calls') or [])}회"))
    job["legal_stage"] = "끝"
    try:
        A("_finish")(job)
    finally:
        guard_unregister(job.get("id"))


# ================================================================== 서면 검토(review) 감싸기 · meta · 결과 머리 · 마감 고리
def review_wrap(job, body):
    """M3·M7·M9 결과(그대로) → Legal 결과 틀로 감쌈."""
    lg = job.get("_legal") or {}
    if lg.get("mode") != "review" or not str(body or "").strip():
        return body
    if body.lstrip().startswith("> 합의부 Legal — 서면 검토"):
        return body
    mode = job.get("mode")
    nm = (_cm().mode_def(mode) or {}).get("name") or ""
    concl = _sec_of(body, "1. 결론") or _sec_of(body, "결론") or ""
    if not concl:
        concl = "\n".join(ln for ln in body.splitlines() if ln.strip() and not ln.startswith("#"))[:600]
    pz = (f"- 가명 {lg.get('pz_n', 0)}개 · 복원표 = 로컬(Drive 밖) · 복원본 `/legal/restored/{job['id']}`" if lg.get("pseudo") else
          "- " + ("가명화하지 않음(기본값 — 켜려면 호출 칸 pseudo=true)" if lg.get("pz_default_off") else (lg.get("pz_off_note") or "가명화 끔")))
    return (f"> 합의부 Legal — 서면 검토({mode} {nm} 그대로 · 재판 없음)\n\n## 1. 결론\n\n{concl}\n\n## 2. 승패 분포\n\n- 해당 없음(서면 검토 — 모의재판을 돌리지 않음)\n\n"
            f"## 3. 검토 의견({mode} {nm} 원문 그대로)\n\n{body}\n\n## 부록 B. 가명화\n\n{pz}\n")


def finish_hook(job, out, body, done):
    """council_modes.r5l_finish 의 legal 갈래 — 경고 · 서면 검토 감싸기 · 감시 해제. → 새 body."""
    lg = job.get("_legal") or {}
    out["warns"] = list(out.get("warns") or []) + [w for w in legal_warns(job) if w not in (out.get("warns") or [])]
    if lg.get("mode") == "review" and done:
        body = review_wrap(job, body)
    if lg.get("mode") == "review":
        guard_unregister(job.get("id"))
    return body


def r5n_meta(job):
    lg = job.get("_legal")
    if not lg:
        return {}
    keep = ("mode", "form", "side", "repeats", "appeal", "appeal_reply", "panel", "pseudo", "pz_n", "pz_kinds", "restore_path", "sent_checked",
            "pz_leak_prepare", "pz_residual", "review_as", "estimate", "sec", "unattended")
    m = {k: lg.get(k) for k in keep if lg.get(k) is not None}
    m["blocked"] = len(lg.get("blocked") or []) + len(((GUARD.get(job.get("id")) or {}).get("blocked")) or [])
    if lg.get("records"):
        recs = lg["records"]
        m["dist"] = dict(first=[(r.get("state") or {}).get("label") for r in recs],
                         appeal=[((r.get("app") or {}).get("state") or {}).get("label") for r in recs])
        c = lg.get("cache") or {}
        m["ledger"] = dict(n=len(c), passed=sum(1 for v in c.values() if v["status"] == "PASS"), failed=sum(1 for v in c.values() if v["status"] == "FAIL"))
        m["roles"] = lg.get("roles")
    return {"legal": m}


def head_agree(meta):
    lgm = meta.get("legal") or {}
    if not lgm.get("dist"):
        return None
    d = lgm["dist"]
    first = [x for x in d.get("first") or [] if x]
    app = [x for x in d.get("appeal") or [] if x]
    sp = sum(1 for x in first if x.startswith("갈림"))
    led = lgm.get("ledger") or {}
    return dict(kind="재판", issues=len(first), agree=len(first) - sp, split=sp, left=None,
                line=f"모의재판 반복 {len(first)} · 1심 " + " / ".join(first) + (" · 항소심 " + " / ".join(app) if app else "")
                     + f" · 검증대장 통과 {led.get('passed', 0)}/{led.get('n', 0)} · ⓘ 실제 승소 가능성 아님")


def restored_text(run_dir, job_id):
    """복원본(로컬 화면만) — run 폴더 final.md + 로컬 복원표. 없으면 None."""
    try:
        with open(os.path.join(run_dir, "meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        return None
    p = ((meta.get("legal") or {}).get("restore_path")) or ""
    if not p or not os.path.isfile(p):
        return None
    fp = os.path.join(run_dir, "final.md")
    if not os.path.isfile(fp):
        return None
    with open(fp, encoding="utf-8") as fh:
        t = fh.read()
    return pz_restore(t, restore_load(p))


# ================================================================== STEP 4-1 — 릴레이 「찾음」 좁히기(출처 열림 + 출처 안에 값)
VAL_TOK_RE = re.compile(r"(?:(?<!\d)(?:19|20)?\d{2}\s?[가-힣]{1,3}\s?\d{2,7})|제\s?\d+\s?조(?:의\s?\d+)?|제\s?\d+\s?(?:권|호|집)|\d+\s?(?:면|쪽|페이지)|pp?\.\s?\d+|"
                        r"Vol\.?\s?\d+|No\.?\s?\d+|\d+[-–]\d+")


def value_tokens(value):
    """찾은 값에서 대조할 표지(사건번호·조문·권호·면) — 없으면 값 글 자체(8자 이상일 때)."""
    v = str(value or "")
    toks = [re.sub(r"\s+", "", m.group(0)) for m in VAL_TOK_RE.finditer(v)]
    if not toks:
        s = re.sub(r"\s+", " ", v).strip()
        if len(s) >= 8:
            toks = [s[:40]]
    return list(dict.fromkeys(toks))


def fetch_text(url, timeout=20, cap=2_000_000):
    """출처 열기(읽기만) — 본문 글(태그 뺌). 실패 = (None, 사유)."""
    import urllib.request
    try:
        req = urllib.request.Request(_cm().CU.to_uri(url), headers={"User-Agent": "Mozilla/5.0 (compatible; council-relay-check)"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(cap)
            ct = r.headers.get("Content-Type") or ""
        if "pdf" in ct.lower() or raw[:4] == b"%PDF":
            try:
                import io
                from pypdf import PdfReader
                rd = PdfReader(io.BytesIO(raw))
                return "\n".join((p.extract_text() or "") for p in rd.pages[:80]), ""
            except Exception as e:
                return None, f"PDF 글 못 읽음 {type(e).__name__}"
        t = raw.decode("utf-8", "replace")
        t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
        return re.sub(r"<[^>]+>", " ", t), ""
    except Exception as e:
        return None, f"열림 실패 {type(e).__name__}"


def value_in_source(row, fetch=None, case_text=None):
    """→ (참/거짓/None, 메모). 출처 URL 을 열어 값 표지가 실제로 있는지 · 출처가 판례면 그 판례 글에서. 표지 없음 = None(대조 못 함)."""
    toks = value_tokens(row.get("value"))
    if not toks:
        return None, "값에 대조할 표지 없음"
    src = str(row.get("source") or "")
    urls = _cm().row_urls(src)
    texts = []
    for u in urls[:3]:
        t, why = (fetch or fetch_text)(u)
        if t is None:
            continue
        texts.append(t)
    if case_text:
        for no in A("extract_case_numbers")(src):
            t = case_text(no)
            if t:
                texts.append(t)
    if not texts:
        # 출처 자체가 값(사건번호·조문)과 같은 표지면 — 출처가 열렸다는 것(기계 PASS)이 곧 값 확인
        s_toks = {re.sub(r"\s+", "", x) for x in value_tokens(src)}
        if toks and all(t in s_toks for t in toks):
            return True, "값 = 출처 표지(기계 확인과 같음)"
        return None, "출처 글을 못 엶"
    blob = re.sub(r"\s+", "", "\n".join(texts))
    miss = [t for t in toks if re.sub(r"\s+", "", t) not in blob]
    if miss:
        return False, "출처 안에 값 없음 — " + ", ".join(miss[:3])
    return True, "출처 안에 값 있음 — " + ", ".join(toks[:3])


def rejudge_relay(rows, fetch=None, case_text=None):
    """5L·5M 찾기 원장 행 → 좁힌 판정(final_strict). 기계 PASS + 출처 안에 값 = 「찾음」 · 그 밖은 내려감."""
    out = []
    for r in rows:
        r2 = dict(r)
        if r.get("final") == "찾음":
            ok, note = value_in_source(r, fetch, case_text)
            r2["value_check"] = note
            r2["final_strict"] = "찾음" if ok else ("틀린 출처" if ok is False else "미확인(출처 안 열림)")
        else:
            r2["final_strict"] = r.get("final")
        out.append(r2)
    return out


# ================================================================== STEP 4-2 — Engineers 리뷰 결함 등급 가중(정본 = council_eng.best_order 의 값 칸)
def defect_grade(d):
    """결함 (심각도, 내용) 또는 「[상] …」 글 → 상·중·하 · 표지 없으면 빈 값."""
    if isinstance(d, (list, tuple)) and d:
        return d[0] if d[0] in ("상", "중", "하") else ""
    m = GRADE_RE.search(str(d or ""))
    return m.group(1) if m else ""


GRADE_RE = re.compile(r"\[(상|중|하)\]")


def graded_order(rows, grade=True):
    """옛 함수 council_eng.best_order 를 거쳐 부른다 — grade=True 면 [상] 결함 안을 뒤로."""
    return _ce().best_order(rows, grade=grade)
