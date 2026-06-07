/**
 * store.js – Shared reactive data store
 * Central state management for linked brushing across views
 */

const Store = {
  // ── Data (loaded from API) ──
  graph: null,
  stats: null,

  // ── Selection state ──
  selectedNodeId: null,
  selectedEdgeId: null,
  hoveredNodeId: null,
  hoveredEdgeId: null,
  highlightedNodeIds: new Set(),

  // ── Filters ──
  minConfidence: 0,
  activePredicate: '',
  activeEntityType: '',

  // ── Citation pack ──
  citationEdges: new Set(),

  // ── Session ──
  sessionId: 'S_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),

  // ── Listeners ──
  _listeners: {},

  on(event, fn) {
    if (!this._listeners[event]) this._listeners[event] = [];
    this._listeners[event].push(fn);
  },

  off(event, fn) {
    if (!this._listeners[event]) return;
    this._listeners[event] = this._listeners[event].filter(f => f !== fn);
  },

  emit(event, data) {
    const fns = this._listeners[event] || [];
    for (const fn of fns) {
      try { fn(data); } catch (e) { console.error(`[Store] event=${event}`, e); }
    }
  },

  // ── Actions ──
  selectNode(nodeId) {
    this.selectedNodeId = nodeId;
    this.selectedEdgeId = null;
    this.emit('node-selected', nodeId);
    this.logInteraction('select-node', nodeId);
  },

  selectEdge(edgeId) {
    this.selectedEdgeId = edgeId;
    this.emit('edge-selected', edgeId);
    this.logInteraction('select-edge', edgeId);
  },

  hoverNode(nodeId) {
    this.hoveredNodeId = nodeId;
    this.emit('node-hovered', nodeId);
  },

  hoverEdge(edgeId) {
    this.hoveredEdgeId = edgeId;
    this.emit('edge-hovered', edgeId);
  },

  setFilter(key, value) {
    this[key] = value;
    this.emit('filter-changed', { key, value });
  },

  toggleCitationEdge(edgeId) {
    if (this.citationEdges.has(edgeId)) {
      this.citationEdges.delete(edgeId);
    } else {
      this.citationEdges.add(edgeId);
    }
    this.emit('citation-changed', [...this.citationEdges]);
  },

  // ── Helpers ──
  getNode(id) {
    if (!this.graph) return null;
    return this.graph.nodes.find(n => n.id === id) || null;
  },

  getEdge(id) {
    if (!this.graph) return null;
    return this.graph.edges.find(e => e.id === id) || null;
  },

  getConnectedEdges(nodeId) {
    if (!this.graph) return [];
    return this.graph.edges.filter(e =>
      e.source === nodeId || e.target === nodeId ||
      (e.source && e.source.id === nodeId) || (e.target && e.target.id === nodeId)
    );
  },

  // ── API interaction logging ──
  async logInteraction(action, targetId) {
    try {
      await fetch('/api/log', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: this.sessionId,
          action,
          view: document.querySelector('.view.active')?.id || 'unknown',
          target_id: targetId,
        }),
      });
    } catch (e) { /* silent */ }
  },
};

// Make globally available
window.Store = Store;

export default Store;
