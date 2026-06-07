/**
 * V5: TVEA Gallery – Dual-mode: Entity-Aligned + Document Browser
 *
 * Mode A  "aligned"   – TVEA entity↔visual evidence (deduped by image_id)
 * Mode B  "documents" – Browse ALL 19k+ images from 168+ PDF documents
 *
 * Sidebar controls switch between modes; grid & detail panel shared.
 */
import { api, $, html, el, confClass, confLabelBi, typeZh, typeColor,
         fmtNum, toast, t } from '../utils.js';

/* ── State ─────────────────────────────────────────────────── */
let initialized = false;
let currentMode  = 'aligned';      // 'aligned' | 'documents'
let allPageCards  = [];              // aligned-mode data
let allDocs       = [];              // document list from /api/docs
let activeDocId   = null;            // currently-selected document
let docPageOffset = 0;               // pagination cursor
const DOC_PAGE_LIMIT = 40;

/* ── Init ──────────────────────────────────────────────────── */
export async function init() {
  if (initialized) return;
  initialized = true;

  const graph = window.Store?.graph;
  if (!graph) return;

  /* Wire mode toggle */
  for (const btn of document.querySelectorAll('#gallery-mode-btns .mode-btn')) {
    btn.addEventListener('click', () => switchMode(btn.dataset.mode));
  }

  /* Aligned-mode filters */
  $('#gallery-entity-select').addEventListener('change', onAlignedFilter);
  $('#gallery-conf-slider').addEventListener('input', function () {
    $('#gallery-conf-value').textContent = parseFloat(this.value).toFixed(2);
    if (currentMode === 'aligned') onAlignedFilter();
  });

  /* Document-mode filters */
  $('#gallery-folder-select').addEventListener('change', onFolderFilter);

  /* Load aligned data first (fast, ≈30 images) */
  await populateEntities();
  await loadAlignedData();

  /* Pre-fetch document list in background */
  loadDocList().catch(e => console.warn('[Gallery] docList prefetch failed:', e));
}

/* ── Mode switching ────────────────────────────────────────── */
function switchMode(mode) {
  if (mode === currentMode) return;
  currentMode = mode;

  /* Toggle active button */
  for (const btn of document.querySelectorAll('#gallery-mode-btns .mode-btn')) {
    btn.classList.toggle('active', btn.dataset.mode === mode);
  }

  /* Toggle filter panels */
  $('#gallery-aligned-filters').style.display = mode === 'aligned' ? '' : 'none';
  $('#gallery-doc-filters').style.display     = mode === 'documents' ? '' : 'none';

  const grid   = $('#gallery-grid');
  const detail = $('#gallery-detail');
  const stats  = $('#gallery-stats');

  grid.innerHTML   = '';
  detail.innerHTML = '<div class="placeholder-text">点击图片查看详细信息<br><small>Click an image for details</small></div>';
  stats.innerHTML  = '';

  if (mode === 'aligned') {
    renderAligned();
  } else {
    renderDocList();
  }
}

/* ═══════════════════════════════════════════════════════════════
   MODE A: ENTITY-ALIGNED  (existing TVEA data, ~30 images)
   ═══════════════════════════════════════════════════════════════ */

async function populateEntities() {
  try {
    const graph = window.Store.graph;
    const sel = $('#gallery-entity-select');
    const nodes = graph.nodes
      .filter(n => n.type !== 'TimePeriod' && n.type !== 'Person')
      .sort((a, b) => (b.degree || 0) - (a.degree || 0));
    for (const n of nodes.slice(0, 100)) {
      sel.appendChild(el('option', { value: n.id }, `${n.label} (${typeZh(n.type)})`));
    }
  } catch (e) { console.error('[Gallery] populateEntities error:', e); }
}

