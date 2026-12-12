'use strict';
// One theme control for every page: Light (sun), Dark (moon) and System (monitor, follows the device).
// Runs in <head> before the page paints, so there is no flash of the wrong theme.
// The choice is stored in localStorage as 'ghi-theme' and shared across pages, tabs and the Lab's
// side-by-side store frame (a change in one updates the others through the storage event).
(function () {
  const KEY = 'ghi-theme';
  const CHOICES = [
    {id: 'light', label: 'Light theme',
     icon: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/>'},
    {id: 'dark', label: 'Dark theme',
     icon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'},
    {id: 'system', label: 'Match my device',
     icon: '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20h7M12 16.5V20"/>'},
  ];
  const systemDark = matchMedia('(prefers-color-scheme: dark)');
  const current = () => localStorage.getItem(KEY) || 'system';
  const isDark = choice => choice === 'dark' || (choice === 'system' && systemDark.matches);

  // Many store surfaces animate their colours. During a theme change those transitions are switched off
  // for two frames, so every page, the Accenove chat and the Lab's store frame change at the same instant.
  const instant = document.createElement('style');
  instant.textContent = 'html.theme-instant *,html.theme-instant *::before,html.theme-instant *::after{transition:none!important}';
  document.head.appendChild(instant);
  function paint(choice) {
    const dark = isDark(choice);
    const root = document.documentElement;
    root.classList.add('theme-instant');
    requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove('theme-instant')));
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
    if (document.body) document.body.classList.toggle('dark', dark);
    document.querySelectorAll('[data-theme-control] [data-theme-choice]').forEach(button => {
      const on = button.dataset.themeChoice === choice;
      button.setAttribute('aria-checked', String(on));
      button.tabIndex = on ? 0 : -1;
    });
    document.dispatchEvent(new CustomEvent('ghi:theme', {detail: {choice, dark}}));
  }

  function set(choice) {
    if (!CHOICES.some(c => c.id === choice)) choice = 'system';
    localStorage.setItem(KEY, choice);
    paint(choice);
    channel?.postMessage(choice);
  }

  // Render a segmented radio group into any element marked data-theme-control.
  function mount(element) {
    if (!element || element.dataset.mounted) return;
    element.dataset.mounted = 'true';
    element.classList.add('theme-switch');
    element.setAttribute('role', 'radiogroup');
    element.setAttribute('aria-label', 'Colour theme');
    element.innerHTML = CHOICES.map(c => `<button type="button" role="radio" data-theme-choice="${c.id}" aria-label="${c.label}" title="${c.label}"><svg viewBox="0 0 24 24" aria-hidden="true">${c.icon}</svg></button>`).join('');
    element.addEventListener('click', e => {
      const button = e.target.closest('[data-theme-choice]');
      if (button) set(button.dataset.themeChoice);
    });
    // Arrow keys move between the three options, as in any radio group.
    element.addEventListener('keydown', e => {
      if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
      e.preventDefault();
      const step = e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 1;
      const index = (CHOICES.findIndex(c => c.id === current()) + step + CHOICES.length) % CHOICES.length;
      set(CHOICES[index].id);
      element.querySelector(`[data-theme-choice="${CHOICES[index].id}"]`).focus();
    });
    paint(current());
  }

  // First paint: the page background is dark before any stylesheet or the body exists, and
  // body.dark is set the moment <body> is parsed (not at DOMContentLoaded), so moving between
  // pages in dark mode never shows a white frame. Transitions stay off until the page has loaded.
  const first = isDark(current());
  const root = document.documentElement;
  root.dataset.theme = first ? 'dark' : 'light';
  root.style.colorScheme = first ? 'dark' : 'light';
  root.classList.add('theme-instant');
  const early = document.createElement('style');
  early.textContent = 'html[data-theme="dark"],html[data-theme="dark"] body{background-color:#0b0612;color:#f3ecfb}';
  document.head.appendChild(early);
  if (document.body) document.body.classList.toggle('dark', first);
  else new MutationObserver((_, watcher) => {
    if (!document.body) return;
    document.body.classList.toggle('dark', isDark(current()));
    watcher.disconnect();
  }).observe(root, {childList: true});
  addEventListener('load', () => requestAnimationFrame(() => root.classList.remove('theme-instant')));
  systemDark.addEventListener('change', () => { if (current() === 'system') paint('system'); });
  addEventListener('storage', e => { if (e.key === KEY) paint(current()); });
  // A broadcast reaches other tabs and frames of this site immediately (the storage event can lag in frames).
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('ghi-theme') : null;
  if (channel) channel.onmessage = e => paint(e.data);
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-theme-control]').forEach(mount);
    paint(current());
  });
  window.GHITheme = {set, mount, current, isDark: () => isDark(current())};
})();
