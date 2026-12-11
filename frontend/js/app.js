'use strict';
// DOM and formatting helpers: look up elements, format INR and escape catalog text before inserting HTML.
const $ = id => document.getElementById(id);
const money = n => new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR',minimumFractionDigits:n % 1 === 0 ? 0 : 2,maximumFractionDigits:2}).format(n);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Drawn product illustrations (visuals.js): no photos, no brand imagery, nothing fetched.
const art = p => window.GHIVisuals ? GHIVisuals.productArt(p, escapeHTML) : '';
// Small square illustration used in lists (cart, chat, orders).
const thumb = p => `<span class="ws-thumb art-thumb">${art(p)}</span>`;
const icons = {};
// In-memory catalog and the single shared cart. Refreshing the page resets this state.
let products = [], categories = [], cart = new Map();
// Track how many units came from each source, including mixed-source products.
const cartSources = new Map();
// Workspace preferences and preview data share a state object with workspace.js.
const workspaceState = {mode:'expanded', budget:25000, preference:'Best value', recommendations:[], events:[]};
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
    // One step for everyone: sign in, and if that name is new, create the account.
    const attempt = create => fetch('/api/demo/sign-in', {method:'POST', headers:demoHeaders,
      body:JSON.stringify({username:$('reviewer-name').value.trim(), password:password.value, create_account:create})});
    let response = await attempt(false);
    if (response.status === 401) response = await attempt(true);
    password.value = '';
    if (!response.ok) throw new Error(response.status === 429 ? 'Too many attempts. Please wait a minute and try again.'
      : 'That name is taken and the password does not match. Check the password or choose a new name.');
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
  // Recorded for the account page; the budget is per order, so earlier spending is not deducted.
  workspaceState.spent = data.spent_paise / 100;
  workspaceState.autoAdd = data.auto_add !== false;
  budget(workspaceState.budget);
  document.dispatchEvent(new CustomEvent('accenove:session', {detail:data}));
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
    const total = subtotal - couponDiscount(subtotal);
    return `That didn't fit, so your cart is back as it was. This order would come to ${money(total)}, above your ` +
      `${money(workspaceState.budget)} budget per order. Raise it in preferences to add it.`;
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
    friendlyNotice(error.message);
    try { await loadDemoCart(); } catch (_) { canonicalVersion = null; }
  });
}
// Resolve an ID against the loaded catalog; prices and stock always come from that record.
const byId = id => products.find(p => p.product_id === id);
// Product visual: the drawn illustration, a discount badge, and a stock badge when sold out.
// Hover (or keyboard focus) reveals a quick summary on the picture: the old store feature, restyled.
function hoverDetails(p){const features=String(p.features||'').split(/[;|]/).map(f=>f.trim()).filter(Boolean).slice(0,3);
  return `<div class="hover-details" aria-hidden="true"><span class="hd-brand">${escapeHTML(p.brand)}</span><strong>${escapeHTML(p.title)}</strong>${features.length?`<ul>${features.map(f=>`<li>${escapeHTML(f)}</li>`).join('')}</ul>`:''}<div class="hd-scores"><span>Value ${Math.round(p.value_score)}</span><span>Premium ${Math.round(p.premium_score)}</span><span>${p.stock_quantity>0?`${p.stock_quantity} in stock`:'Out of stock'}</span></div><span class="hd-cta">View details</span></div>`;}
