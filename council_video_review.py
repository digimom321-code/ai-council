"""Brief-specific checks. Select questions, never infer approvals, edits, or media quality."""
import re
import unicodedata
from typing import NamedTuple


class Topic(NamedTuple):
    title: str
    cue: str
    plan: str
    watch: str = ""  # Empty for decisions that cannot be settled by watching a film.
    needs: str = "viewed"


# Only fixed public text leaves this selector. The brief, client files and job history are
# never copied to the tool catalogue. The same keys link planning and screening evidence.
TOPICS = {
    "revision": Topic(
        "이전 판과 대조",
        r"피드백|수정|정정|바로잡|원본과|원안|기존|이전\s*판|직전\s*(?:판|질문|답|문답)|초안|다시\s*그|되돌|원래|유지|살리|보강|없애|"
        r"바꿔|바꾼|그대로|말한\s*(?:건|것)|뜻이|의미함|비유|최신\s*의견|[0-9]{1,4}\s*차(?!량|선|례)|"
        r"\b(?:feedback|revis(?:e|ed|ion|ions)|previous version|keep the|correction)\b",
        "최신 정정과 직전 문답에서 기준판과 대상을 짚는다. 지킬 것, 바꿀 것, 뺄 것을 구분하고 요청 밖의 변화도 찾는다."),
    "blend": Topic(
        "두 안의 결합",
        r"(?:[0-9a-z]\s*안|버전\s*[0-9a-z]).{0,120}(?:[0-9a-z]\s*안|버전\s*[0-9a-z])|"
        r"\b(?:combine|blend|merge)\b.{0,80}\b(?:versions?|concepts?|options?)\b",
        "중심안의 사건과 다른 안에서 빌릴 요소를 나눈다. 두 장면이 같은 역할을 반복하는지 본다."),
    "reveal": Topic(
        "장면이 이어지는 순서",
        r"전환|전개|이어지|이어가|이어질|이어졌|이어져|이어\s*달|등장|단계적|한꺼번에|처음부터|한\s*번에|연결(?:되는|고리)|"
        r"되감|역재생|거꾸로|빗나|엇나|(?:컷|장면|화면).{0,16}넘어가|\b(?:transitions?|reveal|unfold|cut to|rewind)\b",
        "변화 직전, 변화를 일으킬 동작, 도착 화면의 순서를 적는다. 첫 장면으로 돌아오면 같은 대상의 달라진 점을 짚는다.",
        "전환 앞뒤를 재생한다. 연결 동작이 끝나기 전에 다음 화면이 다 드러나거나 중간 행동이 끊기는 시점을 찾는다."),
    "continuity": Topic(
        "시선과 움직임",
        r"[13]\s*인칭|시점|시선|동선|시차|입체|(?<![0-9])3\s*d(?![a-z0-9])|카메라|가려지|가리지|"
        r"클로즈업|앵글|빨려|뒤로.{0,12}(?:이동|물러)|\b(?:pov|camera|parallax|occlusion|three[- ]dimensional)\b",
        "시작·중간·끝에서 보는 위치와 이동 방향, 앞뒤 물체의 가림, 방향이 바뀌는 순간의 기준점을 정한다.",
        "같은 구도에서 전경과 배경의 상대 이동을 본다. 방향이 바뀔 때 대상이 가려지거나 시선이 끊기는가."),
    "performance": Topic(
        "표정과 발화",
        r"대사|독백|목소리|음성|발화|입\s*모양|입술|표정|감정|립싱크|연기자|제스처|"
        r"\b(?:voice|dialogue|monologue|lip[- ]?sync|facial expression)\b",
        "무음에서도 읽힐 표정과 몸짓을 짚는다. 발화가 있으면 입 모양·쉼과 색·빛의 반응 순서를 적고 보류한 음성은 구분한다.",
        "무음으로 눈·입과 몸짓이 자연스럽게 이어지는지 본다. 대사가 있으면 실제 들은 음절과 표정이 어긋난 곳도 적는다."),
    "screen": Topic(
        "화면과 문구",
        r"문구|표제|제목|카피|슬로건|용어|자막|글꼴|글씨|화면.{0,28}(?:삭제|입력|장치)|노트북|모니터|키보드|마우스|클릭|입력\s*기기|"
        r"삭제|빼\s*줘|제거|\b(?:device|monitor|keyboard|remove|omit|on[- ]screen copy|tagline|captions?|slogan)\b",
        "조작에 필요한 물건과 동작, 남길 표장과 뺄 설명을 나눈다. 예시·추천·확정 문구와 맡긴 선택을 구별한다.",
        "표시된 문구를 확정 문안과 대조한다. 조작할 물건과 결과가 보이며 불필요한 설명이 되살아나지 않았는가."),
    "subject": Topic(
        "결말의 중심 대상",
        r"엔딩|결말|마지막.{0,24}(?:로고|장면|화면|표장|인장)|브랜드|제품|상품|전시|주목|중요한\s*(?:대상|물건|유물)|"
        r"\b(?:brand|product|logo|final shot|ending)\b",
        "마지막에 무엇이 먼저 보이고 왜 중요한지 적는다. 배경과 장식이 중심 대상을 가리지 않는가.",
        "결말에서 먼저 보이는 대상과 그 이유를 짚는다. 표장 직전의 행동이 관객에게 결과를 보여 주는가."),
    "scope": Topic(
        "작업 순서와 한도",
        r"보류|승인|먼저|체크\s*포인트|그\s*다음|확정.{0,15}(?:뒤|후)|컨[셉샙].{0,35}다음|크레딧|예산|(?<![가-힣])상한|"
        r"한도|최대(?!한)|선호|(?:결제|차감|재시도|견적|사용량)|\d{1,4}\s*초\s*(?:이[내하]|미만|정도|까지)|"
        r"\b(?:defer|budget|cap|credits?|maximum|preferred|approval)\b",
        "이번 범위와 보류·재개 조건, 선호 길이와 상한을 나눈다. 조회·주문·확정 차감은 별도 근거로 확인한다. 미결 건은 다시 의뢰하지 않는다."),
    "focus": Topic(
        "구도와 강조",
        r"구도|화면\s*구성|배치|강조|눈에\s*(?:덜\s*)?띄|눈에\s*안\s*들|거슬|가독|두드러|주인공.{0,12}작|"
        r"화살[표촉]|지시선|굵기|두께|흐리게|희미|약하게|덜\s*보이|너무\s*작아|키가\s*작|같은\s*(?:계|걔)열|색상|색깔|채도|잔색|섞여\s*나|"
        r"\b(?:composition|emphasis|contrast|indicator|arrow(?:head)?|legibility|opacity)\b",
        "무엇을 먼저 보고 어디로 시선을 옮길까. 표시마다 모양·방향·색·굵기와 남아 있을 시간, 강조 정도를 따로 정한다.",
        "보통 재생 크기에서 대상과 표시를 구분한다. 색과 강도를 바꾼 뒤에도 필요한 구간 내내 모양과 방향이 읽히는가."),
    "style": Topic(
        "화풍과 참고 범위",
        r"화풍|선화|질감|재질|색감|그림체|톤이?\s*(?:다르|다른)|참고|레퍼런스|비유|처럼\s*보|"
        r"유치|영화적|극장판|고급스럽|사실적.{0,20}장면|베끼|배끼|"
        r"\b(?:reference|metaphor|visual style|texture|palette|art direction)\b",
        "앞뒤 장면에서 지킬 선·재질·빛과 의도한 대비를 나눈다. 비유와 참고에서 빌릴 속성, 옮기지 않을 형태를 밝힌다.",
        "앞 장면·해당 장면·다음 장면을 잇달아 본다. 색이 섞이거나 선·재질이 튀는 곳과 의도한 대비를 구별한다."),
    "motion": Topic(
        "대상별 실제 움직임",
        r"움직|동작|몸짓|걸음|어떻게\s*애니메이션|딛[어여]|찍는\s*효과|달리기|뛰는|뛸\s*때|뛰어|경직|흐르는|흔들|회전|진동|출렁|꿀렁|"
        r"\b(?:motion|moving|animate|stationary|oscillat(?:e|ion))\b",
        "움직일 사람과 물건마다 시작과 끝에서 달라질 위치·자세를 적는다. 고정할 지점과 카메라·배경 효과를 분리한다.",
        "대상별로 기준점에 대한 위치와 자세를 추적한다. 밝기·카메라 효과만 바뀐 곳, 가려진 곳과 변화 폭이 부족한 곳을 짚는다."),
    "boundary": Topic(
        "경계와 기준점",
        r"경계|테두리|범위\s*안|벗어나|잔광|잔상|끝점|중심점|중앙점|회전축|화살[촉표]|지시선|바늘|"
        r"\b(?:bounds?|boundary|trails?|outline|tip|anchor|pivot|arrow(?:head)?)\b",
        "표시의 기준점과 지켜야 할 경계를 정한다. 경계가 가장 좁아질 때도 끝점과 잔광이 안에 남는가.",
        "시작·중간·끝과 여백이 가장 좁은 순간에 기준점, 끝점, 잔광을 따로 대조한다. 되감기와 전환도 살핀다."),
    "timing": Topic(
        "구간별 길이와 속도",
        r"분량|지속\s*시간|머무|길이|화면\s*텀|시간을?\s*(?:더|소모)|간격|짧|길었|길다|늘리|늘려|늘어|줄여|오래|속도|느리|느려|급박|빠르|빠른|"
        r"잠깐|템포|[0-9]{1,5}\s*[~∼–-]\s*[0-9]{1,5}\s*초|\b(?:retime|timing|duration|pacing|speed|longer|shorter)\b",
        "늘리거나 줄일 구간과 그대로 둘 구간을 정한다. 같은 행동이 실제 보이는 시간과 전체 길이를 나누고 상한을 목표로 삼지 않는다.",
        "재편집했다면 같은 행동을 찾아 시작과 끝을 짚는다. 늘린 시간에 동작이 보이는지, 다른 구간까지 느려졌는지 확인한다."),
    "meaning": Topic(
        "첫 시청에서 읽히는 사건",
        r"초견|첫\s*(?:시청|관람)|처음\s*(?:본|보는|봤|보면|접하|들으)|시청자|관객|모르는\s*사람|"
        r"반복|뜬금|전달력|무슨\s*(?:뜻|일)|이해하|이해할|뭔지\s*모르|"
        r"\b(?:first[- ]time|audience|first viewing|unfamiliar|repeat(?:s|ed)?)\b",
        "처음 보는 사람이 누가 무엇을 바꿔 어떤 결과를 얻었는지 말할 단서를 찾는다. 반복이면 달라지는 점과 반복할 이유를 짚는다.",
        "설명 없이 한 번 보고 원인과 결과를 한 문장으로 적는다. 다르게 읽힐 대목도 적고 실제 관객 반응과 구별한다."),
    "framing": Topic(
        "세로 화면과 가림",
        r"세로|9\s*:\s*16|쇼츠|릴스|모바일|작은\s*화면|가림|잘리|잘림|"
        r"\b(?:portrait|vertical|reels?|shorts|mobile|cropp?ing|safe area)\b",
        "화면을 줄이거나 다시 배치해도 남아야 할 얼굴·동작·표시·문구와 가림 위험을 장면마다 짚는다.",
        "목표 화면 비율과 작은 재생 크기에서 단서가 잘리거나 가려지는지 본다. 실제 기기에서 보지 못한 부분은 따로 남긴다."),
    "sound": Topic(
        "효과음과 음량",
        r"소리|효과음|환경음|배경음|음향|음량|볼륨|사운드|노래|발소리|접점음|통화음|음악|소음|동기화|"
        r"\b(?:audio|sfx|sound(?:s|track)?|volume|loudness|mix|music|foley)\b",
        "바꿀 소리와 유지할 대사·배경을 나눈다. 어느 행동에 소리가 시작하고 쉬는지, 동기와 세기를 따로 정한다.",
        "해당 효과를 따로 들을 때와 대사·배경에 섞였을 때의 차이를 적는다. 단독 음원이 없으면 구분하고 작은 소리가 묻히거나 말을 덮는지 듣는다.",
        "heard"),
    "finish": Topic(
        "보정 전후의 선과 질감",
        r"화질|선명|해상도|업스케일|보정본|영상\s*보정|윤곽|이중선|번짐|입자|"
        r"\b(?:upscal(?:e|ing)|sharpen(?:ing)?|image quality|denois(?:e|ing)|enhanc(?:e|ement|er))\b",
        "입력판의 첫 장면과 길이를 확인한다. 또렷해질 선과 남겨야 할 번짐·입자를 지정한다. 보정 요청과 본편 선택은 별개다.",
        "보통 크기와 같은 배율의 확대에서 동일 장면을 비교한다. 이중 윤곽, 뭉침, 사라진 질감과 흔들림을 기록한다. 한 판만 있으면 개선은 미확인이다."),
    "sync": Topic(
        "소리와 화면의 반응",
        r"립싱크|동기화|(?:음량|볼륨|소리|효과음|발화|음성|대사|통화음).{0,36}(?:타이밍|진동|맞춰|맞는|반응|시차|일치|동작|어긋|박자)|"
        r"(?:타이밍|진동|동작|반응|시차|일치|박자).{0,36}(?:음량|소리|효과음|발화|음성|대사)|"
        r"\b(?:sync|lip[- ]?sync|audio[- ]reactive)\b",
        "어떤 동작과 소리가 짝인지, 함께 바뀔 것과 늦게 반응할 것을 적는다. 반응 시점과 변화 폭을 각각 정한다.",
        "같은 구간을 보고 들으며 동작과 음절·효과음의 시작과 쉼을 맞춰 본다. 시점이 맞아도 반응이 너무 작거나 크지 않은가.",
        "both"),
    "choice": Topic(
        "선택과 위임 범위",
        r"정하지\s*말|맡기|맡긴|네가\s*(?:골라|결정)|너가\s*결정|추천|채택|예시|물어\s*봐|의견.{0,12}들어|"
        r"더\s*좋은\s*(?:표현|용어|문구)|\b(?:shortlist|wording|delegate|recommendation)\b",
        "후보와 사용자 지정 부분, 맡긴 선택을 나눈다. 지명한 검토자의 응답 유무와 이견을 적고 확정한 부분을 다시 투표하지 않는다."),
    "clarify": Topic(
        "짧은 의견의 대상",
        r"(?:^|[\n:：])\s*(?:(?:그거|그것|이것|이거|거기|그 부분)(?:만|은|는|을|를)?\s*)?"
        r"(?:(?:아주|살짝|좀|조금|조금만|약간|조금씩|더|덜)\s*){1,5}"
        r"(?:크게|작게|키[워우]|줄여|밝게|어둡게|흐리게|진하게|굵게|길게|짧게|강하게|약하게|빠르게|느리게|선명하게|[.!?]|$)",
        "직전 질문과 답에서 대상과 기준판이 하나로 좁혀지는가. 모호하면 미확인으로 남긴다. 같은 양을 다시 적용하지 않는다."),
}

