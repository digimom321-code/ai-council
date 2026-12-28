# -*- coding: utf-8 -*-
"""council_mcp.py — AI 합의부 MCP 서버(회차 5B-1 · 5C · 표준 라이브러리만 · 단일 파일 · stdio JSON-RPC).

앱(multi_ai_app.py)의 HTTP 창구 위에 얹은 얇은 입구다 — 독자 큐·엔진 호출이 없다.
  · 단독 모드(기본 · 앱이 있는 기기): 앱 포트가 비어 있으면 창 없이 앱을 띄운다(council.py 의 ensure_app) —
    일이 없으면 idle_exit_min 분 뒤 앱이 스스로 꺼진다.
  · 원격 모드: settings.json 의 mode=remote · server=<서버 주소>(또는 환경 변수 MULTIAI_BASE) — 질의는 서버에서 돌고
    기록도 서버 지난 기록에 남는다(via = MCP · caller.host = 부른 기기). 이 파일 하나만 있으면 된다(git clone·설치 0).
    원격 모드에서는 앱을 띄우지 않는다.

도구 4개
  council_ask     — 질의를 보내고 곧바로 run_id · run_dir · 좌석별 지정값 · Perplexity 자동 추가 여부를 돌려준다(기다리지 않는다)
  council_status  — 단계(답/검증/종합) · 좌석별 진행·실패 사유 · ★끝난 좌석의 답(앞 4,000자 + 전문 경로 — 회차 5C)
  council_result  — 좌석별 답 본문 · 지정/주/보조 모델·일치 · 종합보고서 · 이견 목록(★이견마다 현재 상태) · verdict 5값
  council_resolve — ★회차 5C: 합의부 답을 듣고 결정했으면 이견을 채택·기각·보류로 적는다(측정의 바탕)

회차 5S — council_rollback(Engineers 가 원 대상에 반영한 것 되돌리기·반영 기록 보기) · council_ask 칸 expert·synth_engine·design_out ·
  서버에 닿지 않을 때 대체 길 안내 1줄(UNREACHABLE_RULE · settings.json 의 unreachable_note 로 바꿈). 환경 변수 MULTIAI_R5S=off 면 5S 이전 그대로.

등록(사용자 범위): claude mcp add --scope user council -- <python> -X utf8 <이 파일>
   원격 모드 기기: claude mcp add --scope user -e MULTIAI_BASE=https://<서버 주소>:<포트> council -- <python> -X utf8 <이 파일>
   (또는 settings.json 에 mode=remote · server=<주소>)
쓰는 법: README.md 「MCP」 절
"""
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _settings():
    """settings.json(앱 폴더 → ~/.multiai) — 이 파일만 따로 옮겨 써도 돌게 표준 라이브러리로 직접 읽는다."""
    cands = [os.environ.get("MULTIAI_SETTINGS") or "", os.path.join(ROOT, "settings.json"),
             os.path.join(HERE, "settings.json"), os.path.join(os.path.expanduser("~"), ".multiai", "settings.json")]
    for p in cands:
        if p and os.path.isfile(os.path.expanduser(p)):
            try:
                with open(os.path.expanduser(p), encoding="utf-8-sig") as fh:
                    d = json.load(fh)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
    return {}


_S = _settings()
BASE = (os.environ.get("MULTIAI_BASE")
        or (str(_S.get("server") or "") if str(_S.get("mode") or "").lower() == "remote" else "")
        or f"http://{os.environ.get('MULTIAI_HOST', '127.0.0.1')}:{os.environ.get('MULTIAI_PORT') or _S.get('port') or 8787}"
        ).rstrip("/")
LOCAL = urllib.parse.urlparse(BASE).hostname in ("127.0.0.1", "localhost", "::1")
HOSTNAME = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "").upper()
ALL_ENGINES = ["claude", "codex", "gemini", "pplx"]

PROTOCOL_DEFAULT = "2025-06-18"
SERVER_INFO = {"name": "council", "title": "AI 합의부", "version": "1.2.0"}
NOTE = "좌석 답은 단서다 — 확정은 부른 창이 원출처로 대조한다."
RESOLVE_RULE = ("합의부 답을 듣고 결정했으면 council_resolve 로 채택·기각을 적는다 — 적지 않으면 어떤 좌석·모드가 쓸모 있었는지 "
                "잴 수 없다.")
STATUS_RULE = "긴 M2 는 council_status 로 좌석 답부터 읽고 다른 일을 하다 council_result 로 종합을 받는다."
WHERE_RULE = ("어느 기기에서 불러도 질의는 서버에서 돈다 · 기록은 서버 지난 기록에 남는다(via = MCP · 부른 기기 이름 = caller.host).")
_OFF_WORDS = ("off", "0", "false", "no", "끔")
R5S = str(os.environ.get("MULTIAI_R5S") or "").strip().lower() not in _OFF_WORDS       # 회차 5S 큰 스위치(환경 변수 · 끄면 이 파일도 5S 이전 그대로)
# 회차 5S(12-20 ②) — 서버에 닿지 않을 때의 대체 길 1줄. 기기마다 다르게 정하려면 settings.json 의 unreachable_note(글)로 바꾼다.
UNREACHABLE_RULE = (str(_S.get("unreachable_note") or "").strip()
                    or "서버에 닿지 않으면: ① 1~2분 뒤 한 번 더 부른다 ② 그래도 안 닿으면 이 기기에 합의부 앱을 따로 띄우지 않는다"
                       "(본체는 서버 한 곳 — 기록이 두 곳으로 갈린다) ③ 급하지 않으면 기다리고, 급하면 사람에게 「합의부 서버 안 닿음」을 알린 뒤 "
                       "합의부 없이 스스로 판단한 것을 「합의부 미경유」로 적어 둔다.")
SEAT_CAP = 20000            # council_result 좌석 답 본문 상한(자) — 넘으면 run_dir 파일 경로를 적는다
FINAL_CAP = 30000

_SEATCFG_SCHEMA = {
    "type": "object",
    "description": "좌석별 모델·노력 — 준 좌석·준 칸만 바꾸고 나머지는 config.json 기본. "
                   "예: {\"claude\": {\"model\": \"claude-fable-5-2\", \"effort\": \"high\"}, "
                   "\"codex\": {\"effort\": \"high\", \"deep\": true}, \"pplx\": {\"effort\": \"high\"}}",
    "additionalProperties": {"type": "object"},
}
_CALLER_SCHEMA = {"type": "object", "description": "부른 곳 {track, round, window} — 지난 기록에 남는다(기기 이름은 자동)",
                  "properties": {"track": {"type": "string"}, "round": {"type": "string"}, "window": {"type": "string"}}}
