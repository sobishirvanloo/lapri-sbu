(() => {
  const popup = document.getElementById('site-popup');
  if (!popup || typeof popup.showModal !== 'function') return;
  const key = `site-popup:${popup.dataset.popupKey}`;
  try { if (sessionStorage.getItem(key)) return; } catch (_) { /* Restricted browser storage. */ }
  const remember = () => {
    try { sessionStorage.setItem(key, '1'); } catch (_) { /* Modal remains dismissible. */ }
  };
  popup.querySelectorAll('[data-popup-close]').forEach(button => {
    button.addEventListener('click', () => { remember(); popup.close(); });
  });
  popup.addEventListener('cancel', remember);
  popup.addEventListener('click', event => {
    if (event.target === popup) { remember(); popup.close(); }
  });
  const action = popup.querySelector('[data-popup-action]');
  if (action) action.addEventListener('click', remember);
  popup.showModal();
})();
