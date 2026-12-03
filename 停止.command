#!/bin/bash
# ER翻译系统：停止。双击运行。基于 g0v/OpenTransLive，GNU AGPL v3.0。
REPO="$(cd "$(dirname "$0")" && pwd)"
source "$REPO/live_server/scripts/er_mac_common.sh"

echo "ER翻译系统 · 停止"
ensure_docker
say "停止系统（字幕记录会保留）"
compose stop || fail "停止失败。可以直接退出 Docker Desktop。"
finish "系统已停止。"