# 회차 5L — 종류 고르기 표(이 파일만 다른 기기로 옮겨도 보이게 글로 둔다 · 정본 = 앱 kinds.yaml · council_kinds 도구가 서버 값을 준다)
KINDS = ("research", "decision", "engineers", "design", "legal")
KIND_GUIDE = ("[종류 고르기 — 질의마다 kind 를 스스로 골라 적고 kind_reason 에 고른 까닭 1줄] "
              "research(합의부 Research) = 사실·출처·판례·조문·서지를 찾거나 확인 · 혼자 찾다 막혔을 때 — 좌석마다 출처 + 「못 찾음」 구획 → "
              "(features.relay=true 일 때만 막힘 릴레이 — 다른 좌석이 다른 길로 찾음 · 기본 끔) → 기계 검증 → 결론·근거·미확인 / "
              "decision(합의부 Decision) = 되돌리기 어렵거나 여러 창·과제에 걸친 선택 — 먼저 council_kinds(decide={…}) 호출 판단표로 "
              "「부르지 않음·선례 따름·빠른 2좌석·정식 소집」을 정하고, 부르면 결정문(선택지 표·권고·반대 의견·사람 결정 필요·되돌리는 법 · 다수결 금지) → "
              "받아들이면 council_resolve accept=받아들임(원장 1줄) / "
              "engineers(합의부 Engineers · 회차 5M) = 코드 고치기·짓기·테스트 통과·수치 계산 — 좌석마다 Drive 밖 격리 사본에서 구현 → "
              "기계 검증(verify_cmd · 시간 상한 · 인증값 없는 환경) → 다른 회사 좌석의 익명 코드 리뷰 → 최적안 패치(run 폴더 work/adopted.diff · "
              + ("★회차 5S: 검증을 통과한 최적안은 원 대상(target)에 반영한다 — 반영 전 원본 보관 · 반영 뒤 원 대상에서 검증을 한 번 더 · 실패하면 스스로 되돌림 · "
                 "사람이 되돌리려면 council_rollback(run_id). 반영하지 않으려면 features.apply=false · 첨부 묶음(bundle_paths)은 패치만 돌려주므로 부른 쪽이 반영 · "
                 "리뷰에는 소스 diff 전부(바이너리는 이름만) · 결함 수와 리뷰 지명이 갈리면 머리에 「채택 갈림」"
                 if R5S else "원 저장소 쓰기 0 — 반영은 부른 쪽")
              + "). 대상 = target(서버 경로) 또는 ★다른 기기에서는 bundle_paths(이 기기 파일·폴더를 묶어 보냄) / "
              "design(합의부 Design · 회차 5M) = 아이콘·카드뉴스·화면 한 장 시안 공모 — 좌석당 1~3점 출품 → 익명 전시 → 같은 크기 캡처 → "
              "심사(그림 보는 다른 회사 좌석 · 5항 + 실격) → 결선 → 최우수·차점 · 갤러리 /gallery/<run_id> · 무인이면 assumed(가정한 것) · "
              "★회차 5Q: design_form=video(짧은 홍보·카드뉴스 영상 — 음성·자막 · 최우수는 브랜딩 video/_draft 에 초안 사본) · pptx(발표 양식) · "
              "engineers pack=media|3d|sim(실제 렌더·실행 → 산출물 기계 점검 → 대표 프레임 → 그림 리뷰) / "
              "legal(합의부 Legal · 회차 5N) = 소송·분쟁 사안 모의재판 — 좌석 4개가 양쪽 대리인과 재판부 3인(서로 다른 회사)을 돌아가며 맡아 "
              "쟁점 정리 → 서면 공방 2회 → 증명책임·석명 → 검증대장(법제처 DRF 기계 대조 · 통과 못 한 근거는 판결 이유에서 지움) → 판결(다수결 아님 · "
              "갈리면 다수·소수 그대로) → 항소심 → 반복 분포 · 약점 · 대응전략(★분포는 실제 승소 가능성이 아님). 칸 = legal{form civil|criminal|admin · "
              "side 원고|피고|검사|변호인|양쪽 · repeats 1~5 · instance first|appeal · legal_mode trial|review(서면 검토 = M3·M7·M9 그대로)}. "
              + ("★회차 5S: 가명화는 기본 끔(켜려면 legal.pseudo=true — 켜면 좌석에는 가명본만 · 복원표는 서버) / "
                 if R5S else "★실제 사건은 가명화 켬 그대로(기본 — 외부 좌석에는 가명본만 · 복원표는 서버 로컬) / ")
              + (" ★회차 5S 전문가 팩: 종류마다 질문 낱말·종류 칸으로 분야 기준(예 research = 국내 법령·판례 / 국제 규범 / 학술 문헌 / 통계 / 기술 문서 / 시사 · "
                 "legal = 민사·형사·행정 × 단계 + 해상·항공·국제사법·국제법·스포츠 분야 점검 · engineers = 기술 묶음별 구현·리뷰 기준 · design = 꼴별 채점 기준)이 "
                 "좌석 지시문에 붙는다 — 직접 고르려면 expert 칸(예 \"law_kr+maritime\") · 붙은 팩은 결과 머리 판정 줄 「(팩 …)」 · 끄려면 features.expert=false · "
                 "design 은 svg·html 출품을 기계 점검(viewBox·가장 작은 글자·바깥 자원·잴 수 있을 때의 글자·바탕 명암비)해 심사 좌석에 넘기고 최우수작을 자동 채택(run 폴더 work/adopted/ · "
                 "design_out 을 주면 그 폴더에도 사본) · 종합·검증대장을 다른 엔진에 맡기려면 synth_engine(claude·codex·gemini) / "
                 if R5S else "") +
              "kind 없이 mode 만 주면 직접 설정(지금 동작 그대로). 깊이(level): review 빠름 · deep 심화(기본) · intensive 심층. "
              "council_kinds 로 지금 쓸 수 있는지·종류별 최근 소요를 본다.")
