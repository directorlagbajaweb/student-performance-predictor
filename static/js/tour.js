/* First-login dashboard tour (Driver.js).
 *
 * Config comes from <script id="tour-config" type="application/json"> (see
 * templates/partials/tour.html): { role, autostart, completeUrl, csrfToken }.
 * Stops point at [data-tour="..."] elements; stops whose element isn't on the
 * page are skipped. Add #tour to the dashboard URL to replay the tour.
 */
(function () {
  "use strict";

  var configEl = document.getElementById("tour-config");
  if (!configEl || !window.driver || !window.driver.js) return;
  var config = JSON.parse(configEl.textContent);

  var STEPS = {
    student: [
      ["prediction", "Your prediction", "This is your predicted final score and category."],
      ["bands", "Categories", "Here's what each category means."],
      ["risks", "Areas to improve", "These are the things pulling your score down, with tips."],
      ["strengths", "Your strengths", "Keep doing these."],
      ["history-chart", "Score history", "Track how your prediction changes over time."],
      ["comparison-chart", "You vs class average", "See how you compare with other students."],
      ["update-details", "Update your details", "Update your details anytime for a fresh prediction."]
    ],
    lecturer: [
      ["summary", "Summary", "A quick count of students in each category."],
      ["category-chart", "Category breakdown", "The category breakdown at a glance."],
      ["filters", "Filters", "Filter by department, level or category, or search by name or matric number."],
      ["students-table", "Students", "At Risk and Fail students are listed first."],
      ["view-button", "View a student", "Open a student to update test scores or enter final results."]
    ]
  };

  var running = false;

  function buildSteps() {
    return (STEPS[config.role] || [])
      .map(function (stop) {
        var element = document.querySelector('[data-tour="' + stop[0] + '"]');
        if (!element) return null;
        return { element: element, popover: { title: stop[1], description: stop[2] } };
      })
      .filter(Boolean);
  }

  function markSeen() {
    fetch(config.completeUrl, {
      method: "POST",
      headers: { "X-CSRFToken": config.csrfToken, "X-Requested-With": "XMLHttpRequest" },
      credentials: "same-origin",
      keepalive: true
    }).catch(function () { /* not critical: the tour will simply show again */ });
  }

  function startTour() {
    if (running) return;
    var steps = buildSteps();
    if (!steps.length) return;
    running = true;

    var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var tour = window.driver.js.driver({
      steps: steps,
      animate: !reducedMotion,
      smoothScroll: !reducedMotion,
      showProgress: steps.length > 1,
      progressText: "{{current}} of {{total}}",
      nextBtnText: "Next",
      prevBtnText: "Back",
      doneBtnText: "Done",
      popoverClass: "app-tour",
      overlayOpacity: 0.55,
      stagePadding: 6,
      stageRadius: 10,
      // Runs when the tour is finished (Done), closed (X, Esc) or the overlay is clicked.
      // Driver.js 1.3.1 doesn't reliably call onDestroyed, so we use this hook
      // and end the tour ourselves.
      onDestroyStarted: function () {
        running = false;
        markSeen();
        tour.destroy();
      }
    });
    tour.drive();
  }

  function startFromHash() {
    if (window.location.hash === "#tour") {
      history.replaceState(null, "", window.location.pathname + window.location.search);
      startTour();
    }
  }

  window.addEventListener("hashchange", startFromHash);

  function init() {
    if (window.location.hash === "#tour") {
      startFromHash();
    } else if (config.autostart) {
      startTour();
    }
  }

  // Wait for charts and layout to settle so the spotlight lands in the right place.
  if (document.readyState === "complete") {
    setTimeout(init, 300);
  } else {
    window.addEventListener("load", function () { setTimeout(init, 300); });
  }
})();
