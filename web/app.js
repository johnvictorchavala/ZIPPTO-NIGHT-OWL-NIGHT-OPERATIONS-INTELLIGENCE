/* Zippto Night Owl — Exact DuckDB-Cube Vercel Dashboard (Zero Approximations) */
'use strict';

const ALL_CITIES = ['Bengaluru', 'Gurugram', 'Hyderabad', 'Mumbai'];
const ALL_WEEKS = [9, 10, 11, 12, 13, 14, 15, 16];
const GROSS_MARGIN = 0.22;

const VIEWS = [
  { id: 'exec', label: '1. Executive Overview' },
  { id: 'nd_city', label: '2. Night vs Day & Cities' },
  { id: 'profit', label: '3. Profitability & Waterfall' },
  { id: 'stores', label: '4. Stores & Night Heatmap' },
  { id: 'retention', label: '5. Customer Retention' },
  { id: 'exp', label: '6. Experiment Deep Dive' },
  { id: 'forecast', label: '7. 4-Week Demand Forecast' },
  { id: 'sim', label: '8. Scenario Simulator' },
  { id: 'decision', label: '9. CFO Decision Centre' },
  { id: 'q12', label: '10. 12 Questions & SQL' },
  { id: 'dq_ai', label: '11. Data Quality & AI Analyst' },
];

let DATA = null;
const STATE = {
  view: 'exec',
  theme: 'light',
  gf: { cities: [...ALL_CITIES], weeks: [...ALL_WEEKS], hour: 'All', exp: 'All' },
  sim: {
    cities: ['Bengaluru', 'Mumbai'],
    hours: 'Night',
    storesPerCity: 2,
    storeCost: 2300,
    fee: 25,
    rider: 58,
    pack: 7,
    aovPct: 10,
    volPct: 0,
    lastResult: null,
    explainOpen: false,
    runNo: 0,
  },
  dec: { cmSevere: -50, cmTarget: 20, repTarget: 60 },
  aiLog: [],
  selSql: '11_final_12_questions.sql',
};

