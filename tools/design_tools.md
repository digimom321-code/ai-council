# Design 도구 준비

화면에서 **Design**을 고르면 선택한 산출물과 방식에 맞는 도구를 보여 준다. 이때 설명과 첨부 자료는 전송하지 않는다. **입력 내용으로 점검**을 누르면 선택 항목과 설명을 합의부 서버에서 함께 살핀다. 입력을 바꾸면 이전 판정을 지우고, 실제 요청을 보낼 때 서버가 다시 점검한다.

도구 점검은 회의나 생성, 결제, 게시를 시작하지 않는다. **질의 개시**는 선택한 방식에 따른 실제 의뢰다. 영상의 구상만 검토하려면 **영상 기획만**을 고른다. 홍보 영상과 촬영 편집 등 도구 추천 기준을 바꿔도 제작 방식은 바뀌지 않는다.

## 영상 수정 의견을 점검하는 방법

**Design → 영상 기획만 → 입력 내용으로 점검**에서 **기획 검토**와 **실물 시사**를 오가며 확인한다. 앞쪽은 글로 정할 수 있는 내용이고 뒤쪽은 재생하거나 들어야 판단할 내용이다. 점검 화면에는 해당하는 질문만 나온다. 단계 버튼은 같은 결과의 표시만 바꾼다.

수정안은 **수정안 재심**을 고르고 기준판, 바꿀 대상, 남길 것과 뺄 것을 적는다. 짧은 답은 직전 질문과 함께 적는다. 예를 들어 「직전 문답은 문이 닫힐 때 나는 소리에 관한 것이었다. 최신 의견은 그 소리만 조금 키우고 대사와 문이 닫히는 속도는 유지하는 것이다」처럼 범위를 밝힌다. 앞 대화나 다른 작업의 파일은 자동으로 불러오지 않는다.

다음 명령은 이 기기에서 점검만 한다.

```powershell
python council.py design-tools --task promo --mode prepro --phase review --aspect 9:16 -q "도입의 3차원 표시는 흐리게 한다. 문이 닫히는 동작과 효과음은 맞춘다."
```

`--phase`는 기획 전용이다. `--aspect`는 기획 또는 명시적인 팀 영상에서 쓴다. 서버 점검용 `--server`는 설명·단계·비율을 받지 않는다. 웹에서 **입력 내용으로 점검**을 누르면 합의부 서버로 선택값과 설명만 보낸다. 작성자 명단·공개 조사어·첨부는 보내지 않는다. `--json`의 `review_points`는 기획 질문, `screening_points`는 시사 질문 목록이다. 팀 영상에서는 시사 질문만 표시한다.

| 검토할 때 | 근거를 남기는 방법 |
|---|---|
| 기획과 재심 | 최신 정정이 바꾼 범위를 짚는다. 비유에서 원하는 속성, 문구 후보와 확정한 부분, 선호 길이와 상한을 나눈다. 기획의 감독·채택안 작성자 또는 재심에서 지정한 작성자를 제외하고 독립 검토한다. |
| 화면과 동작 | 같은 행동의 전후를 찾는다. 인물과 물체가 각각 움직였는지, 밝기나 카메라만 변했는지 구별한다. 보통 크기에서 시선·경계·가림·지속 시간을 보고 보정 전후에는 선과 질감도 대조한다. |
| 소리와 반응 | 소리만 들을 때와 대사에 섞일 때를 비교한다. 단독 음원이 없으면 따로 표시한다. 시점이 맞아도 반응 폭이나 음량이 부족할 수 있다. |
| 수정판 시사 | 두 판의 순서를 가려 비교하고 판별 시각과 득실을 적는다. 편집이 달라지면 같은 행동의 시각도 달라질 수 있다. 고친 판을 쓰면 다시 시사한다. |

기획 회의의 `preproduction.json`에는 항목별 질문과 독립 검토자의 `review_evidence`, 이후 쓸 `screening_points`가 남는다. 아직 시사한 결과는 없다. 별도 팀 제작은 그 요청의 설명과 비율에서 같은 기준을 고른다. 앞 회의의 결론이나 승인을 넘겨받지 않는다.

팀 제작의 `gallery.json`에서 `screen`은 현재 판, `first_screen`은 판이 바뀐 경우의 이전 시사다. 각 판의 `screening_evidence`에는 검토자별 항목, 판단, 근거와 시각이 남는다. 재생·청취 기록은 검토자의 진술이다. 필요한 기록이나 유효한 시각이 없는 긍정 답변은 미확인으로 남긴다. 저해상도 미리보기로 원본 화질을 확정하지 않는다. 구체적인 수정 의견은 평균에 묻히지 않으며 그 의견만으로 추가 제작을 요청하지 않는다. `duel.reasons`에는 두 판을 견준 사유가 남는다.

문장 표현에 따라 추천 항목이 빠지거나 더 붙을 수 있다. 항목을 고르는 일은 제안·제작·게시 승인을 바꾸지 않는다. 실제 비용은 조회·주문·차감 기록을 구별해 확인한다.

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
