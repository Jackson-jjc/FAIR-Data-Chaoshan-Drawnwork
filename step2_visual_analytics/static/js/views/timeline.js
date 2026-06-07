/**
 * V2: Timeline – Year-mention density chart with historical era bands
 * Shows how frequently each year appears in the source documents,
 * revealing the documentary focus across Chaoshan drawnwork history.
 */
import { api, $, html, el, fmtNum, toast, t } from '../utils.js';

let initialized = false;

export async function init() {
  if (initialized) return;
  initialized = true;

  if (typeof d3 === 'undefined') {
    $('#tl-chart').innerHTML = '<div class="placeholder-text">D3.js 未加载<br><small>D3.js not loaded</small></div>';
    return;
  }

  try {
    const data = await api('/api/timeline');
    renderTimeline(data);
  } catch (e) {
    console.error('[Timeline] init error:', e);
    toast('加载时间线数据失败 Timeline load failed', 'error');
  }
}

function renderTimeline(data) {
  const { years, eras, total_mentions } = data;
  if (!years || years.length === 0) {
    $('#tl-chart').innerHTML = '<div class="placeholder-text">暂无时间数据</div>';
    return;
  }

  /* ── Era sidebar ── */
  renderEras(eras, years);

  /* ── Main chart ── */
  const container = document.getElementById('tl-chart');
  const svg = d3.select('#tl-svg');
  svg.selectAll('*').remove();

  const width = container.clientWidth - 16 || 800;
  const height = Math.max(420, container.clientHeight - 16);
  svg.attr('viewBox', `0 0 ${width} ${height}`);

  const margin = { top: 55, right: 30, bottom: 50, left: 55 };
  const innerW = width - margin.left - margin.right;
  const innerH = height - margin.top - margin.bottom;

  const g = svg.append('g').attr('transform', `translate(${margin.left},${margin.top})`);

  const yearMin = d3.min(years, d => d.year);
  const yearMax = d3.max(years, d => d.year);

  const x = d3.scaleLinear()
    .domain([yearMin - 2, yearMax + 2])
    .range([0, innerW]);

  const maxCount = d3.max(years, d => d.count);
  const y = d3.scaleLinear()
    .domain([0, maxCount * 1.1])
    .range([innerH, 0]);

  /* ── Era background bands ── */
  for (const era of eras) {
    const x0 = Math.max(x(era.start), 0);
    const x1 = Math.min(x(era.end + 1), innerW);
    if (x1 <= x0) continue;
    g.append('rect')
      .attr('x', x0).attr('y', 0)
      .attr('width', x1 - x0).attr('height', innerH)
      .attr('fill', era.color).attr('opacity', 0.07)
      .attr('rx', 2);
    // Era label at top
    const cx = (x0 + x1) / 2;
    g.append('text')
      .attr('x', cx).attr('y', -8)
      .attr('text-anchor', 'middle')
      .style('font-size', (x1 - x0) > 60 ? '8px' : '6px')
      .style('fill', era.color)
      .style('font-weight', '600')
      .style('opacity', 0.85)
      .text(era.label_zh);
  }

  /* ── Axes ── */
  const xAxis = d3.axisBottom(x)
    .tickFormat(d3.format('d'))
    .ticks(Math.min(years.length, 20));
  g.append('g')
    .attr('transform', `translate(0,${innerH})`)
    .call(xAxis)
    .selectAll('text')
    .style('font-size', '10px')
    .attr('transform', 'rotate(-30)')
    .attr('text-anchor', 'end');

  g.append('g')
    .call(d3.axisLeft(y).ticks(6))
    .selectAll('text')
    .style('font-size', '10px');

  /* ── Grid lines ── */
  g.append('g').attr('class', 'grid')
    .call(d3.axisLeft(y).ticks(6).tickSize(-innerW).tickFormat(''))
    .selectAll('line')
    .attr('stroke', '#ddd').attr('stroke-dasharray', '2,3');
  g.selectAll('.grid .domain').remove();

  /* ── Area fill ── */
  const area = d3.area()
    .x(d => x(d.year))
    .y0(innerH)
    .y1(d => y(d.count))
    .curve(d3.curveMonotoneX);

  const areaGrad = svg.append('defs').append('linearGradient')
    .attr('id', 'tl-area-grad')
    .attr('x1', '0').attr('y1', '0').attr('x2', '0').attr('y2', '1');
  areaGrad.append('stop').attr('offset', '0%').attr('stop-color', '#6A7FC1').attr('stop-opacity', 0.35);
  areaGrad.append('stop').attr('offset', '100%').attr('stop-color', '#6A7FC1').attr('stop-opacity', 0.03);

  g.append('path')
    .datum(years)
    .attr('fill', 'url(#tl-area-grad)')
    .attr('d', area);

  /* ── Line ── */
  const line = d3.line()
    .x(d => x(d.year))
    .y(d => y(d.count))
    .curve(d3.curveMonotoneX);

  g.append('path')
    .datum(years)
    .attr('fill', 'none')
    .attr('stroke', '#3B4F8A')
    .attr('stroke-width', 2)
    .attr('d', line);

  /* ── Dots (interactive) ── */
  const dots = g.selectAll('.tl-dot')
    .data(years).join('circle')
    .attr('class', 'tl-dot')
    .attr('cx', d => x(d.year))
    .attr('cy', d => y(d.count))
    .attr('r', d => d.count >= maxCount * 0.5 ? 4.5 : 3)
    .attr('fill', d => {
      const era = eras.find(e => d.year >= e.start && d.year <= e.end);
      return era ? era.color : '#3B4F8A';
    })
    .attr('stroke', '#fff')
    .attr('stroke-width', 1.5)
    .style('cursor', 'pointer');

  /* ── Tooltip ── */
  const tooltip = d3.select(container).append('div')
    .style('position', 'absolute')
    .style('pointer-events', 'none')
    .style('background', 'rgba(255,255,255,0.95)')
    .style('border', '1px solid var(--border)')
    .style('border-radius', '6px')
    .style('padding', '8px 12px')
    .style('font-size', '0.78rem')
    .style('box-shadow', '0 4px 12px rgba(0,0,0,0.12)')
    .style('display', 'none')
    .style('z-index', '10');

  dots.on('mouseenter', function (event, d) {
    d3.select(this).transition().duration(100).attr('r', 7);
    const era = eras.find(e => d.year >= e.start && d.year <= e.end);
    let tip = `<strong>${d.year} 年</strong> · ${d.count} 条文献提及<br>`;
    if (era) tip += `<span style="color:${era.color}">${era.label_zh} ${era.label_en}</span><br>`;
    if (d.sample_snippets && d.sample_snippets.length > 0) {
      tip += '<div style="margin-top:4px;border-top:1px solid #eee;padding-top:4px">';
      for (const s of d.sample_snippets) {
        tip += `<div style="font-size:.7rem;margin-bottom:3px;color:#555">"${s.text_zh}"</div>`;
        if (s.source_filename) tip += `<div style="font-size:.62rem;color:#999;margin-bottom:4px">📄 ${s.source_filename}</div>`;
      }
      tip += '</div>';
    }
    tooltip.html(tip).style('display', 'block');
    const rect = container.getBoundingClientRect();
    tooltip.style('left', (event.clientX - rect.left + 15) + 'px')
           .style('top', (event.clientY - rect.top - 10) + 'px');
  }).on('mousemove', function (event) {
    const rect = container.getBoundingClientRect();
    tooltip.style('left', (event.clientX - rect.left + 15) + 'px')
           .style('top', (event.clientY - rect.top - 10) + 'px');
  }).on('mouseleave', function (event, d) {
    d3.select(this).transition().duration(150).attr('r', d.count >= maxCount * 0.5 ? 4.5 : 3);
    tooltip.style('display', 'none');
  });

  /* ── Click: load detail ── */
  dots.on('click', (event, d) => {
    event.stopPropagation();
    dots.classed('selected', false).attr('stroke', '#fff');
    d3.select(event.currentTarget).classed('selected', true)
      .attr('stroke', '#E74C3C').attr('r', 8);
    loadYearDetail(d.year);
  });

  /* ── Peak annotations ── */
  const peaks = years.filter(d => d.count >= maxCount * 0.6).sort((a, b) => b.count - a.count).slice(0, 5);
  for (const pk of peaks) {
    g.append('text')
      .attr('x', x(pk.year))
      .attr('y', y(pk.count) - 10)
      .attr('text-anchor', 'middle')
      .style('font-size', '8px')
      .style('fill', '#333')
      .style('font-weight', '600')
      .text(`${pk.year}`);
  }

  /* ── Title ── */
  svg.append('text')
    .attr('x', width / 2).attr('y', 22)
    .attr('text-anchor', 'middle')
    .style('font-family', 'var(--font-serif)')
    .style('font-size', '14px')
    .style('fill', 'var(--text-primary)')
    .text(`文献年份密度图 Documentary Year-Mention Density (${fmtNum(total_mentions)} 条提及 mentions)`);

  /* ── Y axis label ── */
  g.append('text')
    .attr('transform', 'rotate(-90)')
    .attr('y', -42).attr('x', -innerH / 2)
    .attr('text-anchor', 'middle')
    .style('font-size', '10px')
    .style('fill', 'var(--text-muted)')
    .text('提及次数 Mention Count');

  /* ── Detail placeholder ── */
  const detail = $('#tl-detail');
  detail.innerHTML = `
    <div class="placeholder-text">
      <div style="font-size:1.5rem;margin-bottom:8px">📊</div>
      点击年份圆点查看该年详细文献记录<br>
      <small>Click a year dot to view documentary excerpts</small><br>
      <div style="margin-top:12px;font-size:0.75rem;color:var(--text-muted)">
        共 ${fmtNum(total_mentions)} 条年份提及，覆盖 ${yearMin}–${yearMax} 年
      </div>
    </div>`;
}

