/* Welcome slides for /get-started/student/ and /get-started/lecturer/.
 * Markup: see templates/accounts/onboarding_base.html. No dependencies. */
(function () {
  "use strict";

  var root = document.querySelector("[data-onboarding]");
  if (!root) return;

  var slides = Array.prototype.slice.call(root.querySelectorAll("[data-slide]"));
  var progressWrap = root.querySelector(".onboarding-progress");
  var progressBar = root.querySelector("[data-progress]");
  var dotsWrap = root.querySelector("[data-dots]");
  var viewport = root.querySelector("[data-viewport]");
  var backBtn = root.querySelector("[data-back]");
  var nextBtn = root.querySelector("[data-next]");
  var skipLink = root.querySelector("[data-skip]");
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var current = 0;

  root.classList.add("is-ready");

  var dots = slides.map(function (slide, i) {
    var dot = document.createElement("button");
    dot.type = "button";
    dot.className = "onboarding-dot";
    dot.setAttribute("aria-label", "Go to slide " + (i + 1) + " of " + slides.length);
    dot.addEventListener("click", function () { go(i); });
    dotsWrap.appendChild(dot);
    return dot;
  });

  function go(index) {
    if (index < 0 || index >= slides.length) return;
    var direction = index > current ? "next" : "prev";
    var changed = index !== current;
    current = index;

    slides.forEach(function (slide, i) {
      var active = i === index;
      slide.classList.remove("enter-next", "enter-prev");
      slide.classList.toggle("is-active", active);
      if (active && changed && !reducedMotion.matches) {
        slide.classList.add("enter-" + direction);
      }
    });

    dots.forEach(function (dot, i) {
      dot.classList.toggle("is-active", i === index);
      dot.classList.toggle("is-done", i < index);
      if (i === index) {
        dot.setAttribute("aria-current", "step");
      } else {
        dot.removeAttribute("aria-current");
      }
    });

    var percent = Math.round(((index + 1) / slides.length) * 100);
    progressBar.style.width = percent + "%";
    progressWrap.setAttribute("aria-valuenow", String(percent));

    var isLast = index === slides.length - 1;
    backBtn.hidden = index === 0;
    nextBtn.hidden = isLast;
    skipLink.hidden = isLast;

    // If the focused button just disappeared, move focus somewhere sensible.
    var focused = document.activeElement;
    if (focused && focused !== document.body && focused.closest("[hidden]")) {
      var target = slides[index].querySelector("[data-final-cta]") ||
        slides[index].querySelector(".onboarding-title");
      if (target) target.focus({ preventScroll: true });
    }
  }

  backBtn.addEventListener("click", function () { go(current - 1); });
  nextBtn.addEventListener("click", function () { go(current + 1); });

  // Keyboard: left/right arrows.
  document.addEventListener("keydown", function (event) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    var tag = (event.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if (event.key === "ArrowRight") {
      go(current + 1);
    } else if (event.key === "ArrowLeft") {
      go(current - 1);
    }
  });

  // Touch: swipe left/right on the slides.
  var startX = null;
  var startY = null;
  viewport.addEventListener("touchstart", function (event) {
    startX = event.changedTouches[0].clientX;
    startY = event.changedTouches[0].clientY;
  }, { passive: true });
  viewport.addEventListener("touchend", function (event) {
    if (startX === null) return;
    var dx = event.changedTouches[0].clientX - startX;
    var dy = event.changedTouches[0].clientY - startY;
    startX = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
      go(dx < 0 ? current + 1 : current - 1);
    }
  }, { passive: true });

  go(0);
})();
