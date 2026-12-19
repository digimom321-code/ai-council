# Node.js 설치 안내 (회차 5Q · 2026-12-18)

합의부는 Node.js 를 두 곳에서 쓴다 — ①회귀의 화면 `<script>` 구문 검사(`node --check`) ②Remotion 영상 렌더(`tools/remotion_tpl`).
Node 가 없어도 앱·좌석·Design(SVG·HTML·영상·PPT)은 돈다(①은 SKIP 으로 적히고 ②만 못 쓴다).

## 1. 설치 (공식 배포처만)

```
winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
```

- 새 창을 열어 `node --version` · `npm --version` 이 나오면 끝.
- winget 이 없으면 https://nodejs.org 의 LTS 설치 파일(Windows x64 .msi).

## 2. Remotion 틀 준비 (영상 도구를 쓸 기기에서 1회)

틀 원본 = `tools/remotion_tpl`(package.json · src 3개). node_modules 는 저장소·Drive 에 두지 않고 기기 로컬 자리에 깐다:

```
python -X utf8 -c "import council_media as C; print(C.remotion_dir())"     # 깔 자리(기본 %LOCALAPPDATA%\MultiAI\council_media\remotion_tpl · settings.json local_root 로 바꿈)
xcopy /E /I tools\remotion_tpl <위 자리>
cd <위 자리> && npm install
```

- 자리를 바꾸려면 환경 변수 `MULTIAI_REMOTION_DIR`.
- 점검: `python -X utf8 tools/media_doctor.py` → remotion 줄이 「○ · 시험 통과」(2초 렌더).

## 3. 안 될 때

| 증상 | 확인 |
|---|---|
| `node` 를 못 찾음 | 새 창에서 다시(설치 직후 PATH 는 새 창부터) · `where node` |
| `npm install` 이 막힘 | 사내망·프록시 — 다른 망에서 1회 |
| Remotion 렌더 시간 초과 | 첫 실행은 브라우저(Chrome Headless Shell) 내려받기로 오래 걸린다 — 한 번 더 |
