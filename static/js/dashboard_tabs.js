(() => {
  const activeClasses = [
    "border-brand-500",
    "text-brand-700",
    "font-semibold",
    "dark:border-sky-500",
    "dark:text-sky-300",
  ];
  const inactiveClasses = [
    "border-transparent",
    "text-slate-600",
    "font-medium",
    "dark:border-transparent",
    "dark:text-slate-300",
  ];

  const initializeTablist = (tablist) => {
    const entries = Array.from(
      tablist.querySelectorAll("[data-dashboard-tab]"),
    )
      .map((tab) => {
        const href = tab.getAttribute("href") || "";
        const panel = href.startsWith("#")
          ? document.getElementById(href.slice(1))
          : null;

        return panel ? { tab, panel } : null;
      })
      .filter(Boolean);

    if (entries.length < 2) {
      return;
    }

    tablist.setAttribute("role", "tablist");
    tablist.setAttribute("aria-orientation", "horizontal");

    entries.forEach(({ tab, panel }, index) => {
      const selected = index === 0;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", panel.id);
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      panel.tabIndex = 0;
      panel.hidden = !selected;
    });

    const activate = (activeIndex, moveFocus = false) => {
      entries.forEach(({ tab, panel }, index) => {
        const selected = index === activeIndex;
        tab.setAttribute("aria-selected", String(selected));
        tab.tabIndex = selected ? 0 : -1;
        activeClasses.forEach((className) =>
          tab.classList.toggle(className, selected),
        );
        inactiveClasses.forEach((className) =>
          tab.classList.toggle(className, !selected),
        );
        panel.hidden = !selected;
      });

      if (moveFocus) {
        entries[activeIndex].tab.focus();
      }
    };

    entries.forEach(({ tab }, index) => {
      tab.addEventListener("click", (event) => {
        event.preventDefault();
        activate(index);
      });
      tab.addEventListener("keydown", (event) => {
        let nextIndex = index;
        if (event.key === "ArrowRight") {
          nextIndex = (index + 1) % entries.length;
        } else if (event.key === "ArrowLeft") {
          nextIndex = (index - 1 + entries.length) % entries.length;
        } else if (event.key === "Home") {
          nextIndex = 0;
        } else if (event.key === "End") {
          nextIndex = entries.length - 1;
        } else {
          return;
        }

        event.preventDefault();
        activate(nextIndex, true);
      });
    });
  };

  const initialize = () => {
    document
      .querySelectorAll("[data-dashboard-tablist]")
      .forEach(initializeTablist);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize, { once: true });
  } else {
    initialize();
  }
})();
