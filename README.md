# AI Council (AI 합의부)

질문 하나를 **Claude · ChatGPT(Codex) · Gemini(Antigravity) · Perplexity** 에 동시에 보내고, 좌석별 답을 맞대어
검증대장 → 반박 → 종합보고서까지 한 번에 만드는 데스크톱 웹앱입니다. 법률 리서치용으로 시작해 판례 사건번호를
법제처 공식 자료로 대조하는 기능이 들어 있고, 용도에 따라 **다섯 가지 기능** — Research(리서치) · Decision(의사결정) · Engineers(코드·영상·3D) ·
Design(디자인 공모) · Legal(모의재판) — 중 하나를 골라 부릅니다.

> *English summary* — A local web app that asks four AI CLIs the same question in parallel, cross-checks their
> answers (claims ledger → rebuttal → synthesis), verifies Korean case citations against official sources, and
> returns one report. Runs on your own machine with your own CLI logins; can also run as a small server for your
> other devices. Five functions: **Research**, **Decision**, **Engineers**, **Design**, **Legal** (mock trial).

- 좌석 답은 **단서**입니다. 확정은 원출처로 대조하십시오.
- 각 엔진은 **사용자 본인의 CLI 로그인·구독**으로 돕니다. 각 서비스의 이용약관을 따르는 것은 사용자의 몫입니다.

## 기능 5가지 — 용도별 합의부

화면 맨 위 종류 띠에서 고르거나, 명령줄·MCP 로 부를 때 `kind` 로 고릅니다. 종류를 주지 않으면 「직접 설정」(모드 M1~M9 를 직접 고름)으로 돕니다.

| # | 기능 | `kind` | 하는 일 | 담당 파일 | 따로 깔 것 |
|---|---|---|---|---|---|
| 1 | **합의부 Research** | `research` | 환각 없이 찾기 — 좌석마다 출처를 달고, 막힌 항목은 다른 좌석이 다른 길로 찾아 준다 · 깊이 3단 | `council_modes.py` · `council_kinds.py` | 없음 |
| 2 | **합의부 Decision** | `decision` | 결정 돕기 — 선택지별 장단·되돌림 비용·권고 → 검증 → 반박 → 결정문(사람 결정 필요 여부) · 다수결 금지 | `council_kinds.py` · `council_modes.py` | 없음 |
| 3 | **합의부 Engineers** | `engineers` | 고치기·짓기 — 좌석마다 격리 사본에서 실제로 고치고, 기계가 검증 명령을 돌리고, 다른 회사 좌석이 이름 가린 패치(소스 전부)를 리뷰 → 검증을 통과한 최적안을 원 대상에 반영(반영 전 원본 보관 · 되돌리기) · 영상·3D·시뮬도 | `council_eng.py` · `council_apply.py` · (영상·3D·시뮬) `council_media.py` · `tools/` | (영상·3D·시뮬만) `requirements-media.txt` · ffmpeg · Blender |
| 4 | **합의부 Design** | `design` | 디자인 공모 — 좌석마다 출품(SVG·HTML·영상·PPT) → 코드 기계 점검 → 익명 전시 → 꼴별 채점 기준으로 심사 → 결선 → 최우수작 자동 채택 / **팀 제작**(이미지·영상) — 좌석들이 기획·감독·컷 분담·검수를 나눠 맡아 하나를 함께 완성 | `council_eng.py` · 팀 제작 `council_studio.py` · (영상·PPT) `council_media.py` | (영상·PPT만) `requirements-media.txt` · ffmpeg · LibreOffice |
| 5 | **합의부 Legal** | `legal` | 모의재판 — 좌석들이 양쪽 대리인과 재판부를 나눠 맡아 쟁점 정리 → 서면 공방 → 증명책임 → 판결(다수결 아님) → 항소심, 반복해 최선의 대응전략 · 서면 검토 · 가명화(기본 끔 — 켜서 씀) | `council_legal.py` | 없음 |

종류별 역할 지시문·좌석 편성·절차·결과 틀은 [`kinds.yaml`](kinds.yaml), 단계 켬/끔 같은 값은 [`protocol.yaml`](protocol.yaml),
분야별 전문 기준은 [`experts.yaml`](experts.yaml) 에 있습니다.

