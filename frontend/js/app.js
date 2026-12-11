'use strict';
// DOM and formatting helpers: look up elements, format INR and escape catalog text before inserting HTML.
const $ = id => document.getElementById(id);
const money = n => new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR',minimumFractionDigits:n % 1 === 0 ? 0 : 2,maximumFractionDigits:2}).format(n);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Category icons provide local placeholders when catalog images are unavailable.
const icons = {'Smartphones & accessories':'','Audio & wearables':'','Computers & gaming':'⌨','Home & kitchen':'','Home appliances':'','Fashion & footwear':'','Beauty & personal care':'','Sports & fitness':'','Toys & entertainment':'','Christmas & gifting':''};
// In-memory catalog and the single shared cart. Refreshing the page resets this state.
let products = [], categories = [], cart = new Map(), featuredOffset = 0;
// Track how many units came from each source, including mixed-source products.
const cartSources = new Map();
// Workspace preferences and preview data share a state object with workspace.js.
const workspaceState = {mode:'expanded', budget:10000, preference:'Best value', recommendations:[], events:[]};
// Synthetic coupon: 10% of the sale subtotal, rounded to paise and capped at ₹1,000.
const couponDiscount = subtotal => Math.min(1000, Math.round(subtotal * 10) / 100);
// The display is informational; no payment is available in this checkpoint.
let canonicalVersion = null, canonicalQueue = Promise.resolve(), restoringCart = false, canonicalGeneration = 0;
const demoHeaders = {'X-Accenove-Demo':'1', 'Content-Type':'application/json'};
$('reviewer-sign-out').addEventListener('click', async () => {
  await canonicalQueue;
  const response = await fetch('/api/demo/sign-out', {method:'POST', headers:demoHeaders});
  if (response.ok) location.reload();
  else alert('Could not sign out. Please try again.');
});
$('reviewer-form').addEventListener('submit', async event => {
  event.preventDefault();
  const password = $('reviewer-password');
  try {
    const response = await fetch('/api/demo/sign-in', {method:'POST', headers:demoHeaders,
      body:JSON.stringify({username:$('reviewer-name').value, password:password.value,
        create_account:event.submitter.value === 'register'})});
    password.value = '';
    if (!response.ok) throw new Error('Unable to sign in or create this reviewer.');
    await loadDemoCart();
    $('reviewer-dialog').close();
    $('reviewer-error').textContent = '';
  } catch (error) { password.value = ''; $('reviewer-error').textContent = error.message; }
});
async function loadDemoCart() {
  const response = await fetch('/api/demo/session', {method:'POST', headers:demoHeaders});
  if (!response.ok) throw new Error('Local cart unavailable');
  const data = await response.json();
  canonicalVersion = data.cart_version;
  $('wallet-balance').textContent = money(data.balance_paise / 100);
  workspaceState.budget = data.budget_paise / 100;
  // Earlier simulated payments count against the same budget on the server, so the UI counts them too.
  workspaceState.spent = data.spent_paise / 100;
  budget(workspaceState.budget);
  restoringCart = true;
  cart.clear(); cartSources.clear();
  for (const item of data.cart.items) {
    cart.set(item.product_id, item.quantity);
    cartSources.set(item.product_id, {manual:item.quantity, agent:0});
  }
  renderCart();
  restoringCart = false;
}
function syncCanonicalCart() {
  if (restoringCart || canonicalVersion === null) return;
  const items = [...cart].map(([product_id, quantity]) => ({product_id, quantity}));
  const generation = canonicalGeneration;
  canonicalQueue = canonicalQueue.then(async () => {
    if (generation !== canonicalGeneration) return;
    const response = await fetch('/api/demo/cart', {method:'PUT', headers:demoHeaders,
      body:JSON.stringify({version:canonicalVersion, items})});
    if (!response.ok) {
      const detail = (await response.json().catch(() => ({}))).detail;
      throw new Error(cartProblem(detail, items));
    }
    canonicalVersion = (await response.json()).version;
  }).catch(async error => {
    canonicalGeneration++;
    try { await loadDemoCart(); } catch (_) { canonicalVersion = null; }
    friendlyNotice(error.message);
  });
}
// Explain a cart the server refused, in plain words with the numbers that caused it.
function cartProblem(detail, items) {
  if (detail === 'EXCEEDS_BUDGET') {
    let subtotal = 0;
    for (const line of items) { const p = byId(line.product_id); if (p) subtotal += p.sale_price_inr * line.quantity; }
    const total = subtotal - couponDiscount(subtotal), spent = workspaceState.spent || 0, left = Math.max(0, workspaceState.budget - spent);
    return `That didn't fit, so I've put your cart back as it was. Your cart would come to ${money(total)}, but ` +
      (spent ? `you've already spent ${money(spent)} of your ${money(workspaceState.budget)} budget on earlier orders, leaving ${money(left)}.`
             : `your budget is ${money(workspaceState.budget)}.`) + ' Raise your budget in preferences to add it.';
  }
  if (detail === 'STALE_CART') return 'Your cart changed in another tab, so I reloaded the latest version. Please try that again.';
  if (detail === 'Insufficient stock') return 'Sorry, there is not enough stock for that quantity. I have put your cart back as it was.';
  return 'I could not save that cart change, so I have put your cart back as it was. Please try again.';
}
// Show a message in the assistant chat when it is open, otherwise as a short notice on the page.
function friendlyNotice(text) {
  const chat = $('ws-messages');
  if (chat && !$('workspace')?.hidden) {
    const note = document.createElement('p'); note.className = 'assistant-message'; note.textContent = text; chat.append(note); return;
  }
  const toast = document.createElement('div'); toast.className = 'toast-notice'; toast.setAttribute('role', 'status'); toast.textContent = text;
  document.body.append(toast); setTimeout(() => toast.remove(), 9000);
}
function syncConfirmedBudget(amount) {
  const generation = canonicalGeneration;
  canonicalQueue = canonicalQueue.then(async () => {
    if (generation !== canonicalGeneration) return;
    if (canonicalVersion === null) throw new Error('Local cart unavailable.');
    const response = await fetch('/api/demo/budget', {method:'PUT', headers:demoHeaders,
      body:JSON.stringify({budget_paise:amount * 100})});
    if (!response.ok) throw new Error('Budget could not be saved for the current cart.');
    canonicalVersion = (await response.json()).cart_version;
  }).catch(async error => {
    canonicalGeneration++;
    alert(error.message);
    try { await loadDemoCart(); } catch (_) { canonicalVersion = null; }
  });
}
// Resolve an ID against the loaded catalog; prices and stock always come from that record.
const byId = id => products.find(p => p.product_id === id);
// Build a product image or category placeholder, including a fallback if an image fails to load.
function visual(p){const icon=icons[p.category] || ''; const image=p.image_available && p.image_path ? `<img src="${escapeHTML(p.image_path)}" alt="${escapeHTML(p.title)}" onerror="this.hidden=true;this.nextElementSibling.hidden=false"><span class="placeholder" hidden>${icon}</span>` : `<span class="placeholder">${icon}</span>`; return `<div class="product-visual">${image}<span class="visual-label">${escapeHTML(p.category)}</span>${p.discount_pct > 0 ? `<span class="discount">${escapeHTML(p.discount_pct)}% OFF</span>` : ''}</div>`;}
// Build a storefront card with catalog details and stock-aware actions.
function card(p){return `<article class="product-card">${visual(p).replace('</div>',`<div class="hover-details"><strong>${escapeHTML(p.title)}</strong><span>${escapeHTML(p.description)}</span><b>${money(p.sale_price_inr)}</b><button data-detail="${escapeHTML(p.product_id)}">View full details ↗</button></div></div>`)}<div class="product-info"><div class="brand">${escapeHTML(p.brand)}</div><h3>${escapeHTML(p.title)}</h3><div class="rating"><b> ${escapeHTML(p.rating)}</b> (${Number(p.verified_rating_count).toLocaleString('en-IN')} reviews)</div><div class="price">${money(p.sale_price_inr)} <del>${money(p.mrp_inr)}</del></div><div class="stock ${p.stock_quantity > 0 ? '' : 'out'}">${p.stock_quantity > 0 ? 'In stock' : 'Out of stock'}</div><div class="product-actions"><button data-detail="${escapeHTML(p.product_id)}">Details</button><button class="add" data-add="${escapeHTML(p.product_id)}" ${p.stock_quantity <= 0 ? 'disabled' : ''}>Add to cart</button></div></div></article>`;}
// Populate category navigation, product filters and the assistant preference choices.
function renderCategories(){ $('category-list').innerHTML=categories.map(c=>`<button class="category-tile" data-category="${escapeHTML(c)}"><span class="category-icon">${icons[c] || ''}</span><span>${escapeHTML(c)}</span></button>`).join(''); $('category-filter').innerHTML='<option value="">All categories</option>'+categories.map(c=>`<option value="${escapeHTML(c)}">${escapeHTML(c)}</option>`).join(''); $('agent-categories').innerHTML=categories.map(c=>`<label class="check"><input type="checkbox" value="${escapeHTML(c)}" disabled> ${escapeHTML(c)}</label>`).join('');}
// Filter catalog records by text, category and numeric sale-price bounds.
function renderProducts(){const q=$('search').value.trim().toLowerCase(), category=$('category-filter').value, min=$('min-price').value, max=$('max-price').value; const list=products.filter(p=>(!q || [p.title,p.brand,p.category,p.search_text,p.product_id].some(v=>String(v || '').toLowerCase().includes(q))) && (!category || p.category===category) && (min==='' || p.sale_price_inr>=Number(min)) && (max==='' || p.sale_price_inr<=Number(max))); $('product-list').innerHTML=list.map(card).join(''); $('result-count').textContent=`${list.length} of ${products.length} products`; $('empty').hidden=list.length>0;}
// Show a rotating selection of in-stock gifting products without changing the catalog.
function renderFeatured(){if(!products.length)return; const choices=products.filter(p=>p.category==='Christmas & gifting' && p.stock_quantity>0); const pool=choices.length?choices:products; $('featured-list').innerHTML=Array.from({length:Math.min(4,pool.length)},(_,i)=>card(pool[(featuredOffset+i)%pool.length])).join('');}
// Recalculate every bag view from the same cart, including coupon, savings and floating summary.
function sourceLabel(id){const c=cartSources.get(id)||{manual:0,agent:0};return `${c.manual?` Manual ${c.manual} `:""}${c.agent?` Agent ${c.agent}`:""}`;}
function renderCart(){let count=0,subtotal=0,mrp=0; const rows=[]; for(const [id,qty] of cart){const p=byId(id);if(!p)continue;count+=qty;subtotal+=p.sale_price_inr*qty;mrp+=p.mrp_inr*qty;rows.push(`<div class="cart-item"><div><strong>${escapeHTML(p.title)}</strong><span>${sourceLabel(id)}</span><span>Sale ${money(p.sale_price_inr)} each · MRP ${money(p.mrp_inr)} each</span><div class="product-actions"><button data-minus="${escapeHTML(id)}" aria-label="Decrease ${escapeHTML(p.title)} quantity">−</button><span>${qty}</span><button data-plus="${escapeHTML(id)}" aria-label="Increase ${escapeHTML(p.title)} quantity" ${qty>=p.stock_quantity?'disabled':''}>+</button><button class="remove" data-remove="${escapeHTML(id)}">Remove</button></div></div><strong>${money(p.sale_price_inr*qty)}</strong></div>`);} const coupon=couponDiscount(subtotal), total=Math.max(0,Math.round((subtotal-coupon)*100)/100); $('cart-count').textContent=count; $('bag-total').textContent=money(total); $('floating-bag-count').textContent=count; $('floating-bag-total').textContent=money(total); $('floating-bag').setAttribute('aria-label','Open cart, '+count+' items, final price '+money(total)); $('cart-open').setAttribute('aria-label',`Open cart, ${count} items, estimated total ${money(total)}`); $('cart-mrp').textContent=money(mrp); $('cart-subtotal').textContent=money(subtotal); $('cart-product-savings').textContent=money(mrp-subtotal); $('cart-coupon').textContent=money(coupon); $('cart-total').textContent=money(total); $('cart-savings').textContent=money(mrp-total); $('cart-items').innerHTML=rows.join('') || '<p class="muted">Your cart is empty. Find something wonderful to add.</p>';if(typeof renderWorkspace==='function')renderWorkspace();}
// Apply a quantity change only within the product’s available synthetic stock.
function changeCart(id,delta,source='manual'){const p=byId(id);if(!p || p.stock_quantity<=0)return false;const previous=cart.get(id)||0;const qty=Math.min(p.stock_quantity,Math.max(0,previous+delta));const counts=cartSources.get(id)||{manual:0,agent:0};if(qty>previous)counts[source]+=qty-previous;else {let removed=previous-qty;const take=Math.min(counts.manual,removed);counts.manual-=take;removed-=take;counts.agent=Math.max(0,counts.agent-removed);}if(qty){cart.set(id,qty);cartSources.set(id,counts);}else {cart.delete(id);cartSources.delete(id);}workspaceState.mixedApproved=false;renderCart();syncCanonicalCart();return qty!==previous;}
// Open a product detail dialog using the matching catalog record.
function details(id){const p=byId(id);if(!p)return; $('product-detail').innerHTML=`<div class="detail-layout">${visual(p)}<div><span class="eyebrow">${escapeHTML(p.brand)}</span><h2>${escapeHTML(p.title)}</h2><p>${escapeHTML(p.description)}</p><p>${escapeHTML(p.features)}</p><p> ${escapeHTML(p.rating)} (${Number(p.verified_rating_count).toLocaleString('en-IN')} reviews)</p><div class="price">${money(p.sale_price_inr)} <del>${money(p.mrp_inr)}</del> · ${escapeHTML(p.discount_pct)}% off</div><p class="stock ${p.stock_quantity>0?'':'out'}">${p.stock_quantity>0?'In stock':'Out of stock'}</p><button class="button primary" data-add="${escapeHTML(id)}" ${p.stock_quantity<=0?'disabled':''}>Add to cart</button></div></div>`; $('product-dialog').showModal();}
// Keep both budget controls within the demo limit and update their visual scale.
// This is a local shopping preference, not a payment authorization or security control.
function budget(value){
  const maximum=200000;
  let amount=Math.round(Number(value));
  if(!Number.isFinite(amount)) amount=1;
  amount=Math.min(maximum,Math.max(1,amount));
  const percent=amount/maximum*100;
  const high=percent>80;
  $('budget-number').value=amount;
  $('budget-range').value=amount;
  $('budget-range').classList.toggle('high-budget',high);
  $('budget-range').style.background=`linear-gradient(90deg, ${high?'#c90032':'#7500c8'} ${percent}%, var(--line) ${percent}%)`;
  $('budget-message').textContent=high?`Warning: ${Number(percent.toFixed(2))}% of the ₹2,00,000 maximum budget. This preference does not authorize payment.`:'This preference does not authorize payment.';
}
// Delegate product and cart button actions so newly rendered cards also respond.
document.addEventListener('click',e=>{const t=e.target.closest('button');if(!t)return; if(t.dataset.close)$(t.dataset.close).close(); if(t.dataset.category){$('category-filter').value=t.dataset.category;renderProducts();$('shop').scrollIntoView();} if(t.dataset.detail)details(t.dataset.detail);if(t.dataset.add){const added=changeCart(t.dataset.add,1);t.textContent=added?' Added to cart':'Stock limit reached';t.classList.toggle('added',added);clearTimeout(t.feedbackTimer);t.feedbackTimer=setTimeout(()=>{t.textContent='Add to cart';t.classList.remove('added');},2000);}if(t.dataset.minus)changeCart(t.dataset.minus,-1);if(t.dataset.plus)changeCart(t.dataset.plus,1);if(t.dataset.remove){cart.delete(t.dataset.remove);cartSources.delete(t.dataset.remove);renderCart();syncCanonicalCart();}if(t.classList.contains('agent-open'))$('agent-dialog').showModal();});
// Storefront controls: switch theme, open the bag and focus search.
// The theme choice is remembered so product pages opened in a new tab match it.
// 'ghi-theme' is shared with the home page: 'light', 'dark' or 'system' (the default, following the device).
{const saved=localStorage.getItem('ghi-theme');const dark=saved==='dark'||(saved!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches);if(dark){document.body.classList.add('dark');$('theme').setAttribute('aria-label','Switch to light mode');}}
$('theme').addEventListener('click',()=>{const dark=document.body.classList.toggle('dark');localStorage.setItem('ghi-theme',dark?'dark':'light');$('theme').textContent=dark?'':'';$('theme').setAttribute('aria-label',dark?'Switch to light mode':'Switch to dark mode');});
$('cart-open').addEventListener('click',()=>$('cart-dialog').showModal());
$('floating-bag').addEventListener('click',()=>$('cart-dialog').showModal());
$('header-search').addEventListener('click',()=>{$('shop').scrollIntoView({behavior:'smooth'});$('search').focus({preventScroll:true});});
// Re-render the product list whenever search or price filters change.
['search','category-filter','min-price','max-price'].forEach(id=>$(id).addEventListener('input',renderProducts));
$('clear-filters').addEventListener('click',()=>{['search','category-filter','min-price','max-price'].forEach(id=>$(id).value='');renderProducts();});
// Featured products rotate manually and automatically, respecting reduced-motion settings.
$('feature-prev').addEventListener('click',()=>{featuredOffset=(featuredOffset-1+25)%25;renderFeatured();});$('feature-next').addEventListener('click',()=>{featuredOffset++;renderFeatured();});
const featured=$('featured-list');const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');setInterval(()=>{if(!reducedMotion.matches && !featured.matches(':hover') && !featured.contains(document.activeElement) && !document.hidden){featuredOffset++;renderFeatured();}},5000);
// Preference controls coordinate category selection, budget input and the selected ranking preference.
$('all-categories').addEventListener('change',e=>{document.querySelectorAll('#agent-categories input').forEach(input=>{input.disabled=e.target.checked;if(e.target.checked)input.checked=false;});});
$('budget-range').addEventListener('input',e=>budget(e.target.value));$('budget-number').addEventListener('input',e=>{if(e.target.value!=='')budget(e.target.value);});$('budget-number').addEventListener('change',e=>budget(e.target.value));
$('preferences').addEventListener('click',e=>{const button=e.target.closest('button');if(!button)return;document.querySelectorAll('#preferences button').forEach(b=>{b.classList.toggle('selected',b===button);b.setAttribute('aria-pressed',String(b===button));});});
// Reject an empty category selection; saving preferences does not alter the cart.
$('save-agent').addEventListener('click',()=>{budget($('budget-number').value);if(!$('all-categories').checked && !document.querySelector('#agent-categories input:checked')){alert('Choose at least one category or select all categories.');return;}$('agent-dialog').close();});
// Load the supplied catalog from the local server and surface a helpful error if it cannot load.
fetch('/data/Accenove_products_v3.json').then(response=>{if(!response.ok)throw new Error(`HTTP ${response.status}`);return response.json();}).then(async data=>{if(!Array.isArray(data.products))throw new Error('Invalid catalog format');products=data.products;categories=[...new Set(products.map(p=>p.category))];renderCategories();renderProducts();renderFeatured();renderCart();budget(10000);try { await loadDemoCart(); } catch (_) { $('wallet-balance').textContent='Unavailable'; $('reviewer-dialog').showModal(); }}).catch(error=>{console.error('Catalog failed to load:',error);$('result-count').textContent='Catalog could not load. Start the local server as described in the README.';});
