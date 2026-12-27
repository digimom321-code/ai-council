# -*- coding: utf-8 -*-
"""회차 5U — Design 영상의 스타일 규칙 파일(style_rules_v1.json) 한 벌.

 load()   규칙 파일 읽기
 block()  좌석에 주는 글 — 파일에서 기계로 만든 한 덩어리(모든 좌석이 같은 글 · SHA-256 은 council_eng 가 적는다)
 measure() · check()  같은 파일로 출품을 잰다(기계로 잴 수 있는 항목만)
r5q.style_rules 가 켜졌을 때만 글이 붙는다(기본 끔). 브리프가 색·위치를 정했으면 브리프가 먼저다.
"""
import json
import os
import re
import subprocess


def _m():
    import council_media
    return council_media


def path(name=None):
    name = name or "style_rules_v1.json"
    return name if os.path.isabs(name) else os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def load(name=None):
    with open(path(name), encoding="utf-8") as fh:
        return json.load(fh)


def block(d):
    """규칙(갈리지 않은 항목)만 차례대로 — 같은 파일이면 언제나 같은 글."""
    ls = [f"- {r['name']}: {r['say']}" for r in d["rules"]]
    return "[스타일 규칙 — 모든 출품에 같다]\n" + d["head"] + "\n" + "\n".join(ls)


def norm_len(s):
    return len(re.sub(r"[\s\W_]+", "", s or ""))


def contrast(a, b):
    def lum(h):
        v = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return round((x + 0.05) / (y + 0.05), 1)


def ground_share(mp4, n=12):
    """바탕색 한 가지가 화면에서 차지하는 비율(%) — 고르게 뽑은 n장의 중앙값. 화면을 96×96으로 줄여 가장 흔한 색에서 세 채널 모두 24 안쪽을 센다."""
    M = _m()
    ff = M.find_tool("ffmpeg")
    dur = float(M.inspect(mp4).get("duration") or 0)
    if not dur:
        return None
    w = 96
    p = subprocess.run([ff, "-nostdin", "-v", "error", "-i", mp4, "-vf", f"fps={n / dur:.6f},scale={w}:{w}:flags=neighbor,format=rgb24", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=180)
    size, out = w * w * 3, []
    for k in range(len(p.stdout) // size):
        b = p.stdout[k * size:(k + 1) * size]
        px = [(b[i], b[i + 1], b[i + 2]) for i in range(0, size, 3)]
        cnt = {}
        for r, g, bl in px:
            q = (r >> 4, g >> 4, bl >> 4)
            cnt[q] = cnt.get(q, 0) + 1
        q = max(cnt, key=cnt.get)
        sel = [x for x in px if (x[0] >> 4, x[1] >> 4, x[2] >> 4) == q]
        c = [sum(x[i] for x in sel) / len(sel) for i in range(3)]
        out.append(100 * sum(1 for x in px if max(abs(x[i] - c[i]) for i in range(3)) <= 24) / len(px))
    out.sort()
    return round(out[len(out) // 2], 1) if out else None


def srt_texts(path_):
    try:
        with open(path_, encoding="utf-8") as fh:
            t = fh.read().replace("\r", "")
    except OSError:
        return []
    return [[x for x in m.split("\n") if x.strip()] for m in re.findall(r"-->.*\n((?:.+\n?)+)", t)]


def measure(mp4, srt="", fade=None):
    """출품에서 잰 값 — 못 재면 None(0 으로 적지 않는다). fade = 장면이 바뀌는 데 걸린 초(시각 맞춤이 켜졌을 때만 안다)."""
    caps = srt_texts(srt) if srt else []
    lens = [norm_len(x) for c in caps for x in c]
    return dict(line_chars=max(lens) if lens else None, lines=max(len(c) for c in caps) if caps else None,
                ground=ground_share(mp4) if mp4 and os.path.isfile(mp4) else None, scene_move=fade)


def check(d, vals):
    """규칙마다 (이름, 값, 허용 범위, 판정) — 기계로 못 재는 항목·값이 없는 항목은 SKIP."""
    out = []
    for r in d["rules"]:
        lo, hi = r["range"]
        v = vals.get(r["key"]) if r.get("machine") else None
        out.append(dict(name=r["name"], value=v, range=[lo, hi],
                        verdict="SKIP" if v is None else "PASS" if (lo is None or v >= lo) and (hi is None or v <= hi) else "WARN"))
    return out
