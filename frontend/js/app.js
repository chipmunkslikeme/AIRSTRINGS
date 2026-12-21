/* Frontend bootstrap and modular view router (Phases 1-4).
 *
 * Instrument backend subprocess integration belongs to Phase 5.
 */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.state = AirStrings.state || {};
  const routes = new Map();
  let currentRoute = null;
  let routeCleanups = [];

  function createRouter(container, shellEl) {
    function register(name, renderer) {
      if (typeof name !== "string" || !name.trim()) {
        throw new Error("Route name must be a non-empty string.");
      }
      if (typeof renderer !== "function") {
        throw new Error(`Renderer for route '${name}' must be a function.`);
      }
      routes.set(name, renderer);
    }

    function navigate(name, params) {
      const renderer = routes.get(name);
      if (!renderer) {
        throw new Error(`Unknown route '${name}'.`);
      }

      // Clean up timers/listeners from the previous screen (e.g., neon flicker).
      routeCleanups.forEach((fn) => {
        try {
          fn();
        } catch (_) {}
      });
      routeCleanups = [];

      currentRoute = name;
      shellEl.setAttribute("data-active-route", name);
      container.innerHTML = "";
      const node = renderer({
        params: params || {},
        state: AirStrings.state,
        registerCleanup: (fn) => {
          if (typeof fn === "function") {
            routeCleanups.push(fn);
          }
        },
      });
      if (node) {
        container.appendChild(node);
      }
      container.scrollTop = 0;
      updateDiagnosticsState();
    }

    return {
      register,
      navigate,
      getCurrentRoute: () => currentRoute,
      listRoutes: () => Array.from(routes.keys()),
    };
  }

  function updateDiagnosticsState(extra) {
    const activeTheme = AirStrings.themeEngine.getActiveTheme();
    global.__airstringsShellState = Object.assign(
      {
        bridgeReady: AirStrings.bridge.isAvailable(),
        route: currentRoute,
        themeId: activeTheme ? activeTheme.id : null,
        themeCount: (AirStrings.state.themes || []).length,
        appliedTokenCount: AirStrings.themeEngine.getAppliedKeys().length,
        lowPowerMode: AirStrings.themeEngine.getLowPowerMode(),
        signedIn: Boolean(AirStrings.state.session),
        isGuest: Boolean(AirStrings.state.session && AirStrings.state.session.is_guest),
      },
      extra || {}
    );
  }

  async function bootstrap() {
    const shellEl = document.getElementById("app");
    const screenRoot = document.getElementById("screen-root");
    AirStrings.router = createRouter(screenRoot, shellEl);

    AirStrings.router.register("welcome", AirStrings.screens.welcome);
    AirStrings.router.register("auth", AirStrings.screens.auth);
    AirStrings.router.register("theme-select", AirStrings.screens.themeSelect);
    AirStrings.router.register("wip-notice", AirStrings.screens.wipNotice);
    AirStrings.router.register("main-menu", AirStrings.screens.mainMenu);
    AirStrings.router.register("create-placeholder", AirStrings.screens.createPlaceholder);
    AirStrings.router.register("my-strings", AirStrings.screens.myStrings);
    AirStrings.router.register("settings", AirStrings.screens.settings);
    AirStrings.router.register("profile", AirStrings.screens.profile);

    try {
      const data = await AirStrings.bridge.getBootstrap();
      AirStrings.state = data;
      if (data.active_theme) {
        AirStrings.themeEngine.applyTheme(data.active_theme);
      }
      AirStrings.themeEngine.setLowPowerMode(
        Boolean(data.preferences && data.preferences.low_power_mode)
      );
      AirStrings.router.navigate("welcome");
    } catch (err) {
      updateDiagnosticsState({ error: err.message });
      const fallback = document.createElement("section");
      fallback.className = "surface-card";
      const title = document.createElement("h1");
      title.className = "shell-heading";
      title.textContent = "AIRSTRINGS Startup Error";
      const msg = document.createElement("p");
      msg.className = "shell-muted shell-mono";
      msg.textContent = err.message;
      fallback.appendChild(title);
      fallback.appendChild(msg);
      screenRoot.innerHTML = "";
      screenRoot.appendChild(fallback);
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})(window);
