# AI Council (AI 합의부)

질문 하나를 **Claude · ChatGPT(Codex) · Gemini(Antigravity) · Perplexity** 에 동시에 보내고, 좌석별 답을 맞대어
검증대장 → 반박 → 종합보고서까지 한 번에 만드는 데스크톱 웹앱입니다. 법률 리서치용으로 시작해 판례 사건번호를
법제처 공식 자료로 대조하는 기능이 들어 있습니다. 용도에 따라 **여섯 가지 기능**인 Research(리서치), Decision(의사결정),
Engineers(코드·영상·3D), Design(디자인 공모), Legal(모의재판), [Review(원고 심사)](docs/Review.md) 중 하나를 고릅니다.

> *English summary* — A local web app that asks four AI CLIs the same question in parallel, cross-checks their
> answers (claims ledger → rebuttal → synthesis), verifies Korean case citations against official sources, and
> returns one report. It runs locally with your own CLI logins and can serve your other devices.
> Choose **Research**, **Decision**, **Engineers**, **Design**, **Legal** (mock trial), or **Review** (manuscript feedback).

- 좌석 답은 **단서**입니다. 확정은 원출처로 대조하십시오.
- 각 엔진은 **사용자 본인의 CLI 로그인·구독**으로 돕니다. 각 서비스의 이용약관을 따르는 것은 사용자의 몫입니다.

## 용도별 합의부 6가지

화면 맨 위 종류 띠에서 고르거나, 명령줄·MCP 로 부를 때 `kind` 로 고릅니다. 종류를 주지 않으면 「직접 설정」(모드 M1~M9 를 직접 고름)으로 돕니다.

| # | 기능 | `kind` | 하는 일 | 담당 파일 | 따로 깔 것 |
|---|---|---|---|---|---|
| 1 | **합의부 Research** | `research` | 환각 없이 찾기 — 좌석마다 출처를 달고, 막힌 항목은 다른 좌석이 다른 길로 찾아 준다 · 깊이 3단 | `council_modes.py` · `council_kinds.py` | 없음 |
| 2 | **합의부 Decision** | `decision` | 결정 돕기 — 선택지별 장단·되돌림 비용·권고 → 검증 → 반박 → 결정문(사람 결정 필요 여부) · 다수결 금지 | `council_kinds.py` · `council_modes.py` | 없음 |
| 3 | **합의부 Engineers** | `engineers` | 고치기·짓기 — 좌석마다 격리 사본에서 실제로 고치고, 기계가 검증 명령을 돌리고, 다른 회사 좌석이 이름 가린 패치를 리뷰 → 최적안 패치 · 영상·3D·시뮬도 | `council_eng.py` · (영상·3D·시뮬) `council_media.py` · `tools/` | (영상·3D·시뮬만) `requirements-media.txt` · ffmpeg · Blender |
| 4 | **합의부 Design** | `design` | 디자인 공모 — 좌석마다 출품(SVG·HTML·영상·PPT) → 익명 전시 → 심사 → 결선 → 최우수작 | `council_eng.py` · (영상·PPT) `council_media.py` | (영상·PPT만) `requirements-media.txt` · ffmpeg · LibreOffice |
| 5 | **합의부 Legal** | `legal` | 모의재판 — 좌석들이 양쪽 대리인과 재판부를 나눠 맡아 쟁점 정리 → 서면 공방 → 증명책임 → 판결(다수결 아님) → 항소심, 반복해 최선의 대응전략 · 서면 검토 · 가명화 | `council_legal.py` | 없음 |
| 6 | **[합의부 Review](docs/Review.md)** | `review` | 원고 총평, 문단별 수정 전후와 이유, 심사자 간 이견을 구분합니다. 분야를 함께 고르고 1회, 3회, 5회 중 선택해 전송 전에 확인합니다. | `council_review.py` · `council_review_app.py` | 없음 |

