/* Screen 1 — Welcome Screen. */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.screens = AirStrings.screens || {};

  function buildDecorativeStrings() {
    const wrap = document.createElement("div");
    wrap.className = "welcome-strings";
    wrap.setAttribute("aria-hidden", "true");
    wrap.innerHTML = [
      '<svg viewBox="0 0 920 460" preserveAspectRatio="none">',
      '  <path class="welcome-string-line" d="M -20 340 Q 420 265 940 165" fill="none" stroke="rgba(255,214,234,0.38)" stroke-width="1.6" />',
      '  <path class="welcome-string-line" d="M -20 375 Q 460 315 940 230" fill="none" stroke="rgba(18,12,17,0.48)" stroke-width="2.2" />',
      '  <path class="welcome-string-line" d="M -20 120 Q 510 210 940 90" fill="none" stroke="rgba(255,240,247,0.28)" stroke-width="1.3" />',
      '  <path class="welcome-string-line" d="M -20 420 Q 470 350 940 310" fill="none" stroke="rgba(255,143,193,0.46)" stroke-width="1.8" />',
      '  <circle cx="742" cy="198" r="5" fill="#fff5fa" opacity="0.85" />',
      '  <circle cx="660" cy="272" r="4" fill="#120c11" opacity="0.7" />',
      "</svg>",
    ].join("");
    return wrap;
  }

  AirStrings.screens.welcome = function renderWelcome({ state }) {
    const view = document.createElement("div");
    view.className = "onboarding-view";

    const header = document.createElement("div");
    header.className = "step-header";
    header.innerHTML =
      '<span class="step-badge">Step 01 of 04</span>' +
      '<div class="step-dots" aria-hidden="true">' +
      '  <span class="step-dot step-dot--active"></span>' +
      '  <span class="step-dot"></span>' +
      '  <span class="step-dot"></span>' +
      '  <span class="step-dot"></span>' +
      "</div>";

    const stage = document.createElement("section");
    stage.className = "welcome-stage";
    stage.appendChild(buildDecorativeStrings());

    const content = document.createElement("div");
    content.className = "welcome-content";

    const eyebrow = document.createElement("span");
    eyebrow.className = "welcome-eyebrow";
    eyebrow.textContent = "Virtual Hand-Tracked Instrument";

    const title = document.createElement("h1");
    title.className = "welcome-title";
    title.textContent = "Welcome to ";
    const brand = document.createElement("span");
    brand.className = "welcome-brand-line";
    brand.textContent = state && state.app ? state.app.name : "AIRSTRINGS";
    title.appendChild(brand);

    const subtitle = document.createElement("p");
    subtitle.className = "welcome-subtitle";
    subtitle.textContent = "Where you can draw and play your own strings.";

    const actions = document.createElement("div");
    actions.className = "welcome-actions";

    const nextBtn = document.createElement("button");
    nextBtn.type = "button";
    nextBtn.className = "btn-primary";
    nextBtn.setAttribute("data-action", "welcome-next");
    nextBtn.innerHTML = 'Next <span aria-hidden="true">\u2192</span>';
    nextBtn.addEventListener("click", () => {
      AirStrings.router.navigate("auth");
    });

    actions.appendChild(nextBtn);
    content.appendChild(eyebrow);
    content.appendChild(title);
    content.appendChild(subtitle);
    content.appendChild(actions);
    stage.appendChild(content);

    view.appendChild(header);
    view.appendChild(stage);
    return view;
  };
})(window);