async function loadAlignedData() {
  const grid  = $('#gallery-grid');
  const stats = $('#gallery-stats');
  grid.innerHTML = '<p class="placeholder-text">加载视觉证据… Loading visual evidence…</p>';

  try {
    const graph = window.Store.graph;
    const candidates = graph.nodes
      .filter(n => n.type !== 'Person' && n.type !== 'TimePeriod')
      .slice(0, 60);

    const results = await Promise.allSettled(
      candidates.map(ent =>
        api(`/api/visual/${ent.id}`).then(data => ({ ent, data })).catch(() => null)
      )
    );

    const pageMap = new Map();
    for (const result of results) {
      if (result.status !== 'fulfilled' || !result.value) continue;
      const { ent, data } = result.value;
      if (!data.items || !data.items.length) continue;
      for (const v of data.items) {
        const imgId = v.image_id;
        if (!imgId) continue;
        if (!pageMap.has(imgId)) {
          pageMap.set(imgId, {
            image_id: imgId, vsnippet_id: v.vsnippet_id,
            page_id: v.page_id, doc_id: v.doc_id,
            source_filename: v.source_filename,
            bbox: v.bbox, quality: v.quality,
            has_thumbnail: v.has_thumbnail,
            entities: [], max_conf: 0,
          });
        }
        const page = pageMap.get(imgId);
        if (!page.entities.find(e => e.id === ent.id)) {
          page.entities.push({
            id: ent.id, label: ent.label || data.label,
            type: ent.type, confidence: v.confidence || 0,
          });
        }
        page.max_conf = Math.max(page.max_conf, v.confidence || 0);
      }
    }

    allPageCards = [...pageMap.values()].sort((a, b) => b.max_conf - a.max_conf);
    renderAligned();

    stats.innerHTML = `🔗 共 ${allPageCards.length} 张对齐页面 / ${new Set(allPageCards.map(p => p.doc_id)).size} 份文档 / ${new Set(allPageCards.flatMap(p => p.entities.map(e => e.id))).size} 个实体`;
  } catch (e) {
    grid.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    console.error('[Gallery] loadAlignedData error:', e);
  }
}

function onAlignedFilter() {
  renderAligned($('#gallery-entity-select').value || null);
}

function renderAligned(filterEntityId = null) {
  const grid = $('#gallery-grid');
  const minConf = parseFloat($('#gallery-conf-slider').value);

  let cards = allPageCards;
  if (filterEntityId) cards = cards.filter(p => p.entities.some(e => e.id === filterEntityId));
  if (minConf > 0) cards = cards.filter(p => p.max_conf >= minConf);

  grid.innerHTML = '';
  if (!cards.length) {
    grid.innerHTML = '<p class="placeholder-text">当前筛选条件下无视觉证据<br><small>No visual evidence for current filters</small></p>';
    return;
  }
  for (const page of cards) grid.appendChild(createAlignedCard(page));

  if (filterEntityId) {
    const ent = window.Store.getNode(filterEntityId);
    $('#gallery-stats').innerHTML = `筛选: ${ent ? ent.label : filterEntityId} → ${cards.length} 张页面`;
  }
}

function createAlignedCard(page) {
  const card = el('div', { className: 'gallery-card', onClick: () => showAlignedDetail(page) });
  const confColor = page.max_conf >= 0.8 ? 'var(--conf-high)' :
                    page.max_conf >= 0.5 ? 'var(--conf-medium)' :
                    page.max_conf >= 0.2 ? 'var(--conf-low)' : 'var(--conf-disputed)';
  const tags = page.entities.slice(0, 4).map(e =>
    `<span style="display:inline-block;padding:1px 6px;font-size:.6rem;border-radius:3px;background:${typeColor(e.type)}22;color:${typeColor(e.type)};border:1px solid ${typeColor(e.type)}44;margin:1px">${e.label}</span>`
  ).join('');
  const more = page.entities.length > 4 ? `<span style="font-size:.6rem;color:var(--text-muted)">+${page.entities.length - 4}</span>` : '';

  card.innerHTML = `
    <div class="card-visual" style="position:relative;overflow:hidden;border-radius:4px;background:#f0ede8;min-height:160px">
      <img src="/api/thumbnail/${page.image_id}?max_w=300" alt="page" loading="lazy"
           style="width:100%;height:160px;object-fit:cover;border-radius:4px;transition:opacity .3s"
           onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
      <div style="display:none;align-items:center;justify-content:center;height:160px;flex-direction:column;gap:4px">
        <span style="font-size:2rem;opacity:.3">📄</span><span style="font-size:.65rem;color:var(--text-muted)">加载失败</span>
      </div>
      <div style="position:absolute;bottom:4px;left:6px;font-size:.58rem;color:#fff;background:rgba(0,0,0,.55);padding:1px 6px;border-radius:3px">${page.page_id || page.image_id}</div>
      <div style="position:absolute;top:6px;right:6px;width:10px;height:10px;border-radius:50%;background:${confColor};border:1.5px solid rgba(255,255,255,.8)" title="Max conf: ${page.max_conf.toFixed(3)}"></div>
    </div>
    <div class="card-body" style="padding:6px 4px 4px">
      <div style="margin-bottom:3px;line-height:1.4">${tags}${more}</div>
      <div class="card-meta" style="font-size:.66rem;color:var(--text-muted);word-break:break-all">📄 ${page.source_filename || page.doc_id || '?'}</div>
    </div>`;
  if (page.max_conf < 0.5) card.classList.add('uge-glow');
  return card;
}

