(() => {
  const dashboard = document.getElementById('content-main');
  if (!dashboard || !dashboard.dataset.refreshUrl) return;
  let active = false;

  async function refresh() {
    if (active || document.hidden) return;
    active = true;
    try {
      const response = await fetch(dashboard.dataset.refreshUrl, {
        credentials: 'same-origin', cache: 'no-store',
      });
      // Do not render a login page after the session expires.
      if (!response.ok || response.redirected) return;
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      const updated = page.getElementById('content-main');
      if (updated) dashboard.innerHTML = updated.innerHTML;
    } catch (_) {
      // Leave the current content in place and retry on the next tick.
    } finally {
      active = false;
    }
  }

  window.setInterval(refresh, 10000);
  document.addEventListener('visibilitychange', refresh);
})();