PATTERNS = {key: re.compile(row.cue, re.I | re.S) for key, row in TOPICS.items()}
STATES = {"match": "계획에 반영", "revise": "수정 필요", "defer": "범위 밖·보류", "unknown": "미확인"}
# Distinguish a dimension from a round before matching any cue. In particular, keep
# '3차 원화', '3차원본' and the first '3차' in '3차 시안의 3차원 모형' as revisions.
_DIMENSION = re.compile(r"(?<![0-9])([0-9]+|삼)[ \t]*차(?:원(?!본|고|안|문|판)|[ \t]+원(?!화|본|고|안|문|판))")
_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")


def select(question, revision=False, *, aspect=None):
    """Return fixed questions only. Never rewrite the original brief or infer consent."""
    text = unicodedata.normalize("NFC", str(question or "")).translate(_DIGITS)
    text = _DIMENSION.sub(lambda m: "3D " if m[1] in ("3", "삼") else "차원 ", text)
    keys = {k for k, pattern in PATTERNS.items() if pattern.search(text)}
    if revision:
        keys.add("revision")
    if aspect == "9:16":
        keys.add("framing")
    if "sound" in keys and "motion" in keys:
        keys.add("sync")
    return {k: dict(title=t.title, test=t.plan) for k, t in TOPICS.items() if k in keys}


