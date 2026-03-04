/* dashboard.js — Chart.js + Live Data Polling */

'use strict';

// ── Chart Setup ───────────────────────────────────────────────────────────────
Chart.defaults.color = '#8892a4';
Chart.defaults.borderColor = 'rgba(255,255,255,0.06)';
Chart.defaults.font.family = "'Inter', sans-serif";

const GRADIENT_1 = (ctx) => {
    const g = ctx.chart.ctx.createLinearGradient(0, 0, 0, ctx.chart.height);
    g.addColorStop(0, 'rgba(0,212,255,0.3)');
    g.addColorStop(1, 'rgba(0,212,255,0)');
    return g;
};

let equityChart = null;
let chartData = {};
let activeChart = 'portfolio';

function buildChart(labels, data, name) {
    const canvas = document.getElementById('equityChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');

    // Create gradient
    const grad = ctx.createLinearGradient(0, 0, 0, 340);
    grad.addColorStop(0, 'rgba(0,212,255,0.25)');
    grad.addColorStop(1, 'rgba(0,212,255,0)');

    if (equityChart) equityChart.destroy();
    equityChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [{
                label: name,
                data,
                borderColor: '#00d4ff',
                backgroundColor: grad,
                borderWidth: 2,
                fill: true,
                pointRadius: 0,
                tension: 0.3,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { intersect: false, mode: 'index' },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: 'rgba(12,22,40,0.95)',
                    borderColor: 'rgba(0,212,255,0.2)',
                    borderWidth: 1,
                    titleFont: { size: 12, weight: '600' },
                    bodyFont: { family: "'JetBrains Mono', monospace", size: 12 },
                    callbacks: {
                        label: (ctx) => ` $${ctx.parsed.y.toLocaleString('en-US', { minimumFractionDigits: 2 })}`,
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255,255,255,0.04)' },
                    ticks: { maxTicksLimit: 8, maxRotation: 0 },
                },
                y: {
                    grid: { color: 'rgba(255,255,255,0.04)' },
                    ticks: {
                        callback: (v) => '$' + v.toLocaleString('en-US', { minimumFractionDigits: 0 }),
                    }
                }
            }
        }
    });
}

function switchChart(key) {
    activeChart = key;
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    event.target.classList.add('active');
    const d = chartData[key];
    if (d && d.labels.length) {
        const names = {
            portfolio: 'Combined Portfolio', stat_arb: 'Statistical Arbitrage',
            carry: 'Carry Trade', momentum: 'Momentum'
        };
        buildChart(d.labels, d.data, names[key] || key);
    }
}

// ── Signal Utilities ──────────────────────────────────────────────────────────
function signalClass(sig) {
    if (sig === 1) return 'sig--buy';
    if (sig === -1) return 'sig--sell';
    return 'sig--neutral';
}

function badgeClass(status) {
    const map = { ACTIVE: 'badge--active', DEGRADED: 'badge--degraded', PAUSED: 'badge--paused' };
    return 'health-badge ' + (map[status] || 'badge--degraded');
}

function colourVal(val, positive = 'td-pos', negative = 'td-neg') {
    if (typeof val === 'number') return val >= 0 ? positive : negative;
    return '';
}

function fmt(val, decimals = 2, prefix = '') {
    if (val === null || val === undefined || val === '—') return '—';
    return prefix + Number(val).toFixed(decimals);
}

