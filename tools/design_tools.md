# Design 도구 준비

화면에서 **Design**을 고르면 선택한 산출물과 방식에 맞는 도구를 보여 준다. 이때 설명과 첨부 자료는 전송하지 않는다. **입력 내용으로 점검**을 누르면 선택 항목과 설명을 합의부 서버에서 함께 살핀다. 입력을 바꾸면 이전 판정을 지우고, 실제 요청을 보낼 때 서버가 다시 점검한다.

도구 점검은 회의나 생성, 결제, 게시를 시작하지 않는다. **질의 개시**는 선택한 방식에 따른 실제 의뢰다. 영상의 구상만 검토하려면 **영상 기획만**을 고른다. 홍보 영상과 촬영 편집 등 도구 추천 기준을 바꿔도 제작 방식은 바뀌지 않는다.

## 영상 피드백을 대조하는 방법

**영상 기획만**에서 이전 판과 바꿀 내용을 적고 **입력 내용으로 점검**을 누른다. 예를 들어 「첫 안의 구도와 색은 유지한다. 불이 켜진 뒤에만 표지판이 보이게 전환한다. 음성은 다음 검토까지 보류한다」라고 쓰면 해당 검토 질문이 도구 목록 위에 나타난다. 입력을 바꾸면 다시 점검한다. 이 단계는 회의를 열거나 미디어를 만들지 않는다.

명령줄에서도 같은 질문을 확인할 수 있다. 설명을 넣은 명령은 이 기기에서만 실행한다.

```text
python council.py design-tools --task promo --mode prepro -q "기존 색은 유지한다. 불이 켜진 뒤에만 장면을 전환한다. 목소리는 보류한다."
```

다루는 항목은 이전 판과의 차이, 두 안의 결합, 전환 순서, 시선과 움직임, 표정과 발화, 화면과 문구, 결말의 중심 대상, 작업 순서와 한도다. 설명의 표현에 따라 검토 질문을 추천하므로 일부 질문이 빠지거나 불필요한 질문이 붙을 수 있다. 길이, 지출 한도, 승인과 보류는 직접 지정한 조건을 따른다.

실제로 기획 회의를 열면 감독과 독립 검토자가 같은 질문을 본다. 수정안 재심은 작성자를 제외하고 기존 안만 검토한다. 보고서와 `preproduction.json`에 항목별 검토 질문(`review_points`)과 독립 검토자의 판단 근거(`review_evidence`)를 남긴다. 글에 반영된 것과 수정이 필요한 것, 범위 밖이거나 보류된 것, 미확인 사항을 구별한다. 근거 없는 긍정 답변은 미확인으로 표시하며, 구체적인 수정 요청이 하나라도 있으면 종합 답변이 긍정적이어도 보완할 일로 남긴다. 별도 검토자를 추가하지 않는다. 실제 영상의 완성도나 제작·비용 집행 승인은 이 보고서로 확정하지 않는다.

## 시작 전에 보는 항목

| 방식 | 이번에 필요한 것 | 별도로 확인할 것 |
|---|---|---|
| 영상 기획만 | 제작 도구 없이 글로 회의한다. | 선택 도구는 이후 제작을 위한 정보다. |
| 원화 한 장 | agy와 서로 다른 두 검수 좌석, 최소 세 번의 호출을 확인한다. | 구독 로그인과 실제 응답은 별개다. 다른 생성기로 변경하지 않는다. |
| HTML·SVG 공모 | Playwright와 화면을 캡처할 브라우저를 찾는다. | 이미지 공모의 실제 결과 형식은 SVG다. |
| 발표 자료 공모 | python-pptx, LibreOffice, PyMuPDF, Pillow를 찾는다. | PDF 변환과 글꼴 모양은 결과로 확인한다. |
| 영상 공모 | FFmpeg, ffprobe, Playwright, Chromium 녹화 도구, edge-tts와 faster-whisper를 찾는다. | 온라인 음성과 음성 인식 모델의 상태는 제작 전에 확인한다. |
| 팀 제작 | ComfyUI와 연결한 스튜디오의 모델을 확인한다. 영상에는 FFmpeg와 ffprobe가 필요하다. | 팀 이미지는 설정과 좌석이 허용한 기존 Codex 경로도 확인한다. 실제 GPU 배치는 기존 절차를 따른다. |

실행 기기에 필수 도구가 없고 허용된 다른 경로도 없으면 작업을 만들기 전에 보류한다. 별도의 원화 검수 좌석이 모자란 경우에는 종전처럼 호출 없이 보류 기록을 남긴다. 허용된 작업자가 있어도 접속과 여유 자원은 배치 시점에 다시 확인한다. 사전 점검에서는 작업자에 접속하지 않는다.

설치 확인은 실행 파일이나 패키지 등 구성 파일을 찾았다는 뜻이다. 자체 시험 통과는 격리 환경에서 정해진 시험을 통과했다는 뜻이다. 도구가 연결된 클라이언트의 과거 확인 기록, 검색 후보, 계정 상태와 실제 제작 결과는 구별한다. 외부 서비스를 쓰려면 권한과 공개 가능 범위, 비용을 따로 확인한다.

## 회의 없이 확인하기

저장소 루트에서 다음 명령을 실행한다. 기본 점검은 이 기기에서만 한다. `--server`는 이미 실행 중인 합의부 서버에 작업·산출물·방식만 보낸다. 종료값 0은 점검을 마쳤다는 뜻이며 다른 경로의 확인이 남을 수 있다. 3은 필수 도구 부족, 1은 점검 실패다.