종류별 설정은 [`kinds.yaml`](kinds.yaml), 공통 절차의 설정은 [`protocol.yaml`](protocol.yaml)에 있습니다. 원고 심사의 단계와 분량은 [Review 사용법](docs/Review.md)에서 확인하세요.

## 저장소 구성

여섯 기능은 저장소 하나에 함께 들어 있습니다. 공통 바탕(core) 위에 기능별 파일이 붙고, 영상·PPT·3D 처럼 무거운 도구는
그 기능을 쓸 때만 따로 깝니다. 도구가 없는 기기에서는 해당 출품만 「도구 없음」으로 안내하고 나머지는 그대로 돕니다.

| 묶음 | 파일 |
|---|---|
| 공통 바탕(core) | `multi_ai_app.py`(앱·화면) · `council_modes.py`(규약 M1~M9 · 검증대장 · 종합) · `council_kinds.py`(종류 틀) · `council_models.py` · `council_scores.py` · `council_dates.py` · `council_iso.py` · `multiai_settings.py` · `protocol.yaml` · `kinds.yaml` · `seats.yaml` · `static/` |
| 기능별 | Engineers·Design `council_eng.py` · Legal `council_legal.py` · Review `council_review.py`·`council_review_app.py` · 영상·PPT·3D 도구 `council_media.py`·`tools/` |
| 부르는 길 | 화면(브라우저) · 명령줄 `council.py` · MCP `mcp/council_mcp.py` — 아래 「MCP」 절 |

새 기능도 같은 꼴(`council_<이름>.py` + `kinds.yaml` 한 칸 + `protocol.yaml` 값 칸)로 붙입니다.

## 설치

```powershell
git clone https://github.com/digimom321-code/ai-council.git
cd ai-council
python -m pip install -r requirements.txt
python setup_multiai.py          # 점검 + Codex CLI 설치 + MCP 등록 안내(Windows는 setup_multiai.cmd)
```

엔진 CLI(쓰는 것만):

