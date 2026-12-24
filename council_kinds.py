# -*- coding: utf-8 -*-
"""council_kinds.py — AI 합의부 회차 5L: 종류 틀(kinds.yaml) · 종류 고르기 길잡이 · 호출 판단표(decide --check) · 선례집 ·
막힘 릴레이·결정문 글 해석. ★언어모델 호출 0 · 표준 라이브러리만(앱·council.py·MCP·시험이 함께 쓴다).

한 모듈 = 한 기능(설계 원칙 3): 엔진을 부르는 곳은 council_modes.py 「회차 5L」 절 — 이 파일은 규칙 계산·글 해석·파일 읽기만.
쓰는 파일은 선례집(<볼트>/_state/council/precedents.jsonl — 덧붙이기만) 하나뿐. 원장(_state/ledger/)은 읽기만 하고,
결정 줄은 ledger.py add 명령을 조립해 돌려준다(실행은 호출자가 받아들였을 때 앱이 · 시험은 가짜).
"""
import datetime
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS_PATH = os.path.join(HERE, "kinds.yaml")
KIND_ORDER = ("research", "decision", "engineers", "design", "legal")
DEPTHS = ("review", "deep", "intensive")
DEPTH_KO = {"review": "빠름", "deep": "심화", "intensive": "심층"}
_KINDS = {"mtime": None, "data": None}
_PREC_LOCK = threading.Lock()

# 한국어·짧은 이름도 받는다(대소문자·공백 무시)
KIND_ALIAS = {
    "research": "research", "리서치": "research", "찾기": "research", "조사": "research",
    "decision": "decision", "결정": "decision", "디시전": "decision", "판단": "decision",
    "engineers": "engineers", "engineer": "engineers", "엔지니어": "engineers", "엔지니어스": "engineers",
    "design": "design", "디자인": "design", "설계": "design",
    "legal": "legal", "법률": "legal", "리걸": "legal",
}
DEPTH_ALIAS = {"review": "review", "빠름": "review", "검토": "review", "quick": "review", "fast": "review",
               "deep": "deep", "심화": "deep", "심화 검토": "deep", "보통": "deep", "정식": "deep",
               "intensive": "intensive", "심층": "intensive", "심층 검토": "intensive"}

# 내장 기본(kinds.yaml 이 없거나 깨졌을 때 — 다른 기기의 MCP 단독 사본도 이 표로 안내한다)
DEFAULT_KINDS = {
    "schema_version": 1,
    "order": list(KIND_ORDER),
    "kinds": {
        "research": dict(name="합의부 Research", status="ready", mode="M2", depth_default="deep",
                         desc="환각 없이 찾기 — 출처 달기 + 막힘 릴레이", use_when="사실·출처·판례·조문·서지를 찾거나 확인할 때",
                         not_when="선택지 고르기(→ decision)", seats=["claude", "codex", "gemini", "pplx"],
                         features={"relay": True}, cost="심화 약 8~14분", role="", frame="", fallback=""),
        "decision": dict(name="합의부 Decision", status="ready", mode="M2", depth_default="deep",
                         desc="결정 돕기 — 결정문 · 다수결 금지", use_when="되돌리기 어려운 선택 — 먼저 decide --check",
                         not_when="되돌리기 쉬운 작은 선택(스스로)", seats=["claude", "codex", "gemini", "pplx"],
                         features={"precedent": True, "rebut_start": "after_verify"}, cost="정식 심화 약 10~15분",
                         role="", frame="", fallback=""),
        "engineers": dict(name="합의부 Engineers", status="ready", mode="M2", depth_default="deep",            # 회차 5M
                          desc="고치기·짓기 — 격리 사본에서 구현 · 기계 검증 · 익명 코드 리뷰 → 최적안 패치(원 저장소 쓰기 0)",
                          desc_r5s="고치기·짓기 — 격리 사본에서 구현 · 기계 검증 · 익명 코드 리뷰(소스 전부) → 검증 통과 최적안을 원 대상에 반영(되돌리기)",
                          use_when="코드 고치기·짓기·테스트 통과 · 수치 계산(기대값) — 검증 명령으로 잴 수 있을 때",
                          not_when="설계 방향 고르기(→ decision) · 사실 찾기(→ research)", seats=["claude", "codex", "gemini", "pplx"],
                          cost="심화 약 8~20분 · 좌석 호출 4 + 리뷰 2", role="", frame="", fallback=""),
        "design": dict(name="합의부 Design", status="ready", mode="M2", depth_default="deep",
                       desc="디자인 공모 — 출품 → 익명 전시 → 같은 크기 캡처 → 심사 → 결선 → 최우수·차점 · 갤러리",
                       use_when="아이콘·카드뉴스·화면 한 장 시안을 나란히 보고 고를 때", not_when="정해진 시안 다듬기 · 실제 브랜드 자산 등록",
                       seats=["claude", "codex", "gemini", "pplx"], cost="심화 약 8~15분 · 좌석 호출 약 12", role="", frame="", fallback=""),
        "legal": dict(name="합의부 Legal", status="ready", mode="M2", depth_default="deep",
                      desc="모의재판 — 양쪽 대리인 + 재판부 3인(서로 다른 회사) · 서면 공방 · 검증대장 · 판결(다수결 아님) · 항소심 · 반복 분포 · 가명화(기본 켬)",
                      desc_r5s="모의재판 — 양쪽 대리인 + 재판부 3인(서로 다른 회사) · 서면 공방 · 검증대장 · 판결(다수결 아님) · 항소심 · 반복 분포 · 가명화는 기본 끔",
                      use_when="소송·분쟁 사안의 약점·상대의 가장 센 공격·대응전략 · 서면 검토(legal_mode=review)",
                      not_when="판례·조문 찾기만(→ research) · 승소 가능성 수치(모의재판 분포는 실제 승소 가능성 아님)",
                      seats=["claude", "codex", "gemini", "pplx"], cost="반복 3·항소심 약 40~80분 · 좌석 호출 38", role="", frame="", fallback=""),
    },
}


# ================================================================== 종류 틀 읽기
def _parse_yaml(text):
    try:
        import yaml                                  # noqa — 있으면 정식 파서
        return yaml.safe_load(text)
    except ImportError:
        from council_modes import mini_yaml          # 같은 폴더 · 표준 라이브러리 파서(PyYAML 없는 기기)
        return mini_yaml(text)


def load_kinds(path=None):
    """kinds.yaml → dict(수정 시각이 같으면 다시 읽지 않음). 없거나 깨지면 내장 기본(_src 에 사유)."""
    p = path or KINDS_PATH
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return dict(DEFAULT_KINDS, _src="내장 기본(kinds.yaml 없음)")
    if path is None and _KINDS["mtime"] == mt and _KINDS["data"] is not None:
        return _KINDS["data"]
    try:
        with open(p, encoding="utf-8") as fh:
            d = _parse_yaml(fh.read())
        if not isinstance(d, dict) or not isinstance(d.get("kinds"), dict):
            raise ValueError("kinds 없음")
        d["_src"] = "kinds.yaml"
    except Exception as e:
        return dict(DEFAULT_KINDS, _src=f"내장 기본(kinds.yaml 읽기 실패 {type(e).__name__})")
    if path is None:
        _KINDS.update(mtime=mt, data=d)
    return d


