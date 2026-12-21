/* Dynamic CSS-variable theme engine fed by AppAPI theme manifests. */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  const appliedKeys = new Set();
  let activeTheme = null;
  let lowPowerMode = false;

  function applyTheme(manifest) {
    const root = global.document.documentElement;
    if (!manifest || typeof manifest !== "object") {
      return null;
    }

    // Clear previous theme variables so themes never leak stale keys.
    appliedKeys.forEach((key) => root.style.removeProperty(key));
    appliedKeys.clear();

    const cssVars = manifest.css_variables || {};
    Object.keys(cssVars).forEach((name) => {
      root.style.setProperty(name, String(cssVars[name]));
      appliedKeys.add(name);
    });

    root.setAttribute("data-theme-id", manifest.id || "");
    activeTheme = manifest;
    return activeTheme;
  }

  function setLowPowerMode(enabled) {
    lowPowerMode = Boolean(enabled);
    const root = global.document.documentElement;
    root.setAttribute("data-low-power", lowPowerMode ? "true" : "false");
    return lowPowerMode;
  }

  function clearTheme() {
    const root = global.document.documentElement;
    appliedKeys.forEach((key) => root.style.removeProperty(key));
    appliedKeys.clear();
    root.removeAttribute("data-theme-id");
    activeTheme = null;
  }

  AirStrings.themeEngine = {
    applyTheme,
    clearTheme,
    setLowPowerMode,
    getActiveTheme: () => activeTheme,
    getLowPowerMode: () => lowPowerMode,
    getAppliedKeys: () => Array.from(appliedKeys),
  };
})(window);
