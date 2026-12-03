#!/bin/bash
# ER翻译系统：启动。双击运行。基于 g0v/OpenTransLive，GNU AGPL v3.0。
REPO="$(cd "$(dirname "$0")" && pwd)"
source "$REPO/live_server/scripts/er_mac_common.sh"

echo "ER翻译系统 · 启动"
[ -f "$LIVE/app/secret/config.toml" ] || fail "这台电脑还没有安装。请先双击“安装.command”。"
ensure_docker
ensure_env_file
make_source_zip
say "启动系统"
compose up -d || fail "启动失败。可以先双击“停止.command”，再重新启动。"
wait_ready
open "$URL"
finish "系统已启动：$URL 。用完后双击“停止.command”。"
