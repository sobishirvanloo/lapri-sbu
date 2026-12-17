/* Progressive enhancement: live subtotals. The server always recomputes. */
(function () {
    "use strict";

    var inputs = Array.prototype.slice.call(
        document.querySelectorAll("input.score-input")
    );
    if (!inputs.length) {
        return;
    }

    var PERSIAN = "۰۱۲۳۴۵۶۷۸۹";
    var ARABIC = "٠١٢٣٤٥٦٧٨٩";

    function toAsciiDigits(value) {
        return String(value)
            .replace(/[۰-۹]/g, function (ch) {
                return String(PERSIAN.indexOf(ch));
            })
            .replace(/[٠-٩]/g, function (ch) {
                return String(ARABIC.indexOf(ch));
            })
            .replace(/[\s\u200c]/g, "");
    }

    function toPersianDigits(value) {
        return String(value).replace(/[0-9]/g, function (digit) {
            return PERSIAN.charAt(Number(digit));
        });
    }

    function recalc() {
        var groups = { speaker: 0, publishability: 0, general: 0 };

        inputs.forEach(function (input) {
            var raw = toAsciiDigits(input.value);
            if (!/^[0-9]+$/.test(raw)) {
                return;
            }
            var value = parseInt(raw, 10);
            var max = parseInt(input.getAttribute("data-max"), 10);
            if (!isNaN(max) && value > max) {
                return;
            }
            var group = input.getAttribute("data-group") || "general";
            groups[group] = (groups[group] || 0) + value;
        });

        var speaker = groups.speaker || 0;
        var publishability = groups.publishability || 0;
        var total = speaker + publishability + (groups.general || 0);

        var speakerNode = document.getElementById("sum-speaker");
        if (speakerNode) {
            speakerNode.textContent = toPersianDigits(speaker);
        }
        var publishNode = document.getElementById("sum-publishability");
        if (publishNode) {
            publishNode.textContent = toPersianDigits(publishability);
        }
        var totalNode = document.getElementById("sum-total");
        if (totalNode) {
            totalNode.textContent = toPersianDigits(total);
        }
    }

    inputs.forEach(function (input) {
        input.addEventListener("input", recalc);
        input.addEventListener("change", recalc);
    });

    recalc();
})();

/* Safe live client-side avatar preview before server sanitization. */
(function () {
    "use strict";

    var input = document.querySelector("[data-avatar-input]");
    if (!input) return;

    var img = document.getElementById("profile-avatar-preview");
    var fallback = document.getElementById("profile-avatar-fallback");
    var msg = document.getElementById("profile-avatar-client-msg");
    var activeUrl = null;
    var ALLOWED = { "image/jpeg": true, "image/png": true, "image/webp": true };

    input.addEventListener("change", function () {
        if (activeUrl) {
            URL.revokeObjectURL(activeUrl);
            activeUrl = null;
        }
        if (msg) {
            msg.hidden = true;
            msg.textContent = "";
        }
        var file = input.files && input.files[0];
        if (!file) return;

        if (!ALLOWED[file.type]) {
            if (msg) {
                msg.textContent = "لطفاً فقط تصویر JPG، PNG یا WebP انتخاب کنید.";
                msg.hidden = false;
            }
            return;
        }
        if (file.size > 2 * 1024 * 1024) {
            if (msg) {
                msg.textContent = "حجم تصویر بیش از ۲ مگابایت است.";
                msg.hidden = false;
            }
            return;
        }
        if (img) {
            activeUrl = URL.createObjectURL(file);
            img.src = activeUrl;
            img.hidden = false;
            if (fallback) fallback.hidden = true;
        }
    });
})();