function renderEras(eras, years) {
  const container = $('#tl-periods');
  container.innerHTML = '<h3 style="margin-bottom:8px;font-size:0.88rem;">历史时期 <small>Historical Eras</small></h3>';

  for (const era of eras) {
    const yearData = years.filter(y => y.year >= era.start && y.year <= era.end);
    const totalMentions = yearData.reduce((s, y) => s + y.count, 0);
    const peakYear = yearData.length > 0 ? yearData.reduce((a, b) => a.count > b.count ? a : b) : null;

    const item = el('div', {
      className: 'period-item',
      style: { borderLeft: `3px solid ${era.color}`, paddingLeft: '10px' },
      onClick: () => {
        document.querySelectorAll('.period-item').forEach(e => e.classList.remove('selected'));
        item.classList.add('selected');
        showEraDetail(era, yearData);
      },
    });
    item.innerHTML = `
      <div style="font-weight:600;font-size:0.85rem;color:${era.color}">${era.label_zh}</div>
      <div style="font-size:0.7rem;color:var(--text-muted)">${era.label_en}</div>
      <div style="font-size:0.72rem;margin-top:3px">${era.start}–${era.end}</div>
      <div style="font-size:0.68rem;color:var(--text-muted);margin-top:2px">
        ${fmtNum(totalMentions)} 条提及
        ${peakYear ? ` · 峰值 ${peakYear.year}(${peakYear.count})` : ''}
      </div>
    `;
    container.appendChild(item);
  }

  container.insertAdjacentHTML('beforeend',
    `<div style="margin-top:10px;font-size:0.7rem;color:var(--text-muted)">
      点击时期查看概要，或点击图表上的圆点查看具体年份
    </div>`);
}

