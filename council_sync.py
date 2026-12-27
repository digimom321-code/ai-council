# -*- coding: utf-8 -*-
"""회차 5U — Design 영상의 시각 맞춤. 장면·자막·소리가 같은 시계(실제로 말한 때)를 쓰게 한다.

council_media.video_pipeline 이 값 칸 r5q.video_sync 가 켜졌을 때만 부른다(기본 끔 — 끄면 이 파일은 읽히지 않는다).
 ① 말한 때    speech_times()  — 무음 구간(ffmpeg) + 받아쓰기 단어 시각 → 문장마다 (시작, 끝)
 ② 자막 시각  cues()          — 글은 대본 그대로 · 시각은 ①
 ③ 장면 시각  fill_scenes()   — 좌석이 적은 CSS 변수 --scene2 … 에 ①을 채움(변수가 없으면 현행대로 · 점검에 드러냄)
 ④ 녹화·합성  record() · compose() — 녹화 앞부분을 어림(0.4초)으로 자르지 않고 표지 색이 걷힌 프레임부터 쓴다
              실시간 녹화라 기기가 바쁘면 화면이 밀린다(5U 실측: 4개 동시 = 5~12프레임) → 한 번에 하나 · 화면 밖 띠로 장면이
              실제로 바뀐 때를 재서 그만큼 시각을 되맞춘다(띠는 합성 때 잘라 낸다)
 ⑤ 말 잘림    fit_rate()      — 넘치면 음성을 max_rate_pct 까지만 빠르게 · 그래도 넘치면 자르지 않고 길이를 늘려 결함으로 적는다
 ⑥ 점검       check()         — 말 잘림 · 자막 시각 어긋남 · 자막 잔존
"""
import json
import math
import os
import re
import subprocess
import sys
import threading

_REC_LOCK = threading.Lock()             # 녹화는 한 번에 하나
STRIP = 16                               # 화면 밖 시각 띠 높이(px) — 결과 영상에는 없다
DRIFT_MAX = 0.5                          # 되맞출 수 있는 밀림 상한(초) — 넘으면 다시 녹화


def _m():
    import council_media
    return council_media


def resolve(job):
    """이번 질의의 시각 맞춤 값 — 꺼져 있으면 None. 작업자 기기에는 이 dict 가 entry.json 의 sync 칸으로 간다."""
    M = _m()
    if not M.on(job, "video_sync"):
        return None
    return {k: v for k, v in M.conf("video_sync").items() if k != "enabled"}


def sentences(script):
    return [s.strip() for s in re.split(r"(?<=[.!?。…])\s+|\n+", script or "") if s.strip()]


def _norm(s):
    return re.sub(r"[\s\W_]+", "", s or "")


# ------------------------------------------------------------------ ① 말한 때
def silences(path, db=-35, dmin=0.05):
    """무음 구간 [(시작, 끝)] 과 전체 길이(초)."""
    M = _m()
    ff, fp = M.find_tool("ffmpeg"), M.find_tool("ffprobe")
    rc, o, _ = M._run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], 60)
    m = re.search(r"[\d.]+", o or "")
    dur = float(m.group(0)) if m else 0.0
    rc, o, _ = M._run([ff, "-nostdin", "-hide_banner", "-i", path, "-af", f"silencedetect=noise={db}dB:d={dmin}", "-f", "null", "-"], 120)
    out, st = [], None
    for k, v in re.findall(r"silence_(start|end): (-?[\d.]+)", o or ""):
        if k == "start":
            st = max(0.0, float(v))
        elif st is not None:
            out.append((st, float(v)))
            st = None
    if st is not None:
        out.append((st, dur))
    return out, dur


def _word_ends(sents, words):
    """받아쓰기 단어 [(시작, 끝, 글)] → 문장마다 마지막 단어가 끝난 때. 글자가 틀리게 들려도 앞뒤 글자 맞춤으로 자리를 찾는다."""
    import difflib
    heard, own = "", []
    for i, w in enumerate(words):
        t = _norm(w[2])
        heard += t
        own += [i] * len(t)
    said = "".join(_norm(s) for s in sents)
    if not heard or not said:
        return []
    mp = {}
    for a, b, n in difflib.SequenceMatcher(None, said, heard, autojunk=False).get_matching_blocks():
        for k in range(n):
            mp[a + k] = b + k
    ends, pos = [], 0
    for s in sents:
        pos += len(_norm(s))
        i = pos - 1
        while i >= 0 and i not in mp:
            i -= 1
        ends.append(words[own[mp[i]]][1] if i >= 0 else None)
    return ends


