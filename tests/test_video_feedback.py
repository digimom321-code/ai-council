"""Offline Design feedback, screening evidence and isolation tests."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unicodedata
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import council as cli
import council_design_tools as tools
import council_preproduction as pre
import council_studio as studio
import council_video_review as vr


class Topics(unittest.TestCase):
    def test_dimensions_and_rounds_are_independent(self):
        examples = {
            "C": ["3차원", "삼차원", "３차원", "3 차원", "3 차 원 축", "3차원화", "3차원 원본",
                  "3차원으로 만들지 마라", "2차원 도면을 3차원화", "3D", "입체"],
            "R": ["3차", "3 차", "제3차", "3차 시안", "3차본", "3차 원화", "3차원고",
                  "3차원본", "3차 원문", "13차", "10차까지"],
            "CR": ["2차 시안의 3차원 축", "삼차원 모형을 수정", "3차와 3D", "3차원이고 4차까지"],
            "": ["2차원", "4차원", "13차원", "13D", "축 세 개", "2D", "3개", "3차량"],
        }
        for expected, phrases in examples.items():
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    points = vr.select(unicodedata.normalize("NFD", phrase))
                    self.assertEqual(expected, ("C" if "continuity" in points else "") +
                                     ("R" if "revision" in points else ""))
                    self.assertIn("revision", vr.select(phrase, revision=True))

    def test_scene_requirements_do_not_imply_a_revision(self):
        cases = {"각자 움직이는 장난감": "motion", "거꾸로 넘어가는 장면": "reveal",
                 "카메라의 가림": "continuity", "두 화면의 질감": "style",
                 "조명은 희미하게": "focus", "가장 짧은 구간": "timing",
                 "처음 보는 관객": "meaning", "세로 화면": "framing",
                 "끝점과 잔광": "boundary", "바람 소리": "sound", "화질보정": "finish",
                 "문구는 작가에게 맡긴다": "choice", "목소리와 표정": "performance"}
        for s, key in cases.items():
            with self.subTest(key=key):
                self.assertIn(key, vr.select(s))
                self.assertNotIn("revision", vr.select(s))

    def test_no_guess_for_missing_subject(self):
        self.assertEqual(list(vr.select("조금만 더 키우면 좋겠어요.")), ["clarify"])
        points = vr.select("직전 문답: 종소리인가요? 네.\n최신 의견: 조금 더 크게.")
        self.assertTrue({"revision", "sound", "clarify"} <= points.keys())
        self.assertEqual(set(vr.screening(points)), {"sound"})

    def test_display_and_limits(self):
        self.assertEqual(set(vr.select("가을", aspect="9:16")), {"framing"})
        self.assertFalse(vr.select("가을", aspect="16:9"))
        self.assertNotIn("scope", vr.select("최대한 천천히"))
        self.assertIn("scope", vr.select("길이는 최대 9초"))
        self.assertIn("timing", vr.select("13~18초 구간만"))
        self.assertFalse(vr.screening(vr.select("이전 판 유지, 주문은 보류")))

    def test_hierarchy_and_removal_do_not_leak(self):
        s = "이전 판에서 테두리는 유지. 지시선과 효과음 수정. 임의문장_B9_308"
        pts = vr.select(s)
        self.assertTrue({"focus","boundary","sound","revision"} <= pts.keys())
        guide, fields = vr.screening_prompt(vr.screening(pts))
        self.assertNotIn("임의문장", guide + str(fields))
        fields["evidence"]["sound"]["state"] = "match"
        self.assertNotIn("match", str(vr.screening_prompt(vr.screening(pts))[1]))

    def test_english(self):
        self.assertTrue({"motion", "sound", "sync", "finish", "meaning"} <= vr.select(
            "First viewing: motion, sound and sharpening").keys())


class Preview(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for mod, name, value in ((tools, "_state", "tested"), (tools.runtime, "studio_link", (None, None)),
                                 (tools, "discovery", dict(clients=[], query="test", candidates=[], note=""))):
            stack.enter_context(patch.object(mod, name, return_value=value))
        self.seat = stack.enter_context(patch.object(pre.CE, "seat", side_effect=AssertionError))

    def test_review_preview_is_not_a_job(self):
        r = tools.preview(dict(design_mode="prepro", phase="review", aspect="9:16", question="3차원 도형 B9_308"))
        self.assertEqual(r["status"], "plan")
        self.assertEqual([p["title"] for p in r["review_points"]],
                         ["이전 판과 대조", "시선과 움직임", "세로 화면과 가림"])
        self.assertEqual(len(r["screening_points"]), 2)
        self.assertNotIn("B9_308", str(r))
        self.seat.assert_not_called()

    def test_only_video_teams_preview_screening(self):
        for mode, form in (("team","video"), ("team","image"), ("contest","video"), ("keyart","image")):
            r = tools.preview(dict(design_mode=mode, design_form=form, question="효과음"))
            self.assertFalse(r["review_points"])
            self.assertEqual(bool(r["screening_points"]), (mode, form) == ("team","video"))
        self.seat.assert_not_called()

    def test_enum_only(self):
        for opts in (dict(phase=[]), dict(phase="publish"), dict(aspect=True), dict(aspect="16:9", design_mode="contest"),
                     dict(phase="review", design_mode="team"), dict(studio={}), dict(authors="writer"),
                     dict(topic="test"), dict(evidence={}), dict(approve=True), dict(files=[])):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                tools.preview(dict({"design_mode":"prepro"}, **opts))
        tools._state.assert_not_called()

    def test_cli(self):
        args = ["design-tools", "--mode", "prepro", "--aspect", "9:16", "--phase", "review"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(args+["-q","종소리"]), 0)
        self.assertIn("이전 판과 대조", out.getvalue())
        self.assertIn("실물에서 확인할 것", out.getvalue())
        with patch.object(cli, "_http") as http, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(args+["--server"]), 1)
            http.assert_not_called()

    def test_planning_and_review_keep_dissent_separate_from_screening(self):
        spec = dict(aspect="16:9", duration_ms=3000, phase="review", authors=["author"])
        job = dict(question="종소리", engines=["author","reader","other"])
        answer = dict(verdict="pass", sees="종", risk="음량", test="청취",
                      evidence=dict(sound=dict(state="revise", basis="타격 시각 누락")))
        with patch.object(pre.CE, "_task", return_value=job["question"]), \
                patch.object(pre, "_ask", return_value=answer) as call:
            result = pre.confer(job, spec)
        self.assertEqual({x.args[1] for x in call.call_args_list}, {"reader","other"})
        self.assertEqual(set(result["screening_points"]), {"sound"})
        self.assertNotIn("screening_evidence", result)
        self.assertEqual(result["checks"]["reader"]["verdict"], "revise")
        self.assertFalse(result["produce"])
        self.assertIn("아직 시사 전", pre.report(dict(result, status="보완 필요")))


class Screening(unittest.TestCase):
    def setUp(self):
        self.points = vr.screening(vr.select("동작과 효과음, 화질 보정"))
        self.raw = dict(evidence={k: dict(state="match", basis="해당 순간", sec=0.0) for k in self.points})

    def observe(self, viewed=True, heard=True, **kw):
        rows = vr.observe(self.points, self.raw, 2.0, viewed=viewed, heard=heard, **kw)
        return {k for k, x in rows.items() if x["state"] == "match"}

    def test_playback_without_audio(self):
        self.assertEqual(self.observe(heard=False), {"motion","finish"})

    def test_hearing_without_playback(self):
        self.assertEqual(self.observe(viewed=False), {"sound"})

    def test_stills_and_preview(self):
        self.assertFalse(self.observe(False, False))
        self.assertEqual(self.observe(preview=True), {"motion","sound","sync"})
        self.assertEqual(self.observe(), set(self.points))

    def test_bad_evidence(self):
        for t in (None, True, -1, "0", 2, 8, float("nan"), float("inf")):
            self.raw["evidence"]["sound"]["sec"] = t
            self.assertNotIn("sound", self.observe())
        for answer in (None, [], {}, {"evidence":["unknown"]}, {"evidence":{"sound":{"state":"match"}}}):
            rows = vr.observe(self.points, answer, 2, viewed=True, heard=True)
            self.assertTrue(all(x["state"] == "unknown" and x["sec"] is None for x in rows.values()))

    def test_dissent_even_without_time(self):
        self.raw["evidence"]["sound"] = dict(state="revise")
        self.raw["evidence"]["motion"] = dict(state="defer", basis="보류")
        rows = vr.observe(self.points, self.raw, 2, viewed=False, heard=False)
        self.assertEqual(rows["sound"]["state"], "revise")
        self.assertEqual(rows["motion"]["state"], "defer")
        self.assertIsNone(rows["motion"]["sec"])

    def screen(self, audio=True, source="sample.mp4", reply=None):
        film = dict(video="cut.mp4", preview=source, inspect=dict(duration=2, audio=audio))
        def see(job, k, prompt, *args):
            self.assertIn("효과음", prompt)
            self.assertIn("evidence", prompt)
            answer = dict(story=5, picture=5, motion=5, sound=5, edit=5,
                          viewed=dict(sec=0, what="회전"), heard=dict(sec=0.5, what="종"),
                          **self.raw)
            if k=="b" and reply is not None:
                answer=reply
            return True, json.dumps(answer), None
        with patch.object(studio, "_show", return_value="mock"), patch.object(studio, "_plan_text", return_value=""), \
                patch.object(studio, "_brief", return_value=""), patch.object(studio, "seat_ws", side_effect=see), \
                patch.object(studio.CE, "_task", return_value="동작과 효과음, 화질 보정"):
            r=studio.screen({}, {}, "video", {"shots":[]}, {}, film, "", ["a","b"], "시사")
        return r, film

    def test_average_cannot_hide_revision(self):
        self.raw["evidence"]["sound"].update(state="revise", basis="음량|과다\n조절")
        r, film=self.screen()
        self.assertEqual(r["mean"],5)
        self.assertIn("효과음과 음량",str(studio.screening_holds(r,film,3.5)))
        self.assertFalse(r["asks"])
        md="\n".join(vr.screening_report(r,studio.CE._cell,"시사"))
        self.assertIn("음량/과다 조절",md)
        self.assertIn("sample.mp4",md)
        self.assertEqual(r["screening_evidence"]["a"]["finish"]["state"],"unknown")

    def test_no_score_does_not_erase_dissent(self):
        r, film=self.screen(reply={"evidence":{"sound":{"state":"revise"}}})
        self.assertNotIn("b", r["by"])
        self.assertIn("효과음과 음량",str(studio.screening_holds(r,film,3.5)))

    def test_new_cut_has_its_own_screening(self):
        r, film=self.screen()
        self.assertFalse(studio.screening_holds(r,film,3.5))
        self.assertIn("불일치",str(studio.screening_holds(r,dict(film,video="second.mp4"),3.5)))
        self.assertEqual(r["screening_evidence"]["a"]["sync"]["sec"],0)
        r2, _=self.screen(audio=False, source="")
        self.assertNotIn("sound",r2["by"]["a"]["scores"])
        self.assertEqual(r2["screening_evidence"]["a"]["sync"]["state"],"unknown")
        self.assertEqual(r2["screening_evidence"]["a"]["finish"]["state"],"match")


if __name__ == "__main__":
    unittest.main()
