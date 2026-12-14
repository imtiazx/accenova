'use strict';
// Home page behaviour: theme choice, the single sign-in step, the typing demo, scroll reveal
// and card light. Sign-in uses the same server endpoint as the store; no new account logic.
const $ = id => document.getElementById(id);
const headers = {'X-Accenova-Demo': '1', 'Content-Type': 'application/json'};
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');


// ---------------------------------------------------------------- one step for returning and new customers
const panel = $('access');
const copy = {
  signin: {title: 'Welcome back', note: 'Returning or new, it\'s the <strong>same single step</strong>.',
           autocomplete: 'current-password'},
  new: {title: 'New here? Same step.', note: 'Pick a name and password. A new name creates your demo account <strong>in the same step</strong>.',
        autocomplete: 'new-password'},
};
function setMode(mode) {
  panel.dataset.mode = mode;
  $('access-title').textContent = copy[mode].title;
  $('access-note').innerHTML = copy[mode].note;
  $('access-password').autocomplete = copy[mode].autocomplete;
  $('tab-signin').setAttribute('aria-selected', String(mode === 'signin'));
  $('tab-new').setAttribute('aria-selected', String(mode === 'new'));
  $('access-error').textContent = '';
}
document.querySelectorAll('a[data-mode], .tabs [data-mode]').forEach(el => el.addEventListener('click', () => {
  setMode(el.dataset.mode);
  if (el.tagName === 'A') setTimeout(() => $('access-name').focus({preventScroll: true}), 350);
}));
setMode('signin');

$('peek').addEventListener('click', () => {
  const field = $('access-password'), show = field.type === 'password';
  field.type = show ? 'text' : 'password';
  $('peek').textContent = show ? 'Hide' : 'Show';
  $('peek').setAttribute('aria-label', show ? 'Hide password' : 'Show password');
});
$('access-password').addEventListener('input', e => {
  const v = e.target.value;
  const score = Math.min(4, (v.length >= 8) + (v.length >= 12) + /[A-Z]/.test(v) + /[^A-Za-z0-9]/.test(v) + /\d/.test(v) - 1);
  $('strength-bar').style.width = v ? `${Math.max(8, score * 25)}%` : '0';
});

async function signIn(username, password, create) {
  const response = await fetch('/api/demo/sign-in', {method: 'POST', headers, body: JSON.stringify({username, password, create_account: create})});
  return response.status;
}
// Continue tries to sign in first and, if that name does not exist yet, creates it: one step for everyone.
$('access-form').addEventListener('submit', async event => {
  event.preventDefault();
  const name = $('access-name'), password = $('access-password'), error = $('access-error'), button = $('access-submit');
  error.textContent = '';
  if (!/^[A-Za-z0-9_]{3,32}$/.test(name.value.trim())) { error.textContent = 'Use 3 to 32 letters, numbers or underscores for your name.'; name.focus(); return; }
  if (password.value.length < 5) { error.textContent = 'Your password needs at least 5 characters.'; password.focus(); return; }
  button.setAttribute('aria-busy', 'true'); button.disabled = true;
  try {
    let status = await signIn(name.value.trim(), password.value, false);
    if (status === 401) status = await signIn(name.value.trim(), password.value, true);
    if (status === 200) { password.value = ''; location.href = '/shop'; return; }
    error.textContent = status === 429 ? 'Too many attempts. Please wait a minute and try again.'
      : status === 401 ? 'That name is already taken and the password doesn\'t match. Check your password, or pick a new name.'
      : 'Sign-in is unavailable right now. Please make sure the local server is running.';
  } catch (_) {
    error.textContent = 'Sign-in is unavailable right now. Please make sure the local server is running.';
  } finally {
    password.value = '';
    button.removeAttribute('aria-busy'); button.disabled = false;
  }
});