NO_KIND_LINE = "ⓘ kind 미지정 — council_kinds 를 보고 고를 것(research 찾기 · decision 결정 · 직접 설정은 mode 만)"
TOOLS = [
    {
        "name": "council_ask",
        "title": "합의부에 묻기",
        "description": ("AI 합의부(Claude·ChatGPT·Gemini·Perplexity 4좌석)에 질의·검수를 보낸다. 기다리지 않고 run_id 를 곧바로 "
                        "돌려준다 — 긴 질의는 보내 놓고 다른 일을 하다가 council_status → council_result. "
                        "Perplexity 좌석은 빼도 서버가 넣는다(사용자 결정). 모드: M1 빠른 질의 · M2 종합 보고(검증대장·보고서) · "
                        "M3 교차 검수(files/folder 필수 · 작성 회사 제외 2좌석+Perplexity) · M4 근거 사냥 · M5 공백 반증 · M6 역어 합의 · "
                        "M7 자문 · M8 심사자 모의 · M9 사실 검수(files/folder 필수). 합의부는 읽고 답하기만 한다(엔진은 읽기 전용). "
                        "수준(level): 빠른 판단 = review(검토) · 보통 = deep(심화 검토 · 기본) · 중요·어려운 결정 = intensive(심층 검토 · 다회 토의). "
                        "(회차 5J) 첨부는 원문 전체가 좌석에 간다(Claude·ChatGPT·Gemini = 전문 파일 · Perplexity = 입력 상한 안에서 나눠 줄임 — "
                        "다 못 닿은 좌석이 있으면 응답 head 「⚠ 첨부 부분 전달」) · MCP 로 부른 질의는 품질 우선 기본값(심화 이상 · 반박 「뒤」 · "
                        "종합 노력 xhigh · 좌석 노력 high 이상 — 준 값이 이긴다). "
                        "(회차 5I) 큰 첨부는 Claude 가 마지막 줄까지 차례로 읽고(실제 읽은 줄을 기계로 잼) · 일부만 받은 Perplexity 는 출처·사실 찾기 몫 · "
                        "심층은 좌석 답을 결정별로 줄여 넘긴다(뒤쪽 결정 누락 방지). "
                        + KIND_GUIDE + " " + NOTE + " " + RESOLVE_RULE),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "질문(M3·M9 는 검수 기준 — 비워도 됨)"},
                "mode": {"type": "string", "enum": [f"M{i}" for i in range(1, 10)], "default": "M1"},
                "kind": {"type": "string", "enum": list(KINDS),
                         "description": "(회차 5L·5M) 종류 — research 찾기 · decision 결정 · engineers 고치기·짓기(패치) · design 시안 공모 · legal 준비 중. 주면 종류 기본값(모드·수준·좌석·기능)이 "
                                        "붙고 준 칸이 이긴다 · 비우면 mode 그대로(직접 설정)"},
                "kind_reason": {"type": "string", "description": "(회차 5L) 이 kind 를 고른 까닭 1줄 — 지난 기록·meta 에 남는다"},
                "files": {"type": "array", "items": {"type": "string"},
                          "description": "입력 파일 절대경로(읽기만 · 서버 기준 경로 — 원격 모드에서는 서버에서 보이는 경로)"},
                "folder": {"type": "string", "description": "입력 폴더(M3·M9)"},
                "engines": {"type": "array", "items": {"type": "string", "enum": ALL_ENGINES},
                            "description": "좌석(비우면 M1·M2 = 4좌석 · M3·M9 = 규약). pplx 는 빼도 서버가 넣는다"},
                "seat_cfg": _SEATCFG_SCHEMA,
                "author_company": {"type": "string", "description": "검수 대상 작성 회사(anthropic·openai·google·perplexity)"},
                "caller": _CALLER_SCHEMA,
                "exclude_reason": {"type": "object", "additionalProperties": {"type": "string"},
                                   "description": "뺀 좌석의 이유 {좌석: 글} — 없으면 결과 머리에 「<좌석> 제외 — 이유 없음」"},
                "timeout": {"type": "integer", "default": 1800, "description": "좌석 제한시간(초)"},
                "level": {"type": "string", "enum": ["review", "deep", "intensive"],
                          "description": "(회차 5F) 검토 수준 — 빠른 판단 = review(검토: 좌석 답 → 기계 검증 → 간결 종합 · 검증대장·반박 없음) · "
                                         "보통 = deep(심화 검토: 지금 기본 — 반박 1바퀴·검증대장·근거 대조표) · "
                                         "중요·어려운 결정 = intensive(심층 검토: 쟁점 → 검증대장 → 다회 토의(수렴 검사·반대 논증) → 재판부식 종합). "
                                         "비우면 deep. M2·M3·M4~M8 에만(M1·M9 = 수준 없음)"},
                "limits": {"type": "object", "description": "{seat_calls, items}"},
                "target": {"type": "string", "description": "(회차 5M · engineers) 대상 — 서버 기준 경로(폴더·파일). 서버에 없으면 bundle_paths"},
                "bundle_paths": {"type": "array", "items": {"type": "string"},
                                 "description": "(회차 5M · engineers) 이 기기(부르는 쪽)의 파일·폴더 경로 — MCP 가 zip 으로 묶어 서버 격리 자리로 보낸다"
                                                "(.git·node_modules·__pycache__·.env·*.bak·키 파일은 빼고 · 상한 40MB). 다른 기기에서 부를 때 쓴다"},
                "verify_cmd": {"type": "string", "description": "(회차 5M · engineers) 검증 명령 — 대상 뿌리에서 돈다(예 \"python -m pytest -q\"). 비우면 분야 팩 기본"},
                "pack": {"type": "string", "enum": ["coding", "analysis", "media", "3d", "sim"],
                         "description": "(회차 5M·5Q · engineers) 분야 팩 — coding 테스트·빌드 · analysis 기대값·허용 오차 · media ffmpeg·Remotion 영상 · "
                                        "3d Blender 헤드리스 렌더(media·3d = 렌더 → 길이·해상도·오디오·빈 프레임 점검 → 대표 프레임 6장 → 그림 리뷰) · sim 시뮬레이션 수치 대조"},
                "media_spec": {"type": "object", "description": "(회차 5Q · media·3d) 산출 기준 {sec, tol, width, height, audio} — 기계 점검이 이 값으로 잰다"},
                "need_vram_gb": {"type": "number", "description": "(회차 5Q · engineers 도구형) 필요한 GPU 메모리(GB) — 이 기기보다 크면 대형 메모리 기기(ATOM) 작업자 · 법학AI학습이 쓰는 중이면 기다리거나 낮춤"},
                "verify_expect": {"type": "array", "items": {"type": "object"},
                                  "description": "(회차 5M · analysis) [{name, value, tol}] — 검증 명령 출력의 「name = 값」을 대조"},
                "design_task": {"type": "string", "enum": ["auto", "general", "blog", "vlog", "promo", "post"],
                                "description": "도구 추천 기준만 설정. 먼저 council_kinds(design_tools={...})로 확인 가능."},
                "design_form": {"type": "string", "enum": ["svg", "html", "video", "pptx", "image"],
                                "description": "(회차 5M·5Q · design) 산출 꼴 — 비우면 브리프 낱말로 · video = 장면 HTML + 대본 → 음성·자막·ffmpeg 합성 영상 · pptx = python-pptx 발표 양식 · image = 생성 이미지(팀 제작)"},
                "design_mode": {"type": "string", "enum": ["prepro", "keyart", "team", "contest"],
                                "description": "(design · image·video) prepro = 영상 기획만, 텍스트 회의에서 종료. keyart = 별도 원화 요청(공개 가능한 묘사만, agy 구독 1장, Claude와 Codex 검수, 채택·후속 생성 없음). team = 팀 제작: 좌석들이 기획 회의 → 감독 통합 → 컷 분담 → 생성(로컬 모델·Codex 그림 도구) → 교차 검수·고침 → 합성으로 "
                                               "하나를 함께 만든다 · contest = 공모(좌석마다 따로). 비우면 image = team, video = contest"},
                "studio": {"type": "object", "description": "(design) 기획만 {aspect, total 완성 길이 초, phase, authors, topic} · 원화 {aspect} · 팀 제작 {aspect 1:1|9:16|16:9 · shots 컷 수 1~6 · sec 컷당 초 2~5} — 비우면 브리프 낱말과 기본값",
                           "properties": {"aspect": {"type": "string", "enum": ["1:1", "9:16", "16:9"]}, "total": {"type": "number", "minimum": 1, "maximum": 180},
                                          "topic": {"type": "string", "maxLength": 120, "description": "공개 조사어. 지정하면 이 주제로만 Perplexity 추가 조사"},
                                          "phase": {"type": "string", "enum": ["pitch", "review"], "description": "초안 회의 또는 수정안 재심"},
                                          "authors": {"type": "string", "description": "재심에서 제외할 작성 좌석 이름을 +로 구분"},
                                          "shots": {"type": "integer"}, "sec": {"type": "integer"}}},
                "entries": {"type": "integer", "description": "(회차 5M · design) 좌석당 출품 수 1~3(기본 2)"},
                "assumed": {"type": "array", "items": {"type": "string"},
                            "description": "(회차 5M · design) 브리프 되물음 대신 가정한 것 목록(무인·MCP) — 결과 「미확인·위험」에 적힌다"},
                "legal": {"type": "object", "description": "(회차 5N · legal) 모의재판·서면 검토 칸 — 비우면 민사·양쪽·반복 3·항소심·모의재판·가명화 켬",
                          "properties": {
                              "form": {"type": "string", "enum": ["civil", "criminal", "admin"], "description": "편성 꼴 — 민사(원고 vs 피고) · 형사(검사 vs 변호인) · 행정"},
                              "side": {"type": "string", "description": "부른 쪽 편 — 원고·피고·검사·변호인·양쪽(기본) — 결론의 대응전략 기준"},
                              "repeats": {"type": "integer", "description": "반복 수 1~5(역할·좌석 회전)"},
                              "instance": {"type": "string", "enum": ["first", "appeal"], "description": "심급 — first 1심만 · appeal 진 쪽 항소 → 항소심"},
                              "legal_mode": {"type": "string", "enum": ["trial", "review"], "description": "trial 모의재판 · review 서면 검토(M3·M7·M9 그대로 · files 있으면 M3)"},
                              "review_as": {"type": "string", "enum": ["M3", "M7", "M9"], "description": "서면 검토에서 쓸 모드(비우면 files 있으면 M3 · 없으면 M7)"},
                              "pseudo": {"type": "boolean", "description": "가명화(기본 켬) — 끄려면 false + pseudo_off_reason(지어낸 사안일 때만)"},
                              "pseudo_off_reason": {"type": "string"},
                              "pz_terms": {"type": "array", "items": {"type": "string"}, "description": "꼭 가릴 낱말(회사 내부 이름 등) — 언제나 가림"},
                              "panel": {"type": "string", "enum": ["rotate", "allow"], "description": "rotate 겹친 재판관 양쪽 번갈아(기본) · allow 고정"}}},
                "features": {"type": "object", "additionalProperties": {"type": ["boolean", "string"]},
                             "description": "(회차 5D) 이번 질의만 기능 켬·끔 {rebut, evidence, guide, attach_cache, late_cap: 참/거짓} — 비우면 규약 기본값 · "
                                            "(회차 5E) 값 칸 rebut_start(\"parallel\" 검증대장과 나란히 · \"after_verify\" 검증대장 끝난 뒤) · "
                                            "report_effort(종합 단계 노력 \"high\"·\"xhigh\" 등)"
                                            + (" · (회차 5S) {expert 전문가 팩 · apply 원 대상 반영 · review_full 리뷰에 소스 전부 · design_lint 코드 기계 점검 · "
                                               "adopt 최우수 자동 채택 · source_tiers 출처 등급 줄 · claude_exec Claude 좌석 명령 실행 · auto_verify 기술 묶음 기본 검증: 참/거짓}"
                                               if R5S else "")},
                **({"expert": {"type": "string",
                               "description": "(회차 5S) 전문가 팩 직접 고르기 — research: law_kr·law_intl·scholarly·stats·tech·news · decision: legal·writing·tech·buy·ops · "
                                              "engineers: coding·analysis·sim·media·3d · design: svg·html·video·pptx · legal: civil·criminal·admin · "
                                              "법률 분야를 얹으려면 「+」로(maritime 해상 · aviation 항공 · pil 국제사법 · intl 국제법 · sports 스포츠 — 예 \"law_kr+maritime\"). "
                                              "비우면 질문 낱말·종류 칸으로 서버가 고른다"},
                    "synth_engine": {"type": "string", "enum": ["claude", "codex", "gemini"],
                                     "description": "(회차 5S) 종합·검증대장·사회자(좌석 밖 호출)를 맡을 엔진 — 비우면 규약(r5s.synth.engine) → claude. "
                                                    "Claude 가 한도에 걸리면 다른 계정 → 다른 엔진 차례로 스스로 넘어가고 머리에 1줄"},
                    "design_out": {"type": "string",
                                   "description": "(회차 5S · design) 최우수작 채택본을 더 둘 폴더(서버 기준 경로 · 이미 있는 파일은 덮지 않음) — 비우면 run 폴더 work/adopted/ 만"}}
                   if R5S else {}),
            },
            "required": [],
        },
    },
    {
        "name": "council_status",
        "title": "합의부 진행 상태",
        "description": ("run_id 의 진행 — 단계(답/검증/종합) · 좌석별 진행·실패 사유 · 끝났는지 · 끝난 좌석의 답(앞 4,000자 + 전문 경로). "
                        + STATUS_RULE),
        "inputSchema": {"type": "object", "properties": {"run_id": {"type": "string"}}, "required": ["run_id"]},
    },
    {
        "name": "council_result",
        "title": "합의부 결과",
        "description": ("run_id 의 결과 — 좌석별 답 본문 · 지정/주/보조 모델·일치(지정≠실제 = WARN) · 종합보고서 · 이견 목록(이견마다 "
                        "현재 상태 제기·채택·기각·보류) · verdict 5값(PASS·FAIL·WARN·PENDING·SKIP) · 좌석 전환·Perplexity 부분 입력 표시 · "
                        "(회차 5D·5E) 종합보고서 끝 「주장별 근거 대조표」 · 결론 머리 「⚠ 기계 확인 실패 m건」(먼저)·「ⓘ 기계 확인 안 됨 n건」"
                        "(unverified = {failed, not_checked} · unverified_n = 둘의 합) · 근거 칸 URL 은 열리는지만 확인(열림 ≠ 주장 확인) · "
                        "「⏱ <좌석> 늦어 제외」(late) · 교차 반박 1바퀴 요약(rebut) · (회차 5F) level(검토·심화·심층) · 심층이면 rounds(토의 바퀴)·"
                        "converged(수렴)·debate(쟁점·남은 쟁점·상한) · 결론 머리 「⚠ 첨부와 어긋남 n건」(attach_mismatch_n) · "
                        "(회차 5G) 결론 머리 맨 앞 「⚠ 미확인 값 단정 n건」(unconfirmed_n — 대조가 막히거나 확인되지 않은 값을 확정 꼴로 쓴 문장) · "
                        "심층 converge(쟁점별 합의·갈림 확정·남음) · M3 심화는 「## 검수 종합」 절(m3_synth) · "
                        "(회차 5H) 심층 targeted(바퀴별 부른 좌석·쉰 좌석) · capped(바퀴 상한 전 닫은 쟁점) · synth_effort(종합 노력) · "
                        "M3 m3_reason(판정 표 낱말 맞춤·「논리만」 받아들임 이유 없음 수) · "
                        "(회차 5J) head 맨 앞 「⚠ 첨부 부분 전달 n건 — <좌석>: <파일> M/N자」 · attach(첨부마다 orig_chars·좌석별 mode·sent_chars) · "
                        "quality_first(품질 우선 기본값 — 붙은 값·호출자가 준 값). "
                        "(회차 5I) head 에 「⚠ 심층 입력 좌석 답 잘림 — 결정 n」·「⚠ Claude 좌석 일부 읽음 — 읽은 줄 M/N(p%)」 · answer_fit · claude_read · pplx_role. "
                        "(회차 5K) 글은 결과 머리(판정 1줄 · 결론 3~5줄 · 좌석 합의도 · 지금 정해야 할 것 · 경고)로 시작 · summary(그 머리 마크다운) · "
                        "decide_now(사람이 정할 이견 — 선택지·좌석별 입장) · result_head(구조) · dispute_counts(좌석 간 이견만 — 검증 행은 따로) · "
                        "export(.md·.txt·읽기 화면 주소) · late_answers(늦게 온 PASS 답 좌석 — council_resynth 로 반영) · work_files(run 폴더 work/ 상대 경로). "
                        + NOTE),
        "inputSchema": {"type": "object", "properties": {"run_id": {"type": "string"},
                                                         "full": {"type": "boolean", "default": False,
                                                                  "description": "true 면 좌석 답·보고서를 상한 없이"}},
                        "required": ["run_id"]},
    },
    {
        "name": "council_resolve",
        "title": "합의부 이견 판정 적기",
        "description": ("합의부 답을 듣고 결정했으면 이견을 채택·기각·보류로 적는다(원본 issues.jsonl 은 고치지 않고 판정 줄을 덧붙인다 · "
                        "같은 이견은 뒤 줄이 현재 상태). " + RESOLVE_RULE + " 이견 번호는 council_result 의 issues[].n(1부터)."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
                "issues": {"description": "이견 번호 목록(예 [1, 3]) · 이견 id 목록 · 또는 \"전부\"",
                           "anyOf": [{"type": "array", "items": {"type": ["integer", "string"]}}, {"type": "string"}]},
                "status": {"type": "string", "enum": ["채택", "기각", "보류"]},
                "why": {"type": "string", "description": "이유(120자 이내)"},
                "caller": _CALLER_SCHEMA,
                "accept": {"type": "string", "enum": ["받아들임", "다르게 정함", "보류"],
                           "description": "(회차 5L) Decision 결정문을 받아들였는지 — 받아들임일 때만 원장(_state/ledger)에 결정 1줄(--window = caller.window). "
                                          "결정문만 받아들일 때는 issues=[] · status=채택"},
            },
            "required": ["run_id", "issues", "status", "why"],
        },
    },
    {
        "name": "council_resynth",
        "title": "늦은 답 반영해 다시 종합",
        "description": ("회차 5K — 늦어 제외된 좌석의 답이 나중에 PASS 로 왔으면(council_result.late_answers) 그 답을 넣어 종합만 다시 한다 · "
                        "좌석 호출 0 · 새 run_id(원 run 은 그대로) · 결과 머리 경고 줄 「↻ 재종합 — 원 run · 늦은 답 반영: <좌석>」."),
        "inputSchema": {"type": "object", "properties": {"run_id": {"type": "string"}, "caller": _CALLER_SCHEMA},
                        "required": ["run_id"]},
    },
    {
        "name": "council_kinds",
        "title": "합의부 종류 보기·호출 판단·Design 도구 확인",
        "description": ("회차 5L — 읽기 전용(좌석 호출 0 · 언어모델 0). 종류 목록(쓸 수 있는지 · 이런 때·쓰지 않는 때 · 종류별 최근 소요 통계 · 깊이 선택지) · "
                        "question 을 주면 낱말 규칙 후보 1~2개(참고용 — 고르는 것은 부르는 에이전트) · decide 를 주면 호출 판단표 "
                        "(되돌림 reversible 예/아니오/비용 큼 · 범위 scope 파일 1/과제/여러 창/사람 · 중요도 stakes 낮음/보통/높음 · 노력 effort) → "
                        "「부르지 않음 — 스스로 정하고 원장 1줄」·「선례 따름 — <id>」·「빠른 2좌석」·「정식 소집(심화·심층)」 + 사유. " + KIND_GUIDE),
        "inputSchema": {"type": "object", "properties": {
            "design_tools": {"type": "object", "additionalProperties": False,
                             "description": "Design 도입 점검 전용. 설명·자료를 보내지 않고 실행 서버의 필수 도구와 후보를 확인한다.",
                             "properties": {
                                 "design_task": {"enum": ["auto", "general", "blog", "vlog", "promo", "post"], "type": "string"},
                                 "design_form": {"enum": ["svg", "html", "image", "video", "pptx"], "type": "string"},
                                 "design_mode": {"enum": ["prepro", "keyart", "team", "contest"], "type": "string"}}},
            "question": {"type": "string", "description": "고를 질문(주면 suggest 후보)"},
            "decide": {"type": "object", "description": "호출 판단표 입력 {reversible, scope, stakes, effort, question, track}"}},
            "required": []},
    },
]