def norm_kind(v):
    s = re.sub(r"\s+", "", str(v or "")).lower()
    return KIND_ALIAS.get(s, "")


def norm_depth(v):
    s = str(v or "").strip().lower()
    return DEPTH_ALIAS.get(s, "")


def kind_def(k, kinds=None):
    return ((kinds or load_kinds()).get("kinds") or {}).get(k) or {}


def is_ready(k, kinds=None):
    return str(kind_def(k, kinds).get("status") or "") == "ready"


def _r5s_on():
    """회차 5S 큰 스위치(규약 r5s.enabled · 환경 변수 MULTIAI_R5S) — 모듈이 없거나 깨지면 끔."""
    try:
        import council_expert as _cx
        return bool(_cx.master())
    except Exception:
        return False


def kind_list(kinds=None):
    kinds = kinds or load_kinds()
    order = [k for k in (kinds.get("order") or KIND_ORDER) if k in (kinds.get("kinds") or {})]
    on = _r5s_on()                                  # 회차 5S — 켜져 있으면 <칸>_r5s 줄이 그 칸 대신 보인다(끄면 원래 줄 그대로)

    def _f(k, f):
        d = kind_def(k, kinds)
        return (d.get(f + "_r5s") or d.get(f)) if on else d.get(f)
    return [dict(kind=k, **{f: _f(k, f) for f in
                            ("name", "status", "desc", "use_when", "not_when", "mode", "depth_default", "cost", "fallback",
                             "procedure", "verifiers", "screen")}) for k in order]


def soon_note(k, kinds=None):
    """준비 중 종류 안내 1줄 — 「준비 중 — 지금은 <가까운 종류·모드>로」(오류 아님)."""
    d = kind_def(k, kinds)
    fb = str(d.get("fallback") or "")
    fbn = kind_def(fb, kinds).get("name") if norm_kind(fb) else (f"직접 설정 {fb}" if fb else "직접 설정")
    return f"ⓘ {d.get('name') or k} 준비 중 — 지금은 {fbn or fb}로 돌림(kind={fb or '없음'})"


# ================================================================== 1-3 kind 기본값(호출자 값이 이긴다)
def apply_kind(d, kinds=None):
    """/api/ask 몸통 d → (새 몸통, info). kind 없음 = (d 그대로, {}) — 지금과 바이트 같은 동작.
       kind 기본값(모드·수준·좌석·기능)은 호출자가 주지 않은 칸에만 붙는다 · 준비 중 종류는 fallback 으로(안내 1줄)."""
    raw = (d or {}).get("kind")
    if raw in (None, ""):
        return d, {}
    kinds = kinds or load_kinds()
    req = norm_kind(raw)
    if not req:
        raise ValueError(f"kind 는 {'·'.join(KIND_ORDER)} 중 하나 — 받은 값 {raw!r}")
    reason = re.sub(r"\s+", " ", str((d or {}).get("kind_reason") or "")).strip()[:200]
    info = dict(kind=req, kind_req=req, kind_reason=reason, ready=is_ready(req, kinds), note="", applied={}, caller={})
    used = req
    out = dict(d)
    if not info["ready"]:
        info["note"] = soon_note(req, kinds)
        fb = str(kind_def(req, kinds).get("fallback") or "")
        if norm_kind(fb) and is_ready(norm_kind(fb), kinds):
            used = norm_kind(fb)
        else:
            used = ""
            if fb.upper() in ("M%d" % i for i in range(1, 10)) and not out.get("mode"):
                out["mode"] = fb.upper()
                info["applied"]["mode"] = fb.upper()
    info["kind"] = used or req
    info["kind_used"] = used
    kd = kind_def(used, kinds) if used else {}
    if kd:
        for f, v in (("mode", kd.get("mode")), ("level", kd.get("depth_default"))):
            if not v:
                continue
            if out.get(f) not in (None, ""):
                info["caller"][f] = out[f]
            else:
                out[f] = v
                info["applied"][f] = v
        if kd.get("seats") and not out.get("engines"):
            out["engines"] = list(kd["seats"])
            info["applied"]["engines"] = list(kd["seats"])
        elif out.get("engines"):
            info["caller"]["engines"] = list(out["engines"])
        feats = dict(out.get("features") or {}) if isinstance(out.get("features"), dict) else {}
        for f, v in (kd.get("features") or {}).items():
            if f in feats:
                info["caller"]["features." + f] = feats[f]
            else:
                feats[f] = v
                info["applied"]["features." + f] = v
        if feats:
            out["features"] = feats
        if out.get("mode") in ("M2", "M4", "M5", "M6", "M7", "M8") and "verify" not in out:
            out["verify"] = True
    return out, info


def kind_role(kind, kinds=None):
    return str(kind_def(kind, kinds).get("role") or "").strip()


def kind_frame(kind, kinds=None):
    return str(kind_def(kind, kinds).get("frame") or "").strip()


# ================================================================== 1-4 ⓐ 종류 고르기 표(MCP 설명 글 · docs · council_kinds)
def kind_table_md(kinds=None, stats=None):
    stats = stats or {}
    L = ["| 종류(kind) | 이런 때 쓴다 | 쓰지 않는 때 | 대략 소요·좌석 호출 | 준비 |", "|---|---|---|---|---|"]
    for x in kind_list(kinds):
        st = stats.get(x["kind"]) or {}
        cost = (f"최근 {st['n']}건 중앙 {round(st['sec_med'] / 60)}분 · 좌석 호출 {st['calls_med']}" if st.get("n") else (x.get("cost") or ""))
        L.append(f"| {x['kind']} — {x.get('name') or ''} | {x.get('use_when') or ''} | {x.get('not_when') or ''} | {cost} | "
                 f"{'됨' if x.get('status') == 'ready' else '준비 중 → ' + str(x.get('fallback') or '')} |")
    return "\n".join(L)


KIND_TABLE_PLAIN = ("종류 고르기(질의마다 kind 를 스스로 골라 적고 kind_reason 에 고른 까닭 1줄): "
                    "research = 사실·출처·판례·조문·서지 찾기·확인 · 막혔을 때(출처 달기 + 막힘 릴레이) / "
                    "decision = 되돌리기 어려운 선택 — 먼저 decide --check(council_kinds 의 decide)로 부를지 정함 · 결정문 · 다수결 금지 / "
                    "engineers = 코드 고치기·짓기·수치 계산 — target(서버 경로) 또는 bundle(첨부 묶음 · MCP 는 bundle_paths) + verify_cmd · "
                    "결과는 패치(원 저장소 쓰기 0) / design = 아이콘·카드뉴스 시안 공모 — 출품·익명 심사·결선 · 갤러리 / "
                    "legal = 모의재판(양쪽 대리인·재판부 3인·서면 공방·검증대장·판결·항소심 · 반복 분포 · 실제 승소 가능성 아님) — form(civil|criminal|admin)·side·repeats·instance · "
                    "실제 사건은 가명화 켬 그대로(기본) · legal_mode=review 면 서면 검토(M3·M7·M9 그대로) / "
                    "kind 없이 mode 만 = 직접 설정(지금 동작 그대로). council_kinds 로 지금 쓸 수 있는지·최근 소요를 본다.")
