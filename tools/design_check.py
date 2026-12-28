"""Design용 로컬 파일 검사. 명시한 로컬 파일만 읽고 경로나 본문은 출력하지 않는다.

한 번에 한 파일을 검사한다. --review는 여러 입력을 함께 대조한다.
--timeline 지정 시에만 편집 후보를 새 OTIO로 저장한다.
이 명령은 서버에서 사용자 입력으로 실행하지 않는다. --self-test는 파일이 필요 없다.
"""
import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path


def local_file(path, kinds):
    if str(path).startswith(("//", "\\\\")) or "://" in str(path):
        raise ValueError("local file required")
    path = Path(path)
    if path.suffix.lower() not in kinds or not path.is_file():
        raise ValueError("unsupported input")
    return path


def timeline_for(sections, fps):
    import opentimelineio as otio
    if fps <= 0:
        raise ValueError("invalid rate")
    result = otio.schema.Timeline(name="Cut candidates")
    track = otio.schema.Track(name="Video", kind=otio.schema.TrackKind.Video)
    result.tracks.append(track)
    prev = 0
    for i, (start, end) in enumerate(sections, 1):
        if start != prev or end <= start:
            raise ValueError("non-contiguous frame ranges")
        prev = end
        rt = otio.opentime.RationalTime
        duration = otio.opentime.TimeRange(rt(start, fps), rt(end - start, fps))
        # No external file paths or media here. The editor relinks the source.
        track.append(otio.schema.Clip(name=f"Cut {i:03d}", source_range=duration))
    return result


def export_timeline(timeline, dest):
    import opentimelineio as otio
    path = Path(dest)
    if str(path).startswith(("//", "\\\\")) or path.suffix.lower() != ".otio":
        raise ValueError("new local .otio required")
    data = otio.adapters.write_to_string(timeline, adapter_name="otio_json")
    back = otio.adapters.read_from_string(data, adapter_name="otio_json")
    if back.duration() != timeline.duration() or len(back.tracks[0]) != len(timeline.tracks[0]):
        raise ValueError("timeline verification failed")
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(data)


def inspect_video(filename, timeline_path=None):
    from pymediainfo import MediaInfo
    from scenedetect import SceneManager, open_video
    from scenedetect.detectors import AdaptiveDetector
    path = local_file(filename, {".mp4", ".m4v", ".mov", ".mkv", ".avi", ".webm"})
    meta = MediaInfo.parse(str(path))
    track = meta.video_tracks[0]
    if timeline_path and track.frame_rate_mode == "VFR":
        raise ValueError("variable frame rate, timebase needs review")
    video = open_video(str(path), backend="opencv")
    try:
        detector = SceneManager()
        detector.add_detector(AdaptiveDetector())
        frames = detector.detect_scenes(video=video, show_progress=False)
        ranges = [(a.frame_num, b.frame_num)
                  for a, b in detector.get_scene_list(start_in_scene=True)]
        fps = float(video.frame_rate)
        if frames < 1 or not ranges or ranges[-1][1] != frames:
            raise ValueError("incomplete scan")
        actual = int(track.frame_count) if track.frame_count else None
        matches = (frames == actual) if actual is not None else None
        if timeline_path:
            if matches is not True or track.frame_rate_mode != "CFR":
                raise ValueError("unconfirmed frame count or rate")
            export_timeline(timeline_for(ranges, fps), timeline_path)
        return {"width": track.width, "height": track.height, "fps": round(fps, 6),
                "rate_mode": track.frame_rate_mode, "frames_read": frames,
                "frame_count_matches": matches, "audio_tracks": len(meta.audio_tracks),
                "cut_candidates": len(ranges) - 1, "first_cut_frames": [a for a, _ in ranges[1:21]],
                "timeline_written": bool(timeline_path)}
    finally:
        if hasattr(video, "close"):
            video.close()


def subtitle_stats(subs):
    last = -1
    invalid, overlaps, out_of_order, empty = [], [], [], []
    for i, line in enumerate(subs, 1):
        if line.start < 0 or line.end <= line.start:
            invalid.append(i)
        if i > 1 and line.start < subs[i-2].start:
            out_of_order.append(i)
        if i > 1 and line.start < last:
            overlaps.append(i)
        last = max(last, line.end)
        if not line.plaintext.strip():
            empty.append(i)
    return {"cues": len(subs), "invalid": invalid, "check_overlaps": overlaps,
            "check_order": out_of_order, "empty": empty}


