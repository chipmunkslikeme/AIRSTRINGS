/* Screen 3 — Modular Theme Selection (loaded dynamically from ThemeRegistry). */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.screens = AirStrings.screens || {};

  function buildStepHeader() {
    const header = document.createElement("div");
    header.className = "step-header";
    header.innerHTML =
      '<span class="step-badge">Step 03 of 04</span>' +
      '<div class="step-dots" aria-hidden="true">' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--active"></span>' +
      '  <span class="step-dot"></span>' +
      "</div>";
    return header;
  }

  function createThemeCard(manifest, isSelected, onSelect) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = isSelected ? "theme-card theme-card--selected" : "theme-card";
    card.setAttribute("data-theme-option", manifest.id);
    card.setAttribute("aria-pressed", isSelected ? "true" : "false");

    const surfaces = (manifest.tokens && manifest.tokens.surfaces) || {};
    const accents = (manifest.tokens && manifest.tokens.accents) || {};
    const typography = (manifest.tokens && manifest.tokens.typography) || {};

    const preview = document.createElement("div");
    preview.className = "theme-preview";
    preview.style.backgroundColor = surfaces.background || "#111111";
    if (surfaces.background_gradient) {
      preview.style.backgroundImage = surfaces.background_gradient;
    }

    const chip = document.createElement("span");
    chip.className = "theme-preview__chip";
    chip.style.backgroundColor = surfaces.surface || "#141418";
    chip.style.color = typography.text_primary || "#ffffff";
    chip.textContent = "Aa";

    const swatches = document.createElement("div");
    swatches.className = "theme-swatches";
    [surfaces.background, surfaces.surface, accents.primary, accents.highlight]
      .filter(Boolean)
      .forEach((hex) => {
        const dot = document.createElement("span");
        dot.className = "theme-swatch";
        dot.style.backgroundColor = hex;
        swatches.appendChild(dot);
      });

    preview.appendChild(chip);
    preview.appendChild(swatches);

    const titleRow = document.createElement("div");
    titleRow.className = "theme-card__title-row";

    const name = document.createElement("span");
    name.className = "theme-card__name";
    name.textContent = manifest.name;

    titleRow.appendChild(name);
    if (manifest.is_draft) {
      const pill = document.createElement("span");
      pill.className = "theme-pill";
      pill.textContent = "Draft";
      titleRow.appendChild(pill);
    }

    const desc = document.createElement("p");
    desc.className = "theme-card__desc";
    desc.textContent = manifest.description || "Modular AIRSTRINGS theme manifest.";

    card.appendChild(preview);
    card.appendChild(titleRow);
    card.appendChild(desc);

    card.addEventListener("click", () => onSelect(manifest));
    return card;
  }

  AirStrings.screens.themeSelect = function renderThemeSelect() {
    const view = document.createElement("div");
    view.className = "onboarding-view";
    view.appendChild(buildStepHeader());

    const panel = document.createElement("section");
    panel.className = "panel";

    const heading = document.createElement("div");
    heading.className = "panel-heading";
    heading.innerHTML =
      '<h1 class="panel-title">Select your look</h1>' +
      '<p class="panel-subtitle">Preview themes live. The theme system is modular—additional final themes can be dropped in later without rebuilding the app.</p>';
    panel.appendChild(heading);

    const statusArea = document.createElement("div");
    const themeGrid = document.createElement("div");
    themeGrid.className = "theme-grid";

    const activeTheme = AirStrings.themeEngine.getActiveTheme();
    let selectedId = activeTheme ? activeTheme.id : null;
    let lowPower = AirStrings.themeEngine.getLowPowerMode();
    let themes = AirStrings.state.themes || [];

    function showError(msg) {
      statusArea.innerHTML = "";
      if (!msg) {
        return;
      }
      const box = document.createElement("div");
      box.className = "form-error";
      box.setAttribute("role", "alert");
      box.textContent = msg;
      statusArea.appendChild(box);
    }

    function renderGrid() {
      themeGrid.innerHTML = "";
      if (!themes.length) {
        const empty = document.createElement("p");
        empty.className = "shell-muted";
        empty.textContent = "No theme manifests were found.";
        themeGrid.appendChild(empty);
        return;
      }
      themes.forEach((manifest) => {
        themeGrid.appendChild(
          createThemeCard(manifest, manifest.id === selectedId, (picked) => {
            selectedId = picked.id;
            AirStrings.themeEngine.applyTheme(picked);
            showError("");
            renderGrid();
          })
        );
      });
    }

    const toggleBar = document.createElement("div");
    toggleBar.className = "toggle-bar";

    const toggleMeta = document.createElement("div");
    toggleMeta.innerHTML =
      '<div style="font-weight:600;font-size:0.92rem;">Low-Power / Reduced Motion</div>' +
      '<div class="shell-muted" style="font-size:0.82rem;">Recommended if you want minimal animations on integrated graphics.</div>';

    const toggleLabel = document.createElement("label");
    toggleLabel.className = "toggle-switch";
    const toggleInput = document.createElement("input");
    toggleInput.type = "checkbox";
    toggleInput.checked = lowPower;
    toggleInput.addEventListener("change", () => {
      lowPower = toggleInput.checked;
      AirStrings.themeEngine.setLowPowerMode(lowPower);
    });
    const toggleText = document.createElement("span");
    toggleText.textContent = lowPower ? "On" : "Off";
    toggleInput.addEventListener("change", () => {
      toggleText.textContent = lowPower ? "On" : "Off";
    });
    toggleLabel.appendChild(toggleInput);
    toggleLabel.appendChild(toggleText);
    toggleBar.appendChild(toggleMeta);
    toggleBar.appendChild(toggleLabel);

    const footer = document.createElement("div");
    footer.className = "panel-footer";

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "btn-secondary";
    backBtn.textContent = "\u2190 Back";
    backBtn.addEventListener("click", () => AirStrings.router.navigate("auth"));

    const continueBtn = document.createElement("button");
    continueBtn.type = "button";
    continueBtn.className = "btn-primary";
    continueBtn.setAttribute("data-action", "theme-continue");
    continueBtn.innerHTML = 'Save &amp; Continue <span aria-hidden="true">\u2192</span>';

    continueBtn.addEventListener("click", async () => {
      continueBtn.disabled = true;
      continueBtn.textContent = "Saving...";
      showError("");
      try {
        if (selectedId) {
          const themeRes = await AirStrings.bridge.setTheme(selectedId);
          if (!themeRes || !themeRes.ok) {
            showError((themeRes && themeRes.error) || "Could not save theme.");
            return;
          }
          AirStrings.state.active_theme = themeRes.active_theme;
          AirStrings.state.preferences = themeRes.preferences;
        }
        const powerRes = await AirStrings.bridge.setLowPowerMode(lowPower);
        if (powerRes && powerRes.ok) {
          AirStrings.state.preferences = powerRes.preferences;
        }
        AirStrings.router.navigate("wip-notice");
      } catch (err) {
        showError(err.message);
      } finally {
        continueBtn.disabled = false;
        continueBtn.innerHTML = 'Save &amp; Continue <span aria-hidden="true">\u2192</span>';
      }
    });

    footer.appendChild(backBtn);
    footer.appendChild(continueBtn);

    panel.appendChild(statusArea);
    panel.appendChild(themeGrid);
    panel.appendChild(toggleBar);
    panel.appendChild(footer);
    view.appendChild(panel);

    renderGrid();

    // Refresh manifest list asynchronously in case user dropped a new JSON file in themes/
    AirStrings.bridge
      .listThemes()
      .then((res) => {
        if (res && res.ok && Array.isArray(res.themes)) {
          themes = res.themes;
          AirStrings.state.themes = themes;
          renderGrid();
        }
      })
      .catch(() => {});

    return view;
  };
})(window);
