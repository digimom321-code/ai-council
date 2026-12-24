# -*- coding: utf-8 -*-
"""비서(Secretary)의 음성 합성을 그대로 빌려 글 하나를 소리 파일로 만든다 — protocol.studio.voice.command 가 부른다.
python -X utf8 say_assistant.py <글 파일> <낼 소리 파일> <비서 lib 폴더> [엔진]

목소리·모델·요금 기록은 비서 설정(config/voice.yaml)과 원장을 따른다 — 여기에는 키를 두지도 찍지도 않는다. 엔진을 주면 그것만 쓰고, 못 쓰면 실패로 끝난다."""
import os
import subprocess
import sys
import tempfile


def main(txt, out, lib, engine="fish"):
    sys.path.insert(0, lib)
    import tts
    raw = tts._tcfg
    tts._tcfg = lambda: dict(raw(), opus_bitrate="128k")                 # 메신저용 32k 는 영상에 쓰기에 거칠다
    with open(txt, encoding="utf-8") as fh:
        text = fh.read()
    with tempfile.TemporaryDirectory(prefix="say_") as d:
        r = tts.synth(text, engine=engine, out_dir=d)
        if not r.get("ok"):
            print("음성 실패 — " + str(r.get("why"))[:200])
            return 3
        p = subprocess.run([tts.ffmpeg(), "-y", "-v", "error", "-i", r["path"], "-ar", "48000", "-ac", "1", out], capture_output=True, timeout=60)
    if p.returncode != 0 or not os.path.isfile(out):
        print("소리 바꾸기 실패")
        return 4
    print(f"{r.get('engine')} · {r.get('dur_s')}초 · {r.get('usd') or 0}달러")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
