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
    "UQQC Item Summary": "chart-column",
    "UQQC Device Details": "chart-bar",
}
DOCK_ITEM_ICONS = {
    "Quality Control": "clipboard-check",
}
WORKSPACE_ICONS = {
    "Quality Control": "clipboard-check",
}
SIDEBAR_HEADER_ICONS = {
    "Quality Control": "clipboard-check",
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
    "QC Knowledge Article": "book-open",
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
    """Populate distinct icons on Dock, Workspace, Sidebar, Page, Report, and DocType items."""
    if frappe.db.exists("DocType", "Dock Item"):
        for target_name, icon in DOCK_ITEM_ICONS.items():
            for row in frappe.get_all(
                "Dock Item",
                filters={"link_to": target_name},
                fields=["name", "icon"],
            ):
                if row.get("icon") != icon:
                    frappe.db.set_value("Dock Item", row["name"], "icon", icon, update_modified=False)

    if frappe.db.exists("DocType", "Workspace"):
        for workspace_name, icon in WORKSPACE_ICONS.items():
            if frappe.db.exists("Workspace", workspace_name):
                current = frappe.db.get_value("Workspace", workspace_name, "icon")
                if current != icon:
                    frappe.db.set_value("Workspace", workspace_name, "icon", icon, update_modified=False)

    for sidebar_dt in ("Sidebar", "Workspace Sidebar"):
        if not frappe.db.exists("DocType", sidebar_dt):
            continue
        for sidebar_name, icon in SIDEBAR_HEADER_ICONS.items():
            if frappe.db.exists(sidebar_dt, sidebar_name):
                current = frappe.db.get_value(sidebar_dt, sidebar_name, "header_icon")
                if current != icon:
                    frappe.db.set_value(sidebar_dt, sidebar_name, "header_icon", icon, update_modified=False)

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


def remove_qc_internal_dataset_report():
    """Remove retired QC Internal Dataset links, pins, and Report document."""
    for parent_dt in ("Workspace Sidebar", "Sidebar"):
        if not frappe.db.exists("DocType", parent_dt) or not frappe.db.exists(parent_dt, "Factory Management"):
            continue
        sidebar = frappe.get_doc(parent_dt, "Factory Management")
        original = list(sidebar.items or [])
        filtered = [
            item for item in original
            if not (getattr(item, "link_type", None) == "Report" and getattr(item, "link_to", None) == "QC Internal Dataset")
        ]
        # Drop the "Reports" section header when no report links remain under it.
        cleaned = []
        for idx, item in enumerate(filtered):
            if getattr(item, "type", None) == "Section Break" and getattr(item, "label", None) == "Reports":
                next_item = filtered[idx + 1] if idx + 1 < len(filtered) else None
                if next_item is None or getattr(next_item, "type", None) == "Section Break" or not getattr(next_item, "child", 0):
                    continue
            cleaned.append(item)
        if len(cleaned) != len(original):
            sidebar.items = cleaned
            for idx, item in enumerate(sidebar.items, start=1):
                item.idx = idx
            sidebar.save(ignore_permissions=True)

    if frappe.db.exists("DocType", "Desktop Icon"):
        for row in frappe.get_all("Desktop Icon", fields=["name", "label", "link_to"], limit_page_length=0):
            if (row.get("label") or "").strip() == "QC Internal Dataset" or (row.get("link_to") or "").strip() == "QC Internal Dataset":
                frappe.delete_doc("Desktop Icon", row["name"], ignore_permissions=True, force=True)

    if frappe.db.exists("DocType", "Report") and frappe.db.exists("Report", "QC Internal Dataset"):
        frappe.delete_doc("Report", "QC Internal Dataset", ignore_permissions=True, force=True)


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
    remove_qc_internal_dataset_report()
    sync_sidebar_icons()
    frappe.clear_cache()
