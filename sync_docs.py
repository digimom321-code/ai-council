# -*- coding: utf-8 -*-
"""sync_docs.py — AI 합의부 시스템 문서를 다른 폴더(예: 클라우드 드라이브)에 읽기용 사본으로 단방향 복사한다(선택 기능).

원본 = 이 git 저장소. 사본 = settings.json 의 docs_mirror(또는 환경 변수 MULTIAI_DOCS_DEST · --dest). 빈 값이면 아무것도 안 한다.
- 변경분만 복사한다(내용 해시 비교 — 같으면 쓰지 않아 Drive 동기화가 일지 않는다).
- 임시파일(.tmp)에 다 쓴 뒤 rename 한다(Drive 가 반쯤 쓰인 파일을 올리지 않게). 수정 시각은 원본을 따른다.
- 사본이 원본보다 새로우면(누가 사본을 고쳤거나, 이 기기가 git pull 을 못 했으면) 덮어쓰지 않고 경고한다.
- 대상 = 시스템 개선·구성 문서만. answers·업로드·설정·인증값·백업·로그·기기별 실측은 넣지 않는다.
- 원본에서 없어진 파일·충돌 사본(「(1)」「사본」「[Conflict]」)·잔존 .tmp 는 지우지 않고 목록만 알린다.

실행: python sync_docs.py [--quiet] [--dest 폴더] [--launch-check 파일]
      MultiAI.bat 이 기동 때 1회, 그리고 매 회차 마지막 STEP(커밋·push 뒤)에 1회 부른다.
"""
import argparse
import fnmatch
import glob
import hashlib
import os
import shutil
import sys
import time

SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
import multiai_settings as _S       # noqa: E402
DEST_DEFAULT = os.environ.get("MULTIAI_DOCS_DEST") or _S.expand(_S.get("docs_mirror", ""))
# 담는 것 — 원본 기준 상대 경로 패턴
INCLUDE = ["HANDOFF_AI합의부_*.md", "_state/ROUND*.md", "_state/VAULT_RESOURCES_*.md", "설치안내_1장.md",
           "docs/*.md",          # 회차 5B — 호출 계약 v1(docs/호출계약_v1.md) — MCP 제작 창이 Drive 사본을 읽는다
           "mcp/council_mcp.py"] # 회차 5C — 다른 기기(새 PC·사무실)는 이 Drive 사본을 MULTIAI_BASE 로 실행한다(단일 파일 · 표준 라이브러리)
# 넣지 않는 것 — INCLUDE 가 넓어져도 이것은 막는다(이중 안전장치)
EXCLUDE = ["answers/*", "uploads/*", "workspaces/*", "config.json", ".env", ".env.*", "*.env", "*.bak",
           "*.tmp", "*app.log*", "*pwm_reference*", "_state/test_*", "_state/progress.log", "*.json"]
CONFLICT_MARKS = ("(1)", "사본", "[Conflict]", "conflict")
README = "README.md"
SYNC_LOG = "_sync_log.md"

README_TEXT = """# MultiAI_시스템 — AI 합의부 시스템 문서 (읽기용 사본)

> **원본은 git 저장소(AI 합의부 앱 폴더)** 다.
> 이 폴더는 원본의 `sync_docs.py` 가 **단방향으로 복사한 읽기용 사본**이다. **여기서 고치지 말 것.**
> 고쳐도 원본에 반영되지 않고, 다음 동기화는 「사본이 원본보다 새롭다」는 경고만 남기고 그 파일을 건너뛴다.
> 기기 간 반영은 git 으로만 한다(`MultiAI.bat` 이 기동 때 `git pull`).

| 항목 | 내용 |
|---|---|
| 갱신 시점 | `MultiAI.bat` 기동 때 1회 + 매 회차 마지막 STEP(커밋·push 뒤) |
| 담는 것 | `HANDOFF_AI합의부_*.md`(이관 문서 — §9 코드 지도 포함) · `_state/ROUND*.md`(회차 보고서) · `_state/VAULT_RESOURCES_*.md`(볼트 자원 조사) · `설치안내_1장.md` · `docs/*.md`(호출 계약 등 — 회차 5B) · `mcp/council_mcp.py`(합의부 MCP 단일 파일 — 다른 기기가 이 사본을 실행 · 회차 5C) |
| 담지 않는 것 | `answers`(질의 결과) · 업로드·작업 폴더 · `config.json` · `.env` 계열 · `*.bak` · `app.log` · `pwm_reference`(기기별 실측) |
| 복사 방식 | 내용이 바뀐 파일만 · 임시파일에 쓴 뒤 교체 · 수정 시각은 원본을 따른다 |
| 지우기 | 원본에서 없어진 파일도 여기서 지우지 않는다 — 동기화 기록(`_sync_log.md`)에 목록만 남긴다 |

가장 최신 이관 문서는 파일명이 가장 큰 `HANDOFF_AI합의부_*.md` 다(같은 날짜면 `_r3` 처럼 회차 접미가 붙은 쪽).
"""


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _excluded(rel):
    rel = rel.replace("\\", "/")
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(os.path.basename(rel), p) for p in EXCLUDE)


