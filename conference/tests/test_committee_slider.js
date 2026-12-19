const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const script = fs.readFileSync('../conference-root/assets/js/conference.js', 'utf8');
const previous = { disabled: false };
const next = { disabled: false, matches(selector) { return selector === 'button'; } };
const controls = {
  firstElementChild: previous, lastElementChild: next, hidden: false,
  addEventListener(type, handler) { this.handler = handler; },
};
const first = { offsetWidth: 316, getBoundingClientRect() { return { right: 390 }; } };
const last = { getBoundingClientRect() { return { left: -600 }; } };
const schedule = {
  children: [first, last], scrollWidth: 1100, clientWidth: 390, scrollLeft: 0,
  getBoundingClientRect() { return { left: 0, right: 390 }; },
  closest() { return { querySelector() { return controls; } }; },
  addEventListener() {},
  scrollBy(options) {
    // Reproduce Chromium's observed RTL + mandatory snap behavior: smooth
    // scrollBy snaps back to the current card instead of advancing.
    if (options.behavior === 'instant') this.scrollLeft += options.left;
  },
};
vm.runInNewContext(script, {
  document: {
    querySelector(selector) { return selector === '#portals' ? { open: false } : null; },
    querySelectorAll(selector) { return selector === '.schedule' ? [schedule] : []; },
    addEventListener() {},
  },
  window: { addEventListener() {} },
  location: { hash: '' },
  ResizeObserver: class { observe() {} },
  getComputedStyle() { return { gap: '18px' }; },
});
assert.equal(controls.hidden, false);
assert.equal(next.disabled, false);
controls.handler({ target: next });
assert.ok(schedule.scrollLeft < 0, 'Next button must advance an RTL snap slide');
console.log('RTL committee slider controls advance to next card');
