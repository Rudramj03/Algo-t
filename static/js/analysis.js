/* Analysis page: Fibonacci calculator, Risk calculator */

const FIB_LEVELS = [
  { pct: '0.0%', ratio: 0.0, color: '#10b981', key: true },
  { pct: '23.6%', ratio: 0.236, color: '#3b82f6', key: false },
  { pct: '38.2%', ratio: 0.382, color: '#8b5cf6', key: true },
  { pct: '50.0%', ratio: 0.5, color: '#f59e0b', key: true },
  { pct: '61.8%', ratio: 0.618, color: '#ef4444', key: true },
  { pct: '78.6%', ratio: 0.786, color: '#f97316', key: false },
  { pct: '100.0%', ratio: 1.0, color: '#ef4444', key: true },
];

document.getElementById('calc-fib')?.addEventListener('click', () => {
  const high = parseFloat(document.getElementById('fib-high').value);
  const low = parseFloat(document.getElementById('fib-low').value);
  if (isNaN(high) || isNaN(low) || high <= low) {
    alert('Enter valid high and low (high > low)');
    return;
  }
  renderFibLevels(high, low);
});

function renderFibLevels(high, low) {
  const container = document.getElementById('fib-levels');
  const diff = high - low;
  let html = '';
  FIB_LEVELS.forEach(lvl => {
    const price = (high - diff * lvl.ratio).toFixed(2);
    const barWidth = (1 - lvl.ratio) * 100;
    html += `
      <div class="fib-level-row ${lvl.key ? 'fib-key-level' : ''}">
        <span class="fib-pct" style="color:${lvl.color}">${lvl.pct}</span>
        <div class="fib-bar-track">
          <div class="fib-bar-fill" style="width:${barWidth}%;background:${lvl.color};opacity:0.6"></div>
        </div>
        <span class="fib-price">₹${parseFloat(price).toLocaleString('en-IN', {minimumFractionDigits:2})}</span>
      </div>`;
  });
  container.innerHTML = html;
}

// ── Risk Calculator ───────────────────────────────────────────────
document.getElementById('calc-risk')?.addEventListener('click', () => {
  const capital = parseFloat(document.getElementById('rc-capital').value) || 50000;
  const entry = parseFloat(document.getElementById('rc-entry').value);
  const sl = parseFloat(document.getElementById('rc-sl').value);
  const target = parseFloat(document.getElementById('rc-target').value);

  if (isNaN(entry) || isNaN(sl) || isNaN(target)) {
    alert('Fill in all fields');
    return;
  }

  const riskPts = Math.abs(entry - sl);
  const rewardPts = Math.abs(target - entry);
  const rr = riskPts > 0 ? (rewardPts / riskPts).toFixed(2) : '—';
  const maxRiskAmt = capital * 0.02;
  const lotSize = 50;
  const lots = Math.max(1, Math.floor(maxRiskAmt / (riskPts * lotSize)));
  const qty = lots * lotSize;
  const riskAmt = (riskPts * qty).toFixed(2);
  const rewardAmt = (rewardPts * qty).toFixed(2);

  document.getElementById('risk-result').innerHTML = `
    <div class="risk-row"><span class="risk-label">Risk per point</span><span class="risk-val red-val">₹${riskPts.toFixed(2)}</span></div>
    <div class="risk-row"><span class="risk-label">Reward per point</span><span class="risk-val green-val">₹${rewardPts.toFixed(2)}</span></div>
    <div class="risk-row"><span class="risk-label">Risk : Reward</span><span class="risk-val">1 : ${rr}</span></div>
    <div class="risk-row"><span class="risk-label">Suggested Qty (lots)</span><span class="risk-val">${qty} (${lots} lots)</span></div>
    <div class="risk-row"><span class="risk-label">Max Risk (₹)</span><span class="risk-val red-val">₹${riskAmt}</span></div>
    <div class="risk-row"><span class="risk-label">Potential Profit (₹)</span><span class="risk-val green-val">₹${rewardAmt}</span></div>`;
});

// ── Refresh analysis ──────────────────────────────────────────────
document.getElementById('refresh-analysis')?.addEventListener('click', () => {
  fetch('/api/oi')
    .then(r => r.json())
    .then(oi => {
      const set = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
      set('an-pcr', oi.pcr ? oi.pcr.toFixed(3) : '—');
      set('an-spot', oi.spot || '—');
      set('an-expiry', oi.expiry || '—');
      set('an-resistance', oi.max_call_strike || '—');
      set('an-support', oi.max_put_strike || '—');
    });
});
