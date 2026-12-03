#!/bin/bash
# ER翻译系统：新电脑第一次安装。双击运行。基于 g0v/OpenTransLive，GNU AGPL v3.0。
REPO="$(cd "$(dirname "$0")" && pwd)"
source "$REPO/live_server/scripts/er_mac_common.sh"

echo "ER翻译系统 · 安装"
echo "第一次安装要下载和构建程序，约 5–15 分钟，请保持联网。"

command -v git >/dev/null 2>&1 || fail "没有找到 git。请先按说明安装“命令行工具”（xcode-select --install）。"
ensure_docker

say "设置密钥和口令"
/usr/bin/python3 "$LIVE/scripts/er_setup_config.py" || fail "配置没有完成。"
[ -f "$LIVE/app/secret/config.toml" ] || fail "没有生成 config.toml。"
ensure_env_file

say "构建程序（第一次较慢）"
make_source_zip
compose build || fail "构建失败。请确认网络正常后重试。"
say "生成模型设置"
build_models || fail "生成模型设置失败。"

say "启动系统"
compose up -d || fail "启动失败。"
wait_ready
open "$URL"
finish "安装完成，浏览器已打开 $URL ，输入刚才设定的口令即可使用。以后每次用双击“启动.command”。"
