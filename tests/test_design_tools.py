"""Design readiness contract. Local fixtures, simulated workers, no network, rendering or real seats."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import council_design_tools as dt
import council_eng as eng
import council as cli


def state(*missing):
    return patch.object(dt, "_state", side_effect=lambda k, *_: (
        "missing" if k in missing else "tested" if k == "qa" else "found"))


def preview(form="video", mode="prepro", **extra):
    return dt.preview(dict(design_form=form, design_mode=mode, **extra))


class Readiness(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, MULTIAI_LOCAL_HOME=self.temp.name,
                              MULTIAI_SETTINGS=str(Path(self.temp.name) / "empty.json"))
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_preproduction_never_requires_media(self):
        with patch.object(dt, "_state", return_value="missing"), patch.object(dt.media, "place") as place:
            r = preview(design_task="promo")
        self.assertEqual((r["status"], r["missing"], r["examples"]), ("plan", [], []))
        self.assertFalse(any(x["required"] for x in r["tools"]))
        place.assert_not_called()

    def test_auto_and_explicit_task(self):
        with state():
            for word, task in (("원고로 블로그 글", "blog"), ("F2 vlog", "vlog"), ("릴스", "promo"),
                               ("게시 전", "post"), ("일반", "general")):
                self.assertEqual(preview(question=word)["task"], task)
            self.assertEqual(preview(question="릴스", design_task="blog")["task"], "blog")
            self.assertEqual(dt.preview({"question": "카드에 쓸 로고"})["form"], "svg")
            self.assertEqual(dt.preview({"question": "발표 자료"})["form"], "pptx")

    def test_recommendation_does_not_select_production(self):
        with state():
            for name in dt.TASKS:
                result = preview("html", "contest", design_task=name)
                self.assertEqual((result["form"], result["mode"]), ("html", "contest"))
                self.assertEqual([t["id"] for t in result["tools"] if t["required"]],
                                 ["playwright", "browser"])

    def test_actions_match_the_selected_job(self):
        with state():
            a = preview(design_task="vlog")
            b = preview("html", "contest", design_task="blog")
            self.assertIn("auto_editor", [t["id"] for t in a["tools"]])
            self.assertNotIn("auto_editor", [t["id"] for t in b["tools"]])
            self.assertIn("OpenTimelineIO", a["kit"])
            self.assertNotIn("OpenTimelineIO", b["kit"])
            self.assertEqual(len(a["kit"]), 8)
            for line in a["examples"]:
                self.assertTrue(line.startswith("python tools/design_runtime.py --"))

    def test_actual_form_and_existing_design_validation(self):
        with state():
            r = preview("image", "contest")
            self.assertEqual(r["form"], "svg")
            self.assertEqual(r["mode"], "contest")
            for form, mode in (("pptx", "team"), ("image", "prepro"), ("video", "keyart")):
                with self.assertRaises(ValueError):
                    preview(form, mode)

    def test_fixed_categories_only(self):
        for body in (None, "x", [], {"path": "name"}, {"cmd": "run"}, {"question": []},
                     {"studio": {}}, {"question": "A" * 12001}, {"design_form": []},
                     {"design_task": "custom"}, {"design_mode": "create"}):
            with self.assertRaises(ValueError):
                dt.preview(body)

    def test_no_untrusted_clients_or_old_records(self):
        path = dt.runtime.profile_file().with_name("client-tools.json")
        path.parent.mkdir(parents=True)
        data = dict(checked=dt.date.today().isoformat(), directory=["Figma", "arbitrary"],
                    clients={"video": "reachable", "sound": "registered", "arbitrary": "reachable",
                             "image": "arbitrary"})
        path.write_text(json.dumps(data), encoding="utf8")
        report = dt.discovery("promo", "video")
        self.assertEqual(report["candidates"], ["Figma"])
        self.assertNotIn("arbitrary", str(report))
        self.assertEqual([x["evidence"] for x in report["clients"]], ["응답 확인", "등록 확인"])
        for value in ("2000-01-01", "invalid", "9999-12-31", None):
            path.write_text(json.dumps(dict(data, checked=value)), encoding="utf8")
            self.assertFalse(dt.discovery("promo", "video")["clients"])

    def test_blank_preview_only_suggests_a_form(self):
        with state():
            self.assertEqual(dt.preview(dict(design_task="vlog"))["form"], "video")
            self.assertEqual(dt.preview(dict(design_mode="team"))["form"], "image")
            d = dict(design_task="promo", question="블로그 표지용 로고")
            self.assertEqual(dt.preview(d)["form"], "svg")
            self.assertNotIn("design_form", d)

    def test_missing_module_not_a_success(self):
        with patch.object(dt, "_present", side_effect=ImportError):
            self.assertEqual(dt._state("browser", None, {}), "unknown")
        with patch.object(dt, "_state", return_value="unknown"):
            self.assertTrue(preview("html", "contest")["blocked"])

    def test_kit_missing_never_disables_standard_capture(self):
        with state("qa"):
            r = preview("svg", "contest")
            self.assertEqual(r["status"], "ready")
            self.assertFalse(r["examples"])
            self.assertTrue(any("--install" in f for f in r["fixes"]))
        with patch.object(dt, "_state", side_effect=lambda k,*rest: "failed" if k == "qa" else "found"):
            r = preview("svg", "contest")
            self.assertTrue(any("--self-test" in f for f in r["fixes"]))
            self.assertFalse(any("--install" in f for f in r["fixes"]))

    def test_legacy_doctor_cannot_vouch_for_missing_browser(self):
        with state("browser"), patch.object(dt.media, "doctor_load") as old:
            r = preview("html", "contest")
            self.assertTrue(r["blocked"])
            self.assertEqual(r["missing"], ["browser"])
            old.assert_not_called()

    def test_render_requirements_and_extras(self):
        with patch.object(dt, "_remote_possible", return_value=False):
            for form, target in (("video", "record"), ("video", "ffprobe"), ("video", "edge_tts"),
                                 ("pptx", "fitz"), ("pptx", "soffice"), ("pptx", "pil")):
                with self.subTest(target=target), state(target):
                    r = preview(form, "contest")
                    self.assertEqual((r["blocked"], r["missing"]), (True, [target]))
                    self.assertTrue(r["fixes"])
                    doc = dt.placement_doc({"_design_tools": r}, form)
                    self.assertEqual(dt.media.tools_ok(form, doc), (False, [target]))
            with state("qa", "resolve", "blender"):
                r = preview("video", "contest")
                self.assertFalse(r["blocked"])
                self.assertFalse(r["examples"])

    def test_allowed_worker_is_never_contacted_or_claimed_ready(self):
        old = dt.media.conf
        placement = dict(tool_host="WORKER", hosts={"WORKER": dict(os="windows", ssh="ignored", multiai="ok")})
        def conf(name):
            return {"placement": placement, "newpc_policy": {"design_remote": True}}.get(name, old(name))
        with state("ffprobe"), patch.object(dt.media, "host", return_value="CALLER"), \
                patch.object(dt.media, "conf", side_effect=conf), patch.object(dt.media, "on", return_value=True), \
                patch.object(dt.media, "newpc_busy") as check, patch.object(dt.media, "place") as place:
            r = preview("video", "contest")
            self.assertFalse(r["blocked"])
            self.assertTrue(r["remote_possible"])
            self.assertEqual(r["status"], "conditional")
            self.assertNotIn("WORKER", json.dumps(r))
            check.assert_not_called()
            place.assert_not_called()

    def test_no_remote_route_without_design_consent(self):
        with state("comfyui"), patch.object(dt.media, "on", return_value=False):
            self.assertTrue(preview("video", "team")["blocked"])
            self.assertTrue(preview("image", "team")["alternate"])
            j = dict(engines=["claude"])
            self.assertTrue(dt.prepare({}, dict(form="image", design_mode="team"), j)["blocked"])

    def test_art_does_not_substitute_another_generator(self):
        with state("agy"), patch.object(dt.media, "place") as placement:
            r = preview("image", "keyart")
            self.assertEqual(r["missing"], ["agy"])
            self.assertFalse(r["alternate"])
            self.assertTrue(r["blocked"])
            placement.assert_not_called()

    def test_preview_does_not_echo_or_submit_source(self):
        private = "NEVER_SERIALIZE_OR_TRANSMIT"
        with state(), patch.object(dt.media, "doctor") as doctor, patch.object(eng, "seat") as seat:
            report = preview(question=private)
            self.assertNotIn(private, json.dumps(report))
            self.assertNotIn(self.temp.name, json.dumps(report))
            self.assertNotIn(private, dt.summary_md(report))
            self.assertNotIn(private, str(eng.r5m_meta({"_design_tools": report})))
            doctor.assert_not_called()
            seat.assert_not_called()

    def test_no_module_install_or_process_when_kit_absent(self):
        with patch.object(dt.runtime, "install") as install, patch.object(dt.subprocess, "run") as run:
            self.assertEqual(dt._self_test(), "missing")
            install.assert_not_called()
            run.assert_not_called()

    def test_self_test_fixed_arguments_and_cache(self):
        py = dt.runtime.python_path()
        py.parent.mkdir(parents=True)
        py.touch()
        with patch.object(dt.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(dict(ok=True, result=dt.QA)).encode())
            self.assertEqual(dt._self_test(), "tested")
            self.assertEqual(dt._self_test(), "tested")
            run.assert_called_once()
            args, kw = run.call_args
            self.assertEqual(args[0], dt.runtime.command("--self-test"))
            self.assertFalse(kw.get("shell"))
            self.assertLessEqual(kw["timeout"], 15)

    def test_partial_invalid_or_timed_out_kit(self):
        py = dt.runtime.python_path()
        py.parent.mkdir(parents=True)
        py.touch()
        for out in (b"not json", b"[]", b'{"ok":true,"result":{"pillow":"ok"}}', b'{"ok":false}'):
            with patch.dict(dt._LAST, key=None), patch.object(dt.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, out)
                self.assertEqual(dt._self_test(), "failed")
        with patch.dict(dt._LAST, key=None), patch.object(dt.subprocess, "run",
                                                          side_effect=subprocess.TimeoutExpired("test", 1)):
            self.assertEqual(dt._self_test(), "failed")

    def test_local_profile_is_explicit_and_exclusive(self):
        root = Path(self.temp.name) / "studio"
        for value in ("relative", "//example.org/a", r"\\host\file"):
            with self.assertRaises(ValueError):
                dt.runtime.link_studio(value, 0)
        comfy = root / "comfyui"
        (comfy / "models").mkdir(parents=True)
        py = comfy / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        py.parent.mkdir(parents=True)
        py.touch()
        (comfy / "main.py").touch()
        dt.runtime.link_studio(root, 1)
        dt.runtime.link_studio(root, 1)
        with self.assertRaises(FileExistsError):
            dt.runtime.link_studio(root, 0)
        self.assertEqual(dt.runtime.studio_link(), (root.resolve(), 1))
        self.assertEqual(dt.studio.conf()["comfy"]["gpu"], 1)
        self.assertFalse(dt._models(dt.studio.conf()["comfy"], True))
        with patch.object(dt.studio.CE._cm(), "load_protocol",
                          return_value={"studio": {"comfy": {"root": "configured", "gpu": 2}}}):
            self.assertEqual(dt.studio.conf()["comfy"]["root"], "configured")
            self.assertEqual(dt.studio.conf()["comfy"]["gpu"], 2)
        self.assertFalse(dt.studio.DEFAULT["comfy"]["root"])

    def test_cli_check_is_local_and_has_a_blocking_exit_code(self):
        with state("browser"), patch.object(cli, "_http") as http, patch.object(cli, "ensure_app") as start:
            out = io.StringIO()
            with redirect_stdout(out):
                code = cli.main(["design-tools", "--form", "svg", "--json"])
            self.assertEqual(code, 3)
            self.assertTrue(json.loads(out.getvalue())["blocked"])
            start.assert_not_called()
            http.assert_not_called()

    def test_mcp_only_forwards_selected_enums(self):
        spec = importlib.util.spec_from_file_location("design_mcp", ROOT / "mcp/council_mcp.py")
        mc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mc)
        with patch.object(mc, "_ensure"), patch.object(mc, "_http", return_value=(200, {"status": "plan"})) as http:
            opts = dict(design_mode="prepro", design_task="promo")
            self.assertEqual(mc.tool_kinds({"design_tools": opts})["status"], "plan")
            http.assert_called_once_with("POST", "/api/design_tools", opts)
            for body in ({"design_tools": {"question": "no"}}, {"design_tools": {"design_form": "unknown"}},
                         {"design_tools": {}, "question": "no"}, {"design_tools": []}):
                with self.assertRaises(ValueError):
                    mc.tool_kinds(body)
            self.assertEqual(http.call_count, 1)


class EntryPoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        d = Path(cls.temp.name)
        env = patch.dict(os.environ, MULTIAI_ISOLATE="1", MULTIAI_NO_CLI="1",
                         MULTIAI_NO_CLI_LOG=str(d / "no_cli.log"), MULTIAI_ISO_LOG=str(d / "iso.log"),
                         MULTIAI_SETTINGS=str(d / "empty.json"), MULTIAI_SAVE_DIR=str(d / "answers"),
                         MULTIAI_LOCAL_HOME=str(d / "local"), MULTIAI_VAULT=str(d / "vault"))
        env.start()
        cls.addClassCleanup(env.stop)
        spec = importlib.util.spec_from_file_location("design_app", ROOT / "multi_ai_app.py")
        cls.appmod = m = importlib.util.module_from_spec(spec)
        with patch.object(sys, "argv", [str(ROOT / "multi_ai_app.py")]):
            spec.loader.exec_module(m)
        m.CFG.clear()
        m.CFG.update(json.loads(json.dumps(m.DEFAULT_CONFIG)))
        m.CFG["claude"]["mcpdir"] = str(d)
        m.CONFIG_PATH = str(d / "app.json")
        m.MODEL_FAIL_PATH = str(d / "failed.json")
        cls.client = m.app.test_client()

    def test_preview_without_job_or_media_side_effects(self):
        m = self.appmod
        before = set(m.JOBS)
        with state(), patch.object(m.threading.Thread, "start") as start, \
                patch.object(m.CMED, "doctor") as doctor, patch.object(m.CMED, "place") as place, \
                patch.object(m.CMED, "tts") as tts:
            response = self.client.post("/api/design_tools", json={"design_mode": "prepro",
                                         "question": "영상 기획 PRIVATE_INPUT"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["status"], "plan")
            self.assertNotIn("PRIVATE_INPUT", response.get_data(as_text=True))
            self.assertEqual(before, set(m.JOBS))
            for call in (start, doctor, place, tts):
                call.assert_not_called()

    def test_reject_bad_request_before_probe(self):
        with patch.object(dt, "_state") as probe:
            for inp in ({"settings": {}}, {"run": True}, {"command": "--install"}, {"files": []},
                        {"design_task": "other"}, {}, {"question": "x" * 100001}):
                r = self.client.post("/api/design_tools", json=inp if inp else [False])
                self.assertIn(r.status_code, (400, 413))
            self.assertEqual(self.client.get("/api/design_tools").status_code, 405)
            self.assertEqual(self.client.post("/api/design_tools", data="not json").status_code, 400)
            probe.assert_not_called()

    def test_ask_rechecks_and_refuses_before_creating_job(self):
        m = self.appmod
        before = set(m.JOBS)
        with state():
            good = preview("html", "contest")
        with state("browser"), patch.object(m.threading.Thread, "start") as start:
            r = self.client.post("/api/ask", json=dict(kind="design", question="카드", design_form="html",
                                 design_tools=good, _design_tools=good, design_task="post"))
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json["design_tools"]["missing"], ["browser"])
            self.assertNotIn("job", r.json)
            self.assertEqual(before, set(m.JOBS))
            start.assert_not_called()

    def test_plan_job_is_accepted_when_every_media_tool_is_absent(self):
        m = self.appmod
        with patch.object(dt, "_state", return_value="missing"), patch.object(m.threading.Thread, "start") as start:
            r = self.client.post("/api/ask", json=dict(kind="design", question="홍보 영상 기획",
                                                        design_mode="prepro"))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json["design_tools"]["status"], "plan")
            job = m.JOBS[r.json["job"]]
            self.assertEqual(job["_design_tools"], r.json["design_tools"])
            self.assertEqual(job["_r5m"]["design_mode"], "prepro")
            self.assertTrue(start.called)
            with patch.object(eng, "_dsg_run_prepared", side_effect=lambda j: j.update(final_md="Report")):
                eng.dsg_run(job)
                self.assertIn("기획 가능", job["final_md"])
                self.assertIn("design_tools", eng.r5m_meta(job))

    def test_other_routes_are_unchanged(self):
        m = self.appmod
        with patch.object(dt, "prepare") as check, patch.object(m.threading.Thread, "start"):
            r = self.client.post("/api/ask", json=dict(question="test", engines=["claude"]))
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("design_tools", r.json)
            check.assert_not_called()

    def test_static_files(self):
        for route, required in (("/", 'id="design-tools"'), ("/static/design_tools.css", "#dt-body"),
                                ("/static/design_tools.js", "/api/design_tools")):
            with self.client.get(route) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(required, res.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
