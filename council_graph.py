# -*- coding: utf-8 -*-
"""council_graph.py — 좌석끼리의 논의를 그림 자료와 지식그래프 노트로 바꾼다(언어모델 0 · 표준 라이브러리만).

  graph_data(payload)  — /api/view 의 JSON → 논의 그림 자료 {seats, points, claims}(static/council_graph.js 가 그린다)
  build_notes(payload) — 같은 자료 → 지식그래프 노트 {상대 경로: 글}. 볼트의 노트 색인([[이름]])과 쟁점 노트 꼴(물음·내 견해·근거 자료·이어진 쟁점)을 함께 지킨다
  write_notes(vault, notes) — 볼트 안 60_Synthesis/합의부/ 에 쓴다. 사람이 고친 노트는 덮지 않는다

노트에는 질문과 답이 들어가므로 비공개 볼트에만 쓴다. 이 저장소 폴더 안으로는 쓰지 않는다.
"""
import hashlib
import json
import os
import re

FOLDER = "60_Synthesis/합의부"
AGREE = re.compile(r"^(문제\s*없음|원문\s*일치|이상\s*없음|맞음|일치)")
AGAINST = re.compile(r"^(틀림|틀린|문제\s*있음|오류|잘못|사실과\s*다름|출처에\s*반대)")
KIND_KO = dict(against="반박", weak="근거 부족", support="지지")
_URL = re.compile(r"https?://[^\s|)\]]+")
_DOI = re.compile(r"(?<![\w/.])10\.\d{4,9}/[^\s|)\]·]+")
HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "<!-- 합의부 자동 노트 "


def _claims(body, seat_of):
    """종합 글 끝 「주장별 근거 대조표」의 행. 칸 이름으로 찾으므로 칸 차례가 바뀌어도 된다."""
    i = (body or "").rfind("## 주장별 근거 대조표")
    if i < 0:
        return []
    head, out = None, []
    for ln in body[i:].splitlines():
        if not ln.startswith("|"):
            continue
        c = [x.strip().replace("\\|", "|") for x in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
        if head is None:
            head = c
            continue
        if len(c) != len(head) or not re.fullmatch(r"\d+", c[0]):
            continue
        r = dict(zip(head, c))
        src = r.get("근거", "")
        urls = [u.rstrip(".,") for u in _URL.findall(src)]
        doi = _DOI.search(_URL.sub("", src))
        mach = r.get("기계 검증", "")
        out.append(dict(n=int(c[0]), text=r.get("주장", ""), seats=[seat_of[s] for s in re.split(r"\s*[,·]\s*", r.get("말한 좌석", "")) if s in seat_of],
                        core=r.get("결론 의존", "").startswith("예"), disputed=r.get("반박 다툼", "").startswith("예"),
                        ok="기계 PASS" in mach, state=_state(mach), url=urls[0] if urls else "", doi=doi.group(0).rstrip(".,") if doi else "", source=src))
    return out


def _state(m):
    """기계 검증 칸을 네 갈래로. pass 사건번호·조문·DOI 가 실제로 있음 / value 출처 쪽에서 주장 값을 찾음 / link 링크만 열림 / fail 없는 것으로 나옴 / 빈 값."""
    if "기계 PASS" in m:
        return "pass"
    if "기계 FAIL" in m:
        return "fail"
    v = re.search(r"값 (\d+)/(\d+) 있음", m)
    return "value" if v and v.group(1) == v.group(2) != "0" else "link" if "URL 열림" in m else ""


def kind_of(why):
    """검토 한 건의 방향. support 문제없다고 확인 / against 틀렸다고 반박 / weak 근거가 없거나 모자란다는 지적(그 밖의 지적도 여기)."""
    return "support" if AGREE.match(why) else "against" if AGAINST.match(why) else "weak"


def title_of(question):
    """질문에서 화면과 노트에 쓸 제목. 종류별 지시문 뒤의 「[질문]」부터 보고, 첫 줄이 짧은 머리말이면 다음 줄을 붙인다."""
    q = (question or "").split("\n## 호출자")[0]
    m = re.search(r"(?m)^\[질문\]\s*$", q)
    q = q[m.end():] if m else q
    ls = [re.sub(r"^[#>\-\s]+", "", x).strip() for x in q.splitlines()]
    ls = [x for x in ls if x]
    if not ls:
        return ""
    t = re.split(r"(?<=[.?!])\s", ls[0])[0].rstrip(".")
    if len(t) < 14 and len(ls) > 1 and t != ls[0]:
        t += ": " + re.split(r"(?<=[.?!])\s", ls[1])[0].rstrip(".")
    return t if len(t) <= 90 else t[:88].rstrip() + "…"


def graph_data(p):
    seats, seat_of = [], {}
    for s in p.get("seats") or []:
        if s.get("key") in seat_of.values():
            continue
        label = re.split(r"\s+—\s+", s.get("label") or s.get("key") or "")[0]
        sec = int(round(float(s.get("sec") or 0)))
        seat_of[label] = s.get("key")
        seats.append(dict(key=s.get("key"), label=label, sub=(f"{sec // 60}분 {sec % 60}초" if sec >= 60 else f"{sec}초") + " 만에 답했습니다." if sec else ""))
    keys = set(seat_of.values())
    pts = []
    for i, d in enumerate(p.get("disputes") or []):
        to = (d.get("target") or {}).get("좌석") or seat_of.get((d.get("target") or {}).get("위치") or "", "")
        frm = d.get("seat") or ""
        if frm not in keys or to not in keys or frm == to:
            continue
        m = re.sub(r"^\[[^\]]*→[^\]]*\]\s*", "", d.get("claim") or "").strip()
        a, _, b = m.partition(" — ")
        pts.append({"n": d.get("n") or i + 1, "from": frm, "to": to, "claim": a.strip(), "why": b.strip(), "hi": d.get("severity") == "상",
                    "ok": bool(AGREE.match(b.strip())), "kind": kind_of(b.strip()), "url": (d.get("evidence") or {}).get("url") or ""})
    return dict(seats=seats, points=pts, claims=_claims(p.get("body_md") or "", seat_of))


# ---------- 지식그래프 노트
def _name(s, n):
    """노트 이름으로 쓸 수 있는 글자만. Windows 와 [[링크]] 에서 못 쓰는 글자를 뺀다."""
    s = re.sub(r"[\\/:*?\"<>|\[\]#^\x00-\x1f]", " ", s or "")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:n].rstrip(" .")


