/**
 * app.js – Main application controller (bilingual edition)
 */
import Store from './store.js';
import { api, $, $$, fmtNum, toast } from './utils.js';
import evidenceBrowser from './views/evidence-browser.js';
import timeline from './views/timeline.js';
import knowledgeGraph from './views/knowledge-graph.js';
import tveaGallery from './views/tvea-gallery.js';
import comparison from './views/comparison.js';
import auditConsole from './views/audit-console.js';
import efqp from './innovations/efqp.js';
import cpg from './innovations/cpg.js';

const VIEWS = {
  'evidence-browser': evidenceBrowser,
  'timeline':         timeline,
  'knowledge-graph':  knowledgeGraph,
  'tvea-gallery':     tveaGallery,
  'comparison':       comparison,
  'audit-console':    auditConsole,
};

const viewInited = new Set();

async function boot() {
  console.log('[Step2] Booting visual analytics system…');
  const badge = $('#dataset-badge');
  badge.textContent = '加载中… Loading…';

  try {
    const [graph, stats] = await Promise.all([
      api('/api/graph'),
      api('/api/graph/stats'),
    ]);
    Store.graph = graph;
    Store.stats = stats;

    badge.textContent = `${fmtNum(stats.total_nodes)} 实体 Entities · ${fmtNum(stats.total_edges)} 关系 Relations · ${fmtNum(stats.total_snippets)} 片段 Snippets`;

    console.log('[Step2] Data loaded:', {
      nodes: graph.nodes.length,
      edges: graph.edges.length,
      snippets: stats.total_snippets,
      visual: stats.total_visual,
    });

    // Initialize innovations (always-on)
    await efqp.init();
    await cpg.init();

    // Initialize default view
    await switchView('evidence-browser');

    toast('系统加载完成 System loaded', 'success');
  } catch (e) {
    console.error('[Step2] Boot failed:', e);
    badge.textContent = '加载失败 Load Failed';
    toast(`数据加载失败 Data load failed: ${e.message}`, 'error', 5000);
  }
}

async function switchView(viewName) {
  $$('.nav-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.view === viewName);
  });
  $$('.view').forEach(section => {
    section.classList.toggle('active', section.id === `view-${viewName}`);
  });
  if (!viewInited.has(viewName) && VIEWS[viewName]) {
    viewInited.add(viewName);
    try {
      await VIEWS[viewName].init();
    } catch (e) {
      console.error(`[Step2] View init failed: ${viewName}`, e);
      toast(`视图初始化失败 View init failed: ${viewName}`, 'error');
    }
  }
  Store.logInteraction('switch-view', viewName);
}

document.addEventListener('DOMContentLoaded', () => {
  $$('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  boot();
});
