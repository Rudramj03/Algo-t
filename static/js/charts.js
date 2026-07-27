/* Lightweight Charts — data from /api/candles + background candle_update */

// Theme-aware chart options (recomputed on theme change)
function chartTheme() {
  const light = document.body.classList.contains('light-theme');
  return {
    layout: {
      background: { color: light ? '#ffffff' : '#0a0f1a' },
      textColor: light ? '#4a5a72' : '#94a3b8',
    },
    grid: {
      vertLines: { color: light ? 'rgba(30,64,124,0.06)' : 'rgba(148,163,184,0.06)' },
      horzLines: { color: light ? 'rgba(30,64,124,0.06)' : 'rgba(148,163,184,0.06)' },
    },
    crosshair: { mode: 1 },
    rightPriceScale: { borderColor: light ? 'rgba(30,64,124,0.15)' : 'rgba(148,163,184,0.15)' },
    timeScale: {
      borderColor: light ? 'rgba(30,64,124,0.15)' : 'rgba(148,163,184,0.15)',
      timeVisible: true,
      secondsVisible: false,
    },
  };
}
// Repaint all live charts when the theme toggles
document.addEventListener('themechange', () => {
  const opts = chartTheme();
  for (const sym of Object.keys(charts)) {
    if (charts[sym] && charts[sym].chart) charts[sym].chart.applyOptions(opts);
  }
  if (modal.chart) modal.chart.applyOptions(opts);
});

const UP      = '#10b981';
const DOWN    = '#ef4444';
const EMA_CLR = '#f59e0b';

const TF_API = { '5': '5m', '15': '15m', '60': '1h', 'D': '1d', 'W': '1w' };

// Per-symbol state: { chart, cs, es, data, tf }
const charts = {};

// Modal state
let modal = { symbol: null, chart: null, cs: null, es: null };

// ── 7 EMA ────────────────────────────────────────────────────────
function calcEma(candles, period = 7) {
  const k = 2 / (period + 1);
  let prev = null;
  return candles.map(c => {
    prev = prev === null ? c.close : c.close * k + prev * (1 - k);
    return { time: c.time, value: parseFloat(prev.toFixed(2)) };
  });
}

// ── Build a Lightweight Chart in an element ───────────────────────
// Height is left to CSS so the responsive rules actually apply — an inline
// pixel height here used to override the shorter mobile chart size.
function buildChart(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return null;
  el.innerHTML = '';

  const chart = LightweightCharts.createChart(el, {
    ...chartTheme(),
    autoSize: true,
  });

  const cs = chart.addCandlestickSeries({
    upColor: UP, downColor: DOWN,
    borderUpColor: UP, borderDownColor: DOWN,
    wickUpColor: UP, wickDownColor: DOWN,
  });

  const es = chart.addLineSeries({
    color: EMA_CLR, lineWidth: 2,
    priceLineVisible: false, lastValueVisible: false,
  });

  return { chart, cs, es };
}

// ── Load candles from API and render ─────────────────────────────
async function loadCandles(symKey, tf, state) {
  const apiTf = TF_API[tf] || '15m';
  try {
    const res  = await fetch(`/api/candles/${symKey}/${apiTf}`);
    const json = await res.json();
    const data = (json.candles || []).filter(c => c.time > 0);
    if (!data.length) return;
    state.cs.setData(data);
    state.es.setData(calcEma(data));
    state.data = data;
    state.tf   = tf;
    state.chart.timeScale().fitContent();
  } catch (e) {
    console.error(`candles error [${symKey}/${apiTf}]:`, e);
  }
}

// ── Init dashboard charts ─────────────────────────────────────────
function initDashboardCharts() {
  if (typeof LightweightCharts === 'undefined') {
    console.warn('LightweightCharts not loaded');
    return;
  }
  for (const sym of ['nifty', 'sensex']) {
    const lw = buildChart(`${sym}-chart`);
    if (!lw) continue;
    charts[sym] = { ...lw, data: [], tf: '15' };
    loadCandles(sym, '15', charts[sym]);
  }
}

// ── Background candle refresh (every 30s from server) ────────────
if (typeof socket !== 'undefined') {
  socket.on('candle_update', (data) => {
    for (const [sym, candles] of Object.entries(data)) {
      const state = charts[sym];
      if (!state) continue;
      const ok = candles.filter(c => c.time > 0);
      if (!ok.length) continue;
      state.cs.setData(ok);
      state.es.setData(calcEma(ok));
      state.data = ok;
    }
  });
}

// ── Timeframe buttons ─────────────────────────────────────────────
function bindTimeframeButtons() {
  document.querySelectorAll('.tf-btn[data-interval]').forEach(btn => {
    if (btn.classList.contains('modal-tf-btn')) return;
    btn.addEventListener('click', () => {
      const panel = btn.closest('.chart-panel');
      const sym   = btn.dataset.symbol;
      const tf    = btn.dataset.interval;
      panel.querySelectorAll('.tf-btn[data-interval]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      if (charts[sym]) loadCandles(sym, tf, charts[sym]);
    });
  });
}

// ── Maximize modal ────────────────────────────────────────────────
function openModal(sym, name, tf) {
  const el    = document.getElementById('chart-modal');
  const cnt   = document.getElementById('modal-chart-container');

  document.getElementById('modal-title').textContent = name;
  modal.symbol = sym;

  document.querySelectorAll('.modal-tf-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.interval === tf);
  });

  el.classList.add('modal-open');
  document.body.style.overflow = 'hidden';

  requestAnimationFrame(() => {
    cnt.innerHTML = '';
    const lw = buildChart('modal-chart-container');
    if (!lw) return;
    modal = { ...modal, ...lw };

    const src = charts[sym];
    if (src && src.data.length) {
      lw.cs.setData(src.data);
      lw.es.setData(calcEma(src.data));
      lw.chart.timeScale().fitContent();
    }

    if (tf !== (src && src.tf)) loadCandles(sym, tf, modal);
  });
}

function closeModal() {
  document.getElementById('chart-modal').classList.remove('modal-open');
  document.body.style.overflow = '';
  if (modal.chart) { modal.chart.remove(); modal.chart = null; }
  document.getElementById('modal-chart-container').innerHTML = '';
  modal.symbol = null;
}

function bindModalControls() {
  document.querySelectorAll('.maximize-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const panel = btn.closest('.chart-panel');
      const tf    = (panel.querySelector('.tf-btn.active[data-interval]') || {}).dataset?.interval || '15';
      openModal(btn.dataset.symbol, btn.dataset.name, tf);
    });
  });

  document.getElementById('close-modal').addEventListener('click', closeModal);

  document.getElementById('chart-modal').addEventListener('click', e => {
    if (e.target.id === 'chart-modal') closeModal();
  });

  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') closeModal();
  });

  document.querySelectorAll('.modal-tf-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.modal-tf-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      if (modal.symbol) loadCandles(modal.symbol, btn.dataset.interval, modal);
    });
  });
}

// ── Boot ──────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initDashboardCharts();
  bindTimeframeButtons();
  bindModalControls();
});
