(function () {
  var root = document.getElementById("pdf-reader-app");
  if (!root) return;

  var fileUrl = root.dataset.fileUrl || "";
  var workerUrl = root.dataset.workerUrl || "/assets/js/vendor/pdfjs/pdf.worker.min.js";

  var stageEl = document.getElementById("pdf-stage");
  var pagesWrap = document.getElementById("pdf-pages-wrap");
  var nativeFrame = document.getElementById("pdf-native-frame");
  var loadingEl = document.getElementById("pdf-loading");
  var loadingTextEl = document.getElementById("pdf-loading-text");
  var progressFillEl = document.getElementById("pdf-progress-fill");

  var pageInput = document.getElementById("pdf-page-input");
  var pageTotalEl = document.getElementById("pdf-page-total");
  var prevBtn = document.getElementById("pdf-prev-btn");
  var nextBtn = document.getElementById("pdf-next-btn");
  var zoomOutBtn = document.getElementById("pdf-zoom-out");
  var zoomInBtn = document.getElementById("pdf-zoom-in");
  var zoomFitBtn = document.getElementById("pdf-zoom-fit");
  var zoomLabelEl = document.getElementById("pdf-zoom-label");
  var thumbsBtn = document.getElementById("pdf-thumbs-toggle");
  var thumbsDrawer = document.getElementById("pdf-thumbs-drawer");
  var themeBtn = document.getElementById("pdf-theme-btn");
  var fullscreenBtn = document.getElementById("pdf-fullscreen-btn");

  var modeScrollBtn = document.getElementById("pdf-mode-scroll");
  var modeBookBtn = document.getElementById("pdf-mode-book");
  var modeBrowserBtn = document.getElementById("pdf-mode-browser");

  var THEME_KEY = "lapri_pdf_reader_theme";
  var themes = [
    { cls: "theme-dark", label: "تم: شب" },
    { cls: "theme-light", label: "تم: روشن" },
    { cls: "theme-sepia", label: "تم: کاغذی" }
  ];

  var state = {
    pdfDoc: null,
    numPages: 0,
    currentPage: 1,
    zoomMode: "fit", // "fit" or numeric scale (e.g. 1.25)
    scale: 1.0,
    viewMode: "scroll", // "scroll" | "book" | "browser"
    themeIdx: 0,
    cards: [],
    thumbs: [],
    renderStates: {}, // pageNum -> { scale, task, done }
    thumbDone: {},
    pageObserver: null,
    thumbObserver: null
  };

  function applyTheme(idx) {
    state.themeIdx = ((idx % themes.length) + themes.length) % themes.length;
    themes.forEach(function (t) { document.body.classList.remove(t.cls); });
    document.body.classList.add(themes[state.themeIdx].cls);
    if (themeBtn) themeBtn.textContent = themes[state.themeIdx].label;
    try { localStorage.setItem(THEME_KEY, String(state.themeIdx)); } catch (e) {}
  }

  try {
    var savedTheme = parseInt(localStorage.getItem(THEME_KEY) || "0", 10);
    if (!isNaN(savedTheme)) applyTheme(savedTheme);
  } catch (e) {
    applyTheme(0);
  }

  function toFaDigits(v) {
    var d = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];
    return String(v).replace(/\d/g, function (c) { return d[Number(c)]; });
  }

  function getSpreadStep() {
    return (state.viewMode === "book" && window.innerWidth >= 1024 && state.numPages > 1) ? 2 : 1;
  }

  function computeFitScale(viewportWidthAt1) {
    var stageW = Math.max(260, (stageEl ? stageEl.clientWidth : window.innerWidth) - 36);
    var divisor = getSpreadStep() === 2 ? 2 : 1;
    var targetW = Math.min(960, (stageW - (divisor === 2 ? 28 : 0)) / divisor);
    return Math.max(0.45, Math.min(2.6, targetW / viewportWidthAt1));
  }

  function updateNavUi() {
    if (pageInput) {
      pageInput.value = String(state.currentPage);
      pageInput.max = String(Math.max(1, state.numPages));
    }
    if (pageTotalEl) pageTotalEl.textContent = state.numPages ? toFaDigits(state.numPages) : "—";
    if (prevBtn) prevBtn.disabled = state.currentPage <= 1 || state.viewMode === "browser";
    if (nextBtn) nextBtn.disabled = state.currentPage >= state.numPages || state.viewMode === "browser";
    if (zoomLabelEl) {
      zoomLabelEl.textContent = state.zoomMode === "fit"
        ? "عرض مناسب"
        : (toFaDigits(Math.round(state.scale * 100)) + "٪");
    }
    state.thumbs.forEach(function (t, i) {
      t.classList.toggle("is-active", (i + 1) === state.currentPage);
    });
  }

  function syncModeButtons() {
    if (modeScrollBtn) modeScrollBtn.classList.toggle("is-active", state.viewMode === "scroll");
    if (modeBookBtn) modeBookBtn.classList.toggle("is-active", state.viewMode === "book");
    if (modeBrowserBtn) modeBrowserBtn.classList.toggle("is-active", state.viewMode === "browser");
  }

  function setViewMode(mode) {
    state.viewMode = mode;
    syncModeButtons();

    if (mode === "browser") {
      if (stageEl) stageEl.setAttribute("hidden", "");
      if (thumbsDrawer) thumbsDrawer.setAttribute("hidden", "");
      if (nativeFrame) {
        if (!nativeFrame.getAttribute("src")) nativeFrame.setAttribute("src", fileUrl);
        nativeFrame.removeAttribute("hidden");
      }
      updateNavUi();
      return;
    }

    if (nativeFrame) nativeFrame.setAttribute("hidden", "");
    if (stageEl) stageEl.removeAttribute("hidden");

    if (pagesWrap) {
      var spread = getSpreadStep() === 2;
      pagesWrap.classList.toggle("is-spread", mode === "book" && spread);
      pagesWrap.classList.toggle("is-single", mode === "book" && !spread);
    }

    updateVisibleCards();
    if (state.zoomMode === "fit" && state.pdfDoc) {
      recalcLayout(true);
    } else {
      renderVisibleAroundCurrent();
    }
    updateNavUi();
  }

  function updateVisibleCards() {
    var step = getSpreadStep();
    var p = state.currentPage;
    var pairStart = step === 2 ? (p % 2 === 1 ? p : p - 1) : p;
    state.cards.forEach(function (card, idx) {
      var n = idx + 1;
      if (state.viewMode === "scroll") {
        card.removeAttribute("hidden");
      } else {
        var visible = (n === pairStart) || (step === 2 && n === pairStart + 1);
        if (visible) card.removeAttribute("hidden");
        else card.setAttribute("hidden", "");
      }
    });
  }

  function renderPage(pageNum) {
    if (!state.pdfDoc || pageNum < 1 || pageNum > state.numPages) return;
    var st = state.renderStates[pageNum] || {};
    if (st.done && Math.abs((st.scale || 0) - state.scale) < 0.01) return;

    if (st.task && typeof st.task.cancel === "function") {
      try { st.task.cancel(); } catch (e) {}
    }

    var card = state.cards[pageNum - 1];
    if (!card) return;
    var canvas = card.querySelector("canvas");
    if (!canvas) return;

    state.renderStates[pageNum] = { scale: state.scale, done: false, task: null };

    state.pdfDoc.getPage(pageNum).then(function (page) {
      var dpr = Math.min(window.devicePixelRatio || 1, 2.2);
      var vp = page.getViewport({ scale: state.scale });
      card.style.width = Math.round(vp.width) + "px";
      card.style.height = Math.round(vp.height) + "px";

      canvas.width = Math.max(1, Math.floor(vp.width * dpr));
      canvas.height = Math.max(1, Math.floor(vp.height * dpr));
      var ctx = canvas.getContext("2d", { alpha: false });
      if (!ctx) return;

      var task = page.render({
        canvasContext: ctx,
        viewport: page.getViewport({ scale: state.scale * dpr })
      });
      state.renderStates[pageNum].task = task;
      task.promise.then(function () {
        state.renderStates[pageNum].done = true;
      }).catch(function () {});
    }).catch(function () {});
  }

  function renderThumb(pageNum) {
    if (!state.pdfDoc || state.thumbDone[pageNum]) return;
    state.thumbDone[pageNum] = true;
    var item = state.thumbs[pageNum - 1];
    if (!item) return;
    var canvas = item.querySelector("canvas");
    if (!canvas) return;

    state.pdfDoc.getPage(pageNum).then(function (page) {
      var vp1 = page.getViewport({ scale: 1.0 });
      var tScale = 140 / Math.max(1, vp1.width);
      var vp = page.getViewport({ scale: tScale });
      canvas.width = Math.max(1, Math.floor(vp.width));
      canvas.height = Math.max(1, Math.floor(vp.height));
      var ctx = canvas.getContext("2d", { alpha: false });
      if (!ctx) return;
      page.render({ canvasContext: ctx, viewport: vp });
    }).catch(function () {});
  }

  function renderVisibleAroundCurrent() {
    if (state.viewMode === "book") {
      var step = getSpreadStep();
      var p = state.currentPage;
      var pairStart = step === 2 ? (p % 2 === 1 ? p : p - 1) : p;
      renderPage(pairStart);
      if (step === 2 && pairStart + 1 <= state.numPages) renderPage(pairStart + 1);
      if (pairStart + step <= state.numPages) renderPage(pairStart + step);
      return;
    }
    state.cards.forEach(function (card, idx) {
      var rect = card.getBoundingClientRect();
      if (rect.bottom >= -500 && rect.top <= (window.innerHeight + 500)) {
        renderPage(idx + 1);
      }
    });
  }

  function recalcLayout(forceReset) {
    if (!state.pdfDoc || !state.numPages) return;
    state.pdfDoc.getPage(1).then(function (p1) {
      var vp1 = p1.getViewport({ scale: 1.0 });
      if (state.zoomMode === "fit") {
        state.scale = computeFitScale(vp1.width);
      }
      state.cards.forEach(function (card, idx) {
        if (forceReset) state.renderStates[idx + 1] = {};
        card.style.width = Math.round(vp1.width * state.scale) + "px";
        card.style.height = Math.round(vp1.height * state.scale) + "px";
      });
      updateNavUi();
      renderVisibleAroundCurrent();
    }).catch(function () {});
  }

  function goToPage(num, smooth) {
    if (!state.numPages) return;
    var target = Math.max(1, Math.min(state.numPages, Number(num) || 1));
    state.currentPage = target;
    updateVisibleCards();
    updateNavUi();
    if (state.viewMode === "book") {
      if (stageEl) stageEl.scrollTo({ top: 0 });
      renderVisibleAroundCurrent();
      return;
    }
    var card = state.cards[target - 1];
    if (card && stageEl) {
      card.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
      renderPage(target);
    }
  }

  function setupObservers() {
    if (state.pageObserver) state.pageObserver.disconnect();
    if (state.thumbObserver) state.thumbObserver.disconnect();

    if ("IntersectionObserver" in window && stageEl) {
      state.pageObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            var p = Number(en.target.dataset.page || 0);
            if (p) renderPage(p);
          }
        });
      }, { root: stageEl, rootMargin: "550px 0px" });
      state.cards.forEach(function (c) { state.pageObserver.observe(c); });
    }

    if ("IntersectionObserver" in window && thumbsDrawer) {
      state.thumbObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            var p = Number(en.target.dataset.page || 0);
            if (p) renderThumb(p);
          }
        });
      }, { root: thumbsDrawer, rootMargin: "300px 0px" });
      state.thumbs.forEach(function (t) { state.thumbObserver.observe(t); });
    }
  }

  function updateCurrentPageOnScroll() {
    if (state.viewMode !== "scroll" || !stageEl || !state.cards.length) return;
    var sRect = stageEl.getBoundingClientRect();
    var midY = sRect.top + sRect.height * 0.35;
    var best = 1;
    var bestDist = Infinity;
    for (var i = 0; i < state.cards.length; i++) {
      var r = state.cards[i].getBoundingClientRect();
      var d = Math.abs((r.top + r.bottom) * 0.5 - midY);
      if (d < bestDist) {
        bestDist = d;
        best = i + 1;
      }
    }
    if (best !== state.currentPage) {
      state.currentPage = best;
      updateNavUi();
    }
  }

  function fallbackToNativeBrowser() {
    if (loadingEl) loadingEl.setAttribute("hidden", "");
    setViewMode("browser");
  }

  function buildCardsAndThumbs(pdf) {
    state.pdfDoc = pdf;
    state.numPages = pdf.numPages || 1;
    pagesWrap.innerHTML = "";
    if (thumbsDrawer) thumbsDrawer.innerHTML = "";
    state.cards = [];
    state.thumbs = [];
    state.renderStates = {};
    state.thumbDone = {};

    pdf.getPage(1).then(function (p1) {
      var vp1 = p1.getViewport({ scale: 1.0 });
      if (state.zoomMode === "fit") state.scale = computeFitScale(vp1.width);
      var initW = Math.round(vp1.width * state.scale);
      var initH = Math.round(vp1.height * state.scale);

      for (var i = 1; i <= state.numPages; i++) {
        var card = document.createElement("div");
        card.className = "pdf-page-card";
        card.dataset.page = String(i);
        card.style.width = initW + "px";
        card.style.height = initH + "px";

        var canvas = document.createElement("canvas");
        card.appendChild(canvas);

        var badge = document.createElement("span");
        badge.className = "pdf-page-badge";
        badge.textContent = "صفحه " + toFaDigits(i);
        card.appendChild(badge);

        pagesWrap.appendChild(card);
        state.cards.push(card);

        if (thumbsDrawer) {
          var tBtn = document.createElement("button");
          tBtn.type = "button";
          tBtn.className = "pdf-thumb-item" + (i === 1 ? " is-active" : "");
          tBtn.dataset.page = String(i);
          var tCanvas = document.createElement("canvas");
          var tNum = document.createElement("span");
          tNum.className = "pdf-thumb-num";
          tNum.textContent = "صفحه " + toFaDigits(i);
          tBtn.appendChild(tCanvas);
          tBtn.appendChild(tNum);
          (function (pg) {
            tBtn.addEventListener("click", function () {
              if (window.innerWidth <= 860 && thumbsDrawer) thumbsDrawer.setAttribute("hidden", "");
              goToPage(pg, true);
            });
          })(i);
          thumbsDrawer.appendChild(tBtn);
          state.thumbs.push(tBtn);
        }
      }

      if (loadingEl) loadingEl.setAttribute("hidden", "");
      setupObservers();
      updateVisibleCards();
      updateNavUi();
      renderVisibleAroundCurrent();
    }).catch(fallbackToNativeBrowser);
  }

  // Bind Toolbar Controls
  if (prevBtn) prevBtn.addEventListener("click", function () { goToPage(state.currentPage - getSpreadStep(), true); });
  if (nextBtn) nextBtn.addEventListener("click", function () { goToPage(state.currentPage + getSpreadStep(), true); });
  if (pageInput) {
    pageInput.addEventListener("change", function () { goToPage(pageInput.value, true); });
    pageInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") {
        ev.preventDefault();
        goToPage(pageInput.value, true);
      }
    });
  }

  if (zoomOutBtn) zoomOutBtn.addEventListener("click", function () {
    state.zoomMode = "manual";
    state.scale = Math.max(0.45, Number((state.scale - 0.15).toFixed(2)));
    recalcLayout(true);
  });
  if (zoomInBtn) zoomInBtn.addEventListener("click", function () {
    state.zoomMode = "manual";
    state.scale = Math.min(2.8, Number((state.scale + 0.15).toFixed(2)));
    recalcLayout(true);
  });
  if (zoomFitBtn) zoomFitBtn.addEventListener("click", function () {
    state.zoomMode = "fit";
    recalcLayout(true);
  });

  if (modeScrollBtn) modeScrollBtn.addEventListener("click", function () { setViewMode("scroll"); });
  if (modeBookBtn) modeBookBtn.addEventListener("click", function () { setViewMode("book"); });
  if (modeBrowserBtn) modeBrowserBtn.addEventListener("click", function () { setViewMode("browser"); });

  if (thumbsBtn && thumbsDrawer) {
    thumbsBtn.addEventListener("click", function () {
      var isHidden = thumbsDrawer.hasAttribute("hidden");
      if (isHidden) {
        if (state.viewMode === "browser") setViewMode("scroll");
        thumbsDrawer.removeAttribute("hidden");
        thumbsBtn.classList.add("is-active");
        for (var i = 1; i <= Math.min(state.numPages, 6); i++) renderThumb(i);
      } else {
        thumbsDrawer.setAttribute("hidden", "");
        thumbsBtn.classList.remove("is-active");
      }
    });
  }

  if (themeBtn) themeBtn.addEventListener("click", function () { applyTheme(state.themeIdx + 1); });

  if (fullscreenBtn) {
    fullscreenBtn.addEventListener("click", function () {
      if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
        Promise.resolve(document.documentElement.requestFullscreen()).catch(function () {});
      } else if (document.fullscreenElement && document.exitFullscreen) {
        Promise.resolve(document.exitFullscreen()).catch(function () {});
      }
    });
  }

  if (stageEl) {
    var scrollTimer = null;
    stageEl.addEventListener("scroll", function () {
      if (scrollTimer) return;
      scrollTimer = setTimeout(function () {
        scrollTimer = null;
        updateCurrentPageOnScroll();
        renderVisibleAroundCurrent();
      }, 90);
    }, { passive: true });
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      if (state.viewMode !== "browser") {
        if (pagesWrap) {
          var spread = getSpreadStep() === 2;
          pagesWrap.classList.toggle("is-spread", state.viewMode === "book" && spread);
          pagesWrap.classList.toggle("is-single", state.viewMode === "book" && !spread);
        }
        updateVisibleCards();
        if (state.zoomMode === "fit") recalcLayout(true);
      }
    }, 180);
  });

  window.addEventListener("keydown", function (ev) {
    if (state.viewMode === "browser") return;
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA")) return;
    if (ev.key === "ArrowLeft" || ev.key === "PageDown") {
      if (state.viewMode === "book" || ev.key === "ArrowLeft") {
        ev.preventDefault();
        goToPage(state.currentPage + getSpreadStep(), true);
      }
    } else if (ev.key === "ArrowRight" || ev.key === "PageUp") {
      if (state.viewMode === "book" || ev.key === "ArrowRight") {
        ev.preventDefault();
        goToPage(state.currentPage - getSpreadStep(), true);
      }
    } else if (ev.key === "+" || ev.key === "=") {
      ev.preventDefault();
      zoomInBtn && zoomInBtn.click();
    } else if (ev.key === "-") {
      ev.preventDefault();
      zoomOutBtn && zoomOutBtn.click();
    }
  });

  // Boot PDF.js Reader
  syncModeButtons();
  if (!window.pdfjsLib || !fileUrl) {
    fallbackToNativeBrowser();
    return;
  }

  window.pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;
  var loadTask = window.pdfjsLib.getDocument({
    url: fileUrl,
    withCredentials: true
  });

  loadTask.onProgress = function (prog) {
    if (!prog || !progressFillEl) return;
    if (prog.total > 0) {
      var pct = Math.min(100, Math.round((prog.loaded / prog.total) * 100));
      progressFillEl.style.width = pct + "%";
      if (loadingTextEl) loadingTextEl.textContent = "در حال بارگذاری PDF (" + toFaDigits(pct) + "٪)...";
    }
  };

  loadTask.promise.then(buildCardsAndThumbs).catch(fallbackToNativeBrowser);
})();
