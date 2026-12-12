(() => {
    const PAGE_ICONS = {
        "qlhd-records": "file-text",
        "qlhd-reminders": "bell",
        "cutting-reports": "bar-chart-2",
        "cutting-machine-report-view": "scissors",
        "hanger-report-matrix": "table",
        "productivity-dashboard": "monitor",
        "qc-api-docs": "book-open",
        "spl-po-import": "upload",
        "trim-import": "file-spreadsheet",
        "qc-internal-report": "clipboard-check",
        "uqqc-report": "pie-chart",
        "productivity-entry": "edit",
        "rfid-load-cont-report": "package-check",
        "project-task-calendar": "calendar",
        "project-task-gantt": "sliders",
        "project-task-kanban": "columns",
        "purchase-approval": "shopping-bag",
    };

    const REPORT_ICONS = {
        "qc internal dataset": "bar-chart-2",
        "qc%20internal%20dataset": "bar-chart-2",
    };

    function resolveIcon(anchor) {
        const href = (anchor.getAttribute("href") || "").split("?")[0].toLowerCase();
        const slug = decodeURIComponent(href.split("/").filter(Boolean).pop() || "");
        if (PAGE_ICONS[slug]) return PAGE_ICONS[slug];
        if (REPORT_ICONS[slug]) return REPORT_ICONS[slug];
        const label = (anchor.textContent || "").trim().toLowerCase();
        if (REPORT_ICONS[label]) return REPORT_ICONS[label];
        return null;
    }

    function applySidebarIcons() {
        if (!window.frappe || typeof frappe.utils?.icon !== "function") return;
        const sidebar = document.querySelector(".body-sidebar");
        if (!sidebar) return;

        for (const item of sidebar.querySelectorAll(".standard-sidebar-item")) {
            const anchor = item.querySelector("a.item-anchor, a[href]");
            if (!anchor) continue;
            const iconName = resolveIcon(anchor);
            if (!iconName) continue;

            let iconSlot = item.querySelector(".sidebar-item-icon");
            if (!iconSlot) {
                iconSlot = document.createElement("span");
                iconSlot.className = "sidebar-item-icon";
                iconSlot.setAttribute("aria-hidden", "true");
                anchor.prepend(iconSlot);
            }
            if (iconSlot.dataset.fmIcon === iconName && iconSlot.querySelector("svg")) continue;
            iconSlot.innerHTML = frappe.utils.icon(iconName, "sm");
            iconSlot.dataset.fmIcon = iconName;
        }
    }

    function watchSidebar() {
        applySidebarIcons();
        const root = document.body || document.documentElement;
        if (!root) return;
        let scheduled = false;
        const observer = new MutationObserver(() => {
            if (scheduled) return;
            scheduled = true;
            requestAnimationFrame(() => {
                scheduled = false;
                applySidebarIcons();
            });
        });
        observer.observe(root, { childList: true, subtree: true });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", watchSidebar, { once: true });
    } else {
        watchSidebar();
    }
})();
