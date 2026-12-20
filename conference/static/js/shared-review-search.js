(() => {
    'use strict';
    const input = document.querySelector('[data-review-suggest]');
    if (!input) return;
    const list = document.getElementById('review-code-suggestions');
    const status = document.getElementById('review-code-status');
    let timer, active;

    function update() {
        clearTimeout(timer);
        if (active) active.abort();
        list.replaceChildren();
        status.textContent = '';
        const query = input.value.trim();
        if (!query) return;
        const controller = new AbortController();
        active = controller;
        timer = setTimeout(async () => {
            try {
                const url = new URL(input.dataset.reviewSuggest, window.location.href);
                url.searchParams.set('q', query);
                const response = await fetch(url, { signal: controller.signal, cache: 'no-store' });
                if (controller.signal.aborted) return;
                if (response.status === 403) {
                    status.textContent = 'نشست داوری به پایان رسیده است. دوباره وارد شوید.';
                    return;
                }
                if (!response.ok) throw new Error('Suggestion request failed');
                const { results } = await response.json();
                if (controller.signal.aborted) return;
                for (const result of results) {
                    const item = document.createElement('li');
                    const link = document.createElement('a');
                    const code = document.createElement('bdi');
                    code.dir = 'ltr';
                    code.textContent = result.code;
                    link.href = result.url;
                    link.append('فرم داوری شماره ', code);
                    item.append(link);
                    list.append(item);
                }
                status.textContent = results.length ? 'شماره‌های پیشنهادی:' : 'شمارهٔ مشابهی پیدا نشد.';
            } catch (error) {
                if (!controller.signal.aborted) {
                    status.textContent = 'پیشنهادها در دسترس نیستند. می‌توانید از دکمهٔ جست‌وجو استفاده کنید.';
                }
            }
        }, 180);
    }
    input.addEventListener('input', update);
})();