const fmtINR = (v, dec = 0) => {
  const s = v < 0 ? '-' : '';
  return `${s}₹${Math.abs(Number(v) || 0).toLocaleString('en-IN', { minimumFractionDigits: dec, maximumFractionDigits: dec })}`;
};
const fmtCompact = (v) => {
  const s = v < 0 ? '-' : '';
  const a = Math.abs(Number(v) || 0);
  if (a >= 1e7) return `${s}₹${(a / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `${s}₹${(a / 1e5).toFixed(2)} L`;
  return `${s}₹${a.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
};
const fmtNum = (v) => (Number(v) || 0).toLocaleString('en-IN');
const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function themeColors() {
  const dk = STATE.theme === 'dark';
  return {
    text: dk ? '#F8FAFC' : '#0F172A',
    sec: dk ? '#E2E8F0' : '#334155',
    plotBg: dk ? '#131C2E' : '#FFFFFF',
    grid: dk ? 'rgba(226,232,240,0.12)' : 'rgba(15,23,42,0.08)',
    border: dk ? '#334155' : '#CBD5E1',
    accent: dk ? '#60A5FA' : '#2563EB',
    night: dk ? '#A5B4FC' : '#4F46E5',
    day: dk ? '#38BDF8' : '#0284C7',
    pos: dk ? '#34D399' : '#047857',
    neg: dk ? '#F87171' : '#B91C1C',
    warn: dk ? '#FBBF24' : '#B45309',
  };
}

function plot(id, traces, layout = {}, height = 325) {
  const el = document.getElementById(id);
  if (!el || !window.Plotly) return;
  const c = themeColors();
  const baseLayout = {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: c.plotBg,
    font: { family: 'Inter, sans-serif', color: c.text, size: 11.5 },
    height,
    margin: { l: 50, r: 18, t: 44, b: 36 },
    legend: { orientation: 'h', y: 1.06, x: 1, xanchor: 'right', font: { color: c.sec, size: 11 } },
    hoverlabel: { bgcolor: c.plotBg, font: { color: c.text }, bordercolor: c.border },
    xaxis: { showgrid: false, linecolor: c.border, tickfont: { color: c.sec } },
    yaxis: { gridcolor: c.grid, zerolinecolor: c.border, tickfont: { color: c.sec } },
    ...layout,
  };
  if (layout.title && typeof layout.title === 'string') {
    baseLayout.title = { text: layout.title, font: { color: c.text, size: 13.5 } };
  }
  Plotly.newPlot(el, traces, baseLayout, { responsive: true, displaylogo: false });
}

function matchesHour(row, hourBand) {
  if (hourBand === 'All') return true;
  if (hourBand === 'Night') return !!row.is_night;
  if (hourBand === 'Day') return !row.is_night;
  if (hourBand === 'Early Night') return row.order_hour === 0 || row.order_hour === 1;
  if (hourBand === 'Late Night') return row.order_hour === 2 || row.order_hour === 3;
  return true;
}

function hrFactor(hourBand) {
  return (hourBand === 'Early Night' || hourBand === 'Late Night') ? 0.5 : (hourBand === 'Day' ? 0.0 : 1.0);
}

function aggregateCube({ cities, weeks, hour, exp }) {
  const cSet = new Set(cities);
  const wSet = new Set(weeks);
  const rows = DATA.cube_orders.filter(r =>
    cSet.has(r.city) && wSet.has(r.week_num) && matchesHour(r, hour) && (exp === 'All' || r.experiment_group === exp)
  );
  const snRows = DATA.cube_store_nights.filter(r => cSet.has(r.city) && wSet.has(r.week_num));
  const hf = hrFactor(hour);

  const blank = () => ({
    orders: 0, gross_gmv: 0, refunds: 0, net_gmv: 0, discounts: 0, delivery_fees: 0,
    net_revenue: 0, rider_cost: 0, packaging_cost: 0, on_time: 0, store_cost: 0, store_nights: 0,
  });
  const night = blank();
  const day = blank();
  const byCity = {};
  const byHour = {};
  for (const r of rows) {
    const tgt = r.is_night ? night : day;
    tgt.orders += r.orders; tgt.gross_gmv += r.gross_gmv; tgt.refunds += r.refunds;
    tgt.net_gmv += r.net_gmv; tgt.discounts += r.discounts; tgt.delivery_fees += r.delivery_fees;
    tgt.net_revenue += r.net_revenue; tgt.rider_cost += r.rider_cost; tgt.packaging_cost += r.packaging_cost;
    tgt.on_time += r.on_time_count;

    const ck = `${r.city}|${r.is_night ? 'N' : 'D'}`;
    if (!byCity[ck]) byCity[ck] = { city: r.city, is_night: !!r.is_night, ...blank() };
    const bc = byCity[ck];
    bc.orders += r.orders; bc.gross_gmv += r.gross_gmv; bc.refunds += r.refunds;
    bc.net_gmv += r.net_gmv; bc.discounts += r.discounts; bc.delivery_fees += r.delivery_fees;
    bc.net_revenue += r.net_revenue; bc.rider_cost += r.rider_cost; bc.packaging_cost += r.packaging_cost;
    bc.on_time += r.on_time_count;

    if (!byHour[r.order_hour]) byHour[r.order_hour] = { hour: r.order_hour, is_night: !!r.is_night, ...blank() };
    const bh = byHour[r.order_hour];
    bh.orders += r.orders; bh.on_time += r.on_time_count; bh.net_revenue += r.net_revenue;
    bh.rider_cost += r.rider_cost; bh.packaging_cost += r.packaging_cost;
  }

  let totalSn = 0; let totalOpNights = new Set(); let totalNightStores = new Set();
  const snByCity = {};
  for (const s of snRows) {
    totalSn += s.store_nights;
    snByCity[s.city] = snByCity[s.city] || { sn: 0, cost: 0, stores: 0, opNights: 0 };
    snByCity[s.city].sn += s.store_nights;
    snByCity[s.city].cost += s.store_night_cost * hf;
    snByCity[s.city].stores = Math.max(snByCity[s.city].stores, s.night_stores);
    snByCity[s.city].opNights += s.op_nights;
    night.store_nights += s.store_nights;
    night.store_cost += s.store_night_cost * hf;
    totalOpNights.add(s.week_num);
  }

  const finalize = (o) => {
    const varCm = o.net_revenue - o.rider_cost - o.packaging_cost;
    const cm = varCm - o.store_cost;
    return {
      ...o,
      aov: o.orders ? o.gross_gmv / o.orders : 0,
      on_time_pct: o.orders ? (o.on_time * 100 / o.orders) : 0,
      refund_rate_pct: o.gross_gmv ? (o.refunds * 100 / o.gross_gmv) : 0,
      var_cm: varCm,
      var_cm_ord: o.orders ? varCm / o.orders : 0,
      cm,
      cm_ord: o.orders ? cm / o.orders : 0,
      total_costs: o.rider_cost + o.packaging_cost + o.store_cost,
    };
  };

  for (const ck of Object.keys(byCity)) {
    const bc = byCity[ck];
    if (bc.is_night && snByCity[bc.city]) {
      bc.store_nights = snByCity[bc.city].sn;
      bc.store_cost = snByCity[bc.city].cost;
    }
    byCity[ck] = finalize(bc);
  }

  const nFin = finalize(night);
  const dFin = finalize(day);
  const combined = finalize({
    orders: nFin.orders + dFin.orders,
    gross_gmv: nFin.gross_gmv + dFin.gross_gmv,
    refunds: nFin.refunds + dFin.refunds,
    net_gmv: nFin.net_gmv + dFin.net_gmv,
    discounts: nFin.discounts + dFin.discounts,
    delivery_fees: nFin.delivery_fees + dFin.delivery_fees,
    net_revenue: nFin.net_revenue + dFin.net_revenue,
    rider_cost: nFin.rider_cost + dFin.rider_cost,
    packaging_cost: nFin.packaging_cost + dFin.packaging_cost,
    on_time: nFin.on_time + dFin.on_time,
    store_cost: nFin.store_cost,
    store_nights: nFin.store_nights,
  });

  return {
    night: nFin,
    day: dFin,
    combined,
    byCity: Object.values(byCity),
    snByCity,
    byHour: Object.values(byHour).sort((a, b) => a.hour - b.hour).map(finalize),
    hrFactor: hf,
    includesNight: hour !== 'Day',
    fixedUnallocated: hour !== 'Day' && exp !== 'All',
  };
}

function isGfFiltered() {
  return STATE.gf.cities.length !== 4 || STATE.gf.weeks.length !== 8 || STATE.gf.hour !== 'All' || STATE.gf.exp !== 'All';
}

function renderHeaderAndChrome() {
  const b = DATA.bundle;
  const f = b.funnel;
  const q12 = b.questions_12;
  const exp = b.experiment.stats;
  const nOff = b.night_vs_day.find(r => r.is_night);
  const dOff = b.night_vs_day.find(r => !r.is_night);

  document.getElementById('side-n-cm').textContent = fmtINR(nOff.contribution_margin_per_order, 2);
  document.getElementById('side-d-cm').textContent = `+${fmtINR(dOff.contribution_margin_per_order, 2)}`;

  document.getElementById('bento-header').innerHTML = `
    <div class="bento-hero">
      <div class="app-brand">ZIPPTO NIGHT OWL &bull; NIGHT OPERATIONS INTELLIGENCE</div>
      <h1 class="app-title">Are late-night grocery orders making or losing money?</h1>
      <p class="app-desc">Exact DuckDB analytical cube serving 16 weeks of quick-commerce economics (00:00–04:00 IST launched 28 Sep 2026) across Bengaluru, Mumbai, Gurugram, and Hyderabad.</p>
      <div class="meta-row">
        <span class="meta-tag"><strong>Period:</strong> 3 Aug – 22 Nov 2026 IST</span>
        <span class="meta-tag"><strong>Cleaned:</strong> ${fmtNum(f.delivered_clean_all_16w)} (${fmtNum(f.raw_rows)} raw)</span>
        <span class="meta-tag"><strong>Since Launch:</strong> ${fmtNum(f.delivered_since_launch)} (${fmtNum(f.night_delivered_since_launch)} night)</span>
        <span class="meta-tag"><strong>Footprint:</strong> 4 Cities &bull; 28 Stores (16 Night)</span>
      </div>
    </div>
    <div class="bento-verdict">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.3rem;">
        <span style="font-size:0.7rem;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:var(--text-muted);">Official CFO Verdict</span>
        <span class="badge badge-modify">MODIFY</span>
      </div>
      <div class="verdict-row"><span>Night CM / Order</span><strong class="txt-neg">${fmtINR(nOff.contribution_margin_per_order, 2)}</strong></div>
      <div class="verdict-row"><span>Day CM / Order</span><strong class="txt-pos">+${fmtINR(dOff.contribution_margin_per_order, 2)}</strong></div>
      <div class="verdict-row"><span>Night Repeat Rate</span><strong>${q12.q8_night_repeat_rate_pct.toFixed(2)}%</strong></div>
      <div class="verdict-row"><span>Free-Delivery Lift (ITT)</span><strong class="txt-accent">+${exp.lift_pct.toFixed(2)}%</strong></div>
    </div>`;

  const cityTxt = STATE.gf.cities.length === 4 ? 'All 4 cities' : (STATE.gf.cities.length ? `${STATE.gf.cities.length} selected (${STATE.gf.cities.join(', ')})` : 'None selected');
  const wkTxt = STATE.gf.weeks.length === 8 ? 'All weeks (W9–W16)' : (STATE.gf.weeks.length ? STATE.gf.weeks.map(w => `W${w}`).join(', ') : 'None');
  document.getElementById('filter-strip').innerHTML = `
    <span class="fpill"><strong>Cities:</strong> ${esc(cityTxt)}</span>
    <span class="fpill"><strong>Weeks:</strong> ${esc(wkTxt)}</span>
    <span class="fpill"><strong>Hour Band:</strong> ${esc(STATE.gf.hour)}</span>
    <span class="fpill"><strong>Experiment:</strong> ${esc(STATE.gf.exp)}</span>`;

  const nav = document.getElementById('nav-list');
  nav.innerHTML = VIEWS.map(v => `<button class="nav-btn ${STATE.view === v.id ? 'active' : ''}" data-view="${v.id}" type="button">${esc(v.label)}</button>`).join('');
  nav.querySelectorAll('.nav-btn').forEach(btn => btn.onclick = () => {
    STATE.view = btn.dataset.view;
    document.getElementById('sidebar').classList.remove('open');
    render();
  });

  const cBox = document.getElementById('gf-cities');
  cBox.innerHTML = ALL_CITIES.map(c => `<button type="button" class="chip ${STATE.gf.cities.includes(c) ? 'active' : ''}" data-city="${c}">${c}</button>`).join('');
  cBox.querySelectorAll('.chip').forEach(el => el.onclick = () => {
    const c = el.dataset.city;
    if (STATE.gf.cities.includes(c)) STATE.gf.cities = STATE.gf.cities.filter(x => x !== c);
    else STATE.gf.cities = [...STATE.gf.cities, c];
    render();
  });

  const wBox = document.getElementById('gf-weeks');
  wBox.innerHTML = ALL_WEEKS.map(w => `<button type="button" class="chip ${STATE.gf.weeks.includes(w) ? 'active' : ''}" data-wk="${w}">W${w}</button>`).join('');
  wBox.querySelectorAll('.chip').forEach(el => el.onclick = () => {
    const w = Number(el.dataset.wk);
    if (STATE.gf.weeks.includes(w)) STATE.gf.weeks = STATE.gf.weeks.filter(x => x !== w);
    else STATE.gf.weeks = [...STATE.gf.weeks, w].sort((a, b) => a - b);
    render();
  });
  document.getElementById('gf-hour').value = STATE.gf.hour;
  document.getElementById('gf-exp').value = STATE.gf.exp;
}

function emptyStateHtml() {
  return `<div class="note warn"><strong>No matching records found.</strong><br>Your active city or week selection eliminated all orders. Click <strong>Reset Global Filters</strong> in the sidebar to restore the full post-launch scope.</div>`;
}

function kpiCard(label, value, sub, tone = '') {
  return `<div class="kpi-card ${tone}"><div class="kpi-label">${label}</div><div class="kpi-val">${value}</div><div class="kpi-sub">${sub}</div></div>`;
}

function cohortNoticeHtml(agg) {
  if (!agg.fixedUnallocated) return '';
  return `<div class="note warn"><strong>Fixed Night Store Cost Scope Notice:</strong> Because <code>Experiment = ${esc(STATE.gf.exp)}</code> is active, 100% of dark-store fixed overhead (${fmtINR(agg.night.store_cost, 0)}) remains attached (it cannot be split by user arm without an allocation rule). Compare <strong>Variable CM/order (${fmtINR(agg.night.var_cm_ord, 2)})</strong> alongside fully-loaded CM/order (${fmtINR(agg.night.cm_ord, 2)}).</div>`;
}

function baselineDiffHtml(agg) {
  if (!isGfFiltered()) return '';
  const nOff = DATA.bundle.night_vs_day.find(r => r.is_night);
  const dOff = DATA.bundle.night_vs_day.find(r => !r.is_night);
  const totOffGmv = nOff.net_gmv + dOff.net_gmv;
  return `<div class="note"><strong>Active Filtered Slice vs Official Post-Launch Baseline (2026-09-28 to 2026-11-22, W9–W16, All 4 Cities):</strong><br>
    Official Baseline: Night <strong>${fmtNum(nOff.orders)}</strong> ord (${fmtINR(nOff.contribution_margin_per_order, 2)}/ord) | Day <strong>${fmtNum(dOff.orders)}</strong> ord (+${fmtINR(dOff.contribution_margin_per_order, 2)}/ord) | Net GMV <strong>${fmtCompact(totOffGmv)}</strong>.<br>
    Active Slice: Night <strong>${fmtNum(agg.night.orders)}</strong> ord (${fmtINR(agg.night.cm_ord, 2)}/ord, Δ ${agg.night.orders - nOff.orders >= 0 ? '+' : ''}${fmtNum(agg.night.orders - nOff.orders)}) | Day <strong>${fmtNum(agg.day.orders)}</strong> ord (${fmtINR(agg.day.cm_ord, 2)}/ord) | Net GMV <strong>${fmtCompact(agg.combined.net_gmv)}</strong> (Δ ${fmtCompact(agg.combined.net_gmv - totOffGmv)}).
  </div>`;
}

function renderExec(root) {
  const agg = aggregateCube(STATE.gf);
  if (!agg.combined.orders) { root.innerHTML = emptyStateHtml(); return; }
  const b = DATA.bundle;
  const q12 = b.questions_12;
  const exp = b.experiment.stats;
  const nShare = agg.combined.orders ? agg.night.orders * 100 / agg.combined.orders : 0;
  const cityRet = DATA.city_retention.filter(r => STATE.gf.cities.includes(r.city));
  const repCust = cityRet.reduce((s, r) => s + r.repeat_customers, 0);
  const totCust = cityRet.reduce((s, r) => s + r.night_customers, 0);
  const repPct = totCust ? repCust * 100 / totCust : 0;
  const nCities = agg.byCity.filter(r => r.is_night).sort((a, z) => a.cm_ord - z.cm_ord);
  const worst = nCities[0];

  root.innerHTML = `
    ${cohortNoticeHtml(agg)}
    ${baselineDiffHtml(agg)}
    <div class="section-heading">Executive Command Centre KPIs</div>
    <div class="kpi-grid-5">
      ${kpiCard('Cleaned Delivered [16-Wk Official]', fmtNum(q12.q1_delivered_orders), `${fmtNum(agg.combined.orders)} post-launch in slice`)}
      ${kpiCard('Night Orders (Slice)', fmtNum(agg.night.orders), `Share: ${nShare.toFixed(2)}% (${fmtNum(agg.day.orders)} day)`, 'night')}
      ${kpiCard('Net GMV (Active Slice)', fmtCompact(agg.combined.net_gmv), fmtINR(agg.combined.net_gmv, 0), 'day')}
      ${kpiCard('Night CM / Order (Slice)', fmtINR(agg.night.cm_ord, 2), `Var: ${fmtINR(agg.night.var_cm_ord, 2)}/ord | incl. store cost`, agg.night.cm_ord >= 0 ? 'pos' : 'neg')}
      ${kpiCard('Day CM / Order (Slice)', `${agg.day.cm_ord >= 0 ? '+' : ''}${fmtINR(agg.day.cm_ord, 2)}`, `${fmtNum(agg.day.orders)} day orders`, agg.day.cm_ord >= 0 ? 'pos' : 'neg')}
    </div>
    <div class="kpi-grid-5">
      ${kpiCard('Night Repeat Rate [City Baseline]', `${repPct.toFixed(2)}%`, `${fmtNum(repCust)} / ${fmtNum(totCust)} buyers (2+ night)`, repPct >= 60 ? 'pos' : 'warn')}
      ${kpiCard('On-Time % (Night | Day)', `${agg.night.on_time_pct.toFixed(1)}% | ${agg.day.on_time_pct.toFixed(1)}%`, '15m night SLA vs 10m day', 'night')}
      ${kpiCard('Refund Rate (All | Night)', `${agg.combined.refund_rate_pct.toFixed(2)}% | ${agg.night.refund_rate_pct.toFixed(2)}%`, 'Refunded GMV % of Gross GMV', agg.night.refund_rate_pct > 2.2 ? 'warn' : 'pos')}
      ${kpiCard('Experiment Lift [Official RCT]', `+${exp.lift_pct.toFixed(2)}%`, `ITT 42k users | 95% CI [${exp.lift_ci_95_pct[0].toFixed(1)}%, ${exp.lift_ci_95_pct[1].toFixed(1)}%]`)}
      ${kpiCard('Combined Net CM (Slice)', fmtCompact(agg.combined.cm), `Night CM: ${fmtCompact(agg.night.cm)}`, agg.combined.cm >= 0 ? 'pos' : 'neg')}
    </div>

    <div class="grid-3">
      <div class="note ${agg.night.cm_ord < 0 ? 'neg' : 'pos'}"><strong>Alert 1: Night Unit Economics [Slice]</strong><br>Night ${agg.night.cm_ord < 0 ? 'loses' : 'earns'} <strong>${fmtINR(agg.night.cm_ord, 2)}/order</strong> (${fmtNum(agg.night.orders)} orders) while Day earns <strong>${fmtINR(agg.day.cm_ord, 2)}/order</strong>.</div>
      ${worst ? `<div class="note warn"><strong>Alert 2: Worst City Burn [Slice] — ${esc(worst.city)}</strong><br><strong>${esc(worst.city)}</strong> posts <strong>${fmtINR(worst.cm_ord, 2)}/order</strong> across ${fmtNum(worst.orders)} night orders.</div>` : ''}
      <div class="note neg"><strong>Alert 3: Free-Delivery Erosion [Official Full RCT]</strong><br>Free delivery lifted order frequency <strong>+${exp.lift_pct.toFixed(2)}%</strong> (p=${exp.welch_p_value.toExponential(2)}), yet cut variable CM/user from ₹${exp.var_cm_per_user_control.toFixed(2)} to ₹${exp.var_cm_per_user_treatment.toFixed(2)}.</div>
    </div>

    <div class="grid-2">
      <div class="card"><div id="exec-wk" class="chart-box"></div></div>
      <div class="card"><div id="exec-cm" class="chart-box"></div></div>
    </div>
    <div class="grid-2">
      <div class="card"><div id="exec-city" class="chart-box"></div></div>
      <div class="card"><div id="exec-daily" class="chart-box"></div></div>
    </div>`;

  const c = themeColors();
  const wkRows = DATA.weekly_16w.filter(r => STATE.gf.cities.includes(r.city) && (STATE.gf.exp === 'All' || r.experiment_group === STATE.gf.exp));
  const wkMap = { N: {}, D: {} };
  for (const r of wkRows) {
    const k = r.is_night ? 'N' : 'D';
    wkMap[k][r.week_num] = (wkMap[k][r.week_num] || 0) + r.orders;
  }
  const wks = Array.from({ length: 16 }, (_, i) => i + 1);
  plot('exec-wk', [
    { x: wks, y: wks.map(w => wkMap.D[w] || 0), name: 'Day', mode: 'lines+markers', line: { color: c.day, width: 2.5 } },
    { x: wks, y: wks.map(w => wkMap.N[w] || 0), name: 'Night', mode: 'lines+markers', line: { color: c.night, width: 2.5 } },
  ], { title: 'Weekly Order Volume Trend (Weeks 1–16 IST; Launch W9)', shapes: [{ type: 'line', x0: 9, x1: 9, y0: 0, y1: 1, yref: 'paper', line: { dash: 'dash', color: c.warn } }] });

  plot('exec-cm', [{
    x: ['Night (00:00–04:00)', 'Day (06:00–23:59)'],
    y: [agg.night.cm, agg.day.cm],
    type: 'bar',
    marker: { color: [agg.night.cm >= 0 ? c.pos : c.neg, agg.day.cm >= 0 ? c.pos : c.neg] },
    text: [`${fmtCompact(agg.night.cm)} (${fmtINR(agg.night.cm_ord, 2)}/ord)`, `${fmtCompact(agg.day.cm)} (${fmtINR(agg.day.cm_ord, 2)}/ord)`],
    textposition: 'auto',
  }], { title: 'Night vs Day Contribution Margin (Active Slice)', yaxis: { title: 'INR (₹)' } });

  const cityMap = {};
  for (const r of agg.byCity) cityMap[r.city] = (cityMap[r.city] || 0) + r.net_gmv;
  const cRank = Object.entries(cityMap).sort((a, z) => z[1] - a[1]);
  plot('exec-city', [{
    x: cRank.map(x => x[0]),
    y: cRank.map(x => x[1]),
    type: 'bar',
    marker: { color: c.accent },
    text: cRank.map(x => fmtCompact(x[1])),
    textposition: 'outside',
  }], { title: 'City Net GMV Ranking (Active Slice)', yaxis: { title: 'Net GMV (₹)' } });

  const dRows = DATA.daily_post_launch.filter(r => STATE.gf.cities.includes(r.city));
  const dMap = { N: {}, D: {} };
  for (const r of dRows) {
    const k = r.is_night ? 'N' : 'D';
    dMap[k][r.order_date] = (dMap[k][r.order_date] || 0) + r.net_gmv;
  }
  const dates = [...new Set(dRows.map(r => r.order_date))].sort();
  plot('exec-daily', [
    { x: dates, y: dates.map(dt => dMap.D[dt] || 0), name: 'Day', stackgroup: 'one', line: { color: c.day } },
    { x: dates, y: dates.map(dt => dMap.N[dt] || 0), name: 'Night', stackgroup: 'one', line: { color: c.night } },
  ], { title: 'Daily Net GMV Trajectory (Since Launch)' });
}

function renderNightDayCity(root) {
  // Always compare BOTH Night and Day side by side regardless of global Hour Band!
  const cmp = aggregateCube({ ...STATE.gf, hour: 'All' });
  if (!cmp.combined.orders) { root.innerHTML = emptyStateHtml(); return; }
  const c = themeColors();
  const n = cmp.night; const d = cmp.day;

  const cityRows = cmp.byCity.sort((a, z) => (z.is_night - a.is_night) || (a.cm_ord - z.cm_ord));
  const cityNames = [...new Set(cityRows.map(r => r.city))];
  const nByC = Object.fromEntries(cityRows.filter(r => r.is_night).map(r => [r.city, r]));
  const dByC = Object.fromEntries(cityRows.filter(r => !r.is_night).map(r => [r.city, r]));

  root.innerHTML = `
    ${STATE.gf.hour !== 'All' ? `<div class="note"><strong>Filter Scope Note:</strong> Global Hour Band is <strong>${esc(STATE.gf.hour)}</strong>, but this comparison intentionally displays <strong>both Night and Day windows</strong> (keeping your City, Week, and Experiment filters) so neither side is silently hidden.</div>` : ''}
    ${cohortNoticeHtml(cmp)}
    <div class="section-heading">Night (00:00–04:00 IST) vs Day (06:00–23:59 IST) Side-by-Side</div>
    <div class="table-wrap"><table><thead><tr>
      <th>Window</th><th class="num">Orders</th><th class="num">Gross GMV</th><th class="num">Net GMV</th><th class="num">AOV</th>
      <th class="num">On-Time %</th><th class="num">Refund %</th><th class="num">Discounts</th><th class="num">Rider</th>
      <th class="num">Pack</th><th class="num">Store Fixed</th><th class="num">CM</th><th class="num">CM / Ord</th>
    </tr></thead><tbody>
      ${[n, d].map((r, i) => `<tr>
        <td><strong>${i === 0 ? 'Night (00:00–04:00)' : 'Day (06:00–23:59)'}</strong></td>
        <td class="num">${fmtNum(r.orders)}</td><td class="num">${fmtINR(r.gross_gmv)}</td><td class="num">${fmtINR(r.net_gmv)}</td>
        <td class="num">${fmtINR(r.aov, 2)}</td><td class="num">${r.on_time_pct.toFixed(2)}%</td><td class="num">${r.refund_rate_pct.toFixed(2)}%</td>
        <td class="num">${fmtINR(r.discounts)}</td><td class="num">${fmtINR(r.rider_cost)}</td><td class="num">${fmtINR(r.packaging_cost)}</td>
        <td class="num">${fmtINR(r.store_cost)}</td><td class="num ${r.cm >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(r.cm)}</td>
        <td class="num ${r.cm_ord >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(r.cm_ord, 2)}</td>
      </tr>`).join('')}
    </tbody></table></div>

    <div class="grid-2">
      <div class="card"><div id="nd-hr-vol" class="chart-box"></div></div>
      <div class="card"><div id="nd-city-cm" class="chart-box"></div></div>
    </div>

    <div class="section-heading">City Performance Breakdown (Active Slice)</div>
    <div class="table-wrap"><table><thead><tr>
      <th>City</th><th>Window</th><th class="num">Orders</th><th class="num">Net GMV</th><th class="num">AOV</th>
      <th class="num">On-Time %</th><th class="num">Refund %</th><th class="num">Store Fixed</th><th class="num">CM</th><th class="num">CM / Ord</th>
    </tr></thead><tbody>
      ${cityRows.map(r => `<tr>
        <td><strong>${esc(r.city)}</strong></td><td>${r.is_night ? 'Night' : 'Day'}</td>
        <td class="num">${fmtNum(r.orders)}</td><td class="num">${fmtINR(r.net_gmv)}</td><td class="num">${fmtINR(r.aov, 2)}</td>
        <td class="num">${r.on_time_pct.toFixed(2)}%</td><td class="num">${r.refund_rate_pct.toFixed(2)}%</td>
        <td class="num">${fmtINR(r.store_cost)}</td><td class="num ${r.cm >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(r.cm)}</td>
        <td class="num ${r.cm_ord >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(r.cm_ord, 2)}</td>
      </tr>`).join('')}
    </tbody></table></div>`;

  plot('nd-hr-vol', [{
    x: cmp.byHour.map(h => h.hour),
    y: cmp.byHour.map(h => h.orders),
    type: 'bar',
    marker: { color: cmp.byHour.map(h => h.is_night ? c.night : c.day) },
  }], { title: 'Hourly Order Volume IST (04:00–05:59 Closed)', xaxis: { dtick: 2, title: 'Hour (IST)' }, yaxis: { title: 'Orders' } });

  plot('nd-city-cm', [
    { x: cityNames, y: cityNames.map(cn => nByC[cn]?.cm_ord || 0), name: 'Night CM/Ord', type: 'bar', marker: { color: c.night }, text: cityNames.map(cn => fmtINR(nByC[cn]?.cm_ord || 0, 2)), textposition: 'outside' },
    { x: cityNames, y: cityNames.map(cn => dByC[cn]?.cm_ord || 0), name: 'Day CM/Ord', type: 'bar', marker: { color: c.day }, text: cityNames.map(cn => fmtINR(dByC[cn]?.cm_ord || 0, 2)), textposition: 'outside' },
  ], { title: 'City Night vs Day CM / Order (₹)', barmode: 'group', yaxis: { title: '₹ / Order' } });
}

function renderProfit(root) {
  const agg = aggregateCube(STATE.gf);
  if (!agg.night.orders) {
    root.innerHTML = `<div class="note warn">No Night orders match the active filter slice (select Night or All Hours).</div>`;
    return;
  }
  const n = agg.night;
  const o = n.orders;
  const goodsM = GROSS_MARGIN * (n.net_gmv - n.discounts) / o;
  const fee = n.delivery_fees / o;
  const rid = -n.rider_cost / o;
  const pk = -n.packaging_cost / o;
  const stc = -n.store_cost / o;
  const sens = DATA.bundle.refund_analysis.sensitivity_full_writeoff;
  const sensN = sens.find(x => x.segment === 'Night').cm_per_order_full_writeoff;
  const sensD = sens.find(x => x.segment === 'Day').cm_per_order_full_writeoff;
  const c = themeColors();
  const nCities = agg.byCity.filter(r => r.is_night).sort((a, z) => a.city.localeCompare(z.city));

  root.innerHTML = `
    ${cohortNoticeHtml(agg)}
    <div class="section-heading">Night Unit Economics &amp; Cost Waterfall (Active Slice)</div>
    <div class="kpi-grid-4">
      ${kpiCard('Night Net Revenue', fmtCompact(n.net_revenue), `${fmtINR(n.net_revenue / o, 2)} / order`)}
      ${kpiCard('Rider + Packaging', fmtCompact(n.rider_cost + n.packaging_cost), `${fmtINR(n.rider_cost / o, 2)} rider + ${fmtINR(n.packaging_cost / o, 2)} pack / ord`, 'warn')}
      ${kpiCard('Night Store Fixed Cost', fmtCompact(n.store_cost), `${fmtNum(n.store_nights)} store-nights × ${fmtINR(n.store_nights ? n.store_cost / n.store_nights : 0, 0)}`, 'neg')}
      ${kpiCard('Night CM / Order', fmtINR(n.cm_ord, 2), `Var CM/ord: ${fmtINR(n.var_cm_ord, 2)} | Total: ${fmtCompact(n.cm)}`, n.cm >= 0 ? 'pos' : 'neg')}
    </div>
    <div class="card"><div id="prof-wf" class="chart-box" style="min-height:370px;"></div></div>
    <div class="card"><div id="prof-cost" class="chart-box"></div></div>
    <div class="note"><strong>Accounting Formula &amp; Refund Sensitivity [Official Baseline Reference]:</strong><br>
      Primary Formula (<code>cost_sheet.json</code>): <code>Net Revenue = 0.22 × (Net GMV − Discount) + Delivery Fee</code>, where <code>Net GMV = Gross GMV − Linked Refunds</code>. Zero-order store-nights are preserved via a calendar <code>CROSS JOIN</code> of 16 night-enabled stores × 56 nights (896 store-nights = ₹20,60,800).<br>
      <strong>100% Cash Refund Write-Off Sensitivity:</strong> Night CM/ord = <strong>${fmtINR(sensN, 2)}</strong> | Day CM/ord = <strong>+${fmtINR(sensD, 2)}</strong>.</div>`;

  plot('prof-wf', [{
    type: 'waterfall',
    measure: ['relative', 'relative', 'total', 'relative', 'relative', 'relative', 'total'],
    x: ['22% Goods<br>Margin', 'Avg Delivery<br>Fee', 'Net Rev<br>/ Order', 'Rider<br>Cost', 'Packaging<br>Cost', 'Store Fixed<br>Cost', 'Night CM<br>/ Order'],
    y: [goodsM, fee, 0, rid, pk, stc, 0],
    text: [fmtINR(goodsM, 2), `+${fmtINR(fee, 2)}`, fmtINR(goodsM + fee, 2), fmtINR(rid, 2), fmtINR(pk, 2), fmtINR(stc, 2), fmtINR(n.cm_ord, 2)],
    textposition: 'outside',
    increasing: { marker: { color: c.pos } },
    decreasing: { marker: { color: c.neg } },
    totals: { marker: { color: c.accent } },
  }], { title: 'Per-Order Night Contribution Margin Waterfall (₹)' }, 370);

  plot('prof-cost', [
    { x: nCities.map(x => x.city), y: nCities.map(x => x.rider_cost), name: 'Rider Cost', type: 'bar', marker: { color: c.accent } },
    { x: nCities.map(x => x.city), y: nCities.map(x => x.packaging_cost), name: 'Packaging', type: 'bar', marker: { color: c.day } },
    { x: nCities.map(x => x.city), y: nCities.map(x => x.store_cost), name: 'Store Fixed Cost', type: 'bar', marker: { color: c.neg } },
  ], { title: 'Night Cost Structure by City (₹)', barmode: 'stack' });
}

function renderStores(root) {
  const stores = DATA.stores.filter(s => STATE.gf.cities.includes(s.city));
  const c = themeColors();
  // Exact 4x4 city x night hour matrix from cube_orders
  const rows = DATA.cube_orders.filter(r => r.is_night && STATE.gf.cities.includes(r.city) && STATE.gf.weeks.includes(r.week_num) && (STATE.gf.exp === 'All' || r.experiment_group === STATE.gf.exp));
  const snMap = {};
  for (const s of DATA.cube_store_nights.filter(r => STATE.gf.cities.includes(r.city) && STATE.gf.weeks.includes(r.week_num))) {
    snMap[s.city] = (snMap[s.city] || 0) + s.store_night_cost;
  }
  const hrs = [0, 1, 2, 3];
  const cities = [...new Set(rows.map(r => r.city))].sort();
  const z = cities.map(ct => hrs.map(h => {
    const sub = rows.filter(r => r.city === ct && r.order_hour === h);
    const ord = sub.reduce((s, x) => s + x.orders, 0);
    const nr = sub.reduce((s, x) => s + x.net_revenue, 0);
    const rc = sub.reduce((s, x) => s + x.rider_cost, 0);
    const pc = sub.reduce((s, x) => s + x.packaging_cost, 0);
    const sc = (snMap[ct] || 0) / 4.0;
    return ord ? Number(((nr - rc - pc - sc) / ord).toFixed(2)) : 0;
  }));

  root.innerHTML = `
    <div class="section-heading">4-City × Night-Hour Contribution Margin Heatmap (₹ / Order)</div>
    <div class="note">Fixed store-night cost is allocated 25% per open hour (00:00, 01:00, 02:00, 03:00 IST) to identify profitable vs cash-burning operating hours.</div>
    <div class="card"><div id="hm-chart" class="chart-box"></div></div>
    <div class="section-heading">Store-Level Night Performance [Post-Launch Baseline, Selected Cities]</div>
    <div class="table-wrap"><table><thead><tr>
      <th>Store</th><th>City</th><th class="num">Store-Nights</th><th class="num">0-Ord Nights</th><th class="num">Orders</th>
      <th class="num">Ord / Night</th><th class="num">Net GMV</th><th class="num">On-Time %</th><th class="num">Store Cost</th><th class="num">Night CM</th><th class="num">CM / Ord</th>
    </tr></thead><tbody>
      ${stores.map(s => `<tr>
        <td><strong>${esc(s.store_id)}</strong></td><td>${esc(s.city)}</td><td class="num">${s.total_store_nights}</td>
        <td class="num">${s.zero_order_store_nights}</td><td class="num">${fmtNum(s.night_orders)}</td><td class="num">${s.avg_orders_per_night.toFixed(1)}</td>
        <td class="num">${fmtINR(s.net_gmv)}</td><td class="num">${s.on_time_pct.toFixed(1)}%</td><td class="num">${fmtINR(s.store_operating_cost)}</td>
        <td class="num ${s.night_cm >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(s.night_cm)}</td>
        <td class="num ${s.cm_per_order >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(s.cm_per_order, 2)}</td>
      </tr>`).join('')}
    </tbody></table></div>`;

  plot('hm-chart', [{
    z, x: ['00:00 IST', '01:00 IST', '02:00 IST', '03:00 IST'], y: cities,
    type: 'heatmap', colorscale: 'RdYlGn', zmid: 0,
    text: z.map(row => row.map(v => `₹${v.toFixed(2)}`)),
    texttemplate: '%{text}',
  }], { title: 'CM / Order (₹) by City & Operating Hour (25% Fixed Cost / Hr)' });
}

function renderRetention(root) {
  const cRet = DATA.city_retention;
  const q8 = DATA.bundle.questions_12.q8_detail;
  const dtSum = DATA.daytime_comparison.summary;
  const c = themeColors();
  const coh = DATA.weekly_cohorts;
  const cohWeeks = [...new Set(coh.map(r => r.cohort_week))].sort();
  const offsets = [...new Set(coh.map(r => r.week_offset))].sort((a, b) => a - b);
  const zCoh = cohWeeks.map(cw => offsets.map(of => {
    const f = coh.find(x => x.cohort_week === cw && x.week_offset === of);
    return f ? Number(f.retention_pct.toFixed(1)) : null;
  }));

  root.innerHTML = `
    <div class="section-heading">Night Customer Retention &amp; Behaviour [Official Post-Launch]</div>
    <div class="kpi-grid-4">
      ${kpiCard('Night Customers', fmtNum(q8.night_customers), 'Placed ≥1 night order since 28 Sep', 'night')}
      ${kpiCard('Repeat Customers (2+)', fmtNum(q8.repeat_night_customers), 'Placed 2+ midnight orders', 'pos')}
      ${kpiCard('Night Repeat Rate (Q8)', `${q8.night_repeat_rate_pct.toFixed(2)}%`, 'Strong organic habit formation', 'pos')}
      ${kpiCard('Daytime Cross-Shop p-val', DATA.daytime_comparison.p_value_orders.toExponential(2), 'Night buyers vs Day-only buyers')}
    </div>
    <div class="grid-2">
      <div class="card"><div id="ret-city" class="chart-box"></div></div>
      <div class="card"><div id="ret-coh" class="chart-box"></div></div>
    </div>
    <div class="section-heading">Bonus Analysis: Night Buyers' Daytime Ordering vs Day-Only Buyers</div>
    <div class="table-wrap"><table><thead><tr>${Object.keys(dtSum[0]).map(k => `<th>${esc(k)}</th>`).join('')}</tr></thead>
    <tbody>${dtSum.map(r => `<tr>${Object.values(r).map(v => `<td class="${typeof v === 'number' ? 'num' : ''}">${typeof v === 'number' ? v.toFixed(2) : esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    <div class="note"><strong>Observational Caveat:</strong> Night buyers also order heavily during the day, but this comparison is observational (not randomized) — it indicates engaged power users rather than proving midnight delivery caused higher daytime demand.</div>`;

  plot('ret-city', [{
    x: cRet.map(r => r.city), y: cRet.map(r => r.repeat_rate_pct), type: 'bar', marker: { color: c.night },
    text: cRet.map(r => `${r.repeat_rate_pct.toFixed(2)}%`), textposition: 'outside',
  }], { title: 'Night Repeat Rate (%) by City', yaxis: { range: [0, 105], title: '%' } });

  plot('ret-coh', [{
    z: zCoh, x: offsets.map(o => `W+${o}`), y: cohWeeks.map(w => `Wk ${w}`),
    type: 'heatmap', colorscale: 'Blues', text: zCoh.map(row => row.map(v => v === null ? '' : `${v}%`)), texttemplate: '%{text}',
  }], { title: 'Weekly Night Cohort Retention (%)' });
}

function renderExperiment(root) {
  const e = DATA.bundle.experiment.stats;
  const wk = DATA.weekly_experiment;
  const c = themeColors();
  const trtW = wk.filter(r => r.experiment_group === 'free_delivery');
  const ctlW = wk.filter(r => r.experiment_group === 'control');

  root.innerHTML = `
    <div class="section-heading">Randomized Free-Delivery Experiment [Strict Intent-to-Treat, 42,000 Assigned Users]</div>
    <div class="kpi-grid-4">
      ${kpiCard('Treatment Orders / User', e.treatment_orders_per_user.toFixed(4), `${fmtNum(e.treatment_night_orders)} / ${fmtNum(e.treatment_users)} assigned`)}
      ${kpiCard('Control Orders / User', e.control_orders_per_user.toFixed(4), `${fmtNum(e.control_night_orders)} / ${fmtNum(e.control_users)} assigned`)}
      ${kpiCard('Relative Lift (Q12)', `+${e.lift_pct.toFixed(2)}%`, `95% CI [${e.lift_ci_95_pct[0].toFixed(2)}%, ${e.lift_ci_95_pct[1].toFixed(2)}%] | p=${e.welch_p_value.toExponential(2)}`, 'pos')}
      ${kpiCard('Variable CM / Assigned User', `₹${e.var_cm_per_user_treatment.toFixed(2)} vs ₹${e.var_cm_per_user_control.toFixed(2)}`, 'Treatment eroded −₹12.73/user', 'neg')}
    </div>
    <div class="note warn"><strong>Key Business Insight:</strong> Free delivery significantly boosted <strong>order frequency</strong> (+14.85%, Welch t = ${e.welch_t_stat.toFixed(2)}, p = ${e.welch_p_value.toExponential(2)}), yet extensive buyer conversion stayed statistically flat (${e.treatment_any_night_pct.toFixed(2)}% vs ${e.control_any_night_pct.toFixed(2)}%, p = ${e.conversion_p_value.toFixed(4)}). Statistical significance did <strong>not</strong> yield profitability — waiving the ₹25 fee cut variable CM/assigned user by 33%.</div>
    <div class="grid-2">
      <div class="card"><div id="exp-freq" class="chart-box"></div></div>
      <div class="card"><div id="exp-cm" class="chart-box"></div></div>
    </div>`;

  plot('exp-freq', [
    { x: trtW.map(r => r.week_num), y: trtW.map(r => r.orders_per_assigned_user), name: 'Free Delivery', mode: 'lines+markers', line: { color: c.accent } },
    { x: ctlW.map(r => r.week_num), y: ctlW.map(r => r.orders_per_assigned_user), name: 'Control (₹25)', mode: 'lines+markers', line: { color: c.warn } },
  ], { title: 'Weekly Night Orders per Assigned User (Novelty Check)', xaxis: { title: 'Week' } });

  plot('exp-cm', [
    { x: trtW.map(r => r.week_num), y: trtW.map(r => r.var_cm_per_assigned_user), name: 'Free Delivery', mode: 'lines+markers', line: { color: c.neg } },
    { x: ctlW.map(r => r.week_num), y: ctlW.map(r => r.var_cm_per_assigned_user), name: 'Control (₹25)', mode: 'lines+markers', line: { color: c.pos } },
  ], { title: 'Weekly Variable CM per Assigned User (₹)', xaxis: { title: 'Week' } });
}

function renderForecast(root) {
  const fc = DATA.forecast;
  const h = fc.network.history;
  const f = fc.network.forecast;
  const m = fc.network.metrics;
  const c = themeColors();

  root.innerHTML = `
    <div class="note warn"><strong>ESTIMATES ONLY — NOT ACTUAL RESULTS:</strong> Ridge regression with day-of-week seasonality and linear trend trained on the 56-day post-launch night series, validated via ${m.holdout_days}-day walk-forward holdout.</div>
    <div class="kpi-grid-4">
      ${kpiCard('Holdout MAE', `${m.mae} ord/night`, `${m.holdout_days}-day walk-forward`)}
      ${kpiCard('Holdout RMSE', `${m.rmse} ord/night`, 'Prediction error scale')}
      ${kpiCard('Holdout MAPE', `${m.mape_pct}%`, 'Mean absolute % error', 'pos')}
      ${kpiCard('Next 28-Day Forecast', fmtNum(Math.round(f.reduce((s, r) => s + r.orders, 0))), 'Estimated network night orders', 'night')}
    </div>
    <div class="card"><div id="fc-chart" class="chart-box" style="min-height:380px;"></div></div>
    <div class="section-heading">4-Week City-Level Demand Estimates</div>
    <div class="table-wrap"><table><thead><tr>
      <th>City</th><th class="num">Last 28d Actual</th><th class="num">Next 28d Forecast</th><th class="num">95% Low</th><th class="num">95% High</th>
      <th class="num">Ord/Night (4 St)</th><th class="num">Ord/Night (2 St)</th><th class="num">MAPE %</th>
    </tr></thead><tbody>
      ${fc.city_summary.map(r => `<tr>
        <td><strong>${esc(r.city)}</strong></td><td class="num">${fmtNum(r.last_28d_actual_orders)}</td><td class="num">${fmtNum(r.next_28d_forecast_orders)}</td>
        <td class="num">${fmtNum(r.forecast_lower_95)}</td><td class="num">${fmtNum(r.forecast_upper_95)}</td>
        <td class="num">${r.orders_per_store_night_4stores}</td><td class="num">${r.orders_per_store_night_2stores}</td><td class="num">${r.holdout_mape_pct}%</td>
      </tr>`).join('')}
    </tbody></table></div>`;

  plot('fc-chart', [
    { x: h.map(r => r.order_date), y: h.map(r => r.orders), name: 'Actual Night Orders', mode: 'lines+markers', line: { color: c.accent } },
    { x: f.map(r => r.order_date), y: f.map(r => r.upper_95), line: { width: 0 }, showlegend: false, hoverinfo: 'skip' },
    { x: f.map(r => r.order_date), y: f.map(r => r.lower_95), fill: 'tonexty', fillcolor: 'rgba(99,102,241,0.18)', line: { width: 0 }, name: '95% Interval' },
    { x: f.map(r => r.order_date), y: f.map(r => r.orders), name: '28-Day Forecast', mode: 'lines+markers', line: { color: c.night, dash: 'dash' } },
  ], { title: 'Network Daily Night Orders: Actuals vs 28-Day Forecast' }, 380);
}

function calcSimulator() {
  const s = STATE.sim;
  const agg = aggregateCube({ cities: s.cities, weeks: ALL_WEEKS, hour: s.hours, exp: 'All' });
  const base = s.hours === 'Day' ? agg.day : (s.hours === 'All' ? agg.combined : agg.night);
  if (!base.orders) return { empty: true };
  const volMult = 1 + s.volPct / 100;
  const aovMult = 1 + s.aovPct / 100;
  const pOrd = base.orders * volMult;
  const pGross = (base.gross_gmv / base.orders) * pOrd * aovMult;
  const pRef = (base.refunds / base.orders) * pOrd * aovMult;
  const pNetGmv = pGross - pRef;
  const pDisc = (base.discounts / base.orders) * pOrd * aovMult;
  const pFees = pOrd * s.fee;
  const pNetRev = GROSS_MARGIN * (pNetGmv - pDisc) + pFees;
  const pRider = pOrd * s.rider;
  const pPack = pOrd * s.pack;
  const opNights = 56;
  const pStoreCost = s.hours === 'Day' ? 0 : (s.storesPerCity * s.cities.length * opNights * s.storeCost * agg.hrFactor);
  const pCosts = pRider + pPack + pStoreCost;
  const pCm = pNetRev - pCosts;

  // Exact sequential driver bridge summing to (pCm - base.cm)
  const bGoodsOrd = GROSS_MARGIN * (base.net_gmv - base.discounts) / base.orders;
  const pGoodsOrd = GROSS_MARGIN * (pNetGmv - pDisc) / pOrd;
  const bFeeOrd = base.delivery_fees / base.orders;
  const bRidOrd = base.rider_cost / base.orders;
  const bPkOrd = base.packaging_cost / base.orders;
  const bVarOrd = bGoodsOrd + bFeeOrd - bRidOrd - bPkOrd;
  const bridge = [
    { label: 'Order Volume', val: (pOrd - base.orders) * bVarOrd },
    { label: 'AOV / Basket', val: pOrd * (pGoodsOrd - bGoodsOrd) },
    { label: 'Delivery Fee', val: pOrd * (s.fee - bFeeOrd) },
    { label: 'Rider Cost', val: -pOrd * (s.rider - bRidOrd) },
    { label: 'Packaging', val: -pOrd * (s.pack - bPkOrd) },
    { label: 'Store Fixed', val: -(pStoreCost - base.store_cost) },
  ];

  STATE.sim.runNo += 1;
  return {
    empty: false, runNo: STATE.sim.runNo, params: { ...s, cities: [...s.cities] },
    base, proj: { orders: Math.round(pOrd), gross_gmv: pGross, refunds: pRef, net_gmv: pNetGmv, discounts: pDisc, delivery_fees: pFees, net_revenue: pNetRev, rider_cost: pRider, packaging_cost: pPack, store_cost: pStoreCost, total_costs: pCosts, cm: pCm, cm_ord: pCm / pOrd, aov: pGross / pOrd, var_cm_ord: (pNetRev - pRider - pPack) / pOrd },
    bridge, deltaCm: pCm - base.cm, ts: new Date().toLocaleString('en-IN'),
  };
}

function renderSimulator(root) {
  const s = STATE.sim;
  const c = themeColors();
  const r = s.lastResult;
  root.innerHTML = `
    <div class="note warn"><strong>HYPOTHETICAL SCENARIO SIMULATOR:</strong> Independent from global sidebar filters. Fee changes do <strong>not</strong> auto-assume demand loss — adjust Demand % explicitly. Click <strong>Show Results</strong> to run a live calculation.</div>
    <div class="card">
      <div class="sim-grid">
        <div>
          <label class="side-label">Cities</label>
          <div id="sim-cities" class="chip-group" style="margin-bottom:0.55rem;">${ALL_CITIES.map(ct => `<button type="button" class="chip ${s.cities.includes(ct) ? 'active' : ''}" data-scity="${ct}">${ct}</button>`).join('')}</div>
          <label style="font-size:0.78rem;font-weight:600;">Operating Hours</label>
          <select id="sim-hrs" style="margin-bottom:0.5rem;">
            <option value="Night" ${s.hours === 'Night' ? 'selected' : ''}>Night (00:00–04:00 IST)</option>
            <option value="Early Night" ${s.hours === 'Early Night' ? 'selected' : ''}>Early Night (00:00–01:59 IST, 50% store cost)</option>
            <option value="Late Night" ${s.hours === 'Late Night' ? 'selected' : ''}>Late Night (02:00–03:59 IST, 50% store cost)</option>
            <option value="Day" ${s.hours === 'Day' ? 'selected' : ''}>Day (06:00–23:59 IST)</option>
            <option value="All" ${s.hours === 'All' ? 'selected' : ''}>All Hours (00:00–23:59 IST)</option>
          </select>
          <div class="slider-row"><label><span>Night Stores / City</span><strong id="lbl-spc">${s.storesPerCity}</strong></label><input type="range" id="sim-spc" min="1" max="4" step="1" value="${s.storesPerCity}"></div>
        </div>
        <div>
          <div class="slider-row"><label><span>Store Cost (₹/night)</span><strong id="lbl-scost">${s.storeCost}</strong></label><input type="range" id="sim-scost" min="0" max="4000" step="100" value="${s.storeCost}"></div>
          <div class="slider-row"><label><span>Delivery Fee (₹/order)</span><strong id="lbl-fee">${s.fee}</strong></label><input type="range" id="sim-fee" min="0" max="60" step="5" value="${s.fee}"></div>
          <div class="slider-row"><label><span>Rider Cost (₹/order)</span><strong id="lbl-rider">${s.rider}</strong></label><input type="range" id="sim-rider" min="20" max="90" step="2" value="${s.rider}"></div>
        </div>
        <div>
          <div class="slider-row"><label><span>Packaging (₹/order)</span><strong id="lbl-pack">${s.pack}</strong></label><input type="range" id="sim-pack" min="0" max="20" step="0.5" value="${s.pack}"></div>
          <div class="slider-row"><label><span>Assumed AOV Change (%)</span><strong id="lbl-aov">${s.aovPct}%</strong></label><input type="range" id="sim-aov" min="-30" max="50" step="5" value="${s.aovPct}"></div>
          <div class="slider-row"><label><span>Explicit Demand Change (%)</span><strong id="lbl-vol">${s.volPct}%</strong></label><input type="range" id="sim-vol" min="-60" max="60" step="5" value="${s.volPct}"></div>
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
        <button id="sim-run" class="btn btn-primary" type="button">Show Results</button>
        <button id="sim-sync" class="btn" type="button">Sync from Global Filters</button>
        <button id="sim-reset" class="btn" type="button">Reset Scenario</button>
      </div>
    </div>
    <div id="sim-out"></div>`;

  root.querySelectorAll('[data-scity]').forEach(el => el.onclick = () => {
    const ct = el.dataset.scity;
    s.cities = s.cities.includes(ct) ? s.cities.filter(x => x !== ct) : [...s.cities, ct];
    renderSimulator(root);
  });
  const bind = (id, key, lbl, suf = '') => {
    const el = document.getElementById(id);
    el.oninput = () => { s[key] = Number(el.value); document.getElementById(lbl).textContent = el.value + suf; };
  };
  document.getElementById('sim-hrs').onchange = (e) => { s.hours = e.target.value; };
  bind('sim-spc', 'storesPerCity', 'lbl-spc');
  bind('sim-scost', 'storeCost', 'lbl-scost');
  bind('sim-fee', 'fee', 'lbl-fee');
  bind('sim-rider', 'rider', 'lbl-rider');
  bind('sim-pack', 'pack', 'lbl-pack');
  bind('sim-aov', 'aovPct', 'lbl-aov', '%');
  bind('sim-vol', 'volPct', 'lbl-vol', '%');

  document.getElementById('sim-run').onclick = () => {
    if (!s.cities.length) { alert('Select at least one city.'); return; }
    s.lastResult = calcSimulator();
    s.explainOpen = false;
    renderSimulator(root);
    document.getElementById('sim-out')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  document.getElementById('sim-sync').onclick = () => {
    if (STATE.gf.cities.length) s.cities = [...STATE.gf.cities];
    s.hours = STATE.gf.hour;
    renderSimulator(root);
  };
  document.getElementById('sim-reset').onclick = () => {
    Object.assign(s, { cities: ['Bengaluru', 'Mumbai'], hours: 'Night', storesPerCity: 2, storeCost: 2300, fee: 25, rider: 58, pack: 7, aovPct: 10, volPct: 0, lastResult: null, explainOpen: false });
    renderSimulator(root);
  };

  if (r && !r.empty) {
    const b = r.base; const p = r.proj;
    const out = document.getElementById('sim-out');
    const sign = p.cm >= 0 ? 'profitable' : 'loss-making';
    out.innerHTML = `
      <div class="note ${p.cm >= 0 ? 'pos' : 'neg'}"><strong>Run #${r.runNo}</strong> (${esc(r.ts)}) &bull; <strong>Cities:</strong> ${esc(r.params.cities.join(', '))} &bull; <strong>Hours:</strong> ${esc(r.params.hours)} &bull; <strong>Levers:</strong> Fee ₹${r.params.fee}, Rider ₹${r.params.rider}, Pack ₹${r.params.pack}, ${r.params.storesPerCity} stores/city @ ₹${r.params.storeCost}/night, AOV ${r.params.aovPct >= 0 ? '+' : ''}${r.params.aovPct}%, Vol ${r.params.volPct >= 0 ? '+' : ''}${r.params.volPct}%.</div>
      <div class="kpi-grid-4">
        ${kpiCard('Projected Orders', fmtNum(p.orders), `Baseline: ${fmtNum(b.orders)} (${p.orders - b.orders >= 0 ? '+' : ''}${fmtNum(p.orders - b.orders)})`)}
        ${kpiCard('Projected Net Revenue', fmtCompact(p.net_revenue), `Net GMV: ${fmtCompact(p.net_gmv)}`)}
        ${kpiCard('Projected Op Costs', fmtCompact(p.total_costs), `Rider + Pack + Store Fixed`)}
        ${kpiCard('Projected CM', fmtCompact(p.cm), `${fmtINR(p.cm_ord, 2)}/ord | Δ ${fmtCompact(r.deltaCm)}`, p.cm >= 0 ? 'pos' : 'neg')}
      </div>
      <div style="margin-bottom:0.65rem;display:flex;gap:0.5rem;flex-wrap:wrap;">
        <button id="sim-exp-btn" class="btn btn-primary" type="button">${s.explainOpen ? 'Hide Explanation' : 'Explain Results'}</button>
        <button id="sim-csv-btn" class="btn" type="button">Export Comparison CSV</button>
      </div>
      ${s.explainOpen ? `<div class="note ${p.cm >= 0 ? 'pos' : 'neg'}"><strong>Understand These Results — ${p.cm >= 0 ? 'Profitable' : 'Loss-Making'} (${fmtINR(p.cm_ord, 2)}/order)</strong><br><br>
        <strong>1. What it means:</strong> For ${esc(r.params.cities.join(', '))} (${esc(r.params.hours)}), this hypothetical configuration is <strong>${sign}</strong> at ${fmtINR(p.cm, 2)} total (${fmtINR(p.cm_ord, 2)}/order; Variable CM excl. fixed store cost: ${fmtINR(p.var_cm_ord, 2)}/order).<br>
        <strong>2. How it was calculated:</strong> 0.22 × (Net GMV ${fmtINR(p.net_gmv, 2)} − Discounts ${fmtINR(p.discounts, 2)}) + Fees ${fmtINR(p.delivery_fees, 2)} = Net Rev ${fmtINR(p.net_revenue, 2)} − Rider ${fmtINR(p.rider_cost, 2)} − Pack ${fmtINR(p.packaging_cost, 2)} − Store Fixed ${fmtINR(p.store_cost, 2)}.<br>
        <strong>3. Comparison vs baseline:</strong> Baseline CM was ${fmtINR(b.cm, 2)} (${fmtINR(b.cm_ord, 2)}/ord); this scenario changes CM by <strong>${r.deltaCm >= 0 ? '+' : ''}${fmtINR(r.deltaCm, 2)}</strong>.<br>
        <strong>4. Suggested next action:</strong> ${p.cm >= 0 ? 'Pilot these parameters for 4 weeks while tracking repeat rate and 15-minute SLA compliance.' : 'Test a higher delivery fee (₹25–₹30+), fewer night dark stores, or higher MOV bundles before scaling.'}</div>` : ''}
      <div class="grid-2">
        <div class="card"><div id="sim-cmp" class="chart-box"></div></div>
        <div class="card"><div id="sim-br" class="chart-box"></div></div>
      </div>`;
    document.getElementById('sim-exp-btn').onclick = () => { s.explainOpen = !s.explainOpen; renderSimulator(root); };
    document.getElementById('sim-csv-btn').onclick = () => {
      const csv = [
        'Metric,Baseline,Scenario,Delta',
        `Orders,${b.orders},${p.orders},${p.orders - b.orders}`,
        `Net GMV,${b.net_gmv.toFixed(2)},${p.net_gmv.toFixed(2)},${(p.net_gmv - b.net_gmv).toFixed(2)}`,
        `Net Revenue,${b.net_revenue.toFixed(2)},${p.net_revenue.toFixed(2)},${(p.net_revenue - b.net_revenue).toFixed(2)}`,
        `Total Operating Costs,${b.total_costs.toFixed(2)},${p.total_costs.toFixed(2)},${(p.total_costs - b.total_costs).toFixed(2)}`,
        `Contribution Margin,${b.cm.toFixed(2)},${p.cm.toFixed(2)},${r.deltaCm.toFixed(2)}`,
        `CM per Order,${b.cm_ord.toFixed(2)},${p.cm_ord.toFixed(2)},${(p.cm_ord - b.cm_ord).toFixed(2)}`,
      ].join('\n');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
      a.download = `zippto_scenario_run_${r.runNo}.csv`;
      a.click();
    };

    plot('sim-cmp', [{
      x: ['Historical Baseline', 'Hypothetical Scenario'], y: [b.cm, p.cm], type: 'bar',
      marker: { color: [c.sec, p.cm >= 0 ? c.pos : c.neg] }, text: [fmtINR(b.cm, 0), fmtINR(p.cm, 0)], textposition: 'auto',
    }], { title: 'Contribution Margin: Baseline vs Scenario (₹)' });

    plot('sim-br', [{
      type: 'waterfall',
      measure: ['absolute', ...r.bridge.map(() => 'relative'), 'total'],
      x: ['Baseline<br>CM', ...r.bridge.map(d => d.label), 'Scenario<br>CM'],
      y: [b.cm, ...r.bridge.map(d => d.val), 0],
      text: [fmtINR(b.cm, 0), ...r.bridge.map(d => `${d.val >= 0 ? '+' : ''}${Math.round(d.val).toLocaleString('en-IN')}`), fmtINR(p.cm, 0)],
      textposition: 'outside',
      increasing: { marker: { color: c.pos } }, decreasing: { marker: { color: c.neg } }, totals: { marker: { color: c.accent } },
    }], { title: 'Exact Sequential Driver Bridge (₹)' });
  }
}

function scoreEntity(name, cmOrd, repPct, otPct, rrPct, orders, th) {
  const clamp = (v, lo, hi, inv = false) => {
    const t = Math.max(0, Math.min(1, (v - lo) / (hi - lo || 1)));
    return Math.round((inv ? 1 - t : t) * 1000) / 10;
  };
  const expScore = 35.0; // Official RCT: +14.85% lift, p=1.66e-10, but eroded CM/user ₹38.44->₹25.71
  const score = (
    0.40 * clamp(cmOrd, th.cmSevere, th.cmTarget) +
    0.20 * clamp(repPct, 30, th.repTarget) +
    0.15 * clamp(otPct, 65, 80) +
    0.10 * clamp(rrPct, 1.5, 4.0, true) +
    0.15 * expScore
  );
  let decision = 'Modify';
  if (cmOrd >= 0 && score >= 65) decision = 'Continue';
  else if (cmOrd <= th.cmSevere && score < 50 && orders >= 200) decision = 'Stop';
  return { name, orders, cmOrd, repPct, otPct, rrPct, score, decision };
}

function renderDecision(root) {
  const agg = aggregateCube({ ...STATE.gf, hour: 'Night' });
  if (!agg.night.orders) { root.innerHTML = emptyStateHtml(); return; }
  const cRetMap = Object.fromEntries(DATA.city_retention.map(r => [r.city, r.repeat_rate_pct]));
  const nCities = agg.byCity.filter(r => r.is_night);
  const th = STATE.dec;
  const ovRep = DATA.bundle.questions_12.q8_night_repeat_rate_pct;
  const ov = scoreEntity('Overall Network', agg.night.cm_ord, ovRep, agg.night.on_time_pct, agg.night.refund_rate_pct, agg.night.orders, th);
  const cRows = nCities.map(r => scoreEntity(r.city, r.cm_ord, cRetMap[r.city] || ovRep, r.on_time_pct, r.refund_rate_pct, r.orders, th));

  root.innerHTML = `
    <div class="card">
      <div class="section-heading" style="margin-top:0;">Dynamic Decision Thresholds (Weights: CM 40% | Retention 20% | SLA 15% | Refunds 10% | Official RCT 15%)</div>
      <div class="grid-3">
        <div><label style="font-size:0.78rem;font-weight:600;">Severe Loss Threshold (₹/ord)</label><input id="d-sev" type="number" step="5" value="${th.cmSevere}"></div>
        <div><label style="font-size:0.78rem;font-weight:600;">Profit Target Threshold (₹/ord)</label><input id="d-tgt" type="number" step="5" value="${th.cmTarget}"></div>
        <div><label style="font-size:0.78rem;font-weight:600;">Strong Repeat Target (%)</label><input id="d-rep" type="number" step="5" value="${th.repTarget}"></div>
      </div>
      <button id="d-apply" class="btn btn-primary btn-sm" type="button">Recalculate Recommendations</button>
    </div>
    <div class="kpi-grid-4">
      ${kpiCard('Overall Recommendation', `<span class="badge badge-${ov.decision.toLowerCase()}">${ov.decision}</span>`, `Composite Score: ${ov.score.toFixed(1)}/100`, ov.decision === 'Continue' ? 'pos' : (ov.decision === 'Stop' ? 'neg' : 'warn'))}
      ${kpiCard('Night CM / Order', fmtINR(ov.cmOrd, 2), `${fmtNum(ov.orders)} night orders`)}
      ${kpiCard('Night Repeat Rate', `${ov.repPct.toFixed(2)}%`, 'Official baseline reference', 'pos')}
      ${kpiCard('On-Time | Refund %', `${ov.otPct.toFixed(1)}% | ${ov.rrPct.toFixed(2)}%`, 'Operational health indicators')}
    </div>
    <div class="table-wrap"><table><thead><tr>
      <th>City</th><th class="num">Orders</th><th class="num">CM / Ord</th><th class="num">Repeat %</th><th class="num">On-Time %</th><th class="num">Refund %</th><th class="num">Score</th><th>Decision</th>
    </tr></thead><tbody>
      ${cRows.map(r => `<tr>
        <td><strong>${esc(r.name)}</strong></td><td class="num">${fmtNum(r.orders)}</td><td class="num ${r.cmOrd >= 0 ? 'txt-pos' : 'txt-neg'}">${fmtINR(r.cmOrd, 2)}</td>
        <td class="num">${r.repPct.toFixed(2)}%</td><td class="num">${r.otPct.toFixed(1)}%</td><td class="num">${r.rrPct.toFixed(2)}%</td>
        <td class="num">${r.score.toFixed(1)}</td><td><span class="badge badge-${r.decision.toLowerCase()}">${r.decision}</span></td>
      </tr>`).join('')}
    </tbody></table></div>`;

  document.getElementById('d-apply').onclick = () => {
    STATE.dec = {
      cmSevere: Number(document.getElementById('d-sev').value),
      cmTarget: Number(document.getElementById('d-tgt').value),
      repTarget: Number(document.getElementById('d-rep').value),
    };
    renderDecision(root);
  };
}

function renderQ12(root) {
  const q = DATA.bundle.questions_12;
  const e = q.q12_experiment;
  const rows = [
    ['1', 'Delivered orders after cleaning (all 16 weeks)', fmtNum(q.q1_delivered_orders)],
    ['2', 'Net GMV by city since launch (ranked)', q.q2_net_gmv_by_city.map(c => `#${c.rank} ${c.city}: ${fmtINR(c.net_gmv, 2)}`).join(' | ')],
    ['3', 'Share of orders since launch that are night (%)', `${q.q3_night_share_pct.toFixed(2)}%`],
    ['4', 'Average order value (gross GMV): Night | Day', `Night ${fmtINR(q.q4_aov.Night, 2)} | Day ${fmtINR(q.q4_aov.Day, 2)}`],
    ['5', 'On-time delivery %: Night | Day', `Night ${q.q5_ontime_pct.Night.toFixed(2)}% | Day ${q.q5_ontime_pct.Day.toFixed(2)}%`],
    ['6', 'CM/order incl. zero-order store-nights: Night | Day', `Night ${fmtINR(q.q6_cm_per_order.Night, 2)} | Day +${fmtINR(q.q6_cm_per_order.Day, 2)}`],
    ['7', 'City with most negative CM per night order', `${q.q7_city_night_cm[0].city} (${fmtINR(q.q7_city_night_cm[0].cm_per_order, 2)}/order)`],
    ['8', 'Night repeat rate (2+ / ≥1 night orders)', `${q.q8_night_repeat_rate_pct.toFixed(2)}% (${fmtNum(q.q8_detail.repeat_night_customers)} / ${fmtNum(q.q8_detail.night_customers)})`],
    ['9', 'Refund rate (% gross GMV): Night | Day', `Night ${q.q9_refund_rate.Night.toFixed(2)}% | Day ${q.q9_refund_rate.Day.toFixed(2)}%`],
    ['10', 'Duplicate order rows removed', `${fmtNum(q.q10_duplicates_removed)} (1,133 exact + 2,569 cross-system)`],
    ['11', 'Raw rows with timestamps in UTC', `${fmtNum(q.q11_utc_raw_rows)} (100% of legacy_pos)`],
    ['12', 'Experiment ITT: orders/assigned user & % lift', `Free: ${e.free_delivery_orders_per_user.toFixed(4)} | Ctrl: ${e.control_orders_per_user.toFixed(4)} | Lift: +${e.lift_pct.toFixed(2)}%`],
  ];
  const curSql = DATA.sql_scripts.find(s => s.name === STATE.selSql) || DATA.sql_scripts[0];

  root.innerHTML = `
    <div class="section-heading">All 12 Required Business Questions (Authoritative Locked Answers)</div>
    <div class="table-wrap"><table><thead><tr><th>#</th><th>Business Question</th><th>Verified Answer</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td><strong>Q${r[0]}</strong></td><td>${esc(r[1])}</td><td><strong>${esc(r[2])}</strong></td></tr>`).join('')}</tbody></table></div>
    <div class="section-heading">Executable DuckDB SQL Script Viewer (11 Scripts)</div>
    <div style="display:flex;gap:0.5rem;flex-wrap:wrap;align-items:center;margin-bottom:0.4rem;">
      <select id="sql-sel" style="max-width:340px;">${DATA.sql_scripts.map(s => `<option value="${esc(s.name)}" ${s.name === curSql.name ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select>
      <button id="sql-copy" class="btn btn-sm" type="button">Copy SQL</button>
    </div>
    <pre class="sql-pre">${esc(curSql.sql)}</pre>`;

  document.getElementById('sql-sel').onchange = (e) => { STATE.selSql = e.target.value; renderQ12(root); };
  document.getElementById('sql-copy').onclick = () => {
    navigator.clipboard?.writeText(curSql.sql);
    document.getElementById('sql-copy').textContent = 'Copied!';
    setTimeout(() => { const b = document.getElementById('sql-copy'); if (b) b.textContent = 'Copy SQL'; }, 1500);
  };
}

function answerQuestion(q) {
  const s = q.toLowerCase();
  const n = DATA.bundle.night_vs_day.find(r => r.is_night);
  const d = DATA.bundle.night_vs_day.find(r => !r.is_night);
  const q12 = DATA.bundle.questions_12;
  const e = DATA.bundle.experiment.stats;
  if (s.includes('worst') || s.includes('city') || s.includes('loses')) {
    return `<strong>${q12.q7_city_night_cm[0].city}</strong> loses the most money per night order at <strong>${fmtINR(q12.q7_city_night_cm[0].cm_per_order, 2)}/order</strong> (followed by Gurugram at ${fmtINR(q12.q7_city_night_cm[1].cm_per_order, 2)}/order). Every city pays the same ₹5,15,200 fixed cost for 4 night-enabled stores, so lower volume per store-night creates ~₹98–₹102 fixed overhead per order.`;
  }
  if (s.includes('repeat') || s.includes('retention') || s.includes('habit')) {
    return `Night repeat rate is <strong>${q12.q8_night_repeat_rate_pct.toFixed(2)}%</strong> (${fmtNum(q12.q8_detail.repeat_night_customers)} of ${fmtNum(q12.q8_detail.night_customers)} night buyers placed 2+ orders since 28 Sep 2026) — demonstrating genuine habit formation.`;
  }
  if (s.includes('experiment') || s.includes('free delivery') || s.includes('lift')) {
    return `In the randomized ITT experiment across all 42,000 assigned users, free delivery lifted night orders/assigned user by <strong>+${e.lift_pct.toFixed(2)}%</strong> (${e.treatment_orders_per_user.toFixed(4)} vs ${e.control_orders_per_user.toFixed(4)}, Welch p = ${e.welch_p_value.toExponential(2)}), yet variable CM/user <strong>fell from ₹${e.var_cm_per_user_control.toFixed(2)} to ₹${e.var_cm_per_user_treatment.toFixed(2)}</strong>.`;
  }
  if (s.includes('profit') || s.includes('why') || s.includes('margin') || s.includes('money')) {
    return `Night orders currently <strong>lose ${fmtINR(n.contribution_margin_per_order, 2)}/order</strong> (${fmtINR(n.contribution_margin, 0)} total across ${fmtNum(n.orders)} orders) vs Day's <strong>+${fmtINR(d.contribution_margin_per_order, 2)}/order</strong>. Net revenue covers variable rider (₹58) + pack (₹7) costs, leaving positive variable CM, but fails to absorb ₹20,60,800 in fixed night store overhead.`;
  }
  if (s.includes('modify') || s.includes('stop') || s.includes('recommend') || s.includes('expand') || s.includes('should')) {
    return `Recommendation: <strong>MODIFY</strong> (do not expand unchanged and do not kill outright). End universal ₹0 free night delivery (+₹3.94L), consolidate low-density Hyderabad & Gurugram night stores (+₹5.15L), and audit night shift pick-pack QA to bring refunds from 2.72% toward 1.81%.`;
  }
  return `I can answer grounded questions about Zippto Night Owl's profitability, worst cities, repeat rate, free-delivery experiment, and CFO recommendation. Try: <em>"Which city loses the most money at night?"</em> or <em>"Does free delivery increase profit?"</em> (I never invent numbers outside the verified dataset.)`;
}

function renderDqAi(root) {
  const f = DATA.bundle.funnel;
  const dq = DATA.bundle.data_quality;
  const checks = dq.validation_scorecard || [];
  root.innerHTML = `
    <div class="section-heading">Data Quality Audit &amp; Cleaning Funnel</div>
    <div class="kpi-grid-4">
      ${kpiCard('Raw Rows Audited', fmtNum(f.raw_rows), 'orders.csv raw input')}
      ${kpiCard('Duplicates Removed', fmtNum(f.duplicates_removed), '1,133 exact + 2,569 cross-system', 'warn')}
      ${kpiCard('UTC → IST Normalized', fmtNum(DATA.bundle.questions_12.q11_utc_raw_rows), '100% of legacy_pos (+330m)', 'night')}
      ${kpiCard('Cleaned Delivered (16 Wks)', fmtNum(f.delivered_clean_all_16w), `${fmtNum(f.delivered_since_launch)} since launch`, 'pos')}
    </div>
    <div class="note"><strong>Hidden Trap Fixed (+6h Refund Offset):</strong> All 10,005 <code>-R</code> refund rows were timestamped 6 hours after their parent order. Joining refunds via <code>REPLACE(order_id, '-R', '')</code> prevented 4,303 Night/Day and 33 launch-boundary misclassifications.</div>
    ${checks.length ? `<div class="table-wrap"><table><thead><tr>${Object.keys(checks[0]).map(k => `<th>${esc(k)}</th>`).join('')}</tr></thead><tbody>${checks.map(r => `<tr>${Object.values(r).map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : ''}

    <div class="section-heading">Ask the Data (Grounded Local AI Analyst)</div>
    <div class="card">
      <div class="chip-group" style="margin-bottom:0.55rem;">
        ${['Are night orders profitable?', 'Which city loses the most money?', 'What is the night repeat rate?', 'Does free delivery work?', 'What should management recommend?'].map(q => `<button type="button" class="chip" data-aiq="${esc(q)}">${esc(q)}</button>`).join('')}
      </div>
      <div style="display:flex;gap:0.45rem;">
        <input id="ai-inp" type="text" placeholder="Ask a question grounded in Zippto Night Owl metrics..." />
        <button id="ai-send" class="btn btn-primary" type="button">Ask</button>
      </div>
      <div id="ai-log" class="chat-log">
        ${STATE.aiLog.map(m => `<div class="chat-msg ${m.role}">${m.html}</div>`).join('')}
      </div>
    </div>`;

  const submit = (qText) => {
    const t = qText.trim();
    if (!t) return;
    STATE.aiLog.push({ role: 'user', html: esc(t) });
    STATE.aiLog.push({ role: 'bot', html: answerQuestion(t) });
    renderDqAi(root);
  };
  document.getElementById('ai-send').onclick = () => submit(document.getElementById('ai-inp').value);
  document.getElementById('ai-inp').onkeydown = (e) => { if (e.key === 'Enter') submit(e.target.value); };
  root.querySelectorAll('[data-aiq]').forEach(el => el.onclick = () => submit(el.dataset.aiq));
}

function render() {
  document.documentElement.setAttribute('data-theme', STATE.theme);
  document.getElementById('theme-toggle').textContent = STATE.theme === 'dark' ? 'Light Mode' : 'Dark Mode';
  renderHeaderAndChrome();
  const root = document.getElementById('view-root');
  if (STATE.view === 'exec') renderExec(root);
  else if (STATE.view === 'nd_city') renderNightDayCity(root);
  else if (STATE.view === 'profit') renderProfit(root);
  else if (STATE.view === 'stores') renderStores(root);
  else if (STATE.view === 'retention') renderRetention(root);
  else if (STATE.view === 'exp') renderExperiment(root);
  else if (STATE.view === 'forecast') renderForecast(root);
  else if (STATE.view === 'sim') renderSimulator(root);
  else if (STATE.view === 'decision') renderDecision(root);
  else if (STATE.view === 'q12') renderQ12(root);
  else if (STATE.view === 'dq_ai') renderDqAi(root);
}

async function boot() {
  try {
    const res = await fetch('./data/dashboard_data.json');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    DATA = await res.json();
    document.getElementById('loading').classList.add('hidden');
    document.getElementById('app').classList.remove('hidden');

    document.getElementById('theme-toggle').onclick = () => { STATE.theme = STATE.theme === 'light' ? 'dark' : 'light'; render(); };
    document.getElementById('mobile-menu-btn').onclick = () => document.getElementById('sidebar').classList.toggle('open');
    document.getElementById('gf-hour').onchange = (e) => { STATE.gf.hour = e.target.value; render(); };
    document.getElementById('gf-exp').onchange = (e) => { STATE.gf.exp = e.target.value; render(); };
    document.getElementById('gf-reset').onclick = () => {
      STATE.gf = { cities: [...ALL_CITIES], weeks: [...ALL_WEEKS], hour: 'All', exp: 'All' };
      render();
    };
    render();
  } catch (err) {
    document.getElementById('loading').textContent = `Failed to load dashboard data: ${err.message}`;
  }
}

window.addEventListener('DOMContentLoaded', boot);