def _write_atomic(path, data: bytes):
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def sources():
    out = []
    for pat in INCLUDE:
        for p in glob.glob(os.path.join(SRC, pat)):
            rel = os.path.relpath(p, SRC).replace("\\", "/")
            if os.path.isfile(p) and not _excluded(rel) and rel not in out:
                out.append(rel)
    return sorted(out)


def sync(dest, quiet=False):
    """→ dict(copied, same, warn, notes). 상대 경로만 기록한다."""
    res = dict(copied=[], same=[], warn=[], notes=[])
    parent = os.path.dirname(dest)
    if not os.path.isdir(parent):
        res["warn"].append(f"사본 상위 폴더 없음 — Drive 미연결? ({os.path.basename(parent)})")
        return res
    os.makedirs(dest, exist_ok=True)
    # README — 내용이 다를 때만 쓴다
    rp = os.path.join(dest, README)
    data = README_TEXT.encode("utf-8")
    if not (os.path.isfile(rp) and open(rp, "rb").read() == data):
        _write_atomic(rp, data)
        res["copied"].append(README)
    for rel in sources():
        s = os.path.join(SRC, rel)
        d = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if os.path.isfile(d):
            if _sha(s) == _sha(d):
                res["same"].append(rel)
                continue
            if os.path.getmtime(d) > os.path.getmtime(s) + 2:
                res["warn"].append(f"사본이 원본보다 새로움 — 덮어쓰지 않음: {rel}")
                continue
        tmp = d + ".tmp"
        shutil.copy2(s, tmp)                     # 내용 + 수정 시각
        os.replace(tmp, d)
        res["copied"].append(rel)
    # 원본에 없는 사본 · 충돌 사본 · 잔존 .tmp — 지우지 않고 알린다
    have = set(sources()) | {README, SYNC_LOG}
    for root, _, files in os.walk(dest):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), dest).replace("\\", "/")
            if fn.endswith(".tmp"):
                res["warn"].append(f"잔존 임시파일: {rel}")
            elif any(mk in fn for mk in CONFLICT_MARKS):
                res["warn"].append(f"충돌 사본으로 보임: {rel}")
            elif rel not in have:
                res["notes"].append(f"원본에 없는 사본(지우지 않음): {rel}")
    if res["copied"] or res["warn"]:
        line = (f"- {time.strftime('%Y-%m-%d %H:%M')} · 복사 {len(res['copied'])} · 그대로 {len(res['same'])}"
                f" · 경고 {len(res['warn'])}"
                + (" — " + ", ".join(x for x in res["copied"] if x != README) if res["copied"] else "")
                + ("".join(f"\n  - ⚠ {w}" for w in res["warn"])))
        lp = os.path.join(dest, SYNC_LOG)
        old = open(lp, encoding="utf-8").read() if os.path.isfile(lp) else "# 동기화 기록 (sync_docs.py)\n\n"
        _write_atomic(lp, ((old if old.endswith("\n") else old + "\n") + line + "\n").encode("utf-8"))
    return res


def main():
    ap = argparse.ArgumentParser(description="AI 합의부 시스템 문서 → Drive 읽기용 사본(단방향)")
    ap.add_argument("--dest", default=DEST_DEFAULT)
    ap.add_argument("--quiet", action="store_true", help="요약 한 줄만")
    ap.add_argument("--launch-check", default="", help="MultiAI.bat 의 기동 점검 파일에 결과 한 줄을 덧붙인다")
    a = ap.parse_args()
    if not a.dest:
        if not a.quiet:
            print("  문서 사본: 대상 폴더 없음(settings.json docs_mirror 빈 값) — 건너뜀")
        return 0
    try:
        r = sync(a.dest, a.quiet)
    except Exception as e:                       # 문서 사본 실패가 앱 기동을 막지 않게
        r = dict(copied=[], same=[], warn=[f"동기화 예외: {type(e).__name__}: {e}"], notes=[])
    summary = (f"문서 사본(MultiAI_시스템): 복사 {len(r['copied'])} · 그대로 {len(r['same'])}"
               f" · 경고 {len(r['warn'])}")
    try:
        print("  " + summary)
        if not a.quiet:
            for x in r["copied"]:
                print("    + " + x)
            for x in r["warn"]:
                print("    ⚠ " + x)
            for x in r["notes"]:
                print("    · " + x)
        elif r["warn"]:
            for x in r["warn"][:5]:
                print("    ⚠ " + x)
    except Exception:
        pass
    if a.launch_check:
        try:
            with open(a.launch_check, "a", encoding="utf-8") as fh:
                fh.write(("X " if r["warn"] else "OK ") + summary + "\n")
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