// Already signed in? Offer the store directly instead of the form.
(async () => {
  try {
    const response = await fetch('/api/demo/orders', {headers});
    if (!response.ok) return;
    const data = await response.json();
    $('access-form').hidden = true;
    panel.querySelector('.tabs').hidden = true;
    $('access-title').hidden = true; $('access-note').hidden = true;
    $('signed-in').hidden = false;
    $('welcome-name').textContent = `Welcome back, ${data.username || 'shopper'}`;
  } catch (_) { /* Not signed in, or server offline: keep the form. */ }
})();
$('switch-account').addEventListener('click', async () => {
  await fetch('/api/demo/sign-out', {method: 'POST', headers}).catch(() => {});
  $('signed-in').hidden = true; $('access-form').hidden = false;
  panel.querySelector('.tabs').hidden = false; $('access-title').hidden = false; $('access-note').hidden = false;
  setMode('signin'); $('access-name').focus();
});

// ---------------------------------------------------------------- catalog facts, counted from the catalog file
fetch('/data/Accenova_products_v3.json').then(r => r.ok ? r.json() : null).then(data => {
  if (!data || !Array.isArray(data.products)) return;
  const set = (key, value) => { const el = document.querySelector(`[data-fact="${key}"]`); if (el) countUp(el, value); };
  set('products', data.products.length);
  set('categories', new Set(data.products.map(p => p.category)).size);
  samplePick(data.products);
  aisles(data.products);
}).catch(() => {});

// The customer panel shows a real catalog product (name, price and drawn art from the catalog
// file), so the illustration never invents a price.
function samplePick(products) {
  const product = products.find(p => p.title === 'Soundcore Q20i' && p.stock_quantity > 0);
  const host = $('sample-pick');
  if (!product || !host) return;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  host.querySelector('b').textContent = product.title;
  const saving = product.mrp_inr - product.sale_price_inr;
  host.querySelector('span').textContent = `₹${product.sale_price_inr.toLocaleString('en-IN')}` +
    (saving >= product.mrp_inr * 0.05 ? `, saves ₹${saving.toLocaleString('en-IN')} on MRP` : ', first pick for this request');
  if (window.GHIVisuals) host.querySelector('.pick-art').innerHTML = GHIVisuals.productArt(product, escape);
  // The budget line uses the same catalog price against the ₹5,000 in the request.
  const spare = 5000 - product.sale_price_inr, budget = $('sample-budget');
  if (budget && spare >= 0) budget.textContent = `Budget check passed: ₹${spare.toLocaleString('en-IN')} to spare. It goes to your cart only if you say so.`;
}
function countUp(el, target) {
  if (reducedMotion.matches) { el.textContent = target; return; }
  const start = performance.now();
  const step = now => { const t = Math.min(1, (now - start) / 900); el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))); if (t < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// ---------------------------------------------------------------- Responsible AI puzzle
// The seven principle cards assemble like puzzle pieces the first time the section scrolls into view.
// Each piece comes from its own side of the board, so the motion reads as pieces fitting together.
(function raiPuzzle() {
  const board = document.querySelector('.rules.rai');
  if (!board || reducedMotion.matches || !('IntersectionObserver' in window)) return;
  const from = [[-60, -40, -6], [0, -70, 4], [0, -70, -4], [60, -40, 6], [-70, 50, 5], [0, 80, -3], [70, 50, -5]];
  const order = [0, 3, 1, 2, 4, 6, 5];   // corners first, then the middle pieces, like a real puzzle
  [...board.children].forEach((piece, i) => {
    const [dx, dy, r] = from[i] || [0, 40, 0];
    piece.style.setProperty('--dx', dx + 'px'); piece.style.setProperty('--dy', dy + 'px');
    piece.style.setProperty('--r', r + 'deg'); piece.style.setProperty('--delay', order.indexOf(i) * 0.09 + 's');
  });
  board.classList.add('puzzle');
  const watch = new IntersectionObserver(entries => {
    if (!entries.some(e => e.isIntersecting)) return;
    watch.disconnect();
    board.classList.add('assembled');
    // Once every piece has landed, drop the animation classes so hover and focus behave normally.
    setTimeout(() => board.classList.remove('puzzle', 'assembled'), 2400);
  }, {threshold: 0.25});
  watch.observe(board);
})();

// ---------------------------------------------------------------- typing demo of real example requests
const examples = ['a work-from-home setup under ₹50,000', 'running shoes under ₹5,000', 'Christmas gifts for my family under ₹10,000', 'Nike or Adidas, maximum discount',
                  'phone and earbuds under ₹20,000', 'something cheaper than that'];
(function typeLoop() {
  const out = $('typed');
  if (reducedMotion.matches) { out.textContent = examples[0]; return; }
  let item = 0, chars = 0, deleting = false;
  const tick = () => {
    const text = examples[item];
    chars += deleting ? -1 : 1;
    out.textContent = text.slice(0, chars);
    let wait = deleting ? 28 : 55;
    if (!deleting && chars === text.length) { deleting = true; wait = 1800; }
    else if (deleting && chars === 0) { deleting = false; item = (item + 1) % examples.length; wait = 350; }
    setTimeout(tick, wait);
  };
  tick();
})();

// ---------------------------------------------------------------- scroll reveal and card light
const observer = new IntersectionObserver(entries => entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); observer.unobserve(e.target); } }), {threshold: .12});
document.querySelectorAll('.reveal').forEach((el, i) => { el.style.transitionDelay = `${(i % 4) * 70}ms`; observer.observe(el); });
document.querySelectorAll('.tilt').forEach(card => {
  card.addEventListener('pointermove', e => {
    const box = card.getBoundingClientRect(), x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
    card.style.setProperty('--mx', `${x * 100}%`); card.style.setProperty('--my', `${y * 100}%`);
    if (!reducedMotion.matches) card.style.transform = `perspective(900px) rotateX(${(0.5 - y) * 6}deg) rotateY(${(x - 0.5) * 8}deg)`;
  });
  card.addEventListener('pointerleave', () => { card.style.transform = ''; });
});

