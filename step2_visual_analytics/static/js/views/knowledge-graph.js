/**
 * V3: Evidence-Linked Knowledge Graph – beautiful, interactive, bilingual
 * Features: curved links, gradient nodes, glow, better force layout, tooltips
 */
import { api, $, html, el, confClass, confLabel, confLabelBi,
         typeColor, typeColorMap, typeZh, predZh, efqpBarHtml,
         fmtNum, toast, t } from '../utils.js';

let initialized = false;
let simulation = null;
let svgG = null;
let svgEl = null;

export async function init() {
  if (initialized) return;
  initialized = true;

  if (typeof d3 === 'undefined') {
    console.error('[KG] D3.js not available');
    $('#kg-canvas').innerHTML = '<div class="placeholder-text">D3.js 未加载<br><small>D3.js not loaded</small></div>';
    return;
  }

  const store = window.Store;
  const graph = store.graph;
  if (!graph) return;

  buildLegend();
  buildControls(graph);
  renderGraph(graph);

  $('#kg-conf-slider').addEventListener('input', function () {
    $('#kg-conf-value').textContent = parseFloat(this.value).toFixed(2);
    refilter();
  });
  $('#kg-layout-select').addEventListener('change', () => refilter());

  store.on('node-selected', highlightNode);
  store.on('edge-selected', highlightEdge);
  store.on('filter-changed', () => refilter());
}

function buildLegend() {
  const legend = $('#kg-legend');
  legend.innerHTML = '<div style="font-size:0.75rem;font-weight:600;color:var(--text-muted);margin-bottom:6px">图例 Legend</div>';
  const colors = typeColorMap();
  for (const [type, color] of Object.entries(colors)) {
    const item = el('div', { className: 'legend-item' },
      el('div', { className: 'legend-dot', style: { background: color, boxShadow: `0 0 6px ${color}40` } }),
      el('span', {}, `${typeZh(type)}`),
    );
    legend.appendChild(item);
  }
}

function buildControls(graph) {
  const container = $('#kg-pred-checkboxes');
  const preds = graph.filters?.predicates || [];
  for (const p of preds) {
    const cb = el('input', { type: 'checkbox', value: p, checked: true });
    cb.addEventListener('change', () => refilter());
    const label = el('label', {}, cb, ` ${predZh(p)}`);
    container.appendChild(label);
  }
}

function getFilterState() {
  const minConf = parseFloat($('#kg-conf-slider').value);
  const checkedPreds = new Set();
  document.querySelectorAll('#kg-pred-checkboxes input:checked').forEach(el => {
    checkedPreds.add(el.value);
  });
  const layout = $('#kg-layout-select').value;
  return { minConf, checkedPreds, layout };
}

function refilter() {
  const store = window.Store;
  const fullGraph = store.graph;
  if (!fullGraph) return;
  const { minConf, checkedPreds, layout } = getFilterState();
  let edges = fullGraph.edges.filter(e =>
    (e.confidence || 0) >= minConf && checkedPreds.has(e.predicate)
  );
  const nodeIds = new Set();
  edges.forEach(e => { nodeIds.add(e.source); nodeIds.add(e.target); });
  let nodes = fullGraph.nodes.filter(n => nodeIds.has(n.id));
  renderGraph({ nodes, edges, metadata: fullGraph.metadata }, layout);
}

/* ═══════════════════════════════════════════════
   RENDER – beautiful D3 graph
   ═══════════════════════════════════════════════ */
