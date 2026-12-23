# -*- coding: utf-8 -*-
"""council_apply.py — AI 합의부 회차 5S: Engineers 패치 다루기.

한 모듈 = 한 기능(설계 원칙 3): ①패치를 글 파일과 바이너리로 가르고 ②리뷰 지시문에 싣도록 파일마다 고르게 나누고
③검증을 통과한 채택 안을 원 대상에 반영하고 ④그 반영을 되돌린다. 언어모델 호출 0 · 표준 라이브러리 + git(사본 안에서만).

반영(사용자 12-18 결정 — 설계도 v1.3 §6-1 「검증을 통과한 채택 패치는 체계가 원 저장소에 반영 · 반영 전후 해시 · 되돌리기 기록」):
  · 조건 — 채택 안이 기계 검증을 통과(검증 명령 없음 = SKIP 은 통과가 아니다) · 원 대상이 사본을 뜬 뒤 바뀌지 않음(해시 같음)
    · 대상이 이 기기의 경로(서버 경로·작업 폴더)일 것. 하나라도 어긋나면 반영하지 않고 사유를 적는다(채택 패치는 work/ 에 그대로).
  · 방법 — `git apply` 가 아니라 검증을 통과한 사본의 파일을 그대로 복사(검증한 것과 반영한 것이 바이트 같음).
  · 기록 — <격리 자리>/_applied/<run>/manifest.json(파일마다 앞·뒤 sha256) + before/(덮어쓰기·빼기 전 원본) — 지우지 않고 옮긴다.
  · 반영 뒤 원 대상에서 검증 명령을 다시 돌려(값 칸 verify_after) 실패하면 스스로 되돌린다.
  · 되돌리기 — rollback(run): 반영 뒤 사람이 다시 고친 파일은 건드리지 않고 「충돌」로 적는다(force 로만 덮음).
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil

BASE_IGNORE = "__pycache__/\n*.pyc\n.council_tmp/\n"          # 5M 그대로(끄면 이 글만)
# 사본 안 git 이 패치·반영 대상에서 빼는 것 — 캐시·백업·빌드 산출(무관 바이너리가 패치에 섞이던 12-20 실사용 결함 ⑦)
IGNORE_MORE = [".cache/", "*.blend1", "*.blend2", "Thumbs.db", ".DS_Store", "desktop.ini", "node_modules/", ".venv/", "venv/",
               ".pytest_cache/", ".mypy_cache/", ".ruff_cache/", ".gradle/", ".next/", ".parcel-cache/", ".turbo/", "dist/", "build/",
               "*.log", "*.tmp", "*.swp", "~$*", ".gitignore_council"]
IGNORE_BY_MARK = {"Cargo.toml": ["target/"], "pom.xml": ["target/"], "pubspec.yaml": [".dart_tool/"], "build.gradle": [".gradle/"],
                  "build.gradle.kts": [".gradle/"], "Package.swift": [".build/"]}


def ignore_text(root, more=True, extra=None):
    """사본의 .gitignore_council 글 — more=False 면 5M 글 그대로."""
    if not more:
        return BASE_IGNORE
    L = list(IGNORE_MORE)
    for mark, pats in IGNORE_BY_MARK.items():
        if root and os.path.isfile(os.path.join(root, mark)):
            L += [p for p in pats if p not in L]
    L += [str(x) for x in (extra or []) if str(x) and str(x) not in L]
    return BASE_IGNORE + "\n".join(L) + "\n"


# ================================================================== 패치 가르기
_HDR = re.compile(r"(?m)^diff --git ")
_PATH = re.compile(r'^diff --git (?:"?a/(.+?)"?) (?:"?b/(.+?)"?)$')


def split_files(diff):
    """통합 diff → [dict(path, text, binary, new, deleted)] (파일마다 한 덩어리 · 머리 앞 글은 버리지 않고 첫 덩어리 앞에 붙는다)."""
    d = diff or ""
    idx = [m.start() for m in _HDR.finditer(d)]
    if not idx:
        return [dict(path="", text=d, binary=False, new=False, deleted=False)] if d.strip() else []
    out = []
    pre = d[:idx[0]]
    for i, a in enumerate(idx):
        seg = d[a:idx[i + 1]] if i + 1 < len(idx) else d[a:]
        first = seg.split("\n", 1)[0]
        m = _PATH.match(first)
        path = (m.group(2) if m else first[len("diff --git "):]).strip()
        out.append(dict(path=path, text=(pre + seg) if (i == 0 and pre.strip()) else seg,
                        binary=bool(re.search(r"(?m)^(?:Binary files .* differ|GIT binary patch)$", seg)),
                        new=bool(re.search(r"(?m)^new file mode ", seg)), deleted=bool(re.search(r"(?m)^deleted file mode ", seg))))
    return out


def text_only(diff):
    """→ (글 파일만 남긴 diff, [바이너리 경로]) — 바이너리 덩어리는 통째로 뺀다(패치는 `git apply` 로 그대로 붙는다)."""
    parts = split_files(diff)
    bins = [p["path"] for p in parts if p["binary"]]
    if not bins:
        return diff or "", []
    return "".join(p["text"] for p in parts if not p["binary"]), bins


def fit(diff, cap, ref=""):
    """리뷰 지시문에 실을 diff — 상한 안이면 전부 · 넘으면 파일마다 고르게 나눠 앞부분을 싣고 줄인 파일을 밝힌다(ref = 전문 파일 이름).
       → (글, dict(total, shown, files, cut_files))."""
    d = diff or ""
    cap = max(2000, int(cap or 0))
    parts = split_files(d)
    if len(d) <= cap or not parts:
        return d, dict(total=len(d), shown=len(d), files=len(parts), cut_files=0)
    room = cap
    left = sorted(range(len(parts)), key=lambda i: len(parts[i]["text"]))      # 작은 파일부터 통째로 — 남는 몫을 큰 파일에 돌린다
    give = {}
    for n, i in enumerate(left):
        share = room // (len(left) - n)
        take = min(len(parts[i]["text"]), share)
        give[i] = take
        room -= take
    out, cut = [], 0
    for i, p in enumerate(parts):
        t = p["text"]
        if give[i] >= len(t):
            out.append(t)
            continue
        cut += 1
        head = t[:max(0, give[i])]
        head = head[:head.rfind("\n") + 1] if "\n" in head else head
        out.append(head + f"… ({p['path']} — 이 파일 diff {len(t):,}자 가운데 앞 {len(head):,}자만 실음"
                   + (f" · 전문은 작업 폴더의 `{ref}`" if ref else "") + ")\n")
    s = "".join(out)
    return s, dict(total=len(d), shown=len(s), files=len(parts), cut_files=cut)


# ================================================================== 원 대상 반영 · 되돌리기
def sha(p):
    try:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for blk in iter(lambda: fh.read(1 << 20), b""):
                h.update(blk)
        return h.hexdigest()
    except OSError:
        return ""


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _safe(rel):
    r = str(rel or "").replace("\\", "/")
    return bool(r) and not r.startswith("/") and not re.match(r"^[A-Za-z]:", r) and all(x not in ("", ".", "..") for x in r.split("/"))


def changed(copy_dir, git):
    """사본에서 기준 대비 바뀐 파일 → [(상태 A|M|D, 상대 경로)] — git(args, cwd) 는 council_eng._git."""
    git(["add", "-A"], copy_dir)
    rc, out, _ = git(["-c", "core.quotepath=false", "diff", "--cached", "--no-renames", "--name-status", "-z", "HEAD"], copy_dir)
    if rc != 0:
        return []
    tok = [x for x in out.split("\0") if x != ""]
    rows = []
    for i in range(0, len(tok) - 1, 2):
        st, path = tok[i].strip()[:1].upper(), tok[i + 1]
        rows.append(("M" if st == "T" else st, path))
    return rows


def _write(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=1))
    os.replace(tmp, p)


def _inside(base, p):
    b = os.path.realpath(base)
    q = os.path.realpath(p)
    return q == b or q.startswith(b + os.sep)


def apply_copy(copy_dir, target, run_id, store, rows, skip=None, max_mb=200, note=""):
    """검증을 통과한 사본(copy_dir)의 바뀐 파일(rows)을 원 대상(target)에 복사 → manifest dict.
       덮어쓰거나 빼는 파일의 원본은 store/before/ 로 먼저 옮겨 둔다(지우지 않는다). 실패하면 그때까지 한 것을 되돌리고 ok=False."""
    st_dir = os.path.join(store, run_id)
    man_p = os.path.join(st_dir, "manifest.json")
    single = os.path.isfile(target)
    man = dict(run_id=run_id, target=target, single_file=single, at=_now(), state="applying", note=note, files=[], skipped=[])
    pats = list(skip or [])
    plan = []
    for st, rel in rows:
        if not _safe(rel):
            man["skipped"].append(dict(path=rel, why="경로가 안전하지 않음"))
            continue
        if any(fnmatch.fnmatch(os.path.basename(rel), p) or fnmatch.fnmatch(rel, p) for p in pats):
            man["skipped"].append(dict(path=rel, why="무시 목록"))
            continue
        if single:
            if rel != os.path.basename(target):
                man["skipped"].append(dict(path=rel, why="대상이 파일 하나 — 그 파일만 반영(나머지는 run 폴더 work/)"))
                continue
            dst = target
        else:
            dst = os.path.join(target, *rel.split("/"))
            if not _inside(target, os.path.dirname(dst)):
                man["skipped"].append(dict(path=rel, why="대상 폴더 밖을 가리킴"))
                continue
        src = os.path.join(copy_dir, *rel.split("/"))
        ex = os.path.lexists(dst)
        if st == "A" and ex:
            if sha(dst) == sha(src):
                continue                                        # 이미 같은 내용
            man["skipped"].append(dict(path=rel, why="원 대상에 이미 있는 파일(사본에 없던 것) — 덮어쓰지 않음"))
            continue
        if st in ("M", "D") and not ex:
            if st == "D":
                continue
            st = "A"
        if st in ("A", "M") and not os.path.isfile(src):
            man["skipped"].append(dict(path=rel, why="사본에 파일 없음"))
            continue
        plan.append((st, rel, src, dst))
    need = sum(os.path.getsize(d) for s, _, _, d in plan if s in ("M", "D") and os.path.isfile(d))
    if need > float(max_mb or 200) * 1048576:
        man.update(state="refused", ok=False, why=f"되돌리기 백업이 상한 {max_mb}MB 를 넘음({need // 1048576}MB)")
        _write(man_p, man)
        return man
    if not plan:
        man.update(state="nothing", ok=False, why="반영할 파일 없음")
        _write(man_p, man)
        return man
    try:
        for st, rel, src, dst in plan:
            row = dict(path=rel, st=st, before=sha(dst) if st in ("M", "D") else "", after="", backup="")
            if st in ("M", "D"):
                bk = os.path.join(st_dir, "before", *rel.split("/"))
                os.makedirs(os.path.dirname(bk), exist_ok=True)
                if st == "D":
                    shutil.move(dst, bk)                       # 빼기 = 지우지 않고 보관 자리로 옮김
                else:
                    shutil.copy2(dst, bk)
                row["backup"] = "before/" + rel
            if st in ("A", "M"):
                os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
                tmp = dst + ".council_new"
                shutil.copy2(src, tmp)
                os.replace(tmp, dst)
                row["after"] = sha(dst)
            man["files"].append(row)
            _write(man_p, man)
    except Exception as e:
        man.update(state="failed", ok=False, why=f"반영 도중 실패 — {type(e).__name__}: {e}"[:300])
        _write(man_p, man)
        rb = rollback(run_id, store, why="반영 도중 실패")
        man.update(rolled_back=rb.get("ok"), state=rb.get("state") or "failed")
        return man
    cnt = {s: sum(1 for f in man["files"] if f["st"] == s) for s in ("A", "M", "D")}
    man.update(state="applied", ok=True, counts=cnt, manifest=man_p)
    _write(man_p, man)
    return man


def load(run_id, store):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(run_id or "")):      # run 이름만 받는다(경로 조각·점 두 개 거름)
        return None
    try:
        with open(os.path.join(store, run_id, "manifest.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def rollback(run_id, store, force=False, why=""):
    """반영을 되돌린다 — 고친 파일·뺀 파일은 before/ 원본으로, 더한 파일은 after/ 로 옮긴다(지우지 않음).
       반영 뒤 내용이 달라진 파일은 건드리지 않고 conflicts 에 적는다(force=True 면 그 파일의 지금 내용을 after/ 에 두고 되돌림)."""
    man = load(run_id, store)
    if not man:
        return dict(ok=False, state="", why="반영 기록 없음 — " + str(run_id))
    if man.get("state") == "rolled_back":
        return dict(ok=True, state="rolled_back", why="이미 되돌림", restored=0, conflicts=[], target=man.get("target") or "")
    if not (man.get("files") or []):                             # 반영을 안 한 run(거절·바뀐 파일 없음) — 되돌릴 것이 없다
        return dict(ok=False, state=man.get("state") or "", why="반영된 파일이 없음 — " + str(man.get("why") or ""), restored=0, conflicts=[],
                    target=man.get("target") or "")
    st_dir = os.path.join(store, run_id)
    tgt = man.get("target") or ""
    done, conflicts = 0, []
    for f in reversed(man.get("files") or []):
        if f.get("rolled"):                                      # 앞선 되돌리기에서 이미 되살린 파일 — 다시 건드리지 않는다(보관한 반영본을 덮지 않게)
            continue
        rel = f["path"]
        dst = tgt if man.get("single_file") else os.path.join(tgt, *rel.split("/"))
        cur = sha(dst) if os.path.isfile(dst) else ""
        try:
            if f["st"] in ("A", "M"):
                if cur and cur != f.get("after") and not force:
                    conflicts.append(dict(path=rel, why="반영 뒤 다시 고쳐짐 — 그대로 둠"))
                    continue
                if cur:
                    keep = os.path.join(st_dir, "after", *rel.split("/"))
                    os.makedirs(os.path.dirname(keep), exist_ok=True)
                    if f["st"] == "A":
                        shutil.move(dst, keep)
                    else:
                        shutil.copy2(dst, keep)
            elif cur and not force:                              # 뺀 파일 자리에 새 파일이 생김
                conflicts.append(dict(path=rel, why="뺀 자리에 새 파일이 있음 — 그대로 둠"))
                continue
            if f["st"] in ("M", "D"):
                bk = os.path.join(st_dir, *str(f.get("backup") or ("before/" + rel)).split("/"))
                if not os.path.isfile(bk):
                    conflicts.append(dict(path=rel, why="백업 없음"))
                    continue
                os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
                tmp = dst + ".council_old"
                shutil.copy2(bk, tmp)
                os.replace(tmp, dst)
            f["rolled"] = True
            done += 1
        except Exception as e:
            conflicts.append(dict(path=rel, why=f"{type(e).__name__}: {e}"[:200]))
    done_all = sum(1 for f in man.get("files") or [] if f.get("rolled"))
    man.update(state="rolled_back" if not conflicts else "rolled_back_partial", rolled_at=_now(), rolled_why=why,
               restored=done_all, conflicts=conflicts)
    _write(os.path.join(st_dir, "manifest.json"), man)
    return dict(ok=not conflicts, state=man["state"], restored=done, restored_all=done_all, conflicts=conflicts, target=tgt, why=why)


def listing(store, cap=50):
    """반영 기록 목록(최근 먼저) — [dict(run_id, at, state, target, counts)]."""
    out = []
    try:
        names = sorted(os.listdir(store), reverse=True)
    except OSError:
        return out
    for n in names:
        m = load(n, store)
        if m:
            out.append({k: m.get(k) for k in ("run_id", "at", "state", "target", "counts", "rolled_at", "why")})
        if len(out) >= cap:
            break
    return sorted(out, key=lambda x: x.get("at") or "", reverse=True)
