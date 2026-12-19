@echo off
chcp 65001 >nul
rem  UTF-8 re-launch (round 3) - keep every line up to the end of this block ASCII only.
if not "%MULTIAI_UTF8%"=="1" (
  setlocal EnableDelayedExpansion
  set "MULTIAI_UTF8=1"
  cmd /d /c "%~f0" %*
  exit /b !errorlevel!
)
setlocal EnableDelayedExpansion
cd /d %~dp0
title AI 합의부 (MultiAI) - 기동 점검

rem ─── 회차 3: UTF-8 재실행(맨 위 블록) ────────────────────────────────
rem  코드페이지 949 창(한국어 Windows 기본 — 더블클릭)에서 시작하면 chcp 65001 뒤에도 cmd 가 이 파일의
rem  한글이 든 괄호 블록을 잘못 읽어 「else was unexpected at this time」으로 멈춘다(회차 3 실측: 949 시작
rem  3/3 중단 · 65001 시작 3/3 정상). 그래서 chcp 65001 로 바꾼 뒤 같은 창에서 자기 자신을 새 cmd 로 한 번 더
rem  실행한다 — 새 cmd 는 처음부터 UTF-8 로 읽는다. 재실행 블록까지는 반드시 ASCII 만 쓴다.

rem ─── 회차 3: 이 창은 점검·기동만 하고 스스로 닫힌다 ─────────────────
rem  앱은 pythonw(콘솔 없음)로 뒤에서 돌고, 끌 때는 앱 화면 상단 「종료」 버튼을 쓴다.
rem  표준출력·오류는 _state\app.log, 점검 결과는 _state\launch_check.txt(앱 하단 상태줄에 표시).

rem ─── pwm 실행 경로 ────────────────────────────────────────────────
rem  시스템 Python 3.14 미지원 탓에 pwm 은 3.13 전용 가상환경에 설치한다.
rem  기기마다 경로가 다르므로 환경변수 PWM_EXE 로 덮어쓸 수 있다.
if not defined PWM_EXE set "PWM_EXE=%USERPROFILE%\pwmenv\Scripts\pwm.exe"
if not exist "_state" mkdir "_state"
set "LC=_state\launch_check.txt"

rem ─── 포트 = settings.json port(없으면 8787) · 환경 변수 MULTIAI_PORT 가 앞선다 ───
set "PORT=8787"
for /f "usebackq delims=" %%p in (`python -c "import multiai_settings as S;print(S.port())" 2^>nul`) do set "PORT=%%p"

rem ─── [중복 기동 방지] 포트에 이미 이 앱이 떠 있으면 브라우저만 연다 ───
netstat -ano | findstr /r /c:":!PORT! .*LISTENING" >nul
if not errorlevel 1 (
  curl -s --max-time 3 http://127.0.0.1:!PORT!/api/ping 2>nul | findstr /c:"multiai" >nul
  if not errorlevel 1 (
    echo  AI 합의부가 이미 실행 중입니다 - 브라우저만 엽니다.
    start "" "http://127.0.0.1:!PORT!"
    ping -n 3 127.0.0.1 >nul
    exit /b 0
  )
  echo  [X ] !PORT! 포트를 다른 프로그램이 쓰고 있습니다 - 그 프로그램을 끈 뒤 다시 실행하십시오.
  echo       확인: cmd 창에서  netstat -ano ^| findstr !PORT!
  pause
  exit /b 1
)

echo ============================================================
echo  AI 합의부 — 기동 점검
echo ============================================================
type nul > "%LC%"

rem ─── [0] git 동기화 (이 폴더는 Drive 밖 — 기기 간 반영은 git 으로) ──
where git >nul 2>nul
if errorlevel 1 (
  echo   [주의] git 미설치 — 동기화를 건너뜁니다.
) else (
  if exist ".git" (
    echo   [git] 원격 변경 내려받는 중...
    rem 자격증명이 없으면 창이 떠서 멈춘다 — 물어보지 말고 바로 실패하게 한다.
    set "GIT_TERMINAL_PROMPT=0"
    set "GCM_INTERACTIVE=never"
    git pull --ff-only
    if errorlevel 1 (
      echo   [주의] git pull 실패 - 로컬 상태로 계속 진행합니다.
      echo         원인 확인은 cmd 창에서  git pull
      (echo X git pull 실패 - 로컬 상태로 계속)>>"%LC%"
    ) else (
      (echo OK git 동기화)>>"%LC%"
    )
    set "GIT_TERMINAL_PROMPT="
    set "GCM_INTERACTIVE="
  ) else (
    echo   [주의] git 저장소가 아닙니다 — 동기화를 건너뜁니다.
  )
)
echo.
echo  ── 4엔진 로그인 상태 ───────────────────────────────────────
echo.

