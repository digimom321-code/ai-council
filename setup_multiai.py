#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
setup_multiai.py — 새 PC에 AI 합의부 환경을 준비한다
=====================================================
하는 일
  1) 사전 점검: python / node / npm
  2) 파이썬 패키지: flask, pywinpty
  3) Codex CLI 설치 (npm)
  4) Antigravity CLI(agy) 설치 여부 확인 및 안내
  5) MCP 설정 주입
       - Codex : ~/.codex/config.toml 에 korean-law·kordoc 블록만 '추가'
                 (기기별 경로가 든 기존 내용은 건드리지 않음)
       - agy   : ~/.gemini/config/mcp_config.json 및
                 ~/.gemini/antigravity-cli/mcp_config.json 에 병합
  6) 남은 수동 작업(로그인) 안내

실행:  MultiAI 폴더에서  python setup_multiai.py
        (또는 setup_multiai.cmd 더블클릭)
"""

import json
import os
import time
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HOME = os.path.expanduser("~")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import multiai_settings as S        # noqa: E402  기기별 설정(settings.json · 견본 settings.example.json)

VAULT = S.vault()                   # 자료 폴더(선택) — settings.json vault
# korean-law MCP 래퍼(선택) — settings.json 의 korean_law_mcp 에 파이썬 파일 경로를 두면 Codex·agy 에 등록한다.
KOREAN_LAW = S.expand(S.get("korean_law_mcp", ""))

MCP = {"kordoc": {"command": "npx", "args": ["-y", "kordoc", "mcp"]}}
if KOREAN_LAW and os.path.isfile(KOREAN_LAW):
    MCP = {"korean-law": {"command": "python", "args": [KOREAN_LAW]}, **MCP}
OK, WARN, BAD = "  [OK]", "  [!]", "  [X]"


def run(cmd, quiet=False):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        if not quiet and r.returncode != 0:
            print(f"      {(r.stderr or r.stdout or '').strip()[:300]}")
        return r.returncode == 0, (r.stdout or "").strip()
    except Exception as e:
        return False, str(e)


def have(name):
    return shutil.which(name) is not None


# ------------------------------------------------------------------ 1. 사전 점검
def step_prereq():
    print("\n[1/6] 사전 점검")
    ok = True
    print(f"{OK} python {sys.version.split()[0]}")
    for name, install in (("node", "winget install OpenJS.NodeJS.LTS"),
                          ("npm", "(node 설치에 포함)")):
        if have(name):
            print(f"{OK} {name}")
        else:
            print(f"{BAD} {name} 없음 → {install}")
            ok = False
    print(f"{OK} 설정 파일 {S.path()}" if os.path.isfile(S.path())
          else f"{WARN} 설정 파일 없음 — settings.example.json 을 settings.json 으로 복사해 고치면 된다(없어도 단독 모드로 돈다)")
    if VAULT:
        print(f"{OK if os.path.isdir(VAULT) else WARN} 자료 폴더 {VAULT}")
    if KOREAN_LAW and not os.path.isfile(KOREAN_LAW):
        print(f"{WARN} korean-law 래퍼 없음: {KOREAN_LAW}")
    return ok


# ------------------------------------------------------------------ 2~4. 설치
def step_pip():
    print("\n[2/6] 파이썬 패키지")
    for pkg in ("flask", "pywinpty"):
        mod = "winpty" if pkg == "pywinpty" else pkg
        try:
            __import__(mod)
            print(f"{OK} {pkg} (이미 설치)")
            continue
        except ImportError:
            pass
        if pkg == "pywinpty" and os.name != "nt":
            print(f"{OK} {pkg} 건너뜀 (Windows 전용)")
            continue
        print(f"      {pkg} 설치 중…")
        ok, _ = run(f'"{sys.executable}" -m pip install {pkg} --quiet')
        print(f"{OK if ok else WARN} {pkg}")


def step_codex():
    print("\n[3/6] Codex CLI (ChatGPT)")
    if have("codex"):
        print(f"{OK} 이미 설치됨")
        return
    print("      npm으로 설치 중… (1~3분)")
    ok, _ = run("npm install -g @openai/codex")
    print(f"{OK if ok else BAD} codex" + ("" if ok else " — 수동: npm install -g @openai/codex"))


def step_agy():
    print("\n[4/6] Antigravity CLI (Gemini)")
    if have("agy"):
        print(f"{OK} 이미 설치됨")
        return
    print(f"{WARN} 미설치 — cmd 창에서 아래 한 줄을 실행한 뒤 창을 새로 여세요:")
    print("      curl -fsSL https://antigravity.google/cli/install.cmd "
          "-o install.cmd && install.cmd && del install.cmd")


# ------------------------------------------------------------------ 5. MCP 설정
def step_codex_config():
    print("\n[5/6] MCP 설정 — Codex")
    # 회차 5Q — 회차·자동 설치는 사용자 config.toml 을 고치지 않는다(새PC 사건: setup 이 MCP 블록을 덧붙임 → 원복 · 옛 .bak 덮임).
    #   건너뛰기 = 인자 --no-codex-config 또는 환경 변수 MULTIAI_SETUP_CODEX_CONFIG=0 · 백업은 시각 붙은 새 파일(옛 백업을 덮지 않는다).
    if "--no-codex-config" in sys.argv or os.environ.get("MULTIAI_SETUP_CODEX_CONFIG") == "0":
        print(f"{OK} 건너뜀(--no-codex-config) — ~/.codex/config.toml 무변경 · 필요하면 사람이 codex mcp add 로 등록")
        return
    path = os.path.join(HOME, ".codex", "config.toml")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as fh:
            body = fh.read()
        _bak = path + ".bak_" + time.strftime("%Y%m%d_%H%M%S")          # 회차 5Q — 옛 백업을 덮지 않는다
        shutil.copy2(path, _bak)
        print(f"{OK} 기존 설정 백업: {os.path.basename(_bak)}")
    added = []
    for name, spec in MCP.items():
        if f"[mcp_servers.{name}]" in body:
            print(f"{OK} {name} (이미 등록됨)")
            continue
        args = ", ".join("'" + a + "'" for a in spec["args"])
        block = (f"\n[mcp_servers.{name}]\n"
                 f'command = "{spec["command"]}"\n'
                 f"args = [{args}]\n"
                 f"startup_timeout_sec = 120\n")
        body = body.rstrip() + "\n" + block
        added.append(name)
    if added:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        print(f"{OK} 추가: {', '.join(added)}")
    print(f"      확인 명령:  codex mcp list")


def step_agy_config():
    print("\n[6/6] MCP 설정 — agy")
    targets = [os.path.join(HOME, ".gemini", "config", "mcp_config.json"),
               os.path.join(HOME, ".gemini", "antigravity-cli", "mcp_config.json")]
    for path in targets:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        cfg = {}
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8-sig") as fh:
                    cfg = json.load(fh)
                shutil.copy2(path, path + ".bak")
            except Exception:
                cfg = {}
        servers = cfg.get("mcpServers") or {}
        for name, spec in MCP.items():
            servers.setdefault(name, dict(spec, timeout=120000))
        cfg["mcpServers"] = servers
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        print(f"{OK} {path}")
    print("      확인 방법:  agy 실행 → /mcp")


# ------------------------------------------------------------------ 마무리
def finish():
    print("\n" + "=" * 62)
    print("남은 수동 작업 — 로그인은 기기마다 새로 해야 합니다")
    print("=" * 62)
    # pwm(Perplexity Web MCP CLI)은 시스템 Python 3.14를 지원하지 않아
    # 3.13 전용 가상환경에 따로 설치한다. 그래서 PATH에 잡히지 않으며,
    # 경로는 기기마다 다르므로 환경변수 PWM_EXE 로 덮어쓸 수 있다.
    pwmenv = os.path.join(HOME, "pwmenv")
    pwm = os.environ.get("PWM_EXE") or os.path.join(pwmenv, "Scripts", "pwm.exe")

    rows = [
        ("Claude", "claude", "→ /login → 브라우저 로그인 → /exit"),
        ("ChatGPT", "codex", "→ Sign in with ChatGPT → 로그인 → Ctrl+C"),
        ("Gemini", "agy", "→ Google 로그인 → /model에서 Pro 선택 → /quit"),
    ]
    for label, cmd, how in rows:
        mark = OK if have(cmd) else BAD
        print(f"{mark} {label:8s}  {cmd:8s} {how}")

    has_pwm = os.path.isfile(pwm)
    print(f"{OK if has_pwm else BAD} {'Perplexity':8s}  {'pwm':8s} "
          "→ pwm login --email <Perplexity 이메일> → 인증코드 → --code <인증코드>  (토큰 수명 약 30일)")
    print("      인증코드는 메일 또는 계정 판매처 페이지에서 확인합니다. 기기마다 따로 로그인합니다.")
    if has_pwm:
        print(f"      실행 경로: {pwm}")
        print("      경로가 다르면 환경변수 PWM_EXE 로 지정하세요.")
    else:
        # PyPI 패키지명은 perplexity-web-mcp-cli 다(perplexity-web-mcp 는 PyPI 에 없음 — 2026-09-29 실측).
        # 요구 Python >=3.10,<3.14 — 그래서 3.13 전용 가상환경. 동작 확인 버전 0.14.13 으로 고정.
        print("      미설치 — pwm 은 Python 3.13 전용 가상환경에 설치합니다:")
        print(f'      py -3.13 -m venv "{pwmenv}"')
        print(f'      "{os.path.join(pwmenv, "Scripts", "pip")}" install perplexity-web-mcp-cli==0.14.13')
    print("      상태 확인:  pwm login --check  /  남은 쿼터:  pwm usage")
    envs = ([os.path.join(VAULT, ".env")] if VAULT else []) + S.env_files()
    for env in envs:
        print(f"\n{OK if os.path.isfile(env) else WARN} API 키 파일: {env}")
    if not envs:
        print(f"\n{WARN} API 키 파일 없음(선택) — 법제처 OC 등은 settings.json env_files 에 .env 경로를 둔다")
    print("\n로그인을 마치면  MultiAI.bat  실행 → 화면 하단에")
    print("  MCP: kordoc … | API 키: LAW_OC, …")
    print("가 보이면 준비 완료입니다.\n")


if __name__ == "__main__":
    print("=" * 62)
    print("AI 합의부 — 새 PC 환경 준비")
    print("=" * 62)
    if step_prereq():
        step_pip()
        step_codex()
        step_agy()
    else:
        print("\n필수 구성요소가 없어 설치 단계를 건너뜁니다. 위 안내대로 설치 후 다시 실행하세요.")
    step_codex_config()
    step_agy_config()
    finish()
    input("Enter 키를 누르면 닫힙니다…")
