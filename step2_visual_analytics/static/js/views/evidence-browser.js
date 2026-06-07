/**
 * V1: Multi-modal Evidence Browser (Hero View) – bilingual, search fixed
 */
import { api, $, html, el, confClass, confLabelBi,
         typeColor, typeZh, predZh, truncate, efqpBarHtml,
         bboxOverlayHtml, debounce, fmtNum, toast, t } from '../utils.js';

let initialized = false;

export async function init() {
  if (initialized) return;
  initialized = true;

  // ★ FIX: Wire up event listeners FIRST (before any data-dependent code)
  $('#eb-search-btn').addEventListener('click', doSearch);
  $('#eb-search').addEventListener('keydown', e => { if (e.key === 'Enter') doSearch(); });
  $('#eb-filter-predicate').addEventListener('change', applyFilters);
  $('#eb-filter-entity-type').addEventListener('change', applyFilters);
  $('#eb-conf-slider').addEventListener('input', function () {
    $('#eb-conf-value').textContent = parseFloat(this.value).toFixed(2);
    applyFilters();
  });

  const store = window.Store;
  const graph = store.graph;

  // Listen for cross-view events (even if graph isn't ready yet)
  store.on('node-selected', onNodeSelected);
  store.on('edge-selected', onEdgeSelected);

  if (!graph) {
    console.warn('[EB] No graph data yet');
    return;
  }

  // Populate filter dropdowns
  try {
    populateFilters(graph);
  } catch (e) { console.error('[EB] populateFilters error:', e); }

  // Build entity list
  try {
    renderEntityList(graph.nodes);
  } catch (e) { console.error('[EB] renderEntityList error:', e); }
}

function populateFilters(graph) {
  if (!graph.filters) return;
  const predSel = $('#eb-filter-predicate');
  for (const p of (graph.filters.predicates || [])) {
    predSel.appendChild(el('option', { value: p }, `${predZh(p)}`));
  }
  const typeSel = $('#eb-filter-entity-type');
  for (const tp of (graph.filters.entity_types || [])) {
    typeSel.appendChild(el('option', { value: tp }, `${typeZh(tp)}`));
  }
}

function renderEntityList(nodes) {
  const list = $('#eb-entity-list');
  list.innerHTML = '';
  const sorted = [...nodes].sort((a, b) => (b.degree || 0) - (a.degree || 0));
  const store = window.Store;

  for (const n of sorted.slice(0, 200)) {
    const item = el('div', {
      className: 'entity-item',
      onClick: () => store.selectNode(n.id),
    },
      el('span', { className: `type-badge type-${n.type}` }, typeZh(n.type)),
      el('span', { className: 'entity-label' }, n.label),
      el('span', { className: 'entity-degree' }, `${n.degree || 0}`),
    );
    list.appendChild(item);
  }
  $('#eb-results-info').textContent = `显示 Showing ${Math.min(sorted.length, 200)} / ${sorted.length} 实体 entities`;
}

async function onNodeSelected(nodeId) {
  if (!nodeId) return;
  document.querySelectorAll('#eb-entity-list .entity-item').forEach(el => {
    el.classList.remove('selected');
  });
  try {
    const data = await api(`/api/node/${nodeId}`);
    renderNodeEvidence(data);
    renderVisualEvidence(data.visual_evidence, data.label);
  } catch (e) {
    console.error('[EB] onNodeSelected error:', e);
    toast('加载节点详情失败 Failed to load node detail', 'error');
  }
}

function renderNodeEvidence(data) {
  const panel = $('#eb-evidence-panel');
  const welcome = $('#eb-welcome');
  welcome.style.display = 'none';
  panel.style.display = 'block';

  html($('#eb-evidence-header'), `
    <h3>${data.label}</h3>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px;">
      <span class="type-badge type-${data.type}">${typeZh(data.type)}</span>
      <span class="conf-badge ${confClass(data.confidence_label)}">
        置信度 Confidence: ${(data.confidence || 0).toFixed(2)} (${confLabelBi(data.confidence || 0)})
      </span>
      <span style="font-size:0.78rem;color:var(--text-muted)">
        关联 Connected: ${data.connected_edges?.length || 0} 条关系 relations
      </span>
    </div>
  `);

  const list = $('#eb-evidence-list');
  list.innerHTML = '';
  const store = window.Store;

  if (!data.connected_edges || data.connected_edges.length === 0) {
    list.innerHTML = '<p class="placeholder-text">该实体暂无关联关系<br><small>No connected relations for this entity</small></p>';
    return;
  }

  for (const edge of data.connected_edges) {
    const item = el('div', {
      className: 'evidence-item',
      onClick: () => {
        store.selectEdge(edge.id);
        loadEdgeEvidence(edge.id);
      },
    });
    item.innerHTML = `
      <div class="ev-meta">
        <span class="conf-badge ${confClass(edge.confidence_label)}">${confLabelBi(edge.confidence)}</span>
        <span>${predZh(edge.predicate)}</span>
        <span style="margin-left:auto">${edge.evidence_count} 条证据 evidence items</span>
      </div>
      <div class="evidence-text">
        ${edge.source_label} → <strong>${predZh(edge.predicate)}</strong> → ${edge.target_label}
      </div>
      <div class="ev-strength-bar"><div class="fill" style="width:${Math.round(edge.confidence * 100)}%"></div></div>
    `;
    list.appendChild(item);
  }
}

