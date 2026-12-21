/* Screen 5 — Main Menu with Broken Neon AIRSTRINGS sign & companion views.
 *
 * The final Create New String screen design and subprocess launch belong to
 * Phase 5 and are intentionally NOT invented here.
 */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.screens = AirStrings.screens || {};

  function buildTopBar() {
    const bar = document.createElement("div");
    bar.className = "menu-topbar";

    const theme = AirStrings.themeEngine.getActiveTheme();
    const themeChip = document.createElement("span");
    themeChip.className = "menu-chip";
    themeChip.innerHTML =
      '<span class="menu-chip__dot" aria-hidden="true"></span>' +
      `<span>${theme ? theme.name : "Theme"}</span>`;

    const right = document.createElement("div");
    right.className = "control-row";

    const session = AirStrings.state.session;
    const accountBtn = document.createElement("button");
    accountBtn.type = "button";
    accountBtn.className = "menu-chip";
    accountBtn.style.cursor = "pointer";
    accountBtn.setAttribute("data-nav", "profile-top");
    accountBtn.textContent = session
      ? `${session.display_name}${session.is_guest ? " (Guest)" : ""}`
      : "Account";
    accountBtn.addEventListener("click", () => AirStrings.router.navigate("profile"));

    right.appendChild(accountBtn);
    bar.appendChild(themeChip);
    bar.appendChild(right);
    return bar;
  }

  AirStrings.screens.mainMenu = function renderMainMenu({ registerCleanup }) {
    const view = document.createElement("div");
    view.className = "menu-stage";
    view.appendChild(buildTopBar());

    const hero = document.createElement("section");
    hero.className = "menu-hero";

    const logo = AirStrings.components.createBrokenNeonLogo("AIRSTRINGS");
    hero.appendChild(logo.element);
    if (typeof registerCleanup === "function") {
      registerCleanup(() => logo.stop());
    }

    const tagline = document.createElement("p");
    tagline.className = "menu-tagline";
    tagline.textContent = "Draw virtual strings in mid-air. Pluck light into sound.";
    hero.appendChild(tagline);

    const grid = document.createElement("div");
    grid.className = "menu-grid";

    const createCard = document.createElement("button");
    createCard.type = "button";
    createCard.className = "menu-card menu-card--primary";
    createCard.setAttribute("data-menu-action", "create-string");
    createCard.innerHTML =
      '<div>' +
      '  <div class="menu-card__kicker">Instrument</div>' +
      '  <div class="menu-card__title">Create New String</div>' +
      '  <p class="menu-card__desc" style="margin-top:10px;">Enter the webcam instrument session to draw and pluck strings with hand tracking.</p>' +
      '</div>' +
      '<div class="menu-card__arrow">Launch in Phase 5 \u2192</div>';
    createCard.addEventListener("click", () =>
      AirStrings.router.navigate("create-placeholder")
    );

    const myStringsCard = document.createElement("button");
    myStringsCard.type = "button";
    myStringsCard.className = "menu-card";
    myStringsCard.setAttribute("data-menu-action", "my-strings");
    myStringsCard.innerHTML =
      '<div>' +
      '  <div class="menu-card__kicker">Library</div>' +
      '  <div class="menu-card__title">My Arrangements</div>' +
      '  <p class="menu-card__desc" style="margin-top:6px;">Browse, rename, duplicate, or manage your saved string arrangements.</p>' +
      '</div>' +
      '<div class="menu-card__arrow">Open Library \u2192</div>';
    myStringsCard.addEventListener("click", () =>
      AirStrings.router.navigate("my-strings")
    );

    const settingsCard = document.createElement("button");
    settingsCard.type = "button";
    settingsCard.className = "menu-card";
    settingsCard.setAttribute("data-menu-action", "settings");
    settingsCard.innerHTML =
      '<div>' +
      '  <div class="menu-card__kicker">Preferences</div>' +
      '  <div class="menu-card__title">Settings</div>' +
      '  <p class="menu-card__desc" style="margin-top:6px;">Switch themes, toggle Low-Power Mode, and adjust desktop preferences.</p>' +
      '</div>' +
      '<div class="menu-card__arrow">Configure \u2192</div>';
    settingsCard.addEventListener("click", () =>
      AirStrings.router.navigate("settings")
    );

    grid.appendChild(createCard);
    grid.appendChild(myStringsCard);
    grid.appendChild(settingsCard);

    const bottomRow = document.createElement("div");
    bottomRow.className = "menu-row";

    const profileCard = document.createElement("button");
    profileCard.type = "button";
    profileCard.className = "menu-card";
    profileCard.setAttribute("data-menu-action", "profile");
    const session = AirStrings.state.session;
    profileCard.innerHTML =
      '<div>' +
      '  <div class="menu-card__kicker">Account / Profile</div>' +
      `  <div class="menu-card__title">${session ? session.display_name : "No Session"}</div>` +
      `  <p class="menu-card__desc" style="margin-top:6px;">${
        session
          ? session.is_guest
            ? "Guest session active. Activity history clears automatically after 7 days."
            : "Device-local account active. Saved strings stay on this computer."
          : "Sign in, create a local account, or continue as a guest."
      }</p>` +
      '</div>' +
      '<div class="menu-card__arrow">Manage Account \u2192</div>';
    profileCard.addEventListener("click", () =>
      AirStrings.router.navigate("profile")
    );

    const feedbackCard = document.createElement("button");
    feedbackCard.type = "button";
    feedbackCard.className = "menu-card";
    feedbackCard.setAttribute("data-menu-action", "feedback");
    feedbackCard.innerHTML =
      '<div>' +
      '  <div class="menu-card__kicker">Status</div>' +
      '  <div class="menu-card__title">Work in Progress</div>' +
      '  <p class="menu-card__desc" style="margin-top:6px;">Share bugs, ideas, or feedback through GitHub Issues or copyable reports.</p>' +
      '</div>' +
      '<div class="menu-card__arrow">Send Feedback \u2192</div>';
    feedbackCard.addEventListener("click", () =>
      AirStrings.router.navigate("wip-notice")
    );

    bottomRow.appendChild(profileCard);
    bottomRow.appendChild(feedbackCard);

    view.appendChild(hero);
    view.appendChild(grid);
    view.appendChild(bottomRow);
    return view;
  };

  function makeSubView(titleText, subtitleText, bodyNode) {
    const view = document.createElement("div");
    view.className = "onboarding-view";

    const panel = document.createElement("section");
    panel.className = "panel";

    const heading = document.createElement("div");
    heading.className = "panel-heading";
    const title = document.createElement("h1");
    title.className = "panel-title";
    title.textContent = titleText;
    const sub = document.createElement("p");
    sub.className = "panel-subtitle";
    sub.textContent = subtitleText;
    heading.appendChild(title);
    heading.appendChild(sub);

    const footer = document.createElement("div");
    footer.className = "panel-footer";
    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "btn-secondary";
    backBtn.setAttribute("data-action", "back-main-menu");
    backBtn.textContent = "\u2190 Back to Main Menu";
    backBtn.addEventListener("click", () => AirStrings.router.navigate("main-menu"));
    footer.appendChild(backBtn);

    panel.appendChild(heading);
    if (bodyNode) {
      panel.appendChild(bodyNode);
    }
    panel.appendChild(footer);
    view.appendChild(panel);
    return view;
  }

  AirStrings.screens.createPlaceholder = function renderCreatePlaceholder() {
    const note = document.createElement("div");
    note.className = "disclosure-banner";
    note.innerHTML =
      "<strong>Phase 5 Integration Pending:</strong> The final Create New String screen design and isolated subprocess handoff to the existing Python backend (webcam, MediaPipe hand tracking, pluck detection, and audio engine) are intentionally deferred until Phase 5 approval.";
    return makeSubView(
      "Create New String",
      "Placeholder route reserved for the existing AIRSTRINGS instrument backend.",
      note
    );
  };

  AirStrings.screens.myStrings = function renderMyStrings() {
    const container = document.createElement("div");
    container.className = "arrangement-list";

    const status = document.createElement("p");
    status.className = "shell-muted";
    status.textContent = "Loading saved arrangements...";
    container.appendChild(status);

    async function load() {
      container.innerHTML = "";
      if (!AirStrings.state.session) {
        const msg = document.createElement("div");
        msg.className = "disclosure-banner";
        msg.textContent = "Choose an account or Guest session first to view saved arrangements.";
        container.appendChild(msg);
        return;
      }
      try {
        const res = await AirStrings.bridge.listArrangements();
        if (!res || !res.ok) {
          const err = document.createElement("div");
          err.className = "form-error";
          err.textContent = (res && res.error) || "Could not load arrangements.";
          container.appendChild(err);
          return;
        }
        const items = res.arrangements || [];
        if (!items.length) {
          const empty = document.createElement("div");
          empty.className = "disclosure-banner";
          empty.textContent =
            "No saved string arrangements yet. Saving arrangements from the live instrument will be connected in Phase 5.";
          container.appendChild(empty);
          return;
        }
        items.forEach((arr) => {
          const row = document.createElement("div");
          row.className = "arrangement-item";

          const meta = document.createElement("div");
          const name = document.createElement("div");
          name.style.fontWeight = "700";
          name.textContent = arr.name;
          const info = document.createElement("div");
          info.className = "shell-muted shell-mono";
          info.textContent = `${arr.string_count} strings`;
          const swatches = document.createElement("div");
          swatches.className = "arrangement-swatches";
          (arr.strings || []).slice(0, 8).forEach((s) => {
            const dot = document.createElement("span");
            dot.className = "arrangement-swatch";
            dot.style.backgroundColor = s.color_hex || "#ff3b93";
            swatches.appendChild(dot);
          });
          meta.appendChild(name);
          meta.appendChild(info);
          meta.appendChild(swatches);

          const actions = document.createElement("div");
          actions.className = "control-row";

          const dupBtn = document.createElement("button");
          dupBtn.type = "button";
          dupBtn.className = "btn-secondary";
          dupBtn.textContent = "Duplicate";
          dupBtn.addEventListener("click", async () => {
            await AirStrings.bridge.duplicateArrangement(arr.id);
            load();
          });

          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "btn-ghost";
          delBtn.textContent = "Delete";
          delBtn.addEventListener("click", async () => {
            await AirStrings.bridge.deleteArrangement(arr.id);
            load();
          });

          actions.appendChild(dupBtn);
          actions.appendChild(delBtn);
          row.appendChild(meta);
          row.appendChild(actions);
          container.appendChild(row);
        });
      } catch (err) {
        const box = document.createElement("div");
        box.className = "form-error";
        box.textContent = err.message;
        container.appendChild(box);
      }
    }

    load();
    return makeSubView(
      "My Arrangements",
      "Saved string arrangements are stored separately from 7-day temporary guest history.",
      container
    );
  };

  AirStrings.screens.settings = function renderSettings() {
    const wrap = document.createElement("div");
    wrap.style.display = "flex";
    wrap.style.flexDirection = "column";
    wrap.style.gap = "14px";

    const themeBar = document.createElement("div");
    themeBar.className = "toggle-bar";
    const activeTheme = AirStrings.themeEngine.getActiveTheme();
    const themeMeta = document.createElement("div");
    themeMeta.innerHTML =
      '<div style="font-weight:600;font-size:0.94rem;">Appearance Theme</div>' +
      `<div class="shell-muted" style="font-size:0.84rem;">Active: ${activeTheme ? activeTheme.name : "None"}</div>`;
    const themeBtn = document.createElement("button");
    themeBtn.type = "button";
    themeBtn.className = "btn-primary";
    themeBtn.textContent = "Change Theme";
    themeBtn.addEventListener("click", () => AirStrings.router.navigate("theme-select"));
    themeBar.appendChild(themeMeta);
    themeBar.appendChild(themeBtn);

    const powerBar = document.createElement("div");
    powerBar.className = "toggle-bar";
    const powerMeta = document.createElement("div");
    powerMeta.innerHTML =
      '<div style="font-weight:600;font-size:0.94rem;">Low-Power Mode</div>' +
      '<div class="shell-muted" style="font-size:0.84rem;">Pauses neon flicker and reduces motion for integrated graphics.</div>';
    const powerLabel = document.createElement("label");
    powerLabel.className = "toggle-switch";
    const powerInput = document.createElement("input");
    powerInput.type = "checkbox";
    powerInput.checked = AirStrings.themeEngine.getLowPowerMode();
    const powerText = document.createElement("span");
    powerText.textContent = powerInput.checked ? "On" : "Off";
    powerInput.addEventListener("change", async () => {
      const enabled = powerInput.checked;
      powerText.textContent = enabled ? "On" : "Off";
      AirStrings.themeEngine.setLowPowerMode(enabled);
      try {
        const res = await AirStrings.bridge.setLowPowerMode(enabled);
        if (res && res.ok) {
          AirStrings.state.preferences = res.preferences;
        }
      } catch (_) {}
    });
    powerLabel.appendChild(powerInput);
    powerLabel.appendChild(powerText);
    powerBar.appendChild(powerMeta);
    powerBar.appendChild(powerLabel);

    wrap.appendChild(themeBar);
    wrap.appendChild(powerBar);
    return makeSubView(
      "Settings",
      "Changes apply immediately across the interface and persist per account or guest session.",
      wrap
    );
  };

  AirStrings.screens.profile = function renderProfile() {
    const wrap = document.createElement("div");
    wrap.style.display = "flex";
    wrap.style.flexDirection = "column";
    wrap.style.gap = "16px";

    const session = AirStrings.state.session;
    const grid = document.createElement("dl");
    grid.className = "status-grid";

    const rows = session
      ? [
          ["Display name", session.display_name],
          ["Session type", session.is_guest ? "Guest" : "Local Account"],
          ["Storage scope", session.storage_scope],
          [
            "Username",
            session.account ? session.account.username : "N/A (guest)",
          ],
        ]
      : [["Status", "Not signed in"]];

    rows.forEach(([label, val]) => {
      const dt = document.createElement("dt");
      dt.className = "status-label";
      dt.textContent = label;
      const dd = document.createElement("dd");
      dd.className = "status-value shell-mono";
      dd.textContent = val;
      grid.appendChild(dt);
      grid.appendChild(dd);
    });
    wrap.appendChild(grid);

    if (session && session.disclosure) {
      const disc = document.createElement("div");
      disc.className = "disclosure-banner";
      disc.textContent = session.disclosure;
      wrap.appendChild(disc);
    }

    const actions = document.createElement("div");
    actions.className = "control-row";

    const switchBtn = document.createElement("button");
    switchBtn.type = "button";
    switchBtn.className = "btn-secondary";
    switchBtn.textContent = session ? "Switch Account" : "Sign In / Guest";
    switchBtn.addEventListener("click", () => AirStrings.router.navigate("auth"));
    actions.appendChild(switchBtn);

    if (session) {
      const outBtn = document.createElement("button");
      outBtn.type = "button";
      outBtn.className = "btn-ghost";
      outBtn.textContent = "Sign Out";
      outBtn.addEventListener("click", async () => {
        await AirStrings.bridge.signOut();
        AirStrings.state.session = null;
        AirStrings.router.navigate("auth");
      });
      actions.appendChild(outBtn);
    }
    wrap.appendChild(actions);

    return makeSubView(
      "Account / Profile",
      "Manage your current local session or switch between accounts and Guest mode.",
      wrap
    );
  };
})(window);
