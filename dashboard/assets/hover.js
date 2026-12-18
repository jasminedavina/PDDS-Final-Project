/* Floating sparkline preview for the picks list.
 *
 * Hovering a Growth / Waiting-to-buy cell (.gl-hov, carrying data-game) shows a
 * small card that follows the cursor with that game's player-vs-demand
 * sparkline. The sparkline nodes are pre-rendered (hidden) by the Dash callback
 * into #spark-store; here we just clone the matching one — no server round-trip.
 * Delegation is bound to document so it keeps working after the list rebuilds.
 */
(function () {
    "use strict";

    function card() { return document.getElementById("hover-card"); }

    function showFor(cell) {
        var gid = cell.getAttribute("data-game");
        var store = document.getElementById("spark-store");
        var c = card();
        if (!gid || !store || !c) return;
        var node = store.querySelector('[data-game="' + gid + '"]');
        if (!node) return;
        c.innerHTML = node.innerHTML;
        c.classList.add("is-on");
    }

    function hide() {
        var c = card();
        if (c) c.classList.remove("is-on");
    }

    function place(x, y) {
        var c = card();
        if (!c || !c.classList.contains("is-on")) return;
        var r = c.getBoundingClientRect();
        var nx = x + 18, ny = y + 18;
        if (nx + r.width > window.innerWidth - 8) nx = x - 18 - r.width;
        if (ny + r.height > window.innerHeight - 8) ny = y - 18 - r.height;
        if (nx < 8) nx = 8;
        if (ny < 8) ny = 8;
        c.style.left = nx + "px";
        c.style.top = ny + "px";
    }

    document.addEventListener("mouseover", function (e) {
        var t = e.target;
        var cell = t && t.closest ? t.closest(".gl-hov") : null;
        if (cell) { showFor(cell); place(e.clientX, e.clientY); }
    });

    document.addEventListener("mousemove", function (e) {
        var t = e.target;
        var cell = t && t.closest ? t.closest(".gl-hov") : null;
        if (cell) place(e.clientX, e.clientY);
    });

    document.addEventListener("mouseout", function (e) {
        var t = e.target;
        var cell = t && t.closest ? t.closest(".gl-hov") : null;
        if (!cell) return;
        var to = e.relatedTarget;
        if (to && to.closest && to.closest(".gl-hov")) return; // moved to another cell
        hide();
    });
})();
