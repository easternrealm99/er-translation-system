#!/usr/bin/env python3
"""ER翻译系统：设置登录口令，写进 app/secret/config.toml 的 [er_login] PASSWORD。

输入时不显示、不打印口令。已有口令时直接替换。新装的电脑也用这个脚本设置。
用法（在 live_server/ 下）：python3 scripts/er_set_password.py
"""
import getpass
import json
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "app" / "secret" / "config.toml"


def set_password(text: str, password: str) -> str:
    # A JSON string is a valid TOML basic string (same quotes and escapes).
    line = f"PASSWORD = {json.dumps(password, ensure_ascii=False)}"
    section = re.search(r"(?m)^\[er_login\][ \t]*$", text)
    if not section:
        return text.rstrip("\n") + f"\n\n[er_login]\n{line}\n"
    nxt = re.search(r"(?m)^\[", text[section.end():])
    end = section.end() + (nxt.start() if nxt else len(text) - section.end())
    body = text[section.end():end]
    if re.search(r"(?m)^PASSWORD\s*=", body):
        body = re.sub(r"(?m)^PASSWORD\s*=.*$", lambda _: line, body, count=1)
    else:
        body = "\n" + line + body
    return text[:section.end()] + body + text[end:]


def main() -> int:
    if not CONFIG.exists():
        print(f"找不到 {CONFIG}，请先按 live_server/README.md 建好 config.toml。")
        return 1
    while True:
        pw = getpass.getpass("请输入口令（输入时不显示）：")
        if not pw.strip():
            print("口令不能为空。")
            continue
        if pw != getpass.getpass("再输入一次确认："):
            print("两次不一样，请重新输入。")
            continue
        break
    CONFIG.write_text(set_password(CONFIG.read_text(encoding="utf-8"), pw), encoding="utf-8")
    print("口令已写入 config.toml。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