def speech_times(mp3, script, words=None, c=None):
    """→ dict(spans=[(시작, 끝)], end=말이 끝난 때, dur, method). 문장 사이 쉼을 못 가르면 spans=[]."""
    c = c or {}
    gmin = float(c.get("gap_min") or 0.25)
    sil, dur = silences(mp3, c.get("gap_db") or -35)
    sents = sentences(script)
    start = sil[0][1] if sil and sil[0][0] <= 0.02 else 0.0
    end = sil[-1][0] if sil and dur - sil[-1][1] <= 0.05 and sil[-1][0] > start else dur
    gaps = [(a, b) for a, b in sil if b - a >= gmin and a > start and b < end]
    need = len(sents) - 1
    r = dict(start=round(start, 3), end=round(end, 3), dur=round(dur, 3), spans=[], method="", n=len(sents))
    if not sents or dur <= 0:
        return dict(r, method="없음")
    if len(gaps) < need:
        return dict(r, method=f"쉼 {len(gaps)} < 문장 사이 {need}")
    pick, how = None, "쉼 길이"
    ends = _word_ends(sents, words or [])
    if need and len(ends) == len(sents) and all(e is not None for e in ends[:-1]):
        got, lo = [], -1
        for e in ends[:-1]:                              # 단어가 끝난 때에서 가장 가까운 쉼(순서 지킴)
            cand = [(abs(g[0] - e), i) for i, g in enumerate(gaps) if i > lo and abs(g[0] - e) <= 0.6]
            if not cand:
                got = None
                break
            lo = min(cand)[1]
            got.append(gaps[lo])
        if got:
            pick, how = got, "단어 시각+쉼"
    if pick is None:
        pick = sorted(sorted(gaps, key=lambda g: g[0] - g[1])[:need]) if need else []
    marks = [start] + [x for a, b in pick for x in (a, b)] + [end]
    r["spans"] = [(round(marks[i], 3), round(marks[i + 1], 3)) for i in range(0, len(marks), 2)]
    return dict(r, method=how)


def fit_rate(end, sec, tail, cap):
    """말이 sec 안에 들어오게 하는 속도(%) — 0 = 그대로. 상한을 넘으면 상한."""
    room = float(sec) - float(tail)
    return 0 if end <= room else min(int(cap), int(math.ceil((end / room - 1) * 100)))


def max_chars(sec, c):
    return int(float(c.get("chars_per_sec") or 4.0) * (float(sec) - float(c.get("tail") or 0.3)))


# ------------------------------------------------------------------ ② 자막 시각
def cues(script, spans, sec, fps=30, gap_frames=3):
    """문장마다 자막 1개 — 말이 시작할 때 뜨고, 다음 문장이 시작하기 gap_frames 앞에서 사라진다. 시각은 프레임에 맞춘다."""
    f = lambda t: math.floor(t * fps + 1e-6) / fps
    out = []
    for i, (s, (a, b)) in enumerate(zip(sentences(script), spans)):
        e = f(spans[i + 1][0]) - gap_frames / fps if i + 1 < len(spans) else float(sec)
        out.append(dict(start=math.floor(f(a) * 1000) / 1000, end=math.floor(max(e, f(a) + 1 / fps) * 1000) / 1000, text=s))
    return out


# ------------------------------------------------------------------ ③ 장면 시각
def scene_vars(html):
    """HTML 이 실제로 쓰는 장면 변수 번호(2 이상)."""
    return sorted({int(x) for x in re.findall(r"var\(\s*--scene(\d+)\b", html or "") if int(x) >= 2})


def scene_starts(spans, fade):
    """장면 k 가 바뀌기 시작할 때 — 전환이 절반을 지나는 때가 문장 k 의 시작 1프레임 앞이 되게(자막이 비는 3프레임 안에서 장면이 바뀐다)."""
    return [0.0] + [round(max(0.0, a - 1 / 30 - float(fade) / 2), 3) for a, _ in spans[1:]]


