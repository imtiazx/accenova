'use strict';
// Home page behaviour: theme choice, the single sign-in step, the typing demo, scroll reveal
// and card light. Sign-in uses the same server endpoint as the store; no new account logic.
const $ = id => document.getElementById(id);
const headers = {'X-Accenove-Demo': '1', 'Content-Type': 'application/json'};
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

// ---------------------------------------------------------------- theme: System (default), Light, Dark
const systemDark = matchMedia('(prefers-color-scheme: dark)');
function applyTheme(choice) {
  localStorage.setItem('ghi-theme', choice);
  const dark = choice === 'dark' || (choice === 'system' && systemDark.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.querySelectorAll('.theme-switch [data-theme-choice]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.themeChoice === choice)));
}
document.querySelectorAll('.theme-switch [data-theme-choice]').forEach(b => b.addEventListener('click', () => applyTheme(b.dataset.themeChoice)));
systemDark.addEventListener('change', () => { if ((localStorage.getItem('ghi-theme') || 'system') === 'system') applyTheme('system'); });
applyTheme(localStorage.getItem('ghi-theme') || 'system');

// ---------------------------------------------------------------- one step for returning and new customers
const panel = $('access');
const copy = {
  signin: {title: 'Welcome back', note: 'Returning or new, it\'s the <strong>same single step</strong>: enter your name and password and press Continue.',
           autocomplete: 'current-password'},
  new: {title: 'New here? Same step.', note: 'There\'s <strong>no separate sign-up</strong>. Choose a name and a password and press Continue: if the name is new, your demo account is created and you\'re signed in at once.',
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
  const score = Math.min(4, (v.length >= 12) + (v.length >= 16) + /[A-Z]/.test(v) + /[^A-Za-z0-9]/.test(v) + /\d/.test(v) - 1);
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
  if (password.value.length < 12) { error.textContent = 'Your password needs at least 12 characters.'; password.focus(); return; }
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
fetch('/data/Accenove_products_v3.json').then(r => r.ok ? r.json() : null).then(data => {
  if (!data || !Array.isArray(data.products)) return;
  const set = (key, value) => { const el = document.querySelector(`[data-fact="${key}"]`); if (el) countUp(el, value); };
  set('products', data.products.length);
  set('categories', new Set(data.products.map(p => p.category)).size);
  sideGallery(data.products);
}).catch(() => {});

// Wide screens only (CSS shows it from 2000px): drawn product cards float in the side margins,
// so a large monitor does not look empty. Decorative, hidden from assistive technology.
function sideGallery(products) {
  if (!window.GHIVisuals) return;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const byCategory = new Map();
  products.filter(p => p.stock_quantity > 0).sort((a, b) => b.premium_score - a.premium_score).forEach(p => { if (!byCategory.has(p.category)) byCategory.set(p.category, p); });
  const picks = [...byCategory.values()].slice(0, 8);
  const tile = (p, i) => `<figure style="--i:${i}">${GHIVisuals.productArt(p, escape)}<figcaption>${escape(p.title)}</figcaption></figure>`;
  document.querySelectorAll('.side-gallery').forEach((host, side) => { host.innerHTML = picks.filter((_, i) => i % 2 === side).map(tile).join(''); });
}
function countUp(el, target) {
  if (reducedMotion.matches) { el.textContent = target; return; }
  const start = performance.now();
  const step = now => { const t = Math.min(1, (now - start) / 900); el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))); if (t < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// ---------------------------------------------------------------- typing demo of real example requests
const examples = ['Christmas gifts for my family under ₹10,000', 'running shoes under ₹5,000', 'a work-from-home setup under ₹50,000', 'Nike or Adidas, maximum discount',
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
