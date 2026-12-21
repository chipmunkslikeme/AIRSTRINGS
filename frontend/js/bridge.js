/* Safe wrapper around window.pywebview.api with readiness handling. */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});

  function getRawApi() {
    if (global.pywebview && global.pywebview.api) {
      return global.pywebview.api;
    }
    return null;
  }

  function waitForBridge(timeoutMs) {
    const limit = typeof timeoutMs === "number" ? timeoutMs : 8000;
    const existing = getRawApi();
    if (existing) {
      return Promise.resolve(existing);
    }

    return new Promise((resolve, reject) => {
      let settled = false;
      const timer = setTimeout(() => {
        if (!settled) {
          settled = true;
          reject(new Error("Timed out waiting for pywebview API bridge."));
        }
      }, limit);

      function onReady() {
        if (settled) {
          return;
        }
        const api = getRawApi();
        if (api) {
          settled = true;
          clearTimeout(timer);
          resolve(api);
        }
      }

      global.addEventListener("pywebviewready", onReady, { once: true });
    });
  }

  async function call(methodName, ...args) {
    const api = await waitForBridge();
    if (typeof api[methodName] !== "function") {
      throw new Error(`Bridge method '${methodName}' is not available.`);
    }
    return api[methodName](...args);
  }

  AirStrings.bridge = {
    isAvailable: () => Boolean(getRawApi()),
    waitForReady: waitForBridge,
    call,
    healthCheck: () => call("health_check"),
    getBootstrap: () => call("get_bootstrap"),
    listThemes: () => call("list_themes"),
    setTheme: (themeId) => call("set_theme", themeId),
    setLowPowerMode: (enabled) => call("set_low_power_mode", Boolean(enabled)),
    signUp: (username, password, displayName = "", email = "") =>
      call("sign_up", username, password, displayName, email),
    signIn: (identifier, password) => call("sign_in", identifier, password),
    continueAsGuest: () => call("continue_as_guest"),
    signOut: () => call("sign_out"),
    listArrangements: () => call("list_arrangements"),
    renameArrangement: (id, newName) => call("rename_arrangement", id, newName),
    duplicateArrangement: (id, newName = null) =>
      call("duplicate_arrangement", id, newName),
    deleteArrangement: (id) => call("delete_arrangement", id),
    prepareFeedback: (category, title, message, includeSystemInfo = true, screen = null) =>
      call("prepare_feedback", category, title, message, includeSystemInfo, screen),
    openFeedbackIssue: (category, title, message, includeSystemInfo = true, screen = null) =>
      call("open_feedback_issue", category, title, message, includeSystemInfo, screen),
  };
})(window);
