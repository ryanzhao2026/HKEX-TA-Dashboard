/* HKEX TA Dashboard - static front end.
   Replaces the notebook's ipywidgets UI: same screener table, filters and
   indicator dashboard, drawn on a plain <canvas>. No dependencies. */

const state = {
  data: null,
  period: '2y',
  sector: 'ALL',
  filter: 'actionable',
  style: 'candle',
  horizon: '10',
  ticker: null,
  chart: null,
  sort: { key: 'Score', dir: -1 },
};

const $ = (id) => document.getElementById(id);

/* ---------------- formatting helpers ---------------- */
const fmt = (v, nd = 2) => (v === null || v === undefined || Number.isNaN(v)) ? '-' : Number(v).toFixed(nd);
const pct = (v, nd = 2) => (v === null || v === undefined) ? '-' : (v >= 0 ? '+' : '') + Number(v).toFixed(nd) + '%';
const signed = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';

/* ---------------- data loading ---------------- */
async function loadData() {
  const res = await fetch('data/summary.json', { cache: 'no-store' });
  if (!res.ok) throw new Error('summary.json ' + res.status);
  state.data = await res.json();

  const periods = state.data.periods || ['2y'];
  state.period = state.data.default_period || periods[0];

  const sel = $('periodSel');
  sel.innerHTML = periods.map(p => {
    const label = { '1y': '1 年', '2y': '2 年', '5y': '5 年' }[p] || p;
    return `<option value="${p}"${p === state.period ? ' selected' : ''}>${label}</option>`;
  }).join('');

  buildSectorSelect();
  buildSectorTabs();
  renderMeta();
  render();
}

function currentRows() {
  const block = state.data && state.data.by_period[state.period];
  return block ? block.rows : [];
}

function renderMeta() {
  const d = state.data;
  const active = state.data.by_period[state.period];
  $('buildMeta').textContent =
    `${active ? active.count : 0} / ${d.universe_size} 个品种 · 数据 ${d.generated}`;
  $('footMeta').textContent =
    `生成 ${d.generated} · 覆盖 ${d.available}/${d.universe_size} · 规则 ${d.rules.length} 条 · ${state.period} 窗口`;
}

/* ---------------- sector controls ---------------- */
function sectors() {
  const block = state.data.by_period[state.period];
  return block ? block.sectors : [];
}

function buildSectorSelect() {
  const sel = $('sectorSel');
  sel.innerHTML = '<option value="ALL">全部板块</option>' +
    sectors().map(s => `<option value="${s.key}">${s.label}</option>`).join('');
  sel.value = state.sector;
}

function scoreTone(score) {
  const span = 12;
  const r = Math.max(-1, Math.min(1, score / span));
  if (r > 0.55) return '强烈看多';
  if (r > 0.15) return '偏多';
  if (r < -0.55) return '强烈看空';
  if (r < -0.15) return '偏空';
  return '中性';
}

function buildSectorTabs() {
  const nav = $('sectorTabs');
  const rows = currentRows();
  const totalScore = rows.reduce((a, r) => a + (r.Score || 0), 0);
  const list = [{ key: 'ALL', label: '全部', count: rows.length, score: totalScore }, ...sectors()];

  nav.innerHTML = list.map(s => {
    const on = s.key === state.sector ? ' on' : '';
    const tone = s.score > 0 ? 'pos' : s.score < 0 ? 'neg' : '';
    return `<button class="tab${on}" data-sector="${s.key}">
      <span class="tname">${s.label}</span>
      <span class="tscore ${tone}">${s.score > 0 ? '+' : ''}${s.score}</span>
      <span class="tmeta">${s.count} 只 · ${scoreTone(s.score)}</span>
    </button>`;
  }).join('');

  nav.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => {
      state.sector = btn.dataset.sector;
      $('sectorSel').value = state.sector;
      buildSectorTabs();
      render();
    });
  });
}

/* ---------------- filtering + table ---------------- */
function passesFilter(r, f) {
  switch (f) {
    case 'actionable': return Math.abs(r.Score) >= 2;
    case 'nw': return r['NW Signal'] !== '-';
    case 'td': return Math.abs(r['TD Setup']) === 8 || Math.abs(r['TD Setup']) === 9
                    || Math.abs(r['TD CD']) === 12 || Math.abs(r['TD CD']) === 13;
    case 'ft_os': return r['FT Daily'] < 25 && r['FT Weekly'] < 25;
    case 'ft_ob': return r['FT Daily'] > 75 && r['FT Weekly'] > 75;
    case 'rsi': return r['RSI'] < 30 || r['RSI'] > 70;
    default: return true;
  }
}

