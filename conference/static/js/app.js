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
            .replace(/[,\s]/g, "");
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
            if (raw === "") {
                return;
            }
            var value = parseInt(raw, 10);
            if (isNaN(value) || value < 0) {
                return;
            }
            var max = parseInt(input.getAttribute("data-max"), 10);
            if (!isNaN(max) && value > max) {
                value = max;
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
