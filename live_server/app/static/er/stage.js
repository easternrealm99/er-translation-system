/*
 * ER翻译系统：会场多语大屏。基于 g0v/OpenTransLive，GNU AGPL v3.0。
 *
 * 每种语言固定一块，按中、日、英的顺序排列。显示哪几种语言，跟随控制台给这一场
 * 勾选的翻译语言：只勾中日就是双语两块，三种都勾就是三语三块。
 * 每块按顺序显示讨论中的每一句：这句话本来就是这种语言的，显示校正后的原文；
 * 否则显示译文。每句的语言由 stage-lang.js 自动判断，操作员不用切换。
 *
 * 订阅与观众页 /rt 相同的 SSE 字幕流，事件处理沿用 rt.html 的规则：
 * 临时结果更新当前句；新一句的临时结果到来时，上一句先以临时状态留在屏上，
 * 等它的定稿到达后替换。连接时总是请求快照，重连后以快照为准。
 *
 * 网址参数（都可不加）：
 *   langs=zh,ja        固定显示这几种语言，不跟随控制台
 *   lines=3            每块行数（双语、三语都按这个）
 *   size=5.2           字号（屏幕高度的百分比）
 *   bg=141310 fg=f1ece1 底色与文字颜色（六位十六进制）
 *   brand=0            不显示左上角的 EASTERN REALM 字标
 *   demo=1             不连服务器，播放内置的中日英讨论示例，用来看版式
 */