// ── Update Functions ──────────────────────────────────────────────────────────
function updateOanda(oanda) {
    const sec = document.getElementById('oandaSection');
    if (!sec) return;

    if (!oanda || !oanda.account || oanda.account.mode === 'SIMULATION' || oanda.account.mode === 'ERROR') {
        sec.style.display = 'none';
        return;
    }
    sec.style.display = 'flex';
    sec.style.flexDirection = 'column';

    const acc = oanda.account;
    const pos = oanda.positions || [];

    setText('oandaModeBadge', acc.mode);
    const badge = document.getElementById('oandaModeBadge');
    if (badge) badge.className = 'health-badge ' + (acc.mode === 'LIVE DEMO' ? 'badge--active' : 'badge--degraded');

    setText('oandaNav', '$' + fmt(acc.nav, 2));
    setText('oandaBalance', 'Balance: $' + fmt(acc.balance, 2));
    setText('oandaOpenCnt', (acc.open_trades || 0));

    const plStr = (acc.unrealised_pl >= 0 ? '+' : '') + '$' + fmt(acc.unrealised_pl, 2);
    setHtml('oandaUnrealisedPL', `Open P&L: <span class="${acc.unrealised_pl >= 0 ? 'td-pos' : 'td-neg'}">${plStr}</span>`);

    const tbody = document.getElementById('oandaPosBody');
    if (!tbody) return;
    if (!pos.length) {
        tbody.innerHTML = '<tr><td colspan="5" class="empty-row">No open positions in OANDA</td></tr>';
    } else {
        tbody.innerHTML = pos.map(p => {
            const pnlClass = p.unrealised_pl >= 0 ? 'td-pos' : 'td-neg';
            const dirClass = p.direction === 'LONG' ? 'td-buy' : 'td-sell';
            return `<tr>
                <td>${p.instrument.replace('_', '')}</td>
                <td class="${dirClass}">${p.direction}</td>
                <td>${Math.abs(p.units)}</td>
                <td class="${pnlClass}">${p.unrealised_pl >= 0 ? '+' : ''}$${fmt(p.unrealised_pl, 2)}</td>
                <td>${p.avg_price.toFixed(5)}</td>
            </tr>`;
        }).join('');
    }
}

function updatePortfolio(data) {
    const p = data.portfolio || {};
    const b = (data.backtest || {}).portfolio || {};

    setText('valEquity', '$' + (p.equity || 0).toLocaleString('en-US', { minimumFractionDigits: 2 }));
    const ret = p.return_pct || 0;
    setHtml('valReturnPct', `<span class="${ret >= 0 ? 'td-pos' : 'td-neg'}">${ret >= 0 ? '▲' : '▼'} ${Math.abs(ret).toFixed(2)}%</span>`);
    setText('valPnl', '$' + fmt(p.realised_pnl, 2));
    setText('valTrades', (p.closed_trades || 0) + ' trades closed');
    setText('valSharpe', fmt(b.sharpe, 2));
    setText('valDD', fmt(b.max_drawdown, 2) + '%');
    setText('valWinRate', fmt(b.win_rate, 2) + '% win rate');
}

function updateStatArb(signals, backtest, health) {
    const s = signals.stat_arb || {};
    const b = backtest.stat_arb || {};
    const h = health.stat_arb || {};

    const lbl = document.getElementById('signalLabelStatArb');
    if (lbl) { lbl.textContent = s.label || '—'; lbl.className = 'signal-label ' + signalClass(s.signal); }

    setText('signalZScore', 'Z-Score: ' + fmt(s.zscore, 4));
    setText('signalSpread', 'Spread: ' + fmt(s.spread, 6));
    setText('signalBeta', 'β: ' + fmt(s.beta, 4));

    // Z-Score bar visualisation (−2 to +2 range mapped to 0%–100%)
    const z = parseFloat(s.zscore) || 0;
    const fill = document.getElementById('zscoreFill');
    if (fill) {
        const pct = Math.min(Math.max((z + 4) / 8, 0), 1) * 100;  // map −4..+4 → 0..100
        const width = Math.abs(z) / 4 * 50;
        const left = z >= 0 ? 50 : 50 - width;
        fill.style.left = left + '%';
        fill.style.width = width + '%';
        fill.style.background = z > 2 ? '#ff4d6d' : z < -2 ? '#10d97a' : 'var(--accent-g)';
    }

    setBtMetrics('btSa', b);
    setHealthBadge('healthStatArb', h.status);
}

