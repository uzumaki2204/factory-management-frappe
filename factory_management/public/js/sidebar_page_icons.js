(() => {
    const MENU_ICONS = {
        // Pages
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
        // Reports
        "qc-internal-dataset": "bar-chart-2",
        "qc internal dataset": "bar-chart-2",
        "uqqc-item-summary": "bar-chart-2",
        "uqqc-device-details": "bar-chart",
        // KTG Master Data & Factory Management DocTypes
        "company": "building",
        "customer": "users",
        "department": "briefcase",
        "factory": "factory",
        "factory-device": "cpu",
        "production-line": "activity",
        "line-group": "git-merge",
        "line-group-assignment": "link",
        "market": "globe",
        "product": "package",
        "product-color": "palette",
        "product-variant": "layers",
        "production-season": "calendar",
        "productsize": "ruler",
        "factory-data-epoch": "history",
        "time-slot": "clock",
        "spl-purchase-order": "shopping-cart",
        "spl-import-run": "file-check",
        "spl-import-settings": "settings",
        "trim": "scissors",
        "trim-import-run": "file-check",
        // Quality Control & UQQC & API Management
        "qc-inspection-event": "clipboard-list",
        "qc-favorite": "star",
        "qc-defect": "alert-triangle",
        "qc-defect-position": "crosshair",
        "qc-legacy-map": "git-compare",
        "uqqc-inspection-event": "shield-alert",
        "uqqc-defect": "alert-circle",
        "uqqc-defect-position": "map-pin",
        "uqqc-report-daily": "calendar",
        "uqqc-report-lifetime": "database",
        "uqqc-report-state": "activity",
        "uqqc-report-export": "download",
        "api-documentation-service": "server",
        "api-documentation-endpoint": "terminal",
        // Contract Management
        "ktg-contract": "file-text",
        "file": "folder",
        "ktg-payment-schedule": "credit-card",
        "ktg-reminder": "alarm-clock",
        "ktg-contract-link": "link-2",
        "ktg-contract-history": "history",
        "ktg-contract-type": "tag",
        "ktg-contract-status": "check-circle",
        // Cutting & Cutting Machine
        "cutting-record": "scissors",
        "cutting-history": "history",
        "cutting-standard": "ruler",
        "cutting-machine-report": "cpu",
        "hanger-report": "layers",
        "cutting-machine-settings": "settings",
        // Dashboard, Productivity, RFID, Project Management
        "productivity-dashboard-device-config": "sliders",
        "productivity-dashboard-settings": "settings",
        "productivity-production-plan": "calendar",
        "productivity-report": "clipboard-check",
        "productivity-line-info": "info",
        "productivity-sync-receipt": "refresh-cw",
        "rfid-scan-session": "scan-barcode",
        "rfid-scan-detail": "list-checks",
        "rfid-booking-snapshot": "camera",
        "rfid-session-photo": "image",
        "rfid-report-export": "download",
        "rfid-sql-account": "database",
        "project": "folder-kanban",
        "project-task": "check-square",
    };

    function normalizeSlug(raw) {
        return decodeURIComponent(String(raw || ""))
            .trim()
            .toLowerCase()
            .replace(/[\s_]+/g, "-");
    }

    function resolveIcon(anchor, item) {
        const href = (anchor.getAttribute("href") || "").split("?")[0];
        const slug = normalizeSlug(href.split("/").filter(Boolean).pop() || "");
        if (MENU_ICONS[slug]) return MENU_ICONS[slug];
        const itemName = normalizeSlug(item.getAttribute("item-name") || item.dataset.name || "");
        if (MENU_ICONS[itemName]) return MENU_ICONS[itemName];
        const label = normalizeSlug(anchor.textContent || "");
        if (MENU_ICONS[label]) return MENU_ICONS[label];
        return null;
    }

    function syncFactoryDeviceSidebarPlacement(sidebar) {
        const headerText = (sidebar.querySelector(".sidebar-header, .workspace-title, .dropdown-toggle")?.textContent || "").trim();
        const isKtgMaster = headerText.includes("KTG Master Data") || window.location.pathname.includes("/ktg-master-data");
        const isFactoryMgmt = headerText.includes("Factory Management") || window.location.pathname.includes("/factory-management");

        const deviceLink = Array.from(sidebar.querySelectorAll(".standard-sidebar-item a[href]")).find((a) =>
            normalizeSlug((a.getAttribute("href") || "").split("/").filter(Boolean).pop()) === "factory-device"
        );

        if (isFactoryMgmt && deviceLink) {
            const container = deviceLink.closest(".sidebar-item-container") || deviceLink.closest(".standard-sidebar-item");
            if (container) container.style.display = "none";
        }

        if (isKtgMaster && !deviceLink) {
            const factoryAnchor = Array.from(sidebar.querySelectorAll(".standard-sidebar-item a[href]")).find((a) =>
                normalizeSlug((a.getAttribute("href") || "").split("/").filter(Boolean).pop()) === "factory"
            );
            const templateRow = factoryAnchor?.closest(".sidebar-item-container") || factoryAnchor?.closest(".standard-sidebar-item");
            if (templateRow) {
                const clone = templateRow.cloneNode(true);
                const anchor = clone.querySelector("a[href]") || clone.querySelector("a");
                const stdItem = clone.classList.contains("standard-sidebar-item") ? clone : clone.querySelector(".standard-sidebar-item");
                if (stdItem) stdItem.classList.remove("active-sidebar");
                clone.classList.remove("active-sidebar");
                if (anchor) {
                    const baseHref = (factoryAnchor.getAttribute("href") || "/desk/ktg-master-data/factory").replace(/\/factory\/?$/, "/factory-device");
                    anchor.setAttribute("href", baseHref);
                    anchor.removeAttribute("aria-current");
                    const labelEl = anchor.querySelector(".sidebar-item-label");
                    if (labelEl) labelEl.textContent = __("Factory Device");
                    const iconSlot = anchor.querySelector(".sidebar-item-icon");
                    if (iconSlot) {
                        delete iconSlot.dataset.fmIcon;
                        iconSlot.innerHTML = frappe.utils.icon("cpu", "sm");
                        iconSlot.dataset.fmIcon = "cpu";
                    }
                    anchor.addEventListener("click", (e) => {
                        e.preventDefault();
                        frappe.set_route("List", "Factory Device");
                    });
                }
                templateRow.after(clone);
            }
        }
        if (isKtgMaster) {
            const activeRow = Array.from(sidebar.querySelectorAll(".standard-sidebar-item a[href]")).find((a) =>
                normalizeSlug((a.getAttribute("href") || "").split("/").filter(Boolean).pop()) === "factory-device"
            )?.closest(".standard-sidebar-item");
            if (activeRow) {
                activeRow.classList.toggle("active-sidebar", normalizeSlug(window.location.pathname).endsWith("/factory-device"));
            }
        }
    }

    function applySidebarIcons() {
        if (!window.frappe || typeof frappe.utils?.icon !== "function") return;
        const sidebar = document.querySelector(".body-sidebar");
        if (!sidebar) return;

        syncFactoryDeviceSidebarPlacement(sidebar);

        for (const item of sidebar.querySelectorAll(".standard-sidebar-item")) {
            const anchor = item.querySelector("a.item-anchor, a[href]");
            if (!anchor) continue;
            const iconName = resolveIcon(anchor, item);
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