function renderGraph(data, layoutType = 'force') {
  const svg = d3.select('#kg-svg');
  svg.selectAll('*').remove();

  const container = document.getElementById('kg-canvas');
  const width = container.clientWidth || 900;
  const height = container.clientHeight || 650;
  svg.attr('viewBox', `0 0 ${width} ${height}`);
  svgEl = svg;

  const nodes = data.nodes.map(n => ({ ...n }));
  const nodeMap = new Map(nodes.map(n => [n.id, n]));
  const edges = data.edges
    .filter(e => nodeMap.has(e.source) && nodeMap.has(e.target))
    .map(e => ({ ...e, source_id: e.source, target_id: e.target, source: e.source, target: e.target }));

  if (nodes.length === 0) {
    svg.append('text').attr('x', width / 2).attr('y', height / 2)
      .attr('text-anchor', 'middle').style('fill', 'var(--text-muted)').style('font-size', '14px')
      .text('当前筛选条件下无节点 No nodes match current filters');
    return;
  }

  /* ── Defs: gradients, filters, markers ── */
  const defs = svg.append('defs');

  // Glow filter for hovered/selected nodes
  const glow = defs.append('filter').attr('id', 'glow').attr('x', '-50%').attr('y', '-50%')
    .attr('width', '200%').attr('height', '200%');
  glow.append('feGaussianBlur').attr('in', 'SourceGraphic').attr('stdDeviation', '3').attr('result', 'blur');
  glow.append('feMerge').selectAll('feMergeNode')
    .data(['blur', 'SourceGraphic']).join('feMergeNode').attr('in', d => d);

  // Soft shadow for nodes
  const shadow = defs.append('filter').attr('id', 'node-shadow').attr('x', '-40%').attr('y', '-40%')
    .attr('width', '180%').attr('height', '180%');
  shadow.append('feDropShadow').attr('dx', 0).attr('dy', 1).attr('stdDeviation', 2)
    .attr('flood-color', 'rgba(0,0,0,0.15)');

  // Gradient for each entity type
  const typeColors = typeColorMap();
  for (const [type, color] of Object.entries(typeColors)) {
    const grad = defs.append('radialGradient').attr('id', `grad-${type}`);
    grad.append('stop').attr('offset', '0%').attr('stop-color', d3.color(color).brighter(0.8));
    grad.append('stop').attr('offset', '70%').attr('stop-color', color);
    grad.append('stop').attr('offset', '100%').attr('stop-color', d3.color(color).darker(0.4));
  }

  // Arrow markers – one per predicate color
  const predColors = {
    exports_to: '#2A7B6F', uses_technique: '#9B59B6',
    produces: '#B8860B', features_motif: '#E67E22', drives_change: '#A0452A',
  };
  for (const [pred, color] of Object.entries(predColors)) {
    defs.append('marker')
      .attr('id', `arrow-${pred}`).attr('viewBox', '0 -4 8 8')
      .attr('refX', 22).attr('refY', 0).attr('markerWidth', 6).attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path').attr('d', 'M0,-3.5L8,0L0,3.5').attr('fill', color).attr('opacity', 0.7);
  }
  // Default arrow
  defs.append('marker')
    .attr('id', 'arrow-default').attr('viewBox', '0 -4 8 8')
    .attr('refX', 22).attr('refY', 0).attr('markerWidth', 6).attr('markerHeight', 6)
    .attr('orient', 'auto')
    .append('path').attr('d', 'M0,-3.5L8,0L0,3.5').attr('fill', '#999').attr('opacity', 0.6);

  /* ── Zoom ── */
  const zoom = d3.zoom().scaleExtent([0.15, 6])
    .on('zoom', (event) => { g.attr('transform', event.transform); });
  svg.call(zoom);

  const g = svg.append('g');
  svgG = g;

  /* ── Scales ── */
  const maxDeg = d3.max(nodes, n => n.degree || 1) || 1;
  const sizeScale = d3.scaleSqrt().domain([0, maxDeg]).range([5, 24]);
  const linkWidthScale = d3.scaleLinear().domain([0, 1]).range([0.6, 3]);

  /* ── Links: curved paths ── */
  const linkG = g.append('g').attr('class', 'links-layer');
  const link = linkG.selectAll('path')
    .data(edges).join('path')
    .attr('class', 'kg-link')
    .attr('fill', 'none')
    .attr('stroke', d => predColors[d.predicate] || '#AAA')
    .attr('stroke-width', d => linkWidthScale(d.confidence || 0.5))
    .attr('stroke-opacity', d => 0.25 + (d.confidence || 0.3) * 0.45)
    .attr('marker-end', d => `url(#arrow-${predColors[d.predicate] ? d.predicate : 'default'})`)
    .style('cursor', 'pointer');

  // Edge labels (only for small graphs)
  let edgeLabels = null;
  if (edges.length < 120) {
    edgeLabels = g.append('g').attr('class', 'edge-labels-layer')
      .selectAll('text').data(edges).join('text')
      .attr('class', 'kg-edge-label')
      .attr('text-anchor', 'middle').attr('dy', -4)
      .style('font-size', '6.5px').style('fill', '#888').style('pointer-events', 'none')
      .style('opacity', 0.6)
      .text(d => predZh(d.predicate).split(' ')[0]);  // just Chinese part
  }

  /* ── Nodes ── */
  const nodeG = g.append('g').attr('class', 'nodes-layer');
  const node = nodeG.selectAll('g').data(nodes).join('g').style('cursor', 'pointer');

  // Outer halo (only visible on hover/select)
  node.append('circle')
    .attr('class', 'kg-node-halo')
    .attr('r', d => sizeScale(d.degree || 1) + 5)
    .attr('fill', 'none')
    .attr('stroke', d => typeColor(d.type))
    .attr('stroke-width', 2)
    .attr('stroke-opacity', 0)
    .attr('stroke-dasharray', '3,2');

  // Main circle with gradient
  node.append('circle')
    .attr('class', 'kg-node-circle')
    .attr('r', d => sizeScale(d.degree || 1))
    .attr('fill', d => `url(#grad-${d.type})`)
    .attr('stroke', '#fff')
    .attr('stroke-width', d => d.degree >= 5 ? 2 : 1.2)
    .attr('filter', 'url(#node-shadow)')
    .attr('opacity', d => 0.55 + (d.confidence || 0.5) * 0.45);

  // Inner dot for high-confidence
  node.filter(d => (d.confidence || 0) >= 0.8)
    .append('circle')
    .attr('class', 'kg-node-star')
    .attr('r', 2.5)
    .attr('fill', '#fff')
    .attr('opacity', 0.8);

  // Labels – always show for non-Person with degree >= 2, or top persons
  node.filter(d => {
    if (d.type !== 'Person') return (d.degree || 0) >= 1;
    return (d.degree || 0) >= 5;
  }).append('text')
    .attr('class', 'kg-node-label')
    .attr('dy', d => sizeScale(d.degree || 1) + 11)
    .attr('text-anchor', 'middle')
    .style('font-size', d => (d.degree || 0) >= 8 ? '9px' : '7.5px')
    .style('font-weight', d => (d.degree || 0) >= 8 ? '600' : '400')
    .style('fill', d => d.type === 'Person' ? '#555' : typeColor(d.type))
    .style('text-shadow', '0 0 3px rgba(255,255,255,0.9), 0 0 6px rgba(255,255,255,0.7)')
    .style('pointer-events', 'none')
    .text(d => d.label.length > 12 ? d.label.slice(0, 12) + '…' : d.label);

  /* ── Force simulation ── */
  if (layoutType === 'radial') {
    const types = [...new Set(nodes.map(n => n.type))];
    const angleScale = d3.scalePoint().domain(types).range([0, 2 * Math.PI - 2 * Math.PI / types.length]);
    const rScale = 220;
    simulation = d3.forceSimulation(nodes)
      .force('link', d3.forceLink(edges).id(d => d.id).distance(90).strength(0.3))
      .force('charge', d3.forceManyBody().strength(-60))
      .force('x', d3.forceX(d => width / 2 + rScale * Math.cos(angleScale(d.type))).strength(0.4))
      .force('y', d3.forceY(d => height / 2 + rScale * Math.sin(angleScale(d.type))).strength(0.4))
      .force('collision', d3.forceCollide().radius(d => sizeScale(d.degree || 1) + 6));
  } else {
    simulation = d3.forceSimulation(nodes)
      .force('link', d3.forceLink(edges).id(d => d.id).distance(d => {
        // Spread out based on endpoint degrees
        const srcDeg = (d.source.degree || d.source) || 1;
        const tgtDeg = (d.target.degree || d.target) || 1;
        return 50 + Math.max(srcDeg, tgtDeg) * 3;
      }).strength(0.6))
      .force('charge', d3.forceManyBody()
        .strength(d => -40 - (d.degree || 1) * 8)  // hubs push harder
        .distanceMax(350))
      .force('center', d3.forceCenter(width / 2, height / 2).strength(0.05))
      .force('collision', d3.forceCollide().radius(d => sizeScale(d.degree || 1) + 4))
      .force('x', d3.forceX(width / 2).strength(0.03))
      .force('y', d3.forceY(height / 2).strength(0.03));
  }

  simulation.alphaDecay(0.02).velocityDecay(0.35);

  simulation.on('tick', () => {
    // Curved links
    link.attr('d', d => {
      const dx = d.target.x - d.source.x;
      const dy = d.target.y - d.source.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const curvature = Math.min(30, dist * 0.12);
      const mx = (d.source.x + d.target.x) / 2 - dy * curvature / dist;
      const my = (d.source.y + d.target.y) / 2 + dx * curvature / dist;
      return `M${d.source.x},${d.source.y} Q${mx},${my} ${d.target.x},${d.target.y}`;
    });

    if (edgeLabels) {
      edgeLabels
        .attr('x', d => (d.source.x + d.target.x) / 2)
        .attr('y', d => (d.source.y + d.target.y) / 2);
    }

    node.attr('transform', d => `translate(${d.x},${d.y})`);
  });

  /* ── Drag ── */
  const drag = d3.drag()
    .on('start', (event, d) => {
      if (!event.active) simulation.alphaTarget(0.3).restart();
      d.fx = d.x; d.fy = d.y;
    })
    .on('drag', (event, d) => { d.fx = event.x; d.fy = event.y; })
    .on('end', (event, d) => {
      if (!event.active) simulation.alphaTarget(0);
      d.fx = null; d.fy = null;
    });
  node.call(drag);

  /* ── Interactions ── */
  // Hover: highlight connected subgraph
  node.on('mouseenter', (event, d) => {
    const connectedIds = new Set([d.id]);
    edges.forEach(e => {
      const sid = typeof e.source === 'object' ? e.source.id : e.source;
      const tid = typeof e.target === 'object' ? e.target.id : e.target;
      if (sid === d.id) connectedIds.add(tid);
      if (tid === d.id) connectedIds.add(sid);
    });

    // Fade non-connected
    node.selectAll('.kg-node-circle').transition().duration(150)
      .attr('opacity', n => connectedIds.has(n.id) ? 1 : 0.15);
    node.selectAll('.kg-node-label').transition().duration(150)
      .style('opacity', n => connectedIds.has(n.id) ? 1 : 0.1);
    link.transition().duration(150)
      .attr('stroke-opacity', e => {
        const sid = typeof e.source === 'object' ? e.source.id : e.source;
        const tid = typeof e.target === 'object' ? e.target.id : e.target;
        return (sid === d.id || tid === d.id) ? 0.85 : 0.04;
      })
      .attr('stroke-width', e => {
        const sid = typeof e.source === 'object' ? e.source.id : e.source;
        const tid = typeof e.target === 'object' ? e.target.id : e.target;
        return (sid === d.id || tid === d.id) ? 3 : linkWidthScale(e.confidence || 0.5);
      });

    // Show halo
    d3.select(event.currentTarget).select('.kg-node-halo')
      .transition().duration(200).attr('stroke-opacity', 0.5);

    // Hover info
    const info = $('#kg-hover-info');
    info.style.display = 'block';
    info.innerHTML = `
      <strong>${d.label}</strong><br>
      <span style="color:${typeColor(d.type)}">${typeZh(d.type)}</span>
      · 置信度 Conf ${(d.confidence || 0).toFixed(2)}<br>
      关联度 Degree: ${d.degree || 0}
    `;
    window.Store.hoverNode(d.id);
  }).on('mouseleave', () => {
    // Restore all
    node.selectAll('.kg-node-circle').transition().duration(250)
      .attr('opacity', d => 0.55 + (d.confidence || 0.5) * 0.45);
    node.selectAll('.kg-node-label').transition().duration(250).style('opacity', 1);
    node.selectAll('.kg-node-halo').transition().duration(250).attr('stroke-opacity', 0);
    link.transition().duration(250)
      .attr('stroke-opacity', d => 0.25 + (d.confidence || 0.3) * 0.45)
      .attr('stroke-width', d => linkWidthScale(d.confidence || 0.5));
    $('#kg-hover-info').style.display = 'none';
    window.Store.hoverNode(null);
  });

  // Click: node
  node.on('click', (event, d) => {
    event.stopPropagation();
    window.Store.selectNode(d.id);
    showNodeDetail(d, edges);
    node.selectAll('.kg-node-circle').classed('selected', false);
    d3.select(event.currentTarget).select('.kg-node-circle').classed('selected', true);
    // Persistent highlight
    d3.select(event.currentTarget).select('.kg-node-halo')
      .attr('stroke-opacity', 0.6).attr('stroke-dasharray', 'none');
  });

  // Click: link
  link.on('click', (event, d) => {
    event.stopPropagation();
    window.Store.selectEdge(d.id);
    showEdgeDetail(d);
    link.classed('highlighted', false);
    d3.select(event.currentTarget).classed('highlighted', true)
      .attr('stroke-width', 4).attr('stroke-opacity', 0.9);
  });

  // Link hover
  link.on('mouseenter', (event, d) => {
    const info = $('#kg-hover-info');
    info.style.display = 'block';
    const srcLabel = typeof d.source === 'object' ? d.source.label : d.source;
    const tgtLabel = typeof d.target === 'object' ? d.target.label : d.target;
    info.innerHTML = `
      <span style="color:${predColors[d.predicate] || '#666'}">${predZh(d.predicate)}</span><br>
      ${srcLabel} → ${tgtLabel}<br>
      置信度 Conf: ${(d.confidence || 0).toFixed(3)}
      ${d.evidence_count ? ` · 证据 ${d.evidence_count}` : ''}
    `;
  }).on('mouseleave', () => {
    $('#kg-hover-info').style.display = 'none';
  });

  // Background click: reset
  svg.on('click', () => {
    node.selectAll('.kg-node-circle').classed('selected', false);
    node.selectAll('.kg-node-halo').attr('stroke-opacity', 0).attr('stroke-dasharray', '3,2');
    link.classed('highlighted', false)
      .attr('stroke-width', d => linkWidthScale(d.confidence || 0.5))
      .attr('stroke-opacity', d => 0.25 + (d.confidence || 0.3) * 0.45);
    $('#kg-detail').innerHTML = '<div class="placeholder-text">点击节点或边查看详情<br><small>Click a node or edge for details</small></div>';
  });

  // Auto-zoom to fit after stabilization
  simulation.on('end', () => {
    const xs = nodes.map(n => n.x);
    const ys = nodes.map(n => n.y);
    const x0 = Math.min(...xs) - 40, x1 = Math.max(...xs) + 40;
    const y0 = Math.min(...ys) - 40, y1 = Math.max(...ys) + 40;
    const bw = x1 - x0, bh = y1 - y0;
    const scale = Math.min(width / bw, height / bh, 1.5) * 0.9;
    const tx = (width - bw * scale) / 2 - x0 * scale;
    const ty = (height - bh * scale) / 2 - y0 * scale;
    svg.transition().duration(600)
      .call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(scale));
  });
}

