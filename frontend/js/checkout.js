'use strict';
// Secure checkout panel: request a server-priced checkout, show exactly what will be charged,
// and pay only after the customer clicks Approve. The browser never computes the amount that
// is charged; it only displays what the server froze and signed. Shared helpers ($, money,
// escapeHTML, byId, demoHeaders, canonicalQueue, loadDemoCart) come from app.js.

const SecureCheckout = (() => {
  const hosts = new Set();
  let state = {stage: 'idle'};   // idle | loading | review | approving | paid | rejected | error

  const reasons = {
    EXCEEDS_BUDGET: 'This cart is above your confirmed budget, including earlier purchases.',
    CART_EMPTY: 'Your cart is empty.',
    CART_INVALID: 'An item is no longer available in that quantity.',
    CART_CHANGED: 'Your cart changed after this review. Start a new checkout to approve the new cart.',
    CART_HASH_MISMATCH: 'Your cart or a price changed after approval, so the payment was blocked.',
    CHECKOUT_EXPIRED: 'This approval window expired. Start a new checkout.',
    TOKEN_EXPIRED: 'The payment authorization expired. Start a new checkout.',
    REJECTED_FINAL: 'You rejected this checkout. A new checkout needs a new approval.',
    NOT_SIGNED_IN: 'Please sign in as a reviewer first.',
    INSUFFICIENT_BALANCE: 'The simulated wallet balance is too low.',
  };
  const explain = code => reasons[code] || `Blocked by a security check (${code}).`;
  const paise = value => money(value / 100);

  async function call(path, body) {
    const response = await fetch(path, {method: 'POST', headers: demoHeaders, body: body ? JSON.stringify(body) : undefined});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(data.detail || `HTTP ${response.status}`), {code: data.detail});
    return data;
  }

  // Where this checkout started ('agent' workspace or 'manual' store cart). Only a label on the order.
  let channel = 'agent';

  function set(next) { state = next; draw(); }

  async function start() {
    set({stage: 'loading'});
    try {
      await canonicalQueue;                       // make sure the server holds the latest cart edits
      set({stage: 'review', checkout: await call('/api/checkout/request', {channel}), startedAt: performance.now()});
    } catch (error) { set({stage: 'error', code: error.code || error.message}); }
  }

  async function approve() {
    const checkout = state.checkout;
    set({...state, stage: 'approving', steps: ['Approval recorded on the server']});
    try {
      const grant = await call(`/api/checkout/${checkout.checkout_id}/approve`,
        {cart_hash: checkout.cart_hash, amount_paise: checkout.amount_paise});
      set({...state, steps: [...state.steps, `Mandate signed (${grant.mandate.mandate_id})`, 'Single-use payment token issued, valid 5 minutes']});
      const receipt = await call('/api/checkout/pay', {
        payment_token: grant.payment_token, mandate: grant.mandate, signature: grant.signature,
        merchant_id: grant.mandate.merchant_id, amount_paise: grant.mandate.amount_paise});
      set({stage: 'paid', checkout, receipt, steps: [...state.steps, 'Token consumed, wallet debited, receipt written']});
      document.dispatchEvent(new CustomEvent('accenova:paid', {detail: {...receipt, channel}}));
      await loadDemoCart();                       // server cleared the cart and updated the wallet
    } catch (error) { set({stage: 'error', code: error.code || error.message}); }
  }

  async function reject() {
    try {
      await call(`/api/checkout/${state.checkout.checkout_id}/reject`);
      set({stage: 'rejected', checkout: state.checkout});
    } catch (error) { set({stage: 'error', code: error.code || error.message}); }
  }

  function lines(cart) {
    return cart.items.map(item => {
      const product = byId(item.product_id);
      return `<li><span>${escapeHTML(product ? product.title : item.product_id)} × ${item.quantity}</span><strong>${paise(item.line_paise)}</strong></li>`;
    }).join('');
  }

  function view() {
    const c = state.checkout;
    switch (state.stage) {
      case 'idle':
        return `<p class="fine">The server prices your cart from the catalog. You approve the exact amount; the agent cannot.</p>
                <button type="button" class="button primary" data-sc="start">Review secure checkout</button>`;
      case 'loading':
        return '<p role="status">Pricing your cart on the server…</p>';
      case 'review': {
        // Savings are worked out from catalog MRPs and the server's own coupon line, shown in green.
        const mrp = c.cart.items.reduce((sum, item) => { const p = byId(item.product_id); return sum + (p ? Math.max(p.mrp_inr * 100, item.unit_paise) : item.unit_paise) * item.quantity; }, 0);
        const productSavings = mrp - c.cart.subtotal_paise, saved = productSavings + c.cart.discount_paise;
        return `<div class="sc-head"><span class="eyebrow">Your approval is needed</span>${channel === 'manual' ? '<span class="sc-tag">Manual order</span>' : ''}</div>
          <ul class="sc-lines">${lines(c.cart)}</ul>
          <ul class="sc-lines sc-totals">
            ${productSavings > 0 ? `<li><span>Total MRP</span><strong>${paise(mrp)}</strong></li><li class="save"><span>Product discounts</span><strong>−${paise(productSavings)}</strong></li>` : ''}
            <li><span>Subtotal</span><strong>${paise(c.cart.subtotal_paise)}</strong></li>
            <li class="save"><span>ACCENOVA coupon</span><strong>−${paise(c.cart.discount_paise)}</strong></li>
            <li><span>Tax and shipping</span><strong>${paise(c.cart.tax_paise + c.cart.shipping_paise)}</strong></li>
            <li class="sc-total"><span>You approve</span><strong>${paise(c.amount_paise)}</strong></li>
          </ul>
          ${saved > 0 ? `<p class="sc-saved">You save ${paise(saved)} on this order</p>` : ''}
          <p class="fine">Merchant ${escapeHTML(c.merchant_id)} · Within your ${paise(c.budget_paise)} budget per order · Cart fingerprint ${escapeHTML(c.cart_hash.slice(0, 12))} · Simulated INR</p>
          <div class="sc-actions">
            <button type="button" class="button primary" data-sc="approve">Approve and pay ${paise(c.amount_paise)}</button>
            <button type="button" class="button secondary" data-sc="reject">Reject</button>
          </div>`;
      }
      case 'approving':
        return `<ol class="sc-steps">${state.steps.map(s => `<li>${escapeHTML(s)}</li>`).join('')}</ol><p role="status">Settling…</p>`;
      case 'paid':
        return `<span class="eyebrow">Paid (simulated)</span>
          <ol class="sc-steps">${state.steps.map(s => `<li>${escapeHTML(s)}</li>`).join('')}</ol>
          <p><strong>${paise(state.receipt.amount_paise)}</strong> paid. Receipt ${escapeHTML(state.receipt.payment_id)}.
             Wallet balance ${paise(state.receipt.balance_paise)}.</p>
          <p class="fine">Saved in Orders as ${channel === 'manual' ? 'a manual order' : 'an Accenova agent order'}, with its invoice.</p>
          <div class="sc-actions">
            <a class="button primary" href="/api/demo/orders/${encodeURIComponent(state.receipt.payment_id)}/invoice.pdf" target="_blank" rel="noopener">View invoice (PDF)</a>
            <button type="button" class="button secondary" data-sc="reset">Done</button>
          </div>`;
      case 'rejected':
        return `<p><strong>Checkout rejected.</strong> Nothing was charged. This approval can never be reused.</p>
                <button type="button" class="button secondary" data-sc="reset">Back</button>`;
      default:
        return `<p class="warning" role="alert">${escapeHTML(explain(state.code))}</p>
                <button type="button" class="button secondary" data-sc="reset">Try again</button>`;
    }
  }

  function paint(host) {
    host.className = 'secure-checkout';
    host.innerHTML = view();
  }

  // Hosts can be created before they are attached (the workspace re-renders often),
  // so render() paints immediately and draw() only drops hosts that have since been removed.
  function draw() {
    for (const host of [...hosts]) {
      if (host.isConnected) paint(host); else hosts.delete(host);
    }
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-sc]');
    if (!button) return;
    const action = button.dataset.sc;
    if (action === 'start') start();
    if (action === 'approve' && state.stage === 'review') approve();
    if (action === 'reject' && state.stage === 'review') reject();
    if (action === 'reset') { set({stage: 'idle'}); document.dispatchEvent(new CustomEvent('accenova:checkout-closed')); }
  });

  return {
    // autoStart: "Review and check out" asks the server for the priced checkout straight away,
    // start() waits a tick: the workspace attaches the host to the page right after render().
    // so the address and the approval card appear together. Approval still needs its own click.
    render(host, options = {}) { if (state.stage === 'idle') channel = options.channel === 'manual' ? 'manual' : 'agent'; hosts.add(host); paint(host); if (options.autoStart && state.stage === 'idle') setTimeout(() => { if (state.stage === 'idle') start(); }); },
    reset() { if (state.stage !== 'approving') set({stage: 'idle'}); },
  };
})();

