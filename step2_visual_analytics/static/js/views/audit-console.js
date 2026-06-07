/**
 * V6: Audit Console – bilingual
 * HTML IDs: #audit-refresh, #audit-queue-list, #audit-action-confirm,
 *           #audit-action-reject, #audit-action-dispute, #audit-detail-panel
 */
import { api, $, html, el, confClass, confLabelBi, predZh, typeZh,
         fmtNum, toast, t } from '../utils.js';

let initialized = false;
let queue = [];
let currentItem = null;

export async function init() {
  if (initialized) return;
  initialized = true;

  /* Wire controls FIRST */
  const refreshBtn = document.getElementById('audit-refresh');
  const confirmBtn = document.getElementById('audit-action-confirm');
  const rejectBtn  = document.getElementById('audit-action-reject');
  const disputeBtn = document.getElementById('audit-action-dispute');

  if (refreshBtn) refreshBtn.addEventListener('click', loadQueue);
  if (confirmBtn) confirmBtn.addEventListener('click', () => submitAction('confirm'));
  if (rejectBtn)  rejectBtn.addEventListener('click', () => submitAction('reject'));
  if (disputeBtn) disputeBtn.addEventListener('click', () => submitAction('dispute'));

  await loadQueue();
}

async function loadQueue() {
  const listEl = document.getElementById('audit-queue-list');
  if (!listEl) { console.error('[Audit] #audit-queue-list not found'); return; }
  listEl.innerHTML = '<p class="placeholder-text">加载审计队列… Loading…</p>';

  try {
    const data = await api('/api/audit/queue');
    queue = data.items || [];
    renderQueue();
    window.Store.logInteraction('audit_load', queue.length);
  } catch (e) {
    console.error('[Audit] loadQueue error:', e);
    listEl.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    toast('审计队列加载失败 Audit queue load failed', 'error');
  }
}

function renderQueue() {
  const listEl = document.getElementById('audit-queue-list');
  if (!listEl) return;
  listEl.innerHTML = '';

  if (queue.length === 0) {
    listEl.innerHTML = '<p class="placeholder-text">队列为空 Queue empty</p>';
    return;
  }

  const header = el('div', { style: { fontSize: '0.74rem', color: 'var(--text-muted)', marginBottom: '6px', fontWeight: '500' } });
  header.textContent = `共 ${queue.length} 条待审 · ${queue.length} pending`;
  listEl.appendChild(header);

  for (const item of queue) {
    const row = el('div', {
      className: `audit-item ${currentItem && currentItem.id === item.id ? 'active' : ''}`,
      onClick: () => selectAuditItem(item),
    });
    const cLabel = item.confidence >= 0.8 ? 'High' :
                   item.confidence >= 0.5 ? 'Medium' :
                   item.confidence >= 0.2 ? 'Low' : 'Disputed';
    row.innerHTML = `
      <div style="display:flex;gap:5px;align-items:center">
        <span class="conf-badge ${confClass(cLabel)}" style="font-size:.63rem;padding:1px 5px">
          ${item.confidence.toFixed(2)}
        </span>
        <span style="font-size:.72rem;color:var(--accent-indigo)">${predZh(item.predicate)}</span>
      </div>
      <div style="font-size:.78rem;margin-top:2px">${item.source_label} → ${item.target_label}</div>
      <div style="font-size:.68rem;color:var(--text-muted);margin-top:1px">
        ${item.evidence_count || 0} 条证据 evidence
      </div>
    `;
    listEl.appendChild(row);
  }
}

function selectAuditItem(item) {
  currentItem = item;
  renderQueue();
  renderDetail(item);
  window.Store.logInteraction('audit_select', item.id);
}