/* ═══════════════════════════════════════════════
   DETAIL PANELS
   ═══════════════════════════════════════════════ */
async function showNodeDetail(nodeData) {
  const detail = $('#kg-detail');
  try {
    const data = await api(`/api/node/${nodeData.id}`);
    detail.innerHTML = '';

    const headerDiv = el('div', { className: 'detail-section' });
    headerDiv.innerHTML = `
      <h3>${data.label}</h3>
      <div style="margin:8px 0;display:flex;gap:6px;flex-wrap:wrap">
        <span class="type-badge type-${data.type}">${typeZh(data.type)}</span>
        <span class="conf-badge ${confClass(data.confidence_label)}">
          ${(data.confidence || 0).toFixed(3)} (${confLabelBi(data.confidence || 0)})
        </span>
      </div>
      ${data.aliases && data.aliases.length > 0 ?
        `<div style="font-size:0.78rem;color:var(--text-muted)">别名 Aliases: ${data.aliases.join(', ')}</div>` : ''}
      <div style="font-size:0.82rem;margin-top:6px">
        出度 Out: ${data.outgoing_edges} · 入度 In: ${data.incoming_edges}
        ${data.visual_evidence && data.visual_evidence.length > 0 ?
          ` · 视觉 Visual: ${data.visual_evidence.length}` : ''}
      </div>
    `;
    detail.appendChild(headerDiv);

    if (data.connected_edges && data.connected_edges.length > 0) {
      const edgesDiv = el('div', { className: 'detail-section' });
      edgesDiv.innerHTML = '<h4 style="font-size:0.85rem;margin-bottom:8px">关联关系 <small>Connected Relations</small></h4>';
      for (const edge of data.connected_edges) {
        const eItem = el('div', {
          className: 'edge-item',
          onClick: () => window.Store.selectEdge(edge.id),
        });
        eItem.innerHTML = `
          <span class="conf-badge ${confClass(edge.confidence_label)}" style="font-size:0.65rem;padding:1px 5px">
            ${edge.confidence.toFixed(2)}
          </span>
          <span class="edge-arrow">${edge.source_label}</span>
          <span style="color:var(--accent-indigo)">→ ${predZh(edge.predicate)} →</span>
          <span>${edge.target_label}</span>
          <span style="font-size:0.7rem;color:var(--text-muted);margin-left:auto">${edge.evidence_count} 条</span>
        `;
        edgesDiv.appendChild(eItem);
      }
      detail.appendChild(edgesDiv);
    }

    if (data.visual_evidence && data.visual_evidence.length > 0) {
      const visDiv = el('div', { className: 'detail-section' });
      visDiv.innerHTML = `<h4 style="font-size:0.85rem;margin-bottom:8px">视觉证据 Visual Evidence (Top-${Math.min(data.visual_evidence.length, 5)})</h4>`;
      for (const v of data.visual_evidence.slice(0, 5)) {
        const vItem = el('div', { style: { fontSize: '0.78rem', padding: '4px 0', borderBottom: '1px solid var(--border-soft, #eee)' } });
        vItem.textContent = `${v.vsnippet_id} (置信度 Conf: ${(v.confidence || 0).toFixed(3)})`;
        visDiv.appendChild(vItem);
      }
      detail.appendChild(visDiv);
    }

  } catch (e) {
    detail.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
  }
}