function showEraDetail(era, yearData) {
  const detail = $('#tl-detail');
  detail.innerHTML = '';

  const totalMentions = yearData.reduce((s, y) => s + y.count, 0);
  const peakYear = yearData.length > 0 ? yearData.reduce((a, b) => a.count > b.count ? a : b) : null;

  const header = el('div', {});
  header.innerHTML = `
    <h3 style="font-family:var(--font-serif);color:${era.color}">${era.label_zh}</h3>
    <div style="font-size:0.82rem;color:var(--text-secondary);margin:6px 0">
      ${era.label_en} · ${era.start}–${era.end}
    </div>
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin:10px 0">
      <div style="background:var(--bg-alt);padding:8px 14px;border-radius:6px;text-align:center">
        <div style="font-size:1.2rem;font-weight:700;color:${era.color}">${fmtNum(totalMentions)}</div>
        <div style="font-size:0.68rem;color:var(--text-muted)">文献提及 Mentions</div>
      </div>
      <div style="background:var(--bg-alt);padding:8px 14px;border-radius:6px;text-align:center">
        <div style="font-size:1.2rem;font-weight:700;color:${era.color}">${yearData.length}</div>
        <div style="font-size:0.68rem;color:var(--text-muted)">年份覆盖 Years</div>
      </div>
      ${peakYear ? `
      <div style="background:var(--bg-alt);padding:8px 14px;border-radius:6px;text-align:center">
        <div style="font-size:1.2rem;font-weight:700;color:${era.color}">${peakYear.year}</div>
        <div style="font-size:0.68rem;color:var(--text-muted)">峰值年 Peak Year</div>
      </div>` : ''}
    </div>
  `;
  detail.appendChild(header);

  // Top years in this era
  if (yearData.length > 0) {
    const topYears = [...yearData].sort((a, b) => b.count - a.count).slice(0, 8);
    const yearList = el('div', { style: { marginTop: '12px' } });
    yearList.innerHTML = '<h4 style="font-size:0.82rem;margin-bottom:8px">该时期高频年份 <small>Top Years</small></h4>';
    for (const yd of topYears) {
      const row = el('div', {
        style: {
          padding: '6px 10px', marginBottom: '3px', fontSize: '0.8rem',
          border: '1px solid var(--border-soft)', borderRadius: '4px',
          cursor: 'pointer', background: 'var(--bg-primary)',
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        },
        onClick: () => loadYearDetail(yd.year),
      });
      // Mini bar
      const pct = (yd.count / (peakYear ? peakYear.count : 1)) * 100;
      row.innerHTML = `
        <span><strong>${yd.year}</strong> 年</span>
        <div style="flex:1;margin:0 10px;height:6px;background:#eee;border-radius:3px;overflow:hidden">
          <div style="width:${pct}%;height:100%;background:${era.color};border-radius:3px"></div>
        </div>
        <span style="font-size:0.75rem;color:var(--text-muted)">${yd.count} 条</span>
      `;
      yearList.appendChild(row);
    }
    detail.appendChild(yearList);
  }

  // Show sample snippets from peak year
  if (peakYear && peakYear.sample_snippets && peakYear.sample_snippets.length > 0) {
    const samplesDiv = el('div', { style: { marginTop: '14px' } });
    samplesDiv.innerHTML = `<h4 style="font-size:0.82rem;margin-bottom:8px">
      ${peakYear.year} 年文献摘录 <small>Excerpts from Peak Year</small>
    </h4>`;
    for (const s of peakYear.sample_snippets) {
      const card = el('div', {
        style: {
          padding: '8px', marginBottom: '6px', fontSize: '0.78rem',
          background: 'var(--bg-alt)', borderRadius: '4px', borderLeft: `3px solid ${era.color}`,
        },
      });
      card.innerHTML = `
        <div style="color:#444">"${s.text_zh}"</div>
        ${s.source_filename ? `<div style="font-size:0.68rem;color:var(--text-muted);margin-top:3px">📄 ${s.source_filename}</div>` : ''}
      `;
      samplesDiv.appendChild(card);
    }
    detail.appendChild(samplesDiv);
  }
}

