'use strict';
// Pointer effects for the home page and the store, decoration only:
// 1. A soft glow that follows the pointer like liquid: three blobs chase each other with
//    different easing, so the light stretches and settles instead of snapping.
// 2. Clicking empty space releases a few snowflakes that drift down under gentle gravity.
// Colours follow the current theme. Everything is off for reduced motion and touch-only screens.
(function () {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const finePointer = matchMedia('(pointer: fine)');
  if (reduced.matches) return;

  const isDark = () => document.documentElement.dataset.theme === 'dark' || document.body.classList.contains('dark');
  const canvas = document.createElement('canvas');
  canvas.className = 'pointer-fx';
  // Inline position so every page gets the overlay, whatever its stylesheet.
  canvas.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:31';
  canvas.setAttribute('aria-hidden', 'true');
  document.body.append(canvas);
  const ctx = canvas.getContext('2d');
  let width = 0, height = 0, ratio = 1;
  function resize() {
    ratio = Math.min(2, devicePixelRatio || 1);
    width = innerWidth; height = innerHeight;
    canvas.width = width * ratio; canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }
  resize();
  addEventListener('resize', resize);

  // ------------------------------------------------------------ liquid glow
  const target = {x: width / 2, y: height / 3, seen: false};
  const blobs = [{x: target.x, y: target.y, ease: .16, r: 150}, {x: target.x, y: target.y, ease: .09, r: 110}, {x: target.x, y: target.y, ease: .05, r: 80}];
  if (finePointer.matches) {
    addEventListener('pointermove', e => { target.x = e.clientX; target.y = e.clientY; target.seen = true; }, {passive: true});
    document.addEventListener('pointerleave', () => { target.seen = false; });
  }

  // ------------------------------------------------------------ click snowflakes
  const flakes = [];
  // Interactive things keep their normal click; only empty space makes snow.
  const INTERACTIVE = 'a,button,input,select,textarea,label,summary,dialog,[role="button"],[contenteditable],.product-card,.category-tile,.catalog-tile,.workspace';
  document.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest(INTERACTIVE) || getSelection().toString()) return;
    const count = 10 + Math.floor(Math.random() * 6);
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2, speed = .6 + Math.random() * 1.8;
      flakes.push({x: e.clientX, y: e.clientY, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed - 1.2,
        size: 2 + Math.random() * 3.2, spin: Math.random() * Math.PI, turn: (Math.random() - .5) * .08,
        sway: Math.random() * Math.PI * 2, life: 1, shade: Math.floor(Math.random() * 4)});
    }
    if (flakes.length > 220) flakes.splice(0, flakes.length - 220);
  });

  function drawFlake(f, color) {
    ctx.save();
    ctx.translate(f.x, f.y); ctx.rotate(f.spin);
    ctx.globalAlpha = Math.max(0, f.life);
    ctx.strokeStyle = color; ctx.lineWidth = Math.max(1, f.size / 3); ctx.lineCap = 'round';
    ctx.beginPath();
    for (let arm = 0; arm < 3; arm++) {          // three crossing strokes make a six-point flake
      const a = arm * Math.PI / 3;
      ctx.moveTo(-Math.cos(a) * f.size, -Math.sin(a) * f.size);
      ctx.lineTo(Math.cos(a) * f.size, Math.sin(a) * f.size);
    }
    ctx.stroke();
    ctx.restore();
  }

  function frame() {
    ctx.clearRect(0, 0, width, height);
    const dark = isDark();
    if (target.seen) {
      ctx.globalCompositeOperation = dark ? 'lighter' : 'source-over';
      blobs.forEach((b, i) => {
        const lead = i === 0 ? target : blobs[i - 1];
        b.x += (lead.x - b.x) * b.ease; b.y += (lead.y - b.y) * b.ease;
        const glow = ctx.createRadialGradient(b.x, b.y, 0, b.x, b.y, b.r);
        const tone = dark ? '161, 0, 255' : '161, 0, 255';
        glow.addColorStop(0, `rgba(${tone}, ${dark ? .16 : .10})`);
        glow.addColorStop(1, `rgba(${tone}, 0)`);
        ctx.fillStyle = glow;
        ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2); ctx.fill();
      });
      ctx.globalCompositeOperation = 'source-over';
    }
    // Several shades per theme: light purples on light pages, whites and pale lilacs on dark ones.
    const shades = dark ? ['#ffffff', '#f6f0ff', '#e9dcff', '#dcd4e8'] : ['#d9b8ff', '#c08bff', '#a95cf0', '#e6cffc'];
    for (let i = flakes.length - 1; i >= 0; i--) {
      const f = flakes[i];
      f.vy = Math.min(f.vy + .035, 1.4);      // gravity with a gentle terminal speed
      f.vx *= .985; f.sway += .05;
      f.x += f.vx + Math.sin(f.sway) * .35; f.y += f.vy; f.spin += f.turn;
      if (f.y > height * .75 || f.vy > 1.2) f.life -= .006;
      if (f.life <= 0 || f.y > height + 20) { flakes.splice(i, 1); continue; }
      drawFlake(f, shades[f.shade]);
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
