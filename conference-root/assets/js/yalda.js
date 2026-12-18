(() => {
  'use strict';
  const root = document.getElementById('yalda');
  const dialog = root?.querySelector('dialog');
  if (!dialog) return;
  const byId = id => document.getElementById(id);
  let toastTimer;
  const toast = document.getElementById('toast-notification');
  function hideToast() {
    toast.classList.remove('is-open');
    if (toastTimer) clearTimeout(toastTimer);
  }
  function showToast(msg) {
    const textEl = document.getElementById('toast-message');
    textEl.textContent = msg;
    toast.classList.add('is-open');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 3200);
  }
  toast.addEventListener('click', hideToast);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && toast.classList.contains('is-open')) hideToast();
  });
  const message = byId('toast-message').textContent.trim();
  if (message) showToast(message);

  const hero = byId('hero-overlay-banner');
  if (hero && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const fade = () => {
      const progress = Math.min(scrollY / Math.max(hero.offsetHeight, 1), 1);
      hero.style.opacity = String(1 - progress);
      hero.querySelector('picture').style.transform = `scale(${1 + progress * 0.08})`;
    };
    addEventListener('scroll', fade, {passive: true});
    fade();
    hero.querySelector('a').addEventListener('click', event => {
      event.preventDefault();
      byId('view-home').scrollIntoView({behavior: 'smooth'});
    });
  }

  root.querySelectorAll('input[type=file]').forEach(input => {
    const label = input.closest('label');
    const preview = label.querySelector('img');
    let url;
    input.addEventListener('change', () => {
      if (url) URL.revokeObjectURL(url);
      input.setCustomValidity('');
      const file = input.files[0];
      preview.removeAttribute('src');
      preview.classList.add('hidden');
      label.querySelector('div').classList.remove('hidden');
      if (!file) return;
      if (file.size > 4 * 1024 * 1024 || !['image/jpeg','image/png','image/webp'].includes(file.type)) {
        const error = 'تصویر باید JPG، PNG یا WebP و حداکثر ۴ مگابایت باشد.';
        input.setCustomValidity(error);
        showToast(error);
        return;
      }
      url = URL.createObjectURL(file);
      preview.src = url;
      preview.classList.remove('hidden');
      label.querySelector('div').classList.add('hidden');
    });
  });
  root.querySelectorAll('fieldset[disabled]').forEach(fieldset => {
    fieldset.addEventListener('click', event => {
      event.preventDefault();
      showToast(fieldset.dataset.loginAlert || 'لطفاً ابتدا در سایت وارد حساب کاربری خود شوید.');
    });
  });
  root.querySelectorAll('[data-login-alert]').forEach(el => {
    if (el.tagName === 'FIELDSET') return;
    el.addEventListener('click', event => {
      event.preventDefault();
      showToast(el.dataset.loginAlert || 'لطفاً ابتدا در سایت لاگین کنید.');
      const loginBox = el.closest('section')?.querySelector('.yalda-login-box');
      if (loginBox) loginBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
  });
  const autoToastEl = root.querySelector('[data-auto-toast]');
  if (autoToastEl?.dataset.autoToast) {
    showToast(autoToastEl.dataset.autoToast);
  }
  root.querySelectorAll('[data-delete]').forEach(form => {
    form.addEventListener('submit', event => {
      if (!confirm('عکس فعلی حذف شود؟')) event.preventDefault();
    });
  });

  root.querySelectorAll('[data-copy]').forEach(button => {
    button.addEventListener('click', async () => {
      const url = button.previousElementSibling.href;
      try {
        await navigator.clipboard.writeText(url);
        showToast('لینک اثر کپی شد.');
      } catch {
        prompt('پیوند اثر را کپی کنید:', url);
      }
    });
  });
  const selected = root.querySelector('[data-selected]');
  if (selected) {
    selected.focus({preventScroll:true});
    selected.scrollIntoView({block:'center'});
  }
  root.querySelectorAll('[data-zoom]').forEach(button => {
    button.addEventListener('click', () => {
      const card = button.closest('article');
      const img = button.querySelector('img');
      byId('lightbox-img').src = img.src;
      byId('lightbox-title').textContent = img.alt;
      byId('lightbox-author').textContent = card?.querySelector('[data-author]').textContent || '';
      byId('lightbox-votes').textContent = card?.querySelector('[data-score]').textContent || '';
      dialog.showModal();
    });
  });
  dialog.querySelector('button').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });

  const grid = byId('optical-board-grid');
  if (!grid) return;

  const opticalPuzzles = {
    1: {
      source: { r: 5, c: 0, dr: -1, dc: 0 },
      target: { r: 0, c: 5 },
      obstacles: ['2,3', '3,3', '1,4'],
      mirrors: {
        '3,0': '\\',
        '3,2': '/',
        '0,2': '\\'
      }
    },
    2: {
      source: { r: 5, c: 1, dr: -1, dc: 0 },
      target: { r: 1, c: 5 },
      obstacles: ['2,1', '5,3', '1,2', '3,3'],
      mirrors: {
        '4,1': '\\',
        '4,4': '/',
        '1,4': '\\'
      }
    }
  };

  let currentPuzzleId = 1;
  let opticalMirrors = { ...opticalPuzzles[1].mirrors };
  const statusBox = byId('laser-puzzle-status');
  const beam = document.createElementNS('http://www.w3.org/2000/svg','polyline');
  byId('optical-laser-overlay').append(beam);
  function loadOpticalPuzzle(id) {
    currentPuzzleId = id;
    const puzzle = opticalPuzzles[id];
    opticalMirrors = {...puzzle.mirrors};
    for (const level of [1,2]) {
      const button = byId(`puzzle-btn-${level}`);
      button.setAttribute('aria-pressed', String(level === id));
      button.className = level === id
        ? 'px-3 py-1.5 rounded-lg text-xs font-extrabold bg-[#10B981] text-[#000814]'
        : 'px-3 py-1.5 rounded-lg text-xs font-bold text-slate-300 hover:bg-[#003566]';
    }
    grid.replaceChildren();
    const {source, target, obstacles} = puzzle;
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 6; c++) {
        const key = `${r},${c}`;
        const mirror = opticalMirrors[key];
        const cell = document.createElement(mirror ? 'button' : 'div');
        cell.className = 'rounded-xl border flex items-center justify-center ';
        if (mirror) {
          cell.className += 'bg-[#003566]/75 hover:bg-[#003566] border-[#FFD60A]/60 transition';
          cell.title = 'تغییر زاویه آینه';
          cell.dataset.mirror = key;
          const orient = () => {
            cell.dataset.angle = opticalMirrors[key] === '/' ? 'up' : 'down';
            cell.setAttribute('aria-label', `${cell.title} ${r+1}، ${c+1} ${opticalMirrors[key]}`);
          };
          orient();
          cell.addEventListener('click', () => {
            opticalMirrors[key] = opticalMirrors[key] === '/' ? '\\' : '/';
            orient();
            trace();
          });
        } else if (r === source.r && c === source.c) {
          cell.className += 'bg-[#10B981]/20 border-[#10B981]';
          cell.title = 'منبع لیزر';
          cell.appendChild(document.createElement('span')).className = 'w-4 h-4 rounded-full bg-[#10B981] animate-pulse';
        } else if (r === target.r && c === target.c) {
          cell.className += 'bg-[#D90429]/25 border-[#FF4D6D]';
          cell.title = 'هدف';
          cell.appendChild(document.createElement('span')).className = 'w-5 h-5 rounded-full bg-[#D90429] border-2 border-[#FFD60A]';
        } else if (obstacles.includes(key)) {
          cell.className += 'bg-[#003566]/35 border-slate-600/50';
          cell.title = 'مانع جاذب';
          cell.appendChild(document.createElement('span')).className = 'w-3.5 h-3.5 rounded-sm bg-slate-500/70';
        } else {
          cell.className += 'bg-[#001D3D]/55 border-[#003566]/50';
        }
        grid.append(cell);
      }
    }
    trace();
  }

  function trace() {
    const {source, target, obstacles} = opticalPuzzles[currentPuzzleId];
    // ردیابی مسیر پرتو لیزر روی شبکه 6×6
    let r = source.r, c = source.c;
    let dr = source.dr, dc = source.dc;
    const points = [[c * 100 + 50, r * 100 + 50]];
    let hitTarget = false;

    for (let step = 0; step < 24; step++) {
      r += dr;
      c += dc;

      if (r < 0 || r > 5 || c < 0 || c > 5) {
        const exitX = Math.min(Math.max(c * 100 + 50, 0), 600);
        const exitY = Math.min(Math.max(r * 100 + 50, 0), 600);
        points.push([exitX, exitY]);
        break;
      }

      points.push([c * 100 + 50, r * 100 + 50]);

      if (r === target.r && c === target.c) {
        hitTarget = true;
        break;
      }

      if (obstacles.includes(`${r},${c}`)) {
        break;
      }

      const m = opticalMirrors[`${r},${c}`];
      if (m === '/') {
        const nextDr = -dc;
        const nextDc = -dr;
        dr = nextDr;
        dc = nextDc;
      } else if (m === '\\') {
        const nextDr = dc;
        const nextDc = dr;
        dr = nextDr;
        dc = nextDc;
      }
    }

    const polyStr = points.map(p => p.join(',')).join(' ');
    beam.setAttribute('points', polyStr);
    beam.setAttribute('stroke', hitTarget ? '#10B981' : '#FF4D6D');
    statusBox.firstElementChild.textContent = hitTarget
      ? '✓ تبریک! پرتو لیزر با موفقیت به آشکارساز هدف برخورد کرد.'
      : 'وضعیت پرتو: در جستجوی مسیر رسیدن به آشکارساز هدف...';
    statusBox.lastElementChild.textContent = hitTarget ? 'HIT!' : '6×6 Grid';
    statusBox.classList.toggle('hit', hitTarget);
  }
  byId('puzzle-btn-1').addEventListener('click', () => loadOpticalPuzzle(1));
  byId('puzzle-btn-2').addEventListener('click', () => loadOpticalPuzzle(2));
  byId('puzzle-reset').addEventListener('click', () => loadOpticalPuzzle(currentPuzzleId));
  loadOpticalPuzzle(1);
})();