def screening(points):
    """Only questions answerable in the screening room, paired by stable topic key."""
    return {k: dict(title=t.title, test=t.watch, needs=t.needs)
            for k, t in TOPICS.items() if k in points and t.watch}


def prompts(points):
    if not points:
        return ""
    return ("\n[이번 기획의 대조 항목]\n"
            "검토 질문일 뿐이다. 최신 정정은 해당 대상에만 적용하고 보류·금지와 다른 범위는 지킨다. "
            "예시나 비유를 지시로 읽지 않는다. 기준이 바뀌었다면 남는 조건과 취소된 조건을 구분한다. "
            "대상이나 근거가 불명확하면 미확인으로 남긴다.\n"
            + "\n".join(f"{key} · {x['title']} · {x['test']}" for key, x in points.items()) + "\n")


def reviewer(points, schema):
    if not points:
        return "", schema
    instructions = (prompts(points) +
                    "evidence는 항목마다 state와 basis를 쓴다. state는 계획에 반영했으면 match, "
                    "구체적 모순은 revise, 해당 없거나 보류한 일은 defer, 근거 부족은 unknown이다. "
                    "basis에는 대상, 지킬 기준과 바뀔 동작·시점·문구 또는 보류 근거를 한 문장으로 적는다. "
                    "영상·소리를 실제 검수했다고 쓰지 않는다. 구체적 모순이 있으면 전체 판정도 revise다.\n")
    return instructions, dict(schema, evidence={key: {"state": "", "basis": ""} for key in points})


