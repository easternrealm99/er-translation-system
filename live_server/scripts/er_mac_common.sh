#!/bin/bash
# ER翻译系统：macOS 上安装、启动、停止、更新共用的步骤。基于 g0v/OpenTransLive，GNU AGPL v3.0。
# 由仓库根目录的 安装.command / 启动.command / 停止.command / 更新.command 引用（source）。
# 调用前需设好 REPO（仓库根目录）。

set -euo pipefail

LIVE="$REPO/live_server"
URL="http://localhost:5001"
# 从访达双击运行时 PATH 很短，补上 Docker Desktop 常见的位置。
export PATH="$PATH:/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin"

say() { printf '\n▶ %s\n' "$*"; }

fail() {
  printf '\n✖ %s\n' "$*"
  read -r -p "按回车关闭窗口…" _ || true
  exit 1
}

finish() {
  printf '\n✔ %s\n' "$*"
  read -r -p "按回车关闭窗口…" _ || true
}

# Docker Desktop 有时不建 /var/run/docker.sock，命令行要指向用户目录下的那个。
_use_user_socket() {
  if [ -S "$HOME/.docker/run/docker.sock" ]; then
    export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"
  fi
}

ensure_docker() {
  command -v docker >/dev/null 2>&1 || fail "没有找到 Docker。请先安装 Docker Desktop（见《笔记本安装说明》），再重新运行。"
  docker info >/dev/null 2>&1 || _use_user_socket
  if ! docker info >/dev/null 2>&1; then
    say "正在启动 Docker Desktop（第一次可能要一两分钟）…"
    open -ga Docker || fail "打不开 Docker Desktop，请确认已经安装在“应用程序”里。"
    for _ in $(seq 1 90); do
      _use_user_socket
      docker info >/dev/null 2>&1 && break
      sleep 2
    done
    docker info >/dev/null 2>&1 || fail "Docker Desktop 没有启动成功。请手动打开 Docker Desktop，等它显示 Running 后再试。"
  fi
}

compose() {
  (cd "$LIVE" && ./scripts/compose.sh -f compose.er.yaml "$@")
}

# 源代码下载包（AGPL 要求，页面右下角“源代码”链接）
make_source_zip() {
  git -C "$REPO" archive --format=zip HEAD -o "$LIVE/app/static/er/source.zip"
}

# models.toml 需要 Python 3.11 的 tomllib，在后端镜像里生成，不依赖本机 Python 版本。
build_models() {
  compose run --rm --no-deps \
    -v "$LIVE/scripts:/app/scripts:ro" -v "$LIVE/er:/app/er:ro" \
    backend /app/.venv/bin/python scripts/build_er_models.py
}

wait_ready() {
  say "等待系统就绪…"
  for _ in $(seq 1 90); do
    if curl -fs -o /dev/null "$URL/login"; then return 0; fi
    sleep 2
  done
  fail "系统没有在 3 分钟内启动。请截图这个窗口发给开发者。"
}

ensure_env_file() {
  if [ ! -f "$LIVE/.env" ]; then
    printf 'SERVER_PORT=5001\nENVIRONMENT=development\n' > "$LIVE/.env"
  fi
}
