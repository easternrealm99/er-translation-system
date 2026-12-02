"""ER翻译系统：会场三语大屏 /stage/{sid}。

本文件是 ER 新增，不属于上游。大屏订阅与观众页 /rt/{sid} 相同的 SSE 字幕流
（/api/session/{sid}/stream），不改后端的广播逻辑。页面只渲染外壳，初始字幕由
SSE 的 segment_snapshot 提供，所以这里不读 Redis 或 MongoDB。

演讲语言暂由网址参数 ?speaker=zh|ja|en 指定（默认中文）；阶段三改为由控制台按钮推送。
"""
import os
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

_APP_DIR = Path(__file__).resolve().parent
_TEMPLATE_DIR = _APP_DIR / "sites" / "er"
_ASSETS = (_APP_DIR / "static" / "er" / "stage.css", _APP_DIR / "static" / "er" / "stage.js")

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
