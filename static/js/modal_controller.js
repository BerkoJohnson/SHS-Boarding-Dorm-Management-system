(function () {
  function resolveDialog(reference) {
    if (reference && reference.nodeName === "DIALOG") return reference;
    if (typeof reference !== "string" || !reference.trim()) {
      console.error("A modal dialog target is required.");
      return null;
    }

    const selector = reference.trim();
    const dialog = selector.charAt(0) === "#"
      ? document.getElementById(selector.slice(1))
      : document.getElementById(selector);
    if (!dialog || dialog.nodeName !== "DIALOG") {
      console.error("Modal dialog not found:", reference);
      return null;
    }
    return dialog;
  }

  function hasUnsavedChanges(dialog) {
    return Array.from(dialog.querySelectorAll("form")).some(
      (form) => form.dataset.dirty === "true",
    );
  }

  function confirmClose(dialog) {
    if (!hasUnsavedChanges(dialog)) return true;
    const accepted = window.confirm(
      "You have unsaved changes. If you leave this form now, your entered data will be lost.",
    );
    if (accepted) {
      dialog.querySelectorAll("form").forEach((form) => {
        form.dataset.dirty = "false";
      });
    }
    return accepted;
  }

  function open(reference) {
    const dialog = resolveDialog(reference);
    if (dialog && !dialog.open) dialog.showModal();
    return dialog;
  }

  function close(reference, options) {
    const dialog = resolveDialog(reference);
    if (!dialog || !dialog.open) return dialog;
    if (!(options && options.force) && !confirmClose(dialog)) return dialog;
    dialog.close();
    return dialog;
  }

  function resolveSwapTarget(event) {
    const rawTarget =
      event.detail?.target ??
      event.detail?.ctx?.target ??
      event.target;
    if (typeof rawTarget === "string") {
      const selector = rawTarget.trim();
      if (!selector) return null;
      return (
        (typeof document.querySelector === "function" &&
          document.querySelector(selector)) ||
        selector
      );
    }
    return rawTarget || null;
  }

  function matchesTarget(target, selector) {
    if (!target || !selector) return false;
    if (typeof target === "string") {
      return target.trim() === selector.trim();
    }
    return Boolean(
      (typeof target.matches === "function" && target.matches(selector)) ||
      (typeof target.closest === "function" && target.closest(selector)),
    );
  }

  function handleClick(event) {
    const openButton = event.target.closest("[data-modal-open]");
    if (openButton) {
      open(openButton.dataset.modalOpen);
      return;
    }

    const closeButton = event.target.closest("[data-modal-close], [data-close-config-modal]");
    if (closeButton) {
      const target = closeButton.dataset.modalClose
        || closeButton.closest("dialog");
      close(target);
      return;
    }

    if (event.target.nodeName === "DIALOG") {
      close(event.target);
    }
  }

  function handleCustomEvent(event) {
    document.querySelectorAll("dialog[data-modal-close-on-event]").forEach((dialog) => {
      if (dialog.dataset.modalCloseOnEvent === event.type) {
        close(dialog, { force: true });
        if (dialog.dataset.modalReloadOnEvent === event.type) {
          window.requestAnimationFrame(() => window.location.reload());
        }
      }
    });
  }

  function handleSwap(event) {
    const swapTarget = resolveSwapTarget(event);
    document.querySelectorAll("dialog[data-modal-open-on-swap]").forEach((dialog) => {
      if (matchesTarget(swapTarget, dialog.dataset.modalOpenOnSwap)) {
        open(dialog);
      }
    });
  }

  function handleCancel(event) {
    if (!confirmClose(event.target)) event.preventDefault();
  }

  function openOnLoad() {
    document.querySelectorAll("dialog[data-modal-auto-open]").forEach(open);
  }

  let initialized = false;
  function initialize() {
    if (initialized) return;
    initialized = true;
    document.querySelectorAll("dialog[data-modal-close-on-event]").forEach((dialog) => {
      const eventName = dialog.dataset.modalCloseOnEvent;
      if (eventName) document.addEventListener(eventName, handleCustomEvent);
    });
    openOnLoad();
  }

  window.ModalController = Object.freeze({ open, close });

  document.addEventListener("click", handleClick);
  document.addEventListener("cancel", handleCancel, true);
  document.addEventListener("htmx:afterSwap", handleSwap);
  document.addEventListener("htmx:after:swap", handleSwap);
  document.addEventListener("DOMContentLoaded", initialize);
  if (document.readyState !== "loading") initialize();
})();
