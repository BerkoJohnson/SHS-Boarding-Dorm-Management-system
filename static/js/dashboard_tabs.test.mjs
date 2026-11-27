import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const SOURCE = readFileSync(
  new URL("./dashboard_tabs.js", import.meta.url),
  "utf8",
);

function createTab(id, panelId) {
  const attributes = new Map([["href", `#${panelId}`]]);
  const listeners = new Map();
  const classes = new Set();
  const tab = {
    id,
    attributes,
    listeners,
    tabIndex: -1,
    classList: {
      toggle: (className, enabled) => {
        if (enabled) {
          classes.add(className);
        } else {
          classes.delete(className);
        }
      },
      contains: (className) => classes.has(className),
    },
    getAttribute: (name) => attributes.get(name) || null,
    setAttribute: (name, value) => attributes.set(name, value),
    addEventListener: (type, listener) => listeners.set(type, listener),
    focus: () => {
      tab.focused = true;
    },
  };

  return tab;
}

function loadDashboardTabs() {
  const tabs = [
    createTab("dashboard-tab-one", "dashboard-panel-one"),
    createTab("dashboard-tab-two", "dashboard-panel-two"),
    createTab("dashboard-tab-three", "dashboard-panel-three"),
  ];
  const panels = tabs.map((tab) => ({
    id: tab.getAttribute("href").slice(1),
    attributes: new Map(),
    hidden: false,
    setAttribute(name, value) {
      this.attributes.set(name, value);
    },
  }));
  const tablistAttributes = new Map();
  const tablist = {
    setAttribute: (name, value) => tablistAttributes.set(name, value),
    querySelectorAll: () => tabs,
  };
  const document = {
    readyState: "complete",
    querySelectorAll: () => [tablist],
    getElementById: (id) => panels.find((panel) => panel.id === id) || null,
  };

  vm.runInNewContext(SOURCE, { document });

  return { tabs, panels, tablistAttributes };
}

test("initializes tabs with selected state and exposes only the active panel", () => {
  const { tabs, panels, tablistAttributes } = loadDashboardTabs();

  assert.equal(tablistAttributes.get("role"), "tablist");
  assert.equal(tablistAttributes.get("aria-orientation"), "horizontal");
  assert.equal(tabs[0].getAttribute("aria-selected"), "true");
  assert.equal(tabs[0].tabIndex, 0);
  assert.equal(tabs[1].getAttribute("aria-selected"), "false");
  assert.equal(tabs[1].tabIndex, -1);
  assert.equal(panels[0].hidden, false);
  assert.equal(panels[1].hidden, true);
  assert.equal(panels[0].attributes.get("aria-labelledby"), tabs[0].id);
});

test("click and arrow-key navigation update the active tab and panel", () => {
  const { tabs, panels } = loadDashboardTabs();
  let clickPrevented = false;
  let keyPrevented = false;

  tabs[1].listeners.get("click")({
    preventDefault: () => {
      clickPrevented = true;
    },
  });
  assert.equal(clickPrevented, true);
  assert.equal(tabs[1].getAttribute("aria-selected"), "true");
  assert.equal(panels[1].hidden, false);
  assert.equal(panels[0].hidden, true);

  tabs[1].listeners.get("keydown")({
    key: "ArrowRight",
    preventDefault: () => {
      keyPrevented = true;
    },
  });
  assert.equal(keyPrevented, true);
  assert.equal(tabs[2].getAttribute("aria-selected"), "true");
  assert.equal(tabs[2].tabIndex, 0);
  assert.equal(tabs[2].focused, true);
  assert.equal(panels[2].hidden, false);
});
