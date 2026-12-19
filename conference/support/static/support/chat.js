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
    var headerPhotoEl = document.getElementById("support-chat-header-photo");
    var headerIconEl = document.getElementById("support-chat-header-icon");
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

    function safeAvatarUrl(url) {
        if (typeof url !== "string") return "";
        return /^\/support\/agent-avatar\//.test(url) ? url : "";
    }

    function setAgent(agent) {
        if (agentEl) {
            if (agent && agent.name) {
                agentEl.textContent = agentPrefix + " " + agent.name;
            } else {
                agentEl.textContent = waitingText;
            }
        }
        var photoUrl = agent ? safeAvatarUrl(agent.avatar_url) : "";
        if (headerPhotoEl && headerIconEl) {
            if (photoUrl) {
                if (headerPhotoEl.getAttribute("src") !== photoUrl) headerPhotoEl.setAttribute("src", photoUrl);
                headerPhotoEl.alt = (agent && agent.name) ? agent.name : "اپراتور پشتیبانی";
                headerPhotoEl.removeAttribute("hidden");
                headerIconEl.setAttribute("hidden", "");
            } else {
                headerPhotoEl.setAttribute("hidden", "");
                headerPhotoEl.removeAttribute("src");
                headerIconEl.removeAttribute("hidden");
            }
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
    var initialLoaded = false;
    var closedByServer = false;
    var pingTimer = null;
    var reconnectTimer = null;
    var pollTimer = null;
    var historyInFlight = false;
    var currentRoomId = null;
    var lastMessageId = 0;
    var lastAgentId = undefined;
    var welcomeEl = null;
    var seenMessages = Object.create(null);

    function getCsrfToken() {
        if (form.dataset.csrfToken) return form.dataset.csrfToken;
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : "";
    }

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
        return el;
    }

    function handleAgentUpdate(agent, announce) {
        var newId = agent && agent.id ? agent.id : null;
        setAgent(agent);
        if (announce && initialLoaded && newId !== null && newId !== lastAgentId && agent && agent.name) {
            appendSystem("اپراتور " + agent.name + " به گفت‌وگو متصل شد.");
        }
        lastAgentId = newId;
    }

    function appendBubble(message) {
        if (!message) return;
        var msgId = parseInt(message.id, 10);
        if (!isNaN(msgId) && msgId > 0) {
            if (seenMessages[msgId]) return;
            seenMessages[msgId] = true;
            if (msgId > lastMessageId) lastMessageId = msgId;
        }
        if (welcomeEl && welcomeEl.parentNode) {
            welcomeEl.parentNode.removeChild(welcomeEl);
            welcomeEl = null;
        }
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
        if (message.is_agent) {
            var row = document.createElement("div");
            row.className = "support-chat-row in";
            var avatar = document.createElement("span");
            avatar.className = "support-chat-msg-avatar";
            avatar.setAttribute("aria-hidden", "true");
            var avatarUrl = safeAvatarUrl(message.sender_avatar_url);
            if (avatarUrl) {
                var img = document.createElement("img");
                img.src = avatarUrl;
                img.alt = message.sender_name || "پشتیبانی";
                img.loading = "lazy";
                avatar.appendChild(img);
            } else {
                avatar.textContent = (message.sender_name || "پ").trim().charAt(0) || "پ";
            }
            row.appendChild(avatar);
            row.appendChild(el);
            messagesEl.appendChild(row);
        } else {
            messagesEl.appendChild(el);
        }
        scrollToEnd();
    }

    function setClosedState() {
        closedByServer = true;
        submitBtn.disabled = true;
        input.disabled = true;
        clearInterval(pingTimer);
        clearTimeout(reconnectTimer);
        clearTimeout(pollTimer);
    }

    function resetRoomForNextMessage(reason) {
        currentRoomId = null;
        lastMessageId = 0;
        lastAgentId = undefined;
        seenMessages = Object.create(null);
        setAgent(null);
        showNotice("");
        submitBtn.disabled = false;
        input.disabled = false;
        if (reason === "expired") {
            appendSystem("گفت‌وگوی قبلی پس از یک ساعت عدم فعالیت بسته شد. با ارسال پیام جدید، به سرخلوت‌ترین اپراتور آنلاین متصل می‌شوید.");
        } else {
            appendSystem("این گفت‌وگو بسته شد. با ارسال پیام جدید، گفت‌وگوی تازه آغاز و به اپراتور آنلاین متصل می‌شوید.");
        }
    }

    function schedulePoll() {
        clearTimeout(pollTimer);
        if (closedByServer || !started) return;
        var isWsOpen = ws && ws.readyState === WebSocket.OPEN;
        // Fast fallback when WS is down; light safety-net catch-up even when WS is open.
        var delay = isWsOpen ? 5000 : 2500;
        pollTimer = setTimeout(function () {
            if (!closedByServer && panel && !panel.hasAttribute("hidden") && !document.hidden) {
                loadHistory(true);
            }
            schedulePoll();
        }, delay);
    }

    function scheduleReconnect() {
        clearTimeout(reconnectTimer);
        if (closedByServer || !panel || panel.hasAttribute("hidden")) return;
        reconnectTimer = setTimeout(connect, 2000);
    }

    function connect() {
        if (closedByServer) return;
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
        var scheme = window.location.protocol === "https:" ? "wss" : "ws";
        try {
            ws = new WebSocket(scheme + "://" + window.location.host + "/ws/support/chat/");
        } catch (e) {
            ws = null;
            schedulePoll();
            scheduleReconnect();
            return;
        }
        ws.onopen = function () {
            showNotice("");
            clearInterval(pingTimer);
            pingTimer = setInterval(function () {
                if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
            }, 25000);
            // Catch up any messages sent while connecting or reconnecting.
            loadHistory(true);
            schedulePoll();
        };
        ws.onmessage = function (evt) {
            var data;
            try { data = JSON.parse(evt.data); } catch (e) { return; }
            if (data.type === "chat.ready") {
                if (data.room_id) currentRoomId = data.room_id;
                handleAgentUpdate(data.agent, false);
            } else if (data.type === "chat.agent") {
                handleAgentUpdate(data.agent, true);
            } else if (data.type === "chat.message") {
                appendBubble(data.message);
            } else if (data.type === "chat.error") {
                showNotice(data.text || "ارسال پیام ناموفق بود.");
            } else if (data.type === "chat.closed") {
                if (data.reason === "banned") {
                    showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                    setClosedState();
                } else {
                    resetRoomForNextMessage(data.reason || "closed");
                }
            }
        };
        ws.onerror = function () {
            schedulePoll();
        };
        ws.onclose = function (evt) {
            clearInterval(pingTimer);
            ws = null;
            if (evt.code === 4401 || evt.code === 4403) {
                if (evt.code === 4403) showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                setClosedState();
                return;
            }
            schedulePoll();
            scheduleReconnect();
        };
    }

    function loadHistory(incremental) {
        if (historyInFlight || closedByServer) return;
        historyInFlight = true;
        var url = root.dataset.historyUrl;
        if (incremental && lastMessageId > 0) {
            url += (url.indexOf("?") === -1 ? "?" : "&") + "after=" + encodeURIComponent(String(lastMessageId));
        }
        fetch(url, {
            credentials: "same-origin",
            cache: "no-store",
            headers: { Accept: "application/json" }
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data) return;
                if (data.banned) {
                    showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                    setClosedState();
                    return;
                }
                if (currentRoomId !== null && data.room_id === null) {
                    resetRoomForNextMessage(data.expired ? "expired" : "closed");
                    return;
                }
                if (data.room_id === null && data.expired && initialLoaded) {
                    resetRoomForNextMessage("expired");
                    return;
                }
                if (data.room_id) currentRoomId = data.room_id;
                handleAgentUpdate(data.agent, Boolean(incremental && initialLoaded));
                var msgs = data.messages || [];
                msgs.forEach(appendBubble);
                if (!initialLoaded) {
                    initialLoaded = true;
                    if (msgs.length === 0 && lastMessageId === 0 && !welcomeEl) {
                        welcomeEl = appendSystem(welcomeText);
                    }
                }
            })
            .catch(function () {})
            .finally(function () {
                historyInFlight = false;
            });
    }

    function start() {
        if (closedByServer) return;
        if (started) {
            loadHistory(true);
            connect();
            schedulePoll();
            return;
        }
        started = true;
        loadHistory(false);
        connect();
        schedulePoll();
    }

    function sendViaHttp(cleaned) {
        var sendUrl = root.dataset.sendUrl;
        if (!sendUrl) {
            showNotice("اتصال برقرار نیست؛ کمی بعد دوباره تلاش کنید.");
            connect();
            return;
        }
        fetch(sendUrl, {
            method: "POST",
            credentials: "same-origin",
            cache: "no-store",
            headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken()
            },
            body: JSON.stringify({ body: cleaned })
        })
            .then(function (r) {
                return r.json().catch(function () { return {}; }).then(function (data) {
                    return { ok: r.ok, data: data };
                });
            })
            .then(function (res) {
                if (!res.ok || !res.data.ok) {
                    showNotice((res.data && res.data.text) || "ارسال پیام ناموفق بود.");
                    if (res.data && res.data.code === "banned") setClosedState();
                    return;
                }
                showNotice("");
                if (res.data.room_id) currentRoomId = res.data.room_id;
                handleAgentUpdate(res.data.agent, true);
                appendBubble(res.data.message);
                connect();
                schedulePoll();
            })
            .catch(function () {
                showNotice("اتصال برقرار نیست؛ کمی بعد دوباره تلاش کنید.");
                connect();
                schedulePoll();
            });
    }

    function sendText(text) {
        var cleaned = (text || "").trim();
        if (!cleaned || closedByServer) return false;
        showNotice("");
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "message", body: cleaned }));
            return true;
        }
        // Fallback over HTTP when WebSocket is dropped or blocked by proxy/network.
        sendViaHttp(cleaned);
        return true;
    }

    document.addEventListener("visibilitychange", function () {
        if (!document.hidden && started && !closedByServer && panel && !panel.hasAttribute("hidden")) {
            loadHistory(true);
            connect();
            schedulePoll();
        }
    });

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
