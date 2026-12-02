#!/usr/bin/env python3
"""Build ER's Chinese template overrides without editing upstream templates.

Only checked-in UI source is translated. Captions, user input, JSON payloads,
language codes, URLs, and original copyright notices are never translated.
"""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

# Slate blues hard-coded in upstream panel.html, mapped to Eastern Realm warm ink
# (dark → light). Tailwind's gray/blue palette is remapped in sites/er/er_theme.css.
ER_PANEL_COLORS = {
    '#111925': '#12110e', '#111a27': '#12110e', '#182230': '#1b1a17', '#1d2938': '#201e1a',
    '#202b3a': '#23211c', '#273548': '#2c2922', '#293749': '#34302a', '#2a3646': '#36322a',
    '#3b4a5d': '#4a4538', '#52647a': '#6a6254', '#7f8ea3': '#8c8375', '#8d9aae': '#a49d8e',
    '#9eacbf': '#b3ab9a', '#aebed2': '#c2b9a6', '#b5c0ce': '#c9c0ad', '#bdc9d7': '#d0c8b6',
    '#c6d1df': '#d6cfbf', '#d7e1ed': '#e2dccd', '#edf3fa': '#f3efe6', '#1f2937': '#23211c',
    '#4b5563': '#4a4538', '#6b7280': '#8c8375',
    # Header logo tile.
    '#326fbd': '#8a713f', '#dceaff': '#f6f1e6',
}

# Audience page rt.html: --rt-* tokens of the light and dark themes, plus the slate
# and cool grays written into its rules, mapped to paper/ink and dark gold.
ER_RT_COLORS = {
    # light theme
    '#f5f7fa': '#f8f6f1', '#edf1f6': '#efebe2', '#d9e0e9': '#e2dccb', '#c3ceda': '#cfc7b3',
    '#18212d': '#262420', '#627084': '#6a6254', '#2c65ad': '#8a713f', '#e2edf9': '#f0e9db',
    # dark theme
    '#0d141e': '#141310', '#141e2a': '#1b1a17', '#1a2634': '#23211c', '#293748': '#36322a',
    '#3a4b60': '#4a4538', '#edf3fa': '#f1ece1', '#93a1b4': '#a49d8e', '#78a9ed': '#c4a76f',
    '#203b5d': '#3a3122',
    # slate / blue / cool gray used in rules
    '#0f172a': '#1b1a17', '#1e293b': '#2c2922', '#334155': '#4a4538', '#475569': '#6a6254',
    '#94a3b8': '#a49d8e', '#e2e8f0': '#e2dccb', '#f4f8fd': '#faf8f3', '#dbeafe': '#f0e9db',
    '#93c5fd': '#d4bd86', '#60a5fa': '#c4a76f', '#3b82f6': '#9c8354', '#1d4ed8': '#735d33',
    '#1e3a5f': '#3a3122', '#326fbd': '#8a713f', '#111827': '#1b1a17', '#374151': '#4a4538',
    '#6b7280': '#8c8375', '#d1d5db': '#cfc7b3', '#e5e7eb': '#e2dccb', '#f3f4f6': '#efebe2',
    '#f9fafb': '#f8f6f1',
}
CATALOG = ROOT / 'app/locales/er-zh-CN.json'
OUT = ROOT / 'app/sites/er'


def localize(source, catalog):
    protected = []
    def protect(match):
        protected.append(match.group(0))
        return f'\x00{len(protected)-1}\x00'
    # Keep licensing, developer comments, and literal external links intact.
    source = re.sub(r'\{#.*?#\}|<!--.*?-->|/\*.*?\*/|const techTerms = \[.*?\];|https?://[^\s\"\'<>]+', protect, source, flags=re.S)
    # A single substitution pass avoids translating our translated text again.
    keys = sorted(catalog, key=len, reverse=True)
    alternatives = ['(?<![A-Za-z0-9_/-])'+r'\s+'.join(map(re.escape,k.split()))+'(?![A-Za-z0-9_-])' for k in keys]
    lookup = {' '.join(k.split()):v for k,v in catalog.items()}
    pattern = re.compile('|'.join(alternatives))
    source = pattern.sub(lambda m:lookup[' '.join(m.group(0).split())],source)
    return re.sub(r'\x00(\d+)\x00',lambda m:protected[int(m.group(1))],source)