# ------------------------------------------------------------------ HTTP(표준 라이브러리)
def _http(method, path, body=None, timeout=30, raw=False):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read().decode("utf-8", "replace")
            return r.status, (b if raw else json.loads(b or "{}"))
    except urllib.error.HTTPError as e:
        b = e.read().decode("utf-8", "replace")
        try:
            return e.code, (b if raw else json.loads(b or "{}"))
        except ValueError:
            return e.code, {"error": f"HTTP {e.code}"}


def _alive():
    try:
        st, d = _http("GET", "/api/ping", timeout=5)
        return st == 200 and d.get("app") == "multiai"
    except Exception:
        return False


class Unreachable(RuntimeError):
    """합의부 서버에 닿지 않음(원격 모드) — 도구 실패 글에 대체 길 1줄(UNREACHABLE_RULE)을 붙인다."""


def _ensure():
    if _alive():
        return
    if not LOCAL:
        raise (Unreachable if R5S else RuntimeError)(f"합의부 서버({BASE})에 닿지 않음 — 확인 3단계: ① 사설망·VPN(예: Tailscale)에서 서버가 보이는가 "
                          "② 브라우저로 <주소>/api/ping 이 {\"app\":\"multiai\"} 인가 ③ 서버에서 앱이 떠 있는가")
    try:
        sys.path.insert(0, ROOT)
        import council as C          # noqa: E402  — 서버(저장소 안)에서만 — 8787 이 비면 대시보드와 같은 명령으로 띄운다
        ok, why = C.ensure_app()
    except ImportError:
        ok, why = False, "앱이 떠 있지 않음(이 사본에는 앱이 없다 — 서버에서 띄운다)"
    if not ok:
        raise RuntimeError(f"합의부 앱({BASE}) — {why}")