(function () {
  'use strict';

  const { detectLanguage, ORDER } = window.ERStageLang;
  const DEFAULT_CODES = { zh: 'zh-Hans-CN', ja: 'ja-JP', en: 'en-US' };
  const MAX_ITEMS = 14;           // 每块最多保留的句数，足够填满固定行数
  const TRANSLATION_GAP = '⋯';    // 定稿但译文为空：占位，不拿其他语言冒充
  const STALE_STREAM_MS = 40000;  // 服务器空闲 15 秒发一次心跳
  const LABELS = { zh: '中文', ja: '日本語', en: 'EN' };

  const params = new URLSearchParams(window.location.search);
  const root = document.documentElement;
  const stageEl = document.getElementById('stage');
  const blocks = Array.from(document.querySelectorAll('.stage-block'));
  const statusEl = document.getElementById('stage-status');
  const sessionId = stageEl.dataset.session;
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  // ---------------------------------------------------------------- 参数 --
  function numberParam(name, min, max) {
    const v = Number(params.get(name));
    return params.has(name) && Number.isFinite(v) && v >= min && v <= max ? v : null;
  }
  function colorParam(name) {
    const v = (params.get(name) || '').replace(/^#/, '');
    return /^[0-9a-fA-F]{6}$/.test(v) ? '#' + v : null;
  }
  const lines = numberParam('lines', 1, 10);
  const size = numberParam('size', 1, 30);
  const bg = colorParam('bg');
  const fg = colorParam('fg');
  if (lines !== null) {
    root.style.setProperty('--stage-lines-2', String(Math.round(lines)));
    root.style.setProperty('--stage-lines-3', String(Math.round(lines)));
  }
  if (size !== null) root.style.setProperty('--stage-text-size', size + 'vh');
  if (params.get('brand') === '0') document.getElementById('stage-brand').hidden = true;
  if (bg) root.style.setProperty('--stage-bg', bg);
  if (fg) root.style.setProperty('--stage-fg', fg);

  const fixedLangs = (params.get('langs') || '').split(',').map(s => s.trim()).filter(l => DEFAULT_CODES[l]);

  // ---------------------------------------------------------------- 状态 --
  let segments = [];       // 已定稿（含暂留的临时句），按 start_time 升序
  let partial = null;      // 正在说的这一句
  let languageMaps = {};   // 显示字典 { 语言: { 原: 替换 } }
  let codes = null;        // 当前显示的语言 { zh: 'zh-Hans-CN', ... }

  function familyOf(code) {
    const c = String(code).toLowerCase();
    if (c === 'zh' || c.startsWith('zh-hans') || c === 'zh-cn') return 'zh';
    if (c === 'ja' || c.startsWith('ja-')) return 'ja';
    if (c === 'en' || c.startsWith('en-')) return 'en';
    return null;
  }

  // 显示哪几种语言：网址固定的优先，否则看最近一句字幕实际翻成了哪几种
  function resolveCodes() {
    if (fixedLangs.length) {
      const out = {};
      ORDER.filter(l => fixedLangs.includes(l)).forEach(l => { out[l] = DEFAULT_CODES[l]; });
      return out;
    }
    const recent = [partial].concat(segments.slice(-3).reverse()).find(s => s && s.result && s.result.translated);
    if (!recent) return codes || Object.assign({}, DEFAULT_CODES);
    const out = {};
    Object.keys(recent.result.translated).forEach(code => {
      const fam = familyOf(code);
      if (fam && !out[fam]) out[fam] = code;
    });
    return Object.keys(out).length ? out : (codes || Object.assign({}, DEFAULT_CODES));
  }

  function applyLangDict(lang, text) {
    const map = languageMaps[lang];
    if (!text || !map) return text;
    const SENTINEL = '\u0000';
    let out = text;
    const keys = Object.keys(map).filter(Boolean).sort((a, b) => b.length - a.length);
    for (const src of keys) {
      const dst = map[src];
      if (dst && dst.indexOf(src) !== -1) {
        out = out.split(dst).join(SENTINEL).split(src).join(dst).split(SENTINEL).join(dst);
      } else {
        out = out.split(src).join(dst);
      }
    }
    return out;
  }

  const CJK_END_RE = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}　-〿！-｠]$/u;
  function withJoiner(text) {
    return CJK_END_RE.test(text) ? text : text + ' ';
  }

  function sourceOf(seg) {
    const src = (seg && ((seg.result && seg.result.corrected) || seg.text)) || '';
    // 说话中：先到的原文（source_partial）可能比稍后到的译文所对应的原文更长，取长的，不倒退
    return seg && seg.liveText && seg.liveText.length > src.length ? seg.liveText : src;
  }

  const langCache = new Map();
  function languageOf(seg) {
    const src = sourceOf(seg);
    const key = seg.start_time + '\u0001' + src + '\u0001' + Object.keys(codes).join(',');
    if (langCache.has(key)) return langCache.get(key);
    const lang = detectLanguage(src, seg.result && seg.result.translated, codes);
    if (langCache.size > 500) langCache.clear();
    langCache.set(key, lang);
    return lang;
  }

  // 某一句在某种语言区块里显示什么：
  //  - 说话中：本语言说的显示边说边出的原文，其他语言显示临时译文；
  //  - 定稿后：一律显示这种语言的结果。原文本来就是这种语言时，后端给的就是原文
  //    （er_source_lang）；一段里混了几种语言（快速换人、连说短句）时，各块也只
  //    出现本语言，不会把中文、英文原文塞进日文块。
  function textFor(seg, lang, isLive) {
    const code = codes[lang];
    const translated = (seg.result && seg.result.translated) || {};
    const raw = code in translated ? translated[code] : null;
    if (languageOf(seg) === lang && (isLive || !raw)) return applyLangDict(code, sourceOf(seg));
    if (raw === null) return null;
    if (raw) return applyLangDict(code, raw);
    return isLive ? null : TRANSLATION_GAP;
  }

  function indexOf(startTime) {
    return segments.findIndex(s => s.start_time === startTime);
  }

  function upsert(seg, provisional) {
    const i = indexOf(seg.start_time);
    if (i === -1) {
      const copy = provisional ? Object.assign({}, seg, { provisional: true }) : seg;
      if (provisional) delete copy.partial;
      segments.push(copy);
      segments.sort((a, b) => a.start_time - b.start_time);
      if (segments.length > 60) segments = segments.slice(-60);
    } else if (!provisional) {
      segments[i] = seg;
    }
  }

  // ---------------------------------------------------------------- 渲染 --
  function itemsFor(lang) {
    const items = [];
    for (const seg of segments.slice(-MAX_ITEMS)) {
      const text = textFor(seg, lang, false);
      if (text) items.push({ text: withJoiner(text), partial: Boolean(seg.provisional) });
    }
    if (partial) {
      const text = textFor(partial, lang, true);
      if (text) items.push({ text: withJoiner(text), partial: true });
    }
    // 最新定稿的一句最亮，之前的变暗，正在说的（含等待定稿的）略淡
    let latest = -1;
    items.forEach((item, i) => { if (!item.partial) latest = i; });
    items.forEach((item, i) => { item.old = !item.partial && i < latest; });
    return items;
  }

  function renderBlock(block, lang) {
    const items = itemsFor(lang);
    const key = lang + '\u0001' + items.map(i => (i.partial ? '~' : i.old ? '-' : '') + i.text).join('\u0001');
    if (block._key === key) return;
    block._key = key;
    const flow = block.querySelector('.stage-flow');
    flow.classList.remove('is-scrolling');
    flow.style.transform = '';
    const before = flow.offsetHeight;
    flow.replaceChildren(...items.map(item => {
      const span = document.createElement('span');
      span.textContent = item.text;
      if (item.partial) span.className = 'is-partial';
      else if (item.old) span.className = 'is-old';
      return span;
    }));
    const delta = flow.offsetHeight - before;
    // 新增一行时旧行平滑上移，而不是瞬间跳动
    if (delta > 0 && before > 0 && !reduceMotion.matches) {
      flow.style.transform = 'translateY(' + delta + 'px)';
      void flow.offsetHeight;
      flow.classList.add('is-scrolling');
      flow.style.transform = '';
    }
  }

  function applyLayout() {
    const langs = ORDER.filter(l => codes[l]);
    stageEl.dataset.count = String(Math.max(langs.length, 1));
    blocks.forEach((block, i) => {
      const lang = langs[i];
      block.hidden = !lang;
      block.lang = lang ? codes[lang] : '';
      block.dataset.language = lang || '';
      block.querySelector('.stage-label').textContent = lang ? LABELS[lang] : '';
      block._key = null;
    });
  }

  let frame = 0;
  function render() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      const next = resolveCodes();
      if (!codes || JSON.stringify(next) !== JSON.stringify(codes)) {
        codes = next;
        applyLayout();
      }
      ORDER.filter(l => codes[l]).forEach((lang, i) => renderBlock(blocks[i], lang));
    });
  }

  // ---------------------------------------------------------------- 事件 --
  function onTranscription(data) {
    if (data.partial) {
      // 下一句的临时结果已到，上一句的定稿还在翻译：先把上一句留在屏上
      if (partial && partial.start_time !== data.start_time) upsert(partial, true);
      if (partial && partial.start_time === data.start_time && !data.flow_only) {
        const live = partial.flow_only ? partial.text : partial.liveText;
        if (live) data = Object.assign({}, data, { liveText: live });
      }
      partial = data;
    } else {
      upsert(data, false);
      if (!partial || partial.start_time <= data.start_time) partial = null;
    }
    render();
  }

  // 只有原文的临时结果（后端 ER_SOURCE_FIRST）：说话人的原文立刻上屏，译文随后到
  function onSourcePartial(data) {
    if (!data || typeof data.start_time !== 'number') return;
    if (segments.some(s => !s.provisional && s.start_time >= data.start_time)) return;
    onTranscription(Object.assign({}, data, { partial: true, flow_only: true }));
  }

  const handlers = {
    transcription_update: onTranscription,
    source_partial: onSourcePartial,
    viewer_clear() { segments = []; partial = null; render(); },
    segment_snapshot(data) {
      if (!Array.isArray(data && data.segments)) return;
      segments = data.segments.slice();
      partial = data.partial && typeof data.partial === 'object' ? data.partial : null;
      render();
    },
    segment_updated(data) {
      const i = data && data.segment ? indexOf(data.segment.start_time) : -1;
      if (i === -1) return;
      segments[i] = data.segment;
      render();
    },
    segment_deleted(data) {
      const i = indexOf(data && data.start_time);
      if (i === -1) return;
      segments.splice(i, 1);
      render();
    },
    display_dictionary_update(data) {
      languageMaps = (data && data.language_maps) || {};
      blocks.forEach(b => { b._key = null; });
      render();
    },
    heartbeat() {},
  };

  // ---------------------------------------------------------------- 连接 --
  let stream = null;
  let reconnectTimer = null;
  let staleTimer = null;
  let attempts = 0;

  function setOffline(offline) {
    statusEl.classList.toggle('is-offline', offline);
  }

  function touch() {
    clearTimeout(staleTimer);
    staleTimer = setTimeout(scheduleReconnect, STALE_STREAM_MS);
  }

  function scheduleReconnect() {
    if (reconnectTimer) return;
    if (stream) { stream.close(); stream = null; }
    clearTimeout(staleTimer);
    setOffline(true);
    attempts += 1;
    reconnectTimer = setTimeout(() => { reconnectTimer = null; connect(); }, Math.min(1000 * attempts, 10000));
  }

  function connect() {
    const url = new URL('/api/session/' + encodeURIComponent(sessionId) + '/stream', window.location.origin);
    // 每次连接都要快照和显示字典：大屏可能开了很久、中途断过，以服务器当前状态为准
    url.searchParams.set('snapshot', '1');
    url.searchParams.set('dict', '1');
    url.searchParams.set('source', '1');
    stream = new EventSource(url.toString());
    touch();
    stream.onopen = () => { attempts = 0; setOffline(false); touch(); };
    stream.onerror = scheduleReconnect;
    Object.keys(handlers).forEach(name => {
      stream.addEventListener(name, event => {
        touch();
        let data = {};
        try { data = JSON.parse(event.data || '{}'); } catch (e) { return; }
        handlers[name](data);
      });
    });
  }

  // ------------------------------------------------------- 全屏与防休眠 --
  // 页面上没有按钮：双击或按 F 键进入/退出全屏
  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(() => {});
  }
  document.addEventListener('dblclick', toggleFullscreen);
  document.addEventListener('keydown', e => { if (e.key === 'f' || e.key === 'F') toggleFullscreen(); });

  let wakeLock = null;
  async function keepAwake() {
    try {
      if ('wakeLock' in navigator && document.visibilityState === 'visible' && !wakeLock) {
        wakeLock = await navigator.wakeLock.request('screen');
        wakeLock.addEventListener('release', () => { wakeLock = null; });
      }
    } catch (e) { /* 不支持或被拒绝时不影响字幕 */ }
  }
  document.addEventListener('visibilitychange', keepAwake);

  window.addEventListener('resize', () => { blocks.forEach(b => { b._key = null; }); render(); });

  // ---------------------------------------------------------------- 示例 --
  // 中日英轮流发言的讨论；每句带全部三种“译文”，原文那种语言的译文近乎原样，与真实数据一致
  const DEMO = [
    { by: 'zh', zh: '大家好，今天我们从阴阳五行谈起。', ja: '皆さん、こんにちは。今日は陰陽五行から始めましょう。', en: 'Hello everyone, today we start with Yin-Yang and the Five Elements.' },
    { by: 'ja', zh: '我想请教一下，五行和季节是怎样对应的？', ja: '五行と季節はどのように対応しているのか、伺いたいです。', en: 'I would like to ask how the Five Elements correspond to the seasons.' },
    { by: 'zh', zh: '木对应春天，火对应夏天，金对应秋天，水对应冬天，土在每个季节之间。', ja: '木は春、火は夏、金は秋、水は冬に対応し、土は各季節の間にあります。', en: 'Wood is spring, Fire is summer, Metal is autumn, Water is winter, and Earth sits between the seasons.' },
    { by: 'en', zh: '这和日本的“土用”是同一个概念吗？', ja: 'それは日本の「土用」と同じ考え方ですか？', en: 'Is that the same idea as doyō in Japan?' },
    { by: 'ja', zh: '是的，正是如此。', ja: 'はい、まさにそうです。', en: 'Yes, exactly.' },
    { by: 'ja', zh: '阴阳五行。', ja: '陰陽五行。', en: 'Yin-Yang and the Five Elements.' },
    { by: 'zh', zh: '好，那我们来看下一件展品。', ja: 'では、次の展示品を見てみましょう。', en: 'Good, let us look at the next exhibit.' },
  ];

  function startDemo() {
    let n = 0;
    let t = 1000;
    const langs = fixedLangs.length ? fixedLangs : ['zh', 'ja', 'en'];
    function sentence() {
      const s = DEMO[n % DEMO.length];
      const start = t++;
      const src = s[s.by];
      const steps = Math.max(2, Math.ceil(src.length / 8));
      let k = 0;
      const build = frac => {
        const cut = str => str.slice(0, Math.ceil(str.length * frac));
        const translated = {};
        langs.forEach(l => { translated[DEFAULT_CODES[l]] = cut(s[l]); });
        return { text: cut(src), result: { corrected: cut(src), translated } };
      };
      const tick = setInterval(() => {
        k += 1;
        if (k < steps) {
          onTranscription(Object.assign({ partial: true, start_time: start }, build(k / steps)));
          return;
        }
        clearInterval(tick);
        onTranscription(Object.assign({ partial: false, start_time: start }, build(1)));
        n += 1;
        setTimeout(sentence, 900);
      }, 450);
    }
    sentence();
  }

  // ---------------------------------------------------------------- 启动 --
  codes = resolveCodes();
  applyLayout();
  keepAwake();
  if (params.get('demo') === '1') startDemo();
  else connect();
})();
