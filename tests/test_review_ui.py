"""Optional Playwright smoke test. No network, no installed profile, no AI calls."""
import json
import os
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from test_review import isolated, sample

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def capture(locator, name):
    folder = os.environ.get("REVIEW_SCREENSHOTS")
    if folder:
        locator.screenshot(path=str(Path(folder)/(name+".png")))


@unittest.skipUnless(sync_playwright, "Playwright is optional")
class TestBrowser(unittest.TestCase):
    def test_form_dialog_reading_and_history(self):
        with isolated() as (app, actual, tmp), sync_playwright() as pw:
            client = app.app.test_client()
            browser = pw.chromium.launch(headless=True, args=["--disable-background-networking"])
            ctx = browser.new_context(viewport={"width": 1230, "height": 960}, service_workers="block")
            page = ctx.new_page()
            page.set_default_timeout(6000)
            errors, api, jobs = [], [], []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            origin = "http://127.0.0.1:8787"

            def local(route):
                request = route.request
                url = urlsplit(request.url)
                path = url.path
                if url.scheme+"://"+url.netloc != origin:
                    errors.append("external resource")
                    return route.abort()
                if path.startswith("/api/"):
                    api.append(path)
                payload = {
                    "/api/engines": {"engines": {key: dict(label=label, available=True, note="모의 심사")
                                                 for key, label in (("codex", "ChatGPT"), ("claude", "Claude"),
                                                                    ("gemini", "Gemini"), ("pplx", "Perplexity"))}},
                    "/api/config": app.DEFAULT_CONFIG, "/api/runs": {"runs": []},
                    "/api/model_catalog": {}, "/api/pplx_usage": {}, "/api/codex_usage": {}, "/api/media_doctor": {}
                }
                if path in payload:
                    return route.fulfill(status=200, content_type="application/json", body=json.dumps(payload[path]))
                if path not in ("/", "/api/ask", "/api/kinds", "/api/review/preview") and not path.startswith(
                        ("/static/", "/api/status/", "/api/view/", "/view/")):
                    errors.append(path)
                    return route.abort()
                response = client.open(path+("?"+url.query if url.query else ""), method=request.method,
                                       data=request.post_data or None, content_type="application/json")
                if response.status_code >= 400:
                    errors.append((path, response.status_code, response.get_json(silent=True)))
                if path == "/api/ask" and response.status_code == 200:
                    jobs.append(response.get_json()["job"])
                try:
                    route.fulfill(status=response.status_code, body=response.data, content_type=response.content_type)
                finally:
                    response.close()

            ctx.route("**/*", local)
            try:
                page.goto(origin)
                q = page.locator("#q")
                q.fill("앞서 쓰던 다른 질문")
                page.locator('[data-k="review"]').click()
                self.assertEqual(q.input_value(), "")
                page.locator("#rkLimit").select_option("1")
                self.assertTrue(page.locator("#go").is_disabled())
                page.locator('[name=rkDepth][value=quick]').check()
                self.assertEqual(page.locator("#rkRoles select").count(), 1)
                page.locator("#rkLimit").select_option("5")
                page.locator('[name=rkDepth][value=deep]').check()
                self.assertEqual(page.locator("#rkRoles select").count(), 5)
                page.locator(".rkAdvanced summary").click()
                page.locator("#rkBrief").select_option("3800")
                page.locator(".rkAdvanced summary").click()
                page.locator('[name=rkField][value=humanities]').check()
                page.locator('[name=rkField][value=empirical]').check()
                self.assertFalse(page.locator('[name=rkField][value=general]').is_checked())
                raw = ["연구의 목적을 밝힌다.", "공개 청구 자료를 분석한다.", "", "연구 기간과 자료의 분류 기준을 밝힌다.",
                       "분석 단위를 구분한다.", "연구의 한계와 후속 과제를 살핀다.", "", ""]
                for row in sample()["review_paragraphs"]:
                    raw[row["paragraph"]-1] = row["text"]
                text = "\n\n".join(raw)
                page.locator("#rkFile").set_input_files(dict(name="sample.md", mimeType="text/markdown",
                                                             buffer=text.encode("utf-8")))
                page.wait_for_function("document.querySelector('#q').value.includes('모든 기록')")
                page.locator('[data-k=""]').click()
                self.assertEqual(q.input_value(), "앞서 쓰던 다른 질문")
                page.locator('[data-k="review"]').click()
                self.assertEqual(q.input_value(), text)
                self.assertTrue(page.locator(".filebar").is_hidden())
                self.assertFalse(actual)
                self.assertNotIn("/api/review/preview", api)
                page.locator("#rkInstruction").fill("결과와 결론의 범위를 살펴보세요.")
                capture(page.locator(".ask"), "review-form")
                page.locator("#go").click()
                page.locator("#rkBegin").wait_for()
                self.assertTrue(page.locator("#rkBegin").is_disabled())
                self.assertEqual(page.locator(".rkSteps details").count(), 5)
                self.assertIn("3,800자", page.locator("#rkPreview").inner_text())
                self.assertIn("결과와 결론", page.locator(".rkSteps pre").first.text_content())
                self.assertNotIn("앞서 쓰던", page.locator(".rkSteps pre").first.text_content())
                self.assertIn("모든 기록", page.locator(".rkSteps pre").first.text_content())
                capture(page.locator("#rkPreview"), "review-preview")
                page.locator("[data-rk-back]").last.click()
                self.assertFalse(actual)
                self.assertNotIn("/api/ask", api)
                page.locator("#go").click()
                page.locator("#rkAgree").check()
                page.evaluate("document.querySelector('#q').value+='달라진 내용'")
                page.locator("#rkBegin").click()
                page.locator("#rkIssue").wait_for()
                self.assertIn("다시 확인", page.locator("#rkIssue").inner_text())
                self.assertNotIn("/api/ask", api)
                q.fill(text)
                page.locator("#go").click()
                page.locator("#rkAgree").check()
                page.locator("#rkBegin").click()
                page.locator(".rkReport").wait_for()
                self.assertFalse(errors, errors)
                self.assertEqual(len(actual), 5)
                self.assertEqual(q.input_value(), text)
                self.assertEqual(len(jobs), 1)
                self.assertEqual(page.locator(".rkItem:visible").count(), 6)
                self.assertEqual(page.locator(".rkGroup").count(), 2)
                self.assertEqual(page.locator(".rkItemHead strong").all_text_contents(),
                                 ["3문단", "3문단", "7문단", "7문단", "7문단", "8문단"])
                self.assertIn("종합 총평", page.locator(".rkSummary").inner_text())
                capture(page.locator("#readv"), "review-result")
                page.locator("[data-rk-filter=dispute]").click()
                self.assertEqual(page.locator(".rkItem:visible").count(), 2)
                page.locator(".rkTools input").fill("시점")
                self.assertEqual(page.locator(".rkItem:visible").count(), 1)
                page.locator(".rkPriority button").first.click()
                self.assertEqual(page.locator(".rkItem:visible").count(), 6)
                self.assertEqual(page.locator(".rkItem:focus").count(), 1)
                page.locator(".rkTools select").select_option("2")
                self.assertEqual(page.locator(".rkItem:visible").count(), 1)
                page.set_viewport_size({"width": 370, "height": 820})
                capture(page.locator(".ask"), "review-mobile-form")
                self.assertTrue(page.locator(".ask").evaluate("el=>el.scrollWidth<=el.clientWidth+1"))
                page.goto(origin+"/view/"+jobs[0])
                page.locator(".rkReport").wait_for()
                self.assertIn("공개 범위", page.locator(".rkSummary").inner_text())
                self.assertEqual(page.locator(".rkItem").count(), 6)
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1"))
                page.emulate_media(color_scheme="dark")
                capture(page.locator("#v"), "review-mobile-result")
                self.assertFalse(errors, errors)
                self.assertEqual(api.count("/api/ask"), 1)
            except Exception:
                print("Errors", errors, "Requests", api)
                if page.locator("#rkIssue").count():
                    print("Notice", page.locator("#rkIssue").text_content())
                raise
            finally:
                ctx.close()
                browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
