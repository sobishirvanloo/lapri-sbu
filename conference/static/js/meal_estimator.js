(() => {
  const form = document.getElementById('meal-options');
  const total = document.getElementById('meal-total');
  if (!form || !total) return;
  const format = new Intl.NumberFormat('fa-IR');
  const update = () => {
    const amount = Array.from(form.querySelectorAll('[data-meal-price]'))
      .reduce((sum, option) => sum + (option.checked ? Number(option.dataset.mealPrice) : 0), 0);
    total.textContent = format.format(amount);
  };
  form.addEventListener('change', update);
  form.addEventListener('submit', (event) => event.preventDefault());
  update();
})();
