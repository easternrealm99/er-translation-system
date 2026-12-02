"""ER翻译系统：判断一句原文是不是已经是目标语言，是就不送翻译模型。

本文件是 ER 新增，不属于上游。基于 g0v/OpenTransLive，GNU AGPL v3.0。

上游把每句都翻成场次勾选的全部语言，中文句也会再“翻”一次中文。这里只在
有把握时判断原文语言，命中目标语言就直接用校正后的原文（之后仍走简繁转换和
显示词典），省一次模型调用和等待；没把握时返回 None，照旧全部翻译。

判断规则（宁可多翻，不可错抄）：
  - 日文：含假名，且没有中文专用字。
  - 中文：没有假名，含至少一个中文专用字（简体字形与日文新字体不同的字，如
    们、说、这、东、发；日文写法不同的繁体字，如說、國；或中文口语字，如你、呢、
    吧），拉丁字母不多于汉字。
    只有日中共用汉字的句子（如“陰陽五行”“東京国立博物館”）判断不了，照旧翻译。
  - 英文：只有不带重音的拉丁字母，没有汉字、假名或其他文字。
"""
import re
import unicodedata
from functools import lru_cache

from opencc import OpenCC

from .text_script import _DUAL_SCRIPT_ST_CHARS

_KANA_RE = re.compile(r"[぀-ヿｦ-ﾝ]")
_HAN_RE = re.compile("[\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff]")
_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")

# 中文口语和语气字：没有简繁之分，但日文不用。
_ZH_FUNCTION_CHARS = frozenset("你她很呢吧啊嗯哦呀咱您怎哪啥俩吗么們")
# 规则会判成中文专用、但日文也用的字。
_NOT_ZH_ONLY = frozenset("机")

_s2t = OpenCC("s2t")
_jp2t = OpenCC("jp2t")
_t2jp = OpenCC("t2jp")

_FAMILIES = {"zh": "zh", "cmn": "zh", "zho": "zh", "ja": "ja", "jpn": "ja", "en": "en", "eng": "en"}


def language_family(code: str | None) -> str | None:
    """'zh-Hans-CN' → 'zh'，'ja-JP' → 'ja'，'en-US' → 'en'；其他语言返回 None。"""
    return _FAMILIES.get((code or "").lower().split("-")[0])


@lru_cache(maxsize=8192)
def is_zh_only_char(c: str) -> bool:
    """中文专用字：
    简体字形有繁体对应、且不是日文新字体的字，如们、说（国、会、学日文也用，不算）；
    或日文写法不同的繁体字，如說→説、國→国（日文旧字体人名偶尔会误判，后果只是多翻一次）。
    """
    if c in _ZH_FUNCTION_CHARS:
        return True
    if c in _NOT_ZH_ONLY or c in _DUAL_SCRIPT_ST_CHARS:
        return False
    if _s2t.convert(c) != c:
        return _jp2t.convert(c) == c
    return _t2jp.convert(c) != c


def confident_source_language(text: str | None) -> str | None:
    """有把握时返回 'zh'、'ja' 或 'en'，否则 None。"""
    s = text or ""
    kana = len(_KANA_RE.findall(s))
    han_chars = _HAN_RE.findall(s)
    latin = len(_ASCII_LETTER_RE.findall(s))
    # 韩文、西里尔字母、带重音的拉丁字母等：本系统不处理，交给翻译模型。
    for ch in s:
        if (unicodedata.category(ch).startswith("L") and not _KANA_RE.match(ch)
                and not _HAN_RE.match(ch) and not _ASCII_LETTER_RE.match(ch)):
            return None
    zh_marked = any(is_zh_only_char(c) for c in han_chars)
    if kana:
        return None if zh_marked else "ja"
    if han_chars:
        return "zh" if zh_marked and latin <= len(han_chars) else None
    return "en" if latin else None


def is_same_language(text: str | None, target_language: str | None) -> bool:
    """原文已经是目标语言（有把握时）就返回 True。"""
    family = language_family(target_language)
    return family is not None and family == confident_source_language(text)
