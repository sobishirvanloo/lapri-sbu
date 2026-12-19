/* Support-agent panel: unread/awaiting/answered states, live notifications, reply/claim/close/ban. */
(function () {
    "use strict";
    var root = document.getElementById("agent-panel");
    if (!root) return;

    var roomsUrl = root.dataset.roomsUrl;
    var ticketsUrl = root.dataset.ticketsUrl;
    var myId = parseInt(root.dataset.myId, 10);
    var csrf = root.dataset.csrfToken;
    var baseTitle = document.title || "پنل پشتیبانی آنلاین";

    var chatUnreadEl = document.getElementById("agent-chat-unread");
    var awaitingCountEl = document.getElementById("agent-awaiting-count");
    var answeredCountEl = document.getElementById("agent-answered-count");
    var ticketUnreadEl = document.getElementById("agent-ticket-unread");
    var chipChatUnread = document.getElementById("agent-chip-chat-unread");
    var chipTicketUnread = document.getElementById("agent-chip-ticket-unread");
    var ticketsBadgeEl = document.getElementById("agent-tickets-badge");
    var queueBadgeEl = document.getElementById("agent-queue-badge");
    var mineBadgeEl = document.getElementById("agent-mine-badge");
    var sharedBadgeEl = document.getElementById("agent-shared-badge");
    var soundToggleBtn = document.getElementById("agent-sound-toggle");
    var desktopNotifyBtn = document.getElementById("agent-desktop-notify");
    var toastStackEl = document.getElementById("agent-toast-stack");

    var ticketsEl = document.getElementById("agent-tickets");
    var ticketEl = document.getElementById("agent-ticket");
    var ticketSubjectEl = document.getElementById("agent-ticket-subject");
    var ticketMessageEl = document.getElementById("agent-ticket-message");
    var ticketRepliesEl = document.getElementById("agent-ticket-replies");
    var ticketReplyForm = document.getElementById("agent-ticket-reply-form");
    var ticketReplyInput = document.getElementById("agent-ticket-reply-input");

    var presenceEl = document.getElementById("agent-presence");
    var noticeEl = document.getElementById("agent-panel-notice");
    var queueEl = document.getElementById("agent-queue");
    var mineEl = document.getElementById("agent-mine");
    var sharedEl = document.getElementById("agent-shared");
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
    var currentTicket = null;
    var currentReadCutoff = 0;
    var ws = null;
    var refreshTimer = null;
    var wsDebounceTimer = null;
    var pendingWsRoomId = null;
    var pingTimer = null;
    var reconnectTimer = null;

    var latestChatUnread = 0;
    var latestTicketUnread = 0;
    var hasLoadedRooms = false;
    var hasLoadedTickets = false;
    var prevRoomState = Object.create(null);
    var prevTicketIds = new Set();
    var audioCtx = null;

    var SOUND_KEY = "support_agent_sound_enabled";
    var soundEnabled = true;
    try {
        var savedSound = window.localStorage.getItem(SOUND_KEY);
        if (savedSound === "0") soundEnabled = false;
    } catch (e) {}

    function faNum(n) {
        return Number(n || 0).toLocaleString("fa-IR");
    }

    function shortTime(iso) {
        if (!iso) return "";
        var d = new Date(iso);
        if (isNaN(d.getTime())) return "";
        return d.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" });
    }

    function syncSoundButton() {
        if (!soundToggleBtn) return;
        soundToggleBtn.setAttribute("aria-pressed", soundEnabled ? "true" : "false");
        soundToggleBtn.textContent = soundEnabled ? "صدای اعلان: روشن" : "صدای اعلان: خاموش";
    }

    function syncDesktopNotifyButton() {
        if (!desktopNotifyBtn || typeof Notification === "undefined") return;
        if (Notification.permission === "default") {
            desktopNotifyBtn.hidden = false;
            desktopNotifyBtn.classList.remove("is-enabled");
            desktopNotifyBtn.textContent = "فعال‌سازی اعلان مرورگر";
        } else if (Notification.permission === "granted") {
            desktopNotifyBtn.hidden = false;
            desktopNotifyBtn.classList.add("is-enabled");
            desktopNotifyBtn.textContent = "اعلان مرورگر: فعال";
        } else {
            desktopNotifyBtn.hidden = true;
        }
    }

    if (soundToggleBtn) {
        syncSoundButton();
        soundToggleBtn.addEventListener("click", function () {
            soundEnabled = !soundEnabled;
            try { window.localStorage.setItem(SOUND_KEY, soundEnabled ? "1" : "0"); } catch (e) {}
            syncSoundButton();
            if (soundEnabled) playChime();
        });
    }

    if (desktopNotifyBtn && typeof Notification !== "undefined") {
        syncDesktopNotifyButton();
        desktopNotifyBtn.addEventListener("click", function () {
            if (Notification.permission !== "default") return;
            Notification.requestPermission().then(syncDesktopNotifyButton).catch(function () {});
        });
    }

    function playChime() {
        if (!soundEnabled) return;
        var Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return;
        try {
            if (!audioCtx) audioCtx = new Ctx();
            if (audioCtx.state === "suspended") audioCtx.resume().catch(function () {});
            var now = audioCtx.currentTime;
            var osc = audioCtx.createOscillator();
            var gain = audioCtx.createGain();
            osc.type = "sine";
            osc.frequency.setValueAtTime(660, now);
            osc.frequency.exponentialRampToValueAtTime(880, now + 0.12);
            gain.gain.setValueAtTime(0.001, now);
            gain.gain.exponentialRampToValueAtTime(0.08, now + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.001, now + 0.28);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start(now);
            osc.stop(now + 0.3);
        } catch (e) {}
    }

    function updateDocumentTitle() {
        var total = latestChatUnread + latestTicketUnread;
        document.title = total > 0 ? "(" + faNum(total) + ") " + baseTitle : baseTitle;
    }

    function setSectionBadge(el, count, isAlert) {
        if (!el) return;
        if (count > 0) {
            el.textContent = faNum(count);
            el.hidden = false;
            el.classList.toggle("is-alert", Boolean(isAlert));
        } else {
            el.textContent = "۰";
            el.hidden = true;
            el.classList.remove("is-alert");
        }
    }

    function showToast(title, body, opts) {
        opts = opts || {};
        if (!toastStackEl) return;
        while (toastStackEl.children.length >= 4) {
            toastStackEl.removeChild(toastStackEl.firstChild);
        }
        var card = document.createElement("div");
        card.className = "support-toast" + (opts.kind === "ticket" ? " is-ticket" : "");
        card.setAttribute("role", "alert");

        var dot = document.createElement("span");
        dot.className = "support-toast-dot";
        dot.setAttribute("aria-hidden", "true");

        var wrap = document.createElement("div");
        wrap.className = "support-toast-body";
        var strong = document.createElement("strong");
        strong.textContent = title;
        var span = document.createElement("span");
        span.textContent = body || "";
        wrap.appendChild(strong);
        if (body) wrap.appendChild(span);

        var close = document.createElement("button");
        close.type = "button";
        close.className = "support-toast-close";
        close.setAttribute("aria-label", "بستن اعلان");
        close.textContent = "×";

        card.appendChild(dot);
        card.appendChild(wrap);
        card.appendChild(close);

        var timer = null;
        function remove() {
            clearTimeout(timer);
            if (card.parentNode) card.parentNode.removeChild(card);
        }
        function startTimer() {
            clearTimeout(timer);
            timer = setTimeout(remove, 6500);
        }

        close.addEventListener("click", function (evt) {
            evt.stopPropagation();
            remove();
        });
        card.addEventListener("click", function () {
            remove();
            if (typeof opts.onClick === "function") opts.onClick();
        });
        card.addEventListener("mouseenter", function () { clearTimeout(timer); });
        card.addEventListener("mouseleave", startTimer);

        toastStackEl.appendChild(card);
        startTimer();
    }

    function sendDesktopNotification(title, body, onClick) {
        if (!document.hidden || typeof Notification === "undefined" || Notification.permission !== "granted") {
            return;
        }
        try {
            var n = new Notification(title, { body: body || "", dir: "rtl" });
            n.onclick = function () {
                try { window.focus(); } catch (e) {}
                if (typeof onClick === "function") onClick();
                n.close();
            };
        } catch (e) {}
    }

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

    function roomStateInfo(room) {
        var unread = Number(room.unread_count || 0);
        if (room.status !== "open") {
            return { cls: "is-closed", pillCls: "closed", pillText: "بسته‌شده", showDot: false };
        }
        if (unread > 0) {
            return { cls: "is-unread", pillCls: "unread", pillText: faNum(unread) + " جدید", showDot: true };
        }
        if (room.last_is_agent === false) {
            return { cls: "is-awaiting", pillCls: "awaiting", pillText: "در انتظار پاسخ", showDot: false };
        }
        if (room.last_is_agent === true) {
            return { cls: "is-answered", pillCls: "answered", pillText: "✓ پاسخ داده‌شده", showDot: false };
        }
        return { cls: "", pillCls: "", pillText: "", showDot: false };
    }

    function roomButton(room) {
        var state = roomStateInfo(room);
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "support-room-item" +
            (state.cls ? " " + state.cls : "") +
            (current && current.id === room.id ? " active" : "");
        btn.dataset.roomId = String(room.id);

        var top = document.createElement("div");
        top.className = "support-room-top";

        var nameWrap = document.createElement("span");
        nameWrap.className = "support-room-name";
        if (state.showDot) {
            var dot = document.createElement("span");
            dot.className = "support-unread-dot";
            dot.setAttribute("aria-hidden", "true");
            nameWrap.appendChild(dot);
        }
        var strong = document.createElement("strong");
        strong.textContent = room.user.display_name || room.user.username;
        nameWrap.appendChild(strong);
        top.appendChild(nameWrap);

        if (state.pillText) {
            var pill = document.createElement("span");
            pill.className = "support-state-pill " + state.pillCls;
            pill.textContent = state.pillText;
            top.appendChild(pill);
        }

        var preview = document.createElement("span");
        preview.className = "support-room-preview";
        var t = shortTime(room.last_message_at || room.updated_at);
        var ownerTag = (room.agent && room.agent.id !== myId && room.status === "open") ? ("پاسخگو: " + room.agent.name + " · ") : "";
        preview.textContent = ownerTag + "@" + room.user.username +
            (t ? " · " + t : "") +
            (room.last_message ? " · " + room.last_message : "");

        btn.appendChild(top);
        btn.appendChild(preview);
        btn.addEventListener("click", function () { openRoom(room.id); });
        return btn;
    }

    function renderList(el, rooms, emptyText) {
        el.textContent = "";
        if (!rooms.length) {
            var p = document.createElement("p");
            p.className = "support-muted";
            p.textContent = emptyText;
            el.appendChild(p);
            return;
        }
        rooms.forEach(function (room) { el.appendChild(roomButton(room)); });
    }

    function notifyRoomUpdates(activeRooms) {
        var nextState = Object.create(null);
        var alerted = false;
        activeRooms.forEach(function (room) {
            var unread = Number(room.unread_count || 0);
            var lastId = Number(room.last_message_id || 0);
            nextState[room.id] = { unread: unread, lastId: lastId };
            if (!hasLoadedRooms) return;
            var prev = prevRoomState[room.id];
            var isNewUserMessage = unread > 0 && room.last_is_agent === false && (
                !prev || unread > prev.unread || lastId > prev.lastId
            );
            var viewingLive = current && current.id === room.id && !document.hidden;
            if (isNewUserMessage && !viewingLive) {
                var senderLabel = room.user.display_name || room.user.username;
                var title = "پیام جدید از " + senderLabel;
                var preview = room.last_message || "گفت‌وگوی جدید در پشتیبانی";
                var targetId = room.id;
                showToast(title, preview, {
                    kind: "chat",
                    onClick: function () { openRoom(targetId); }
                });
                sendDesktopNotification(title, preview, function () { openRoom(targetId); });
                alerted = true;
            }
        });
        prevRoomState = nextState;
        hasLoadedRooms = true;
        if (alerted) playChime();
    }

    function refreshTickets() {
        return api(ticketsUrl).then(function (data) {
            var tickets = data.tickets || [];
            var unreadCount = Number(data.unread_count || 0);
            latestTicketUnread = unreadCount;
            ticketUnreadEl.textContent = faNum(unreadCount);
            if (chipTicketUnread) chipTicketUnread.classList.toggle("has-unread", unreadCount > 0);
            setSectionBadge(ticketsBadgeEl, unreadCount, true);
            updateDocumentTitle();

            var alerted = false;
            var nextIds = new Set();
            ticketsEl.textContent = "";
            tickets.forEach(function (ticket) {
                nextIds.add(ticket.id);
                if (hasLoadedTickets && ticket.unread && !prevTicketIds.has(ticket.id)) {
                    var title = "تیکت جدید #" + faNum(ticket.id);
                    var desc = ticket.subject + " · " + ticket.user;
                    var tId = ticket.id;
                    showToast(title, desc, {
                        kind: "ticket",
                        onClick: function () { openTicket(tId); }
                    });
                    sendDesktopNotification(title, desc, function () { openTicket(tId); });
                    alerted = true;
                }

                var btn = document.createElement("button");
                btn.type = "button";
                var stateCls = ticket.unread ? "is-unread" : (ticket.has_staff_reply ? "is-answered" : "is-awaiting");
                btn.className = "support-room-item " + stateCls + (currentTicket === ticket.id ? " active" : "");

                var top = document.createElement("div");
                top.className = "support-room-top";
                var nameWrap = document.createElement("span");
                nameWrap.className = "support-room-name";
                if (ticket.unread) {
                    var dot = document.createElement("span");
                    dot.className = "support-unread-dot";
                    dot.setAttribute("aria-hidden", "true");
                    nameWrap.appendChild(dot);
                }
                var strong = document.createElement("strong");
                strong.textContent = "#" + faNum(ticket.id) + " · " + ticket.subject;
                nameWrap.appendChild(strong);
                top.appendChild(nameWrap);

                var pill = document.createElement("span");
                pill.className = "support-state-pill " + (ticket.unread ? "unread" : (ticket.has_staff_reply ? "answered" : "awaiting"));
                pill.textContent = ticket.unread ? "جدید" : (ticket.has_staff_reply ? "✓ پاسخ داده‌شده" : "در انتظار پاسخ");
                top.appendChild(pill);

                var preview = document.createElement("span");
                preview.className = "support-room-preview";
                var t = shortTime(ticket.created_at);
                preview.textContent = ticket.user + (t ? " · " + t : "");

                btn.appendChild(top);
                btn.appendChild(preview);
                btn.addEventListener("click", function () { openTicket(ticket.id); });
                ticketsEl.appendChild(btn);
            });
            prevTicketIds = nextIds;
            hasLoadedTickets = true;
            if (alerted) playChime();
            if (!tickets.length) {
                var empty = document.createElement("p");
                empty.className = "support-muted";
                empty.textContent = "تیکتی در انتظار نیست.";
                ticketsEl.appendChild(empty);
            }
        }).catch(function () { showNotice("دریافت تیکت‌ها ناموفق بود."); });
    }

    function openTicket(id) {
        return api(ticketsUrl + id + "/").then(function (data) {
            currentTicket = id;
            current = null;
            currentReadCutoff = 0;
            ticketEl.hidden = false;
            chatEl.hidden = true;
            emptyEl.hidden = true;
            ticketSubjectEl.textContent = "#" + faNum(id) + " · " + data.ticket.subject + " · " + data.ticket.user;
            ticketMessageEl.textContent = data.ticket.message;
            ticketRepliesEl.textContent = "";
            (data.replies || []).forEach(function (reply) {
                var row = document.createElement("p");
                row.className = "support-agent-msg " + (reply.is_staff_reply ? "out" : "in");
                row.textContent = reply.author + ": " + reply.body;
                ticketRepliesEl.appendChild(row);
            });
            refreshTickets();
        }).catch(function (err) { showNotice(err.message || "تیکت در دسترس نیست."); });
    }

    ticketReplyForm.addEventListener("submit", function (evt) {
        evt.preventDefault();
        if (!currentTicket || !ticketReplyInput.value.trim()) return;
        api(ticketsUrl + currentTicket + "/", { method: "POST", body: { body: ticketReplyInput.value.trim() } })
            .then(function () { ticketReplyInput.value = ""; return openTicket(currentTicket); })
            .catch(function (err) { showNotice(err.message || "ارسال پاسخ ناموفق بود."); });
    });

    function refreshRooms() {
        return api(roomsUrl)
            .then(function (data) {
                var mine = data.mine || [];
                var queue = data.queue || [];
                var shared = data.shared || [];
                var recent = data.recent || [];
                var unreadChat = Number(data.unread_chat_count || 0);
                var queueUnread = queue.reduce(function (sum, r) { return sum + Number(r.unread_count || 0); }, 0);
                var mineUnread = mine.reduce(function (sum, r) { return sum + Number(r.unread_count || 0); }, 0);
                var sharedUnread = shared.reduce(function (sum, r) { return sum + Number(r.unread_count || 0); }, 0);

                latestChatUnread = unreadChat;
                chatUnreadEl.textContent = faNum(unreadChat);
                if (awaitingCountEl) awaitingCountEl.textContent = faNum(data.awaiting_count || 0);
                if (answeredCountEl) answeredCountEl.textContent = faNum(data.answered_count || 0);
                if (chipChatUnread) chipChatUnread.classList.toggle("has-unread", unreadChat > 0);
                setSectionBadge(queueBadgeEl, queue.length, queueUnread > 0);
                setSectionBadge(mineBadgeEl, mineUnread, mineUnread > 0);
                setSectionBadge(sharedBadgeEl, sharedUnread, sharedUnread > 0);
                updateDocumentTitle();

                notifyRoomUpdates(mine.concat(queue, shared));
                renderList(queueEl, queue, "صف انتظار خالی است.");
                renderList(mineEl, mine, "گفت‌وگوی فعالی ندارید.");
                if (sharedEl) renderList(sharedEl, shared, "گفت‌وگوی فعال دیگری نیست.");
                renderList(recentEl, recent, "موردی نیست.");
            })
            .catch(function () { showNotice("دریافت فهرست گفت‌وگوها ناموفق بود."); });
    }

    function renderMessages(messages, readCutoff) {
        messagesEl.textContent = "";
        var dividerShown = false;
        messages.forEach(function (m) {
            if (
                !dividerShown &&
                readCutoff >= 0 &&
                !m.is_agent &&
                Number(m.id || 0) > readCutoff &&
                readCutoff > 0
            ) {
                var divider = document.createElement("div");
                divider.className = "support-unread-divider";
                divider.textContent = "پیام‌های جدید";
                messagesEl.appendChild(divider);
                dividerShown = true;
            }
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
        claimBtn.hidden = !(isOpen && !isMine);
        claimBtn.textContent = unassigned ? "پذیرش گفت‌وگو" : "برعهده گرفتن";
        closeBtn.hidden = !isOpen;
        banBtn.hidden = !(isOpen || isMine || unassigned);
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
                currentReadCutoff = Number(data.last_read_message_id || 0);
                renderMessages(data.messages || [], currentReadCutoff);
                updateHeader(data.room, data.can_reply, data.user_banned);
                refreshRooms();
            })
            .catch(function (err) {
                current = null;
                currentReadCutoff = 0;
                chatEl.hidden = true;
                emptyEl.hidden = false;
                showNotice(err.message || "گفت‌وگو در دسترس نیست.");
            });
    }

    function reloadCurrent() {
        if (!current) return Promise.resolve();
        var url = roomsUrl + current.id + "/" + (document.hidden ? "?mark_read=0" : "");
        return api(url)
            .then(function (data) {
                current = data.room;
                var cutoff = document.hidden ? Number(data.last_read_message_id || 0) : currentReadCutoff;
                renderMessages(data.messages || [], cutoff);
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
                currentReadCutoff = 0;
                return reloadCurrent();
            })
            .then(function () { refreshRooms(); })
            .catch(function (err) { showError(err.message || "ارسال پاسخ ناموفق بود."); });
    });

    claimBtn.addEventListener("click", function () {
        if (!current) return;
        api(roomsUrl + current.id + "/claim/", { method: "POST", body: {} })
            .then(function () { return reloadCurrent(); })
            .then(function () { refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    closeBtn.addEventListener("click", function () {
        if (!current) return;
        if (!window.confirm("این گفت‌وگو بسته شود؟")) return;
        api(roomsUrl + current.id + "/close/", { method: "POST", body: {} })
            .then(function () { return reloadCurrent(); })
            .then(function () { refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    banBtn.addEventListener("click", function () {
        if (!current) return;
        if (!window.confirm("کاربر «" + (current.user.display_name || current.user.username) + "» از چت و ثبت تیکت مسدود شود؟")) return;
        api(roomsUrl + current.id + "/ban/", { method: "POST", body: {} })
            .then(function () { return reloadCurrent(); })
            .then(function () { refreshRooms(); })
            .catch(function (err) { showError(err.message); });
    });

    function scheduleWsRefresh(roomId) {
        if (roomId) pendingWsRoomId = roomId;
        clearTimeout(wsDebounceTimer);
        wsDebounceTimer = setTimeout(function () {
            var targetRoomId = pendingWsRoomId;
            pendingWsRoomId = null;
            if (targetRoomId && current && targetRoomId === current.id) {
                reloadCurrent().then(function () { refreshRooms(); });
            } else {
                refreshRooms();
            }
            refreshTickets();
        }, 120);
    }

    function scheduleRefresh() {
        clearTimeout(refreshTimer);
        var delay = ws && ws.readyState === WebSocket.OPEN ? 8000 : 3000;
        refreshTimer = setTimeout(function () {
            if (!document.hidden) {
                if (current) {
                    reloadCurrent().then(function () { refreshRooms(); });
                } else {
                    refreshRooms();
                }
                refreshTickets();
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
                var roomId = (ev.kind === "message" || ev.kind === "room_closed" || ev.kind === "room_claimed" || ev.kind === "user_banned") ? ev.room_id : null;
                scheduleWsRefresh(roomId);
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
            if (current) {
                api(roomsUrl + current.id + "/")
                    .then(function (data) {
                        current = data.room;
                        currentReadCutoff = Number(data.last_read_message_id || 0);
                        renderMessages(data.messages || [], currentReadCutoff);
                        updateHeader(data.room, data.can_reply, data.user_banned);
                        refreshRooms();
                    })
                    .catch(function () {});
            } else {
                refreshRooms();
            }
            refreshTickets();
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
        clearTimeout(wsDebounceTimer);
        clearTimeout(reconnectTimer);
        clearInterval(pingTimer);
    });
})();
