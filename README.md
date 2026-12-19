# AI Council (AI 합의부)

질문 하나를 **Claude · ChatGPT(Codex) · Gemini(Antigravity) · Perplexity** 에 동시에 보내고, 좌석별 답을 맞대어
검증대장 → 반박 → 종합보고서까지 한 번에 만드는 데스크톱 웹앱입니다. 법률 리서치용으로 시작해 판례 사건번호를
법제처 공식 자료로 대조하는 기능이 들어 있고, 지금은 사실 확인(Research) · 의사결정(Decision) · 코드(Engineers) ·
디자인(Design) · 모의재판(Legal) 다섯 종류의 합의부를 고를 수 있습니다.

> *English summary* — A local web app that asks four AI CLIs the same question in parallel, cross-checks their
> answers (claims ledger → rebuttal → synthesis), verifies Korean case citations against official sources, and
> returns one report. Runs on your own machine with your own CLI logins; can also run as a small server for your
> other devices.

- 좌석 답은 **단서**입니다. 확정은 원출처로 대조하십시오.
- 각 엔진은 **사용자 본인의 CLI 로그인·구독**으로 돕니다. 각 서비스의 이용약관을 따르는 것은 사용자의 몫입니다.

## 구조 — 하나의 저장소 = core + 선택 모듈

| 층 | 파일 | 필요한 것 |
|---|---|---|
| **core** | `multi_ai_app.py`(앱·화면) · `council.py`(명령줄) · `council_modes.py`(규약 M1~M9) · `council_kinds.py`(종류 틀) · `council_models.py` · `council_scores.py` · `council_dates.py` · `council_iso.py` · `multiai_settings.py` · `protocol.yaml` · `kinds.yaml` · `seats.yaml` · `static/` | Python 3.10+ · `requirements.txt` · 엔진 CLI 중 쓰는 것 |
| 선택: **MCP** | `mcp/council_mcp.py` — Claude Code 등에서 합의부를 도구로 부른다(파일 하나 · 표준 라이브러리만) | 없음 |
| 선택: **Legal** | `council_legal.py` — 모의재판·서면 검토·가명화 | 없음 |
| 선택: **Engineers · Design** | `council_eng.py` — 격리 작업 사본에서 좌석이 코드·그림을 출품하고 서로 심사 | 없음 |
| 선택: **미디어** | `council_media.py` · `tools/` — 영상·PPT·3D·시뮬 출품, 산출물 기계 점검, 다른 기기로 작업 보내기 | `requirements-media.txt` · ffmpeg · Blender · LibreOffice · Node.js(선택) |

선택 모듈은 그 종류(kind)를 부를 때만 쓰입니다. 미디어 도구가 없는 기기에서는 해당 출품만 「도구 없음」으로 안내하고
나머지는 그대로 돕니다. 새 기능도 같은 꼴(`council_<이름>.py` + `kinds.yaml` 한 칸 + `protocol.yaml` 값 칸)로 붙입니다.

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

```powershell
claude mcp add --scope user council -- python -X utf8 <저장소>/mcp/council_mcp.py
```

도구: `council_ask`(보내고 곧바로 run_id) · `council_status` · `council_result` · `council_resolve`(채택·기각 기록) · `council_resynth`(종합 다시) · `council_kinds`(종류 고르기 표).
원격 모드 기기는 `-e MULTIAI_BASE=<서버 주소>` 를 더하거나 `settings.json` 에 `mode: remote` 를 둡니다.

## 모드 (protocol.yaml)

M1 빠른 질의 · M2 종합 보고 · M3 교차 검수 · M4 근거 사냥 · M5 공백 반증 · M6 역어 합의 · M7 자문 · M8 심사자 모의 · M9 사실 검수

## 시험

```powershell
python -X utf8 -B tests/test_r5q.py      # 격리 스위치 켬 · 가짜 좌석 · 실제 엔진 호출 0 (R5Q_QUICK=1 이면 앞 회차 사슬 생략)
```

## 보안·개인정보

- `.env` · `settings.json` · `config.json` · `answers/` · `_state/` 는 `.gitignore` 로 막혀 있습니다. 키 값은 엔진 하위 프로세스에만 넘기고 화면·API 응답·기록에 싣지 않습니다.
- MCP 가 파일을 묶어 보낼 때 `.env`·`*.key`·`*secret*` 같은 이름은 뺍니다.
- 질의에 넣은 글과 파일은 각 엔진 회사로 전송됩니다. 민감한 사건 자료는 Legal 의 가명화(pseudo)를 켜거나 가명 사본을 쓰십시오.

## 라이선스

[MIT](LICENSE) · 번들한 서드파티 파일은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
