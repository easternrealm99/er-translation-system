"""ER翻译系统：内部使用的固定口令登录，代替邮箱验证码。

本文件是 ER 新增，不属于上游。基于 g0v/OpenTransLive，GNU AGPL v3.0。

口令写在 app/secret/config.toml（不提交到仓库）：

    [er_login]
    PASSWORD = "……"
    # 可选：登录后使用的账号。默认是 ADMIN_EMAILS 里的第一个；
    # 都没填时用内置账号 er@internal.invalid（新装的电脑不需要邮箱）
    # ACCOUNT_EMAIL = "……"

配置了口令时，/login 显示口令框，输对后以这个账号登录（与验证码登录后的状态
相同，浏览器默认记住两周），并为这个账号打开麦克风/实时权限，新装的电脑填好口令
即可直接使用；没配置口令时 /login 仍是上游的邮箱验证码登录。
大屏 /stage 和观众页 /rt 本来就不用登录。
"""
import hmac
import uuid
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .config import _CONFIG, EMAIL_SETTINGS

# .invalid 是保留域名，永远不会收到邮件
DEFAULT_ACCOUNT = "er@internal.invalid"

_APP_DIR = Path(__file__).resolve().parent
# Own loader so the page works whether or not SITE_TEMPLATES_DIR points at sites/er.
_templates = Jinja2Templates(directory=[str(_APP_DIR / "sites" / "er"), str(_APP_DIR / "templates")])


def _settings() -> dict:
    section = _CONFIG.get("er_login")
    return section if isinstance(section, dict) else {}


def configured_password() -> str:
    value = _settings().get("PASSWORD", "")
    return value if isinstance(value, str) else ""


def account_email() -> str:
    email = (_settings().get("ACCOUNT_EMAIL")
             or next(iter(EMAIL_SETTINGS.get("ADMIN_EMAILS") or []), "")
             or DEFAULT_ACCOUNT)
    return str(email).strip().lower()


def password_matches(given) -> bool:
    expected = configured_password()
    if not expected or not isinstance(given, str):
        return False
    return hmac.compare_digest(given.encode(), expected.encode())


async def login_page(request: Request):
    from . import _get_session_email, _is_admin_email, _safe_next_path, templates

    next_path = _safe_next_path(request.query_params.get("next"))
    email = _get_session_email(request)
    if email:
        target = next_path or ("/dashboard" if _is_admin_email(email) else "/user-dashboard")
        return RedirectResponse(url=target, status_code=302)
    context = {"request": request, "next_path": next_path}
    if not configured_password():
        return templates.TemplateResponse("login.html", context)
    _templates.env.globals.update(templates.env.globals)
    return _templates.TemplateResponse("er_login.html", context)


async def password_login(request: Request):
    from . import _require_same_origin, _safe_next_path, users_collection
    from .email_auth import get_or_create_user

    _require_same_origin(request)
    email = account_email()
    if not configured_password():
        raise HTTPException(status_code=404, detail="Password login is not configured")
    try:
        body = await request.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict) or not password_matches(body.get("password")):
        raise HTTPException(status_code=401, detail="口令不对")

    # Same session state as a verified email code (see verify_otp_endpoint).
    user_uid = request.session.get("user_uid") or str(uuid.uuid4())
    user_doc = await get_or_create_user(users_collection, email, user_uid)
    # Internal use: whoever knows the password may run the microphone.
    if not user_doc.get("realtime_enabled"):
        await users_collection.update_one({"email": email}, {"$set": {"realtime_enabled": True}})
    request.session["email"] = email
    request.session["user_uid"] = user_doc.get("user_uid", user_uid)

    next_path = body.get("next")
    redirect = (_safe_next_path(next_path) if isinstance(next_path, str) else None) or "/user-dashboard"
    return {"status": "ok", "redirect": redirect}


def register_login_routes(app, page_dependencies=None, login_dependencies=None) -> None:
    """Must run before the upstream /login route is declared, so this one wins."""
    app.add_api_route("/login", login_page, methods=["GET"], response_class=HTMLResponse,
                      dependencies=page_dependencies or [])
    app.add_api_route("/auth/er-password", password_login, methods=["POST"],
                      dependencies=login_dependencies or [])