async function showAlignedDetail(page) {
  const detail = $('#gallery-detail');
  detail.innerHTML = '';

  detail.innerHTML = `
    <h3 style="font-family:var(--font-serif);margin-bottom:6px;font-size:.95rem">PDF 页面详情 Page Detail</h3>
    <div style="font-size:.78rem;color:var(--text-secondary);margin-bottom:8px">
      <strong>📄 来源 Source:</strong><br>
      <span style="color:var(--accent-indigo);word-break:break-all">${page.source_filename || '?'}</span>
    </div>
    ${page.image_id ? `<div style="border-radius:6px;overflow:hidden;border:1px solid var(--border);margin-bottom:12px">
      <img src="/api/thumbnail/${page.image_id}?max_w=600" alt="page" style="width:100%;display:block"
           onerror="this.replaceWith(Object.assign(document.createElement('div'),{style:'padding:40px;text-align:center;color:var(--text-muted)',textContent:'图片加载失败'}))">
    </div>` : ''}
    <div style="font-size:.78rem;line-height:1.8;margin-bottom:12px">
      <div><strong>图片 Image:</strong> ${page.image_id}</div>
      <div><strong>页面 Page:</strong> ${page.page_id || '?'}</div>
      <div><strong>文档 Doc:</strong> ${page.doc_id || '?'}</div>
      ${page.quality != null ? `<div><strong>质量 Quality:</strong> ${page.quality.toFixed(3)}</div>` : ''}
      ${page.bbox ? `<div><strong>尺寸 Size:</strong> ${page.bbox.w}×${page.bbox.h}</div>` : ''}
    </div>`;

  if (page.entities.length) {
    const entDiv = el('div', { style: { marginTop: '10px' } });
    entDiv.innerHTML = `<h4 style="font-size:.82rem;margin-bottom:8px">对齐实体 Aligned Entities (${page.entities.length})</h4>`;
    for (const e of page.entities) {
      const row = el('div', {
        style: { display:'flex', alignItems:'center', gap:'8px', padding:'5px 8px', marginBottom:'3px',
                 border:'1px solid var(--border-soft)', borderRadius:'4px', cursor:'pointer', fontSize:'.8rem' },
        onClick: () => { document.querySelector('[data-view="knowledge-graph"]').click(); setTimeout(() => window.Store.selectNode(e.id), 300); },
      });
      row.innerHTML = `
        <span style="width:10px;height:10px;border-radius:50%;background:${typeColor(e.type)};flex-shrink:0"></span>
        <span style="font-weight:600">${e.label}</span>
        <span style="font-size:.7rem;color:var(--text-muted)">${typeZh(e.type)}</span>
        <span style="margin-left:auto;font-size:.7rem" class="conf-badge ${confClass(e.confidence >= 0.8 ? 'High' : e.confidence >= 0.5 ? 'Medium' : 'Low')}">${e.confidence.toFixed(3)}</span>`;
      entDiv.appendChild(row);
    }
    detail.appendChild(entDiv);
  }

  detail.appendChild(el('button', {
    className: 'btn-sm', style: { marginTop: '12px', width: '100%' },
    onClick: () => { if (page.entities.length) { document.querySelector('[data-view="knowledge-graph"]').click(); setTimeout(() => window.Store.selectNode(page.entities[0].id), 300); } },
  }, '在知识图谱中查看 → View in KG →'));
}