def inspect_font(path, sample):
    from fontTools.ttLib import TTFont
    path = local_file(path, {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"})
    with TTFont(path, fontNumber=0, lazy=True) as font:
        cmap = font.getBestCmap() or {}
        points = {ord(ch) for ch in sample if not ch.isspace()}
        return {"unique_characters": len(points), "missing": len(points.difference(cmap)),
                "face_index": 0}


def inspect_image(filename):
    from PIL import Image, ImageOps, ImageStat
    path = local_file(filename, {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif"})
    with Image.open(path) as original:
        # Presence only. Never include metadata values or claim a clean privacy audit.
        exif = original.getexif()
        flags = {"exif_present": bool(exif), "gps_tag_present": 34853 in exif,
                 "text_or_comment_present": bool(getattr(original, "text", None)) or
                 any(k in original.info for k in ("comment", "xmp", "XML:com.adobe.xmp"))}
        im = ImageOps.exif_transpose(original)
        w, h = im.size
        im.thumbnail((384, 384))
        samples = im.convert("L")
        return {"width": w, "height": h, "alpha_channel": "A" in im.getbands(), **flags,
                "luma_mean_preview": round(ImageStat.Stat(samples).mean[0], 2)}


def load_subtitles(filename):
    import pysubs2
    path = local_file(filename, {".srt", ".ass", ".ssa", ".vtt"})
    return pysubs2.load(str(path), encoding="utf-8-sig")


def review(options):
    """Local cross-checks. Never send assets, render or write timelines in review mode."""
    result, flags = {}, []
    if options.video:
        v = result["video"] = inspect_video(options.video)
        if v["frame_count_matches"] is not True:
            flags.append("frame_count_unconfirmed")
    if options.image:
        im = result["image"] = inspect_image(options.image)
        if im["exif_present"] or im["text_or_comment_present"]:
            flags.append("check_image_metadata")
        if im["gps_tag_present"]:
            flags.append("check_image_location")
        if options.video and v["width"] and v["height"]:
            # Encoded dimensions only. Display rotation and editorial cropping need review.
            if int(v["width"]) * im["height"] != int(v["height"]) * im["width"]:
                flags.append("check_encoded_aspect")
    sample = options.text or ""
    if options.subtitle:
        subs = load_subtitles(options.subtitle)
        s = result["subtitle"] = subtitle_stats(subs)
        if not s["cues"] or any(s[key] for key in ("invalid", "check_order", "check_overlaps", "empty")):
            flags.append("check_subtitle_timing_or_text")
        if options.video:
            if v["rate_mode"] == "CFR" and v["frame_count_matches"] and v["fps"] > 0:
                duration_ms = round(1000 * v["frames_read"] / v["fps"])
                s["beyond_video"] = [i for i, sub in enumerate(subs, 1) if sub.end > duration_ms]
                if s["beyond_video"]:
                    flags.append("subtitle_after_video")
            else:
                flags.append("subtitle_duration_unconfirmed")
        if options.font:
            sample += "".join(sub.plaintext for sub in subs)
    if options.font:
        f = result["font"] = inspect_font(options.font, sample or "한글 ABC 123")
        if f["missing"]:
            flags.append("check_missing_characters")
    result["review_flags"] = flags
    return result


def self_test():
    import cv2
    import numpy
    import opentimelineio as otio
    import pysubs2
    from fontTools.ttLib import TTFont
    from PIL import Image
    from pymediainfo import MediaInfo
    from scenedetect.detectors import AdaptiveDetector
    timeline = timeline_for([(0, 24), (24, 48)], 24)
    saved = otio.adapters.write_to_string(timeline, adapter_name="otio_json")
    restored = otio.adapters.read_from_string(saved, adapter_name="otio_json")
    subs = pysubs2.SSAFile.from_string("1\n00:00:00,000 --> 00:00:01,000\n가\n\n", format_="srt")
    record = numpy.zeros((8, 8, 3), dtype=numpy.uint8)
    if not (MediaInfo.can_parse() and restored.duration().value == 48
            and subtitle_stats(subs)["cues"] == 1 and AdaptiveDetector() is not None
            and cv2.cvtColor(record, cv2.COLOR_BGR2GRAY).shape == (8, 8)
            and Image.fromarray(record).size == (8, 8) and TTFont is not None):
        raise RuntimeError("check failed")
    return {k: version(k) for k in ("opentimelineio", "pysubs2", "pymediainfo", "scenedetect",
                                     "opencv-python", "numpy", "fonttools", "pillow")}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--review", action="store_true", help="영상·표지·자막·글꼴을 함께 읽어 대조한다.")
    for name in ("video", "image", "subtitle", "font"):
        ap.add_argument("--" + name)
    ap.add_argument("--timeline", help="새 .otio 파일. 영상 재연결 및 후보 검토가 필요하다.")
    ap.add_argument("--text")
    args = ap.parse_args()
    count = sum(bool(x) for x in (args.video, args.image, args.subtitle, args.font))
    if args.self_test and (count or args.review or args.text is not None):
        ap.error("--self-test is a standalone check")
    if args.review and (not count or args.timeline):
        ap.error("--review requires input and does not write timelines")
    if not args.self_test and not args.review and count != 1:
        ap.error("choose one input or use --review")
    if args.text is not None and not args.font:
        ap.error("--text requires --font")
    if args.timeline and not args.video:
        ap.error("--timeline requires --video")
    try:
        if args.self_test:
            result = self_test()
        elif args.review:
            result = review(args)
        elif args.video:
            result = inspect_video(args.video, args.timeline)
        elif args.image:
            result = inspect_image(args.image)
        elif args.font:
            result = inspect_font(args.font, args.text or "한글 ABC 123")
        else:
            result = subtitle_stats(load_subtitles(args.subtitle))
        print(json.dumps({"ok": True, "result": result}, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok": False, "error_type": type(exc).__name__}))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
