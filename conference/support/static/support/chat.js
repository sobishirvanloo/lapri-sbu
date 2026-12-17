/* Floating live-chat widget for logged-in participants (WebSocket). */
(function () {
    "use strict";
    var root = document.getElementById("support-chat-root");
    if (!root) return;

    var launcher = document.getElementById("support-chat-launcher");
    var panel = document.getElementById("support-chat-panel");
    var closeBtn = document.getElementById("support-chat-close");
    var authenticated = root.dataset.authenticated === "1";
    var agentEl = document.getElementById("support-chat-agent");

    function setAgent(agent) {
        if (!agentEl) return;
        if (agent && agent.name) {
            agentEl.textContent = "پاسخگوی شما: " + agent.name;
        } else {
            agentEl.textContent = "در انتظار اتصال به اپراتور…";
        }
    }

    function togglePanel(open) {
        var expanded = typeof open === "boolean" ? open : panel.hasAttribute("hidden");
        if (expanded) {
            panel.removeAttribute("hidden");
            launcher.setAttribute("aria-expanded", "true");
        } else {
            panel.setAttribute("hidden", "");
            launcher.setAttribute("aria-expanded", "false");
        }
    }
    launcher.addEventListener("click", function () { togglePanel(); });
    closeBtn.addEventListener("click", function () { togglePanel(false); });

    if (!authenticated) return; // Guest view is static links rendered server-side.

    var messagesEl = document.getElementById("support-chat-messages");
    var form = document.getElementById("support-chat-form");
    var input = document.getElementById("support-chat-input");
    var notice = document.getElementById("support-chat-notice");
    var submitBtn = form.querySelector("button[type=submit]");

    var ws = null;
    var wsOpen = false;
    var started = false;
    var closedByServer = false;
    var reconnectTimer = null;
    var pingTimer = null;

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
        closedByServer = true;
    }

    function connect() {
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
        var scheme = window.location.protocol === "https:" ? "wss" : "ws";
        ws = new WebSocket(scheme + "://" + window.location.host + "/ws/support/chat/");
        ws.onopen = function () {
            wsOpen = true;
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
            wsOpen = false;
            clearInterval(pingTimer);
            ws = null;
            if (evt.code === 4401 || evt.code === 4403) {
                if (evt.code === 4403) showNotice("امکان ارسال پیام برای شما مسدود شده است.");
                setClosedState();
                return;
            }
            if (!closedByServer && panel && !panel.hasAttribute("hidden")) {
                reconnectTimer = setTimeout(connect, 3000);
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
                    appendSystem("سلام! چطور می‌توانیم کمکتان کنیم؟ پیام‌تان را بنویسید.");
                }
            })
            .catch(function () {});
    }

    function start() {
        if (started) return;
        started = true;
        loadHistory();
        connect();
    }

    launcher.addEventListener("click", function () {
        if (!panel.hasAttribute("hidden")) start();
    });

    // Also open when a user with an unread? keep simple: connect only when opened.

    form.addEventListener("submit", function (evt) {
        evt.preventDefault();
        var text = input.value.trim();
        if (!text || closedByServer) return;
        if (!ws || ws.readyState !== WebSocket.OPEN) {
            showNotice("اتصال برقرار نیست؛ کمی بعد دوباره تلاش کنید.");
            connect();
            return;
        }
        showNotice("");
        ws.send(JSON.stringify({ type: "message", body: text }));
        input.value = "";
        input.focus();
    });

    input.addEventListener("keydown", function (evt) {
        if (evt.key === "Enter" && !evt.shiftKey) {
            evt.preventDefault();
            form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true }));
        }
    });
})();
