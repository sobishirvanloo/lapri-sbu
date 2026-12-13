'use strict';
const portals = document.querySelector('#portals');
const menus = document.querySelectorAll('header details');
const dialog = document.querySelector('#registration');
const form = dialog.querySelector('form');


function closeMenus(except) {
    for (const menu of menus) {
        if (menu !== except) menu.open = false;
    }
}
document.addEventListener('click', event => {
    closeMenus(event.target.closest('a,button') ? null : event.target.closest('details'));
});
document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || dialog.open) return;
    document.querySelector('header details[open] summary')?.focus();
    closeMenus();
});
function openRegistration(role = '') {
    closeMenus();
    const select = form?.elements.namedItem('role');
    if (select && role && Array.from(select.options).some(option => option.value === role)) select.value = role;
    dialog.showModal();
}
for (const button of document.querySelectorAll('[data-register]')) {
    button.addEventListener('click', event => {
        event.preventDefault();
        openRegistration();
    });
}
dialog.querySelector('.close').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => {
    form?.reset();
    if (location.hash.startsWith('#registration')) history.replaceState(null, '', location.pathname + location.search);
});

function followLink() {
    const match = location.hash.match(/^#registration(?:-(student|professor))?$/);
    if (match) openRegistration(match[1]);
    if (location.hash === '#portals') portals.open = true;
}
window.addEventListener('hashchange', followLink);
followLink();

const schedule = document.querySelector('.schedule');
if (schedule) {
    const cards = Array.from(schedule.children);
    const controls = document.querySelector('.controls');
    const update = () => {
        const bounds = schedule.getBoundingClientRect();
        controls.hidden = schedule.scrollWidth <= schedule.clientWidth;
        controls.firstElementChild.disabled = cards[0].getBoundingClientRect().right <= bounds.right + 1;
        controls.lastElementChild.disabled = cards.at(-1).getBoundingClientRect().left >= bounds.left - 1;
    };
    controls.addEventListener('click', event => {
        if (event.target.matches('button')) {
            const step = cards[0].offsetWidth + parseFloat(getComputedStyle(schedule).gap);
            schedule.scrollBy({left: event.target === controls.firstElementChild ? step : -step});
        }
    });
    schedule.addEventListener('scroll', update);
    new ResizeObserver(update).observe(schedule);
    update();
}