## 전문가 팩 — 기능별 전문 기준

같은 `kind` 라도 질문 분야에 따라 좌석이 지켜야 할 기준이 다릅니다. 합의부는 질문 낱말과 종류 칸(분야 팩 · 산출 꼴 · 사건 꼴)을 보고
**전문가 팩**을 골라 좌석·리뷰·심사·종합 지시문에 붙입니다(언어모델을 쓰지 않는 낱말 규칙). 붙은 팩은 결과 머리 판정 줄의 「(팩 …)」과 `meta.json` 의 `r5s.expert` 에 남습니다.

| `kind` | 팩 (`expert` 값) | 붙는 자리 |
|---|---|---|
| `research` | 국내 법령·판례 `law_kr` · 조약·국제기구 문서·외국법 `law_intl` · 학술 문헌·서지 `scholarly` · 통계·수치 `stats` · 기술 문서·사양 `tech` · 시사·현황 `news` | 좌석 · 종합 |
| `decision` | 법률·소송 전략 `legal` · 집필·편집·투고 `writing` · 기술·설계 `tech` · 구매·비용 `buy` · 운영·일정 `ops` | 좌석 · 종합(되돌리는 법 포함) |
| `engineers` | 분야 팩 `coding`·`analysis`·`sim`·`media`·`3d` + 대상 폴더에서 읽은 기술 묶음(Python · Node · Flutter · Android · Swift · .NET · Java · Rust · Go · Shell) | 구현 · 리뷰(결함 등급 기준) |
| `design` | 산출 꼴 `svg`·`html`·`video`·`pptx`·`image` + 세부(로고 · 아이콘 · 카드뉴스 · 포스터 · 썸네일 · 화면) | 출품 · 심사(채점 기준) · 결선 |
| `legal` | 사건 꼴 `civil`·`criminal`·`admin` × 단계(쟁점 정리 · 서면 · 판결 · 항소이유 · 대응전략) | 단계마다 |

- 법률 질문에는 분야 점검이 더 얹힙니다 — 해상 `maritime` · 항공 `aviation` · 국제사법·국제거래 `pil` · 국제법·조약·국제기구 `intl` · 스포츠 분쟁 `sports` (예: `expert: "law_kr+maritime"`).
- 법률 팩에는 조문 번호·기간·금액을 적지 않고 **확인할 항목**만 적습니다. 값은 좌석이 현행 원문에서 확인해 답에 적습니다.
- 직접 고르려면 `expert` 칸(화면 API · 명령줄 `--expert` · MCP `expert`), 이번 질의만 끄려면 `features.expert=false` 를 줍니다.
- `research` 결과 머리에는 종합 글이 댄 출처의 등급(공식·1차 / 학술 / 위키·블로그 …)이 1줄로 붙습니다.
- 팩 글을 고치거나 더하려면 `experts.yaml` 을 고칩니다 — 다음 질의부터 쓰입니다.

### 함께 들어온 것

