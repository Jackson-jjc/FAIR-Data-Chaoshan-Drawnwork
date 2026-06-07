/**
 * Sub-innovation A: EFQP (Evidence Freshness–Quality Prioritiser)
 * Bilingual
 */
import { api, $, el, confClass, confLabelBi, predZh, fmtNum } from '../utils.js';

let allEdges = [];

export function init() {
  allEdges = window.Store.graph?.edges || [];
}

/**
 * Sort edges by EFQP score descending
 */
export function sortByEFQP(edges) {
  return [...edges].sort((a, b) => (b.efqp_score || 0) - (a.efqp_score || 0));
}

/**
 * Get exploration suggestion: the top-ranked edge by EFQP score
 */
export function getExplorationSuggestion() {
  if (allEdges.length === 0) return null;
  const sorted = sortByEFQP(allEdges);
  return sorted[0];
}

/**
 * Render an EFQP table into a container
 */
export function renderEFQPTable(container, edges, limit = 20) {
  if (!container) return;
  const sorted = sortByEFQP(edges).slice(0, limit);

  if (sorted.length === 0) {
    container.innerHTML = '<p class="placeholder-text">无 EFQP 数据 No EFQP data</p>';
    return;
  }

  let tableHTML = `
    <table class="efqp-table">
      <thead>
        <tr>
          <th>#</th>
          <th>关系 <small>Relation</small></th>
          <th>谓词 <small>Predicate</small></th>
          <th>置信度 <small>Conf.</small></th>
          <th>证据数 <small>Evid.</small></th>
          <th>EFQP</th>
          <th>优先级 <small>Priority</small></th>
        </tr>
      </thead>
      <tbody>
  `;

  for (let i = 0; i < sorted.length; i++) {
    const e = sorted[i];
    const cLabel = confLabelBi(e.confidence || 0);
    const cClass = confClass(
      e.confidence >= 0.8 ? 'High' :
      e.confidence >= 0.5 ? 'Medium' :
      e.confidence >= 0.2 ? 'Low' : 'Disputed'
    );
    const score = e.efqp_score || 0;
    const barWidth = Math.round(score * 100);
    const prioLabel = score >= 0.7 ? '高 High' :
                      score >= 0.4 ? '中 Medium' : '低 Low';
    const prioColor = score >= 0.7 ? 'var(--accent-red)' :
                      score >= 0.4 ? 'var(--accent-gold)' : 'var(--accent-green)';

    tableHTML += `
      <tr style="cursor:pointer" data-edge-id="${e.id}">
        <td>${i + 1}</td>
        <td style="font-size:0.78rem">${e.source_label || ''} → ${e.target_label || ''}</td>
        <td><span style="font-size:0.75rem;color:var(--accent-indigo)">${predZh(e.predicate)}</span></td>
        <td><span class="conf-badge ${cClass}" style="font-size:0.65rem;padding:1px 5px">${(e.confidence || 0).toFixed(2)}</span></td>
        <td>${e.evidence_count || 0}</td>
        <td>
          <div style="display:flex;align-items:center;gap:4px">
            <div class="efqp-bar" style="width:60px;height:8px;background:var(--bg-alt);border-radius:4px;overflow:hidden">
              <div style="width:${barWidth}%;height:100%;background:var(--accent-gold);border-radius:4px"></div>
            </div>
            <span style="font-size:0.72rem">${score.toFixed(3)}</span>
          </div>
        </td>
        <td><span style="color:${prioColor};font-weight:600;font-size:0.78rem">${prioLabel}</span></td>
      </tr>
    `;
  }

  tableHTML += '</tbody></table>';
  container.innerHTML = tableHTML;

  /* Click handler */
  container.querySelectorAll('tr[data-edge-id]').forEach(tr => {
    tr.addEventListener('click', () => {
      window.Store.selectEdge(tr.dataset.edgeId);
    });
  });
}

export default { init, sortByEFQP, getExplorationSuggestion, renderEFQPTable };
