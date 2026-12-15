(function () {
    const shortcuts = [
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

    // Canonical /desk tile order (1..14) and display label overrides.
    const DESKTOP_TILE_RULES = [
        {
            order: 1,
            shortcutIds: ["ktg-master-data"],
            routes: ["/desk/ktg-master-data"],
            titles: ["master data"],
            label: "Master Data",
        },
        {
            order: 2,
            routes: ["/desk/factory-management"],
            titles: ["factory management"],
        },
        {
            order: 3,
            routes: ["/desk/contract-management"],
            titles: ["contract management"],
        },
        {
            order: 4,
            shortcutIds: ["qc"],
            routes: ["/desk/quality-control"],
            titles: ["quality control", "qc"],
            label: "QC",
        },
        {
            order: 5,
            shortcutIds: ["uqqc"],
            routes: ["/desk/uqqc"],
            titles: ["uqqc"],
        },
        {
            order: 6,
            routes: ["/desk/trim-and-cutting", "/desk/cutting"],
            titles: ["cutting"],
        },
        {
            order: 7,
            routes: ["/desk/cutting-machine"],
            titles: ["cutting machine"],
        },
        {
            order: 8,
            routes: ["/desk/factory-productivity", "/desk/productivity"],
            titles: ["productivity", "factory productivity"],
        },
        {
            order: 9,
            routes: ["/desk/factory-dashboard", "/desk/productivity-dashboard"],
            titles: ["dashboard", "factory dashboard", "productivity dashboard"],
            label: "Productivity Dashboard",
        },
        {
            order: 10,
            routes: ["/desk/finished-good-pack-rfid-scan"],
            titles: ["finished good pack rfid scan", "rfid"],
            label: "RFID",
        },
        {
            order: 11,
            shortcutIds: ["api-management"],
            routes: ["/desk/api-management"],
            titles: ["api management"],
        },
        {
            order: 12,
            routes: ["/desk/project-management"],
            titles: ["dự án", "project management"],
        },
        {
            order: 13,
            routes: ["/desk/wiki", "/wiki"],
            titles: ["wiki"],
        },
        {
            order: 14,
            routes: ["/desk/framework", "/desk/build", "/app/build"],
            titles: ["framework"],
        },
    ];

    function normalizeText(value) {
        return String(value || "")
            .trim()
            .replace(/\s+/g, " ")
            .toLowerCase();
    }

    function normalizeRoute(rawHref) {
        const raw = String(rawHref || "").trim();
        if (!raw) return "";
        try {
            const pathname = new URL(raw, "http://localhost").pathname;
            return pathname.replace(/\/+$/, "").toLowerCase();
        } catch (_) {
            return raw.split(/[?#]/)[0].replace(/\/+$/, "").toLowerCase();
        }
    }

    function resolveTileRule({ shortcutId = "", href = "", title = "" }) {
        const sid = normalizeText(shortcutId);
        const route = normalizeRoute(href);
        const label = normalizeText(title);

        for (const rule of DESKTOP_TILE_RULES) {
            if (sid && rule.shortcutIds?.includes(sid)) return rule;
            if (route && rule.routes?.includes(route)) return rule;
        }
        for (const rule of DESKTOP_TILE_RULES) {
            if (label && rule.titles?.includes(label)) return rule;
        }
        return null;
    }

    function computeSortedTiles(tiles) {
        return tiles
            .map((tile, index) => {
                const rule = resolveTileRule(tile);
                return {
                    tile,
                    rule,
                    order: rule ? rule.order : 1000 + index,
                    index,
                };
            })
            .sort((a, b) => a.order - b.order || a.index - b.index);
    }

    function readTileMeta(tile) {
        const link = tile.querySelector("a.icon-link, a.icon-title, a[href]") || (tile.tagName === "A" ? tile : null);
        const titleEl = tile.querySelector(".icon-title");
        return {
            shortcutId: tile.dataset?.factoryShortcut || "",
            href: link?.getAttribute("href") || "",
            title: titleEl ? titleEl.textContent : tile.textContent,
            titleEl,
        };
    }

    function isRedundantDesktopPin({ href = "", title = "" }) {
        const route = normalizeRoute(href);
        const rawTitle = String(title || "").trim();
        if (href.includes("spl-po-import") || rawTitle === "Import SPL") return true;
        if (href.includes("uqqc-report") || rawTitle === "UQQC Report") return true;
        if (rawTitle === "UQQC") return true;
        // Canonical Quality Control tile (/desk/quality-control) is relabeled to "QC" by applyLabelsAndOrder.
        if (rawTitle === "QC" && route !== "/desk/quality-control") return true;
        return false;
    }

    function hideRedundantSplPin(grid) {
        for (const item of grid.querySelectorAll(".desktop-icon, a")) {
            const href = item.getAttribute("href") || item.querySelector("a")?.getAttribute("href") || "";
            const title = (item.textContent || "").trim();
            if (isRedundantDesktopPin({ href, title })) {
                const tile = item.closest(".desktop-icon") || item;
                if (!tile.dataset.factoryShortcut && tile.style.display !== "none") {
                    tile.style.display = "none";
                }
            }
        }
    }

    function ensureDesktopStylesLoaded() {
        if (typeof document === "undefined") return;
        const head = document.head || document.documentElement;
        if (!head) return;

        // Re-append stylesheet after Frappe desktop CSS so full multi-line titles win cascade order.
        const href = "/assets/factory_management/css/desktop_shortcuts.css";
        let link = head.querySelector(`link[href^="${href}"]`);
        if (!link) {
            link = document.createElement("link");
            link.rel = "stylesheet";
            link.href = href;
            head.appendChild(link);
        } else if (head.lastElementChild !== link && !head.dataset.fmDesktopCssMoved) {
            head.dataset.fmDesktopCssMoved = "1";
            head.appendChild(link);
        }
    }

    function applyLabelsAndOrder(grid) {
        ensureDesktopStylesLoaded();
        const directTiles = Array.from(grid.children).filter((child) => child.nodeType === 1);
        if (!directTiles.length) return;

        const descriptors = directTiles.map((el) => ({ el, ...readTileMeta(el) }));
        const sorted = computeSortedTiles(descriptors);

        for (const { tile, rule } of sorted) {
            if (rule?.label && tile.titleEl) {
                const desired = typeof __ === "function" ? __(rule.label) : rule.label;
                if (tile.titleEl.textContent.trim() !== desired) {
                    tile.titleEl.textContent = desired;
                }
            }
            if (tile.titleEl) {
                tile.titleEl.style.whiteSpace = "normal";
                tile.titleEl.style.overflow = "visible";
                tile.titleEl.style.textOverflow = "unset";
                tile.titleEl.style.wordBreak = "break-word";
                tile.titleEl.style.maxWidth = "100%";
            }
            const captionEl = tile.el.querySelector(".icon-caption");
            if (captionEl) {
                captionEl.style.height = "auto";
                captionEl.style.whiteSpace = "normal";
                captionEl.style.width = "100%";
            }
            tile.el.style.width = "100%";
            tile.el.style.height = "auto";
        }

        const desiredOrder = sorted.map((entry) => entry.tile.el);
        const needsReorder = desiredOrder.some((el, idx) => directTiles[idx] !== el);
        if (needsReorder) {
            for (const el of desiredOrder) {
                grid.appendChild(el);
            }
        }
    }

    let isApplying = false;

    function addShortcuts() {
        if (isApplying) return;
        const grid = document.querySelector(".desktop-container .icons-container .icons");
        if (!grid || !window.frappe || typeof frappe.render_template !== "function") return;

        isApplying = true;
        try {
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

            applyLabelsAndOrder(grid);
        } finally {
            isApplying = false;
        }
    }

    function watchDesk() {
        const root = document.body || document.documentElement;
        if (!root) return;

        addShortcuts();
        const observer = new MutationObserver(addShortcuts);
        observer.observe(root, { childList: true, subtree: true });
    }

    if (typeof document !== "undefined") {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", watchDesk, { once: true });
        } else {
            watchDesk();
        }
    }

    if (typeof module !== "undefined" && module.exports) {
        module.exports = {
            DESKTOP_TILE_RULES,
            shortcuts,
            resolveTileRule,
            computeSortedTiles,
            isRedundantDesktopPin,
        };
    }
})();
