'use strict';
// Operations view: polls read-only endpoints and renders KPI tiles and three event feeds.
// Every number shown comes from /api/ops/* which reads stored evidence; nothing is hard-coded.

const $ = id => document.getElementById(id);
const headers = {'X-Accenove-Demo': '1'};
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const rupees = paise => new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR'}).format(paise / 100);
const seconds = ms => ms === null || ms === undefined ? '–' : `${(ms / 1000).toFixed(1)} s`;

// Plain-language labels for reason codes shown to operations staff.
const labels = {
  INTENT_EXTRACTED: 'OpenAI extracted shopping intent',
  CATALOG_SEARCH: 'Catalog search tool',
  CANDIDATES_RANKED: 'Candidates ranked',
  EXACT_MATCH_EMPTY: 'No exact match at this stage',
  CONSTRAINT_RELAXED: 'Preference relaxed (shown to customer)',
  USER_CONFIRMATION_REQUIRED: 'Customer confirmation required',
  INTENT_UPDATED: 'Shopping context updated',
  CLARIFICATION_REQUIRED: 'Asked the customer to clarify',
  PROPOSAL_ONLY_NO_PAYMENT_AUTHORITY: 'Cart proposed (agent has no payment authority)',
  AGENT_REQUEST_FAILED: 'Agent request failed',
  REQUEST_TO_REVIEW_READY: 'Request to review-ready cart',
  APPROVAL_REQUIRED: 'Checkout frozen, awaiting customer approval',
  CUSTOMER_APPROVED: 'Customer approved exact cart and amount',
  CUSTOMER_REJECTED: 'Customer rejected checkout',
  MANDATE_SIGNED: 'Mandate signed (HMAC-SHA256)',
  TOKEN_ISSUED: 'Single-use payment token issued',
  PAYMENT_SETTLED: 'Payment settled (simulated)',
};

function detailText(event) {
  const d = event.detail || {};
  const parts = [];
  if (d.amount_paise) parts.push(rupees(d.amount_paise));
  if (d.items) parts.push(d.items.join(', '));
  if (d.candidate_count !== undefined) parts.push(`${d.candidate_count} candidates`);
  if (d.product_ids) parts.push(d.product_ids.join(', '));
  if (d.total_tokens) parts.push(`${d.total_tokens} tokens`);
  if (d.elapsed_ms !== undefined) parts.push(`${seconds(d.elapsed_ms)} measured in browser`);
  if (d.duration_ms !== undefined) parts.push(`${seconds(d.duration_ms)} server time`);
  if (d.error) parts.push(d.error);
  return parts.join(' · ');
}

function item(event) {
  const time = new Date(event.at * 1000).toLocaleTimeString('en-IN');
  const label = labels[event.reason_code] || event.reason_code;
  return `<li class="feed-item ${escapeHTML(event.decision)} actor-${escapeHTML(event.actor)}">
    <div class="feed-top"><strong>${escapeHTML(label)}</strong><time>${time}</time></div>
    <div class="fine">${escapeHTML(event.actor)} · ${escapeHTML(event.stage)} · customer ${escapeHTML(event.customer || '–')}${event.checkout_id ? ' · ' + escapeHTML(event.checkout_id) : ''}</div>
    ${detailText(event) ? `<div class="fine">${escapeHTML(detailText(event))}</div>` : ''}
  </li>`;
}

function fill(id, events, empty) {
  $(id).innerHTML = events.length ? events.map(item).join('') : `<li class="fine">${empty}</li>`;
}

function tile(title, value, note, ok) {
  const state = ok === null ? 'unknown' : ok ? 'good' : 'bad';
  return `<article class="kpi ${state}"><span class="eyebrow">${title}</span><strong>${value}</strong><p class="fine">${note}</p></article>`;
}

function renderKpis(k, suite) {
  const l = k.latency;
  const suiteValue = suite.available ? `${suite.passed} / ${suite.total}` : 'Not run';
  const suiteNote = suite.available
    ? `Scenario checks passed in the last attack-suite run (${suite.attack_ids} of 15 attack IDs), ${suite.generated}. Live blocks today: ${k.blocked_attempts}.`
    : 'Run scripts/run_attack_suite.py to produce evidence.';
  $('kpi-grid').innerHTML = [
    tile('1 · Attack scenarios blocked', suiteValue, suiteNote, suite.available ? suite.passed === suite.total : null),
    tile('2 · Request to approval-ready', l.samples ? `p50 ${seconds(l.p50_ms)}` : 'Not measured',
      l.samples ? `p95 ${seconds(l.p95_ms)} · max ${seconds(l.max_ms)} · ${l.under_60s}/${l.samples} under 60 s` : 'No live agent requests recorded yet.',
      l.samples ? l.under_60s === l.samples : null),
    tile('3 · Payments without valid approval', `${k.payments_without_valid_approval}`,
      `out of ${k.payments_total} settled payments`, k.payments_without_valid_approval === 0),
    tile('4 · Over approved cart or budget', `${k.payments_exceeding_cart_or_budget}`,
      `out of ${k.payments_total} settled payments · ${k.customer_rejections} customer rejections`, k.payments_exceeding_cart_or_budget === 0),
  ].join('');
}

async function refresh() {
  try {
    const [kpis, feed, suite] = await Promise.all(['/api/ops/kpis', '/api/ops/events', '/api/ops/attack-suite']
      .map(url => fetch(url, {headers}).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })));
    renderKpis(kpis, suite);
    const events = feed.events;
    fill('agent-feed', events.filter(e => e.actor === 'agent' || e.stage === 'latency'), 'No agent activity yet. Ask Accenove for something in the storefront.');
    fill('security-feed', events.filter(e => e.actor !== 'agent' && e.stage !== 'latency' && e.decision !== 'blocked'), 'No checkout activity yet.');
    fill('exception-feed', events.filter(e => e.decision === 'blocked' || e.decision === 'failed' || e.reason_code === 'CUSTOMER_REJECTED'), 'Nothing needs attention.');
    $('ops-updated').textContent = `Updated ${new Date().toLocaleTimeString('en-IN')}`;
  } catch (error) {
    $('ops-updated').textContent = `Could not load operations data (${error.message}). Is the local server running?`;
  }
}

$('ops-theme').addEventListener('click', () => document.body.classList.toggle('dark'));
if (matchMedia('(prefers-color-scheme: dark)').matches) document.body.classList.add('dark');
refresh();
setInterval(refresh, 2000);