```powershell
python council.py design-tools --task blog --form html
python council.py design-tools --task vlog --mode prepro
python council.py design-tools --task promo --mode prepro --json
python council.py design-tools --task post --form pptx
python council.py design-tools --task general --form svg --server
```

MCP의 `council_kinds`에 아래 인수만 주면 합의부의 준비 상태를 확인한다. HTTP는 `POST /api/design_tools`에 아래 안쪽 객체만 전송한다. HTTP 미리보기에서는 `question`에 선택적으로 설명을 넣을 수 있다. 파일, 경로, 명령, 설정, 설치 요청은 받지 않는다.

```json
{"design_tools":{"design_task":"promo","design_mode":"prepro","design_form":"video"}}
```

`council_ask`와 `POST /api/ask`는 실제 의뢰다. `design_task`를 생략하면 설명에서 작업을 분류한다. 명령줄로 실제 의뢰할 때는 `--design-task`로 지정한다. HTTP 409로 보류된 요청은 응답의 `design_tools.missing`과 `fixes`를 확인한다. 성공한 요청에는 시작 응답, 보고서와 작업 메타데이터에 점검 결과가 남는다.

## 선택 도구 설치와 연결

독립 검수 환경에는 Python 3.13과 uv가 필요하다. 아래 첫 명령만 패키지를 내려받는다. 기존 환경은 덮어쓰지 않는다. 이 환경이 없어도 기본 회의는 가능하다. 공모와 팀 제작에 필요한 기본 패키지는 별도로 `requirements-media.txt`를 참고한다.

```powershell
python tools/design_runtime.py --install
python tools/design_runtime.py --self-test
```

`python tools/design_runtime.py --link-studio <로컬절대경로> --gpu <번호>`로 이미 설치된 스튜디오를 선택한다. 그 아래 `comfyui/main.py`, `comfyui/.venv`의 Python, `comfyui/models`가 필요하다. 이 명령은 프로그램이나 모델을 내려받거나 실행하지 않는다. 개별 설정에 지정한 ComfyUI 위치가 우선한다. 자체 설치 환경과 모델을 따로 관리한다면 기존 설정을 유지한다.

검수 환경은 로컬 홈 아래 `design-tools/v1`에 있다. 로컬 홈은 `MULTIAI_LOCAL_HOME`을 우선하고 Windows에서는 사용자 로컬 앱 데이터의 `MultiAI`, 다른 환경에서는 홈의 `.multiai`를 쓴다. 같은 `design-tools` 폴더의 `studio.json`이 로컬 연결을 담는다. 연결을 해제하려면 이 파일만 다른 이름으로 보관한다. 웹에서는 만들거나 바꿀 수 없다.

## 결과물 대조

아래 예시의 입력 이름은 실제 로컬 파일로 바꾼다. `--review`는 명시한 파일만 함께 읽고 원본이나 편집 파일을 쓰지 않는다. 표지 비율과 메타데이터의 존재, 자막 순서와 겹침, 영상 종료 뒤까지 이어지는 자막, 글꼴에 빠진 문자를 대조한다. 파일명이나 자막 내용은 결과에 넣지 않는다. `ok`는 명령의 실행 성공 여부다. `review_flags`와 세부 수치를 따로 살핀다.

```powershell
python tools/design_runtime.py --review --video draft.mp4 --image cover.png --subtitle captions.srt --font title.ttf
python tools/design_runtime.py --image cover.png
python tools/design_runtime.py --font title.ttf --text "가나다 ABC"
python tools/design_runtime.py --subtitle captions.srt
python tools/design_runtime.py --video draft.mp4
python tools/design_runtime.py --video draft.mp4 --timeline candidates.otio
```

글꼴은 첫 번째 서체의 문자표만 확인한다. 실제 조판, 글자 겹침, 사용 허락은 별도다. 비율은 저장된 영상 크기를 기준으로 하므로 회전과 잘라내기를 확인한다. 메타데이터 표시는 개인정보의 유무를 보증하지 않는다.

마지막 명령만 새 편집 후보 파일을 쓴다. 고정 프레임률과 전체 프레임 수가 확인된 영상만 지원한다. 후보 구간은 편집자가 검토하고 원본을 다시 연결해야 한다. 같은 이름의 파일은 덮어쓰지 않는다.

## 작업 창의 추가 탐색

먼저 실행 기기의 도구와 현재 작업 창의 연결을 확인한다. 기능이 부족할 때만 준비 결과의 `discovery.query`를 도구 목록에서 검색한다. 도구 설명에서 필요한 동작을 확인해 중복을 제외한다. 실제 자료는 검색어에 넣지 않는다. 과거 기록이나 후보만으로 설치와 로그인, 비용 지출을 승인하지 않는다.

선택 파일 `design-tools/client-tools.json`은 최근 30일 이내의 확인 날짜와 고정 목록에 든 이름만 표시한다. 날짜가 지나면 목록을 다시 확인한다. `registered`는 도구 등록을 확인한 경우, `reachable`은 해당 도구에서 준비 응답을 직접 받은 경우만 쓴다. 아래는 형식 예시다. 개인 정보·접속 정보·자산 경로는 저장하지 않는다.

```json
{"checked":"YYYY-MM-DD","clients":{"ocr":"reachable","video":"registered"},"directory":[]}
```