def _caller(a):
    c = dict(a.get("caller") or {})
    c.setdefault("host", HOSTNAME)
    return c


# ------------------------------------------------------------------ 도구 본체 (HTTP 위 얇은 입구)
BUNDLE_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache"}
BUNDLE_SKIP_RE = re.compile(r"(?i)^(?:\.env(?:\..*)?|.*\.bak(?:_.*)?|.*\.(?:pem|key|p12|pfx|pyc)|id_rsa.*|.*credential.*|.*secret.*|token.*\.json|auth\.json)$")
BUNDLE_MAX = 40 * 1024 * 1024


def _bundle_zip(paths):
    """회차 5M — 부르는 기기의 파일·폴더 → zip(base64). 폴더는 그 이름을 뿌리로 · 비밀 계열 이름·.git 등은 빼고 · 상한 40MB."""
    import base64
    import io
    import zipfile
    buf = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            p = os.path.abspath(os.path.expanduser(str(p)))
            if os.path.isfile(p):
                if not BUNDLE_SKIP_RE.match(os.path.basename(p)):
                    total += os.path.getsize(p)
                    zf.write(p, os.path.basename(p))
            elif os.path.isdir(p):
                for dp, dns, fns in os.walk(p):
                    dns[:] = [x for x in dns if x not in BUNDLE_SKIP_DIRS]
                    for f in fns:
                        if BUNDLE_SKIP_RE.match(f):
                            continue
                        fp = os.path.join(dp, f)
                        total += os.path.getsize(fp)
                        if total > BUNDLE_MAX:
                            raise ValueError(f"bundle_paths 합계가 상한 {BUNDLE_MAX // 1048576}MB 를 넘음")
                        zf.write(fp, os.path.relpath(fp, p).replace("\\", "/"))
            else:
                raise ValueError(f"bundle_paths 에 없는 경로 — {p}")
            if total > BUNDLE_MAX:
                raise ValueError(f"bundle_paths 합계가 상한 {BUNDLE_MAX // 1048576}MB 를 넘음")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def tool_ask(a):
    _ensure()
    body = {k: a[k] for k in ("question", "files", "folder", "seat_cfg", "author_company",
                              "exclude_reason", "timeout", "limits", "features", "level") if a.get(k) not in (None, "", [], {})}
    for k in ("target", "verify_cmd", "pack", "verify_expect", "design_form", "design_mode", "design_task", "studio", "entries", "assumed", "legal", "media_spec", "need_vram_gb") \
            + (("expert", "synth_engine", "design_out") if R5S else ()):     # 회차 5M · 5N(legal) · 5S(전문가 팩·종합 엔진·채택본 폴더) — 준 칸만
        if a.get(k) not in (None, "", [], {}):
            body[k] = a[k]
    if a.get("bundle_paths"):
        body["bundle"] = {"zip_b64": _bundle_zip(a["bundle_paths"])}
    body["question"] = a.get("question") or ""
    kind = str(a.get("kind") or "").strip()
    if kind:                                            # 회차 5L — 종류: 모드·좌석은 준 것만(나머지는 서버가 종류 기본값으로)
        body["kind"] = kind
        if a.get("kind_reason"):
            body["kind_reason"] = str(a["kind_reason"])[:200]
        if a.get("mode"):
            body["mode"] = str(a["mode"]).upper()
        if a.get("verify"):
            body["verify"] = True
        if a.get("engines"):
            body["engines"] = list(a["engines"])
    else:
        body["mode"] = (a.get("mode") or "M1").upper()
        if body["mode"] == "M2" or a.get("verify"):
            body["verify"] = True
        if a.get("engines"):
            body["engines"] = list(a["engines"])
        elif body["mode"] not in ("M3", "M9"):
            body["engines"] = list(ALL_ENGINES)
    body["via"] = "MCP"
    body["caller"] = _caller(a)
    st, d = _http("POST", "/api/ask", body)
    if st != 200 or not d.get("job"):
        raise RuntimeError(f"/api/ask {st} — {d.get('error') or d}")
    head = [d["attach_partial_line"]] if d.get("attach_partial_line") else []        # 회차 5J — 첨부 부분 전달(먼저)
    if d.get("design_tools"):
        head.append(d["design_tools"]["summary"])
    if not kind:
        head.append(NO_KIND_LINE)                       # 회차 5L — kind 없음 = 종전 동작 + 안내 1줄
    elif d.get("kind_note"):
        head.append(d["kind_note"])
    return dict(head=head, run_id=d["job"], run_dir=d.get("run_dir", ""), mode=d.get("mode"), seats=d.get("seats"),
                level=d.get("level") or "", level_ko=d.get("level_ko") or "",
                seat_cfg=d.get("seat_cfg"), pplx_auto=bool(d.get("pplx_auto")),
                pplx_note=d.get("note") or "", excluded=d.get("excluded") or [], caller=body["caller"], server=BASE,
                attach=d.get("attach") or [], quality_first=d.get("quality_first") or {},           # 회차 5J
                next="council_status(run_id) 로 진행·좌석 답을 보고, 끝나면 council_result(run_id) · 결정했으면 council_resolve",
                note=NOTE, **({} if not kind else dict(kind=d.get("kind") or kind, kind_reason=body.get("kind_reason", ""),
                                                        kind_applied=d.get("kind_applied") or {}, precedents=d.get("precedents") or [])))


