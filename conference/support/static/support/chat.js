/* Floating live-chat widget with 3D robot avatar tracking & WebSocket client. */
(function () {
    "use strict";
    var root = document.getElementById("support-chat-root");
    if (!root) return;

    var launcher = document.getElementById("support-chat-launcher");
    var panel = document.getElementById("support-chat-panel");
    var closeBtn = document.getElementById("support-chat-close");
    var themeToggleBtn = document.getElementById("support-chat-theme-toggle");
    var authenticated = root.dataset.authenticated === "1";
    var agentEl = document.getElementById("support-chat-agent");
    var waitingText = root.dataset.waitingText || "در انتظار اتصال به اپراتور…";
    var agentPrefix = root.dataset.agentPrefix || "پاسخگوی شما:";
    var welcomeText = root.dataset.welcomeText || "سلام! چطور می‌توانیم کمکتان کنیم؟ پیام‌تان را بنویسید.";

    // Restore user's chosen theme if they toggled it in this session.
    var THEME_KEY = "support_chat_theme_override";
    try {
        var savedTheme = sessionStorage.getItem(THEME_KEY);
        if (savedTheme === "teal") root.classList.add("chat-theme-teal");
        else if (savedTheme === "icy") root.classList.remove("chat-theme-teal");
    } catch (e) {}

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener("click", function () {
            var isTeal = root.classList.toggle("chat-theme-teal");
            try { sessionStorage.setItem(THEME_KEY, isTeal ? "teal" : "icy"); } catch (e) {}
        });
    }

    // Touch wave feedback on the robot avatar.
    launcher.addEventListener("touchstart", function () {
        launcher.classList.add("is-waving");
    }, { passive: true });
    launcher.addEventListener("touchend", function () {
        setTimeout(function () { launcher.classList.remove("is-waving"); }, 1200);
    }, { passive: true });

    // Robot head & eye mouse/touch tracking.
    if (root.dataset.animations !== "0") {
        (function initRobotTracker() {
            var targetX = 0, targetY = 0, currX = 0, currY = 0;
            function onMove(x, y) {
                var svg = document.getElementById("bot-svg-element");
                if (!svg) return;
                var rect = svg.getBoundingClientRect();
                if (!rect.width || !rect.height) return;
                var cx = rect.left + rect.width / 2;
                var cy = rect.top + rect.height / 2;
                targetX = Math.tanh((x - cx) / 210);
                targetY = Math.tanh((y - cy) / 210);
            }
            function tick() {
                currX += (targetX - currX) * 0.18;
                currY += (targetY - currY) * 0.18;
                var head = document.getElementById("bot-head-tracker");
                var eyes = document.getElementById("bot-eyes-tracker");
                var pupils = document.getElementById("bot-pupils-tracker");
                if (head) {
                    head.setAttribute(
                        "transform",
                        "translate(" + (currX * 6).toFixed(2) + ", " + (currY * 5).toFixed(2) + ") rotate(" + (currX * 8).toFixed(2) + ", 100, 76)"
                    );
                }
                if (eyes) {
                    eyes.setAttribute(
                        "transform",
                        "translate(" + (currX * 8.5).toFixed(2) + ", " + (currY * 6.5).toFixed(2) + ")"
                    );
                }
                if (pupils) {
                    pupils.setAttribute(
                        "transform",
                        "translate(" + (currX * 2.8).toFixed(2) + ", " + (currY * 2.8).toFixed(2) + ")"
                    );
                }
                requestAnimationFrame(tick);
            }
            window.addEventListener("mousemove", function (e) { onMove(e.clientX, e.clientY); }, { passive: true });
            window.addEventListener("touchmove", function (e) {
                if (e.touches && e.touches[0]) onMove(e.touches[0].clientX, e.touches[0].clientY);
            }, { passive: true });
            document.addEventListener("mouseleave", function () { targetX = 0; targetY = 0; });
            requestAnimationFrame(tick);
        })();
    }

    function setAgent(agent) {
        if (!agentEl) return;
        if (agent && agent.name) {
            agentEl.textContent = agentPrefix + " " + agent.name;
        } else {
            agentEl.textContent = waitingText;
        }
    }

    var PANEL_OPEN_KEY = "support_chat_panel_open";

    function togglePanel(open) {
        var expanded = typeof open === "boolean" ? open : panel.hasAttribute("hidden");
        if (expanded) {
            panel.removeAttribute("hidden");
            root.classList.add("is-open");
            launcher.setAttribute("aria-expanded", "true");
        } else {
            panel.setAttribute("hidden", "");
            root.classList.remove("is-open");
            launcher.setAttribute("aria-expanded", "false");
        }
        try { sessionStorage.setItem(PANEL_OPEN_KEY, expanded ? "1" : "0"); } catch (e) {}
    }
    launcher.addEventListener("click", function () { togglePanel(); });
    closeBtn.addEventListener("click", function () { togglePanel(false); });

    if (!authenticated) {
        try {
            if (sessionStorage.getItem(PANEL_OPEN_KEY) === "1") togglePanel(true);
        } catch (e) {}
        return; // Guest view is static links rendered server-side.
    }

    var messagesEl = document.getElementById("support-chat-messages");
    var form = document.getElementById("support-chat-form");
    var input = document.getElementById("support-chat-input");
    var notice = document.getElementById("support-chat-notice");
    var submitBtn = form.querySelector("button[type=submit]");

    var ws = null;
    var started = false;
    var closedByServer = false;
    var pingTimer = null;
    var seenMessages = Object.create(null);

    function showNotice(text) {
        if (!text) { notice.setAttribute("hidden", ""); notice.textContent = ""; return; }
        notice.textContent = text;
        notice.removeAttribute("hidden");
    }

    function scrollToEnd() {
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function appendSystem(text) {
        var el = document.createElement("div");
        el.className = "support-chat-system";
        el.textContent = text;
        messagesEl.appendChild(el);
        scrollToEnd();
    }

    function appendBubble(message) {
        if (message.id && seenMessages[message.id]) return;
        if (message.id) seenMessages[message.id] = true;
        var el = document.createElement("div");
        el.className = "support-chat-bubble " + (message.is_agent ? "in" : "out");
        var body = document.createElement("span");
        body.textContent = message.body; // textContent only: no HTML injection
        el.appendChild(body);
        var meta = document.createElement("span");
        meta.className = "meta";
        var who = message.is_agent ? (message.sender_name || "پشتیبانی") : "شما";
        var date = new Date(message.created_at);
        var time = isNaN(date.getTime()) ? "" : date.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" });
        meta.textContent = who + (time ? " · " + time : "");
        el.appendChild(meta);
        messagesEl.appendChild(el);
        scrollToEnd();
    }

    function setClosedState() {
        closedByServer = true;
        submitBtn.disabled = true;
        input.disabled = true;
    }

    function connect() {
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
        var scheme = window.location.protocol === "https:" ? "wss" : "ws";
        ws = new WebSocket(scheme + "://" + window.location.host + "/ws/support/chat/");
        ws.onopen = function () {
            showNotice("");
            clearInterval(pingTimer);
            pingTimer = setInterval(function () {
                if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
            }, 25000);
        };
        ws.onmessage = function (evt) {
            var data;
            try { data = JSON.parse(evt.data); } catch (e) { return; }
            if (data.type === "chat.ready") {
                setAgent(data.agent);
            } else if (data.type === "chat.agent") {
                setAgent(data.agent);
                if (data.agent && data.agent.name) appendSystem("اپراتور " + data.agent.name + " به گفت‌وگو متصل شد.");
            } else if (data.type === "chat.message") {
                appendBubble(data.message);
            } else if (data.type === "chat.error") {
                showNotice(data.text || "ارسال پیام ناموفق بود.");
            } else if (data.type === "chat.closed") {
                appendSystem("این گفت‌وگو بسته شد. برای شروع دوباره صفحه را تازه کنید.");
                setClosedState();
            }
        };
        ws.onclose = function (evt) {
            clearInterval(pingTimer);
            ws = null;
            if (evt.code === 4401 || evt.code === 4403) {
                if (evt.code === 4403) showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                setClosedState();
                return;
            }
            if (!closedByServer && panel && !panel.hasAttribute("hidden")) {
                setTimeout(connect, 3000);
            }
        };
    }

    function loadHistory() {
        fetch(root.dataset.historyUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data) return;
                if (data.banned) {
                    showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                    setClosedState();
                    return;
                }
                setAgent(data.agent);
                (data.messages || []).forEach(appendBubble);
                if (!data.messages || data.messages.length === 0) {
                    appendSystem(welcomeText);
                }
            })
            .catch(function () {});
    }

    function start() {
        if (started) {
            if (!closedByServer) connect();
            return;
        }
        started = true;
        loadHistory();
        connect();
    }

    function sendText(text) {
        var cleaned = (text || "").trim();
        if (!cleaned || closedByServer) return false;
        if (!ws || ws.readyState !== WebSocket.OPEN) {
            showNotice("اتصال برقرار نیست؛ کمی بعد دوباره تلاش کنید.");
            connect();
            return false;
        }
        showNotice("");
        ws.send(JSON.stringify({ type: "message", body: cleaned }));
        return true;
    }

    launcher.addEventListener("click", function () {
        if (!panel.hasAttribute("hidden")) start();
    });

    try {
        if (sessionStorage.getItem(PANEL_OPEN_KEY) === "1") {
            togglePanel(true);
            start();
        }
    } catch (e) {}

    root.querySelectorAll(".support-chat-chip").forEach(function (chip) {
        chip.addEventListener("click", function () {
            var q = chip.dataset.question || chip.textContent;
            if (sendText(q)) input.focus();
        });
    });

    form.addEventListener("submit", function (evt) {
        evt.preventDefault();
        if (sendText(input.value)) {
            input.value = "";
            input.focus();
        }
    });

    input.addEventListener("keydown", function (evt) {
        if (evt.key === "Enter" && !evt.shiftKey) {
            evt.preventDefault();
            form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true }));
        }
    });
})();
