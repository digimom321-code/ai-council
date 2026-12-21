# 합의부 Review로 원고 심사하기

논문이나 보고서의 **전체적인 총평**을 먼저 읽고 **우선 확인할 곳**에서 문단별 수정 의견으로 이동할 수 있습니다. 원고는 자동으로 바뀌지 않습니다.

## 화면에서 시작하기

1. 화면 상단의 **Review**를 누르고 심사 깊이와 호출 한도를 정합니다.
2. 분야를 고릅니다. 판결문 표본을 분석한 논문이라면 **법학·규정**과 **실증·통계**를 함께 고를 수 있습니다.
3. 원고를 붙여 넣거나 **TXT·MD 열기**로 UTF-8 파일을 읽습니다. 빈 줄을 기준으로 문단 번호가 붙습니다. 별도로 검토할 점에 “결론이 표본 밖의 대상에도 적용된다고 단정하는지 봐 주세요”처럼 적을 수 있습니다.
4. **심사자별 엔진**을 열면 역할별 담당자와 후속 의견 분량을 조정할 수 있습니다. **자세히 → 모델 · 사고**에서 엔진별 설정을 확인합니다.
5. **전송 전 확인**을 누르면 설정된 합의부 서버가 보낼 글과 호출 수를 계산합니다. 각 단계를 펼쳐 역할 지시문과 원고를 확인합니다. 후속 단계에서는 아직 나오지 않은 앞선 심사자의 의견이 정해진 한도 안에서 추가됩니다.
6. 확인란에 표시하고 **심사 시작**을 누르면 선택한 엔진으로 보냅니다. 취소하거나 내용을 바꾸면 다시 확인해야 합니다.

일반 질문과 원고는 입력 칸을 분리해서 보관합니다. 이전 질문, 다른 첨부 파일, 작업 폴더, 이전 심사 결과를 자동으로 전달하지 않습니다. 파일을 열 때 브라우저가 파일의 글을 읽습니다. **전송 전 확인** 때 원고와 추가 요청이 서버로 전달됩니다. 원격 서버를 쓴다면 주소와 전송 범위를 먼저 확인하세요.

## 어느 정도로 볼까

| 깊이 | 좌석 호출 | 검토 내용 |
|---|---:|---|
| 간단 | 1회 | 한 관점의 예비검토입니다. 합의나 이견을 판단하지 않습니다. |
| 표준 | 3회 | 논증과 구성, 근거와 방법을 각자 읽습니다. 마지막 심사자가 원고와 두 의견을 대조해 총평을 작성합니다. |
| 심층 | 5회 | 독립 심사에 반례와 대안을 더합니다. 반론 재검토를 거친 뒤 총평을 작성합니다. |

각 독립 심사자는 선택한 원고와 추가 요청을 받습니다. 다른 심사자의 의견은 반론 재검토와 종합에서만 공유합니다. 합의부 앱은 Perplexity를 한 자리 이상 포함합니다. 화면의 간단 검토는 Perplexity 한 자리입니다. 같은 엔진의 반복 의견만으로는 일치로 표시하지 않습니다.

**분량과 비용**을 줄이려면 원고의 범위를 좁히거나 깊이를 낮추세요. 후속 검토에 보내는 한도를 심사자별 2,400자에서 13,024자 사이로 지정할 수 있습니다. 긴 의견은 구절, 총평, 이유 순으로 필요한 만큼 줄입니다. 의견 번호는 남기고 화면에 축약 사실을 알립니다. 결과에서 원래 의견을 읽을 수 있습니다.

호출 수는 합의부가 엔진에 요청하는 횟수입니다. 미리보기에 표시하는 글자 수는 지시문과 원고, 직렬화한 의견의 분량입니다. 엔진 내부의 추가 처리, 출력 토큰, 요금제별 실제 차감량은 달라질 수 있습니다. 합의부는 심사 중 실패한 요청을 재시도하거나 다음 계정으로 넘기지 않습니다. 중단하면 이미 실행한 호출은 취소되지 않을 수 있습니다.

## 결과 읽기

