/* Main shared logic: Socket.IO, nav status, ticker, toasts */
// Resilient socket init: if the socket.io CDN is blocked/slow/unreachable,
// `io` is undefined. Falling back to a no-op stub keeps the rest of the UI
// (theme toggle, mobile nav, ticker) alive instead of the whole script
// throwing on load. Live updates simply won't fire until the CDN is available.
const socket = (typeof io !== 'undefined')
  ? io()
  : { on() {}, emit() {}, off() {} };
if (typeof io === 'undefined') {
  console.warn('[AlgoT] socket.io failed to load — live updates disabled, UI still functional.');
}
let todayStats = {};

// Everything rendered through innerHTML below comes off the wire (socket
// payloads / API responses), and those fields are stored verbatim from the
// request body. Escape before interpolating: a trade symbol of
// `<img src=x onerror=...>` would otherwise run in every open dashboard.
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[c]);
}

// ── Socket event handlers ─────────────────────────────────────────
socket.on('connect', () => {
  updateConnectionBadge(true);
});
socket.on('disconnect', () => {
  updateConnectionBadge(false);
});

socket.on('init', (data) => {
  if (data.market) updateTicker(data.market);
  updateMarketStatus(data.market_open);
  updateZerodhaStatus(data.connected);
});

socket.on('market_update', (data) => {
  updateTicker(data);
  // Update dashboard price displays if present
  if (data.nifty) {
    setEl('nifty-price', fmt(data.nifty.price));
    setChg('nifty-change', data.nifty.change, data.nifty.change_pct);
  }
  if (data.sensex) {
    setEl('sensex-price', fmt(data.sensex.price));
    setChg('sensex-change', data.sensex.change, data.sensex.change_pct);
  }
});

socket.on('signal_update', (data) => {
  const sigs = data.signals || [];
  sigs.forEach(sig => {
    showToast(`⚡ ${sig.strategy} — ${sig.direction} (${(sig.strength * 100).toFixed(0)}%)`,
              'toast-signal');
    prependSignal(sig, data.symbol);
  });
  const cnt = document.getElementById('signal-count');
  if (cnt) {
    const cur = parseInt(cnt.textContent) || 0;
    cnt.textContent = (cur + sigs.length) + ' signals';
  }
});

socket.on('trade_update', (trade) => {
  showToast(`✅ Trade opened: ${trade.symbol} ${trade.direction} @ ${trade.entry_price}`,
            'toast-trade');
  appendTradeRow(trade);
});

socket.on('trade_closed', (trade) => {
  const pnlStr = trade.pnl >= 0 ? `+₹${trade.pnl.toFixed(2)}` : `₹${trade.pnl.toFixed(2)}`;
  const cls = trade.pnl >= 0 ? 'toast-trade' : 'toast-alert';
  showToast(`${trade.pnl >= 0 ? '💰' : '🔴'} Trade closed: ${trade.symbol} P&L ${pnlStr}`, cls);
});

socket.on('squareoff_warning', (data) => {
  showToast('⚠️ ' + data.message, 'toast-alert', 8000);
});

socket.on('oi_update', (oi) => {
  if (!oi) return;
  setEl('oi-pcr', oi.pcr ? oi.pcr.toFixed(3) : '—');
  setEl('oi-call-strike', oi.max_call_strike || '—');
  setEl('oi-put-strike', oi.max_put_strike || '—');
  setEl('oi-call-oi', oi.max_call_oi ? fmt(oi.max_call_oi, 0) : '—');
  setEl('oi-put-oi', oi.max_put_oi ? fmt(oi.max_put_oi, 0) : '—');
  setEl('oi-expiry', oi.expiry || '—');
  setEl('oi-refresh-time', 'Updated ' + new Date().toLocaleTimeString('en-IN'));

  if (oi.pcr) {
    const bias = oi.pcr > 1.2 ? '🟢 Bullish' : (oi.pcr < 0.8 ? '🔴 Bearish' : '⚪ Neutral');
    setEl('oi-bias', bias);
  }
  if (oi.total_call_oi && oi.total_put_oi) {
    const total = oi.total_call_oi + oi.total_put_oi;
    const callPct = (oi.total_call_oi / total * 100).toFixed(1);
    const putPct = (oi.total_put_oi / total * 100).toFixed(1);
    const callBar = document.getElementById('oi-bar-call');
    const putBar = document.getElementById('oi-bar-put');
    if (callBar) callBar.style.width = callPct + '%';
    if (putBar) putBar.style.width = putPct + '%';
    setEl('oi-call-pct', callPct + '%');
    setEl('oi-put-pct', putPct + '%');
  }
});

