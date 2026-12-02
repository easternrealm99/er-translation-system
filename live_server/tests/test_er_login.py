"""ER shared-password login (app/er_login.py)."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from starlette.requests import Request

import app
from app import er_login

PW = {"er_login": {"PASSWORD": "test-only-pw"}}


def _request(path="/login", body=b"", session=None, query=b""):
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}
    scope = {"type": "http", "method": "POST" if body else "GET", "path": path,
             "headers": [(b"content-type", b"application/json")], "query_string": query,
             "session": session if session is not None else {}}
    return Request(scope, receive)


class SettingsTest(unittest.TestCase):
    def test_password_and_account(self):
        with patch.dict(er_login._CONFIG, PW), patch.dict(er_login.EMAIL_SETTINGS, {"ADMIN_EMAILS": []}):
            self.assertTrue(er_login.password_matches("test-only-pw"))
            self.assertFalse(er_login.password_matches("wrong"))
            self.assertFalse(er_login.password_matches(None))
            self.assertEqual(er_login.account_email(), er_login.DEFAULT_ACCOUNT)
        with patch.dict(er_login._CONFIG, {"er_login": {}}):
            self.assertFalse(er_login.password_matches(""))

    def test_routes_precede_upstream_login(self):
        paths = [getattr(r, "path", None) for r in app.app.routes]
        self.assertIn("/auth/er-password", paths)
        first_login = next(r for r in app.app.routes if getattr(r, "path", None) == "/login")
        self.assertIs(first_login.endpoint, er_login.login_page)


class LoginFlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_page_shows_password_form_only_when_configured(self):
        with patch.dict(er_login._CONFIG, PW):
            html = (await er_login.login_page(_request())).body.decode()
        self.assertIn('id="password-input"', html)
        self.assertNotIn('id="email-input"', html)
        with patch.dict(er_login._CONFIG, {"er_login": {}}):
            html = (await er_login.login_page(_request())).body.decode()
        self.assertIn('id="email-input"', html)

    async def test_right_password_signs_in_and_enables_microphone(self):
        users = MagicMock(update_one=AsyncMock())
        session = {}
        with (
            patch.dict(er_login._CONFIG, PW),
            patch.dict(er_login.EMAIL_SETTINGS, {"ADMIN_EMAILS": []}),
            patch.object(app, "users_collection", users),
            patch.object(app, "_require_same_origin", lambda r: None),
            patch("app.email_auth.get_or_create_user",
                  AsyncMock(return_value={"user_uid": "u1", "realtime_enabled": False})),
        ):
            out = await er_login.password_login(
                _request("/auth/er-password", b'{"password":"test-only-pw","next":"/panel/abcd"}', session))
        self.assertEqual(out["redirect"], "/panel/abcd")
        self.assertEqual(session, {"email": er_login.DEFAULT_ACCOUNT, "user_uid": "u1"})
        users.update_one.assert_awaited_once()

    async def test_wrong_password_is_rejected(self):
        session = {}
        with patch.dict(er_login._CONFIG, PW), patch.object(app, "_require_same_origin", lambda r: None):
            with self.assertRaises(HTTPException) as ctx:
                await er_login.password_login(_request("/auth/er-password", b'{"password":"nope"}', session))
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(session, {})


if __name__ == "__main__":
    unittest.main()
