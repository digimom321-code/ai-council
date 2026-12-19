# -*- coding: utf-8 -*-
"""tools/media_doctor.py — 합의부 5Q 미디어 도구 점검(새 기기 · 도구형 배치 재료).

도구별 판·경로·짧은 동작 시험(Blender 1프레임 · ffmpeg 3초 · edge-tts 한국어 1문장 · faster-whisper 3초 받아쓰기 ·
Remotion 2초 · LibreOffice PPTX 1장 → PNG · Playwright 캡처) + 기기 사양(GPU·VRAM·CPU·RAM·디스크) → `_state/media_doctor.json`.
실행: python -X utf8 tools/media_doctor.py [--no-test] [--json]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import council_media as CMED   # noqa: E402

if __name__ == "__main__":
    d = CMED.doctor(run_tests="--no-test" not in sys.argv)
    if "--json" in sys.argv:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print(CMED.doctor_line(d))
        for k, v in d["tools"].items():
            print(f"  {'○' if v['ok'] else '✕'} {k:<12} {v.get('ver') or '':<40} {('시험 ' + ('통과' if v.get('test_ok') else '실패') + ' — ' + v.get('test', '')) if 'test_ok' in v else ''}")
        sp = d["spec"]
        print(f"  기기 {sp.get('host')} · {sp.get('cpu')} · {sp.get('threads')}스레드 · RAM {sp.get('ram_gb')}GB · 디스크 여유 {sp.get('disk_free_gb')}GB")
        for g in sp.get("gpus") or []:
            print(f"  GPU {g['name']} · VRAM {g['vram_mb']:.0f}MB · 쓰는 중 {g['used_mb']:.0f}MB · {g['util']:.0f}%")
        print(f"  → {CMED.doctor_path()}")
