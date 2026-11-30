// Enhancements only. Every section is fully visible and readable without this file.
(function () {
  "use strict";
  // Transitions are opt-in: only enabled when the visitor has not asked for reduced motion.
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) document.documentElement.classList.add("motion");

  // Conceptual step-through: highlights one node at a time. No data, no timers.
  document.querySelectorAll(".stepper").forEach(function (box) {
    var lane = document.getElementById(box.getAttribute("data-lane"));
    var nodes = lane ? Array.prototype.slice.call(lane.children) : [];
    var next = box.querySelector('[data-act="next"]');
    var reset = box.querySelector('[data-act="reset"]');
    var out = box.querySelector(".readout");
    if (!nodes.length || !next || !reset || !out) return;
    var i = -1;
    function show() {
      nodes.forEach(function (n, k) { n.classList.toggle("on", k === i); });
      out.textContent = i < 0 ? "" : "Step " + (i + 1) + " of " + nodes.length + ". " + nodes[i].getAttribute("data-step");
      next.textContent = i === nodes.length - 1 ? "Walk again" : "Next step";
    }
    next.hidden = reset.hidden = false;
    next.addEventListener("click", function () { i = i >= nodes.length - 1 ? 0 : i + 1; show(); });
    reset.addEventListener("click", function () { i = -1; show(); next.textContent = next.getAttribute("data-label") || "Next step"; });
    next.setAttribute("data-label", next.textContent);
  });

  // Rail: mark the section in view. Smooth scroll is CSS and is disabled by reduced motion.
  var links = document.querySelectorAll('.rail nav a[href^="#"]');
  if ("IntersectionObserver" in window && links.length) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        links.forEach(function (a) { a.removeAttribute("aria-current"); });
        var a = byId[e.target.id];
        if (a) a.setAttribute("aria-current", "true");
      });
    }, { rootMargin: "-20% 0px -70% 0px" });
    document.querySelectorAll("main section[id]").forEach(function (s) { io.observe(s); });
  }

  // Copy button; hidden unless the clipboard API exists.
  var copy = document.getElementById("copy");
  var cmd = document.getElementById("cmd-text");
  if (copy && cmd && navigator.clipboard) {
    copy.hidden = false;
    copy.addEventListener("click", function () {
      navigator.clipboard.writeText(cmd.textContent).then(function () {
        copy.textContent = "Copied";
        setTimeout(function () { copy.textContent = "Copy"; }, 1500);
      }, function () { copy.textContent = "Copy failed"; });
    });
  }
})();