def assess(points, answer):
    """Omitted or malformed evidence is unknown. Never upgrade a verdict or grant approval."""
    raw = answer.get("evidence") if isinstance(answer, dict) else None
    rows = {}
    for key in points:
        item = raw.get(key) if isinstance(raw, dict) else None
        state, basis = "unknown", ""
        if isinstance(item, dict):
            code, note = item.get("state"), item.get("basis")
            if isinstance(code, str) and code in STATES:
                if isinstance(note, str) and note.strip():
                    state, basis = code, note.strip()
                elif code == "revise":
                    state = code  # Preserve dissent even when its explanation was left blank.
        rows[key] = {"state": state, "basis": basis}
    return rows


def report(result, cell):
    points = result.get("review_points") or {}
    if not points:
        return []
    lines = ["## 이번 수정에서 대조할 것" if result["spec"].get("phase") == "review" else "## 기획과 대조할 것",
             "", "아래는 글로 제시한 기획의 검토 기록이다. 실제 시사와 비용 집행은 별도로 확인한다.", "",
             "| 항목 | 확인 방법 |", "|---|---|"]
    for point in points.values():
        lines.append(f"| {point['title']} | {point['test']} |")
    watches = result.get("screening_points") or {}
    if watches:
        lines += ["", "### 실물에서 확인할 것", "", "아직 시사 전이다. 실제 편집본을 보거나 들은 뒤에만 판단한다.", ""]
        lines += [f"- {p['title']} · {p['test']}" for p in watches.values()]
        lines += ["", "### 기획안의 독립 검토", ""]
    evidence = result.get("review_evidence") or {}
    if evidence:
        lines += ["", "| 항목 | 독립 검토자 | 판단 | 기획에서 찾은 근거 |", "|---|---|---|---|"]
        for key, point in points.items():
            for seat, entries in evidence.items():
                item = entries[key]
                name = cell(result["roles"][seat])
                lines.append(f"| {point['title']} | {name} · {cell(seat)} | {STATES[item['state']]} | "
                             f"{cell(item['basis']) if item['basis'] else '근거 미제출'} |")
    else:
        lines += ["", "아직 독립 검토 근거가 없다."]
    return lines + [""]