def fill_scenes(html, spans, c):
    """→ (html, dict(fitted, why, starts)). 변수를 쓰지 않은 출품은 그대로 둔다."""
    ks = scene_vars(html)
    if not ks:
        return html, dict(fitted=False, why="장면 변수 없음", starts=[])
    if ks != list(range(2, len(spans) + 1)):
        return html, dict(fitted=False, why=f"장면 변수 {ks} ≠ 문장 {len(spans)}개", starts=[])
    st = scene_starts(spans, c.get("fade") or 0.3)
    css = "<style id=\"mai-sync\">*{" + "".join(f"--scene{i + 1}:{t:.3f}s!important;" for i, t in enumerate(st)) + "}</style>"
    i = re.search(r"</head>", html, re.I)
    return (html[:i.start()] + css + html[i.start():] if i else css + html), dict(fitted=True, why="", starts=st)


# ------------------------------------------------------------------ ④ 녹화·합성
_FIX = ("content:\"\"!important;position:fixed!important;left:0!important;right:0!important;bottom:0!important;"
        "z-index:2147483647!important;display:block!important;opacity:1!important;pointer-events:none!important;")
_HOLD = ("<style id=\"mai-hold\">*,*::before,*::after{animation-play-state:paused!important}"
         "html::after{top:0!important;height:auto!important;background:rgb(255,0,255)!important;animation:none!important}</style>")
_REC = r'''
import sys,os
from playwright.sync_api import sync_playwright as s
h,o,sec,w,ht=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5])
with s() as p:
    b=p.chromium.launch()
    c=b.new_context(viewport={'width':w,'height':ht},record_video_dir=o,record_video_size={'width':w,'height':ht})
    pg=c.new_page();pg.goto('file:///'+h.replace(os.sep,'/'))
    pg.evaluate("()=>document.fonts.ready.then(()=>true)");pg.wait_for_timeout(400)
    pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>{document.getElementById('mai-hold').remove();requestAnimationFrame(()=>r(true))}))")
    pg.wait_for_timeout(int(sec*1000)+900);pg.close();c.close();b.close()
'''


def hold_html(html, plan):
    """표지를 덧붙인 녹화용 사본. plan = 띠 색이 바뀔 때들(장면 시작 … 끝) — 장면과 같은 애니메이션 시계로 흑·백을 번갈아 켠다."""
    tot = plan[-1] + 1.0
    col = lambda i: "rgb(0,0,0)" if i % 2 == 0 else "rgb(255,255,255)"
    kf = f"0%{{background:{col(0)}}}" + "".join(f"{t / tot * 100:.4f}%{{background:{col(i + 1)}}}" for i, t in enumerate(plan)) + f"100%{{background:{col(len(plan))}}}"
    add = (f"<style id=\"mai-strip\">@keyframes mai-strip{{{kf}}}html::after{{{_FIX}height:{STRIP}px!important;"
           f"animation:mai-strip {tot:.3f}s steps(1,end) both}}</style>" + _HOLD)
    i = re.search(r"</head>", html, re.I)
    return html[:i.start()] + add + html[i.start():] if i else add + html


