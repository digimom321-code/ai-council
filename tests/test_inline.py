"""화면을 한 장으로 보내는지 본다. 대시보드가 /council/ 아래로 중계하고 바깥 기기의 보안 규칙이 따로 부른 파일을 막아도 화면이 떠야 한다.
   좌석 호출 0.  python -X utf8 -B tests/test_inline.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import multi_ai_app as m                                # noqa: E402

FAIL, N = [], [0]


def check(name, ok):
    N[0] += 1
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        FAIL.append(name)


c = m.app.test_client()
for url, up in (("/", ""), ("/view/abcdef12", "../")):
    h = c.get(url).get_data(as_text=True)
    check(url + " 따로 부르는 꾸밈 파일·스크립트 0", not re.search(r"<script[^>]+src=|<link[^>]+stylesheet|\.src\s*=\s*['\"]/static/", h))
    check(url + " 그리기 부품이 안에 있음", "window.CR = {" in h and "W.CG = {" in h or "window.CR = {" in h and "CG" in h)
    check(url + " 글꼴은 상대 주소", f"url({up}static/fonts/" in h and "url(/static/" not in h)
    check(url + " 여닫음 짝이 맞음", len(re.findall(r"<script\b", re.sub(r"(?s)(<script>).*?(</script>)", r"\1\2", h))) == h.count("</script>"))
    s = "".join(re.findall(r"(?s)<script>(.*?)</script>", h))
    check(url + " 스크립트 안에 <!-- 없음", "<!--" not in s)
    r = h.replace("'/api/", "'/council/api/").replace('"/api/', '"/council/api/').replace("`/api/", "`/council/api/")      # 대시보드 중계가 하는 일
    check(url + " 중계 뒤 남는 바깥 경로 0", not re.search(r"['\"`]/(api|view|legal|static)/", r.replace("BASE + '/view/'", "").replace("CR.base+'/legal/restored/'", "")))
print(f"\n{N[0] - len(FAIL)}/{N[0]} PASS" + ("" if not FAIL else " · FAIL " + " / ".join(FAIL)))
sys.exit(1 if FAIL else 0)
