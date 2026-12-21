"""Offline contract and end-to-end manuscript review checks.

Run as python -X utf8 tests/test_review.py. No server, account or provider is
needed. The Flask test client calls only the in-process app with fake seats.
"""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import importlib.util
import json
import os
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import council_review as review


def sample(**extra):
    return dict({"kind": "review", "review_depth": "standard",
                 "review_fields": ["humanities", "empirical"],
                 "question": "자료가 뒷받침하는 범위인지 확인해 주세요.",
                 "review_paragraphs": [
                     {"paragraph": 3, "text": "자료의 범위는 모든 기록이다. 같은 말, 같은 말."},
                     {"paragraph": 7, "text": "표본의 한계를 논의한다. 결과를 검토한다."},
                     {"paragraph": 8, "text": "결론은 현장에서의 적용 가능성이다."}]}, **extra)


def item(n, before, after, reason, status="WARN"):
    return dict(paragraph=n, before=before, after=after, reason=reason, status=status)


def answer(index, phase):
    if phase == "synthesis":
        return dict(summary="연구 대상을 좁히면 표본의 한계가 결론과 자연스럽게 이어집니다. 공개 범위와 분석 범위를 구분해 주세요.",
                    priorities=["R1.1", "R99.6"], agreement=["허위 일치"], disagreement=["허위 이견"])
    if phase == "challenge":
        return dict(summary="대상 자료의 범위를 먼저 확인해야 합니다.", items=[
            item(7, "결과를 검토한다.", "", "근거 자료를 확인해 주세요.", "PENDING")])
    if index == 0:
        return dict(summary="문제 제기가 분명합니다. 분석 대상의 범위를 앞에서 밝혀 주세요.", items=[
            item(3, "모든 기록", "공개를 청구한 기록", "실제 분석은 청구가 접수된 기록으로 한정됩니다.", "FAIL"),
            item(7, "표본의 한계", "표본 선정의 한계", "어떤 한계인지 구체화할 필요가 있습니다.")])
    if index == 1:
        return dict(summary="분석 시점과 자료의 분류 기준을 보완해 주세요.", items=[
            item(3, "모든 기록", "분석 기간에 접수한 기록", "시점과 자료의 분류 기준을 함께 설명해 주세요."),
            item(7, "표본의 한계", "표본 선정의 한계", "표본을 고른 기준이 중요합니다.")])
    return dict(summary="결론을 뒷받침할 반례도 검토해 주세요.", items=[
        item(8, "현장에서의 적용 가능성", "자료에서 관찰한 경향", "표본 밖으로 결론을 넓히기 어렵습니다.")])


def confirmed(req):
    return dict(req, review_proof=review.preview(req)["proof"], review_confirmed=True)