// ── Stats refresh ─────────────────────────────────────────────────
function refreshStats() {
  fetch('/api/stats/today')
    .then(r => r.json())
    .then(d => {
      todayStats = d;
      setEl('stat-pnl', '₹' + (d.total_pnl || 0).toFixed(2));
      setEl('stat-trades', `${d.trade_count || 0} / 3`);
      setAll('js-tk-pnl', '₹' + (d.total_pnl || 0).toFixed(2));
      setAll('js-tk-trades', d.trade_count || 0);
      // Update mini-bar
      const bar = document.querySelector('.mini-bar-fill');
      if (bar) bar.style.width = Math.min(100, (d.trade_count / 3) * 100) + '%';
    }).catch(() => {});
}

// ── Market status clock ───────────────────────────────────────────
// One reusable formatter: building an Intl formatter every second is wasteful
// on phones, and `new Date(d.toLocaleString(...))` parsed a string each tick.
const IST_FMT = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Kolkata', hour12: false,
  hour: '2-digit', minute: '2-digit', second: '2-digit',
});

function updateMarketClock() {
  const el = document.getElementById('market-time-sub');
  if (!el) return;
  const parts = IST_FMT.formatToParts(new Date());
  const get = (t) => parseInt(parts.find(p => p.type === t).value, 10);
  const h = get('hour'), m = get('minute'), s = get('second');
  const open = (h > 9 || (h === 9 && m >= 15)) && (h < 15 || (h === 15 && m <= 30));
  el.textContent = `IST ${pad(h)}:${pad(m)}:${pad(s)}`;
  const dot = document.getElementById('market-dot');
  const txt = document.getElementById('market-status-text');
  if (open) {
    if (dot) dot.style.background = '#10b981';
    if (txt) txt.textContent = 'Market Open';
  } else {
    if (dot) dot.style.background = '#475569';
    if (txt) txt.textContent = 'Market Closed';
  }
}
// Timers that idle while the tab is in the background — a phone left on this
// page shouldn't keep waking for a clock nobody can see.
const _timers = [];
function everyVisible(fn, ms) {
  _timers.push({ fn, ms, id: null });
  const t = _timers[_timers.length - 1];
  t.id = setInterval(fn, ms);
}
document.addEventListener('visibilitychange', () => {
  _timers.forEach(t => {
    clearInterval(t.id);
    t.id = null;
    if (!document.hidden) { t.fn(); t.id = setInterval(t.fn, t.ms); }
  });
});

everyVisible(updateMarketClock, 1000);
updateMarketClock();

function updateMarketStatus(open) {
  const dot = document.getElementById('market-dot');
  const txt = document.getElementById('market-status-text');
  if (dot) dot.style.background = open ? '#10b981' : '#475569';
  if (txt) txt.textContent = open ? 'Market Open' : 'Market Closed';
}

function updateZerodhaStatus(connected) {
  const icon = document.getElementById('zerodha-status-icon');
  const text = document.getElementById('zerodha-status-text');
  if (icon) { icon.textContent = connected ? '●' : '○'; icon.style.color = connected ? '#10b981' : '#475569'; }
  if (text) { text.style.color = connected ? '#10b981' : '#94a3b8'; }
}

function updateConnectionBadge(on) {
  const el = document.getElementById('socket-indicator');
  if (el) el.style.background = on ? '#10b981' : '#ef4444';
}

// ── Ticker update ─────────────────────────────────────────────────
function updateTicker(data) {
  for (const sym of ['nifty', 'sensex']) {
    const d = data[sym];
    if (!d) continue;
    setAll(`js-tk-${sym}`, fmt(d.price));
    const up = d.change >= 0;
    const text = `${up ? '+' : ''}${d.change.toFixed(2)} ` +
                 `(${d.change_pct >= 0 ? '+' : ''}${d.change_pct.toFixed(2)}%)`;
    document.querySelectorAll(`.js-tk-${sym}-chg`).forEach(el => {
      el.textContent = text;
      el.className = `ticker-chg js-tk-${sym}-chg ` + (up ? 'up' : 'dn');
    });
  }
}

// ── Signal prepend ────────────────────────────────────────────────
function prependSignal(sig, symKey) {
  const list = document.getElementById('signal-list');
  if (!list) return;
  const empty = list.querySelector('.signal-empty');
  if (empty) empty.remove();
  const dir = (sig.direction || '').toLowerCase();
  const div = document.createElement('div');
  div.className = `signal-item signal-${dir}`;
  div.innerHTML = `
    <div class="sig-row">
      <span class="sig-type">${esc(sig.strategy || sig.signal_type || '')}</span>
      <span class="sig-${dir === 'long' ? 'long' : 'short'}">${dir === 'long' ? '▲ LONG' : '▼ SHORT'}</span>
      <span class="sig-tf">${esc(sig.timeframe || '')}</span>
    </div>
    <div class="sig-row sig-row-sub">
      <span class="sig-sym">${esc((symKey || '').toUpperCase())}</span>
      <span class="sig-strength">
        <span class="strength-bar" style="width:${Math.round((sig.strength||0)*60)}px"></span>
        ${Math.round((sig.strength||0)*100)}%
      </span>
      <span class="sig-time">${new Date().toLocaleTimeString('en-IN')}</span>
    </div>`;
  list.insertBefore(div, list.firstChild);
  // Keep max 20 items
  while (list.children.length > 20) list.removeChild(list.lastChild);
}

