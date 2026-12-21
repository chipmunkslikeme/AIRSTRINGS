/* Screen 2 — Account Selection (Sign Up, Sign In, Continue as Guest). */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.screens = AirStrings.screens || {};

  function buildStepHeader() {
    const header = document.createElement("div");
    header.className = "step-header";
    header.innerHTML =
      '<span class="step-badge">Step 02 of 04</span>' +
      '<div class="step-dots" aria-hidden="true">' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--active"></span>' +
      '  <span class="step-dot"></span>' +
      '  <span class="step-dot"></span>' +
      "</div>";
    return header;
  }

  function makeField({ id, label, type, placeholder, required, fullWidth, autocomplete }) {
    const field = document.createElement("div");
    field.className = fullWidth ? "form-field form-field--full" : "form-field";

    const labelEl = document.createElement("label");
    labelEl.className = "form-label";
    labelEl.htmlFor = id;
    labelEl.textContent = label;

    const input = document.createElement("input");
    input.id = id;
    input.className = "form-input";
    input.type = type || "text";
    input.placeholder = placeholder || "";
    input.required = Boolean(required);
    if (autocomplete) {
      input.autocomplete = autocomplete;
    }

    field.appendChild(labelEl);
    field.appendChild(input);
    return { field, input };
  }

  AirStrings.screens.auth = function renderAuth({ state }) {
    const view = document.createElement("div");
    view.className = "onboarding-view";
    view.appendChild(buildStepHeader());

    const panel = document.createElement("section");
    panel.className = "panel";

    const heading = document.createElement("div");
    heading.className = "panel-heading";
    heading.innerHTML =
      '<h1 class="panel-title">Choose how you want to play</h1>' +
      '<p class="panel-subtitle">Create a local account to keep your profile and saved strings organized, sign in to an existing one, or jump straight in as a guest.</p>';
    panel.appendChild(heading);

    const grid = document.createElement("div");
    grid.className = "choice-grid";

    let mode = "guest";
    let busy = false;

    const options = [
      {
        id: "signup",
        kicker: "New profile",
        title: "Sign Up",
        desc: "Create a device-local account protected with scrypt password hashing.",
      },
      {
        id: "signin",
        kicker: "Returning",
        title: "Sign In",
        desc: "Access your saved strings and preferences on this device.",
      },
      {
        id: "guest",
        kicker: "Instant access",
        title: "Continue as Guest",
        desc: "Play without an account. Activity history clears automatically every 7 days.",
      },
    ];

    const cardButtons = new Map();
    const formContainer = document.createElement("div");
    const statusArea = document.createElement("div");

    function showError(message) {
      statusArea.innerHTML = "";
      if (!message) {
        return;
      }
      const box = document.createElement("div");
      box.className = "form-error";
      box.setAttribute("role", "alert");
      box.textContent = message;
      statusArea.appendChild(box);
    }

    function applySessionAndContinue(res) {
      AirStrings.state.session = res.session;
      if (res.preferences) {
        AirStrings.state.preferences = res.preferences;
        if (res.preferences.theme_id) {
          const match = (AirStrings.state.themes || []).find(
            (t) => t.id === res.preferences.theme_id
          );
          if (match) {
            AirStrings.themeEngine.applyTheme(match);
          }
        }
        AirStrings.themeEngine.setLowPowerMode(Boolean(res.preferences.low_power_mode));
      }
      AirStrings.router.navigate("theme-select");
    }

    function renderModeForm() {
      cardButtons.forEach((btn, id) => {
        btn.classList.toggle("choice-card--active", id === mode);
        btn.setAttribute("aria-pressed", id === mode ? "true" : "false");
      });
      showError("");
      formContainer.innerHTML = "";

      if (mode === "guest") {
        const note = document.createElement("div");
        note.className = "disclosure-banner";
        note.innerHTML =
          "<strong>Temporary Guest History:</strong> Session history automatically expires after 7 days. " +
          "Any string arrangements you explicitly save are stored separately on this device.";

        const actions = document.createElement("div");
        actions.className = "control-row";
        actions.style.marginTop = "14px";

        const guestBtn = document.createElement("button");
        guestBtn.type = "button";
        guestBtn.className = "btn-primary";
        guestBtn.setAttribute("data-action", "continue-guest");
        guestBtn.textContent = "Continue as Guest";
        guestBtn.addEventListener("click", async () => {
          if (busy) {
            return;
          }
          busy = true;
          guestBtn.disabled = true;
          guestBtn.textContent = "Starting Guest Session...";
          try {
            const res = await AirStrings.bridge.continueAsGuest();
            if (!res || !res.ok) {
              showError((res && res.error) || "Could not start guest session.");
              return;
            }
            applySessionAndContinue(res);
          } catch (err) {
            showError(err.message);
          } finally {
            busy = false;
            guestBtn.disabled = false;
            guestBtn.textContent = "Continue as Guest";
          }
        });

        actions.appendChild(guestBtn);
        formContainer.appendChild(note);
        formContainer.appendChild(actions);
        return;
      }

      const localDisclosure = document.createElement("div");
      localDisclosure.className = "disclosure-banner";
      localDisclosure.innerHTML =
        "<strong>Device-Local Account:</strong> " +
        ((state && state.auth_disclosure) ||
          "Accounts are stored locally on this device only. Cloud sync is not enabled yet.");
      formContainer.appendChild(localDisclosure);

      const form = document.createElement("form");
      form.className = "auth-form";
      form.noValidate = true;

      const fieldsGrid = document.createElement("div");
      fieldsGrid.className = "form-grid";

      if (mode === "signup") {
        const username = makeField({
          id: "signup-username",
          label: "Username",
          placeholder: "e.g. synthwave_player",
          required: true,
          autocomplete: "username",
        });
        const displayName = makeField({
          id: "signup-display",
          label: "Display Name (optional)",
          placeholder: "How you appear in AIRSTRINGS",
          autocomplete: "name",
        });
        const email = makeField({
          id: "signup-email",
          label: "Email (optional)",
          type: "email",
          placeholder: "you@example.com",
          fullWidth: true,
          autocomplete: "email",
        });
        const password = makeField({
          id: "signup-password",
          label: "Password (8+ characters)",
          type: "password",
          placeholder: "At least 8 characters",
          required: true,
          autocomplete: "new-password",
        });
        const confirm = makeField({
          id: "signup-confirm",
          label: "Confirm Password",
          type: "password",
          placeholder: "Re-enter password",
          required: true,
          autocomplete: "new-password",
        });

        fieldsGrid.appendChild(username.field);
        fieldsGrid.appendChild(displayName.field);
        fieldsGrid.appendChild(email.field);
        fieldsGrid.appendChild(password.field);
        fieldsGrid.appendChild(confirm.field);

        const submitBtn = document.createElement("button");
        submitBtn.type = "submit";
        submitBtn.className = "btn-primary";
        submitBtn.textContent = "Create Local Account";

        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          if (busy) {
            return;
          }
          showError("");
          const userVal = username.input.value.trim();
          const pwVal = password.input.value;
          if (!userVal) {
            showError("Please enter a username.");
            username.input.focus();
            return;
          }
          if (pwVal.length < 8) {
            showError("Password must be at least 8 characters long.");
            password.input.focus();
            return;
          }
          if (pwVal !== confirm.input.value) {
            showError("Passwords do not match.");
            confirm.input.focus();
            return;
          }

          busy = true;
          submitBtn.disabled = true;
          submitBtn.textContent = "Creating Account...";
          try {
            const res = await AirStrings.bridge.signUp(
              userVal,
              pwVal,
              displayName.input.value.trim(),
              email.input.value.trim()
            );
            if (!res || !res.ok) {
              showError((res && res.error) || "Could not create account.");
              return;
            }
            applySessionAndContinue(res);
          } catch (err) {
            showError(err.message);
          } finally {
            busy = false;
            submitBtn.disabled = false;
            submitBtn.textContent = "Create Local Account";
          }
        });

        form.appendChild(fieldsGrid);
        const row = document.createElement("div");
        row.className = "control-row";
        row.appendChild(submitBtn);
        form.appendChild(row);
      } else {
        const identifier = makeField({
          id: "signin-identifier",
          label: "Username or Email",
          placeholder: "Enter your username or email",
          required: true,
          fullWidth: true,
          autocomplete: "username",
        });
        const password = makeField({
          id: "signin-password",
          label: "Password",
          type: "password",
          placeholder: "Enter your password",
          required: true,
          fullWidth: true,
          autocomplete: "current-password",
        });
        fieldsGrid.appendChild(identifier.field);
        fieldsGrid.appendChild(password.field);

        const submitBtn = document.createElement("button");
        submitBtn.type = "submit";
        submitBtn.className = "btn-primary";
        submitBtn.textContent = "Sign In";

        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          if (busy) {
            return;
          }
          showError("");
          const idVal = identifier.input.value.trim();
          const pwVal = password.input.value;
          if (!idVal || !pwVal) {
            showError("Enter both your username/email and password.");
            return;
          }

          busy = true;
          submitBtn.disabled = true;
          submitBtn.textContent = "Signing In...";
          try {
            const res = await AirStrings.bridge.signIn(idVal, pwVal);
            if (!res || !res.ok) {
              showError((res && res.error) || "Invalid credentials.");
              return;
            }
            applySessionAndContinue(res);
          } catch (err) {
            showError(err.message);
          } finally {
            busy = false;
            submitBtn.disabled = false;
            submitBtn.textContent = "Sign In";
          }
        });

        form.appendChild(fieldsGrid);
        const row = document.createElement("div");
        row.className = "control-row";
        row.appendChild(submitBtn);
        form.appendChild(row);
      }

      formContainer.appendChild(form);
    }

    options.forEach((opt) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice-card";
      btn.setAttribute("data-auth-mode", opt.id);
      btn.innerHTML =
        `<span class="choice-card__kicker">${opt.kicker}</span>` +
        `<span class="choice-card__title">${opt.title}</span>` +
        `<span class="choice-card__desc">${opt.desc}</span>`;
      btn.addEventListener("click", () => {
        mode = opt.id;
        renderModeForm();
      });
      cardButtons.set(opt.id, btn);
      grid.appendChild(btn);
    });

    const footer = document.createElement("div");
    footer.className = "panel-footer";

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "btn-secondary";
    backBtn.textContent = "\u2190 Back";
    backBtn.addEventListener("click", () => AirStrings.router.navigate("welcome"));
    footer.appendChild(backBtn);

    const sessionNote = document.createElement("span");
    sessionNote.className = "shell-muted shell-mono";
    sessionNote.textContent =
      AirStrings.state.session
        ? `Current: ${AirStrings.state.session.display_name}`
        : "No session selected yet";
    footer.appendChild(sessionNote);

    panel.appendChild(grid);
    panel.appendChild(statusArea);
    panel.appendChild(formContainer);
    panel.appendChild(footer);
    view.appendChild(panel);

    renderModeForm();
    return view;
  };
})(window);