STAGE_KO = {"answer": "① 답변", "collect": "① 답변 모음", "verify": "③ 검증대장", "report": "④ 종합보고서",
            "review": "⑤ 재검토", "extract": "뽑기", "rebut": "교차 반박", "done": "끝"}


def tool_status(a):
    rid = str(a.get("run_id") or "").strip()
    if not rid:
        raise ValueError("run_id 가 필요합니다")
    _ensure()
    st, d = _http("GET", f"/api/status/{rid}")
    if st != 200:                                    # 앱을 다시 띄운 뒤 — run 폴더(meta.json)에서
        st2, r = _http("GET", f"/api/result/{rid}")
        if st2 != 200:
            raise RuntimeError(f"없는 run_id({rid}) — {d.get('error') or st}")
        return dict(run_id=rid, done=r.get("state") == "done", phase="끝" if r.get("state") == "done" else "모름",
                    run_dir=r.get("run_dir"), verdict=r.get("verdict"),
                    seats={k: {"status": v.get("status"), "mismatch": v.get("mismatch", "")}
                           for k, v in (r.get("seats") or {}).items()},
                    note="끝난 질의 — 답은 council_result")
    seats = {}
    for k, v in (d.get("results") or {}).items():
        x = {"status": v.get("status"), "sec": v.get("sec")}
        if v.get("status") in ("error", "partial", "stopped"):
            x["why"] = (v.get("output") or "")[:300]
        mc = v.get("model_check") or {}
        if mc.get("line"):
            x["mismatch"] = mc["line"]
        live = (d.get("live") or {}).get(k)
        if live:
            x["partial_chars"] = live.get("partial")
        seats[k] = x
    stages = {"답": "끝" if all(s["status"] != "running" for s in seats.values()) else "진행 중",
              "검증": d.get("verify_status", "idle") if d.get("verify") else "생략",
              "종합": d.get("report_status", "idle") if d.get("verify") else "생략"}
    # 회차 5C(STEP 5) — 끝난 좌석의 답(앞 4,000자 + 전문 경로) — 검증·종합보고서 단계를 기다리지 않는다
    answers = {k: {f: v.get(f) for f in ("status", "chars", "head", "truncated", "path", "sec")}
               for k, v in (d.get("answers") or {}).items()}
    head = [d["attach_partial_line"]] if d.get("attach_partial_line") else []        # 회차 5J — 첨부 부분 전달(먼저)
    return dict(head=head, run_id=rid, done=bool(d.get("done")), phase=STAGE_KO.get(d.get("phase"), d.get("phase")),
                mode=d.get("mode"), stages=stages, seats=seats, answers=answers, run_dir=d.get("run_dir", ""),
                pplx_auto=bool(d.get("pplx_auto")), seat_switch=d.get("seat_switch") or [], error=d.get("error", ""),
                attach_partial=d.get("attach_partial") or [], quality_first=d.get("quality_first") or {},   # 회차 5J
                note=STATUS_RULE)


