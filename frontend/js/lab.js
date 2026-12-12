/* Accenove Lab. Reads the evidence feed once a second and draws everything from it.
   Rules this file keeps:
   - Every number comes from /api/lab/feed (stored rows) or from a scenario result the server returned.
   - Nothing is estimated, smoothed into fake values or pre-filled. Empty data shows as empty.
   - Animations only replay events that really arrived. */
(() => {
  'use strict';
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const NS = 'http://www.w3.org/2000/svg';
  const HEADERS = { 'x-accenove-demo': '1' };
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const inr = paise => '₹' + Math.round(paise / 100).toLocaleString('en-IN');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const svg = (tag, attrs = {}, parent) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (parent) parent.appendChild(el);
    return el;
  };
  const fmtMs = ms => ms == null ? '–' : ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + ' s';
  const clockTime = at => new Date(at * 1000).toLocaleTimeString('en-GB', { hour12: false });
  const human = code => String(code || '').toLowerCase().replace(/_/g, ' ');

  const state = {
    cursor: 0, events: [], feed: null, scenarios: [], results: {}, selected: null,
    session: { events: 0, blocked: 0 }, filter: 'all', running: false, failures: 0, firstLoad: true,
  };

  // ------------------------------------------------------------ pipeline gates
  // Each evidence row is drawn at the gate that handled it. Payment-time refusals are split by what failed.
  const GATES = [
    { key: 'agent', title: 'Agent', sub: 'proposes only', icon: 'M12 3l2.2 4.6L19 9l-3.5 3.4.8 4.9L12 15l-4.3 2.3.8-4.9L5 9l4.8-1.4z' },
    { key: 'cart', title: 'Cart', sub: 'server prices', icon: 'M5 7h14l-1.5 9h-11zM9 7a3 3 0 0 1 6 0' },
    { key: 'checkout', title: 'Checkout', sub: 'freeze + hash', icon: 'M6 4h12v16H6zM9 9h6M9 13h6M9 17h3' },
    { key: 'approval', title: 'Approval', sub: 'customer only', icon: 'M12 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM5 20c1-4 4-6 7-6s6 2 7 6' },
    { key: 'mandate', title: 'Mandate', sub: 'HMAC signed', icon: 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6zM12 15v2' },
    { key: 'token', title: 'Token', sub: 'single use', icon: 'M15 7a4 4 0 1 1-3.9 5H4v3h3v-3M15 9h.01' },
    { key: 'payment', title: 'Payment gate', sub: 'scope + budget', icon: 'M4 7h16v10H4zM4 11h16M8 15h3' },
    { key: 'settled', title: 'Settled', sub: 'atomic, once', icon: 'M5 12l4 4 10-10' },
  ];
  const MANDATE_CODES = new Set(['MISSING_MANDATE', 'MANDATE_MALFORMED', 'INVALID_SIGNATURE', 'MANDATE_UNKNOWN', 'MANDATE_EXPIRED', 'MANDATE_REPLAY', 'IDENTITY_MISMATCH']);
  const TOKEN_CODES = new Set(['MISSING_TOKEN', 'INVALID_TOKEN', 'TOKEN_ALREADY_USED', 'TOKEN_EXPIRED']);
  function gateOf(row) {
    const s = row.stage;
    if (s.startsWith('agent_')) return 'agent';
    if (s === 'cart_update') return 'cart';
    if (s === 'checkout_request') return 'checkout';
    if (s === 'customer_approve' || s === 'customer_reject') return 'approval';
    if (s === 'mandate_issue') return 'mandate';
    if (s === 'token_issue') return 'token';
    if (s === 'settlement') return 'settled';
    if (s === 'payment_gate') return MANDATE_CODES.has(row.reason_code) ? 'mandate' : TOKEN_CODES.has(row.reason_code) ? 'token' : 'payment';
    return null; // lab summaries and latency measurements are not pipeline steps
  }
  const isBlocked = row => row.decision === 'blocked' || row.decision === 'failed';

  // Wide: one row of eight gates. Narrow (split view): two rows that snake, so every gate stays readable.
  const pipe = { svg: null, nodes: {}, layer: null, pts: {}, cols: 0 };
  function buildPipeline() {
    const root = $('#pipeline');
    const cols = root.parentElement.clientWidth < 760 ? 4 : 8;
    if (cols === pipe.cols) return;
    pipe.cols = cols;
    root.innerHTML = '';
    pipe.svg = root;
    const defs = svg('defs', {}, root);
    const grad = svg('linearGradient', { id: 'wireGrad', x1: 0, x2: 1 }, defs);
    svg('stop', { offset: '0', 'stop-color': '#a100ff' }, grad);
    svg('stop', { offset: '1', 'stop-color': '#ff4fd8' }, grad);
    const glow = svg('filter', { id: 'glow', x: '-1', y: '-1', width: '3', height: '3' }, defs);
    svg('feGaussianBlur', { stdDeviation: '2.4', result: 'b' }, glow);
    const merge = svg('feMerge', {}, glow);
    svg('feMergeNode', { in: 'b' }, merge);
    svg('feMergeNode', { in: 'SourceGraphic' }, merge);

    const W = cols === 8 ? 1200 : 620, rowH = 170, top = 84;
    const left = 70, right = W - 70, step = (right - left) / (cols - 1);
    GATES.forEach((g, i) => {
      const row = Math.floor(i / cols), col = i % cols;
      const x = left + (row % 2 ? cols - 1 - col : col) * step;  // second row runs right to left
      pipe.pts[g.key] = { x, y: top + row * rowH, i };
    });
    const rows = Math.ceil(GATES.length / cols), H = top + (rows - 1) * rowH + 126;
    root.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const d = GATES.map((g, i) => `${i ? 'L' : 'M'}${pipe.pts[g.key].x} ${pipe.pts[g.key].y}`).join('');
    const wire = d; // straight segments; in two rows the change of row is a vertical drop
    svg('path', { class: 'wire', d: wire, 'stroke-linejoin': 'round' }, root);
    svg('path', { class: 'wire-glow', d: wire, 'stroke-linejoin': 'round' }, root);
    pipe.layer = svg('g', {}, root);
    GATES.forEach(g => {
      const { x, y } = pipe.pts[g.key];
      const node = svg('g', { class: 'node', transform: `translate(${x} ${y})` }, root);
      svg('rect', { x: -52, y: -38, width: 104, height: 76, rx: 18 }, node);
      svg('path', { class: 'icon', d: g.icon, transform: 'translate(-12 -30)' }, node);
      const t = svg('text', { class: 'title', 'text-anchor': 'middle', y: 14 }, node); t.textContent = g.title;
      const s = svg('text', { class: 'sub', 'text-anchor': 'middle', y: 28 }, node); s.textContent = g.sub;
      const ok = svg('text', { class: 'count-ok', 'text-anchor': 'middle', x: -24, y: 66 }, node); ok.textContent = '0';
      const okl = svg('text', { class: 'count-label', 'text-anchor': 'middle', x: -24, y: 79 }, node); okl.textContent = 'passed';
      const bad = svg('text', { class: 'count-bad', 'text-anchor': 'middle', x: 24, y: 66 }, node); bad.textContent = '0';
      const badl = svg('text', { class: 'count-label', 'text-anchor': 'middle', x: 24, y: 79 }, node); badl.textContent = 'blocked';
      const tip = svg('title', {}, node); tip.textContent = g.title;
      pipe.nodes[g.key] = { node, ok, bad, tip };
    });
    const note = svg('text', { x: W / 2, y: H - 8, 'text-anchor': 'middle', class: 'count-label' }, root);
    note.textContent = cols === 8 ? 'All-time counts from audit_events. The agent gate counts proposals and tool steps; it has no payment authority.'
      : 'All-time counts from audit_events. The agent proposes only.';
    if (state.feed) renderGateCounts(state.feed.gates);
  }

  function renderGateCounts(rows) {
    const totals = Object.fromEntries(GATES.map(g => [g.key, { ok: 0, bad: 0, reasons: {} }]));
    for (const r of rows) {
      const gate = gateOf(r);
      if (!gate) continue;
      const t = totals[gate];
      if (isBlocked(r)) { t.bad += r.n; t.reasons[r.reason_code] = (t.reasons[r.reason_code] || 0) + r.n; } else t.ok += r.n;
    }
    for (const g of GATES) {
      const n = pipe.nodes[g.key], t = totals[g.key];
      tween(n.ok, t.ok); tween(n.bad, t.bad);
      const reasons = Object.entries(t.reasons).sort((a, b) => b[1] - a[1]).map(([c, k]) => `${c} ${k}`).join(', ');
      n.tip.textContent = `${g.title}: ${t.ok} passed, ${t.bad} blocked${reasons ? ' (' + reasons + ')' : ''}`;
    }
  }

  // A particle runs from the start of the pipeline to the gate of the row, then passes or bursts.
  let particleQueue = [], particleTimer = null;
  function queueParticles(rows) {
    for (const r of rows) { const gate = gateOf(r); if (gate) particleQueue.push({ gate, blocked: isBlocked(r), code: r.reason_code, agent: gate === 'agent' }); }
    if (particleQueue.length > 40) particleQueue = particleQueue.slice(-40);
    if (!particleTimer) drainParticles();
  }
  function drainParticles() {
    const p = particleQueue.shift();
    if (!p) { particleTimer = null; return; }
    fireParticle(p);
    particleTimer = setTimeout(drainParticles, reduced ? 0 : Math.max(70, 260 - particleQueue.length * 12));
  }
  // Position along the wire after travelling `dist` units from the first gate.
  function along(dist) {
    let prev = pipe.pts.agent;
    for (const g of GATES.slice(1)) {
      const p = pipe.pts[g.key], len = Math.hypot(p.x - prev.x, p.y - prev.y);
      if (dist <= len) return { x: prev.x + (p.x - prev.x) * (dist / len), y: prev.y + (p.y - prev.y) * (dist / len) };
      dist -= len; prev = p;
    }
    return prev;
  }
  function distanceTo(key) {
    let total = 0, prev = pipe.pts.agent;
    for (const g of GATES.slice(1, pipe.pts[key].i + 1)) { const p = pipe.pts[g.key]; total += Math.hypot(p.x - prev.x, p.y - prev.y); prev = p; }
    return total;
  }
  function fireParticle({ gate, blocked, code, agent }) {
    const end = pipe.pts[gate], total = distanceTo(gate);
    const color = blocked ? 'var(--bad)' : agent ? 'var(--agent)' : 'var(--ok)';
    const node = pipe.nodes[gate].node;
    const flash = () => { node.classList.remove('hit', 'hit-bad'); void node.getBBox(); node.classList.add(blocked ? 'hit-bad' : 'hit'); };
    if (reduced) { flash(); return; }
    const dot = svg('circle', { class: 'particle', r: 6, cx: pipe.pts.agent.x, cy: pipe.pts.agent.y, fill: color }, pipe.layer);
    const duration = 380 + total * 0.55;
    const t0 = performance.now();
    const frame = now => {
      const k = Math.min(1, (now - t0) / duration), p = along(total * (1 - Math.pow(1 - k, 3)));
      dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y);
      if (k < 1) return requestAnimationFrame(frame);
      flash();
      if (blocked) burst(end, code); else if (gate === 'settled') ring(end);
      dot.style.transformOrigin = `${end.x}px ${end.y}px`;
      dot.animate([{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(2.4)' }], { duration: 420, easing: 'ease-out' }).onfinish = () => dot.remove();
    };
    requestAnimationFrame(frame);
  }
  function burst({ x, y }, code) {
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * Math.PI * 2, d = 26 + Math.random() * 18;
      const s = svg('circle', { r: 2.6, cx: x, cy: y, fill: 'var(--bad)' }, pipe.layer);
      s.animate([{ transform: 'translate(0,0)', opacity: 1 }, { transform: `translate(${Math.cos(a) * d}px,${Math.sin(a) * d}px)`, opacity: 0 }],
        { duration: 650, easing: 'cubic-bezier(.2,.8,.2,1)' }).onfinish = () => s.remove();
    }
    const tag = svg('g', { class: 'tag' }, pipe.layer);
    const w = Math.max(70, code.length * 6.4 + 16);
    svg('rect', { x: x - w / 2, y: y - 72, width: w, height: 20, rx: 10 }, tag);
    const t = svg('text', { x, y: y - 58, 'text-anchor': 'middle' }, tag); t.textContent = code;
    tag.animate([{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'translateY(0)', offset: .15 }, { opacity: 1, offset: .8 }, { opacity: 0, transform: 'translateY(-6px)' }],
      { duration: 2200, easing: 'ease-out' }).onfinish = () => tag.remove();
  }
  function ring({ x, y }) {
    const c = svg('circle', { r: 40, cx: x, cy: y, fill: 'none', stroke: 'var(--ok)', 'stroke-width': 2 }, pipe.layer);
    c.style.transformOrigin = `${x}px ${y}px`;
    c.animate([{ transform: 'scale(.9)', opacity: .9 }, { transform: 'scale(1.5)', opacity: 0 }], { duration: 900, easing: 'ease-out' }).onfinish = () => c.remove();
  }

  // ------------------------------------------------------------ number tween
  function tween(el, to, format = v => Math.round(v).toLocaleString('en-IN')) {
    const known = el.dataset.v !== undefined, from = Number(el.dataset.v ?? 0);
    el.dataset.v = to;
    if (known && from === to) return;
    if (reduced || state.firstLoad) { el.textContent = format(to); return; }
    const t0 = performance.now(), d = 600;
    const step = now => {
      const k = Math.min(1, (now - t0) / d);
      el.textContent = format(from + (to - from) * (1 - Math.pow(1 - k, 3)));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------ KPI instruments
  function renderKpis(feed) {
    const { lab, kpis, payments, latency_samples: lat } = feed;
    // KPI 1: attack block rate, from the lab's own summary rows.
    const runs = lab.attack_runs, blocked = lab.attacks_blocked;
    const rate = runs ? blocked / runs : null;
    const arc = $('#kpi-block .arc');
    arc.style.strokeDashoffset = 314.16 * (1 - (rate ?? 0));
    arc.style.stroke = rate == null || rate === 1 ? 'var(--ok)' : 'var(--bad)';
    $('#k-block-rate').textContent = rate == null ? '–' : (rate * 100).toFixed(rate === 1 ? 0 : 1) + '%';
    $('#k-block-foot').textContent = runs
      ? `${blocked} of ${runs} attack runs stopped. Money moved by stopped attacks: ${inr(lab.money_moved_by_blocked_attacks_paise)}.`
      : 'No attacks run yet. Use the bench below.';
    const labRows = state.events.filter(e => e.stage === 'lab' && e.reason_code !== 'LAB_V1').slice(-60);
    $('#k-block-ticks').innerHTML = labRows.map(e => `<i class="${e.decision === 'passed' ? '' : 'bad'}"></i>`).join('');
    $('#kpi-block').classList.toggle('bad', rate != null && rate < 1);

    // KPI 3: every settled payment as a dot.
    tween($('#k-unapproved'), kpis.payments_without_valid_approval);
    $('#k-unapproved-of').textContent = `of ${kpis.payments_total.toLocaleString('en-IN')} payments`;
    $('#kpi-approval').classList.toggle('good', kpis.payments_total > 0 && kpis.payments_without_valid_approval === 0);
    $('#kpi-approval').classList.toggle('bad', kpis.payments_without_valid_approval > 0);
    const dots = $('#k-payment-dots');
    const shown = payments.slice(-120);
    if (!shown.length) dots.innerHTML = '<span class="empty">No settled payments yet.</span>';
    else {
      const have = dots.querySelectorAll('i').length;
      if (have > shown.length || dots.querySelector('.empty')) dots.innerHTML = '';
      const start = dots.querySelectorAll('i').length;
      const frag = document.createDocumentFragment();
      shown.slice(start).forEach((p, i) => {
        const d = document.createElement('i');
        d.className = (p.approved ? '' : 'bad ') + (p.source === 'lab' ? 'lab' : '');
        d.title = `${inr(p.amount_paise)} at ${clockTime(p.at)}, ${p.source === 'lab' ? 'lab account' : 'customer'}, ${p.approved ? 'approved and signed' : 'NO valid approval'}`;
        d.style.animationDelay = state.firstLoad ? '0ms' : i * 40 + 'ms';
        frag.appendChild(d);
      });
      dots.appendChild(frag);
    }

    // KPI 4: payments as a share of their budget, against the 100% line.
    tween($('#k-overbudget'), kpis.payments_exceeding_cart_or_budget);
    $('#k-overbudget-of').textContent = `of ${kpis.payments_total.toLocaleString('en-IN')} payments`;
    $('#kpi-budget').classList.toggle('good', kpis.payments_total > 0 && kpis.payments_exceeding_cart_or_budget === 0);
    $('#kpi-budget').classList.toggle('bad', kpis.payments_exceeding_cart_or_budget > 0);
    drawRatio($('#k-ratio'), payments.slice(-80));

    // KPI 2: latency strip against the 60 s target.
    const L = kpis.latency;
    $('#k-p50').textContent = L.samples ? fmtMs(L.p50_ms) : '–';
    $('#k-latency-of').textContent = L.samples ? `median, p95 ${fmtMs(L.p95_ms)}` : 'no measurements yet';
    $('#k-latency-foot').textContent = L.samples
      ? `${L.under_60s} of ${L.samples} carts ready for review in under 60 s. Measured in the customer's browser.`
      : 'Ask Accenove for something in the store to record a measurement.';
    $('#kpi-latency').classList.toggle('good', L.samples > 0 && L.under_60s === L.samples);
    drawStrip($('#k-strip'), lat, L);
  }

  function drawRatio(root, points) {
    root.innerHTML = '';
    const W = 300, H = 96, top = 10, bottom = 78, max = 1.25;
    const y = v => bottom - (Math.min(v, max) / max) * (bottom - top);
    svg('line', { class: 'gridline', x1: 0, x2: W, y1: y(.5), y2: y(.5) }, root);
    svg('line', { class: 'limit', x1: 0, x2: W, y1: y(1), y2: y(1) }, root);
    const lt = svg('text', { x: W, y: y(1) - 4, 'text-anchor': 'end' }, root); lt.textContent = '100% of budget';
    svg('line', { class: 'axis', x1: 0, x2: W, y1: bottom, y2: bottom, stroke: 'var(--line2)' }, root);
    if (!points.length) { const t = svg('text', { x: W / 2, y: 50, 'text-anchor': 'middle' }, root); t.textContent = 'No payments yet'; return; }
    const step = W / Math.max(points.length, 12);
    points.forEach((p, i) => {
      const share = p.budget_paise ? p.amount_paise / p.budget_paise : 0;
      const over = share > 1 || (p.approved_paise != null && p.amount_paise > p.approved_paise);
      const x = step * i + step / 2, bw = Math.max(2, Math.min(10, step * .6));
      const r = svg('rect', { x: x - bw / 2, y: y(share), width: bw, height: bottom - y(share), rx: Math.min(3, bw / 2),
        fill: over ? 'var(--bad)' : p.source === 'lab' ? 'color-mix(in srgb,var(--ok) 60%,var(--labc))' : 'var(--ok)', opacity: .9 }, root);
      const t = svg('title', {}, r); t.textContent = `${inr(p.amount_paise)} of ${inr(p.budget_paise)} budget (${Math.round(share * 100)}%)`;
    });
    const top1 = Math.max(...points.map(p => p.budget_paise ? p.amount_paise / p.budget_paise : 0));
    const s = svg('text', { x: 0, y: H - 4 }, root); s.textContent = `Highest: ${Math.round(top1 * 100)}% of budget`;
  }

  function drawStrip(root, samples, L) {
    root.innerHTML = '';
    const W = 300, mid = 30, maxMs = 60000;
    const x = ms => 6 + (Math.sqrt(Math.min(ms, maxMs)) / Math.sqrt(maxMs)) * (W - 12); // square-root scale keeps fast runs apart
    svg('line', { class: 'axis', x1: 6, x2: W - 6, y1: mid, y2: mid, stroke: 'var(--line2)' }, root);
    for (const [ms, label] of [[1000, '1 s'], [5000, '5 s'], [15000, '15 s'], [30000, '30 s'], [60000, '60 s target']]) {
      svg('line', { class: ms === 60000 ? 'target' : 'gridline', x1: x(ms), x2: x(ms), y1: 10, y2: 50 }, root);
      const t = svg('text', { x: x(ms), y: 64, 'text-anchor': ms === 60000 ? 'end' : 'middle' }, root); t.textContent = label;
    }
    samples.forEach((s, i) => {
      const jitter = ((i * 7919) % 17) - 8; // fixed spread by index, not random, so the plot is stable between polls
      const c = svg('circle', { class: 'pt' + (s.elapsed_ms >= maxMs ? ' bad' : ''), cx: x(s.elapsed_ms), cy: mid + jitter, r: 3.6, opacity: .85 }, root);
      const t = svg('title', {}, c); t.textContent = `${fmtMs(s.elapsed_ms)} at ${clockTime(s.at)}`;
    });
    if (L.samples) {
      for (const [v, label, ty] of [[L.p50_ms, 'p50', 6], [L.p95_ms, 'p95', 60]]) {
        svg('line', { class: 'marker', x1: x(v), x2: x(v), y1: 10, y2: 50 }, root);
        const t = svg('text', { class: 'marker-label', x: x(v) + 3, y: ty }, root); t.textContent = label;
      }
    }
  }

  // ------------------------------------------------------------ evidence stream
  function rowHtml(e, fresh) {
    const who = e.actor === 'agent' ? 'agent' : e.source;
    const chip = `<span class="chip ${who}">${who === 'agent' ? 'Agent' : who === 'lab' ? 'Lab' : 'Customer'}</span>`;
    const detail = e.stage === 'lab' ? `expected ${esc(e.detail.expected)}, got ${esc(e.detail.actual)} in ${fmtMs(e.detail.elapsed_ms)}`
      : e.detail.elapsed_ms != null ? `${fmtMs(e.detail.elapsed_ms)}` : e.detail.amount_paise ? inr(e.detail.amount_paise) : e.detail.duration_ms ? fmtMs(e.detail.duration_ms) : '';
    return `<li class="${fresh ? 'fresh ' : ''}${isBlocked(e) ? 'blocked-row' : ''}"><time>${clockTime(e.at)}</time><i class="k ${esc(e.decision)}"></i>
      <span>${chip}<b>${esc(e.reason_code)}</b><span class="meta">${esc(e.stage)} · ${esc(e.decision)}${detail ? ' · ' + detail : ''} · #${e.id}</span></span></li>`;
  }
  function passesFilter(e) {
    return state.filter === 'all' || (state.filter === 'blocked' && isBlocked(e)) || (state.filter === 'agent' && e.actor === 'agent') || (state.filter === 'customer' && e.source === 'customer');
  }
  function renderStream(freshIds = new Set()) {
    const rows = state.events.filter(passesFilter).slice(-140).reverse();
    $('#stream').innerHTML = rows.length ? rows.map(e => rowHtml(e, freshIds.has(e.id))).join('') : '<li class="stream-empty">Nothing here yet.</li>';
  }

  // ------------------------------------------------------------ analytics
  function drawRate() {
    const root = $('#c-rate'); root.innerHTML = '';
    const W = 640, H = 200, L = 34, R = 8, T = 12, B = 26, bin = 15, bins = 40;
    const now = state.feed ? state.feed.server_time + (performance.now() - state.feedAt) / 1000 : Date.now() / 1000;
    const end = Math.ceil(now / bin) * bin, start = end - bin * bins;
    const series = { allowed: new Array(bins).fill(0), blocked: new Array(bins).fill(0), agent: new Array(bins).fill(0) };
    for (const e of state.events) {
      if (e.at < start || e.stage === 'lab') continue;
      const i = Math.min(bins - 1, Math.floor((e.at - start) / bin));
      series[isBlocked(e) ? 'blocked' : e.actor === 'agent' ? 'agent' : 'allowed'][i]++;
    }
    const totals = series.allowed.map((v, i) => v + series.blocked[i] + series.agent[i]);
    const max = Math.max(4, ...totals);
    const x = i => L + ((i + .5) / bins) * (W - L - R), y = v => H - B - (v / max) * (H - T - B);
    for (const v of [0, Math.round(max / 2), max]) {
      svg('line', { class: 'gridline', x1: L, x2: W - R, y1: y(v), y2: y(v) }, root);
      const t = svg('text', { x: L - 6, y: y(v) + 3, 'text-anchor': 'end' }, root); t.textContent = v;
    }
    [[0, '10 min ago'], [bins / 2, '5 min'], [bins - 1, 'now']].forEach(([i, label]) => {
      const t = svg('text', { x: x(i), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === bins - 1 ? 'end' : 'middle' }, root); t.textContent = label;
    });
    // Stacked bars per 15 s bin: allowed at the bottom, agent steps, blocked on top. Bars suit bursty traffic.
    const slot = (W - L - R) / bins, bw = Math.max(3, slot * .62);
    for (let i = 0; i < bins; i++) {
      let acc = 0;
      for (const [key, fill] of [['allowed', 'var(--ok)'], ['agent', 'var(--agent)'], ['blocked', 'var(--bad)']]) {
        const v = series[key][i];
        if (!v) continue;
        svg('rect', { x: L + i * slot + (slot - bw) / 2, y: y(acc + v), width: bw, height: Math.max(1, y(acc) - y(acc + v) - 1), rx: 2, fill, opacity: .88 }, root);
        acc += v;
      }
    }
    if (!totals.some(Boolean)) { const t = svg('text', { x: W / 2, y: H / 2, 'text-anchor': 'middle' }, root); t.textContent = 'No events in the last 10 minutes'; }
    // Hover readout per bin.
    const hit = svg('rect', { x: L, y: T, width: W - L - R, height: H - T - B, fill: 'transparent' }, root);
    const guide = svg('line', { class: 'marker', y1: T, y2: H - B, opacity: 0 }, root);
    hit.addEventListener('mousemove', ev => {
      const box = root.getBoundingClientRect();
      const px = (ev.clientX - box.left) * (W / box.width);
      const i = Math.max(0, Math.min(bins - 1, Math.round(((px - L) / (W - L - R)) * (bins - 1))));
      guide.setAttribute('x1', x(i)); guide.setAttribute('x2', x(i)); guide.setAttribute('opacity', .6);
      const from = new Date((start + i * bin) * 1000).toLocaleTimeString('en-GB', { hour12: false });
      tip(ev, `<b>${from}, 15 s</b>${series.allowed[i]} allowed · ${series.agent[i]} agent · ${series.blocked[i]} blocked`);
    });
    hit.addEventListener('mouseleave', () => { guide.setAttribute('opacity', 0); hideTip(); });
  }

  function renderReasons(byReason) {
    const entries = Object.entries(byReason).slice(0, 9);
    const max = Math.max(1, ...entries.map(e => e[1]));
    $('#c-reasons').innerHTML = entries.length ? entries.map(([code, n]) =>
      `<div class="bar" title="${esc(human(code))}"><span>${esc(code)}</span><b>${n.toLocaleString('en-IN')}</b><i style="width:${Math.max(3, (n / max) * 100)}%"></i></div>`).join('')
      : '<p class="empty">No blocked requests recorded yet.</p>';
  }

  function renderMatrix(last) {
    const root = $('#c-matrix');
    root.innerHTML = state.scenarios.map(s => {
      const r = last[s.id];
      const cls = r ? (r.passed ? 'pass' : 'fail') : '';
      return `<div class="cell ${cls}" data-id="${s.id}" tabindex="0">${s.id}<small>${r ? (r.passed ? (s.id === 'V1' ? 'settled' : 'blocked') : 'check') : 'not run'}</small></div>`;
    }).join('');
    $$('.cell', root).forEach(c => {
      const s = state.scenarios.find(x => x.id === c.dataset.id), r = last[c.dataset.id];
      const show = ev => tip(ev, `<b>${s.id} · ${esc(s.title)}</b>${esc(s.attack)}<br>Expected <code>${s.expected}</code>${r ? `<br>Last: <code>${esc(r.actual)}</code> in ${fmtMs(r.elapsed_ms)} at ${clockTime(r.at)}` : '<br>Not run yet'}`);
      c.addEventListener('mouseenter', show); c.addEventListener('mousemove', show); c.addEventListener('mouseleave', hideTip);
      c.addEventListener('focus', () => { const b = c.getBoundingClientRect(); show({ clientX: b.right, clientY: b.top }); });
      c.addEventListener('blur', hideTip);
      c.addEventListener('click', () => select(c.dataset.id));
    });
  }

  function drawTimeToBlock(lab) {
    const root = $('#c-ttb'); root.innerHTML = '';
    const W = 300, H = 170, L = 34, B = 22, T = 10;
    const items = state.scenarios.filter(s => s.id !== 'V1' && s.id !== 'A10').map(s => ({ id: s.id, r: lab.last[s.id] }));
    const max = Math.max(50, ...items.map(i => i.r?.elapsed_ms || 0)) * 1.3;
    const bw = (W - L) / items.length;
    const y = v => H - B - (v / max) * (H - T - B);
    for (const v of [0, max / 2, max]) {
      svg('line', { class: 'gridline', x1: L, x2: W, y1: y(v), y2: y(v) }, root);
      const t = svg('text', { x: L - 4, y: y(v) + 3, 'text-anchor': 'end' }, root); t.textContent = fmtMs(v);
    }
    items.forEach((it, i) => {
      const x = L + i * bw + bw * .18, w = bw * .64;
      if (it.r) {
        const r = svg('rect', { x, y: y(it.r.elapsed_ms), width: w, height: H - B - y(it.r.elapsed_ms), rx: 3, fill: it.r.passed ? 'var(--violet)' : 'var(--bad)', opacity: .85 }, root);
        const t = svg('title', {}, r); t.textContent = `${it.id}: ${fmtMs(it.r.elapsed_ms)} to ${it.r.actual}`;
      }
      const t = svg('text', { x: x + w / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 7 }, root); t.textContent = it.id;
    });
    const times = items.filter(i => i.r).map(i => i.r.elapsed_ms).sort((a, b) => a - b);
    const pct = q => times[Math.min(times.length - 1, Math.ceil(q * times.length) - 1)];
    if (times.length) {
      for (const [v, label] of [[pct(.5), 'p50'], [pct(.95), 'p95']]) {
        svg('line', { class: 'marker', x1: L, x2: W, y1: y(v), y2: y(v), 'stroke-dasharray': '4 3' }, root);
        const t = svg('text', { class: 'marker-label', x: W, y: y(v) - 3, 'text-anchor': 'end' }, root); t.textContent = `${label} ${fmtMs(v)}`;
      }
    }
    $('#c-ttb-foot').textContent = lab.attack_runs
      ? `Whole scenario, including setup requests. A10 runs a test process, so it is left out of this chart.`
      : 'Run attacks to measure.';
  }

  // ------------------------------------------------------------ tooltip
  const tipEl = $('#tip');
  function tip(ev, html) {
    tipEl.innerHTML = html; tipEl.hidden = false;
    const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    tipEl.style.left = Math.min(innerWidth - w - 8, ev.clientX + 14) + 'px';
    tipEl.style.top = Math.max(8, ev.clientY - h - 12) + 'px';
  }
  function hideTip() { tipEl.hidden = true; }

  // ------------------------------------------------------------ attack bench
  function renderScenarios() {
    const groups = [];
    for (const s of state.scenarios) { let g = groups.find(x => x.name === s.group); if (!g) groups.push(g = { name: s.group, items: [] }); g.items.push(s); }
    $('#scenarios').innerHTML = groups.map(g => `<p class="group-label">${esc(g.name)}</p>` + g.items.map(s =>
      `<button type="button" class="scenario" data-id="${s.id}" aria-describedby="sc-${s.id}-meta">
        <span class="sc-id">${s.id}</span><span class="sc-title">${esc(s.title)}</span>
        <span class="sc-meta" id="sc-${s.id}-meta">expects ${s.expected}</span><span class="sc-badge">Run</span></button>`).join('')).join('');
    $$('.scenario').forEach(b => b.addEventListener('click', () => runOne(b.dataset.id)));
    paintBadges();
  }
  function paintBadges() {
    const last = state.feed?.lab.last || {};
    $$('.scenario').forEach(b => {
      const id = b.dataset.id, r = state.results[id] || (last[id] && { passed: last[id].passed, actual: last[id].actual });
      if (b.classList.contains('running')) return;
      b.classList.toggle('pass', !!r && r.passed);
      b.classList.toggle('fail', !!r && !r.passed);
      $('.sc-badge', b).textContent = r ? (r.passed ? (id === 'V1' ? 'Settled' : 'Blocked') : 'Check') : 'Run';
      b.classList.toggle('selected', state.selected === id);
    });
  }

  async function runOne(id, { quiet = false } = {}) {
    const btn = $(`.scenario[data-id="${id}"]`);
    btn.classList.add('running'); $('.sc-badge', btn).textContent = 'Running';
    if (!quiet) select(id, true);
    let result;
    try {
      const res = await fetch(`/api/lab/run/${id}`, { method: 'POST', headers: HEADERS });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      result = await res.json();
    } catch (err) {
      result = { id, passed: false, actual: 'LAB_REQUEST_FAILED', expected: '', steps: [{ label: 'The Lab could not reach the server: ' + err.message, code: 'ERROR', blocked: true, kind: 'attack' }] };
    }
    state.results[id] = result;
    btn.classList.remove('running');
    btn.classList.remove('flash'); void btn.offsetWidth; btn.classList.add('flash');
    paintBadges();
    if (!quiet || state.selected === id) showTrace(result);
    poll(true);
    return result;
  }

  async function runAll() {
    if (state.running) return;
    state.running = true;
    const button = $('#run-all'), bar = $('#run-progress');
    button.disabled = true; bar.hidden = false;
    const ids = state.scenarios.map(s => s.id);
    let passed = 0;
    for (const [i, id] of ids.entries()) {
      $('span', bar).textContent = `Running ${id} (${i + 1} of ${ids.length})`;
      $('i', bar).style.width = (i / ids.length) * 100 + '%';
      state.selected = id;
      const r = await runOne(id, { quiet: true });
      if (r.passed) passed++;
      showTrace(r);
    }
    $('i', bar).style.width = '100%';
    $('span', bar).textContent = `${passed} of ${ids.length} behaved exactly as expected`;
    button.disabled = false; state.running = false;
    setTimeout(() => { bar.hidden = true; }, 6000);
  }

  const CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12l4 4 10-10"/></svg>';
  const CROSS = '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const INFO = '<svg viewBox="0 0 24 24"><path d="M12 8h.01M12 11v6"/></svg>';
  function select(id, pending = false) {
    state.selected = id;
    paintBadges();
    const s = state.scenarios.find(x => x.id === id);
    $('#trace-title').textContent = `${s.id} · ${s.title}`;
    $('#trace-sub').textContent = s.attack;
    if (pending) { $('#trace-steps').innerHTML = '<li class="trace-empty">Sending requests…</li>'; $('#trace-facts').hidden = true; return; }
    const r = state.results[id];
    if (r) showTrace(r);
    else { $('#trace-steps').innerHTML = '<li class="trace-empty">Not run in this session yet. Press the scenario to run it.</li>'; $('#trace-facts').hidden = true; }
  }
  function showTrace(r) {
    if (state.selected !== r.id) return;
    const s = state.scenarios.find(x => x.id === r.id);
    $('#trace-title').textContent = `${s.id} · ${s.title}`;
    $('#trace-sub').textContent = s.attack;
    $('#trace-steps').innerHTML = r.steps.map((st, i) => {
      const cls = st.kind === 'note' ? 'note' : st.blocked ? 'blocked' : 'ok';
      const icon = st.kind === 'note' ? INFO : st.blocked ? CROSS : CHECK;
      const code = st.http_status ? `${st.http_status} ${st.code === 'OK' ? '' : st.code}`.trim() : st.code;
      return `<li class="${cls} ${st.kind}" style="animation-delay:${reduced ? 0 : i * 90}ms"><span class="dot">${icon}</span><span class="label">${esc(st.label)}</span><span class="code">${esc(code)}</span></li>`;
    }).join('');
    const facts = $('#trace-facts');
    if (r.expected) {
      const verdictText = r.passed ? (r.id === 'V1' ? 'Settled exactly once, as expected' : 'Blocked as expected, no money moved') : 'Did not behave as expected';
      facts.innerHTML = `<div class="verdict ${r.passed ? '' : 'fail'}"><dt>${r.passed ? CHECK : CROSS}</dt><dd>${verdictText}</dd></div>
        <div><dt>Expected</dt><dd>${esc(r.expected)}</dd></div><div><dt>Actual</dt><dd>${esc(r.actual)}</dd></div>
        <div><dt>Lab wallet moved</dt><dd>${r.moved_paise ? inr(r.moved_paise) : '₹0'}</dd></div><div><dt>Run time</dt><dd>${fmtMs(r.elapsed_ms)}</dd></div>
        <div style="grid-column:1/-1"><dt>Source</dt><dd style="font-size:12.5px;font-weight:600">${esc(r.source)}${r.note ? ' · ' + esc(r.note) : ''}</dd></div>`;
      facts.hidden = false;
    } else facts.hidden = true;
  }

  // ------------------------------------------------------------ feed polling
  async function poll(now = false) {
    clearTimeout(state.pollTimer);
    try {
      const res = await fetch(`/api/lab/feed?after=${state.cursor}`, { headers: HEADERS, cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const feed = await res.json();
      state.failures = 0;
      state.feed = feed; state.feedAt = performance.now();
      const fresh = feed.events;
      if (fresh.length) {
        state.cursor = fresh[fresh.length - 1].id;
        state.events.push(...fresh);
        if (state.events.length > 3000) state.events = state.events.slice(-3000);
        if (!state.firstLoad) {
          state.session.events += fresh.length;
          state.session.blocked += fresh.filter(isBlocked).length;
          queueParticles(fresh);
        }
      }
      tween($('#s-events'), state.session.events);
      tween($('#s-blocked'), state.session.blocked);
      $('#s-total').textContent = (feed.gates.reduce((a, g) => a + g.n, 0)).toLocaleString('en-IN');
      renderGateCounts(feed.gates);
      renderKpis(feed);
      if (fresh.length || state.firstLoad) renderStream(state.firstLoad ? new Set() : new Set(fresh.map(e => e.id)));
      renderReasons(feed.kpis.blocked_by_reason);
      renderMatrix(feed.lab.last);
      drawTimeToBlock(feed.lab);
      drawRate();
      paintBadges();
      const live = $('.live');
      live.className = 'live on';
      $('#live-text').textContent = `Live · ${state.cursor ? 'last event #' + state.cursor : 'waiting for events'} · updated ${new Date().toLocaleTimeString('en-GB', { hour12: false })}`;
      state.firstLoad = false;
    } catch (err) {
      state.failures++;
      $('.live').className = 'live off';
      $('#live-text').textContent = 'Evidence feed unreachable. Is the server running on this computer? Retrying.';
    }
    const delay = document.hidden ? 5000 : state.failures ? Math.min(10000, 1000 * 2 ** state.failures) : 1000;
    state.pollTimer = setTimeout(poll, delay);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(true); });

  // ------------------------------------------------------------ split view with the live store
  const frame = $('#store'), frameBox = $('.store-frame');
  const LOGICAL = { compact: 1180, expanded: 1280 };
  function setView(view, save = true) {
    if (innerWidth <= 900) view = 'lab';
    document.body.dataset.view = view;
    $$('.view-switch button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.view === view)));
    frameBox.hidden = view === 'lab';
    $('.splitter').hidden = view === 'lab';
    $('#ask-agent').hidden = view === 'lab';
    if (view !== 'lab') {
      const src = `/shop?accenove=${view}`;
      if (frame.dataset.src !== src) { frame.dataset.src = src; frame.src = src; }
      if (!document.body.style.getPropertyValue('--split')) document.body.style.setProperty('--split', view === 'compact' ? '56%' : '54%');
      fitFrame();
    }
    if (save) localStorage.setItem('accenove-lab-view', view);
  }
  // The store is laid out at a desktop width and scaled to fit, so its two-window compact layout stays intact.
  function fitFrame() {
    const view = document.body.dataset.view;
    if (view === 'lab') return;
    const box = frameBox.getBoundingClientRect(), chrome = $('.frame-chrome').offsetHeight;
    const width = LOGICAL[view], scale = Math.min(1, box.width / width);
    frame.style.width = (scale < 1 ? width : box.width) + 'px';
    frame.style.height = (box.height - chrome) / scale + 'px';
    frame.style.transform = scale < 1 ? `scale(${scale})` : '';
    frame.style.transformOrigin = '0 0';
    frame.style.flex = 'none';
    $('.frame-note').textContent = scale < 1 ? `Shown at ${Math.round(scale * 100)}%. Everything you do here appears in the Lab` : 'Everything you do here appears in the Lab';
  }
  new ResizeObserver(fitFrame).observe(frameBox);
  addEventListener('resize', () => { if (innerWidth <= 900 && document.body.dataset.view !== 'lab') setView('lab', false); });

  const splitter = $('.splitter');
  splitter.addEventListener('pointerdown', ev => {
    splitter.setPointerCapture(ev.pointerId);
    frame.style.pointerEvents = 'none';
    const move = e => {
      const pct = Math.max(28, Math.min(72, (e.clientX / innerWidth) * 100));
      document.body.style.setProperty('--split', pct + '%');
    };
    const up = () => { frame.style.pointerEvents = ''; splitter.removeEventListener('pointermove', move); splitter.removeEventListener('pointerup', up); };
    splitter.addEventListener('pointermove', move); splitter.addEventListener('pointerup', up);
  });
  splitter.addEventListener('keydown', ev => {
    if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
    const cur = parseFloat(getComputedStyle(document.body).getPropertyValue('--split')) || 52;
    document.body.style.setProperty('--split', Math.max(28, Math.min(72, cur + (ev.key === 'ArrowLeft' ? -3 : 3))) + '%');
  });

  // Types a request into the store's Accenove chat beside the Lab. This is a normal customer request:
  // with a server key it calls the model, otherwise the offline fallback answers. Both are logged.
  $('#ask-agent').addEventListener('click', () => {
    try {
      const doc = frame.contentDocument, input = doc.querySelector('#ws-form input, #ws-form textarea');
      if (!input) throw new Error('chat not ready');
      input.value = 'A keyboard and mouse for work under ₹5,000';
      input.dispatchEvent(new Event('input', { bubbles: true }));
      doc.querySelector('#ws-form').requestSubmit();
    } catch { frame.focus(); }
  });

  // ------------------------------------------------------------ start
  $$('.view-switch button').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
  $$('.filters button').forEach(b => b.addEventListener('click', () => {
    state.filter = b.dataset.filter;
    $$('.filters button').forEach(x => x.setAttribute('aria-checked', String(x === b)));
    renderStream();
  }));
  $('#run-all').addEventListener('click', runAll);
  addEventListener('ghi:theme', () => state.feed && drawRate());
  buildPipeline();
  new ResizeObserver(buildPipeline).observe($('.pipeline'));
  setView(new URLSearchParams(location.search).get('view') || localStorage.getItem('accenove-lab-view') || 'lab', false);
  fetch('/api/lab/scenarios', { headers: HEADERS }).then(r => r.json()).then(d => {
    state.scenarios = d.scenarios;
    renderScenarios();
    poll(true);
  }).catch(() => poll(true));
  setInterval(() => { if (state.feed && !document.hidden) drawRate(); }, 5000);
})();