- **총평**에서 원고의 강점, 가장 큰 문제, 먼저 살펴볼 곳을 봅니다. 간단 검토는 예비검토로 표시합니다.
- **우선 확인할 곳**의 항목을 누르면 수정 전 구절, 수정안, 수정 이유와 해당 심사자가 보입니다.
- **같은 수정안**은 두 개 이상의 서로 다른 엔진이 독립 심사에서 같은 원문에 같은 대체 문구를 제안한 경우입니다. 출처 확인이나 사실 확정의 근거로 삼을 수는 없습니다.
- **이견**에는 같은 구절을 다르게 고치자는 의견과 수정 범위가 겹치는 의견이 표시됩니다. 범위가 겹쳐도 의미가 양립할 수 있으니 의견 번호를 눌러 사유를 비교하세요.
- **직접 확인**은 구절을 한 곳으로 특정하지 못하거나 수치, 단위, 일부 출처 표지의 변경 등이 감지된 경우입니다. 탐지에도 한계가 있습니다. 판례, 쪽수, 통계 수치와 서지사항은 해당 자료 원문을 대조하세요.
- **심사자별 의견**에서 개별 총평과 실패한 단계를 확인합니다. 세부 수정사항은 심사자, 우선순위, 이견, 구절로 좁혀 볼 수 있습니다.

**지난 기록**에서 다시 열거나 Markdown, 텍스트, 인쇄용 화면으로 내보낼 수 있습니다. 선택한 글을 인용한 의견과 엔진 응답이 합의부 기록에 저장될 수 있고 앱에 설정한 저장·복사 위치도 적용됩니다. 이 기능은 법률 모의재판의 자동 가명화를 적용하지 않습니다. 가명 처리가 필요한 원고는 먼저 사본을 준비하세요.

## 명령줄에서 확인하기

아래는 PowerShell에서 짧은 예시 원고로 미리보기만 받는 명령입니다. 기존 앱이 꺼져 있다면 명령줄이 설정된 로컬 서버를 시작할 수 있습니다.

```powershell
$review = @('ask', '--kind', 'review', '--review-depth', 'standard',
            '--review-field', 'law', '--review-field', 'empirical',
            '--review-limit', '3', '--review-brief-limit', '3800',
            '-q', '이 연구는 공개된 기록을 검토했다. 결과는 모든 기록에 적용된다.')
$plan = python -X utf8 council.py @review --review-preview | ConvertFrom-Json
$plan | Select-Object calls, chars, input_chars, max_input_chars, warning
$plan.roles | Format-List role, engine, model, effort, max_chars, prompt
```

내용을 보고 실제 엔진에 보내기로 한 경우에만 다음 명령을 별도로 실행합니다. 설정과 원고는 그대로 유지합니다.

```powershell
python -X utf8 council.py @review --review-proof $plan.proof --review-confirmed --wait
```

긴 원고는 `-q` 대신 `--review-stdin`으로 표준 입력을 사용합니다. 문단 번호를 보존하려면 `--review-paragraphs -`로 JSON 배열을 표준 입력에서 받고 `-q`에 추가 검토 요청을 씁니다. 실행할 때에도 같은 내용을 입력합니다. `--wait` 없이 실행하면 기존 명령줄 규약대로 작업 ID와 진행 중 코드 2를 돌려줍니다. `python -X utf8 council.py result <id>`로 결과를 확인합니다.

## 앱 API와 MCP

미리보기는 `POST /api/review/preview` 또는 MCP의 `council_ask`를 사용합니다. MCP에서 `kind=review`이고 확인값이 없으면 미리보기만 받습니다. 첨부, 폴더, 이전 작업 링크는 받지 않습니다.

```json
{
  "kind": "review",
  "question": "자료의 범위와 결론이 맞는지 검토해 주세요.",
  "review_depth": "standard",
  "review_fields": ["law", "empirical"],
  "review_limit": 3,
  "review_brief_limit": 3800,
  "review_engines": ["codex", "pplx", "claude"],
  "review_paragraphs": [
    {"paragraph": 3, "text": "공개 청구가 접수된 자료만 수집했다."},
    {"paragraph": 7, "text": "결론은 모든 기록에 적용된다."}
  ]
}
```

