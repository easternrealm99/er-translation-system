"""ER翻译系统：会场多语大屏 /stage/{sid}。

本文件是 ER 新增，不属于上游。大屏订阅与观众页 /rt/{sid} 相同的 SSE 字幕流
（/api/session/{sid}/stream），不改后端的广播逻辑。页面只渲染外壳，初始字幕由
SSE 的 segment_snapshot 提供，所以这里不读 Redis 或 MongoDB。

每种语言固定一块，跟随控制台勾选的翻译语言；每句的语言由页面自动判断
（static/er/stage-lang.js），不需要操作员切换。

SOURCE_FIRST（环境变量 ER_SOURCE_FIRST，compose.er.yaml 打开）：每次临时识别结果
先以“只有原文”的形式立即推送，译文随后到；这类推送在 SSE 里是 source_partial
事件，只发给带 source=1 的连接（大屏），观众页 /rt 不受影响。默认关闭，与上游一致。
"""
import os
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

SOURCE_FIRST = os.environ.get("ER_SOURCE_FIRST", "").strip().lower() in ("1", "true", "yes", "on")

_APP_DIR = Path(__file__).resolve().parent
_TEMPLATE_DIR = _APP_DIR / "sites" / "er"
_ASSETS = tuple(_APP_DIR / "static" / "er" / name for name in ("stage.css", "stage.js", "stage-lang.js"))

# Own loader so the page works whether or not SITE_TEMPLATES_DIR points at sites/er.
_templates = Jinja2Templates(directory=str(_TEMPLATE_DIR))


def _asset_version() -> str:
    # Cache-bust on edit: the files are bind-mounted, so a restart is enough.
    try:
        return str(int(max(os.path.getmtime(p) for p in _ASSETS)))
    except OSError:
        return "0"


async def stage_page(request: Request, sid: str):
    from . import sanitize_query_param  # late import: app/__init__ imports this module

    sid = sanitize_query_param(sid, "session ID")
    return _templates.TemplateResponse(
        request, "stage.html", {"id": sid, "asset_version": _asset_version()}
    )


def register_stage_routes(app, dependencies=None) -> None:
    app.add_api_route(
        "/stage/{sid}",
        stage_page,
        methods=["GET"],
        response_class=HTMLResponse,
        dependencies=dependencies or [],
    )