class TestReview(unittest.TestCase):
    def test_depth_call_count_and_content(self):
        for depth, count in (("quick", 1), ("standard", 3), ("deep", 5)):
            req = sample(review_depth=depth)
            plan = review.preview(req)
            self.assertEqual(plan["calls"], count)
            self.assertEqual([p["paragraph"] for p in plan["transmission"]["paragraphs"]], [3, 7, 8])
            sent, events = [], []

            def adapter(s, p):
                sent.append(p)
                self.assertLessEqual(len(p), s["max_chars"])
                if s["phase"] == "read":
                    self.assertNotIn("분석 기간에 접수한 기록", p)
                else:
                    self.assertIn("분석 기간에 접수한 기록", p)
                self.assertIn("사료", p)
                self.assertIn("표본", p)
                return json.dumps(answer(s["index"], s["phase"]), ensure_ascii=False)

            out = review.run(confirmed(req), adapter, progress=events.append)
            self.assertTrue(out["complete"])
            self.assertEqual(out["input_chars"], sum(map(len, sent)))
            self.assertLessEqual(out["input_chars"], plan["max_input_chars"])
            self.assertEqual((out["calls"], out["planned"], len(sent), len(out["opinions"])), (count,)*4)
            self.assertEqual([e["state"] for e in events], ["start", "done"]*count)
            self.assertEqual(out["preliminary"], count == 1)
            for row in out["items"]:
                self.assertEqual(out["opinions"][row["reader"]]["role"], row["role"])
            if count > 1:
                self.assertEqual(len(out["agreement"]), 1)
                self.assertEqual(len(out["disagreement"]), 1)
                self.assertTrue(out["items"][0]["conflict"])
                self.assertTrue(out["items"][1]["shared"])
                self.assertEqual(out["items"][0]["status"], "PENDING")
                self.assertNotIn("허위", repr(out["agreement"]+out["disagreement"]))
                self.assertNotIn("R99.6", out["priority_ids"])
            else:
                self.assertFalse(out["agreement"] or out["disagreement"])
        self.assertEqual(req["review_paragraphs"], sample()["review_paragraphs"])

    def test_edited_facts_and_overlapping_suggestions(self):
        pairs = [("20% 감소", "감소"), ("20% 감소", "20%에서 20% 감소"),
                 ("10과 20", "20과 10"), ("제1조", "제1항"), ("5mg", "5g"), ("-10", "10")]
        req = sample(review_depth="quick", review_paragraphs=[
            dict(paragraph=i, text=before) for i, (before, _) in enumerate(pairs, 1)])
        out = review.run(confirmed(req), lambda *_: dict(summary="자료 대조 필요", items=[
            item(i, before, after, "직접 대조할 수치") for i, (before, after) in enumerate(pairs, 1)]))
        self.assertTrue(out["complete"])
        self.assertTrue(all(i["status"] == "PENDING" for i in out["items"]))

        def overlap(step, _):
            return dict(summary="구절의 범위를 확인하세요.", items=[
                item(3, "모든 기록" if step["index"] == 0 else "기록이다.", "분석 자료", "연구 범위를 한정합니다."),
                item(3, "자료의 범위는 ", "자료는 ", "인접하되 겹치지 않습니다.")])

        out = review.run(confirmed(sample()), overlap)
        self.assertEqual((len(out["agreement"]), len(out["disagreement"])), (1, 1))
        self.assertIn("겹칩니다", out["items"][0]["hold"])
        self.assertTrue(out["items"][1]["shared"])
        self.assertFalse(out["items"][1]["conflict"])
        self.assertEqual(len([i for i in out["items"] if i["conflict"]]), 2)
        self.assertEqual(len([i for i in out["items"] if i["shared"]]), 2)
        req = sample(review_engines=["alone"]*3)
        out = review.run(confirmed(req), overlap)
        self.assertTrue(out["same_family"])
        self.assertFalse(out["agreement"])

    def test_location_and_external_references(self):
        def adapter(*_):
            return dict(summary="표시를 다시 대조하세요.", items=[
                item(3, "같은 말", "용어", "두 곳에 있습니다."),
                item(7, "없는 구절", "표현", "문구가 없습니다."),
                item(99, "자료", "문서", "범위 밖입니다."),
                item(8, "적용 가능성", "2024년의 판결 1건", "새로운 정보입니다."),
                item(8, "적용 가능성", "{{새 주석}}", "표지입니다.")])
        result = review.run(confirmed(sample(review_depth="quick")), adapter)
        self.assertTrue(all(v["status"] == "PENDING" and v["hold"] for v in result["items"]))
        self.assertEqual([v["anchored"] for v in result["items"]], [False, False, False, True, True])
        self.assertEqual(result["items"][2]["paragraph"], 0)

    def test_invalid_inputs_and_changed_receipt(self):
        for part in (dict(review_depth="other"), dict(review_limit=2), dict(review_limit=True),
                     dict(review_fields=["law", "unknown"]), dict(review_paragraphs=[]),
                     dict(review_paragraphs=[{"paragraph": 2, "text": "one"}]*2),
                     dict(review_paragraphs=[{"paragraph": 1, "text": "x"*30001}]),
                     dict(review_paragraphs=[{"paragraph": i+1, "text": "x"} for i in range(201)]),
                     dict(review_brief_limit=2000), dict(review_engines=["codex"])):
            with self.assertRaises(ValueError):
                review.preview(sample(**part))
        calls = []
        for part in (dict(review_scope="else"), dict(review_depth="deep"), dict(review_fields=["law"]),
                     dict(review_confirmed=False), dict(review_brief_limit=3900), dict(question="다른 요청"),
                     dict(engines=["claude"]), dict(review_limit=5), dict(seat_cfg={"codex": {"model": "other"}})):
            with self.assertRaises(ValueError):
                review.run(dict(confirmed(sample()), **part), lambda *a: calls.append(a))
        self.assertFalse(calls)

    def test_missing_invalid_and_stopped(self):
        req = confirmed(sample(review_depth="deep"))
        calls = []

        def adapter(step, prompt):
            calls.append(step["index"])
            if step["index"] == 0:
                return answer(0, "read")
            if step["index"] == 1:
                raise RuntimeError("private diagnostic")
            return "not JSON"

        out = review.run(req, adapter)
        self.assertFalse(out["complete"])
        self.assertFalse(out["agreement"])
        self.assertEqual(out["calls"], 3)
        self.assertNotIn("private diagnostic", repr(out))
        self.assertEqual(len(out["errors"]), 4)
        calls.clear()
        out = review.run(req, adapter, stopped=lambda: len(calls) >= 1)
        self.assertTrue(out["stopped"])
        self.assertFalse(out["complete"])
        self.assertEqual((out["calls"], len(out["items"])), (1, 2))
        out = review.run(confirmed(sample(engines=["mock"])), lambda s, p: answer(s["index"], s["phase"]))
        self.assertTrue(out["same_family"])
        self.assertEqual(out["agreement"], [])

    def test_bounded_briefs(self):
        for size in (2400, 3800, 13024):
            req = sample(review_depth="deep", review_brief_limit=size, review_paragraphs=[
                dict(paragraph=i+1, text="예시 원고.  "+"가"*980) for i in range(30)])
            sent = []

            def adapter(step, prompt):
                sent.append(len(prompt))
                self.assertLessEqual(len(prompt), step["max_chars"])
                if step["phase"] != "read":
                    packets = json.loads(prompt[len(step["prompt"]):])
                    self.assertTrue(all(len(row["items"]) == 12 and all(v["id"] and v["reason"].strip()
                                        for v in row["items"]) for row in packets))
                return dict(summary="설명이 분명함"*220, items=[
                    item(i+1, "예시", "다른"*50, '"'*310) for i in range(12)])

            out = review.run(confirmed(req), adapter)
            self.assertTrue(out["complete"])
            self.assertEqual(out["input_chars"], sum(sent))
            self.assertEqual(out["brief_truncated"], size != 13024)
            self.assertLessEqual(out["input_chars"], out["max_input_chars"])


