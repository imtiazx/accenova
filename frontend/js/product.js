'use strict';
// GHI product page: reads /product/<id>, renders that catalog record and every product in its category.
// Prices, ratings and stock come only from the catalog file; nothing here changes the cart or pays.
const $ = id => document.getElementById(id);
const money = n => new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', minimumFractionDigits:n % 1 === 0 ? 0 : 2, maximumFractionDigits:2}).format(n);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const productId = decodeURIComponent(location.pathname.split('/').pop());

// Keep the theme the shopper chose in the store tab.
function applyTheme(dark){document.body.classList.toggle('dark', dark);$('theme').setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');}
{const saved = localStorage.getItem('ghi-theme');applyTheme(saved === 'dark' || (saved !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches));}
$('theme').addEventListener('click', () => {const dark = !document.body.classList.contains('dark');localStorage.setItem('ghi-theme', dark ? 'dark' : 'light');applyTheme(dark);});

function tile(p, current){
  return `<a class="catalog-tile${current ? ' current' : ''}" href="/product/${encodeURIComponent(p.product_id)}" ${current ? 'aria-current="page"' : ''}>
    <span class="tile-brand">${escapeHTML(p.brand)}</span><strong>${escapeHTML(p.title)}</strong>
    <span class="tile-price">${money(p.sale_price_inr)} <del>${money(p.mrp_inr)}</del></span>
    <span class="tile-meta">★ ${escapeHTML(p.rating)} · ${p.discount_pct >= 1 ? `${Math.round(p.discount_pct)}% off` : 'Everyday price'}${p.stock_quantity > 0 ? '' : ' · Out of stock'}</span></a>`;
}

function render(product, siblings){
  document.title = `GHI Retail | ${product.title}`;
  $('crumb-category').textContent = product.category;
  const saving = product.mrp_inr - product.sale_price_inr;
  $('product').innerHTML = `<div class="product-visual large"><span class="placeholder" aria-hidden="true">${escapeHTML(product.category.slice(0, 1))}</span><span class="visual-label">${escapeHTML(product.category)}</span>${product.discount_pct >= 1 ? `<span class="discount">${Math.round(product.discount_pct)}% OFF</span>` : ''}</div>
    <div class="product-copy"><span class="eyebrow">${escapeHTML(product.brand)}</span><h1>${escapeHTML(product.title)}</h1>
    <p class="rating"><b>★ ${escapeHTML(product.rating)}</b> from ${Number(product.verified_rating_count).toLocaleString('en-IN')} verified reviews · adjusted rating ${Number(product.adjusted_rating).toFixed(2)}</p>
    <p class="price">${money(product.sale_price_inr)} <del>${money(product.mrp_inr)}</del></p>
    ${saving > 0 ? `<p class="saving">You save ${money(saving)} (${Number(product.discount_pct).toFixed(0)}% off MRP)</p>` : '<p class="muted">No discount on this item right now.</p>'}
    <p class="stock ${product.stock_quantity > 0 ? '' : 'out'}">${product.stock_quantity > 0 ? `In stock · ${product.stock_quantity} available` : 'Out of stock'}</p>
    <p>${escapeHTML(product.description)}</p>
    <h2>Highlights</h2><ul>${String(product.features || '').split(/[;|]/).map(f => f.trim()).filter(Boolean).map(f => `<li>${escapeHTML(f)}</li>`).join('')}</ul>
    <dl class="facts"><div><dt>Product ID</dt><dd>${escapeHTML(product.product_id)}</dd></div><div><dt>Quality tier</dt><dd>${escapeHTML(product.quality_tier)}</dd></div><div><dt>Value score</dt><dd>${Number(product.value_score).toFixed(1)} / 100</dd></div><div><dt>Premium score</dt><dd>${Number(product.premium_score).toFixed(1)} / 100</dd></div></dl>
    <p class="fine">Add it to your cart from the store tab or ask Accenove. Synthetic catalog data; no affiliation with the brand is implied.</p></div>`;
  $('category-heading').innerHTML = `Everything in ${escapeHTML(product.category)}<span>.</span>`;
  $('category-count').textContent = `${siblings.length} products`;
  $('category-list').innerHTML = siblings.map(p => tile(p, p.product_id === product.product_id)).join('');
}

fetch('/data/Accenove_products_v3.json').then(r => {if (!r.ok) throw new Error(`HTTP ${r.status}`);return r.json();}).then(data => {
  const product = data.products.find(p => p.product_id === productId);
  if (!product) {$('product').innerHTML = '<p>This product is not in the catalog.</p>';return;}
  const siblings = data.products.filter(p => p.category === product.category).sort((a, b) => a.sale_price_inr - b.sale_price_inr);
  render(product, siblings);
}).catch(() => {$('product').innerHTML = '<p>The catalog could not load. Start the local server as described in the README.</p>';});
