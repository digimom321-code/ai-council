# -*- coding: utf-8 -*-
"""회차 5U 회귀 — Design 영상 시각 맞춤(council_sync) · 스타일 규칙 파일(council_style). 실호출 0 · 좌석 0. 실행: python -X utf8 -B tests/test_r5u.py

항목: ①끔 = 5Q 와 같음(시각 맞춤 기본은 켬) — 출품·고침 지시문 · 음성·합성 명령 인자의 SHA-256 이 fdf2f2c 의 값과 같음 · 덧붙는 글 '' · 작업자에 보내는 칸 그대로
      ②말한 때 — 시험 소리(쉼 2곳)에서 문장 3개의 시작·끝 · 쉼이 모자라면 빈 값 · 단어 시각으로 가짜 쉼을 거름
      ③자막·장면 시각 — 앞 자막은 다음 문장보다 먼저 끝남 · 장면 변수 채움 · 변수 없으면 「장면 시각 맞춤 안 됨」
      ④말 잘림 — 속도 상한 · 넘치면 자르지 않음 · 점검이 말 잘림·시각 어긋남·앞 자막 남음을 잡음 · 정상은 안 잡음
      ⑤녹화 밀림 되맞춤 식 · 실제 녹화 1건(playwright·chromium·ffmpeg 없으면 SKIP)
      ⑥스타일 규칙 — 규칙마다 근거 영상 3개와 수치 · 갈림은 글에 없음 · 좌석 글 한 가지 · 점검 5값 꼴 · 심사 글에 점검 결과 없음
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="r5u_")
os.environ.update(MULTIAI_ISOLATE="1", MULTIAI_SETTINGS=os.path.join(TMP, "settings.json"), MULTIAI_LOCAL_HOME=os.path.join(TMP, "local"),
                  MULTIAI_VAULT=os.path.join(TMP, "LegalVault"), MULTIAI_DRAFT_DIR=os.path.join(TMP, "_draft"), MULTIAI_SAVE_DIR=os.path.join(TMP, "answers"),
                  MULTIAI_ISO_LOG=os.path.join(TMP, "iso.log"), MULTIAI_NO_CLI="1", MULTIAI_NO_CLI_LOG=os.path.join(TMP, "nocli.log"))
with open(os.environ["MULTIAI_SETTINGS"], "w", encoding="utf-8") as _fh:
    _fh.write("{}")
import council_media as M          # noqa: E402

RES, SKIPS = [], []


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  — {str(detail)[:900]}"), flush=True)


def skip(name, why):
    SKIPS.append((name, why))
    print(f"SKIP {name} — {why} · PASS 로 세지 않음")


def sha(x):
    return hashlib.sha256(x.encode("utf-8")).hexdigest()


# ═════════════════════════════════ ① 끔 = 5Q ═════════════════════════════════
def fingerprints():
    """지시문 4종과 외부 명령 인자 — 운영 판에서도 같은 함수로 잰다(MULTIAI_R5U_FP=1)."""
    g = dict(title="제목", code="<html></html>", script="하나. 둘.", mcheck="렌더 ○")
    o = {f"entry_{f}": sha(M.media_entry_prompt("역할", "브리프", 2, f, ["가정"], "참고")) for f in ("video", "pptx")}
    o.update({f"fix_{f}": sha(M.media_fix_prompt("역할", "브리프", g, f, "- 심사평")) for f in ("video", "pptx")})
    calls, run, tool, isf = [], M._run, M.find_tool, M.os.path.isfile
    M._run = lambda a, *k, **kw: (calls.append([os.path.basename(str(x)) for x in a]), (0, "", 0.1))[1]
    M.find_tool = lambda n: n
    M.os.path.isfile = lambda p: True
    try:
        M.tts("하나. 둘.", os.path.join("d", "a.mp3"))
        M.compose_video("w.webm", "a.mp3", os.path.join("d", "a.srt"), "o.mp4", 10.0, 30)
        M.compose_video("w.webm", "", "", "o.mp4", 10.0, 30)
    finally:
        M._run, M.find_tool, M.os.path.isfile = run, tool, isf
    o["args"] = sha(json.dumps([c[1:] for c in calls], ensure_ascii=False))
    return o


BASE = {           # fdf2f2c(운영 판 2026-12-24)에서 같은 함수로 잰 값
    "entry_video": "10069001c6c5009df502471860d9dd71f577d7ea28fba0df2db333dd0e888ac1",
    "entry_pptx": "73ced15e3accc70ec29e1af5ae7fe7774232b7d6708fa0f64e86f635e72b008f",
    "fix_video": "59ccab373501e163c34d88b394a3cc8cf8e6c0268689bbdf4d3b2221db375b06",
    "fix_pptx": "530a72421087f0966c75d36075a2a1351b7c074b03421b7b609508b833e20643",
    "args": "1ee325102d62554aa533b5a63c0c7a82cf4d67499ccc831a809d592add567b36"}
if os.environ.get("MULTIAI_R5U_FP"):
    print(json.dumps(fingerprints()))
    sys.exit(0)
import council_style as ST         # noqa: E402
import council_sync as S           # noqa: E402

fp = fingerprints()
check("① 끔 — 출품·고침 지시문 4종의 SHA-256 = fdf2f2c", all(fp[k] == BASE[k] for k in BASE if k != "args"), fp)
check("① 끔 — 음성·합성 명령 인자의 SHA-256 = fdf2f2c", fp["args"] == BASE["args"], fp["args"])
job0, job1 = dict(id="t", kind="design"), dict(id="t", kind="design", features=dict(video_sync=True, style_rules=True))
joff = dict(job0, features=dict(video_sync=False))
check("① 기본값 — 시각 맞춤 켬 · 스타일 규칙 끔 · 이번 질의에서 끄면 덧붙는 글 '' · 값 None", M.on(job0, "video_sync") and not M.on(job0, "style_rules")
      and M.entry_extra(joff, "video") == "" and S.resolve(joff) is None and S.resolve(job0) is not None)
check("① 켬이어도 PPT 에는 덧붙이지 않음", M.entry_extra(job1, "pptx") == "" and "--scene2" in M.entry_extra(job1, "video"))
sent = {}
_keep = (M.ssh_call, M._ce, M.local_media_root)


def _remote_entry(entry):
    class CE:
        @staticmethod
        def _w(p, t):
            sent["t"] = t
    M._ce, M.local_media_root = (lambda: CE), (lambda: TMP)
    M.ssh_call = lambda *a, **k: (1, "", "멈춤")
    try:
        M._remote_pipeline("video", entry, TMP, "A", "j", dict(ssh="x"), None, {}, 0)
    except Exception:              # 보내는 칸만 본다 — 뒤 단계(실행·당겨오기)는 이 항목의 대상이 아니다
        pass
    finally:
        M.ssh_call, M._ce, M.local_media_root = _keep
    return json.loads(sent["t"])


check("① 작업자에 보내는 칸 — 끔이면 code·script 뿐 · 켬이면 sync 도", sorted(_remote_entry(dict(code="c", script="s"))) == ["code", "script"]
      and sorted(_remote_entry(dict(code="c", script="s", sync=S.resolve(job1)))) == ["code", "script", "sync"])

# ═════════════════════════════════ ② 말한 때 ═════════════════════════════════
C = S.resolve(job1)
SCRIPT = "첫 문장입니다. 둘째 문장은 조금 깁니다. 셋째로 맺습니다."
ff = M.find_tool("ffmpeg")
WAV = os.path.join(TMP, "talk.wav")


def talk(path, spans, dur):
    ex = "+".join(f"between(t,{a},{b})" for a, b in spans)
    return subprocess.run([ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=220:d={dur}", "-af", f"volume='min(1,{ex})':eval=frame", path],
                          capture_output=True).returncode == 0


SPANS = [(0.2, 1.2), (2.0, 3.6), (4.4, 5.4)]
if ff and talk(WAV, SPANS, 6.0):
    sp = S.speech_times(WAV, SCRIPT, None, C)
    near = len(sp["spans"]) == 3 and all(abs(x - y) < 0.06 for p, q in zip(sp["spans"], SPANS) for x, y in zip(p, q))
    check("② 쉼 2곳 — 문장 3개의 시작·끝(오차 60ms 안)", near, sp)
    check("② 문장보다 쉼이 모자라면 시각을 지어내지 않음", S.speech_times(WAV, SCRIPT + " 넷째입니다. 다섯째입니다.", None, C)["spans"] == [])
    W2 = os.path.join(TMP, "talk2.wav")                                    # 둘째 문장 안의 쉼(0.9초)이 문장 사이 쉼(0.5초)보다 김
    talk(W2, [(0.2, 1.2), (1.7, 2.3), (3.2, 3.8), (4.3, 5.2)], 6.0)
    ws = [(0.2, .6, "첫"), (.6, 1.2, "문장입니다"), (1.7, 2.3, "둘째 문장은"), (3.2, 3.8, "조금 깁니다"), (4.3, 5.2, "셋째로 맺습니다")]
    a, b = S.speech_times(W2, SCRIPT, ws, C), S.speech_times(W2, SCRIPT, None, C)
    check("② 문장 안의 긴 쉼 — 단어 시각이 있으면 거름", len(a["spans"]) == 3 and abs(a["spans"][1][0] - 1.7) < .06 and abs(a["spans"][2][0] - 4.3) < .06 and a["spans"] != b["spans"], (a, b))
else:
    sp = dict(spans=SPANS, end=5.4, start=.2, dur=6.0, method="시험", n=3)
    skip("② 말한 때", "ffmpeg 없음")

# ═════════════════════════════════ ③ 자막·장면 시각 ═════════════════════════════════
q = S.cues(SCRIPT, SPANS, 6.0)
check("③ 자막 — 글은 대본 그대로 · 시작은 말 시작에서 1프레임 안 · 앞 자막은 다음 자막보다 먼저 끝남",
      [x["text"] for x in q] == S.sentences(SCRIPT) and all(0 <= a - x["start"] < 1 / 30 + .002 for x, (a, _) in zip(q, SPANS))
      and all(x["end"] < y["start"] for x, y in zip(q, q[1:])), q)
H = ("<!doctype html><html><head><style>:root{--scene2:3s;--scene3:6s}body{margin:0;background:#fff}.s{position:fixed;inset:0}"
     "#a{background:#c00}#b{background:#0a0;opacity:0;animation:i .3s linear var(--scene2) both}#c{background:#00c;opacity:0;animation:i .3s linear var(--scene3) both}"
     "@keyframes i{to{opacity:1}}</style></head><body><div class=s id=a></div><div class=s id=b></div><div class=s id=c></div></body></html>")
h2, sc = S.fill_scenes(H, SPANS, C)
check("③ 장면 변수 채움 — 장면 2·3 이 문장 2·3 앞에서 바뀌기 시작", sc["fitted"] and f"--scene2:{sc['starts'][1]:.3f}s!important" in h2 and 1.7 < sc["starts"][1] < 2.0, sc)
h3, sc3 = S.fill_scenes("<html><head></head></html>", SPANS, C)
check("③ 변수를 쓰지 않은 출품 — 그대로 두고 까닭을 남김", not sc3["fitted"] and h3 == "<html><head></head></html>" and "장면 변수 없음" in sc3["why"], sc3)
check("③ 장면 수 ≠ 문장 수 — 맞추지 않고 드러냄", not S.fill_scenes(H, SPANS[:2], C)[1]["fitted"])

# ═════════════════════════════════ ④ 말 잘림 · 점검 ═════════════════════════════════
check("④ 속도 — 안 넘치면 0 · 조금 넘치면 필요한 만큼 · 많이 넘쳐도 상한 10%", (S.fit_rate(9.6, 10, .3, 10), S.fit_rate(10.0, 10, .3, 10), S.fit_rate(13, 10, .3, 10)) == (0, 4, 10))
good = dict(spans=SPANS, end=5.4)
v, bad = S.check(5.7, good, q, sc["starts"], C)
check("④ 맞춘 출품 — 결함 0 · 남은 자막 0프레임", bad == [] and v["caption_left_frames"] == 0, (v, bad))
v, bad = S.check(5.0, good, [dict(start=0, end=2.4), dict(start=2.4, end=4.9), dict(start=4.9, end=5.0)], sc["starts"], C)
check("④ 어긋난 출품 — 말 잘림·시각 어긋남·앞 자막 남음을 모두 잡음", len(bad) == 3 and v["speech_cut_s"] == 0.4 and v["caption_left_frames"] > 0, (v, bad))
check("④ 장면 시각을 모르면 남은 자막을 0 으로 적지 않음", S.check(5.7, good, q, None, C)[0]["caption_left_frames"] is None)
ins = dict(duration=5.0, width=1080, height=1080, audio=dict(codec="aac"), blank_ratio=0)
ok5, bad5 = M.judge_media(dict(ins), dict(sec=5.0, sync=dict(speech=good, cue=q, starts=sc["starts"], conf=C)))
check("④ judge_media — sync 칸이 있으면 말 잘림을 결함으로 · 없으면 종전 판정", any("말 잘림" in x for x in bad5) and not any("말 잘림" in x for x in M.judge_media(dict(ins), dict(sec=5.0))[1]), bad5)
b = M.entry_extra(dict(kind="design", features=dict(video_sync=True)), "video")
check("④ 좌석 글 — 대본 글자 수 상한 38자(초당 4.0자 × 9.7초)", "38자 이하" in b, b)

# ═════════════════════════════════ ⑤ 녹화 ═════════════════════════════════
check("⑤ 밀림 없음 = 되맞춤 식 없음 · 밀림 있음 = 조각마다 비례", S.warp_expr([2, 5], [2, 5.01]) == "" and S.warp_expr([2, 5], [2.3, 5.4]).count("if(lt(T,") == 2)
if ff and importlib.util.find_spec("playwright"):
    gd = os.path.join(TMP, "g")
    os.makedirs(gd)
    M.transcribe = lambda p, model=None, words=False: dict(text=SCRIPT, segments=[], words=[], device="시험", sec=0)
    _c = M.conf
    M.conf = lambda k: dict(_c(k), sec=6, size=360) if k == "video" else _c(k)
    r = S.pipeline(dict(code=H, script=SCRIPT, mp3=WAV), gd, "A", job1, C)
    M.conf = _c
    if not r.get("video"):
        skip("⑤ 실제 녹화", "chromium 녹화 실패 — " + str(r.get("err"))[:160])
    else:
        p = subprocess.run([ff, "-nostdin", "-v", "error", "-i", os.path.join(gd, r["video"]), "-vf", "crop=100:100:0:0,scale=1:1:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True)
        px = [tuple(p.stdout[i:i + 3]) for i in range(0, len(p.stdout) - 2, 3)]
        top = [max(range(3), key=lambda k: x[k]) for x in px]              # 빨강 → 초록 → 파랑
        f2, f3 = top.index(1), top.index(2)
        want = [int(s * 30) for s, _ in r["check"]["speech"]["spans"][1:]]
        check("⑤ 실제 영상 — 장면이 바뀌는 프레임이 말 시작에서 3프레임 안 · 자막이 비는 사이에 바뀜", abs(f2 - want[0]) <= 3 and abs(f3 - want[1]) <= 3, (f2, f3, want, r["mcheck"]))
        M.conf = lambda k: dict(_c(k), sec=5, size=360) if k == "video" else _c(k)
        long = S.pipeline(dict(code=H, script=SCRIPT, mp3=WAV), gd, "B", job1, C)
        M.conf = _c
        check("⑤ 정한 길이를 넘는 말 — 자르지 않고 길이와 말 끝을 결함 한 줄로", long["check"]["speech_cut_s"] <= 0.02 and long["check"]["sec"] > 5.4
              and any("말이 5.4초에 끝나 정한 5초를 넘김" in x for x in long["mdefects"]), (long["mdefects"], long["check"]))
        check("⑤ 실제 영상 — 점검 통과 · 말 잘림 없음 · 시각 띠가 화면에 없음(높이 그대로)", r["mok"] and r["check"]["speech_cut_s"] <= 0.02 and r["inspect"]["height"] == 360, (r["mdefects"], r["check"]))
else:
    skip("⑤ 실제 녹화", "ffmpeg 또는 playwright 없음")

# ═════════════════════════════════ ⑥ 스타일 규칙 ═════════════════════════════════
d = ST.load()
check("⑥ 규칙마다 근거 영상 3개와 수치", d["rules"] and all(len(r["evidence"]) == 3 and len({e["video"] for e in r["evidence"]}) == 3
      and all(isinstance(e.get("median", e.get("value")), (int, float)) for e in r["evidence"]) for r in d["rules"]))
blk = {ST.block(ST.load()) for _ in range(3)} | {M.entry_extra(dict(kind="design", features=dict(style_rules=True, video_sync=False)), "video")}
t = next(iter(blk))
check("⑥ 좌석 글은 한 가지 · 「브리프가 먼저」 · 갈린 항목 이름 0", len(blk) == 1 and "브리프가 먼저" in t and not any("\n- " + s["name"] + ":" in t for s in d["split"]), t)
rs = ST.check(d, dict(line_chars=16, lines=1, ground=90.0, scene_move=None))
vd = {r["name"]: r["verdict"] for r in rs}
check("⑥ 점검 — 넘으면 WARN · 안이면 PASS · 못 재면 SKIP", vd["한 줄 글자 수"] == "WARN" and vd["줄 수"] == "PASS" and vd["장면 전환 시간"] == "SKIP" and vd["강조"] == "SKIP", vd)
jp = M.media_judge_prompt("역할", "브리프", [dict(letter="A", png="a.png", intent="i", script="s", mcheck="렌더 ○", style=rs, mok=True)], "video")
check("⑥ 심사 글에 규칙 점검 결과 없음", "WARN" not in jp and "한 줄 글자 수" not in jp, jp[-400:])

n_ok = sum(1 for _, ok, _ in RES if ok)
print(f"\n합계 {len(RES)} · PASS {n_ok} · FAIL {len(RES) - n_ok} · SKIP {len(SKIPS)}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if n_ok == len(RES) else 1)