async function showEdgeDetail(edgeData) {
  const detail = $('#kg-detail');
  const store = window.Store;
  try {
    const data = await api(`/api/evidence/${edgeData.id}?limit=5`);
    detail.innerHTML = '';

    const headerDiv = el('div', { className: 'detail-section' });
    const srcLabel = typeof edgeData.source === 'object' ? edgeData.source.label : data.source;
    const tgtLabel = typeof edgeData.target === 'object' ? edgeData.target.label : data.target;
    headerDiv.innerHTML = `
      <h3 style="font-size:0.95rem">${srcLabel} → ${predZh(data.predicate)} → ${tgtLabel}</h3>
      <div style="margin:8px 0;display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <span class="conf-badge ${confClass(data.confidence_label)}">
          ${data.confidence.toFixed(3)} (${confLabelBi(data.confidence)})
        </span>
        <span style="font-size:0.78rem;color:var(--text-muted)">
          ${data.total_evidence} 条证据 evidence items
        </span>
        ${edgeData.efqp_score ? efqpBarHtml(edgeData.efqp_score) : ''}
      </div>
      <label style="font-size:0.75rem;cursor:pointer;display:block;margin-top:6px">
        <input type="checkbox" ${store.citationEdges.has(edgeData.id) ? 'checked' : ''}
          onchange="window.Store.toggleCitationEdge('${edgeData.id}')">
        加入证据包 Add to Citation Pack 📦
      </label>
    `;
    detail.appendChild(headerDiv);

    if (data.items && data.items.length > 0) {
      const evDiv = el('div', {});
      evDiv.innerHTML = '<h4 style="font-size:0.85rem;margin-bottom:8px">核心证据 <small>Key Evidence</small></h4>';
      for (const item of data.items) {
        if (!item.snippet) continue;
        const card = el('div', {
          style: {
            padding: '8px', marginBottom: '8px', border: '1px solid var(--border)',
            borderRadius: '4px', background: 'var(--bg-alt)', fontSize: '0.82rem',
          },
        });
        // Show doc filename if available
        const docInfo = item.snippet.doc_id || '';
        card.innerHTML = `
          <div style="font-size:0.72rem;color:var(--text-muted);margin-bottom:4px">
            📄 <span class="doc-ref" data-doc-id="${item.snippet.doc_id}">${docInfo}</span>
            · p.${item.snippet.page_id}
            ${item.ev_strength ? ` · 强度 Str: ${item.ev_strength.toFixed(3)}` : ''}
          </div>
          <div class="evidence-text" style="font-size:0.8rem">
            ${(item.snippet.text_zh || '').slice(0, 150)}${(item.snippet.text_zh || '').length > 150 ? '…' : ''}
          </div>
        `;
        evDiv.appendChild(card);
      }
      detail.appendChild(evDiv);
    }

  } catch (e) {
    detail.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
  }
}

function highlightNode(nodeId) {
  if (!svgG) return;
  svgG.selectAll('.kg-node-circle').classed('selected', d => d.id === nodeId);
  svgG.selectAll('.kg-link').classed('highlighted', d =>
    (d.source.id || d.source) === nodeId || (d.target.id || d.target) === nodeId
  );
}

function highlightEdge(edgeId) {
  if (!svgG) return;
  svgG.selectAll('.kg-link').classed('highlighted', d => d.id === edgeId);
}

export default { init };