rem ─── [1] Claude (설정 파일) ───────────────────────────────────────
if exist "%USERPROFILE%\.claude\.credentials.json" (
  echo   [OK] Claude       설정 파일 있음 - 답변이 "OAuth session expired" 면 claude 실행 후 /login
  (echo OK Claude 설정 파일 있음)>>"%LC%"
) else (
  echo   [X ] Claude       미로그인   ^>^>  claude   실행 후  /login
  (echo X Claude 미로그인 - claude 실행 후 /login)>>"%LC%"
)

rem ─── [2] ChatGPT / Codex (codex login status) ─────────────────────
where codex >nul 2>nul
if errorlevel 1 (
  echo   [X ] ChatGPT      codex 미설치  ^>^>  npm install -g @openai/codex
  (echo X ChatGPT codex 미설치)>>"%LC%"
) else (
  set "CODEXST="
  for /f "usebackq delims=" %%i in (`codex login status 2^>^&1`) do (
    if not defined CODEXST set "CODEXST=%%i"
  )
  echo !CODEXST! | findstr /i "Logged in" >nul
  if errorlevel 1 (
    echo   [X ] ChatGPT      미로그인   ^>^>  codex    실행 후  Sign in with ChatGPT
    (echo X ChatGPT 미로그인 - codex 실행 후 Sign in with ChatGPT)>>"%LC%"
  ) else (
    echo   [OK] ChatGPT      !CODEXST!
    (echo OK ChatGPT !CODEXST!)>>"%LC%"
  )
)

rem ─── [3] Gemini / Antigravity (설정 파일) ─────────────────────────
rem  주의 - 괄호 블록 안에서 리디렉션을 앞에 둔 한글 echo 줄은 cmd(UTF-8)가 쪼개 엉뚱한 명령을 실행한다
rem         (회차 3 실측 - 'ni' 'ini' is not recognized). 점검 기록은 반드시 (echo 내용)>>파일 꼴로 쓴다
where agy >nul 2>nul
if errorlevel 1 (
  echo   [X ] Gemini       agy 미설치   ^>^>  curl -fsSL https://antigravity.google/cli/install.cmd -o install.cmd ^&^& install.cmd
  (echo X Gemini agy 미설치)>>"%LC%"
) else (
  if exist "%USERPROFILE%\.gemini\antigravity-cli\settings.json" (
    echo   [OK] Gemini       로그인됨 - 한도 소진 여부는 첫 질의에서 확인됨
    (echo OK Gemini 로그인됨 - agy 한도는 웹/앱과 별도)>>"%LC%"
  ) else (
    echo   [X ] Gemini       미로그인   ^>^>  agy      실행 후 Google 로그인
    (echo X Gemini 미로그인 - agy 실행 후 Google 로그인)>>"%LC%"
  )
)

rem ─── [4] Perplexity / pwm (pwm login --check) ─────────────────────
set "PWMOK="
if not exist "%PWM_EXE%" (
  echo   [X ] Perplexity   pwm 미설치   ^>^>  py -3.13 -m venv "%USERPROFILE%\pwmenv"
  echo                                  "%USERPROFILE%\pwmenv\Scripts\pip" install perplexity-web-mcp-cli==0.14.13
  (echo X Perplexity pwm 미설치)>>"%LC%"
) else (
  set "PWMST="
  set "PWMSUBLN="
  set "PWMSUB="
  rem  첫 줄 = 로그인 상태, 표의 Subscription 줄 = 구독 등급. 메일 주소 줄은 출력하지 않는다.
  for /f "usebackq delims=" %%i in (`""%PWM_EXE%" login --check" 2^>^&1`) do (
    if not defined PWMST set "PWMST=%%i"
    set "PWMLN=%%i"
    if not "!PWMLN:Subscription=!"=="!PWMLN!" set "PWMSUBLN=!PWMLN!"
  )
  if defined PWMSUBLN (
    if not "!PWMSUBLN:Max=!"=="!PWMSUBLN!" set "PWMSUB=Max"
    if not "!PWMSUBLN:Pro=!"=="!PWMSUBLN!" set "PWMSUB=Pro"
    if not "!PWMSUBLN:Free=!"=="!PWMSUBLN!" set "PWMSUB=Free"
  )
  if not defined PWMSUB set "PWMSUB=등급 미확인"
  rem  줄 머리 일치 /b - 미로그인 문구 Not authenticated 도 같은 낱말을 포함하므로 포함 검색이면 오판한다
  rem  회차 4A: login --check 는 네트워크 조회다 - 회선이 끊기면 토큰이 멀쩡해도 Token expired or invalid 가 나온다
  rem  (9/30 13:35 재기동 - pwm api 가 뜨지 않았다). 그래서 로그인 확인 결과와 무관하게 pwm api 는 띄운다.
  echo !PWMST! | findstr /i /b /c:"Authenticated" >nul
  if errorlevel 1 (
    echo !PWMST! | findstr /i /c:"expired or invalid" >nul
    if errorlevel 1 (
      echo   [X ] Perplexity   미로그인 - 아래 순서로 로그인
      echo         1. "%PWM_EXE%" login --email ^<Perplexity 이메일^>
      echo         2. 인증코드 6자리 확인 - 메일 또는 계정 판매처 페이지
      echo         3. "%PWM_EXE%" login --email ^<Perplexity 이메일^> --code ^<인증코드^>
      (echo X Perplexity 미로그인 - pwm login 필요)>>"%LC%"
    ) else (
      echo   [X ] Perplexity   로그인 확인 실패 - 토큰 만료 또는 네트워크 끊김. pwm api 는 띄웁니다
      echo         인터넷이 되는데도 이 줄이 뜨면 토큰 만료 - 위 순서로 pwm login
      (echo X Perplexity 로그인 확인 실패 - 토큰 만료 또는 네트워크 끊김, pwm api 는 띄움)>>"%LC%"
    )
  ) else (
    echo   [OK] Perplexity   !PWMST! - !PWMSUB!   ^(토큰 수명 약 30일 — 403 이면 재로그인^)
    (echo OK Perplexity !PWMST! - !PWMSUB!)>>"%LC%"
  )
  set "PWMOK=1"
)
echo.