| 무엇 | 동작 | 끄는 값 |
|---|---|---|
| Engineers 원 대상 반영 | 검증을 **통과한** 최적안만 원 대상(`target`)에 반영 — 반영 전 원본을 보관하고, 반영 뒤 원 대상에서 검증을 한 번 더 돌려 실패하면 스스로 되돌립니다. 첨부 묶음(`bundle`)으로 받은 대상 · 검증 명령이 없는 질의 · 질의 중에 원 대상이 바뀐 경우 · 바이너리는 반영하지 않고 패치(`work/adopted.diff`)만 돌려줍니다 | `features.apply=false` · `r5s.eng.apply.enabled` |
| 되돌리기 | `python council.py applied` 로 반영 기록을 보고 `python council.py rollback <run>` 으로 되돌립니다(MCP `council_rollback`). 지우지 않고 보관 자리로 옮기며, 반영 뒤 사람이 다시 고친 파일은 `--force` 없이는 건드리지 않습니다 | — |
| Engineers 리뷰 | 리뷰 좌석에 소스 패치 전부를 줍니다(바이너리는 이름만). 규칙이 고른 안과 리뷰 좌석이 지명한 안이 다르면 결과 머리에 「채택 갈림」 | `features.review_full=false` |
| Engineers 검증 명령 | 검증 명령을 주지 않으면 대상 폴더의 기술 묶음에서 기본 명령을 찾습니다(없으면 검증 SKIP · 반영 안 함) | `features.auto_verify=false` |
| Design 기계 점검 · 자동 채택 | SVG·HTML 출품을 코드로 점검(viewBox · 가장 작은 글자 · 바깥 자원 · 글자·바탕 명암비 — 같은 곳에 두 색이 함께 적혀 잴 수 있을 때만)해 심사 좌석에 사실로 넘기고, 최우수작을 run 폴더 `work/adopted/` 에 둡니다. `design_out` 을 주면 그 폴더에도 사본(있는 파일은 덮지 않음) | `features.design_lint=false` · `features.adopt=false` |
| Design 팀 제작(이미지·영상) | 공모와 다른 길(`design_mode=team` · `design_form=image` 는 기본). 모든 좌석이 동시에 기획안을 내고 → 감독 좌석이 제작표 하나로 합치고 → 좌석들이 컷을 나눠 생성 지시문을 쓰고 → 로컬 ComfyUI 와 Codex 내장 그림 도구가 그림을 만들고 → 자기 회사 것을 뺀 좌석이 채점해 못 미친 컷만 고치고 → 영상이면 움직임·내레이션·편집을 저마다 잘하는 좌석이 맡아(값 칸 `studio.crew`) 그림→영상·음성·자막·장면 전환을 합치고, 완성본을 시사해 부서별로 한 번 고친 뒤 컷마다 앞 판보다 나을 때만 바꾼다. 검색 좌석은 장소·사물의 실제 모습을 조사한다. 유료 API 는 부르지 않는다(음성 명령에 유료 서비스를 적었을 때 그 음성만 예외 — `voice.paid`). ComfyUI 가 있는 기기의 `settings.json` 에 `protocol.studio.comfy.root`·`gpu` 를 적는다. 음성 모델이나 음성 서비스가 있으면 `protocol.studio.voice.command` 에 적는다(비서의 음성을 빌리는 명령 = `tools/say_assistant.py` · 모델 파일 이름은 `council_studio.py` 의 `DEFAULT` · 없으면 Codex 그림 도구만으로 이미지를 만든다). GPU 를 다른 일이 쓰고 있으면 생성하지 않고 사유를 적는다 | `council_studio.py` · 값 칸 `studio` |
| Legal 가명화 | 기본 끔. 켜면(`legal.pseudo=true` 또는 `r5s.legal.pseudo_default: true`) 좌석에는 가명본만 가고 복원표는 이 기기에 남습니다 | `r5s.legal.pseudo_default` |
| 조문 대조(법제처 연혁) | 시행 중인 판의 문언으로 대조합니다. 「구 상법(2007. 8. 3. 법률 제8581호로 개정되기 전의 것) 제811조」처럼 판을 적은 인용은 그 당시 판에서 찾고, 표시 없이 현행에 없는 조문은 연혁에서 찾아 「옛 조문(적용 시점 확인)」으로 남깁니다. 질문에 사고·처분·계약 날짜가 있으면 그때 문언이 현행과 다른지 알리고, 답에 적힌 공포일·공포번호·시행일도 연혁과 견줍니다. 경과규정 판단은 하지 않습니다 | `r5t.law_history.enabled` · `r5t.law_dates.enabled` |
| 인용 주소 대조 | 주소 60개까지 열어 보고, 같은 문장이 적은 날짜·수치·권호가 그 쪽에 있는지 견줍니다(있어도 주장이 맞다는 뜻은 아님). robots.txt 는 기본으로 따르지 않습니다 — 따르려면 `robots: true` | `r5e.url_check.enabled` |
| 종합 엔진 | 종합·검증대장·사회자를 맡을 엔진을 `synth_engine`(claude · codex · gemini)으로 고릅니다. Claude 가 한도에 걸리면 등록된 다음 계정 → 다른 엔진 차례로 넘어가고, 종합이 실패하면 결과 머리에 「종합 실패 — 사유」 | `r5s.synth` |
| 첨부 | 그림(png·jpg·webp …)은 그림을 볼 수 있는 좌석에 파일째 넘기고, 못 받은 좌석은 결과 머리에 적습니다. 글 첨부는 코드 · csv · svg · json · yaml · hwpx 등으로 넓혔습니다 | `r5s.attach` |

