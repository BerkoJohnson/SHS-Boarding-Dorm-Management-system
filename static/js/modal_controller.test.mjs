import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("./modal_controller.js", import.meta.url), "utf8");

function createDialog(id, dataset = {}, forms = []) {
  const listeners = new Map();
  return {
    id,
    nodeName: "DIALOG",
    dataset,
    open: false,
    showModal() {
      this.open = true;
    },
    close() {
      this.open = false;
    },
    hasAttribute(name) {
      return Object.prototype.hasOwnProperty.call(
        this.dataset,
        name.replace(/^data-modal-/, "").replace(/-([a-z])/g, (_, letter) => letter.toUpperCase()),
      );
    },
    querySelectorAll(selector) {
      return selector === "form" ? forms : [];
    },
    addEventListener(type, handler) {
      listeners.set(type, handler);
    },
  };
}

function loadController(dialogs, confirmResult = true) {
  const listeners = new Map();
  const reload = { called: false };
  const document = {
    readyState: "complete",
    addEventListener(type, handler) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(handler);
    },
    getElementById(id) {
      return dialogs.find((dialog) => dialog.id === id) || null;
    },
    querySelectorAll(selector) {
      if (selector === "dialog[data-modal-close-on-event]") {
        return dialogs.filter((dialog) => dialog.dataset.modalCloseOnEvent);
      }
      if (selector === "dialog[data-modal-auto-open]") {
        return dialogs.filter((dialog) => dialog.dataset.modalAutoOpen !== undefined);
      }
      if (selector === "dialog[data-modal-open-on-swap]") {
        return dialogs.filter((dialog) => dialog.dataset.modalOpenOnSwap);
      }
      return [];
    },
  };
  const window = {
    confirm: () => confirmResult,
    requestAnimationFrame(callback) {
      callback();
    },
    location: {
      reload() {
        reload.called = true;
      },
    },
  };
  vm.runInNewContext(SOURCE, { document, window, console, Array, Object, Boolean });

  return {
    controller: window.ModalController,
    reload,
    dispatch(type, event = {}) {
      const dispatchedEvent = { ...event, type };
      for (const handler of listeners.get(type) || []) handler(dispatchedEvent);
    },
  };
}

describe("shared modal controller", () => {
  it("uses the same API to open and close a native dialog", () => {
    const dialog = createDialog("incident-dialog");
    const { controller } = loadController([dialog]);

    controller.open("incident-dialog");
    assert.equal(dialog.open, true);

    controller.close(dialog);
    assert.equal(dialog.open, false);
  });

  it("uses delegated controls for opening and closing dialogs", () => {
    const dialog = createDialog("incident-dialog");
    const { dispatch } = loadController([dialog]);
    const openButton = {
      dataset: { modalOpen: dialog.id },
      closest(selector) {
        return selector === "[data-modal-open]" ? this : null;
      },
    };
    const closeButton = {
      dataset: { modalClose: "" },
      closest(selector) {
        if (selector === "[data-modal-close], [data-close-config-modal]") return this;
        if (selector === "dialog") return dialog;
        return null;
      },
    };

    dispatch("click", { target: openButton });
    assert.equal(dialog.open, true);

    dispatch("click", { target: closeButton });
    assert.equal(dialog.open, false);
  });

  it("keeps a dirty dialog open when the shared close confirmation is declined", () => {
    const form = { dataset: { dirty: "true" } };
    const dialog = createDialog("config-dialog", {}, [form]);
    const { controller } = loadController([dialog], false);
    dialog.open = true;

    controller.close(dialog);

    assert.equal(dialog.open, true);
    assert.equal(form.dataset.dirty, "true");
  });

  it("closes the investigation dialog immediately on the save event, then refreshes", () => {
    const dialog = createDialog("incident-dialog", {
      modalCloseOnEvent: "incidentSaved",
      modalReloadOnEvent: "incidentSaved",
    });
    const { dispatch, reload } = loadController([dialog]);
    dialog.open = true;

    dispatch("incidentSaved");

    assert.equal(dialog.open, false);
    assert.equal(reload.called, true);
  });

  it("opens a dynamic dialog only after its content target has swapped", () => {
    const dialog = createDialog("incident-dialog", {
      modalOpenOnSwap: "#incident-modal-content",
    });
    const { dispatch } = loadController([dialog]);
    const target = {
      matches: (selector) => selector === "#incident-modal-content",
      closest: () => null,
    };

    dispatch("htmx:afterSwap", { detail: { target } });

    assert.equal(dialog.open, true);
  });

  it("opens a dynamic dialog on htmx 4 htmx:after:swap with string ctx.target", () => {
    const dialog = createDialog("incident-dialog", {
      modalOpenOnSwap: "#incident-modal-content",
    });
    const { dispatch } = loadController([dialog]);

    dispatch("htmx:after:swap", {
      detail: { ctx: { target: "#other-target" } },
    });
    assert.equal(dialog.open, false);

    dispatch("htmx:after:swap", {
      detail: { ctx: { target: "#incident-modal-content" } },
    });
    assert.equal(dialog.open, true);
  });
});
