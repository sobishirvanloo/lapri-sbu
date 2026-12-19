/* Support-agent panel: room list, live inbox notifications, reply/claim/close/ban. */
(function () {
    "use strict";
    var root = document.getElementById("agent-panel");
    if (!root) return;

    var roomsUrl = root.dataset.roomsUrl;
    var ticketsUrl = root.dataset.ticketsUrl;
    var chatUnreadEl = document.getElementById("agent-chat-unread");
    var ticketUnreadEl = document.getElementById("agent-ticket-unread");
    var ticketsEl = document.getElementById("agent-tickets");
    var ticketEl = document.getElementById("agent-ticket");
    var ticketSubjectEl = document.getElementById("agent-ticket-subject");
    var ticketMessageEl = document.getElementById("agent-ticket-message");
    var ticketRepliesEl = document.getElementById("agent-ticket-replies");
    var ticketReplyForm = document.getElementById("agent-ticket-reply-form");
    var ticketReplyInput = document.getElementById("agent-ticket-reply-input");
    var currentTicket = null;
    var myId = parseInt(root.dataset.myId, 10);
    var csrf = root.dataset.csrfToken;

    var presenceEl = document.getElementById("agent-presence");
    var noticeEl = document.getElementById("agent-panel-notice");
    var queueEl = document.getElementById("agent-queue");
    var mineEl = document.getElementById("agent-mine");
    var recentEl = document.getElementById("agent-recent");
    var chatEl = document.getElementById("agent-chat");
    var emptyEl = document.getElementById("agent-empty");
    var nameEl = document.getElementById("agent-chat-name");
    var usernameEl = document.getElementById("agent-chat-username");
    var messagesEl = document.getElementById("agent-messages");
    var replyForm = document.getElementById("agent-reply-form");
    var replyInput = document.getElementById("agent-reply-input");
    var errorEl = document.getElementById("agent-error");
    var claimBtn = document.getElementById("agent-claim");
    var closeBtn = document.getElementById("agent-close");
    var banBtn = document.getElementById("agent-ban");

    var current = null;
    var ws = null;
    var refreshTimer = null;
    var pingTimer = null;
    var reconnectTimer = null;

    function showError(text) {
        if (!text) { errorEl.setAttribute("hidden", ""); errorEl.textContent = ""; return; }
        errorEl.textContent = text;
        errorEl.removeAttribute("hidden");
    }
    function showNotice(text) {
        if (!text) { noticeEl.setAttribute("hidden", ""); noticeEl.textContent = ""; return; }
        noticeEl.textContent = text;
        noticeEl.removeAttribute("hidden");
    }

    function api(url, options) {
        options = options || {};
        var headers = { Accept: "application/json" };
        if (options.body) {
            headers["Content-Type"] = "application/json";
            headers["X-CSRFToken"] = csrf;
        }
        return fetch(url, {
            method: options.method || "GET",
            credentials: "same-origin",
            headers: headers,
            body: options.body ? JSON.stringify(options.body) : undefined
        }).then(function (resp) {
            return resp.json().catch(function () { return {}; }).then(function (data) {
                if (!resp.ok) {
                    var err = new Error(data.text || "خطا در ارتباط با سرور");
                    err.status = resp.status;
                    throw err;
                }
                return data;
            });
        });
    }

    function roomButton(room, isQueue) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "support-room-item" + (current && current.id === room.id ? " active" : "");
        var strong = document.createElement("strong");
        strong.textContent = room.user.display_name || room.user.username;
        var span = document.createElement("span");
        span.textContent = "@" + room.user.username + (room.last_message ? " · " + room.last_message : "");
        btn.appendChild(strong);
        btn.appendChild(span);
        btn.addEventListener("click", function () { openRoom(room.id); });
        return btn;
    }

    function renderList(el, rooms, isQueue, emptyText) {
        el.textContent = "";
        if (!rooms.length) {
            var p = document.createElement("p");
            p.className = "support-muted";
            p.textContent = emptyText;
            el.appendChild(p);
            return;
        }
        rooms.forEach(function (room) { el.appendChild(roomButton(room, isQueue)); });
    }

    function refreshTickets() {
        return api(ticketsUrl).then(function (data) {
            ticketUnreadEl.textContent = Number(data.unread_count || 0).toLocaleString("fa-IR");
            ticketsEl.textContent = "";
            (data.tickets || []).forEach(function (ticket) {
                var btn = document.createElement("button");
                btn.type = "button";
                btn.className = "support-room-item";
                btn.textContent = (ticket.unread ? "● " : "") + "#" + ticket.id + " · " + ticket.subject + " · " + ticket.user;
                btn.addEventListener("click", function () { openTicket(ticket.id); });
                ticketsEl.appendChild(btn);
            });
            if (!(data.tickets || []).length) ticketsEl.textContent = "تیکتی در انتظار نیست.";
        }).catch(function () { showNotice("دریافت تیکت‌ها ناموفق بود."); });
    }

    function openTicket(id) {
        return api(ticketsUrl + id + "/").then(function (data) {
            currentTicket = id;
            current = null;
            ticketEl.hidden = false;
            chatEl.hidden = true;
            emptyEl.hidden = true;
            ticketSubjectEl.textContent = "#" + id + " · " + data.ticket.subject + " · " + data.ticket.user;
            ticketMessageEl.textContent = data.ticket.message;
            ticketRepliesEl.textContent = "";
            (data.replies || []).forEach(function (reply) {
                var row = document.createElement("p");
                row.className = "support-agent-msg in";
                row.textContent = reply.author + ": " + reply.body;
                ticketRepliesEl.appendChild(row);
            });
            refreshTickets();
        }).catch(function (err) { showNotice(err.message || "تیکت در دسترس نیست."); });
    }

    ticketReplyForm.addEventListener("submit", function (evt) {
        evt.preventDefault();
        if (!currentTicket || !ticketReplyInput.value.trim()) return;
        api(ticketsUrl + currentTicket + "/", {method: "POST", body: {body: ticketReplyInput.value.trim()}})
            .then(function () { ticketReplyInput.value = ""; return openTicket(currentTicket); })
            .catch(function (err) { showNotice(err.message || "ارسال پاسخ ناموفق بود."); });
    });

    function refreshRooms() {
        return api(roomsUrl)
            .then(function (data) {
                chatUnreadEl.textContent = Number(data.unread_chat_count || 0).toLocaleString("fa-IR");
                renderList(queueEl, data.queue || [], true, "صف انتظار خالی است.");
                renderList(mineEl, data.mine || [], false, "گفت‌وگوی فعالی ندارید.");
                renderList(recentEl, data.recent || [], false, "موردی نیست.");
            })
            .catch(function () { showNotice("دریافت فهرست گفت‌وگوها ناموفق بود."); });
    }

    function renderMessages(messages) {
        messagesEl.textContent = "";
        messages.forEach(function (m) {
            var el = document.createElement("div");
            el.className = "support-agent-msg " + (m.is_agent ? "out" : "in");
            var body = document.createElement("div");
            body.className = "body";
            body.textContent = m.body;
            el.appendChild(body);
            var meta = document.createElement("span");
            meta.className = "meta";
            var date = new Date(m.created_at);
            var time = isNaN(date.getTime()) ? "" : date.toLocaleString("fa-IR", { dateStyle: "short", timeStyle: "short" });
            meta.textContent = (m.is_agent ? (m.sender_name || "پاسخ‌دهنده") : (m.sender_name || "کاربر")) + (time ? " · " + time : "");
            el.appendChild(meta);
            messagesEl.appendChild(el);
        });
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function updateHeader(room, canReply, userBanned) {
        chatEl.hidden = false;
        emptyEl.hidden = true;
        nameEl.textContent = room.user.display_name || "";
        usernameEl.textContent = "@" + room.user.username;
        var isMine = room.agent && room.agent.id === myId;
        var isOpen = room.status === "open";
        var unassigned = !room.agent;
        claimBtn.hidden = !(isOpen && unassigned);
        closeBtn.hidden = !(isOpen && isMine);
        banBtn.hidden = !(isMine || unassigned);
        replyInput.disabled = !canReply;
        replyForm.querySelector("button").disabled = !canReply;
        if (userBanned) showError("این کاربر مسدود شده است.");
        else if (room.status !== "open") showError("این گفت‌وگو بسته شده است.");
        else showError("");
    }

    function openRoom(roomId) {
        showNotice("");
        currentTicket = null;
        ticketEl.hidden = true;
        return api(roomsUrl + roomId + "/")
            .then(function (data) {
                current = data.room;
                renderMessages(data.messages || []);
                updateHeader(data.room, data.can_reply, data.user_banned);
                refreshRooms();
            })
            .catch(function (err) {
                current = null;
                chatEl.hidden = true;
                emptyEl.hidden = false;
                showNotice(err.message || "گفت‌وگو در دسترس نیست.");
            });
    }

    function reloadCurrent() {
        if (!current) return;
        api(roomsUrl + current.id + "/")
            .then(function (data) {
                current = data.room;
                renderMessages(data.messages || []);
                updateHeader(data.room, data.can_reply, data.user_banned);
            })
            .catch(function () {});
    }

    replyForm.addEventListener("submit", function (evt) {
        evt.preventDefault();
        if (!current) return;
        var text = replyInput.value.trim();
        if (!text) return;
        showError("");
        api(roomsUrl + current.id + "/", { method: "POST", body: { body: text } })
            .then(function () {
                replyInput.value = "";
                reloadCurrent();
                refreshRooms();
            })
            .catch(function (err) { showError(err.message || "ارسال پاسخ ناموفق بود."); });
    });

    claimBtn.addEventListener("click", function () {
        if (!current) return;
        api(roomsUrl + current.id + "/claim/", { method: "POST", body: {} })
            .then(function () { reloadCurrent(); refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    closeBtn.addEventListener("click", function () {
        if (!current) return;
        if (!window.confirm("این گفت‌وگو بسته شود؟")) return;
        api(roomsUrl + current.id + "/close/", { method: "POST", body: {} })
            .then(function () { reloadCurrent(); refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    banBtn.addEventListener("click", function () {
        if (!current) return;
        if (!window.confirm("کاربر «" + (current.user.display_name || current.user.username) + "» از چت و ثبت تیکت مسدود شود؟")) return;
        api(roomsUrl + current.id + "/ban/", { method: "POST", body: {} })
            .then(function () { reloadCurrent(); refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    function scheduleRefresh() {
        clearTimeout(refreshTimer);
        var delay = ws && ws.readyState === WebSocket.OPEN ? 8000 : 3000;
        refreshTimer = setTimeout(function () {
            if (!document.hidden) {
                refreshRooms();
                refreshTickets();
                reloadCurrent();
            }
            scheduleRefresh();
        }, delay);
    }

    function connectWs() {
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
        var scheme = window.location.protocol === "https:" ? "wss" : "ws";
        try {
            ws = new WebSocket(scheme + "://" + window.location.host + "/ws/support/agent/");
        } catch (e) {
            ws = null;
            presenceEl.textContent = "قطع شد";
            clearTimeout(reconnectTimer);
            reconnectTimer = setTimeout(connectWs, 3000);
            scheduleRefresh();
            return;
        }
        ws.onopen = function () {
            presenceEl.textContent = "آنلاین";
            clearInterval(pingTimer);
            pingTimer = setInterval(function () {
                if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
            }, 25000);
            refreshRooms();
            refreshTickets();
            reloadCurrent();
            scheduleRefresh();
        };
        ws.onmessage = function (evt) {
            var data;
            try { data = JSON.parse(evt.data); } catch (e) { return; }
            if (data.type === "inbox.event") {
                var ev = data.event || {};
                if (ev.kind === "message" && current && ev.room_id === current.id) reloadCurrent();
                if (ev.kind === "room_closed" || ev.kind === "user_banned") {
                    if (current && ev.room_id === current.id) reloadCurrent();
                }
                refreshRooms();
                refreshTickets();
            }
        };
        ws.onerror = function () {
            scheduleRefresh();
        };
        ws.onclose = function () {
            clearInterval(pingTimer);
            ws = null;
            presenceEl.textContent = "قطع شد";
            clearTimeout(reconnectTimer);
            reconnectTimer = setTimeout(connectWs, 3000);
            scheduleRefresh();
        };
    }

    document.addEventListener("visibilitychange", function () {
        if (!document.hidden) {
            refreshRooms();
            refreshTickets();
            reloadCurrent();
            connectWs();
            scheduleRefresh();
        }
    });

    presenceEl.textContent = "در حال اتصال…";
    refreshRooms();
    refreshTickets();
    connectWs();
    scheduleRefresh();
    window.addEventListener("beforeunload", function () {
        clearTimeout(refreshTimer);
        clearTimeout(reconnectTimer);
        clearInterval(pingTimer);
    });
})();