@contextmanager
def isolated():
    """Use a throwaway root and fake every live seat and account source."""
    with TemporaryDirectory(prefix="review-test-") as folder:
        tmp = Path(folder)
        vault = tmp/"vault"
        vault.mkdir()
        env = dict(MULTIAI_SETTINGS=str(tmp/"isolated.json"), MULTIAI_ISOLATE="1", MULTIAI_NO_CLI="1",
                   MULTIAI_ISO_LOG=str(tmp/"isolated.log"), MULTIAI_VAULT=str(vault),
                   MULTIAI_SAVE_DIR=str(tmp/"out"), MULTIAI_LOCAL_HOME=str(tmp/"local"),
                   MULTIAI_NO_CLI_LOG=str(tmp/"blocked.log"))
        with patch.dict(os.environ, env), patch.object(sys, "argv", ["review-test"]):
            spec = importlib.util.spec_from_file_location("test_app", ROOT/"multi_ai_app.py")
            app = importlib.util.module_from_spec(spec)
            # Never read the user's saved app settings even when running this test in an installed tree.
            with patch("builtins.open", _safe_open(tmp)):
                spec.loader.exec_module(app)
            app._log = lambda *a, **kw: None
            app.vault_dir = lambda *a: str(vault)
            app.mirror_files = lambda *a, **kw: (0, "시험용 사본")
            app.seat_accounts = lambda *a: ("", [])
            app._mcp_servers = lambda *a: ("", {})
            app.refresh_extra_env = lambda *a: []
            app._agy_default_model = lambda: "test-gemini"
            app.codex_sol_latest = lambda *a, **kw: "test-codex"
            app.law_oc_value = lambda *a: ""
            app.MODEL_FAIL_PATH = str(tmp/"model-status.json")
            app.CONFIG_PATH = str(tmp/"settings-test.json")
            app.WORK_DIR = str(tmp/"work")
            Path(app.WORK_DIR).mkdir(exist_ok=True)
            Path(app.SAVE_DIR).mkdir(exist_ok=True)
            actual = []

            def fake(engine):
                def seat(prompt, timeout, cfg):
                    assert cfg.get("_review_single") and not cfg.get("_ws_write")
                    i = len(actual)
                    actual.append((engine, prompt))
                    phase = "synthesis" if "· 종합 총평" in prompt else "challenge" if "· 반론 재검토" in prompt else "read"
                    return True, json.dumps(answer(i, phase), ensure_ascii=False)
                return seat

            for key, spec in app.ENGINE_DEFS.items():
                spec["fn"] = fake(key)
                spec["check"] = lambda: True
            try:
                yield app, actual, tmp
            finally:
                for key in list(app.JOBS):
                    wait(app, key)


