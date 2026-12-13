'use strict';
// Product page showcase for products with a photo: drag the picture to turn it, or press "Spin" for
// a commercial-style turn that starts fast and eases to a stop facing you. We have one photo per
// product, not a 360-degree photo set, so the picture turns like a card on a turntable (both sides
// show the same photo, never mirrored). Purely visual: no network calls, nothing about the product changes.
(function () {
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const easeOut = t => 1 - Math.pow(1 - t, 4);

  function attach(host) {
    const photo = host && host.querySelector('.product-photo');
    const img = photo && photo.querySelector('.product-img');
    if (!img || photo.dataset.showcase) return;
    photo.dataset.showcase = '1';
    const name = img.alt;

    const stage = document.createElement('div');
    stage.className = 'spin-stage';
    stage.tabIndex = 0;
    stage.setAttribute('role', 'img');
    stage.setAttribute('aria-label', `${name}. Drag, or use the left and right arrow keys, to turn it.`);
    stage.innerHTML = '<div class="spin-shadow"></div><div class="spinner"></div><div class="spin-light"></div>';
    const spinner = stage.querySelector('.spinner'), shadow = stage.querySelector('.spin-shadow');
    const back = img.cloneNode();
    img.classList.add('face', 'front'); back.classList.add('face', 'back'); back.alt = ''; back.loading = 'eager';
    spinner.append(img, back);
    photo.append(stage);

    const controls = document.createElement('div');
    controls.className = 'spin-controls';
    controls.innerHTML = `<span class="spin-hint">Drag to turn</span>${calm.matches ? '' : '<button type="button" class="spin-button"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4h-4"/></svg>Spin</button>'}`;
    host.append(controls);

    let angle = 0, frame = 0;
    const draw = () => {
      spinner.style.transform = `rotateY(${angle}deg)`;
      // The floor shadow narrows as the picture turns edge-on, which sells the turn.
      shadow.style.setProperty('--sx', (0.45 + 0.55 * Math.abs(Math.cos(angle * Math.PI / 180))).toFixed(3));
    };
    const stop = () => { cancelAnimationFrame(frame); stage.classList.remove('spinning'); };
    // Animate to a target angle; the photo always comes to rest facing the viewer.
    const animate = (to, ms, done) => {
      stop();
      const from = angle, start = performance.now();
      const step = now => {
        const t = Math.min(1, (now - start) / ms);
        angle = from + (to - from) * easeOut(t); draw();
        if (t < 1) frame = requestAnimationFrame(step); else { angle = to; draw(); done && done(); }
      };
      frame = requestAnimationFrame(step);
    };
    const settle = () => animate(Math.round(angle / 180) * 180, 520);

    // "Spin": three fast turns that slow down and land facing front, like a product commercial.
    const button = controls.querySelector('.spin-button');
    if (button) button.addEventListener('click', () => {
      const to = Math.ceil(angle / 360) * 360 + 3 * 360;
      animate(to, 3400, () => stage.classList.remove('spinning'));
      stage.classList.add('spinning');
    });

    // Drag to turn, with a little momentum after letting go.
    let dragging = null;
    stage.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      stop(); stage.setPointerCapture(e.pointerId); stage.classList.add('grabbing');
      dragging = {x: e.clientX, angle, last: e.clientX, time: performance.now(), velocity: 0};
    });
    stage.addEventListener('pointermove', e => {
      if (!dragging) return;
      const now = performance.now();
      angle = dragging.angle + (e.clientX - dragging.x) * 0.6; draw();
      dragging.velocity = (e.clientX - dragging.last) * 0.6 / Math.max(8, now - dragging.time) * 16;
      dragging.last = e.clientX; dragging.time = now;
    });
    const release = () => {
      if (!dragging) return;
      let velocity = calm.matches ? 0 : dragging.velocity;
      dragging = null; stage.classList.remove('grabbing');
      const coast = () => {
        velocity *= 0.94; angle += velocity; draw();
        if (Math.abs(velocity) > 0.4) frame = requestAnimationFrame(coast); else settle();
      };
      frame = requestAnimationFrame(coast);
    };
    stage.addEventListener('pointerup', release);
    stage.addEventListener('pointercancel', release);
    stage.addEventListener('keydown', e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      animate(Math.round(angle / 30) * 30 + (e.key === 'ArrowRight' ? 30 : -30), 260);
    });
    stage.addEventListener('blur', settle);
    draw();
  }

  window.GHIShowcase = {attach};
})();