/* ═══════════════════════════════════════════════════════════════
   MODE B: DOCUMENT BROWSER  (all 19k+ images from 168+ PDFs)
   ═══════════════════════════════════════════════════════════════ */

async function loadDocList() {
  try {
    const resp = await api('/api/docs');
    allDocs = (resp.items || []).sort((a, b) => (b.num_pages || 0) - (a.num_pages || 0));
    console.log(`[Gallery] loaded ${allDocs.length} documents`);
  } catch (e) {
    console.error('[Gallery] loadDocList error:', e);
    allDocs = [];
  }
}

function onFolderFilter() {
  renderDocList();
}

function renderDocList() {
  const folder = $('#gallery-folder-select').value;
  const list   = $('#gallery-doc-list');
  const grid   = $('#gallery-grid');
  const stats  = $('#gallery-stats');

  let docs = allDocs;
  if (folder) docs = docs.filter(d => (d.source_group || '').includes(folder) || (d.source_path || '').includes(folder));

  list.innerHTML = '';
  const totalImgs = docs.reduce((s, d) => s + (d.num_pages || 0), 0);
  stats.innerHTML = `📄 ${docs.length} 份文档 / 约 ${fmtNum(totalImgs)} 页`;

  if (!docs.length) {
    list.innerHTML = '<div style="padding:8px;font-size:.75rem;color:var(--text-muted)">无文档 No documents</div>';
    grid.innerHTML = '<p class="placeholder-text">选择来源文件夹查看文档<br><small>Select a source folder</small></p>';
    return;
  }

  /* Show placeholder prompt in grid */
  if (!activeDocId || !docs.find(d => d.doc_id === activeDocId)) {
    grid.innerHTML = '<p class="placeholder-text">← 从左侧选择文档查看页面<br><small>Select a document from the sidebar to browse pages</small></p>';
  }

  for (const doc of docs) {
    const item = el('div', {
      className: `doc-list-item${doc.doc_id === activeDocId ? ' active' : ''}`,
      onClick: () => selectDocument(doc.doc_id),
    });
    const fname = doc.source_filename || doc.title_zh || doc.doc_id;
    const shortName = fname.length > 28 ? fname.slice(0, 26) + '…' : fname;
    item.innerHTML = `
      <div style="font-size:.75rem;font-weight:600;line-height:1.3" title="${fname}">${shortName}</div>
      <div style="font-size:.65rem;color:var(--text-muted)">${doc.num_pages || '?'} 页 · ${doc.source_group || ''}</div>`;
    list.appendChild(item);
  }
}

async function selectDocument(docId) {
  if (activeDocId === docId) return;
  activeDocId   = docId;
  docPageOffset = 0;

  /* Highlight active doc in sidebar */
  for (const item of document.querySelectorAll('#gallery-doc-list .doc-list-item')) {
    item.classList.toggle('active', item.querySelector('div')?.title ===
      allDocs.find(d => d.doc_id === docId)?.source_filename);
  }
  /* Simpler: re-render list */
  renderDocList();

  await loadDocPages(docId, 0);
}

