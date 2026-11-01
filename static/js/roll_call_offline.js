/**
 * Offline-Resilient & Local Sync Handler for Roll Call Attendance
 * Eden Senior High School Boarding Management System
 */

(function() {
    const QUEUE_KEY = "eden_roll_call_offline_queue";

    function getQueue() {
        try {
            return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
        } catch (e) {
            return [];
        }
    }

    function saveQueue(queue) {
        try {
            localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
            updateSyncIndicator();
        } catch (e) {
            console.error("Failed to save to localStorage:", e);
        }
    }

    function enqueueMark(url, status, entryId) {
        const queue = getQueue();
        // Remove existing queued mark for this same entry if present (latest wins)
        const filtered = queue.filter(item => item.entryId !== entryId);
        filtered.push({
            url: url,
            status: status,
            entryId: entryId,
            timestamp: Date.now()
        });
        saveQueue(filtered);
    }

    function updateSyncIndicator() {
        const queue = getQueue();
        let indicator = document.getElementById("roll-call-offline-sync-indicator");
        
        if (!indicator) {
            const container = document.getElementById("roll-call-roster");
            if (!container) return;
            
            indicator = document.createElement("div");
            indicator.id = "roll-call-offline-sync-indicator";
            indicator.className = "rounded-lg px-3 py-2 text-xs font-semibold flex items-center justify-between gap-2 shadow-xs transition-all";
            container.parentNode.insertBefore(indicator, container);
        }

        if (queue.length === 0) {
            if (indicator.dataset.hadErrors === "true") {
                indicator.className = "rounded-lg px-3 py-2 text-xs font-semibold flex items-center justify-between gap-2 bg-emerald-50 text-emerald-800 border border-emerald-200";
                indicator.innerHTML = `<span>✓ All attendance marks synced to server</span>`;
                setTimeout(() => {
                    if (getQueue().length === 0 && indicator) {
                        indicator.remove();
                    }
                }, 3000);
            } else {
                indicator.remove();
            }
        } else {
            indicator.dataset.hadErrors = "true";
            indicator.className = "rounded-lg px-3 py-2 text-xs font-semibold flex items-center justify-between gap-2 bg-amber-50 text-amber-800 border border-amber-300";
            indicator.innerHTML = `
                <div class="flex items-center gap-2">
                    <span class="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></span>
                    <span>Offline / Poor Signal: <strong>${queue.length}</strong> mark(s) saved locally. Syncing when network returns...</span>
                </div>
                <button type="button" id="force-roll-call-sync-btn" class="px-2 py-0.5 bg-amber-700 hover:bg-amber-800 text-white rounded text-[11px] font-bold">
                    Retry Now
                </button>
            `;
            const retryBtn = document.getElementById("force-roll-call-sync-btn");
            if (retryBtn) {
                retryBtn.onclick = flushQueue;
            }
        }
    }

    async function flushQueue() {
        const queue = getQueue();
        if (queue.length === 0 || !navigator.onLine) return;

        let csrfToken = "";
        const csrfTokenEl = document.querySelector("[name=csrfmiddlewaretoken]") || 
                            document.querySelector("meta[name=csrf-token]");
        if (csrfTokenEl) {
            csrfToken = csrfTokenEl.value || csrfTokenEl.content || "";
        }
        if (!csrfToken && document.cookie) {
            const match = document.cookie.match(/csrftoken=([^;]+)/);
            if (match) csrfToken = decodeURIComponent(match[1]);
        }

        const remaining = [];
        for (const item of queue) {
            try {
                const formData = new FormData();
                formData.append("status", item.status);
                if (csrfToken) formData.append("csrfmiddlewaretoken", csrfToken);

                const response = await fetch(item.url, {
                    method: "POST",
                    body: formData,
                    headers: {
                        "X-Requested-With": "XMLHttpRequest",
                        "X-CSRFToken": csrfToken
                    }
                });

                if (!response.ok) {
                    remaining.push(item);
                }
            } catch (err) {
                remaining.push(item);
            }
        }

        saveQueue(remaining);
        if (remaining.length === 0) {
            updateSyncIndicator();
        }
    }

    // Intercept HTMX network failures during roll call
    document.addEventListener("htmx:sendError", function(evt) {
        const path = evt.detail.requestConfig.path || "";
        if (path.includes("/operations/roll-call/entry/")) {
            const vals = evt.detail.requestConfig.values || {};
            const elt = evt.detail.elt;
            const status = vals.status || (elt && (elt.value || elt.getAttribute("value")));
            const target = evt.detail.target;
            const entryId = target ? target.id.replace("entry-row-", "") : "";

            if (status && entryId) {
                enqueueMark(path, status, entryId);
                // Optimistic UI updates
                if (target) {
                    target.classList.remove("bg-rose-50/30", "bg-emerald-50/30", "bg-amber-50/30", "bg-sky-50/30");
                    if (status === "Present") target.classList.add("bg-emerald-50/30");
                    else if (status === "Absent") target.classList.add("bg-rose-50/30");
                    else if (status === "Infirmary") target.classList.add("bg-sky-50/30");
                }
            }
        }
    });

    // Auto-sync listeners
    window.addEventListener("online", flushQueue);
    setInterval(flushQueue, 15000); // Check every 15s

    document.addEventListener("DOMContentLoaded", function() {
        updateSyncIndicator();
        if (getQueue().length > 0) {
            flushQueue();
        }
    });
})();