이 묶음 전체는 `protocol.yaml` 의 `r5s.enabled: false` 또는 환경 변수 `MULTIAI_R5S=off` 로 한 번에 끕니다. 끄면 그 전 판과 같은 지시문으로 돕니다.
종류를 주지 않은 질의(직접 설정)에는 전문가 팩이 붙지 않습니다.

## 저장소 구성

다섯 기능은 저장소 하나에 함께 들어 있습니다. 공통 바탕(core) 위에 기능별 파일이 붙고, 영상·PPT·3D 처럼 무거운 도구는
그 기능을 쓸 때만 따로 깝니다. 도구가 없는 기기에서는 해당 출품만 「도구 없음」으로 안내하고 나머지는 그대로 돕니다.

| 묶음 | 파일 |
|---|---|
| 공통 바탕(core) | `multi_ai_app.py`(앱·화면) · `council_modes.py`(규약 M1~M9 · 검증대장 · 종합) · `council_kinds.py`(종류 틀) · `council_models.py` · `council_scores.py` · `council_dates.py` · `council_iso.py` · `multiai_settings.py` · `protocol.yaml` · `kinds.yaml` · `seats.yaml` · `static/` |
| 기능별 | Engineers·Design `council_eng.py` · Design 팀 제작 `council_studio.py` · Legal `council_legal.py` · 영상·PPT·3D 도구 `council_media.py`·`tools/` · 전문가 팩 `council_expert.py`·`experts.yaml` · 원 대상 반영·되돌리기 `council_apply.py` |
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
python council.py ask --kind research -q "…" --expert law_kr+maritime --wait          # 전문가 팩 직접 고르기
python council.py ask --kind engineers --target <폴더> --verify-cmd "python -m pytest -q" -q "…" --wait
python council.py applied                 # Engineers 가 원 대상에 반영한 기록
python council.py rollback <id>           # 그 반영을 되돌림
```

### Design 도구 준비

Design을 고르면 회의 전에 실행 기기의 필수 도구와 선택 도구를 확인합니다. **입력 내용으로 점검**은 글과 선택 항목만 검사합니다. 회의, 생성, 게시 작업을 시작하지 않습니다. 실제 요청에서는 서버가 다시 확인합니다.

로컬에서는 `python council.py design-tools --task promo --mode prepro`로 영상 기획 준비 상태를 볼 수 있습니다. [도구별 용도, 독립 검수와 MCP 사용법](tools/design_tools.md)을 참고하세요.

### 영상 기획만

Design 화면에서 **영상 기획만**을 고르고 화면 비율과 전체 길이를 정합니다. 텍스트 브리프만 받습니다. 기본 길이는 10초이며 1~180초 사이에서 밀리초까지 입력합니다. 릴스와 쇼츠는 9:16으로 확인합니다. 사진·영상·연속 질문·출력 경로는 비워 둡니다.

```sh
python council.py ask --kind design --design-form video --design-mode prepro --studio aspect=9:16,total=9.5 -q "비 내리는 바다에서 등대가 한 번 깨어나는 릴스. 마지막 1.5초는 표식을 위해 비운다." --wait
```

연출, 촬영·미술, 편집·소리, 자료·반증이 독립적으로 제안합니다. 감독은 이름을 가린 제안 중 하나를 택하고 제외한 이유, 새 원화, 고정할 요소, 시간표, 실패 기준을 씁니다. 감독과 채택안 작성자를 제외한 좌석이 반론을 냅니다. 일반적인 4좌석 회의는 7~8번의 텍스트 호출을 씁니다. 소집 한도는 그대로 지킵니다. 부서 응답이 빠지거나 구간이 이어지지 않거나 독립 검토자가 둘 미만이거나 재검토 의견이 있으면 보완 사유를 남깁니다.

Gemini 좌석(기본 연결은 Antigravity CLI, agy)은 첫 구도, 전경과 배경의 시차, 도착점과 로컬 시험 탈락 기준을 별도 촬영표로 남깁니다. 미술 책임자로서 첫 원화로 시험할 구도, 빛, 재질, 생략할 요소도 글로 제안합니다. Perplexity는 근거와 반증을 맡습니다. **공개 조사어** 칸 또는 `studio.topic`에 공개할 수 있는 단어를 직접 적으면 그 단어만 쓴 검색 질의를 Perplexity에 한 번 더 보냅니다. 이때 텍스트 호출 한도에 한 번을 더 잡습니다. 검색 답변의 원문 링크와 관찰할 특징, 한계는 담당자가 대조할 단서입니다. 조사어가 없으면 별도 검색 질의는 없습니다. 일반 기획·재심에 참여하는 좌석은 해당 브리프를 읽습니다. 비공개 자료를 조사어에 넣지 마세요.

수정안은 질문 칸에 새로 적고 **수정안 재심**을 고릅니다. 작성에 참여한 좌석은 `claude+codex`와 같이 적어 제외합니다. 명령줄에서는 `--studio aspect=9:16,total=9.5,phase=review,authors=claude+codex`를 씁니다. 재심은 전달된 수정안만 검토합니다. 이전 기록을 가져오거나 새 기획을 뽑지 않습니다. 작성자 제외 후 두 좌석이 남지 않으면 검토를 보류합니다.

결과는 회의 보고서와 `work/preproduction.json`에 남습니다. 판정은 「보완 필요」 또는 「기획 검토 가능」입니다. 두 경우 모두 미디어 생성, 채택, 내보내기로 이어지지 않습니다. 실제 제작은 따로 요청해야 합니다. 기획 중 미디어 생성은 없으며, 텍스트 좌석은 각자 기존 이용 조건을 따릅니다.

영상 **팀 제작**에서는 시사 평가와 시간대별 재생·청취 관찰 기록이 필요합니다. 심사자 두 명, 이야기·그림·편집 평가, 실제 재생과 소리 트랙의 청취 기록, 기준점과 중대 결함을 확인합니다. 판을 바꾸거나 두 판을 합쳤으면 최종 판을 한 번 더 시사합니다. 자료가 모자라면 검토본을 남기고 자동 채택을 멈춥니다. 이 기록은 좌석의 자술입니다. 사람의 시청과 별개입니다.

### agy 원화 한 장

Design의 **agy 원화 한 장**은 기획 회의와 따로 실행합니다. 화면, 명령줄, MCP에서 명시적으로 고를 때만 동작합니다. **한 번 보내면 구독 내 이미지 생성 요청이 발생할 수 있습니다.** 기획 회의가 자동으로 이 단계를 부르지 않습니다.

```sh
python council.py ask --kind design --design-form image --design-mode keyart --studio aspect=9:16 -q "새벽 수평선 위로 불이 켜지는 등대. 화면 왼쪽의 거친 돌과 먼 안개가 서로 다른 깊이로 보인다. 글자는 그리지 않는다." --wait
```

공개할 수 있는 시각 묘사만 4,000자까지 받습니다. 기존 그림, 폴더, 주소, 이전 대화와 내보내기 경로는 받지 않습니다. 입력 필터는 개인정보 전반을 걸러낼 수 없습니다. 작업 기기에 로그인된 Antigravity CLI의 기본 구독 좌석, FFmpeg, 다른 두 회사의 검수 좌석(Claude, Codex)과 호출 여유 세 번이 필요합니다. 별도 구매, 계정 설정 변경, 다른 생성기로의 전환, 자동 재요청을 하지 않습니다. 실제 한도와 초과 사용은 각 구독 설정을 따릅니다.

원화 전용 역할은 내장 `generate_image`만 쓰도록 지정합니다. 작업별 호출 검사로 첨부와 두 번째 요청을 거절합니다. CLI의 작업 폴더 검사가 실행되지 않거나 결과 확인에 실패하면 그림을 채택하지 않습니다. CLI의 성공 표시만으로 생성 여부를 판단하지 않습니다. 같은 대화의 원본 한 장, 도구 성공 기록, 실제 디코딩을 대조합니다. 실패·지연 시 재제출 전에 원래 대화와 파일을 확인합니다.

원화는 갤러리와 `work/gallery.json`에서 검토합니다. 저자와 같은 회사는 채점하지 않습니다. 독립 검수 두 곳에서 관찰을 남겨야 하며 비율 오차 3% 초과, 본뜸, 필수 수정, 3점 미만 항목이 있으면 보완합니다. 검수자의 서술과 점수는 검토 자료입니다. 자동 채택과 영상 제작은 시작하지 않습니다.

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

MCP 는 기능이 아니라 **부르는 길**입니다. 작업 중인 에이전트(Claude Code 등)가 합의부를 도구로 불러 쓰고,
다섯 기능 중 무엇을 쓸지는 그 에이전트가 판단해 `kind` 와 고른 까닭(`kind_reason`)을 적어 부릅니다.

```powershell
claude mcp add --scope user council -- python -X utf8 <저장소>/mcp/council_mcp.py
```

도구: `council_ask`(보내고 곧바로 run_id) · `council_status` · `council_result` · `council_resolve`(채택·기각 기록) · `council_resynth`(종합 다시) · `council_kinds`(종류 고르기 표) · `council_rollback`(Engineers 반영 되돌리기 · 반영 기록).
원격 모드 기기는 `-e MULTIAI_BASE=<서버 주소>` 를 더하거나 `settings.json` 에 `mode: remote` 를 둡니다.
원격 모드에서 서버에 닿지 않으면 도구 실패 글 끝에 「서버 안 닿음 — 대체 길」 1줄(다시 부르기 · 이 기기에 앱을 따로 띄우지 않기 · 합의부 없이 판단했으면 그렇게 적기)이 붙습니다.
그 줄은 `settings.json` 의 `unreachable_note` 로 기기마다 바꿔 적을 수 있습니다.

## 모드 (protocol.yaml)

M1 빠른 질의 · M2 종합 보고 · M3 교차 검수 · M4 근거 사냥 · M5 공백 반증 · M6 역어 합의 · M7 자문 · M8 심사자 모의 · M9 사실 검수

## 시험

```powershell
python -X utf8 -B tests/test_r5s.py      # 격리 스위치 켬 · 가짜 좌석 · 실제 엔진 호출 0 (R5S_QUICK=1 이면 앞 회차 사슬 생략)
python -X utf8 -B tests/test_r5q.py      # 그 앞 회차까지(전문가 팩 묶음을 끈 동작)
```

## 보안·개인정보

- `.env` · `settings.json` · `config.json` · `answers/` · `_state/` 는 `.gitignore` 로 막혀 있습니다. 키 값은 엔진 하위 프로세스에만 넘기고 화면·API 응답·기록에 싣지 않습니다.
- MCP 가 파일을 묶어 보낼 때 `.env`·`*.key`·`*secret*` 같은 이름은 뺍니다. Engineers 격리 사본에도 그런 이름의 파일은 넣지 않습니다.
- Engineers 는 검증을 통과한 최적안을 원 대상에 **씁니다**. 반영 전 원본은 작업 사본 자리(`_applied/<run>/before/`)에 남고 `council.py rollback` 으로 되돌립니다. 쓰지 않게 하려면 `features.apply=false`.
- Engineers 격리 사본에서는 좌석 CLI 가 명령(빌드·시험 등)을 실행합니다. 사본 폴더 안에서 돌리도록 지시하지만 운영체제 수준의 격리(샌드박스)는 아닙니다 — 믿을 수 없는 저장소를 대상으로 주지 마십시오.
- 질의에 넣은 글과 파일은 각 엔진 회사로 전송됩니다. Legal 의 가명화는 **기본 끔**입니다 — 민감한 사건 자료는 가명화(`legal.pseudo=true`)를 켜거나 가명 사본을 쓰십시오.

## 라이선스

[© 2026 김의석 변호사/법학박사 (digimom321-code). 모든 권리 보유.](LICENSE) 허락 없이 복제, 수정, 배포할 수 없습니다. · 번들한 서드파티 파일은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