_PLAIN_R5S = (("결과는 패치(원 저장소 쓰기 0)", "검증을 통과한 최적안은 원 대상에 반영(반영 전 원본 보관 · 되돌리기 rollback · 첨부 묶음은 패치만) · 리뷰에는 소스 전부"),
              ("실제 사건은 가명화 켬 그대로(기본)", "가명화는 기본 끔(켜려면 legal.pseudo=true)"),
              ("출품·익명 심사·결선 · 갤러리", "출품·익명 심사(코드 기계 점검)·결선 · 최우수 자동 채택 · 갤러리"),
              ("design = 아이콘·카드뉴스 시안 공모", "design = 아이콘·카드뉴스 시안 공모 또는 팀 제작(design_mode=team — 좌석들이 나눠 맡아 실제 이미지·영상 생성)"),
              ("kind 없이 mode 만 = 직접 설정", "종류마다 질문 분야에 맞는 전문가 팩이 좌석 지시문에 붙는다(직접 고르기 expert · 종합 엔진 synth_engine) / kind 없이 mode 만 = 직접 설정"))


def kind_table_plain():
    """종류 고르기 글 — 회차 5S 가 켜져 있으면 바뀐 동작(원 대상 반영 · 가명화 기본 끔 · 자동 채택 · 전문가 팩)으로 고쳐 준다. 끄면 KIND_TABLE_PLAIN 그대로."""
    t = KIND_TABLE_PLAIN
    if _r5s_on():
        for a, b in _PLAIN_R5S:
            t = t.replace(a, b)
    return t


# ================================================================== 1-4 ⓔ 규칙 길잡이(kinds --suggest — 언어모델 0 · 참고용)
_SUG = [
    ("decision", 3, r"(?:어느 쪽|고를|골라|선택지|ⓐ|ⓑ|결정(?:해|할|이 필요|문)|정할|할지 말지|채택할지|택일|방안 (?:중|가운데)|권고안|판단 ?묶음|트레이드오프|되돌리)"),
    ("decision", 1, r"(?:할지|해야 하나|좋을까|낫나|나을까|맞나|타당한지)"),
    ("research", 3, r"(?:찾아|찾기|출처|근거(?:를|가)? ?(?:찾|있)|사건번호|판례|조문|서지|DOI|원문|확인해|사실인지|보도|통계|수치|언제|몇 ?(?:건|명|개)|누가)"),
    ("research", 1, r"(?:있는지|없는지|존재|규정이 없|최신|현황|목록)"),
    ("engineers", 3, r"(?:코드|버그|오류 로그|스택|예외|함수|리팩터|테스트 실패|traceback|\.py\b|\.js\b|빌드)"),
    ("engineers", 2, r"(?:고쳐|고치|구현|짜 ?줘|스크립트|패치|통과시|계산해|수치 해석|시뮬레이션|ffmpeg|렌더링)"),       # 회차 5M
    ("design", 2, r"(?:화면 구성|레이아웃|디자인|UI|UX|배치안|와이어)"),
    ("design", 3, r"(?:아이콘|로고|카드뉴스|포스터|시안|SVG|썸네일|배너)"),                                                # 회차 5M
    ("design", 3, r"(?:영상|동영상|쇼츠|릴스|홍보 영상|자막|내레이션|PPT|파워포인트|슬라이드|발표 자료)"),                    # 회차 5Q — 영상·PPT 출품
    ("design", 3, r"(?:이미지|일러스트|삽화|그림|사진)(?:을|를|도|이나|나)? ?(?:한 장|만들|생성|그려|제작)"),                    # Design 팀 제작
    ("engineers", 3, r"(?:Blender|블렌더|3D 렌더|3D 모델|Remotion|헤드리스 렌더|프레임 렌더|유체|입자 시뮬|수치 시뮬)"),       # 회차 5Q — media·3d·sim 팩
    ("legal", 2, r"(?:법적 쟁점|위법|적법|책임 성립|요건사실|소송 전략|청구원인)"),
    ("legal", 3, r"(?:모의재판|준비서면|답변서|소장|(?:원고|피고|피고인) ?(?:쪽|측) |대리인|변호인|대응 ?전략|반대 논증|증명책임|증거 인부|"
                 r"승소|패소|항소(?:심|이유)?|상고|공소사실|서면 검토|기록형)"),                                                  # 회차 5N
    ("legal", 1, r"(?:원고|피고|피고인|판결|처분 취소|손해배상|매매대금|가처분|변론)"),
]


def suggest(question, files=None, kinds=None):
    """질문 글·첨부 종류 → 후보 1~2개와 까닭(낱말 규칙 · 언어모델 0 · 참고용 — 결정은 에이전트).
       반환 [{kind, score, why, ready, note}]. 아무 낱말도 안 걸리면 「부르지 않음 후보」 1개."""
    q = str(question or "")
    sc, why = {}, {}
    for k, w, pat in _SUG:
        hits = re.findall(pat, q, re.I)
        if hits:
            sc[k] = sc.get(k, 0) + w * min(3, len(hits))
            why.setdefault(k, []).extend(h if isinstance(h, str) else h[0] for h in hits[:3])
    for f in files or []:
        ext = os.path.splitext(str(f))[1].lower()
        if ext in (".py", ".js", ".ts", ".log", ".json"):
            sc["engineers"] = sc.get("engineers", 0) + 2
            why.setdefault("engineers", []).append("첨부 " + ext)
        elif ext in (".pdf", ".hwp", ".hwpx", ".docx", ".md"):
            sc["research"] = sc.get("research", 0) + 1
            why.setdefault("research", []).append("첨부 " + ext)
    if not sc:
        return [dict(kind="", score=0, why="걸린 낱말 없음 — 혼자 답할 수 있으면 부르지 않음 · 찾기면 research · 고르기면 decision",
                     ready=True, note="")]
    out = []
    for k, s in sorted(sc.items(), key=lambda x: -x[1])[:2]:
        w = "낱말 " + " · ".join(dict.fromkeys(why.get(k) or []))
        out.append(dict(kind=k, score=s, why=w[:160], ready=is_ready(k, kinds), note="" if is_ready(k, kinds) else soon_note(k, kinds)))
    return out


# ================================================================== 종류별 최근 소요 통계(council_kinds · 화면 예상 1줄)
def kind_stats(index_rows, since_days=60):
    """read_index() 행 → {kind: {n, sec_med, calls_med, by_level: {lv: {n, sec_med}}}} — 끝난 run 만."""
    cut = (datetime.datetime.now() - datetime.timedelta(days=since_days)).isoformat()
    acc = {}
    for r in index_rows or []:
        k = r.get("kind") or ""
        e = r.get("end") or {}
        if not k or not e.get("sec") or (r.get("started_at") or "") < cut:
            continue
        a = acc.setdefault(k, {"sec": [], "calls": [], "lv": {}})
        a["sec"].append(float(e["sec"]))
        a["calls"].append(int(e.get("seat_calls") or len(r.get("seats") or [])))
        a["lv"].setdefault(r.get("level") or "deep", []).append(float(e["sec"]))
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    return {k: dict(n=len(a["sec"]), sec_med=round(med(a["sec"])), calls_med=med(a["calls"]),
                    by_level={lv: dict(n=len(v), sec_med=round(med(v))) for lv, v in a["lv"].items()}) for k, a in acc.items()}