// ---------------------------------------------------------------- category aisles (from the catalog file)
function aisles(products) {
  const host = $('aisles');
  if (!host) return;
  const counts = new Map();
  for (const p of products) counts.set(p.category, (counts.get(p.category) || 0) + 1);
  host.replaceChildren(...[...counts.keys()].map(name => {
    const link = document.createElement('a');
    link.href = '/shop';
    link.textContent = name;
    return link;
  }));
}

// ---------------------------------------------------------------- three-panel demos
// Each panel always shows its final state. While the pointer is over a panel, it replays:
// quick steps, a 2 second hold on the final state, then again, until the pointer leaves.
// Hidden steps keep their space (opacity only), so nothing below them moves.
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
document.querySelectorAll('[data-demo]').forEach(panel => {
  let run = 0;
  const steps = [...panel.querySelectorAll('[data-step]')];
  const typed = panel.querySelector('[data-type]');
  const typing = panel.querySelector('.typing');
  const finalState = () => {
    panel.classList.remove('playing');
    steps.forEach(step => step.classList.remove('shown'));
    if (typed) typed.textContent = typed.dataset.type;
    if (typing) typing.classList.remove('shown');
  };
  async function play(id) {
    while (id === run) {
      panel.classList.add('playing');
      steps.forEach(step => step.classList.remove('shown'));
      if (typed) {
        typed.textContent = '';
        typed.classList.add('shown');
        for (const char of typed.dataset.type) {
          if (id !== run) return;
          typed.textContent += char;
          await sleep(26);
        }
        await sleep(180);
      }
      if (typing) { typing.classList.add('shown'); await sleep(650); typing.classList.remove('shown'); }
      for (const step of steps) {
        if (id !== run) return;
        step.classList.add('shown');
        await sleep(panel.dataset.demo === 'customer' ? 380 : 480);
      }
      await sleep(2000);
    }
  }
  if (reducedMotion.matches) return;
  panel.addEventListener('pointerenter', () => { run += 1; play(run); });
  panel.addEventListener('pointerleave', () => { run += 1; finalState(); });
});