def record(html, wd, name, sec, size, cuts=(), timeout=180, tries=2):
    """장면을 멈춘 채 열고(표지 색) 풀면서 녹화 → dict(webm, mark=표지가 걷힌 때, plan=[띠가 바뀔 때], real=[실제로 바뀐 때], drift=가장 큰 밀림, tries)."""
    M = _m()
    os.makedirs(wd, exist_ok=True)
    hp = os.path.join(wd, f"{name}.hold.html")
    plan = [round(float(t), 4) for t in cuts if 0.1 < t < sec] + [round(float(sec), 4)]
    with open(hp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(hold_html(html, plan))
    best = dict(webm="", mark=None, plan=plan, real=[], drift=None, tries=0)
    with _REC_LOCK:
        for k in range(1, tries + 1):
            before = set(os.listdir(wd))
            M._run([sys.executable, "-c", _REC, hp, wd, str(sec), str(size), str(size + STRIP)], timeout + int(sec))
            new = [f for f in os.listdir(wd) if f not in before and f.endswith(".webm")]
            best["tries"] = k
            if not new:
                continue
            webm = os.path.join(wd, new[0])
            a, real = marks(webm, size, len(plan))
            d = round(max((x - y for x, y in zip(real, plan)), key=abs), 3) if len(real) == len(plan) else None
            if not best["webm"] or (d is not None and (best["drift"] is None or abs(d) < abs(best["drift"]))):
                best.update(webm=webm, mark=a, real=real, drift=d)
            if d is not None and abs(d) <= DRIFT_MAX:
                break
    return best


def marks(webm, size, n):
    """(시작 표지가 걷힌 때, 그 뒤 띠 색이 바뀐 때 n개 — 표지가 걷힌 때부터 센 초)."""
    M = _m()
    ff, fp = M.find_tool("ffmpeg"), M.find_tool("ffprobe")
    rc, o, _ = M._run([fp, "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", webm], 120)
    pts = [float(x) for x in re.findall(r"^\s*([\d.]+)", o or "", re.M)]
    p = subprocess.run([ff, "-nostdin", "-v", "error", "-i", webm, "-vf", f"crop={size}:{STRIP - 8}:0:{size + 4},scale=1:1:flags=area,format=rgb24",
                        "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True, timeout=180)
    px = [tuple(p.stdout[i:i + 3]) for i in range(0, len(p.stdout) - 2, 3)]
    kind = ["M" if r > 180 and g < 90 and b > 180 else "W" if g > 128 else "K" for r, g, b in px]
    a, real, last = None, [], None
    for i, (t, k) in enumerate(zip(pts, kind)):
        if a is None:
            if i and kind[i - 1] == "M" and k != "M":
                a, last = t, "K"
        if a is not None and k in "KW" and k != last:
            real.append(round(t - a, 4))
            last = k
    return a, real[:n]


def warp_expr(plan, real):
    """녹화가 밀린 만큼 되맞추는 setpts 식 — 실제로 바뀐 때(real)를 바뀔 때(plan)로 옮기고 그 사이는 비례. 밀림이 없으면 ''."""
    if len(plan) != len(real) or not plan or max(abs(a - b) for a, b in zip(plan, real)) < 0.02:
        return ""
    P, R = [0.0] + list(plan), [0.0] + list(real)
    ex = f"T+{P[-1] - R[-1]:.4f}"
    for i in range(len(P) - 2, -1, -1):
        if R[i + 1] - R[i] <= 0:
            return ""
        ex = f"if(lt(T,{R[i + 1]:.4f}),{P[i]:.4f}+(T-{R[i]:.4f})*{(P[i + 1] - P[i]) / (R[i + 1] - R[i]):.6f},{ex})"
    return f"({ex})/TB"


def compose_args(ff, webm, t0, mp3, srt_name, out_mp4, sec, fps, style, size, warp=""):
    vf = f"[0:v]trim=start={t0:.4f},setpts=PTS-STARTPTS" + (f",setpts='{warp}'" if warp else "")
    vf += f",crop={size}:{size}:0:0,fps={fps},tpad=stop_mode=clone:stop_duration=2"
    vf += (f",subtitles={srt_name}:force_style='{style}'" if srt_name else "") + "[v]"
    return ([ff, "-y", "-loglevel", "error", "-i", webm] + (["-i", mp3] if mp3 else []) + ["-filter_complex", vf, "-map", "[v]"]
            + (["-map", "1:a", "-c:a", "aac", "-b:a", "128k", "-af", "apad"] if mp3 else [])
            + ["-t", f"{sec:.3f}", "-r", str(fps), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", out_mp4])


def compose(rec, mp3, srt_path, out_mp4, sec, size, fps=30):
    """녹화(표지가 걷힌 때부터 · 밀린 만큼 되맞춤) + 음성 + 자막 → mp4. 화면·소리·자막의 0초가 같다."""
    M = _m()
    ff = M.find_tool("ffmpeg")
    if not ff:
        return False, "ffmpeg 없음"
    d, f = os.path.split(srt_path) if srt_path else ("", "")
    rc, o, _ = M._run(compose_args(ff, rec["webm"], rec["mark"] or 0.0, mp3, f, out_mp4, sec, fps, M.SUB_STYLE, size, warp_expr(rec["plan"], rec["real"])),
                      600, cwd=d or None)
    ok = rc == 0 and os.path.isfile(out_mp4)
    return ok, "자막 번인" if ok and f else "" if ok else f"합성 실패 {str(o)[-160:]}"


# ------------------------------------------------------------------ ⑥ 점검
def read_srt(path):
    try:
        with open(path, encoding="utf-8") as fh:
            t = fh.read()
    except OSError:
        return []
    g = lambda x: int(x[0]) * 3600 + int(x[1]) * 60 + int(x[2]) + int(x[3]) / 1000
    return [dict(start=g(m[:4]), end=g(m[4:8])) for m in
            re.findall(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", t)]


def check(video_sec, speech, cue, starts=None, c=None):
    """시각 점검 → (값, 결함). speech = speech_times() · cue = [{start,end}] · starts = 장면이 바뀌기 시작할 때(모르면 비움)."""
    c = c or {}
    late, fade, fr = float(c.get("late_ms") or 200), float(c.get("fade") or 0.3), 1 / 30
    v, bad = {}, []
    if speech.get("end") and video_sec:
        v["speech_cut_s"] = round(speech["end"] - float(video_sec), 3)
        if v["speech_cut_s"] > 0.02:
            bad.append(f"말 잘림 {v['speech_cut_s']:.2f}초")
    sp = speech.get("spans") or []
    if sp and len(sp) == len(cue):
        lag = [round((q["start"] - a) * 1000) for q, (a, _) in zip(cue, sp)]
        v["caption_lag_ms"] = lag
        if max(abs(x) for x in lag) > late:
            bad.append(f"자막 시각 어긋남 최대 {max(abs(x) for x in lag)}ms")
    elif cue:
        v["caption_lag_ms"] = None
        bad.append(f"자막 {len(cue)}개 ≠ 말한 문장 {len(sp)}개 — 시각을 못 견줌")
    if starts and len(starts) == len(cue):
        left = [max(0.0, cue[i - 1]["end"] - (starts[i] + fade / 2)) for i in range(1, len(cue))]
        v["caption_left_frames"] = sum(int(math.ceil(x / fr - 0.01)) for x in left)
        if v["caption_left_frames"]:
            bad.append(f"앞 자막 남음 {v['caption_left_frames']}프레임")
    else:
        v["caption_left_frames"] = None                  # 장면 시각을 모르면 재지 못한다 — 0 으로 적지 않는다
    return v, bad


def check_files(gd, letter, script, words=None, c=None):
    """이미 만든 출품 폴더(entry_<안>.mp4·.mp3·.srt)를 점검 — 지난 출품에도 쓴다."""
    p = lambda e: os.path.join(gd, f"entry_{letter}{e}")
    ins = _m().inspect(p(".mp4"))
    return check(ins.get("duration"), speech_times(p(".mp3"), script, words, c), read_srt(p(".srt")), None, c)


# ------------------------------------------------------------------ 좌석에 주는 글
def brief(sec, c):
    n = max_chars(sec, c)
    return ("[시각 맞춤 — 기계가 실제 말한 때로 채운다]\n"
            f"- 장면 하나에 대본 한 문장. 장면 수 = 대본 문장 수(2~4). 대본은 공백·문장부호를 빼고 모두 합쳐 {n}자 이하({sec:g}초 안에 말이 끝나는 길이).\n"
            "- 장면 k(둘째부터)가 시작하는 때는 CSS 변수로만 적는다: `:root{--scene2:3.4s;--scene3:6.8s}` 처럼 어림값을 두고, 기계가 문장 k 를 말하기 시작하는 때로 바꿔 채운다.\n"
            f"- 장면 전환은 `var(--scenek)` 에서 시작해 {float(c.get('fade') or 0.3):g}초에 끝낸다. 앞 장면이 사라지는 것과 새 장면이 나타나는 것을 같은 때에 겹친다. "
            "장면 안의 움직임은 `calc(var(--scene2) + .4s)` 처럼 그 장면의 시작에서 센다.\n"
            "- 움직임은 CSS 애니메이션으로만 만든다(자바스크립트 타이머 없이 · 반복은 횟수를 정해서 · animation-fill-mode 는 both). 10초에 맞춘 퍼센트 키프레임으로 장면을 나누지 않는다.")


# ------------------------------------------------------------------ 파이프라인
def pipeline(entry, gd, letter, job, c):
    """video_pipeline 의 시각 맞춤 길 — 결과 칸은 현행과 같고 sync 칸이 더 있다."""
    import time
    M = _m()
    vc = M.conf("video")
    sec, size, fps, tail = float(vc["sec"]), int(vc["size"]), int(vc["fps"]), float(c.get("tail") or 0.3)
    t0, st = time.time(), []
    p = lambda e: os.path.join(gd, f"entry_{letter}{e}")
    M._ce()._w(p(".html"), entry["code"])
    script = entry.get("script") or ""
    r = dict(file=f"entry_{letter}.html", script=script)
    sp, cue, words, mp3, rate, over = dict(spans=[], end=0), [], [], "", 0, 0.0
    if script:
        if entry.get("mp3") and os.path.isfile(entry["mp3"]):       # 이미 있는 소리를 그대로(비교 시험)
            mp3, ok, s = entry["mp3"], True, 0
        else:
            ok, s, _ = M.tts(script, p(".mp3"))
            mp3 = p(".mp3") if ok else ""
        st.append(f"음성 {'○' if ok else '✕'} {s}s")
        if mp3:
            end = speech_times(mp3, script, None, c)["end"]
            rate = 0 if entry.get("mp3") else fit_rate(end, sec, tail, c.get("max_rate_pct") or 10)
            if rate:
                ok2, _, _ = M.tts(script, p(".mp3"), rate=f"+{rate}%")
                st.append(f"말 {end:.1f}s → 속도 +{rate}%{'' if ok2 else ' 실패'}")
            tr = M.transcribe(mp3, words=True)
            words = tr.get("words") or []
            sp = speech_times(mp3, script, words, c)
            r.update(asr_sim=M.similar(script, tr.get("text")) if tr.get("text") else None, asr_device=tr.get("device"))
            over = sp["end"] + tail - sec
            if over > 0:
                sec = round(math.ceil((sp["end"] + tail) * fps) / fps, 3)      # 자르지 않는다
            if sp["spans"]:
                cue = cues(script, sp["spans"], sec, fps)
            elif tr.get("segments"):
                cue = M.align_script(script, tr["segments"])
            if cue:
                M._ce()._w(p(".srt"), M.srt(cue))
            st.append(f"자막 {sp['method']}" + (f" · 글자 일치 {r['asr_sim']:.0%}" if r.get("asr_sim") is not None else ""))
    else:
        st.append("대본 없음 — 소리 없이")
    html, sc = fill_scenes(entry["code"], sp["spans"], c) if sp["spans"] else (entry["code"], dict(fitted=False, why="말한 때를 못 잼", starts=[]))
    st.append("장면 시각 맞춤" if sc["fitted"] else f"장면 시각 맞춤 안 됨({sc['why']})")
    rec = record(html, os.path.join(M.local_media_root(), "rec", f"{(job or {}).get('id') or 'x'}_{letter}"), f"entry_{letter}", sec, size, sc["starts"][1:])
    webm, bad0 = rec["webm"], []
    st.append(f"녹화 {'○' if webm else '✕'}" + (f" {rec['tries']}번째" if rec["tries"] > 1 else ""))
    if webm:
        if rec["drift"] is None:
            bad0.append("녹화 시각 띠를 못 읽음")
        elif abs(rec["drift"]) > DRIFT_MAX:
            bad0.append(f"녹화 밀림 {rec['drift']}초")
        ok, note = compose(rec, mp3, p(".srt") if cue else "", p(".mp4"), sec, size, fps)
        st.append(f"렌더 {'○' if ok else '✕'} {note}")
    if os.path.isfile(p(".mp4")):
        fr = M.frames6(p(".mp4"), gd, f"entry_{letter}")
        ok, bad = M.judge_media(fr["inspect"], dict(sec=sec, width=size, audio=bool(script), sync=dict(speech=sp, cue=cue, starts=sc["starts"], conf=c)))
        if over > 0:
            bad0.append(f"영상 길이 {sec:g}초 — 말이 {sp['end']:.1f}초에 끝나 정한 {float(vc['sec']):g}초를 넘김(자르지 않음)")
        if not sc["fitted"]:
            bad0.append("장면 시각 맞춤 안 됨")
        v = fr["inspect"].pop("sync", {})
        r.update(video=f"entry_{letter}.mp4", png=fr["strip"], frames=fr["frames"], preview=M.preview(p(".mp4"), gd, f"entry_{letter}"),
                 inspect=fr["inspect"], mok=ok and not bad0, mdefects=bad + bad0,
                 check=dict(v, speech=sp, scenes=sc, rate_pct=rate, sec=sec, drift_s=rec["drift"], rec_tries=rec["tries"]))
    else:
        r.update(err="렌더 실패 — " + " · ".join(st), mok=False, mdefects=["렌더 실패"])
    r["mcheck"] = " · ".join(st) + (f" · 점검 {'통과' if r.get('mok') else '결함 ' + ', '.join(r.get('mdefects') or [])}")
    r["sec"] = round(time.time() - t0, 1)
    return r