function visual(p,withDetails=false){return `<div class="product-visual">${art(p)}${withDetails?hoverDetails(p):''}${p.discount_pct >= 1 ? `<span class="discount">${Math.round(p.discount_pct)}% off</span>` : ''}${p.stock_quantity > 0 ? '' : '<span class="sold-out">Out of stock</span>'}</div>`;}
// Storefront card: the whole card opens details; Add to cart is the one action.
function card(p){const id=escapeHTML(p.product_id);return `<article class="product-card tilt"><button class="card-hit" data-detail="${id}" aria-label="View ${escapeHTML(p.title)}"></button>${visual(p,true)}<div class="product-info"><div class="brand">${escapeHTML(p.brand)}</div><h3>${escapeHTML(p.title)}</h3><div class="rating"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.8z"/></svg>${escapeHTML(p.rating)} <span>(${Number(p.verified_rating_count).toLocaleString('en-IN')})</span></div><div class="price">${money(p.sale_price_inr)}${p.mrp_inr > p.sale_price_inr ? ` <del>${money(p.mrp_inr)}</del>` : ''}</div><button class="add" data-add="${id}" ${p.stock_quantity <= 0 ? 'disabled' : ''}>${p.stock_quantity > 0 ? 'Add to cart' : 'Out of stock'}</button></div></article>`;}
// Populate category navigation, product filters and the assistant preference choices.
function renderCategories(){ $('category-list').innerHTML=categories.map(c=>{const count=products.filter(p=>p.category===c).length;return `<button class="category-tile" data-category="${escapeHTML(c)}"><span class="category-art">${art({category:c,title:'',keywords:'',brand:''})}</span><span class="category-name">${escapeHTML(c)}</span><span class="category-count">${count} products</span></button>`;}).join(''); $('category-filter').innerHTML='<option value="">All categories</option>'+categories.map(c=>`<option value="${escapeHTML(c)}">${escapeHTML(c)}</option>`).join(''); $('agent-categories').innerHTML=categories.map(c=>`<label class="check"><input type="checkbox" value="${escapeHTML(c)}" disabled> ${escapeHTML(c)}</label>`).join('');}
// Filter catalog records by text, category and numeric sale-price bounds.
function renderProducts(){const q=$('search').value.trim().toLowerCase(), category=$('category-filter').value, min=$('min-price').value, max=$('max-price').value; const list=products.filter(p=>(!q || [p.title,p.brand,p.category,p.search_text,p.product_id].some(v=>String(v || '').toLowerCase().includes(q))) && (!category || p.category===category) && (min==='' || p.sale_price_inr>=Number(min)) && (max==='' || p.sale_price_inr<=Number(max))); $('product-list').innerHTML=list.map(card).join(''); $('result-count').textContent=`${list.length} of ${products.length} products`; $('empty').hidden=list.length>0;}
// Show a rotating selection of in-stock gifting products without changing the catalog.
// The gift edit glides right to left on a loop (the list is drawn twice so the seam never shows).
// It pauses under the pointer or keyboard focus; with reduced motion it becomes a plain scroller.
function renderFeatured(){if(!products.length)return; const choices=products.filter(p=>p.category==='Christmas & gifting' && p.stock_quantity>0).sort((a,b)=>b.premium_score-a.premium_score).slice(0,12); const pool=choices.length?choices:products.slice(0,12); const cards=pool.map(card).join(''); $('featured-list').innerHTML=`<div class="marquee-track" style="--items:${pool.length}">${cards}<div class="marquee-copy" aria-hidden="true" inert>${cards}</div></div>`;}
// Hero: three festive picks float in a stack; each opens its details.
function renderHero(){const picks=products.filter(p=>p.category==='Christmas & gifting'&&p.stock_quantity>0).sort((a,b)=>b.premium_score-a.premium_score).slice(0,3);$('hero-stack').innerHTML=picks.map((p,i)=>`<button class="hero-card h${i}" data-detail="${escapeHTML(p.product_id)}" tabindex="-1">${art(p)}<span><b>${escapeHTML(p.title)}</b>${money(p.sale_price_inr)}</span></button>`).join('');}
// Recalculate every bag view from the same cart, including coupon, savings and floating summary.
function sourceLabel(id){const c=cartSources.get(id)||{manual:0,agent:0};if(c.agent&&c.manual)return `${c.agent} added by Accenove, ${c.manual} by you`;return c.agent?"Added by Accenove":"Added by you";}
function renderCart(){let count=0,subtotal=0,mrp=0; const rows=[]; for(const [id,qty] of cart){const p=byId(id);if(!p)continue;count+=qty;subtotal+=p.sale_price_inr*qty;mrp+=p.mrp_inr*qty;rows.push(`<div class="cart-item">${thumb(p)}<div><strong>${escapeHTML(p.title)}</strong><span>${sourceLabel(id)}</span><span>Sale ${money(p.sale_price_inr)} each · MRP ${money(p.mrp_inr)} each</span><div class="product-actions"><button data-minus="${escapeHTML(id)}" aria-label="Decrease ${escapeHTML(p.title)} quantity">−</button><span>${qty}</span><button data-plus="${escapeHTML(id)}" aria-label="Increase ${escapeHTML(p.title)} quantity" ${qty>=p.stock_quantity?'disabled':''}>+</button><button class="remove" data-remove="${escapeHTML(id)}">Remove</button></div></div><strong>${money(p.sale_price_inr*qty)}</strong></div>`);} const coupon=couponDiscount(subtotal), total=Math.max(0,Math.round((subtotal-coupon)*100)/100); $('cart-count').textContent=count; $('bag-total').textContent=money(total); $('floating-bag-count').textContent=count; $('floating-bag-total').textContent=money(total); $('floating-bag').setAttribute('aria-label','Open cart, '+count+' items, final price '+money(total)); $('cart-open').setAttribute('aria-label',`Open cart, ${count} items, estimated total ${money(total)}`); $('cart-mrp').textContent=money(mrp); $('cart-subtotal').textContent=money(subtotal); $('cart-product-savings').textContent=money(mrp-subtotal); $('cart-coupon').textContent=money(coupon); $('cart-total').textContent=money(total); $('cart-savings').textContent=money(mrp-total); $('cart-items').innerHTML=rows.join('') || '<div class="empty-state"><p>Your cart is empty.</p><p class="muted">Find something wonderful to add.</p></div>';if(typeof renderWorkspace==='function')renderWorkspace();}
// Apply a quantity change only within the product’s available synthetic stock.
function changeCart(id,delta,source='manual'){const p=byId(id);if(!p || p.stock_quantity<=0)return false;const previous=cart.get(id)||0;const qty=Math.min(p.stock_quantity,Math.max(0,previous+delta));const counts=cartSources.get(id)||{manual:0,agent:0};if(qty>previous)counts[source]+=qty-previous;else {let removed=previous-qty;const take=Math.min(counts.manual,removed);counts.manual-=take;removed-=take;counts.agent=Math.max(0,counts.agent-removed);}if(qty){cart.set(id,qty);cartSources.set(id,counts);}else {cart.delete(id);cartSources.delete(id);}workspaceState.mixedApproved=false;renderCart();syncCanonicalCart();return qty!==previous;}
// Product detail sheet: illustration on the left, facts and one Add to cart action on the right.
// Catalog descriptions read "Title - feature." Show one only when it says something new.
function extraDescription(p){const rest=String(p.description||'').replace(p.title,'').replace(/^\s*-\s*/,'').replace(/\.$/,'').trim();const features=String(p.features||'').toLowerCase();return rest&&!features.includes(rest.toLowerCase())?rest+'.':'';}
function details(id){const p=byId(id);if(!p)return; const features=String(p.features||'').split(/[;|]/).map(f=>f.trim()).filter(Boolean).slice(0,4); $('product-detail').innerHTML=`<div class="detail-layout">${visual(p)}<div class="detail-copy"><span class="eyebrow">${escapeHTML(p.brand)}</span><h2>${escapeHTML(p.title)}</h2><div class="rating"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.8z"/></svg>${escapeHTML(p.rating)} <span>${Number(p.verified_rating_count).toLocaleString('en-IN')} verified reviews</span></div><div class="price">${money(p.sale_price_inr)}${p.mrp_inr>p.sale_price_inr?` <del>${money(p.mrp_inr)}</del> <span class="save">${Math.round(p.discount_pct)}% off</span>`:''}</div>${extraDescription(p)?`<p>${escapeHTML(extraDescription(p))}</p>`:''}${features.length?`<ul class="feature-list">${features.map(f=>`<li>${escapeHTML(f)}</li>`).join('')}</ul>`:''}<p class="stock ${p.stock_quantity>0?'':'out'}">${p.stock_quantity>0?'In stock':'Out of stock'}</p><div class="detail-actions"><button class="button primary" data-add="${escapeHTML(id)}" ${p.stock_quantity<=0?'disabled':''}>Add to cart</button><a class="button ghost" href="/product/${encodeURIComponent(id)}">Full page</a></div></div></div>`; $('product-dialog').showModal();}
// Keep both budget controls within the demo limit and update their visual scale.
// This is a local shopping preference, not a payment authorization or security control.
// The budget is a per-order limit: ₹25,000 by default, up to ₹2,00,000 with a clear warning above the default.
const DEFAULT_BUDGET=25000, MAX_BUDGET=200000;
function budget(value){
  let amount=Math.round(Number(value));
  if(!Number.isFinite(amount)) amount=DEFAULT_BUDGET;
  amount=Math.min(MAX_BUDGET,Math.max(1,amount));
  const percent=amount/MAX_BUDGET*100;
  const high=amount>DEFAULT_BUDGET;
  $('budget-number').value=amount;
  $('budget-range').value=amount;
  $('budget-range').classList.toggle('high-budget',high);
  $('budget-range').style.setProperty('--fill',`${percent}%`);
  document.querySelectorAll('#budget-presets [data-preset]').forEach(b=>b.classList.toggle('selected',Number(b.dataset.preset)===amount));
  $('budget-message').textContent=high?`Heads up: each order can now cost up to ${money(amount)}, above the usual ${money(DEFAULT_BUDGET)}. You still approve every payment.`:'';
  $('budget-message').classList.toggle('warning',high);
}
// Delegate product and cart button actions so newly rendered cards also respond.
document.addEventListener('click',e=>{const t=e.target.closest('button');if(!t)return; if(t.dataset.close)$(t.dataset.close).close(); if(t.dataset.category){$('category-filter').value=t.dataset.category;renderProducts();$('shop').scrollIntoView();} if(t.dataset.detail)details(t.dataset.detail);if(t.dataset.preset)budget(t.dataset.preset);if(t.dataset.add){const added=changeCart(t.dataset.add,1);t.textContent=added?'Added':'Stock limit reached';t.classList.toggle('added',added);clearTimeout(t.feedbackTimer);t.feedbackTimer=setTimeout(()=>{t.textContent='Add to cart';t.classList.remove('added');},2000);}if(t.dataset.minus)changeCart(t.dataset.minus,-1);if(t.dataset.plus)changeCart(t.dataset.plus,1);if(t.dataset.remove){cart.delete(t.dataset.remove);cartSources.delete(t.dataset.remove);renderCart();syncCanonicalCart();}if(t.classList.contains('agent-open'))$('agent-dialog').showModal();});
// Storefront controls: switch theme, open the bag and focus search.
// The theme choice is remembered so product pages opened in a new tab match it.
// 'ghi-theme' is shared with the home page: 'light', 'dark' or 'system' (the default, following the device).
// The theme button cycles System (follows the device), Light and Dark.
const THEME_LABEL={system:'Theme: follows your device',light:'Theme: light',dark:'Theme: dark'};
const systemDark=matchMedia('(prefers-color-scheme: dark)');
function applyStoreTheme(choice){localStorage.setItem('ghi-theme',choice);const dark=choice==='dark'||(choice==='system'&&systemDark.matches);document.body.classList.toggle('dark',dark);document.documentElement.dataset.theme=dark?'dark':'light';$('theme').dataset.choice=choice;$('theme').setAttribute('aria-label',THEME_LABEL[choice]);$('theme').title=THEME_LABEL[choice];}
applyStoreTheme(localStorage.getItem('ghi-theme')||'system');
systemDark.addEventListener('change',()=>{if((localStorage.getItem('ghi-theme')||'system')==='system')applyStoreTheme('system');});
$('theme').addEventListener('click',()=>{const order=['system','light','dark'];const now=localStorage.getItem('ghi-theme')||'system';applyStoreTheme(order[(order.indexOf(now)+1)%3]);});
// Cards lean toward the pointer and the illustration turns, like an object in your hand.
const tiltMotion=!matchMedia('(prefers-reduced-motion: reduce)').matches;
document.addEventListener('pointermove',e=>{const c=e.target.closest?.('.tilt');if(!c||!tiltMotion)return;const b=c.getBoundingClientRect(),x=(e.clientX-b.left)/b.width,y=(e.clientY-b.top)/b.height;c.style.setProperty('--rx',`${(0.5-y)*7}deg`);c.style.setProperty('--ry',`${(x-0.5)*9}deg`);c.style.setProperty('--mx',`${x*100}%`);c.style.setProperty('--my',`${y*100}%`);});
document.addEventListener('pointerout',e=>{const c=e.target.closest?.('.tilt');if(c&&!c.contains(e.relatedTarget)){c.style.removeProperty('--rx');c.style.removeProperty('--ry');}});
$('cart-open').addEventListener('click',()=>$('cart-dialog').showModal());
$('floating-bag').addEventListener('click',()=>$('cart-dialog').showModal());
$('header-search').addEventListener('click',()=>{$('shop').scrollIntoView({behavior:'smooth'});$('search').focus({preventScroll:true});});
// Re-render the product list whenever search or price filters change.
['search','category-filter','min-price','max-price'].forEach(id=>$(id).addEventListener('input',renderProducts));
$('clear-filters').addEventListener('click',()=>{['search','category-filter','min-price','max-price'].forEach(id=>$(id).value='');renderProducts();});
// Featured products rotate manually and automatically, respecting reduced-motion settings.
// Arrow buttons nudge the moving row; it keeps gliding from there.
const featuredRow=$('featured-list');
function nudgeFeatured(direction){const track=featuredRow.querySelector('.marquee-track');if(!track)return;const step=track.firstElementChild?.getBoundingClientRect().width||240;
  const now=getComputedStyle(track).transform;const x=now&&now!=='none'?new DOMMatrix(now).m41:0;const half=track.scrollWidth/2;
  const duration=parseFloat(getComputedStyle(track).animationDuration)||60;let next=x-direction*(step+20);next=((next%half)-half)%half;
  track.style.animation='none';void track.offsetWidth;track.style.animation='';track.style.animationDelay=`${(next/half)*duration}s`;}