rem ─── [5] pwm api 로컬 서버 — 회차 3: 앱이 창 없이 띄운다(--start-pwm) ─────
rem  앱이 PID 를 기억해 「종료」 버튼으로 함께 끈다. 8080 이 이미 떠 있으면 앱이 건드리지 않는다.
rem  회차 4A: pwm 이 설치돼 있으면 로그인 확인 결과와 무관하게 띄운다. 그래도 꺼져 있으면 첫 Perplexity 질의가 띄운다.
set "APPARGS=--log"
if defined PWMOK (
  set "APPARGS=--log --start-pwm"
) else (
  echo   [주의] pwm 미설치 - Perplexity 좌석은 비활성 상태로 시작합니다.
)

rem ─── [6] 파이썬 패키지 ────────────────────────────────────────────
python -c "import flask" 2>nul || pip install flask
python -c "import winpty" 2>nul || pip install pywinpty

rem ─── [7] 시스템 문서 Drive 사본(단방향 · 변경분만) — 실패해도 기동은 계속 ─────
if exist "sync_docs.py" python sync_docs.py --quiet --launch-check "%LC%"

rem ─── [8] 앱 기동 — pythonw(콘솔 없음). 같은 설치본의 python 옆 pythonw 를 쓴다 ─────
python -m py_compile multi_ai_app.py 2>"_state\app_boot.log"
if errorlevel 1 (
  echo   [X ] multi_ai_app.py 구문 오류 - 앱을 띄우지 못했습니다:
  type "_state\app_boot.log"
  pause
  exit /b 1
)
set "PYEXE="
for /f "usebackq delims=" %%p in (`python -c "import sys;print(sys.executable)"`) do set "PYEXE=%%p"
set "PYW=!PYEXE:python.exe=pythonw.exe!"
echo ============================================================
if exist "!PYW!" (
  echo   앱을 창 없이 띄웁니다 - 끌 때는 앱 화면 위쪽 「종료」 버튼.
  start "" "!PYW!" multi_ai_app.py !APPARGS!
) else (
  echo   [주의] pythonw 를 찾지 못해 최소화 콘솔 창으로 띄웁니다 - 그 창을 닫으면 앱이 꺼집니다.
  start "AI 합의부 (앱)" /min python multi_ai_app.py !APPARGS!
)

rem ─── [9] 기동 확인 — 뜨면 이 창은 닫히고, 못 뜨면 app.log 끝 30줄을 보여 주고 멈춘다 ─────
rem  1초 대기는 ping 으로 한다 — timeout 은 입력이 리디렉션되면 곧바로 실패한다(회차 3 실측).
rem  포트가 열렸는지는 netstat 로 먼저 본다 — 닫힌 포트에 curl 을 대면 매번 약 2초씩 기다린다(실측 2.1초).
set "UP="
for /l %%i in (1,1,30) do (
  if not defined UP (
    ping -n 2 127.0.0.1 >nul
    netstat -ano | findstr /r /c:":!PORT! .*LISTENING" >nul && (
      curl -s --max-time 3 http://127.0.0.1:!PORT!/api/ping 2>nul | findstr /c:"multiai" >nul && set "UP=1"
    )
  )
)
if defined UP (
  echo   [OK] 앱이 떴습니다 - 브라우저가 열립니다. 이 창은 곧 닫힙니다.
  ping -n 3 127.0.0.1 >nul
  exit /b 0
)
echo   [X ] 30초 안에 앱이 뜨지 않았습니다. _state\app.log 끝 30줄:
echo ------------------------------------------------------------
if exist "_state\app.log" (
  powershell -NoProfile -Command "Get-Content -Tail 30 -Encoding UTF8 '_state\app.log'"
) else (
  echo   app.log 가 없습니다 - pythonw 가 시작되지 못했을 수 있습니다.
)
echo ------------------------------------------------------------
pause
exit /b 1
