/* Opto-Mouse Maze Pro 3D — MSc Optics & Photonics Engine */
(function () {
    "use strict";

    var root = document.getElementById("opto-maze-root");
    var canvas = document.getElementById("opto-maze-canvas");
    if (!root || !canvas || typeof window.THREE === "undefined") return;

    var THREE = window.THREE;

    var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    var liveCam = document.getElementById("opto-live-cam");
    var liveImgWrap = document.getElementById("opto-live-img-wrap");
    var liveCaption = document.getElementById("opto-live-caption");
    var pupilEls = root.querySelectorAll(".opto-eye-pupil");
    var mouseCard = document.getElementById("opto-mouse-card");
    var mouseStateEl = document.getElementById("opto-mouse-state");
    var briefingEl = document.getElementById("opto-briefing");
    var briefTitleEl = document.getElementById("opto-brief-title");
    var briefMultEl = document.getElementById("opto-brief-mult");
    var briefAttemptEl = document.getElementById("opto-brief-attempt");
    var briefSpecsEl = document.getElementById("opto-brief-specs");
    var briefWarnEl = document.getElementById("opto-brief-warning");
    var briefStartBtn = document.getElementById("opto-brief-start-btn");
    var briefReplayBtn = document.getElementById("opto-brief-replay-btn");
    var replayBarEl = document.getElementById("opto-replay-bar");
    var replayLabelEl = document.getElementById("opto-replay-label");
    var replayExitBtn = document.getElementById("opto-replay-exit-btn");
    var overlayEl = document.getElementById("opto-overlay");
    var overlayTitle = document.getElementById("opto-overlay-title");
    var overlayBadgesEl = document.getElementById("opto-overlay-badges");
    var overlayDesc = document.getElementById("opto-overlay-desc");
    var overlayBtn = document.getElementById("opto-overlay-btn");
    var shareReportBtn = document.getElementById("opto-share-report-btn");
    var openReportBtn = document.getElementById("opto-report-open-btn");
    var tableReplayBtn = document.getElementById("opto-table-replay-btn");
    var reportModalEl = document.getElementById("opto-report-modal");
    var reportImgEl = document.getElementById("opto-report-img");
    var reportDlEl = document.getElementById("opto-report-download");
    var reportShareNativeBtn = document.getElementById("opto-report-share");
    var reportCloseBtn = document.getElementById("opto-report-close");
    var levelBarEl = document.getElementById("opto-level-bar");
    var toolsEl = document.getElementById("opto-tools");
    var toolActionsEl = document.getElementById("opto-tool-actions");
    var economyBadgeEl = document.getElementById("opto-economy-badge");
    var levelHintEl = document.getElementById("opto-level-hint");

    var hudLevel = document.getElementById("hud-level");
    var hudAttempt = document.getElementById("hud-attempt");
    var hudAttemptPill = document.getElementById("hud-attempt-pill");
    var hudTime = document.getElementById("hud-time");
    var hudHeat = document.getElementById("hud-heat");
    var hudHeatMeter = document.getElementById("hud-heat-meter");
    var hudHeatPill = document.getElementById("hud-heat-pill");
    var hudDetectors = document.getElementById("hud-detectors");
    var hudPulses = document.getElementById("hud-pulses");
    var hudErrors = document.getElementById("hud-errors");
    var hudErrorsPill = document.getElementById("hud-errors-pill");
    var hudElements = document.getElementById("hud-elements");
    var hudScore = document.getElementById("hud-score");
    var hudIrPill = document.getElementById("hud-ir-pill");
    var hudGatePill = document.getElementById("hud-gate-pill");
    var hudGate = document.getElementById("hud-gate");

    var fullScreenBtn = document.getElementById("opto-fullscreen-btn");
    var canvasFsBtn = document.getElementById("opto-canvas-fullscreen");
    var fullFrameBtns = root.querySelectorAll("[data-fullframe-toggle]");
    var pauseBtn = document.getElementById("opto-pause-btn");
    var exitBtn = document.getElementById("opto-exit-btn");
    var pauseOverlayEl = document.getElementById("opto-pause-overlay");
    var resumeBtn = document.getElementById("opto-resume-btn");
    var pauseRestartBtn = document.getElementById("opto-pause-restart-btn");
    var pauseExitBtn = document.getElementById("opto-pause-exit-btn");
    var restartBtn = document.getElementById("opto-restart-btn");
    var soundBtn = document.getElementById("opto-sound-btn");
    var camResetBtn = document.getElementById("opto-cam-reset");
    var zoomInBtn = document.getElementById("opto-zoom-in");
    var zoomOutBtn = document.getElementById("opto-zoom-out");

    var startUrl = root.dataset.startUrl || "";
    var pauseUrl = root.dataset.pauseUrl || "";
    var scoreUrl = root.dataset.scoreUrl || "";
    var leaderboardUrl = root.dataset.leaderboardUrl || "";
    var replayUrlTpl = root.dataset.replayUrlTpl || "";
    var exitUrl = root.dataset.exitUrl || "/quantum-yalda/#optical-chess-section";
    var wsPath = root.dataset.wsUrl || "/ws/opto-maze/";
    var wsConnected = false;
    var canSave = root.dataset.authenticated === "1";
    if (!canSave) return;

    var COLS = 16;
    var ROWS = 10;
    var OFFICIAL_ATTEMPTS = 2;

    function toWorldX(gx) { return gx - COLS / 2; }
    function toWorldZ(gy) { return gy - ROWS / 2; }

    function getCsrfToken() {
        if (root.dataset.csrf && root.dataset.csrf !== "NOTPROVIDED") return root.dataset.csrf;
        var m = document.cookie.match(/csrftoken=([^;]+)/);
        return m ? m[1] : "";
    }

    // -----------------------------------------------------------------------
    // Synthesized Lab Web Audio SFX
    // -----------------------------------------------------------------------
    var audioCtx = null;
    var soundOn = true;
    function playTone(freq, dur, type, gainVal, endFreq) {
        if (!soundOn) return;
        try {
            if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            if (audioCtx.state === "suspended") audioCtx.resume();
            var now = audioCtx.currentTime;
            var osc = audioCtx.createOscillator();
            var g = audioCtx.createGain();
            osc.type = type || "sine";
            osc.frequency.setValueAtTime(freq, now);
            if (endFreq) osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), now + (dur || 0.12));
            g.gain.setValueAtTime(gainVal || 0.05, now);
            g.gain.exponentialRampToValueAtTime(0.001, now + (dur || 0.12));
            osc.connect(g);
            g.connect(audioCtx.destination);
            osc.start();
            osc.stop(now + (dur || 0.12));
        } catch (e) {}
    }

    var sfx = {
        pulse: function () { playTone(760, 0.07, "sine", 0.045, 1140); },
        snap: function () { playTone(310, 0.06, "triangle", 0.06, 520); },
        rotate: function () { playTone(640, 0.045, "triangle", 0.04, 720); },
        remove: function () { playTone(280, 0.06, "triangle", 0.04, 180); },
        overheatWarn: function () { playTone(540, 0.06, "square", 0.025, 480); },
        overheatTrip: function () { playTone(460, 0.28, "sawtooth", 0.065, 140); },
        overloadTick: function () { playTone(980, 0.04, "square", 0.035); },
        burnout: function () {
            playTone(230, 0.32, "sawtooth", 0.08, 120);
            setTimeout(function () { playTone(340, 0.24, "square", 0.05, 150); }, 70);
        },
        laserHit: function () { playTone(185, 0.20, "sawtooth", 0.075, 90); },
        detLock: function () { playTone(587, 0.09, "sine", 0.055, 880); },
        plate: function () { playTone(880, 0.10, "sine", 0.055, 1040); },
        win: function () {
            playTone(523, 0.11, "sine", 0.06);
            setTimeout(function () { playTone(659, 0.11, "sine", 0.06); }, 95);
            setTimeout(function () { playTone(784, 0.14, "sine", 0.07); }, 190);
            setTimeout(function () { playTone(1046, 0.22, "sine", 0.07); }, 290);
        }
    };

    if (soundBtn) {
        soundBtn.addEventListener("click", function () {
            soundOn = !soundOn;
            soundBtn.textContent = soundOn ? "🔊 صدا: روشن" : "🔇 صدا: خاموش";
        });
    }

    // -----------------------------------------------------------------------
    // 10 Strictly Verified MSc Levels (Solvers + Anti-Cheese + Zero-Gap)
    // -----------------------------------------------------------------------
    var LEVELS = [
  {
    "id": 1,
    "mult": 1.0,
    "name": "پالس نخست",
    "hint": "نمای کلی محیط آزمایشگاه — بدون راهنما",
    "map": [
      "################",
      "#S......#......#",
      "#.####..#..###.#",
      "#..........#...#",
      "####..######...#",
      "#..............#",
      "#.###.####.###.#",
      "#...#........#.#",
      "#.............E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 3.5,
        "y": 4.5,
        "dx": 0,
        "dy": 1,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 7.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "period": 2.2,
        "duty": 0.45,
        "phase": 0.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 11.5,
        "y": 8.5,
        "dx": 0,
        "dy": -1,
        "period": 2.0,
        "duty": 0.45,
        "phase": 1.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [],
    "inventory": {}
  },
  {
    "id": 2,
    "mult": 1.2,
    "name": "ریتم فوتون‌ها",
    "hint": "پالس‌های متناوب و مدیریت دمای منبع لیزر",
    "map": [
      "################",
      "#S..#..........#",
      "#...#..######..#",
      "#......#.......#",
      "#####..#..####.#",
      "#.........#....#",
      "#.#######.#.##.#",
      "#.........#....#",
      "#..#####......E#",
      "################"
    ],
    "lasers": [
      {
        "type": "pulsing",
        "x": 5.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "period": 1.8,
        "duty": 0.5,
        "phase": 0.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 14.5,
        "y": 3.5,
        "dx": -1,
        "dy": 0,
        "period": 1.7,
        "duty": 0.5,
        "phase": 0.85,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 8.5,
        "y": 6.5,
        "dx": 0,
        "dy": 1,
        "period": 1.6,
        "duty": 0.52,
        "phase": 0.4,
        "power": 60,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [],
    "inventory": {}
  },
  {
    "id": 3,
    "mult": 1.4,
    "name": "کلید ریسکی",
    "hint": "شاخه فرعی و کلید فشار زمانی",
    "map": [
      "################",
      "#S....#.......P#",
      "#.###.#..#####.#",
      "#.....#........#",
      "#####.########.#",
      "#..............#",
      "#..####.#####..#",
      "#..#.........#.#",
      "#.............E#",
      "################"
    ],
    "lasers": [
      {
        "type": "pulsing",
        "x": 9.5,
        "y": 3.5,
        "dx": 0,
        "dy": -1,
        "period": 1.7,
        "duty": 0.48,
        "phase": 0.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 12.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "period": 1.7,
        "duty": 0.48,
        "phase": 0.8,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "static",
        "x": 12.5,
        "y": 8.5,
        "dx": 1,
        "dy": 0,
        "gateId": "g3",
        "power": 80,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [
      {
        "x": 14.5,
        "y": 1.5,
        "targetGate": "g3",
        "duration": 6.5
      }
    ],
    "detectors": [],
    "inventory": {}
  },
  {
    "id": 4,
    "mult": 1.6,
    "name": "انحراف پرتو",
    "hint": "پرتوی مسدودکننده عرض راهرو — ۱× آینه دقیق",
    "map": [
      "################",
      "#S....#........#",
      "#.##..#..####..#",
      "#..............#",
      "#######.########",
      "#..............#",
      "#..####..####..#",
      "#..............#",
      "#.....####....E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 14.5,
        "y": 3.5,
        "dx": -1,
        "dy": 0,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 11.5,
        "y": 6.5,
        "dx": 0,
        "dy": 1,
        "period": 1.55,
        "duty": 0.5,
        "phase": 0.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [],
    "inventory": {
      "mirror": 1
    }
  },
  {
    "id": 5,
    "mult": 1.9,
    "name": "رادار و قفل نوری",
    "hint": "لیزر چرخان + فتودتکتور قفل (۵۰ mW)",
    "map": [
      "################",
      "#S.............#",
      "#.####..##.#...#",
      "#....#.......D.#",
      "###..####.######",
      "#..............#",
      "#..###...###...#",
      "#........#.....#",
      "#.............E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 10.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "power": 50,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "sweeping",
        "x": 6.5,
        "y": 5.5,
        "angle": 0.3,
        "speed": 1.45,
        "power": 70,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 13.5,
        "y": 3.5,
        "targetPower": 50,
        "tolPower": 5,
        "wl": 635,
        "label": "Target: 50 ± 5 mW"
      }
    ],
    "inventory": {
      "mirror": 1
    }
  },
  {
    "id": 6,
    "mult": 2.3,
    "name": "قانون شکست اسنل",
    "hint": "P₀ = 60 mW · λ = 635 nm · n₁ = 1.0, n₂ = 1.5",
    "map": [
      "################",
      "#S.............#",
      "#.####......#.D#",
      "#..............#",
      "#..###....#....#",
      "#..............#",
      "#..##..#####...#",
      "#..##..#.......#",
      "#.............E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 9.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 5.5,
        "y": 5.5,
        "dx": 0,
        "dy": 1,
        "period": 1.3,
        "duty": 0.56,
        "phase": 0.0,
        "power": 60,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 11.5,
        "y": 8.5,
        "dx": 0,
        "dy": -1,
        "period": 1.25,
        "duty": 0.58,
        "phase": 0.6,
        "power": 60,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 14.5,
        "y": 2.5,
        "targetPower": 60,
        "tolPower": 6,
        "wl": 635,
        "label": "Target: 60 ± 6 mW"
      }
    ],
    "riskZone": { "x1": 12, "y1": 6, "x2": 14, "y2": 7 },
    "inventory": {
      "prism": 1,
      "mirror": 1
    }
  },
  {
    "id": 7,
    "mult": 2.7,
    "name": "تضعیف دقیق (چگالی نوری OD)",
    "hint": "P₀ = 100 mW · λ = 635 nm · فیلترهای OD = 0.3, 0.5, 1.0",
    "map": [
      "################",
      "#S....#..D.....#",
      "#.##..#........#",
      "#.#........###.#",
      "#.###.####.###.#",
      "#..............#",
      "#..###...###...#",
      "#..............#",
      "#..#####......E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 2.5,
        "y": 3.5,
        "dx": 1,
        "dy": 0,
        "power": 100,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "rail",
        "x": 5.5,
        "y": 5.5,
        "x2": 13.5,
        "y2": 5.5,
        "dx": 0,
        "dy": 1,
        "speed": 1.3,
        "power": 80,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 14.5,
        "y": 7.5,
        "dx": -1,
        "dy": 0,
        "period": 1.3,
        "duty": 0.55,
        "phase": 0.2,
        "power": 70,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 9.5,
        "y": 1.5,
        "targetPower": 16,
        "tolPower": 2,
        "wl": 635,
        "label": "Target: 16 ± 2 mW"
      }
    ],
    "riskZone": { "x1": 6, "y1": 6, "x2": 8, "y2": 6 },
    "inventory": {
      "nd_03": 1,
      "nd_05": 1,
      "nd_10": 1,
      "mirror": 1
    }
  },
  {
    "id": 8,
    "mult": 3.1,
    "name": "قانون مالوس و دوگانگی پرتو",
    "hint": "P₀ = 80 mW · λ = 635 nm · قطبش ۰°",
    "map": [
      "################",
      "#S..#..........#",
      "#...#..........#",
      "#..........D...#",
      "#.###.########.#",
      "#..............#",
      "#.......D......#",
      "#..###...#####.#",
      "#.............E#",
      "################"
    ],
    "lasers": [
      {
        "type": "static",
        "x": 5.5,
        "y": 1.5,
        "dx": 0,
        "dy": 1,
        "power": 80,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "sweeping",
        "x": 11.5,
        "y": 5.5,
        "angle": 0.4,
        "speed": 1.6,
        "power": 70,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 6.5,
        "y": 8.5,
        "dx": 0,
        "dy": -1,
        "period": 1.2,
        "duty": 0.58,
        "phase": 0.0,
        "power": 70,
        "wl": 635,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 11.5,
        "y": 3.5,
        "targetPower": 30,
        "tolPower": 2,
        "wl": 635,
        "label": "Target: 30 ± 2 mW"
      },
      {
        "x": 8.5,
        "y": 6.5,
        "targetPower": 40,
        "tolPower": 3,
        "wl": 635,
        "label": "Target: 40 ± 3 mW"
      }
    ],
    "riskZone": { "x1": 11, "y1": 5, "x2": 14, "y2": 6 },
    "inventory": {
      "splitter": 1,
      "polarizer": 1,
      "mirror": 1
    }
  },
  {
    "id": 9,
    "mult": 3.5,
    "name": "تفکیک طول موج و کانون عدسی",
    "hint": "λ₁ = 635 nm (۶۰ mW) + λ₂ = 532 nm (۶۰ mW) + 1064nm IR · f = 4 M6",
    "map": [
      "################",
      "#S.#...........#",
      "#..#..........D#",
      "#..#...........#",
      "#..#..######...#",
      "#..............#",
      "#.####..#####..#",
      "#..............#",
      "#....#####....E#",
      "################"
    ],
    "lasers": [
      {
        "type": "dual",
        "x": 4.5,
        "y": 2.5,
        "dx": 1,
        "dy": 0,
        "power": 60,
        "wl": 635,
        "power2": 60,
        "wl2": 532,
        "wide": true,
        "pol": 0
      },
      {
        "type": "sweeping",
        "x": 9.5,
        "y": 5.5,
        "angle": 0.2,
        "speed": 1.75,
        "power": 70,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "sweeping",
        "x": 7.5,
        "y": 7.5,
        "angle": 1.8,
        "speed": -1.55,
        "power": 70,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 12.5,
        "y": 6.5,
        "dx": 1,
        "dy": 0,
        "period": 1.65,
        "duty": 0.45,
        "phase": 0.3,
        "power": 80,
        "wl": 1064,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 14.5,
        "y": 2.5,
        "targetPower": 60,
        "tolPower": 8,
        "wl": 532,
        "needsFocus": true,
        "label": "λ=532nm · Focus Required"
      }
    ],
    "riskZone": { "x1": 13, "y1": 6, "x2": 14, "y2": 6 },
    "inventory": {
      "dichroic": 1,
      "lens": 1,
      "mirror": 1
    }
  },
  {
    "id": 10,
    "mult": 4.2,
    "name": "فینال استاد فوتونیک",
    "hint": "635nm (۸۰mW, ۰°) + 532nm (۱۰۰mW, Wide) + 1064nm IR · f = 4 M6",
    "map": [
      "################",
      "#S.#...........#",
      "#.............D#",
      "#..#...........#",
      "#.###..........#",
      "#..........D...#",
      "#......#####.###",
      "#..............#",
      "#..####.......E#",
      "################"
    ],
    "lasers": [
      {
        "type": "dual",
        "x": 4.5,
        "y": 2.5,
        "dx": 1,
        "dy": 0,
        "power": 80,
        "wl": 635,
        "power2": 100,
        "wl2": 532,
        "wide": true,
        "pol": 0
      },
      {
        "type": "rail",
        "x": 7.5,
        "y": 7.5,
        "x2": 13.5,
        "y2": 7.5,
        "dx": 0,
        "dy": 1,
        "speed": 1.6,
        "power": 80,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "sweeping",
        "x": 11.5,
        "y": 3.5,
        "angle": 0.4,
        "speed": 1.8,
        "power": 75,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 13.5,
        "y": 6.5,
        "dx": 0,
        "dy": 1,
        "period": 1.15,
        "duty": 0.58,
        "phase": 0.0,
        "power": 75,
        "wl": 635,
        "pol": 0
      },
      {
        "type": "pulsing",
        "x": 6.5,
        "y": 8.5,
        "dx": 0,
        "dy": -1,
        "period": 1.55,
        "duty": 0.45,
        "phase": 0.4,
        "power": 85,
        "wl": 1064,
        "pol": 0
      }
    ],
    "plates": [],
    "detectors": [
      {
        "x": 14.5,
        "y": 2.5,
        "targetPower": 16,
        "tolPower": 2,
        "wl": 532,
        "needsFocus": true,
        "label": "532nm · 16±2mW · Focus"
      },
      {
        "x": 11.5,
        "y": 5.5,
        "targetPower": 30,
        "tolPower": 2,
        "wl": 635,
        "label": "635nm · 30±2mW"
      }
    ],
    "riskZone": { "x1": 12, "y1": 5, "x2": 12, "y2": 6 },
    "inventory": {
      "dichroic": 1,
      "splitter": 1,
      "polarizer": 1,
      "nd_03": 1,
      "nd_05": 1,
      "lens": 1,
      "mirror": 2
    }
  }
];

    var LEVEL_PARS = {
        1:  { parTime: 25,  parPulses: 24 },
        2:  { parTime: 32,  parPulses: 28 },
        3:  { parTime: 38,  parPulses: 34 },
        4:  { parTime: 36,  parPulses: 30 },
        5:  { parTime: 44,  parPulses: 34 },
        6:  { parTime: 55,  parPulses: 38 },
        7:  { parTime: 65,  parPulses: 42 },
        8:  { parTime: 75,  parPulses: 46 },
        9:  { parTime: 85,  parPulses: 50 },
        10: { parTime: 105, parPulses: 60 }
    };

    function deepFreeze(obj) {
        if (!obj || typeof obj !== "object") return obj;
        Object.keys(obj).forEach(function (k) { deepFreeze(obj[k]); });
        return Object.freeze(obj);
    }
    deepFreeze(LEVELS);
    deepFreeze(LEVEL_PARS);

    function getInventoryTotal(lvl) {
        return Object.values(lvl.inventory || {}).reduce(function (a, b) { return a + (Number(b) || 0); }, 0);
    }

    var ROTATABLE_KINDS = {
        mirror: true,
        prism: true,
        polarizer: true,
        splitter: true,
        dichroic: true
    };

    var TOOL_NAMES = {
        mirror: "آینه دقیق (۱۵°)",
        prism: "منشور شیشه‌ای (n=1.5)",
        nd_03: "فیلتر ND (OD = 0.3)",
        nd_05: "فیلتر ND (OD = 0.5)",
        nd_10: "فیلتر ND (OD = 1.0)",
        polarizer: "قطبش‌گر خطی (θ°)",
        splitter: "تقسیم‌کننده ۵۰/۵۰",
        dichroic: "آینه دیکروئیک",
        lens: "عدسی همگرا (f=4 M6)"
    };

    var TOOL_SHORT_TAGS = {
        mirror: "15°",
        prism: "n=1.5",
        nd_03: "OD=0.3",
        nd_05: "OD=0.5",
        nd_10: "OD=1.0",
        polarizer: "θ°",
        splitter: "50/50",
        dichroic: "R:635 / T:532",
        lens: "f=4 M6"
    };

    var TOOL_ICONS = {
        mirror: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="6" y1="18" x2="18" y2="6" stroke-width="2.8"/><path d="M3 10h7V3" stroke="#ef4444" stroke-width="2"/></svg>',
        prism: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><polygon points="12 4 21 19 3 19" fill="#bae6fd" fill-opacity="0.5"/><line x1="2" y1="12" x2="9" y2="12" stroke="#ef4444"/><line x1="15" y1="13" x2="22" y2="8" stroke="#f59e0b"/></svg>',
        nd_03: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><rect x="8" y="4" width="8" height="16" rx="2" fill="#94a3b8" fill-opacity="0.35"/><text x="12" y="14" font-size="6.5" text-anchor="middle" fill="currentColor" stroke="none" font-weight="bold">0.3</text></svg>',
        nd_05: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><rect x="8" y="4" width="8" height="16" rx="2" fill="#64748b" fill-opacity="0.55"/><text x="12" y="14" font-size="6.5" text-anchor="middle" fill="currentColor" stroke="none" font-weight="bold">0.5</text></svg>',
        nd_10: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><rect x="8" y="4" width="8" height="16" rx="2" fill="#1e293b" fill-opacity="0.78"/><text x="12" y="14" font-size="6.5" text-anchor="middle" fill="#ffffff" stroke="none" font-weight="bold">1.0</text></svg>',
        polarizer: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="8"/><line x1="12" y1="6" x2="12" y2="18" stroke="#0284c7" stroke-width="2.4"/><line x1="8" y1="9" x2="16" y2="9" stroke-opacity="0.5"/><line x1="8" y1="15" x2="16" y2="15" stroke-opacity="0.5"/></svg>',
        splitter: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="6" width="12" height="12" rx="2" fill="#bae6fd" fill-opacity="0.35"/><line x1="6" y1="18" x2="18" y2="6"/><path d="M2 12h20" stroke="#06b6d4"/><path d="M12 12V2" stroke="#10b981"/></svg>',
        dichroic: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="18" x2="18" y2="6" stroke="#a855f7" stroke-width="3"/><line x1="2" y1="12" x2="22" y2="12" stroke="#10b981" stroke-width="2"/><line x1="12" y1="12" x2="12" y2="3" stroke="#ef4444" stroke-width="2"/></svg>',
        lens: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3C8.5 7.5 8.5 16.5 12 21C15.5 16.5 15.5 7.5 12 3Z" fill="#bae6fd" fill-opacity="0.55"/><line x1="2" y1="8" x2="10" y2="8" stroke="#10b981"/><line x1="2" y1="16" x2="10" y2="16" stroke="#10b981"/><line x1="14" y1="9" x2="21" y2="12" stroke="#10b981"/><line x1="14" y1="15" x2="21" y2="12" stroke="#10b981"/></svg>',
        rotateL: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M3 12a9 9 0 1 0 2.64-6.36"/><polyline points="3 3 3 9 9 9"/></svg>',
        rotateR: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',
        remove: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/></svg>',
        clear: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>'
    };

    // Load persisted user state
    var savedState = {};
    try {
        var progressNode = document.getElementById("opto-maze-progress");
        if (progressNode && progressNode.textContent) {
            savedState = JSON.parse(progressNode.textContent);
        }
    } catch (e) {}

    var state = {
        levelIdx: 0,
        activeLvl: null,
        maxUnlocked: Math.max(1, Math.min(LEVELS.length, Number(savedState.max_unlocked || ((savedState.max_level || 0) + 1)))),
        paused: false,
        totalScore: savedState.total_score || 0,
        totalErrors: savedState.total_errors || 0,
        cleared: savedState.level_scores || {},
        attemptsByLevel: savedState.attempts || savedState.my_attempts || {},
        badges: savedState.badges || [],
        badgeItems: savedState.badge_items || [],
        playerName: savedState.player_name || "",
        runToken: "",
        variantIndex: 0,
        variantData: null,
        mouse: { x: 1.5, y: 1.5, vx: 0, vy: 0, angle: 0, stride: 0, bank: 0 },
        start: { x: 1.5, y: 1.5 },
        exit: { x: 14.5, y: 8.5 },
        post: { x: 0.4, y: 1.5 },
        placed: [],
        selectedTool: null,
        removeMode: false,
        ghostAngle: 45,
        hoverCell: null,
        irCursorWorld: null,
        lastEditedOptic: null,
        platesState: {},
        pulses: 0,
        pulseAnims: [],
        laserHits: 0,
        detectorBurns: 0,
        overheats: 0,
        heat: 0,
        overheatLock: 0,
        holdPulseTimer: 0,
        anyOverloadWarned: false,
        tookRiskPath: false,
        replayFrames: [],
        replayOptics: [],
        replaySampleAcc: 0,
        lastCellKey: "",
        replayMode: false,
        replayData: null,
        replayCursor: 0,
        replayOpticIdx: 0,
        replayDuration: 0,
        replayChampName: "",
        elapsedMs: 0,
        runWallStartMs: 0,
        runPausedAtMs: 0,
        runPausedTotalMs: 0,
        timeAcc: 0,
        running: false,
        completed: false,
        keys: {},
        lastTs: 0,
        detectorsLit: {},
        detBadTimer: {},
        detTickAccum: 0,
        shockwave: 0,
        warnCooldown: 0,
        boardTab: "all",
        boardData: null,
        cam: { theta: 0, phi: 0.62, radius: 13.8, manualZoom: false }
    };

    function getCurrentLvl() {
        return state.activeLvl || LEVELS[state.levelIdx];
    }

    function getDefaultRadius(aspect) {
        var tanHalf = Math.tan((42 * Math.PI / 180) / 2);
        var a = Math.max(0.55, aspect || 1.6);
        // The near edge projects wider than the centre; include its offset before fitting.
        var depth = (ROWS / 2 + 0.25) * Math.sin(0.62);
        var rHoriz = depth + (COLS / 2 + 0.55) / (tanHalf * a);
        var rVert = depth + (ROWS / 2 + 0.7) * Math.cos(0.62) / tanHalf;
        return Math.min(40, Math.max(rHoriz, rVert));
    }

    // -----------------------------------------------------------------------
    // Three.js WebGL Scene (Studio White + PBR Optical Table)
    // -----------------------------------------------------------------------
    var isLowPower = window.innerWidth < 720;
    var renderer;
    try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: "high-performance" });
    } catch (err) {
        showOverlay(
            "مرورگر شما از گرافیک سه‌بعدی WebGL پشتیبانی نمی‌کند",
            "لطفاً شتاب‌دهنده سخت‌افزاری مرورگر را فعال کنید یا با مرورگر به‌روز وارد شوید.",
            "تلاش مجدد",
            function () { window.location.reload(); }
        );
        return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isLowPower ? 1.5 : 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;

    var scene = new THREE.Scene();
    // Dark studio backdrop separates the luminous optical board from the controls.
    scene.background = makeLabBackdrop();
    scene.fog = new THREE.Fog(0x071827, 42, 62);

    var camera = new THREE.PerspectiveCamera(42, 16 / 10, 0.1, 80);

    var hemiLight = new THREE.HemisphereLight(0xeaf5ff, 0x658db3, 0.84);
    scene.add(hemiLight);

    var keyLight = new THREE.DirectionalLight(0xffffff, 1.15);
    keyLight.position.set(6, 17, 9);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.width = isLowPower ? 512 : 1024;
    keyLight.shadow.mapSize.height = isLowPower ? 512 : 1024;
    keyLight.shadow.camera.near = 2;
    keyLight.shadow.camera.far = 38;
    keyLight.shadow.camera.left = -11;
    keyLight.shadow.camera.right = 11;
    keyLight.shadow.camera.top = 9;
    keyLight.shadow.camera.bottom = -9;
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    var fillLight = new THREE.DirectionalLight(0x65deff, 0.62);
    fillLight.position.set(-9, 10, -7);
    scene.add(fillLight);

    var studioFloor = new THREE.Mesh(
        new THREE.PlaneGeometry(60, 60),
        new THREE.ShadowMaterial({ opacity: 0.15 })
    );
    studioFloor.rotation.x = -Math.PI / 2;
    studioFloor.position.y = -1.65;
    studioFloor.receiveShadow = true;
    scene.add(studioFloor);

    function makeLabBackdrop() {
        var c = document.createElement("canvas");
        c.width = 1024; c.height = 640;
        var ctx = c.getContext("2d");
        var grad = ctx.createRadialGradient(512, 312, 40, 512, 312, 580);
        grad.addColorStop(0, "#12425d");
        grad.addColorStop(0.64, "#09263c");
        grad.addColorStop(1, "#040f20");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, c.width, c.height);
        ctx.fillStyle = "rgba(100,218,242,0.19)";
        for (var y = 0; y < c.height; y += 24) {
            for (var x = 0; x < c.width; x += 24) {
                ctx.fillRect(x, y, 2, 2);
            }
        }
        return new THREE.CanvasTexture(c);
    }

    function makeBreadboardTexture() {
        var c = document.createElement("canvas");
        c.width = 1024;
        c.height = 640;
        var g = c.getContext("2d");
        var grad = g.createLinearGradient(0, 0, c.width, c.height);
        grad.addColorStop(0, "#101e32");
        grad.addColorStop(0.5, "#1a344a");
        grad.addColorStop(1, "#0b182b");
        g.fillStyle = grad;
        g.fillRect(0, 0, c.width, c.height);
        g.strokeStyle = "rgba(255,255,255,0.035)";
        g.lineWidth = 1;
        for (var y = 0; y < c.height; y += 3) {
            g.beginPath(); g.moveTo(0, y); g.lineTo(c.width, y); g.stroke();
        }
        var cw = c.width / COLS;
        var ch = c.height / ROWS;
        for (var row = 0; row < ROWS; row++) {
            for (var col = 0; col < COLS; col++) {
                var cx = (col + 0.5) * cw;
                var cy = (row + 0.5) * ch;
                g.strokeStyle = "rgba(109,196,237,0.13)";
                g.lineWidth = 1;
                g.strokeRect(cx - cw / 2, cy - ch / 2, cw, ch);
                g.fillStyle = "#030b1a";
                g.beginPath(); g.arc(cx, cy, 4.0, 0, Math.PI * 2); g.fill();
                g.strokeStyle = "rgba(124,204,230,0.68)";
                g.lineWidth = 1.2;
                g.beginPath(); g.arc(cx, cy, 5.4, 0, Math.PI * 2); g.stroke();
            }
        }
        var tex = new THREE.CanvasTexture(c);
        tex.anisotropy = 4;
        return tex;
    }

    function makeLabelSprite(text, bgColor, textColor, borderColor) {
        var c = document.createElement("canvas");
        c.width = 320;
        c.height = 68;
        var ctx = c.getContext("2d");
        ctx.fillStyle = bgColor || "rgba(0, 29, 61, 0.92)";
        ctx.strokeStyle = borderColor || "#38bdf8";
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(4, 4, 312, 60, 14) : ctx.rect(4, 4, 312, 60);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = textColor || "#ffffff";
        ctx.font = "bold 23px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(text, 160, 35, 292);
        var tex = new THREE.CanvasTexture(c);
        tex.minFilter = THREE.LinearFilter;
        var mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false });
        var sp = new THREE.Sprite(mat);
        sp.scale.set(1.55, 0.34, 1);
        sp.renderOrder = 10;
        return sp;
    }

    var tableGroup = new THREE.Group();
    scene.add(tableGroup);

    var tableTop = new THREE.Mesh(
        new THREE.BoxGeometry(COLS, 0.28, ROWS),
        new THREE.MeshStandardMaterial({ map: makeBreadboardTexture(), metalness: 0.28, roughness: 0.72 })
    );
    tableTop.position.y = -0.14;
    tableTop.receiveShadow = true;
    tableTop.castShadow = true;
    tableGroup.add(tableTop);

    var rimMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.78, roughness: 0.28 });
    var rimBox = new THREE.Mesh(new THREE.BoxGeometry(COLS + 0.45, 0.36, ROWS + 0.45), rimMat);
    rimBox.position.y = -0.22;
    rimBox.castShadow = true;
    tableGroup.add(rimBox);

    var neonTrim = new THREE.Mesh(
        new THREE.BoxGeometry(COLS + 0.5, 0.06, ROWS + 0.5),
        new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 0.9 })
    );
    neonTrim.position.y = -0.09;
    tableGroup.add(neonTrim);

    var legMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.82, roughness: 0.25 });
    var cushionMat = new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.6, roughness: 0.4 });
    [[-7.2, -4.2], [7.2, -4.2], [-7.2, 4.2], [7.2, 4.2]].forEach(function (pos) {
        var leg = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 1.3, 18), legMat);
        leg.position.set(pos[0], -1.0, pos[1]);
        leg.castShadow = true;
        tableGroup.add(leg);
        var ring = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, 0.14, 18), cushionMat);
        ring.position.set(pos[0], -1.58, pos[1]);
        tableGroup.add(ring);
    });

    // Hover ring + ghost element preview
    var hoverRingMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, side: THREE.DoubleSide, transparent: true, opacity: 0.88 });
    var hoverRing = new THREE.Mesh(new THREE.RingGeometry(0.22, 0.35, 24), hoverRingMat);
    hoverRing.rotation.x = -Math.PI / 2;
    hoverRing.position.y = 0.018;
    hoverRing.visible = false;
    scene.add(hoverRing);

    var ghostGroup = new THREE.Group();
    ghostGroup.visible = false;
    scene.add(ghostGroup);

    // Interactive 1064nm Infrared Phosphor Sensor Card (follows cursor over M6 bench)
    var IR_CARD_RADIUS = 1.65;
    var irCardGroup = new THREE.Group();
    var irCardFill = new THREE.Mesh(
        new THREE.CircleGeometry(IR_CARD_RADIUS, 36),
        new THREE.MeshBasicMaterial({ color: 0x39ff14, transparent: true, opacity: 0.16, depthWrite: false, side: THREE.DoubleSide })
    );
    irCardFill.rotation.x = -Math.PI / 2;
    irCardGroup.add(irCardFill);
    var irCardRing = new THREE.Mesh(
        new THREE.RingGeometry(IR_CARD_RADIUS - 0.06, IR_CARD_RADIUS, 36),
        new THREE.MeshBasicMaterial({ color: 0x39ff14, transparent: true, opacity: 0.82, side: THREE.DoubleSide })
    );
    irCardRing.rotation.x = -Math.PI / 2;
    irCardGroup.add(irCardRing);
    irCardGroup.position.y = 0.045;
    irCardGroup.visible = false;
    scene.add(irCardGroup);

    function canPlaceCell(cx, cy, ignoreOpt) {
        if (isWall(cx, cy)) return false;
        var lvl = getCurrentLvl();
        var ch = lvl.map[cy][cx];
        if (ch === "S" || ch === "E" || ch === "D" || ch === "P") return false;
        if (lvl.lasers.some(function (ls) { return Math.floor(ls.x) === cx && Math.floor(ls.y) === cy; })) return false;
        if (state.placed.some(function (p) { return p !== ignoreOpt && p.cx === cx && p.cy === cy; })) return false;
        if (Math.hypot(state.mouse.x - (cx + 0.5), state.mouse.y - (cy + 0.5)) < 0.42) return false;
        return true;
    }

    function updateGhostPreview(dragToolKind) {
        while (ghostGroup.children.length) ghostGroup.remove(ghostGroup.children[0]);
        var hc = state.hoverCell;
        var activeKind = dragToolKind || state.selectedTool;
        if (!hc || isWall(hc.cx, hc.cy)) {
            hoverRing.visible = false;
            ghostGroup.visible = false;
            return;
        }
        hoverRing.visible = true;
        hoverRing.position.set(toWorldX(hc.cx + 0.5), 0.018, toWorldZ(hc.cy + 0.5));

        var existing = state.placed.find(function (p) { return p.cx === hc.cx && p.cy === hc.cy; });
        if (existing) {
            hoverRingMat.color.setHex(state.removeMode ? 0xef4444 : 0xf59e0b);
            ghostGroup.visible = false;
            return;
        }
        if (state.removeMode || !canPlaceCell(hc.cx, hc.cy)) {
            hoverRingMat.color.setHex(0xef4444);
            ghostGroup.visible = false;
            return;
        }
        var lvl = getCurrentLvl();
        var maxCount = activeKind ? ((lvl.inventory && lvl.inventory[activeKind]) || 0) : 0;
        var left = activeKind ? (maxCount - countPlaced(activeKind)) : 0;
        if (!activeKind || left <= 0) {
            hoverRingMat.color.setHex(0x38bdf8);
            ghostGroup.visible = false;
            return;
        }

        hoverRingMat.color.setHex(0x10b981);
        ghostGroup.visible = true;
        ghostGroup.position.set(toWorldX(hc.cx + 0.5), 0, toWorldZ(hc.cy + 0.5));
        ghostGroup.rotation.y = ROTATABLE_KINDS[activeKind] ? (-state.ghostAngle * Math.PI / 180) : 0;

        var gColor = activeKind === "prism" ? 0xbae6fd
            : (activeKind === "dichroic" ? 0xa855f7
            : (activeKind === "polarizer" ? 0x3b82f6
            : (activeKind === "lens" ? 0x38bdf8
            : (activeKind.indexOf("nd_") === 0 ? 0x475569 : 0x10b981))));
        var gMesh = new THREE.Mesh(
            new THREE.BoxGeometry(0.62, 0.48, 0.12),
            new THREE.MeshBasicMaterial({ color: gColor, transparent: true, opacity: 0.45 })
        );
        gMesh.position.y = 0.30;
        ghostGroup.add(gMesh);
    }

    // -----------------------------------------------------------------------
    // 3D Articulated White Lab Mouse + Optogenetic Implant + Flexible Fiber
    // -----------------------------------------------------------------------
    var mouseGroup = new THREE.Group();
    // Scale only the artwork. The simulated mouse and all picking stay in grid units.
    mouseGroup.scale.setScalar(1.42);
    scene.add(mouseGroup);
    var mouseEars = [];

    var whiteFurMat = new THREE.MeshStandardMaterial({ color: 0xf6f7f4, roughness: 0.76, metalness: 0 });
    var pinkMat = new THREE.MeshStandardMaterial({ color: 0xe9a3ae, roughness: 0.66 });
    var mouseEarInnerMat = new THREE.MeshStandardMaterial({ color: 0xf5acbd, roughness: 0.88, side: THREE.DoubleSide });
    var mousePawMat = new THREE.MeshStandardMaterial({ color: 0xe7a3b0, roughness: 0.8 });
    var eyeRubyMat = new THREE.MeshStandardMaterial({ color: 0x680a38, emissive: 0x450021, emissiveIntensity: 0.35, roughness: 0.12 });
    var metalMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.9, roughness: 0.2 });
    var goldEmissiveMat = new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffd60a, emissiveIntensity: 1.1 });

    var mouseBodyMesh = new THREE.Mesh(new THREE.SphereGeometry(0.175, 20, 16), whiteFurMat);
    mouseBodyMesh.scale.set(1.32, 0.88, 0.90);
    mouseBodyMesh.position.set(-0.02, 0.155, 0);
    mouseBodyMesh.castShadow = true;
    mouseGroup.add(mouseBodyMesh);

    var mouseHeadGroup = new THREE.Group();
    mouseHeadGroup.position.set(0.175, 0.185, 0);
    mouseGroup.add(mouseHeadGroup);

    var headMesh = new THREE.Mesh(new THREE.SphereGeometry(0.115, 18, 14), whiteFurMat);
    headMesh.scale.set(1.26, 1.05, 1.10);
    headMesh.castShadow = true;
    mouseHeadGroup.add(headMesh);

    var noseMesh = new THREE.Mesh(new THREE.SphereGeometry(0.03, 10, 10), pinkMat);
    noseMesh.position.set(0.153, -0.015, 0);
    mouseHeadGroup.add(noseMesh);

    [-0.065, 0.065].forEach(function (ez) {
        var ear = new THREE.Mesh(new THREE.SphereGeometry(0.066, 18, 14), whiteFurMat);
        ear.scale.set(0.72, 1.36, 1.14);
        ear.position.set(-0.052, 0.098, ez * 1.54);
        mouseEars.push(ear);
        ear.castShadow = true;
        mouseHeadGroup.add(ear);
        var innerEar = new THREE.Mesh(new THREE.SphereGeometry(0.047, 16, 12), mouseEarInnerMat);
        innerEar.scale.set(0.51, 1.12, 1.08);
        innerEar.position.set(0.046, 0.005, 0);
        ear.add(innerEar);
        var cheek = new THREE.Mesh(new THREE.SphereGeometry(0.045, 14, 10), whiteFurMat);
        cheek.scale.set(1.04, 0.68, 0.75);
        cheek.position.set(0.11, -0.034, ez * 0.97);
        mouseHeadGroup.add(cheek);
        var eye = new THREE.Mesh(new THREE.SphereGeometry(0.029, 14, 12), eyeRubyMat);
        eye.position.set(0.083, 0.053, ez * 1.24);
        mouseHeadGroup.add(eye);
        var glint = new THREE.Mesh(new THREE.SphereGeometry(0.008, 8, 6), new THREE.MeshBasicMaterial({ color: 0xffffff }));
        glint.position.set(0.094, 0.071, ez * 1.24 + (ez > 0 ? 0.018 : -0.018));
        mouseHeadGroup.add(glint);
    });

    var whiskerMat = new THREE.LineBasicMaterial({ color: 0xcbe1ec, transparent: true, opacity: 0.68 });
    [-1, 1].forEach(function (side) {
        [-0.02, 0.01, 0.04].forEach(function (ang) {
            var geo = new THREE.BufferGeometry().setFromPoints([
                new THREE.Vector3(0.12, -0.01, side * 0.03),
                new THREE.Vector3(0.14 + ang, -0.02 + ang * 0.3, side * 0.15)
            ]);
            mouseHeadGroup.add(new THREE.Line(geo, whiskerMat));
        });
    });

    var implantPort = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.038, 0.08, 12), metalMat);
    implantPort.position.set(0.0, 0.12, 0);
    mouseHeadGroup.add(implantPort);

    var implantRing = new THREE.Mesh(new THREE.TorusGeometry(0.042, 0.01, 8, 18), goldEmissiveMat);
    implantRing.rotation.x = Math.PI / 2;
    implantRing.position.set(0.0, 0.125, 0);
    mouseHeadGroup.add(implantRing);

    // The optical guide, its gold coupler and the head nod together.
    var fiberCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, 0.16, 0), new THREE.Vector3(-0.04, 0.24, 0),
        new THREE.Vector3(-0.18, 0.25, 0), new THREE.Vector3(-0.27, 0.15, 0),
        new THREE.Vector3(-0.31, 0.08, 0)
    ]);
    var mouseFiberGlow = new THREE.Mesh(
        new THREE.TubeGeometry(fiberCurve, 18, 0.014, 6, false),
        new THREE.MeshStandardMaterial({ color: 0x54cfff, emissive: 0x22d3ee, roughness: 0.24 })
    );
    mouseHeadGroup.add(mouseFiberGlow);
    var fiberSocket = new THREE.Mesh(new THREE.TorusGeometry(0.03, 0.009, 6, 12), metalMat);
    fiberSocket.rotation.x = Math.PI / 2;
    fiberSocket.position.set(0, 0.16, 0);
    mouseHeadGroup.add(fiberSocket);

    var haloTexture = (function () {
        var surface = document.createElement("canvas");
        surface.width = surface.height = 128;
        var ctx = surface.getContext("2d");
        var falloff = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
        falloff.addColorStop(0, "#fff");
        falloff.addColorStop(0.45, "#ffffff99");
        falloff.addColorStop(1, "#ffffff00");
        ctx.fillStyle = falloff;
        ctx.fillRect(0, 0, 128, 128);
        return new THREE.CanvasTexture(surface);
    })();

    function lightPool(size, color) {
        var light = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshBasicMaterial({
            map: haloTexture, color: color, transparent: true, depthWrite: false,
            blending: THREE.AdditiveBlending, toneMapped: false
        }));
        light.rotation.x = -Math.PI / 2;
        return light;
    }
    var mouseHalo = lightPool(1.48, 0x31dfff);
    scene.add(mouseHalo);

    var shockwaveRing = new THREE.Mesh(
        new THREE.TorusGeometry(0.15, 0.014, 8, 28),
        new THREE.MeshBasicMaterial({ color: 0xffd60a, transparent: true, opacity: 0 })
    );
    shockwaveRing.rotation.x = Math.PI / 2;
    shockwaveRing.position.y = 0.27;
    mouseGroup.add(shockwaveRing);

    var legs = [];
    [[0.11, 0.068], [0.11, -0.068], [-0.135, 0.075], [-0.135, -0.075]].forEach(function (lp) {
        var leg = new THREE.Mesh(new THREE.CylinderGeometry(0.023, 0.019, 0.105, 8), pinkMat);
        leg.position.set(lp[0], 0.052, lp[1]);
        var paw = new THREE.Mesh(new THREE.SphereGeometry(0.034, 10, 8), mousePawMat);
        paw.scale.set(1.16, 0.52, 0.86);
        paw.position.set(0.018, -0.046, lp[1] > 0 ? 0.009 : -0.009);
        leg.add(paw);
        mouseGroup.add(leg);
        legs.push(leg);
    });

    // Connected, tapering joints keep the tail curved even while turning in place.
    var tailJoints = [];
    for (var ts = 0; ts < 10; ts++) {
        var joint = new THREE.Group();
        if (ts === 0) {
            joint.position.set(-0.21, 0.113, 0);
            joint.rotation.z = 0.15;
            mouseGroup.add(joint);
        } else {
            joint.position.x = -0.037;
            tailJoints[ts - 1].add(joint);
        }
        var radius = 0.023 - ts * 0.0015;
        var seg = new THREE.Mesh(new THREE.CylinderGeometry(radius - 0.0015, radius, 0.043, 7), pinkMat);
        seg.rotation.z = Math.PI / 2;
        seg.position.x = -0.0185;
        joint.add(seg);
        tailJoints.push(joint);
    }

    // Desktop Optogenetic Laser Diode Pump Source + Thermal Ring + Coherent 473nm Beam Link
    var postGroup = new THREE.Group();
    scene.add(postGroup);
    var postBase = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.24, 0.42), rimMat);
    postBase.position.y = 0.12;
    postBase.castShadow = true;
    postGroup.add(postBase);
    [-0.12, 0, 0.12].forEach(function (fz) {
        var fin = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.04, 0.05), metalMat);
        fin.position.set(0, 0.25, fz);
        postGroup.add(fin);
    });
    var emitterHead = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 0.22, 14), metalMat);
    emitterHead.rotation.z = -Math.PI / 2;
    emitterHead.position.set(0.16, 0.34, 0);
    postGroup.add(emitterHead);
    var postTipMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 1.5 });
    var postTip = new THREE.Mesh(new THREE.SphereGeometry(0.075, 14, 14), postTipMat);
    postTip.position.set(0.24, 0.34, 0);
    postGroup.add(postTip);

    var laserLinkMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8,
        emissive: 0x38bdf8,
        emissiveIntensity: 1.25,
        transparent: true,
        opacity: 0.9,
        roughness: 0.1
    });
    var beamAxis = new THREE.Vector3(0, 1, 0);
    var laserDirection = new THREE.Vector3();
    var laserLinkMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.020, 1, 8), laserLinkMat);
    scene.add(laserLinkMesh);
    var laserLineStart = new THREE.Vector3();
    var laserLineEnd = new THREE.Vector3();

    var pulseSpheres = [];
    var pulseGeo = new THREE.SphereGeometry(0.062, 12, 12);
    var pulseMat = new THREE.MeshBasicMaterial({ color: 0xffd60a });

    var levelGroup = new THREE.Group();
    scene.add(levelGroup);
    var placedGroup = new THREE.Group();
    scene.add(placedGroup);
    var beamGroup = new THREE.Group();
    scene.add(beamGroup);
    var particleGroup = new THREE.Group();
    scene.add(particleGroup);

    var plateMeshes = {};
    var detectorMeshes = [];
    var railCarriages = {};
    var activeBurnSparks = [];


    function spawnBurnParticles(gx, gy) {
        var wx = toWorldX(gx);
        var wz = toWorldZ(gy);
        for (var i = 0; i < 16; i++) {
            var isSmoke = i >= 9;
            var mat = new THREE.MeshBasicMaterial({
                color: isSmoke ? 0x334155 : (i % 2 === 0 ? 0xf59e0b : 0xef4444),
                transparent: true,
                opacity: isSmoke ? 0.65 : 0.95
            });
            var m = new THREE.Mesh(new THREE.SphereGeometry(isSmoke ? 0.08 : 0.04, 8, 8), mat);
            m.position.set(wx, 0.32, wz);
            particleGroup.add(m);
            var ang = Math.random() * Math.PI * 2;
            var spd = isSmoke ? 0.45 : (1.1 + Math.random() * 1.4);
            activeBurnSparks.push({
                mesh: m,
                mat: mat,
                vx: Math.cos(ang) * spd,
                vy: (isSmoke ? 1.2 : 2.1) + Math.random() * 1.1,
                vz: Math.sin(ang) * spd,
                life: 0,
                maxLife: isSmoke ? 0.95 : 0.55,
                isSmoke: isSmoke
            });
        }
    }

    function updateBurnParticles(dt) {
        for (var i = activeBurnSparks.length - 1; i >= 0; i--) {
            var p = activeBurnSparks[i];
            p.life += dt;
            if (p.life >= p.maxLife) {
                particleGroup.remove(p.mesh);
                p.mesh.geometry.dispose();
                p.mat.dispose();
                activeBurnSparks.splice(i, 1);
                continue;
            }
            p.mesh.position.x += p.vx * dt;
            p.mesh.position.y += p.vy * dt;
            p.mesh.position.z += p.vz * dt;
            if (!p.isSmoke) p.vy -= 5.2 * dt;
            p.mat.opacity = Math.max(0, (p.isSmoke ? 0.65 : 0.95) * (1 - p.life / p.maxLife));
            if (p.isSmoke) {
                var sc = 1 + (p.life / p.maxLife) * 1.6;
                p.mesh.scale.set(sc, sc, sc);
            }
        }
    }

    // Reuse a fixed set of batches, including the exposed edges. No mesh per tile.
    function tileBatch(geometry, material, perTile) {
        var batch = new THREE.InstancedMesh(geometry, material, COLS * ROWS * perTile);
        batch.frustumCulled = false;
        scene.add(batch);
        return batch;
    }
    var wallBases = tileBatch(new THREE.BoxGeometry(0.994, 0.44, 0.994),
        new THREE.MeshStandardMaterial({ color: 0x0d2744, metalness: 0.39, roughness: 0.48 }), 1);
    wallBases.castShadow = true;
    // A single machined cap texture gives each wall a bevel and recessed fasteners.
    function makeWallCapTexture() {
        var c = document.createElement("canvas");
        c.width = c.height = 128;
        var g = c.getContext("2d");
        var finish = g.createLinearGradient(0, 0, 96, 128);
        finish.addColorStop(0, "#265780");
        finish.addColorStop(0.54, "#173e61");
        finish.addColorStop(1, "#102845");
        g.fillStyle = finish;
        g.fillRect(0, 0, 128, 128);
        g.strokeStyle = "#5097b8";
        g.lineWidth = 3;
        g.strokeRect(3, 3, 122, 122);
        g.strokeStyle = "#10243a";
        g.strokeRect(8, 8, 112, 112);
        [20, 108].forEach(function (x) {
            [20, 108].forEach(function (y) {
                g.fillStyle = "#051a30";
                g.beginPath(); g.arc(x, y, 4, 0, Math.PI * 2); g.fill();
                g.fillStyle = "#3f7697";
                g.fillRect(x - 2, y - 1, 4, 2);
            });
        });
        return new THREE.CanvasTexture(c);
    }
    var wallTops = tileBatch(new THREE.BoxGeometry(0.978, 0.08, 0.978),
        new THREE.MeshStandardMaterial({ map: makeWallCapTexture(), metalness: 0.40, roughness: 0.58 }), 1);
    var edgeLights = tileBatch(new THREE.BoxGeometry(1, 0.065, 1),
        new THREE.MeshBasicMaterial({ color: 0x6ce6fa, toneMapped: false }), 4);

    function layoutWalls(map) {
        var stamp = new THREE.Matrix4();
        var count = 0, edges = 0;
        function rail(x, z, width, depth) {
            stamp.makeScale(width, 1, depth).setPosition(x, 0.502, z);
            edgeLights.setMatrixAt(edges++, stamp);
        }
        for (var y = 0; y < ROWS; y++) {
            for (var x = 0; x < COLS; x++) {
                if (map[y][x] !== "#") continue;
                var wx = toWorldX(x + 0.5), wz = toWorldZ(y + 0.5);
                wallBases.setMatrixAt(count, stamp.makeTranslation(wx, 0.22, wz));
                wallTops.setMatrixAt(count++, stamp.makeTranslation(wx, 0.48, wz));
                if (x > 0 && map[y][x - 1] !== "#") rail(wx - 0.46, wz, 0.065, 0.995);
                if (x + 1 < COLS && map[y][x + 1] !== "#") rail(wx + 0.46, wz, 0.065, 0.995);
                if (y > 0 && map[y - 1][x] !== "#") rail(wx, wz - 0.46, 0.995, 0.065);
                if (y + 1 < ROWS && map[y + 1][x] !== "#") rail(wx, wz + 0.46, 0.995, 0.065);
            }
        }
        wallBases.count = wallTops.count = count;
        edgeLights.count = edges;
        [wallBases, wallTops, edgeLights].forEach(function (batch) { batch.instanceMatrix.needsUpdate = true; });
    }

    var exitBeacon = new THREE.Group();
    scene.add(exitBeacon);
    var exitPool = lightPool(1.82, 0x2aff9d);
    exitPool.material.opacity = 0.55;
    exitPool.position.y = 0.011;
    exitBeacon.add(exitPool);
    var exitBandMat = new THREE.MeshBasicMaterial({ toneMapped: false });
    var exitColumnMat = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, opacity: 0.18 });
    var column = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.40, 0.62, 32, 1, true), exitColumnMat);
    column.position.y = 0.31;
    exitBeacon.add(column);
    function beaconRing(radius, thickness, height) {
        var ring = new THREE.Mesh(new THREE.TorusGeometry(radius, thickness, 6, 36), exitBandMat);
        ring.rotation.x = Math.PI / 2;
        ring.position.y = height;
        exitBeacon.add(ring);
        return ring;
    }
    beaconRing(0.40, 0.038, 0.05);
    beaconRing(0.25, 0.026, 0.055);
    var beaconCrown = beaconRing(0.34, 0.025, 0.62);
    function paintExit(unlocked) {
        var tint = unlocked ? 0x38ffab : 0xff604f;
        exitPool.material.color.setHex(tint);
        exitBandMat.color.setHex(tint);
        exitColumnMat.color.setHex(tint);
        beaconCrown.position.y = 0.62 + (reducedMotion.matches ? 0 : 0.075 * Math.sin(state.timeAcc * 3));
    }

    function buildLevel3D() {
        while (levelGroup.children.length) levelGroup.remove(levelGroup.children[0]);
        plateMeshes = {};
        detectorMeshes = [];
        railCarriages = {};

        var lvl = getCurrentLvl();
        layoutWalls(lvl.map);

        postGroup.position.set(toWorldX(state.post.x), 0, toWorldZ(state.post.y));

        lvl.plates.forEach(function (pl) {
            var pMat = new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffc300, emissiveIntensity: 0.7 });
            var pad = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.06, 0.66), pMat);
            pad.position.set(toWorldX(pl.x), 0.03, toWorldZ(pl.y));
            levelGroup.add(pad);
            plateMeshes[pl.targetGate] = { mesh: pad, mat: pMat };
        });

        // Detectors: ONLY target label displayed ("Zero-Hint / Target-Only")
        lvl.detectors.forEach(function (det, dIdx) {
            var ped = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.28, 0.28, 16), rimMat);
            ped.position.set(toWorldX(det.x), 0.14, toWorldZ(det.y));
            ped.castShadow = true;
            levelGroup.add(ped);

            var domeMat = new THREE.MeshStandardMaterial({ color: 0x475569, emissive: 0x0f172a, emissiveIntensity: 0.4 });
            var dome = new THREE.Mesh(new THREE.SphereGeometry(det.needsFocus ? 0.12 : 0.18, 16, 12), domeMat);
            dome.position.set(toWorldX(det.x), 0.30, toWorldZ(det.y));
            levelGroup.add(dome);

            var warnRingMat = new THREE.MeshBasicMaterial({ color: 0xf59e0b, side: THREE.DoubleSide, transparent: true, opacity: 0 });
            var warnRing = new THREE.Mesh(new THREE.RingGeometry(0.26, 0.38, 24), warnRingMat);
            warnRing.rotation.x = -Math.PI / 2;
            warnRing.position.set(toWorldX(det.x), 0.03, toWorldZ(det.y));
            levelGroup.add(warnRing);

            var labelText = det.label || ("Target: " + det.targetPower + " mW");
            var sp = makeLabelSprite(labelText, "rgba(0, 29, 61, 0.94)", "#ffd60a", "#38bdf8");
            sp.position.set(toWorldX(det.x), 0.85, toWorldZ(det.y));
            levelGroup.add(sp);

            detectorMeshes[dIdx] = { domeMat: domeMat, warnRingMat: warnRingMat };
        });

        // Laser Emitters & Patrolling Rails + Raw Nameplates on Optical Sources
        lvl.lasers.forEach(function (ls, lIdx) {
            if (ls.type === "rail") {
                var a = new THREE.Vector3(toWorldX(ls.x), 0.05, toWorldZ(ls.y));
                var b = new THREE.Vector3(toWorldX(ls.x2), 0.05, toWorldZ(ls.y2));
                var railLen = a.distanceTo(b) + 0.5;
                var track = new THREE.Mesh(
                    new THREE.BoxGeometry(railLen, 0.08, 0.18),
                    new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.85, roughness: 0.25 })
                );
                track.position.copy(a).add(b).multiplyScalar(0.5);
                track.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), b.clone().sub(a).normalize());
                levelGroup.add(track);

                var carriage = new THREE.Group();
                var baseC = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.20, 0.36, 14), rimMat);
                baseC.position.y = 0.22;
                baseC.castShadow = true;
                carriage.add(baseC);
                var headC = new THREE.Mesh(
                    new THREE.SphereGeometry(0.08, 10, 10),
                    new THREE.MeshBasicMaterial({ color: 0xff2a55 })
                );
                headC.position.y = 0.42;
                carriage.add(headC);
                carriage.position.copy(a);
                levelGroup.add(carriage);
                railCarriages[lIdx] = carriage;
            } else {
                var turret = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 0.38, 12), rimMat);
                turret.position.set(toWorldX(ls.x), 0.19, toWorldZ(ls.y));
                turret.castShadow = true;
                levelGroup.add(turret);
                if (ls.type === "dual" || (ls.type === "static" && lvl.detectors.length > 0)) {
                    var rawTag = ls.type === "dual"
                        ? (ls.wl + "nm " + ls.power + "mW · " + ls.wl2 + "nm " + ls.power2 + "mW" + (ls.wide ? " Wide" : ""))
                        : ("P₀=" + ls.power + "mW · " + ls.wl + "nm · " + (ls.pol || 0) + "°");
                    var sSprite = makeLabelSprite(rawTag, "rgba(15, 23, 42, 0.92)", "#7dd3fc", "#0284c7");
                    sSprite.position.set(toWorldX(ls.x), 0.92, toWorldZ(ls.y));
                    levelGroup.add(sSprite);
                }
            }
        });

        // One beacon follows the same detector lock in play and on replay.
        exitBeacon.position.set(toWorldX(state.exit.x), 0, toWorldZ(state.exit.y));
        paintExit(!lvl.detectors.length);
    }

    function makePrismMesh(angleDeg) {
        var shape = new THREE.Shape();
        for (var k = 0; k < 3; k++) {
            var a = (angleDeg + k * 120 + 60) * Math.PI / 180;
            var vx = 0.36 * Math.cos(a);
            var vz = 0.36 * Math.sin(a);
            if (k === 0) shape.moveTo(vx, -vz);
            else shape.lineTo(vx, -vz);
        }
        shape.closePath();
        var extrude = new THREE.ExtrudeGeometry(shape, { depth: 0.46, bevelEnabled: false });
        extrude.rotateX(-Math.PI / 2);
        var mat = new THREE.MeshStandardMaterial({
            color: 0xe0f2fe,
            emissive: 0x38bdf8,
            emissiveIntensity: 0.25,
            transparent: true,
            opacity: 0.68,
            roughness: 0.08,
            metalness: 0.1
        });
        var mesh = new THREE.Mesh(extrude, mat);
        mesh.position.y = 0.10;
        mesh.castShadow = true;
        return mesh;
    }

    function rebuildPlaced3D() {
        while (placedGroup.children.length) placedGroup.remove(placedGroup.children[0]);
        if (state.running && !state.replayMode) {
            var snap = state.placed.map(function (o) {
                return { cx: o.cx, cy: o.cy, kind: o.kind, angle: o.angle || 0 };
            });
            var lastOpt = state.replayOptics[state.replayOptics.length - 1];
            var snapJson = JSON.stringify(snap);
            if ((!lastOpt || JSON.stringify(lastOpt.placed) !== snapJson) && state.replayOptics.length < 115) {
                state.replayOptics.push({
                    t: Number((state.elapsedMs / 1000).toFixed(2)),
                    placed: snap
                });
            }
        }
        state.placed.forEach(function (opt) {
            var grp = new THREE.Group();
            grp.position.set(toWorldX(opt.cx + 0.5), 0, toWorldZ(opt.cy + 0.5));
            var mountColor = opt === state.lastEditedOptic ? 0x38bdf8 : 0x0f172a;
            var mount = new THREE.Mesh(
                new THREE.CylinderGeometry(0.19, 0.23, 0.1, 14),
                new THREE.MeshStandardMaterial({ color: mountColor, metalness: 0.8, roughness: 0.25 })
            );
            mount.position.y = 0.05;
            grp.add(mount);

            if (opt.kind === "prism") {
                grp.add(makePrismMesh(opt.angle));
                var pSp = makeLabelSprite("n=1.5 · " + opt.angle + "°", "rgba(0, 29, 61, 0.90)", "#bae6fd", "#38bdf8");
                pSp.position.set(0, 0.84, 0);
                pSp.scale.set(1.25, 0.28, 1);
                grp.add(pSp);
            } else if (opt.kind.indexOf("nd_") === 0) {
                var odVal = opt.kind === "nd_03" ? 0.3 : (opt.kind === "nd_05" ? 0.5 : 1.0);
                var opVal = opt.kind === "nd_03" ? 0.48 : (opt.kind === "nd_05" ? 0.68 : 0.88);
                var ndPlate = new THREE.Mesh(
                    new THREE.CylinderGeometry(0.28, 0.28, 0.46, 20),
                    new THREE.MeshStandardMaterial({ color: 0x0f172a, transparent: true, opacity: opVal, roughness: 0.2 })
                );
                ndPlate.position.y = 0.33;
                grp.add(ndPlate);
                var ndRing = new THREE.Mesh(
                    new THREE.TorusGeometry(0.29, 0.03, 8, 22),
                    new THREE.MeshStandardMaterial({ color: 0xffd60a, metalness: 0.7 })
                );
                ndRing.rotation.x = Math.PI / 2;
                ndRing.position.y = 0.56;
                grp.add(ndRing);
                var nSp = makeLabelSprite("OD=" + odVal.toFixed(1), "rgba(15, 23, 42, 0.92)", "#ffd60a", "#f59e0b");
                nSp.position.set(0, 0.84, 0);
                nSp.scale.set(1.1, 0.27, 1);
                grp.add(nSp);
            } else if (opt.kind === "lens") {
                var lensBody = new THREE.Mesh(
                    new THREE.SphereGeometry(0.28, 20, 16),
                    new THREE.MeshStandardMaterial({
                        color: 0xe0f2fe,
                        emissive: 0x0284c7,
                        emissiveIntensity: 0.25,
                        transparent: true,
                        opacity: 0.62,
                        roughness: 0.05
                    })
                );
                lensBody.scale.set(0.42, 1.0, 1.0);
                lensBody.position.y = 0.34;
                grp.add(lensBody);
                var lensRim = new THREE.Mesh(
                    new THREE.TorusGeometry(0.29, 0.03, 10, 24),
                    new THREE.MeshStandardMaterial({ color: 0x0284c7, metalness: 0.7 })
                );
                lensRim.rotation.y = Math.PI / 2;
                lensRim.position.y = 0.34;
                grp.add(lensRim);
                var lSp = makeLabelSprite("f = 4 M6", "rgba(0, 29, 61, 0.92)", "#7dd3fc", "#38bdf8");
                lSp.position.set(0, 0.84, 0);
                lSp.scale.set(1.15, 0.27, 1);
                grp.add(lSp);
            } else if (opt.kind === "polarizer") {
                var polHolder = new THREE.Group();
                polHolder.rotation.y = -opt.angle * Math.PI / 180;
                var film = new THREE.Mesh(
                    new THREE.CylinderGeometry(0.27, 0.27, 0.08, 20),
                    new THREE.MeshStandardMaterial({ color: 0x1d4ed8, transparent: true, opacity: 0.72, metalness: 0.4 })
                );
                film.rotation.z = Math.PI / 2;
                film.position.y = 0.34;
                polHolder.add(film);
                // Bright axis bar showing polarization transmission angle theta
                var axisBar = new THREE.Mesh(
                    new THREE.BoxGeometry(0.11, 0.50, 0.06),
                    new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffd60a, emissiveIntensity: 0.9 })
                );
                axisBar.position.y = 0.34;
                polHolder.add(axisBar);
                grp.add(polHolder);
                var polSp = makeLabelSprite("θ=" + opt.angle + "°", "rgba(0, 29, 61, 0.92)", "#ffd60a", "#38bdf8");
                polSp.position.set(0, 0.84, 0);
                polSp.scale.set(1.05, 0.27, 1);
                grp.add(polSp);
            } else {
                // mirror, splitter, dichroic
                var rotGrp = new THREE.Group();
                rotGrp.rotation.y = -opt.angle * Math.PI / 180;
                var isSplit = opt.kind === "splitter";
                var isDic = opt.kind === "dichroic";
                var plateMat = new THREE.MeshStandardMaterial({
                    color: isDic ? 0xa855f7 : (isSplit ? 0x38bdf8 : 0xecfdf5),
                    emissive: isDic ? 0x9333ea : (isSplit ? 0x0284c7 : 0x10b981),
                    emissiveIntensity: 0.45,
                    metalness: isSplit || isDic ? 0.3 : 0.78,
                    roughness: 0.12,
                    transparent: isSplit || isDic,
                    opacity: isSplit || isDic ? 0.76 : 1.0
                });
                var plate = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.50, 0.08), plateMat);
                plate.position.y = 0.31;
                plate.castShadow = true;
                rotGrp.add(plate);
                var trim = new THREE.Mesh(
                    new THREE.BoxGeometry(0.74, 0.06, 0.10),
                    new THREE.MeshStandardMaterial({ color: isDic ? 0xf43f5e : (isSplit ? 0x0ea5e9 : 0x10b981), emissiveIntensity: 0.7 })
                );
                trim.position.y = 0.58;
                rotGrp.add(trim);
                grp.add(rotGrp);
                var tagPrefix = isDic ? "Dichroic" : (isSplit ? "50/50" : "M");
                var spM = makeLabelSprite(tagPrefix + " · " + opt.angle + "°", "rgba(0, 29, 61, 0.90)", "#ffffff", "#38bdf8");
                spM.position.set(0, 0.84, 0);
                spM.scale.set(1.2, 0.27, 1);
                grp.add(spM);
            }
            placedGroup.add(grp);
        });
    }

    // -----------------------------------------------------------------------
    // Exact MSc Physics Optical Raytracer + Snell's Law + Malus + OD + Lens
    // -----------------------------------------------------------------------
    function isWall(cx, cy) {
        if (cy < 0 || cy >= ROWS || cx < 0 || cx >= COLS) return true;
        return getCurrentLvl().map[cy][cx] === "#";
    }

    function refractSnell(dx, dy, nx, ny, n1, n2) {
        var dot = dx * nx + dy * ny;
        if (dot > 0) { nx = -nx; ny = -ny; dot = -dot; }
        var cosI = -dot;
        var eta = n1 / n2;
        var k = 1.0 - eta * eta * (1.0 - cosI * cosI);
        if (k < 0) {
            return { dx: dx + 2 * cosI * nx, dy: dy + 2 * cosI * ny, tir: true };
        }
        var t = eta * cosI - Math.sqrt(k);
        var tx = eta * dx + t * nx;
        var ty = eta * dy + t * ny;
        var norm = Math.hypot(tx, ty) || 1;
        return { dx: tx / norm, dy: ty / norm, tir: false };
    }

    function tracePrism(ox, oy, dx, dy, cx, cy, angleDeg, nGlass) {
        var pcx = cx + 0.5, pcy = cy + 0.5;
        var base = angleDeg * Math.PI / 180;
        var verts = [];
        for (var k = 0; k < 3; k++) {
            var a = base + (k * 120 + 60) * Math.PI / 180;
            verts.push([pcx + 0.36 * Math.cos(a), pcy + 0.36 * Math.sin(a)]);
        }
        var edges = [];
        for (k = 0; k < 3; k++) {
            var x1 = verts[k][0], y1 = verts[k][1];
            var x2 = verts[(k + 1) % 3][0], y2 = verts[(k + 1) % 3][1];
            var ex = x2 - x1, ey = y2 - y1;
            var L = Math.hypot(ex, ey) || 1;
            edges.push({ x1: x1, y1: y1, x2: x2, y2: y2, nx: ey / L, ny: -ex / L });
        }
        var best = null;
        edges.forEach(function (ed, idx) {
            if (dx * ed.nx + dy * ed.ny >= -1e-6) return;
            var sx = ed.x2 - ed.x1, sy = ed.y2 - ed.y1;
            var denom = dx * sy - dy * sx;
            if (Math.abs(denom) < 1e-8) return;
            var t = ((ed.x1 - ox) * sy - (ed.y1 - oy) * sx) / denom;
            var u = ((ed.x1 - ox) * dy - (ed.y1 - oy) * dx) / denom;
            if (t > 1e-5 && u >= 0 && u <= 1) {
                if (!best || t < best.t) {
                    best = { t: t, hx: ox + t * dx, hy: oy + t * dy, nx: ed.nx, ny: ed.ny, idx: idx };
                }
            }
        });
        if (!best) return null;
        var hx = best.hx, hy = best.hy, curIdx = best.idx;
        var r1 = refractSnell(dx, dy, best.nx, best.ny, 1.0, nGlass);
        var cdx = r1.dx, cdy = r1.dy;
        var pts = [[hx, hy]];
        for (var step = 0; step < 4; step++) {
            var bestExit = null;
            edges.forEach(function (ed, idx) {
                if (idx === curIdx) return;
                var sx = ed.x2 - ed.x1, sy = ed.y2 - ed.y1;
                var denom = cdx * sy - cdy * sx;
                if (Math.abs(denom) < 1e-8) return;
                var t = ((ed.x1 - hx) * sy - (ed.y1 - hy) * sx) / denom;
                var u = ((ed.x1 - hx) * cdy - (ed.y1 - hy) * cdx) / denom;
                if (t > 1e-5 && u >= -1e-6 && u <= 1 + 1e-6) {
                    if (!bestExit || t < bestExit.t) {
                        bestExit = { t: t, hx: hx + t * cdx, hy: hy + t * cdy, nx: ed.nx, ny: ed.ny, idx: idx };
                    }
                }
            });
            if (!bestExit) break;
            hx = bestExit.hx; hy = bestExit.hy; curIdx = bestExit.idx;
            pts.push([hx, hy]);
            var r2 = refractSnell(cdx, cdy, bestExit.nx, bestExit.ny, nGlass, 1.0);
            if (!r2.tir) {
                return { ex: hx, ey: hy, odx: r2.dx, ody: r2.dy, pts: pts };
            }
            cdx = r2.dx; cdy = r2.dy;
        }
        return null;
    }

    function hitOptic(px, py, opt) {
        var ox = opt.cx + 0.5;
        var oy = opt.cy + 0.5;
        if (opt.kind === "mirror" || opt.kind === "splitter" || opt.kind === "dichroic") {
            var rad = opt.angle * Math.PI / 180;
            var tx = Math.cos(rad), ty = Math.sin(rad);
            var dx = px - ox, dy = py - oy;
            return Math.abs(dx * tx + dy * ty) <= 0.39 && Math.abs(-dx * ty + dy * tx) <= 0.14;
        }
        return Math.hypot(px - ox, py - oy) <= 0.35;
    }

    function pushSegment(segments, x1, y1, x2, y2, wl, power, wide, fStart, fEnd) {
        segments.push({
            x1: x1, y1: y1, x2: x2, y2: y2,
            wl: wl, power: power, wide: !!wide,
            fStart: fStart, fEnd: fEnd, warning: false
        });
    }

    function tracePacket(ox, oy, dx, dy, power, wl, pol, wide, focusRem, depth, segments, detHits, ignoreCell) {
        if (depth > 14 || power < 0.08) return;
        var step = 0.05;
        var x = ox, y = oy;
        var startCellX = Math.floor(ox), startCellY = Math.floor(oy);
        var visualStartX = (depth === 0) ? (ox - dx * 0.25) : ox;
        var visualStartY = (depth === 0) ? (oy - dy * 0.25) : oy;
        var f0 = focusRem;
        var remF = focusRem;
        var lvl = getCurrentLvl();

        for (var i = 1; i <= 500; i++) {
            x += dx * step;
            y += dy * step;
            if (remF !== null && remF !== undefined) remF -= step;
            var cx = Math.floor(x);
            var cy = Math.floor(y);
            if (cy < 0 || cy >= ROWS || cx < 0 || cx >= COLS) {
                pushSegment(segments, visualStartX, visualStartY, x, y, wl, power, wide, f0, remF);
                return;
            }
            if (lvl.map[cy][cx] === "#") {
                if (depth === 0 && cx === startCellX && cy === startCellY) continue;
                // Embed beam endpoint inside wall for zero-gap hitbox & look
                pushSegment(segments, visualStartX, visualStartY, x + dx * 0.22, y + dy * 0.22, wl, power, wide, f0, remF);
                return;
            }
            for (var d = 0; d < lvl.detectors.length; d++) {
                var det = lvl.detectors[d];
                if (Math.hypot(x - det.x, y - det.y) < 0.28) {
                    var focused = !det.needsFocus || (remF !== null && remF !== undefined && Math.abs(remF) <= 0.62);
                    detHits[d].push({ wl: wl, power: power, focused: focused });
                    pushSegment(segments, visualStartX, visualStartY, det.x, det.y, wl, power, wide, f0, remF);
                    return;
                }
            }
            var key = cx + "," + cy;
            if (key !== ignoreCell) {
                var opt = state.placed.find(function (p) { return p.cx === cx && p.cy === cy; });
                if (opt && hitOptic(x, y, opt)) {
                    var k = opt.kind;
                    var px = cx + 0.5, py = cy + 0.5;
                    if (k === "prism") {
                        var pr = tracePrism(x - dx * 0.32, y - dy * 0.32, dx, dy, cx, cy, opt.angle, 1.5);
                        if (pr && pr.pts.length >= 2) {
                            pushSegment(segments, visualStartX, visualStartY, pr.pts[0][0], pr.pts[0][1], wl, power, wide, f0, remF);
                            for (var ps = 0; ps < pr.pts.length - 1; ps++) {
                                pushSegment(segments, pr.pts[ps][0], pr.pts[ps][1], pr.pts[ps + 1][0], pr.pts[ps + 1][1], wl, power, wide, remF, remF);
                            }
                            tracePacket(pr.ex, pr.ey, pr.odx, pr.ody, power, wl, pol, wide, remF, depth + 1, segments, detHits, key);
                            return;
                        }
                        pushSegment(segments, visualStartX, visualStartY, px, py, wl, power, wide, f0, remF);
                        return;
                    }
                    pushSegment(segments, visualStartX, visualStartY, px, py, wl, power, wide, f0, remF);

                    if (k === "mirror" || (k === "dichroic" && wl === 635)) {
                        var rad = opt.angle * Math.PI / 180;
                        var nx = -Math.sin(rad), ny = Math.cos(rad);
                        var dot = dx * nx + dy * ny;
                        var rdx = dx - 2 * dot * nx, rdy = dy - 2 * dot * ny;
                        var norm = Math.hypot(rdx, rdy) || 1;
                        tracePacket(px, py, rdx / norm, rdy / norm, power, wl, pol, wide, remF, depth + 1, segments, detHits, key);
                        return;
                    }
                    if (k === "dichroic" && wl !== 635) {
                        tracePacket(px, py, dx, dy, power, wl, pol, wide, remF, depth + 1, segments, detHits, key);
                        return;
                    }
                    if (k === "splitter") {
                        var radS = opt.angle * Math.PI / 180;
                        var nxS = -Math.sin(radS), nyS = Math.cos(radS);
                        var dotS = dx * nxS + dy * nyS;
                        var rdxS = dx - 2 * dotS * nxS, rdyS = dy - 2 * dotS * nyS;
                        var normS = Math.hypot(rdxS, rdyS) || 1;
                        tracePacket(px, py, rdxS / normS, rdyS / normS, power * 0.5, wl, pol, wide, remF, depth + 1, segments, detHits, key);
                        tracePacket(px, py, dx, dy, power * 0.5, wl, pol, wide, remF, depth + 1, segments, detHits, key);
                        return;
                    }
                    if (k.indexOf("nd_") === 0) {
                        var od = k === "nd_03" ? 0.3 : (k === "nd_05" ? 0.5 : 1.0);
                        tracePacket(px, py, dx, dy, power * Math.pow(10, -od), wl, pol, wide, remF, depth + 1, segments, detHits, key);
                        return;
                    }
                    if (k === "polarizer") {
                        var delta = (opt.angle - pol) * Math.PI / 180;
                        var pOut = power * Math.pow(Math.cos(delta), 2);
                        tracePacket(px, py, dx, dy, pOut, wl, ((opt.angle % 180) + 180) % 180, wide, remF, depth + 1, segments, detHits, key);
                        return;
                    }
                    if (k === "lens") {
                        tracePacket(px, py, dx, dy, power, wl, pol, true, 4.0, depth + 1, segments, detHits, key);
                        return;
                    }
                }
            }
        }
        pushSegment(segments, visualStartX, visualStartY, x, y, wl, power, wide, f0, remF);
    }

    function traceWarningRay(ox, oy, dx, dy, wl, segments) {
        var step = 0.08;
        var x = ox, y = oy;
        var sx = Math.floor(ox), sy = Math.floor(oy);
        for (var i = 1; i <= 180; i++) {
            x += dx * step;
            y += dy * step;
            var cx = Math.floor(x), cy = Math.floor(y);
            if (isWall(cx, cy)) {
                if (cx === sx && cy === sy) continue;
                break;
            }
        }
        segments.push({ x1: ox, y1: oy, x2: x, y2: y, warning: true, wl: wl || 635, power: 0 });
    }

    // -----------------------------------------------------------------------
    // 3D Beam Rendering (Red 635nm, Green 532nm, Phosphor IR 1064nm Reveal)
    // -----------------------------------------------------------------------
    var matWarn = new THREE.MeshBasicMaterial({ color: 0xffd60a, transparent: true, opacity: 0.45 });
    var matRed = new THREE.MeshBasicMaterial({ color: 0xff1e4d });
    var matGreen = new THREE.MeshBasicMaterial({ color: 0x10b981 });
    var matIRPhosphor = new THREE.MeshBasicMaterial({ color: 0x39ff14 });
    var matIREndDot = new THREE.MeshBasicMaterial({ color: 0x84cc16, transparent: true, opacity: 0.72 });

    function clipSegmentToCircle(x1, y1, x2, y2, cx, cy, r) {
        var dx = x2 - x1, dy = y2 - y1;
        var fx = x1 - cx, fy = y1 - cy;
        var a = dx * dx + dy * dy;
        if (a < 1e-8) return null;
        var b = 2 * (fx * dx + fy * dy);
        var c = (fx * fx + fy * fy) - r * r;
        var disc = b * b - 4 * a * c;
        if (disc <= 0) return null;
        var sd = Math.sqrt(disc);
        var t1 = Math.max(0, (-b - sd) / (2 * a));
        var t2 = Math.min(1, (-b + sd) / (2 * a));
        if (t2 <= t1 + 0.002) return null;
        return { x1: x1 + dx * t1, y1: y1 + dy * t1, x2: x1 + dx * t2, y2: y1 + dy * t2 };
    }

    function beamRadiusAt(seg, fRem) {
        if (!seg.wide) return 0.032;
        if (fRem === null || fRem === undefined) return 0.058;
        var ratio = Math.min(1.15, Math.abs(fRem) / 4.0);
        return 0.014 + 0.044 * ratio;
    }

    var scatterTexture = (function () {
        var c = document.createElement("canvas");
        c.width = 8; c.height = 64;
        var g = c.getContext("2d");
        var stop = g.createLinearGradient(0, 0, 0, 64);
        stop.addColorStop(0, "#ffffff00");
        stop.addColorStop(0.5, "#ffffffbd");
        stop.addColorStop(1, "#ffffff00");
        g.fillStyle = stop;
        g.fillRect(0, 0, 8, 64);
        return new THREE.CanvasTexture(c);
    })();
    var beamGlows = [];
    var glowPlane = new THREE.PlaneGeometry(1, 1);
    var activeGlows = 0;
    function addBeamGlow(seg, mat) {
        var strip = beamGlows[activeGlows];
        if (!strip) {
            strip = new THREE.Mesh(glowPlane, new THREE.MeshBasicMaterial({
                map: scatterTexture, transparent: true, opacity: 0.33, depthWrite: false,
                blending: THREE.AdditiveBlending, toneMapped: false
            }));
            strip.rotation.order = "YXZ";
            strip.rotation.x = -Math.PI / 2;
            scene.add(strip);
            beamGlows.push(strip);
        }
        activeGlows++;
        var dx = seg.x2 - seg.x1, dz = seg.y2 - seg.y1;
        strip.material.color.copy(mat.color);
        strip.scale.set(Math.hypot(dx, dz), 0.48, 1);
        strip.rotation.y = -Math.atan2(dz, dx);
        strip.position.set(toWorldX((seg.x1 + seg.x2) / 2), 0.009, toWorldZ((seg.y1 + seg.y2) / 2));
        strip.visible = true;
    }

    function addBeamCylinder(x1, y1, x2, y2, rStart, rEnd, mat) {
        var a = new THREE.Vector3(toWorldX(x1), 0.25, toWorldZ(y1));
        var b = new THREE.Vector3(toWorldX(x2), 0.25, toWorldZ(y2));
        var dist = a.distanceTo(b);
        if (dist < 0.02) return;
        var cyl = new THREE.Mesh(new THREE.CylinderGeometry(rEnd, rStart, dist, 8), mat);
        cyl.position.copy(a).add(b).multiplyScalar(0.5);
        cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
        beamGroup.add(cyl);
    }

    function updateBeams3D(segments) {
        while (beamGroup.children.length) {
            var ch = beamGroup.children[0];
            beamGroup.remove(ch);
            ch.geometry.dispose();
        }
        for (var k = 0; k < activeGlows; k++) beamGlows[k].visible = false;
        activeGlows = 0;
        var irSpot = state.irCursorWorld;
        segments.forEach(function (seg) {
            if (seg.wl === 1064) {
                // 1064nm IR beam is invisible in air; scatter spot marks wall terminus & IR card reveals local beam in phosphor green!
                if (!seg.warning) {
                    var dot = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 8), matIREndDot);
                    dot.position.set(toWorldX(seg.x2 - (seg.x2 - seg.x1) * 0.04), 0.25, toWorldZ(seg.y2 - (seg.y2 - seg.y1) * 0.04));
                    beamGroup.add(dot);
                }
                if (irSpot) {
                    var clipped = clipSegmentToCircle(seg.x1, seg.y1, seg.x2, seg.y2, irSpot.gx, irSpot.gy, IR_CARD_RADIUS);
                    if (clipped) {
                        addBeamCylinder(clipped.x1, clipped.y1, clipped.x2, clipped.y2, seg.warning ? 0.015 : 0.036, seg.warning ? 0.015 : 0.036, seg.warning ? matWarn : matIRPhosphor);
                    }
                }
                return;
            }
            var mat = seg.warning ? matWarn : (seg.wl === 532 ? matGreen : matRed);
            var rStart = seg.warning ? 0.015 : beamRadiusAt(seg, seg.fStart);
            var rEnd = seg.warning ? 0.015 : beamRadiusAt(seg, seg.fEnd);
            addBeamCylinder(seg.x1, seg.y1, seg.x2, seg.y2, rStart, rEnd, mat);
            if (!seg.warning) addBeamGlow(seg, mat);
        });
    }

    // -----------------------------------------------------------------------
    // Level Loading, Pre-Level Briefing & Encrypted /start/ Flow
    // -----------------------------------------------------------------------
    function countPlaced(kind) {
        return state.placed.filter(function (p) { return p.kind === kind; }).length;
    }

    function getOfficialUsed(levelId) {
        return Number(state.attemptsByLevel[String(levelId)] || 0);
    }

    function getAttemptLabel(levelId) {
        var used = getOfficialUsed(levelId);
        if (used >= OFFICIAL_ATTEMPTS) return "تمرین آزاد (بدون ثبت امتیاز)";
        return (used === 0 ? "۱ از ۲" : "۲ از ۲");
    }

    function hideOverlay() { if (overlayEl) overlayEl.setAttribute("hidden", ""); }
    function showOverlay(title, desc, btnText, onBtn) {
        if (!overlayEl) return;
        overlayTitle.textContent = title;
        overlayDesc.textContent = desc;
        overlayBtn.disabled = false;
        overlayBtn.textContent = btnText;
        overlayBtn.onclick = onBtn;
        overlayEl.removeAttribute("hidden");
    }

    function applyVariantToActiveLevel(lvl, v) {
        if (!lvl || !v || !Object.keys(v).length) return;
        if (lvl.id === 5 && lvl.lasers[0] && lvl.detectors[0]) {
            lvl.lasers[0].power = v.power;
            lvl.detectors[0].targetPower = v.target;
            lvl.detectors[0].tolPower = v.tol;
            lvl.detectors[0].label = "Target: " + v.target + " ± " + v.tol + " mW";
            lvl.hint = "لیزر چرخان + فتودتکتور قفل (" + v.power + " mW)";
        } else if (lvl.id === 6 && lvl.lasers[0] && lvl.detectors[0]) {
            lvl.lasers[0].power = v.power;
            lvl.detectors[0].targetPower = v.target;
            lvl.detectors[0].tolPower = v.tol;
            lvl.detectors[0].label = "Target: " + v.target + " ± " + v.tol + " mW";
            lvl.hint = "P₀ = " + v.power + " mW · λ = 635 nm · n₁ = 1.0, n₂ = 1.5";
        } else if (lvl.id === 7 && lvl.lasers[0] && lvl.detectors[0]) {
            lvl.lasers[0].power = v.power;
            lvl.detectors[0].targetPower = v.target;
            lvl.detectors[0].tolPower = v.tol;
            lvl.detectors[0].label = "Target: " + v.target + " ± " + v.tol + " mW";
            lvl.hint = "P₀ = " + v.power + " mW · λ = 635 nm · فیلترهای OD = 0.3, 0.5, 1.0";
        } else if (lvl.id === 8 && lvl.lasers[0] && lvl.detectors.length >= 2) {
            lvl.lasers[0].power = v.power;
            lvl.lasers[0].pol = v.pol;
            lvl.detectors[0].targetPower = v.d1_target;
            lvl.detectors[0].tolPower = v.d1_tol;
            lvl.detectors[0].label = "Target: " + v.d1_target + " ± " + v.d1_tol + " mW";
            lvl.detectors[1].targetPower = v.d2_target;
            lvl.detectors[1].tolPower = v.d2_tol;
            lvl.detectors[1].label = "Target: " + v.d2_target + " ± " + v.d2_tol + " mW";
            lvl.hint = "P₀ = " + v.power + " mW · λ = 635 nm · قطبش " + v.pol + "°";
        } else if (lvl.id === 9 && lvl.lasers[0] && lvl.detectors[0]) {
            lvl.lasers[0].power = v.p_red;
            lvl.lasers[0].power2 = v.p_green;
            lvl.detectors[0].targetPower = v.target;
            lvl.detectors[0].tolPower = v.tol;
            lvl.detectors[0].label = "λ=532nm · " + v.target + "±" + v.tol + "mW · Focus";
            lvl.hint = "λ₁ = 635 nm (" + v.p_red + " mW) + λ₂ = 532 nm (" + v.p_green + " mW) + 1064nm IR · f = 4 M6";
        } else if (lvl.id === 10 && lvl.lasers[0] && lvl.detectors.length >= 2) {
            lvl.lasers[0].power = v.p_red;
            lvl.lasers[0].pol = v.pol;
            lvl.lasers[0].power2 = v.p_green;
            lvl.detectors[0].targetPower = v.d_green_target;
            lvl.detectors[0].tolPower = v.d_green_tol;
            lvl.detectors[0].label = "532nm · " + v.d_green_target + "±" + v.d_green_tol + "mW · Focus";
            lvl.detectors[1].targetPower = v.d_red_target;
            lvl.detectors[1].tolPower = v.d_red_tol;
            lvl.detectors[1].label = "635nm · " + v.d_red_target + "±" + v.d_red_tol + "mW";
            lvl.hint = "635nm (" + v.p_red + "mW, " + v.pol + "°) + 532nm (" + v.p_green + "mW, Wide) + 1064nm IR · f = 4 M6";
        }
    }

    function updateBriefingReplayBtn(lvl) {
        if (!briefReplayBtn) return;
        var used = getOfficialUsed(lvl.id);
        var hasReplay = !!(state.boardData && state.boardData.replay_available && state.boardData.replay_available[String(lvl.id)]);
        if (used < OFFICIAL_ATTEMPTS) {
            briefReplayBtn.disabled = true;
            briefReplayBtn.textContent = "🔒 تماشای بازپخش نفر اول (پس از اتمام ۲ تلاش امتیازی)";
        } else if (!hasReplay) {
            briefReplayBtn.disabled = false;
            briefReplayBtn.textContent = "🎬 تماشای بازپخش نفر اول (بررسی سرور)";
        } else {
            briefReplayBtn.disabled = false;
            briefReplayBtn.textContent = "🎬 تماشای بازپخش حرکت نفر اول ←";
        }
    }

    function showBriefing(lvl) {
        if (!briefingEl) {
            beginRun(lvl);
            return;
        }
        hideOverlay();
        var used = getOfficialUsed(lvl.id);
        var isPractice = used >= OFFICIAL_ATTEMPTS;
        if (briefTitleEl) briefTitleEl.textContent = "مرحله " + lvl.id + " — " + lvl.name;
        if (briefMultEl) briefMultEl.textContent = "ضریب امتیاز ×" + lvl.mult.toFixed(1);
        if (briefAttemptEl) {
            briefAttemptEl.textContent = isPractice
                ? "حالت تمرین آزاد (۲ تلاش امتیازی ثبت شده است)"
                : ("تلاش امتیازی " + (used + 1) + " از " + OFFICIAL_ATTEMPTS);
            briefAttemptEl.classList.toggle("is-practice", isPractice);
        }
        if (briefSpecsEl) {
            var invList = Object.keys(lvl.inventory || {}).map(function (k) {
                return (TOOL_NAMES[k] || k) + " ×" + lvl.inventory[k];
            }).join(" | ");
            briefSpecsEl.textContent = (lvl.id >= 5 ? "اعداد آزمایش در هر تلاش منحصربه‌فرد انتخاب می‌شود · " : "") + lvl.hint + (invList ? ("  ||  موجودی: " + invList) : "");
        }
        if (briefWarnEl) {
            if (lvl.detectors && lvl.detectors.length > 0) briefWarnEl.removeAttribute("hidden");
            else briefWarnEl.setAttribute("hidden", "");
        }
        updateBriefingReplayBtn(lvl);
        briefingEl.removeAttribute("hidden");
    }

    function hideBriefing() {
        if (briefingEl) briefingEl.setAttribute("hidden", "");
    }

    function startReplay(levelId) {
        if (!replayUrlTpl) return;
        var url = replayUrlTpl.replace("__LEVEL__", String(levelId));
        fetch(url, { credentials: "same-origin" })
            .then(function (r) { return r.json().catch(function () { return null; }); })
            .then(function (data) {
                if (!data || !data.ok || !data.replay_data || !Array.isArray(data.replay_data.frames) || !data.replay_data.frames.length) {
                    var msg = (data && data.error === "complete_two_attempts_first")
                        ? "برای جلوگیری از لو رفتن جواب، بازپخش تنها پس از تکمیل ۲ تلاش امتیازی شما باز می‌شود."
                        : "هنوز بازپخشی برای نفر اول این مرحله ثبت نشده است.";
                    if (briefSpecsEl && briefingEl && !briefingEl.hasAttribute("hidden")) {
                        briefSpecsEl.textContent = msg;
                    } else {
                        setMouseTelemetry(msg, false, "alert");
                    }
                    return;
                }
                loadLevel(levelId - 1, true, { skipStartApi: true });
                hideBriefing();
                hideOverlay();
                state.running = false;
                state.replayMode = true;
                resetOperator("بازپخش");
                state.replayData = data.replay_data;
                state.replayCursor = 0;
                state.replayOpticIdx = 0;
                state.replayChampName = data.champion_name || "رکورددار";
                state.replayDuration = data.replay_data.frames[data.replay_data.frames.length - 1].t || 1;
                if (data.variant) {
                    applyVariantToActiveLevel(state.activeLvl, data.variant);
                    buildLevel3D();
                }
                if (levelHintEl) levelHintEl.textContent = "🎬 بازپخش رکورد " + state.replayChampName + " — " + state.activeLvl.hint;
                if (replayBarEl) replayBarEl.removeAttribute("hidden");
                if (replayLabelEl) replayLabelEl.textContent = "🎬 بازپخش نفر اول: " + state.replayChampName + " (" + data.score + " امتیاز · " + data.time_s + "s)";
            })
            .catch(function () {});
    }

    if (briefReplayBtn) {
        briefReplayBtn.addEventListener("click", function () {
            startReplay(getCurrentLvl().id);
        });
    }
    if (replayExitBtn) {
        replayExitBtn.addEventListener("click", function () {
            loadLevel(state.levelIdx, false);
        });
    }

    function sendPauseAction(action) {
        if (!pauseUrl || !state.runToken) return;
        fetch(pauseUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
            body: JSON.stringify({ run_token: state.runToken, action: action })
        }).catch(function () {});
    }

    function pushReplayFrame(force) {
        var maxFrames = 2200;
        var tNow = Number((state.elapsedMs / 1000).toFixed(2));
        var frame = {
            t: tNow,
            x: Number(state.mouse.x.toFixed(2)),
            y: Number(state.mouse.y.toFixed(2)),
            a: Number(state.mouse.angle.toFixed(2))
        };
        if (state.replayFrames.length >= maxFrames) {
            if (!force) {
                // Thin early trajectory slightly so long runs (>5 min) still capture up to Exit E
                if (state.replayFrames.length >= maxFrames) {
                    var rmIdx = Math.floor(state.replayFrames.length * 0.25);
                    if (rmIdx > 1 && rmIdx < state.replayFrames.length - 10) {
                        var prevF = state.replayFrames[rmIdx - 1];
                        var nextF = state.replayFrames[rmIdx + 1];
                        if ((nextF.t - prevF.t) <= 0.60 && Math.hypot(nextF.x - prevF.x, nextF.y - prevF.y) <= 2.2) {
                            state.replayFrames.splice(rmIdx, 1);
                        }
                    }
                }
                if (state.replayFrames.length >= maxFrames) return;
            } else {
                state.replayFrames[state.replayFrames.length - 1] = frame;
                return;
            }
        }
        state.replayFrames.push(frame);
    }

    function setPaused(on, skipApi) {
        var wasPaused = !!state.paused;
        var next = !!on;
        if (next && (!state.running || state.completed || state.replayMode)) next = false;
        state.paused = next;
        if (next) root.classList.remove("is-playing");
        resetOperator(next ? "توقف آزمایش" : "در حال رصد");
        if (next) {
            if (!wasPaused && state.running) {
                state.runPausedAtMs = performance.now();
            }
            state.keys = {};
            state.mouse.vx = 0;
            state.mouse.vy = 0;
            canvas.classList.add("is-paused");
            if (pauseBtn) {
                pauseBtn.classList.add("is-paused");
                pauseBtn.textContent = "▶ ادامه";
            }
            if (pauseOverlayEl) pauseOverlayEl.removeAttribute("hidden");
            setMouseTelemetry("بازی متوقف شد", false, null);
            if (!skipApi) sendPauseAction("pause");
        } else {
            if (wasPaused && state.runPausedAtMs > 0) {
                state.runPausedTotalMs += Math.max(0, performance.now() - state.runPausedAtMs);
                state.runPausedAtMs = 0;
            }
            canvas.classList.remove("is-paused");
            if (pauseBtn) {
                pauseBtn.classList.remove("is-paused");
                pauseBtn.textContent = "⏸ توقف";
            }
            if (pauseOverlayEl) pauseOverlayEl.setAttribute("hidden", "");
            state.lastTs = performance.now();
            if (!skipApi) sendPauseAction("resume");
        }
    }

    function exitGame() {
        setFullFrame(false);
        if (document.fullscreenElement && document.exitFullscreen) {
            try { Promise.resolve(document.exitFullscreen()).catch(function () {}); } catch (e) {}
        }
        window.location.assign(exitUrl);
    }

    if (pauseBtn) pauseBtn.addEventListener("click", function () { setPaused(!state.paused); });
    if (resumeBtn) resumeBtn.addEventListener("click", function () { setPaused(false); });
    if (pauseRestartBtn) pauseRestartBtn.addEventListener("click", function () {
        setPaused(false, true);
        loadLevel(state.levelIdx, true);
    });
    if (exitBtn) exitBtn.addEventListener("click", exitGame);
    if (pauseExitBtn) pauseExitBtn.addEventListener("click", exitGame);

    function beginRun(lvl, retryLeft) {
        var retries = typeof retryLeft === "number" ? retryLeft : 1;
        hideBriefing();
        hideOverlay();
        setPaused(false, true);
        state.runToken = "";
        state.elapsedMs = 0;
        state.timeAcc = 0;
        state.runWallStartMs = performance.now();
        state.runPausedAtMs = 0;
        state.runPausedTotalMs = 0;
        state.lastCellKey = Math.floor(state.mouse.x) + "," + Math.floor(state.mouse.y);
        state.running = true;
        state.replayFrames = [{
            t: 0,
            x: Number(state.mouse.x.toFixed(2)),
            y: Number(state.mouse.y.toFixed(2)),
            a: Number(state.mouse.angle.toFixed(2))
        }];
        state.replayOptics = [{ t: 0, placed: [] }];
        state.replaySampleAcc = 0;
        if (!startUrl) return;
        fetch(startUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
            body: JSON.stringify({ level: lvl.id })
        })
            .then(function (r) {
                return r.json().catch(function () { return null; }).then(function (data) {
                    return { ok: r.ok, status: r.status, data: data };
                });
            })
            .then(function (res) {
                if (LEVELS[state.levelIdx].id !== lvl.id) return;
                var data = res.data;
                if (res.ok && data && data.ok && data.run_token) {
                    state.runToken = data.run_token;
                    state.attemptsByLevel[String(lvl.id)] = data.official_used;
                    if (data.max_unlocked) state.maxUnlocked = Math.max(state.maxUnlocked, Number(data.max_unlocked));
                    state.variantIndex = Number(data.variant_index || 0);
                    state.variantData = data.variant || {};
                    applyVariantToActiveLevel(state.activeLvl, state.variantData);
                    buildLevel3D();
                    if (levelHintEl) {
                        levelHintEl.textContent = "🔬 مرحله " + state.activeLvl.id + " (" + state.activeLvl.name + ") — " + state.activeLvl.hint + " | ضریب سختی ×" + state.activeLvl.mult.toFixed(1);
                    }
                    renderLevelButtons();
                    updateHud();
                    return;
                }
                if (res.status === 403 && data && data.error === "level_locked") {
                    if (data.max_unlocked) state.maxUnlocked = Math.max(1, Math.min(LEVELS.length, Number(data.max_unlocked)));
                    var fallbackIdx = Math.max(0, Math.min(LEVELS.length - 1, state.maxUnlocked - 1));
                    setMouseTelemetry("مرحله " + lvl.id + " هنوز قفل است؛ ابتدا مرحله " + state.maxUnlocked + " را تکمیل کنید.", false, "alert");
                    loadLevel(fallbackIdx, false);
                    return;
                }
                if (retries > 0 && res.status >= 500) {
                    beginRun(lvl, retries - 1);
                    return;
                }
                state.running = false;
                showOverlay(
                    "خطا در اتصال به سرور آزمایشگاه",
                    (data && data.error === "unauthorized")
                        ? "نشست کاربری شما منقضی شده است. لطفاً دوباره وارد حساب خود شوید."
                        : "شروع نشست این مرحله در سرور ثبت نشد (" + (data && data.error ? data.error : ("کد " + res.status)) + ").",
                    "↻ تلاش مجدد همین مرحله",
                    function () { loadLevel(state.levelIdx, false); }
                );
            })
            .catch(function () {
                if (LEVELS[state.levelIdx].id !== lvl.id) return;
                if (retries > 0) {
                    setTimeout(function () { beginRun(lvl, retries - 1); }, 350);
                    return;
                }
                state.running = false;
                showOverlay(
                    "خطای شبکه هنگام شروع مرحله",
                    "ارتباط با سرور برای دریافت نشست مرحله برقرار نشد.",
                    "↻ تلاش مجدد همین مرحله",
                    function () { loadLevel(state.levelIdx, false); }
                );
            });
    }

    if (briefStartBtn) {
        briefStartBtn.addEventListener("click", function () {
            beginRun(getCurrentLvl());
        });
    }

    function loadLevel(idx, skipBriefing, opts) {
        setPaused(false, true);
        state.levelIdx = idx;
        state.activeLvl = JSON.parse(JSON.stringify(LEVELS[idx]));
        var lvl = state.activeLvl;
        var invKeys = Object.keys(lvl.inventory || {});
        state.placed = [];
        state.selectedTool = invKeys.length ? invKeys[0] : null;
        state.removeMode = false;
        state.ghostAngle = 45;
        state.hoverCell = null;
        state.lastEditedOptic = null;
        state.platesState = {};
        state.pulses = 0;
        state.pulseAnims = [];
        state.laserHits = 0;
        state.detectorBurns = 0;
        state.overheats = 0;
        state.heat = 0;
        state.overheatLock = 0;
        state.holdPulseTimer = 0;
        state.anyOverloadWarned = false;
        state.tookRiskPath = false;
        state.replayFrames = [];
        state.replayOptics = [];
        state.replaySampleAcc = 0;
        state.lastCellKey = "";
        state.replayMode = false;
        state.replayData = null;
        state.replayCursor = 0;
        state.replayOpticIdx = 0;
        state.elapsedMs = 0;
        state.runWallStartMs = 0;
        state.runPausedAtMs = 0;
        state.runPausedTotalMs = 0;
        state.timeAcc = 0;
        state.completed = false;
        state.running = false;
        state.detectorsLit = {};
        state.detBadTimer = {};
        state.detTickAccum = 0;
        state.shockwave = 0;
        state.warnCooldown = 0;
        state.runToken = "";
        state.variantIndex = 0;
        state.variantData = {};
        if (replayBarEl) replayBarEl.setAttribute("hidden", "");
        if (overlayBadgesEl) overlayBadgesEl.setAttribute("hidden", "");

        for (var y = 0; y < ROWS; y++) {
            for (var x = 0; x < COLS; x++) {
                var ch = lvl.map[y][x];
                if (ch === "S") {
                    state.start = { x: x + 0.5, y: y + 0.5 };
                    state.mouse = { x: x + 0.5, y: y + 0.5, vx: 0, vy: 0, angle: 0, stride: 0, bank: 0 };
                    state.post = { x: 0.35, y: y + 0.5 };
                } else if (ch === "E") {
                    state.exit = { x: x + 0.5, y: y + 0.5 };
                }
            }
        }
        buildLevel3D();
        rebuildPlaced3D();
        updateGhostPreview();
        renderLevelButtons();
        renderToolbar();
        if (levelHintEl) {
            levelHintEl.textContent = "🔬 مرحله " + lvl.id + " (" + lvl.name + ") — " + lvl.hint + " | ضریب سختی ×" + lvl.mult.toFixed(1);
        }
        moveMouse(0.016);
        updateBeams3D([]);
        updateHud();
        setMouseTelemetry("آماده به حرکت", false, null);
        resetOperator("آمادهٔ شروع");
        if (skipBriefing) {
            hideBriefing();
            hideOverlay();
            if (!opts || !opts.skipStartApi) beginRun(lvl);
        } else {
            showBriefing(lvl);
        }
    }

    function renderLevelButtons() {
        if (!levelBarEl) return;
        levelBarEl.innerHTML = "";
        LEVELS.forEach(function (lvl, idx) {
            var lvlScore = Number(state.cleared[String(lvl.id)] || 0);
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "opto-lvl-btn";
            if (idx === state.levelIdx) btn.classList.add("active");
            if (lvlScore > 0) btn.classList.add("cleared");
            btn.disabled = (idx + 1) > state.maxUnlocked;
            btn.textContent = lvlScore > 0 ? ("✔ مرحله " + lvl.id + " (" + lvlScore + ")") : ("مرحله " + lvl.id);
            btn.title = lvl.name + (lvlScore > 0 ? (" — تکمیل‌شده (بهترین امتیاز: " + lvlScore + " — برای تکرار کلیک کنید)") : "");
            btn.addEventListener("click", function () { loadLevel(idx, false); });
            levelBarEl.appendChild(btn);
        });
    }

    // -----------------------------------------------------------------------
    // 15° Precision Rotation + Toolbar + HTML5 Drag & Drop
    // -----------------------------------------------------------------------
    var activeDragTool = null;

    function rotateActiveOptic(deltaDeg) {
        if (state.paused) return;
        var stepDeg = typeof deltaDeg === "number" ? deltaDeg : 15;
        var target = null;
        if (state.hoverCell) {
            target = state.placed.find(function (p) {
                return p.cx === state.hoverCell.cx && p.cy === state.hoverCell.cy;
            }) || null;
        }
        if (!target && state.lastEditedOptic && state.placed.indexOf(state.lastEditedOptic) >= 0) {
            target = state.lastEditedOptic;
        }
        if (target && ROTATABLE_KINDS[target.kind]) {
            target.angle = (((target.angle + stepDeg) % 180) + 180) % 180;
            state.lastEditedOptic = target;
            sfx.rotate();
            rebuildPlaced3D();
            renderToolbar();
            return;
        }
        state.ghostAngle = (((state.ghostAngle + stepDeg) % 180) + 180) % 180;
        sfx.rotate();
        updateGhostPreview();
        renderToolbar();
    }

    function renderToolbar() {
        var lvl = LEVELS[state.levelIdx];
        var keys = Object.keys(lvl.inventory || {});
        var invTotal = getInventoryTotal(lvl);
        var usedCount = state.placed.length;

        if (economyBadgeEl) {
            if (invTotal === 0) {
                economyBadgeEl.textContent = "تست رفلکس و مدیریت دمای منبع لیزر";
                economyBadgeEl.className = "opto-economy-badge is-empty";
            } else {
                economyBadgeEl.textContent = "درگ روی حفره M6 · گام ۱۵° · باقیمانده: " + (invTotal - usedCount) + " از " + invTotal;
                economyBadgeEl.className = usedCount < invTotal ? "opto-economy-badge" : "opto-economy-badge is-partial";
            }
        }

        if (toolsEl) {
            toolsEl.innerHTML = "";
            if (!keys.length) {
                toolsEl.innerHTML = '<div class="opto-tool-count" style="text-align:center;padding:8px;">در این مرحله المان اپتیکی فعال نیست.</div>';
            }
            keys.forEach(function (kind) {
                var maxCount = lvl.inventory[kind] || 0;
                var left = maxCount - countPlaced(kind);
                var btn = document.createElement("button");
                btn.type = "button";
                btn.draggable = left > 0;
                btn.dataset.toolKind = kind;
                btn.className = "opto-tool-btn"
                    + (!state.removeMode && state.selectedTool === kind ? " active" : "")
                    + (left <= 0 ? " is-used-up" : "");
                btn.innerHTML = '<span class="opto-tool-ico" aria-hidden="true">' + (TOOL_ICONS[kind] || "") + "</span>"
                    + '<span class="opto-tool-meta">'
                    + '<span class="opto-tool-name">' + TOOL_NAMES[kind] + "</span>"
                    + '<span class="opto-tool-count">' + (TOOL_SHORT_TAGS[kind] || "") + " · باقی‌مانده: " + left + " از " + maxCount + "</span>"
                    + "</span>";
                btn.addEventListener("click", function () {
                    state.removeMode = false;
                    state.selectedTool = kind;
                    updateGhostPreview();
                    renderToolbar();
                });
                btn.addEventListener("dragstart", function (ev) {
                    if (left <= 0) { ev.preventDefault(); return; }
                    activeDragTool = kind;
                    state.removeMode = false;
                    state.selectedTool = kind;
                    btn.classList.add("is-dragging");
                    if (ev.dataTransfer) {
                        ev.dataTransfer.effectAllowed = "copy";
                        ev.dataTransfer.setData("text/plain", kind);
                    }
                });
                btn.addEventListener("dragend", function () {
                    activeDragTool = null;
                    btn.classList.remove("is-dragging");
                    updateGhostPreview();
                });
                toolsEl.appendChild(btn);
            });
        }

        if (toolActionsEl) {
            toolActionsEl.innerHTML = "";
            if (keys.length > 0) {
                var sel = (state.lastEditedOptic && state.placed.indexOf(state.lastEditedOptic) >= 0) ? state.lastEditedOptic : null;
                var readout = document.createElement("div");
                readout.className = "opto-sel-readout";
                readout.textContent = sel
                    ? ((TOOL_NAMES[sel.kind] || sel.kind) + (ROTATABLE_KINDS[sel.kind] ? (" · زاویه θ = " + sel.angle + "°") : ""))
                    : ("زاویه پیش‌نمایش: θ = " + state.ghostAngle + "°");
                toolActionsEl.appendChild(readout);

                var rotRow = document.createElement("div");
                rotRow.className = "opto-rot-row";
                var rotL = document.createElement("button");
                rotL.type = "button";
                rotL.className = "opto-btn";
                rotL.title = "چرخش -15° (کلید Q)";
                rotL.innerHTML = TOOL_ICONS.rotateL + "<span>-۱۵° (Q)</span>";
                rotL.addEventListener("click", function () { rotateActiveOptic(-15); });
                var rotR = document.createElement("button");
                rotR.type = "button";
                rotR.className = "opto-btn";
                rotR.title = "چرخش +15° (کلید E یا R)";
                rotR.innerHTML = TOOL_ICONS.rotateR + "<span>+۱۵° (E)</span>";
                rotR.addEventListener("click", function () { rotateActiveOptic(15); });
                rotRow.appendChild(rotL);
                rotRow.appendChild(rotR);
                toolActionsEl.appendChild(rotRow);

                var rmBtn = document.createElement("button");
                rmBtn.type = "button";
                rmBtn.className = "opto-btn danger" + (state.removeMode ? " active" : "");
                rmBtn.innerHTML = TOOL_ICONS.remove + "<span>" + (state.removeMode ? "حالت برداشتن: روشن" : "برگرداندن المان") + "</span>";
                rmBtn.addEventListener("click", function () {
                    state.removeMode = !state.removeMode;
                    updateGhostPreview();
                    renderToolbar();
                });
                toolActionsEl.appendChild(rmBtn);
            }

            if (state.placed.length > 0) {
                var clearBtn = document.createElement("button");
                clearBtn.type = "button";
                clearBtn.className = "opto-btn";
                clearBtn.innerHTML = TOOL_ICONS.clear + "<span>جمع‌آوری همه</span>";
                clearBtn.addEventListener("click", function () {
                    state.placed = [];
                    state.lastEditedOptic = null;
                    state.removeMode = false;
                    var invKeys = Object.keys(lvl.inventory || {});
                    if (invKeys.length) state.selectedTool = invKeys[0];
                    sfx.remove();
                    rebuildPlaced3D();
                    updateGhostPreview();
                    renderToolbar();
                    updateHud();
                });
                toolActionsEl.appendChild(clearBtn);
            }
        }
        if (hudElements) hudElements.textContent = usedCount + " / " + invTotal;
    }

    // Canvas HTML5 Drag & Drop support
    var canvasWrap = canvas.parentElement;
    if (canvasWrap) {
        canvasWrap.addEventListener("dragover", function (ev) {
            if (!activeDragTool) return;
            ev.preventDefault();
            if (ev.dataTransfer) ev.dataTransfer.dropEffect = "copy";
            state.hoverCell = pickBoardCell(ev.clientX, ev.clientY);
            updateGhostPreview(activeDragTool);
        });
        canvasWrap.addEventListener("drop", function (ev) {
            if (state.paused) return;
            var kind = activeDragTool || (ev.dataTransfer && ev.dataTransfer.getData("text/plain"));
            activeDragTool = null;
            if (!kind || !TOOL_NAMES[kind]) return;
            ev.preventDefault();
            var cell = pickBoardCell(ev.clientX, ev.clientY);
            if (!cell || !canPlaceCell(cell.cx, cell.cy)) {
                updateGhostPreview();
                return;
            }
            placeOpticAt(cell.cx, cell.cy, kind);
        });
    }

    function placeOpticAt(cx, cy, kind) {
        if (state.paused) return false;
        var lvl = LEVELS[state.levelIdx];
        var maxCount = (lvl.inventory && lvl.inventory[kind]) || 0;
        if (countPlaced(kind) >= maxCount || !canPlaceCell(cx, cy)) return false;
        var opt = {
            cx: cx,
            cy: cy,
            kind: kind,
            angle: ROTATABLE_KINDS[kind] ? state.ghostAngle : 0
        };
        state.placed.push(opt);
        state.lastEditedOptic = opt;
        state.removeMode = false;
        if (countPlaced(kind) >= maxCount) {
            var keys = Object.keys(lvl.inventory || {});
            var nextTool = keys.find(function (k) { return (lvl.inventory[k] || 0) - countPlaced(k) > 0; });
            if (nextTool) state.selectedTool = nextTool;
        }
        sfx.snap();
        rebuildPlaced3D();
        updateGhostPreview();
        renderToolbar();
        updateHud();
        return true;
    }

    function updateHud() {
        root.classList.toggle("is-playing", (state.running || state.replayMode) && !state.paused);
        var lvl = getCurrentLvl();
        var elapsedS = state.elapsedMs / 1000;
        var invTotal = getInventoryTotal(lvl);
        var totalErrors = state.laserHits + state.detectorBurns + state.overheats;
        var hasIR = (lvl.lasers || []).some(function (ls) { return ls.wl === 1064; });

        if (hudLevel) hudLevel.textContent = lvl.id + " / " + LEVELS.length;
        if (hudAttempt) hudAttempt.textContent = getAttemptLabel(lvl.id);
        if (hudAttemptPill) {
            var isPrac = getOfficialUsed(lvl.id) >= OFFICIAL_ATTEMPTS;
            hudAttemptPill.classList.toggle("is-warning", isPrac);
        }
        if (hudTime) hudTime.textContent = elapsedS.toFixed(1) + "s";
        if (hudHeat) hudHeat.textContent = Math.round(Math.min(100, state.heat)) + "%";
        if (hudHeatMeter) hudHeatMeter.style.width = Math.max(0, Math.min(100, state.heat)) + "%";
        if (hudHeatPill) {
            hudHeatPill.classList.toggle("is-overheat", state.overheatLock > 0);
            hudHeatPill.classList.toggle("is-warm", state.overheatLock <= 0 && state.heat >= 68);
        }
        if (hudDetectors) {
            var litCount = Object.keys(state.detectorsLit || {}).filter(function (k) { return !!state.detectorsLit[k]; }).length;
            hudDetectors.textContent = litCount + " / " + (lvl.detectors ? lvl.detectors.length : 0);
        }
        if (hudPulses) hudPulses.textContent = String(state.pulses);
        if (hudErrors) hudErrors.textContent = String(totalErrors);
        if (hudErrorsPill) {
            hudErrorsPill.classList.toggle("is-warning", totalErrors > 0 && totalErrors < 3);
            hudErrorsPill.classList.toggle("is-danger", totalErrors >= 3);
        }
        if (hudElements) hudElements.textContent = state.placed.length + " / " + invTotal;
        if (hudScore) hudScore.textContent = String(state.totalScore);
        if (hudIrPill) {
            if (hasIR) hudIrPill.removeAttribute("hidden");
            else hudIrPill.setAttribute("hidden", "");
        }
        if (hudGatePill && hudGate) {
            var maxGate = 0;
            Object.keys(state.platesState || {}).forEach(function (g) {
                if (state.platesState[g] > maxGate) maxGate = state.platesState[g];
            });
            if (maxGate > 0) {
                hudGatePill.removeAttribute("hidden");
                hudGate.textContent = maxGate.toFixed(1) + "s";
            } else {
                hudGatePill.setAttribute("hidden", "");
            }
        }
    }

    // -----------------------------------------------------------------------
    // Live Operator Portrait & Mouse Card Telemetry
    // -----------------------------------------------------------------------
    var opMotion = {
        time: 0, curX: 0, curY: 0, cursorX: 0, cursorY: 0, cursorActive: false,
        pulseKick: 0, alertKick: 0, winKick: 0, reactionTimer: null
    };

    function setMouseTelemetry(label, moving, reaction) {
        if (mouseStateEl) mouseStateEl.textContent = label;
        if (mouseCard) mouseCard.classList.toggle("is-moving", !!moving);
        if (reaction === "alert" && liveCam && !liveCam.classList.contains("is-alert")) {
            triggerOperatorReaction("alert");
        }
    }

    function resetOperator(caption) {
        clearTimeout(opMotion.reactionTimer);
        if (liveCam) liveCam.classList.remove("is-alert", "is-pulse", "is-win");
        if (liveCaption) liveCaption.textContent = caption;
        opMotion.pulseKick = opMotion.alertKick = opMotion.winKick = 0;
    }

    function triggerOperatorReaction(kind, customCaption) {
        if (!liveCam) return;
        var captions = { alert: "هشدار", pulse: "ارسال پالس", win: "آزمایش موفق" };
        if (kind === "pulse" && liveCam.classList.contains("is-alert")) return;
        // Repeated input extends the signal rather than forcing layout on every pulse.
        clearTimeout(opMotion.reactionTimer);
        if (!liveCam.classList.contains("is-" + kind)) {
            resetOperator(customCaption || captions[kind]);
            liveCam.classList.add("is-" + kind);
        }
        opMotion[kind + "Kick"] = 1;
        if (kind !== "win") {
            opMotion.reactionTimer = setTimeout(function () {
                resetOperator(state.overheatLock > 0 ? "خنک‌سازی" : "در حال رصد");
            }, kind === "alert" ? 1100 : 480);
        }
    }

    if (liveCam) (function scheduleBlink() {
        setTimeout(function () {
            if (!reducedMotion.matches && !document.hidden && !state.paused) {
                liveCam.classList.add("is-blinking");
                setTimeout(function () { liveCam.classList.remove("is-blinking"); }, 115);
            }
            scheduleBlink();
        }, 2400 + Math.random() * 3000);
    })();

    function firePulse(heatDelta) {
        if (!state.running || state.paused || state.overheatLock > 0) return;
        state.pulses += 1;
        state.pulseAnims.push({ t: 0 });
        var delta = typeof heatDelta === "number" ? heatDelta : (state.levelIdx >= 1 ? 13 : 9);
        state.heat = Math.min(105, state.heat + delta);
        if (state.heat >= 75 && state.heat < 100) sfx.overheatWarn();
        if (state.heat >= 100) {
            state.overheats += 1;
            state.overheatLock = 1.5;
            state.keys = {};
            state.mouse.vx = 0;
            state.mouse.vy = 0;
            sfx.overheatTrip();
            triggerOperatorReaction("alert", "لیزر داغ شد");
            setMouseTelemetry("منبع لیزر داغ شد! توقف موش ۱.۵s", false, "alert");
            return;
        }
        triggerOperatorReaction("pulse");
        setMouseTelemetry("دریافت پالس لیزری", true, "pulse");
        sfx.pulse();
    }

    // -----------------------------------------------------------------------
    // Input Controls (EN/FA Keyboard + Touch D-pad + Pointer Orbit & Drag)
    // -----------------------------------------------------------------------
    var KEY_MAP = {
        KeyW: "up", ArrowUp: "up", "ص": "up",
        KeyS: "down", ArrowDown: "down", "س": "down",
        KeyA: "left", ArrowLeft: "left", "ش": "left",
        KeyD: "right", ArrowRight: "right", "ی": "right"
    };

    function setFullFrame(on) {
        root.classList.toggle("is-fullframe", on);
        document.body.classList.toggle("opto-fullframe-open", on);
        if (fullScreenBtn) {
            fullScreenBtn.classList.toggle("is-active", on);
            fullScreenBtn.textContent = on ? "✕ خروج از فول‌فریم" : "⛶ فول‌فریم کامل";
        }
        if (canvasFsBtn) {
            canvasFsBtn.classList.toggle("is-active", on);
            var sp = canvasFsBtn.querySelector("span");
            if (sp) sp.textContent = on ? "خروج از فول‌فریم" : "فول‌فریم";
        }
        setTimeout(resizeRenderer, 50);
    }

    fullFrameBtns.forEach(function (btn) {
        btn.addEventListener("click", function () {
            var next = !root.classList.contains("is-fullframe");
            setFullFrame(next);
            try {
                if (next && root.requestFullscreen && !document.fullscreenElement) {
                    Promise.resolve(root.requestFullscreen()).catch(function () {});
                } else if (!next && document.fullscreenElement && document.exitFullscreen) {
                    Promise.resolve(document.exitFullscreen()).catch(function () {});
                }
            } catch (e) {}
        });
    });

    if (restartBtn) {
        restartBtn.addEventListener("click", function () {
            loadLevel(state.levelIdx, true);
        });
    }

    document.addEventListener("fullscreenchange", function () {
        if (!document.fullscreenElement && root.classList.contains("is-fullframe")) {
            setFullFrame(false);
        }
        setTimeout(resizeRenderer, 50);
    });

    window.addEventListener("keydown", function (e) {
        var tag = e.target && e.target.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
        if (e.code === "Escape") {
            if (root.classList.contains("is-fullframe")) {
                setFullFrame(false);
                if (document.fullscreenElement && document.exitFullscreen) {
                    try { Promise.resolve(document.exitFullscreen()).catch(function () {}); } catch (err) {}
                }
                return;
            }
            if (state.running && !state.completed && !state.replayMode) {
                setPaused(!state.paused);
                return;
            }
        }
        if ((e.code === "KeyP" || e.key === "ح") && state.running && !state.completed && !state.replayMode) {
            e.preventDefault();
            setPaused(!state.paused);
            return;
        }
        if (state.paused) return;
        if (e.code === "KeyQ" || e.key === "ض" || e.key === "q" || e.key === "Q") {
            e.preventDefault();
            rotateActiveOptic(-15);
            return;
        }
        if (e.code === "KeyE" || e.code === "KeyR" || e.key === "ث" || e.key === "ر" || e.key === "e" || e.key === "E" || e.key === "r" || e.key === "R") {
            e.preventDefault();
            rotateActiveOptic(15);
            return;
        }
        if (!state.running) return;
        var dir = KEY_MAP[e.code] || KEY_MAP[e.key];
        if (dir) {
            if (e.code.indexOf("Arrow") === 0) e.preventDefault();
            if (!state.keys[dir] && state.overheatLock <= 0) firePulse();
            if (state.overheatLock <= 0) state.keys[dir] = true;
        }
    });

    window.addEventListener("keyup", function (e) {
        var tag = e.target && e.target.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
        var dir = KEY_MAP[e.code] || KEY_MAP[e.key];
        if (dir) state.keys[dir] = false;
    });

    root.querySelectorAll("[data-dir]").forEach(function (btn) {
        var dir = btn.dataset.dir;
        var down = function (ev) {
            ev.preventDefault();
            if (!state.running || state.paused || state.overheatLock > 0) return;
            if (!state.keys[dir]) firePulse();
            state.keys[dir] = true;
        };
        var up = function () { state.keys[dir] = false; };
        btn.addEventListener("mousedown", down);
        btn.addEventListener("touchstart", down, { passive: false });
        btn.addEventListener("mouseup", up);
        btn.addEventListener("mouseleave", up);
        btn.addEventListener("touchend", up);
        btn.addEventListener("touchcancel", up);
    });
    function releaseDirections() {
        Object.keys(state.keys).forEach(function (dir) { state.keys[dir] = false; });
    }
    window.addEventListener("blur", releaseDirections);
    document.addEventListener("visibilitychange", function () {
        if (document.hidden) releaseDirections();
    });

    var raycaster = new THREE.Raycaster();
    var ndc = new THREE.Vector2();
    var dragState = { active: false, moved: false, sx: 0, sy: 0, stheta: 0, sphi: 0 };
    var opticDrag = { active: false, moved: false, opt: null, sx: 0, sy: 0, origCx: 0, origCy: 0 };

    function updateCamera() {
        var r = state.cam.radius;
        var phi = state.cam.phi;
        var th = state.cam.theta;
        camera.position.set(
            r * Math.sin(phi) * Math.sin(th),
            r * Math.cos(phi),
            r * Math.sin(phi) * Math.cos(th)
        );
        camera.lookAt(0, 0, 0);
    }

    function setZoom(nextRadius) {
        state.cam.manualZoom = true;
        state.cam.radius = Math.max(8.0, Math.min(40, nextRadius));
        updateCamera();
    }

    if (zoomInBtn) zoomInBtn.addEventListener("click", function () { setZoom(state.cam.radius - 1.5); });
    if (zoomOutBtn) zoomOutBtn.addEventListener("click", function () { setZoom(state.cam.radius + 1.5); });
    if (camResetBtn) {
        camResetBtn.addEventListener("click", function () {
            state.cam.theta = 0;
            state.cam.phi = 0.62;
            state.cam.manualZoom = false;
            state.cam.radius = getDefaultRadius(camera.aspect);
            updateCamera();
        });
    }

    function pickBoardPoint(clientX, clientY) {
        var rect = canvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return null;
        ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
        ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(ndc, camera);
        var hits = raycaster.intersectObject(tableTop, false);
        if (!hits.length) return null;
        var pt = hits[0].point;
        var gx = pt.x + COLS / 2;
        var gy = pt.z + ROWS / 2;
        var cx = Math.floor(gx);
        var cy = Math.floor(gy);
        if (cx < 0 || cx >= COLS || cy < 0 || cy >= ROWS) return null;
        return { cx: cx, cy: cy, gx: gx, gy: gy, wx: pt.x, wz: pt.z };
    }

    function pickBoardCell(clientX, clientY) {
        var p = pickBoardPoint(clientX, clientY);
        return p ? { cx: p.cx, cy: p.cy } : null;
    }

    function updateIrCardCursor(clientX, clientY) {
        var lvl = getCurrentLvl();
        var hasIR = (lvl.lasers || []).some(function (ls) { return ls.wl === 1064; });
        var pt = hasIR ? pickBoardPoint(clientX, clientY) : null;
        if (hasIR && pt) {
            state.irCursorWorld = { gx: pt.gx, gy: pt.gy };
            irCardGroup.position.set(pt.wx, 0.045, pt.wz);
            irCardGroup.visible = true;
        } else {
            state.irCursorWorld = null;
            irCardGroup.visible = false;
        }
    }

    canvas.addEventListener("mousedown", function (e) {
        if (state.paused) return;
        if (e.button === 0 && !state.removeMode && state.running) {
            var cell = pickBoardCell(e.clientX, e.clientY);
            if (cell) {
                var hitOpt = state.placed.find(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
                if (hitOpt) {
                    opticDrag = {
                        active: true,
                        moved: false,
                        opt: hitOpt,
                        sx: e.clientX,
                        sy: e.clientY,
                        origCx: hitOpt.cx,
                        origCy: hitOpt.cy
                    };
                    state.lastEditedOptic = hitOpt;
                    return;
                }
            }
        }
        dragState.active = true;
        dragState.moved = false;
        dragState.sx = e.clientX;
        dragState.sy = e.clientY;
        dragState.stheta = state.cam.theta;
        dragState.sphi = state.cam.phi;
    });

    canvas.addEventListener("touchstart", function (e) {
        if (e.touches.length !== 1) return;
        dragState.active = true;
        dragState.moved = false;
        dragState.sx = e.touches[0].clientX;
        dragState.sy = e.touches[0].clientY;
        dragState.stheta = state.cam.theta;
        dragState.sphi = state.cam.phi;
    }, { passive: true });

    function moveOrbit(clientX, clientY) {
        var dx = clientX - dragState.sx;
        var dy = clientY - dragState.sy;
        if (Math.hypot(dx, dy) > 8) dragState.moved = true;
        if (dragState.moved) {
            state.cam.theta = dragState.stheta - dx * 0.006;
            state.cam.phi = Math.max(0.45, Math.min(1.22, dragState.sphi - dy * 0.005));
            updateCamera();
        }
    }

    window.addEventListener("mousemove", function (e) {
        var vw = window.innerWidth || 1280;
        var vh = window.innerHeight || 800;
        opMotion.cursorX = (e.clientX / vw - 0.5) * 2;
        opMotion.cursorY = (e.clientY / vh - 0.5) * 2;
        opMotion.cursorActive = true;
        updateIrCardCursor(e.clientX, e.clientY);

        if (opticDrag.active && opticDrag.opt) {
            if (Math.hypot(e.clientX - opticDrag.sx, e.clientY - opticDrag.sy) > 8) {
                opticDrag.moved = true;
            }
            if (opticDrag.moved) {
                var c = pickBoardCell(e.clientX, e.clientY);
                if (c && canPlaceCell(c.cx, c.cy, opticDrag.opt)) {
                    if (opticDrag.opt.cx !== c.cx || opticDrag.opt.cy !== c.cy) {
                        opticDrag.opt.cx = c.cx;
                        opticDrag.opt.cy = c.cy;
                        rebuildPlaced3D();
                    }
                }
                state.hoverCell = c;
                hoverRing.visible = !!c;
                if (c) hoverRing.position.set(toWorldX(c.cx + 0.5), 0.018, toWorldZ(c.cy + 0.5));
            }
            return;
        }
        if (dragState.active) {
            moveOrbit(e.clientX, e.clientY);
            return;
        }
        state.hoverCell = pickBoardCell(e.clientX, e.clientY);
        updateGhostPreview();
    });

    canvas.addEventListener("mouseleave", function () {
        state.hoverCell = null;
        state.irCursorWorld = null;
        irCardGroup.visible = false;
        updateGhostPreview();
    });

    canvas.addEventListener("touchmove", function (e) {
        if (!dragState.active || e.touches.length !== 1) return;
        updateIrCardCursor(e.touches[0].clientX, e.touches[0].clientY);
        moveOrbit(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });

    window.addEventListener("mouseup", function () {
        dragState.active = false;
        if (opticDrag.active) {
            if (opticDrag.moved) {
                sfx.snap();
                renderToolbar();
                updateGhostPreview();
            }
            opticDrag.active = false;
        }
    });
    window.addEventListener("touchend", function () { dragState.active = false; });

    canvas.addEventListener("wheel", function (e) {
        e.preventDefault();
        if (state.paused) return;
        var cell = pickBoardCell(e.clientX, e.clientY);
        var hoveredOpt = cell && state.placed.find(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (hoveredOpt && ROTATABLE_KINDS[hoveredOpt.kind]) {
            hoveredOpt.angle = (((hoveredOpt.angle + (e.deltaY > 0 ? 15 : -15)) % 180) + 180) % 180;
            state.lastEditedOptic = hoveredOpt;
            sfx.rotate();
            rebuildPlaced3D();
            renderToolbar();
            return;
        }
        setZoom(state.cam.radius + e.deltaY * 0.008);
    }, { passive: false });

    canvas.addEventListener("contextmenu", function (e) {
        e.preventDefault();
        if (!state.running || state.paused) return;
        var cell = pickBoardCell(e.clientX, e.clientY);
        if (!cell) return;
        var idx = state.placed.findIndex(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (idx < 0) return;
        var opt = state.placed[idx];
        if (!e.shiftKey && ROTATABLE_KINDS[opt.kind]) {
            opt.angle = (opt.angle + 15) % 180;
            state.lastEditedOptic = opt;
            sfx.rotate();
            rebuildPlaced3D();
            renderToolbar();
        } else {
            if (state.lastEditedOptic === opt) state.lastEditedOptic = null;
            state.placed.splice(idx, 1);
            sfx.remove();
            rebuildPlaced3D();
            updateGhostPreview();
            renderToolbar();
        }
    });

    canvas.addEventListener("click", function (e) {
        if (dragState.moved || opticDrag.moved || !state.running || state.paused) {
            opticDrag.moved = false;
            return;
        }
        var cell = pickBoardCell(e.clientX, e.clientY);
        if (!cell || isWall(cell.cx, cell.cy)) return;
        var existing = state.placed.find(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (existing) {
            if (!state.removeMode && ROTATABLE_KINDS[existing.kind]) {
                existing.angle = (existing.angle + 15) % 180;
                state.lastEditedOptic = existing;
                sfx.rotate();
                rebuildPlaced3D();
                renderToolbar();
            } else if (state.removeMode || !ROTATABLE_KINDS[existing.kind]) {
                if (state.removeMode) {
                    if (state.lastEditedOptic === existing) state.lastEditedOptic = null;
                    state.placed = state.placed.filter(function (p) { return p !== existing; });
                    sfx.remove();
                    rebuildPlaced3D();
                    updateGhostPreview();
                    renderToolbar();
                } else {
                    state.lastEditedOptic = existing;
                    rebuildPlaced3D();
                    renderToolbar();
                }
            }
            return;
        }
        if (state.removeMode || !state.selectedTool || !canPlaceCell(cell.cx, cell.cy)) return;
        placeOpticAt(cell.cx, cell.cy, state.selectedTool);
    });

    // -----------------------------------------------------------------------
    // Mouse Movement, Fiber Curve & Overheat Simulation
    // -----------------------------------------------------------------------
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

    function collidesWall(x, y, r) {
        var checks = [[x - r, y - r], [x + r, y - r], [x - r, y + r], [x + r, y + r]];
        for (var i = 0; i < checks.length; i++) {
            if (isWall(Math.floor(checks[i][0]), Math.floor(checks[i][1]))) return true;
        }
        return false;
    }

    function moveMouse(dt) {
        var rawX = 0, rawZ = 0;
        if (state.overheatLock > 0) {
            state.overheatLock = Math.max(0, state.overheatLock - dt);
            state.heat = Math.max(25, state.heat - dt * 50);
            state.mouse.vx = 0;
            state.mouse.vy = 0;
            if (state.overheatLock === 0) {
                resetOperator("در حال رصد");
                setMouseTelemetry("منبع لیزر خنک شد • ادامه دهید", false, null);
            }
        } else if (state.running && !state.paused) {
            rawX = (state.keys.right ? 1 : 0) - (state.keys.left ? 1 : 0);
            rawZ = (state.keys.down ? 1 : 0) - (state.keys.up ? 1 : 0);
        }

        var len = Math.hypot(rawX, rawZ);
        if (len > 0 && state.overheatLock <= 0) {
            state.holdPulseTimer += dt;
            if (state.holdPulseTimer >= 0.22) {
                state.holdPulseTimer = 0;
                firePulse(9);
            }
        } else {
            state.holdPulseTimer = 0;
            if (state.overheatLock <= 0) {
                state.heat = Math.max(0, state.heat - dt * 26);
            }
        }

        var speed = 4.25;
        var cosT = Math.cos(state.cam.theta);
        var sinT = Math.sin(state.cam.theta);
        var ix = rawX * cosT + rawZ * sinT;
        var iy = -rawX * sinT + rawZ * cosT;

        if (len > 0 && state.overheatLock <= 0) {
            ix /= len;
            iy /= len;
            state.mouse.vx += (ix * speed - state.mouse.vx) * Math.min(1, dt * 14);
            state.mouse.vy += (iy * speed - state.mouse.vy) * Math.min(1, dt * 14);
            state.mouse.stride += dt * 16;
            var targetAng = Math.atan2(state.mouse.vy, state.mouse.vx);
            var diff = targetAng - state.mouse.angle;
            while (diff > Math.PI) diff -= Math.PI * 2;
            while (diff < -Math.PI) diff += Math.PI * 2;
            state.mouse.angle += diff * Math.min(1, dt * 14);
            state.mouse.bank += (Math.max(-0.25, Math.min(0.25, diff * 0.5)) - state.mouse.bank) * Math.min(1, dt * 10);
            if ((mouseCard && !mouseCard.classList.contains("is-moving")) ||
                (!mouseCard && mouseStateEl && mouseStateEl.textContent !== "در حال حرکت")) {
                setMouseTelemetry("در حال حرکت", true, null);
            }
        } else {
            state.mouse.vx *= Math.max(0, 1 - dt * 14);
            state.mouse.vy *= Math.max(0, 1 - dt * 14);
            state.mouse.bank *= Math.max(0, 1 - dt * 10);
            if ((mouseCard && mouseCard.classList.contains("is-moving")) ||
                (!mouseCard && mouseStateEl && mouseStateEl.textContent === "در حال حرکت")) {
                setMouseTelemetry(state.overheatLock > 0 ? "توقف موش: داغی منبع لیزر" : "آماده به حرکت", false, null);
            }
        }

        // Strict stop while Laser Source is overheated (mouse stays immobilized until cooled)
        if (state.overheatLock <= 0) {
            // Independent X/Z collision with radius = 0.19 (diameter 0.38 <= 1.0 / 2.4 = 0.416)
            var r = 0.19;
            var nx = state.mouse.x + state.mouse.vx * dt;
            if (!collidesWall(nx, state.mouse.y, r)) state.mouse.x = nx;
            var ny = state.mouse.y + state.mouse.vy * dt;
            if (!collidesWall(state.mouse.x, ny, r)) state.mouse.y = ny;
        }

        mouseGroup.position.set(toWorldX(state.mouse.x), 0, toWorldZ(state.mouse.y));
        mouseGroup.rotation.y = -state.mouse.angle;
        mouseGroup.rotation.x = state.mouse.bank;
        var t = reducedMotion.matches ? 0 : state.timeAcc;
        var breath = 1 + Math.sin(t * 3.5) * 0.035;
        mouseBodyMesh.scale.set(1.32, 0.88 * breath, 0.90 * breath);
        var moveMag = Math.min(1, Math.hypot(state.mouse.vx, state.mouse.vy) / 2);
        var gait = reducedMotion.matches ? 0 : Math.sin(state.mouse.stride) * moveMag;
        mouseHeadGroup.rotation.z = gait * 0.055 + Math.sin(t * 3.1) * 0.025;
        mouseEars.forEach(function (ear, idx) {
            ear.rotation.x = (idx ? 1 : -1) * (0.38 + gait * 0.15 + Math.sin(t * 5) * 0.06);
        });
        legs.forEach(function (leg, idx) {
            leg.rotation.z = gait * ((idx === 0 || idx === 3) ? 0.55 : -0.55);
        });
        tailJoints.forEach(function (joint, idx) {
            joint.rotation.y = 0.11 * Math.sin(t * 6 - idx * 0.55) + (idx > 4 ? 0.19 : -0.08);
        });

        var warm = state.overheatLock > 0 || state.heat >= 75;
        var signalColor = warm ? 0xff5400 : 0x38bdf8;
        laserLinkMat.color.setHex(signalColor);
        laserLinkMat.emissive.setHex(signalColor);
        laserLinkMat.emissiveIntensity = warm ? 1.6 : 1.25;
        postTipMat.color.setHex(signalColor);
        postTipMat.emissive.setHex(signalColor);
        mouseFiberGlow.material.emissive.setHex(signalColor);
        mouseFiberGlow.material.emissiveIntensity = 1 + state.shockwave * 2;
        mouseHalo.material.color.setHex(warm ? 0xff6633 : 0x31dfff);
        mouseHalo.material.opacity = 0.52 + (reducedMotion.matches ? 0 : state.shockwave * 0.35);
        mouseHalo.position.set(mouseGroup.position.x, 0.012, mouseGroup.position.z);

        // Keep the light attached to the animated port; reuse the beam across frames.
        laserLineStart.set(toWorldX(state.post.x) + 0.24, 0.34, toWorldZ(state.post.y));
        fiberSocket.getWorldPosition(laserLineEnd);
        laserDirection.subVectors(laserLineEnd, laserLineStart);
        laserLinkMesh.scale.y = Math.max(0.05, laserDirection.length());
        laserLinkMesh.position.copy(laserLineStart).add(laserLineEnd).multiplyScalar(0.5);
        laserLinkMesh.quaternion.setFromUnitVectors(beamAxis, laserDirection.normalize());
    }

    function updateOperatorMotion(dt) {
        if (reducedMotion.matches || state.paused || (!liveImgWrap && !pupilEls.length)) return;
        opMotion.time += dt;
        var mouseTargetX = ((state.mouse.x / COLS) - 0.5) * 2;
        var mouseTargetY = ((state.mouse.y / ROWS) - 0.5) * 2;
        var targetX = opMotion.cursorActive ? (mouseTargetX * 0.65 + opMotion.cursorX * 0.35) : mouseTargetX;
        var targetY = opMotion.cursorActive ? (mouseTargetY * 0.65 + opMotion.cursorY * 0.35) : mouseTargetY;

        opMotion.curX += (targetX - opMotion.curX) * Math.min(1, dt * 7);
        opMotion.curY += (targetY - opMotion.curY) * Math.min(1, dt * 7);

        opMotion.pulseKick = Math.max(0, opMotion.pulseKick - dt * 3.8);
        opMotion.alertKick = Math.max(0, opMotion.alertKick - dt * 2.2);
        opMotion.winKick = Math.max(0, opMotion.winKick - dt * 1.4);

        var breatheY = Math.sin(opMotion.time * 2.1) * 1.8;
        var breatheScale = 1.03 + Math.sin(opMotion.time * 2.1) * 0.015;
        var shakeX = opMotion.alertKick > 0 ? Math.sin(opMotion.time * 52) * opMotion.alertKick * 4.5 : 0;
        var nodY = opMotion.pulseKick * 2.1 + Math.sin(opMotion.time * 18) * opMotion.winKick * 3.5;

        if (liveImgWrap) {
            liveImgWrap.style.transform =
                "translate3d(" + (opMotion.curX * 4.6 + shakeX).toFixed(2) + "px, "
                + (opMotion.curY * 2.4 + breatheY + nodY).toFixed(2) + "px, 0) "
                + "rotate(" + (opMotion.curX * 1.7 + shakeX * 0.35).toFixed(2) + "deg) "
                + "scale(" + breatheScale.toFixed(4) + ")";
        }
        pupilEls.forEach(function (el) {
            var px = -50 + opMotion.curX * 26;
            var py = -50 + opMotion.curY * 22;
            el.style.transform = "translate(" + px.toFixed(1) + "%, " + py.toFixed(1) + "%)";
        });
    }

    // -----------------------------------------------------------------------
    // Authoritative Formula Match + Badges + Shareable Lab Report + /score/
    // -----------------------------------------------------------------------
    var BADGE_INFO = {
        flawless: { slug: "flawless", label: "✨ بدون خطا", title: "عبور با صفر خطا (+۱۵٪)" },
        sniper: { slug: "sniper", label: "🎯 تک‌تیرانداز فوتونی", title: "قفل بدون هشدار ۰.۵ ثانیه (+۱۰٪)" },
        risk_taker: { slug: "risk_taker", label: "⚡ ریسک‌پذیر", title: "مسیر کوتاه و مرگبار" }
    };

    function renderBadgesHtml(badgeItemsOrSlugs) {
        if (!Array.isArray(badgeItemsOrSlugs) || !badgeItemsOrSlugs.length) return "";
        return '<div class="opto-badge-row">' + badgeItemsOrSlugs.map(function (b) {
            var info = typeof b === "string" ? (BADGE_INFO[b] || { slug: b, label: b, title: "" }) : b;
            return '<span class="opto-lab-badge opto-badge-' + escapeHtml(info.slug || "flawless") + '" title="' + escapeHtml(info.title || "") + '">' + escapeHtml(info.label || "") + '</span>';
        }).join("") + '</div>';
    }

    function openLabReportModal() {
        var c = document.createElement("canvas");
        c.width = 1080;
        c.height = 760;
        var ctx = c.getContext("2d");

        // Deep Quantum Navy Certificate Background
        var bg = ctx.createLinearGradient(0, 0, 1080, 760);
        bg.addColorStop(0, "#000814");
        bg.addColorStop(0.55, "#001d3d");
        bg.addColorStop(1, "#000f24");
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, 1080, 760);

        // Glowing border frame
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 4;
        ctx.strokeRect(24, 24, 1032, 712);
        ctx.strokeStyle = "rgba(255, 214, 10, 0.45)";
        ctx.lineWidth = 2;
        ctx.strokeRect(36, 36, 1008, 688);

        // Header Banner
        ctx.textAlign = "right";
        ctx.fillStyle = "#38bdf8";
        ctx.font = "bold 20px sans-serif";
        ctx.fillText("ICOP 2026 • LASER & PLASMA RESEARCH INSTITUTE (SBU)", 1004, 86);

        ctx.fillStyle = "#ffd60a";
        ctx.font = "bold 36px sans-serif";
        ctx.fillText("گزارش آزمایشگاه فوتونیک — هزارتوی اپتوژنتیک", 1004, 134);

        // Player Name & Rank
        var bd = state.boardData || {};
        var name = state.playerName || "پژوهشگر اپتیک";
        var rankTxt = bd.my_rank ? ("#" + bd.my_rank) : "ثبت‌نشده";
        var maxLvl = Math.max(bd.my_max_level || 0, Object.keys(state.cleared || {}).reduce(function (m, k) { return Math.max(m, Number(k) || 0); }, 0));
        var errCount = bd.my_errors != null ? bd.my_errors : state.totalErrors;

        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 30px sans-serif";
        ctx.fillText("آزمایشگر: " + name, 1004, 200);

        // 4 Summary Metric Cards
        var metrics = [
            { label: "امتیاز کل رسمی", val: String(state.totalScore), color: "#10b981" },
            { label: "رتبه در جدول", val: rankTxt, color: "#ffd60a" },
            { label: "مراحل تکمیل‌شده", val: maxLvl + " / 10", color: "#38bdf8" },
            { label: "مجموع خطاهای رسمی", val: String(errCount || 0), color: "#fb7185" }
        ];
        metrics.forEach(function (m, i) {
            var x = 768 - i * 242;
            ctx.fillStyle = "rgba(0, 53, 102, 0.55)";
            ctx.strokeStyle = "rgba(56, 189, 248, 0.4)";
            ctx.lineWidth = 2;
            ctx.fillRect(x, 232, 224, 118);
            ctx.strokeRect(x, 232, 224, 118);
            ctx.textAlign = "center";
            ctx.fillStyle = "#cbd5e1";
            ctx.font = "bold 17px sans-serif";
            ctx.fillText(m.label, x + 112, 268);
            ctx.fillStyle = m.color;
            ctx.font = "bold 34px monospace";
            ctx.fillText(m.val, x + 112, 320);
        });

        // Level Score Grid (1..10)
        ctx.textAlign = "right";
        ctx.fillStyle = "#bae6fd";
        ctx.font = "bold 20px sans-serif";
        ctx.fillText("نتایج مراحل ۱ تا ۱۰ (بالاترین رکورد ۲ تلاش رسمی):", 1004, 396);
        for (var l = 1; l <= 10; l++) {
            var row = l <= 5 ? 0 : 1;
            var col = (l - 1) % 5;
            var bx = 810 - col * 188;
            var by = 418 + row * 78;
            var sc = Number((state.cleared || {})[String(l)] || 0);
            ctx.fillStyle = sc > 0 ? "rgba(16, 185, 129, 0.16)" : "rgba(15, 23, 42, 0.72)";
            ctx.strokeStyle = sc > 0 ? "#10b981" : "#334155";
            ctx.lineWidth = 1.5;
            ctx.fillRect(bx, by, 174, 62);
            ctx.strokeRect(bx, by, 174, 62);
            ctx.textAlign = "center";
            ctx.fillStyle = "#cbd5e1";
            ctx.font = "bold 15px sans-serif";
            ctx.fillText("مرحله " + l, bx + 87, by + 24);
            ctx.fillStyle = sc > 0 ? "#34d399" : "#64748b";
            ctx.font = "bold 20px monospace";
            ctx.fillText(sc > 0 ? String(sc) : "—", bx + 87, by + 50);
        }

        // Earned Badges Strip
        ctx.textAlign = "right";
        ctx.fillStyle = "#ffd60a";
        ctx.font = "bold 20px sans-serif";
        ctx.fillText("نشان‌های افتخار آزمایشگاهی:", 1004, 616);
        var bSlugs = (state.badges && state.badges.length) ? state.badges : [];
        if (!bSlugs.length) {
            ctx.fillStyle = "#94a3b8";
            ctx.font = "bold 18px sans-serif";
            ctx.fillText("هنوز نشانی کسب نشده — مراحل ۵ تا ۱۰ را بدون خطا یا از مسیر سریع ثبت کنید.", 1004, 654);
        } else {
            var CANVAS_BADGE_LABELS = {
                flawless: "نشان بدون خطا (+۱۵٪)",
                sniper: "تک‌تیرانداز فوتونی (+۱۰٪)",
                risk_taker: "نشان ریسک‌پذیر"
            };
            bSlugs.forEach(function (slug, bi) {
                var label = CANVAS_BADGE_LABELS[slug] || (BADGE_INFO[slug] ? BADGE_INFO[slug].label : slug);
                var bx = 740 - bi * 310;
                ctx.fillStyle = "rgba(255, 214, 10, 0.16)";
                ctx.strokeStyle = "#ffd60a";
                ctx.lineWidth = 2;
                ctx.fillRect(bx, 632, 290, 44);
                ctx.strokeRect(bx, 632, 290, 44);
                ctx.textAlign = "center";
                ctx.fillStyle = "#ffd60a";
                ctx.font = "bold 18px Vazirmatn, sans-serif";
                ctx.fillText(label, bx + 145, 661);
            });
        }

        ctx.textAlign = "left";
        ctx.fillStyle = "#64748b";
        ctx.font = "bold 15px monospace";
        ctx.fillText("Opto-Mouse Maze Pro · Validated Lab Certificate", 54, 704);

        var dataUrl = c.toDataURL("image/png");
        if (reportImgEl) reportImgEl.src = dataUrl;
        if (reportDlEl) reportDlEl.href = dataUrl;
        if (reportShareNativeBtn) {
            reportShareNativeBtn.onclick = function () {
                if (navigator.share && c.toBlob) {
                    c.toBlob(function (blob) {
                        if (!blob) return;
                        var file = new File([blob], "photonics-lab-report.png", { type: "image/png" });
                        navigator.share({
                            title: "کارنامه آزمایشگاه فوتونیک — هزارتوی اپتوژنتیک",
                            text: name + " | امتیاز: " + state.totalScore + " | رتبه: " + rankTxt,
                            files: [file]
                        }).catch(function () {});
                    }, "image/png");
                } else if (reportDlEl) {
                    reportDlEl.click();
                }
            };
        }
        if (reportModalEl) reportModalEl.removeAttribute("hidden");
    }

    if (shareReportBtn) shareReportBtn.addEventListener("click", openLabReportModal);
    if (openReportBtn) openReportBtn.addEventListener("click", openLabReportModal);
    if (reportCloseBtn) reportCloseBtn.addEventListener("click", function () {
        if (reportModalEl) reportModalEl.setAttribute("hidden", "");
    });

    function computeLevelScorePreview(lvl, payload) {
        var par = LEVEL_PARS[lvl.id] || { parTime: 45, parPulses: 34 };
        var mult = lvl.mult || 1.0;
        var base = Math.round(1000 * mult);
        var elapsedS = payload.time_ms / 1000.0;
        var pTime = Math.round((1200.0 * mult) / (1.0 + Math.pow(elapsedS / par.parTime, 1.6)));
        var invTotal = getInventoryTotal(lvl);
        var unused = Math.max(0, invTotal - payload.elements_used);
        var pOpt = Math.max(0, (par.parPulses - payload.pulses) * 8) + (unused * Math.round(220 * mult));
        var penalties = (payload.laser_hits * 150) + (payload.detector_burns * 200) + (payload.overheats * 100);
        var raw = Math.max(0, base + pTime + pOpt - penalties);
        var multBonus = 1.0
            + (payload.laser_hits === 0 && payload.detector_burns === 0 && payload.overheats === 0 ? 0.15 : 0)
            + (payload.first_shot_sniper && lvl.id >= 5 && payload.detector_burns === 0 ? 0.10 : 0);
        return Math.max(0, Math.round(raw * multBonus));
    }

    function submitScore(lvl, onResult) {
        var payload = {
            level: lvl.id,
            run_token: state.runToken || "",
            time_ms: Math.max(800, Math.round(state.elapsedMs)),
            pulses: Math.max(1, state.pulses),
            laser_hits: state.laserHits,
            detector_burns: state.detectorBurns,
            overheats: state.overheats,
            elements_used: state.placed.length,
            first_shot_sniper: (lvl.detectors && lvl.detectors.length > 0 && state.detectorBurns === 0 && !state.anyOverloadWarned),
            took_risk_path: !!state.tookRiskPath,
            replay_data: {
                frames: state.replayFrames.slice(0, 2200),
                optics: state.replayOptics.slice(0, 150)
            }
        };
        var estScore = computeLevelScorePreview(lvl, payload);
        if (!canSave || !scoreUrl || !payload.run_token) {
            if (typeof onResult === "function") {
                onResult({
                    ok: false,
                    error: payload.run_token ? "cannot_save" : "missing_run_token",
                    level_score: estScore,
                    total_score: state.totalScore
                });
            }
            return;
        }
        fetch(scoreUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
            body: JSON.stringify(payload)
        })
            .then(function (r) { return r.ok ? r.json() : r.json().catch(function () { return null; }); })
            .then(function (data) {
                if (!data || !data.ok) {
                    if (typeof onResult === "function") onResult(data || { ok: false, level_score: estScore, total_score: state.totalScore });
                    return;
                }
                if (data.level_scores) state.cleared = data.level_scores;
                state.totalScore = data.total_score;
                if (typeof data.total_errors === "number") state.totalErrors = data.total_errors;
                state.attemptsByLevel[String(lvl.id)] = data.official_used;
                if (Array.isArray(data.my_badges)) state.badges = data.my_badges;
                if (Array.isArray(data.my_badge_items)) state.badgeItems = data.my_badge_items;
                if (typeof data.max_unlocked === "number") {
                    state.maxUnlocked = Math.max(state.maxUnlocked, Math.min(LEVELS.length, data.max_unlocked));
                } else if (data.is_official) {
                    state.maxUnlocked = Math.min(LEVELS.length, Math.max(state.maxUnlocked, lvl.id + 1));
                } else if (!state.cleared[String(lvl.id)] && lvl.id >= state.maxUnlocked) {
                    state.maxUnlocked = Math.min(LEVELS.length, lvl.id + 1);
                }
                renderLevelButtons();
                updateHud();
                renderLeaderboard(data);
                if (typeof onResult === "function") onResult(data);
            })
            .catch(function () {
                if (typeof onResult === "function") onResult({ ok: false, level_score: estScore, total_score: state.totalScore });
            });
    }

    // -----------------------------------------------------------------------
    // Live Leaderboard + Per-Level 1..10 Tabs + WebSocket Real-Time Stream
    // -----------------------------------------------------------------------
    function escapeHtml(s) {
        var d = document.createElement("div");
        d.textContent = String(s == null ? "" : s);
        return d.innerHTML;
    }

    function updateTableReplayButton() {
        if (!tableReplayBtn) return;
        if (state.boardTab === "all") {
            tableReplayBtn.setAttribute("hidden", "");
            return;
        }
        var lid = Number(state.boardTab);
        var used = getOfficialUsed(lid);
        var avail = !!(state.boardData && state.boardData.replay_available && state.boardData.replay_available[String(lid)]);
        if (avail) {
            tableReplayBtn.removeAttribute("hidden");
            tableReplayBtn.textContent = used >= OFFICIAL_ATTEMPTS
                ? ("🎬 بازپخش نفر اول م " + lid)
                : ("🔒 بازپخش م " + lid + " (نیازمند ۲ تلاش)");
            tableReplayBtn.onclick = function () { startReplay(lid); };
        } else {
            tableReplayBtn.setAttribute("hidden", "");
        }
    }

    function renderBoardRows() {
        var data = state.boardData;
        var boardBody = document.getElementById("opto-board-body");
        var col3Head = document.getElementById("opto-board-col3");
        updateTableReplayButton();
        if (!boardBody || !data) return;

        if (state.boardTab === "all") {
            if (col3Head) col3Head.textContent = "مرحله";
            var rows = (data.leaderboard || []).slice(0, 20);
            boardBody.innerHTML = rows.length ? rows.map(function (row) {
                return '<tr>' +
                    '<td style="color:#FFD60A;font-weight:800;">' + row.rank + '</td>' +
                    '<td style="color:#fff;font-weight:700;">' + escapeHtml(row.name) + '</td>' +
                    '<td style="color:#38BDF8;font-weight:700;">' + row.max_level + '</td>' +
                    '<td style="color:#FCA5A5;font-weight:700;">' + (row.errors || 0) + '</td>' +
                    '<td>' + (renderBadgesHtml(row.badge_items) || '<span style="color:#64748b;">—</span>') + '</td>' +
                    '<td style="color:#10B981;font-weight:800;">' + row.total_score + '</td>' +
                    '</tr>';
            }).join("") : '<tr><td colspan="6" style="text-align:center;color:#94a3b8;">هنوز رکوردی ثبت نشده است.</td></tr>';
        } else {
            if (col3Head) col3Head.textContent = "زمان";
            var lvlRows = ((data.per_level || {})[String(state.boardTab)] || []).slice(0, 20);
            boardBody.innerHTML = lvlRows.length ? lvlRows.map(function (row) {
                return '<tr>' +
                    '<td style="color:#FFD60A;font-weight:800;">' + row.rank + '</td>' +
                    '<td style="color:#fff;font-weight:700;">' + escapeHtml(row.name) + '</td>' +
                    '<td style="color:#38BDF8;font-weight:700;">' + row.time_s + 's</td>' +
                    '<td style="color:#FCA5A5;font-weight:700;">' + (row.errors || 0) + '</td>' +
                    '<td>' + (renderBadgesHtml(row.badge_items) || '<span style="color:#64748b;">—</span>') + '</td>' +
                    '<td style="color:#10B981;font-weight:800;">' + row.score + '</td>' +
                    '</tr>';
            }).join("") : '<tr><td colspan="6" style="text-align:center;color:#94a3b8;">رکوردی برای این مرحله ثبت نشده است.</td></tr>';
        }
    }

    function renderLeaderboard(data) {
        if (!data) return;
        state.boardData = data;
        var top3El = document.getElementById("opto-top3-grid");
        var rankBadge = document.getElementById("opto-my-rank-badge");
        var pageTop3 = document.getElementById("chess-page-top3-grid");

        if (rankBadge && data.my_rank) {
            rankBadge.textContent = "رتبه شما: #" + data.my_rank + " · " + data.my_score + " امتیاز";
        }
        if (top3El && Array.isArray(data.top3)) {
            top3El.innerHTML = [0, 1, 2].map(function (i) {
                var row = data.top3[i];
                var avHtml = row && row.avatar_url
                    ? '<img src="' + escapeHtml(row.avatar_url) + '" alt="' + escapeHtml(row.name) + '">'
                    : '<span>' + (row && row.name ? escapeHtml(row.name.charAt(0)) : "—") + '</span>';
                var badgesHtml = (row && Array.isArray(row.badge_items) && row.badge_items.length)
                    ? '<div class="opto-badge-row justify-center mt-1.5">' + row.badge_items.map(function (b) {
                        return '<span class="opto-lab-badge opto-badge-' + escapeHtml(b.slug) + '" title="' + escapeHtml(b.title) + '">' + escapeHtml(b.label) + '</span>';
                    }).join("") + '</div>' : "";
                return '<div class="opto-podium-item is-updated">' +
                    '<div class="opto-podium-top">' +
                    '<div class="opto-podium-avatar">' + avHtml + '</div>' +
                    '<span class="opto-podium-medal rank-' + (i + 1) + '">' + (i + 1) + '</span>' +
                    '</div>' +
                    '<div class="opto-podium-name">' + (row ? escapeHtml(row.name) : "—") + '</div>' +
                    '<div class="opto-podium-score">' + (row ? (row.total_score + " امتیاز · مرحله " + row.max_level + " · خطا: " + (row.errors || 0)) : "در انتظار رکورد") + '</div>' +
                    badgesHtml +
                    '</div>';
            }).join("");
        }
        if (pageTop3 && Array.isArray(data.top3) && data.top3.length) {
            var rankWords = ["نفر اول", "نفر دوم", "نفر سوم"];
            pageTop3.innerHTML = [1, 2, 3].map(function (rankNum, idx) {
                var row = data.top3[idx];
                var firstChar = row && row.name ? escapeHtml(row.name.charAt(0)) : "—";
                var circleInner = row && row.avatar_url
                    ? '<img class="w-full h-full rounded-full object-cover" src="' + escapeHtml(row.avatar_url) + '" alt="' + escapeHtml(row.name) + '">'
                    : firstChar;
                var bRow = (row && Array.isArray(row.badge_items) && row.badge_items.length)
                    ? ('<div class="mt-1.5">' + renderBadgesHtml(row.badge_items) + '</div>') : '';
                return '<div data-rank="' + rankNum + '" class="p-4 rounded-2xl bg-[#000814] border-2 rank-border flex items-center gap-3.5 shadow-lg">' +
                    '<div class="relative shrink-0">' +
                    '<div class="w-14 h-14 rounded-full bg-[#003566] border-2 rank-border flex items-center justify-center text-white font-extrabold text-sm overflow-hidden">' + circleInner + '</div>' +
                    '<span class="absolute -bottom-1 -right-1 w-6 h-6 rounded-full rank-ring text-[11px] font-extrabold flex items-center justify-center shadow">' + rankNum + '</span>' +
                    '</div>' +
                    '<div class="min-w-0 flex-1">' +
                    '<div class="flex items-center justify-between gap-1 mb-0.5"><span class="text-[10px] font-extrabold rank-text">' + rankWords[idx] + '</span></div>' +
                    '<h4 class="text-xs sm:text-sm font-extrabold text-white truncate">' + (row ? escapeHtml(row.name) : "هنوز اعلام نشده") + '</h4>' +
                    (row ? '<div class="text-[10px] text-slate-300 truncate mt-0.5">' + row.total_score + ' امتیاز • مرحله ' + row.max_level + ' • خطا: ' + (row.errors || 0) + '</div>' : '') +
                    bRow +
                    '</div></div>';
            }).join("");
        }
        updateBriefingReplayBtn(getCurrentLvl());
        renderBoardRows();
    }

    var boardTabsEl = document.getElementById("opto-board-tabs");
    if (boardTabsEl) {
        boardTabsEl.querySelectorAll("[data-board-lvl]").forEach(function (tabBtn) {
            tabBtn.addEventListener("click", function () {
                boardTabsEl.querySelectorAll("[data-board-lvl]").forEach(function (b) { b.classList.remove("active"); });
                tabBtn.classList.add("active");
                state.boardTab = tabBtn.dataset.boardLvl;
                renderBoardRows();
            });
        });
    }

    function refreshLeaderboard() {
        if (!leaderboardUrl) return;
        fetch(leaderboardUrl, { credentials: "same-origin" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) { if (data) renderLeaderboard(data); })
            .catch(function () {});
    }

    function connectLeaderboardWs() {
        if (typeof WebSocket === "undefined" || !wsPath) return;
        var retry = 1500;
        function dial() {
            try {
                var proto = window.location.protocol === "https:" ? "wss:" : "ws:";
                var sock = new WebSocket(proto + "//" + window.location.host + wsPath);
                sock.onopen = function () {
                    wsConnected = true;
                    retry = 1500;
                };
                sock.onmessage = function (ev) {
                    try {
                        var msg = JSON.parse(ev.data);
                        if (msg && msg.type === "leaderboard_update") {
                            var merged = {
                                top3: msg.top3,
                                leaderboard: msg.leaderboard,
                                per_level: msg.per_level,
                                replay_available: msg.replay_available,
                                my_rank: state.boardData ? state.boardData.my_rank : null,
                                my_score: state.boardData ? state.boardData.my_score : state.totalScore
                            };
                            renderLeaderboard(merged);
                        }
                    } catch (e) {}
                };
                sock.onerror = function () { wsConnected = false; };
                sock.onclose = function () {
                    wsConnected = false;
                    retry = Math.min(retry * 1.5, 15000);
                    setTimeout(dial, retry);
                };
            } catch (e) {}
        }
        dial();
    }

    // -----------------------------------------------------------------------
    // Main Simulation Step (Live + Replay Mode + Badges + 1064nm IR Reveals)
    // -----------------------------------------------------------------------
    function resetAfterHazard(reasonText) {
        state.mouse.x = state.start.x;
        state.mouse.y = state.start.y;
        state.mouse.vx = 0;
        state.mouse.vy = 0;
        state.platesState = {};
        state.keys = {};
        state.detBadTimer = {};
        if (state.running && !state.replayMode) {
            pushReplayFrame(true);
            state.lastCellKey = Math.floor(state.start.x) + "," + Math.floor(state.start.y);
        }
        if (canvas.parentElement) {
            canvas.parentElement.classList.remove("is-hit");
            void canvas.parentElement.offsetWidth;
            canvas.parentElement.classList.add("is-hit");
            setTimeout(function () { canvas.parentElement && canvas.parentElement.classList.remove("is-hit"); }, 320);
        }
        triggerOperatorReaction("alert", "خطای نوری");
        setMouseTelemetry(reasonText, false, "alert");
    }

    function stepOpticsAndHazards(dt, lvl) {
        var segments = [];
        var detHits = (lvl.detectors || []).map(function () { return []; });

        lvl.lasers.forEach(function (ls, lIdx) {
            if (ls.gateId && state.platesState[ls.gateId] > 0) return;
            var active = true, warning = false;
            var ox = ls.x, oy = ls.y;
            var dx = typeof ls.dx === "number" ? ls.dx : 0;
            var dy = typeof ls.dy === "number" ? ls.dy : 0;

            if (ls.type === "pulsing") {
                var cyc = (state.timeAcc + (ls.phase || 0)) % ls.period;
                active = cyc < (ls.period * ls.duty);
                warning = !active && cyc > ls.period - 0.38;
            } else if (ls.type === "sweeping") {
                var ang = (ls.angle || 0) + state.timeAcc * (ls.speed || 1);
                dx = Math.cos(ang); dy = Math.sin(ang);
            } else if (ls.type === "rail") {
                var u = 0.5 - 0.5 * Math.cos(state.timeAcc * (ls.speed || 1.2));
                ox = ls.x + (ls.x2 - ls.x) * u;
                oy = ls.y + (ls.y2 - ls.y) * u;
                if (railCarriages[lIdx]) {
                    railCarriages[lIdx].position.set(toWorldX(ox), 0, toWorldZ(oy));
                }
            }

            if (active) {
                tracePacket(ox, oy, dx, dy, ls.power || 60, ls.wl || 635, ls.pol || 0, !!ls.wide, null, 0, segments, detHits, null);
                if (ls.type === "dual") {
                    tracePacket(ox + dx * 0.01 + dy * 0.015, oy + dy * 0.01 - dx * 0.015, dx, dy, ls.power2 || 60, ls.wl2 || 532, ls.pol || 0, !!ls.wide, null, 0, segments, detHits, null);
                }
            } else if (warning) {
                traceWarningRay(ox, oy, dx, dy, ls.wl || 635, segments);
            }
        });

        var lit = {};
        var anyBurned = false;
        var anyOverloading = false;

        (lvl.detectors || []).forEach(function (det, dIdx) {
            var hits = detHits[dIdx] || [];
            var hasBad = hits.some(function (h) {
                return h.wl !== det.wl
                    || h.power > det.targetPower + det.tolPower + 1e-4
                    || (det.needsFocus && !h.focused);
            });
            var hasGood = hits.some(function (h) {
                return h.wl === det.wl
                    && Math.abs(h.power - det.targetPower) <= det.tolPower + 1e-4
                    && (!det.needsFocus || h.focused);
            });

            var dm = detectorMeshes[dIdx];
            if (hasBad && !state.replayMode) {
                anyOverloading = true;
                state.anyOverloadWarned = true;
                state.detBadTimer[dIdx] = (state.detBadTimer[dIdx] || 0) + dt;
                if (dm) {
                    var blink = Math.floor(state.timeAcc * 14) % 2 === 0;
                    dm.domeMat.color.setHex(blink ? 0xef4444 : 0xf59e0b);
                    dm.domeMat.emissive.setHex(blink ? 0xef4444 : 0xf59e0b);
                    dm.warnRingMat.opacity = 0.85;
                }
                if (state.detBadTimer[dIdx] >= 0.50 && !anyBurned) {
                    anyBurned = true;
                    state.detectorBurns += 1;
                    spawnBurnParticles(det.x, det.y);
                    sfx.burnout();
                    resetAfterHazard("سوختن دتکتور! (-۲۰۰ امتیاز)");
                }
            } else {
                state.detBadTimer[dIdx] = Math.max(0, (state.detBadTimer[dIdx] || 0) - dt * 2.5);
                if (hasGood) {
                    if (!state.detectorsLit[dIdx] && !state.replayMode) sfx.detLock();
                    lit[dIdx] = true;
                }
                if (dm) {
                    dm.warnRingMat.opacity = 0;
                    dm.domeMat.color.setHex(lit[dIdx] ? 0x10b981 : 0x475569);
                    dm.domeMat.emissive.setHex(lit[dIdx] ? 0x10b981 : 0x0f172a);
                }
            }
        });

        if (anyOverloading && !anyBurned && !state.replayMode) {
            state.detTickAccum += dt;
            if (state.detTickAccum >= 0.14) {
                state.detTickAccum = 0;
                sfx.overloadTick();
            }
        } else {
            state.detTickAccum = 0;
        }

        state.detectorsLit = lit;
        updateBeams3D(segments);
        return { segments: segments, lit: lit, anyBurned: anyBurned };
    }

    function updateReplayPlayback(dt, lvl) {
        state.elapsedMs += dt * 1000;
        state.timeAcc += dt;
        var tSec = state.elapsedMs / 1000;
        var rd = state.replayData || {};
        var frames = rd.frames || [];
        var optics = rd.optics || [];

        while (state.replayOpticIdx < optics.length && optics[state.replayOpticIdx].t <= tSec) {
            state.placed = (optics[state.replayOpticIdx].placed || []).map(function (o) {
                return { cx: o.cx, cy: o.cy, kind: o.kind, angle: o.angle || 0 };
            });
            rebuildPlaced3D();
            state.replayOpticIdx += 1;
        }

        if (frames.length) {
            while (state.replayCursor + 1 < frames.length && frames[state.replayCursor + 1].t <= tSec) {
                state.replayCursor += 1;
            }
            var fA = frames[state.replayCursor];
            var fB = frames[Math.min(frames.length - 1, state.replayCursor + 1)];
            var alpha = (fB.t > fA.t) ? Math.min(1, Math.max(0, (tSec - fA.t) / (fB.t - fA.t))) : 0;
            state.mouse.x = fA.x + (fB.x - fA.x) * alpha;
            state.mouse.y = fA.y + (fB.y - fA.y) * alpha;
            state.mouse.angle = fA.a + (fB.a - fA.a) * alpha;
            state.mouse.vx = fB.t > fA.t ? (fB.x - fA.x) / (fB.t - fA.t) : 0;
            state.mouse.vy = fB.t > fA.t ? (fB.y - fA.y) / (fB.t - fA.t) : 0;
        }

        state.running = false;
        moveMouse(dt);
        var replayStep = stepOpticsAndHazards(dt, lvl);
        paintExit(lvl.detectors.every(function (_, idx) { return !!replayStep.lit[idx]; }));
        updateHud();

        if (tSec > state.replayDuration + 1.1) {
            loadLevel(state.levelIdx, false);
        }
    }

    function update(dt) {
        updateBurnParticles(dt);
        var lvl = getCurrentLvl();
        if (state.replayMode) {
            updateReplayPlayback(dt, lvl);
            return;
        }
        if (!state.running || state.completed || state.paused) return;

        // Live ascending timer — synced with active wall clock so lag/tab switches don't trigger time_tampered
        var wallElapsedMs = state.runWallStartMs > 0
            ? Math.max(0, performance.now() - state.runWallStartMs - state.runPausedTotalMs)
            : state.elapsedMs;
        state.elapsedMs = Math.max(state.elapsedMs + dt * 1000, wallElapsedMs);
        state.timeAcc += dt;
        if (state.warnCooldown > 0) state.warnCooldown = Math.max(0, state.warnCooldown - dt);

        lvl.plates.forEach(function (pl) {
            if (Math.hypot(state.mouse.x - pl.x, state.mouse.y - pl.y) < 0.45) {
                if (!state.platesState[pl.targetGate]) sfx.plate();
                state.platesState[pl.targetGate] = pl.duration;
            } else if (state.platesState[pl.targetGate] > 0) {
                state.platesState[pl.targetGate] = Math.max(0, state.platesState[pl.targetGate] - dt);
            }
            var pm = plateMeshes[pl.targetGate];
            if (pm) {
                var active = (state.platesState[pl.targetGate] || 0) > 0;
                pm.mat.color.setHex(active ? 0x10b981 : 0xffd60a);
                pm.mat.emissive.setHex(active ? 0x10b981 : 0xffc300);
                pm.mesh.position.y = active ? 0.012 : 0.03;
            }
        });

        moveMouse(dt);

        // Dual-Path Risk Shortcut Tracking (Stages 6..10)
        if (lvl.riskZone && !state.tookRiskPath) {
            var mcx = Math.floor(state.mouse.x), mcy = Math.floor(state.mouse.y);
            var rz = lvl.riskZone;
            if (mcx >= rz.x1 && mcx <= rz.x2 && mcy >= rz.y1 && mcy <= rz.y2) {
                state.tookRiskPath = true;
            }
        }

        // Compact Replay Frame Sampling (every 0.15s or on grid-cell transition so corners stay exact)
        state.replaySampleAcc += dt;
        var curCellKey = Math.floor(state.mouse.x) + "," + Math.floor(state.mouse.y);
        var cellChanged = curCellKey !== state.lastCellKey;
        if (state.replayFrames.length === 0 || state.replaySampleAcc >= 0.15 || (cellChanged && state.replaySampleAcc >= 0.04)) {
            state.replaySampleAcc = 0;
            state.lastCellKey = curCellKey;
            pushReplayFrame(false);
        }

        // Pulse photons travel linearly along the 473nm optogenetic laser beam
        while (pulseSpheres.length < state.pulseAnims.length) {
            var sp = new THREE.Mesh(pulseGeo, pulseMat);
            scene.add(sp);
            pulseSpheres.push(sp);
        }
        while (pulseSpheres.length > state.pulseAnims.length) {
            scene.remove(pulseSpheres.pop());
        }
        for (var p = state.pulseAnims.length - 1; p >= 0; p--) {
            state.pulseAnims[p].t += dt * 3.8;
            if (state.pulseAnims[p].t > 1) {
                state.pulseAnims.splice(p, 1);
                state.shockwave = 1.0;
            } else if (pulseSpheres[p]) {
                pulseSpheres[p].position.lerpVectors(laserLineStart, laserLineEnd, state.pulseAnims[p].t);
            }
        }
        if (state.shockwave > 0) {
            state.shockwave = Math.max(0, state.shockwave - dt * 3.2);
            shockwaveRing.material.opacity = state.shockwave;
            var sc = 1 + (1 - state.shockwave) * 1.8;
            shockwaveRing.scale.set(sc, sc, 1);
        } else {
            shockwaveRing.material.opacity = 0;
        }

        var stepRes = stepOpticsAndHazards(dt, lvl);
        var segments = stepRes.segments;
        var lit = stepRes.lit;
        var anyBurned = stepRes.anyBurned;

        // Exit ring glow
        var allDetectorsLit = (lvl.detectors || []).every(function (_, idx) { return !!lit[idx]; });
        paintExit(allDetectorsLit);

        // Strict Laser Collision -> Immediate Mouse Reset & Error Counter (-150)
        if (!anyBurned) {
            for (var s = 0; s < segments.length; s++) {
                var seg = segments[s];
                if (seg.warning || seg.power < 1) continue;
                if (distPointToSeg(state.mouse.x, state.mouse.y, seg.x1, seg.y1, seg.x2, seg.y2) < 0.21) {
                    state.laserHits += 1;
                    sfx.laserHit();
                    resetAfterHazard("برخورد با پرتو لیزر! (-۱۵۰ امتیاز)");
                    break;
                }
            }
        }

        // Exit Check
        var exitDist = Math.hypot(state.mouse.x - state.exit.x, state.mouse.y - state.exit.y);
        if (!allDetectorsLit && exitDist < 0.52 && state.warnCooldown <= 0) {
            state.warnCooldown = 1.6;
            setMouseTelemetry("قفل نوری دتکتورها باز نیست!", true, "alert");
            sfx.overheatWarn();
        }
        if (allDetectorsLit && exitDist < 0.48) {
            state.running = false;
            state.completed = true;
            state.keys = {};
            pushReplayFrame(true);
            triggerOperatorReaction("win");
            setMouseTelemetry("رسیدن به اتاقک خروجی!", false, "pulse");
            sfx.win();
            var elapsedSec = (state.elapsedMs / 1000).toFixed(1);
            var hasNext = state.levelIdx + 1 < LEVELS.length;
            showOverlay(
                "مرحله " + lvl.id + " با موفقیت تکمیل شد!",
                "زمان: " + elapsedSec + " ثانیه · پالس‌ها: " + state.pulses + " · در حال ثبت امتیاز در سرور...",
                "⏳ در حال ثبت امتیاز در سرور...",
                function () {}
            );
            if (overlayBtn) overlayBtn.disabled = true;

            function handleScoreResponse(res) {
                if (overlayBtn) overlayBtn.disabled = false;
                if (!overlayDesc) return;
                if (res && res.ok) {
                    var b = res.breakdown || {};
                    var modeTag = res.is_official
                        ? ("ثبت رسمی (تلاش " + res.official_used + " از " + res.official_max + ")")
                        : "تمرین آزاد (۲ تلاش رسمی قبلاً ثبت شده)";
                    var detailParts = [
                        "پایه: " + (b.base || 0),
                        "سرعت: +" + (b.time_bonus || 0),
                        "بهره‌وری: +" + (b.opt_bonus || 0)
                    ];
                    if (b.flawless_bonus) detailParts.push("بدون خطا: +" + b.flawless_bonus);
                    if (b.sniper_bonus) detailParts.push("تک‌تیرانداز: +" + b.sniper_bonus);
                    if (b.laser_penalty) detailParts.push("لیزر: -" + b.laser_penalty);
                    if (b.burn_penalty) detailParts.push("سوختن دتکتور: -" + b.burn_penalty);
                    if (b.overheat_penalty) detailParts.push("داغی منبع لیزر: -" + b.overheat_penalty);
                    if (overlayBadgesEl && Array.isArray(res.badge_items) && res.badge_items.length) {
                        overlayBadgesEl.innerHTML = res.badge_items.map(function (bg) {
                            return '<span class="opto-lab-badge opto-badge-' + escapeHtml(bg.slug) + '">' + escapeHtml(bg.label) + '</span>';
                        }).join("");
                        overlayBadgesEl.removeAttribute("hidden");
                    }
                    var rankPart = res.my_rank ? (" · رتبه: #" + res.my_rank) : "";
                    overlayDesc.textContent = modeTag + " | امتیاز مرحله: " + res.level_score + " (" + detailParts.join(" · ") + ") | مجموع رسمی: " + res.total_score + rankPart;
                    if (overlayBtn) {
                        var nextUnlocked = typeof res.max_unlocked === "number" ? res.max_unlocked >= Math.min(LEVELS.length, lvl.id + 1) : true;
                        if (hasNext && nextUnlocked) {
                            overlayBtn.textContent = "مرحله بعدی ←";
                            overlayBtn.onclick = function () { loadLevel(state.levelIdx + 1, false); };
                        } else if (!hasNext) {
                            overlayBtn.textContent = "تکرار از مرحله ۱";
                            overlayBtn.onclick = function () { loadLevel(0, false); };
                        } else {
                            overlayBtn.textContent = "↻ تکرار همین مرحله";
                            overlayBtn.onclick = function () { loadLevel(state.levelIdx, false); };
                        }
                    }
                } else {
                    var errCode = (res && res.error) ? res.error : "شبکه";
                    overlayDesc.textContent = "خطا در ثبت سرور (" + errCode + ") · برای باز شدن مرحله بعدی باید امتیاز در سرور ثبت شود.";
                    if (overlayBtn) {
                        if (state.runToken && errCode !== "missing_run_token" && errCode !== "invalid_run_token" && errCode !== "unauthorized") {
                            overlayBtn.textContent = "↻ تلاش مجدد برای ثبت امتیاز";
                            overlayBtn.onclick = function () {
                                overlayBtn.disabled = true;
                                overlayBtn.textContent = "⏳ در حال ارسال مجدد به سرور...";
                                submitScore(lvl, handleScoreResponse);
                            };
                        } else {
                            overlayBtn.textContent = "↻ تکرار همین مرحله";
                            overlayBtn.onclick = function () { loadLevel(state.levelIdx, false); };
                        }
                    }
                }
            }
            submitScore(lvl, handleScoreResponse);
        }
        updateHud();
    }

    var lastW = 0, lastH = 0, lastDpr = 0;

    function resizeRenderer() {
        var wrap = canvas.parentElement;
        var w = Math.max(1, canvas.clientWidth || (wrap ? wrap.clientWidth : 800));
        var h = Math.max(1, canvas.clientHeight || (wrap ? wrap.clientHeight : 500));
        var dpr = Math.min(window.devicePixelRatio || 1, w < 720 ? 1.5 : 2);
        if (w !== lastW || h !== lastH || dpr !== lastDpr) {
            lastW = w; lastH = h; lastDpr = dpr;
            renderer.setPixelRatio(dpr);
            renderer.setSize(w, h, false);
            camera.aspect = w / h;
            camera.updateProjectionMatrix();
            if (!state.cam.manualZoom) {
                state.cam.radius = getDefaultRadius(camera.aspect);
                updateCamera();
            }
        }
    }

    function enforceClientIntegrity() {
        if (state.paused) {
            if (!pauseOverlayEl || !pauseOverlayEl.isConnected) {
                state.running = false;
                loadLevel(state.levelIdx, false);
                return false;
            }
            if (!canvas.classList.contains("is-paused")) canvas.classList.add("is-paused");
            if (pauseOverlayEl.hasAttribute("hidden")) pauseOverlayEl.removeAttribute("hidden");
        }
        return true;
    }

    if (typeof window.MutationObserver === "function" && pauseOverlayEl) {
        new MutationObserver(function () { enforceClientIntegrity(); }).observe(pauseOverlayEl, {
            attributes: true,
            attributeFilter: ["hidden", "style", "class"]
        });
    }

    function loop(ts) {
        if (!state.lastTs) state.lastTs = ts;
        var dt = Math.min(0.05, (ts - state.lastTs) / 1000);
        state.lastTs = ts;
        if (enforceClientIntegrity()) {
            resizeRenderer();
            update(dt);
            updateOperatorMotion(dt);
            renderer.render(scene, camera);
        }
        requestAnimationFrame(loop);
    }

    window.addEventListener("resize", resizeRenderer);
    resizeRenderer();
    updateCamera();
    var initialIdx = Math.max(0, Math.min(LEVELS.length - 1, Number(savedState.max_level || 0)));
    loadLevel(initialIdx, false);
    refreshLeaderboard();
    connectLeaderboardWs();
    setInterval(function () { if (!wsConnected) refreshLeaderboard(); }, 18000);
    requestAnimationFrame(loop);
})();
