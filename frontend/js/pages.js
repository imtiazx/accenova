'use strict';
// Orders and Account pages. Everything shown comes from the signed-in account on the server
// (/api/demo/orders, /api/demo/session) and the catalog file; nothing here can pay or approve.
const $ = id => document.getElementById(id);
const money = n => new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR', minimumFractionDigits: n % 1 === 0 ? 0 : 2, maximumFractionDigits: 2}).format(n);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const headers = {'X-Accenove-Demo': '1', 'Content-Type': 'application/json'};
const page = document.body.dataset.page;
let catalog = new Map();

// ---------------------------------------------------------------- theme: System, Light, Dark
const systemDark = matchMedia('(prefers-color-scheme: dark)');
function applyTheme(choice) {
  localStorage.setItem('ghi-theme', choice);
  const dark = choice === 'dark' || (choice === 'system' && systemDark.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.body.classList.toggle('dark', dark);
  document.querySelectorAll('[data-theme-choice]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.themeChoice === choice)));
}
document.querySelectorAll('[data-theme-choice]').forEach(b => b.addEventListener('click', () => applyTheme(b.dataset.themeChoice)));
systemDark.addEventListener('change', () => { if ((localStorage.getItem('ghi-theme') || 'system') === 'system') applyTheme('system'); });
applyTheme(localStorage.getItem('ghi-theme') || 'system');

const art = p => window.GHIVisuals ? GHIVisuals.productArt(p, escapeHTML) : '';
const when = seconds => new Date(seconds * 1000).toLocaleString('en-IN', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'});

function signedOut() {
  $('content').innerHTML = `<div class="empty-state big"><h2>Sign in to continue</h2><p class="muted">Your orders and account details appear once you're signed in.</p><a class="button primary" href="/#access">Sign in or join</a></div>`;
}

// ---------------------------------------------------------------- orders
function orderCard(order) {
  const items = order.items.map(line => {
    const p = catalog.get(line.product_id) || {title: line.product_id, category: '', brand: ''};
    return `<li><span class="ws-thumb art-thumb">${art(p)}</span><a href="/product/${encodeURIComponent(line.product_id)}">${escapeHTML(p.title)}</a><span class="qty">× ${line.quantity}</span><b>${money((line.line_paise ?? (line.unit_paise || 0) * line.quantity) / 100)}</b></li>`;
  }).join('');
  const count = order.items.reduce((n, line) => n + line.quantity, 0);
  return `<article class="order-card reveal"><header><div><span class="eyebrow">${escapeHTML(when(order.paid_at))}</span><h3>${money(order.amount_paise / 100)}</h3></div>
    <div class="order-tags"><span class="channel ${order.channel === 'manual' ? 'manual' : 'agent'}">${order.channel === 'manual' ? 'Manual order' : 'Accenove agent order'}</span>
    <span class="status"><i aria-hidden="true"></i>Paid, simulated</span></div></header>
    <ul class="order-lines">${items}</ul>
    <footer><span>${count} item${count === 1 ? '' : 's'} · <span class="fine">Receipt ${escapeHTML(order.payment_id.slice(0, 12))}</span></span>
      <a class="button secondary small" href="/api/demo/orders/${encodeURIComponent(order.payment_id)}/invoice.pdf" target="_blank" rel="noopener">Invoice (PDF)</a></footer></article>`;
}
async function loadOrders() {
  const response = await fetch('/api/demo/orders', {headers});
  if (response.status === 401) return signedOut();
  if (!response.ok) throw new Error('unavailable');
  const data = await response.json();
  const total = data.orders.reduce((sum, o) => sum + o.amount_paise, 0) / 100;
  $('summary').innerHTML = `<div><dt>Orders</dt><dd>${data.orders.length}</dd></div><div><dt>Spent in total</dt><dd>${money(total)}</dd></div><div><dt>Wallet</dt><dd>${money(data.balance_paise / 100)}</dd></div>`;
  $('content').innerHTML = data.orders.length ? data.orders.map(orderCard).join('')
    : `<div class="empty-state big"><h2>No orders yet</h2><p class="muted">Orders appear here after you approve a payment in secure checkout.</p><a class="button primary" href="/shop">Start shopping</a></div>`;
}

// ---------------------------------------------------------------- account
async function loadAccount() {
  const [ordersResponse, sessionResponse] = await Promise.all([fetch('/api/demo/orders', {headers}), fetch('/api/demo/session', {method: 'POST', headers})]);
  if (ordersResponse.status === 401 || sessionResponse.status === 401) return signedOut();
  if (!ordersResponse.ok) throw new Error('unavailable');
  const data = await ordersResponse.json();
  const session = sessionResponse.ok ? await sessionResponse.json() : {auto_add: data.auto_add, budget_paise: data.budget_paise};
  const name = data.username || 'Shopper';
  const budget = session.budget_paise / 100;
  $('content').innerHTML = `
    <section class="account-card profile reveal"><span class="profile-avatar large" aria-hidden="true">${escapeHTML(name.slice(0, 1).toUpperCase())}</span><div><h2>${escapeHTML(name)}</h2><p class="muted">Demo account · simulated wallet</p></div><button class="button secondary" id="sign-out" type="button">Sign out</button></section>
    <section class="account-grid">
      <div class="account-card stat reveal"><span>Wallet</span><b>${money(data.balance_paise / 100)}</b></div>
      <div class="account-card stat reveal"><span>Spent so far</span><b>${money(data.spent_paise / 100)}</b></div>
      <a class="account-card stat reveal link-card" href="/orders"><span>Orders</span><b>${data.orders.length}</b></a>
    </section>
    <section class="account-card reveal"><h3>Budget per order</h3><p class="muted">Each order must fit this on its own. New accounts start at ₹25,000; the most is ₹2,00,000.</p>
      <div class="budget-presets">${[10000, 25000, 50000, 100000, 200000].map(v => `<button type="button" data-budget="${v}" class="${v === budget ? 'selected' : ''}">${v >= 100000 ? `₹${v / 100000}L` : `₹${v / 1000}k`}</button>`).join('')}</div>
      <form id="budget-form" class="inline-form"><label>₹ <input id="budget-input" type="number" min="1000" max="200000" step="1000" value="${budget}"></label><button class="button primary" type="submit">Save</button></form>
      <p id="budget-note" class="fine" role="status"></p></section>
    <section class="account-card reveal"><h3>Delivery address</h3><p class="muted">Used at checkout and printed on your invoices.</p>
      <form id="delivery-form" class="stack-form"><label>Full name <input id="delivery-name" maxlength="60" autocomplete="name" value="${escapeHTML(session.delivery?.name || '')}" required></label>
      <label>Address <textarea id="delivery-address" maxlength="200" rows="2" autocomplete="street-address" required placeholder="House, street, city and PIN code">${escapeHTML(session.delivery?.address || '')}</textarea></label>
      <button class="button primary" type="submit">Save address</button></form><p id="delivery-note" class="fine" role="status"></p></section>
    <section class="account-card reveal"><h3>Shopping with Accenove</h3>
      <label class="switch"><input id="auto-add" type="checkbox" role="switch" ${session.auto_add !== false ? 'checked' : ''}><span aria-hidden="true"></span> Add my exact requests straight to the cart</label>
      <p class="fine">When you name a brand or model. Broader requests always show picks to choose from. Checkout still needs your approval.</p><p id="auto-note" class="fine" role="status"></p></section>`;
  document.querySelectorAll('[data-budget]').forEach(b => b.addEventListener('click', () => { $('budget-input').value = b.dataset.budget; $('budget-form').requestSubmit(); }));
  $('budget-form').addEventListener('submit', async event => {
    event.preventDefault();
    const amount = Math.round(Number($('budget-input').value));
    if (!(amount >= 1000 && amount <= 200000)) { $('budget-note').textContent = 'Choose an amount between ₹1,000 and ₹2,00,000.'; return; }
    const response = await fetch('/api/demo/budget', {method: 'PUT', headers, body: JSON.stringify({budget_paise: amount * 100})});
    $('budget-note').textContent = response.ok ? (amount > 25000 ? `Saved. Each order can now cost up to ${money(amount)}, above the usual ₹25,000.` : `Saved: ${money(amount)} per order.`)
      : 'Your current cart costs more than that. Remove an item first, then save.';
    document.querySelectorAll('[data-budget]').forEach(b => b.classList.toggle('selected', response.ok && Number(b.dataset.budget) === amount));
  });
  $('auto-add').addEventListener('change', async event => {
    const response = await fetch('/api/demo/preferences', {method: 'PUT', headers, body: JSON.stringify({auto_add: event.target.checked})});
    $('auto-note').textContent = response.ok ? (event.target.checked ? 'Auto-add is on for your account.' : 'Auto-add is off for your account. It stays off when you sign in again.') : 'Could not save. Please try again.';
  });
  $('delivery-form').addEventListener('submit', async event => {
    event.preventDefault();
    const response = await fetch('/api/demo/delivery', {method: 'PUT', headers, body: JSON.stringify({name: $('delivery-name').value.trim(), address: $('delivery-address').value.trim()})});
    $('delivery-note').textContent = response.ok ? 'Saved. Checkout and invoices will use this address.' : 'Enter a name and a full address (at least 5 characters).';
  });
  $('sign-out').addEventListener('click', async () => { await fetch('/api/demo/sign-out', {method: 'POST', headers}); location.href = '/'; });
}

fetch('/data/Accenove_products_v3.json').then(r => r.ok ? r.json() : {products: []}).catch(() => ({products: []})).then(data => {
  catalog = new Map((data.products || []).map(p => [p.product_id, p]));
  return page === 'orders' ? loadOrders() : loadAccount();
}).then(() => {
  const observer = new IntersectionObserver(entries => entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); observer.unobserve(e.target); } }), {threshold: .08});
  document.querySelectorAll('.reveal').forEach((el, i) => { el.style.transitionDelay = `${Math.min(i, 6) * 60}ms`; observer.observe(el); });
}).catch(() => { $('content').innerHTML = '<div class="empty-state big"><h2>Something went wrong</h2><p class="muted">Check that the local server is running, then refresh.</p></div>'; });
