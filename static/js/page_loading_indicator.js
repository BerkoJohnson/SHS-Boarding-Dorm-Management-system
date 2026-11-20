(() => {
  const indicator = document.querySelector("[data-page-loading-indicator]");
  if (!indicator) {
    return;
  }

  let pageLoading = document.readyState !== "complete";
  let activeRequests = 0;

  const updateIndicator = () => {
    indicator.classList.toggle("is-active", pageLoading || activeRequests > 0);
  };

  const finishPageLoad = () => {
    pageLoading = false;
    updateIndicator();
  };

  const finishPageRestore = () => {
    pageLoading = false;
    activeRequests = 0;
    updateIndicator();
  };

  updateIndicator();
  if (pageLoading) {
    window.addEventListener("load", finishPageLoad, { once: true });
  }
  window.addEventListener("pageshow", finishPageRestore);

  document.addEventListener("htmx:beforeRequest", () => {
    activeRequests += 1;
    updateIndicator();
  });
  document.addEventListener("htmx:afterRequest", () => {
    activeRequests = Math.max(0, activeRequests - 1);
    updateIndicator();
  });
})();
