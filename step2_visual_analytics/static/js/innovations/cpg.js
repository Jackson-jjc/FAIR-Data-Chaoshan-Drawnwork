/**
 * Sub-innovation C: Citation Pack Generator (CPG)
 * Bilingual
 */
import { api, $, el, confClass, confLabelBi, predZh, typeZh, toast } from '../utils.js';

export function init() {
  /* nothing to pre-load */
}

/**
 * Open the citation pack modal for an edge
 */
export async function openCitationModal(edgeId) {
  if (!edgeId) return;

  /* Ensure modal exists */
  let modal = document.getElementById('citation-modal');
  if (!modal) {
    modal = el('div', { id: 'citation-modal', className: 'modal-overlay', style: { display: 'none' } });
    modal.innerHTML = `
      <div class="modal-content">
        <div class="modal-header">
          <h3>📦 引用包 <small>Citation Pack</small></h3>
          <button id="citation-close" class="icon-btn" title="关闭 Close">✕</button>
        </div>
        <div id="citation-body" class="modal-body">
          <p class="placeholder-text">加载中… Loading…</p>
        </div>
        <div class="modal-footer">
          <button id="citation-dl-json" class="btn btn-secondary">📥 JSON</button>
          <button id="citation-dl-md" class="btn btn-secondary">📥 Markdown</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.querySelector('#citation-close').addEventListener('click', () => {
      modal.style.display = 'none';
    });
    modal.addEventListener('click', (e) => {
      if (e.target === modal) modal.style.display = 'none';
    });
  }

  modal.style.display = 'flex';
  const body = modal.querySelector('#citation-body');
  body.innerHTML = '<p class="placeholder-text">加载引用包… Loading citation pack…</p>';

  try {
    const data = await api('/api/citation-pack', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        edge_ids: [edgeId],
        title: `Citation Pack – ${edgeId}`,
        format: 'json',
      }),
    });
    renderCitationPack(body, data);

    /* Bind download buttons */
    modal.querySelector('#citation-dl-json').onclick = () => downloadPack(data);
    modal.querySelector('#citation-dl-md').onclick = () => downloadPackMd(data);

    window.Store.logInteraction('citation_pack', edgeId);
  } catch (e) {
    body.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    console.error(e);
    toast('引用包加载失败 Citation pack load failed', 'error');
  }
}

function renderCitationPack(container, pack) {
  container.innerHTML = '';

  /* Title */
  const titleEl = el('div', { style: { marginBottom: '16px' } });
  titleEl.innerHTML = `
    <h4 style="font-family:var(--font-serif);margin-bottom:8px">${pack.title || '引用包 Citation Pack'}</h4>
    <div style="font-size:0.72rem;color:var(--text-muted)">
      生成时间 Generated: ${pack.generated || 'N/A'}
      · Pack ID: ${pack.pack_id || 'N/A'}
    </div>
  `;
  container.appendChild(titleEl);

  const claims = pack.claims || [];
  if (claims.length === 0) {
    container.innerHTML += '<p class="placeholder-text">无数据 No claims</p>';
    return;
  }

  for (const claim of claims) {
    const section = el('div', { style: { marginBottom: '20px' } });
    section.innerHTML = `
      <div class="detail-row">
        <span class="detail-label">关系 Claim</span>
        <span class="detail-value">${claim.claim || ''}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">置信度 Confidence</span>
        <span class="detail-value">${(claim.confidence || 0).toFixed(3)} (${claim.confidence_label || ''})</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">证据数 Evidence</span>
        <span class="detail-value">${claim.evidence_count || 0}</span>
      </div>
    `;

    const snippets = claim.evidence_snippets || [];
    if (snippets.length > 0) {
      const snipDiv = el('div', { style: { marginTop: '8px' } });
      snipDiv.innerHTML = `<h5 style="margin-bottom:6px;font-size:0.82rem">文本证据 <small>Evidence (${snippets.length})</small></h5>`;
      for (const s of snippets.slice(0, 10)) {
        const card = el('div', { className: 'evidence-card', style: { marginBottom: '6px' } });
        card.innerHTML = `
          <div style="font-size:0.78rem">${s.text || ''}</div>
          <div style="font-size:0.68rem;color:var(--text-muted);margin-top:2px">
            📄 ${s.doc_id || '?'} · p.${s.page_id || '?'}
            · 质量 Q: ${s.quality || '-'}
          </div>
        `;
        snipDiv.appendChild(card);
      }
      section.appendChild(snipDiv);
    }

    container.appendChild(section);
  }
}

function downloadPack(pack) {
  const blob = new Blob([JSON.stringify(pack, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `citation_pack_${pack.pack_id || 'unknown'}.json`;
  a.click();
  URL.revokeObjectURL(url);
  toast('JSON 已下载 JSON downloaded', 'success');
}

function downloadPackMd(pack) {
  let md = `# ${pack.title || '引用包 Citation Pack'}\n\n`;
  md += `*Generated: ${pack.generated || ''}*\n\n`;
  const claims = pack.claims || [];
  for (let i = 0; i < claims.length; i++) {
    const c = claims[i];
    md += `## Claim ${i + 1}: ${c.claim}\n`;
    md += `- 置信度 Confidence: ${(c.confidence || 0).toFixed(3)} (${c.confidence_label || ''})\n`;
    md += `- 证据数 Evidence: ${c.evidence_count || 0}\n\n`;
    for (const s of (c.evidence_snippets || [])) {
      md += `> ${s.text || ''}\n`;
      md += `> — 📄 ${s.doc_id || '?'}, p.${s.page_id || '?'}, 质量 Q: ${s.quality || '-'}\n\n`;
    }
  }

  const blob = new Blob([md], { type: 'text/markdown' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `citation_pack_${pack.pack_id || 'unknown'}.md`;
  a.click();
  URL.revokeObjectURL(url);
  toast('Markdown 已下载 Markdown downloaded', 'success');
}

export default { init, openCitationModal };
