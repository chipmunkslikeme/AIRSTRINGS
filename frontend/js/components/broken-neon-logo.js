/* Isolated Broken Neon Sign logo controller (per-letter irregular flicker).
 *
 * Lightweight DOM class toggles only — no canvas, WebGL, or blur filters.
 * Automatically pauses when detached, hidden, or when Low-Power Mode is active.
 */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.components = AirStrings.components || {};

  function randomBetween(min, max) {
    return min + Math.random() * (max - min);
  }

  function createBrokenNeonLogo(text) {
    const label = text || "AIRSTRINGS";
    const container = document.createElement("div");
    container.className = "neon-sign";
    container.setAttribute("role", "img");
    container.setAttribute("aria-label", label);

    const letters = [];
    // Slight physical bend on one tube enhances the broken-sign feel.
    const crackedIndex = Math.min(4, label.length - 1);

    for (let i = 0; i < label.length; i += 1) {
      const span = document.createElement("span");
      span.className = i === crackedIndex ? "neon-letter neon-letter--cracked" : "neon-letter";
      span.setAttribute("aria-hidden", "true");
      span.textContent = label[i];
      container.appendChild(span);
      letters.push(span);
    }

    const timers = new Set();
    let running = false;

    function clearTimers() {
      timers.forEach((id) => clearTimeout(id));
      timers.clear();
    }

    function resetLetters() {
      letters.forEach((el) => {
        el.classList.remove("neon-letter--dim", "neon-letter--dead", "neon-letter--surge");
      });
    }

    function schedule(fn, delayMs) {
      const id = setTimeout(() => {
        timers.delete(id);
        if (running) {
          fn();
        }
      }, delayMs);
      timers.add(id);
    }

    function shouldAnimate() {
      if (document.hidden) {
        return false;
      }
      if (AirStrings.themeEngine && AirStrings.themeEngine.getLowPowerMode()) {
        return false;
      }
      if (
        global.matchMedia &&
        global.matchMedia("(prefers-reduced-motion: reduce)").matches
      ) {
        return false;
      }
      return true;
    }

    function runLetterLoop(el, index) {
      if (!shouldAnimate()) {
        resetLetters();
        schedule(() => runLetterLoop(el, index), 1200);
        return;
      }

      // Bias two letters to misbehave slightly more often like worn gas tubes.
      const isFaultyTube = index === 2 || index === 4 || index === 7;
      const roll = Math.random();

      if (roll < (isFaultyTube ? 0.24 : 0.08)) {
        // Brief buzz sequence (dim / dead / snap back).
        el.classList.add(Math.random() < 0.55 ? "neon-letter--dead" : "neon-letter--dim");
        schedule(() => {
          el.classList.remove("neon-letter--dead", "neon-letter--dim");
          el.classList.add("neon-letter--surge");
          schedule(() => {
            el.classList.remove("neon-letter--surge");
            if (Math.random() < 0.45) {
              el.classList.add("neon-letter--dead");
              schedule(() => {
                el.classList.remove("neon-letter--dead");
                schedule(() => runLetterLoop(el, index), randomBetween(900, 3400));
              }, randomBetween(55, 160));
            } else {
              schedule(() => runLetterLoop(el, index), randomBetween(1100, 4200));
            }
          }, randomBetween(50, 120));
        }, randomBetween(60, 210));
      } else if (roll < (isFaultyTube ? 0.42 : 0.18)) {
        // Occasional soft dimming sag.
        el.classList.add("neon-letter--dim");
        schedule(() => {
          el.classList.remove("neon-letter--dim");
          schedule(() => runLetterLoop(el, index), randomBetween(1200, 4600));
        }, randomBetween(180, 750));
      } else {
        schedule(() => runLetterLoop(el, index), randomBetween(1400, 4800));
      }
    }

    function start() {
      if (running) {
        return;
      }
      running = true;
      letters.forEach((el, index) => {
        schedule(() => runLetterLoop(el, index), randomBetween(200, 1800));
      });
    }

    function stop() {
      running = false;
      clearTimers();
      resetLetters();
    }

    start();
    return { element: container, start, stop, letters };
  }

  AirStrings.components.createBrokenNeonLogo = createBrokenNeonLogo;
})(window);