async function loadDocPages(docId, offset) {
  const grid  = $('#gallery-grid');
  const stats = $('#gallery-stats');

  if (offset === 0) {
    grid.innerHTML = '<p class="placeholder-text">加载页面… Loading pages…</p>';
  }

  try {
    const resp = await api(`/api/doc/${docId}/pages?offset=${offset}&limit=${DOC_PAGE_LIMIT}`);

    if (offset === 0) grid.innerHTML = '';

    const doc = allDocs.find(d => d.doc_id === docId);
    stats.innerHTML = `📄 ${doc?.source_filename || docId} — ${resp.total_pages} 张图片 (显示 ${offset + 1}–${Math.min(offset + resp.pages.length, resp.total_pages)})`;

    for (const pg of resp.pages) {
      grid.appendChild(createDocPageCard(pg, resp.source_filename || docId));
    }

    /* "Load more" button if there are more pages */
    const loaded = offset + resp.pages.length;
    if (loaded < resp.total_pages) {
      const more = el('div', {
        className: 'gallery-card load-more-card',
        style: { display: 'flex', alignItems: 'center', justifyContent: 'center',
                 minHeight: '160px', cursor: 'pointer', fontSize: '.85rem',
                 color: 'var(--accent-indigo)', fontWeight: '600' },
        onClick: async () => {
          more.remove();
          docPageOffset = loaded;
          await loadDocPages(docId, loaded);
        },
      });
      more.innerHTML = `加载更多 Load More<br><small style="font-weight:400;color:var(--text-muted)">${resp.total_pages - loaded} 张剩余</small>`;
      grid.appendChild(more);
    }
  } catch (e) {
    console.error('[Gallery] loadDocPages error:', e);
    if (offset === 0) grid.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    toast('文档页面加载失败', 'error');
  }
}

function createDocPageCard(pg, docFilename) {
  const card = el('div', {
    className: 'gallery-card',
    onClick: () => showDocPageDetail(pg, docFilename),
  });

  card.innerHTML = `
    <div class="card-visual" style="position:relative;overflow:hidden;border-radius:4px;background:#f0ede8;min-height:160px">
      <img src="/api/thumbnail/${pg.image_id}?max_w=300" alt="page ${pg.page_no}" loading="lazy"
           style="width:100%;height:160px;object-fit:cover;border-radius:4px;transition:opacity .3s"
           onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
      <div style="display:none;align-items:center;justify-content:center;height:160px;flex-direction:column;gap:4px">
        <span style="font-size:2rem;opacity:.3">📄</span><span style="font-size:.65rem;color:var(--text-muted)">加载失败</span>
      </div>
      <div style="position:absolute;bottom:4px;left:6px;font-size:.65rem;color:#fff;background:rgba(0,0,0,.6);padding:1px 8px;border-radius:3px;font-weight:600">
        第 ${pg.page_no} 页
      </div>
      ${pg.width && pg.height ? `<div style="position:absolute;top:4px;right:6px;font-size:.55rem;color:#fff;background:rgba(0,0,0,.45);padding:1px 5px;border-radius:3px">${pg.width}×${pg.height}</div>` : ''}
    </div>
    <div class="card-body" style="padding:4px 4px 3px">
      <div class="card-meta" style="font-size:.64rem;color:var(--text-muted);word-break:break-all;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">
        📄 p.${pg.page_no} · ${pg.image_id.slice(0, 16)}…
      </div>
    </div>`;
  return card;
}

function showDocPageDetail(pg, docFilename) {
  const detail = $('#gallery-detail');
  detail.innerHTML = `
    <h3 style="font-family:var(--font-serif);margin-bottom:6px;font-size:.95rem">📄 文档页面 Document Page</h3>
    <div style="font-size:.78rem;color:var(--text-secondary);margin-bottom:8px">
      <strong>来源 Source:</strong><br>
      <span style="color:var(--accent-indigo);word-break:break-all">${docFilename}</span>
    </div>
    <div style="border-radius:6px;overflow:hidden;border:1px solid var(--border);margin-bottom:12px">
      <img src="/api/thumbnail/${pg.image_id}?max_w=600" alt="page ${pg.page_no}" style="width:100%;display:block"
           onerror="this.outerHTML='<div style=\\'padding:40px;text-align:center;color:var(--text-muted)\\'>图片加载失败</div>'">
    </div>
    <div style="font-size:.78rem;line-height:1.8;margin-bottom:12px">
      <div><strong>页码 Page:</strong> ${pg.page_no}</div>
      <div><strong>图片 Image ID:</strong><br><span style="font-size:.7rem;word-break:break-all;color:var(--text-muted)">${pg.image_id}</span></div>
      <div><strong>页面 Page ID:</strong><br><span style="font-size:.7rem;word-break:break-all;color:var(--text-muted)">${pg.page_id}</span></div>
      ${pg.width && pg.height ? `<div><strong>尺寸 Size:</strong> ${pg.width} × ${pg.height}</div>` : ''}
    </div>
  `;
}

export default { init };
