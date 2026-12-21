/* Lightweight accessible modal dialog component. */

(function (global) {
  "use strict";

  const AirStrings = (global.AirStrings = global.AirStrings || {});
  let activeModal = null;

  function close() {
    if (!activeModal) {
      return;
    }
    const { backdrop, onKeyDown, previousFocus } = activeModal;
    document.removeEventListener("keydown", onKeyDown);
    if (backdrop.parentNode) {
      backdrop.parentNode.removeChild(backdrop);
    }
    if (previousFocus && typeof previousFocus.focus === "function") {
      previousFocus.focus();
    }
    activeModal = null;
  }

  function open({ title, subtitle, content, onClose }) {
    close();

    const previousFocus = document.activeElement;
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-label", title || "Dialog");

    const dialog = document.createElement("div");
    dialog.className = "modal-dialog";

    const header = document.createElement("div");
    header.className = "modal-header";

    const titleWrap = document.createElement("div");
    const heading = document.createElement("h2");
    heading.className = "modal-title";
    heading.textContent = title || "";
    titleWrap.appendChild(heading);

    if (subtitle) {
      const sub = document.createElement("p");
      sub.className = "shell-muted";
      sub.style.marginTop = "6px";
      sub.textContent = subtitle;
      titleWrap.appendChild(sub);
    }

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "modal-close";
    closeBtn.setAttribute("aria-label", "Close dialog");
    closeBtn.textContent = "\u00d7";

    function handleDismiss() {
      close();
      if (typeof onClose === "function") {
        onClose();
      }
    }

    closeBtn.addEventListener("click", handleDismiss);
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) {
        handleDismiss();
      }
    });

    function onKeyDown(event) {
      if (event.key === "Escape") {
        handleDismiss();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    header.appendChild(titleWrap);
    header.appendChild(closeBtn);
    dialog.appendChild(header);

    if (content) {
      dialog.appendChild(content);
    }

    backdrop.appendChild(dialog);
    document.body.appendChild(backdrop);

    activeModal = { backdrop, onKeyDown, previousFocus };
    const focusTarget = dialog.querySelector("input, select, textarea, button");
    if (focusTarget) {
      focusTarget.focus();
    }

    return { close: handleDismiss, dialog };
  }

  AirStrings.modal = { open, close };
})(window);