function renderDetail(item) {
  const panel = document.getElementById('audit-detail-panel');
  if (!panel) return;
  panel.innerHTML = '';

  if (!item) {
    panel.innerHTML = '<p class="placeholder-text">← 选择一条记录 Select an item</p>';
    return;
  }

  panel.innerHTML = `
    <h4 style="font-family:var(--font-serif);margin-bottom:10px">
      审计详情 <small style="font-weight:400;font-size:.7rem;color:var(--text-muted)">Audit Detail</small>
    </h4>
    <div style="margin-bottom:14px">
      <div class="detail-row">
        <span class="detail-label">关系 Relation</span>
        <span class="detail-value">${item.source_label} → ${item.target_label}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">谓词 Predicate</span>
        <span class="detail-value">${predZh(item.predicate)}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">置信度 Conf.</span>
        <span class="detail-value">${item.confidence.toFixed(3)} (${item.confidence_label || ''})</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">证据数 Evidence</span>
        <span class="detail-value">${item.evidence_count || 0}</span>
      </div>
    </div>
    <h5 style="margin-bottom:6px;font-size:.82rem">证据摘录 <small style="font-weight:400;font-size:.66rem;color:var(--text-muted)">Evidence Excerpts</small></h5>
    <div id="audit-evidence-list" style="max-height:300px;overflow-y:auto">
      <p class="placeholder-text">加载中… Loading…</p>
    </div>
  `;

  loadEvidence(item.id);
}

async function loadEvidence(edgeId) {
  const listEl = document.getElementById('audit-evidence-list');
  if (!listEl) return;

  try {
    const data = await api(`/api/evidence/${encodeURIComponent(edgeId)}`);
    const snippets = data.items || [];
    if (snippets.length === 0) {
      listEl.innerHTML = '<p class="placeholder-text">无证据 No evidence</p>';
      return;
    }
    listEl.innerHTML = '';
    for (const s of snippets.slice(0, 15)) {
      const sn = s.snippet || s;  // API returns {evlink_id, ev_strength, snippet: {...}}
      const card = el('div', { className: 'evidence-card', style: { marginBottom: '5px' } });
      const srcFile = sn.source_filename || '';
      card.innerHTML = `
        <div style="font-size:.76rem">${sn.text_zh || sn.text || '（无文本 No text）'}</div>
        <div style="font-size:.66rem;color:var(--text-muted);margin-top:2px">
          📄 <strong>${srcFile || sn.doc_id || '?'}</strong> · ${sn.page_id || '?'}
          ${s.ev_strength ? ` · 强度 Str: ${s.ev_strength.toFixed(3)}` : ''}
        </div>
      `;
      listEl.appendChild(card);
    }
    if (snippets.length > 15) {
      listEl.appendChild(el('div', { style: { fontSize: '.7rem', color: 'var(--text-muted)', textAlign: 'center', padding: '6px 0' } },
        `还有 ${snippets.length - 15} 条… ${snippets.length - 15} more…`));
    }
  } catch (e) {
    listEl.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    console.error('[Audit] loadEvidence error:', e);
  }
}

async function submitAction(action) {
  if (!currentItem) {
    toast('请先选择一条记录 Select an item first', 'info');
    return;
  }
  const labels = { confirm: '确认 Confirm', reject: '拒绝 Reject', dispute: '争议 Dispute' };
  try {
    await api('/api/audit/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        item_type: currentItem.type || 'edge',
        item_id: currentItem.id,
        action,
        reason: `Audit: ${action}`,
        reviewer: 'anonymous',
      }),
    });
    toast(`${labels[action]} 已提交 Submitted`, 'success');
    window.Store.logInteraction('audit_action', `${currentItem.id}:${action}`);
    queue = queue.filter(q => q.id !== currentItem.id);
    currentItem = null;
    renderQueue();
    const panel = document.getElementById('audit-detail-panel');
    if (panel) panel.innerHTML = '<p class="placeholder-text">← 选择一条记录 Select an item</p>';
  } catch (e) {
    console.error('[Audit] submitAction error:', e);
    toast('操作失败 Action failed', 'error');
  }
}

export default { init };
