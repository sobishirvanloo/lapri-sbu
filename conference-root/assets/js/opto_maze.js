/* Opto-Mouse Maze Pro — 10-Level 2.5D Optical Breadboard Game Engine */
(function () {
    "use strict";

    var root = document.getElementById("opto-maze-root");
    if (!root) return;

    var canvas = document.getElementById("opto-maze-canvas");
    if (!canvas) return;
    var ctx = canvas.getContext("2d");

    var mouseImg = new Image();
    mouseImg.src = root.dataset.mouseImg || "/assets/img/game_mous.png";

    var liveCam = document.getElementById("opto-live-cam");
    var liveImgWrap = document.getElementById("opto-live-img-wrap");
    var overlayEl = document.getElementById("opto-overlay");
    var overlayTitle = document.getElementById("opto-overlay-title");
    var overlayDesc = document.getElementById("opto-overlay-desc");
    var overlayBtn = document.getElementById("opto-overlay-btn");
    var levelBarEl = document.getElementById("opto-level-bar");
    var toolsEl = document.getElementById("opto-tools");

    var hudLevel = document.getElementById("hud-level");
    var hudTime = document.getElementById("hud-time");
    var hudPulses = document.getElementById("hud-pulses");
    var hudScore = document.getElementById("hud-score");
    var soundBtn = document.getElementById("opto-sound-btn");

    var scoreUrl = root.dataset.scoreUrl || "";
    var leaderboardUrl = root.dataset.leaderboardUrl || "";
    var canSave = root.dataset.authenticated === "1";

    // Grid constants: 14x9 breadboard cells, wide corridors (>= 2.5x mouse radius)
    var COLS = 14;
    var ROWS = 9;
    var CELL = 64;
    var PAD_X = 56;
    var PAD_TOP = 64;
    var PAD_BOT = 44;
    canvas.width = COLS * CELL + PAD_X * 2;
    canvas.height = ROWS * CELL + PAD_TOP + PAD_BOT;

    // Audio synthesizer (zero external files)
    var audioCtx = null;
    var soundOn = true;
    function playTone(freq, dur, type, gainVal) {
        if (!soundOn) return;
        try {
            if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            if (audioCtx.state === "suspended") audioCtx.resume();
            var osc = audioCtx.createOscillator();
            var g = audioCtx.createGain();
            osc.type = type || "sine";
            osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
            g.gain.setValueAtTime(gainVal || 0.06, audioCtx.currentTime);
            g.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + (dur || 0.12));
            osc.connect(g);
            g.connect(audioCtx.destination);
            osc.start();
            osc.stop(audioCtx.currentTime + (dur || 0.12));
        } catch (e) {}
    }

    if (soundBtn) {
        soundBtn.addEventListener("click", function () {
            soundOn = !soundOn;
            soundBtn.textContent = soundOn ? "🔊 صدا: روشن" : "🔇 صدا: خاموش";
        });
    }

    // 10 Progressive, 100%-Solvable Levels
    // Legend: '#' wall, '.' floor, 'S' start, 'E' exit, 'P' pressure plate, 'D' photodetector
    var LEVELS = [
        {
            id: 1,
            name: "آشنایی با فیبر نوری",
            hint: "با کلیدهای جهت‌نما یا WASD موش را به اتاقک سبز ببرید و از لیزرهای پالسی عبور کنید.",
            map: [
                "##############",
                "#S..#........#",
                "#...#..####..#",
                "#......#.....#",
                "#####..#..####",
                "#.........#..#",
                "#..#####..#..#",
                "#...........E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 5.5, y: 1, dx: 0, dy: 1 },
                { type: "pulsing", x: 6.5, y: 5, dx: 0, dy: 1, period: 2.8, duty: 0.45, phase: 0 },
                { type: "pulsing", x: 9.5, y: 6, dx: 0, dy: 1, period: 3.0, duty: 0.45, phase: 1.5 }
            ],
            plates: [],
            detectors: [],
            inventory: {}
        },
        {
            id: 2,
            name: "ریتم فوتون‌ها",
            hint: "به خط‌چین هشدار طلایی قبل از روشن شدن لیزرهای پالسی دقت کنید.",
            map: [
                "##############",
                "#S.....#.....#",
                "####...#..#..#",
                "#......#..#..#",
                "#..#####..#..#",
                "#............#",
                "#..####..###.#",
                "#.....#.....E#",
                "##############"
            ],
            lasers: [
                { type: "pulsing", x: 3.5, y: 1, dx: 0, dy: 1, period: 2.4, duty: 0.45, phase: 0 },
                { type: "pulsing", x: 6.5, y: 5, dx: 0, dy: 1, period: 2.4, duty: 0.45, phase: 1.2 },
                { type: "pulsing", x: 10.5, y: 5, dx: 0, dy: 1, period: 2.6, duty: 0.45, phase: 0.6 }
            ],
            plates: [],
            detectors: [],
            inventory: {}
        },
        {
            id: 3,
            name: "کلیدهای فشاری",
            hint: "روی کلید زرد کف زمین بروید تا دروازه لیزری خروجی موقتاً خاموش شود.",
            map: [
                "##############",
                "#S..#........#",
                "#...#..####..#",
                "#P..#........#",
                "#...######...#",
                "#............#",
                "#####...######",
                "#...........E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 11.5, y: 7, dx: 0, dy: 1, gateId: "g1" },
                { type: "pulsing", x: 7.5, y: 5, dx: 0, dy: 1, period: 2.6, duty: 0.45, phase: 0 }
            ],
            plates: [{ x: 1.5, y: 3.5, targetGate: "g1", duration: 9.0 }],
            detectors: [],
            inventory: {}
        },
        {
            id: 4,
            name: "اولین مسدودکننده",
            hint: "یک مسدودکننده پرتو انتخاب کرده و روی حفره مسیر لیزر ثابت کلیک کنید تا راه باز شود.",
            map: [
                "##############",
                "#S.....#.....#",
                "#......#.....#",
                "###.####..####",
                "#............#",
                "#..########..#",
                "#............#",
                "#......#....E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 5.5, y: 4, dx: 0, dy: 1 },
                { type: "pulsing", x: 10.5, y: 6, dx: 0, dy: 1, period: 2.5, duty: 0.45, phase: 0 }
            ],
            plates: [],
            detectors: [],
            inventory: { blocker: 1 }
        },
        {
            id: 5,
            name: "رادار لیزری",
            hint: "از پناهگاه‌های دیواری و مسدودکننده برای عبور از لیزر چرخان استفاده کنید.",
            map: [
                "##############",
                "#S..#........#",
                "#...#........#",
                "#............#",
                "#.....##.....#",
                "#............#",
                "#...#....#...#",
                "#...#....#..E#",
                "##############"
            ],
            lasers: [
                { type: "sweeping", x: 7.0, y: 4.5, angle: 0, speed: 0.95 },
                { type: "static", x: 10.5, y: 6, dx: 0, dy: 1 }
            ],
            plates: [],
            detectors: [],
            inventory: { blocker: 1 }
        },
        {
            id: 6,
            name: "بازتاب نور",
            hint: "آینه چرخان را در مسیر لیزر قرار دهید تا پرتو را به سنسور نوری (D) بتاباند و خروجی باز شود.",
            map: [
                "##############",
                "#S...........#",
                "#..####......#",
                "#.....#......#",
                "#.....#...D..#",
                "#.....#......#",
                "#..####..###.#",
                "#...........E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 7.5, y: 1, dx: 0, dy: 1 }
            ],
            plates: [],
            detectors: [{ x: 10.5, y: 4.5 }],
            inventory: { mirror: 1 }
        },
        {
            id: 7,
            name: "تقاطع دوگانه",
            hint: "از فیلتر کاهنده برای عبور امن از لیزر و از مسدودکننده برای باز کردن مسیر دوم استفاده کنید.",
            map: [
                "##############",
                "#S..#........#",
                "#P..#..####..#",
                "#............#",
                "####..####...#",
                "#............#",
                "#..#####..####",
                "#...........E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 5.5, y: 3, dx: 0, dy: 1 },
                { type: "static", x: 9.5, y: 5, dx: 0, dy: 1, gateId: "g2" },
                { type: "pulsing", x: 3.5, y: 5, dx: 0, dy: 1, period: 2.0, duty: 0.5, phase: 0 }
            ],
            plates: [{ x: 1.5, y: 2.5, targetGate: "g2", duration: 8.5 }],
            detectors: [],
            inventory: { blocker: 1, attenuator: 1 }
        },
        {
            id: 8,
            name: "معمای منشور و سنسور",
            hint: "با تقسیم‌کننده پرتو و آینه، هر دو سنسور نوری را هم‌زمان روشن کنید.",
            map: [
                "##############",
                "#S...........#",
                "#..###..###..#",
                "#............#",
                "#..D......D..#",
                "#............#",
                "#..###..###..#",
                "#...........E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 6.5, y: 1, dx: 0, dy: 1 }
            ],
            plates: [],
            detectors: [{ x: 3.5, y: 4.5 }, { x: 10.5, y: 4.5 }],
            inventory: { splitter: 1, mirror: 1 }
        },
        {
            id: 9,
            name: "دالان چرخان",
            hint: "ترکیب دو لیزر چرخان، پالسی سریع و ابزارهای اپتیکی برای رسیدن به خروجی.",
            map: [
                "##############",
                "#S..#........#",
                "#...#...##...#",
                "#............#",
                "#..##....##..#",
                "#............#",
                "#...##...#...#",
                "#........#..E#",
                "##############"
            ],
            lasers: [
                { type: "sweeping", x: 4.5, y: 3.5, angle: 0, speed: 1.1 },
                { type: "sweeping", x: 9.5, y: 5.5, angle: 1.5, speed: -1.1 },
                { type: "static", x: 11.5, y: 6, dx: 0, dy: 1 }
            ],
            plates: [],
            detectors: [],
            inventory: { blocker: 1, mirror: 1, attenuator: 1 }
        },
        {
            id: 10,
            name: "آزمون نهایی اپتوژنتیک",
            hint: "همه مهارت‌های اپتوژنتیک و اپتیکی را برای فتح آزمایشگاه نهایی ترکیب کنید!",
            map: [
                "##############",
                "#S..#........#",
                "#P..#..D.....#",
                "#............#",
                "###...##...###",
                "#............#",
                "#.....D..#...#",
                "#........#..E#",
                "##############"
            ],
            lasers: [
                { type: "static", x: 7.5, y: 1, dx: 0, dy: 1 },
                { type: "sweeping", x: 5.0, y: 5.5, angle: 0, speed: 1.0 },
                { type: "static", x: 11.5, y: 6, dx: 0, dy: 1, gateId: "g10" }
            ],
            plates: [{ x: 1.5, y: 2.5, targetGate: "g10", duration: 10.0 }],
            detectors: [{ x: 7.5, y: 2.5 }, { x: 6.5, y: 6.5 }],
            inventory: { mirror: 2, splitter: 1, blocker: 1 }
        }
    ];

    var TOOL_NAMES = {
        blocker: "مسدودکننده پرتو",
        mirror: "آینه چرخان",
        splitter: "تقسیم‌کننده پرتو",
        attenuator: "فیلتر کاهنده"
    };

    var savedState = {};
    try {
        savedState = JSON.parse(root.dataset.progress || "{}");
    } catch (e) {}

    var state = {
        levelIdx: 0,
        maxUnlocked: Math.max(1, Math.min(10, (savedState.max_level || 0) + 1)),
        totalScore: savedState.total_score || 0,
        cleared: savedState.level_scores || {},
        mouse: { x: 1.5, y: 1.5, vx: 0, vy: 0, angle: 0, stride: 0 },
        start: { x: 1.5, y: 1.5 },
        exit: { x: 12.5, y: 7.5 },
        post: { x: 0.7, y: 1.5 },
        placed: [], // {cx, cy, kind, angle}
        selectedTool: null,
        platesState: {},
        pulses: 0,
        pulseAnims: [], // {t: 0..1}
        deaths: 0,
        elapsedMs: 0,
        timeAcc: 0,
        running: false,
        paused: false,
        keys: {},
        lastTs: 0,
        beamSegments: [],
        detectorsLit: {}
    };

    function isWall(cx, cy) {
        if (cy < 0 || cy >= ROWS || cx < 0 || cx >= COLS) return true;
        return LEVELS[state.levelIdx].map[cy][cx] === "#";
    }

    function loadLevel(idx) {
        state.levelIdx = idx;
        var lvl = LEVELS[idx];
        state.placed = [];
        state.selectedTool = null;
        state.platesState = {};
        state.pulses = 0;
        state.pulseAnims = [];
        state.deaths = 0;
        state.elapsedMs = 0;
        state.timeAcc = 0;
        state.running = true;
        state.paused = false;

        for (var y = 0; y < ROWS; y++) {
            for (var x = 0; x < COLS; x++) {
                var ch = lvl.map[y][x];
                if (ch === "S") {
                    state.start = { x: x + 0.5, y: y + 0.5 };
                    state.mouse = { x: x + 0.5, y: y + 0.5, vx: 0, vy: 0, angle: 0, stride: 0 };
                    state.post = { x: x + 0.1, y: Math.max(1.2, y + 0.2) };
                } else if (ch === "E") {
                    state.exit = { x: x + 0.5, y: y + 0.5 };
                }
            }
        }
        hideOverlay();
        renderLevelButtons();
        renderToolbar();
        updateHud();
    }

    function renderLevelButtons() {
        if (!levelBarEl) return;
        levelBarEl.innerHTML = "";
        LEVELS.forEach(function (lvl, idx) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "opto-lvl-btn";
            if (idx === state.levelIdx) btn.classList.add("active");
            if (state.cleared[String(lvl.id)]) btn.classList.add("cleared");
            btn.disabled = (idx + 1) > state.maxUnlocked;
            btn.textContent = "مرحله " + lvl.id;
            btn.title = lvl.name;
            btn.addEventListener("click", function () { loadLevel(idx); });
            levelBarEl.appendChild(btn);
        });
    }

    function countPlaced(kind) {
        return state.placed.filter(function (p) { return p.kind === kind; }).length;
    }

    function renderToolbar() {
        if (!toolsEl) return;
        toolsEl.innerHTML = "";
        var lvl = LEVELS[state.levelIdx];
        var keys = Object.keys(lvl.inventory || {});
        if (keys.length === 0) {
            var info = document.createElement("span");
            info.className = "opto-pill";
            info.textContent = "💡 " + lvl.hint;
            toolsEl.appendChild(info);
            return;
        }
        keys.forEach(function (kind) {
            var maxCount = lvl.inventory[kind] || 0;
            var left = maxCount - countPlaced(kind);
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "opto-btn" + (state.selectedTool === kind ? " active" : "");
            btn.textContent = TOOL_NAMES[kind] + " (" + left + "/" + maxCount + ")";
            btn.addEventListener("click", function () {
                state.selectedTool = state.selectedTool === kind ? null : kind;
                renderToolbar();
            });
            toolsEl.appendChild(btn);
        });
        var hint = document.createElement("span");
        hint.style.fontSize = "11px";
        hint.style.color = "#475569";
        hint.textContent = "روی حفره کلیک: نصب/چرخش | راست‌کلیک: حذف";
        toolsEl.appendChild(hint);
    }

    function updateHud() {
        if (hudLevel) hudLevel.textContent = (state.levelIdx + 1) + " / 10";
        if (hudTime) hudTime.textContent = (state.elapsedMs / 1000).toFixed(1) + "s";
        if (hudPulses) hudPulses.textContent = String(state.pulses);
        if (hudScore) hudScore.textContent = String(state.totalScore);
    }

    function showOverlay(title, desc, btnText, onBtn) {
        if (!overlayEl) return;
        overlayTitle.textContent = title;
        overlayDesc.textContent = desc;
        overlayBtn.textContent = btnText;
        overlayBtn.onclick = onBtn;
        overlayEl.removeAttribute("hidden");
    }

    function hideOverlay() {
        if (overlayEl) overlayEl.setAttribute("hidden", "");
    }

    function triggerOperatorReaction(kind) {
        if (!liveCam) return;
        liveCam.classList.remove("is-pulse", "is-alert");
        void liveCam.offsetWidth;
        liveCam.classList.add(kind === "alert" ? "is-alert" : "is-pulse");
        setTimeout(function () {
            liveCam.classList.remove("is-pulse", "is-alert");
        }, kind === "alert" ? 420 : 220);
    }

    // Random operator blink
    setInterval(function () {
        if (!liveCam) return;
        liveCam.classList.add("is-blinking");
        setTimeout(function () { liveCam.classList.remove("is-blinking"); }, 130);
    }, 3800);

    function firePulse() {
        state.pulses += 1;
        state.pulseAnims.push({ t: 0 });
        triggerOperatorReaction("pulse");
        playTone(740, 0.08, "sine", 0.05);
    }

    // Keyboard controls (WASD + Arrows, English & Persian keyboards via e.code & e.key)
    var KEY_MAP = {
        KeyW: "up", ArrowUp: "up", "ص": "up",
        KeyS: "down", ArrowDown: "down", "س": "down",
        KeyA: "left", ArrowLeft: "left", "ش": "left",
        KeyD: "right", ArrowRight: "right", "ی": "right"
    };
    window.addEventListener("keydown", function (e) {
        var dir = KEY_MAP[e.code] || KEY_MAP[e.key];
        if (dir) {
            if (e.code.indexOf("Arrow") === 0) e.preventDefault();
            if (!state.keys[dir]) firePulse();
            state.keys[dir] = true;
        }
    });
    window.addEventListener("keyup", function (e) {
        var dir = KEY_MAP[e.code] || KEY_MAP[e.key];
        if (dir) state.keys[dir] = false;
    });

    // D-Pad mobile controls
    root.querySelectorAll("[data-dir]").forEach(function (btn) {
        var dir = btn.dataset.dir;
        var down = function (ev) { ev.preventDefault(); if (!state.keys[dir]) firePulse(); state.keys[dir] = true; };
        var up = function () { state.keys[dir] = false; };
        btn.addEventListener("mousedown", down);
        btn.addEventListener("touchstart", down, { passive: false });
        btn.addEventListener("mouseup", up);
        btn.addEventListener("mouseleave", up);
        btn.addEventListener("touchend", up);
    });

    // Click on breadboard holes to place / rotate / remove optical elements
    function canvasCellFromEvent(e) {
        var rect = canvas.getBoundingClientRect();
        var sx = canvas.width / rect.width;
        var sy = canvas.height / rect.height;
        var px = (e.clientX - rect.left) * sx;
        var py = (e.clientY - rect.top) * sy;
        return {
            cx: Math.floor((px - PAD_X) / CELL),
            cy: Math.floor((py - PAD_TOP) / CELL)
        };
    }

    canvas.addEventListener("contextmenu", function (e) {
        e.preventDefault();
        var cell = canvasCellFromEvent(e);
        var idx = state.placed.findIndex(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (idx >= 0) {
            state.placed.splice(idx, 1);
            playTone(320, 0.06, "triangle", 0.05);
            renderToolbar();
        }
    });

    canvas.addEventListener("click", function (e) {
        if (!state.running || state.paused) return;
        var cell = canvasCellFromEvent(e);
        if (isWall(cell.cx, cell.cy)) return;
        var existing = state.placed.find(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (existing) {
            if (existing.kind === "mirror" || existing.kind === "splitter") {
                existing.angle = (existing.angle + 45) % 180;
                playTone(520, 0.06, "triangle", 0.05);
            } else {
                state.placed = state.placed.filter(function (p) { return p !== existing; });
                playTone(320, 0.06, "triangle", 0.05);
                renderToolbar();
            }
            return;
        }
        if (!state.selectedTool) return;
        var lvl = LEVELS[state.levelIdx];
        var maxCount = (lvl.inventory && lvl.inventory[state.selectedTool]) || 0;
        if (countPlaced(state.selectedTool) >= maxCount) return;
        state.placed.push({ cx: cell.cx, cy: cell.cy, kind: state.selectedTool, angle: 45 });
        playTone(620, 0.07, "triangle", 0.06);
        renderToolbar();
    });

    // Ray-tracing for lasers (supports blockers, mirrors, splitters, attenuators, walls, detectors)
    function traceRay(ox, oy, dx, dy, safe, depth, segments, lit) {
        if (depth > 8) return;
        var step = 0.08;
        var x = ox;
        var y = oy;
        var maxSteps = 260;
        var startX = ox, startY = oy;
        var hitCell = null;

        for (var i = 1; i <= maxSteps; i++) {
            x += dx * step;
            y += dy * step;
            var cx = Math.floor(x);
            var cy = Math.floor(y);
            if (isWall(cx, cy)) {
                segments.push({ x1: startX, y1: startY, x2: x, y2: y, safe: safe });
                return;
            }
            var lvl = LEVELS[state.levelIdx];
            for (var d = 0; d < lvl.detectors.length; d++) {
                var det = lvl.detectors[d];
                if (Math.hypot(x - det.x, y - det.y) < 0.28) {
                    lit[d] = true;
                }
            }
            var key = cx + "," + cy;
            if (key !== hitCell) {
                var opt = state.placed.find(function (p) { return p.cx === cx && p.cy === cy; });
                if (opt && Math.hypot(x - (cx + 0.5), y - (cy + 0.5)) < 0.25) {
                    hitCell = key;
                    segments.push({ x1: startX, y1: startY, x2: cx + 0.5, y2: cy + 0.5, safe: safe });
                    if (opt.kind === "blocker") return;
                    if (opt.kind === "attenuator") {
                        traceRay(cx + 0.5, cy + 0.5, dx, dy, true, depth + 1, segments, lit);
                        return;
                    }
                    if (opt.kind === "mirror" || opt.kind === "splitter") {
                        var rad = opt.angle * Math.PI / 180;
                        var nx = -Math.sin(rad);
                        var ny = Math.cos(rad);
                        var dot = dx * nx + dy * ny;
                        var rdx = dx - 2 * dot * nx;
                        var rdy = dy - 2 * dot * ny;
                        var norm = Math.hypot(rdx, rdy) || 1;
                        traceRay(cx + 0.5, cy + 0.5, rdx / norm, rdy / norm, safe, depth + 1, segments, lit);
                        if (opt.kind === "splitter") {
                            traceRay(cx + 0.5, cy + 0.5, dx, dy, safe, depth + 1, segments, lit);
                        }
                        return;
                    }
                }
            }
        }
        segments.push({ x1: startX, y1: startY, x2: x, y2: y, safe: safe });
    }

    function distPointToSeg(px, py, x1, y1, x2, y2) {
        var vx = x2 - x1, vy = y2 - y1;
        var wx = px - x1, wy = py - y1;
        var c1 = wx * vx + wy * vy;
        if (c1 <= 0) return Math.hypot(px - x1, py - y1);
        var c2 = vx * vx + vy * vy;
        if (c2 <= c1) return Math.hypot(px - x2, py - y2);
        var b = c1 / c2;
        return Math.hypot(px - (x1 + b * vx), py - (y1 + b * vy));
    }

    function moveMouse(dt) {
        var ix = (state.keys.right ? 1 : 0) - (state.keys.left ? 1 : 0);
        var iy = (state.keys.down ? 1 : 0) - (state.keys.up ? 1 : 0);
        var len = Math.hypot(ix, iy);
        var speed = 3.5;
        if (len > 0) {
            ix /= len;
            iy /= len;
            state.mouse.vx += (ix * speed - state.mouse.vx) * Math.min(1, dt * 14);
            state.mouse.vy += (iy * speed - state.mouse.vy) * Math.min(1, dt * 14);
            state.mouse.stride += dt * 14;
            var targetAng = Math.atan2(state.mouse.vy, state.mouse.vx);
            var diff = targetAng - state.mouse.angle;
            while (diff > Math.PI) diff -= Math.PI * 2;
            while (diff < -Math.PI) diff += Math.PI * 2;
            state.mouse.angle += diff * Math.min(1, dt * 14);
        } else {
            state.mouse.vx *= Math.max(0, 1 - dt * 14);
            state.mouse.vy *= Math.max(0, 1 - dt * 14);
        }

        // Independent X/Z sliding collision
        var r = 0.28;
        var nx = state.mouse.x + state.mouse.vx * dt;
        if (!collidesWall(nx, state.mouse.y, r)) state.mouse.x = nx;
        var ny = state.mouse.y + state.mouse.vy * dt;
        if (!collidesWall(state.mouse.x, ny, r)) state.mouse.y = ny;

        // Operator live tracking of mouse position
        if (liveImgWrap) {
            var tx = ((state.mouse.x / COLS) - 0.5) * 10;
            var ty = ((state.mouse.y / ROWS) - 0.5) * 6;
            liveImgWrap.style.transform = "translate(" + tx.toFixed(1) + "px, " + ty.toFixed(1) + "px) rotate(" + (tx * 0.35).toFixed(2) + "deg)";
        }
    }

    function collidesWall(x, y, r) {
        var checks = [[x - r, y - r], [x + r, y - r], [x - r, y + r], [x + r, y + r]];
        for (var i = 0; i < checks.length; i++) {
            if (isWall(Math.floor(checks[i][0]), Math.floor(checks[i][1]))) return true;
        }
        return false;
    }

    function submitScore(lvl) {
        var payload = {
            level: lvl.id,
            time_ms: Math.max(800, Math.round(state.elapsedMs)),
            pulses: Math.max(1, state.pulses),
            deaths: state.deaths,
            optical_saved: state.placed.length < Object.values(lvl.inventory || {}).reduce(function (a, b) { return a + b; }, 0)
        };
        if (!canSave || !scoreUrl) {
            var localScore = 1000 * lvl.id;
            state.cleared[String(lvl.id)] = Math.max(state.cleared[String(lvl.id)] || 0, localScore);
            state.totalScore = Object.values(state.cleared).reduce(function (a, b) { return a + b; }, 0);
            state.maxUnlocked = Math.min(10, Math.max(state.maxUnlocked, lvl.id + 1));
            renderLevelButtons();
            updateHud();
            return;
        }
        var csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";
        fetch(scoreUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
            body: JSON.stringify(payload)
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data || !data.ok) return;
                state.totalScore = data.total_score;
                state.cleared[String(lvl.id)] = Math.max(state.cleared[String(lvl.id)] || 0, data.level_score);
                state.maxUnlocked = Math.min(10, Math.max(state.maxUnlocked, lvl.id + 1));
                renderLevelButtons();
                updateHud();
                renderLeaderboard(data);
            })
            .catch(function () {});
    }

    function renderLeaderboard(data) {
        var top3El = document.getElementById("opto-top3-grid");
        var boardBody = document.getElementById("opto-board-body");
        if (top3El && data.top3) {
            var medals = ["🥇", "🥈", "🥉"];
            top3El.innerHTML = [0, 1, 2].map(function (i) {
                var row = data.top3[i];
                return '<div class="rounded-2xl bg-[#000814]/80 border border-[#38BDF8]/35 p-4 text-center">' +
                    '<div class="text-2xl mb-1">' + medals[i] + '</div>' +
                    '<div class="font-extrabold text-sm text-white">' + (row ? escapeHtml(row.name) : "—") + '</div>' +
                    '<div class="text-xs text-[#FFD60A] font-bold mt-1">' + (row ? (row.total_score + " امتیاز · مرحله " + row.max_level) : "در انتظار رکورد") + '</div>' +
                    '</div>';
            }).join("");
        }
        if (boardBody && data.leaderboard) {
            boardBody.innerHTML = data.leaderboard.slice(0, 20).map(function (row) {
                return '<tr class="border-b border-[#003566]/60">' +
                    '<td class="py-2 px-3 font-extrabold text-[#FFD60A]">' + row.rank + '</td>' +
                    '<td class="py-2 px-3 text-white font-bold">' + escapeHtml(row.name) + '</td>' +
                    '<td class="py-2 px-3 text-[#38BDF8] font-bold">' + row.max_level + '</td>' +
                    '<td class="py-2 px-3 text-[#10B981] font-extrabold">' + row.total_score + '</td>' +
                    '</tr>';
            }).join("");
        }
    }

    function escapeHtml(s) {
        var d = document.createElement("div");
        d.textContent = s;
        return d.innerHTML;
    }

    function refreshLeaderboard() {
        if (!leaderboardUrl) return;
        fetch(leaderboardUrl, { credentials: "same-origin" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) { if (data) renderLeaderboard(data); })
            .catch(function () {});
    }

    function update(dt) {
        if (!state.running || state.paused) return;
        state.elapsedMs += dt * 1000;
        state.timeAcc += dt;

        // Pressure plate timers
        var lvl = LEVELS[state.levelIdx];
        lvl.plates.forEach(function (pl) {
            if (Math.hypot(state.mouse.x - pl.x, state.mouse.y - pl.y) < 0.45) {
                if (!state.platesState[pl.targetGate]) playTone(880, 0.1, "sine", 0.06);
                state.platesState[pl.targetGate] = pl.duration;
            } else if (state.platesState[pl.targetGate] > 0) {
                state.platesState[pl.targetGate] = Math.max(0, state.platesState[pl.targetGate] - dt);
            }
        });

        moveMouse(dt);

        // Pulse animations along fiber
        for (var p = state.pulseAnims.length - 1; p >= 0; p--) {
            state.pulseAnims[p].t += dt * 3.4;
            if (state.pulseAnims[p].t > 1) state.pulseAnims.splice(p, 1);
        }

        // Lasers & Ray-tracing
        var segments = [];
        var lit = {};
        lvl.lasers.forEach(function (ls) {
            if (ls.gateId && state.platesState[ls.gateId] > 0) return;
            var active = true;
            var warning = false;
            var dx = ls.dx || 0, dy = ls.dy || 1;
            if (ls.type === "pulsing") {
                var cyc = (state.timeAcc + (ls.phase || 0)) % ls.period;
                var onEnd = ls.period * ls.duty;
                active = cyc < onEnd;
                warning = !active && cyc > ls.period - 0.55;
            } else if (ls.type === "sweeping") {
                var ang = (ls.angle || 0) + state.timeAcc * (ls.speed || 1);
                dx = Math.cos(ang);
                dy = Math.sin(ang);
            }
            if (active) {
                traceRay(ls.x, ls.y, dx, dy, false, 0, segments, lit);
            } else if (warning) {
                segments.push({ x1: ls.x, y1: ls.y, x2: ls.x + dx * 6, y2: ls.y + dy * 6, warning: true });
            }
        });
        state.beamSegments = segments;
        state.detectorsLit = lit;

        // Check laser hit
        for (var s = 0; s < segments.length; s++) {
            var seg = segments[s];
            if (seg.warning || seg.safe) continue;
            if (distPointToSeg(state.mouse.x, state.mouse.y, seg.x1, seg.y1, seg.x2, seg.y2) < 0.22) {
                state.deaths += 1;
                triggerOperatorReaction("alert");
                playTone(180, 0.22, "sawtooth", 0.08);
                state.mouse.x = state.start.x;
                state.mouse.y = state.start.y;
                state.mouse.vx = 0;
                state.mouse.vy = 0;
                break;
            }
        }

        // Check exit unlocked & reached
        var allDetectorsLit = lvl.detectors.every(function (_, idx) { return !!lit[idx]; });
        if (allDetectorsLit && Math.hypot(state.mouse.x - state.exit.x, state.mouse.y - state.exit.y) < 0.48) {
            state.paused = true;
            playTone(523, 0.12, "sine", 0.07);
            setTimeout(function () { playTone(659, 0.12, "sine", 0.07); }, 100);
            setTimeout(function () { playTone(784, 0.22, "sine", 0.08); }, 200);
            submitScore(lvl);
            var hasNext = state.levelIdx + 1 < LEVELS.length;
            showOverlay(
                "مرحله " + lvl.id + " با موفقیت تکمیل شد!",
                "زمان: " + (state.elapsedMs / 1000).toFixed(1) + " ثانیه · پالس‌ها: " + state.pulses,
                hasNext ? "مرحله بعدی ←" : "شروع مجدد از مرحله ۱",
                function () { loadLevel(hasNext ? state.levelIdx + 1 : 0); }
            );
        }
        updateHud();
    }

    function draw() {
        var lvl = LEVELS[state.levelIdx];
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        // Studio white background
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        // 4 Pneumatic anti-vibration legs
        var legPos = [
            [PAD_X + 24, PAD_TOP + ROWS * CELL + 6],
            [PAD_X + COLS * CELL - 56, PAD_TOP + ROWS * CELL + 6]
        ];
        legPos.forEach(function (lp) {
            ctx.fillStyle = "#334155";
            ctx.fillRect(lp[0], lp[1], 32, 26);
            ctx.fillStyle = "#94a3b8";
            ctx.fillRect(lp[0] + 6, lp[1] + 22, 20, 6);
        });

        // Optical Breadboard Table outer metallic rim + glowing cyan strip
        ctx.fillStyle = "#0f172a";
        roundRect(ctx, PAD_X - 14, PAD_TOP - 14, COLS * CELL + 28, ROWS * CELL + 28, 18, true);
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 3;
        roundRect(ctx, PAD_X - 10, PAD_TOP - 10, COLS * CELL + 20, ROWS * CELL + 20, 14, false);

        // Brushed steel table surface
        var grad = ctx.createLinearGradient(PAD_X, PAD_TOP, PAD_X + COLS * CELL, PAD_TOP + ROWS * CELL);
        grad.addColorStop(0, "#1e293b");
        grad.addColorStop(0.5, "#334155");
        grad.addColorStop(1, "#1e293b");
        ctx.fillStyle = grad;
        ctx.fillRect(PAD_X, PAD_TOP, COLS * CELL, ROWS * CELL);

        // M6 threaded hole grid + walls + floor
        for (var y = 0; y < ROWS; y++) {
            for (var x = 0; x < COLS; x++) {
                var px = PAD_X + x * CELL;
                var py = PAD_TOP + y * CELL;
                if (lvl.map[y][x] === "#") {
                    ctx.fillStyle = "#001d3d";
                    ctx.fillRect(px + 2, py + 2, CELL - 4, CELL - 4);
                    ctx.strokeStyle = "#38bdf8";
                    ctx.lineWidth = 1;
                    ctx.strokeRect(px + 3, py + 3, CELL - 6, CELL - 6);
                } else {
                    ctx.fillStyle = "rgba(148, 163, 184, 0.35)";
                    ctx.beginPath();
                    ctx.arc(px + CELL / 2, py + CELL / 2, 3, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
        }

        // Pressure plates
        lvl.plates.forEach(function (pl) {
            var px = PAD_X + pl.x * CELL;
            var py = PAD_TOP + pl.y * CELL;
            var rem = state.platesState[pl.targetGate] || 0;
            ctx.fillStyle = rem > 0 ? "#10b981" : "#ffd60a";
            roundRect(ctx, px - 18, py - 18, 36, 36, 8, true);
            if (rem > 0) {
                ctx.fillStyle = "#000814";
                ctx.font = "bold 11px Vazirmatn";
                ctx.textAlign = "center";
                ctx.fillText(rem.toFixed(1), px, py + 4);
            }
        });

        // Photodetectors
        lvl.detectors.forEach(function (det, idx) {
            var px = PAD_X + det.x * CELL;
            var py = PAD_TOP + det.y * CELL;
            var on = !!state.detectorsLit[idx];
            ctx.fillStyle = on ? "#10b981" : "#475569";
            ctx.beginPath();
            ctx.arc(px, py, 16, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = on ? "#a7f3d0" : "#ffd60a";
            ctx.lineWidth = 2.5;
            ctx.stroke();
        });

        // Exit Chamber (#10B981)
        var exitUnlocked = lvl.detectors.every(function (_, idx) { return !!state.detectorsLit[idx]; });
        var ex = PAD_X + state.exit.x * CELL;
        var ey = PAD_TOP + state.exit.y * CELL;
        ctx.fillStyle = exitUnlocked ? "rgba(16, 185, 129, 0.28)" : "rgba(239, 68, 68, 0.2)";
        roundRect(ctx, ex - 24, ey - 24, 48, 48, 12, true);
        ctx.strokeStyle = exitUnlocked ? "#10b981" : "#ef4444";
        ctx.lineWidth = 3;
        roundRect(ctx, ex - 24, ey - 24, 48, 48, 12, false);

        // Placed optical elements
        state.placed.forEach(function (opt) {
            var px = PAD_X + (opt.cx + 0.5) * CELL;
            var py = PAD_TOP + (opt.cy + 0.5) * CELL;
            ctx.save();
            ctx.translate(px, py);
            if (opt.kind === "blocker") {
                ctx.fillStyle = "#0f172a";
                ctx.strokeStyle = "#94a3b8";
                ctx.lineWidth = 2;
                roundRect(ctx, -14, -14, 28, 28, 6, true);
                ctx.strokeRect(-14, -14, 28, 28);
            } else if (opt.kind === "attenuator") {
                ctx.fillStyle = "rgba(56, 189, 248, 0.45)";
                ctx.strokeStyle = "#38bdf8";
                ctx.lineWidth = 2;
                roundRect(ctx, -14, -14, 28, 28, 6, true);
                ctx.strokeRect(-14, -14, 28, 28);
            } else {
                ctx.rotate(opt.angle * Math.PI / 180);
                ctx.fillStyle = opt.kind === "splitter" ? "#38bdf8" : "#e2e8f0";
                ctx.fillRect(-18, -4, 36, 8);
            }
            ctx.restore();
        });

        // Laser emitters & beams
        state.beamSegments.forEach(function (seg) {
            ctx.save();
            ctx.beginPath();
            ctx.moveTo(PAD_X + seg.x1 * CELL, PAD_TOP + seg.y1 * CELL);
            ctx.lineTo(PAD_X + seg.x2 * CELL, PAD_TOP + seg.y2 * CELL);
            if (seg.warning) {
                ctx.setLineDash([7, 6]);
                ctx.strokeStyle = "#ffd60a";
                ctx.lineWidth = 2.5;
            } else if (seg.safe) {
                ctx.strokeStyle = "#38bdf8";
                ctx.lineWidth = 4;
            } else {
                ctx.shadowColor = "#ef4444";
                ctx.shadowBlur = 12;
                ctx.strokeStyle = "#ff4d6d";
                ctx.lineWidth = 4;
            }
            ctx.stroke();
            ctx.restore();
        });

        // Mouse sprite + live optical fiber + golden pulses
        var mx = PAD_X + state.mouse.x * CELL;
        var my = PAD_TOP + state.mouse.y * CELL;
        var fx = PAD_X + state.post.x * CELL;
        var fy = PAD_TOP + state.post.y * CELL - 24;

        // Fiber launch post
        ctx.fillStyle = "#38bdf8";
        ctx.beginPath();
        ctx.arc(fx, fy, 8, 0, Math.PI * 2);
        ctx.fill();

        // Flexible Bezier cyan optical fiber from post to mouse head implant
        var ctrlX = (fx + mx) / 2;
        var ctrlY = Math.min(fy, my) - 55;
        ctx.save();
        ctx.strokeStyle = "#38bdf8";
        ctx.shadowColor = "#38bdf8";
        ctx.shadowBlur = 10;
        ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.moveTo(fx, fy);
        ctx.quadraticCurveTo(ctrlX, ctrlY, mx, my - 8);
        ctx.stroke();

        // Golden light pulses traveling along fiber
        state.pulseAnims.forEach(function (pa) {
            var t = pa.t;
            var px = (1 - t) * (1 - t) * fx + 2 * (1 - t) * t * ctrlX + t * t * mx;
            var py = (1 - t) * (1 - t) * fy + 2 * (1 - t) * t * ctrlY + t * t * (my - 8);
            ctx.fillStyle = "#ffd60a";
            ctx.shadowColor = "#ffd60a";
            ctx.shadowBlur = 14;
            ctx.beginPath();
            ctx.arc(px, py, 6, 0, Math.PI * 2);
            ctx.fill();
            if (t > 0.85) {
                ctx.strokeStyle = "rgba(255, 214, 10, " + (1 - t) * 5 + ")";
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.arc(mx, my - 6, 18 * (t - 0.8) * 5, 0, Math.PI * 2);
                ctx.stroke();
            }
        });
        ctx.restore();

        // Mouse sprite (with smooth idle breathing & movement stride bob)
        var bob = Math.sin(state.timeAcc * 4) * 1.5 + Math.sin(state.mouse.stride) * 2.5;
        ctx.save();
        ctx.translate(mx, my + bob);
        ctx.fillStyle = "rgba(0,0,0,0.35)";
        ctx.beginPath();
        ctx.ellipse(0, 14, 18, 7, 0, 0, Math.PI * 2);
        ctx.fill();
        if (Math.cos(state.mouse.angle) < 0) ctx.scale(-1, 1);
        ctx.rotate(Math.sin(state.mouse.angle) * 0.12);
        if (mouseImg.complete && mouseImg.naturalWidth > 0) {
            ctx.drawImage(mouseImg, -26, -26, 52, 52);
        } else {
            ctx.fillStyle = "#f8fafc";
            ctx.beginPath();
            ctx.arc(0, 0, 14, 0, Math.PI * 2);
            ctx.fill();
        }
        ctx.restore();
    }

    function roundRect(c, x, y, w, h, r, fill) {
        c.beginPath();
        c.moveTo(x + r, y);
        c.arcTo(x + w, y, x + w, y + h, r);
        c.arcTo(x + w, y + h, x, y + h, r);
        c.arcTo(x, y + h, x, y, r);
        c.arcTo(x, y, x + w, y, r);
        c.closePath();
        if (fill) c.fill(); else c.stroke();
    }

    function loop(ts) {
        if (!state.lastTs) state.lastTs = ts;
        var dt = Math.min(0.05, (ts - state.lastTs) / 1000);
        state.lastTs = ts;
        update(dt);
        draw();
        requestAnimationFrame(loop);
    }

    loadLevel(0);
    refreshLeaderboard();
    setInterval(refreshLeaderboard, 12000);
    requestAnimationFrame(loop);
})();