function updateCarry(signals, backtest, health) {
    const s = signals.carry || {};
    const b = backtest.carry || {};
    const h = health.carry || {};

    const lbl = document.getElementById('signalLabelCarry');
    if (lbl) { lbl.textContent = s.label || '—'; lbl.className = 'signal-label ' + signalClass(s.signal); }

    setText('signalBestPair', 'Long:  ' + (s.best_pair || '—'));
    setText('signalBestCarry', 'Carry: ' + fmt(s.best_carry, 2) + '%');
    setText('signalWorstPair', 'Short: ' + (s.worst_pair || '—'));

    // Carry table
    const tbody = document.getElementById('carryTableBody');
    if (tbody && s.pairs) {
        tbody.innerHTML = s.pairs.map(p => `
      <tr>
        <td>${p.ticker.replace('=X', '')}</td>
        <td class="carry-pos">${fmt(p.base_rate !== undefined ? p.base_rate : config_interest(p.base), 2)}%</td>
        <td class="carry-neg">${fmt(p.quote_rate !== undefined ? p.quote_rate : config_interest(p.quote), 2)}%</td>
        <td class="${p.carry >= 0 ? 'carry-pos' : 'carry-neg'}">${fmt(p.carry, 2)}%</td>
      </tr>`).join('');
    }

    setBtMetrics('btCa', b);
    setHealthBadge('healthCarry', h.status);
}

function config_interest(ccy) {
    const rates = { USD: 5.5, EUR: 4.5, GBP: 5.25, JPY: 0.1, AUD: 4.35 };
    return rates[ccy] || 0;
}

function updateMomentum(signals, backtest, health) {
    const s = signals.momentum || {};
    const b = backtest.momentum || {};
    const h = health.momentum || {};

    const lbl = document.getElementById('signalLabelMomentum');
    if (lbl) { lbl.textContent = s.label || '—'; lbl.className = 'signal-label ' + signalClass(s.signal); }

    const container = document.getElementById('momentumPairs');
    if (container && s.pairs) {
        container.innerHTML = s.pairs.map(p => `
      <div class="mom-pair">
        <span class="mom-ticker">${p.ticker.replace('=X', '')}</span>
        <span class="mom-badge ${signalClass(p.signal)}">${p.label}</span>
        <span class="mom-pct">${p.momentum >= 0 ? '+' : ''}${fmt(p.momentum, 2)}%</span>
      </div>`).join('');
    }

    setBtMetrics('btMo', b);
    setHealthBadge('healthMomentum', h.status);
}

function updateRisk(risk) {
    if (!risk) return;
    setText('valKelly', fmt(risk.kelly_fraction * 100, 2) + '%');
    setText('valKellyUSD', '$' + fmt(risk.kelly_size_usd, 0));
    setText('valSLPos', '$' + fmt(risk.stop_loss_size_usd, 0));
    setText('valRecom', '$' + fmt(risk.recommended_usd, 0));
    setText('valSLDetail', `Risk ${risk.risk_per_trade_pct}% / SL ${risk.stop_loss_pips} pips`);
}

function updatePrices(prices) {
    const grid = document.getElementById('priceGrid');
    if (!grid || !prices) return;
    grid.innerHTML = Object.entries(prices).map(([t, p]) => `
    <div class="price-tile">
      <div class="price-ticker">${t.replace('=X', '')}</div>
      <div class="price-val">${p.toFixed(4)}</div>
    </div>`).join('');
}

function updateTradeLog(trades) {
    const tbody = document.getElementById('tradeTableBody');
    if (!tbody) return;
    if (!trades || !trades.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-row">No closed trades yet — simulating…</td></tr>';
        return;
    }
    tbody.innerHTML = trades.map(t => {
        const pnlClass = t.pnl >= 0 ? 'td-pos' : 'td-neg';
        const dirClass = t.direction === 'BUY' ? 'td-buy' : 'td-sell';
        return `<tr>
      <td>${t.entry_time}</td>
      <td>${t.ticker.replace('=X', '')}</td>
      <td>${t.strategy}</td>
      <td class="${dirClass}">${t.direction}</td>
      <td>${t.entry}</td>
      <td>${t.exit || '—'}</td>
      <td>$${fmt(t.size, 0)}</td>
      <td class="${pnlClass}">${t.pnl >= 0 ? '+' : ''}$${fmt(t.pnl, 2)}</td>
    </tr>`;
    }).join('');
}

