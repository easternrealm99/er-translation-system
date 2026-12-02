"""ER翻译系统：换语言时断句。

本文件是 ER 新增，不属于上游。基于 g0v/OpenTransLive，GNU AGPL v3.0。

语音识别按停顿长短决定一句话何时结束，不管语言。快速换人接话时，中日英会并成
一段。这里在识别结果里找“换了语言”的分句处断开，前半段立刻定稿翻译，后半段
另起一句。断开沿用上游 10 秒切句（ScribeSessionManager._cut_at_new_clause_end）
的做法：定稿前半段，记下它的比对键，识别服务之后发来的同一轮文字会去掉这段。

规则（只有新语言“说成了一句”才断）：
  - 在分句标点（。！？，、；以及 . ? ! , ;）处检查前后分句的语言
    （er_source_lang.confident_source_language）。
  - 前面已能确定是语言 A，后面出现确定的语言 B，且 B 这一段
      · 有一个 B 分句以句号、问号、感叹号结束，或
      · B 的分句合计约 4 个词以上
    才在 B 开始处断开。
  - 判断不了的分句（只有中日共用汉字等）不触发断句，也不打断计数，归入前后。
  - 夹一两个词（“项目的 deadline 是下周”）、后面只跟逗号（“deadline，是下周”）都不断。

开关：环境变量 ER_SPLIT_ON_LANGUAGE（compose.er.yaml 打开），默认关闭，与上游一致。
"""
import os
from datetime import datetime, timedelta

from .er_source_lang import confident_source_language
from .text_script import approx_word_count, clean_transcript

ENABLED = os.environ.get("ER_SPLIT_ON_LANGUAGE", "").strip().lower() in ("1", "true", "yes", "on")

# 新语言合计这么多词（approx_word_count：一个汉字或约两个假名、一个英文词各算 1）就断。
MIN_SWITCH_WORDS = 4
_SENTENCE_END = "。！？!?."


def _clauses(text: str):
    """[(start, end, lang, ends_sentence, words)]，按分句标点切开；最后一段可以没有标点。"""
    from .scribe_manager import _clause_ends

    out = []
    start = 0
    bounds = [at for at, _ in _clause_ends(text)]
    if not bounds or bounds[-1] < len(text):
        bounds.append(len(text))
    for end in bounds:
        piece = text[start:end]
        if piece.strip():
            ends_sentence = piece.rstrip()[-1:] in _SENTENCE_END
            out.append((start, end, confident_source_language(piece), ends_sentence, approx_word_count(piece)))
        start = end
    return out


def _is_sentence(words: float, ends_sentence: bool) -> bool:
    return ends_sentence or words >= MIN_SWITCH_WORDS


def find_switch(text: str) -> int:
    """第一个应断开的位置（新语言开始处的字符下标），没有则 0。

    前后两段都要“成句”才断：后面的新语言成句才算真换语言，否则是夹词；前面的
    语言也要成句，否则是“OK，”“嗯，”这类开场，归入后面那句。"""
    clauses = _clauses(text)
    current = None            # 当前这段的语言
    head_words = 0.0          # 当前语言已说的词数
    head_sentence = False     # 当前语言是否已有以句号结束的分句
    for i, (start, _end, lang, ends_sentence, words) in enumerate(clauses):
        if lang is None:
            continue
        if lang == current:
            head_words += words
            head_sentence = head_sentence or ends_sentence
            continue
        if current is not None and _is_sentence(head_words, head_sentence):
            new_words = 0.0
            new_sentence = False
            for _s, _e, other, other_ends, w in clauses[i:]:
                if other is None:
                    continue
                if other != lang:
                    break
                new_words += w
                new_sentence = new_sentence or other_ends
            if _is_sentence(new_words, new_sentence):
                return start
            continue  # 夹词：不断，仍按原来的语言继续看
        # 还没有语言，或前面只是开场短语：从这里重新算
        current, head_words, head_sentence = lang, words, ends_sentence
    return 0


def _commit_head(mgr, transcript: str, cut_at: int, now: datetime) -> str | None:
    """定稿 transcript[:cut_at]（连同暂存的短句），返回剩下的部分；比对不上时返回 None。
    与上游 _cut_at_new_clause_end 的后半段相同。"""
    from .scribe_manager import _join_text, _match_key, _tidy_transcript, logger

    # 比对键取自整段：整段含假名时不做繁体转换，单看中文前半段却会转换，两者对不上，
    # 之后的识别结果就去不掉已定稿的前半段。
    matched_all = _match_key(transcript)
    matched_part = _match_key(transcript[:cut_at])
    if matched_all is None or matched_part is None:
        return None
    matched_head = (matched_all[0][:len(matched_part[0])],)
    head = clean_transcript(_join_text(mgr.pending_commit_text, transcript[:cut_at]))
    tail = _tidy_transcript(transcript[cut_at:])
    logger.info(f"Language switch cut for {mgr.session_id}: committed={head!r}, open={tail!r}")
    mgr.callback(mgr.session_id, mgr._build_transcription(head, False, now))
    mgr._forced_key = (mgr._forced_key or "") + matched_head[0]
    mgr._clear_cap_wait()
    mgr.pending_commit_text = ""
    mgr._cancel_commit_timeout()
    return tail


def _next_start(mgr, now: datetime) -> datetime:
    # 每段的 start_time 是它的标识，必须比刚定稿的那段晚。
    prev = mgr.seg_start_time
    return now if prev is None or now > prev else prev + timedelta(milliseconds=1)


def cut_partial(mgr, transcript: str, now: datetime) -> bool:
    """临时结果里换了语言：定稿前半段，后半段作为新句子的临时结果继续。"""
    cut_at = find_switch(transcript)
    if not cut_at:
        return False
    tail = _commit_head(mgr, transcript, cut_at, now)
    if tail is None:
        return False
    mgr.seg_start_time = _next_start(mgr, now) if tail else None
    mgr.last_partial_text = tail
    mgr.last_partial_time = now
    if tail:
        mgr.callback(mgr.session_id, mgr._build_transcription(tail, True, now))
    return True


def split_final(mgr, transcript: str, now: datetime) -> str:
    """一轮已结束的识别结果里混了几种语言：前面各段逐段定稿，返回最后一段交给上游照常处理。
    这一轮已经结束，之后不会再发来它的文字，所以不记比对键。"""
    while True:
        cut_at = find_switch(transcript)
        if not cut_at:
            return transcript
        forced_key = mgr._forced_key
        tail = _commit_head(mgr, transcript, cut_at, now)
        mgr._forced_key = forced_key
        if tail is None:
            return transcript
        mgr.seg_start_time = _next_start(mgr, now)
        transcript = tail
