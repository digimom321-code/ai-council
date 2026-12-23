# -*- coding: utf-8 -*-
"""council_expert.py — AI 합의부 회차 5S: 기능별 전문성.

전문가 팩(experts.yaml)을 종류(kind)의 「세부 분야·꼴·단계」에 맞춰 골라 좌석 지시문에 얹고, 종류마다 기계로 잴 수 있는 점검을 더한다.
★언어모델 호출 0 · 표준 라이브러리만(PyYAML 은 있으면 쓴다) — 앱·council.py·MCP·시험이 함께 쓴다.

한 모듈 = 한 기능(설계 원칙 3): 여기는 값 칸(r5s) 읽기 · 팩 고르기 · 지시문 블록 조립 · 기술 묶음 판별 · 꼴별 기계 점검(Design) ·
출처 등급(Research)만 한다. 엔진을 부르는 곳·작업 스레드는 그대로 council_modes · council_eng · council_legal 이다.

값 칸은 protocol.yaml 의 r5s 블록(기기 값은 settings.json protocol.r5s). 전체 스위치 r5s.enabled 를 끄면(또는 환경 변수
MULTIAI_R5S=off) 이 모듈이 붙이는 것은 모두 빈 값 — 5R 까지의 지시문·동작과 바이트 같다. kind 없는 호출에는 팩이 붙지 않는다.
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERTS_PATH = os.path.join(HERE, "experts.yaml")
_X = {"mtime": None, "data": None}

# 호출자 features 로 이번 질의만 덮는 5S 칸(참/거짓) — 글 값(expert=<팩 이름> · synth_engine=<좌석>)은 몸통 칸으로도 받는다.
R5S_FEATURES = ("expert", "apply", "review_full", "design_lint", "source_tiers", "claude_exec", "auto_verify", "adopt")
R5S_DEFAULT = {
    "enabled": True,                                   # 전체 스위치 — 끄면 5R 까지와 같은 동작
    "expert": {"enabled": {"default": True}, "max_chars": 2600},
    "eng": {
        "review_full": {"enabled": {"default": True}},        # 익명 리뷰에 소스 diff 전부(바이너리 제외 · 파일별 나눔) + 전문 파일
        "review_diff_chars": 60000,                           # 안마다 지시문에 싣는 diff 글자 상한(넘으면 파일마다 고르게 줄이고 전문은 파일로)
        "diff_text_only": True,                               # 좌석·채택 diff 는 글 파일만(바이너리는 이름 목록 · 전체 패치는 adopted.full.diff) + 캐시·백업·빌드 산출을 패치에서 뺌
        "diff_ignore": [],                                    # 패치에서 더 뺄 이름 꼴(gitignore 문법 · 기본 목록은 council_apply.IGNORE_MORE)
        "split_flag": True,                                   # 규칙 채택 안과 리뷰 지명이 갈리면 결과 머리에 「채택 갈림」
        "claude_exec": {"enabled": {"default": True}},        # 격리 사본 안에서 Claude 좌석이 명령을 돌릴 수 있게(끄면 python·pip 만 — 5M)
        "auto_verify": {"enabled": {"default": True}},        # 검증 명령이 없으면 기술 묶음의 기본 시험 명령
        "copy_secrets": False,                                # False = 사본에서 .env·키 파일 이름을 뺀다(5M 제외 목록 그대로) · True 면 빼지 않는다 — 사람이 정하는 값
        "apply": {"enabled": {"default": True}, "verify_after": True, "max_mb": 200, "binaries": False},   # 검증 통과한 채택 패치를 원 대상에 반영(해시·되돌리기 기록)
    },
    "design": {"lint": {"enabled": {"default": True}}, "adopt": {"enabled": {"default": True}}, "out": ""},
    "legal": {"pseudo_default": False},                       # 모의재판 가명화 기본값(사용자 12-18 — 끔 · 켜려면 호출 pseudo=true)
    "research": {"source_tiers": {"enabled": {"default": True}}},
    "synth": {"engine": "", "fallback": ["codex", "gemini"], "switch_account": True, "fail_head": True},
    "attach": {"images": True, "more_text": True, "image_seats": ["claude", "codex", "gemini"], "image_max_mb": 20},
}
_OFF = ("off", "0", "false", "no", "끔")
_ON = ("on", "1", "true", "yes", "켬")


def _cm():
    import council_modes
    return council_modes


def _truthy(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in _ON


# ================================================================== 값 칸
def _merge(base, over):
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def conf(name=None):
    """값 칸 r5s — 내장 기본 위에 protocol.yaml(+ settings.json protocol) 덮어쓰기. name 을 주면 그 블록."""
    try:
        blk = (_cm().load_protocol().get("r5s")) or {}
    except Exception:
        blk = {}
    c = _merge(R5S_DEFAULT, blk if isinstance(blk, dict) else {})
    return c if name is None else (c.get(name) if c.get(name) is not None else {})


def master():
    """5S 전체 스위치 — 환경 변수 MULTIAI_R5S(off·on)가 앞서고, 없으면 값 칸 r5s.enabled(기본 켬)."""
    e = str(os.environ.get("MULTIAI_R5S") or "").strip().lower()
    if e in _OFF:
        return False
    if e in _ON:
        return True
    return _truthy(conf().get("enabled", True))


def _en(en, job):
    if isinstance(en, dict):
        mode = str((job or {}).get("mode") or "").upper()
        lv = ""
        try:
            lv = _cm().level_of(job or {}) or ""
        except Exception:
            pass
        return _truthy(en.get(lv, en.get(mode, en.get("default", False))))
    return _truthy(en)


_PATHS = {"expert": ("expert",), "apply": ("eng", "apply"), "review_full": ("eng", "review_full"), "claude_exec": ("eng", "claude_exec"),
          "auto_verify": ("eng", "auto_verify"), "design_lint": ("design", "lint"), "adopt": ("design", "adopt"),
          "source_tiers": ("research", "source_tiers")}


def on(job, name):
    """5S 기능 켬 — 전체 스위치가 꺼지면 늘 거짓 · ①호출자 features ②값 칸 r5s ③내장 기본."""
    if not master():
        return False
    ov = (job or {}).get("features") or {}
    if name in ov:
        return _truthy(ov[name])
    blk = conf()
    for p in _PATHS.get(name, (name,)):
        blk = blk.get(p) if isinstance(blk, dict) else None
    if isinstance(blk, dict) and "enabled" in blk:
        return _en(blk.get("enabled"), job)
    return _truthy(blk)


def val(*path, default=None):
    """값 칸의 값 하나(전체 스위치가 꺼져 있으면 default) — val('eng', 'review_diff_chars')."""
    if not master():
        return default
    blk = conf()
    for p in path:
        blk = blk.get(p) if isinstance(blk, dict) else None
    return default if blk is None else blk


# ================================================================== 팩 읽기
def _parse_yaml(text):
    try:
        import yaml                                  # noqa — 있으면 정식 파서
        return yaml.safe_load(text)
    except ImportError:
        return _cm().mini_yaml(text)


def load(path=None):
    """experts.yaml → dict(수정 시각이 같으면 다시 읽지 않음). 없거나 깨지면 빈 팩(_src 에 사유) — 팩이 없으면 아무것도 붙지 않는다."""
    p = path or EXPERTS_PATH
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return {"_src": "experts.yaml 없음"}
    if path is None and _X["mtime"] == mt and _X["data"] is not None:
        return _X["data"]
    try:
        with open(p, encoding="utf-8") as fh:
            d = _parse_yaml(fh.read())
        if not isinstance(d, dict):
            raise ValueError("맵 아님")
        d["_src"] = "experts.yaml"
    except Exception as e:
        return {"_src": f"experts.yaml 읽기 실패({type(e).__name__})"}
    if path is None:
        _X.update(mtime=mt, data=d)
    return d


def _packs(blk):
    return (blk or {}).get("packs") or {} if isinstance(blk, dict) else {}


def _order(blk):
    ps = _packs(blk)
    od = [k for k in ((blk or {}).get("order") or []) if k in ps]
    return od + [k for k in ps if k not in od]


def _hits(pat, text):
    try:
        return len(set(m.group(0).lower() for m in re.finditer(pat, text or "", re.I)))
    except re.error:
        return 0


def _by_match(blk, text, least=1):
    """낱말 규칙으로 팩 하나 — 서로 다른 낱말이 가장 많이 걸린 것(같으면 order 차례). → (id, 걸린 수) 또는 ("", 0)."""
    best, bn = "", 0
    for k in _order(blk):
        n = _hits(str(_packs(blk)[k].get("match") or ""), text) if _packs(blk)[k].get("match") else 0
        if n > bn:
            best, bn = k, n
    return (best, bn) if bn >= least else ("", 0)


def field_of(text, data=None, least=1):
    """법률 분야(해상·항공·국제사법·국제법·스포츠 …) — 낱말 규칙 · 없으면 ''. least = 서로 다른 낱말이 이만큼은 걸려야(긴 서안은 2)."""
    return _by_match((data or load()).get("fields"), text, least)[0]


# ================================================================== 기술 묶음(Engineers 코딩 팩)
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".council_tmp", "dist", "build", "target", ".gradle", ".idea", ".vscode"}


def stack_of(root, data=None, cap=4000):
    """대상 폴더의 기술 묶음 — ①표지 파일(루트·한 단계 아래) ②확장자 수. → 팩 id 또는 ''."""
    if not root or not os.path.isdir(root):
        return ""
    blk = ((data or load()).get("engineers") or {}).get("stacks") or {}
    packs = _packs(blk)
    if not packs:
        return ""
    names, exts, n = set(), {}, 0
    for dp, dns, fns in os.walk(root):
        depth = os.path.relpath(dp, root).count(os.sep) + (0 if dp == root else 1)
        dns[:] = sorted(x for x in dns if x not in _SKIP_DIRS and not x.startswith("."))
        if depth > 3:
            dns[:] = []
        for f in fns:
            n += 1
            if depth <= 1:
                names.add(f)
            e = os.path.splitext(f)[1].lower()
            if e:
                exts[e] = exts.get(e, 0) + 1
        if n > cap:
            break
    for k in _order(blk):
        if any(m in names for m in (packs[k].get("markers") or [])):
            return k
    best, bn = "", 0
    for k in _order(blk):
        c = sum(exts.get(str(e).lower(), 0) for e in (packs[k].get("ext") or []))
        if c > bn:
            best, bn = k, c
    return best


def _has(root, *names):
    return any(os.path.exists(os.path.join(root, n)) for n in names)


def _has_mod(name):
    """이 앱의 파이썬에 그 모듈이 있는가(가져오지는 않는다)."""
    try:
        import importlib.util
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def default_verify(root, stack, which=None):
    """검증 명령이 없을 때 기술 묶음의 기본 시험 명령 — 그 도구가 이 기기에 있을 때만(없으면 '')."""
    w = which or shutil.which
    if not root or not os.path.isdir(root):
        return ""
    if stack == "python":
        if not _has_mod("pytest"):                       # 이 앱의 파이썬에 pytest 가 없으면 기본 검증을 만들지 않는다(없는 도구로 FAIL 을 내지 않게)
            return ""
        if _has(root, "tests", "test") or any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(root)):
            return f'"{sys.executable}" -B -m pytest -q -x -p no:cacheprovider'      # 캐시 폴더를 남기지 않는다(반영 뒤 원 대상에서도 돈다)
        return ""
    if stack == "node":
        try:
            with open(os.path.join(root, "package.json"), encoding="utf-8") as fh:
                sc = (json.load(fh).get("scripts") or {})
        except Exception:
            sc = {}
        t = str(sc.get("test") or "")
        return "npm test --silent" if (t and "no test specified" not in t and w("npm")) else ""
    table = {"rust": ("cargo", "cargo test -q"), "go": ("go", "go test ./..."), "dotnet": ("dotnet", "dotnet test --nologo -v q"),
             "flutter": ("flutter", "flutter test"), "swift": ("swift", "swift test"), "java": ("mvn", "mvn -q test")}
    if stack in table and w(table[stack][0]):
        return table[stack][1]
    if stack == "android":
        gw = "gradlew.bat" if os.name == "nt" else "./gradlew"
        if _has(root, "gradlew", "gradlew.bat"):
            return gw + " test -q"
    return ""


# ================================================================== 팩 고르기
def explicit_of(d):
    """호출 몸통의 expert 칸(또는 features.expert 가 글일 때) → 팩 이름들(「+」·쉼표로 여럿) · 없으면 []."""
    v = (d or {}).get("expert")
    if v in (None, "", True, False):
        f = (d or {}).get("features")
        v = f.get("expert") if isinstance(f, dict) else None
    if not isinstance(v, str) or v.strip().lower() in _ON + _OFF:
        return []
    return [x.strip().lower() for x in re.split(r"[+,\s]+", v) if x.strip()][:4]


def pick(kind, question="", pack="", form="", root="", explicit=None, data=None):
    """종류·질문·종류 칸 → 고른 팩 dict(kind, id, name, by, why, field, field_name, sub, sub_name, stack, stack_name) — 없으면 {}.
       ①explicit(호출 칸 expert) ②pack·form(종류 칸) ③질문 낱말. 분야(field)는 법률을 다루는 팩에만 얹는다."""
    data = data or load()
    blk = data.get(kind) or {}
    packs = _packs(blk)
    ex = [x for x in (explicit or [])]
    q = str(question or "")
    fblk = data.get("fields") or {}
    out = dict(kind=kind, id="", name="", by="", why="")
    fld = next((x for x in ex if x in _packs(fblk)), "")
    exid = next((x for x in ex if x in packs), "")
    if kind == "engineers":
        pid = exid or (pack if pack in packs else "")
        if not pid:
            return {}
        out.update(id=pid, name=str(packs[pid].get("name") or pid), by="호출 칸 expert" if exid else "분야 팩(pack)")
        if pid == "coding":
            sblk = blk.get("stacks") or {}
            st = next((x for x in ex if x in _packs(sblk)), "") or stack_of(root, data)
            if st:
                out.update(stack=st, stack_name=str(_packs(sblk)[st].get("name") or st))
        return out
    if kind == "design":
        pid = exid or (form if form in packs else "")
        if not pid:
            return {}
        out.update(id=pid, name=str(packs[pid].get("name") or pid), by="호출 칸 expert" if exid else "산출 꼴(design_form)")
        sblk = blk.get("subs") or {}
        sub = next((x for x in ex if x in _packs(sblk)), "") or _by_match(sblk, q)[0]
        if sub and pid in ("svg", "html"):
            out.update(sub=sub, sub_name=str(_packs(sblk)[sub].get("name") or sub))
        return out
    if kind == "legal":
        pid = exid or (form if form in packs else "")
        if not pid:
            return {}
        out.update(id=pid, name=str(packs[pid].get("name") or pid), by="호출 칸 expert" if exid else "사건 꼴(form)")
        fld = fld or field_of(q, data, 2)                # 서안은 길어 낱말 하나로는 분야를 붙이지 않는다(서로 다른 낱말 2개부터)
        if fld:
            out.update(field=fld, field_name=str(_packs(fblk)[fld].get("name") or fld))
        return out
    if kind in ("research", "decision"):
        pid, n = (exid, 0) if exid else _by_match(blk, q)
        if pid:
            out.update(id=pid, name=str(packs[pid].get("name") or pid), by="호출 칸 expert" if exid else "질문 낱말",
                       why="" if exid else f"낱말 {n}개")
        if (pid and _truthy(packs[pid].get("fields"))) or fld:
            fld = fld or field_of(q, data)
            if fld:
                out.update(field=fld, field_name=str(_packs(fblk)[fld].get("name") or fld))
        if not pid and not out.get("field") and not (kind == "decision" and str(blk.get("common") or "").strip()):
            return {}
        return out
    return {}


def label(pk):
    """고른 팩의 한 줄 이름 — 「코딩 · Python」·「민사 · 해상」(결과 머리·meta)."""
    if not pk:
        return ""
    return " · ".join(x for x in (pk.get("name"), pk.get("stack_name"), pk.get("sub_name"), pk.get("field_name")) if x)


# ================================================================== 지시문 블록
_STAGE_ALIAS = {"legal": {"mid": "issues", "reply": "brief"}, "engineers": {"merge": "impl"}, "design": {"fix": "entry"}}


def _cut(s, cap):
    s = (s or "").rstrip()
    return s if len(s) <= cap else s[:cap].rstrip() + "\n…(전문가 기준 줄임 — 값 칸 r5s.expert.max_chars)"


def block(kind, pk, stage, data=None, cap=None):
    """고른 팩 pk 의 단계(stage) 블록 — 좌석 지시문에 붙일 글(끝 줄바꿈 없음) · 붙일 것이 없으면 ''.
       research·decision: seat · synth / engineers: impl · review · merge / design: entry · judge · fix / legal: issues · brief · mid · judge · appeal · reply · synth.
       팩 자료(experts.yaml)의 꼴이 틀어져 글을 만들지 못하면 '' — 전문가 기준 없이 가고 질의는 막지 않는다."""
    try:
        return _block(kind, pk, stage, data, cap)
    except Exception:
        return ""


def _block(kind, pk, stage, data=None, cap=None):
    if not pk:
        return ""
    data = data or load()
    blk = data.get(kind) or {}
    st = _STAGE_ALIAS.get(kind, {}).get(stage, stage)
    p = _packs(blk).get(pk.get("id") or "") or {}
    L = []
    body = str(p.get(st) or "").rstrip()
    nm = label(pk)
    if kind == "engineers":
        if st == "review":
            g = str(blk.get("grade") or "").rstrip()
            if body or g:
                L.append(f"[전문가 기준 — {nm} 리뷰]\n" + "\n".join(x for x in (body, g) if x))
        else:
            sp = _packs(blk.get("stacks") or {}).get(pk.get("stack") or "") or {}
            sb = str(sp.get("impl") or "").rstrip()
            if body or sb:
                L.append(f"[전문가 기준 — {nm}]\n" + "\n".join(x for x in (body, sb) if x))
    elif kind == "design":
        sp = _packs(blk.get("subs") or {}).get(pk.get("sub") or "") or {}
        sb = str(sp.get("entry") or "").rstrip() if st == "entry" else ""
        if st == "judge":
            if body:
                L.append(body)
        elif body or sb:
            L.append(f"[전문가 기준 — {nm}]\n" + "\n".join(x for x in (body, sb) if x))
    elif kind == "legal":
        if body:
            L.append(f"[전문가 기준 — {p.get('name') or pk.get('id')} · " + {"issues": "쟁점 정리", "brief": "서면", "judge": "판결", "appeal": "항소이유",
                                                                  "synth": "대응전략 정리"}.get(st, st) + "]\n" + body)
    elif kind in ("research", "decision"):
        if st == "synth":
            cm = str(blk.get("common") or "").rstrip()
            if body or cm:
                L.append(f"[전문가 기준 — {nm or '공통'}] " + " ".join(x.strip() for x in (body, cm) if x))
        elif body:
            L.append(f"[전문가 기준 — {nm}]\n" + body)
    if pk.get("field") and (kind == "legal" or (kind in ("research", "decision") and st == "seat")):
        fp = _packs(data.get("fields") or {}).get(pk["field"]) or {}
        pts = str(fp.get("points") or "").rstrip()
        if pts:
            L.append(f"[분야 점검 — {fp.get('name') or pk['field']}]\n" + pts)
    if not L:
        return ""
    return _cut("\n".join(L), int(cap or conf("expert").get("max_chars") or 2600))


def stage_role(kind, stage, data=None):
    """단계 역할 글 — 리뷰·심사 좌석은 「구현·출품 지시」 대신 이 글을 받는다(자료에 없으면 '')."""
    try:
        return str(((data or load()).get(kind) or {}).get(stage + "_role") or "").strip()
    except Exception:
        return ""


def job_pick(job):
    return ((job or {}).get("_r5s") or {}).get("expert") or {}


def job_block(job, kind, stage):
    """작업 스레드용 — 이 질의에 고른 팩의 단계 블록(전문가 팩 끔·팩 없음 = '')."""
    pk = job_pick(job)
    if not pk or pk.get("kind") != kind or not on(job, "expert"):
        return ""
    return block(kind, pk, stage)


def prepare(d, kinfo, r5m=None, r5n=None):
    """api_ask 고리 — 종류가 정해진 뒤 전문가 팩을 고른다. → dict(expert=…) 또는 {} (kind 없음·끔·팩 없음).
       research·decision 은 질문 낱말, engineers 는 pack + 대상 폴더, design 은 꼴 + 브리프 낱말, legal 은 사건 꼴 + 서안 낱말."""
    k = str((kinfo or {}).get("kind_used") or "")
    if not k or not master():
        return {}
    f = (d or {}).get("features") if isinstance((d or {}).get("features"), dict) else {}
    if "expert" in f and isinstance(f["expert"], bool) and not f["expert"]:
        return {}
    if isinstance(f.get("expert"), str) and f["expert"].strip().lower() in _OFF:
        return {}
    if not on(dict(features={}), "expert"):
        return {}
    r5m, r5n = r5m or {}, r5n or {}
    try:
        pk = pick(k, (d or {}).get("question") or "", pack=str(r5m.get("pack") or ""), form=str(r5m.get("form") or r5n.get("form") or ""),
                  root=str(r5m.get("target") or ""), explicit=explicit_of(d))
    except Exception:
        pk = {}
    return dict(expert=pk) if pk else {}


def meta(job):
    """meta.json 칸 — 5S 가 한 일이 없으면 빈 dict(바이트 같음)."""
    r = (job or {}).get("_r5s") or {}
    out = {}
    keep = {k: v for k, v in r.items() if k in ("expert", "sources", "apply", "split", "synth", "lint", "adopt", "review") and v}
    if keep:
        if keep.get("expert"):
            keep["expert"] = dict(keep["expert"], label=label(keep["expert"]))
        out["r5s"] = json.loads(json.dumps(keep, ensure_ascii=False, default=str))
    if r.get("warns"):
        out["r5s_warns"] = list(r["warns"])
    return out


def warn(job, line):
    """결과 머리 경고 구획에 한 줄(겹치면 한 번만)."""
    if not line:
        return
    w = job.setdefault("_r5s", {}).setdefault("warns", [])
    if line not in w:
        w.append(line)


# ================================================================== Design — 꼴별 기계 점검(언어모델 0 · 심사 좌석에 사실로 건넨다)
_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)")
_EXT_REF = re.compile(r"""(?:href|src|xlink:href)\s*=\s*["']\s*(?:https?:)?//|url\(\s*["']?\s*(?:https?:)?//|@import""", re.I)


# ---- 글자·바탕 명암비 — 같은 곳에 두 색이 함께 적힌 경우만 잰다(어느 바탕 위인지 추측하지 않는다 · 투명도·그라디언트·변수는 재지 않음).
#   기준 = W3C WCAG 2.1 성공기준 1.4.3(본문 4.5:1 · 큰 글자 3:1). 계산식 = W3C 기법 G18: 채널 c = 8비트 값/255 → c <= 0.04045 면 c/12.92,
#   아니면 ((c+0.055)/1.055)^2.4 · 상대 휘도 L = 0.2126R + 0.7152G + 0.0722B · 명암비 = (밝은 L + 0.05)/(어두운 L + 0.05). (원문 확인 2026-12-23)
CONTRAST_MIN = 3.0          # 이보다 낮으면 결함(큰 글자 기준에도 못 미침) · 3.0~4.5 는 사실로만 적는다(본문 글자면 모자람 — 판단은 심사 좌석)
_NAMED_RGB = {"white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "lime": (0, 255, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0),
              "aqua": (0, 255, 255), "cyan": (0, 255, 255), "fuchsia": (255, 0, 255), "magenta": (255, 0, 255), "silver": (192, 192, 192),
              "gray": (128, 128, 128), "grey": (128, 128, 128), "maroon": (128, 0, 0), "olive": (128, 128, 0), "green": (0, 128, 0),
              "purple": (128, 0, 128), "teal": (0, 128, 128), "navy": (0, 0, 128), "orange": (255, 165, 0)}


def _rgb(v):
    """색 글 → (r, g, b) — #rgb · #rrggbb · rgb(r, g, b) · 기본 색 이름만. 그 밖(rgba·hsl·그라디언트·currentColor·var() …)은 None."""
    v = str(v or "").replace("!important", "").strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", v)
    if m:
        return tuple(min(255, int(x)) for x in m.groups())
    return _NAMED_RGB.get(v)


def rel_luminance(rgb):
    def ch(c8):
        c = c8 / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b_ = (ch(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b_


def contrast_ratio(a, b):
    """두 색 (r, g, b) 의 명암비 — 1.0(같은 색) ~ 21.0(검정·흰색)."""
    la, lb = rel_luminance(a), rel_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _tag_attr(tag, name):
    m = re.search(r"(?<![\w-])" + re.escape(name) + r"""\s*=\s*["']([^"']*)["']""", tag, re.I)
    return m.group(1).strip() if m else ""


def _tag_fill(tag):
    """요소 여는 태그의 채움색 — fill 속성 또는 style 의 fill. 투명도가 걸려 있으면 재지 않는다('')."""
    if re.search(r"(?<![\w-])(?:fill-opacity|opacity)\s*[=:]", tag, re.I):
        return ""
    m = re.search(r"(?<![\w-])fill\s*:\s*([^;\"']+)", _tag_attr(tag, "style"), re.I)
    return (m.group(1).strip() if m else "") or _tag_attr(tag, "fill")


def _num_same(a, b):
    try:
        return abs(float(str(a).replace("px", "")) - float(str(b).replace("px", ""))) < 1e-6
    except (TypeError, ValueError):
        return False


def _svg_color_pairs(c):
    """svg — 바탕이 화면 전체를 덮는 사각형 하나뿐일 때만(글자가 다른 도형 위에 놓였을 수 있으면 재지 않는다) → [(글자색, 바탕색)]."""
    vb = re.search(r"<svg[^>]*\bviewBox\s*=\s*[\"']\s*([-\d.]+)[\s,]+([-\d.]+)[\s,]+([-\d.]+)[\s,]+([-\d.]+)", c, re.I)
    full = []
    for tag in re.findall(r"<rect\b[^>]*>", c, re.I):
        w, h = _tag_attr(tag, "width"), _tag_attr(tag, "height")
        x, y = _tag_attr(tag, "x") or (vb.group(1) if vb else "0"), _tag_attr(tag, "y") or (vb.group(2) if vb else "0")
        cover = (w == "100%" and h == "100%") or bool(vb and _num_same(w, vb.group(3)) and _num_same(h, vb.group(4)))
        if cover and _num_same(x, vb.group(1) if vb else 0) and _num_same(y, vb.group(2) if vb else 0):
            full.append(tag)
    shapes = len(re.findall(r"<(?:path|rect|circle|ellipse|line|polyline|polygon)\b", c, re.I))
    if len(full) != 1 or shapes != 1:
        return []
    bg = _rgb(_tag_fill(full[0]))
    if not bg:
        return []
    out = []
    for tag in re.findall(r"<(?:text|tspan)\b[^>]*>", c, re.I):
        fg = _rgb(_tag_fill(tag))
        if fg:
            out.append((fg, bg))
    return out


def _css_color_pairs(c):
    """html — 한 규칙(또는 한 style 속성) 안에 글자색과 바탕색이 함께 적힌 것만 → [(글자색, 바탕색)]. 바탕 그림·그라디언트가 있으면 재지 않는다."""
    blocks = []
    for st in re.findall(r"<style\b[^>]*>(.*?)</style>", c, re.I | re.S):
        blocks += re.findall(r"\{([^{}]*)\}", st)
    blocks += re.findall(r"""style\s*=\s*"([^"]*)\"""", c, re.I) + re.findall(r"style\s*=\s*'([^']*)'", c, re.I)
    out = []
    for b in blocks:
        if re.search(r"background-image\s*:|gradient\(|url\(", b, re.I):
            continue
        fg = re.search(r"(?<![\w-])color\s*:\s*([^;]+)", b, re.I)
        bg = re.search(r"(?<![\w-])background(?:-color)?\s*:\s*([^;]+)", b, re.I)
        if fg and bg:
            a, d = _rgb(fg.group(1)), _rgb(bg.group(1))
            if a and d:
                out.append((a, d))
    return out


def _contrast_fact(pairs):
    """[(글자색, 바탕색)] → (사실 1구절, 결함 1구절) — 짝이 없으면 ('', '')."""
    if not pairs:
        return "", ""
    r, fg, bg = min((contrast_ratio(a, b), a, b) for a, b in pairs)
    hx = lambda t: "#%02x%02x%02x" % t                      # noqa: E731
    fact = f"글자·바탕 명암비 최저 {r:.2f}:1({hx(fg)} / {hx(bg)} · 잰 짝 {len(pairs)})"
    return fact, (f"낮은 명암비 {r:.2f}:1" if r < CONTRAST_MIN else "")


def design_lint(form, code):
    """출품 코드의 사실 점검 → dict(line, defects[]). svg: viewBox · 도형 수 · 색 수 · 글자 요소 · 외부 참조 · 래스터 내장 · 스크립트 /
       html(영상 장면 포함): 외부 참조 · 가장 작은 글자(px) · 색 수 · 낱말 단위 줄바꿈 · 그림 요소 / 두 꼴 모두: 글자·바탕 명암비(같은 곳에 두 색이
       함께 적혀 잴 수 있을 때만). 그 밖 꼴은 빈 줄."""
    c = str(code or "")
    D, F = [], []
    cols = len(set(x.lower().replace(" ", "") for x in _COLOR.findall(c)))
    ext = len(_EXT_REF.findall(c))
    if form == "svg":
        vb = bool(re.search(r"<svg[^>]*\bviewBox\s*=", c, re.I))
        shapes = len(re.findall(r"<(?:path|rect|circle|ellipse|line|polyline|polygon)\b", c, re.I))
        texts = len(re.findall(r"<text\b", c, re.I))
        raster = len(re.findall(r"<image\b|data:image/(?:png|jpe?g|gif|webp)", c, re.I))
        script = len(re.findall(r"<script\b|<foreignObject\b", c, re.I))
        F += [f"viewBox {'있음' if vb else '없음'}", f"도형 {shapes}", f"색 {cols}", f"글자 요소 {texts}", f"외부 참조 {ext}", f"래스터 내장 {raster}"]
        if not vb:
            D.append("viewBox 없음")
        if ext:
            D.append("외부 참조")
        if raster:
            D.append("래스터 내장")
        if script:
            D.append("스크립트·foreignObject")
            F.append(f"스크립트 {script}")
        if shapes == 0:
            D.append("도형 없음")
        cf, cd = _contrast_fact(_svg_color_pairs(c))
    elif form in ("html", "video"):
        sizes = [float(x) for x in re.findall(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", c, re.I)]
        keep = bool(re.search(r"word-break\s*:\s*keep-all", c, re.I))
        imgs = len(re.findall(r"<img\b", c, re.I))
        F += [f"외부 참조 {ext}", "가장 작은 글자 " + (f"{min(sizes):g}px" if sizes else "모름(px 지정 없음)"), f"색 {cols}",
              f"낱말 단위 줄바꿈 {'있음' if keep else '없음'}", f"그림 요소 {imgs}"]
        if ext:
            D.append("외부 참조")
        if sizes and min(sizes) < (20 if form == "html" else 24):
            D.append(f"작은 글자 {min(sizes):g}px")
        cf, cd = _contrast_fact(_css_color_pairs(c))
    else:
        return dict(line="", defects=[])
    if cf:
        F.append(cf)
    if cd:
        D.append(cd)
    return dict(line=" · ".join(F) + (" → 결함: " + ", ".join(D) if D else ""), defects=D)


# ================================================================== Research — 출처 등급(언어모델 0)
_URL = re.compile(r"https?://[^\s<>\")\]】」』|]+", re.I)
_T_OFFICIAL = re.compile(r"(?:^|\.)(?:law\.go\.kr|scourt\.go\.kr|ccourt\.go\.kr|moleg\.go\.kr|assembly\.go\.kr|kosis\.kr|index\.go\.kr|"
                         r"un\.org|imo\.org|icao\.int|itlos\.org|icj-cij\.org|wto\.org|oecd\.org|europa\.eu|hcch\.net|uncitral\.org|unidroit\.org|"
                         r"w3\.org|ietf\.org|rfc-editor\.org|iso\.org|iec\.ch|unicode\.org|ecma-international\.org|"
                         r"legislation\.gov\.uk|govinfo\.gov|ecfr\.gov|supremecourt\.gov|e-gov\.go\.jp|gesetze-im-internet\.de|legifrance\.gouv\.fr)$|"
                         r"\.go\.kr$|\.gov$|\.gov\.[a-z]{2}$|\.go\.jp$|\.gouv\.fr$|\.int$|\.mil$", re.I)
_T_SCHOLAR = re.compile(r"(?:^|\.)(?:doi\.org|kci\.go\.kr|riss\.kr|dbpia\.co\.kr|kiss\.kstudy\.com|earticle\.net|scholar\.google\.[a-z.]+|jstor\.org|ssrn\.com|"
                        r"springer\.com|link\.springer\.com|wiley\.com|onlinelibrary\.wiley\.com|tandfonline\.com|cambridge\.org|oup\.com|academic\.oup\.com|"
                        r"sciencedirect\.com|heinonline\.org|arxiv\.org|nature\.com|science\.org|sagepub\.com|brill\.com|nanet\.go\.kr|crossref\.org|worldcat\.org)$|"
                        r"\.ac\.kr$|\.edu$|\.ac\.[a-z]{2}$|\.edu\.[a-z]{2}$", re.I)
_T_NEWS = re.compile(r"(?:^|\.)(?:yna\.co\.kr|yonhapnews\.co\.kr|chosun\.com|joongang\.co\.kr|donga\.com|hani\.co\.kr|khan\.co\.kr|mk\.co\.kr|hankyung\.com|"
                     r"lawtimes\.co\.kr|sedaily\.com|kbs\.co\.kr|sbs\.co\.kr|imbc\.com|ytn\.co\.kr|newsis\.com|news1\.kr|reuters\.com|apnews\.com|bbc\.com|bbc\.co\.uk|"
                     r"nytimes\.com|wsj\.com|ft\.com|bloomberg\.com|theguardian\.com|lloydslist\.com|tradewindsnews\.com|splash247\.com)$|news|press|times|daily|herald", re.I)
_T_LOW = re.compile(r"(?:^|\.)(?:namu\.wiki|wikipedia\.org|tistory\.com|blog\.naver\.com|m\.blog\.naver\.com|brunch\.co\.kr|velog\.io|medium\.com|"
                    r"reddit\.com|quora\.com|youtube\.com|youtu\.be|cafe\.naver\.com|dcinside\.com|kin\.naver\.com)$|blog|wiki", re.I)
TIERS = ("공식·1차", "학술", "언론", "위키·블로그", "기타")


def tier_of(url):
    m = re.match(r"https?://([^/:?#]+)", str(url or ""), re.I)
    if not m:
        return "기타"
    h = m.group(1).lower()
    h = h[4:] if h.startswith("www.") else h
    if _T_SCHOLAR.search(h):                      # kci.go.kr·nanet.go.kr 은 학술 색인(go.kr 보다 먼저)
        return "학술"
    if _T_OFFICIAL.search(h):
        return "공식·1차"
    if _T_LOW.search(h):
        return "위키·블로그"
    if _T_NEWS.search(h):
        return "언론"
    return "기타"


def source_tiers(text):
    """글 안 URL 의 등급별 수(같은 URL 은 한 번) → dict(total, by, line). URL 이 없으면 total 0 · line ''."""
    seen, by = set(), {t: 0 for t in TIERS}
    for u in _URL.findall(str(text or "")):
        u = u.rstrip(".,;:·)")
        if u in seen:
            continue
        seen.add(u)
        by[tier_of(u)] += 1
    n = len(seen)
    if not n:
        return dict(total=0, by=by, line="")
    return dict(total=n, by=by, line="출처 등급 — " + " · ".join(f"{t} {by[t]}" for t in TIERS if by[t]) + f"(URL {n}개 · 기계 분류)")


def source_line(text, pk=None):
    """Research 결과 머리에 붙일 줄 — (줄, 경고인가). 법령·조약·통계 팩인데 공식·1차 출처가 하나도 없으면 ⚠, 아니면 ⓘ."""
    s = source_tiers(text)
    if not s["total"]:
        return "", False, s
    need = (pk or {}).get("id") in ("law_kr", "law_intl", "stats")
    if need and not s["by"]["공식·1차"]:
        return "⚠ 결론 글에 공식·1차 출처 URL 이 없음 — " + s["line"], True, s
    low = s["by"]["위키·블로그"]
    if low and low * 2 >= s["total"]:
        return "⚠ 출처의 절반 이상이 위키·블로그 — " + s["line"], True, s
    return "ⓘ " + s["line"], False, s


# ================================================================== 종합 엔진(좌석 밖 호출) 고르기
SYNTH_ENGINES = ("claude", "codex", "gemini")


def synth_opt(d):
    """호출 몸통의 synth_engine(또는 features.synth_engine 글) → claude·codex·gemini 중 하나 · 아니면 ''."""
    v = (d or {}).get("synth_engine")
    if not isinstance(v, str) or not v.strip():
        f = (d or {}).get("features")
        v = f.get("synth_engine") if isinstance(f, dict) else ""
    v = str(v or "").strip().lower()
    v = {"chatgpt": "codex", "gpt": "codex", "openai": "codex", "google": "gemini", "agy": "gemini", "anthropic": "claude"}.get(v, v)
    return v if v in SYNTH_ENGINES else ""


def synth_engine(job=None):
    """좌석 밖 호출(종합·사회자·검증대장·서기)을 맡을 엔진 — ①이 질의의 synth_engine ②값 칸 r5s.synth.engine ③claude."""
    if not master():
        return "claude"
    v = str(((job or {}).get("_r5s") or {}).get("synth_engine") or "").strip().lower()
    if v not in SYNTH_ENGINES:
        v = str(conf("synth").get("engine") or "").strip().lower()
    return v if v in SYNTH_ENGINES else "claude"