def _safe_open(tmp):
    original = open

    def wrapped(file, *args, **kw):
        if isinstance(file, (str, Path)) and Path(file).name in ("config.json", "settings.json"):
            file = tmp/"unused-test-config.json"
        return original(file, *args, **kw)
    return wrapped


def wait(app, key):
    deadline = time.monotonic()+12
    while not app.JOBS[key].get("done") and time.monotonic() < deadline:
        time.sleep(.01)
    assert app.JOBS[key].get("done")
    return app.JOBS[key]


class TestApp(unittest.TestCase):
    def test_preview_confirm_history_and_replay(self):
        with isolated() as (app, actual, _):
            client = app.app.test_client()
            self.assertIn("review", [r["kind"] for r in app.CK.kind_list()])
            self.assertEqual(app.CK.suggest("논문 심사 의견")[0]["kind"], "review")
            for depth, count in (("standard", 3), ("deep", 5), ("quick", 1)):
                actual.clear()
                data = sample(review_depth=depth)
                preview = client.post("/api/review/preview", json=data)
                self.assertEqual(preview.status_code, 200, preview.data)
                plan = preview.get_json()
                self.assertEqual(plan["calls"], count)
                self.assertTrue(any(s["engine"] == "pplx" for s in plan["roles"]))
                self.assertFalse(actual)
                data.update(review_proof=plan["proof"], review_confirmed=True)
                stale = client.post("/api/ask", json=dict(data, question="다른 요청"))
                self.assertEqual(stale.status_code, 400)
                self.assertFalse(actual)
                sent = client.post("/api/ask", json=data)
                self.assertEqual(sent.status_code, 200, sent.data)
                jid = sent.get_json()["job"]
                job = wait(app, jid)
                self.assertNotIn("error", job, job.get("error"))
                self.assertEqual(len(actual), count)
                self.assertTrue(job["review"]["complete"], job["review"]["errors"])
                self.assertNotIn("모든 기록", job["question"])
                self.assertIn("총평", job["report_output"])
                self.assertNotIn("_review", job)
                self.assertEqual(client.post("/api/ask", json=data).status_code, 400)
                self.assertEqual(len(actual), count)
                self.assertEqual(client.post(f"/api/continue/{jid}").status_code, 400)
                self.assertEqual(client.post(f"/api/followup/{jid}", json={"question": "자동 첨부"}).status_code, 400)
                self.assertEqual(client.post("/api/ask", json={"parent": jid, "question": "이어 묻기"}).status_code, 400)
                self.assertEqual(client.post("/api/ask", json={"review_depth": "deep", "question": "글"}).status_code, 400)
                result = client.get(f"/api/result/{jid}").get_json()
                self.assertEqual(result["review"], job["review"])
                self.assertEqual(result["review_plan"]["calls"], count)
                self.assertNotEqual(result["verdict"], "PASS")
                self.assertEqual(result["review_plan"]["max_input_chars"], plan["max_input_chars"])
                self.assertEqual(result["review"]["input_chars"], sum(len(text) for _, text in actual))
                for (_, text), step in zip(actual, plan["roles"]):
                    self.assertTrue(text.startswith(step["prompt"]))
                    self.assertLessEqual(len(text), step["max_chars"])
                check = 1 if depth != "quick" else 0
                self.assertEqual(result["dispute_counts"]["n"], check)
                self.assertEqual(result["result_head"]["agree"]["split"], check)
                self.assertNotIn("판정 PASS", result["result_head_md"])
                history = client.get("/api/runs").get_json()["runs"]
                record = next(h for h in history if h["run_id"] == jid)
                self.assertEqual(record["end"]["dispute_n"], check)
                for fmt in ("md", "txt"):
                    text = client.get(f"/api/export/{jid}?fmt={fmt}").get_data(as_text=True)
                    self.assertIn("심사자별 의견", text)
                    self.assertIn("표본", text)
                    self.assertNotIn("좌석 간 이견 0", text)
                    self.assertNotIn("허위", text)
                    self.assertNotIn("판정 PASS", text)
                    if check:
                        self.assertIn("서로 다른 수정안", text)
                self.assertTrue(Path(result["paths"]["final"]).is_file())
                app.JOBS.pop(jid)
                again = client.get(f"/api/result/{jid}").get_json()
                self.assertEqual(again["review"], result["review"])

    def test_parallel_previews_and_changed_settings(self):
        with isolated() as (app, actual, _):
            client = app.app.test_client()
            req = sample(review_depth="quick", review_engines=["pplx"])
            first, second = (client.post("/api/review/preview", json=req).get_json() for _ in (1, 2))
            self.assertNotEqual(first["proof"], second["proof"])
            approved = dict(req, review_proof=first["proof"], review_confirmed=True)
            for invalid in (dict(seat_cfg={"pplx": {"model": "other-model"}}),
                            dict(timeout=120), dict(review_brief_limit=3800),
                            dict(review_fields=["law"]), dict(review_proof="missing")):
                self.assertEqual(client.post("/api/ask", json=dict(approved, **invalid)).status_code, 400)
            self.assertFalse(actual)
            key = client.post("/api/ask", json=approved).get_json()["job"]
            self.assertEqual(wait(app, key)["review"]["proof"], first["proof"])
            self.assertEqual(client.post("/api/ask", json=approved).status_code, 400)
            approved["review_proof"] = second["proof"]
            with patch.object(app.CREV, "TTL", -1):
                self.assertEqual(client.post("/api/ask", json=approved).status_code, 400)
            self.assertEqual(len(actual), 1)

    def test_partial_stop_and_history(self):
        from threading import Event

        with isolated() as (app, actual, _):
            client = app.app.test_client()
            req = sample(review_engines=["claude", "pplx", "codex"])
            receipt = client.post("/api/review/preview", json=req).get_json()
            req.update(review_proof=receipt["proof"], review_confirmed=True)
            entered, release = Event(), Event()
            original = app.ENGINE_DEFS["claude"]["fn"]

            def delayed(*args):
                entered.set()
                if not release.wait(4):
                    raise RuntimeError("test timeout")
                return original(*args)

            app.ENGINE_DEFS["claude"]["fn"] = delayed
            job_id = client.post("/api/ask", json=req).get_json()["job"]
            try:
                self.assertTrue(entered.wait(3))
                state = client.get(f"/api/status/{job_id}").get_json()
                self.assertEqual(state["review_calls"], 1)
                self.assertNotIn("cfg", state)
                self.assertFalse(state["done"])
                self.assertEqual(client.post(f"/api/proceed/{job_id}").status_code, 400)
                self.assertEqual(client.post(f"/api/quick/{job_id}/claude").status_code, 400)
                self.assertTrue(client.post(f"/api/cancel/{job_id}").get_json()["ok"])
            finally:
                release.set()
            stopped = wait(app, job_id)["review"]
            self.assertTrue(stopped["stopped"])
            self.assertFalse(stopped["complete"])
            self.assertEqual(len(actual), 1)
            self.assertEqual(len(stopped["items"]), 2)
            self.assertTrue(stopped["errors"])
            view = client.get(f"/api/view/{job_id}").get_json()
            self.assertEqual(view["review"], stopped)
            self.assertIn("중단", view["head"]["verdict_line"])
            self.assertFalse(client.post(f"/api/resynth/{job_id}", json={}).get_json().get("job"))
            self.assertEqual(len(actual), 1)

    def test_invalid_output_and_write_failure(self):
        with isolated() as (app, actual, _):
            client = app.app.test_client()
            req = sample(review_depth="standard", review_engines=["claude", "pplx", "codex"])

            def invalid(*args):
                actual.append(("claude", "invalid"))
                return True, "모든 근거가 확인되었다는 임의 문장"

            app.ENGINE_DEFS["claude"]["fn"] = invalid
            plan = client.post("/api/review/preview", json=req).get_json()
            data = dict(req, review_proof=plan["proof"], review_confirmed=True)
            job_id = client.post("/api/ask", json=data).get_json()["job"]
            result = wait(app, job_id)["review"]
            self.assertFalse(result["complete"])
            self.assertEqual(len(actual), 2)
            self.assertEqual(result["summary"], "")
            self.assertEqual(result["calls"], 2)
            self.assertEqual(result["planned"], 3)
            self.assertEqual(len(result["errors"]), 2)
            self.assertNotIn("임의 문장", client.get(f"/api/export/{job_id}?fmt=md").get_data(as_text=True))
            actual.clear()
            req = sample(review_depth="quick")
            plan = client.post("/api/review/preview", json=req).get_json()
            with patch.object(app.CM, "_seat_finish", side_effect=OSError("write error")):
                data = dict(req, review_proof=plan["proof"], review_confirmed=True)
                job_id = client.post("/api/ask", json=data).get_json()["job"]
                job = wait(app, job_id)
                self.assertTrue(job["error"])
                self.assertTrue(job["done"])
                self.assertEqual(len(job["review"]["items"]), 2)
                self.assertEqual(len(actual), 1)

    def test_search_seat_keeps_json_and_never_retries(self):
        from io import BytesIO
        from urllib.error import HTTPError

        with isolated() as (app, actual, _):
            # Exercise only the adapter with an in-memory transport and a fake
            # loopback endpoint. No local service or provider is consulted.
            app._env2 = lambda key, default: "http://127.0.0.1:9/v1" if key.endswith("_URL") else ""
            app._pplx_model_ids = lambda *_: []
            app._port_open = lambda *_: True
            app.pwm_usage = lambda: None
            app.PPLX_MIN_GAP = 0
            cfg = {"_review_single": True, "context": "high"}
            raw = json.dumps(answer(0, "read"), ensure_ascii=False)
            reply = {"choices": [{"message": {"content": raw}}], "citations": ["https://example.invalid/source"]}
            transport = app._ask_pplx_body.__wrapped__
            prompt = review.preview(sample())["roles"][0]["prompt"]
            with patch.object(app.urllib.request, "urlopen", return_value=BytesIO(json.dumps(reply).encode())) as fake:
                ok, body = transport(prompt, 5, cfg)
                self.assertTrue(ok)
                self.assertEqual(body, raw)
                self.assertEqual(fake.call_count, 1)
                parts = json.loads(fake.call_args.args[0].data)["messages"]
                self.assertEqual(parts[-1]["role"], "user")
                self.assertEqual(parts[-1]["content"], prompt.split("\n", 1)[0])
                self.assertIn("모든 기록", parts[0]["content"])
                self.assertNotIn("모든 기록", parts[-1]["content"])
            for code in (400, 404, 422, 500):
                error = HTTPError("http://127.0.0.1:9", code, "mock", {}, BytesIO(b"curl: (55)"))
                with patch.object(app.urllib.request, "urlopen", side_effect=error) as fake:
                    ok, _ = transport(prompt, 5, cfg)
                    self.assertFalse(ok)
                    self.assertEqual(fake.call_count, 1)
            self.assertFalse(actual)

    def test_guards(self):
        with isolated() as (app, actual, _):
            client = app.app.test_client()
            for change in (dict(files=["document.txt"]), dict(ws="other"), dict(review_limit=1),
                           dict(engines=["unknown"]), dict(review_engines=["codex"]*3),
                           dict(seat_cfg={"codex": {"mode": "deep"}}), dict(parent="prior")):
                self.assertEqual(client.post("/api/review/preview", json=sample(**change)).status_code, 400)
            self.assertFalse(actual)
            self.assertEqual(client.post("/api/ask", json=sample()).status_code, 400)
            self.assertEqual(client.post("/api/ask", json=sample(kind="decision")).status_code, 400)
            self.assertFalse(app.JOBS)