async function loadEdgeEvidence(edgeId) {
  try {
    const data = await api(`/api/evidence/${edgeId}`);
    renderEdgeEvidenceDetail(data);
    const visuals = data.items
      .filter(i => i.visual_snippet)
      .map(i => ({ ...i.visual_snippet, ev_strength: i.ev_strength }));
    if (visuals.length > 0) {
      renderVisualSnippets(visuals);
    }
  } catch (e) {
    console.error('[EB] loadEdgeEvidence error:', e);
    toast('加载证据详情失败 Failed to load evidence', 'error');
  }
}

function renderEdgeEvidenceDetail(data) {
  const list = $('#eb-evidence-list');
  list.innerHTML = '';

  // Back button
  list.appendChild(el('div', {
    style: { padding: '8px 0', cursor: 'pointer', color: 'var(--accent-indigo)', fontSize: '0.82rem' },
    onClick: () => {
      const store = window.Store;
      if (store.selectedNodeId) onNodeSelected(store.selectedNodeId);
    },
  }, '← 返回实体关系列表 Back to entity relations'));

  // Edge header
  const header = el('div', { style: { marginBottom: '16px' } });
  const store = window.Store;
  header.innerHTML = `
    <h3 style="font-family:var(--font-serif);font-size:1rem;">
      ${data.source} → <em>${predZh(data.predicate)}</em> → ${data.target}
    </h3>
    <div style="display:flex;gap:8px;align-items:center;margin-top:6px;">
      <span class="conf-badge ${confClass(data.confidence_label)}">
        ${data.confidence.toFixed(3)} (${confLabelBi(data.confidence)})
      </span>
      <span style="font-size:0.78rem;color:var(--text-muted)">
        共 Total: ${data.total_evidence} 条证据 evidence items
      </span>
      <label style="font-size:0.75rem;margin-left:auto;cursor:pointer;">
        <input type="checkbox" ${store.citationEdges.has(data.edge_id) ? 'checked' : ''}
          onchange="window.Store.toggleCitationEdge('${data.edge_id}')">
        加入证据包 Add to Pack
      </label>
    </div>
  `;
  list.appendChild(header);

  // Evidence items
  for (const item of data.items) {
    if (!item.snippet) continue;
    const card = el('div', { className: 'evidence-item' });
    const docLabel = item.snippet.source_filename || item.snippet.title_zh || item.snippet.doc_id || '?';
    card.innerHTML = `
      <div class="ev-meta">
        <span title="${item.snippet.source_filename || ''}">📄 <strong>${docLabel}</strong></span>
        <span>p.${item.snippet.page_id || '?'}</span>
        ${item.ev_strength ? `<span>强度 Str: ${item.ev_strength.toFixed(3)}</span>` : ''}
        ${item.visual_snippet ? '<span>🖼️ 含视觉 Has Visual</span>' : ''}
      </div>
      <div style="font-size:0.68rem;color:var(--text-muted);margin:2px 0">
        质量 Quality: ${(item.snippet.quality || 0).toFixed(2)}
        ${item.snippet.source_group ? ` · 来源 Source: ${item.snippet.source_group}` : ''}
      </div>
      <div class="evidence-text">${item.snippet.text_zh || '(无文本 No text)'}</div>
      <div class="ev-strength-bar">
        <div class="fill" style="width:${Math.round((item.ev_strength || 0) * 100)}%"></div>
      </div>
    `;
    if (item.visual_snippet) {
      card.addEventListener('click', () => {
        renderVisualSnippets([{ ...item.visual_snippet, ev_strength: item.ev_strength }]);
      });
    }
    list.appendChild(card);
  }
}

function renderVisualEvidence(visuals, label) {
  const panel = $('#eb-visual-preview');
  if (!visuals || visuals.length === 0) {
    panel.innerHTML = '<div class="placeholder-text">该实体暂无视觉证据<br><small>No visual evidence for this entity</small></div>';
    return;
  }
  panel.innerHTML = `<div style="font-size:0.78rem;color:var(--text-muted);margin-bottom:8px">
    ${label} · ${visuals.length} 项视觉证据 visual evidence items (TVEA)</div>`;
  for (const v of visuals.slice(0, 10)) {
    const card = el('div', { className: 'vis-card' });
    card.innerHTML = `
      <div class="bbox-display">
        <span style="font-size:0.7rem;color:var(--text-muted)">📷 ${v.vsnippet_id}</span>
        ${v.bbox ? bboxOverlayHtml(v.bbox, v.vsnippet_id) : ''}
      </div>
      <div class="vis-meta">
        置信度 Conf: ${(v.confidence || 0).toFixed(3)}
        ${v.image_id ? ` · 图片 Image: ${v.image_id}` : ''}
      </div>
    `;
    panel.appendChild(card);
  }
}