# A screening answer describes one actual cut. Plan answers cannot be reused as
# observations: the seat must also have reported playback in the required channel.
WATCH_STATES = dict(STATES, match="시사에서 확인")
CHANNELS = {"viewed": "재생", "heard": "청취", "both": "재생·청취"}


def screening_prompt(points):
    if not points:
        return "", {}
    task = ("\n[이 판에서 확인할 것]\n"
            "최신 지시와 보류를 지킨다. 시사 질문으로 새 작업을 지시하지 않는다. "
            "각 항목에 실제로 확인한 대상과 변화·부작용(basis), 이 판의 관찰 시각(sec, 초)을 쓴다. "
            "근거가 있으면 match, 모순이 있으면 revise, 범위 밖·보류는 사유와 defer, "
            "보거나 듣지 못했거나 비교 자료가 부족하면 unknown이다. 미확인·보류 시각은 null이다. "
            "기획이나 정지 화면으로 동작이나 소리를 추정하지 않는다.\n"
            + "\n".join(f"{key} · {CHANNELS[p['needs']]} · {p['test']}" for key, p in points.items()) + "\n")
    return task, {"evidence": {key: dict(state="", sec=None, basis="") for key in points}}


def observe(points, answer, duration, *, viewed, heard, preview=False):
    """Require a time on this cut and the right channel. Don't lose a dissent without a timestamp."""
    rows = assess(points, answer)
    available = {"viewed": bool(viewed), "heard": bool(heard), "both": bool(viewed and heard)}
    for key, row in rows.items():
        sec = None
        if row["state"] in ("match", "revise"):
            t = answer["evidence"][key].get("sec")
            if (available[points[key]["needs"]] and row["basis"] and type(t) in (int, float)
                    and 0 <= t < duration):
                sec = t
            if row["state"] == "match" and (sec is None or (preview and key == "finish")):
                row["state"] = "unknown"
        row["sec"] = sec
        row["basis"] = " ".join(row["basis"].split())[:300]
    return rows


