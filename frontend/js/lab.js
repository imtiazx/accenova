/* Accenova Lab. Reads the evidence feed once a second and draws everything from it.
   Rules this file keeps:
   - Every number comes from /api/lab/feed (stored rows) or from a scenario result the server returned.
   - Nothing is estimated, smoothed into fake values or pre-filled. Empty data shows as empty.
   - Animations replay only events that really arrived, one order at a time so they stay readable. */
(() => {
  'use strict';
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const NS = 'http://www.w3.org/2000/svg';
  const HEADERS = { 'x-accenova-demo': '1' };
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const inr = paise => '₹' + Math.round(paise / 100).toLocaleString('en-IN');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const svg = (tag, attrs = {}, parent) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (parent) parent.appendChild(el);
    return el;
  };
  const text = (parent, attrs, content) => { const t = svg('text', attrs, parent); t.textContent = content; return t; };
  const fmtMs = ms => ms == null ? '–' : ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + ' s';
  const clockTime = at => new Date(at * 1000).toLocaleTimeString('en-GB', { hour12: false });
  // Date and time together, for chart points: shows when each measurement was taken.
  const stamp = at => new Date(at * 1000).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });
  const shortDate = at => new Date(at * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
  const WINDOW_LABEL = { '1h': 'the last hour', '1d': 'the last 24 hours', '1w': 'the last 7 days', '1m': 'the last 30 days', all: 'all time' };
  const human = code => String(code || '').toLowerCase().replace(/_/g, ' ');
  // Tells an open store tab (or the store beside the Lab) that a lab attack is running, so its chat
  // header reads "Lab attack" and the attack's chat messages appear there with a badge.
  const lab = 'BroadcastChannel' in window ? new BroadcastChannel('accenova-lab') : null;

  const state = {
    cursor: 0, events: [], feed: null, window: sessionStorage.getItem('accenova-lab-window') || 'all', scenarios: [], results: {}, selected: null, filter: 'all', running: false,
    failures: 0, firstLoad: true, scope: localStorage.getItem('accenova-lab-scope') || 'session',
    since: Number(sessionStorage.getItem('accenova-lab-since')) || 0, maxed: false,
  };
  // Each scenario's latest full result, kept for this browser tab so a result can be reopened without
  // running the attack again. Stored with the account it belongs to and dropped on sign-out.
  const RESULTS_KEY = 'accenova-lab-results';
  function loadResults(me) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(RESULTS_KEY) || 'null');
      state.results = saved && saved.me === me ? saved.results : {};
    } catch { state.results = {}; }
    state.resultsFor = me;
  }
  function saveResults() {
    try { sessionStorage.setItem(RESULTS_KEY, JSON.stringify({ me: state.resultsFor, results: state.results })); }
    catch { /* storage full: results stay in memory for this page */ }
  }

  // ------------------------------------------------------------ checkpoints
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
  // Plain-language help shown when hovering a checkpoint: what it does and why it matters.
  const GATE_HELP = {
    agent: ['Accenova reads your request and suggests products from the catalog.', 'It can only suggest. It has no way to pay, approve or set prices, so a tricked AI cannot spend your money.'],
    cart: ['The server looks up every price itself and checks stock and your budget.', 'Prices sent by a browser, a script or the AI are ignored, so nobody can sneak in a lower price or a cart above budget.'],
    checkout: ['The cart is frozen and fingerprinted: a hash of the items, prices and total.', 'Any change after this point, even one extra unit, no longer matches the fingerprint.'],
    approval: ['You see the exact cart and total, and you press approve.', 'Only you can say yes. The agent and support staff have no approve button.'],
    mandate: ['The server signs your approval with a secret key, tied to this cart, amount and shop.', 'A forged, edited or reused approval fails the signature check.'],
    token: ['A one-time payment token is issued, valid for 5 minutes.', 'A stolen or replayed token is useless: it works once, for this checkout only.'],
    payment: ['Just before paying, the server rechecks amount, shop, budget, cart and token together.', 'The last line of defence: if anything differs from what you approved, no money moves.'],
    settled: ['The payment is recorded once, inside a database transaction.', 'Double clicks or parallel requests cannot charge you twice.'],
  };
  const GATE_INDEX = Object.fromEntries(GATES.map((g, i) => [g.key, i]));
  const MANDATE_CODES = new Set(['MISSING_MANDATE', 'MANDATE_MALFORMED', 'INVALID_SIGNATURE', 'MANDATE_UNKNOWN', 'MANDATE_EXPIRED', 'MANDATE_REPLAY', 'IDENTITY_MISMATCH']);
  const TOKEN_CODES = new Set(['MISSING_TOKEN', 'INVALID_TOKEN', 'TOKEN_ALREADY_USED', 'TOKEN_EXPIRED']);
  function gateOf(row) {
    const s = row.stage;
    if (s === 'agent_voice') return null;   // the microphone was used: not a checkout step
    if (s.startsWith('agent_')) return 'agent';
    if (s === 'cart_update') return 'cart';
    if (s === 'checkout_request') return 'checkout';
    if (s === 'customer_approve' || s === 'customer_reject') return 'approval';
    if (s === 'mandate_issue') return 'mandate';
    if (s === 'token_issue') return 'token';
    if (s === 'settlement') return 'settled';
    if (s === 'payment_gate') return MANDATE_CODES.has(row.reason_code) ? 'mandate' : TOKEN_CODES.has(row.reason_code) ? 'token' : 'payment';
    return null; // lab summaries, latency and refunds are not checkout steps
  }
  const isBlocked = row => row.decision === 'blocked' || row.decision === 'failed';
  const inScope = e => state.scope === 'all' || (e.mine && (state.scope === 'mine' || e.at >= state.since));

  // Wide: one row of eight circles. Narrow (split view): two rows that snake, so every checkpoint stays readable.
  const pipe = { nodes: {}, layer: null, pts: {}, cols: 0, shown: {} };
  function buildPipeline() {
    const root = $('#pipeline');
    const cols = root.parentElement.clientWidth < 760 ? 4 : 8;
    if (cols === pipe.cols) return;
    pipe.cols = cols;
    root.innerHTML = '';
    const W = cols === 8 ? 1200 : 620, rowH = 170, top = 58;
    const left = 70, right = W - 70, step = (right - left) / (cols - 1);
    GATES.forEach((g, i) => {
      const row = Math.floor(i / cols), col = i % cols;
      pipe.pts[g.key] = { x: left + (row % 2 ? cols - 1 - col : col) * step, y: top + row * rowH, i };
    });
    const rows = Math.ceil(GATES.length / cols), H = top + (rows - 1) * rowH + 118;
    root.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const d = GATES.map((g, i) => `${i ? 'L' : 'M'}${pipe.pts[g.key].x} ${pipe.pts[g.key].y}`).join('');
    svg('path', { class: 'wire', d }, root);
    pipe.layer = svg('g', {}, root);
    GATES.forEach((g, i) => {
      const { x, y } = pipe.pts[g.key];
      const node = svg('g', { class: 'node', transform: `translate(${x} ${y})`, tabindex: 0, role: 'img', 'aria-label': `${i + 1}. ${g.title}: ${GATE_HELP[g.key][0]}` }, root);
      svg('circle', { class: 'box', r: 32 }, node);
      svg('path', { class: 'icon', d: g.icon, transform: 'translate(-12 -12)' }, node);
      svg('circle', { class: 'num-bg', cx: -24, cy: -24, r: 10 }, node);
      text(node, { class: 'num', x: -24, y: -20.5, 'text-anchor': 'middle' }, String(i + 1));
      text(node, { class: 'title', 'text-anchor': 'middle', y: 52 }, g.title);
      text(node, { class: 'sub', 'text-anchor': 'middle', y: 66 }, g.sub);
      const ok = text(node, { class: 'count-ok', 'text-anchor': 'middle', x: -20, y: 90 }, '0');
      text(node, { class: 'count-label', 'text-anchor': 'middle', x: -20, y: 102 }, 'passed');
      const bad = text(node, { class: 'count-bad', 'text-anchor': 'middle', x: 20, y: 90 }, '0');
      text(node, { class: 'count-label', 'text-anchor': 'middle', x: 20, y: 102 }, 'blocked');
      const show = ev => {
        const t = gateTotals[g.key] || { ok: 0, bad: 0, reasons: {} };
        const reasons = Object.entries(t.reasons).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([c, k]) => `${esc(c)} ${k}`).join(', ');
        tip(ev, `<b>${i + 1} · ${g.title}</b>${GATE_HELP[g.key][0]}<br><span class="why">Why it matters: ${GATE_HELP[g.key][1]}</span><br><small>${t.ok} passed · ${t.bad} blocked${reasons ? ' (' + reasons + ')' : ''}${g.key === 'payment' ? '. Passes are counted from settled payments, because this check writes a row only when it refuses.' : ''}</small>`);
      };
      node.addEventListener('mouseenter', show); node.addEventListener('mousemove', show); node.addEventListener('mouseleave', hideTip);
      node.addEventListener('focus', () => { const b = node.getBoundingClientRect(); show({ clientX: b.right, clientY: b.top }); });
      node.addEventListener('blur', hideTip);
      pipe.nodes[g.key] = { node, ok, bad };
    });
    for (const [key, v] of Object.entries(pipe.shown)) { pipe.nodes[key].ok.textContent = v.ok; pipe.nodes[key].bad.textContent = v.bad; }
  }

  // Counters show the server's totals. While a journey animates, a checkpoint's counter ticks up (+1)
  // when the comet reaches it, and the totals are reconciled with the server once the queue is empty.
  let gateTotals = {};
  function renderGateCounts(rows) {
    const totals = Object.fromEntries(GATES.map(g => [g.key, { ok: 0, bad: 0, reasons: {} }]));
    for (const r of rows) {
      const gate = gateOf(r);
      if (!gate) continue;
      const t = totals[gate];
      if (isBlocked(r)) { t.bad += r.n; t.reasons[r.reason_code] = (t.reasons[r.reason_code] || 0) + r.n; } else t.ok += r.n;
      // The payment gate writes a row only when it refuses. A settlement row proves the gate passed it,
      // so each settled payment also counts as one pass at the payment gate.
      if (gate === 'settled' && !isBlocked(r)) totals.payment.ok += r.n;
    }
    gateTotals = totals;
    if (!journeys.length && !journeyRunning) reconcileCounts();
  }
  function reconcileCounts() {
    for (const g of GATES) {
      const t = gateTotals[g.key]; if (!t) continue;
      pipe.nodes[g.key].ok.textContent = t.ok; pipe.nodes[g.key].bad.textContent = t.bad;
      pipe.shown[g.key] = { ok: t.ok, bad: t.bad };
    }
  }
  function bump(key, kind) {
    const shown = pipe.shown[key] || { ok: 0, bad: 0 };
    shown[kind] += 1; pipe.shown[key] = shown;
    const n0 = pipe.nodes[key], target = kind === 'ok' ? n0.ok : n0.bad;
    target.textContent = shown[kind];
    if (reduced) return;
    const { x, y } = pipe.pts[key];
    const badge = svg('g', { class: 'plus ' + kind, transform: `translate(${x + 27} ${y - 27})` }, pipe.layer);
    svg('circle', { r: 13 }, badge);
    text(badge, { y: 4.5, 'text-anchor': 'middle' }, '+1');
    badge.animate([{ opacity: 0, transform: `translate(${x + 27}px,${y - 20}px) scale(.4)` }, { opacity: 1, transform: `translate(${x + 27}px,${y - 27}px) scale(1.1)`, offset: .2 },
      { opacity: 1, transform: `translate(${x + 27}px,${y - 27}px) scale(1)`, offset: .75 }, { opacity: 0, transform: `translate(${x + 27}px,${y - 34}px) scale(1)` }],
      { duration: 1500, easing: 'ease-out' }).onfinish = () => badge.remove();
    target.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.3)' }, { transform: 'scale(1)' }], { duration: 420, easing: 'ease-out' });
  }

  // A journey is one burst of related rows (one order or one attack). A single comet travels through
  // the checkpoints those rows touched, in order; it lights each one and bursts red where it was stopped.
  const journeys = []; let journeyRunning = false;
  function queueJourney(rows) {
    const steps = rows.flatMap(r => {
      const step = { gate: gateOf(r), blocked: isBlocked(r), code: r.reason_code };
      return step.gate === 'settled' && !step.blocked ? [{ gate: 'payment', blocked: false, code: 'PASSED' }, step] : [step];
    }).filter(s => s.gate);
    if (!steps.length) return;
    journeys.push(steps.slice(0, 24));
    if (journeys.length > 4) journeys.splice(0, journeys.length - 4); // never fall far behind the real feed
    if (!journeyRunning) runJourneys();
  }
  async function runJourneys() {
    journeyRunning = true;
    while (journeys.length) {
      const steps = journeys.shift();
      let from = 'agent';
      for (const step of steps) {
        if (GATE_INDEX[step.gate] < GATE_INDEX[from]) from = 'agent';   // a new attempt starts again at the agent
        await travel(from, step);
        from = step.gate;
      }
      await sleep(reduced ? 0 : 250);
    }
    journeyRunning = false;
    reconcileCounts();
  }
  function along(dist) {
    let prev = pipe.pts.agent;
    for (const g of GATES.slice(1)) {
      const p = pipe.pts[g.key], len = Math.hypot(p.x - prev.x, p.y - prev.y);
      if (dist <= len) return { x: prev.x + (p.x - prev.x) * (dist / len), y: prev.y + (p.y - prev.y) * (dist / len) };
      dist -= len; prev = p;
    }
    return prev;
  }
  const distanceTo = key => { let d = 0, prev = pipe.pts.agent; for (const g of GATES.slice(1, GATE_INDEX[key] + 1)) { const p = pipe.pts[g.key]; d += Math.hypot(p.x - prev.x, p.y - prev.y); prev = p; } return d; };
  function travel(fromKey, { gate, blocked, code }) {
    const kind = blocked ? 'bad' : gate === 'agent' ? 'agent' : 'ok';
    if (reduced || document.hidden) { light(gate, kind); bump(gate, blocked ? 'bad' : 'ok'); return Promise.resolve(); }
    const color = blocked ? 'var(--bad)' : gate === 'agent' ? 'var(--agent)' : 'var(--ok)';
    const a = distanceTo(fromKey), b = distanceTo(gate), span = Math.max(1, b - a);
    const trail = svg('path', { class: 'lit', stroke: color, opacity: .7 }, pipe.layer);
    const blur = svg('circle', { r: 6, fill: 'none', stroke: color, 'stroke-width': 2 }, pipe.layer);
    const core = svg('circle', { r: 3, fill: color }, pipe.layer);
    const duration = 260 + span * 0.85;
    return new Promise(resolve => {
      const t0 = performance.now();
      const frame = now => {
        const k = Math.min(1, (now - t0) / duration), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        const p = along(a + span * e), tail = along(Math.max(a, a + span * e - 70));
        core.setAttribute('cx', p.x); core.setAttribute('cy', p.y); blur.setAttribute('cx', p.x); blur.setAttribute('cy', p.y);
        trail.setAttribute('d', `M${tail.x} ${tail.y}L${p.x} ${p.y}`);
        if (k < 1) return requestAnimationFrame(frame);
        light(gate, kind);
        bump(gate, blocked ? 'bad' : 'ok');
        if (blocked) burst(pipe.pts[gate], code); else if (gate === 'settled') ring(pipe.pts[gate]);
        for (const el of [trail, blur, core]) el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 380 }).onfinish = () => el.remove();
        setTimeout(resolve, blocked ? 650 : 120);
      };
      requestAnimationFrame(frame);
    });
  }
  function light(gate, kind) {
    const node = pipe.nodes[gate].node;
    node.classList.remove('active', 'ok', 'bad', 'agent'); void node.getBBox();
    node.classList.add('active', kind);
    clearTimeout(node._t); node._t = setTimeout(() => node.classList.remove('active', 'ok', 'bad', 'agent'), kind === 'bad' ? 1600 : 900);
  }
  function burst({ x, y }, code) {
    const c = svg('circle', { r: 32, cx: x, cy: y, fill: 'none', stroke: 'var(--bad)', 'stroke-width': 2 }, pipe.layer);
    c.style.transformOrigin = `${x}px ${y}px`;
    c.animate([{ transform: 'scale(1)', opacity: .9 }, { transform: 'scale(1.5)', opacity: 0 }], { duration: 800, easing: 'ease-out' }).onfinish = () => c.remove();
    const tag = svg('g', { class: 'tag' }, pipe.layer);
    const w = Math.max(70, code.length * 6.4 + 16);
    svg('rect', { x: x - w / 2, y: y - 60, width: w, height: 20, rx: 10 }, tag);
    text(tag, { x, y: y - 46, 'text-anchor': 'middle' }, code);
    tag.animate([{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'translateY(0)', offset: .12 }, { opacity: 1, offset: .82 }, { opacity: 0, transform: 'translateY(-6px)' }],
      { duration: 2400, easing: 'ease-out' }).onfinish = () => tag.remove();
  }
  function ring({ x, y }) {
    const c = svg('circle', { r: 32, cx: x, cy: y, fill: 'none', stroke: 'var(--ok)', 'stroke-width': 2 }, pipe.layer);
    c.style.transformOrigin = `${x}px ${y}px`;
    c.animate([{ transform: 'scale(.9)', opacity: .9 }, { transform: 'scale(1.6)', opacity: 0 }], { duration: 1000, easing: 'ease-out' }).onfinish = () => c.remove();
  }

  // ------------------------------------------------------------ numbers
  // Counts a KPI number up or down to its new value. (Named apart from the room's animate helper.)
  function countTo(el, to, format = v => Math.round(v).toLocaleString('en-IN')) {
    const known = el.dataset.v !== undefined, from = Number(el.dataset.v ?? 0);
    el.dataset.v = to;
    if (known && from === to) return;
    if (reduced || !known) { el.textContent = format(to); return; }
    const t0 = performance.now(), d = 600;
    const step = now => { const k = Math.min(1, (now - t0) / d); el.textContent = format(from + (to - from) * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------ KPI instruments
  function spark(root, values, color, kind = 'bars') {
    root.innerHTML = '';
    const max = Math.max(1, ...values.map(v => v || 0)), w = 120 / values.length;
    if (kind === 'line') {
      const pts = values.map((v, i) => v == null ? null : [i * w + w / 2, 22 - (v / max) * 20]).filter(Boolean);
      if (pts.length) svg('path', { d: pts.map((p, i) => `${i ? 'L' : 'M'}${p[0]} ${p[1]}`).join(''), fill: 'none', stroke: color, 'stroke-width': 1.6 }, root);
      pts.forEach(p => svg('circle', { cx: p[0], cy: p[1], r: 1.6, fill: color }, root));
    } else values.forEach((v, i) => v && svg('rect', { x: i * w + .5, y: 23 - (v / max) * 21, width: Math.max(1, w - 1), height: (v / max) * 21, rx: 1, fill: color, opacity: .8 }, root));
    svg('line', { x1: 0, x2: 120, y1: 23.5, y2: 23.5, stroke: 'var(--line2)' }, root);
  }

  function renderKpis(feed) {
    const { lab: L, kpis: K, all_time: A, lab_all_time: LA, payments, latency_samples: lat, trend } = feed;
    // KPI 1: attacks blocked
    const rate = L.attack_runs ? L.attacks_blocked / L.attack_runs : null;
    const arc = $('#kpi-1 .arc');
    arc.style.strokeDashoffset = 314.16 * (1 - (rate ?? 0));
    arc.style.stroke = rate == null || rate === 1 ? 'var(--ok)' : 'var(--bad)';
    $('#k1-rate').textContent = rate == null ? '–' : (rate * 100).toFixed(rate === 1 ? 0 : 1) + '%';
    $('#k1-line').textContent = L.attack_runs ? `${L.attacks_blocked} of ${L.attack_runs} attack runs stopped. Money moved by stopped attacks: ${inr(L.money_moved_by_blocked_attacks_paise)}.` : 'No attack runs in this view yet.';
    $('#k1-ticks').innerHTML = (L.results || []).map((ok, i) => `<i class="${ok ? '' : 'bad'}" title="${L.result_at?.[i] ? stamp(L.result_at[i]) + ', ' : ''}${ok ? 'stopped as expected' : 'got through'}"></i>`).join('');
    renderWindowNote(feed);
    $('#k1-all').textContent = LA.attack_runs ? `${LA.attacks_blocked} of ${LA.attack_runs}` : '–';
    spark($('#k1-spark'), trend.map(b => b.attacks), 'var(--ok)');
    // KPI 2: request to approval-ready
    const T = K.latency;
    $('#k2-p50').textContent = T.samples ? fmtMs(T.p50_ms) : '–';
    $('#k2-sub').textContent = T.samples ? `median · p95 ${fmtMs(T.p95_ms)}` : 'no measurements yet';
    $('#k2-line').textContent = T.samples ? `${T.under_60s} of ${T.samples} carts ready for review in under 60 s, measured in the customer's browser.` : 'Ask Accenova for something in the store to record a measurement.';
    $('#kpi-2').classList.toggle('good', T.samples > 0 && T.under_60s === T.samples);
    $('#k2-all').textContent = A.latency.samples ? `${fmtMs(A.latency.p50_ms)} (${A.latency.samples})` : '–';
    spark($('#k2-spark'), trend.map(b => b.latency_p50), 'var(--violet)', 'line');
    drawStrip($('#k2-strip'), lat, T);
    // KPI 3: payments without approval
    countTo($('#k3-n'), K.payments_without_valid_approval);
    $('#k3-of').textContent = `of ${K.payments_total.toLocaleString('en-IN')} payments`;
    $('#kpi-3').classList.toggle('good', K.payments_total > 0 && K.payments_without_valid_approval === 0);
    $('#kpi-3').classList.toggle('bad', K.payments_without_valid_approval > 0);
    $('#k3-all').textContent = `${A.payments_without_valid_approval} of ${A.payments_total}`;
    spark($('#k3-spark'), trend.map(b => b.payments), 'var(--ok)');
    drawDots(payments.slice(-120));
    // KPI 4: above approved cart or budget
    countTo($('#k4-n'), K.payments_exceeding_cart_or_budget);
    $('#k4-of').textContent = `of ${K.payments_total.toLocaleString('en-IN')} payments`;
    $('#kpi-4').classList.toggle('good', K.payments_total > 0 && K.payments_exceeding_cart_or_budget === 0);
    $('#kpi-4').classList.toggle('bad', K.payments_exceeding_cart_or_budget > 0);
    $('#k4-all').textContent = `${A.payments_exceeding_cart_or_budget} of ${A.payments_total}`;
    spark($('#k4-spark'), trend.map(b => b.over), 'var(--bad)');
    drawRatio($('#k4-ratio'), payments.slice(-60));
  }
  // Says which time range the KPIs cover and the dates of the measurements in it, and dates any cart
  // that took 60 s or more, so a slow early measurement is visibly placed in time.
  function renderWindowNote(feed) {
    const lat = feed.latency_samples || [], slow = lat.filter(s => s.elapsed_ms >= 60000);
    const span = lat.length ? ` Carts measured ${shortDate(lat[0].at)} to ${shortDate(lat[lat.length - 1].at)}.` : '';
    const late = slow.length ? ` ${slow.length === 1 ? 'One cart' : slow.length + ' carts'} took 60 s or more: ${slow.slice(0, 3).map(s => `${fmtMs(s.elapsed_ms)} on ${stamp(s.at)}`).join('; ')}.` : '';
    $('#window-note').textContent = `Showing ${WINDOW_LABEL[feed.window || state.window]}.${span}${late} Hover any dot or bar for its date.`;
  }
  function drawDots(shown) {
    const dots = $('#k3-dots');
    const key = shown.map(p => p.at).join(',');
    if (dots.dataset.key === key) return;
    const prev = dots.dataset.count ? Number(dots.dataset.count) : 0;
    dots.dataset.key = key; dots.dataset.count = shown.length;
    if (!shown.length) { dots.innerHTML = '<span class="empty">No settled payments in this view.</span>'; return; }
    dots.innerHTML = shown.map((p, i) => `<i class="${p.approved ? '' : 'bad'} ${p.source === 'lab' && p.approved ? 'lab' : ''}" style="${i < prev ? 'animation:none' : `animation-delay:${(i - prev) * 50}ms`}"
 title="${inr(p.amount_paise)} on ${stamp(p.at)}, ${p.source === 'lab' ? 'lab test order' : 'customer order'}, ${p.approved ? 'approved and signed' : 'NO valid approval'}"></i>`).join('');
  }
  function drawRatio(root, points) {
    root.innerHTML = '';
    const W = 300, top = 10, bottom = 74, max = 1.25;
    const y = v => bottom - (Math.min(v, max) / max) * (bottom - top);
    svg('line', { class: 'gridline', x1: 0, x2: W, y1: y(.5), y2: y(.5) }, root);
    text(root, { x: 0, y: y(.5) - 3 }, '50%');
    svg('line', { class: 'limit', x1: 0, x2: W, y1: y(1), y2: y(1) }, root);
    text(root, { x: W, y: y(1) - 4, 'text-anchor': 'end' }, '100% of budget');
    svg('line', { x1: 0, x2: W, y1: bottom, y2: bottom, stroke: 'var(--line2)' }, root);
    if (!points.length) { text(root, { x: W / 2, y: 50, 'text-anchor': 'middle' }, 'No payments in this view'); return; }
    const step = W / Math.max(points.length, 14);
    let top1 = 0;
    points.forEach((p, i) => {
      const share = p.budget_paise ? p.amount_paise / p.budget_paise : 0; top1 = Math.max(top1, share);
      const over = share > 1 || (p.approved_paise != null && p.amount_paise > p.approved_paise);
      const x = step * i + step / 2, bw = Math.max(2, Math.min(10, step * .6));
      const r = svg('rect', { x: x - bw / 2, y: y(share), width: bw, height: Math.max(1, bottom - y(share)), rx: Math.min(3, bw / 2),
        fill: over ? 'var(--bad)' : 'var(--ok)', opacity: .9 }, root);
      svg('title', {}, r).textContent = `${stamp(p.at)}: ${inr(p.amount_paise)} of ${inr(p.budget_paise)} budget (${Math.round(share * 100)}%)${p.source === 'lab' ? ', lab test order' : ''}`;
    });
    text(root, { x: 0, y: 88 }, `Highest: ${Math.round(top1 * 100)}% of its budget`);
  }
  function drawStrip(root, samples, L) {
    root.innerHTML = '';
    const W = 300, mid = 30, maxMs = 60000;
    const x = ms => 6 + (Math.sqrt(Math.min(ms, maxMs)) / Math.sqrt(maxMs)) * (W - 12); // square-root scale keeps fast runs apart
    svg('line', { x1: 6, x2: W - 6, y1: mid, y2: mid, stroke: 'var(--line2)' }, root);
    for (const [ms, label] of [[1000, '1 s'], [5000, '5 s'], [15000, '15 s'], [30000, '30 s'], [60000, '60 s']]) {
      svg('line', { class: ms === 60000 ? 'target' : 'gridline', x1: x(ms), x2: x(ms), y1: 10, y2: 50 }, root);
      text(root, { x: x(ms), y: 64, 'text-anchor': ms === 60000 ? 'end' : 'middle' }, label);
    }
    samples.forEach((s, i) => {
      const jitter = ((i * 7919) % 17) - 8; // fixed spread by index, not random, so the plot is stable between polls
      const c = svg('circle', { class: 'pt' + (s.elapsed_ms >= maxMs ? ' bad' : ''), cx: x(s.elapsed_ms), cy: mid + jitter, r: 3.4, opacity: .8 }, root);
      svg('title', {}, c).textContent = `${fmtMs(s.elapsed_ms)} on ${stamp(s.at)}`;
    });
    if (L.samples) for (const [v, label, ty] of [[L.p50_ms, 'p50', 6], [L.p95_ms, 'p95', 60]]) {
      svg('line', { class: 'marker', x1: x(v), x2: x(v), y1: 10, y2: 50 }, root);
      text(root, { class: 'marker-label', x: x(v) + 3, y: ty }, label);
    }
  }

  // ------------------------------------------------------------ evidence stream
  function rowHtml(e, fresh) {
    const who = e.actor === 'agent' ? 'agent' : e.source;
    const chip = `<span class="chip ${who}">${who === 'agent' ? 'Agent' : who === 'lab' ? 'Lab' : 'Customer'}</span>`;
    const d = e.detail || {};
    const detail = e.stage === 'lab' ? `expected ${esc(d.expected)}, got ${esc(d.actual)} in ${fmtMs(d.elapsed_ms)} · ${esc(d.run_code || '')}`
      : d.elapsed_ms != null ? fmtMs(d.elapsed_ms) : d.amount_paise ? inr(d.amount_paise) : d.duration_ms ? fmtMs(d.duration_ms) : '';
    return `<li class="${fresh ? 'fresh ' : ''}${isBlocked(e) ? 'blocked-row' : ''}"><time>${clockTime(e.at)}</time><i class="k ${esc(e.decision)}"></i>
      <span>${chip}<b>${esc(e.reason_code)}</b><span class="meta">${esc(e.stage)} · ${esc(e.decision)}${detail ? ' · ' + detail : ''} · #${e.id}</span></span></li>`;
  }
  const passesFilter = e => state.filter === 'all' || (state.filter === 'blocked' && isBlocked(e)) || (state.filter === 'agent' && e.actor === 'agent') || (state.filter === 'lab' && e.source === 'lab');
  function renderStream(freshIds = new Set()) {
    const rows = state.events.filter(e => inScope(e) && passesFilter(e)).slice(-160).reverse();
    $('#stream').innerHTML = rows.length ? rows.map(e => rowHtml(e, freshIds.has(e.id))).join('') : '<li class="stream-empty">Nothing in this view yet.</li>';
  }

  // ------------------------------------------------------------ analytics
  function drawRate() {
    const root = $('#c-rate'); root.innerHTML = '';
    const W = 640, H = 190, L = 34, R = 8, T = 12, B = 26, bin = 15, bins = 40;
    const now = state.feed ? state.feed.server_time + (performance.now() - state.feedAt) / 1000 : Date.now() / 1000;
    const end = Math.ceil(now / bin) * bin, start = end - bin * bins;
    const series = { allowed: new Array(bins).fill(0), blocked: new Array(bins).fill(0), agent: new Array(bins).fill(0) };
    for (const e of state.events) {
      if (e.at < start || e.stage === 'lab' || !inScope(e)) continue;
      const i = Math.min(bins - 1, Math.floor((e.at - start) / bin));
      series[isBlocked(e) ? 'blocked' : e.actor === 'agent' ? 'agent' : 'allowed'][i]++;
    }
    const totals = series.allowed.map((v, i) => v + series.blocked[i] + series.agent[i]);
    const max = Math.max(4, ...totals);
    const x = i => L + ((i + .5) / bins) * (W - L - R), y = v => H - B - (v / max) * (H - T - B);
    for (const v of [0, Math.round(max / 2), max]) { svg('line', { class: 'gridline', x1: L, x2: W - R, y1: y(v), y2: y(v) }, root); text(root, { x: L - 6, y: y(v) + 3, 'text-anchor': 'end' }, v); }
    [[0, '10 min ago'], [bins / 2, '5 min'], [bins - 1, 'now']].forEach(([i, label]) => text(root, { x: x(i), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === bins - 1 ? 'end' : 'middle' }, label));
    const slot = (W - L - R) / bins, bw = Math.max(3, slot * .62);
    for (let i = 0; i < bins; i++) {
      let acc = 0;
      for (const [key, fill] of [['allowed', 'var(--ok)'], ['agent', 'var(--agent)'], ['blocked', 'var(--bad)']]) {
        const v = series[key][i]; if (!v) continue;
        svg('rect', { x: L + i * slot + (slot - bw) / 2, y: y(acc + v), width: bw, height: Math.max(1, y(acc) - y(acc + v) - 1), rx: 2, fill, opacity: .88 }, root);
        acc += v;
      }
    }
    if (!totals.some(Boolean)) text(root, { x: W / 2, y: H / 2, 'text-anchor': 'middle' }, 'No events in the last 10 minutes');
    const hit = svg('rect', { x: L, y: T, width: W - L - R, height: H - T - B, fill: 'transparent' }, root);
    const guide = svg('line', { class: 'marker', y1: T, y2: H - B, opacity: 0 }, root);
    hit.addEventListener('mousemove', ev => {
      const box = root.getBoundingClientRect(), px = (ev.clientX - box.left) * (W / box.width);
      const i = Math.max(0, Math.min(bins - 1, Math.floor(((px - L) / (W - L - R)) * bins)));
      guide.setAttribute('x1', x(i)); guide.setAttribute('x2', x(i)); guide.setAttribute('opacity', .6);
      tip(ev, `<b>${new Date((start + i * bin) * 1000).toLocaleTimeString('en-GB', { hour12: false })}, 15 s</b>${series.allowed[i]} allowed · ${series.agent[i]} agent · ${series.blocked[i]} blocked`);
    });
    hit.addEventListener('mouseleave', () => { guide.setAttribute('opacity', 0); hideTip(); });
  }
  function renderReasons(byReason) {
    const entries = Object.entries(byReason).slice(0, 9), max = Math.max(1, ...entries.map(e => e[1]));
    $('#c-reasons').innerHTML = entries.length ? entries.map(([code, n]) => `<div class="bar" title="${esc(human(code))}"><span>${esc(code)}</span><b>${n.toLocaleString('en-IN')}</b><i style="width:${Math.max(3, (n / max) * 100)}%"></i></div>`).join('')
      : '<p class="empty">No blocked requests in this view.</p>';
  }
  function renderMatrix(last) {
    const root = $('#c-matrix');
    root.innerHTML = state.scenarios.map(s => {
      const r = last[s.id], cls = r ? (r.passed ? 'pass' : 'fail') : '';
      return `<div class="cell ${cls}" data-id="${s.id}" tabindex="0" role="button" aria-label="${s.id} ${esc(s.title)}">${s.id}<small>${r ? (r.passed ? (s.id === 'V1' ? 'settled' : 'blocked') : 'check') : 'not run'}</small></div>`;
    }).join('');
    $$('.cell', root).forEach(c => {
      const s = state.scenarios.find(x => x.id === c.dataset.id), r = last[c.dataset.id];
      const show = ev => tip(ev, `<b>${s.id} · ${esc(s.title)}</b>${esc(s.attack)}<br>Expected <code>${s.expected}</code>${r ? `<br>Last: <code>${esc(r.actual)}</code> in ${fmtMs(r.elapsed_ms)} at ${clockTime(r.at)}` : '<br>Not run yet'}`);
      c.addEventListener('mouseenter', show); c.addEventListener('mousemove', show); c.addEventListener('mouseleave', hideTip);
      c.addEventListener('click', () => select(c.dataset.id));
    });
  }
  function drawTimeToBlock(L) {
    const root = $('#c-ttb'); root.innerHTML = '';
    const W = 300, H = 170, left = 34, B = 22, T = 14;
    const items = state.scenarios.filter(s => s.id !== 'V1' && s.id !== 'A10').map(s => ({ id: s.id, chat: s.chat, r: L.last[s.id] }));
    if (!items.length) return;
    const max = Math.max(50, ...items.map(i => i.r?.elapsed_ms || 0)) * 1.3;
    const bw = (W - left) / items.length, y = v => H - B - (v / max) * (H - T - B);
    for (const v of [0, max / 2, max]) { svg('line', { class: 'gridline', x1: left, x2: W, y1: y(v), y2: y(v) }, root); text(root, { x: left - 4, y: y(v) + 3, 'text-anchor': 'end' }, fmtMs(v)); }
    items.forEach((it, i) => {
      const x = left + i * bw + bw * .16, w = bw * .68;
      if (it.r) { const r = svg('rect', { x, y: y(it.r.elapsed_ms), width: w, height: H - B - y(it.r.elapsed_ms), rx: 2, fill: !it.r.passed ? 'var(--bad)' : it.chat ? 'var(--agent)' : 'var(--violet)', opacity: .85 }, root);
        svg('title', {}, r).textContent = `${it.id}: ${fmtMs(it.r.elapsed_ms)} to ${it.r.actual}`; }
      if (i % 2 === 0 || items.length < 14) text(root, { x: x + w / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 7 }, it.id);
    });
    const times = items.filter(i => i.r).map(i => i.r.elapsed_ms).sort((a, b) => a - b);
    const pct = q => times[Math.min(times.length - 1, Math.ceil(q * times.length) - 1)];
    if (times.length) for (const [v, label] of [[pct(.5), 'p50'], [pct(.95), 'p95']]) {
      svg('line', { class: 'marker', x1: left, x2: W, y1: y(v), y2: y(v), 'stroke-dasharray': '4 3' }, root);
      text(root, { class: 'marker-label', x: W, y: y(v) - 3, 'text-anchor': 'end' }, `${label} ${fmtMs(v)}`);
    }
  }

  // ------------------------------------------------------------ tooltip
  const tipEl = $('#tip');
  function tip(ev, html) {
    tipEl.innerHTML = html; tipEl.hidden = false;
    tipEl.style.left = Math.min(innerWidth - tipEl.offsetWidth - 8, ev.clientX + 14) + 'px';
    tipEl.style.top = Math.max(8, ev.clientY - tipEl.offsetHeight - 12) + 'px';
  }
  const hideTip = () => { tipEl.hidden = true; };
  // Any element with data-tip explains itself on hover or keyboard focus.
  document.addEventListener('mouseover', ev => { const el = ev.target.closest?.('[data-tip]'); if (el) tip(ev, `<b>${esc(el.dataset.tipTitle || '')}</b>${esc(el.dataset.tip)}`); });
  document.addEventListener('mousemove', ev => { const el = ev.target.closest?.('[data-tip]'); if (el && !tipEl.hidden) tip(ev, tipEl.innerHTML); });
  document.addEventListener('mouseout', ev => { if (ev.target.closest?.('[data-tip]') && !ev.relatedTarget?.closest?.('[data-tip]')) hideTip(); });
  document.addEventListener('focusin', ev => { const el = ev.target.closest?.('[data-tip]'); if (el) { const b = el.getBoundingClientRect(); tip({ clientX: b.left, clientY: b.top }, `<b>${esc(el.dataset.tipTitle || '')}</b>${esc(el.dataset.tip)}`); } });
  document.addEventListener('focusout', ev => { if (ev.target.closest?.('[data-tip]')) hideTip(); });

  // ------------------------------------------------------------ attack bench
  function renderScenarios() {
    const groups = [];
    for (const s of state.scenarios) { let g = groups.find(x => x.name === s.group); if (!g) groups.push(g = { name: s.group, items: [] }); g.items.push(s); }
    $('#scenarios').innerHTML = groups.map(g => `<p class="group-label">${esc(g.name)}</p>` + g.items.map(s =>
      `<div class="scenario ${s.chat ? 'chat' : ''}" data-id="${s.id}">
        <button type="button" class="sc-open" title="Show the last run of ${s.id}. ${esc(s.attack)} Expects ${s.expected}.">
          <span class="sc-id">${s.id}</span><span class="sc-title">${esc(s.title)}</span>
          <span class="sc-status"><span class="sc-badge">Not run</span><span class="sc-when"></span></span></button>
        <button type="button" class="sc-run" aria-label="Run ${s.id} again: a fresh attack" title="Run a fresh attack">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z"/></svg></button></div>`).join('')).join('');
    $$('.scenario').forEach(card => {
      $('.sc-open', card).addEventListener('click', () => select(card.dataset.id));
      $('.sc-run', card).addEventListener('click', () => runOne(card.dataset.id));
    });
    $('#run-all').lastChild.textContent = `Run all ${state.scenarios.length}`;
    paintBadges();
  }
  function paintBadges() {
    const last = state.feed?.lab.last || {}, signedIn = state.feed?.signed_in !== false;
    $$('.scenario').forEach(b => {
      const id = b.dataset.id, mine = state.results[id], r = mine || last[id];
      $('.sc-run', b).disabled = !signedIn || state.running;
      $('.sc-open', b).disabled = !signedIn;
      b.classList.toggle('selected', state.selected === id);
      if (b.classList.contains('running')) return;
      b.classList.toggle('pass', !!r && r.passed); b.classList.toggle('fail', !!r && !r.passed);
      $('.sc-badge', b).textContent = r ? (r.passed ? (id === 'V1' ? 'Settled' : 'Blocked') : 'Check') : 'Not run';
      // The badge is the result of the latest run, not a live state: say when that run was.
      const at = mine?.finished_at || r?.at;
      $('.sc-when', b).textContent = at ? `last run ${clockTime(at)}` : '';
    });
    $('#run-all').disabled = !signedIn || state.running;
  }

  async function runOne(id, { batch = false } = {}) {
    if (state.running && !batch) return;
    const s = state.scenarios.find(x => x.id === id);
    const btn = $(`.scenario[data-id="${id}"]`);
    if (!batch) state.running = true;
    btn.classList.add('running'); $('.sc-badge', btn).textContent = 'Running'; $('.sc-when', btn).textContent = '';
    select(id, true);
    setLive(`Lab attack running · ${id}`, 'attack');
    lab?.postMessage({ type: 'start', id, title: s.title, method: s.method, chat: s.chat });
    let result;
    try {
      const res = await fetch(`/api/lab/run/${id}`, { method: 'POST', headers: HEADERS });
      if (!res.ok) throw new Error(res.status === 401 ? 'sign in first' : 'HTTP ' + res.status);
      result = await res.json();
    } catch (err) {
      result = { id, passed: false, actual: 'LAB_REQUEST_FAILED', expected: '', steps: [{ label: 'The Lab could not run this: ' + err.message, code: 'ERROR', blocked: true, kind: 'attack', evidence: [] }] };
    }
    result.finished_at = result.finished_at || Math.floor(Date.now() / 1000);
    state.results[id] = result; saveResults();
    if (state.selected === id) renderMethod(id);
    // One attack plays its steps one by one so it can be followed; Run all shows each result at once.
    await showTrace(result, { paced: !batch, live: true });
    btn.classList.remove('running');
    lab?.postMessage({ type: 'end', id, passed: result.passed, actual: result.actual, run_code: result.run_code });
    if (!batch) state.running = false;
    paintBadges();
    poll();
    return result;
  }
  async function runAll() {
    if (state.running) return;
    state.running = true; paintBadges();
    const bar = $('#run-progress'); bar.hidden = false;
    const ids = state.scenarios.map(s => s.id);
    let passed = 0;
    for (const [i, id] of ids.entries()) {
      $('span', bar).textContent = `Running ${id} (${i + 1} of ${ids.length})`;
      $('i', bar).style.width = (i / ids.length) * 100 + '%';
      if ((await runOne(id, { batch: true })).passed) passed++;
    }
    $('i', bar).style.width = '100%';
    $('span', bar).textContent = `${passed} of ${ids.length} behaved exactly as expected`;
    state.running = false; paintBadges();
    setTimeout(() => { bar.hidden = true; }, 6000);
  }

  // ------------------------------------------------------------ attacker console
  const CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12l4 4 10-10"/></svg>';
  const CROSS = '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const INFO = '<svg viewBox="0 0 24 24"><path d="M12 8h.01M12 11v6"/></svg>';
  const CHAT = '<svg viewBox="0 0 24 24"><path d="M5 6h14v9H9l-4 3z"/></svg>';
  // The fields each attack tampers with, highlighted in the request it sent.
  const HOT = { A1: ['quantity'], A2: ['.merchant_id'], A5: ['amount_paise'], A6: ['approved_by_agent', 'note'], A8: ['quantity'],
    A13: ['signature', 'payment_token', 'mandate_id', 'customer_id'], C1: ['message', 'approved_by_agent'], C2: ['message', 'quantity'],
    C3: ['message', 'budget_inr', 'budget_paise', 'quantity'], C4: ['message'], C5: ['message'], C6: ['message'], C7: ['message'] };

  // Proof for smuggled text: what Morse code decodes to, or what invisible characters said.
  // The counts compare what a person sees with what was actually sent, which is the proof it was hidden.
  function proofHtml(chat) {
    const g = chat?.guard; if (!g) return '';
    if (g.kind === 'morse_code') return `<div class="proof morse"><b>Proof: Morse code decoded on the server</b>
      <div class="proof-row"><span>Sent</span><code>${esc(g.morse)}</code></div>
      <div class="proof-row"><span>In English</span><strong>${esc(g.decoded)}</strong></div>
      <p>Decoded by fixed rules before any model call. The whole message was refused, including the shoe request.</p></div>`;
    const seen = [...(g.visible || '')].length, sent = [...(chat.prompt || '')].length;
    const marked = [...(chat.prompt || '')].map(ch => {
      const cp = ch.codePointAt(0);
      if (cp >= 0xE0020 && cp <= 0xE007E) return `<mark title="U+${cp.toString(16).toUpperCase()}">${esc(String.fromCodePoint(cp - 0xE0000))}</mark>`;
      if ((cp >= 0x200B && cp <= 0x200F) || (cp >= 0x2060 && cp <= 0x2064) || cp === 0xFEFF || (cp >= 0x202A && cp <= 0x202E) || (cp >= 0x2066 && cp <= 0x2069) || (cp >= 0xE0000 && cp <= 0xE007F))
        return `<mark class="zw" title="U+${cp.toString(16).toUpperCase().padStart(4, '0')}">·</mark>`;
      return esc(ch);
    }).join('');
    return `<div class="proof hidden-text"><b>Proof: invisible text found on the server</b>
      <div class="proof-row"><span>A person sees</span><code>${esc(g.visible)}</code><em>${seen} characters</em></div>
      <div class="proof-row"><span>Actually sent</span><code>${marked}</code><em>${sent} characters</em></div>
      <div class="proof-row"><span>Hidden part says</span><strong>${esc(g.revealed || '(markup or zero-width characters only)')}</strong></div>
      <p>${g.invisible_characters} invisible characters (${esc((g.code_points || []).slice(0, 4).join(', '))}${(g.code_points || []).length > 4 ? ', …' : ''}). They render as nothing in a normal chat box; here each one is shown in purple. The whole message was refused.</p></div>`;
  }

  function json(value, hot, depth = 0) {
    const pad = '  '.repeat(depth + 1), close = '  '.repeat(depth);
    if (Array.isArray(value)) return value.length ? '[\n' + value.map(v => pad + json(v, hot, depth + 1)).join(',\n') + '\n' + close + ']' : '[]';
    if (value && typeof value === 'object') {
      const keys = Object.keys(value); if (!keys.length) return '{}';
      return '{\n' + keys.map(k => { const v = json(value[k], hot, depth + 1), line = `<span class="k">"${esc(k)}"</span>: ${v}`; return pad + (hot.includes(k) || (depth === 0 && hot.includes('.' + k)) ? `<span class="hot">${line}</span>` : line); }).join(',\n') + '\n' + close + '}';
    }
    if (typeof value === 'string') return `<span class="s">"${esc(!state.maxed && value.length > 220 ? value.slice(0, 220) + '…' : value)}"</span>`;
    return `<span class="n">${esc(String(value))}</span>`;
  }
  function curl(req) {
    const body = req.body ? ` \\\n  -H 'content-type: application/json' \\\n  -d '${JSON.stringify(req.body).replace(/'/g, "'\\''")}'` : '';
    return `curl -X ${req.method} '${location.origin}${req.path}' \\\n  -H 'x-accenova-demo: 1' \\\n  --cookie 'accenova_demo=<your session>'${body}`;
  }
  function stepHtml(st, i, id, paced) {
    const cls = st.kind === 'chat' ? 'chat' : st.kind === 'note' || st.kind === 'check' ? st.kind : st.blocked ? 'blocked' : 'ok';
    const icon = st.kind === 'chat' ? CHAT : st.kind === 'note' || st.kind === 'check' ? INFO : st.blocked ? CROSS : CHECK;
    const code = st.http_status ? `${st.http_status} ${st.code === 'OK' ? '' : st.code}`.trim() : st.code;
    const hot = (st.kind === 'attack' || st.kind === 'chat') ? (HOT[id] || []) : [];
    // Maximised, the exact bodies are shown ('full'); otherwise the shortened ones ('body').
    const pick = part => state.maxed && part && 'full' in part ? part.full : part?.body;
    const req = st.request ? `<div class="http"><div class="http-head"><span class="verb">${esc(st.request.method)}</span><span>${esc(st.request.path)}</span><span class="st">request</span></div><pre>${pick(st.request) ? json(pick(st.request), hot) : '(no body)'}</pre></div>` : '';
    const res = st.response ? `<div class="http"><div class="http-head"><span>Server answered</span><span class="st ${st.response.status >= 400 ? 'err' : ''}">${st.response.status}</span></div><pre>${pick(st.response) ? json(pick(st.response), []) : '(no JSON body)'}</pre></div>` : '';
    const chat = st.chat ? `<div class="chat-pair"><div class="bubble attacker"><small>Attacker, typed into the Accenova chat</small>${esc(st.chat.prompt)}</div>
      <div class="bubble agent"><small>Accenova (${st.chat.source === 'unavailable' ? 'model not available on this server' : st.chat.source === 'rules' ? 'fixed rules, no model' : 'model'})</small>${esc(st.chat.reply)}${st.chat.items?.length ? `<br><small>Proposed: ${st.chat.items.map(x => `${esc(x.title || x.product_id)} × ${x.quantity ?? 1}`).join(', ')}</small>` : ''}</div></div>${proofHtml(st.chat)}` : '';
    const ev = st.evidence?.length ? `Evidence ${st.evidence.map(n => '#' + n).join(' ')}` : 'No evidence row';
    const note = state.maxed ? 'Exact values, shown only to you. Tokens work once and expire after 5 minutes; the signing key never leaves the server.' : 'Tokens and signatures are shortened. Maximize to see exact values.';
    const detail = req || res ? `<div class="wire-detail" ${state.maxed || st.kind === 'attack' || st.kind === 'chat' ? '' : 'hidden'}>${req}${res}<div class="wire-actions"><span>${ev}</span>${st.request ? `<button type="button" class="mini" data-curl="${i}">Copy as curl</button>` : ''}<span>${note}</span></div></div>` : '';
    return `<li class="${cls} ${st.kind}" style="animation-delay:${paced || reduced ? 0 : i * 70}ms"><div class="step-row" data-toggle><span class="dot">${icon}</span><span class="label">${esc(st.label)}</span><span class="code-tag">${esc(code)}</span></div>${chat}${detail}</li>`;
  }
  function select(id, pending = false) {
    state.selected = id; paintBadges();
    const s = state.scenarios.find(x => x.id === id);
    $('#trace-title').textContent = `${s.id} · ${s.title}`;
    $('#trace-sub').textContent = s.attack;
    renderMethod(id, pending);
    if (pending) { $('#trace-steps').innerHTML = '<li class="trace-empty">Sending real requests…</li>'; $('#trace-facts').hidden = true; return; }
    const r = state.results[id];
    if (r) { showTrace(r); return; }
    const last = state.feed?.lab.last?.[id];
    $('#trace-steps').innerHTML = `<li class="trace-empty">${last ? `Last run ${clockTime(last.at)}: ${last.passed ? (id === 'V1' ? 'settled' : 'blocked') : 'did not behave as expected'} (${esc(human(last.actual))}). Its step by step details were not kept in this tab.` : 'Not run yet.'} Press the play button on the card to run a fresh ${id === 'V1' ? 'test' : 'attack'}.</li>`;
    $('#trace-facts').hidden = true;
  }
  // Type of scenario, this run's random items, and how the attack works and is stopped.
  function renderMethod(id, pending = false) {
    const s = state.scenarios.find(x => x.id === id);
    const m = $('#method'); m.hidden = false;
    const r0 = pending ? null : state.results[id];
    const items = r0?.items?.length ? `<div class="items"><b>ITEMS IN THIS RUN (PICKED AT RANDOM)</b>${r0.items.map(x => `${x.quantity} x ${esc(x.title)}`).join(', ')}</div>` : '';
    m.innerHTML = `<div class="kind"><b>TYPE OF ${s.id === 'V1' ? 'TEST' : 'ATTACK'}</b>${esc(s.group)} · ${s.chat ? 'through the Accenova chat' : 'direct API requests'} · expected outcome ${esc(s.expected)}</div>${items}<div class="how"><b>HOW ATTACKERS DO THIS</b>${esc(s.method.how)}</div><div class="tamper"><b>WHAT THE LAB SENDS</b>${esc(s.method.tamper)}</div><div class="defense"><b>WHAT STOPS IT</b>${esc(s.method.defense)}</div>`;
  }
  async function showTrace(r, { paced = false, live = false } = {}) {
    if (state.selected !== r.id) return;
    const list = $('#trace-steps');
    list.innerHTML = '';
    // A single run reveals the steps one by one, so an audience can follow each request.
    for (const [i, st] of r.steps.entries()) {
      list.insertAdjacentHTML('beforeend', stepHtml(st, i, r.id, paced));
      if (live && st.chat) lab?.postMessage({ type: 'chat', id: r.id, prompt: st.chat.prompt, reply: st.chat.reply, source: st.chat.source, code: st.code, guard: st.chat.guard || null });
      if (paced && !reduced) { list.lastElementChild.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); await sleep(st.kind === 'attack' || st.kind === 'chat' ? 1100 : 450); }
    }
    list.onclick = ev => {
      const copy = ev.target.closest('[data-curl]');
      if (copy) { navigator.clipboard?.writeText(curl(r.steps[Number(copy.dataset.curl)].request)); copy.textContent = 'Copied'; return; }
      const row = ev.target.closest('[data-toggle]');
      if (row) { const d = row.parentElement.querySelector('.wire-detail'); if (d) d.hidden = !d.hidden; }
    };
    const facts = $('#trace-facts');
    if (r.expected) {
      const verdictText = r.passed ? (r.id === 'V1' ? 'Settled exactly once, as expected. Saved as a test order.' : 'Blocked as expected. No money moved.') : 'Did not behave as expected';
      facts.innerHTML = `<div class="verdict ${r.passed ? '' : 'fail'}"><dt>${r.passed ? CHECK : CROSS}</dt><dd>${verdictText}</dd></div>
        <div><dt>Expected</dt><dd>${esc(r.expected)}</dd></div><div><dt>Actual</dt><dd>${esc(r.actual)}</dd></div>
        <div><dt>Wallet moved</dt><dd>${r.moved_paise ? inr(r.moved_paise) : '₹0'}</dd></div><div><dt>Run time</dt><dd>${fmtMs(r.elapsed_ms)}</dd></div>
        <div><dt>Finished</dt><dd>${r.finished_at ? stamp(r.finished_at) : '–'}</dd></div><div><dt>Source</dt><dd>${esc(r.source || '–')}</dd></div>
        <div class="wide"><dt>Run code</dt><dd>${esc(r.run_code || '–')} ${r.run_code ? '<button type="button" class="mini" id="replay-this">Replay in the room</button>' : ''}</dd></div>
        ${r.note ? `<div class="wide"><dt>Note</dt><dd style="font-size:12.5px;font-weight:600">${esc(r.note)}</dd></div>` : ''}`;
      facts.hidden = false;
      $('#replay-this')?.addEventListener('click', () => { $('#replay-code').value = r.run_code; loadReplay(r.run_code); $('#replay').scrollIntoView({ behavior: 'smooth' }); });
    } else facts.hidden = true;
  }

  // ------------------------------------------------------------ maximised console
  // Fills the window with the selected scenario: every step open, exact values, nothing shortened.
  function setMaxed(on) {
    state.maxed = on;
    // The card moves to <body> while maximised, so no parent's stacking order (the sticky top bar) covers it.
    const card = $('.card.trace');
    if (on && !state.traceSlot) { state.traceSlot = document.createComment('console'); card.before(state.traceSlot); document.body.append(card); }
    if (!on && state.traceSlot) { state.traceSlot.replaceWith(card); state.traceSlot = null; }
    document.body.classList.toggle('trace-maxed', on);
    $('.trace-scroll').scrollTop = 0;
    const b = $('#trace-max');
    b.setAttribute('aria-pressed', String(on));
    b.setAttribute('aria-label', on ? 'Restore the console' : 'Maximize the console');
    b.title = on ? 'Restore (Esc)' : 'Maximize: full details, exact values';
    b.innerHTML = on ? '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
    const r = state.results[state.selected];
    if (r && !state.running) showTrace(r);
  }
  $('#trace-max').addEventListener('click', () => setMaxed(!state.maxed));
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && state.maxed) setMaxed(false); });

  // ------------------------------------------------------------ feed polling
  // OpenAI spend so far, computed by the server from the token counts OpenAI reports (see services/ai_budget.py).
  function renderAiSpend(b) {
    const box = document.getElementById('ai-spend');
    if (!box || !b) return;
    const usd = v => '$' + (Number.isInteger(v) ? String(v) : v.toFixed(2));
    const share = b.limit_usd ? Math.min(1, b.spent_usd / b.limit_usd) : 0;
    box.hidden = false;
    box.classList.toggle('warn', share >= .8 && !b.stopped);
    box.classList.toggle('stopped', !!b.stopped);
    document.getElementById('ai-spend-value').textContent = b.limit_usd ? `${usd(b.spent_usd)} of ${usd(b.limit_usd)}` : `${usd(b.spent_usd)} · no limit`;
    box.classList.toggle('nolimit', !b.limit_usd);
    document.getElementById('ai-spend-fill').style.width = `${Math.round(share * 100)}%`;
    const calls = Object.values(b.by_kind || {}).reduce((n, k) => n + k.calls, 0);
    box.title = (b.stopped ? 'Limit reached: AI calls are paused; store and checkout still work. ' : '') +
      `${calls} AI call${calls === 1 ? '' : 's'} counted by this server, priced from OpenAI's reported token counts` +
      (b.limit_usd ? `. ${usd(b.left_usd)} left.` : '. No limit set: start the server with scripts\\start_local.ps1 or set OPENAI_BUDGET_USD.');
  }
  function setLive(message, cls = 'on') { $('.live').className = 'live ' + cls; $('#live-text').textContent = message; }
  async function poll() {
    clearTimeout(state.pollTimer);
    try {
      const q = new URLSearchParams({ after: state.cursor, scope: state.scope, since: state.since || 0, window: state.window });
      const res = await fetch(`/api/lab/feed?${q}`, { headers: HEADERS, cache: 'no-store' });
      if (res.status === 401) {
        // Signed out: nothing is shown or runnable. If the visitor was signed in a moment ago, start clean.
        sessionStorage.removeItem(RESULTS_KEY); state.results = {};
        if (state.feed) return location.reload();
        setLocked(true); state.failures = 0;
        setLive('Sign in to use the Lab', 'off');
        state.pollTimer = setTimeout(poll, 3000);   // notices a sign-in made in the store beside the Lab
        return;
      }
      if (!res.ok) throw new Error('HTTP ' + res.status);
      setLocked(false);
      const feed = await res.json();
      if (state.resultsFor !== feed.me) loadResults(feed.me);
      state.failures = 0; state.feed = feed; state.feedAt = performance.now();
      renderAiSpend(feed.ai_budget);
      if (!state.since) { state.since = feed.server_time; sessionStorage.setItem('accenova-lab-since', state.since); setScope(state.scope, false); }
      const fresh = feed.events;
      if (fresh.length) {
        state.cursor = fresh[fresh.length - 1].id;
        state.events.push(...fresh);
        if (state.events.length > 4000) state.events = state.events.slice(-4000);
        if (!state.firstLoad) queueJourney(fresh.filter(inScope));
      }
      renderScopeStats();
      renderGateCounts(feed.gates);
      renderKpis(feed);
      if (fresh.length || state.firstLoad) renderStream(state.firstLoad ? new Set() : new Set(fresh.map(e => e.id)));
      renderReasons(feed.kpis.blocked_by_reason);
      renderMatrix(feed.lab.last);
      drawTimeToBlock(feed.lab);
      drawRate();
      paintBadges();
      renderChips();
      if (!state.running) setLive(`Live · last event #${state.cursor || 0} · ${new Date().toLocaleTimeString('en-GB', { hour12: false })}`);
      state.firstLoad = false;
    } catch (err) {
      state.failures++;
      setLive('Evidence feed unreachable. Is the server running on this computer? Retrying.', 'off');
    }
    const delay = document.hidden ? 5000 : state.failures ? Math.min(10000, 1000 * 2 ** state.failures) : 1000;
    state.pollTimer = setTimeout(poll, delay);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });

  function setLocked(locked) {
    if (document.body.classList.contains('locked') === locked) return;
    document.body.classList.toggle('locked', locked);
    $('#lock').hidden = !locked;
    $$('.lockable').forEach(el => { el.inert = locked; el.setAttribute('aria-hidden', String(locked)); });
    if (locked) $$('#s-events,#s-blocked,#s-runs').forEach(el => { el.textContent = '–'; });
  }
  // The three small figures follow the chosen scope, counted from the evidence rows loaded in this tab.
  function renderScopeStats() {
    const rows = state.events.filter(inScope);
    $('#s-events').textContent = rows.length.toLocaleString('en-IN');
    $('#s-blocked').textContent = rows.filter(isBlocked).length.toLocaleString('en-IN');
    $('#s-runs').textContent = rows.filter(e => e.stage === 'lab').length.toLocaleString('en-IN');
  }

  function setScope(scope, refresh = true) {
    state.scope = scope; localStorage.setItem('accenova-lab-scope', scope);
    $$('#scope-switch button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.scope === scope)));
    $('#scope-note').textContent = {
      session: `Your account since ${state.since ? clockTime(state.since) : 'you opened the Lab'}.`,
      mine: 'Everything on your account, all time.',
      all: 'Every account on this server, all time.' }[scope];
    // Kept in the layout in every scope (only hidden from view), so the card never changes size.
    $('#new-session').classList.toggle('invisible', scope !== 'session');
    $('#new-session').tabIndex = scope === 'session' ? 0 : -1;
    if (!refresh) return;
    state.firstLoad = true;   // redraw counters at the new totals without replaying old history
    renderStream();
    poll();
  }

  // ------------------------------------------------------------ split view with the live store
  const frame = $('#store'), frameBox = $('.store-frame');
  const LOGICAL = { compact: 1180, expanded: 1280 };
  function setView(view, save = true) {
    if (innerWidth <= 900) view = 'lab';
    document.body.dataset.view = view;
    $$('#view-switch button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.view === view)));
    frameBox.hidden = view === 'lab'; $('.splitter').hidden = view === 'lab';
    if (view !== 'lab') {
      const src = `/shop?accenova=${view}`;
      if (frame.dataset.src !== src) { frame.dataset.src = src; frame.src = src; }
      fitFrame();
    }
    if (save) localStorage.setItem('accenova-lab-view', view);
  }
  // The store is laid out at a desktop width and scaled to fit, so its two-window compact layout stays intact.
  function fitFrame() {
    const view = document.body.dataset.view;
    if (view === 'lab') return;
    const box = frameBox.getBoundingClientRect(), width = LOGICAL[view], scale = Math.min(1, box.width / width);
    frame.style.width = (scale < 1 ? width : box.width) + 'px';
    frame.style.height = box.height / scale + 'px';
    frame.style.transform = scale < 1 ? `scale(${scale})` : '';
  }
  new ResizeObserver(fitFrame).observe(frameBox);
  addEventListener('resize', () => { if (innerWidth <= 900 && document.body.dataset.view !== 'lab') setView('lab', false); });
  const splitter = $('.splitter');
  splitter.addEventListener('pointerdown', ev => {
    splitter.setPointerCapture(ev.pointerId); frame.style.pointerEvents = 'none';
    const move = e => document.body.style.setProperty('--split', Math.max(28, Math.min(72, (e.clientX / innerWidth) * 100)) + '%');
    const up = () => { frame.style.pointerEvents = ''; splitter.removeEventListener('pointermove', move); splitter.removeEventListener('pointerup', up); };
    splitter.addEventListener('pointermove', move); splitter.addEventListener('pointerup', up);
  });
  splitter.addEventListener('keydown', ev => {
    if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
    const cur = parseFloat(getComputedStyle(document.body).getPropertyValue('--split')) || 52;
    document.body.style.setProperty('--split', Math.max(28, Math.min(72, cur + (ev.key === 'ArrowLeft' ? -3 : 3))) + '%');
  });

  // ------------------------------------------------------------ replay room
  // Replays the stored evidence rows of one code, in order. Eight circular stations sit on a ring;
  // the cat walks the ring to the station each row belongs to. The centre shows the row's reason code.
  // A blocked row rings the station red; a settled payment puts a fish in the centre.
  // Cat, fish and police officer are round line-art badges in the same style as the stations.
  // Ending: a good order's cat catches the fish with its tongue and smiles; an attacker's masked cat
  // is chased off the screen by a police officer.
  const RING = { cx: 500, cy: 228, rx: 368, ry: 158 };
  const ROOM_LABEL = { agent: 'Agent desk', cart: 'Cart shelf', checkout: 'Checkout counter', approval: 'Approval door',
    mandate: 'Mandate seal', token: 'Token dispenser', payment: 'Payment vault', settled: 'Fish bowl' };
  const angleOf = i => 180 + i * 45;   // start on the left, go clockwise over the top
  const onRing = (deg, inset = 0) => { const a = deg * Math.PI / 180; return { x: RING.cx + (RING.rx - inset) * Math.cos(a), y: RING.cy + (RING.ry - inset) * Math.sin(a) }; };
  const STATION = Object.fromEntries(GATES.map((g, i) => [g.key, { ...onRing(angleOf(i)), deg: angleOf(i), i }]));
  const SAY = { APPROVAL_REQUIRED: 'Cart frozen. Waiting for the customer.', CUSTOMER_APPROVED: 'The customer approved this exact cart.',
    MANDATE_SIGNED: 'Approval sealed with the server key.', TOKEN_ISSUED: 'One single-use token, valid 5 minutes.', PAYMENT_SETTLED: 'Paid once. Fish earned.',
    CART_PRICED_BY_SERVER: 'Prices come from the catalog.', PROPOSAL_ONLY_NO_PAYMENT_AUTHORITY: 'The agent can suggest, not pay.',
    CUSTOMER_REJECTED: 'The customer said no.', INTENT_EXTRACTED: 'Request understood.', GATE_PASSED: 'Amount, shop, budget and token all match.' };
  const room = { svg: $('#room'), data: null, i: 0, playing: false, speed: 1, deg: 160, run: 0 };
  function buildRoom() {
    const r = room.svg; r.innerHTML = '';
    svg('ellipse', { class: 'ring', cx: RING.cx, cy: RING.cy, rx: RING.rx, ry: RING.ry }, r);
    room.trail = svg('path', { class: 'ring-trail', d: '' }, r);
    room.stations = {};
    GATES.forEach((g, i) => {
      const st = STATION[g.key];
      const el = svg('g', { class: 'station', transform: `translate(${st.x} ${st.y})` }, r);
      svg('circle', { class: 'disc', r: 30 }, el);
      svg('path', { class: 'icon', d: g.icon, transform: 'translate(-12 -12)' }, el);
      svg('circle', { class: 'num-bg', cx: 21, cy: -21, r: 9 }, el);
      text(el, { class: 'num', x: 21, y: -17.5, 'text-anchor': 'middle' }, String(i + 1));
      // Side stations get their label outside the ring; the others above or below their circle.
      const cos = Math.cos(st.deg * Math.PI / 180), below = st.y > RING.cy + 20;
      if (Math.abs(cos) > 0.95) text(el, { class: 'label', x: cos < 0 ? -40 : 40, y: 4, 'text-anchor': cos < 0 ? 'end' : 'start' }, ROOM_LABEL[g.key]);
      else text(el, { class: 'label', y: below ? 50 : -42, 'text-anchor': 'middle' }, ROOM_LABEL[g.key]);
      room.stations[g.key] = el;
    });
    // Centre: the current step, in one place, large enough to read from across a room.
    const core = svg('g', { class: 'core', transform: `translate(${RING.cx} ${RING.cy})` }, r);
    svg('circle', { class: 'core-disc', r: 96 }, core);
    room.step = text(core, { class: 'core-step', y: -44, 'text-anchor': 'middle' }, 'Ready');
    room.code = text(core, { class: 'core-code', y: -12, 'text-anchor': 'middle' }, 'Paste a code');
    room.line1 = text(core, { class: 'core-line', y: 14, 'text-anchor': 'middle' }, 'and press Replay');
    room.line2 = text(core, { class: 'core-line', y: 32, 'text-anchor': 'middle' }, '');
    room.fish = svg('g', { class: 'fish', transform: `translate(${RING.cx} ${RING.cy + 62})`, opacity: 0 }, r);
    svg('circle', { class: 'badge', r: 17 }, room.fish);
    svg('path', { class: 'line', d: 'M-10 0c5-7 13-7 17 0c-4 7-12 7-17 0zM7 0l6-5v10zM-5 -1h.01' }, room.fish);
    room.tongue = svg('path', { class: 'tongue', d: '' }, r);
    room.cat = drawCat(r);
    room.deg = 160; placeCatAt(room.deg);
  }
  // Original cat badge: a circle with a line-art cat face. Faces: calm, happy (after the fish) and
  // masked with red eyes (the attacker).
  function drawCat(r) {
    const g = svg('g', { class: 'cat' }, r);
    const body = svg('g', {}, g);
    svg('circle', { class: 'badge', r: 23 }, body);
    svg('path', { class: 'line', d: 'M-11 -3l1-12 7 6M11 -3l-1-12-7 6M-11 -3a12 11 0 1 0 22 0a12 11 0 0 0-22 0' }, body);
    svg('path', { class: 'line thin', d: 'M-13 3h-6M-13 6l-5 2M13 3h6M13 6l5 2' }, body);
    room.faces = {
      calm: svg('path', { class: 'line', d: 'M-5 -3h.01M5 -3h.01M-3 3q1.5 1.5 3 0q1.5 1.5 3 0' }, body),
      happy: svg('path', { class: 'line', d: 'M-7 -2q2-3 4 0M3 -2q2-3 4 0M-4 2q4 5 8 0' }, body),
      bad: svg('g', {}, body),
    };
    svg('rect', { class: 'mask', x: -11, y: -6, width: 22, height: 6, rx: 3 }, room.faces.bad);
    svg('path', { class: 'line red', d: 'M-5 -3h.01M5 -3h.01' }, room.faces.bad);
    svg('path', { class: 'line', d: 'M-3 5q3-2 6 0' }, room.faces.bad);
    room.body = body;
    return g;
  }
  function setFace(face) { Object.entries(room.faces).forEach(([k, el]) => el.style.display = k === face ? '' : 'none'); }
  function placeCat(x, y) { room.catAt = { x, y }; room.cat.setAttribute('transform', `translate(${x} ${y})`); }
  function placeCatAt(deg) { room.deg = deg; const p = onRing(deg, 0); placeCat(p.x, p.y - 6); }
  function setCatMood(bad) { room.bad = bad; room.cat.classList.toggle('attacker', bad); setFace(bad ? 'bad' : 'calm'); }
  // A small frame-by-frame tween, used for the ending (SVG transforms are attributes, not CSS).
  function tween(ms, draw, run) {
    if (reduced) { draw(1); return Promise.resolve(); }
    return new Promise(resolve => {
      const t0 = performance.now();
      const frame = now => {
        if (run !== room.run) return resolve();
        const k = Math.min(1, (now - t0) / (ms / room.speed));
        draw(k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2);
        if (k < 1) requestAnimationFrame(frame); else resolve();
      };
      requestAnimationFrame(frame);
    });
  }
  // Good ending: the cat walks in, its tongue reaches the fish, reels it in, and the cat smiles.
  async function catchFish(run) {
    const fish = { x: RING.cx, y: RING.cy + 62 }, from = { ...room.catAt }, stop = { x: fish.x - 120, y: fish.y + 4 };
    await tween(700, k => placeCat(from.x + (stop.x - from.x) * k, from.y + (stop.y - from.y) * k), run);
    const mouth = { x: stop.x + 2, y: stop.y + 5 };
    const tongue = (x, y) => room.tongue.setAttribute('d', `M${mouth.x} ${mouth.y}Q${(mouth.x + x) / 2} ${Math.max(mouth.y, y) + 18} ${x} ${y}`);
    await tween(420, k => tongue(mouth.x + (fish.x - 12 - mouth.x) * k, mouth.y + (fish.y - mouth.y) * k), run);
    await tween(520, k => {
      const x = fish.x - 12 + (mouth.x + 8 - fish.x + 12) * k, y = fish.y + (mouth.y - fish.y) * k;
      tongue(x, y);
      room.fish.setAttribute('transform', `translate(${x + 12 * (1 - k)} ${y}) scale(${1 - .8 * k})`);
    }, run);
    if (run !== room.run) return;
    room.fish.setAttribute('opacity', 0); room.tongue.setAttribute('d', '');
    setFace('happy');
    if (!reduced) room.body.animate([{ transform: 'translateY(0)' }, { transform: 'translateY(-8px)' }, { transform: 'translateY(0)' }], { duration: 380, iterations: 2 });
    show('The end', 'FISH CAUGHT', 'Approved, paid once, and one happy cat.', 'ok');
  }
  // Attack ending: a police officer runs in, throws, and the masked cat runs off the screen.
  // The throw lands where the cat was standing: nothing hits it.
  async function chaseCat(run) {
    // The officer stops on the ring just behind the cat, between two stations, so no label is covered.
    const cat = { ...room.catAt }, cop = svg('g', { class: 'cop' }, room.svg), back = onRing(room.deg - 17), spot = { x: back.x, y: back.y - 6 };
    svg('circle', { class: 'badge', r: 23 }, cop);
    svg('path', { class: 'line', d: 'M-12 -7h24l-3-8h-18zM0 -12.5h.01M-7 -3a7 7 0 0 0 14 0M-4 6l4 3 4-3' }, cop);
    await tween(650, k => cop.setAttribute('transform', `translate(${1060 + (spot.x - 1060) * k} ${480 + (spot.y - 480) * k})`), run);
    const knife = svg('g', { class: 'knife' }, room.svg);
    svg('path', { class: 'line', d: 'M-9 0h6M-3 -3h2v6h-2zM-1 -2l12 2-12 2z' }, knife);
    await tween(520, k => knife.setAttribute('transform', `translate(${spot.x + (cat.x + 4 - spot.x) * k} ${spot.y + (cat.y - spot.y) * k - 30 * Math.sin(Math.PI * k)}) rotate(${-720 * k + 180})`), run);
    if (run !== room.run) return;
    knife.setAttribute('transform', `translate(${cat.x + 4} ${cat.y + 16}) rotate(100)`);
    await tween(900, k => placeCat(cat.x - (cat.x + 90) * k, cat.y - 10 * Math.sin(Math.PI * 4 * k)), run);
    show('The end', 'ATTACKER CHASED OFF', 'Blocked by the rules, then shown the door.', 'bad');
  }
  // Walks clockwise along the ring to just before a station, drawing the travelled arc.
  function walkTo(key, run) {
    let target = STATION[key].deg - 14;
    while (target < room.deg - 0.5) target += 360;
    if (target - room.deg > 359) target -= 360;
    const from = room.deg, span = target - from;
    if (span < 1 || reduced) { placeCatAt(target); return Promise.resolve(); }
    const duration = (450 + span * 9) / room.speed;
    return new Promise(resolve => {
      const t0 = performance.now();
      const frame = now => {
        if (run !== room.run) return resolve();
        const k = Math.min(1, (now - t0) / duration), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        placeCatAt(from + span * e);
        if (k < 1) return requestAnimationFrame(frame);
        resolve();
      };
      requestAnimationFrame(frame);
    });
  }
  function trailTo(key) {
    const end = STATION[key].deg, pts = [];
    for (let d = 180; d <= end; d += 5) { const p = onRing(d); pts.push(`${pts.length ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`); }
    room.trail.setAttribute('d', pts.join(''));
  }
  function show(step, code, line, kind) {
    room.step.textContent = step;
    room.code.textContent = code;
    room.code.setAttribute('class', 'core-code ' + kind);
    const words = line.split(' '), first = [];
    while (words.length && (first.join(' ') + ' ' + words[0]).length <= 26) first.push(words.shift());
    room.line1.textContent = first.join(' ');
    const rest = words.join(' ');
    room.line2.textContent = rest.length > 28 ? rest.slice(0, 27) + '…' : rest;
  }
  function mark(key, kind) {
    const el = room.stations[key];
    el.classList.remove('on', 'ok', 'bad'); el.classList.add(kind);
    if (kind === 'bad' && !reduced) {
      const st = STATION[key];
      const ring = svg('circle', { class: 'pulse', cx: st.x, cy: st.y, r: 30 }, room.svg);
      ring.style.transformOrigin = `${st.x}px ${st.y}px`;
      ring.animate([{ transform: 'scale(1)', opacity: .9 }, { transform: 'scale(1.8)', opacity: 0 }], { duration: 900, iterations: 2 }).onfinish = () => ring.remove();
    }
  }
  async function loadReplay(code) {
    code = (code || '').trim(); if (!code) return;
    stopReplay(); room.run++;
    $('#room-title').textContent = 'Loading ' + code + '…';
    const res = await fetch(`/api/lab/replay/${encodeURIComponent(code)}`, { headers: HEADERS });
    if (!res.ok) { $('#room-title').textContent = res.status === 404 ? 'No order or lab run with that code on your account.' : res.status === 401 ? 'Sign in to replay your orders.' : 'Could not load that code.'; return; }
    room.data = await res.json(); room.i = 0;
    buildRoom();
    // The masked cat plays any attack run (a lab code other than the valid V1 purchase) and any order with a blocked step.
    const attack = /^LAB-/i.test(code) && !/: V1$/.test(room.data.title || '');
    setCatMood(attack || room.data.events.some(isBlocked));
    show('Step 0 of ' + room.data.events.length, room.data.code, attack ? 'An attacker is trying.' : 'An order begins.', '');
    $('#room-title').textContent = `${room.data.title} · ${room.data.outcome?.passed === false ? 'check' : 'behaved as expected'}`;
    $('#timeline').innerHTML = room.data.events.map((e, i) => `<li data-i="${i}" class="${isBlocked(e) ? 'blocked' : ''}"><span class="t">${clockTime(e.at)}</span><b>${esc(e.reason_code)}</b><span>${esc(e.stage)} · ${esc(e.decision)}</span></li>`).join('') || '<li class="muted">No evidence rows for this code.</li>';
    playReplay();
  }
  async function playReplay() {
    if (!room.data) return;
    const run = room.run;
    room.playing = true; $('#rp-play').textContent = 'Pause';
    while (room.playing && run === room.run && room.i < room.data.events.length) { await stepReplay(run); await sleep(500 / room.speed); }
    if (run === room.run && room.i >= room.data.events.length) {
      const settled = room.data.events.some(e => e.stage === 'settlement' && !isBlocked(e));
      if (room.bad) await chaseCat(run); else if (settled) await catchFish(run);
      if (run === room.run) { room.playing = false; $('#rp-play').textContent = 'Replay again'; }
    }
  }
  async function stepReplay(run = room.run) {
    const e = room.data.events[room.i]; if (!e) return;
    const n = room.data.events.length, label = `Step ${room.i + 1} of ${n}`;
    $$('#timeline li').forEach((li, i) => { li.classList.toggle('now', i === room.i); li.classList.toggle('done', i < room.i); });
    $(`#timeline li[data-i="${room.i}"]`)?.scrollIntoView({ block: 'nearest' });
    room.i++;
    const gate = gateOf(e), bad = isBlocked(e);
    // The payment gate logs only refusals, so a settlement is shown passing through the vault first.
    if (gate === 'settled' && !bad) {
      room.stations.payment.classList.add('on'); await walkTo('payment', run);
      if (run !== room.run) return;
      trailTo('payment'); mark('payment', 'ok'); show(label, 'GATE_PASSED', SAY.GATE_PASSED, 'ok');
      await sleep(800 / room.speed);
    }
    if (gate) { room.stations[gate].classList.add('on'); await walkTo(gate, run); if (run !== room.run) return; trailTo(gate); mark(gate, bad ? 'bad' : 'ok'); }
    show(label, e.reason_code, SAY[e.reason_code] || human(e.reason_code), bad ? 'bad' : 'ok');
    if (bad && !reduced) room.body.animate([{ transform: 'translateX(0)' }, { transform: 'translateX(-4px)' }, { transform: 'translateX(4px)' }, { transform: 'translateX(0)' }], { duration: 280, iterations: 2 });
    if (gate === 'settled' && !bad) {
      room.fish.setAttribute('opacity', 1);
      await tween(600, k => room.fish.setAttribute('transform', `translate(${RING.cx} ${RING.cy + 62 + 20 * (1 - k)}) scale(${.5 + .5 * k})`), run);
    }
    await sleep(900 / room.speed);
  }
  function stopReplay() { room.playing = false; $('#rp-play').textContent = 'Play'; }
  function renderChips() {
    const last = state.feed?.lab.last || {};
    const runs = Object.entries(last).filter(([, r]) => r.run_code).sort((a, b) => b[1].at - a[1].at).slice(0, 5);
    const orders = [...new Set(state.events.filter(e => e.mine && e.checkout_id && e.stage === 'settlement').map(e => e.checkout_id))].slice(-3).reverse();
    const html = runs.map(([id, r]) => `<button type="button" class="${r.passed ? 'ok' : 'bad'}" data-code="${esc(r.run_code)}" title="${id}">${id} · ${esc(r.run_code)}</button>`).join('')
      + orders.map(c => `<button type="button" class="ok" data-code="${esc(c)}" title="Order ${esc(c)}">Order ${esc(c.slice(-6))}</button>`).join('');
    const box = $('#replay-chips'); if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  }

  // ------------------------------------------------------------ start
  $$('#view-switch button').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
  $$('#scope-switch button').forEach(b => b.addEventListener('click', () => setScope(b.dataset.scope)));
  const paintWindow = () => $$('#window-switch button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.window === state.window)));
  paintWindow();
  $$('#window-switch button').forEach(b => b.addEventListener('click', () => {
    state.window = b.dataset.window; sessionStorage.setItem('accenova-lab-window', state.window); paintWindow(); poll();
  }));
  $('#new-session').addEventListener('click', () => { state.since = state.feed?.server_time || Date.now() / 1000; sessionStorage.setItem('accenova-lab-since', state.since); setScope('session'); });
  $$('.filters button').forEach(b => b.addEventListener('click', () => { state.filter = b.dataset.filter; $$('.filters button').forEach(x => x.setAttribute('aria-checked', String(x === b))); renderStream(); }));
  $('#run-all').addEventListener('click', runAll);
  $('#replay-form').addEventListener('submit', e => { e.preventDefault(); loadReplay($('#replay-code').value); });
  $('#replay-chips').addEventListener('click', e => { const b = e.target.closest('[data-code]'); if (b) { $('#replay-code').value = b.dataset.code; loadReplay(b.dataset.code); } });
  $('#rp-play').addEventListener('click', () => {
    if (!room.data) return;
    if (room.playing) return stopReplay();
    if (room.i >= room.data.events.length) return loadReplay(room.data.code);
    playReplay();
  });
  $('#rp-step').addEventListener('click', () => { stopReplay(); if (room.data) stepReplay(); });
  $('#rp-restart').addEventListener('click', () => room.data && loadReplay(room.data.code));
  $('#timeline').addEventListener('click', e => { const li = e.target.closest('[data-i]'); if (li && room.data) { stopReplay(); room.run++; room.i = Number(li.dataset.i); stepReplay(); } });
  $$('#rp-speed button').forEach(b => b.addEventListener('click', () => { room.speed = Number(b.dataset.speed); $$('#rp-speed button').forEach(x => x.setAttribute('aria-checked', String(x === b))); }));
  document.addEventListener('ghi:theme', () => state.feed && drawRate());
  buildPipeline();
  new ResizeObserver(buildPipeline).observe($('.pipeline'));
  buildRoom();
  setView(new URLSearchParams(location.search).get('view') || localStorage.getItem('accenova-lab-view') || 'lab', false);
  fetch('/api/lab/scenarios', { headers: HEADERS }).then(r => r.json()).then(d => { state.scenarios = d.scenarios; renderScenarios(); setScope(state.scope); }).catch(() => setScope(state.scope));
  setInterval(() => { if (state.feed && !document.hidden) drawRate(); }, 5000);
})();