def main():
    catalog=json.loads(CATALOG.read_text())
    for path in (ROOT/'app/templates').rglob('*.html'):
        rel=path.relative_to(ROOT/'app/templates')
        # ER has a small, purpose-built home page, maintained separately.
        if str(rel)=='index.html':continue
        source=localize(path.read_text(),catalog)
        # Context-sensitive labels: never change API values or user-entered text.
        source=source.replace('>active</span>', '>有效</span>')
        source=source.replace('>default</option>', '>默认</option>')
        source=source.replace("/^(正在保存|Error)/", "/^(正在保存|出错)/")
        replacements = {
            "total + ' keyword' + (total === 1 ? '' : 's') + ' (' + locked + ' pinned)'": "`${total} 个关键词（已钉选 ${locked} 个）`",
            "total + ' keyword' + (total === 1 ? '' : 's')": "`${total} 个关键词`",
            "terms + ' term' + (terms === 1 ? '' : 's')": "`${terms} 条术语`",
            "rules + ' rule' + (rules === 1 ? '' : 's')": "`${rules} 条规则`",
            "total + (total === 1 ? ' email' : ' emails')": "`${total} 位协作者`",
            "segmentCount + (segmentCount === 1 ? ' segment' : ' segments')": "`${segmentCount} 条字幕`",
            "selectedLanguages.join(', ')": "selectedLanguages.map(c => langLabel(c)).join('、')",
            "btn.textContent = value || 'all'": "btn.textContent = value ? langLabel(value) : '全部'",
            '识别原文 (source)': '识别原文',
        }
        for old,new in replacements.items():source=source.replace(old,new)
        for old,new in {'font-size':'字号','theme':'主题','light':'浅色','dark':'深色','high-contrast':'高对比','show':'显示语言','all':'全部','embed':'嵌入模式','off':'关闭','present':'演示字幕条','position':'位置','bottom':'底部','top':'顶部','corrected':'校正原文','transcript':'识别原文'}.items():
            source=re.sub(r'(?<=>)'+re.escape(old)+r'(?=<)',new,source)
        if str(rel)=='user_report.html':
            for old,new in {"'enabled'":"'已开启'","'disabled'":"'已关闭'","'default'":"'默认'","'unlimited'":"'不限'","'none'":"'无'","'never'":"'暂无'"}.items():
                source=source.replace(old,new)
        source=re.sub(r'\b(data|err|payload)\.detail\b',r'erMessage(\1.detail)',source)
        if str(rel)=='base.html':
            source=source.replace('<html lang="en">','<html lang="zh-CN">')
            source=source.replace('"Noto Sans", sans-serif','"Noto Sans SC", "Noto Sans", sans-serif')
            source=source.replace('</head>', '<style>#mic-label, #tab-label { white-space: nowrap; font-size: 11px; }</style>\n<script src="/static/er/messages.js"></script>\n</head>')
            # ER brand palette for operator pages (sites/er/er_theme.css); rt/yt override
            # the block to keep the audience pages as they are.
            anchor = '{% include "assets/style.css" %}'
            assert source.count(anchor) == 1, 'base.html: style include not found'
            source = source.replace(anchor, anchor + '\n    {% block er_theme %}{% include "er_theme.css" %}{% endblock %}')
            source = source.replace('<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
                '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
                '  <link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;500&display=swap" rel="stylesheet">', 1)
        if str(rel) == 'rt.html':
            # Audience page: brand palette for the light and dark themes. The
            # high-contrast theme (black, white, yellow) is left alone for legibility.
            for cold, warm in ER_RT_COLORS.items():
                source = re.sub(re.escape(cold) + r'(?![0-9a-fA-F])', warm, source, flags=re.I)
        if str(rel) == 'yt.html':
            anchor = '{% extends "base.html" %}'
            assert source.count(anchor) == 1, f'{rel}: extends not found'
            source = source.replace(anchor, anchor + '\n{% block er_theme %}{% endblock %}')
        if str(rel)=='panel.html':
            source=source.replace('/static/js/realtime.js','/static/er/realtime.js')
            # ER: one click opens this session's venue stage screen (/stage/{sid}).
            stage_link = ('<a id="er-stage-link" href="/stage/{{ sid }}" target="_blank" rel="noopener"\n'
                          '            class="panel-add-btn inline-flex min-w-24 items-center justify-center gap-1.5"\n'
                          '            title="在新窗口打开会场大屏，拖到外接屏后双击全屏">\n'
                          '            <iconify-icon icon="ph:monitor-play" width="14" height="14"></iconify-icon>\n'
                          '            <span>打开大屏</span>\n'
                          '          </a>\n          ')
            anchor = '<button id="viewer-clear-btn"'
            assert source.count(anchor) == 1, 'panel.html: viewer-clear-btn anchor not found'
            source = source.replace(anchor, stage_link + anchor)
            # ER: front-row the on-site actions, fold the rest into “更多设置”.
            anchor = '<div class="md:hidden flex items-stretch">'
            assert source.count(anchor) == 1, 'panel.html: toolbar end not found'
            source = source.replace(anchor, '<script src="/static/er/panel-layout.js?v={{ timestamp }}"></script>\n    ' + anchor)
            # Cool slate colours written into the template → the brand's warm ink.
            for cold, warm in ER_PANEL_COLORS.items():
                source = re.sub(re.escape(cold), warm, source, flags=re.I)
            source=source.replace("if (!code) return ''\n    return CJK_SOURCE_LANG", "if (!code) return ''\n    if (/^(zh|zho|cmn)-(?:hans(?:-|$)|(?:cn|sg)$)/i.test(code)) return 'zh-Hans'\n    return CJK_SOURCE_LANG")
        dest=OUT/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(source)
    script=ROOT/'app/static/er/realtime.js'
    script.parent.mkdir(parents=True,exist_ok=True)
    script.write_text(localize((ROOT/'app/static/js/realtime.js').read_text(),catalog))
    print('Generated ER Chinese template overrides and realtime UI script.')


if __name__=='__main__':main()
