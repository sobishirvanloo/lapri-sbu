const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const script = fs.readFileSync('static/js/site_popup.js', 'utf8');
const storage = new Map();
function visit(key) {
  const listeners = {};
  const button = { addEventListener(name, fn) { this[name] = fn; } };
  const popup = { dataset: { popupKey: key }, open: false, calls: 0,
    showModal() { this.open = true; this.calls++; }, close() { this.open = false; },
    querySelectorAll(selector) { return selector === '[data-popup-close]' ? [button] : []; },
    querySelector(selector) { return selector === '[data-popup-action]' ? null : null; },
    addEventListener(name, callback) { listeners[name] = callback; },
  };
  vm.runInNewContext(script, {
    document: { getElementById() { return popup; } },
    sessionStorage: { getItem(k) { return storage.get(k); }, setItem(k, value) { storage.set(k, value); } },
  });
  return { popup, button, listeners };
}
let first = visit('notice:rev1');
assert.equal(first.popup.calls, 1);
first.button.click();
assert.equal(first.popup.open, false);
assert.equal(visit('notice:rev1').popup.calls, 0);
let escapeVisit = visit('notice:escape');
escapeVisit.listeners.cancel();
assert.equal(visit('notice:escape').popup.calls, 0);
assert.equal(visit('notice:rev2').popup.calls, 1);
storage.clear();
assert.equal(visit('notice:rev1').popup.calls, 1);
console.log('popup: first visit, dismiss, repeat, revision, new session OK');
