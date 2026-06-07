/**
 * utils.js – Shared utilities (bilingual edition)
 */

// ── API helpers ──
export async function api(path, opts = {}) {
  const resp = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...opts.headers },
    ...opts,
  });
  if (!resp.ok) throw new Error(`API ${resp.status}: ${resp.statusText}`);
  return resp.json();
}

// ── Bilingual helper ──
/**
 * Return "中文 English" bilingual string.
 * @param {string} zh - Chinese text
 * @param {string} en - English text
 */
export function t(zh, en) {
  return `${zh} ${en}`;
}

// ── Confidence helpers ──
export function confClass(label) {
  if (!label) return 'conf-medium';
  const l = label.toLowerCase();
  if (l.includes('high') || l === '高') return 'conf-high';
  if (l.includes('medium') || l === '中') return 'conf-medium';
  if (l.includes('low') || l === '低') return 'conf-low';
  return 'conf-disputed';
}

export function confLabel(val) {
  if (val >= 0.8) return 'High';
  if (val >= 0.5) return 'Medium';
  if (val >= 0.2) return 'Low';
  return 'Disputed';
}

export function confLabelBi(val) {
  if (val >= 0.8) return '高 High';
  if (val >= 0.5) return '中 Medium';
  if (val >= 0.2) return '低 Low';
  return '存疑 Disputed';
}

// Keep backward compat
export function confLabelZh(val) { return confLabelBi(val); }

// ── Entity type colour ──
const TYPE_COLORS = {
  Person:     '#6A7FC1',
  TimePeriod: '#8B7355',
  WorkType:   '#B8860B',
  Market:     '#2A7B6F',
  Place:      '#C97D60',
  Technique:  '#9B59B6',
  Motif:      '#E67E22',
  Policy:     '#A0452A',
};
export function typeColor(type) {
  return TYPE_COLORS[type] || '#999';
}
export function typeColorMap() { return { ...TYPE_COLORS }; }

// ── Predicate → Bilingual ──
const PRED_BI = {
  exports_to:      '出口到 Exports To',
  uses_technique:  '使用技法 Uses Technique',
  produces:        '制作 Produces',
  features_motif:  '含有纹样 Features Motif',
  drives_change:   '驱动变革 Drives Change',
};
export function predZh(pred) { return PRED_BI[pred] || pred; }
export function predBi(pred) { return PRED_BI[pred] || pred; }

// ── Entity type → Bilingual ──
const TYPE_BI = {
  Person:     '人物 Person',
  TimePeriod: '时期 TimePeriod',
  WorkType:   '工种 WorkType',
  Market:     '市场 Market',
  Place:      '地点 Place',
  Technique:  '技法 Technique',
  Motif:      '纹样 Motif',
  Policy:     '政策 Policy',
};
export function typeZh(type) { return TYPE_BI[type] || type; }
export function typeBi(type) { return TYPE_BI[type] || type; }

// ── DOM helpers ──
export function $(sel) { return document.querySelector(sel); }
export function $$(sel) { return document.querySelectorAll(sel); }

export function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'className') e.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v);
    else if (k.startsWith('on') && typeof v === 'function') {
      e.addEventListener(k.slice(2).toLowerCase(), v);
    }
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of children) {
    if (typeof c === 'string') e.appendChild(document.createTextNode(c));
    else if (c) e.appendChild(c);
  }
  return e;
}

export function html(parent, htmlStr) {
  parent.innerHTML = htmlStr;
}

// ── Toast ──
export function toast(msg, type = 'info', duration = 3000) {
  const container = document.getElementById('toast-container');
  if (!container) { console.warn('[toast]', msg); return; }
  const t = el('div', { className: `toast ${type}` }, msg);
  container.appendChild(t);
  setTimeout(() => t.remove(), duration);
}

// ── Truncate ──
export function truncate(str, len = 80) {
  if (!str) return '';
  return str.length > len ? str.slice(0, len) + '…' : str;
}

// ── EFQP score bar HTML ──
export function efqpBarHtml(score) {
  const pct = Math.round(Math.max(0, Math.min(1, score)) * 100);
  return `<span class="efqp-bar" title="EFQP Score: ${score.toFixed(3)}">
    <span class="bar-track"><span class="bar-fill" style="width:${pct}%"></span></span>
    ${score.toFixed(2)}
  </span>`;
}

// ── BBox overlay HTML ──
export function bboxOverlayHtml(bbox, label = '') {
  if (!bbox) return '';
  const maxW = 600, maxH = 450;
  const left = (bbox.x / maxW * 100).toFixed(1);
  const top  = (bbox.y / maxH * 100).toFixed(1);
  const w    = Math.min(bbox.w / maxW * 100, 100 - bbox.x / maxW * 100).toFixed(1);
  const h    = Math.min(bbox.h / maxH * 100, 100 - bbox.y / maxH * 100).toFixed(1);
  return `<div class="bbox-rect" style="left:${left}%;top:${top}%;width:${w}%;height:${h}%"
    title="${label}"></div>`;
}

// ── Debounce ──
export function debounce(fn, ms = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

// ── Format numbers ──
export function fmtNum(n) {
  if (n == null) return '0';
  return n.toLocaleString('en-US');
}