def _y(v):
    return json.dumps(v, ensure_ascii=False)


def _key(u):
    return re.sub(r"(\.pdf)?(#.*)?$", "", (u or "").rstrip("/")).lower().rstrip("/")


def _front(title, typ, run, when, project, topic, kw):
    return "\n".join(["---", "title: " + _y(title), "type: " + typ, f"tags: [합의부, {typ}]", "category: 60_Synthesis",
                      *(["project: " + _y(project)] if project else []), "run_id: " + _y(run), "status: 초안", "api_verified: false", *kw,
                      "created: " + when, "updated: " + when, "과제: " + _y(project or ""), "세부주제: " + _y(topic), "상태: " + _y("검토 중"), "---", ""])


def build_notes(p, title="", when="", project="", kind=""):
    """{상대 경로: 글}. 목차 1 · 주장 · 지적 · 좌석(회차끼리 함께 쓰는 노트). 문제없다는 확인은 목차에만 적는다."""
    g = graph_data(p)
    if not (g["claims"] or g["points"]):
        return {}
    run = str(p.get("run_id") or "")[:10]
    tail = "합의부" + run[:6]
    q = (p.get("question") or "").split("\n## 호출자")[0].strip()
    title = _name(title or title_of(p.get("question")) or "합의부 논의", 44).lstrip("# ")
    topic = "합의부 " + title
    hub = f"{title}_{tail}_index"
    sub = f"{FOLDER}/{when} {title[:30].rstrip()} {run[:6]}".replace("  ", " ")
    nm = {s["key"]: s["label"] for s in g["seats"]}
    seat = {k: f"합의부 좌석 {v}" for k, v in nm.items()}
    bad, good = [x for x in g["points"] if not x["ok"]], [x for x in g["points"] if x["ok"]]
    bad.sort(key=lambda x: (not x["hi"], x["n"]))
    C = {c["n"]: f"C_{c['n']:03d}_{_name(c['text'], 40)}_{tail}" for c in g["claims"]}
    Q = {x["n"]: f"Q_{i + 1:02d} {_name(x['claim'], 40)}_{tail}" for i, x in enumerate(bad)}
    # 같은 출처를 다룬 주장과 지적만 잇는다. 뜻을 짐작해 잇지 않는다
    near = {(c["n"], x["n"]) for c in g["claims"] for x in bad if x["url"] and _key(x["url"]) in {_key(c["url"]), _key("https://doi.org/" + c["doi"]) if c["doi"] else "-"}}
    out = {}
    L = lambda t, a=None: f"[[{t}|{a}]]" if a else f"[[{t}]]"          # noqa: E731
    who = lambda ks: ", ".join(L(seat[k], nm[k]) for k in ks if k in seat)  # noqa: E731
    draft = "> **[초안]** 합의부가 낸 답에서 자동으로 옮겼습니다. 원문으로 확인하기 전에는 인용하지 않습니다.\n"
    for c in g["claims"]:
        rel = [Q[x["n"]] for x in bad if (c["n"], x["n"]) in near]
        out[f"{sub}/{C[c['n']]}.md"] = _front(c["text"][:120], "council/claim", run, when, project, topic, [f"core: {str(c['core']).lower()}", f"disputed: {str(c['disputed']).lower()}"]) + "\n".join([
            f"# {C[c['n']]}", "", draft, "## 물음", "", c["text"], "", "## 내 견해", "", "## 근거 자료", "", f"- {c['source'] or '(적힌 근거 없음)'}",
            f"- 기계 확인: {'DOI가 실제로 있음' if c['ok'] else '확인하지 못함'}", "", "## 이어진 쟁점", "", *[f"- {L(r)}" for r in rel], f"- 허브: {L(hub)}", "",
            "## 합의부 논의", "", f"- 말한 좌석: {who(c['seats']) or '(없음)'}", f"- 결론의 근거: {'예' if c['core'] else '아니오'}", f"- 다툼: {'있음' if c['disputed'] else '없음'}", ""])
    for x in bad:
        rel = [C[c["n"]] for c in g["claims"] if (c["n"], x["n"]) in near]
        out[f"{sub}/{Q[x['n']]}.md"] = _front(x["claim"][:120], "council/issue", run, when, project, topic, [f"severity: {'상' if x['hi'] else '중'}", f"stance: {KIND_KO[x['kind']]}"]) + "\n".join([
            f"# {Q[x['n']]}", "", draft, "## 물음", "", x["claim"], "", "## 내 견해", "", "## 근거 자료", "", f"- {x['url'] or '(적힌 근거 없음)'}", "",
            "## 이어진 쟁점", "", *[f"- {L(r)}" for r in rel], f"- 허브: {L(hub)}", "", "## 합의부 논의", "",
            f"- 갈래: {KIND_KO[x['kind']]}", f"- 지적한 좌석: {who([x['from']])}", f"- 지적받은 답: {who([x['to']])}", f"- 지적한 까닭: {x['why'] or '(적지 않음)'}", ""])
    out[f"{sub}/{hub}.md"] = _front(title, "council/index", run, when, project, topic, ["kind: " + _y(kind)] if kind else []) + "\n".join([
        f"# {hub}", "", draft, "## 물음", "", re.sub(r"(?m)^#{1,2}(?=[ \t])", "###", q)[:2000], "", "## 내 견해", "", "## 근거 자료", "", f"- 합의부 결과: run {run}", "",
        "## 이어진 쟁점", "", *[f"- {L(Q[x['n']])}" for x in bad], "", "## 합의부 논의", "",
        "| 항목 | 건수 |", "|---|---|", f"| 좌석 | {len(nm)} |", f"| 종합에 오른 주장 | {len(C)} |", f"| 결론의 근거가 된 주장 | {sum(c['core'] for c in g['claims'])} |", f"| 지적 | {len(bad)} |", f"| 문제없다는 확인 | {len(good)} |", "",
        "- 좌석: " + who(nm), *[f"- 주장: {L(C[c['n']])}" for c in g["claims"]], *[f"- 확인: {nm[x['from']]}, {nm[x['to']]}의 답. {x['claim']}" for x in good], ""])
    for k, v in nm.items():
        out[f"{FOLDER}/{seat[k]}.md"] = "\n".join(["---", "title: " + _y(seat[k]), "type: council/seat", "tags: [합의부, council/seat]", "category: 60_Synthesis", "---", "",
                                                  f"# {seat[k]}", "", f"합의부에서 {v} 좌석이 낸 주장과 지적이 이 노트로 이어집니다.", ""])
    return {k: _stamp(v) for k, v in out.items()}


