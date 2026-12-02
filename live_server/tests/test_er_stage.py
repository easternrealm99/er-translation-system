"""ER stage screen: /stage/{sid} page and per-sentence language detection."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from fastapi import HTTPException
from starlette.requests import Request

import app
from app import er_stage

STAGE_LANG_JS = Path(__file__).resolve().parent.parent / "app" / "static" / "er" / "stage-lang.js"
CODES = {"zh": "zh-Hans-CN", "ja": "ja-JP", "en": "en-US"}


def _request(path: str) -> Request:
    return Request({"type": "http", "method": "GET", "path": path, "headers": [], "query_string": b""})


class StagePageTest(unittest.IsolatedAsyncioTestCase):
    async def test_route_is_registered(self):
        paths = {getattr(r, "path", None) for r in app.app.routes}
        self.assertIn("/stage/{sid}", paths)

    async def test_renders_session_and_assets(self):
        resp = await er_stage.stage_page(_request("/stage/demo-room"), "demo-room")
        html = resp.body.decode()
        self.assertEqual(resp.status_code, 200)
        self.assertIn('data-session="demo-room"', html)
        for asset in ("stage-lang.js", "stage.js", "stage.css"):
            self.assertIn(f"/static/er/{asset}?v=", html)
        self.assertEqual(html.count('class="stage-block"'), 3)
        # No viewer chrome on the stage: no buttons, menus or form controls.
        for tag in ("<button", "<select", "<input"):
            self.assertNotIn(tag, html)

    async def test_panel_has_one_click_stage_link(self):
        panel = (Path(__file__).resolve().parent.parent / "app" / "sites" / "er" / "panel.html").read_text()
        self.assertEqual(panel.count('href="/stage/{{ sid }}" target="_blank"'), 1)
        self.assertIn("打开大屏", panel)

    async def test_bad_session_id_is_rejected(self):
        with self.assertRaises(HTTPException):
            await er_stage.stage_page(_request("/stage/x"), '"><script>')


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StageLanguageDetectionTest(unittest.TestCase):
    def detect(self, cases, codes=CODES):
        script = (
            f"const {{detectLanguage}} = require({json.dumps(str(STAGE_LANG_JS))});"
            f"const cases = {json.dumps(cases, ensure_ascii=False)};"
            f"const codes = {json.dumps(codes)};"
            "console.log(JSON.stringify(cases.map(c => detectLanguage(c[0], c[1], codes))));"
        )
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_sentences(self):
        cases = [
            ["今天的展览从这里开始。", {"zh-Hans-CN": "今天的展览从这里开始。", "ja-JP": "今日の展覧会はここから始まります。", "en-US": "Today's exhibition starts here."}],
            ["この作品はいつ頃のものですか？", {"zh-Hans-CN": "这件作品是什么时候的？", "ja-JP": "この作品はいつ頃のものですか？", "en-US": "When is this work from?"}],
            ["Thank you very much.", {"zh-Hans-CN": "非常感谢。", "ja-JP": "ありがとうございます。", "en-US": "Thank you very much."}],
            # Kanji-only Japanese: the Chinese rendering changes the glyphs, the Japanese keeps them.
            ["東京国立博物館。", {"zh-Hans-CN": "东京国立博物馆。", "ja-JP": "東京国立博物館。", "en-US": "Tokyo National Museum."}],
            ["陰陽五行。", {"zh-Hans-CN": "阴阳五行。", "ja-JP": "陰陽五行。", "en-US": "Yin-Yang and the Five Elements."}],
            # A Chinese sentence with an English acronym is still Chinese.
            ["我们用AI做现场翻译。", {"zh-Hans-CN": "我们用AI做现场翻译。", "ja-JP": "AIで現場翻訳をします。", "en-US": "We use AI for live translation."}],
            ["……", {}],
        ]
        self.assertEqual(self.detect(cases), ["zh", "ja", "en", "ja", "ja", "zh", None])

    def test_language_outside_the_session_is_still_recognised(self):
        # zh+en session: a Japanese remark is recognised as Japanese, so both blocks show translations.
        cases = [["ありがとうございます。", {"zh-Hans-CN": "谢谢。", "en-US": "Thank you."}]]
        self.assertEqual(self.detect(cases, {"zh": "zh-Hans-CN", "en": "en-US"}), ["ja"])


if __name__ == "__main__":
    unittest.main()
