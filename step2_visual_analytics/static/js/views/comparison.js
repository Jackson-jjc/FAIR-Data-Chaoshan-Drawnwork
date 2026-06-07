/**
 * V5: Comparison Workspace – bilingual
 */
import { api, $, html, el, confClass, confLabelBi, typeZh, predZh,
         fmtNum, toast, t } from '../utils.js';

let initialized = false;

export async function init() {
  if (initialized) return;
  initialized = true;

  const graph = window.Store.graph;
  if (!graph) return;

  const nodes = [...graph.nodes].sort((a, b) => a.label.localeCompare(b.label, 'zh'));
  for (const sel of ['#cmp-entity-a', '#cmp-entity-b']) {
    for (const n of nodes) {
      $(sel).appendChild(el('option', { value: n.id },
        `${n.label} (${typeZh(n.type)})`));
    }
  }

  $('#cmp-go').addEventListener('click', doCompare);
}

async function doCompare() {
  const a = $('#cmp-entity-a').value;
  const b = $('#cmp-entity-b').value;
  if (!a || !b) {
    toast('请选择两个实体 Please select two entities', 'info');
    return;
  }
  if (a === b) {
    toast('请选择不同的实体 Please select different entities', 'info');
    return;
  }

  const result = $('#cmp-result');
  result.innerHTML = '<p class="placeholder-text">加载对比数据… Loading comparison…</p>';

  try {
    const data = await api(`/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
    renderComparison(data);
    window.Store.logInteraction('compare', `${a}:${b}`);
  } catch (e) {
    result.innerHTML = '<p class="placeholder-text">对比失败 Comparison failed</p>';
    console.error(e);
    toast('对比加载失败 Comparison load failed', 'error');
  }
}

function renderComparison(data) {
  const result = $('#cmp-result');
  result.innerHTML = '';

  const summary = el('div', { style: { marginBottom: '24px', textAlign: 'center' } });
  summary.innerHTML = `
    <div style="display:flex;justify-content:center;gap:40px;align-items:center">
      <div>
        <span class="type-badge type-${data.entity_a.type}">${typeZh(data.entity_a.type)}</span>
        <h3 style="font-family:var(--font-serif);margin-top:4px">${data.entity_a.label}</h3>
        <span style="font-size:0.82rem;color:var(--text-muted)">
          独有 Unique: ${data.only_a.length} 条关系 relations
        </span>
      </div>
      <div style="font-size:2rem;color:var(--accent-red);font-weight:700">VS</div>
      <div>
        <span class="type-badge type-${data.entity_b.type}">${typeZh(data.entity_b.type)}</span>
        <h3 style="font-family:var(--font-serif);margin-top:4px">${data.entity_b.label}</h3>
        <span style="font-size:0.82rem;color:var(--text-muted)">
          独有 Unique: ${data.only_b.length} 条关系 relations
        </span>
      </div>
    </div>
    <div style="margin-top:12px;font-size:0.88rem;color:var(--accent-gold)">
      共享 Shared: ${data.shared_edges.length} 条关系 relations
    </div>
  `;
  result.appendChild(summary);

  const columns = el('div', { className: 'cmp-columns' });

  const colA = el('div', { className: 'cmp-col' });
  colA.innerHTML = `<h4>${data.entity_a.label} 独有 <small>Unique to A</small></h4>`;
  if (data.only_a.length === 0) {
    colA.innerHTML += '<p style="font-size:0.82rem;color:var(--text-muted)">无独有关系 No unique relations</p>';
  }
  for (const edge of data.only_a) {
    colA.appendChild(createEdgeCard(edge));
  }
  columns.appendChild(colA);

  const colShared = el('div', { className: 'cmp-col cmp-shared-col' });
  colShared.innerHTML = '<h4>共享关系 <small>Shared</small></h4>';
  if (data.shared_edges.length === 0) {
    colShared.innerHTML += '<p style="font-size:0.82rem;color:var(--text-muted)">无共享关系 No shared relations</p>';
  }
  for (const edge of data.shared_edges) {
    colShared.appendChild(createEdgeCard(edge));
  }
  columns.appendChild(colShared);

  const colB = el('div', { className: 'cmp-col' });
  colB.innerHTML = `<h4>${data.entity_b.label} 独有 <small>Unique to B</small></h4>`;
  if (data.only_b.length === 0) {
    colB.innerHTML += '<p style="font-size:0.82rem;color:var(--text-muted)">无独有关系 No unique relations</p>';
  }
  for (const edge of data.only_b) {
    colB.appendChild(createEdgeCard(edge));
  }
  columns.appendChild(colB);

  result.appendChild(columns);

  // Venn diagram
  if (typeof d3 !== 'undefined') {
    renderVennDiagram(result, data);
  }
}

function createEdgeCard(edge) {
  if (!edge) return el('div');
  const card = el('div', {
    className: 'cmp-edge-item',
    style: { cursor: 'pointer' },
    onClick: () => window.Store.selectEdge(edge.id),
  });
  const cLabel = edge.confidence >= 0.8 ? 'High' :
                 edge.confidence >= 0.5 ? 'Medium' :
                 edge.confidence >= 0.2 ? 'Low' : 'Disputed';
  card.innerHTML = `
    <div style="display:flex;gap:6px;align-items:center;margin-bottom:2px">
      <span class="conf-badge ${confClass(cLabel)}" style="font-size:0.65rem;padding:1px 5px">
        ${edge.confidence.toFixed(2)}
      </span>
      <span style="font-size:0.75rem;color:var(--accent-indigo)">${predZh(edge.predicate)}</span>
    </div>
    <div style="font-size:0.78rem">
      ${edge.source_label} → ${edge.target_label}
    </div>
    <div style="font-size:0.7rem;color:var(--text-muted);margin-top:2px">
      ${edge.evidence_count || 0} 条证据 evidence
    </div>
  `;
  return card;
}

function renderVennDiagram(container, data) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('width', '300');
  svg.setAttribute('height', '200');
  svg.style.display = 'block';
  svg.style.margin = '24px auto 0';

  const aCount = data.only_a.length;
  const bCount = data.only_b.length;
  const shared = data.shared_edges.length;

  const c1 = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  c1.setAttribute('cx', '120'); c1.setAttribute('cy', '90'); c1.setAttribute('r', '60');
  c1.setAttribute('fill', 'rgba(59,79,138,0.2)'); c1.setAttribute('stroke', '#3B4F8A'); c1.setAttribute('stroke-width', '2');
  svg.appendChild(c1);

  const c2 = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  c2.setAttribute('cx', '180'); c2.setAttribute('cy', '90'); c2.setAttribute('r', '60');
  c2.setAttribute('fill', 'rgba(160,69,42,0.2)'); c2.setAttribute('stroke', '#A0452A'); c2.setAttribute('stroke-width', '2');
  svg.appendChild(c2);

  const texts = [
    { x: 95, y: 95, text: aCount, fill: '#3B4F8A' },
    { x: 150, y: 95, text: shared, fill: '#B8860B' },
    { x: 205, y: 95, text: bCount, fill: '#A0452A' },
    { x: 95, y: 170, text: data.entity_a.label.slice(0, 6), fill: '#3B4F8A', size: 10 },
    { x: 205, y: 170, text: data.entity_b.label.slice(0, 6), fill: '#A0452A', size: 10 },
  ];
  for (const tp of texts) {
    const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    txt.setAttribute('x', tp.x); txt.setAttribute('y', tp.y);
    txt.setAttribute('text-anchor', 'middle');
    txt.setAttribute('fill', tp.fill);
    txt.setAttribute('font-size', tp.size || 16);
    txt.setAttribute('font-weight', '600');
    txt.textContent = tp.text;
    svg.appendChild(txt);
  }

  container.appendChild(svg);
}

export default { init };
