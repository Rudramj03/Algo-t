/* Dashboard-specific logic: live P&L, open trades, signal handling */

// Live P&L for open positions
const openTrades = {};

function trackOpenTrade(trade) {
  openTrades[trade.id] = trade;
}

// Collect open trades from page
document.querySelectorAll('[id^="trade-"]').forEach(el => {
  const id = el.id.replace('trade-', '');
  const entryEl = el.querySelector('.level-val');
  if (entryEl) {
    openTrades[id] = { id, entry_price: parseFloat(entryEl.textContent) || 0 };
  }
});

// Update live P&L when price changes
if (typeof socket !== 'undefined') {
  socket.on('market_update', (data) => {
    Object.values(openTrades).forEach(trade => {
      const sym = trade.symbol || '';
      const priceData = sym.includes('SENSEX') ? data.sensex : data.nifty;
      if (!priceData) return;
      const ltp = priceData.price;
      const entry = trade.entry_price || 0;
      const qty = trade.qty || 0;
      const mult = trade.direction === 'BUY' ? 1 : -1;
      const pnl = (ltp - entry) * mult * qty;
      const el = document.getElementById(`pnl-${trade.id}`);
      if (el) {
        el.textContent = `P&L: ${pnl >= 0 ? '₹+' : '₹'}${pnl.toFixed(2)}`;
        el.style.color = pnl >= 0 ? '#10b981' : '#ef4444';
      }
    });
  });

  socket.on('trade_update', (trade) => {
    openTrades[trade.id] = trade;
    const cnt = document.getElementById('open-count');
    if (cnt) cnt.textContent = Object.keys(openTrades).length;
  });

  socket.on('trade_closed', (trade) => {
    delete openTrades[trade.id];
    const cnt = document.getElementById('open-count');
    if (cnt) cnt.textContent = Object.keys(openTrades).length;
  });
}

// ── Engine status update ──────────────────────────────────────────
function refreshEngineStatus() {
  fetch('/api/connection-status')
    .then(r => r.json())
    .then(d => {
      const el = document.getElementById('engine-status');
      if (!el) return;
      if (d.market_open) {
        el.innerHTML = '<span class="status-live pulse-status">● LIVE</span>';
      }
      const sub = document.getElementById('market-time-sub');
      if (sub && d.time) sub.textContent = d.time;
    }).catch(() => {});
}
setInterval(refreshEngineStatus, 10000);
refreshEngineStatus();