def _read_run(rid, path, cap):
    """run 폴더 파일 — 서버 HTTP(/api/runfile)로 읽는다(다른 기기는 Drive 동기화를 기다리지 않게). 옛 앱이면 로컬 파일."""
    name = os.path.basename(path or "")
    st, t = _http("GET", f"/api/runfile/{rid}/{urllib.parse.quote(name)}", raw=True, timeout=60) if name else (0, "")
    if st != 200:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                t = fh.read()
        except OSError:
            return None
    if cap and len(t) > cap:
        return t[:cap] + f"\n\n…(앞 {cap:,}자까지 — 전문은 {path} · council_result(full=true))"
    return t


def tool_result(a):
    rid = str(a.get("run_id") or "").strip()
    if not rid:
        raise ValueError("run_id 가 필요합니다")
    _ensure()
    st, r = _http("GET", f"/api/result/{rid}")
    if st != 200:
        raise RuntimeError(f"없는 run_id({rid}) — {r.get('error') or st}")
    full = bool(a.get("full"))
    seats = {}
    for k, v in (r.get("seats") or {}).items():
        x = {f: v.get(f) for f in ("status", "designated", "actual", "aux", "match", "mismatch", "sec", "account",
                                   "switch", "partial_input") if v.get(f) not in (None, "", [], {})}
        if v.get("answer"):
            x["answer"] = _read_run(rid, v["answer"], 0 if full else SEAT_CAP)
        seats[k] = x
    fp = (r.get("paths") or {}).get("final")
    final = _read_run(rid, fp, 0 if full else FINAL_CAP) if fp else None
    issues = r.get("issues")
    if issues is None:                               # 옛 앱(5C 이전) — issues.jsonl 을 읽어 상태 「제기」로
        issues = []
        ip = (r.get("paths") or {}).get("issues")
        txt = _read_run(rid, ip, 0) if ip else None
        for i, ln in enumerate((txt or "").splitlines(), 1):
            try:
                x = json.loads(ln)
            except ValueError:
                continue
            issues.append(dict({f: x.get(f) for f in ("seat", "type", "severity", "verdict", "claim", "target", "evidence")},
                               n=i, id=x.get("id"), status=x.get("status") or "제기"))
    return dict(run_id=rid, state=r.get("state"), mode=r.get("mode"), verdict=r.get("verdict") or "PENDING",
                head=r.get("head") or [], seats=seats, final=final, final_path=fp or "",
                issues=issues[:200], issues_n=r.get("issues_n"), issue_counts=r.get("issue_counts"),
                issue_label=r.get("issue_label", ""), run_dir=r.get("run_dir"),
                pplx_auto=bool(r.get("pplx_auto")), pplx_partial=r.get("pplx_partial", ""),
                seat_switch=r.get("seat_switch") or [], excluded=r.get("excluded") or [], error=r.get("error", ""),
                unverified_n=r.get("unverified_n"), late=r.get("late") or [], rebut=r.get("rebut") or {},   # 회차 5D
                unverified=r.get("unverified"), opts=r.get("opts") or {},                                    # 회차 5E
                level=r.get("level") or "", level_ko=r.get("level_ko") or "", rounds=r.get("rounds"),        # 회차 5F
                converged=r.get("converged"), debate=r.get("debate") or {}, attach_mismatch_n=r.get("attach_mismatch_n"),
                unconfirmed_n=r.get("unconfirmed_n"), converge=r.get("converge") or {}, m3_synth=r.get("m3_synth") or {},   # 회차 5G
                targeted=r.get("targeted") or [], capped=r.get("capped") or [], synth_effort=r.get("synth_effort") or "",   # 회차 5H
                m3_reason=r.get("m3_reason") or {},
                attach=r.get("attach") or [], attach_partial=r.get("attach_partial") or [],                    # 회차 5J
                attach_partial_n=r.get("attach_partial_n") or 0, quality_first=r.get("quality_first") or {},
                summary=r.get("result_head_md") or "", decide_now=r.get("decide_now") or [],                  # 회차 5K(칸 추가만)
                result_head=r.get("result_head") or {}, dispute_counts=r.get("dispute_counts"),
                dispute_label=r.get("dispute_label") or "", export=r.get("export") or {},
                late_answers=r.get("late_answers") or [], resynth=r.get("resynth") or {}, work_files=r.get("work_files") or [],
                **({"r5s": r["r5s"]} if r.get("r5s") else {}),                                                 # 회차 5S — 전문가 팩·반영·채택 갈림·종합 엔진(있을 때만)
                note=NOTE + " " + RESOLVE_RULE)


def tool_resynth(a):
    """회차 5K — 늦게 온 PASS 답을 그 좌석 답으로 바꿔 종합만 다시(좌석 호출 0 · 새 run · 원 run 은 그대로)."""
    rid = str(a.get("run_id") or "").strip()
    if not rid:
        raise ValueError("run_id 가 필요합니다")
    _ensure()
    st, d = _http("POST", f"/api/resynth/{rid}", dict(caller=dict(_caller(a), via="MCP")))
    if st != 200:
        raise RuntimeError(f"/api/resynth {st} — {d.get('error') or d}")
    return dict(d, note="새 run_id 로 council_status·council_result 를 부른다 — 결과 머리 경고 줄에 「재종합 — 원 run · 늦은 답 반영」.")


def tool_resolve(a):
    rid = str(a.get("run_id") or "").strip()
    if not rid:
        raise ValueError("run_id 가 필요합니다")
    _ensure()
    body = dict(run_id=rid, issues=a.get("issues"), status=a.get("status"), why=a.get("why"),
                caller=dict(_caller(a), via="MCP"))
    if a.get("accept"):                                 # 회차 5L — 결정문 받아들임(받아들임만 원장 1줄)
        body["accept"] = a["accept"]
    st, d = _http("POST", "/api/resolve", body)
    if st != 200:
        raise RuntimeError(f"/api/resolve {st} — {d.get('error') or d}")
    return d


