#!/usr/bin/env python3
"""ER翻译系统：新电脑上建立 app/secret/config.toml。

从 config.example.toml 复制一份，填入：
  - Gemini API 密钥（输入时不显示，可以直接粘贴）
  - 会话加密用的 SECRET_KEY（自动随机生成，每台电脑各不相同）
  - 登录口令（同 er_set_password.py）
密钥和口令只写进 config.toml（不提交到仓库），不打印。
只用 Python 标准库，macOS 自带的 python3（3.9）即可运行。

用法（在 live_server/ 下）：python3 scripts/er_setup_config.py
"""
import getpass
import json
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from er_set_password import set_password  # noqa: E402

SECRET_DIR = Path(__file__).resolve().parents[1] / "app" / "secret"
EXAMPLE = SECRET_DIR / "config.example.toml"
CONFIG = SECRET_DIR / "config.toml"


def set_value(text: str, key: str, value: str) -> str:
    """把形如 KEY = "..." 的一行换成新值；这一行在示例配置里只出现一次。"""
    pattern = re.compile(r'(?m)^' + re.escape(key) + r'\s*=.*$')
    if len(pattern.findall(text)) != 1:
        raise SystemExit(f"config.example.toml 里找不到唯一的 {key}，请联系开发者。")
    line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
    return pattern.sub(lambda _: line, text, count=1)


def ask_secret(prompt: str) -> str:
    while True:
        value = getpass.getpass(prompt).strip()
        if value:
            return value
        print("不能为空，请重新输入。")


def ask_password() -> str:
    while True:
        pw = ask_secret("请设定登录口令（输入时不显示）：")
        if pw == getpass.getpass("再输入一次确认："):
            return pw
        print("两次不一样，请重新输入。")


def main() -> int:
    if CONFIG.exists():
        answer = input("这台电脑已经有配置文件 config.toml。要重新设置密钥和口令吗？(y/N) ").strip().lower()
        if answer not in ("y", "yes"):
            print("保留现有配置。")
            return 0
    if not EXAMPLE.exists():
        print(f"找不到 {EXAMPLE}，代码可能没有下载完整。")
        return 1

    print("\n第 1 步：Gemini API 密钥。")
    print("在 https://aistudio.google.com/apikey 复制密钥，回到这里粘贴（不会显示出来），按回车。")
    key = ask_secret("Gemini API 密钥：")
    if not key.startswith("AIza"):
        print("提示：Gemini 密钥通常以 AIza 开头，请确认没有复制错。如果确认无误可以忽略。")

    print("\n第 2 步：登录口令（打开系统时输入的口令）。")
    password = ask_password()

    text = EXAMPLE.read_text(encoding="utf-8")
    text = set_value(text, "GEMINI_API_KEY", key)
    text = set_value(text, "SECRET_KEY", secrets.token_hex(32))
    text = set_password(text, password)
    CONFIG.write_text(text, encoding="utf-8")
    print("\n配置已写入 config.toml（密钥和口令只保存在这台电脑上）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
