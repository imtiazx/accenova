'use strict';
// Seasonal touch: a light snowfall drawn on one canvas. It sits above the page but ignores the
// pointer, pauses when the tab is hidden, and is skipped entirely when reduced motion is requested.
(function () {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const canvas = document.createElement('canvas');
  canvas.className = 'snowfall';
  canvas.setAttribute('aria-hidden', 'true');
  document.body.append(canvas);
  const context = canvas.getContext('2d');
  let flakes = [], width = 0, height = 0, ratio = 1;

  function resize() {
    ratio = Math.min(2, devicePixelRatio || 1);
    width = innerWidth; height = innerHeight;
    canvas.width = width * ratio; canvas.height = height * ratio;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    const count = Math.round(Math.min(70, width / 22));
    flakes = Array.from({length: count}, () => flake(Math.random() * height));
  }
  function flake(y) {
    return {x: Math.random() * width, y, r: 0.8 + Math.random() * 2.2, speed: 0.25 + Math.random() * 0.6,
            drift: Math.random() * Math.PI * 2, alpha: 0.25 + Math.random() * 0.45};
  }
  function frame() {
    if (!document.hidden) {
      context.clearRect(0, 0, width, height);
      const dark = document.documentElement.dataset.theme === 'dark' || document.body.classList.contains('dark');
      for (const f of flakes) {
        f.y += f.speed; f.drift += 0.01; f.x += Math.sin(f.drift) * 0.35;
        if (f.y > height + 4) Object.assign(f, flake(-4));
        context.beginPath();
        context.fillStyle = dark ? `rgba(255,255,255,${f.alpha})` : `rgba(161,0,255,${f.alpha * 0.45})`;
        context.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        context.fill();
      }
    }
    requestAnimationFrame(frame);
  }
  addEventListener('resize', resize);
  resize();
  requestAnimationFrame(frame);
})();
