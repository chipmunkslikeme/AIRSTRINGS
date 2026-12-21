/* Screen 4 — Work-in-Progress Notice & Functional Feedback Modal. */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  AirStrings.screens = AirStrings.screens || {};

  function buildStepHeader() {
    const header = document.createElement("div");
    header.className = "step-header";
    header.innerHTML =
      '<span class="step-badge">Step 04 of 04</span>' +
      '<div class="step-dots" aria-hidden="true">' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--done"></span>' +
      '  <span class="step-dot step-dot--active"></span>' +
      "</div>";
    return header;
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (_) {
        // Fallback below for restricted WebView2 focus states
      }
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function openFeedbackModal() {
    const form = document.createElement("form");
    form.className = "auth-form";
    form.noValidate = true;

    const feedbackStatus = document.createElement("div");

    function setStatus(type, message) {
      feedbackStatus.innerHTML = "";
      if (!message) {
        return;
      }
      const box = document.createElement("div");
      box.className = type === "error" ? "form-error" : "form-success";
      box.setAttribute("role", type === "error" ? "alert" : "status");
      box.textContent = message;
      feedbackStatus.appendChild(box);
    }

    const catField = document.createElement("div");
    catField.className = "form-field";
    const catLabel = document.createElement("label");
    catLabel.className = "form-label";
    catLabel.htmlFor = "fb-category";
    catLabel.textContent = "Category";
    const catSelect = document.createElement("select");
    catSelect.id = "fb-category";
    catSelect.className = "form-select";
    [
      ["bug", "Bug Report"],
      ["feature", "Feature Suggestion"],
      ["general", "General Feedback"],
    ].forEach(([val, text]) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = text;
      catSelect.appendChild(opt);
    });
    catField.appendChild(catLabel);
    catField.appendChild(catSelect);

    const titleField = document.createElement("div");
    titleField.className = "form-field";
    const titleLabel = document.createElement("label");
    titleLabel.className = "form-label";
    titleLabel.htmlFor = "fb-title";
    titleLabel.textContent = "Title";
    const titleInput = document.createElement("input");
    titleInput.id = "fb-title";
    titleInput.className = "form-input";
    titleInput.type = "text";
    titleInput.maxLength = 120;
    titleInput.placeholder = "Short summary";
    titleField.appendChild(titleLabel);
    titleField.appendChild(titleInput);

    const msgField = document.createElement("div");
    msgField.className = "form-field";
    const msgLabel = document.createElement("label");
    msgLabel.className = "form-label";
    msgLabel.htmlFor = "fb-message";
    msgLabel.textContent = "Message";
    const msgInput = document.createElement("textarea");
    msgInput.id = "fb-message";
    msgInput.className = "form-textarea";
    msgInput.maxLength = 4000;
    msgInput.placeholder = "Describe the bug, idea, or feedback...";
    msgField.appendChild(msgLabel);
    msgField.appendChild(msgInput);

    const sysLabel = document.createElement("label");
    sysLabel.className = "form-check";
    const sysInput = document.createElement("input");
    sysInput.type = "checkbox";
    sysInput.checked = true;
    const sysText = document.createElement("span");
    sysText.textContent = "Include safe system info (app version, OS, Python version)";
    sysLabel.appendChild(sysInput);
    sysLabel.appendChild(sysText);

    const actions = document.createElement("div");
    actions.className = "control-row";
    actions.style.marginTop = "4px";

    const openBtn = document.createElement("button");
    openBtn.type = "submit";
    openBtn.className = "btn-primary";
    openBtn.textContent = "Open GitHub Issue";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "btn-secondary";
    copyBtn.textContent = "Copy Report";

    copyBtn.addEventListener("click", async () => {
      setStatus("", "");
      copyBtn.disabled = true;
      try {
        const res = await AirStrings.bridge.prepareFeedback(
          catSelect.value,
          titleInput.value,
          msgInput.value,
          sysInput.checked,
          "wip-notice"
        );
        if (!res || !res.ok) {
          setStatus("error", (res && res.error) || "Fill in both title and message first.");
          return;
        }
        const copied = await copyToClipboard(res.report_markdown);
        setStatus(
          copied ? "success" : "error",
          copied
            ? "Report copied to clipboard."
            : "Could not access clipboard automatically."
        );
      } catch (err) {
        setStatus("error", err.message);
      } finally {
        copyBtn.disabled = false;
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      setStatus("", "");
      openBtn.disabled = true;
      openBtn.textContent = "Opening GitHub...";
      try {
        const res = await AirStrings.bridge.openFeedbackIssue(
          catSelect.value,
          titleInput.value,
          msgInput.value,
          sysInput.checked,
          "wip-notice"
        );
        if (!res || !res.ok) {
          setStatus("error", (res && res.error) || "Could not prepare feedback issue.");
          return;
        }
        setStatus(
          "success",
          res.opened
            ? "Opened a pre-filled GitHub Issue in your browser."
            : "GitHub URL prepared—use Copy Report if your browser did not open."
        );
      } catch (err) {
        setStatus("error", err.message);
      } finally {
        openBtn.disabled = false;
        openBtn.textContent = "Open GitHub Issue";
      }
    });

    actions.appendChild(openBtn);
    actions.appendChild(copyBtn);

    form.appendChild(feedbackStatus);
    form.appendChild(catField);
    form.appendChild(titleField);
    form.appendChild(msgField);
    form.appendChild(sysLabel);
    form.appendChild(actions);

    AirStrings.modal.open({
      title: "Send Feedback",
      subtitle:
        "Opens a pre-filled GitHub Issue on chipmunkslikeme/AIRSTRINGS, or copy the report directly. No credentials are included.",
      content: form,
    });
  }

  AirStrings.screens.wipNotice = function renderWipNotice() {
    const view = document.createElement("div");
    view.className = "onboarding-view";
    view.appendChild(buildStepHeader());

    const panel = document.createElement("section");
    panel.className = "panel wip-card";

    const tag = document.createElement("span");
    tag.className = "wip-tag";
    tag.textContent = "Work in Progress";

    const heading = document.createElement("div");
    heading.className = "panel-heading";
    heading.innerHTML =
      '<h1 class="panel-title">AIRSTRINGS is still evolving</h1>' +
      '<p class="panel-subtitle">AIRSTRINGS is still evolving. If you have feedback, ideas, or encounter any issues, feel free to let us know.</p>';

    const actions = document.createElement("div");
    actions.className = "wip-actions";

    const feedbackBtn = document.createElement("button");
    feedbackBtn.type = "button";
    feedbackBtn.className = "btn-secondary";
    feedbackBtn.setAttribute("data-action", "open-feedback");
    feedbackBtn.textContent = "Send Feedback";
    feedbackBtn.addEventListener("click", openFeedbackModal);

    const continueBtn = document.createElement("button");
    continueBtn.type = "button";
    continueBtn.className = "btn-primary";
    continueBtn.setAttribute("data-action", "wip-continue");
    continueBtn.textContent = "Continue";
    continueBtn.addEventListener("click", () => {
      AirStrings.router.navigate("main-menu");
    });

    const laterBtn = document.createElement("button");
    laterBtn.type = "button";
    laterBtn.className = "btn-ghost";
    laterBtn.textContent = "Maybe Later";
    laterBtn.addEventListener("click", () => {
      AirStrings.router.navigate("main-menu");
    });

    actions.appendChild(continueBtn);
    actions.appendChild(feedbackBtn);
    actions.appendChild(laterBtn);

    const footer = document.createElement("div");
    footer.className = "panel-footer";

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "btn-secondary";
    backBtn.textContent = "\u2190 Back";
    backBtn.addEventListener("click", () => AirStrings.router.navigate("theme-select"));

    const repoHint = document.createElement("span");
    repoHint.className = "shell-muted shell-mono";
    repoHint.textContent = "github.com/chipmunkslikeme/AIRSTRINGS";

    footer.appendChild(backBtn);
    footer.appendChild(repoHint);

    panel.appendChild(tag);
    panel.appendChild(heading);
    panel.appendChild(actions);
    panel.appendChild(footer);
    view.appendChild(panel);
    return view;
  };
})(window);
