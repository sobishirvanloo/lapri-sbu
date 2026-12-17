/* Opto-Mouse Maze Pro — Full 3D Three.js WebGL Engine (10 Verified Solvable Levels) */
(function () {
    "use strict";

    var root = document.getElementById("opto-maze-root");
    var canvas = document.getElementById("opto-maze-canvas");
    if (!root || !canvas || typeof window.THREE === "undefined") return;

    var THREE = window.THREE;

    var liveCam = document.getElementById("opto-live-cam");
    var liveImgWrap = document.getElementById("opto-live-img-wrap");
    var liveCaption = document.getElementById("opto-live-caption");
    var pupilEls = root.querySelectorAll(".opto-eye-pupil");
    var mouseCard = document.getElementById("opto-mouse-card");
    var mouseStateEl = document.getElementById("opto-mouse-state");
    var overlayEl = document.getElementById("opto-overlay");
    var overlayTitle = document.getElementById("opto-overlay-title");
    var overlayDesc = document.getElementById("opto-overlay-desc");
    var overlayBtn = document.getElementById("opto-overlay-btn");
    var levelBarEl = document.getElementById("opto-level-bar");
    var toolsEl = document.getElementById("opto-tools");
    var toolActionsEl = document.getElementById("opto-tool-actions");
    var economyBadgeEl = document.getElementById("opto-economy-badge");
    var levelHintEl = document.getElementById("opto-level-hint");

    var hudLevel = document.getElementById("hud-level");
    var hudTime = document.getElementById("hud-time");
    var hudTimePill = document.getElementById("hud-time-pill");
    var hudDetectors = document.getElementById("hud-detectors");
    var hudPulses = document.getElementById("hud-pulses");
    var hudDeaths = document.getElementById("hud-deaths");
    var hudDeathsPill = document.getElementById("hud-deaths-pill");
    var hudElements = document.getElementById("hud-elements");
    var hudScore = document.getElementById("hud-score");
    var hudGatePill = document.getElementById("hud-gate-pill");
    var hudGate = document.getElementById("hud-gate");
    var fullScreenBtn = document.getElementById("opto-fullscreen-btn");
    var canvasFsBtn = document.getElementById("opto-canvas-fullscreen");
    var fullFrameBtns = root.querySelectorAll("[data-fullframe-toggle]");
    var restartBtn = document.getElementById("opto-restart-btn");
    var soundBtn = document.getElementById("opto-sound-btn");
    var camResetBtn = document.getElementById("opto-cam-reset");
    var zoomInBtn = document.getElementById("opto-zoom-in");
    var zoomOutBtn = document.getElementById("opto-zoom-out");

    var scoreUrl = root.dataset.scoreUrl || "";
    var leaderboardUrl = root.dataset.leaderboardUrl || "";
    var canSave = root.dataset.authenticated === "1";
    if (!canSave) return;

    var COLS = 14;
    var ROWS = 9;

    function toWorldX(gx) { return gx - COLS / 2; }
    function toWorldZ(gy) { return gy - ROWS / 2; }

    // Sound effects (Web Audio API)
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
            g.gain.setValueAtTime(gainVal || 0.05, audioCtx.currentTime);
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

    // 10 Mathematically Verified Solvable Progressive Levels
    var LEVELS = [
        {
            "id": 1,
            "name": "آغاز در آزمایشگاه قفل‌شده",
            "hint": "با آینه پرتو بالا را به سنسور سمت راست برسانید، مسیر لیزر پایین را با مسدودکننده ببندید و از پالس سریع بگذرید.",
            "map": [
                "##############",
                "#S...#.......#",
                "#....#..###..#",
                "#....#....D..#",
                "####.###.##..#",
                "#.........#..#",
                "#..#####..#..#",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 6.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 1.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "pulsing",
                    "x": 9.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.45,
                    "duty": 0.56,
                    "phase": 0
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 10.5,
                    "y": 3.5
                }
            ],
            "inventory": {
                "mirror": 1,
                "blocker": 1
            }
        },
        {
            "id": 2,
            "name": "فیلتر امن و ریتم تند",
            "hint": "فیلتر کاهنده را روی گذرگاه میانی بگذارید تا لیزر آبی و ایمن شود؛ سپس با آینه سنسور بالا-راست را روشن کرده از دو پالس تند عبور کنید.",
            "map": [
                "##############",
                "#S....#......#",
                "#.###.#..##..#",
                "#.....#...#D.#",
                "#####.######.#",
                "#.........#..#",
                "#..#####.##..#",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 5.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 8.5,
                    "y": 1.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "pulsing",
                    "x": 9.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.3,
                    "duty": 0.58,
                    "phase": 0
                },
                {
                    "type": "pulsing",
                    "x": 11.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.3,
                    "duty": 0.58,
                    "phase": 0.65
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 11.5,
                    "y": 3.5
                }
            ],
            "inventory": {
                "attenuator": 1,
                "mirror": 1
            }
        },
        {
            "id": 3,
            "name": "رادار چرخان و دروازه زمانی",
            "hint": "نور گذرگاه کلید را با فیلتر کاهنده ایمن کنید، با آینه سنسور بالا را بزنید و پس از فشردن کلید زرد پیش از ۵ ثانیه به خروجی برسید!",
            "map": [
                "##############",
                "#S..#........#",
                "#...#..####..#",
                "#P..#.......D#",
                "#......##.####",
                "#####..##.####",
                "#............#",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 3.5,
                    "y": 2.5,
                    "dx": -1,
                    "dy": 0
                },
                {
                    "type": "static",
                    "x": 6.5,
                    "y": 1.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "sweeping",
                    "x": 8.5,
                    "y": 3.5,
                    "angle": 0,
                    "speed": 1.45
                },
                {
                    "type": "static",
                    "x": 10.5,
                    "y": 6.5,
                    "dx": 0,
                    "dy": 1,
                    "gateId": "g3"
                },
                {
                    "type": "pulsing",
                    "x": 4.5,
                    "y": 6.5,
                    "dx": 0,
                    "dy": 1,
                    "period": 1.35,
                    "duty": 0.58,
                    "phase": 0
                }
            ],
            "plates": [
                {
                    "x": 1.5,
                    "y": 3.5,
                    "targetGate": "g3",
                    "duration": 5.2
                }
            ],
            "detectors": [
                {
                    "x": 12.5,
                    "y": 3.5
                }
            ],
            "inventory": {
                "attenuator": 1,
                "mirror": 1
            }
        },
        {
            "id": 4,
            "name": "منشور دوگانه در رگبار پالس",
            "hint": "با تقسیم‌کننده پرتو یک لیزر را به سنسور اول و شاخه دیگر را با آینه به سنسور دوم بتابانید؛ سپس پرتو پایینی را مسدود کنید.",
            "map": [
                "##############",
                "#S...........#",
                "#..###..###..#",
                "#..D.........#",
                "#....#.##.#..#",
                "#...........D#",
                "#.##..###.##.#",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 6.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 2.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "pulsing",
                    "x": 11.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1,
                    "period": 1.25,
                    "duty": 0.6,
                    "phase": 0
                },
                {
                    "type": "sweeping",
                    "x": 4.5,
                    "y": 5.5,
                    "angle": 0,
                    "speed": 1.45
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 3.5,
                    "y": 3.5
                },
                {
                    "x": 12.5,
                    "y": 5.5
                }
            ],
            "inventory": {
                "splitter": 1,
                "mirror": 1,
                "blocker": 1
            }
        },
        {
            "id": 5,
            "name": "دوئل رادارها و انعکاس مضاعف",
            "hint": "با منشور و آینه هر دو سنسور را روشن کرده و گذرگاه پایین را با مسدودکننده امن کنید (مواظب رادارهای معکوس باشید).",
            "map": [
                "##############",
                "#S...........#",
                "#.###.....D..#",
                "#..D#........#",
                "#....####....#",
                "#............#",
                "#...#.....#.##",
                "#...#.......E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 1.5,
                    "y": 5.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "sweeping",
                    "x": 5.5,
                    "y": 2.5,
                    "angle": 0,
                    "speed": 1.55
                },
                {
                    "type": "sweeping",
                    "x": 9.5,
                    "y": 4.5,
                    "angle": 1.5,
                    "speed": -1.55
                },
                {
                    "type": "static",
                    "x": 5.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 10.5,
                    "y": 2.5
                },
                {
                    "x": 3.5,
                    "y": 3.5
                }
            ],
            "inventory": {
                "splitter": 1,
                "mirror": 1,
                "blocker": 1
            }
        },
        {
            "id": 6,
            "name": "تونل کاهنده و قفل دوقلو",
            "hint": "تونل میانی را با فیلتر کاهنده ایمن کنید تا پرتو آبی هر دو سنسور را هم‌زمان روشن کند؛ سپس کلید زرد را بزنید و سریع از گذرگاه پایین به خروجی برسید!",
            "map": [
                "##############",
                "#S...........#",
                "#.##.#..##.###",
                "#P...........#",
                "######.#######",
                "#..........D.#",
                "#..D...#######",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 6.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "sweeping",
                    "x": 8.5,
                    "y": 3.5,
                    "angle": 0.4,
                    "speed": 1.65
                },
                {
                    "type": "static",
                    "x": 9.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0,
                    "gateId": "g6"
                },
                {
                    "type": "pulsing",
                    "x": 4.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.25,
                    "duty": 0.6,
                    "phase": 0
                }
            ],
            "plates": [
                {
                    "x": 1.5,
                    "y": 3.5,
                    "targetGate": "g6",
                    "duration": 6.0
                }
            ],
            "detectors": [
                {
                    "x": 11.5,
                    "y": 5.5
                },
                {
                    "x": 3.5,
                    "y": 6.5
                }
            ],
            "inventory": {
                "attenuator": 1,
                "splitter": 1,
                "mirror": 1
            }
        },
        {
            "id": 7,
            "name": "آینه‌های متقاطع و رگبار دوطرفه",
            "hint": "پرتو افقی بالا را با منشور و دو آینه به دو سنسور دور برسانید و هم‌زمان لیزر ردیف پایین را برای باز کردن مسیر خروج مسدود کنید.",
            "map": [
                "##############",
                "#S...#.......#",
                "#....#..#..D.#",
                "#............#",
                "#.##..########",
                "#............#",
                "#.D..###.....#",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 4.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 12.5,
                    "y": 5.5,
                    "dx": -1,
                    "dy": 0
                },
                {
                    "type": "pulsing",
                    "x": 6.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1,
                    "period": 1.2,
                    "duty": 0.62,
                    "phase": 0
                },
                {
                    "type": "pulsing",
                    "x": 9.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.2,
                    "duty": 0.62,
                    "phase": 0.55
                },
                {
                    "type": "sweeping",
                    "x": 6.5,
                    "y": 5.5,
                    "angle": 0,
                    "speed": 1.65
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 2.5,
                    "y": 6.5
                },
                {
                    "x": 11.5,
                    "y": 2.5
                }
            ],
            "inventory": {
                "splitter": 1,
                "mirror": 2,
                "blocker": 1
            }
        },
        {
            "id": 8,
            "name": "کمربند راداری سه‌لایه",
            "hint": "نور را به دو سنسور برسانید، پرتو مسدودکننده گذرگاه را آبی کنید و پس از فشردن کلید، از میان دو رادار سریع بگذرید.",
            "map": [
                "##############",
                "#S....#......#",
                "#.P...#..##..#",
                "#.........D..#",
                "###.######.###",
                "#............#",
                "#...D###..####",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 3.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 11.5,
                    "y": 5.5,
                    "dx": -1,
                    "dy": 0
                },
                {
                    "type": "sweeping",
                    "x": 5.5,
                    "y": 2.5,
                    "angle": 0.2,
                    "speed": 1.75
                },
                {
                    "type": "sweeping",
                    "x": 7.5,
                    "y": 5.5,
                    "angle": 1.1,
                    "speed": -1.75
                },
                {
                    "type": "static",
                    "x": 9.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0,
                    "gateId": "g8"
                }
            ],
            "plates": [
                {
                    "x": 2.5,
                    "y": 2.5,
                    "targetGate": "g8",
                    "duration": 5.0
                }
            ],
            "detectors": [
                {
                    "x": 10.5,
                    "y": 3.5
                },
                {
                    "x": 4.5,
                    "y": 6.5
                }
            ],
            "inventory": {
                "attenuator": 1,
                "splitter": 1,
                "mirror": 1
            }
        },
        {
            "id": 9,
            "name": "شبکه سه‌گانه موج پیاپی",
            "hint": "با دو منشور و یک آینه هر ۳ سنسور نوری را یکجا روشن کنید، پرتو سدکننده ردیف پایین را مسدود کرده و از موج پالس‌ها بگذرید!",
            "map": [
                "##############",
                "#S..#........#",
                "#...#..####..#",
                "#..D.......D.#",
                "#....###D.#..#",
                "#............#",
                "#..####....###",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 2.5,
                    "y": 5.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "static",
                    "x": 8.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "pulsing",
                    "x": 5.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1,
                    "period": 1.15,
                    "duty": 0.62,
                    "phase": 0
                },
                {
                    "type": "pulsing",
                    "x": 7.5,
                    "y": 7.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.15,
                    "duty": 0.62,
                    "phase": 0.55
                },
                {
                    "type": "sweeping",
                    "x": 8.5,
                    "y": 3.5,
                    "angle": 0,
                    "speed": 1.8
                }
            ],
            "plates": [],
            "detectors": [
                {
                    "x": 3.5,
                    "y": 3.5
                },
                {
                    "x": 11.5,
                    "y": 3.5
                },
                {
                    "x": 8.5,
                    "y": 4.5
                }
            ],
            "inventory": {
                "splitter": 2,
                "mirror": 1,
                "blocker": 1
            }
        },
        {
            "id": 10,
            "name": "آزمون نهایی استاد اپتوژنتیک",
            "hint": "اوج چالش: هر ۳ سنسور نوری را فعال کنید، تونل میانی را با فیلتر کاهنده ایمن سازید، کلید زمانی را بزنید و از میان ۲ رادار سریع بگذرید!",
            "map": [
                "##############",
                "#S..#........#",
                "#P..#..D...D.#",
                "#............#",
                "#####.####.###",
                "#............#",
                "#..D..####.###",
                "#...........E#",
                "##############"
            ],
            "lasers": [
                {
                    "type": "static",
                    "x": 5.5,
                    "y": 1.5,
                    "dx": 0,
                    "dy": 1
                },
                {
                    "type": "static",
                    "x": 6.5,
                    "y": 3.5,
                    "dx": 1,
                    "dy": 0
                },
                {
                    "type": "sweeping",
                    "x": 8.5,
                    "y": 3.5,
                    "angle": 0.2,
                    "speed": 1.85
                },
                {
                    "type": "sweeping",
                    "x": 8.5,
                    "y": 5.5,
                    "angle": 1.6,
                    "speed": -1.8
                },
                {
                    "type": "static",
                    "x": 10.5,
                    "y": 7.5,
                    "dx": 1,
                    "dy": 0,
                    "gateId": "g10"
                },
                {
                    "type": "pulsing",
                    "x": 10.5,
                    "y": 5.5,
                    "dx": 0,
                    "dy": -1,
                    "period": 1.15,
                    "duty": 0.62,
                    "phase": 0
                }
            ],
            "plates": [
                {
                    "x": 1.5,
                    "y": 2.5,
                    "targetGate": "g10",
                    "duration": 6.5
                }
            ],
            "detectors": [
                {
                    "x": 7.5,
                    "y": 2.5
                },
                {
                    "x": 11.5,
                    "y": 2.5
                },
                {
                    "x": 3.5,
                    "y": 6.5
                }
            ],
            "inventory": {
                "attenuator": 1,
                "splitter": 1,
                "mirror": 2
            }
        }
    ];
    var MAX_DEATHS = 3;
    function getMaxTimeS(lvl) {
        return 22 + lvl.id * 9;
    }
    function getInventoryTotal(lvl) {
        return Object.values(lvl.inventory || {}).reduce(function (a, b) { return a + (Number(b) || 0); }, 0);
    }

    var TOOL_NAMES = {
        blocker: "مسدودکننده پرتو",
        mirror: "آینه چرخان",
        splitter: "تقسیم‌کننده پرتو",
        attenuator: "فیلتر کاهنده"
    };

    var TOOL_ICONS = {
        mirror: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="6" y1="18" x2="18" y2="6" stroke-width="2.6"/><path d="M3 10h8v-7" stroke="#f59e0b" stroke-width="2"/><polyline points="8 5 11 2 14 5" stroke="#f59e0b"/></svg>',
        splitter: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="7" width="10" height="10" rx="2"/><line x1="7" y1="17" x2="17" y2="7"/><path d="M2 12h19" stroke="#06b6d4"/><path d="M12 12V3" stroke="#10b981"/></svg>',
        attenuator: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="4" width="6" height="16" rx="2" fill="currentColor" fill-opacity="0.16"/><line x1="2" y1="12" x2="9" y2="12" stroke="#ef4444" stroke-width="2.4"/><line x1="15" y1="12" x2="22" y2="12" stroke="#38bdf8" stroke-dasharray="2 2"/></svg>',
        blocker: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="12" y="4" width="6" height="16" rx="1.5" fill="currentColor" fill-opacity="0.22"/><line x1="2" y1="12" x2="12" y2="12" stroke="#ef4444" stroke-width="2.4"/><line x1="19" y1="8" x2="22" y2="6"/><line x1="19" y1="16" x2="22" y2="18"/></svg>',
        rotate: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',
        remove: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/></svg>',
        clear: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>'
    };

    var GUEST_STORE_KEY = "quantum_opto_maze_guest_v1";
    var savedState = {};
    try {
        var progressNode = document.getElementById("opto-maze-progress");
        if (progressNode && progressNode.textContent) {
            savedState = JSON.parse(progressNode.textContent);
        } else if (root.dataset.progress) {
            savedState = JSON.parse(root.dataset.progress);
        }
    } catch (e) {}
    if (!canSave) {
        try {
            var guestSaved = JSON.parse(sessionStorage.getItem(GUEST_STORE_KEY) || "{}");
            if (guestSaved && guestSaved.level_scores) savedState = guestSaved;
        } catch (e) {}
    }

    var state = {
        levelIdx: 0,
        maxUnlocked: Math.max(1, Math.min(LEVELS.length, (savedState.max_level || 0) + 1)),
        totalScore: savedState.total_score || 0,
        cleared: savedState.level_scores || {},
        mouse: { x: 1.5, y: 1.5, vx: 0, vy: 0, angle: 0, stride: 0, bank: 0 },
        start: { x: 1.5, y: 1.5 },
        exit: { x: 12.5, y: 7.5 },
        post: { x: 0.4, y: 1.5 },
        placed: [],
        selectedTool: null,
        removeMode: false,
        ghostAngle: 45,
        hoverCell: null,
        lastEditedOptic: null,
        platesState: {},
        pulses: 0,
        pulseAnims: [],
        deaths: 0,
        elapsedMs: 0,
        timeAcc: 0,
        running: false,
        paused: false,
        keys: {},
        lastTs: 0,
        detectorsLit: {},
        shockwave: 0,
        cam: { theta: 0, phi: 0.62, radius: 11.4, manualZoom: false }
    };

    function getDefaultRadius(aspect) {
        var tanHalf = Math.tan((42 * Math.PI / 180) / 2);
        var a = Math.max(0.65, aspect || 1.5);
        var rHoriz = 7.7 / (tanHalf * a);
        var rVert = (4.8 * Math.cos(0.62) + 0.85) / tanHalf;
        return Math.max(10.6, Math.min(25, Math.max(rHoriz, rVert)));
    }

    // -----------------------------------------------------------------------
    // Three.js WebGL Scene Setup (Studio White + PBR Optical Table + Soft Shadows)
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
    scene.background = new THREE.Color(0xffffff);
    scene.fog = new THREE.Fog(0xffffff, 22, 42);

    var camera = new THREE.PerspectiveCamera(42, 16 / 10, 0.1, 80);

    var hemiLight = new THREE.HemisphereLight(0xffffff, 0xcbd5e1, 0.95);
    scene.add(hemiLight);

    var keyLight = new THREE.DirectionalLight(0xffffff, 1.15);
    keyLight.position.set(6, 15, 8);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.width = isLowPower ? 512 : 1024;
    keyLight.shadow.mapSize.height = isLowPower ? 512 : 1024;
    keyLight.shadow.camera.near = 2;
    keyLight.shadow.camera.far = 35;
    keyLight.shadow.camera.left = -10;
    keyLight.shadow.camera.right = 10;
    keyLight.shadow.camera.top = 8;
    keyLight.shadow.camera.bottom = -8;
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    var fillLight = new THREE.DirectionalLight(0xbae6fd, 0.45);
    fillLight.position.set(-8, 9, -6);
    scene.add(fillLight);

    // White studio floor receiving soft shadows
    var studioFloor = new THREE.Mesh(
        new THREE.PlaneGeometry(50, 50),
        new THREE.ShadowMaterial({ opacity: 0.16 })
    );
    studioFloor.rotation.x = -Math.PI / 2;
    studioFloor.position.y = -1.65;
    studioFloor.receiveShadow = true;
    scene.add(studioFloor);

    // Procedural Brushed Steel + M6 Breadboard Texture
    function makeBreadboardTexture() {
        var c = document.createElement("canvas");
        c.width = 1024;
        c.height = 658;
        var g = c.getContext("2d");
        var grad = g.createLinearGradient(0, 0, c.width, c.height);
        grad.addColorStop(0, "#334155");
        grad.addColorStop(0.5, "#475569");
        grad.addColorStop(1, "#334155");
        g.fillStyle = grad;
        g.fillRect(0, 0, c.width, c.height);
        // Subtle brushed metal lines
        g.strokeStyle = "rgba(255,255,255,0.035)";
        g.lineWidth = 1;
        for (var y = 0; y < c.height; y += 3) {
            g.beginPath(); g.moveTo(0, y); g.lineTo(c.width, y); g.stroke();
        }
        // M6 threaded holes grid (14x9)
        var cw = c.width / COLS;
        var ch = c.height / ROWS;
        for (var row = 0; row < ROWS; row++) {
            for (var col = 0; col < COLS; col++) {
                var cx = (col + 0.5) * cw;
                var cy = (row + 0.5) * ch;
                g.fillStyle = "#0f172a";
                g.beginPath(); g.arc(cx, cy, 4.2, 0, Math.PI * 2); g.fill();
                g.strokeStyle = "rgba(148,163,184,0.5)";
                g.lineWidth = 1.2;
                g.beginPath(); g.arc(cx, cy, 5.5, 0, Math.PI * 2); g.stroke();
            }
        }
        var tex = new THREE.CanvasTexture(c);
        tex.anisotropy = 4;
        return tex;
    }

    // 3D Optical Breadboard Table Assembly
    var tableGroup = new THREE.Group();
    scene.add(tableGroup);

    var tableTop = new THREE.Mesh(
        new THREE.BoxGeometry(COLS, 0.28, ROWS),
        new THREE.MeshStandardMaterial({ map: makeBreadboardTexture(), metalness: 0.65, roughness: 0.34 })
    );
    tableTop.position.y = -0.14;
    tableTop.receiveShadow = true;
    tableTop.castShadow = true;
    tableGroup.add(tableTop);

    // Metallic thick rim
    var rimMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.78, roughness: 0.28 });
    var rimBox = new THREE.Mesh(new THREE.BoxGeometry(COLS + 0.45, 0.36, ROWS + 0.45), rimMat);
    rimBox.position.y = -0.22;
    rimBox.castShadow = true;
    tableGroup.add(rimBox);

    // Glowing cyan neon edge trim (#38BDF8)
    var neonTrim = new THREE.Mesh(
        new THREE.BoxGeometry(COLS + 0.5, 0.06, ROWS + 0.5),
        new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 0.9 })
    );
    neonTrim.position.y = -0.09;
    tableGroup.add(neonTrim);

    // 4 Pneumatic anti-vibration legs
    var legMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.82, roughness: 0.25 });
    var cushionMat = new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.6, roughness: 0.4 });
    [[-6.3, -3.9], [6.3, -3.9], [-6.3, 3.9], [6.3, 3.9]].forEach(function (pos) {
        var leg = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 1.3, 18), legMat);
        leg.position.set(pos[0], -1.0, pos[1]);
        leg.castShadow = true;
        tableGroup.add(leg);
        var ring = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, 0.14, 18), cushionMat);
        ring.position.set(pos[0], -1.58, pos[1]);
        tableGroup.add(ring);
    });

    // Hover highlight ring + translucent 3D optical ghost preview on M6 hole
    var hoverRingMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, side: THREE.DoubleSide, transparent: true, opacity: 0.85 });
    var hoverRing = new THREE.Mesh(
        new THREE.RingGeometry(0.22, 0.34, 24),
        hoverRingMat
    );
    hoverRing.rotation.x = -Math.PI / 2;
    hoverRing.position.y = 0.015;
    hoverRing.visible = false;
    scene.add(hoverRing);

    var ghostGroup = new THREE.Group();
    ghostGroup.visible = false;
    scene.add(ghostGroup);

    function canPlaceCell(cx, cy) {
        if (isWall(cx, cy)) return false;
        var lvl = LEVELS[state.levelIdx];
        var ch = lvl.map[cy][cx];
        if (ch === "S" || ch === "E" || ch === "D" || ch === "P") return false;
        if (lvl.lasers.some(function (ls) { return Math.floor(ls.x) === cx && Math.floor(ls.y) === cy; })) return false;
        if (Math.hypot(state.mouse.x - (cx + 0.5), state.mouse.y - (cy + 0.5)) < 0.42) return false;
        return true;
    }

    function updateGhostPreview() {
        while (ghostGroup.children.length) ghostGroup.remove(ghostGroup.children[0]);
        var hc = state.hoverCell;
        if (!hc || isWall(hc.cx, hc.cy)) {
            hoverRing.visible = false;
            ghostGroup.visible = false;
            return;
        }
        hoverRing.visible = true;
        hoverRing.position.x = toWorldX(hc.cx + 0.5);
        hoverRing.position.z = toWorldZ(hc.cy + 0.5);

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
        var lvl = LEVELS[state.levelIdx];
        var maxCount = state.selectedTool ? ((lvl.inventory && lvl.inventory[state.selectedTool]) || 0) : 0;
        var left = state.selectedTool ? (maxCount - countPlaced(state.selectedTool)) : 0;
        if (!state.selectedTool || left <= 0) {
            hoverRingMat.color.setHex(0x38bdf8);
            ghostGroup.visible = false;
            return;
        }

        hoverRingMat.color.setHex(0x10b981);
        ghostGroup.visible = true;
        ghostGroup.position.set(toWorldX(hc.cx + 0.5), 0, toWorldZ(hc.cy + 0.5));
        ghostGroup.rotation.y = (state.selectedTool === "mirror" || state.selectedTool === "splitter")
            ? (-state.ghostAngle * Math.PI / 180)
            : 0;

        var gColor = state.selectedTool === "blocker" ? 0x0f172a
            : (state.selectedTool === "attenuator" ? 0x38bdf8
            : (state.selectedTool === "splitter" ? 0x0ea5e9 : 0x10b981));
        var gGeo = state.selectedTool === "blocker"
            ? new THREE.BoxGeometry(0.56, 0.52, 0.24)
            : (state.selectedTool === "attenuator"
                ? new THREE.BoxGeometry(0.54, 0.5, 0.14)
                : new THREE.BoxGeometry(0.68, 0.52, 0.08));
        var gMesh = new THREE.Mesh(
            gGeo,
            new THREE.MeshBasicMaterial({ color: gColor, transparent: true, opacity: 0.45 })
        );
        gMesh.position.y = 0.32;
        ghostGroup.add(gMesh);
    }

    // -----------------------------------------------------------------------
    // 3D Articulated White Lab Mouse + Optogenetic Implant + Tail + 4 Legs
    // -----------------------------------------------------------------------
    var mouseGroup = new THREE.Group();
    scene.add(mouseGroup);

    var whiteFurMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.55, metalness: 0.06 });
    var pinkMat = new THREE.MeshStandardMaterial({ color: 0xf9a8d4, roughness: 0.5 });
    var eyeRubyMat = new THREE.MeshStandardMaterial({ color: 0x9f1239, emissive: 0x881337, emissiveIntensity: 0.5, roughness: 0.2 });
    var metalMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.9, roughness: 0.2 });
    var goldEmissiveMat = new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffd60a, emissiveIntensity: 1.1 });

    var mouseBodyMesh = new THREE.Mesh(new THREE.SphereGeometry(0.18, 20, 16), whiteFurMat);
    mouseBodyMesh.scale.set(1.35, 0.88, 0.92);
    mouseBodyMesh.position.set(-0.02, 0.16, 0);
    mouseBodyMesh.castShadow = true;
    mouseGroup.add(mouseBodyMesh);

    var mouseHeadGroup = new THREE.Group();
    mouseHeadGroup.position.set(0.18, 0.19, 0);
    mouseGroup.add(mouseHeadGroup);

    var headMesh = new THREE.Mesh(new THREE.SphereGeometry(0.12, 18, 14), whiteFurMat);
    headMesh.scale.set(1.2, 0.9, 0.9);
    headMesh.castShadow = true;
    mouseHeadGroup.add(headMesh);

    var noseMesh = new THREE.Mesh(new THREE.SphereGeometry(0.032, 10, 10), pinkMat);
    noseMesh.position.set(0.145, -0.015, 0);
    mouseHeadGroup.add(noseMesh);

    [-0.06, 0.06].forEach(function (ez) {
        var ear = new THREE.Mesh(new THREE.CylinderGeometry(0.062, 0.062, 0.02, 14), pinkMat);
        ear.rotation.z = Math.PI / 2 - 0.3;
        ear.position.set(-0.04, 0.095, ez);
        mouseHeadGroup.add(ear);
        var eye = new THREE.Mesh(new THREE.SphereGeometry(0.024, 10, 10), eyeRubyMat);
        eye.position.set(0.09, 0.035, ez * 0.9);
        mouseHeadGroup.add(eye);
    });

    // Whiskers
    var whiskerMat = new THREE.LineBasicMaterial({ color: 0x94a3b8 });
    [-1, 1].forEach(function (side) {
        [-0.02, 0.01, 0.04].forEach(function (ang) {
            var geo = new THREE.BufferGeometry().setFromPoints([
                new THREE.Vector3(0.12, -0.01, side * 0.03),
                new THREE.Vector3(0.14 + ang, -0.02 + ang * 0.3, side * 0.16)
            ]);
            mouseHeadGroup.add(new THREE.Line(geo, whiskerMat));
        });
    });

    // Optogenetic Head Implant Port + Golden Shockwave Ring
    var implantPort = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.038, 0.08, 12), metalMat);
    implantPort.position.set(0.0, 0.125, 0);
    mouseHeadGroup.add(implantPort);

    var implantRing = new THREE.Mesh(new THREE.TorusGeometry(0.042, 0.01, 8, 18), goldEmissiveMat);
    implantRing.rotation.x = Math.PI / 2;
    implantRing.position.set(0.0, 0.095, 0);
    mouseHeadGroup.add(implantRing);

    var shockwaveRing = new THREE.Mesh(
        new THREE.TorusGeometry(0.16, 0.015, 8, 28),
        new THREE.MeshBasicMaterial({ color: 0xffd60a, transparent: true, opacity: 0 })
    );
    shockwaveRing.rotation.x = Math.PI / 2;
    shockwaveRing.position.y = 0.28;
    mouseGroup.add(shockwaveRing);

    // 4 Articulated Legs
    var legs = [];
    [[0.12, 0.07], [0.12, -0.07], [-0.14, 0.08], [-0.14, -0.08]].forEach(function (lp) {
        var leg = new THREE.Mesh(new THREE.CapsuleGeometry ? new THREE.CylinderGeometry(0.024, 0.02, 0.11, 8) : new THREE.CylinderGeometry(0.024, 0.02, 0.11, 8), pinkMat);
        leg.position.set(lp[0], 0.055, lp[1]);
        mouseGroup.add(leg);
        legs.push(leg);
    });

    // 6-Segment Flexible Tail
    var tailSegments = [];
    for (var ts = 0; ts < 6; ts++) {
        var seg = new THREE.Mesh(new THREE.SphereGeometry(0.026 - ts * 0.0028, 8, 8), pinkMat);
        mouseGroup.add(seg);
        tailSegments.push(seg);
    }

    // -----------------------------------------------------------------------
    // Fiber Launch Post + Dynamic 3D Glowing Fiber + Golden Pulses
    // -----------------------------------------------------------------------
    var postGroup = new THREE.Group();
    scene.add(postGroup);
    var postBase = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 0.45, 16), rimMat);
    postBase.position.y = 0.225;
    postBase.castShadow = true;
    postGroup.add(postBase);
    var postTip = new THREE.Mesh(
        new THREE.SphereGeometry(0.09, 14, 14),
        new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 1.4 })
    );
    postTip.position.y = 0.48;
    postGroup.add(postTip);

    var fiberMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8,
        emissive: 0x38bdf8,
        emissiveIntensity: 1.1,
        roughness: 0.2
    });
    var fiberMesh = null;
    var currentFiberCurve = null;

    var pulseSpheres = [];
    var pulseGeo = new THREE.SphereGeometry(0.065, 12, 12);
    var pulseMat = new THREE.MeshBasicMaterial({ color: 0xffd60a });

    // Level-specific 3D Objects Group
    var levelGroup = new THREE.Group();
    scene.add(levelGroup);
    var placedGroup = new THREE.Group();
    scene.add(placedGroup);
    var beamGroup = new THREE.Group();
    scene.add(beamGroup);

    var plateMeshes = {};
    var detectorMeshes = [];
    var exitRingMesh = null;
    var exitGlowMat = null;

    function buildLevel3D() {
        while (levelGroup.children.length) levelGroup.remove(levelGroup.children[0]);
        plateMeshes = {};
        detectorMeshes = [];

        var lvl = LEVELS[state.levelIdx];
        var wallMat = new THREE.MeshStandardMaterial({ color: 0x001d3d, metalness: 0.5, roughness: 0.38 });
        var wallTrimMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.5 });

        for (var y = 0; y < ROWS; y++) {
            for (var x = 0; x < COLS; x++) {
                if (lvl.map[y][x] === "#") {
                    var wx = toWorldX(x + 0.5);
                    var wz = toWorldZ(y + 0.5);
                    var wall = new THREE.Mesh(new THREE.BoxGeometry(0.96, 0.48, 0.96), wallMat);
                    wall.position.set(wx, 0.24, wz);
                    wall.castShadow = true;
                    wall.receiveShadow = true;
                    levelGroup.add(wall);

                    var cap = new THREE.Mesh(new THREE.BoxGeometry(0.98, 0.05, 0.98), wallTrimMat);
                    cap.position.set(wx, 0.50, wz);
                    levelGroup.add(cap);
                }
            }
        }

        // Fiber launch post position
        postGroup.position.set(toWorldX(state.post.x), 0, toWorldZ(state.post.y));

        // Pressure plates
        lvl.plates.forEach(function (pl) {
            var pMat = new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffc300, emissiveIntensity: 0.7 });
            var pad = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.06, 0.66), pMat);
            pad.position.set(toWorldX(pl.x), 0.03, toWorldZ(pl.y));
            levelGroup.add(pad);
            plateMeshes[pl.targetGate] = { mesh: pad, mat: pMat };
        });

        // Photodetector domes
        lvl.detectors.forEach(function (det) {
            var ped = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.28, 0.28, 16), rimMat);
            ped.position.set(toWorldX(det.x), 0.14, toWorldZ(det.y));
            ped.castShadow = true;
            levelGroup.add(ped);
            var domeMat = new THREE.MeshStandardMaterial({ color: 0x475569, emissive: 0x0f172a, emissiveIntensity: 0.4 });
            var dome = new THREE.Mesh(new THREE.SphereGeometry(0.18, 16, 12), domeMat);
            dome.position.set(toWorldX(det.x), 0.3, toWorldZ(det.y));
            levelGroup.add(dome);
            detectorMeshes.push(domeMat);
        });

        // Laser turrets
        lvl.lasers.forEach(function (ls) {
            var turret = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 0.38, 12), rimMat);
            turret.position.set(toWorldX(ls.x), 0.19, toWorldZ(ls.y));
            turret.castShadow = true;
            levelGroup.add(turret);
        });

        // Green Exit Chamber (#10B981)
        var ex = toWorldX(state.exit.x);
        var ez = toWorldZ(state.exit.y);
        exitGlowMat = new THREE.MeshStandardMaterial({
            color: 0x10b981,
            emissive: 0x10b981,
            emissiveIntensity: 0.5,
            transparent: true,
            opacity: 0.38
        });
        var chamber = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.65, 24, 1, true), exitGlowMat);
        chamber.position.set(ex, 0.325, ez);
        levelGroup.add(chamber);

        var padExit = new THREE.Mesh(
            new THREE.CylinderGeometry(0.4, 0.4, 0.04, 24),
            new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x10b981, emissiveIntensity: 0.8 })
        );
        padExit.position.set(ex, 0.02, ez);
        levelGroup.add(padExit);

        exitRingMesh = new THREE.Mesh(
            new THREE.TorusGeometry(0.36, 0.03, 10, 28),
            new THREE.MeshStandardMaterial({ color: 0x34d399, emissive: 0x10b981, emissiveIntensity: 1.0 })
        );
        exitRingMesh.position.set(ex, 0.78, ez);
        levelGroup.add(exitRingMesh);
    }

    function rebuildPlaced3D() {
        while (placedGroup.children.length) placedGroup.remove(placedGroup.children[0]);
        state.placed.forEach(function (opt) {
            var grp = new THREE.Group();
            grp.position.set(toWorldX(opt.cx + 0.5), 0, toWorldZ(opt.cy + 0.5));
            var mount = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 0.1, 14), rimMat);
            mount.position.y = 0.05;
            grp.add(mount);

            if (opt.kind === "blocker") {
                var blk = new THREE.Mesh(
                    new THREE.BoxGeometry(0.56, 0.48, 0.26),
                    new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.7, roughness: 0.35 })
                );
                blk.position.y = 0.29;
                blk.castShadow = true;
                grp.add(blk);
                var blkCap = new THREE.Mesh(
                    new THREE.BoxGeometry(0.58, 0.07, 0.28),
                    new THREE.MeshStandardMaterial({ color: 0xef4444, emissive: 0xef4444, emissiveIntensity: 0.6 })
                );
                blkCap.position.y = 0.56;
                grp.add(blkCap);
            } else if (opt.kind === "attenuator") {
                var att = new THREE.Mesh(
                    new THREE.BoxGeometry(0.56, 0.48, 0.16),
                    new THREE.MeshStandardMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.72, emissive: 0x0284c7, emissiveIntensity: 0.65 })
                );
                att.position.y = 0.30;
                grp.add(att);
                var attRim = new THREE.Mesh(
                    new THREE.BoxGeometry(0.60, 0.06, 0.20),
                    new THREE.MeshStandardMaterial({ color: 0xffd60a, emissive: 0xffd60a, emissiveIntensity: 0.5 })
                );
                attRim.position.y = 0.56;
                grp.add(attRim);
            } else {
                // High-contrast Mirror (emerald-coated chrome) or Beam Splitter (cyan optical prism)
                grp.rotation.y = -opt.angle * Math.PI / 180;
                var glassMat = new THREE.MeshStandardMaterial({
                    color: opt.kind === "splitter" ? 0x38bdf8 : 0xecfdf5,
                    emissive: opt.kind === "splitter" ? 0x0284c7 : 0x10b981,
                    emissiveIntensity: opt.kind === "splitter" ? 0.55 : 0.42,
                    metalness: opt.kind === "splitter" ? 0.25 : 0.75,
                    roughness: 0.12,
                    transparent: opt.kind === "splitter",
                    opacity: opt.kind === "splitter" ? 0.78 : 1.0
                });
                var plate = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.50, 0.09), glassMat);
                plate.position.y = 0.30;
                plate.castShadow = true;
                grp.add(plate);
                var topTrim = new THREE.Mesh(
                    new THREE.BoxGeometry(0.74, 0.06, 0.11),
                    new THREE.MeshStandardMaterial({
                        color: opt.kind === "splitter" ? 0x0ea5e9 : 0x10b981,
                        emissive: opt.kind === "splitter" ? 0x0ea5e9 : 0x10b981,
                        emissiveIntensity: 0.7
                    })
                );
                topTrim.position.y = 0.57;
                grp.add(topTrim);
            }
            placedGroup.add(grp);
        });
    }

    // -----------------------------------------------------------------------
    // Game Logic, Ray-Tracing & Input
    // -----------------------------------------------------------------------
    function isWall(cx, cy) {
        if (cy < 0 || cy >= ROWS || cx < 0 || cx >= COLS) return true;
        return LEVELS[state.levelIdx].map[cy][cx] === "#";
    }

    function loadLevel(idx) {
        state.levelIdx = idx;
        var lvl = LEVELS[idx];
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
        state.deaths = 0;
        state.elapsedMs = 0;
        state.timeAcc = 0;
        state.running = true;
        state.paused = false;
        state.shockwave = 0;
        state.detectorsLit = {};
        state.detectorHold = {};
        state.warnCooldown = 0;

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
        hideOverlay();
        buildLevel3D();
        rebuildPlaced3D();
        updateGhostPreview();
        renderLevelButtons();
        renderToolbar();
        if (levelHintEl) {
            levelHintEl.textContent = "💡 " + lvl.name + " — " + lvl.hint;
        }
        updateHud();
        setMouseTelemetry("آماده به حرکت", false, null);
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
            btn.textContent = lvlScore > 0 ? ("مرحله " + lvl.id + " (" + lvlScore + ")") : ("مرحله " + lvl.id);
            btn.title = lvl.name + (lvlScore > 0 ? (" — بهترین امتیاز: " + lvlScore) : "");
            btn.addEventListener("click", function () { loadLevel(idx); });
            levelBarEl.appendChild(btn);
        });
    }

    function countPlaced(kind) {
        return state.placed.filter(function (p) { return p.kind === kind; }).length;
    }

    function rotateActiveOptic() {
        var target = null;
        if (state.hoverCell) {
            target = state.placed.find(function (p) {
                return p.cx === state.hoverCell.cx && p.cy === state.hoverCell.cy;
            }) || null;
        }
        if (!target && state.lastEditedOptic && state.placed.indexOf(state.lastEditedOptic) >= 0) {
            target = state.lastEditedOptic;
        }
        if (target && (target.kind === "mirror" || target.kind === "splitter")) {
            target.angle = (target.angle + 45) % 180;
            playTone(540, 0.06, "triangle", 0.05);
            rebuildPlaced3D();
            renderToolbar();
            return;
        }
        state.ghostAngle = (state.ghostAngle + 45) % 180;
        playTone(500, 0.05, "triangle", 0.04);
        updateGhostPreview();
        renderToolbar();
    }

    function renderToolbar() {
        var lvl = LEVELS[state.levelIdx];
        var keys = Object.keys(lvl.inventory || {});
        var invTotal = getInventoryTotal(lvl);
        var usedCount = state.placed.length;
        var unused = Math.max(0, invTotal - usedCount);

        if (economyBadgeEl) {
            if (usedCount === 0) {
                var zeroBonus = unused * 400 + 900;
                economyBadgeEl.textContent = "💎 بدون المان: +" + zeroBonus + " پاداش ویژه";
                economyBadgeEl.className = "opto-economy-badge";
            } else if (unused > 0) {
                economyBadgeEl.textContent = "⚡ صرفه‌جویی " + unused + " المان: +" + (unused * 400);
                economyBadgeEl.className = "opto-economy-badge is-partial";
            } else {
                economyBadgeEl.textContent = "همه المان‌ها استفاده شد (+۰ پاداش)";
                economyBadgeEl.className = "opto-economy-badge is-empty";
            }
        }

        if (toolsEl) {
            toolsEl.innerHTML = "";
            keys.forEach(function (kind) {
                var maxCount = lvl.inventory[kind] || 0;
                var left = maxCount - countPlaced(kind);
                var btn = document.createElement("button");
                btn.type = "button";
                btn.className = "opto-tool-btn"
                    + (!state.removeMode && state.selectedTool === kind ? " active" : "")
                    + (left <= 0 ? " is-used-up" : "");
                btn.innerHTML = '<span class="opto-tool-ico" aria-hidden="true">' + (TOOL_ICONS[kind] || "") + "</span>"
                    + '<span class="opto-tool-meta">'
                    + '<span class="opto-tool-name">' + TOOL_NAMES[kind] + "</span>"
                    + '<span class="opto-tool-count">باقی‌مانده: ' + left + " از " + maxCount + "</span>"
                    + "</span>";
                btn.addEventListener("click", function () {
                    state.removeMode = false;
                    state.selectedTool = kind;
                    updateGhostPreview();
                    renderToolbar();
                });
                toolsEl.appendChild(btn);
            });
        }

        if (toolActionsEl) {
            toolActionsEl.innerHTML = "";
            var rotBtn = document.createElement("button");
            rotBtn.type = "button";
            rotBtn.className = "opto-btn";
            rotBtn.title = "کلید میانبر R";
            rotBtn.innerHTML = (TOOL_ICONS.rotate || "") + "<span>چرخش المان (" + state.ghostAngle + "°)</span>";
            rotBtn.addEventListener("click", rotateActiveOptic);
            toolActionsEl.appendChild(rotBtn);

            var rmBtn = document.createElement("button");
            rmBtn.type = "button";
            rmBtn.className = "opto-btn danger" + (state.removeMode ? " active" : "");
            rmBtn.innerHTML = (TOOL_ICONS.remove || "") + "<span>" + (state.removeMode ? "حالت حذف: روشن" : "حذف المان") + "</span>";
            rmBtn.addEventListener("click", function () {
                state.removeMode = !state.removeMode;
                updateGhostPreview();
                renderToolbar();
            });
            toolActionsEl.appendChild(rmBtn);

            if (state.placed.length > 0) {
                var clearBtn = document.createElement("button");
                clearBtn.type = "button";
                clearBtn.className = "opto-btn";
                clearBtn.innerHTML = (TOOL_ICONS.clear || "") + "<span>جمع‌آوری همه</span>";
                clearBtn.addEventListener("click", function () {
                    state.placed = [];
                    state.lastEditedOptic = null;
                    state.removeMode = false;
                    var invKeys = Object.keys(lvl.inventory || {});
                    if (invKeys.length) state.selectedTool = invKeys[0];
                    playTone(320, 0.07, "triangle", 0.05);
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

    function updateHud() {
        var lvl = LEVELS[state.levelIdx];
        var maxTimeS = getMaxTimeS(lvl);
        var elapsedS = state.elapsedMs / 1000;
        var remainS = Math.max(0, maxTimeS - elapsedS);
        var invTotal = getInventoryTotal(lvl);

        if (hudLevel) hudLevel.textContent = (state.levelIdx + 1) + " / " + LEVELS.length;
        if (hudTime) hudTime.textContent = elapsedS.toFixed(1) + "s / " + maxTimeS + "s";
        if (hudTimePill) {
            hudTimePill.classList.toggle("is-warning", remainS <= 10 && remainS > 5);
            hudTimePill.classList.toggle("is-danger", remainS <= 5);
        }
        if (hudDetectors) {
            var litCount = Object.keys(state.detectorsLit || {}).filter(function (k) { return !!state.detectorsLit[k]; }).length;
            hudDetectors.textContent = litCount + " / " + (lvl.detectors ? lvl.detectors.length : 0);
        }
        if (hudPulses) hudPulses.textContent = String(state.pulses);
        if (hudDeaths) hudDeaths.textContent = state.deaths + " / " + MAX_DEATHS;
        if (hudDeathsPill) {
            hudDeathsPill.classList.toggle("is-warning", state.deaths === 1);
            hudDeathsPill.classList.toggle("is-danger", state.deaths >= 2);
        }
        if (hudElements) hudElements.textContent = state.placed.length + " / " + invTotal;
        if (hudScore) hudScore.textContent = String(state.totalScore);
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

    var opMotion = {
        time: 0,
        curX: 0,
        curY: 0,
        cursorX: 0,
        cursorY: 0,
        cursorActive: false,
        pulseKick: 0,
        alertKick: 0,
        winKick: 0,
        reactionTimer: null
    };

    function setMouseTelemetry(label, moving, reaction) {
        if (mouseStateEl) mouseStateEl.textContent = label;
        if (mouseCard) {
            mouseCard.classList.toggle("is-moving", !!moving);
            if (reaction === "pulse") {
                mouseCard.classList.remove("is-pulse", "is-alert");
                void mouseCard.offsetWidth;
                mouseCard.classList.add("is-pulse");
                setTimeout(function () { mouseCard.classList.remove("is-pulse"); }, 240);
            } else if (reaction === "alert") {
                mouseCard.classList.remove("is-pulse", "is-alert");
                void mouseCard.offsetWidth;
                mouseCard.classList.add("is-alert");
                setTimeout(function () { mouseCard.classList.remove("is-alert"); }, 480);
            }
        }
    }

    function triggerOperatorReaction(kind) {
        if (!liveCam) return;
        if (opMotion.reactionTimer) clearTimeout(opMotion.reactionTimer);
        liveCam.classList.remove("is-pulse", "is-alert", "is-win");
        void liveCam.offsetWidth;
        if (kind === "alert") {
            liveCam.classList.add("is-alert");
            opMotion.alertKick = 1.0;
            if (liveCaption) liveCaption.textContent = "هشدار برخورد لیزری!";
        } else if (kind === "win") {
            liveCam.classList.add("is-win");
            opMotion.winKick = 1.0;
            if (liveCaption) liveCaption.textContent = "آزمایش موفق ✓";
        } else {
            liveCam.classList.add("is-pulse");
            opMotion.pulseKick = 1.0;
            if (liveCaption) liveCaption.textContent = "ارسال پالس اپتوژنتیک...";
        }
        opMotion.reactionTimer = setTimeout(function () {
            liveCam.classList.remove("is-pulse", "is-alert", "is-win");
            if (liveCaption && !state.paused) {
                liveCaption.textContent = "اپراتور آزمایشگاه • در حال رصد";
            }
        }, kind === "alert" ? 600 : (kind === "win" ? 1400 : 280));
    }

    // Random natural blinking + double blink for LIVE operator portrait
    (function scheduleBlink() {
        var delay = 2200 + Math.random() * 2800;
        setTimeout(function () {
            if (liveCam) {
                liveCam.classList.add("is-blinking");
                setTimeout(function () {
                    liveCam.classList.remove("is-blinking");
                    if (Math.random() < 0.28) {
                        setTimeout(function () {
                            liveCam.classList.add("is-blinking");
                            setTimeout(function () { liveCam.classList.remove("is-blinking"); }, 115);
                        }, 130);
                    }
                }, 130);
            }
            scheduleBlink();
        }, delay);
    })();

    function firePulse() {
        state.pulses += 1;
        state.pulseAnims.push({ t: 0 });
        triggerOperatorReaction("pulse");
        setMouseTelemetry("دریافت پالس طلایی", true, "pulse");
        playTone(760, 0.08, "sine", 0.05);
    }

    // Camera-relative keyboard movement (supports Persian & English keyboards)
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
            var span = canvasFsBtn.querySelector("span");
            if (span) span.textContent = on ? "خروج از فول‌فریم" : "فول‌فریم";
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
            loadLevel(state.levelIdx);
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
        if (e.code === "Escape" && root.classList.contains("is-fullframe")) {
            setFullFrame(false);
            if (document.fullscreenElement && document.exitFullscreen) {
                try { Promise.resolve(document.exitFullscreen()).catch(function () {}); } catch (err) {}
            }
            return;
        }
        if (e.code === "KeyR" || e.key === "ر" || e.key === "r" || e.key === "R") {
            e.preventDefault();
            rotateActiveOptic();
            return;
        }
        var dir = KEY_MAP[e.code] || KEY_MAP[e.key];
        if (dir) {
            if (e.code.indexOf("Arrow") === 0) e.preventDefault();
            if (!state.keys[dir]) firePulse();
            state.keys[dir] = true;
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
        var down = function (ev) { ev.preventDefault(); if (!state.keys[dir]) firePulse(); state.keys[dir] = true; };
        var up = function () { state.keys[dir] = false; };
        btn.addEventListener("mousedown", down);
        btn.addEventListener("touchstart", down, { passive: false });
        btn.addEventListener("mouseup", up);
        btn.addEventListener("mouseleave", up);
        btn.addEventListener("touchend", up);
    });

    // Camera orbit + wheel zoom + 3D Raycaster on M6 breadboard holes
    var raycaster = new THREE.Raycaster();
    var ndc = new THREE.Vector2();
    var dragState = { active: false, moved: false, sx: 0, sy: 0, stheta: 0, sphi: 0 };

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
        state.cam.radius = Math.max(7.5, Math.min(26, nextRadius));
        updateCamera();
    }

    if (zoomInBtn) {
        zoomInBtn.addEventListener("click", function () {
            setZoom(state.cam.radius - 1.5);
        });
    }

    if (zoomOutBtn) {
        zoomOutBtn.addEventListener("click", function () {
            setZoom(state.cam.radius + 1.5);
        });
    }

    if (camResetBtn) {
        camResetBtn.addEventListener("click", function () {
            state.cam.theta = 0;
            state.cam.phi = 0.62;
            state.cam.manualZoom = false;
            state.cam.radius = getDefaultRadius(camera.aspect);
            updateCamera();
        });
    }

    function pickBoardCell(clientX, clientY) {
        var rect = canvas.getBoundingClientRect();
        ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
        ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(ndc, camera);
        var hits = raycaster.intersectObject(tableTop, false);
        if (!hits.length) return null;
        var pt = hits[0].point;
        var cx = Math.floor(pt.x + COLS / 2);
        var cy = Math.floor(pt.z + ROWS / 2);
        if (cx < 0 || cx >= COLS || cy < 0 || cy >= ROWS) return null;
        return { cx: cx, cy: cy };
    }

    canvas.addEventListener("mousedown", function (e) {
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
        if (Math.hypot(dx, dy) > 10) dragState.moved = true;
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
        if (dragState.active) {
            moveOrbit(e.clientX, e.clientY);
            return;
        }
        state.hoverCell = pickBoardCell(e.clientX, e.clientY);
        updateGhostPreview();
    });

    canvas.addEventListener("mouseleave", function () {
        state.hoverCell = null;
        updateGhostPreview();
    });

    canvas.addEventListener("touchmove", function (e) {
        if (!dragState.active || e.touches.length !== 1) return;
        moveOrbit(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });

    window.addEventListener("mouseup", function () { dragState.active = false; });
    window.addEventListener("touchend", function () { dragState.active = false; });

    canvas.addEventListener("wheel", function (e) {
        e.preventDefault();
        setZoom(state.cam.radius + e.deltaY * 0.008);
    }, { passive: false });

    canvas.addEventListener("contextmenu", function (e) {
        e.preventDefault();
        var cell = pickBoardCell(e.clientX, e.clientY);
        if (!cell) return;
        var idx = state.placed.findIndex(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (idx >= 0) {
            state.placed.splice(idx, 1);
            playTone(320, 0.06, "triangle", 0.05);
            rebuildPlaced3D();
            updateGhostPreview();
            renderToolbar();
        }
    });

    canvas.addEventListener("click", function (e) {
        if (dragState.moved || !state.running || state.paused) return;
        var cell = pickBoardCell(e.clientX, e.clientY);
        if (!cell || isWall(cell.cx, cell.cy)) return;
        var existing = state.placed.find(function (p) { return p.cx === cell.cx && p.cy === cell.cy; });
        if (existing) {
            if (!state.removeMode && (existing.kind === "mirror" || existing.kind === "splitter")) {
                existing.angle = (existing.angle + 45) % 180;
                state.lastEditedOptic = existing;
                playTone(540, 0.06, "triangle", 0.05);
                rebuildPlaced3D();
                updateGhostPreview();
            } else {
                if (state.lastEditedOptic === existing) state.lastEditedOptic = null;
                state.placed = state.placed.filter(function (p) { return p !== existing; });
                playTone(320, 0.06, "triangle", 0.05);
                rebuildPlaced3D();
                updateGhostPreview();
                renderToolbar();
            }
            return;
        }
        if (state.removeMode || !state.selectedTool || !canPlaceCell(cell.cx, cell.cy)) return;
        var lvl = LEVELS[state.levelIdx];
        var maxCount = (lvl.inventory && lvl.inventory[state.selectedTool]) || 0;
        if (countPlaced(state.selectedTool) >= maxCount) return;
        var placedOpt = { cx: cell.cx, cy: cell.cy, kind: state.selectedTool, angle: state.ghostAngle };
        state.placed.push(placedOpt);
        state.lastEditedOptic = placedOpt;
        if (countPlaced(state.selectedTool) >= maxCount) {
            var keys = Object.keys(lvl.inventory || {});
            var nextTool = keys.find(function (k) { return (lvl.inventory[k] || 0) - countPlaced(k) > 0; });
            if (nextTool) state.selectedTool = nextTool;
        }
        playTone(640, 0.07, "triangle", 0.06);
        rebuildPlaced3D();
        updateGhostPreview();
        renderToolbar();
    });

    // Ray-tracing with accurate rotated optical element hit detection & detector absorption
    function hitOptic(px, py, opt) {
        var ox = opt.cx + 0.5;
        var oy = opt.cy + 0.5;
        if (opt.kind === "mirror" || opt.kind === "splitter") {
            var rad = opt.angle * Math.PI / 180;
            var tx = Math.cos(rad), ty = Math.sin(rad);
            var dx = px - ox, dy = py - oy;
            var along = Math.abs(dx * tx + dy * ty);
            var perp = Math.abs(-dx * ty + dy * tx);
            return along <= 0.38 && perp <= 0.14;
        }
        return Math.hypot(px - ox, py - oy) <= 0.34;
    }

    function traceWarningRay(ox, oy, dx, dy, segments) {
        var step = 0.08;
        var x = ox, y = oy;
        for (var i = 1; i <= 140; i++) {
            x += dx * step;
            y += dy * step;
            var cx = Math.floor(x);
            var cy = Math.floor(y);
            if (isWall(cx, cy)) break;
            var opt = state.placed.find(function (p) { return p.cx === cx && p.cy === cy; });
            if (opt && hitOptic(x, y, opt) && opt.kind === "blocker") break;
        }
        segments.push({ x1: ox, y1: oy, x2: x, y2: y, warning: true });
    }

    function traceRay(ox, oy, dx, dy, safe, depth, segments, lit, ignoreCell) {
        if (depth > 10) return;
        var step = 0.06;
        var x = ox, y = oy;
        var startX = ox, startY = oy;
        var lvl = LEVELS[state.levelIdx];

        for (var i = 1; i <= 360; i++) {
            x += dx * step;
            y += dy * step;
            var cx = Math.floor(x);
            var cy = Math.floor(y);
            if (isWall(cx, cy)) {
                segments.push({ x1: startX, y1: startY, x2: x, y2: y, safe: safe });
                return;
            }
            for (var d = 0; d < lvl.detectors.length; d++) {
                var det = lvl.detectors[d];
                if (Math.hypot(x - det.x, y - det.y) < 0.28) {
                    lit[d] = true;
                    segments.push({ x1: startX, y1: startY, x2: det.x, y2: det.y, safe: safe });
                    return;
                }
            }
            var key = cx + "," + cy;
            if (key !== ignoreCell) {
                var opt = state.placed.find(function (p) { return p.cx === cx && p.cy === cy; });
                if (opt && hitOptic(x, y, opt)) {
                    segments.push({ x1: startX, y1: startY, x2: cx + 0.5, y2: cy + 0.5, safe: safe });
                    if (opt.kind === "blocker") return;
                    if (opt.kind === "attenuator") {
                        traceRay(cx + 0.5, cy + 0.5, dx, dy, true, depth + 1, segments, lit, key);
                        return;
                    }
                    if (opt.kind === "mirror" || opt.kind === "splitter") {
                        var rad = opt.angle * Math.PI / 180;
                        var nx = -Math.sin(rad), ny = Math.cos(rad);
                        var dot = dx * nx + dy * ny;
                        var rdx = dx - 2 * dot * nx, rdy = dy - 2 * dot * ny;
                        var norm = Math.hypot(rdx, rdy) || 1;
                        traceRay(cx + 0.5, cy + 0.5, rdx / norm, rdy / norm, safe, depth + 1, segments, lit, key);
                        if (opt.kind === "splitter") traceRay(cx + 0.5, cy + 0.5, dx, dy, safe, depth + 1, segments, lit, key);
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

    function collidesWall(x, y, r) {
        var checks = [[x - r, y - r], [x + r, y - r], [x - r, y + r], [x + r, y + r]];
        for (var i = 0; i < checks.length; i++) {
            if (isWall(Math.floor(checks[i][0]), Math.floor(checks[i][1]))) return true;
        }
        return false;
    }

    function moveMouse(dt) {
        var rawX = (state.keys.right ? 1 : 0) - (state.keys.left ? 1 : 0);
        var rawZ = (state.keys.down ? 1 : 0) - (state.keys.up ? 1 : 0);
        var len = Math.hypot(rawX, rawZ);
        var speed = 4.1;

        // Camera-relative movement direction
        var cosT = Math.cos(state.cam.theta);
        var sinT = Math.sin(state.cam.theta);
        var ix = rawX * cosT + rawZ * sinT;
        var iy = -rawX * sinT + rawZ * cosT;

        if (len > 0) {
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
            if (mouseCard && !mouseCard.classList.contains("is-moving")) {
                setMouseTelemetry("در حال حرکت", true, null);
            }
        } else {
            state.mouse.vx *= Math.max(0, 1 - dt * 14);
            state.mouse.vy *= Math.max(0, 1 - dt * 14);
            state.mouse.bank *= Math.max(0, 1 - dt * 10);
            if (mouseCard && mouseCard.classList.contains("is-moving")) {
                setMouseTelemetry("آماده به حرکت", false, null);
            }
        }

        // Independent X/Z sliding collision (mouse radius = 0.20, corridor = 1.0 -> 2.5x diameter!)
        var r = 0.20;
        var nx = state.mouse.x + state.mouse.vx * dt;
        if (!collidesWall(nx, state.mouse.y, r)) state.mouse.x = nx;
        var ny = state.mouse.y + state.mouse.vy * dt;
        if (!collidesWall(state.mouse.x, ny, r)) state.mouse.y = ny;

        // Animate 3D mouse model
        mouseGroup.position.set(toWorldX(state.mouse.x), 0, toWorldZ(state.mouse.y));
        mouseGroup.rotation.y = -state.mouse.angle;
        mouseGroup.rotation.x = state.mouse.bank;
        // Idle breathing & stride bob
        var breath = 1 + Math.sin(state.timeAcc * 3.5) * 0.035;
        mouseBodyMesh.scale.set(1.35, 0.88 * breath, 0.92 * breath);
        var moveMag = Math.min(1, Math.hypot(state.mouse.vx, state.mouse.vy) / 2);
        legs.forEach(function (leg, idx) {
            var phase = (idx === 0 || idx === 3) ? 0 : Math.PI;
            leg.rotation.z = Math.sin(state.mouse.stride + phase) * 0.55 * moveMag;
        });
        tailSegments.forEach(function (seg, idx) {
            var wave = Math.sin(state.timeAcc * 6 - idx * 0.7) * (0.02 + idx * 0.008);
            seg.position.set(-0.22 - idx * 0.055, 0.12 - idx * 0.008, wave);
        });

        // Update 3D flexible cyan optical fiber from launch post to mouse head implant
        var p0 = new THREE.Vector3(toWorldX(state.post.x), 0.48, toWorldZ(state.post.y));
        var p3 = new THREE.Vector3(
            toWorldX(state.mouse.x) + Math.cos(state.mouse.angle) * 0.18,
            0.34,
            toWorldZ(state.mouse.y) + Math.sin(state.mouse.angle) * 0.18
        );
        var p1 = new THREE.Vector3(p0.x * 0.65 + p3.x * 0.35, 1.55, p0.z * 0.65 + p3.z * 0.35);
        var p2 = new THREE.Vector3(p0.x * 0.3 + p3.x * 0.7, 1.35, p0.z * 0.3 + p3.z * 0.7);
        currentFiberCurve = new THREE.CatmullRomCurve3([p0, p1, p2, p3]);

        if (fiberMesh) {
            scene.remove(fiberMesh);
            fiberMesh.geometry.dispose();
        }
        fiberMesh = new THREE.Mesh(new THREE.TubeGeometry(currentFiberCurve, 22, 0.022, 6, false), fiberMat);
        scene.add(fiberMesh);
    }

    function updateOperatorMotion(dt) {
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

        var tx = opMotion.curX * 4.6 + shakeX;
        var ty = opMotion.curY * 2.4 + breatheY + nodY;
        var rot = opMotion.curX * 1.7 + (shakeX * 0.35);

        if (liveImgWrap) {
            liveImgWrap.style.transform =
                "translate3d(" + tx.toFixed(2) + "px, " + ty.toFixed(2) + "px, 0) "
                + "rotate(" + rot.toFixed(2) + "deg) "
                + "scale(" + breatheScale.toFixed(4) + ")";
        }
        pupilEls.forEach(function (el) {
            var px = -50 + opMotion.curX * 26;
            var py = -50 + opMotion.curY * 22;
            el.style.transform = "translate(" + px.toFixed(1) + "%, " + py.toFixed(1) + "%)";
        });
    }

    function computeLevelScore(lvl, payload) {
        var difficulty = 1.0 + (lvl.id - 1) * (2.0 / 9.0);
        var base = Math.round(1000 * difficulty);
        var maxTimeS = getMaxTimeS(lvl);
        var elapsedS = payload.time_ms / 1000.0;
        var speedRatio = Math.max(0, (maxTimeS - elapsedS) / maxTimeS);
        var timeBonus = Math.round(Math.pow(speedRatio, 1.35) * (1500 + lvl.id * 200));
        var parPulses = 10 + lvl.id * 4;
        var pulseBonus = Math.max(0, (parPulses - payload.pulses) * 14);
        var invTotal = getInventoryTotal(lvl);
        var unused = Math.max(0, invTotal - payload.elements_used);
        var opticalBonus = (unused * 400) + (payload.elements_used === 0 ? 900 : 0);
        var noDeathBonus = payload.deaths === 0 ? 350 : 0;
        var deathPenalty = payload.deaths * 220;
        return Math.max(100, base + timeBonus + pulseBonus + opticalBonus + noDeathBonus - deathPenalty);
    }

    function submitScore(lvl, onResult) {
        var invTotal = getInventoryTotal(lvl);
        var elementsUsed = state.placed.length;
        var payload = {
            level: lvl.id,
            time_ms: Math.max(800, Math.round(state.elapsedMs)),
            pulses: Math.max(1, state.pulses),
            deaths: state.deaths,
            elements_used: elementsUsed,
            optical_saved: elementsUsed < invTotal
        };
        var estScore = computeLevelScore(lvl, payload);
        var prevScore = Number(state.cleared[String(lvl.id)] || 0);
        state.cleared[String(lvl.id)] = Math.max(prevScore, estScore);
        state.totalScore = Object.keys(state.cleared).reduce(function (sum, k) {
            return sum + Number(state.cleared[k] || 0);
        }, 0);
        state.maxUnlocked = Math.min(LEVELS.length, Math.max(state.maxUnlocked, lvl.id + 1));
        renderLevelButtons();
        updateHud();

        if (!canSave || !scoreUrl) {
            try {
                sessionStorage.setItem(GUEST_STORE_KEY, JSON.stringify({
                    total_score: state.totalScore,
                    max_level: Object.keys(state.cleared).reduce(function (m, k) { return Math.max(m, Number(k) || 0); }, 0),
                    level_scores: state.cleared
                }));
            } catch (e) {}
            if (typeof onResult === "function") onResult({ ok: false, level_score: estScore, total_score: state.totalScore });
            return;
        }
        var csrf = (root.dataset.csrf && root.dataset.csrf !== "NOTPROVIDED" ? root.dataset.csrf : "")
            || (document.cookie.match(/csrftoken=([^;]+)/) || [])[1]
            || "";
        fetch(scoreUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
            body: JSON.stringify(payload)
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data || !data.ok) {
                    if (typeof onResult === "function") onResult({ ok: false, level_score: estScore, total_score: state.totalScore });
                    return;
                }
                if (data.level_scores) state.cleared = data.level_scores;
                else state.cleared[String(lvl.id)] = Math.max(Number(state.cleared[String(lvl.id)] || 0), data.level_score);
                state.totalScore = data.total_score;
                state.maxUnlocked = Math.min(LEVELS.length, Math.max(state.maxUnlocked, lvl.id + 1));
                renderLevelButtons();
                updateHud();
                renderLeaderboard(data);
                if (typeof onResult === "function") onResult(data);
            })
            .catch(function () {
                if (typeof onResult === "function") onResult({ ok: false, level_score: estScore, total_score: state.totalScore });
            });
    }

    function renderLeaderboard(data) {
        var top3El = document.getElementById("opto-top3-grid");
        var boardBody = document.getElementById("opto-board-body");
        var rankBadge = document.getElementById("opto-my-rank-badge");
        var pageTop3 = document.getElementById("chess-page-top3-grid");
        if (rankBadge && data.my_rank) {
            rankBadge.textContent = "رتبه شما: #" + data.my_rank + " · " + data.my_score + " امتیاز";
        }
        if (top3El && data.top3) {
            var medals = ["🥇", "🥈", "🥉"];
            top3El.innerHTML = [0, 1, 2].map(function (i) {
                var row = data.top3[i];
                var avHtml = row && row.avatar_url
                    ? '<img src="' + escapeHtml(row.avatar_url) + '" alt="' + escapeHtml(row.name) + '">'
                    : '<span>' + (row && row.name ? escapeHtml(row.name.charAt(0)) : "—") + '</span>';
                return '<div class="opto-podium-item">' +
                    '<div class="opto-podium-top">' +
                    '<div class="opto-podium-avatar">' + avHtml + '</div>' +
                    '<span class="opto-podium-medal rank-' + (i + 1) + '">' + (i + 1) + '</span>' +
                    '</div>' +
                    '<div class="opto-podium-name">' + (row ? escapeHtml(row.name) : "—") + '</div>' +
                    '<div class="opto-podium-score">' + (row ? (row.total_score + " امتیاز · مرحله " + row.max_level) : "در انتظار رکورد") + '</div>' +
                    '</div>';
            }).join("");
        }
        if (boardBody && data.leaderboard) {
            boardBody.innerHTML = data.leaderboard.slice(0, 20).map(function (row) {
                return '<tr>' +
                    '<td style="color:#FFD60A;font-weight:800;">' + row.rank + '</td>' +
                    '<td style="color:#fff;font-weight:700;">' + escapeHtml(row.name) + '</td>' +
                    '<td style="color:#38BDF8;font-weight:700;">' + row.max_level + '</td>' +
                    '<td style="color:#10B981;font-weight:800;">' + row.total_score + '</td>' +
                    '</tr>';
            }).join("");
        }
        if (pageTop3 && data.top3 && data.top3.length) {
            var rankWords = ["نفر اول", "نفر دوم", "نفر سوم"];
            pageTop3.innerHTML = [1, 2, 3].map(function (rankNum, idx) {
                var row = data.top3[idx];
                var firstChar = row && row.name ? escapeHtml(row.name.charAt(0)) : "—";
                var circleInner = row && row.avatar_url
                    ? '<img class="w-full h-full rounded-full object-cover" src="' + escapeHtml(row.avatar_url) + '" alt="' + escapeHtml(row.name) + '">'
                    : firstChar;
                return '<div data-rank="' + rankNum + '" class="p-4 rounded-2xl bg-[#000814] border-2 rank-border flex items-center gap-3.5 shadow-lg">' +
                    '<div class="relative shrink-0">' +
                    '<div class="w-14 h-14 rounded-full bg-[#003566] border-2 rank-border flex items-center justify-center text-white font-extrabold text-sm overflow-hidden">' + circleInner + '</div>' +
                    '<span class="absolute -bottom-1 -right-1 w-6 h-6 rounded-full rank-ring text-[11px] font-extrabold flex items-center justify-center shadow">' + rankNum + '</span>' +
                    '</div>' +
                    '<div class="min-w-0 flex-1">' +
                    '<div class="flex items-center justify-between gap-1 mb-0.5"><span class="text-[10px] font-extrabold rank-text">' + rankWords[idx] + '</span></div>' +
                    '<h4 class="text-xs sm:text-sm font-extrabold text-white truncate">' + (row ? escapeHtml(row.name) : "هنوز اعلام نشده") + '</h4>' +
                    (row ? '<div class="text-[10px] text-slate-300 truncate mt-0.5">' + row.total_score + ' امتیاز · مرحله ' + row.max_level + '</div>' : '') +
                    '</div></div>';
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

    var laserRedMat = new THREE.MeshBasicMaterial({ color: 0xff4d6d });
    var laserWarnMat = new THREE.MeshBasicMaterial({ color: 0xffd60a, transparent: true, opacity: 0.45 });
    var laserSafeMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 });

    function updateBeams3D(segments) {
        while (beamGroup.children.length) {
            var ch = beamGroup.children[0];
            beamGroup.remove(ch);
            ch.geometry.dispose();
        }
        segments.forEach(function (seg) {
            var a = new THREE.Vector3(toWorldX(seg.x1), 0.25, toWorldZ(seg.y1));
            var b = new THREE.Vector3(toWorldX(seg.x2), 0.25, toWorldZ(seg.y2));
            var dist = a.distanceTo(b);
            if (dist < 0.02) return;
            var mat = seg.warning ? laserWarnMat : (seg.safe ? laserSafeMat : laserRedMat);
            var radius = seg.warning ? 0.015 : 0.032;
            var cyl = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, dist, 8), mat);
            cyl.position.copy(a).add(b).multiplyScalar(0.5);
            cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
            beamGroup.add(cyl);
        });
    }

    function update(dt) {
        if (!state.running || state.paused) return;
        state.elapsedMs += dt * 1000;
        state.timeAcc += dt;
        if (state.warnCooldown > 0) state.warnCooldown = Math.max(0, state.warnCooldown - dt);

        var lvl = LEVELS[state.levelIdx];
        var maxTimeS = getMaxTimeS(lvl);
        if (state.elapsedMs / 1000 > maxTimeS) {
            state.paused = true;
            triggerOperatorReaction("alert");
            setMouseTelemetry("پایان مهلت مجاز!", false, "alert");
            playTone(150, 0.28, "sawtooth", 0.08);
            showOverlay(
                "⏰ زمان مجاز مرحله تمام شد!",
                "سقف زمان این مرحله (" + maxTimeS + " ثانیه) به پایان رسید. هرچه سریع‌تر مرحله را تمام کنید امتیاز بیشتری می‌گیرید!",
                "شروع مجدد مرحله ↺",
                function () { loadLevel(state.levelIdx); }
            );
            updateHud();
            return;
        }
        lvl.plates.forEach(function (pl) {
            if (Math.hypot(state.mouse.x - pl.x, state.mouse.y - pl.y) < 0.45) {
                if (!state.platesState[pl.targetGate]) playTone(880, 0.1, "sine", 0.06);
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

        // Golden pulse spheres along 3D optical fiber
        while (pulseSpheres.length < state.pulseAnims.length) {
            var sp = new THREE.Mesh(pulseGeo, pulseMat);
            scene.add(sp);
            pulseSpheres.push(sp);
        }
        while (pulseSpheres.length > state.pulseAnims.length) {
            var remSp = pulseSpheres.pop();
            scene.remove(remSp);
        }
        for (var p = state.pulseAnims.length - 1; p >= 0; p--) {
            state.pulseAnims[p].t += dt * 3.4;
            if (state.pulseAnims[p].t > 1) {
                state.pulseAnims.splice(p, 1);
                state.shockwave = 1.0;
            } else if (currentFiberCurve && pulseSpheres[p]) {
                pulseSpheres[p].position.copy(currentFiberCurve.getPointAt(state.pulseAnims[p].t));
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

        // Lasers & Ray-tracing (with strict photodiode capacitor on sweeping beams)
        var segments = [];
        var lit = {};
        lvl.lasers.forEach(function (ls) {
            if (ls.gateId && state.platesState[ls.gateId] > 0) return;
            var active = true, warning = false;
            var dx = ls.dx || 0, dy = ls.dy || 1;
            var hitMap = {};
            if (ls.type === "pulsing") {
                var cyc = (state.timeAcc + (ls.phase || 0)) % ls.period;
                var onEnd = ls.period * ls.duty;
                active = cyc < onEnd;
                warning = !active && cyc > ls.period - 0.38;
            } else if (ls.type === "sweeping") {
                var ang = (ls.angle || 0) + state.timeAcc * (ls.speed || 1);
                dx = Math.cos(ang); dy = Math.sin(ang);
            }
            if (active) {
                traceRay(ls.x, ls.y, dx, dy, false, 0, segments, hitMap, null);
                Object.keys(hitMap).forEach(function (dIdx) {
                    if (hitMap[dIdx]) {
                        lit[dIdx] = true;
                        if (ls.type === "sweeping") state.detectorHold[dIdx] = 0.9;
                    }
                });
            } else if (warning) {
                traceWarningRay(ls.x, ls.y, dx, dy, segments);
            }
        });
        Object.keys(state.detectorHold || {}).forEach(function (dIdx) {
            if (state.detectorHold[dIdx] > 0) {
                if (!lit[dIdx]) lit[dIdx] = true;
                state.detectorHold[dIdx] = Math.max(0, state.detectorHold[dIdx] - dt);
            }
        });
        state.detectorsLit = lit;
        detectorMeshes.forEach(function (mat, idx) {
            var on = !!lit[idx];
            mat.color.setHex(on ? 0x10b981 : 0x475569);
            mat.emissive.setHex(on ? 0x10b981 : 0x0f172a);
        });
        updateBeams3D(segments);

        // Exit ring glow & rotation
        var allDetectorsLit = lvl.detectors.every(function (_, idx) { return !!lit[idx]; });
        if (exitRingMesh && exitGlowMat) {
            exitRingMesh.rotation.y += dt * 1.6;
            exitRingMesh.rotation.x = Math.sin(state.timeAcc * 2) * 0.2;
            exitGlowMat.color.setHex(allDetectorsLit ? 0x10b981 : 0xef4444);
            exitGlowMat.emissive.setHex(allDetectorsLit ? 0x10b981 : 0xef4444);
        }

        // Strict laser collision check (max 3 hits)
        for (var s = 0; s < segments.length; s++) {
            var seg = segments[s];
            if (seg.warning || seg.safe) continue;
            if (distPointToSeg(state.mouse.x, state.mouse.y, seg.x1, seg.y1, seg.x2, seg.y2) < 0.23) {
                state.deaths += 1;
                triggerOperatorReaction("alert");
                if (canvas.parentElement) {
                    canvas.parentElement.classList.remove("is-hit");
                    void canvas.parentElement.offsetWidth;
                    canvas.parentElement.classList.add("is-hit");
                    setTimeout(function () { canvas.parentElement && canvas.parentElement.classList.remove("is-hit"); }, 280);
                }
                playTone(170, 0.22, "sawtooth", 0.08);
                if (state.deaths >= MAX_DEATHS) {
                    state.paused = true;
                    setMouseTelemetry("توقف آزمایش (۳ برخورد)", false, "alert");
                    showOverlay(
                        "⚠ نقض پروتکل ایمنی لیزر!",
                        "حداکثر تعداد برخورد مجاز (" + MAX_DEATHS + " بار) پر شد. مرحله باید با رعایت قوانین از نو آغاز شود.",
                        "شروع مجدد مرحله ↺",
                        function () { loadLevel(state.levelIdx); }
                    );
                    updateHud();
                    return;
                }
                setMouseTelemetry("برخورد " + state.deaths + " از " + MAX_DEATHS + " (-۲۲۰ امتیاز)", false, "alert");
                state.mouse.x = state.start.x;
                state.mouse.y = state.start.y;
                state.mouse.vx = 0;
                state.mouse.vy = 0;
                break;
            }
        }

        // Exit check (warns if detectors not lit yet)
        var exitDist = Math.hypot(state.mouse.x - state.exit.x, state.mouse.y - state.exit.y);
        if (!allDetectorsLit && exitDist < 0.52 && state.warnCooldown <= 0) {
            state.warnCooldown = 1.6;
            setMouseTelemetry("ابتدا سنسورها را روشن کنید!", true, "alert");
            playTone(260, 0.14, "square", 0.04);
        }
        if (allDetectorsLit && exitDist < 0.48) {
            state.paused = true;
            triggerOperatorReaction("win");
            setMouseTelemetry("رسیدن به اتاقک سبز!", false, "pulse");
            playTone(523, 0.12, "sine", 0.07);
            setTimeout(function () { playTone(659, 0.12, "sine", 0.07); }, 100);
            setTimeout(function () { playTone(784, 0.22, "sine", 0.08); }, 200);
            var elapsedSec = (state.elapsedMs / 1000).toFixed(1);
            var hasNext = state.levelIdx + 1 < LEVELS.length;
            showOverlay(
                "مرحله " + lvl.id + " با موفقیت تکمیل شد!",
                "زمان: " + elapsedSec + " ثانیه · پالس‌ها: " + state.pulses + " · در حال ثبت امتیاز...",
                hasNext ? "مرحله بعدی ←" : "شروع مجدد از مرحله ۱",
                function () { loadLevel(hasNext ? state.levelIdx + 1 : 0); }
            );
            submitScore(lvl, function (res) {
                if (!overlayDesc) return;
                if (res && res.ok) {
                    var rankPart = res.my_rank ? (" · رتبه: #" + res.my_rank) : "";
                    var b = res.breakdown || {};
                    var detailParts = ["زمان: " + elapsedSec + "s"];
                    if (b.time_bonus) detailParts.push("سرعت: +" + b.time_bonus);
                    if (b.optical_bonus) detailParts.push("صرفه‌جویی المان: +" + b.optical_bonus);
                    if (b.death_penalty) detailParts.push("جریمه برخورد: -" + b.death_penalty);
                    else if (b.no_death_bonus) detailParts.push("بدون برخورد: +" + b.no_death_bonus);
                    overlayDesc.textContent = "امتیاز مرحله: +" + res.level_score + " (" + detailParts.join(" · ") + ") | مجموع: " + res.total_score + rankPart;
                } else {
                    overlayDesc.textContent = "امتیاز تمرینی: +" + (res ? res.level_score : 0) + " | مجموع: " + state.totalScore + " (برای ثبت رسمی در جدول برترین‌ها وارد شوید)";
                }
            });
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
            lastW = w;
            lastH = h;
            lastDpr = dpr;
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

    function loop(ts) {
        if (!state.lastTs) state.lastTs = ts;
        var dt = Math.min(0.05, (ts - state.lastTs) / 1000);
        state.lastTs = ts;
        resizeRenderer();
        update(dt);
        updateOperatorMotion(dt);
        renderer.render(scene, camera);
        requestAnimationFrame(loop);
    }

    window.addEventListener("resize", resizeRenderer);
    resizeRenderer();
    updateCamera();
    loadLevel(0);
    refreshLeaderboard();
    setInterval(refreshLeaderboard, 12000);
    requestAnimationFrame(loop);
})();
