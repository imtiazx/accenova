'use strict';
// Product pictures. Products whose catalog record says image_available get their photo from
// /images/<product id>.jpg (the team's own padded photos); every other product gets a drawn line
// illustration chosen from its own product type, on a gradient tinted by category. If a photo
// fails to load, the drawing takes its place, so a missing file never leaves a hole.
(function () {
  // Line drawings on a 120 x 120 grid, stroke only, in the style of system icons.
  const S = {
    phone: '<rect x="40" y="18" width="40" height="84" rx="9"/><path d="M54 26h12"/><circle cx="60" cy="92" r="3"/>',
    case: '<rect x="38" y="16" width="44" height="88" rx="11"/><rect x="45" y="23" width="13" height="18" rx="4"/><circle cx="51.5" cy="29" r="2.4"/><circle cx="51.5" cy="36" r="2.4"/>',
    cable: '<path d="M30 30c0 30 60 10 60 40s-30 20-30 30"/><rect x="24" y="16" width="12" height="16" rx="3"/><rect x="54" y="96" width="12" height="12" rx="3"/>',
    charger: '<rect x="34" y="40" width="52" height="54" rx="12"/><path d="M50 40V24M70 40V24"/><path d="M60 56l-7 12h14l-7 12"/>',
    powerbank: '<rect x="30" y="22" width="60" height="78" rx="12"/><path d="M46 40h28"/><rect x="44" y="54" width="32" height="30" rx="5"/><path d="M52 54v30M60 54v30M68 54v30"/>',
    earbuds: '<path d="M38 34a12 12 0 0 1 12 12v8a10 10 0 0 1-20 0"/><path d="M40 64v28"/><path d="M82 34a12 12 0 0 0-12 12v8a10 10 0 0 0 20 0"/><path d="M80 64v28"/>',
    headphones: '<path d="M26 74V62a34 34 0 0 1 68 0v12"/><rect x="22" y="70" width="18" height="30" rx="7"/><rect x="80" y="70" width="18" height="30" rx="7"/>',
    speaker: '<rect x="34" y="16" width="52" height="88" rx="14"/><circle cx="60" cy="72" r="16"/><circle cx="60" cy="72" r="5"/><circle cx="60" cy="36" r="7"/>',
    watch: '<rect x="38" y="36" width="44" height="48" rx="13"/><path d="M46 36l3-20h22l3 20M46 84l3 20h22l3-20"/><path d="M60 50v12l8 5"/>',
    laptop: '<rect x="28" y="28" width="64" height="44" rx="5"/><path d="M16 84h88l-6 10H22z"/>',
    keyboard: '<rect x="16" y="40" width="88" height="42" rx="7"/><path d="M28 52h4M40 52h4M52 52h4M64 52h4M76 52h4M88 52h4M30 63h4M42 63h4M54 63h4M66 63h4M78 63h4M40 73h40"/>',
    mouse: '<rect x="40" y="22" width="40" height="76" rx="20"/><path d="M60 22v26M60 32v8"/>',
    console: '<path d="M32 46h56a18 18 0 0 1 17 24l-4 12a10 10 0 0 1-17 3l-7-9H43l-7 9a10 10 0 0 1-17-3l-4-12a18 18 0 0 1 17-24z"/><path d="M38 58v12M32 64h12"/><circle cx="80" cy="60" r="3"/><circle cx="88" cy="68" r="3"/>',
    monitor: '<rect x="18" y="22" width="84" height="56" rx="6"/><path d="M50 78l-4 18h28l-4-18M40 96h40"/>',
    tablet: '<rect x="26" y="16" width="68" height="88" rx="9"/><circle cx="60" cy="94" r="3"/>',
    camera: '<rect x="18" y="38" width="84" height="56" rx="10"/><path d="M42 38l7-12h22l7 12"/><circle cx="60" cy="66" r="16"/>',
    kettle: '<path d="M36 50h44l6 46H30z"/><path d="M86 58c12 0 14 20 0 22"/><path d="M42 50c0-12 8-20 16-20s16 8 16 20"/><path d="M36 50l-12-8"/>',
    pan: '<ellipse cx="50" cy="64" rx="34" ry="14"/><path d="M16 64v6c0 8 15 14 34 14s34-6 34-14v-6M84 64h22"/>',
    mixer: '<path d="M42 18h36l-6 52H48z"/><rect x="38" y="70" width="44" height="30" rx="8"/><circle cx="60" cy="85" r="5"/>',
    cooker: '<path d="M28 52h64v34a14 14 0 0 1-14 14H42a14 14 0 0 1-14-14z"/><path d="M22 52h76M48 52c0-10 5-16 12-16s12 6 12 16M60 36v-8"/>',
    fridge: '<rect x="34" y="12" width="52" height="96" rx="8"/><path d="M34 46h52M44 26v10M44 58v14"/>',
    washer: '<rect x="26" y="14" width="68" height="92" rx="10"/><circle cx="60" cy="66" r="22"/><circle cx="60" cy="66" r="12"/><path d="M36 28h10M76 28h4"/>',
    fan: '<circle cx="60" cy="52" r="34"/><circle cx="60" cy="52" r="5"/><path d="M60 47c-4-14 6-22 12-16M64 55c14 2 14 14 6 16M55 54c-10 10-20 4-16-4M60 86v20M44 106h32"/>',
    ac: '<rect x="12" y="30" width="96" height="40" rx="10"/><path d="M24 58h72M34 80c0 8-6 8-6 16M60 80c0 8-6 8-6 16M86 80c0 8-6 8-6 16"/>',
    vacuum: '<circle cx="74" cy="76" r="22"/><path d="M60 58L34 18M30 18h12M40 96h36"/>',
    iron: '<path d="M22 84h76c0-24-14-40-40-40H44c-8 0-14 6-16 14z"/><path d="M50 44l6-16h26"/>',
    shoe: '<path d="M14 82c0-10 4-24 8-30l14 4c8 2 14-2 18-8l12 10c10 8 24 10 40 12 6 1 8 6 8 12v4c0 4-3 6-7 6H20c-4 0-6-4-6-10z"/><path d="M14 82h100M42 58l6 6M50 52l6 6"/>',
    shirt: '<path d="M42 18l-26 14 8 20 10-4v54h52V48l10 4 8-20-26-14c-2 8-8 12-18 12s-16-4-18-12z"/>',
    jeans: '<path d="M36 14h48l6 92H70l-10-58-10 58H30z"/><path d="M36 26h48M60 26v14"/>',
    bag: '<rect x="24" y="40" width="72" height="62" rx="12"/><path d="M44 40V30a16 16 0 0 1 32 0v10"/><path d="M24 64h72"/>',
    glasses: '<circle cx="38" cy="64" r="16"/><circle cx="82" cy="64" r="16"/><path d="M54 62c4-4 8-4 12 0M22 62L14 44M98 62l8-18"/>',
    perfume: '<rect x="32" y="46" width="56" height="58" rx="14"/><rect x="48" y="28" width="24" height="18" rx="4"/><path d="M56 28v-10h8v10M46 72h28"/>',
    bottle: '<path d="M48 16h24v14l8 10v60a8 8 0 0 1-8 8H48a8 8 0 0 1-8-8V40l8-10z"/><path d="M40 62h40M40 82h40"/>',
    tube: '<path d="M44 14h32l-4 12H48zM44 26h32l6 82H38z"/><path d="M48 62h24"/>',
    dryer: '<path d="M88 34a22 22 0 0 0-22-22H38a18 18 0 0 0 0 36h28a22 22 0 0 0 22-14z"/><path d="M52 48l8 56h14l-4-56M88 22h14M88 34h18M88 46h14"/>',
    trimmer: '<rect x="44" y="30" width="32" height="78" rx="14"/><path d="M42 14h36v16H42zM50 14v16M58 14v16M66 14v16M60 56v14"/>',
    toothbrush: '<rect x="52" y="40" width="16" height="68" rx="8"/><rect x="54" y="14" width="12" height="28" rx="5"/><path d="M60 66v10"/>',
    dumbbell: '<rect x="14" y="44" width="14" height="32" rx="4"/><rect x="28" y="36" width="12" height="48" rx="4"/><rect x="92" y="44" width="14" height="32" rx="4"/><rect x="80" y="36" width="12" height="48" rx="4"/><path d="M40 60h40"/>',
    mat: '<path d="M18 40h64a20 20 0 0 1 0 40H18z"/><circle cx="82" cy="60" r="10"/><path d="M18 40v40"/>',
    cycle: '<circle cx="30" cy="78" r="20"/><circle cx="90" cy="78" r="20"/><path d="M30 78l18-30h30l12 30M48 48l14 30h-32M62 78l16-30M44 38h12M74 38h10"/>',
    ball: '<circle cx="60" cy="60" r="40"/><path d="M60 20v80M20 60h80M32 32c16 16 16 40 0 56M88 32c-16 16-16 40 0 56"/>',
    racket: '<ellipse cx="54" cy="44" rx="26" ry="30"/><path d="M68 70l30 34M42 30l26 28M34 46l34 0M50 18v52"/>',
    bottle_sport: '<path d="M46 26h28v10l6 8v56a8 8 0 0 1-8 8H48a8 8 0 0 1-8-8V44l6-8z"/><path d="M52 16h16v10H52zM40 64h40"/>',
    treadmill: '<path d="M14 92h92l-10-14H28zM84 78L72 30h14"/><circle cx="24" cy="98" r="4"/><circle cx="96" cy="98" r="4"/>',
    blocks: '<rect x="20" y="62" width="40" height="36" rx="4"/><rect x="60" y="62" width="40" height="36" rx="4"/><rect x="40" y="26" width="40" height="36" rx="4"/><circle cx="52" cy="26" r="4"/><circle cx="68" cy="26" r="4"/>',
    car: '<path d="M16 76v-12l12-20h50l16 20h10v12z"/><circle cx="36" cy="80" r="9"/><circle cx="86" cy="80" r="9"/><path d="M40 44v20M28 64h76"/>',
    puzzle: '<path d="M24 32h24a8 8 0 1 1 16 0h24v24a8 8 0 1 0 0 16v24H64a8 8 0 1 0-16 0H24V72a8 8 0 1 1 0-16z"/>',
    book: '<path d="M60 30c-10-8-26-10-40-6v72c14-4 30-2 40 6 10-8 26-10 40-6V24c-14-4-30-2-40 6zM60 30v72"/>',
    gift: '<rect x="22" y="48" width="76" height="56" rx="6"/><rect x="16" y="34" width="88" height="16" rx="5"/><path d="M60 34v70M60 34c-8-16-30-16-26-2 3 8 26 2 26 2zM60 34c8-16 30-16 26-2-3 8-26 2-26 2z"/>',
    router: '<rect x="20" y="62" width="80" height="26" rx="8"/><path d="M36 62L30 30M84 62l6-32M60 62V26"/><circle cx="36" cy="75" r="2.5"/><circle cx="48" cy="75" r="2.5"/>',
    printer: '<rect x="20" y="46" width="80" height="38" rx="8"/><path d="M38 46V20h44v26M38 72h44v30H38z"/><path d="M46 84h28M46 92h20"/>',
    oven: '<rect x="16" y="30" width="88" height="60" rx="8"/><rect x="26" y="40" width="54" height="40" rx="4"/><path d="M92 44v4M92 56v4M92 68h0"/>',
    furniture: '<path d="M26 54h68v12H26zM32 66v36M88 66v36M40 54V24h40v30"/>',
    fabric: '<path d="M26 34h56a12 12 0 0 1 12 12v50H38a12 12 0 0 1-12-12z"/><path d="M26 46h56M38 96V58M50 34v-8h44v58"/>',
    dish: '<ellipse cx="60" cy="68" rx="42" ry="14"/><ellipse cx="60" cy="66" rx="24" ry="7"/><path d="M40 40h40l-4 14H44z"/>',
    envelope: '<rect x="20" y="34" width="80" height="54" rx="6"/><path d="M20 40l40 28 40-28"/><path d="M56 22l4-6 4 6"/>',
    tree: '<path d="M60 12l20 30H68l22 28H74l24 26H22l24-26H30l22-28H40z"/><path d="M54 96h12v14H54z"/>',
    candle: '<rect x="42" y="50" width="36" height="56" rx="6"/><path d="M60 50V38M60 36c-6-6-4-14 0-20 4 6 6 14 0 20z"/>',
    lights: '<path d="M10 30c30 20 70 20 100 0"/><path d="M28 40v8M50 46v8M72 46v8M94 38v8"/><ellipse cx="28" cy="56" rx="6" ry="9"/><ellipse cx="50" cy="62" rx="6" ry="9"/><ellipse cx="72" cy="62" rx="6" ry="9"/><ellipse cx="94" cy="54" rx="6" ry="9"/>',
    ornament: '<circle cx="60" cy="68" r="34"/><rect x="52" y="24" width="16" height="10" rx="2"/><path d="M60 24v-8M30 60c20 8 40 8 60 0"/>',
    stand: '<rect x="44" y="18" width="32" height="56" rx="6"/><path d="M60 74v14M40 100l20-12 20 12"/>',
    generic: '<rect x="26" y="30" width="68" height="66" rx="10"/><path d="M26 50h68M48 30v20M72 30v20"/>',
  };

  // Product type words, checked in order; the first rule that matches picks the drawing.
  // Audio words come first, so "headphones" and "wired" never fall into the phone or cable rules.
  const RULES = [
    [/earbud|tws|airpods|in-ear|neckband/, 'earbuds'], [/headphone|headset|over-ear/, 'headphones'], [/speaker|soundbar/, 'speaker'],
    [/greeting/, 'envelope'], [/candle|diffuser/, 'candle'], [/ornament|bauble|\bstar\b|wreath/, 'ornament'],
    [/lego|building|brick|stack|\bblocks?\b/, 'blocks'], [/doll|plush|soft toy|figure/, 'blocks'], [/\bcar\b|vehicle|\brc\b/, 'car'],
    [/case|cover|protector|screen guard|dust plug|\bport\b/, 'case'], [/hub|dock|expand/, 'cable'], [/cable|\bwire\b|\bcord\b/, 'cable'],
    [/power bank|battery bank|\bups\b|back-ups|\bssd\b|drive|pendrive/, 'powerbank'], [/router|wi-fi router|archer/, 'router'],
    [/printer|ecotank|pixma/, 'printer'], [/charger|adapter/, 'charger'], [/holder|\bmount\b|\bstand\b/, 'stand'], [/tablet|ipad/, 'tablet'],
    [/smartphone|\bphone\b|mobile/, 'phone'], [/resistance band|skipping|rope/, 'dumbbell'], [/watch|\bband\b|tracker/, 'watch'],
    [/laptop|notebook|macbook|chromebook/, 'laptop'], [/keyboard/, 'keyboard'], [/mouse/, 'mouse'],
    [/console|controller|gamepad|playstation|switch|xbox/, 'console'], [/monitor|display/, 'monitor'], [/camera|webcam/, 'camera'],
    [/microwave|\boven\b|otg/, 'oven'], [/kettle/, 'kettle'], [/mixer|blender|grinder|juicer/, 'mixer'], [/cooker|fryer|toaster|induction/, 'cooker'],
    [/bottle|flask|thermos|sipper|shaker/, 'bottle_sport'], [/dinner|bowl|plate set|\bmug|\bcups?\b/, 'dish'],
    [/\btable\b|chair|armchair|shelv|sofa|\bsafe\b|desk|wardrobe/, 'furniture'], [/mattress/, 'mat'], [/towel|curtain|bedsheet|bedding|cushion|blanket/, 'fabric'],
    [/pan|cookware|tawa|kadai|\bpot\b|knife|storage|container|lunch/, 'pan'], [/refrigerator|fridge/, 'fridge'],
    [/washing|washer/, 'washer'], [/air condition|\bac\b|inverter split/, 'ac'], [/fan|cooler|purifier|heater|geyser/, 'fan'],
    [/vacuum/, 'vacuum'], [/\biron\b/, 'iron'], [/shoe|sneaker|footwear|slipper|sandal|boot|clog/, 'shoe'], [/jean|trouser|pant/, 'jeans'],
    [/shirt|t-shirt|tee|jacket|hoodie|kurta|dress|apparel|fleece|\btop\b/, 'shirt'], [/bag|backpack|luggage|trolley|wallet/, 'bag'],
    [/sunglass|eyewear|glasses|goggles/, 'glasses'], [/perfume|fragrance|deodorant|eau de|edt/, 'perfume'], [/dryer|straightener|styler/, 'dryer'],
    [/trimmer|shaver|razor|epilator|groom/, 'trimmer'], [/toothbrush/, 'toothbrush'], [/serum|cream|lotion|sunscreen|spf|moisturi|face wash|cleanser|shampoo|conditioner|\boil\b|\bgel\b/, 'tube'],
    [/lipstick|makeup|kajal|foundation|beauty|skincare|toner/, 'bottle'], [/dumbbell|kettlebell|weight|barbell/, 'dumbbell'],
    [/yoga|\bmat\b/, 'mat'], [/cycle|bicycle|bike/, 'cycle'], [/treadmill|exercise|elliptical/, 'treadmill'],
    [/football|basketball|tennis ball|\bballs?\b/, 'ball'], [/racket|badminton|tennis|cricket bat|\bbat\b|willow/, 'racket'],
    [/puzzle|board game|\bgame\b|cube/, 'puzzle'], [/book|kindle|reader/, 'book'], [/tree/, 'tree'],
    [/light|lamp|fairy|\bled\b|bulb/, 'lights'], [/gift|hamper|chocolate|box|set/, 'gift'], [/toy/, 'blocks'],
  ];
  const FALLBACK = {
    'Smartphones & accessories': 'phone', 'Audio & wearables': 'headphones', 'Computers & gaming': 'laptop', 'Home & kitchen': 'pan',
    'Home appliances': 'washer', 'Fashion & footwear': 'shirt', 'Beauty & personal care': 'bottle', 'Sports & fitness': 'dumbbell',
    'Toys & entertainment': 'blocks', 'Christmas & gifting': 'gift',
  };
  // Category tints stay inside the brand family: violets, plums and one festive berry.
  const TINTS = {
    'Smartphones & accessories': ['#8a2be2', '#3b0a6b'], 'Audio & wearables': ['#a100ff', '#4b0082'], 'Computers & gaming': ['#6d28d9', '#1e0a3c'],
    'Home & kitchen': ['#b04bd6', '#4a1460'], 'Home appliances': ['#7c4dff', '#2a1266'], 'Fashion & footwear': ['#c2409a', '#4a0d3d'],
    'Beauty & personal care': ['#d264c8', '#5b1650'], 'Sports & fitness': ['#5b3cf0', '#1f0f5c'], 'Toys & entertainment': ['#9b40f0', '#3a0c66'],
    'Christmas & gifting': ['#c0164e', '#4a0626'],
  };

  // The product's own type: the keyword segment just before its category name.
  function productType(p) {
    const parts = String(p.keywords || '').toLowerCase().split('|').map(s => s.trim());
    const at = parts.indexOf(String(p.category || '').toLowerCase());
    return (at > 0 ? parts[at - 1] : '') + ' ' + String(p.title || '').toLowerCase();
  }
  function shapeFor(p) {
    const type = productType(p);
    for (const [pattern, name] of RULES) if (pattern.test(type)) return name;
    return FALLBACK[p.category] || 'generic';
  }
  let counter = 0;
  // Returns an inline SVG string. Text from the catalog is escaped by the caller's escapeHTML.
  const PHOTO_PATH = /^images\/GHI-\d{2}-\d{3}\.jpg$/;
  const fallbacks = new Map();   // photo key -> drawn illustration, used only if the photo fails

  function productArt(p, escape) {
    if (p.image_available && PHOTO_PATH.test(p.image_path || '')) {
      const key = 'ph' + (counter++);
      fallbacks.set(key, () => drawnArt(p, escape));
      return `<span class="product-photo" data-photo="${key}"><img class="product-img" src="/${p.image_path}" alt="${escape(p.title)}" loading="lazy" decoding="async" draggable="false"></span>`;
    }
    return drawnArt(p, escape);
  }
  // A category tile's photo (images/categories/web/Cxx.jpg), with the drawn category icon as its fallback.
  function categoryArt(category, id, escape) {
    const drawn = () => drawnArt({ category, title: '', keywords: '', brand: '' }, escape);
    if (!/^C\d{2}$/.test(id || '')) return drawn();
    const key = 'ph' + (counter++);
    fallbacks.set(key, drawn);
    return `<span class="product-photo" data-photo="${key}"><img class="product-img" src="/images/categories/${id}.jpg" alt="" loading="lazy" decoding="async" draggable="false"></span>`;
  }

  // A loaded photo fades in over its placeholder sheen (load events do not bubble, so listen in capture).
  document.addEventListener('load', e => {
    const img = e.target;
    if (img instanceof HTMLImageElement && img.classList.contains('product-img')) img.closest('.product-photo')?.classList.add('loaded');
  }, true);
  // Photos already in the browser cache may finish before this script runs.
  const markLoaded = () => document.querySelectorAll('.product-photo:not(.loaded) .product-img').forEach(img => {
    if (img.complete && img.naturalWidth) img.closest('.product-photo').classList.add('loaded');
  });
  let pending = false;   // at most one check per frame, however busy the page is
  new MutationObserver(() => { if (!pending) { pending = true; requestAnimationFrame(() => { pending = false; markLoaded(); }); } })
    .observe(document.documentElement, {childList: true, subtree: true});

  // A photo that cannot load is swapped for the drawing (error events do not bubble, so listen in capture).
  document.addEventListener('error', e => {
    const img = e.target;
    if (!(img instanceof HTMLImageElement) || !img.classList.contains('product-img')) return;
    const box = img.closest('.product-photo'), draw = box && fallbacks.get(box.dataset.photo);
    if (draw) box.outerHTML = draw();
  }, true);

  // Premium hover: on a mouse or trackpad, a photo tilts gently toward the pointer and a soft light
  // sweeps across it. Touch screens and reduced motion get the plain zoom from CSS only.
  const fine = matchMedia('(hover: hover) and (pointer: fine)'), calm = matchMedia('(prefers-reduced-motion: reduce)');
  document.addEventListener('pointermove', e => {
    if (!fine.matches || calm.matches) return;
    // The whole store card is one big link button, so find the photo from the card the pointer is over.
    const host = e.target.closest && e.target.closest('.product-card, .category-tile, .tilt-photo'), box = host && host.querySelector('.tilt-photo .product-photo');
    if (!box) return;
    const r = box.getBoundingClientRect(), clamp = v => Math.max(-.5, Math.min(.5, v));
    const x = clamp((e.clientX - r.left) / r.width - .5), y = clamp((e.clientY - r.top) / r.height - .5);
    box.style.setProperty('--ry', (x * 10).toFixed(2) + 'deg'); box.style.setProperty('--rx', (-y * 8).toFixed(2) + 'deg');
    box.style.setProperty('--lx', ((x + .5) * 100).toFixed(1) + '%'); box.style.setProperty('--ly', ((y + .5) * 100).toFixed(1) + '%');
  }, {passive: true});
  document.addEventListener('pointerout', e => {
    const host = e.target.closest && e.target.closest('.product-card, .category-tile, .tilt-photo'), box = host && host.querySelector('.tilt-photo .product-photo');
    if (box && !host.contains(e.relatedTarget)) ['--rx', '--ry'].forEach(v => box.style.setProperty(v, '0deg'));
  });

  function drawnArt(p, escape) {
    const id = 'pa' + (counter++);
    const [a, b] = TINTS[p.category] || ['#a100ff', '#460073'];
    const brand = escape(String(p.brand || '').toUpperCase());
    return `<svg class="product-art" viewBox="0 0 120 120" role="img" aria-label="${escape(p.title)} illustration" preserveAspectRatio="xMidYMid slice">
      <defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>
      <radialGradient id="${id}g" cx=".3" cy=".2" r=".9"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".6" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
      <rect width="120" height="120" fill="url(#${id})"/><rect width="120" height="120" fill="url(#${id}g)"/>
      <circle class="art-halo" cx="60" cy="60" r="44" fill="#fff" fill-opacity=".07"/>
      <g class="art-object"><g fill="#fff" fill-opacity=".1" stroke="#fff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" transform="translate(18 16) scale(.7)">${S[shapeFor(p)]}</g></g>
      <text x="60" y="112" text-anchor="middle" fill="#fff" fill-opacity=".55" font-size="6.5" font-weight="700" letter-spacing="1.6" font-family="Inter, -apple-system, Segoe UI, sans-serif">${brand}</text></svg>`;
  }
  window.GHIVisuals = {productArt, categoryArt, shapeFor};
})();