// Report one measured request-to-review-ready duration. Failures to report are ignored on purpose:
// a missing measurement is shown as missing, never estimated.
function reportAgentLatency(elapsedMs, status, backendMs) {
  fetch('/api/metrics/agent-latency', {method: 'POST', headers: demoHeaders, body: JSON.stringify({
    elapsed_ms: Math.round(elapsedMs), status: String(status || ''), backend_ms: Number.isInteger(backendMs) ? backendMs : null})})
    .catch(() => {});
}

// The workspace re-renders its review panel when the cart empties after payment,
// so also leave the receipt in the conversation where the customer can still see it.
document.addEventListener('accenova:paid', event => {
  const messages = document.getElementById('ws-messages');
  if (!messages || event.detail.channel === 'manual') return;   // manual orders stay in the cart drawer
  const note = document.createElement('div');
  note.className = 'assistant-message paid-note';
  const text = document.createElement('p');
  text.textContent = `Payment of ${money(event.detail.amount_paise / 100)} approved by you and settled (simulated INR). Receipt ${event.detail.payment_id}.`;
  // The invoice opens in a new tab, where the browser's own viewer offers Download and Print.
  const invoice = document.createElement('a');
  invoice.className = 'button primary small';
  invoice.href = `/api/demo/orders/${encodeURIComponent(event.detail.payment_id)}/invoice.pdf`;
  invoice.target = '_blank';
  invoice.rel = 'noopener';
  invoice.textContent = 'View invoice (PDF)';
  note.append(text, invoice);
  messages.append(note);
});
