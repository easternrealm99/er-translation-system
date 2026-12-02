"""ER翻译系统：说得慢、中途停顿时，不把半句话单独定稿。

本文件是 ER 新增，不属于上游。基于 g0v/OpenTransLive，GNU AGPL v3.0。

语音识别按停顿结束一轮。上游规则：一轮结束时只要有 6 个词以上就立刻单独定稿，
不管话有没有说完，于是“我把 microphone 打开以后呢｜然后他就开始说话。”被切成两句。

识别服务（实测 Gemini）认为一句话说完时会加句号、问号或感叹号，没说完的片段不加。
所以：一轮结束、但没有以句末标点结尾的，像上游的短句一样先留着（暂存为待定稿文字），
等下一段同语言的话接上来。说话中照常显示原文和临时译文。上游的这些规则照旧会让它
定稿：换了文字/语言、超过 COMMIT_TIMEOUT_SECS 没有人接着说、这一句已累计超过
MAX_SEGMENT_SECS。操作员按“定稿”按钮时也立刻定稿。

开关：环境变量 ER_HOLD_UNFINISHED（compose.er.yaml 打开），默认关闭，与上游一致。
"""
import os

HOLD_UNFINISHED = os.environ.get("ER_HOLD_UNFINISHED", "").strip().lower() in ("1", "true", "yes", "on")


def hold_unfinished(sentence_end: bool) -> bool:
    """一轮识别结束但没有句末标点：先不定稿，等后面的话接上。"""
    return HOLD_UNFINISHED and not sentence_end
