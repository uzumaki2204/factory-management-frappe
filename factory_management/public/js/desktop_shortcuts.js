(function () {
    const shortcuts = [
        {
            id: "uqqc",
            label: "UQQC",
            logo: "/assets/factory_management/uqqc/icon.svg",
            href: "/desk/uqqc",
            roles: ["QC Report Reader", "UQQC Catalog Manager", "System Manager"],
        },
        {
            id: "qc",
            label: "Quality Control",
            logo: "/assets/factory_management/images/qc-desktop.svg",
            href: "/desk/quality-control",
            roles: ["QC Report Reader", "System Manager"],
        },
        {
            id: "ktg-master-data",
            label: "Master Data",
            logo: "/assets/factory_management/images/master-data-desktop.svg",
            href: "/desk/ktg-master-data",
            systemManagerOnly: true,
        },
        {
            id: "api-management",
            label: "API Management",
            logo: "/assets/factory_management/images/api-management-desktop.svg",
            href: "/desk/api-management",
            systemManagerOnly: true,
        },
    ];

    let currentGrid = null;

    function hideRedundantSplPin(grid) {
        for (const item of grid.querySelectorAll(".desktop-icon, a")) {
            const href = item.getAttribute("href") || item.querySelector("a")?.getAttribute("href") || "";
            const title = (item.textContent || "").trim();
            if (href.includes("spl-po-import") || title === "Import SPL" || title === "UQQC Report") {
                const tile = item.closest(".desktop-icon") || item;
                if (!tile.dataset.factoryShortcut) {
                    tile.style.display = "none";
                }
            }
        }
    }

    function addShortcuts() {
        const grid = document.querySelector(".desktop-container .icons-container .icons");
        if (!grid || !window.frappe || typeof frappe.render_template !== "function") return;
        if (!frappe.is_mobile?.()) {
            grid.style.removeProperty("grid-template-columns");
        }
        grid.classList.add("factory-management-shortcuts");
        hideRedundantSplPin(grid);

        const isSystemManager = frappe.session?.user === "Administrator" ||
            frappe.user?.has_role?.("System Manager") === true;
        const visibleShortcuts = shortcuts.filter(
            (shortcut) => (!shortcut.systemManagerOnly || isSystemManager) &&
                (!shortcut.roles || shortcut.roles.some((role) => frappe.user?.has_role?.(role)))
        );

        if (grid === currentGrid && visibleShortcuts.every(
            (shortcut) => grid.querySelector(`[data-factory-shortcut="${shortcut.id}"]`)
        )) return;
        currentGrid = grid;

        for (const shortcut of visibleShortcuts) {
            if (grid.querySelector(`[data-factory-shortcut="${shortcut.id}"]`)) continue;

            const markup = frappe.render_template("desktop_icon", {
                icon: { label: __(shortcut.label), logo_url: shortcut.logo },
            });
            const tile = document.createElement("div");
            tile.innerHTML = markup.trim();
            const icon = tile.firstElementChild;
            if (!icon) continue;

            icon.dataset.factoryShortcut = shortcut.id;
            for (const link of icon.querySelectorAll(".icon-link, .icon-title")) {
                link.setAttribute("href", shortcut.href);
                if (shortcut.newTab) {
                    link.setAttribute("target", "_blank");
                    link.setAttribute("rel", "noopener noreferrer");
                }
            }
            grid.appendChild(icon);
        }
    }

    function watchDesk() {
        const root = document.body || document.documentElement;
        if (!root) return;

        addShortcuts();
        const observer = new MutationObserver(addShortcuts);
        observer.observe(root, { childList: true, subtree: true });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", watchDesk, { once: true });
    } else {
        watchDesk();
    }
})();
