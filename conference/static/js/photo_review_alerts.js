(() => {
  const link = document.getElementById('photo-notification-link');
  const counter = document.getElementById('photo-notification-count');
  if (!link || !counter) return;
  let lastId = null;
  let initialized = false;
  let active = false;

  async function update() {
    if (active || document.hidden) return;
    active = true;
    try {
      const response = await fetch(link.dataset.feed, { credentials: 'same-origin', cache: 'no-store' });
      if (!response.ok) return;
      const data = await response.json();
      counter.textContent = data.unread_count ? `(${data.unread_count.toLocaleString('fa-IR')} جدید)` : '';
      const newest = data.recent[0];
      if (initialized && newest && lastId !== null && newest.id > lastId) {
        const count = data.recent.filter(item => item.id > lastId).length;
        const alert = document.createElement('div');
        alert.setAttribute('role', 'status');
        alert.dir = 'rtl';
        alert.style.cssText = 'position:fixed;bottom:18px;right:18px;z-index:9999;background:#174268;color:white;padding:14px;border-radius:8px;box-shadow:0 2px 10px #0006';
        const message = document.createElement('span');
        message.textContent = `${count.toLocaleString('fa-IR')} عکس تازه برای بررسی دریافت شد. `;
        const destination = document.createElement('a');
        destination.href = link.href;
        destination.textContent = 'مشاهده اعلان‌ها';
        destination.style.color = '#fff';
        alert.append(message, destination);
        document.body.append(alert);
        window.setTimeout(() => alert.remove(), 12000);
      }
      if (newest) lastId = newest.id;
      initialized = true;
    } catch (_) {
      // The next poll retries; no user data is exposed in errors.
    } finally {
      active = false;
    }
  }
  update();
  window.setInterval(update, 15000);
  document.addEventListener('visibilitychange', update);
})();
