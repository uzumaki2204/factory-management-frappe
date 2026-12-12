(() => {
    const MENU_ICONS = {
        // Pages
        "qlhd-records": "file-text",
        "qlhd-reminders": "bell",
        "cutting-reports": "chart-column",
        "cutting-machine-report-view": "scissors",
        "hanger-report-matrix": "table",
        "productivity-dashboard": "monitor",
        "qc-api-docs": "book-open",
        "spl-po-import": "upload",
        "trim-import": "file-spreadsheet",
        "qc-internal-report": "clipboard-check",
        "uqqc-report": "chart-pie",
        "productivity-entry": "edit",
        "rfid-load-cont-report": "package-check",
        "project-task-calendar": "calendar",
        "project-task-gantt": "sliders-horizontal",
        "project-task-kanban": "columns-3",
        "purchase-approval": "shopping-bag",
        // Reports
        "qc-internal-dataset": "chart-column",
        "qc internal dataset": "chart-column",
        "uqqc-item-summary": "chart-column",
        "uqqc-device-details": "chart-bar",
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
        "qc-defect": "triangle-alert",
        "qc-defect-position": "crosshair",
        "qc-legacy-map": "git-compare",
        "uqqc-inspection-event": "shield-alert",
        "uqqc-defect": "circle-alert",
        "uqqc-defect-position": "map-pin",
        "uqqc-report-daily": "calendar",
        "uqqc-report-lifetime": "database",
        "uqqc-report-state": "activity",
        "uqqc-report-export": "download",
        "api-documentation-service": "server",
        "api-documentation-endpoint": "terminal",
        // Contract Management
        "ktg-contract": "file-text",
        "ktg-contract-party": "users",
        "ktg-contract-document": "folder",
        "ktg-payment-schedule": "credit-card",
        "ktg-reminder": "alarm-clock",
        "ktg-reminder-recipient": "bell",
        "ktg-contract-link": "link-2",
        "ktg-contract-history": "history",
        "ktg-contract-type": "tag",
        "ktg-contract-status": "circle-check",
        "ktg-it-credential": "key-round",
        "contract-settings": "settings",
        // Cutting & Cutting Machine
        "cutting-record": "scissors",
        "cutting-history": "history",
        "cutting-standard": "ruler",
        "cutting-machine-report": "cpu",
        "hanger-report": "layers",
        "cutting-machine-settings": "settings",
        // Dashboard, Productivity, RFID, Project Management
        "productivity-dashboard-device-config": "sliders-horizontal",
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
        "project-task": "square-check",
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

    function patchBootSidebars() {
        const sidebars = window.frappe?.boot?.module_sidebars;
        if (!sidebars || typeof sidebars !== "object") return;

        const fm = sidebars["Factory Management"];
        if (fm && Array.isArray(fm.items)) {
            fm.items = fm.items.filter((it) => it.link_to !== "Factory Device");
        }

        const ktg = sidebars["KTG Master Data"];
        if (ktg && Array.isArray(ktg.items)) {
            const hasFd = ktg.items.some((it) => it.link_type === "DocType" && it.link_to === "Factory Device");
            if (!hasFd) {
                const factoryIdx = ktg.items.findIndex((it) => it.link_to === "Factory");
                const entry = {
                    type: "Link",
                    link_type: "DocType",
                    link_to: "Factory Device",
                    label: "Factory Device",
                    icon: MENU_ICONS["factory-device"],
                };
                if (factoryIdx >= 0) {
                    ktg.items.splice(factoryIdx + 1, 0, entry);
                } else {
                    ktg.items.push(entry);
                }
            }
        }

        for (const sb of Object.values(sidebars)) {
            if (!sb || !Array.isArray(sb.items)) continue;
            for (const it of sb.items) {
                if (it.type === "Section Break") {
                    it.indent = 0;
                    continue;
                }
                const byTarget = normalizeSlug(it.link_to);
                const byLabel = normalizeSlug(it.label);
                const mapped = MENU_ICONS[byTarget] || MENU_ICONS[byLabel];
                if (mapped) {
                    it.icon = mapped;
                }
            }
        }
    }

    function syncFactoryDeviceSidebarPlacement(sidebar) {
        const containerRoot = sidebar.closest(".body-sidebar-container") || document;
        const headerText = (containerRoot.querySelector(".sidebar-header, .workspace-title, .dropdown-toggle")?.textContent || "").trim();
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
                        iconSlot.innerHTML = frappe.utils.icon("cpu", "sm", "", "", "current-color", true);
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
        patchBootSidebars();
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
            iconSlot.innerHTML = frappe.utils.icon(iconName, "sm", "", "", "current-color", true);
            iconSlot.dataset.fmIcon = iconName;
        }
    }

    function watchSidebar() {
        patchBootSidebars();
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

    patchBootSidebars();
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", watchSidebar, { once: true });
    } else {
        watchSidebar();
    }
})();