def tool_kinds(a):
    """회차 5L — 종류 목록·통계·고르기 후보·호출 판단표(읽기 전용 · 서버가 안 닿으면 이 파일의 표만)."""
    import urllib.parse
    if "design_tools" in a:
        opts = a["design_tools"]
        spec = next(t for t in TOOLS if t["name"] == "council_kinds")
        props = spec["inputSchema"]["properties"]["design_tools"]["properties"]
        if (set(a) != {"design_tools"} or not isinstance(opts, dict)
                or any(k not in props or v not in props[k]["enum"] for k, v in opts.items())):
            raise ValueError("design_tools에는 작업·산출물·방식만 단독으로 입력하세요.")
        _ensure()
        st, d = _http("POST", "/api/design_tools", opts)
        if st != 200:
            raise RuntimeError(f"Design 도구 점검 미확인 (HTTP {st})")
        return d
    q = str(a.get("question") or "").strip()
    try:
        _ensure()
        st, d = _http("GET", "/api/kinds" + ("?suggest=" + urllib.parse.quote(q[:2000]) if q else ""))
        if st != 200:
            raise RuntimeError(f"/api/kinds {st}")
    except Exception as e:
        d = dict(kinds=[dict(kind=k, status="ready") for k in KINDS],                 # 회차 5N — 다섯 종류 모두 됨
                 guide=KIND_GUIDE, note=f"서버 안 닿음({type(e).__name__}) — 이 파일의 표만"
                                        + (" · " + UNREACHABLE_RULE if R5S and not LOCAL else ""))
    if isinstance(a.get("decide"), dict):
        dd = dict(a["decide"])
        dd.setdefault("question", q)
        try:
            st2, d2 = _http("POST", "/api/decide", dd)
            d["decide"] = d2 if st2 == 200 else {"error": f"/api/decide {st2}"}
        except Exception as e:
            d["decide"] = {"error": type(e).__name__}
    d["how"] = "고른 kind 와 까닭 1줄을 council_ask(kind=…, kind_reason=…)에 적는다 · decision 이면 decide 결과가 「부르지 않음」·「선례 따름」일 때 부르지 않는다"
    return d


def tool_rollback(a):
    """회차 5S — Engineers 가 원 대상에 반영한 것을 되돌린다(run_id) · run_id 를 비우면 반영 기록 목록."""
    _ensure()
    rid = str(a.get("run_id") or "").strip()
    if not rid:
        st, d = _http("GET", "/api/eng/applied")
        if st != 200:
            raise RuntimeError(f"/api/eng/applied {st} — {d.get('error') or d}")
        return dict(d, note="되돌리려면 council_rollback(run_id=…) · 상태 applied = 반영됨 · rolled_back = 되돌림 · rolled_back_partial = 일부만(충돌 파일 남음)")
    st, d = _http("POST", "/api/eng/rollback", {"run_id": rid, "force": bool(a.get("force")), "caller": dict(_caller(a), via="MCP")}, timeout=120)
    if st != 200:
        raise RuntimeError(f"/api/eng/rollback {st} — {d.get('error') or d}")
    return dict(d, note=("되돌림 끝 — 고친·뺀 파일은 반영 전 원본으로, 더한 파일은 보관 자리로 옮겼다(지운 것 없음)." if d.get("ok") else
                         "일부만 되돌림 — conflicts 의 파일은 반영 뒤 다시 고쳐져 그대로 뒀다. 그 파일도 되살리려면 force=true(지금 내용은 보관 자리에 둔다)."))


HANDLERS = {"council_ask": tool_ask, "council_status": tool_status, "council_result": tool_result,
            "council_resolve": tool_resolve, "council_resynth": tool_resynth, "council_kinds": tool_kinds}
if R5S:                                             # 회차 5S — 도구 1개 더함(끄면 목록·차례 종전 그대로)
    TOOLS.append({
        "name": "council_rollback",
        "title": "합의부 반영 되돌리기",
        "description": ("회차 5S — Engineers 가 검증을 통과한 최적안을 원 대상에 반영한 뒤, 그 반영을 되돌린다(좌석 호출 0 · 언어모델 0). "
                        "run_id 를 주면 그 run 의 반영을 되돌리고(고친·뺀 파일 = 반영 전 원본으로 · 더한 파일 = 보관 자리로 옮김 · 지우지 않음), "
                        "비우면 반영 기록 목록(run · 시각 · 상태 · 대상 · 파일 수). 반영 뒤 사람이 다시 고친 파일은 건드리지 않고 conflicts 로 알려 준다 — "
                        "그 파일까지 되살리려면 force=true. 반영 여부·사유는 council_result 의 r5s.apply 와 결과 머리에 있다."),
        "inputSchema": {"type": "object", "properties": {
            "run_id": {"type": "string", "description": "되돌릴 run(비우면 반영 기록 목록)"},
            "force": {"type": "boolean", "default": False, "description": "반영 뒤 다시 고쳐진 파일도 되살린다(그 파일의 지금 내용은 보관 자리에 둔다)"},
            "caller": _CALLER_SCHEMA}, "required": []},
    })
    HANDLERS["council_rollback"] = tool_rollback


# ------------------------------------------------------------------ JSON-RPC(stdio · 줄 단위)
def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg):
    """메시지 하나 → 응답 dict(알림이면 None)."""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if method is None:                      # 응답(우리는 요청을 보내지 않는다) — 무시
        return None
    if mid is None:                         # 알림(notifications/initialized 등)
        return None
    try:
        if method == "initialize":
            ver = params.get("protocolVersion") or PROTOCOL_DEFAULT
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": ver, "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": ("AI 합의부 — council_ask 로 보내고(곧바로 run_id) council_status 로 진행을 보고 council_result 로 "
                                 "받는다. Perplexity 는 항상 포함(서버가 강제). " + NOTE + " " + STATUS_RULE + " "
                                 + RESOLVE_RULE + " " + WHERE_RULE + (" " + UNREACHABLE_RULE if R5S and not LOCAL else ""))}}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = params.get("name")
            fn = HANDLERS.get(name)
            if not fn:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"없는 도구: {name}"}}
            try:
                out = fn(params.get("arguments") or {})
                txt = json.dumps(out, ensure_ascii=False, indent=1)
                if name == "council_result" and isinstance(out, dict) and out.get("summary"):
                    txt = out["summary"] + "\n---\n" + txt        # 회차 5K(3-3) — 글은 결과 머리로 시작(화면·final.md·내보내기와 같은 머리)
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": txt}],
                    "structuredContent": out, "isError": False}}
            except Exception as e:          # 도구 실패는 isError 로(프로토콜 오류 아님)
                gone = R5S and not LOCAL and isinstance(e, (Unreachable, urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError))
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": f"[실패] {type(e).__name__}: {e}"
                                 + (f"\n[서버 안 닿음 — 대체 길] {UNREACHABLE_RULE}" if gone else "")}], "isError": True}}
        if method in ("resources/list", "prompts/list"):
            return {"jsonrpc": "2.0", "id": mid, "result": {method.split("/")[0]: []}}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"없는 메서드: {method}"}}
    except Exception as e:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON 해석 실패"}})
            continue
        batch = msg if isinstance(msg, list) else [msg]
        outs = [r for r in (handle(m) for m in batch if isinstance(m, dict)) if r is not None]
        if isinstance(msg, list):
            if outs:
                _send(outs)
        elif outs:
            _send(outs[0])


if __name__ == "__main__":
    main()