function updateHealth(health, backtest) {
    const grid = document.getElementById('healthGrid');
    if (!grid) return;
    const names = { stat_arb: 'Statistical Arbitrage', carry: 'Carry Trade', momentum: 'Momentum' };
    const icons = { ACTIVE: '✅', DEGRADED: '⚠️', PAUSED: '🛑' };

    grid.innerHTML = Object.entries(health).map(([key, h]) => {
        const bt = backtest[key] || {};
        const status = h.status || 'UNKNOWN';
        return `
      <div class="health-card">
        <div class="health-card-header">
          <div class="health-card-name">${icons[status] || ''} ${names[key] || key}</div>
          <div class="${badgeClass(status)}">${status}</div>
        </div>
        <div class="health-metrics">
          <div class="hm"><div class="hm-label">Sharpe</div><div class="hm-val">${fmt(bt.sharpe, 2)}</div></div>
          <div class="hm"><div class="hm-label">Win Rate</div><div class="hm-val">${fmt(bt.win_rate, 1)}%</div></div>
          <div class="hm"><div class="hm-label">Max DD</div><div class="hm-val">${fmt(bt.max_drawdown, 1)}%</div></div>
        </div>
      </div>`;
    }).join('');
}

// ── Core Poll Function ────────────────────────────────────────────────────────
async function fetchAndRender() {
    try {
        const res = await fetch('/api/state');
        const data = await res.json();

        if (!data || Object.keys(data).length === 0) return;

        const signals = data.signals || {};
        const backtest = data.backtest || {};
        const health = data.health || {};
        const risk = data.risk || {};
        const oanda = data.oanda || {};

        updateOanda(oanda);
        updatePortfolio(data);
        updateStatArb(signals, backtest, health);
        updateCarry(signals, backtest, health);
        updateMomentum(signals, backtest, health);
        updateRisk(risk);
        updatePrices(data.latest_prices);
        updateTradeLog(data.trades);
        updateHealth(health, backtest);

        // Update charts
        chartData = data.charts || {};
        const d = chartData[activeChart];
        if (d && d.labels && d.labels.length) {
            const names = {
                portfolio: 'Combined Portfolio', stat_arb: 'Statistical Arbitrage',
                carry: 'Carry Trade', momentum: 'Momentum'
            };
            buildChart(d.labels, d.data, names[activeChart] || activeChart);
        }

        // Timestamp
        const now = new Date();
        setText('lastUpdated', 'Last updated: ' + now.toLocaleTimeString());

    } catch (err) {
        console.error('Fetch error:', err);
    }
}

// ── helpers ───────────────────────────────────────────────────────────────────
function setText(id, val) {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
}
function setHtml(id, val) {
    const el = document.getElementById(id);
    if (el) el.innerHTML = val;
}
function setHealthBadge(id, status) {
    const el = document.getElementById(id);
    if (el) { el.textContent = status || '—'; el.className = badgeClass(status); }
}
function setBtMetrics(prefix, b) {
    setText(prefix + 'S', fmt(b.sharpe, 2));
    setText(prefix + 'W', fmt(b.win_rate, 1) + '%');
    setText(prefix + 'D', fmt(b.max_drawdown, 1) + '%');
    setText(prefix + 'R', (b.total_return >= 0 ? '+' : '') + fmt(b.total_return, 1) + '%');
}

// ── Countdown & Init ──────────────────────────────────────────────────────────
let countdownVal = typeof REFRESH_SECONDS !== 'undefined' ? REFRESH_SECONDS : 60;
let countdownInterval = null;

function startCountdown() {
    clearInterval(countdownInterval);
    countdownVal = typeof REFRESH_SECONDS !== 'undefined' ? REFRESH_SECONDS : 60;
    countdownInterval = setInterval(() => {
        countdownVal--;
        setText('countdown', countdownVal);
        if (countdownVal <= 0) {
            fetchAndRender();
            countdownVal = typeof REFRESH_SECONDS !== 'undefined' ? REFRESH_SECONDS : 60;
        }
    }, 1000);
}

async function manualRefresh() {
    document.getElementById('btnRefresh').textContent = '↻ Refreshing…';
    try {
        await fetch('/api/refresh', { method: 'POST' });
        await new Promise(r => setTimeout(r, 3000));  // give server time
        await fetchAndRender();
    } finally {
        document.getElementById('btnRefresh').textContent = '↺ Refresh Now';
        startCountdown();
    }
}

// Init
window.addEventListener('DOMContentLoaded', () => {
    fetchAndRender();
    startCountdown();
});