async function loadYearDetail(year) {
  const detail = $('#tl-detail');
  detail.innerHTML = '<p style="color:var(--text-muted)">加载 ' + year + ' 年数据… Loading…</p>';

  try {
    const data = await api(`/api/timeline/year/${year}?limit=30`);
    detail.innerHTML = '';

    const header = el('div', {});
    header.innerHTML = `
      <h3 style="font-family:var(--font-serif)">${year} 年</h3>
      <div style="font-size:0.82rem;color:var(--text-secondary);margin:6px 0">
        共 ${fmtNum(data.count)} 条文献提及此年份
      </div>
    `;
    detail.appendChild(header);

    if (data.snippets && data.snippets.length > 0) {
      // Group by source file
      const byDoc = {};
      for (const s of data.snippets) {
        const key = s.source_filename || s.doc_id || 'unknown';
        if (!byDoc[key]) byDoc[key] = [];
        byDoc[key].push(s);
      }

      for (const [docName, snippets] of Object.entries(byDoc)) {
        const docDiv = el('div', { style: { marginBottom: '12px' } });
        docDiv.innerHTML = `
          <div style="font-size:0.78rem;font-weight:600;color:var(--accent-indigo);margin-bottom:4px;word-break:break-all">
            📄 ${docName}
            <span style="font-weight:400;color:var(--text-muted);font-size:0.68rem">(${snippets.length} 条)</span>
          </div>
        `;
        for (const s of snippets.slice(0, 5)) {
          const card = el('div', {
            style: {
              padding: '6px 10px', marginBottom: '4px', fontSize: '0.78rem',
              background: 'var(--bg-alt)', borderRadius: '4px',
              borderLeft: '2px solid var(--accent-indigo)',
            },
          });
          // Highlight the year in text
          const highlighted = (s.text_zh || '').replace(
            new RegExp(`(${year})`, 'g'),
            '<mark style="background:#FFEAA7;padding:0 2px;border-radius:2px">$1</mark>'
          );
          card.innerHTML = `
            <div>${highlighted}</div>
            <div style="font-size:0.66rem;color:var(--text-muted);margin-top:2px">${s.snippet_id} · ${s.page_id || ''}</div>
          `;
          docDiv.appendChild(card);
        }
        if (snippets.length > 5) {
          docDiv.insertAdjacentHTML('beforeend',
            `<div style="font-size:0.7rem;color:var(--text-muted);text-align:center;padding:4px">…还有 ${snippets.length - 5} 条 ${snippets.length - 5} more…</div>`);
        }
        detail.appendChild(docDiv);
      }
    } else {
      detail.innerHTML += '<p class="placeholder-text">暂无文献摘录<br><small>No excerpts found</small></p>';
    }
  } catch (e) {
    detail.innerHTML = '<p class="placeholder-text">加载失败 Load failed</p>';
    console.error('[Timeline] loadYearDetail error:', e);
  }
}

export default { init };
