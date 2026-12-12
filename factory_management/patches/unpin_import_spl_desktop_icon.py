"""Remove legacy Import SPL pin, move Factory Device sidebar link, and sync menu icons."""

import frappe


UNPIN_LABELS = ("Import SPL", "SPL PO Import")
UNPIN_LINKS = ("spl-po-import", "Import SPL")

PAGE_ICONS = {
    "qc-api-docs": "book-open",
    "spl-po-import": "upload",
    "trim-import": "file-spreadsheet",
    "qc-internal-report": "clipboard-check",
    "uqqc-report": "chart-pie",
    "cutting-reports": "chart-column",
    "cutting-machine-report-view": "scissors",
    "hanger-report-matrix": "table",
    "productivity-dashboard": "monitor",
    "productivity-entry": "edit",
    "rfid-load-cont-report": "package-check",
}
REPORT_ICONS = {
    "QC Internal Dataset": "chart-column",
    "UQQC Item Summary": "chart-column",
    "UQQC Device Details": "chart-bar",
}
DOCTYPE_ICONS = {
    "Company": "building",
    "Customer": "users",
    "Department": "briefcase",
    "Factory": "factory",
    "Factory Device": "cpu",
    "Production Line": "activity",
    "Line Group": "git-merge",
    "Line Group Assignment": "link",
    "Market": "globe",
    "Product": "package",
    "Product Color": "palette",
    "Product Variant": "layers",
    "Production Season": "calendar",
    "ProductSize": "ruler",
    "Factory Data Epoch": "history",
    "Time Slot": "clock",
    "SPL Purchase Order": "shopping-cart",
    "SPL Import Run": "file-check",
    "SPL Import Settings": "settings",
    "Trim": "scissors",
    "Trim Import Run": "file-check",
    "QC Inspection Event": "clipboard-list",
    "QC Favorite": "star",
    "QC Defect": "triangle-alert",
    "QC Defect Position": "crosshair",
    "QC Legacy Map": "git-compare",
    "UQQC Inspection Event": "shield-alert",
    "UQQC Defect": "circle-alert",
    "UQQC Defect Position": "map-pin",
    "UQQC Report Daily": "calendar",
    "UQQC Report Lifetime": "database",
    "UQQC Report State": "activity",
    "UQQC Report Export": "download",
    "API Documentation Service": "server",
    "API Documentation Endpoint": "terminal",
}


def unpin_import_spl():
    """Remove standalone Import SPL desktop pins already covered in Factory Management."""
    if not frappe.db.exists("DocType", "Desktop Icon"):
        return
    rows = frappe.get_all(
        "Desktop Icon",
        fields=["name", "label", "link_to"],
        limit_page_length=0,
    )
    for row in rows:
        label = (row.get("label") or "").strip()
        link_to = (row.get("link_to") or "").strip()
        if row.get("name") in UNPIN_LABELS or label in UNPIN_LABELS or link_to in UNPIN_LINKS:
            frappe.delete_doc("Desktop Icon", row["name"], ignore_permissions=True, force=True)


def sync_sidebar_icons():
    """Populate distinct icons on Page, Report, and DocType items in Frappe v16 sidebars."""
    for target_dt in ("Workspace Sidebar Item", "Sidebar Item"):
        if not frappe.db.exists("DocType", target_dt):
            continue
        for link_type, icon_map in (("Page", PAGE_ICONS), ("Report", REPORT_ICONS), ("DocType", DOCTYPE_ICONS)):
            for target_name, icon in icon_map.items():
                rows = frappe.get_all(
                    target_dt,
                    filters={"link_type": link_type, "link_to": target_name},
                    fields=["name", "icon"],
                )
                for row in rows:
                    if row.get("icon") != icon:
                        frappe.db.set_value(target_dt, row["name"], "icon", icon, update_modified=False)


def move_factory_device_sidebar_link():
    """Move Factory Device from Factory Management sidebar into KTG Master Data sidebar."""
    for parent_dt, item_dt in (("Workspace Sidebar", "Workspace Sidebar Item"), ("Sidebar", "Sidebar Item")):
        if not frappe.db.exists("DocType", item_dt):
            continue
        for row in frappe.get_all(
            item_dt,
            filters={"link_type": "DocType", "link_to": "Factory Device", "parent": "Factory Management"},
            fields=["name"],
        ):
            frappe.delete_doc(item_dt, row["name"], ignore_permissions=True, force=True)

        if frappe.db.exists("DocType", parent_dt) and frappe.db.exists(parent_dt, "KTG Master Data"):
            existing = frappe.get_all(
                item_dt,
                filters={"parent": "KTG Master Data", "link_type": "DocType", "link_to": "Factory Device"},
                fields=["name"],
            )
            if not existing:
                sidebar = frappe.get_doc(parent_dt, "KTG Master Data")
                insert_idx = next(
                    (i + 1 for i, item in enumerate(sidebar.items) if item.link_to == "Factory"),
                    len(sidebar.items),
                )
                sidebar.append("items", {
                    "type": "Link",
                    "label": "Factory Device",
                    "link_type": "DocType",
                    "link_to": "Factory Device",
                    "icon": DOCTYPE_ICONS["Factory Device"],
                    "child": 0,
                })
                new_item = sidebar.items.pop()
                sidebar.items.insert(insert_idx, new_item)
                for idx, item in enumerate(sidebar.items, start=1):
                    item.idx = idx
                sidebar.save(ignore_permissions=True)


def execute():
    unpin_import_spl()
    move_factory_device_sidebar_link()
    sync_sidebar_icons()
    frappe.clear_cache()