function renderVisualSnippets(visuals) {
  const panel = $('#eb-visual-preview');
  panel.innerHTML = `<div style="font-size:0.78rem;color:var(--text-muted);margin-bottom:8px">
    ${visuals.length} 项关联视觉片段 associated visual snippets</div>`;
  for (const v of visuals) {
    const card = el('div', { className: 'vis-card' });
    card.innerHTML = `
      <div class="bbox-display">
        <span style="font-size:0.7rem;color:var(--text-muted)">📷 ${v.vsnippet_id}</span>
        ${v.bbox ? bboxOverlayHtml(v.bbox, v.vsnippet_id) : ''}
      </div>
      <div class="vis-meta">
        ${v.quality != null ? `质量 Quality: ${v.quality.toFixed(2)}` : ''}
        ${v.ev_strength != null ? ` · 强度 Strength: ${v.ev_strength.toFixed(3)}` : ''}
      </div>
    `;
    panel.appendChild(card);
  }
}

async function onEdgeSelected(edgeId) {
  if (!edgeId) return;
  await loadEdgeEvidence(edgeId);
  window.Store.logInteraction('edge-drill-down', edgeId);
}

// ── Search (★ FIXED: now always callable since event listeners are wired first) ──
async function doSearch() {
  const q = $('#eb-search').value.trim();
  if (!q) {
    toast('请输入搜索关键词 Please enter search keywords', 'info');
    return;
  }
  console.log('[EB] Search:', q);

  // Show loading state
  const panel = $('#eb-evidence-panel');
  const welcome = $('#eb-welcome');
  welcome.style.display = 'none';
  panel.style.display = 'block';
  html($('#eb-evidence-header'), `<h3>搜索中… Searching…</h3>`);
  $('#eb-evidence-list').innerHTML = '<p class="placeholder-text">正在搜索… Searching…</p>';

  try {
    const data = await api(`/api/snippets/search?q=${encodeURIComponent(q)}&limit=50`);
    renderSearchResults(data, q);
    window.Store.logInteraction('search', q);
  } catch (e) {
    console.error('[EB] Search error:', e);
    toast('搜索失败 Search failed', 'error');
    $('#eb-evidence-list').innerHTML = `<p class="placeholder-text">搜索失败 Search failed: ${e.message}</p>`;
  }
}

function renderSearchResults(data, query) {
  const panel = $('#eb-evidence-panel');
  const welcome = $('#eb-welcome');
  welcome.style.display = 'none';
  panel.style.display = 'block';

  html($('#eb-evidence-header'), `
    <h3>搜索结果 Search Results："${query}"</h3>
    <div style="font-size:0.82rem;color:var(--text-muted);margin-top:4px">
      共 Total: ${fmtNum(data.total)} 条结果 results
    </div>
  `);

  const list = $('#eb-evidence-list');
  list.innerHTML = '';
  if (data.items.length === 0) {
    list.innerHTML = '<p class="placeholder-text">未找到匹配的文献片段<br><small>No matching document snippets found</small></p>';
    return;
  }
  for (const sn of data.items) {
    const card = el('div', { className: 'evidence-item' });
    let textHtml = (sn.text_zh || '').replace(
      new RegExp(`(${query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'),
      '<mark>$1</mark>'
    );
    const searchDocLabel = sn.source_filename || sn.title_zh || sn.doc_id || '?';
    card.innerHTML = `
      <div class="ev-meta">
        <span title="${sn.source_filename || ''}">📄 <strong>${searchDocLabel}</strong></span>
        <span>p.${sn.page_id || '?'}</span>
        <span>匹配度 Match: ${sn.score}</span>
      </div>
      <div style="font-size:0.68rem;color:var(--text-muted);margin:2px 0">
        质量 Quality: ${(sn.quality || 0).toFixed(2)}
        ${sn.source_group ? ` · 来源 Source: ${sn.source_group}` : ''}
      </div>
      <div class="evidence-text">${textHtml}</div>
    `;
    list.appendChild(card);
  }
}

// ── Filter ──
async function applyFilters() {
  const predicate = $('#eb-filter-predicate').value;
  const entityType = $('#eb-filter-entity-type').value;
  const minConf = parseFloat($('#eb-conf-slider').value);

  try {
    const params = new URLSearchParams();
    if (predicate) params.set('predicate', predicate);
    if (entityType) params.set('entity_type', entityType);
    if (minConf > 0) params.set('min_confidence', minConf);

    const data = await api(`/api/graph?${params}`);
    window.Store.graph = data;
    renderEntityList(data.nodes);
    window.Store.emit('filter-changed', { predicate, entityType, minConf });
  } catch (e) {
    console.error('[EB] applyFilters error:', e);
  }
}

export default { init };
