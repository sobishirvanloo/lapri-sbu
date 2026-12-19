'use strict';
const portals = document.querySelector('#portals');
const menus = document.querySelectorAll('header details');


function closeMenus(except) {
    for (const menu of menus) {
        if (menu !== except) menu.open = false;
    }
}
document.addEventListener('click', event => {
    closeMenus(event.target.closest('a,button') ? null : event.target.closest('details'));
});
document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    document.querySelector('header details[open] summary')?.focus();
    closeMenus();
});
function followLink() {
    if (location.hash === '#portals' || location.hash.startsWith('#registration')) portals.open = true;
}
window.addEventListener('hashchange', followLink);
followLink();

for (const schedule of document.querySelectorAll('.schedule')) {
    const cards = Array.from(schedule.children);
    const controls = schedule.closest('section').querySelector('.controls');
    const update = () => {
        const bounds = schedule.getBoundingClientRect();
        controls.hidden = schedule.scrollWidth <= schedule.clientWidth;
        controls.firstElementChild.disabled = cards[0].getBoundingClientRect().right <= bounds.right + 1;
        controls.lastElementChild.disabled = cards.at(-1).getBoundingClientRect().left >= bounds.left - 1;
    };
    controls.addEventListener('click', event => {
        if (event.target.matches('button')) {
            const step = cards[0].offsetWidth + parseFloat(getComputedStyle(schedule).gap);
            // Chromium can snap smooth RTL scrolling back to the same card.
            schedule.scrollBy({left: event.target === controls.firstElementChild ? step : -step, behavior: 'instant'});
        }
    });
    schedule.addEventListener('scroll', update);
    new ResizeObserver(update).observe(schedule);
    update();
}

const banner = document.querySelector('.banner');
if (banner && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const picture = banner.querySelector('picture');
    const fade = () => {
        const progress = Math.min(scrollY / Math.max(banner.offsetHeight, 1), 1);
        banner.style.opacity = String(1 - progress);
        if (picture) picture.style.transform = `scale(${1 + progress * 0.08})`;
    };
    addEventListener('scroll', fade, {passive: true});
    fade();
    banner.querySelector('a')?.addEventListener('click', event => {
        event.preventDefault();
        document.getElementById('main')?.scrollIntoView({behavior: 'smooth'});
    });
}