def level_stats(index_rows, mode="M2", since_days=60):
    """종류 기록이 아직 없을 때의 예상 — 모드·수준별 지난 run 소요(초) 중앙값과 좌석 수."""
    cut = (datetime.datetime.now() - datetime.timedelta(days=since_days)).isoformat()
    acc = {}
    for r in index_rows or []:
        e = r.get("end") or {}
        if r.get("mode") != mode or not e.get("sec") or e.get("state") != "끝" or (r.get("started_at") or "") < cut:
            continue
        acc.setdefault(r.get("level") or "deep", []).append((float(e["sec"]), len(r.get("seats") or [])))
    out = {}
    for lv, xs in acc.items():
        s = sorted(x[0] for x in xs)
        c = sorted(x[1] for x in xs)
        out[lv] = dict(n=len(xs), sec_med=round(s[len(s) // 2]), seats_med=c[len(c) // 2])
    return out


def estimate_line(kind, depth, index_rows):
    """화면 「부르기 전 예상」 1줄 — 종류 기록 → 없으면 같은 모드·수준 지난 run → 없으면 kinds.yaml cost."""
    depth = norm_depth(depth) or "deep"
    st = (kind_stats(index_rows).get(kind) or {}).get("by_level", {}).get(depth)
    if st and st.get("n"):
        return f"예상 — 이 종류·{DEPTH_KO[depth]} 지난 {st['n']}건 중앙 약 {max(1, round(st['sec_med'] / 60))}분"
    if kind in ("engineers", "design"):                       # 회차 5M — 전용 작업 스레드라 같은 모드(M2) 지난 run 은 예상이 못 된다
        return "첫 실행 — 예상 없음 · 대략 " + str(kind_def(kind).get("cost") or "기록 없음")
    ls = level_stats(index_rows, kind_def(kind).get("mode") or "M2").get(depth)
    rebut = 0 if depth == "review" else None
    if ls and ls.get("n"):
        calls = ls["seats_med"] + (0 if rebut == 0 else ls["seats_med"])
        return (f"예상 — 같은 모드·{DEPTH_KO[depth]} 지난 {ls['n']}건 중앙 약 {max(1, round(ls['sec_med'] / 60))}분 · "
                f"좌석 호출 약 {calls}" + (" + 릴레이 0~4" if kind == "research" and depth != "review" else ""))
    return "예상 — " + str(kind_def(kind).get("cost") or "기록 없음")


# ================================================================== 2-2·2-3 Research — 「못 찾음」 구획 · 구조 요청 · 구조 답
_NF_HEAD = re.compile(r"(?m)^#{1,4}\s*(?:\d+\.\s*)?못\s*찾음\s*$")


def parse_notfound(text):
    """좌석 답 → 「## 못 찾음」 구획의 항목 목록 [{item, tried, need}] (표 | 항목 | 시도한 경로 | 필요한 것 | 또는 「- 항목 — 시도: … — 필요: …」).
       구획이 없으면 None(지시를 안 따름) · 「없음」이면 []."""
    t = str(text or "")
    m = None
    for m in _NF_HEAD.finditer(t):
        pass                                          # 마지막 구획(답 끝)
    if not m:
        return None
    body = t[m.end():]
    nxt = re.search(r"(?m)^#{1,4}\s+\S", body)
    if nxt:
        body = body[:nxt.start()]
    out = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if re.fullmatch(r"[\s:\-|]+", s.replace("|", " ")) or not cells or cells[0] in ("항목", "") or re.fullmatch(r":?-{2,}:?", cells[0]):
                continue
            if re.fullmatch(r"(?:없음|—|-)", cells[0]):
                continue
            out.append(dict(item=cells[0][:300], tried=(cells[1] if len(cells) > 1 else "")[:400],
                            need=(cells[2] if len(cells) > 2 else "")[:300]))
        elif re.match(r"^(?:[-*•]|\d+[.)])\s+", s):
            body_ = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", s)
            if re.fullmatch(r"없음\.?", body_):
                continue
            parts = re.split(r"\s+[—–-]\s+(?=시도|필요)", body_)
            item = parts[0]
            tried = next((re.sub(r"^시도[^:：]*[:：]\s*", "", p) for p in parts[1:] if p.startswith("시도")), "")
            need = next((re.sub(r"^필요[^:：]*[:：]\s*", "", p) for p in parts[1:] if p.startswith("필요")), "")
            out.append(dict(item=item[:300], tried=tried[:400], need=need[:300]))
    return out


RELAY_HEAD = "| 항목 번호 | 찾음/못 찾음 | 값(찾은 내용) | 출처(URL·사건번호·조문·서지) | 연 경로 |"


def relay_prompt(question, items, rnd=1, letters=None, extra=""):
    """구조 요청 지시문 — items [{no, item, tried, need, from}] · 「다른 경로로 찾아라」 · 결과 표 1개."""
    qh = str(question or "").strip()
    qh = qh[:2000] + (f"\n…(질문 이하 {len(qh) - 2000:,}자 생략)" if len(qh) > 2000 else "")
    L = [f"[막힘 릴레이 {rnd}바퀴 — 구조 요청] 같은 질문을 받은 다른 좌석(이름 가림)이 아래 항목을 찾지 못했다. "
         "그 좌석이 이미 시도한 경로는 되풀이하지 말고 **다른 경로**(다른 검색어 · 다른 사이트 · 공식 DB · 원문 PDF · 판례·법령 DB · 보도 원문)로 찾아라.",
         "찾은 것은 원문을 직접 열어 확인한 값만 적는다 — 기억으로 채우지 않는다. 못 찾았으면 「못 찾음」과 새로 시도한 경로를 적는다.",
         "출력은 표 하나만: " + RELAY_HEAD, ""]
    for x in items:
        L.append(f"- **항목 {x['no']}** {x['item']}" + (f" — 이미 시도: {x['tried']}" if x.get("tried") else "")
                 + (f" — 필요한 것: {x['need']}" if x.get("need") else ""))
    if extra:
        L += ["", extra]
    L += ["", "[원 질문(앞부분)]", qh]
    return "\n".join(L)


def parse_relay(text, nos):
    """구조 답 → {항목 번호: dict(found, value, source, path)} — 표의 첫 칸에서 번호를 읽는다(없는 번호는 버림)."""
    out = {}
    for ln in str(text or "").splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2 or re.fullmatch(r":?-{2,}:?", cells[0] or "-") or cells[0].startswith("항목"):
            continue
        m = re.search(r"\d+", cells[0])
        if not m or int(m.group(0)) not in nos:
            continue
        st = cells[1]
        found = bool(re.search(r"찾음|found|확인", st)) and not re.search(r"못\s*찾|not\s*found|미확인", st, re.I)
        src = cells[3] if len(cells) > 3 else ""
        out[int(m.group(0))] = dict(found=found and bool(src.strip(" —-")), value=(cells[2] if len(cells) > 2 else "")[:600],
                                    source=src[:400], path=(cells[4] if len(cells) > 4 else "")[:300], status=st[:40])
    return out


_URL_RE = re.compile(r"https?://[^\s|<>\"')\]]+")
_CASE_RE = re.compile(r"\d{2,4}\s?[가-힣]{1,3}\s?\d{1,7}")


def source_kinds(src):
    """출처 칸 → 기계 대조 가능한 식별(url · case · doi · statute) 목록."""
    s = str(src or "")
    k = []
    if _URL_RE.search(s):
        k.append("url")
    if re.search(r"10\.\d{4,9}/\S+", s):
        k.append("doi")
    if _CASE_RE.search(s):
        k.append("case")
    if re.search(r"「[^」]{2,40}」\s*제\d+조|법\s*제\d+조", s):
        k.append("statute")
    return k


def library_search(terms, vault=None, cap=5):
    """심층 릴레이 기계 수단 — 서고 대장(Library/LIBRARY_MASTER.md)·Zotero 스냅숏(40_Literature/zotero/library.json) 제목 낱말 겹침(읽기만)."""
    vault = vault or _vault()
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", " ".join(terms or [])) if w not in ("항목", "필요한", "시도")]
    if not vault or not words:
        return []
    hits = []
    lm = os.path.join(os.path.dirname(vault), "Library", "LIBRARY_MASTER.md")
    try:
        with open(lm, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                n = sum(1 for w in set(words) if w in ln)
                if n >= max(2, len(set(words)) // 2):
                    hits.append(dict(where="LIBRARY_MASTER", line=ln.strip()[:240], score=n))
    except OSError:
        pass
    zp = os.path.join(vault, "40_Literature", "zotero", "library.json")
    try:
        with open(zp, encoding="utf-8") as fh:
            items = json.load(fh)
        items = items.get("items", items) if isinstance(items, dict) else items
        for it in items if isinstance(items, list) else []:
            ttl = str(it.get("title") or "")
            n = sum(1 for w in set(words) if w in ttl)
            if n >= max(2, len(set(words)) // 2):
                hits.append(dict(where="Zotero", line=f"{ttl[:160]} · {it.get('citation-key') or it.get('id') or ''}", score=n))
    except (OSError, ValueError):
        pass
    return sorted(hits, key=lambda x: -x["score"])[:cap]


def ledger_md(rows, style="full", cap=8):
    """찾기 원장 표(결과 틀 맨 끝 · 기계 조립).
       회차 5O(6-1) 값 칸 style — full(5L 그대로 · 바이트 같음) · compact(「찾음」 행만 표로 · 상한 cap · 나머지는 결과별 건수 1줄)
       · contra(「찾음」 표 + 「틀린 출처」 는 표 밖 한 줄 목록 「본문에 쓰지 않음」 · 나머지 건수 1줄)."""
    if not rows:
        return ""
    if style in ("compact", "contra"):
        found = [r for r in rows if r.get("final") == "찾음" or r.get("result") == "찾음"]
        wrong = [r for r in rows if r.get("final") == "틀린 출처" or r.get("result") == "틀린 출처"]
        rest = [r for r in rows if r not in found and (style == "compact" or r not in wrong)]
        L = ["## 찾기 원장(막힘 릴레이 · 기계 조립 · 찾은 것만)", ""]
        if found:
            L += ["| # | 항목 | 누가·어디서 | 출처 | 기계 대조 |", "|---|---|---|---|---|"]
            for r in found[:cap]:
                L.append(f"| {r.get('no')} | {str(r.get('item', ''))[:80].replace('|', '/')} | "
                         f"{str(r.get('helper_label') or r.get('where') or '—').replace('|', '/')} | "
                         f"{str(r.get('source') or '—')[:120].replace('|', '/')} | {r.get('check') or '—'} |")
            if len(found) > cap:
                L.append(f"\n(찾음 {len(found) - cap}건 더 — relay.md)")
        else:
            L.append("- 찾은 것 없음")
        if style == "contra" and wrong:
            L += ["", "**출처와 값이 어긋남 — 본문에 쓰지 않음:** " + " · ".join(f"#{r.get('no')} {str(r.get('item', ''))[:40]}" for r in wrong[:cap])]
        if rest:
            cnt = {}
            for r in rest:
                k = r.get("final") or r.get("result") or "?"
                cnt[k] = cnt.get(k, 0) + 1
            L += ["", "그 밖: " + " · ".join(f"{k} {v}" for k, v in cnt.items()) + " (전체 표 = run 폴더 relay.md)"]
        return "\n".join(L) + "\n"
    L = ["## 찾기 원장(막힘 릴레이 · 기계 조립)", "", "| # | 항목 | 못 찾은 좌석 | 바퀴 | 누가·어디서 | 결과 | 출처 | 기계 대조 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r.get('no')} | {str(r.get('item', ''))[:80].replace('|', '/')} | {r.get('from_label', '')} | {r.get('round') or '—'} | "
                 f"{str(r.get('helper_label') or r.get('where') or '—').replace('|', '/')} | {r.get('result', '')} | "
                 f"{str(r.get('source') or '—')[:120].replace('|', '/')} | {r.get('check') or '—'} |")
    return "\n".join(L) + "\n"


def unresolved_nos(rows):
    """항목 단위 — 어느 좌석이든 「찾음」(기계 대조 통과)이면 그 항목은 풀림 · 나머지 항목 번호."""
    found = {r.get("no") for r in rows if r.get("final") == "찾음" or r.get("final_item") == "찾음"}
    return [n for n in dict.fromkeys(r.get("no") for r in rows) if n not in found]


def unresolved_md(rows):
    keep = set(unresolved_nos(rows))
    left = [r for r in rows if r.get("no") in keep]
    if not left:
        return ""
    seen, L = set(), ["## 미확인 — 끝까지 못 찾음(막힘 릴레이 뒤 · 기계 조립)", ""]
    for r in left:
        if r.get("no") in seen:
            continue
        seen.add(r.get("no"))
        tried = "; ".join(x for x in (r.get("tried"), r.get("tried_more")) if x)
        L.append(f"- 미확인 — {str(r.get('item', ''))[:200]} · 시도 경로: {tried[:300] or '좌석이 적지 않음'}")
    return "\n".join(L) + "\n"


def count_unconfirmed(body):
    """종합 본문의 「미확인」 절(## 3. 미확인 · ## 미확인 …) 항목 수(목록·표 줄)."""
    t = str(body or "")
    n = 0
    for m in re.finditer(r"(?m)^#{2,3}\s*(?:\d+\.\s*)?미확인[^\n]*$", t):
        rest = t[m.end():]
        nx = re.search(r"(?m)^#{1,3}\s+\S", rest)
        sec = rest[:nx.start()] if nx else rest
        for ln in sec.splitlines():
            s = ln.strip()
            if re.match(r"^(?:[-*•]|\d+[.)])\s+", s) and not re.search(r"^(?:[-*•]|\d+[.)])\s+없음", s):
                n += 1
            elif s.startswith("|") and not re.fullmatch(r"\|[\s:\-|]+\|", s) and not re.match(r"\|\s*(?:항목|주장|#)\s*\|", s):
                n += 1
    return n


# ================================================================== 3-2 Decision — 좌석 권고 · 결정문 점검
_SYM = "ⓐⓑⓒⓓⓔⓕ"


def parse_recommend(text):
    """좌석 답 → dict(rec=「ⓐ」 또는 원문, conf=높음|보통|낮음|'', human=True/False/None)."""
    t = str(text or "")
    rec = ""
    m = None
    for m in re.finditer(r"(?m)^[>*\s-]*\**권고\**\s*[:：]\s*\**\s*([ⓐ-ⓕ]|[A-Fa-f](?=[\s).,·]|$)|\(?[a-f]\))?\s*([^\n]{0,60})", t):
        pass
    if m:
        sym = (m.group(1) or "").strip("() ")
        if sym and sym.lower() in "abcdef" and len(sym) == 1:
            sym = _SYM["abcdef".index(sym.lower())]
        rec = sym or re.sub(r"[*`]", "", m.group(2) or "").strip()[:40]
    c = re.findall(r"확신도\s*[:：]\s*\**\s*(높음|보통|낮음|중간|high|medium|low)", t, re.I)
    conf = {"중간": "보통", "high": "높음", "medium": "보통", "low": "낮음"}.get(c[-1].lower(), c[-1]) if c else ""
    h = re.findall(r"사람\s*결정\s*필요\s*[:：]\s*\**\s*(예|아니오|아니요|yes|no)", t, re.I)
    human = (h[-1].lower() in ("예", "yes")) if h else None
    return dict(rec=rec, conf=conf, human=human)


def decision_check(recs, final_body=""):
    """좌석 권고들 + 결정문 → dict(split, counts, human_needed, final_says, override, line). ★다수결 금지 — 갈리면 사람 결정 필요 = 예."""
    vals = {k: v.get("rec") for k, v in (recs or {}).items() if v.get("rec")}
    counts = {}
    for v in vals.values():
        counts[v] = counts.get(v, 0) + 1
    split = len(counts) > 1
    seat_human = any(v.get("human") for v in (recs or {}).values())
    fs = re.findall(r"사람\s*결정\s*필요\s*[:：]?\s*\**\s*(예|아니오|아니요)", str(final_body or ""))
    final_says = (fs[0] == "예") if fs else None
    need = bool(split or seat_human or final_says)
    override = bool(need and final_says is False)
    why = []
    if split:
        why.append("좌석 권고 갈림(" + " · ".join(f"{k} {n}" for k, n in sorted(counts.items())) + ")")
    if seat_human:
        why.append("좌석이 사람 결정 필요를 적음")
    if final_says:
        why.append("결정문이 사람 결정 필요 = 예")
    if not vals:
        why.append("좌석 권고 줄을 읽지 못함")
    line = (("⚠ " if need else "ⓘ ") + f"사람 결정 필요 = {'예' if need else '아니오'}" + (" — " + " · ".join(why) if why else "")
            + (" · ★결정문은 「아니오」였으나 기계가 「예」로(다수결 금지)" if override else ""))
    return dict(split=split, counts=counts, human_needed=need, final_says=final_says, override=override, line=line, recs=vals)


# ================================================================== 3-1 호출 판단표(decide --check · 언어모델 0)
REV = {"예": 0, "yes": 0, "쉬움": 0, "비용 큼": 1, "비용큼": 1, "큼": 1, "아니오": 2, "no": 2, "불가": 2}
SCOPE = {"파일 1": 0, "파일1": 0, "파일": 0, "한 파일": 0, "과제": 1, "한 과제": 1, "한 창": 1, "한창": 1, "창 하나": 1, "트랙": 1,
         "여러 창": 2, "여러창": 2, "여러 과제": 2, "여러 트랙": 2, "사람": 2, "외부": 2}      # 5L 실호출 — 「한 창」 이 모름으로 셈해짐 → 별칭
STAKES = {"낮음": 0, "보통": 1, "높음": 2}
OUTS = ("부르지 않음", "선례 따름", "빠른 2좌석", "정식 소집(심화)", "정식 소집(심층)")


def _tokens(s):
    t = str(s or "").lower()
    w = set(re.findall(r"[가-힣a-z0-9]{2,}", t))
    stop = {"합의부", "질문", "결정", "판단", "검토", "있는지", "어떻게", "그리고", "the", "and", "for"}
    return {x for x in w if x not in stop}


def overlap(a, b):
    A, B = _tokens(a), _tokens(b)
    return round(len(A & B) / len(A | B), 3) if A and B else 0.0


EASY_SKIP = True    # 회차 5L 3-6 측정 — 「되돌림 예 + 중요도 높음 아님 = 부르지 않음」(원장 결정 20줄 · 두 채점자 맞힘 Codex 8→10 · Claude 5→14 · [표본 안])


def decide_check(reversible="", scope="", stakes="", effort="", question="", ledger=None, precedents=None, usage=None,
                 track="", thr=0.34, easy_skip=None):
    """입력 → dict(out, level, reason, line, precedent, ledger_hit, usage, score). 규칙 표 = 이 파일의 decide_check."""
    r = REV.get(str(reversible).strip().lower(), REV.get(str(reversible).strip(), None))
    sc = SCOPE.get(str(scope).strip(), None)
    st = STAKES.get(str(stakes).strip(), None)
    unk = [n for n, v in (("reversible", r), ("scope", sc), ("stakes", st)) if v is None]
    r, sc, st = (1 if r is None else r), (1 if sc is None else sc), (1 if st is None else st)
    score = r + sc + st
    why = [f"되돌림 {reversible or '모름'}(+{r}) · 범위 {scope or '모름'}(+{sc}) · 중요도 {stakes or '모름'}(+{st}) = {score}"]
    eff = str(effort or "").lower()
    if any(x in eff for x in ("low", "medium", "낮", "보통")) and score >= 2:
        score += 1
        why.append("지금 노력 낮음(+1)")
    # 원장·선례에 같은 결정
    hit_l = None
    for row in ledger or []:
        if row.get("kind") != "결정" or row.get("_superseded"):
            continue
        ov = overlap(question, row.get("summary", ""))
        if ov >= thr and (hit_l is None or ov > hit_l["overlap"]):
            hit_l = dict(id=row.get("id"), summary=row.get("summary", "")[:120], overlap=ov, window=row.get("window", ""))
    hits_p = find_precedents(question, precedents or [], track=track, k=1, thr=thr)
    hit_p = hits_p[0] if hits_p else None
    level = ""
    if (hit_p and not hit_p.get("reversed")) or hit_l:
        out = "선례 따름"
        ref = (hit_p or {}).get("run_id") or (hit_l or {}).get("id")
        why.append(f"같은 결정 있음 — {ref}" + (f"(겹침 {(hit_p or hit_l).get('overlap')})"))
        if st == 2 and r == 2:
            out, level = "정식 소집(심화)", "deep"
            why.append("단 중요도 높음 + 되돌릴 수 없음 — 선례를 보이고 정식 소집")
    elif score <= 1:
        out = "부르지 않음"
    elif (EASY_SKIP if easy_skip is None else easy_skip) and r == 0 and st < 2 and "reversible" not in unk:
        out = "부르지 않음"
        why.append("쉽게 되돌릴 수 있고 중요도 높음 아님 — 스스로 정함")
    elif score <= 3:
        out, level = "빠른 2좌석", "review"
    elif score <= 4 and not (st == 2 and r == 2):
        out, level = "정식 소집(심화)", "deep"
    else:
        out, level = "정식 소집(심층)", "intensive"
    if hit_p and hit_p.get("reversed"):
        why.append(f"선례 {hit_p['run_id']} 는 원장에서 뒤집힘 — 따르지 않음")
    low, uline = usage_low(usage)
    if low and out in OUTS[2:]:
        i = OUTS.index(out)
        out = OUTS[max(2, i - 1)] if i > 2 else "부르지 않음"
        level = {"빠른 2좌석": "review", "정식 소집(심화)": "deep"}.get(out, "")
        why.append("⚠ 사용량 낮음 — 한 단 낮춤(" + uline + ")")
    if unk:
        why.append("모름: " + ", ".join(unk) + "(보통으로 셈)")
    line = f"{out}" + (f" — {(hit_p or {}).get('run_id') or (hit_l or {}).get('id')}" if out == "선례 따름" else "") + " · " + " · ".join(why)
    if out == "부르지 않음":
        line += " → 스스로 정하고 원장 1줄(ledger.py add --kind 결정)"
    return dict(out=out, level=level, score=score, reason=why, line=line, precedent=hit_p, ledger_hit=hit_l,
                usage=uline, seats=(2 if out == "빠른 2좌석" else 4 if out.startswith("정식") else 0))


def usage_low(usage):
    """usage {codex: {used}, pplx: {pro, research}} → (낮음?, 1줄). 못 읽으면 (False, 「모름」)."""
    if not usage:
        return False, "사용량 모름"
    bits, low = [], False
    cx = usage.get("codex") or {}
    if cx.get("used") is not None:
        bits.append(f"ChatGPT 주간 {cx['used']:.0f}% 씀")
        low = low or float(cx["used"]) >= 85
    px = usage.get("pplx") or {}
    if px.get("pro") is not None:
        bits.append(f"Perplexity Pro 남음 {px['pro']}")
        low = low or int(px["pro"]) <= 10
    return low, (" · ".join(bits) or "사용량 모름")


# ================================================================== 3-4 선례집 · 원장 읽기
def _vault():
    """자료 폴더 — MULTIAI_VAULT > settings.json vault(같은 폴더 multiai_settings) · 없으면 빈 값."""
    try:
        if HERE not in __import__("sys").path:
            __import__("sys").path.insert(0, HERE)
        import multiai_settings
        v = multiai_settings.vault()
    except Exception:
        v = os.environ.get("MULTIAI_VAULT") or ""
    return v if v and os.path.isdir(v) else ""


def prec_path(vault=None):
    v = vault or _vault()
    return os.path.join(v, "_state", "council", "precedents.jsonl") if v else ""


def prec_load(path=None):
    p = path or prec_path()
    rows = {}
    try:
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    x = json.loads(ln)
                except ValueError:
                    continue
                rid = x.get("run_id")
                if not rid:
                    continue
                cur = rows.setdefault(rid, {"run_id": rid})
                if x.get("ev") == "accept":
                    cur.update(accept=x.get("accept"), ledger_id=x.get("ledger_id") or cur.get("ledger_id"), accept_at=x.get("at"),
                               accept_why=x.get("why", ""))
                else:
                    cur.update({k: v for k, v in x.items() if k != "ev"})
    except OSError:
        pass
    return list(rows.values())


def prec_add(row, path=None):
    p = path or prec_path()
    if not p:
        return False
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with _PREC_LOCK, open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return True


def ledger_read(vault=None, days=None):
    """원장 w/*.jsonl 읽기만 → 행 목록(뒤집힌 결정은 _superseded=True · 뒤집은 줄 id 는 _by)."""
    v = vault or _vault()
    d = os.path.join(v, "_state", "ledger", "w") if v else ""
    rows = []
    if not d or not os.path.isdir(d):
        return rows
    cut = (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat() if days else ""
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".jsonl"):
            continue
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as fh:
                for ln in fh:
                    try:
                        x = json.loads(ln)
                    except ValueError:
                        continue
                    if cut and str(x.get("ts") or "") < cut:
                        continue
                    rows.append(x)
        except OSError:
            continue
    sup = {x.get("supersedes"): x.get("id") for x in rows if x.get("supersedes") and x.get("kind") in ("변경", "철회")}
    for x in rows:
        if x.get("id") in sup:
            x["_superseded"], x["_by"] = True, sup[x["id"]]
    return rows


def find_precedents(question, precs, track="", k=3, thr=0.25, ledger=None):
    """가까운 선례 — 글 겹침(낱말 집합) + 같은 과제·트랙 +0.1 · 원장에 그 결정의 변경·철회가 있으면 reversed=True(뒤집힘)."""
    sup = {}
    for x in ledger or []:
        if x.get("supersedes") and x.get("kind") in ("변경", "철회"):
            sup[x["supersedes"]] = x.get("id")
    out = []
    for p in precs or []:
        ov = overlap(question, (p.get("q") or "") + " " + (p.get("decision") or ""))
        if track and p.get("track") and str(p["track"]).upper() == str(track).upper():
            ov += 0.1
        if ov < thr:
            continue
        rv = bool(p.get("reversed")) or bool(p.get("ledger_id") and p["ledger_id"] in sup)
        out.append(dict(run_id=p.get("run_id"), q=str(p.get("q") or "")[:160], decision=str(p.get("decision") or "")[:200],
                        accept=p.get("accept") or "", ledger_id=p.get("ledger_id") or "", track=p.get("track") or "",
                        overlap=round(ov, 3), reversed=rv, reversed_by=sup.get(p.get("ledger_id")) or "", at=p.get("at") or ""))
    return sorted(out, key=lambda x: -x["overlap"])[:k]


def precedent_block(hits):
    """좌석 지시문·판단표에 보일 「선례」 블록."""
    if not hits:
        return ""
    L = ["[선례 — 합의부 선례집 · 가까운 지난 결정(참고 · 따르는지·다른지와 까닭을 적어라)]"]
    for h in hits:
        L.append(f"- run {h['run_id']}" + (f" · {h['track']}" if h.get("track") else "") + f" · 겹침 {h['overlap']} — 질문: {h['q'][:120]} — 결정: {h['decision'][:160]}"
                 + (f" · 받아들임: {h['accept']}" if h.get("accept") else "") + (" · ★원장에서 뒤집힘 — " + h["reversed_by"] if h.get("reversed") else ""))
    return "\n".join(L) + "\n\n"


# ================================================================== 3-3 받아들임 → 원장 명령(실행은 앱 · 시험은 가짜)
ACCEPTS = {"받아들임": "받아들임", "accept": "받아들임", "accepted": "받아들임", "수용": "받아들임",
           "다르게 정함": "다르게 정함", "다르게정함": "다르게 정함", "differ": "다르게 정함", "reject": "다르게 정함",
           "보류": "보류", "hold": "보류"}


def norm_accept(v):
    return ACCEPTS.get(re.sub(r"\s+", " ", str(v or "")).strip().lower()) or ACCEPTS.get(str(v or "").strip()) or ""


def ledger_cmd(run_dir, caller, summary, track="", vault=None, python="python"):
    """받아들인 결정문 → ledger.py add 명령(argv). --window = 호출자 창(caller.window · 없으면 합의부).
       ★--agent 는 ledger.py 가 받는 값(claude-code)으로 — 「council」 은 ledger.py AGENTS 에 없다(5L [반증] · 요청서)."""
    v = vault or _vault()
    script = os.path.join(v, "scripts", "ledger.py") if v else "ledger.py"
    win = str((caller or {}).get("window") or "").strip() or "합의부"
    win = re.sub(r"[\\/:*?\"<>|]", "_", win)[:40]
    rel = run_dir
    try:
        rel = os.path.relpath(run_dir, os.path.dirname(v)).replace("\\", "/") if v else run_dir
    except ValueError:
        pass
    s = re.sub(r"\s+", " ", str(summary or "")).strip()
    s = ("합의부 결정문 받아들임: " + s)[:120]
    argv = [python, "-X", "utf8", script, "add", "--kind", "결정", "--summary", s, "--source", rel, "--window", win,
            "--agent", "claude-code"]
    if track:
        argv += ["--track", str(track)[:40]]
    return argv


def _decision_like(row):
    """색인 start 줄이 결정 성격인가 — kind=decision · M7(자문) · 질문 낱말 규칙 후보 1순위가 decision(언어모델 0)."""
    if row.get("kind") == "decision" or (row.get("mode") or "") == "M7":
        return True
    if (row.get("mode") or "M2") in ("M1", "M3", "M9"):          # 빠른 질의·교차 검수는 결정문이 아니다
        return False
    sg = suggest(str(row.get("q") or "")[:2000])
    return bool(sg) and sg[0].get("kind") == "decision"


def prec_backfill(vault=None, index_rows=None, write=True):
    """3-4 옛 run 메우기 — 색인(index.jsonl)의 결정 성격 run 만 읽어 선례집에 ev=backfill 줄(지난 run 폴더는 읽기만 · 시험 track=TEST·이미 있는 run 제외).
       → dict(seen, decision_like, added, skipped{…}, rows[앞 20])."""
    v = vault or _vault()
    runs = os.path.join(v, "_state", "council", "runs") if v else ""
    if index_rows is None:
        index_rows = []
        try:
            with open(os.path.join(runs, "index.jsonl"), encoding="utf-8") as fh:
                for ln in fh:
                    try:
                        index_rows.append(json.loads(ln))
                    except ValueError:
                        continue
        except OSError:
            pass
    have = {x["run_id"] for x in prec_load(prec_path(v))}
    ends = {x.get("run_id"): x for x in index_rows if x.get("ev") == "end"}
    out = dict(seen=0, decision_like=0, added=0, skipped={}, rows=[])

    def sk(why):
        out["skipped"][why] = out["skipped"].get(why, 0) + 1

    for x in index_rows:
        if x.get("ev") != "start":
            continue
        out["seen"] += 1
        if not _decision_like(x):
            continue
        out["decision_like"] += 1
        rid = x.get("run_id")
        tr = str((x.get("caller") or {}).get("track") or "")
        if tr == "TEST" or re.fullmatch(r"5[A-Z]\w{0,3}", tr):          # 합의부 회차 자체 시험(5B·5J …)도 선례가 아니다
            sk("시험 track=" + ("TEST" if tr == "TEST" else "합의부 회차"))
            continue
        if rid in have:
            sk("이미 있음")
            continue
        e = ends.get(rid) or {}
        if e.get("state") not in ("끝", None) or not e:
            sk("끝나지 않은 run")
            continue
        fp = os.path.join(runs, x.get("run_dir") or "", "final.md")
        try:
            with open(fp, encoding="utf-8") as fh:
                body = fh.read()
        except OSError:
            sk("final.md 없음")
            continue
        body = body.split("<!-- r5k:head:end -->", 1)[-1]
        i = body.rfind("\n# 최종보고서")
        body = body[i + 1:] if i >= 0 else body
        dec = decision_summary(body, 200)
        q0 = str(x.get("q") or "")
        qraw = q0
        try:
            with open(os.path.join(runs, x.get("run_dir") or "", "question.md"), encoding="utf-8") as fh:
                q0 = fh.read()
            qraw = q0
            q0 = q0.split("\n", 2)[2] if q0.startswith("# 질문") and q0.count("\n") >= 2 else q0
            q0 = re.split(r"\n## (?:입력\(읽기만\)|호출자)\n", q0)[0]
        except OSError:
            pass
        if "[입력]\n" in q0:                                     # M4~M8 역할 지시문 떼기(질문만 선례 글 겹침에)
            q0 = q0.split("[입력]\n", 1)[1]
        q0 = re.sub(r"^\s*#+\s*", "", q0)
        if re.sub(r"\s+", " ", dec)[:30] in re.sub(r"\s+", " ", qraw):     # 결론 대신 질문(역할 지시문 포함)을 집은 것 — 종합 없는 옛 run · 넣지 않음
            sk("결론 못 읽음")
            continue
        if not dec:
            sk("결론 못 읽음")
            continue
        row = dict(ev="backfill", run_id=rid, at=x.get("at") or "", q=re.sub(r"\s+", " ", q0).strip()[:200], decision=dec,
                   track=(x.get("caller") or {}).get("track", ""), window=(x.get("caller") or {}).get("window", ""), mode=x.get("mode") or "",
                   run_dir=x.get("run_dir") or "")
        if write:
            prec_add(row, prec_path(v))
        have.add(rid)
        out["added"] += 1
        if len(out["rows"]) < 20:
            out["rows"].append(dict(run_id=rid, track=row["track"], q=row["q"][:60], decision=dec[:60]))
    return out


def decision_summary(final_body, cap=100):
    """결정문 → 원장 요지(「## 1. 결론」 첫 줄)."""
    t = str(final_body or "")
    t = "\n".join(ln for ln in t.split("\n")                        # 제목(# …) · 머리 경고(ⓘ·⚠ · 인용 띠) 줄은 결정이 아니다
                  if not re.match(r"\s*(?:#\s|(?:>\s*|[-*]\s+|\*\*)?[ⓘ⚠↻⏱]|>\s*\*\*|-{3,}\s*$|Perplexity 자동 추가)", ln))
    m = re.search(r"(?m)^#{2,3}\s*1\.\s*결론[^\n]*\n+((?:.+\n?){1,3})", t)
    paras = [p_ for p_ in re.split(r"\n\s*\n", t.strip()) if p_.strip() and not p_.lstrip().startswith("#")]
    s = (m.group(1) if m else (paras[0] if paras else "")) if t.strip() else ""
    s = re.sub(r"[#>*`|]", "", s)
    return re.sub(r"\s+", " ", s).strip()[:cap]
