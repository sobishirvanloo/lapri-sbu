const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const prices = [100000, 300000, 50000, 200000, 100000, 300000];
const inputs = prices.map((price) => ({ dataset: { mealPrice: String(price) }, checked: false }));
const total = { textContent: '' };
const form = { listeners: {}, querySelectorAll: () => inputs,
  addEventListener(name, callback) { this.listeners[name] = callback; } };
const document = { getElementById(id) {
  return id === 'meal-options' ? form : id === 'meal-total' ? total : null;
} };
vm.runInNewContext(fs.readFileSync('static/js/meal_estimator.js', 'utf8'), { document });
assert.equal(total.textContent, '۰');
inputs[0].checked = true;
inputs[2].checked = true;
inputs[5].checked = true;
form.listeners.change();
assert.equal(total.textContent, '۴۵۰٬۰۰۰');
inputs[5].checked = false;
form.listeners.change();
assert.equal(total.textContent, '۱۵۰٬۰۰۰');
inputs[0].dataset.mealPrice = '125000';
inputs[1].checked = true; // Both price categories for the same meal.
inputs.push({ dataset: { mealPrice: '45000' }, checked: true });
form.listeners.change();
assert.equal(total.textContent, '۵۲۰٬۰۰۰');
let blocked = false;
form.listeners.submit({ preventDefault() { blocked = true; } });
assert.equal(blocked, true);
console.log('meal totals: zero, multiple selections, deselection, no accidental submission OK');