// Real-Time WebSocket Top-3 Podium Updater on Landing Page
(() => {
  'use strict';
  const podiumGrid = document.getElementById('chess-top3-grid');
  if (!podiumGrid || typeof WebSocket === 'undefined') return;
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${proto}//${window.location.host}/ws/opto-maze/`;
  let socket = null;
  let retryDelay = 1500;

  function renderPodium(top3) {
    if (!Array.isArray(top3) || top3.length === 0) return;
    const rankLabels = ['رتبه اول', 'رتبه دوم', 'رتبه سوم'];
    const cards = Array.from(podiumGrid.children);
    for (let i = 0; i < 3; i++) {
      const winner = top3[i];
      const card = cards[i];
      if (!winner || !card) continue;
      const avatarBox = card.querySelector('.w-14.h-14');
      if (avatarBox) {
        avatarBox.replaceChildren();
        if (winner.avatar_url) {
          const img = document.createElement('img');
          img.className = 'w-full h-full rounded-full object-cover';
          img.src = winner.avatar_url;
          img.alt = winner.name || '';
          avatarBox.appendChild(img);
        } else {
          avatarBox.textContent = (winner.name || '—').slice(0, 1);
        }
      }
      const rankRing = card.querySelector('.rank-ring');
      if (rankRing) rankRing.textContent = String(winner.rank || i + 1);
      const rankText = card.querySelector('.rank-text');
      if (rankText && rankLabels[i]) rankText.textContent = rankLabels[i];
      const nameEl = card.querySelector('h4');
      if (nameEl) nameEl.textContent = winner.name || '—';
      const detailEl = card.querySelector('h4 + div');
      if (detailEl) {
        detailEl.textContent = `${winner.total_score || 0} امتیاز • مرحله ${winner.max_level || 1} • خطا: ${winner.errors || 0}`;
      }
      const metaCol = card.querySelector('.min-w-0');
      if (metaCol) {
        let badgeRow = metaCol.querySelector('.opto-badge-row');
        const badges = Array.isArray(winner.badge_items) ? winner.badge_items : [];
        if (badges.length > 0) {
          if (!badgeRow) {
            badgeRow = document.createElement('div');
            badgeRow.className = 'opto-badge-row mt-1.5';
            metaCol.appendChild(badgeRow);
          }
          badgeRow.replaceChildren();
          badges.forEach(b => {
            const sp = document.createElement('span');
            sp.className = `opto-lab-badge opto-badge-${b.slug || 'flawless'}`;
            sp.title = b.title || '';
            sp.textContent = b.label || '';
            badgeRow.appendChild(sp);
          });
        } else if (badgeRow) {
          badgeRow.remove();
        }
      }
      card.classList.remove('animate-pulse');
      void card.offsetWidth;
      card.classList.add('animate-pulse');
      setTimeout(() => card.classList.remove('animate-pulse'), 900);
    }
  }

  function connect() {
    try {
      socket = new WebSocket(wsUrl);
      socket.onmessage = ev => {
        try {
          const data = JSON.parse(ev.data);
          if (data && data.type === 'leaderboard_update' && Array.isArray(data.top3)) {
            renderPodium(data.top3);
          }
        } catch {}
      };
      socket.onclose = () => {
        retryDelay = Math.min(retryDelay * 1.6, 15000);
        setTimeout(connect, retryDelay);
      };
    } catch {}
  }

  connect();
})();
