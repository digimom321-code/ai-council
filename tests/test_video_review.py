"""Local, text-only preproduction. No outgoing requests, media generation or live seats."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import council_design_tools as tools
import council_preproduction as pre
import council_video_review as vr


class CueTests(unittest.TestCase):
    def test_revision(self):
        self.assertIn("revision", vr.select("기존 수채화를 유지하고 손만 수정해 줘."))
        self.assertIn("revision", vr.select("안개 낀 항구", revision=True))

    def test_two_ideas(self):
        self.assertIn("blend", vr.select("1안으로 하되\n2안에서 그림자가 움직이는 부분만 가져온다."))
        self.assertNotIn("blend", vr.select("1안만 검토한다."))

    def test_reveal(self):
        self.assertIn("reveal", vr.select("완성 화면이 처음부터 한꺼번에 보인다."))
        self.assertIn("reveal", vr.select("장면을 넘어가는 도중에만 불이 켜진다."))

    def test_later_voice(self):
        selected = vr.select("컨셉을 고른 다음 음성 개선으로 넘어가자")
        self.assertEqual(list(selected), ["performance", "scope"])
        self.assertIn("보류", selected["performance"]["test"])

    def test_continuity(self):
        self.assertIn("continuity", vr.select("3D로 바꾼 판과 같은 위치의 원본을 대조한다."))
        self.assertIn("continuity", vr.select("카메라 이동 중 누가 가려지는지 검토한다."))

    def test_screen(self):
        self.assertIn("screen", vr.select("모니터 옆 조작 기구는 남기고 긴 문구만 삭제한다."))

    def test_subject(self):
        self.assertIn("subject", vr.select("제품을 보여 주는 엔딩에서 무엇이 먼저 보일까?"))

    def test_scope(self):
        self.assertIn("scope", vr.select("7초 이내, 재시도 비용도 예산에 포함한다."))
        self.assertNotIn("scope", vr.select("파도는 최대한 사실적으로 묘사한다."))

    def test_plain_question(self):
        self.assertEqual(vr.select("새벽 골목을 달리는 강아지"), {})
        self.assertEqual(vr.reviewer({}, pre.READ), ("", pre.READ))
        self.assertEqual(vr.report({}, str), [])

    def test_other_languages(self):
        points = vr.select("Keep the framing. Show the reveal. Dialogue only after approval.")
        for k in ("revision", "reveal", "performance", "scope"):
            self.assertIn(k, points)

    def test_no_echo(self):
        s = "임의문자열-B612 https://example.invalid/path 231.53초"
        points = vr.select("이전 판 유지, 장면 전환 " + s)
        for text in s.split():
            self.assertNotIn(text, vr.prompts(points))
        self.assertNotIn("B612", json.dumps(points))

    def test_preview_text_only(self):
        s = "음성은 보류, 장면 전환 시험"
        for mode in ["team", "contest", "keyart", "prepro"]:
            with patch.object(tools, "_state", return_value="tested"), \
                    patch.object(tools.runtime, "studio_link", return_value=(None, None)), \
                    patch.object(tools, "discovery", return_value={}):
                data = tools.prepare({"question": s, "design_task": "promo"},
                                     {"form": "image" if mode == "keyart" else "video", "design_mode": mode})
            labels = [p["title"] for p in data["review_points"]]
            self.assertEqual("장면이 이어지는 순서" in labels, mode == "prepro")

    def test_jobs_separate(self):
        a = vr.select("장면 전환")
        a["reveal"]["title"] = "변경한 사본"
        self.assertNotEqual(a, vr.select("장면 전환"))
        self.assertFalse(vr.select("산책"))

    def test_no_shared_schema(self):
        _, schema = vr.reviewer(vr.select("기존 연출"), pre.READ)
        self.assertIn("evidence", schema)
        self.assertNotIn("evidence", pre.READ)

    def test_unknown(self):
        for raw in [None, {}, 1, [], {"evidence": []},
                    {"evidence": {"screen": {"state": [], "basis": "x"}}},
                    {"evidence": {"screen": {"state": "match", "basis": " "}}},
                    {"evidence": {"screen": {"state": "pass", "basis": "x"}}}]:
            detail = vr.assess(vr.select("모니터"), raw)
            self.assertEqual(detail, {"screen": {"state": "unknown", "basis": ""}})


def reply(state="match"):
    return dict(verdict="pass", sees="불이 켜진다", risk="먼 곳의 불빛", test="무음 대조",
                evidence={"reveal": {"state": state, "basis": "2초에 불이 켜지고 | 3초에\n행인이 멈춘다."},
                          "revision": {"state": "defer", "basis": "앞 판을 제시하지 않음"},
                          "undocumented": {"state": "revise", "basis": "unrelated"}})


class ReviewTests(unittest.TestCase):
    def review(self, state="match", topic=None, authors=None):
        spec = dict(phase="review", authors=authors or ["writer"], aspect="9:16", duration_ms=5000)
        if topic:
            spec["topic"] = topic
        job = {"question": "표지판이 켜지며 전환. 내부 메모 ZZ-01", "engines": ["writer", "gemini", "pplx"]}
        calls = []

        def seat(job, k, prompt, phase, role):
            calls.append((k, phase, prompt))
            if phase == "pre_sources":
                return True, '{"sources":[]}', None
            return True, json.dumps(reply(state if k == "pplx" else "match"), ensure_ascii=False), None

        with patch.object(pre.CE, "_task", side_effect=lambda j: j["question"]), \
                patch.object(pre.CE, "seat", side_effect=seat), \
                patch.object(pre.ST, "each", side_effect=lambda keys, fn: {key: fn(key) for key in keys}):
            result = pre.confer(job, spec)
        result["status"] = "보완 필요" if result["holds"] else "기획 검토 가능"
        return result, calls

    def test_two_reviewers_without_author(self):
        result, calls = self.review()
        self.assertEqual([x[0] for x in calls], ["gemini", "pplx"])
        self.assertTrue(all(phase == "pre_revision" and "evidence" in text for _, phase, text in calls))
        self.assertFalse(result["produce"])
        self.assertFalse(result["proposals"])
        self.assertEqual(len(result["review_evidence"]), 2)
        self.assertNotIn("undocumented", result["review_evidence"]["pplx"])

    def test_dissent_overrides_pass(self):
        result, _ = self.review("revise")
        self.assertEqual(result["checks"]["pplx"]["verdict"], "revise")
        self.assertEqual(result["checks"]["gemini"]["verdict"], "pass")
        self.assertIn("장면이 이어지는 순서", " ".join(result["holds"]))
        self.assertFalse(result["produce"])

    def test_unexplained_dissent_is_still_visible(self):
        rows = vr.assess(vr.select("모니터"), {"evidence": {"screen": {"state": "revise"}}})
        self.assertEqual(rows["screen"], {"state": "revise", "basis": ""})

    def test_initial_director_and_reviewers_see_same_questions(self):
        calls = []

        def ask(job, k, phase, role, brief, task, schema):
            calls.append((k, phase, task, schema))
            if phase == "pre_pitch":
                return dict.fromkeys(pre.PITCH, "새 제안")
            if phase == "pre_direct":
                board = dict.fromkeys(pre.BOARD, "초안")
                board.update(choice="A", beats=[dict(start_ms=x, end_ms=x+2500, action="걷는다",
                                                   camera="고정", sound="무음") for x in (0, 2500)])
                return board
            return reply("revise" if k == "pplx" else "match")

        job = {"id": "test", "question": "빛으로 장면을 전환한다", "engines": ["claude", "codex", "gemini", "pplx"]}
        spec = dict(aspect="9:16", duration_ms=5000)
        cfg = dict(director=["claude"], crew=dict(motion=["gemini"], edit=["codex"]))
        with patch.object(pre.CE, "_task", side_effect=lambda j: j["question"]), \
                patch.object(pre, "_ask", side_effect=ask), \
                patch.object(pre.ST, "conf", return_value=cfg), \
                patch.object(pre.ST, "each", side_effect=lambda keys, fn: {key: fn(key) for key in keys}):
            result = pre.confer(job, spec)
        self.assertEqual(len(result["proposals"]), 4)
        self.assertNotIn(result["director"], result["checks"])
        self.assertNotIn(result["proposals"]["A"]["seat"], result["checks"])
        self.assertEqual(len(calls), 5 + len(result["checks"]))
        self.assertFalse(result["produce"])
        for _, phase, text, shape in calls:
            if phase in {"pre_direct", "pre_review"}:
                self.assertIn("장면이 이어지는 순서", text)
            if phase == "pre_review":
                self.assertIn("reveal", shape["evidence"])

    def test_missing_is_not_match(self):
        result, _ = self.review("bogus")
        self.assertEqual(result["review_evidence"]["pplx"]["reveal"]["state"], "unknown")
        self.assertIn("근거 미제출", pre.report(result))

    def test_report_has_distinct_deferral_and_escaped_cell(self):
        result, _ = self.review()
        markdown = pre.report(result)
        self.assertIn("범위 밖·보류", markdown)
        self.assertIn("2초에 불이 켜지고 / 3초에 행인이 멈춘다.", markdown)
        self.assertNotIn("unrelated", markdown)
        self.assertNotIn("ZZ-01", markdown)

    def test_public_topic_stays_separate(self):
        _, calls = self.review(topic="야간 조명")
        desk = [x[2] for x in calls if x[1] == "pre_sources"]
        self.assertEqual(len(desk), 1)
        self.assertIn("야간 조명", desk[0])
        self.assertNotIn("ZZ-01", desk[0])
        self.assertNotIn("evidence", desk[0])

    def test_insufficient_seats(self):
        result, calls = self.review(authors=["writer", "gemini"])
        self.assertEqual(calls, [])
        self.assertIn("아직 독립 검토 근거가 없다", pre.report(result))

    def test_malformed_read(self):
        result = dict(roles=dict(a="연출", b="미술"), review_points=vr.select("모니터"), checks={}, holds=[])
        pre._collect(result, ["a", "b"], {"a": {}, "b": reply()})
        self.assertNotIn("a", result["review_evidence"])
        self.assertIn("반론 누락", str(result["holds"]))

    def test_general_objection_stands(self):
        result = dict(roles=dict(a="연출", b="미술"), review_points=vr.select("장면 전환"), checks={}, holds=[])
        pre._collect(result, ["a", "b"], {"a": dict(reply(), verdict="revise"), "b": reply()})
        self.assertEqual(result["checks"]["a"]["verdict"], "revise")
        self.assertIn("재검토", str(result["holds"]))


if __name__ == "__main__":
    unittest.main()