def screening_holds(review):
    """An objection is not a production request. Scores cannot erase it."""
    points = review.get("screening_points") or {}
    return [f"시사 항목 수정 · {seat} · {points[key]['title']} · {item['basis'] or '근거 미제출'}"
            for seat, rows in (review.get("screening_evidence") or {}).items()
            for key, item in rows.items() if key in points and item["state"] == "revise"]


def screening_report(review, cell, label):
    points = review.get("screening_points") or {}
    if not points:
        return []
    lines = ["", f"### {label} · {cell(review['video'])}", "",
             "재생·청취는 각 검토자가 기록한 내용이다. 시각이 없는 수정 의견도 보완 목록에 남긴다.", "",
             "| 항목 | 검토자 | 판단 | 이 판의 시각 | 관찰 근거 |", "|---|---|---|---|---|"]
    if review.get("source") and review["source"] != review["video"]:
        lines[2] = f"미리보기 {cell(review['source'])} 기준이다. " + lines[2]
    records = review.get("screening_evidence") or {}
    for key, point in points.items():
        if not records:
            lines.append(f"| {point['title']} | 없음 | 미확인 | — | 근거 미제출 |")
        for seat, rows in records.items():
            row = rows[key]
            when = f"{row['sec']:g}초" if row["sec"] is not None else "—"
            lines.append(f"| {point['title']} | {cell(seat)} | {WATCH_STATES[row['state']]} | {when} | "
                         f"{cell(row['basis']) or '근거 미제출'} |")
    return lines + [""]
