/*
 * ER翻译系统：会场三语大屏。基于 g0v/OpenTransLive，GNU AGPL v3.0。
 *
 * 订阅与观众页 /rt 相同的 SSE 字幕流，事件处理沿用 rt.html 的规则：
 * 临时结果更新当前句；新一句的临时结果到来时，上一句先以临时状态留在屏上，
 * 等它的定稿到达后替换。连接时总是请求 snapshot，重连后以快照为准。
 *
 * 网址参数：
 *   speaker=zh|ja|en   演讲语言（阶段二临时用法，阶段三改为控制台按钮推送）
 *   lines=3            每个译文区行数
 *   size=5.6           译文字号（屏幕高度的百分比）
 *   source=3.4         原文字号（屏幕高度的百分比）
 *   bg=0d0d0f fg=f4f1ea 底色与文字颜色（六位十六进制）
 *   demo=1             不连服务器，播放内置示例字幕，用来看版式
 */
(function () {
  'use strict';

  const LANGS = { zh: 'zh-Hans-CN', ja: 'ja-JP', en: 'en-US' };
  // 演讲语言 → 两块大字译文的语言（顺序即上下顺序）
  const TARGETS = {
    zh: ['ja', 'en'],
    ja: ['zh', 'en'],
    en: ['zh', 'ja'],
  };
  const MAX_ITEMS = 12;           // 每块最多保留的句数，足够填满固定行数
  const TRANSLATION_GAP = '⋯';    // 定稿但译文为空：占位，不拿其他语言冒充
  const STALE_STREAM_MS = 40000;  // 服务器空闲 15 秒发一次心跳

  const params = new URLSearchParams(window.location.search);
  const root = document.documentElement;
  const stageEl = document.getElementById('stage');
  const sourceEl = document.getElementById('stage-source');
  const sourceTextEl = sourceEl.firstElementChild;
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
  const sourceSize = numberParam('source', 1, 20);
  const bg = colorParam('bg');
  const fg = colorParam('fg');
  if (lines !== null) root.style.setProperty('--stage-lines', String(Math.round(lines)));
  if (size !== null) root.style.setProperty('--stage-text-size', size + 'vh');
  if (sourceSize !== null) root.style.setProperty('--stage-source-size', sourceSize + 'vh');
  if (bg) root.style.setProperty('--stage-bg', bg);
  if (fg) root.style.setProperty('--stage-fg', fg);

  let speaker = LANGS[params.get('speaker')] ? params.get('speaker') : 'zh';

  // ---------------------------------------------------------------- 状态 --
  let segments = [];       // 已定稿（含暂留的临时句），按 start_time 升序
  let partial = null;      // 正在说的这一句
  let languageMaps = {};   // 显示字典 { 语言: { 原: 替换 } }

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
    return (seg && ((seg.result && seg.result.corrected) || seg.text)) || '';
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
  function itemsFor(code) {
    const items = [];
    for (const seg of segments.slice(-MAX_ITEMS)) {
      const translated = seg.result && seg.result.translated;
      if (!translated || !(code in translated)) continue;
      const raw = translated[code];
      items.push({
        text: withJoiner(raw ? applyLangDict(code, raw) : TRANSLATION_GAP),
        partial: Boolean(seg.provisional),
      });
    }
    const live = partial && partial.result && partial.result.translated;
    if (live && live[code]) items.push({ text: withJoiner(applyLangDict(code, live[code])), partial: true });
    return items;
  }

  function renderBlock(block, code) {
    const items = itemsFor(code);
    const key = code + '\u0001' + items.map(i => (i.partial ? '~' : '') + i.text).join('\u0001');
    if (block._key === key) return;
    block._key = key;
    const flow = block.firstElementChild;
    flow.classList.remove('is-scrolling');
    flow.style.transform = '';
    const before = flow.offsetHeight;
    flow.replaceChildren(...items.map(item => {
      const span = document.createElement('span');
      span.textContent = item.text;
      if (item.partial) span.className = 'is-partial';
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

  function renderSource() {
    const last = segments.length ? segments[segments.length - 1] : null;
    const text = sourceOf(partial) || sourceOf(last);
    if (sourceTextEl.textContent !== text) sourceTextEl.textContent = text;
    sourceEl.classList.toggle('is-overflowing', sourceTextEl.offsetWidth > sourceEl.clientWidth);
  }

  function applyLayout() {
    sourceEl.lang = LANGS[speaker];
    TARGETS[speaker].forEach((lang, i) => {
      blocks[i].lang = LANGS[lang];
      blocks[i].dataset.language = LANGS[lang];
      blocks[i]._key = null;
    });
  }

  let frame = 0;
  function render() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      renderSource();
      TARGETS[speaker].forEach((lang, i) => renderBlock(blocks[i], LANGS[lang]));
    });
  }

  // ---------------------------------------------------------------- 事件 --
  function onTranscription(data) {
    if (data.partial) {
      // 下一句的临时结果已到，上一句的定稿还在翻译：先把上一句留在屏上
      if (partial && partial.start_time !== data.start_time) upsert(partial, true);
      partial = data;
    } else {
      upsert(data, false);
      if (!partial || partial.start_time <= data.start_time) partial = null;
    }
    render();
  }

  const handlers = {
    transcription_update: onTranscription,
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
  const DEMO = [
    { zh: '大家好。', ja: '皆さん、こんにちは。', en: 'Hello, everyone.' },
    { zh: '道可道，非常道；名可名，非常名。', ja: '道の道とすべきは、常の道にあらず。名の名とすべきは、常の名にあらず。', en: 'The Way that can be spoken of is not the constant Way; the name that can be named is not the constant name.' },
    { zh: '今天我们从阴阳五行谈起，看看古人如何理解时间与变化。', ja: '今日は陰陽五行から始めて、古代の人々が時間と変化をどう理解していたかを見ていきます。', en: 'Today we begin with Yin-Yang and the Five Elements, and look at how the ancients understood time and change.' },
    { zh: '好。', ja: 'はい。', en: 'Right.' },
    { zh: '木生火，火生土，土生金，金生水，水生木，这是相生的循环。', ja: '木は火を生じ、火は土を生じ、土は金を生じ、金は水を生じ、水は木を生じる。これが相生の循環です。', en: 'Wood feeds Fire, Fire creates Earth, Earth bears Metal, Metal carries Water, and Water nourishes Wood: this is the generating cycle.' },
    { zh: '展览将持续到下个月底，欢迎大家再来。', ja: '展覧会は来月末まで続きますので、ぜひまたお越しください。', en: 'The exhibition runs until the end of next month, so please come again.' },
  ];

  function startDemo() {
    let n = 0;
    let t = 1000;
    function sentence() {
      const s = DEMO[n % DEMO.length];
      const start = t++;
      const src = s[speaker];
      const steps = Math.max(2, Math.ceil(src.length / 6));
      let k = 0;
      const tick = setInterval(() => {
        k += 1;
        const frac = k / steps;
        const cut = str => str.slice(0, Math.ceil(str.length * frac));
        const translated = {};
        Object.keys(LANGS).forEach(l => { if (l !== speaker) translated[LANGS[l]] = cut(s[l]); });
        if (k < steps) {
          onTranscription({ partial: true, start_time: start, text: cut(src), result: { corrected: cut(src), translated } });
          return;
        }
        clearInterval(tick);
        const full = {};
        Object.keys(LANGS).forEach(l => { if (l !== speaker) full[LANGS[l]] = s[l]; });
        onTranscription({ partial: false, start_time: start, text: src, result: { corrected: src, translated: full } });
        n += 1;
        setTimeout(sentence, 900);
      }, 450);
    }
    sentence();
  }

  // ---------------------------------------------------------------- 启动 --
  applyLayout();
  keepAwake();
  if (params.get('demo') === '1') startDemo();
  else connect();

  // 供阶段三接入控制台切换；当前也可在浏览器控制台手动调用
  window.ERStage = {
    setSpeaker(next) {
      if (!LANGS[next] || next === speaker) return;
      speaker = next;
      applyLayout();
      render();
    },
  };
})();