def _stamp(t):
    """끝에 글의 지문을 적는다. 다음에 다시 쓸 때 지문이 맞으면 사람이 고치지 않은 노트다."""
    t = t.rstrip() + "\n"
    return t + f"\n{MARK}{hashlib.sha256(t.encode('utf-8')).hexdigest()[:16]} -->\n"


def untouched(t):
    i = t.rfind("\n" + MARK)
    return i >= 0 and t[i:].strip() == _stamp(t[:i]).rstrip().rsplit("\n", 1)[-1]


def write_notes(vault, notes):
    """{written, kept, same, gone}. 사람이 고친 노트는 kept 로 남긴다. 볼트가 아니거나 이 저장소 안이면 쓰지 않는다."""
    root = os.path.realpath(vault or "")
    if not vault or not os.path.isdir(os.path.join(root, "60_Synthesis")):
        raise ValueError("지식그래프 볼트를 찾지 못했습니다")
    if (root + os.sep).startswith(os.path.realpath(HERE) + os.sep):
        raise ValueError("저장소 폴더 안에는 노트를 쓰지 않습니다")
    r = dict(written=[], kept=[], same=[], gone=[])
    for rel, text in notes.items():
        p = os.path.realpath(os.path.join(root, rel))
        if not p.startswith(os.path.join(root, *FOLDER.split("/")) + os.sep):
            raise ValueError("노트 자리가 합의부 폴더 밖입니다")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                old = fh.read()
            if old == text:
                r["same"].append(rel)
                continue
            if not untouched(old):
                r["kept"].append(rel)
                continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, p)
        r["written"].append(rel)
    # 같은 회차를 다시 종합해 없어진 주장·지적의 노트는 치운다. 우리가 쓰고 사람이 손대지 않은 것만
    now = {os.path.realpath(os.path.join(root, k)) for k in notes}
    for sub in {os.path.dirname(x) for x in now} - {os.path.join(root, *FOLDER.split("/"))}:
        for n in os.listdir(sub) if os.path.isdir(sub) else []:
            p = os.path.join(sub, n)
            if n.endswith(".md") and p not in now:
                with open(p, encoding="utf-8") as fh:
                    ours = untouched(fh.read())
                if ours:                                # Windows는 열린 파일을 지우지 못하므로 닫은 뒤에 치운다
                    os.remove(p)
                    r["gone"].append(os.path.relpath(p, root).replace(os.sep, "/"))
    return r


def save_run(vault, payload, meta, on=True):
    """끝난 회차 하나를 노트로 남기고 기록 한 줄을 돌려준다. 끔·시험 회차·볼트 없음이면 쓰지 않는다."""
    c = meta.get("caller") or {}
    if not on:
        return ""
    if str(c.get("track") or "").upper() == "TEST" or (c.get("features") or {}).get("replay"):
        return "지식그래프 노트 안 씀(시험 회차)"
    if not vault or not os.path.isdir(os.path.join(vault, "60_Synthesis")):
        return "지식그래프 노트 안 씀(볼트에 60_Synthesis 없음)"
    notes = build_notes(payload, when=str(meta.get("started_at") or "")[:10], project=str(c.get("project") or ""), kind=str(meta.get("kind") or ""))
    if not notes:
        return "지식그래프 노트 안 씀(옮길 주장·지적 없음)"
    r = write_notes(vault, notes)
    return f"지식그래프 노트 {len(notes)}개(새로 씀 {len(r['written'])}, 사람이 고쳐 둔 것 {len(r['kept'])}, 치움 {len(r['gone'])})"
