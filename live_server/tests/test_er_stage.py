"""ER stage screen: /stage/{sid} renders the standalone template and rejects bad IDs."""
import unittest

from fastapi import HTTPException
from starlette.requests import Request

import app
from app import er_stage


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
        self.assertIn("/static/er/stage.js?v=", html)
        self.assertIn("/static/er/stage.css?v=", html)
        # No viewer chrome on the stage: no buttons, menus or form controls.
        for tag in ("<button", "<select", "<input"):
            self.assertNotIn(tag, html)

    async def test_session_id_is_escaped_or_rejected(self):
        with self.assertRaises(HTTPException):
            await er_stage.stage_page(_request("/stage/x"), '"><script>')


if __name__ == "__main__":
    unittest.main()
