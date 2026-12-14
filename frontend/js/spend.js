'use strict';
// Personal spend analyser for the Orders page. It draws only from the signed-in customer's settled orders
// (/api/demo/orders) and the catalog's categories: no estimates and nothing invented. Three charts:
// spend per day, running total, and spend by category (amount or item count), each with hover details.
// Category amounts share each order's coupon discount in proportion to its lines, so they add up to what was paid.
(function () {
  const SHORT = {C01: 'Phones', C02: 'Computers', C03: 'Audio', C04: 'Appliances', C05: 'Fashion',
    C06: 'Beauty', C07: 'Kitchen', C08: 'Sports', C09: 'Toys', C10: 'Christmas'};
  const DAY = 86_400_000;
  const inr = paise => new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR', maximumFractionDigits: 0}).format(Math.round(paise / 100));
  const shortInr = paise => '₹' + new Intl.NumberFormat('en-IN', {notation: 'compact', maximumFractionDigits: paise < 100_000 ? 0 : 1}).format(paise / 100);
  const dayLabel = t => new Date(t).toLocaleDateString('en-IN', {day: 'numeric', month: 'short'});
  const longDay = t => new Date(t).toLocaleDateString('en-IN', {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'});
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const startOfDay = seconds => { const d = new Date(seconds * 1000); d.setHours(0, 0, 0, 0); return d.getTime(); };

  // Round the axis top up to 1, 2, 2.5 or 5 times a power of ten, so grid lines land on readable values.
  function niceMax(value) {
    if (value <= 0) return 1;
    const power = 10 ** Math.floor(Math.log10(value));
    return [1, 2, 2.5, 5, 10].map(m => m * power).find(m => m >= value);
  }
  // A bar whose top corners are rounded (4px) and whose base sits square on the axis.
  function bar(x, y, w, h) {
    if (h <= 0) return '';
    const r = Math.min(4, w / 2, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  function summarise(orders, catalog) {
    const days = new Map(), categories = new Map();
    for (const order of orders) {
      const lines = order.items.map(line => ({...line, paise: line.line_paise ?? (line.unit_paise || 0) * line.quantity}));
      const subtotal = lines.reduce((sum, line) => sum + line.paise, 0) || 1;
      const key = startOfDay(order.paid_at);
      const day = days.get(key) || {t: key, paise: 0, orders: 0, items: 0};
      day.paise += order.amount_paise; day.orders += 1;
      const seen = new Set();
      for (const line of lines) {
        const product = catalog.get(line.product_id) || {};
        const id = product.category_id || 'C00';
        const c = categories.get(id) || {id, name: product.category || 'Other', paise: 0, items: 0, orders: 0, products: new Map()};
        c.paise += line.paise / subtotal * order.amount_paise;
        c.items += line.quantity; day.items += line.quantity;
        if (!seen.has(id)) { c.orders += 1; seen.add(id); }
        c.products.set(product.title || line.product_id, (c.products.get(product.title || line.product_id) || 0) + line.quantity);
        categories.set(id, c);
      }
      days.set(key, day);
    }
    // Every calendar day from the first order to the last, so quiet days show as gaps in time.
    const series = [];
    if (days.size) {
      const keys = [...days.keys()].sort((a, b) => a - b);
      let running = 0;
      for (let t = keys[0]; t <= keys[keys.length - 1]; t = new Date(new Date(t).setDate(new Date(t).getDate() + 1)).getTime()) {
        const day = days.get(t) || {t, paise: 0, orders: 0, items: 0};
        running += day.paise;
        series.push({...day, running});
      }
    }
    // All ten store categories, in catalog order, even those with nothing bought yet.
    const names = new Map();
    for (const p of catalog.values()) if (p.category_id && !names.has(p.category_id)) names.set(p.category_id, p.category);
    const cats = [...names.keys()].sort().map(id => categories.get(id) || {id, name: names.get(id), paise: 0, items: 0, orders: 0, products: new Map()});
    if (categories.has('C00')) cats.push(categories.get('C00'));
    return {series, cats};
  }

  // Axis, grid and labels shared by the two time charts. Returns the pixel helpers for the marks.
  function frame(width, height, max, count) {
    const pad = {l: 52, r: 12, t: 14, b: 28};
    const plotW = Math.max(40, width - pad.l - pad.r), plotH = height - pad.t - pad.b;
    const top = niceMax(max), step = plotW / Math.max(count, 1);
    const y = v => pad.t + plotH - v / top * plotH;
    let grid = '';
    for (let i = 0; i <= 4; i += 1) {
      const v = top * i / 4, py = y(v);
      grid += `<line class="sp-grid${i ? '' : ' base'}" x1="${pad.l}" x2="${pad.l + plotW}" y1="${py}" y2="${py}"/>
        <text class="sp-tick" x="${pad.l - 8}" y="${py + 4}" text-anchor="end">${shortInr(v)}</text>`;
    }
    return {pad, plotW, plotH, step, y, grid};
  }
  function dateTicks(series, f) {
    const every = Math.max(1, Math.ceil(series.length / Math.max(2, Math.floor(f.plotW / 70))));
    return series.map((d, i) => i % every ? '' : `<text class="sp-tick" x="${f.pad.l + f.step * (i + .5)}" y="${f.pad.t + f.plotH + 18}" text-anchor="middle">${dayLabel(d.t)}</text>`).join('');
  }
  // Invisible full-height columns make hovering easy: the target is the whole day, not just the thin mark.
  const hitColumns = (series, f) => series.map((d, i) =>
    `<rect class="sp-hit" data-i="${i}" x="${f.pad.l + f.step * i}" y="${f.pad.t}" width="${f.step}" height="${f.plotH}" tabindex="0" aria-label="${longDay(d.t)}: ${inr(d.paise)}"/>`).join('');

  function dailyChart(series, width) {
    const height = 230, f = frame(width, height, Math.max(...series.map(d => d.paise)), series.length);
    const w = Math.max(2, Math.min(34, f.step - 2));
    const marks = series.map((d, i) => `<path class="sp-bar" data-i="${i}" d="${bar(f.pad.l + f.step * (i + .5) - w / 2, f.y(d.paise), w, f.y(0) - f.y(d.paise))}"/>`).join('');
    return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Spend per day">${f.grid}${marks}${dateTicks(series, f)}<line class="sp-cross" x1="0" x2="0" y1="${f.pad.t}" y2="${f.pad.t + f.plotH}"/>${hitColumns(series, f)}</svg>`;
  }

  function runningChart(series, width) {
    const height = 230, f = frame(width, height, series[series.length - 1].running, series.length);
    const pts = series.map((d, i) => [f.pad.l + f.step * (i + .5), f.y(d.running)]);
    // A staircase: the total only rises on days with an order.
    const line = pts.map(([x, y], i) => i ? `H${x}V${y}` : `M${f.pad.l},${f.y(0)}H${x}V${y}`).join('') + `H${f.pad.l + f.plotW}`;
    const area = `${line}V${f.y(0)}H${f.pad.l}Z`;
    const dots = pts.map(([x, y], i) => series[i].orders ? `<circle class="sp-dot" data-i="${i}" cx="${x}" cy="${y}" r="4"/>` : '').join('');
    return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Running total of spend">
      <defs><linearGradient id="sp-fade" x1="0" x2="0" y1="0" y2="1"><stop offset="0" class="sp-fade-top"/><stop offset="1" class="sp-fade-end"/></linearGradient></defs>
      ${f.grid}<path class="sp-area" d="${area}"/><path class="sp-line" d="${line}"/>${dots}${dateTicks(series, f)}
      <line class="sp-cross" x1="0" x2="0" y1="${f.pad.t}" y2="${f.pad.t + f.plotH}"/>${hitColumns(series, f)}</svg>`;
  }

  function categoryChart(cats, width, measure) {
    // On narrow screens the photos and value labels give way, and names turn diagonally so they never overlap.
    const narrow = (width - 64) / cats.length < 52;
    const height = 280, pad = {l: 52, r: 12, t: 26, b: narrow ? 64 : 62};
    const plotW = width - pad.l - pad.r, plotH = height - pad.t - pad.b, step = plotW / cats.length;
    const value = c => measure === 'items' ? c.items : c.paise;
    const top = niceMax(Math.max(...cats.map(value)));
    const y = v => pad.t + plotH - v / top * plotH;
    const label = v => measure === 'items' ? String(Math.round(v)) : shortInr(v);
    let grid = '';
    for (let i = 0; i <= 4; i += 1) {
      const v = top * i / 4;
      grid += `<line class="sp-grid${i ? '' : ' base'}" x1="${pad.l}" x2="${pad.l + plotW}" y1="${y(v)}" y2="${y(v)}"/>
        <text class="sp-tick" x="${pad.l - 8}" y="${y(v) + 4}" text-anchor="end">${measure === 'items' && v % 1 ? '' : label(v)}</text>`;
    }
    const w = Math.max(8, Math.min(46, step - 14));
    const body = cats.map((c, i) => {
      const cx = pad.l + step * (i + .5), v = value(c);
      const img = !narrow && /^C\d\d$/.test(c.id) && c.id !== 'C00'
        ? `<image href="/images/categories/${c.id}.jpg" x="${cx - 13}" y="${pad.t + plotH + 8}" width="26" height="26" preserveAspectRatio="xMidYMid slice" clip-path="url(#sp-round)"/>` : '';
      return `<g class="sp-cat${v ? '' : ' empty'}" data-i="${i}">
        <path class="sp-bar" d="${bar(cx - w / 2, y(v), w, y(0) - y(v))}"/>
        ${v && !narrow ? `<text class="sp-value" x="${cx}" y="${y(v) - 7}" text-anchor="middle">${label(v)}</text>` : ''}
        <g transform="translate(0,0)">${img}</g>
        ${narrow ? `<text class="sp-tick sp-cat-name" transform="translate(${cx + 4},${pad.t + plotH + 14}) rotate(-40)" text-anchor="end">${SHORT[c.id] || 'Other'}</text>`
          : `<text class="sp-tick sp-cat-name" x="${cx}" y="${pad.t + plotH + 50}" text-anchor="middle">${SHORT[c.id] || 'Other'}</text>`}
        <rect class="sp-hit" x="${pad.l + step * i}" y="${pad.t - 20}" width="${step}" height="${plotH + 82}" tabindex="0" aria-label="${esc(c.name)}: ${plural(c.items, 'item')}, ${inr(c.paise)}"/></g>`;
    }).join('');
    return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Spend by category">
      <defs><clipPath id="sp-round" clipPathUnits="objectBoundingBox"><circle cx=".5" cy=".5" r=".5"/></clipPath></defs>${grid}${body}</svg>`;
  }

  function render(root, orders, catalog, {test = false} = {}) {
    if (!root) return;
    if (!orders.length) { root.innerHTML = ''; return; }
    const {series, cats} = summarise(orders, catalog);
    const total = orders.reduce((s, o) => s + o.amount_paise, 0);
    const items = orders.reduce((s, o) => s + o.items.reduce((n, l) => n + l.quantity, 0), 0);
    const topCat = [...cats].sort((a, b) => b.paise - a.paise)[0];
    const busiest = [...series].sort((a, b) => b.paise - a.paise)[0];
    let measure = root.dataset.measure || 'paise';

    root.className = `spend-panel reveal in${test ? ' test' : ''}`;
    root.innerHTML = `<div class="spend-head"><div><h2>Spend analyser</h2>
        <p class="fine">${test ? 'Accenova Lab test orders' : 'Your real orders'}, from ${dayLabel(series[0].t)} to ${dayLabel(series[series.length - 1].t)}. Hover any bar or point for details.</p></div></div>
      <dl class="spend-stats">
        <div><dt>Spent</dt><dd>${inr(total)}</dd></div>
        <div><dt>Orders</dt><dd>${orders.length}</dd></div>
        <div><dt>Items</dt><dd>${items}</dd></div>
        <div><dt>Average order</dt><dd>${inr(total / orders.length)}</dd></div>
        <div><dt>Top category</dt><dd>${topCat && topCat.paise ? (SHORT[topCat.id] || topCat.name) : '–'}</dd></div>
        <div><dt>Biggest day</dt><dd>${busiest ? dayLabel(busiest.t) : '–'}</dd></div></dl>
      <div class="spend-grid">
        <section class="spend-chart" data-chart="daily"><h3>Spend per day</h3><div class="sp-plot"></div></section>
        <section class="spend-chart" data-chart="running"><h3>Running total</h3><div class="sp-plot"></div></section>
      </div>
      <section class="spend-chart wide" data-chart="cats"><div class="spend-chart-head"><h3>By category</h3>
        <div class="sp-toggle" role="group" aria-label="Measure"><button type="button" data-m="paise">Amount</button><button type="button" data-m="items">Items</button></div></div>
        <div class="sp-plot"></div>
        <p class="fine">Amounts are what you paid: each order's coupon discount is shared across its items in proportion to their price.</p></section>
      <details class="spend-table"><summary>View as table</summary>${table(series, cats)}</details>
      <div class="sp-tip" role="status" hidden></div>`;

    const tip = root.querySelector('.sp-tip');
    const showTip = (html, event) => {
      tip.innerHTML = html; tip.hidden = false;
      const box = root.getBoundingClientRect(), r = (event.target.getBoundingClientRect ? event.target : root).getBoundingClientRect();
      const x = (event.clientX || r.left + r.width / 2) - box.left, yPos = (event.clientY || r.top) - box.top;
      const left = Math.min(Math.max(8, x + 14), box.width - tip.offsetWidth - 8);
      tip.style.left = `${x + 14 + tip.offsetWidth > box.width ? Math.max(8, x - tip.offsetWidth - 14) : left}px`;
      tip.style.top = `${Math.max(8, yPos - tip.offsetHeight - 12)}px`;
    };
    const hideTip = () => { tip.hidden = true; root.querySelectorAll('.on').forEach(el => el.classList.remove('on')); root.querySelectorAll('.sp-cross').forEach(l => l.style.opacity = 0); };

    const dayTip = d => `<b>${longDay(d.t)}</b>${d.orders
      ? `<span>${plural(d.orders, 'order')} · ${plural(d.items, 'item')}</span><span>Spent that day <b>${inr(d.paise)}</b></span>`
      : '<span>No orders this day</span>'}<span>Running total <b>${inr(d.running)}</b></span>`;
    const catTip = c => {
      const top = [...c.products.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3);
      return `<b>${esc(c.name)}</b>${c.items ? `<span>${plural(c.items, 'item')} in ${plural(c.orders, 'order')}</span><span>Paid <b>${inr(c.paise)}</b> · ${Math.round(c.paise / total * 100)}% of spend</span>
        ${top.map(([title, q]) => `<span class="sp-prod">${esc(title)} × ${q}</span>`).join('')}` : '<span>Nothing bought here yet</span>'}`;
    };

    function draw() {
      const daily = root.querySelector('[data-chart="daily"] .sp-plot'), running = root.querySelector('[data-chart="running"] .sp-plot');
      const cat = root.querySelector('[data-chart="cats"] .sp-plot');
      daily.innerHTML = dailyChart(series, Math.round(daily.clientWidth));
      running.innerHTML = runningChart(series, Math.round(running.clientWidth));
      cat.innerHTML = categoryChart(cats, Math.round(cat.clientWidth), measure);
      root.querySelectorAll('.sp-toggle button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.m === measure)));
      // Hovering a day in either time chart lights up that day in both.
      root.querySelectorAll('[data-chart="daily"] .sp-hit, [data-chart="running"] .sp-hit').forEach(hit => {
        const on = event => {
          hideTip();
          const i = hit.dataset.i;
          root.querySelectorAll(`[data-chart="daily"] .sp-bar[data-i="${i}"], [data-chart="running"] .sp-dot[data-i="${i}"]`).forEach(m => m.classList.add('on'));
          root.querySelectorAll('[data-chart="daily"], [data-chart="running"]').forEach(chart => {
            const col = chart.querySelector(`.sp-hit[data-i="${i}"]`), cross = chart.querySelector('.sp-cross');
            const x = +col.getAttribute('x') + +col.getAttribute('width') / 2;
            cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.style.opacity = 1;
          });
          showTip(dayTip(series[i]), event);
        };
        hit.addEventListener('pointermove', on); hit.addEventListener('focus', on);
        hit.addEventListener('pointerleave', hideTip); hit.addEventListener('blur', hideTip);
      });
      root.querySelectorAll('.sp-cat').forEach(group => {
        const on = event => { hideTip(); group.classList.add('on'); root.querySelector('[data-chart="cats"]').classList.add('focus'); showTip(catTip(cats[group.dataset.i]), event); };
        const off = () => { hideTip(); root.querySelector('[data-chart="cats"]').classList.remove('focus'); };
        const hit = group.querySelector('.sp-hit');
        hit.addEventListener('pointermove', on); hit.addEventListener('focus', on);
        hit.addEventListener('pointerleave', off); hit.addEventListener('blur', off);
      });
    }
    root.querySelectorAll('.sp-toggle button').forEach(b => b.addEventListener('click', () => {
      measure = root.dataset.measure = b.dataset.m; draw();
    }));
    draw();
    // Redraw at the new width when the window or panel is resized; the charts are drawn to exact pixels.
    root._spendObserver?.disconnect();
    let pending = 0;
    root._spendObserver = new ResizeObserver(() => { cancelAnimationFrame(pending); pending = requestAnimationFrame(draw); });
    root._spendObserver.observe(root.querySelector('.spend-grid'));
  }

  function table(series, cats) {
    const active = series.filter(d => d.orders);
    return `<div class="spend-tables"><table><caption>By day</caption><thead><tr><th>Day</th><th>Orders</th><th>Items</th><th>Spent</th><th>Running total</th></tr></thead>
      <tbody>${active.map(d => `<tr><td>${longDay(d.t)}</td><td>${d.orders}</td><td>${d.items}</td><td>${inr(d.paise)}</td><td>${inr(d.running)}</td></tr>`).join('')}</tbody></table>
      <table><caption>By category</caption><thead><tr><th>Category</th><th>Items</th><th>Orders</th><th>Paid</th></tr></thead>
      <tbody>${cats.map(c => `<tr><td>${esc(c.name)}</td><td>${c.items}</td><td>${c.orders}</td><td>${inr(c.paise)}</td></tr>`).join('')}</tbody></table></div>`;
  }

  window.SpendAnalyser = {render, summarise};
})();