- 번호는 오름차순의 양의 정수입니다. 한 번에 200문단, 본문 합계 30,000자, 추가 요청 2,000자까지입니다. 입력 상한을 넘기면 직접 범위를 줄여 주세요. `review_paragraphs`가 없으면 `question`을 원고로 씁니다.
- `review_depth`는 `quick`, `standard` 또는 `deep`입니다. 각각 1회, 3회, 5회입니다. `review_engines`를 지정할 때에는 호출 순서대로 엔진을 하나씩 나열합니다. `seat_cfg`로 모델과 사고 수준을 지정할 수 있습니다.
- 분야는 `general`, `humanities`, `law`, `empirical`, `science`, `interdisciplinary` 중에서 선택합니다.
- 응답의 `roles`에 단계별 역할, 프롬프트, `max_chars`가 있습니다. 사용자가 확인하면 같은 본문에 `review_proof`로 받은 `proof`를 넣고 `review_confirmed`를 `true`로 추가해 `POST /api/ask` 또는 같은 `council_ask`로 실행합니다. MCP 전용 `review_preview`가 있었다면 실행 요청에서 뺍니다.
- 확인표는 발급한 서버 프로세스에서 한 번만 유효합니다. 30분을 넘기거나 서버가 재시작되거나 보관 한도에 따라 정리된 경우 다시 미리보기합니다. 서로 다른 창에서 같은 원고로 미리보기해도 확인표가 다릅니다.
- 진행은 `GET /api/status/<id>`, 중단은 `POST /api/cancel/<id>`, 결과는 `GET /api/result/<id>`입니다. MCP는 `council_status`와 `council_result`를 씁니다. `review.complete`와 `review.errors`를 함께 보세요. 개별 의견이 두 건 미만이면 표준과 심층의 후속 단계는 생략합니다.

## 다른 프로그램에서 사용하기

표준 라이브러리만 사용하는 `council_review.py`는 파일을 읽거나 엔진을 직접 실행하지 않습니다. 호스트가 전송, 사용자 확인, 호출 제한과 저장을 담당합니다. 합의부 서버의 일회용 확인표는 호스트가 직접 호출하는 순수 함수와는 별도로 관리됩니다.

```python
from council_review import preview, run

request = {"question": "연구 대상과 결론의 범위가 다르다.", "review_depth": "quick",
           "review_engines": ["example"]}
plan = preview(request)

# 모의 함수입니다. 실제 앱에서는 사용자가 plan을 보고 확인한 뒤에만 실행합니다.
def example(step, prompt):
    return {"summary": "연구 대상의 선정 기준을 함께 설명해 주세요.", "items": []}

result = run(dict(request, review_proof=plan["proof"], review_confirmed=True), example)
assert result["complete"] and result["preliminary"]
```

`invoke(step, prompt)`에 해당하는 함수는 호출당 JSON 객체 또는 JSON 문자열 하나를 반환합니다. 호출자는 `prompt` 인수를 그대로 씁니다. 후속 단계에서는 이 인수에 앞선 심사자의 의견이 추가됩니다. `step["prompt"]`에는 고정 부분만 있습니다. 모델과 설정을 외부에서 관리한다면 `review_scope`에 비밀값을 제외한 편성 정보를 넣어 미리보기와 실행 사이의 변경을 확인합니다.

`progress(event)`와 `stopped()`를 지정해 진행을 받거나 다음 호출을 중단할 수 있습니다. `review.items`의 `reader`는 `roles`와 `opinions`의 0부터 시작하는 위치입니다. `before`가 해당 문단에 한 번만 등장할 때 `anchored`가 참이며 `start`는 유니코드 코드 포인트 기준입니다. `agreement`, `disagreement`, `links`는 원고에서 위치를 확인한 세부 의견을 대조해 계산합니다.

## 실제 엔진 없이 검사하기

앱 의존성을 설치한 저장소 루트에서 다음 명령을 사용합니다. 첫 검사는 모의 심사자와 프로세스 내 테스트 클라이언트를 사용합니다. 두 번째 검사는 Playwright와 Chromium이 준비된 환경에서 임시 프로필과 모의 응답을 사용합니다.

```powershell
python -B -X utf8 tests/test_review.py
python -B -X utf8 tests/test_review_ui.py
```
