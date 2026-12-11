'use strict';
// Runs before the page paints, so there is no flash of the wrong theme.
// 'ghi-theme' is shared with the storefront: 'light', 'dark' or 'system' (default, follows the device).
(function () {
  const saved = localStorage.getItem('ghi-theme') || 'system';
  const dark = saved === 'dark' || (saved === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
})();
