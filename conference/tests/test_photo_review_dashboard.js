const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const script = fs.readFileSync('static/js/photo_review_dashboard.js', 'utf8');
const alertScript = fs.readFileSync('static/js/photo_review_alerts.js', 'utf8');
assert.match(alertScript, /window\.setInterval\(update, 10000\)/);
const dashboard = { dataset: { refreshUrl: '/creator/admin/photo-review/' }, innerHTML: 'old' };
let tick;
let requests = 0;
let nextResponse;
const document = {
  hidden: false,
  addEventListener() {},
  getElementById: id => id === 'content-main' ? dashboard : null,
};
class DOMParser {
  parseFromString() {
    return { getElementById: id => id === 'content-main' ? { innerHTML: 'new count and notices' } : null };
  }
}
vm.runInNewContext(script, {
  document, DOMParser,
  window: { setInterval(fn, duration) { assert.equal(duration, 10000); tick = fn; } },
  fetch: async (url, options) => {
    requests++;
    assert.equal(url, dashboard.dataset.refreshUrl);
    assert.equal(options.credentials, 'same-origin');
    assert.equal(options.cache, 'no-store');
    return nextResponse;
  },
});
assert.equal(typeof tick, 'function');
(async () => {
  nextResponse = { ok: true, redirected: false, text: async () => '<html>new</html>' };
  await tick();
  assert.equal(dashboard.innerHTML, 'new count and notices');
  assert.equal(requests, 1);
  document.hidden = true;
  await tick();
  assert.equal(requests, 1);
  document.hidden = false;
  nextResponse = { ok: true, redirected: true, text: async () => '<html>login</html>' };
  await tick();
  assert.equal(dashboard.innerHTML, 'new count and notices');
  nextResponse = { ok: false };
  await tick();
  assert.equal(dashboard.innerHTML, 'new count and notices');
  console.log('photo dashboard 10s refresh, hidden/error/redirect: passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
