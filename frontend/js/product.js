'use strict';
// GHI product page: reads /product/<id>, renders that catalog record and every product in its category.
// Prices, ratings and stock come only from the catalog file; nothing here changes the cart or pays.
const $ = id => document.getElementById(id);
const money = n => new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', minimumFractionDigits:n % 1 === 0 ? 0 : 2, maximumFractionDigits:2}).format(n);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const productId = decodeURIComponent(location.pathname.split('/').pop());

const headers = {'X-Accenove-Demo': '1', 'Content-Type': 'application/json'};
const art = p => window.GHIVisuals ? GHIVisuals.productArt(p, escapeHTML) : '';

// Theme shared with the store: the button cycles System (follows the device), Light and Dark.
const LABEL = {system: 'Theme: follows your device', light: 'Theme: light', dark: 'Theme: dark'};
const systemDark = matchMedia('(prefers-color-scheme: dark)');
function applyTheme(choice) {
  localStorage.setItem('ghi-theme', choice);
  const dark = choice === 'dark' || (choice === 'system' && systemDark.matches);
  document.body.classList.toggle('dark', dark);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('theme').dataset.choice = choice; $('theme').setAttribute('aria-label', LABEL[choice]); $('theme').title = LABEL[choice];
}
applyTheme(localStorage.getItem('ghi-theme') || 'system');
systemDark.addEventListener('change', () => { if ((localStorage.getItem('ghi-theme') || 'system') === 'system') applyTheme('system'); });
$('theme').addEventListener('click', () => { const order = ['system', 'light', 'dark']; applyTheme(order[(order.indexOf(localStorage.getItem('ghi-theme') || 'system') + 1) % 3]); });

// Add to cart goes through the same server cart as the store: the server prices it and checks
// stock and the budget per order. Nothing here can pay.
// Catalog descriptions read "Title - feature." Show one only when it says something new.
function extraDescription(p){const rest=String(p.description||'').replace(p.title,'').replace(/^\s*-\s*/,'').replace(/\.$/,'').trim();const features=String(p.features||'').toLowerCase();return rest&&!features.includes(rest.toLowerCase())?rest+'.':'';}
async function addToCart(product, quantity) {
  const note = $('buy-note');
  note.textContent = 'Adding…';
  const session = await fetch('/api/demo/session', {method: 'POST', headers});
  if (session.status === 401) { note.innerHTML = 'Please <a href="/">sign in</a> to add items to your cart.'; return; }
  if (!session.ok) { note.textContent = 'Your cart is unavailable right now. Please try again.'; return; }
  const data = await session.json();
  const items = data.cart.items.map(i => ({product_id: i.product_id, quantity: i.quantity}));
  const line = items.find(i => i.product_id === product.product_id);
  if (line) line.quantity = Math.min(product.stock_quantity, line.quantity + quantity); else items.push({product_id: product.product_id, quantity});
  const response = await fetch('/api/demo/cart', {method: 'PUT', headers, body: JSON.stringify({version: data.cart_version, items})});
  if (response.ok) { note.innerHTML = `Added to your cart. <a href="/shop">Go to the store</a> to check out.`; return; }
  const detail = (await response.json().catch(() => ({}))).detail;
  note.textContent = detail === 'EXCEEDS_BUDGET' ? `That would take this order over your ${money(data.budget_paise / 100)} budget per order. Raise it in your account, or remove something first.`
    : detail === 'Insufficient stock' ? 'Not enough stock for that quantity.' : 'Could not add it. Please try again.';
}

function tile(p, current){
  return `<a class="catalog-tile${current ? ' current' : ''}" href="/product/${encodeURIComponent(p.product_id)}" ${current ? 'aria-current="page"' : ''}>
    <span class="ws-thumb art-thumb">${art(p)}</span><span><strong>${escapeHTML(p.title)}</strong>
    <span>${money(p.sale_price_inr)} · ★ ${escapeHTML(p.rating)}${p.stock_quantity > 0 ? '' : ' · Out of stock'}</span></span></a>`;
}

function render(product, siblings){
  document.title = `GHI Retail | ${product.title}`;
  $('crumb-category').textContent = product.category;
  const saving = product.mrp_inr - product.sale_price_inr;
  $('product').innerHTML = `<div class="product-visual">${art(product)}${product.discount_pct >= 1 ? `<span class="discount">${Math.round(product.discount_pct)}% off</span>` : ''}</div>
    <div class="product-copy"><span class="eyebrow">${escapeHTML(product.brand)}</span><h1>${escapeHTML(product.title)}</h1>
    <p class="rating"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.8z"/></svg>${escapeHTML(product.rating)} <span>${Number(product.verified_rating_count).toLocaleString('en-IN')} verified reviews</span></p>
    <p class="price">${money(product.sale_price_inr)}${saving > 0 ? ` <del>${money(product.mrp_inr)}</del><span class="save">Save ${money(saving)}</span>` : ''}</p>
    <p class="stock ${product.stock_quantity > 0 ? '' : 'out'}">${product.stock_quantity > 0 ? `In stock · ${product.stock_quantity} available` : 'Out of stock'}</p>
    <div class="buy-box"><div class="stepper"><button type="button" id="qty-minus" aria-label="One less">−</button><span id="qty">1</span><button type="button" id="qty-plus" aria-label="One more">+</button></div>
      <button type="button" class="button primary" id="add-to-cart" ${product.stock_quantity > 0 ? '' : 'disabled'}>${product.stock_quantity > 0 ? 'Add to cart' : 'Out of stock'}</button><p class="buy-note" id="buy-note" role="status"></p></div>
    ${extraDescription(product)?`<p>${escapeHTML(extraDescription(product))}</p>`:''}
    <h2>Highlights</h2><ul>${String(product.features || '').split(/[;|]/).map(f => f.trim()).filter(Boolean).map(f => `<li>${escapeHTML(f)}</li>`).join('')}</ul>
    <dl class="facts"><div><dt>Product ID</dt><dd>${escapeHTML(product.product_id)}</dd></div><div><dt>Quality tier</dt><dd>${escapeHTML(product.quality_tier)}</dd></div><div><dt>Value score</dt><dd>${Number(product.value_score).toFixed(1)} / 100</dd></div><div><dt>Premium score</dt><dd>${Number(product.premium_score).toFixed(1)} / 100</dd></div></dl>
    </div>`;
  let quantity = 1;
  const setQty = n => { quantity = Math.max(1, Math.min(product.stock_quantity || 1, n)); $('qty').textContent = quantity; };
  $('qty-minus').addEventListener('click', () => setQty(quantity - 1));
  $('qty-plus').addEventListener('click', () => setQty(quantity + 1));
  $('add-to-cart').addEventListener('click', () => addToCart(product, quantity).catch(() => { $('buy-note').textContent = 'Could not add it. Please try again.'; }));
  $('category-heading').textContent = `More in ${product.category}`;
  $('category-count').textContent = `${siblings.length} products`;
  $('category-list').innerHTML = siblings.map(p => tile(p, p.product_id === product.product_id)).join('');
}

fetch('/data/Accenove_products_v3.json').then(r => {if (!r.ok) throw new Error(`HTTP ${r.status}`);return r.json();}).then(data => {
  const product = data.products.find(p => p.product_id === productId);
  if (!product) {$('product').innerHTML = '<p>This product is not in the catalog.</p>';return;}
  const siblings = data.products.filter(p => p.category === product.category).sort((a, b) => a.sale_price_inr - b.sale_price_inr);
  render(product, siblings);
}).catch(() => {$('product').innerHTML = '<p>The catalog could not load. Start the local server as described in the README.</p>';});
