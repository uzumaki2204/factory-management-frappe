import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const desk = require("../factory_management/public/js/desktop_shortcuts.js");

test("sorts all 14 Desk app tiles in exact configured order and applies label overrides", () => {
    // Current unsorted order as shown on the Desk screenshot
    const tiles = [
        { href: "/desk/project-management", title: "Dự án" },
        { href: "/desk/contract-management", title: "Contract Management" },
        { href: "/desk/factory-management", title: "Factory Management" },
        { href: "/desk/trim-and-cutting", title: "Cutting" },
        { href: "/desk/finished-good-pack-rfid-scan", title: "Finished Good Pack RFID Scan" },
        { href: "/desk/factory-productivity", title: "Productivity" },
        { href: "/desk/factory-dashboard", title: "Dashboard" },
        { href: "/desk/wiki", title: "Wiki" },
        { href: "/desk/cutting-machine", title: "Cutting Machine" },
        { href: "/desk/build", title: "Framework" },
        { shortcutId: "uqqc", href: "/desk/uqqc", title: "UQQC" },
        { shortcutId: "qc", href: "/desk/quality-control", title: "Quality Control" },
        { shortcutId: "ktg-master-data", href: "/desk/ktg-master-data", title: "Master Data" },
        { shortcutId: "api-management", href: "/desk/api-management", title: "API Management" },
    ];

    const sorted = desk.computeSortedTiles(tiles);
    const renderedTitles = sorted.map(({ tile, rule }) => rule?.label || tile.title);

    assert.deepEqual(renderedTitles, [
        "Master Data",
        "Factory Management",
        "Contract Management",
        "QC",
        "UQQC",
        "Cutting",
        "Cutting Machine",
        "Productivity",
        "Productivity Dashboard",
        "RFID",
        "API Management",
        "Dự án",
        "Wiki",
        "Framework",
    ]);
});

test("places unknown app tiles after the 14 configured apps in original order", () => {
    const tiles = [
        { href: "/desk/custom-z", title: "Custom Z" },
        { href: "/desk/build", title: "Framework" },
        { href: "/desk/custom-a", title: "Custom A" },
        { href: "/desk/factory-management", title: "Factory Management" },
    ];
    const sorted = desk.computeSortedTiles(tiles);
    assert.deepEqual(
        sorted.map(({ tile }) => tile.title),
        ["Factory Management", "Framework", "Custom Z", "Custom A"],
    );
});

test("hides redundant UQQC, UQQC Report, QC, and Import SPL pins without hiding canonical app tiles", () => {
    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/uqqc", title: "UQQC" }), true);
    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/uqqc-report", title: "UQQC Report" }), true);
    assert.equal(desk.isRedundantDesktopPin({ href: "/qc", title: "QC" }), true);
    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/spl-po-import", title: "Import SPL" }), true);

    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/uqqc", title: "UQ Quality Control" }), false);
    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/quality-control", title: "Quality Control" }), false);
    assert.equal(desk.isRedundantDesktopPin({ href: "/desk/quality-control", title: "QC" }), false);
});
