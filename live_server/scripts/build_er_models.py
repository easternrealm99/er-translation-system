#!/usr/bin/env python3
"""Build app/secret/models.toml from the upstream example plus ER overrides.

The backend reads models.toml wholesale (no merge), so ER keeps its changes in
er/models.override.toml and generates the full file here. Re-run after pulling
upstream changes to models.example.toml or editing the override.

Usage (from live_server/):  python3 scripts/build_er_models.py [--check]
"""
import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "app" / "secret" / "models.example.toml"
OVERRIDE = ROOT / "er" / "models.override.toml"
OUTPUT = ROOT / "app" / "secret" / "models.toml"


def merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = value
    return out


def _key(k: str) -> str:
    return k if k.replace("_", "").replace("-", "").isalnum() and k.isascii() else '"' + _escape(k) + '"'


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")


def _value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        if "\n" in v:
            body = v.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
            # A leading newline right after the opening quotes is trimmed by
            # TOML, so add one to keep a value that itself starts with "\n".
            return '"""\n' + body + '"""'
        return '"' + _escape(v) + '"'
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    raise TypeError(f"unsupported TOML value: {type(v).__name__}")


def dump(data: dict, prefix: tuple = ()) -> str:
    lines, tables = [], []
    for k, v in data.items():
        if isinstance(v, dict):
            tables.append((k, v))
        else:
            lines.append(f"{_key(k)} = {_value(v)}")
    out = []
    if lines:
        if prefix:
            out.append("[" + ".".join(_key(p) for p in prefix) + "]")
        out.extend(lines)
        out.append("")
    for k, v in tables:
        out.append(dump(v, prefix + (k,)))
    return "\n".join(out)


def build() -> tuple[dict, str]:
    with EXAMPLE.open("rb") as f:
        base = tomllib.load(f)
    with OVERRIDE.open("rb") as f:
        extra = tomllib.load(f)
    merged = merge(base, extra)
    text = (
        "# 由 scripts/build_er_models.py 生成，请勿手改。\n"
        "# 来源：app/secret/models.example.toml + er/models.override.toml\n\n"
        + dump(merged)
    )
    if tomllib.loads(text) != merged:
        raise SystemExit("生成结果与合并数据不一致，已停止写入")
    return merged, text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="只检查 models.toml 是否为最新")
    args = parser.parse_args()
    merged, text = build()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT.relative_to(ROOT)} 需要重新生成", file=sys.stderr)
            return 1
        print("models.toml 已是最新")
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    commit = merged["providers"]["gemini"].get("commit", {})
    print(f"已写入 {OUTPUT.relative_to(ROOT)}；Gemini 定稿模型：{commit.get('model', '(沿用 correct/translate)')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