// ── Trade table append ────────────────────────────────────────────
function appendTradeRow(trade) {
  const tbody = document.getElementById('trades-tbody');
  if (!tbody) return;
  const noData = tbody.querySelector('.no-data');
  if (noData) noData.parentElement.remove();
  const tr = document.createElement('tr');
  tr.className = 'trade-row';
  tr.id = `trow-${trade.id}`;
  // data-label drives the stacked-card table layout on mobile — must match
  // the server-rendered rows in dashboard.html or live rows lose their labels.
  tr.innerHTML = `
    <td class="mono" data-label="Time">${esc(String(trade.timestamp||'').slice(0,16))}</td>
    <td data-label="Symbol">${esc(trade.symbol)}</td>
    <td data-label="Strategy"><span class="strat-tag">${esc(trade.strategy)}</span></td>
    <td class="${trade.direction==='BUY'?'td-long':'td-short'}" data-label="Direction">${esc(trade.direction)}</td>
    <td class="mono" data-label="Entry">${esc(trade.entry_price)}</td>
    <td class="mono" data-label="Exit">—</td>
    <td class="mono red-val" data-label="Stop Loss">${esc(trade.sl_price)}</td>
    <td class="mono green-val" data-label="Target">${esc(trade.target_price)}</td>
    <td data-label="Qty">${esc(trade.qty)}</td>
    <td class="mono" data-label="P&amp;L">—</td>
    <td data-label="Status"><span class="status-badge status-open">OPEN</span></td>`;
  tbody.insertBefore(tr, tbody.firstChild);
}

// ── Toast ─────────────────────────────────────────────────────────
function showToast(msg, cls = '', duration = 4000) {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const toast = document.createElement('div');
  toast.className = `toast ${cls}`;
  toast.textContent = msg;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity 0.3s';
    setTimeout(() => toast.remove(), 350);
  }, duration);
}

// ── Helpers ───────────────────────────────────────────────────────
function setEl(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}
// Ticker fields are duplicated (marquee needs two identical groups), so they
// are addressed by class and every copy gets updated.
function setAll(cls, val) {
  document.querySelectorAll('.' + cls).forEach(el => { el.textContent = val; });
}
function setChg(id, chg, pct) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = `${chg >= 0 ? '+' : ''}${chg.toFixed(2)} (${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%)`;
  el.className = 'chart-change ' + (chg >= 0 ? 'up' : 'dn');
}
function fmt(n, dec = 2) {
  if (n === undefined || n === null) return '—';
  return parseFloat(n).toLocaleString('en-IN', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}
function pad(n) { return String(n).padStart(2, '0'); }

// ── Theme toggle ──────────────────────────────────────────────────
function setTheme(theme) {
  document.body.classList.remove('dark-theme', 'light-theme');
  document.body.classList.add(theme + '-theme');
  document.documentElement.setAttribute('data-theme', theme);
  try { localStorage.setItem('algot-theme', theme); } catch (e) {}
  // Let charts/widgets know so they can restyle if listening
  document.dispatchEvent(new CustomEvent('themechange', { detail: { theme } }));
}
function initThemeToggle() {
  const btn = document.getElementById('theme-toggle');
  if (!btn) return;
  btn.addEventListener('click', () => {
    const current = document.body.classList.contains('light-theme') ? 'light' : 'dark';
    setTheme(current === 'light' ? 'dark' : 'light');
  });
}

// ── Mobile nav toggle ─────────────────────────────────────────────
function initMobileNav() {
  const toggle = document.getElementById('nav-toggle');
  const nav = document.getElementById('main-nav');
  const links = document.getElementById('nav-links');
  const backdrop = document.getElementById('nav-backdrop');
  if (!toggle || !nav) return;

  const setOpen = (open) => {
    nav.classList.toggle('nav-open', open);
    if (backdrop) backdrop.classList.toggle('show', open);
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    document.body.classList.toggle('nav-locked', open);
  };

  toggle.addEventListener('click', () => setOpen(!nav.classList.contains('nav-open')));
  if (backdrop) backdrop.addEventListener('click', () => setOpen(false));
  // Close after choosing a destination
  if (links) links.querySelectorAll('.nav-link').forEach(a => a.addEventListener('click', () => setOpen(false)));
  // Close on Escape and when resizing up to desktop
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') setOpen(false); });
  window.addEventListener('resize', () => { if (window.innerWidth > 860) setOpen(false); });
}

// ── Init ──────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initThemeToggle();
  initMobileNav();
  refreshStats();
  everyVisible(refreshStats, 30000);
});
