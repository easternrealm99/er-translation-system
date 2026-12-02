/*
 * ER翻译系统：控制台工具栏重排。基于 g0v/OpenTransLive，GNU AGPL v3.0。
 *
 * 现场最常用的操作放前面（麦克风、打开大屏、清空屏幕、翻译语言、关键词），
 * 其余设置收进“更多设置”折叠区。只移动现有元素的位置，元素和 id 都不变，
 * 原版脚本绑定的功能不受影响；找不到某个元素时跳过，不报错。
 * 由 scripts/build_er_locale.py 插在 panel.html 的工具栏之后。
 */
(function () {
  'use strict';
  const toolbar = document.getElementById('header-toolbar');
  if (!toolbar) return;

  const groupOf = id => {
    const el = document.getElementById(id);
    return el ? el.closest('.toolbar-group') : null;
  };

  // 前排，按此顺序
  const front = ['mic-toggle-btn', 'er-stage-link', 'lang-dropdown-btn', 'kw-dropdown-btn']
    .map(groupOf).filter(Boolean);
  // 收进“更多设置”
  const more = ['scribe-lang-select', 'stt-provider-select', 'td-dropdown-btn', 'tone-select',
    'co-dropdown-btn', 'user-secret-key'].map(groupOf).filter(Boolean);

  const wordmark = document.createElement('span');
  wordmark.className = 'er-wordmark px-1';
  wordmark.textContent = 'EASTERN REALM';
  wordmark.setAttribute('aria-hidden', 'true');

  const stageLink = document.getElementById('er-stage-link');
  if (stageLink) stageLink.classList.add('er-primary-link');

  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'er-more-toggle';
  toggle.setAttribute('aria-expanded', 'false');
  toggle.setAttribute('aria-controls', 'er-more');
  toggle.innerHTML = '<iconify-icon icon="ph:sliders-horizontal" width="14" height="14"></iconify-icon><span>更多设置</span>';

  const panel = document.createElement('div');
  panel.id = 'er-more';
  panel.className = 'er-more';
  panel.hidden = true;

  toolbar.prepend(wordmark);
  let anchor = wordmark;
  front.forEach(group => { anchor.after(group); anchor = group; });
  anchor.after(toggle);
  more.forEach(group => panel.appendChild(group));
  if (more.length) toolbar.appendChild(panel);
  else toggle.remove();

  const KEY = 'er-panel-more-open';
  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    try { localStorage.setItem(KEY, open ? '1' : '0'); } catch (e) { /* 无痕模式等 */ }
  }
  toggle.addEventListener('click', () => setOpen(panel.hidden));
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* 忽略 */ }
  setOpen(saved === '1');
})();
