// Offline browser fixture: serves only the storefront and a synthetic bundle response.
const http = require('http');
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const allowed = new Set(['/frontend/js/app.js', '/frontend/js/workspace.js', '/frontend/css/styles.css', '/frontend/css/workspace.css', '/data/Accenova_products_v3.json']);
const probe = `<script>
window.addEventListener('error', event => fetch('/result?value=ERROR&detail=' + encodeURIComponent(event.message)));
window.addEventListener('unhandledrejection', event => fetch('/result?value=ERROR&detail=' + encodeURIComponent(String(event.reason))));
window.addEventListener('load', () => setTimeout(() => {
  try {
    document.querySelector('.agent-open').click();
    document.querySelector('#ws-input').value = 'Find earbuds and a smartwatch under 5000';
    document.querySelector('#ws-form').requestSubmit();
    const check = (attempt = 0) => {
      if (!document.querySelector('#ws-add-selected') && attempt < 40) return setTimeout(() => check(attempt + 1), 250);
      if (!document.querySelector('#ws-add-selected')) return fetch('/result?value=ERROR&detail=' + encodeURIComponent(document.querySelector('#ws-messages').textContent));
      const selected = document.querySelectorAll('#ws-recommendations input[data-rec-check]:checked').length;
      const notice = document.querySelector('#ws-recommendations').textContent.includes('complete bundle');
      const before = Number(document.querySelector('#cart-count').textContent);
      document.querySelector('#ws-add-selected').click();
      const count = Number(document.querySelector('#cart-count').textContent);
      document.body.setAttribute('data-smoke-result', selected === 2 && notice && before === 0 && count === 2 ? 'PASS' : 'FAIL');
      document.body.setAttribute('data-smoke-detail', 'selected=' + selected + ',before=' + before + ',after=' + count);
      fetch('/result?value=' + encodeURIComponent(document.body.getAttribute('data-smoke-result')) + '&detail=' + encodeURIComponent(document.body.getAttribute('data-smoke-detail')));
    };
    check();
  } catch (error) { document.body.setAttribute('data-smoke-result', 'ERROR'); document.body.setAttribute('data-smoke-detail', error.message); fetch('/result?value=ERROR&detail=' + encodeURIComponent(error.message)); }
}, 1000));
</script>`;
http.createServer((req, res) => {
  if (req.url.startsWith('/result?')) { process.stdout.write(req.url + '\n'); res.writeHead(200); return res.end('ok'); }
  if (req.url === '/api/agent/recommend' && req.method === 'POST') {
    const products = JSON.parse(fs.readFileSync(path.join(root, 'data/Accenova_products_v3.json'), 'utf8')).products;
    const first = products.find(p => p.stock_quantity > 0 && p.sale_price_inr < 1000 && /earbuds/i.test(p.title + ' ' + p.features + ' ' + p.keywords));
    const second = products.find(p => p.stock_quantity > 0 && p.sale_price_inr < 3000 && /smartwatch/i.test(p.title + ' ' + p.features + ' ' + p.keywords));
    if (!first || !second) { res.writeHead(500); return res.end('fixture unavailable'); }
    res.writeHead(200, {'Content-Type': 'application/json'});
    return res.end(JSON.stringify({status: 'ready', message: 'Here is a complete bundle for review.', is_bundle: true, confirmation_required: true, budget_inr: 5000, events: [], items: [first, second].map(p => ({product_id: p.product_id, quantity: 1, match_type: 'EXACT_MATCH', relaxed_constraints: []}))}));
  }
  if (req.url === '/api/activity') { res.writeHead(200, {'Content-Type': 'application/json'}); return res.end('{}'); }
  const pathname = req.url === '/' ? '/frontend/index.html' : req.url;
  if (pathname !== '/frontend/index.html' && !allowed.has(pathname)) { res.writeHead(404); return res.end(); }
  const content = fs.readFileSync(path.join(root, pathname.slice(1)), 'utf8');
  const type = pathname.endsWith('.js') ? 'text/javascript' : pathname.endsWith('.css') ? 'text/css' : pathname.endsWith('.json') ? 'application/json' : 'text/html';
  res.writeHead(200, {'Content-Type': type + '; charset=utf-8'});
  res.end(pathname === '/frontend/index.html' ? content.replace('</body>', probe + '</body>') : content);
}).listen(18765, '127.0.0.1', () => process.stdout.write('Browser fixture ready on 127.0.0.1:18765\n'));
