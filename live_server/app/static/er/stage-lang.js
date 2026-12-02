/*
 * ER翻译系统：判断一句话是中文、日文还是英文。基于 g0v/OpenTransLive，GNU AGPL v3.0。
 *
 * 字幕数据里没有“这句是什么语言”的字段，而每句都会翻成全部目标语言（含原文那种）。
 * 判断顺序：
 *   1. 含假名 → 日文（日文完整句子几乎都带假名）
 *   2. 拉丁字母远多于汉字假名 → 英文
 *   3. 其余（多为纯汉字）→ 看哪种语言的“译文”和原文最像：原文那种语言的
 *      译文几乎原样保留，另一种会变字形或改写。如日文“陰陽五行”的中文译文是“阴阳五行”。
 *      分不出时默认中文。
 * 浏览器里挂在 window.ERStageLang；node 下用 module.exports，供测试。
 */
(function (global) {
  'use strict';

  const ORDER = ['zh', 'ja', 'en'];

  function count(re, s) {
    const m = s.match(re);
    return m ? m.length : 0;
  }

  function normalize(s) {
    return (s || '').toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, '');
  }

  // 字符二元组的 Dice 系数，0 到 1
  function similarity(a, b) {
    a = normalize(a);
    b = normalize(b);
    if (!a || !b) return 0;
    if (a === b) return 1;
    const grams = s => {
      const chars = Array.from(s);
      if (chars.length < 2) return chars;
      const out = [];
      for (let i = 0; i < chars.length - 1; i++) out.push(chars[i] + chars[i + 1]);
      return out;
    };
    const ga = grams(a);
    const gb = grams(b);
    const bag = new Map();
    ga.forEach(g => bag.set(g, (bag.get(g) || 0) + 1));
    let hit = 0;
    gb.forEach(g => {
      const n = bag.get(g) || 0;
      if (n > 0) { hit += 1; bag.set(g, n - 1); }
    });
    return (2 * hit) / (ga.length + gb.length);
  }

  /**
   * @param {string} text        这句话的原文（校正后）
   * @param {object} translated  { 语言代码: 译文 }
   * @param {object} codes       已启用的语言 { zh: 'zh-Hans-CN', ja: 'ja-JP', en: 'en-US' } 的子集
   * @returns {'zh'|'ja'|'en'|null}
   */
  function detectLanguage(text, translated, codes) {
    const s = text || '';
    const enabled = ORDER.filter(l => codes && codes[l]);
    const kana = count(/[\p{Script=Hiragana}\p{Script=Katakana}]/gu, s);
    const han = count(/\p{Script=Han}/gu, s);
    const latin = count(/[A-Za-z]/g, s);
    if (!kana && !han && !latin) return null;
    // 本场没启用的语言也照样认出来：这样各块都显示译文，而不是把外语原文塞进某一块
    if (kana) return 'ja';
    if (latin >= 3 * han) return 'en';

    // 纯汉字：中日之间比较“译文”与原文的相似度，分不出时默认中文
    const zhScore = enabled.includes('zh') ? similarity(s, translated && translated[codes.zh]) : 0;
    const jaScore = enabled.includes('ja') ? similarity(s, translated && translated[codes.ja]) : 0;
    return jaScore > zhScore ? 'ja' : 'zh';
  }

  const api = { detectLanguage, similarity, ORDER };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else global.ERStageLang = api;
})(typeof window !== 'undefined' ? window : globalThis);