class TestClients(unittest.TestCase):
    def test_cli_and_mcp_on_the_same_app(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO

        with isolated() as (app, actual, tmp):
            client = app.app.test_client()
            requests = []

            def http(method, path, body=None, **kwargs):
                requests.append(path)
                result = client.open(path, method=method, json=body)
                return result.status_code, result.get_json()

            def load(path):
                spec = importlib.util.spec_from_file_location("test_client", ROOT/path)
                module = importlib.util.module_from_spec(spec)
                with patch("builtins.open", _safe_open(tmp)):
                    spec.loader.exec_module(module)
                module._http = http
                return module

            cli = load("council.py")
            cli.ensure_app = lambda: (True, "")
            cli._alive = lambda: True
            mcp = load("mcp/council_mcp.py")
            mcp._ensure = lambda: None
            common = ["ask", "--kind", "review", "--review-depth", "standard",
                      "--review-field", "humanities", "--review-field", "empirical",
                      "--review-brief-limit", "3800", "--review-paragraphs", "-", "--review-limit", "3",
                      "-q", sample()["question"]]

            def command(args, code, source=None):
                stream, err = StringIO(), StringIO()
                data = json.dumps(sample()["review_paragraphs"]) if source is None else source
                with patch.object(sys, "stdin", StringIO(data)), redirect_stdout(stream), redirect_stderr(err):
                    self.assertEqual(cli.main(args), code, err.getvalue())
                return json.loads(stream.getvalue()) if stream.getvalue() else {}

            plan = command(common+["--review-preview"], 0)
            self.assertEqual(plan["calls"], 3)
            self.assertEqual(plan["brief_limit"], 3800)
            self.assertFalse(actual)
            command(common+["--review-confirmed"], 2)
            command(common+["--review-proof", plan["proof"]], 2)
            command(["ask", "--review-preview", "-q", "원고"], 2)
            self.assertNotIn("/api/ask", requests)
            run = command(common+["--review-proof", plan["proof"], "--review-confirmed"], 2)
            wait(app, run["id"])
            self.assertEqual(command(["result", run["id"]], 0)["review"]["calls"], 3)
            self.assertEqual(len(actual), 3)
            stdin = command(["ask", "--kind", "review", "--review-depth", "quick", "--review-stdin"],
                            0, "첫 문단.\n\n둘째 문단.")
            self.assertEqual(stdin["transmission"]["paragraphs"][-1], {"paragraph": 2, "text": "둘째 문단."})
            self.assertEqual(len(actual), 3)

            def invoke(tool, args, failed=False):
                msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": tool, "arguments": args}}
                result = mcp.handle(msg)["result"]
                self.assertEqual(bool(result.get("isError")), failed, result)
                if not failed:
                    return json.loads(result["content"][0]["text"])

            actual.clear()
            schema = mcp.TOOLS[0]["inputSchema"]["properties"]
            self.assertIn("review", schema["kind"]["enum"])
            self.assertIn("review_paragraphs", schema)
            invoke("council_ask", sample(bundle_paths=["never-open"]), True)
            invoke("council_ask", sample(kind="", review_preview=True), True)
            invoke("council_ask", sample(review_confirmed=True), True)
            req = sample(review_engines=["gemini", "pplx", "codex"])
            plan = invoke("council_ask", req)
            self.assertTrue(plan["preview"])
            self.assertEqual(plan["calls"], 3)
            self.assertFalse(actual)
            req.update(review_confirmed=True, review_proof=plan["proof"])
            sent = invoke("council_ask", req)
            wait(app, sent["run_id"])
            self.assertEqual([pair[0] for pair in actual], ["gemini", "pplx", "codex"])
            query = {"run_id": sent["run_id"]}
            self.assertEqual(invoke("council_status", query)["calls"], 3)
            self.assertFalse(app.JOBS[sent["run_id"]]["quality_first"])
            data = invoke("council_result", query)
            self.assertEqual(len(data["review"]["items"]), 4)
            self.assertEqual(len(data["review"]["agreement"]), 1)
            self.assertEqual(len(data["review"]["disagreement"]), 1)
            invoke("council_ask", req, True)
            self.assertEqual(len(actual), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