| 좌석 | CLI | 로그인 |
|---|---|---|
| Claude | [Claude Code](https://code.claude.com) `claude` | `claude` → `/login` |
| ChatGPT | [Codex CLI](https://github.com/openai/codex) `codex` (`npm install -g @openai/codex`) | `codex` → Sign in with ChatGPT |
| Gemini | Antigravity CLI `agy` | `agy` → Google 로그인 |
| Perplexity | `pwm`(perplexity-web-mcp-cli · Python 3.13 가상환경) — 비공식 웹 세션 도구 | `pwm login` |

## 실행 — 단독 모드(기본)

```powershell
python multi_ai_app.py           # 또는 MultiAI.bat 더블클릭(Windows) → 브라우저에 http://127.0.0.1:8787
```

- 앱은 이 기기 `127.0.0.1` 에서만 듣습니다.
- 명령줄·MCP 로 부르면 앱이 꺼져 있을 때 **창 없이 켜고**(`--no-browser --idle-exit 15`), 일이 없으면 15분 뒤 **스스로 꺼집니다**.
- 질의 기록은 `answers/`(앱 폴더)에, 설정 화면(⚙) 값은 `config.json` 에 남습니다. 둘 다 git 에 올라가지 않습니다.

```powershell
python council.py ask --mode M1 -q "민법 제750조의 요건은?" --wait
python council.py status <id>
python council.py result <id>
```

## 원격 모드 — 다른 기기의 합의부를 부르기

합의부를 한 기기(서버)에서만 돌리고 다른 기기는 그 서버를 부르게 할 수 있습니다.

1. 서버: `python multi_ai_app.py --host 0.0.0.0` — **사설망·VPN(예: Tailscale) 안에서만** 여십시오. 인터넷에 직접 열지 마십시오.
2. 다른 기기: `settings.json` 에 두 줄

```json
{ "mode": "remote", "server": "https://my-server.example.ts.net:8443" }
```

원격 모드에서는 그 기기에서 앱을 켜지 않고, 질의와 기록은 서버에 남습니다. 환경 변수 `MULTIAI_BASE` 가 있으면 설정 파일보다 앞섭니다.

## 설정 — `settings.json`

기기마다 다른 값은 코드에 두지 않고 `settings.json` 한 곳에 둡니다. `settings.example.json` 을 복사해 고치십시오
(없어도 단독 모드 기본값으로 돕니다). 찾는 차례: `MULTIAI_SETTINGS` → 앱 폴더 `settings.json` → `~/.multiai/settings.json`.

| 칸 | 뜻 |
|---|---|
| `mode` · `server` · `port` · `idle_exit_min` | 단독/원격 모드 · 서버 주소 · 앱 포트 · 자동 종료(분) |
| `workdir` | Claude 좌석 작업 폴더(.mcp.json · .env) |
| `vault` | 자료 폴더(선택) — 결과 사본 · 지난 기록 색인 · 선례집 · 판례 색인 |
| `env_files` | API 키 .env 목록(선택) — 예: 법제처 OC `LAW_OC` |
| `local_root` · `machine` · `draft_dir` · `docs_mirror` | 작업 사본 자리 · 기기 이름 · 영상 초안 폴더 · 문서 사본 폴더 |
| `protocol` | `protocol.yaml` 값 칸을 이 기기에서만 덮어쓰기(예: 렌더를 보낼 GPU 기기) |

규약(모드 M1~M9 · 단계 켬/끔 · 좌석 차례)은 `protocol.yaml`, 종류 틀은 `kinds.yaml`, 좌석 계정 차례는 `seats.yaml` 에 있습니다.
값을 바꾸면 앱을 다시 켜지 않아도 다음 질의부터 반영됩니다.

## MCP (Claude Code 등)

에이전트가 MCP 도구를 통해 합의부를 호출할 수 있습니다. `kind`에 여섯 기능 중 하나를 지정하고 `kind_reason`에 고른 이유를 적습니다.
`kind=review`로 요청하면 첫 응답은 미리보기입니다. [전송문과 호출 수를 확인한 후](docs/Review.md) 실행합니다.

```powershell
claude mcp add --scope user council -- python -X utf8 <저장소>/mcp/council_mcp.py
```

지원 도구는 `council_ask`, `council_status`, `council_result`, `council_resolve`, `council_resynth`, `council_kinds`입니다.
원격 모드 기기는 `-e MULTIAI_BASE=<서버 주소>` 를 더하거나 `settings.json` 에 `mode: remote` 를 둡니다.

## 모드 (protocol.yaml)

M1 빠른 질의 · M2 종합 보고 · M3 교차 검수 · M4 근거 사냥 · M5 공백 반증 · M6 역어 합의 · M7 자문 · M8 심사자 모의 · M9 사실 검수

## 시험

```powershell
python -X utf8 -B tests/test_r5q.py      # 격리 스위치 켬 · 가짜 좌석 · 실제 엔진 호출 0 (R5Q_QUICK=1 이면 앞 회차 사슬 생략)
python -X utf8 -B tests/test_review.py   # 모의 원고 심사와 앱·명령줄·MCP 연동
python -X utf8 -B tests/test_review_ui.py  # 선택 사항으로 Playwright와 Chromium이 필요합니다.
```

## 보안·개인정보

- `.env` · `settings.json` · `config.json` · `answers/` · `_state/` 는 `.gitignore` 로 막혀 있습니다. 키 값은 엔진 하위 프로세스에만 넘기고 화면·API 응답·기록에 싣지 않습니다.
- MCP 가 파일을 묶어 보낼 때 `.env`·`*.key`·`*secret*` 같은 이름은 뺍니다.
- 질의에 넣은 글과 파일은 각 엔진 회사로 전송됩니다. 민감한 사건 자료는 Legal 의 가명화(pseudo)를 켜거나 가명 사본을 쓰십시오.

## 라이선스

[© 2026 digimom321-code. 모든 권리 보유.](LICENSE) 허락 없이 복제, 수정, 배포할 수 없습니다. · 번들한 서드파티 파일은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