function visibleRows() {
  let rows = currentRows();
  if (state.sector !== 'ALL') rows = rows.filter(r => r.Sector === state.sector);
  if (state.filter !== 'all') rows = rows.filter(r => passesFilter(r, state.filter));

  const { key, dir } = state.sort;
  return rows.slice().sort((a, b) => {
    const av = a[key], bv = b[key];
    if (typeof av === 'string' || typeof bv === 'string') {
      return String(av).localeCompare(String(bv)) * dir;
    }
    return ((av ?? -1e9) - (bv ?? -1e9)) * dir;
  });
}

function tdCell(v) {
  if (v === -9 || v === -13) return `<td class="num pos strong">${v}</td>`;
  if (v === 9 || v === 13) return `<td class="num neg strong">${v}</td>`;
  return `<td class="num">${v === 0 ? '-' : v}</td>`;
}

function render() {
  const rows = visibleRows();
  const body = $('screenerBody');

  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="16" class="empty">当前筛选下没有符合的股票。</td></tr>`;
  } else {
    body.innerHTML = rows.map(r => {
      const on = r.Ticker === state.ticker ? ' class="sel"' : '';
      const nw = r['NW Signal'] === 'BUY' ? '<span class="pill buy">BUY</span>'
               : r['NW Signal'] === 'SELL' ? '<span class="pill sell">SELL</span>'
               : '<span class="muted">-</span>';
      return `<tr${on} data-ticker="${r.Ticker}" data-sector="${r.Sector}">
        <td class="sectorcell">${r.Sector}</td>
        <td class="tick">${r.Ticker}</td>
        <td class="num">${fmt(r.Close, r.Close < 1 ? 3 : 2)}</td>
        <td class="num ${signed(r['1D %'])}">${pct(r['1D %'])}</td>
        <td class="num ${signed(r.Score)} strong">${r.Score > 0 ? '+' : ''}${r.Score}</td>
        <td>${nw}</td>
        ${tdCell(r['TD Setup'])}
        ${tdCell(r['TD CD'])}
        <td class="num">${r['TDST Sup %'] === null ? '-' : pct(r['TDST Sup %'], 1)}</td>
        <td class="num">${r['TDST Res %'] === null ? '-' : pct(r['TDST Res %'], 1)}</td>
        <td class="num">${fmt(r['FT Daily'], 1)}</td>
        <td class="${r.FT_D === '↑' ? 'pos' : 'neg'}">${r.FT_D}</td>
        <td class="num">${fmt(r['FT Weekly'], 1)}</td>
        <td class="${r.FT_W === '↑' ? 'pos' : 'neg'}">${r.FT_W}</td>
        <td class="num">${fmt(r.RSI, 1)}</td>
        <td class="num ${signed(r['MACD Hist'])}">${fmt(r['MACD Hist'], 3)}</td>
      </tr>`;
    }).join('');
  }

  $('tableHint').textContent =
    `显示 ${rows.length} / ${currentRows().length} 只 · ${state.sector === 'ALL' ? '全部板块' : state.sector} · ` +
    `筛选：${$('filterSel').selectedOptions[0].textContent}`;

  body.querySelectorAll('tr[data-ticker]').forEach(tr => {
    tr.addEventListener('click', () => openTicker(tr.dataset.ticker));
  });

  renderMeta();
  if (state.ticker && rows.some(r => r.Ticker === state.ticker)) {
    // keep the open detail view in sync with the active period
    if (state.chart && state.chart.ticker === state.ticker && state.chart.period !== state.period) {
      openTicker(state.ticker);
    }
  }
}

/* ---------------- detail pane ---------------- */
async function openTicker(ticker) {
  state.ticker = ticker;
  document.querySelectorAll('#screenerBody tr').forEach(tr =>
    tr.classList.toggle('sel', tr.dataset.ticker === ticker));

  $('detail').hidden = false;
  $('detailTitle').textContent = ticker + ' · ' + (state.data.by_period[state.period]
    .rows.find(r => r.Ticker === ticker)?.Sector || '');

  const url = `data/charts/${state.period}/${ticker}.json`;
  try {
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(url + ' ' + res.status);
    const payload = await res.json();
    state.chart = { ...payload, period: state.period };
    $('detail').scrollIntoView({ behavior: 'smooth', block: 'start' });
    drawChart();
    renderStats();
  } catch (err) {
    $('detailTitle').textContent = ticker + ' · 图表数据缺失';
    console.error(err);
  }
}

function renderStats() {
  const c = state.chart;
  if (!c) return;
  const hz = state.horizon;
  $('hznLabel').textContent = hz;
  const rows = (c.stats && c.stats[hz]) || [];

  $('statsBody').innerHTML = rows.map(r => {
    const wr = r['Win Rate %'];
    const cls = wr === null ? '' : wr >= 60 ? 'pos' : wr <= 40 ? 'neg' : '';
    const dirCls = r.Side === 'BUY' ? 'pos' : 'neg';
    return `<tr>
      <td>${r.Signal}</td>
      <td class="${dirCls}">${r.Side}</td>
      <td class="num">${r.Occurrences}</td>
      <td class="num ${cls} strong">${wr === null ? '-' : wr.toFixed(1) + '%'}</td>
      <td class="num ${signed(r['Median ' + hz + 'D %'])}">${pct(r['Median ' + hz + 'D %'])}</td>
      <td class="num ${signed(r['Mean ' + hz + 'D %'])}">${pct(r['Mean ' + hz + 'D %'])}</td>
    </tr>`;
  }).join('') || `<tr><td colspan="6" class="empty">该周期内没有信号样本。</td></tr>`;
}

/* ---------------- canvas chart ---------------- */
const flags = () => ({
  dpc: $('cbDpc').checked,
  nw: $('cbNw').checked,
  ft: $('cbFt').checked,
  rsi: $('cbRsi').checked,
  macd: $('cbMacd').checked,
});

function panelsFor(f) {
  const p = [{ id: 'price', ratio: 4 }];
  if (f.nw) p.push({ id: 'nw', ratio: 1, label: 'NW 振荡' });
  if (f.ft) p.push({ id: 'ft', ratio: 1, label: 'FT' });
  if (f.rsi) p.push({ id: 'rsi', ratio: 1, label: 'RSI' });
  if (f.macd) p.push({ id: 'macd', ratio: 1, label: 'MACD' });
  return p;
}

function drawChart() {
  const c = state.chart;
  if (!c) return;

  const canvas = $('chart');
  const f = flags();
  const panels = panelsFor(f);
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.parentElement.clientWidth;
  const panelH = 90;
  const priceH = 320;
  const gap = 26;
  const cssH = priceH + panels.slice(1).length * (panelH + gap) + 34;

  canvas.style.width = cssW + 'px';
  canvas.style.height = cssH + 'px';
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);

  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  const padL = 8, padR = 62, padT = 16;
  const plotW = cssW - padL - padR;
  const n = c.dates.length;
  if (!n) return;

  // Donchian Predictive Channel projects `pLen` bars beyond the last real bar.
  const proj = (f.dpc && c.dpc_proj && c.dpc_proj.upper && c.dpc_proj.upper.length)
    ? c.dpc_proj : null;
  const pLen = proj ? proj.upper.length - 1 : 0;
  const total = n + pLen;

  const bw = plotW / total;
  const xOf = (i) => padL + i * bw + bw / 2;
  const translate = (i) => xOf(i);

  // y layout
  let yTop = padT;
  const layout = {};
  for (const p of panels) {
    const h = p.id === 'price' ? priceH : panelH;
    layout[p.id] = { top: yTop, height: h, bottom: yTop + h };
    yTop += h + gap;
  }

  // price range
  let lo = Infinity, hi = -Infinity;
  const feed = [c.nw_dy_upper, c.nw_dy_lower, c.nw_wk_upper, c.nw_wk_lower,
                f.dpc ? c.dpc_upper : null, f.dpc ? c.dpc_lower : null,
                f.dpc && proj ? proj.upper : null, f.dpc && proj ? proj.lower : null,
                c.close.map((v, i) => c.ohlc[i] ? c.ohlc[i][1] : v),
                c.close.map((v, i) => c.ohlc[i] ? c.ohlc[i][2] : v)];
  for (const arr of feed) {
    if (!arr) continue;
    for (const v of arr) if (v !== null && Number.isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  }
  const padPrice = (hi - lo) * 0.06 || 1;
  lo -= padPrice; hi += padPrice;
  const py = (v) => layout.price.bottom - ((v - lo) / (hi - lo)) * layout.price.height;

  const seriesY = (id) => {
    let a = Infinity, b = -Infinity;
    const collect = (arr) => { if (!arr) return; for (const v of arr) if (v !== null && Number.isFinite(v)) { a = Math.min(a, v); b = Math.max(b, v); } };
    if (id === 'nw') { collect(c.upper_diff); collect(c.lower_diff); }
    if (id === 'ft') { collect(c.ft_daily); collect(c.ft_weekly); a = Math.min(a, 0); b = Math.max(b, 100); a = 0; b = 100; }
    if (id === 'rsi') { collect(c.rsi); a = 0; b = 100; }
    if (id === 'macd') { collect(c.macd); collect(c.macd_signal); collect(c.macd_hist); }
    if (!Number.isFinite(a) || !Number.isFinite(b)) { a = -1; b = 1; }
    if (id === 'nw') { const m = Math.max(Math.abs(a), Math.abs(b)) || 1; a = -m; b = m; }
    if (b === a) { a -= 1; b += 1; }
    const L = layout[id];
    return (v) => v === null ? null : L.bottom - ((v - a) / (b - a)) * L.height;
  };

  // grid
  ctx.strokeStyle = '#1f2533';
  ctx.lineWidth = 1;
  ctx.font = '10px ui-monospace, monospace';
  ctx.fillStyle = '#7d879b';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  for (let g = 0; g <= 4; g++) {
    const v = lo + (hi - lo) * (g / 4);
    const y = py(v);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke();
    const txt = Math.abs(v) >= 1000 ? v.toFixed(0) : v.toFixed(2);
    ctx.fillText(txt, padL + plotW + 6, y);
  }

  // date ticks
  ctx.textAlign = 'center';
  const step = Math.max(1, Math.floor(total / 8));
  for (let i = 0; i < n; i += step) {
    ctx.fillText(c.dates[i].slice(2), xOf(i), cssH - 12);
  }

  const line = (arr, color, width = 1, dash = null, mapper = py, xShift = 0) => {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash || []);
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      const y = mapper(v);
      if (y === null) { started = false; continue; }
      const x = xOf(i + xShift);
      if (!started) { ctx.moveTo(x, y); started = true; }
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.restore();
  };

  // ---- price panel ----
  const candles = c.ohlc;
  for (let i = 0; i < n; i++) {
    const bar = candles[i];
    if (!bar) continue;
    const [o, h, l, cl] = bar;
    const up = cl >= o;
    const color = up ? '#26a69a' : '#ef5350';
    const x = translate(i);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, py(h));
    ctx.lineTo(x, py(l));
    ctx.stroke();

    const w = Math.max(1.5, bw * 0.62);
    if (state.style === 'candle') {
      const top = py(Math.max(o, cl));
      const bot = py(Math.min(o, cl));
      ctx.fillRect(x - w / 2, top, w, Math.max(1, bot - top));
    } else if (state.style === 'ohlc') {
      ctx.beginPath();
      ctx.moveTo(x - w / 2, py(o)); ctx.lineTo(x, py(o));
      ctx.moveTo(x + w / 2, py(cl)); ctx.lineTo(x, py(cl));
      ctx.stroke();
    }
  }
  if (state.style === 'line') line(c.close, '#58a6ff', 1.6);

  // NW envelopes
  line(c.nw_wk_upper, '#ff4dd2', 1.6);
  line(c.nw_wk_lower, '#22d3ee', 1.6);
  line(c.nw_wk_y, '#e6e6e6', 1, [5, 4]);
  line(c.nw_dy_upper, '#ef5350', 0.9);
  line(c.nw_dy_lower, '#26a69a', 0.9);
  line(c.nw_dy_y, '#f59e0b', 0.9, [2, 3]);

  // Donchian Predictive Channel: bands up to the last bar, then the forecast cone
  if (f.dpc && c.dpc_upper) {
    const mSlope = c.dpc_mid_slope ? (c.dpc_mid_slope[n - 1] ?? 0) : 0;
    const midCol = mSlope >= 0 ? 'rgba(163,230,53,0.85)' : 'rgba(248,113,113,0.85)';

    line(c.dpc_upper, 'rgba(56,189,248,0.7)', 1, [4, 3]);
    line(c.dpc_mid, midCol, 1, [1, 3]);
    line(c.dpc_lower, 'rgba(56,189,248,0.7)', 1, [4, 3]);

    if (proj) {
      // the projected polyline starts on the last real bar (index n - 1)
      line(proj.upper, '#22c55e', 1.6, [6, 4], py, n - 1);
      line(proj.mid, mSlope >= 0 ? '#a3e635' : '#f87171', 1.3, [3, 3], py, n - 1);
      line(proj.lower, '#ef4444', 1.6, [6, 4], py, n - 1);

      // divider between history and forecast
      const xd = xOf(n - 1) + bw / 2;
      ctx.save();
      ctx.strokeStyle = '#2c3444';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(xd, layout.price.top);
      ctx.lineTo(xd, layout.price.bottom);
      ctx.stroke();
      ctx.restore();

      // projected channel extremes at the end of the cone
      const endX = xOf(total - 1);
      const upEnd = proj.upper[proj.upper.length - 1];
      const dnEnd = proj.lower[proj.lower.length - 1];
      ctx.font = 'bold 10px ui-monospace, monospace';
      if (upEnd !== null && Number.isFinite(upEnd)) {
        ctx.fillStyle = '#22c55e';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'bottom';
        ctx.fillText(upEnd.toFixed(upEnd >= 1000 ? 0 : 2), endX, py(upEnd) - 2);
      }
      if (dnEnd !== null && Number.isFinite(dnEnd)) {
        ctx.fillStyle = '#ef4444';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'top';
        ctx.fillText(dnEnd.toFixed(dnEnd >= 1000 ? 0 : 2), endX, py(dnEnd) + 2);
      }
    }
  }

  // TD labels
  ctx.font = 'bold 10px ui-monospace, monospace';
  ctx.textAlign = 'center';
  for (let i = 0; i < n; i++) {
    const bar = candles[i];
    if (!bar) continue;
    const x = translate(i);
    if (c.setup[i] === -9) { ctx.fillStyle = '#4ade80'; ctx.textBaseline = 'top'; ctx.fillText('9', x, py(bar[2]) + 3); }
    else if (c.setup[i] === 9) { ctx.fillStyle = '#4ade80'; ctx.textBaseline = 'bottom'; ctx.fillText('9', x, py(bar[1]) - 3); }
    const prev = i > 0 ? c.countdown[i - 1] : 0;
    if (c.countdown[i] === -13 && prev !== -13) { ctx.fillStyle = '#f87171'; ctx.textBaseline = 'top'; ctx.fillText('13', x, py(bar[2]) + 12); }
    else if (c.countdown[i] === 13 && prev !== 13) { ctx.fillStyle = '#f87171'; ctx.textBaseline = 'bottom'; ctx.fillText('13', x, py(bar[1]) - 12); }
  }

  // ---- sub panels ----
  function panelBase(id, zeroLine) {
    const L = layout[id];
    ctx.strokeStyle = '#1a2030';
    ctx.strokeRect(padL, L.top, plotW, L.height);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillStyle = '#8892a6';
    ctx.font = '10px ui-sans-serif, system-ui, sans-serif';
    ctx.fillText(panels.find(p => p.id === id).label, padL + 4, L.top + 3);
    if (zeroLine) {
      ctx.strokeStyle = '#39404f';
      ctx.beginPath(); ctx.moveTo(padL, zeroLine); ctx.lineTo(padL + plotW, zeroLine); ctx.stroke();
    }
  }

  if (f.nw) {
    const L = layout.nw;
    const zero = L.top + L.height / 2;
    const my = seriesY('nw');
    panelBase('nw', zero);
    for (let i = 0; i < n; i++) {
      const x = translate(i);
      const w = Math.max(1, bw * 0.7);
      const ud = c.upper_diff[i], ld = c.lower_diff[i];
      if (ud !== null) {
        const y = my(ud);
        ctx.fillStyle = 'rgba(239,83,80,0.85)';
        ctx.fillRect(x - w / 2, Math.min(y, zero), w, Math.abs(y - zero));
      }
      if (ld !== null) {
        const y = my(ld);
        ctx.fillStyle = 'rgba(38,166,154,0.85)';
        ctx.fillRect(x - w / 2, Math.min(y, zero), w, Math.abs(y - zero));
      }
    }
  }

  if (f.ft) {
    const L = layout.ft;
    const my = seriesY('ft');
    panelBase('ft', null);
    [20, 50, 80].forEach(v => {
      ctx.strokeStyle = v === 50 ? '#232a39' : '#2c3444';
      ctx.setLineDash([2, 4]);
      ctx.beginPath(); ctx.moveTo(padL, my(v)); ctx.lineTo(padL + plotW, my(v)); ctx.stroke();
      ctx.setLineDash([]);
    });
    line(c.ft_daily, '#a78bfa', 1.3, null, my);
    line(c.ft_weekly, '#fbbf24', 1.6, [4, 3], my);
  }

  if (f.rsi) {
    const L = layout.rsi;
    const my = seriesY('rsi');
    panelBase('rsi', null);
    [30, 70].forEach(v => {
      ctx.strokeStyle = v === 70 ? 'rgba(248,113,113,0.45)' : 'rgba(74,222,128,0.45)';
      ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(padL, my(v)); ctx.lineTo(padL + plotW, my(v)); ctx.stroke();
      ctx.setLineDash([]);
    });
    line(c.rsi, '#c084fc', 1.4, null, my);
  }

  if (f.macd) {
    const L = layout.macd;
    const my = seriesY('macd');
    const zero = my(0);
    panelBase('macd', zero);
    for (let i = 0; i < n; i++) {
      const v = c.macd_hist[i];
      if (v === null) continue;
      const x = translate(i);
      const w = Math.max(1, bw * 0.6);
      const y = my(v);
      ctx.fillStyle = v >= 0 ? 'rgba(38,166,154,0.8)' : 'rgba(239,83,80,0.8)';
      ctx.fillRect(x - w / 2, Math.min(y, zero), w, Math.max(1, Math.abs(y - zero)));
    }
    line(c.macd, '#38bdf8', 1.2, null, my);
    line(c.macd_signal, '#fbbf24', 1.1, null, my);
  }

  // shared bar-centre lookup, defined once per draw (see translate above)

  // last-price tag
  const last = c.close[n - 1];
  if (last !== null && Number.isFinite(last)) {
    const y = py(last);
    ctx.fillStyle = '#58a6ff';
    ctx.fillRect(padL + plotW + 3, y - 8, padR - 6, 16);
    ctx.fillStyle = '#0b0f17';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.font = 'bold 10px ui-monospace, monospace';
    ctx.fillText(last.toFixed(2), padL + plotW + 7, y);
  }
}

/* ---------------- wiring ---------------- */
function bind() {
  $('periodSel').addEventListener('change', (e) => {
    state.period = e.target.value;
    state.ticker = null;
    $('detail').hidden = true;
    buildSectorSelect();
    buildSectorTabs();
    render();
  });

  $('sectorSel').addEventListener('change', (e) => {
    state.sector = e.target.value;
    buildSectorTabs();
    render();
  });

  $('filterSel').addEventListener('change', (e) => { state.filter = e.target.value; render(); });
  $('styleSel').addEventListener('change', (e) => { state.style = e.target.value; drawChart(); });
  $('horizonSel').addEventListener('change', (e) => { state.horizon = e.target.value; renderStats(); });

  ['cbDpc', 'cbNw', 'cbFt', 'cbRsi', 'cbMacd'].forEach(id =>
    $(id).addEventListener('change', () => { if (state.chart) drawChart(); }));

  document.querySelectorAll('#screenerTable thead th').forEach(th => {
    th.addEventListener('click', () => {
      const key = th.dataset.key;
      if (!key) return;
      state.sort = { key, dir: state.sort.key === key ? -state.sort.dir : -1 };
      render();
    });
  });

  let t;
  window.addEventListener('resize', () => {
    clearTimeout(t);
    t = setTimeout(() => { if (state.chart) drawChart(); }, 120);
  });
}

bind();
loadData().catch(err => {
  console.error(err);
  $('buildMeta').textContent = '数据加载失败：' + err.message;
  $('screenerBody').innerHTML =
    '<tr><td colspan="16" class="empty">找不到 data/summary.json —— 请先运行 GitHub Actions 或 <code>python build.py</code>。</td></tr>';
});
