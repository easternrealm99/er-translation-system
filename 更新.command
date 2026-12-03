#!/bin/bash
# ER翻译系统：从 GitHub 拉取最新版本并重启。双击运行。基于 g0v/OpenTransLive，GNU AGPL v3.0。
REPO="$(cd "$(dirname "$0")" && pwd)"
source "$REPO/live_server/scripts/er_mac_common.sh"

echo "ER翻译系统 · 更新"
[ -f "$LIVE/app/secret/config.toml" ] || fail "这台电脑还没有安装。请先双击“安装.command”。"
if [ -n "$(git -C "$REPO" status --porcelain --untracked-files=no)" ]; then
  fail "这台电脑上的代码被改动过，为避免覆盖，没有更新。请联系开发者。"
fi
say "下载最新版本"
git -C "$REPO" pull --ff-only origin main || fail "下载失败。请确认网络正常后重试。"
git -C "$REPO" log -1 --format='当前版本：%h %s'

ensure_docker
ensure_env_file
make_source_zip
say "重新构建（有新依赖时较慢）"
compose build || fail "构建失败。"
build_models || fail "生成模型设置失败。"
say "重启系统"
compose up -d || fail "启动失败。"
compose restart backend >/dev/null || true
wait_ready
open "$URL"
finish "已更新到最新版本并重新启动。"