$('feature-prev').addEventListener('click',()=>nudgeFeatured(-1));$('feature-next').addEventListener('click',()=>nudgeFeatured(1));
// Preference controls coordinate category selection, budget input and the selected ranking preference.
$('all-categories').addEventListener('change',e=>{document.querySelectorAll('#agent-categories input').forEach(input=>{input.disabled=e.target.checked;if(e.target.checked)input.checked=false;});});
$('budget-range').addEventListener('input',e=>budget(e.target.value));$('budget-number').addEventListener('input',e=>{if(e.target.value!=='')budget(e.target.value);});$('budget-number').addEventListener('change',e=>budget(e.target.value));
$('preferences').addEventListener('click',e=>{const button=e.target.closest('button');if(!button)return;document.querySelectorAll('#preferences button').forEach(b=>{b.classList.toggle('selected',b===button);b.setAttribute('aria-pressed',String(b===button));});});
// Reject an empty category selection; saving preferences does not alter the cart.
$('save-agent').addEventListener('click',()=>{budget($('budget-number').value);if(!$('all-categories').checked && !document.querySelector('#agent-categories input:checked')){alert('Choose at least one category or select all categories.');return;}$('agent-dialog').close();});
// Load the supplied catalog from the local server and surface a helpful error if it cannot load.
fetch('/data/Accenove_products_v3.json').then(response=>{if(!response.ok)throw new Error(`HTTP ${response.status}`);return response.json();}).then(async data=>{if(!Array.isArray(data.products))throw new Error('Invalid catalog format');products=data.products;categories=[...new Set(products.map(p=>p.category))];renderCategories();renderProducts();renderFeatured();renderHero();renderCart();budget(DEFAULT_BUDGET);try { await loadDemoCart(); } catch (_) { $('wallet-balance').textContent='Unavailable'; $('reviewer-dialog').showModal(); }}).catch(error=>{console.error('Catalog failed to load:',error);$('result-count').textContent='Catalog could not load. Start the local server as described in the README.';});
