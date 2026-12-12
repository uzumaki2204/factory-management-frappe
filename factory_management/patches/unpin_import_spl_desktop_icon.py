"""Remove legacy Import SPL desktop pin and sync sidebar page/report icons."""

import frappe


UNPIN_LABELS = ("Import SPL", "SPL PO Import")
UNPIN_LINKS = ("spl-po-import", "Import SPL")

PAGE_ICONS = {
    "qc-api-docs": "book-open",
    "spl-po-import": "upload",
    "trim-import": "file-spreadsheet",
    "qc-internal-report": "clipboard-check",
    "uqqc-report": "pie-chart",
    "cutting-reports": "bar-chart-2",
    "cutting-machine-report-view": "scissors",
    "hanger-report-matrix": "table",
    "productivity-dashboard": "monitor",
    "productivity-entry": "edit",
    "rfid-load-cont-report": "package-check",
}
REPORT_ICONS = {
    "QC Internal Dataset": "bar-chart-2",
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
    """Populate missing or duplicate Page/Report icons in Frappe v16 Workspace Sidebars."""
    for target_dt in ("Workspace Sidebar Item", "Sidebar Item"):
        if not frappe.db.exists("DocType", target_dt):
            continue
        for link_type, icon_map in (("Page", PAGE_ICONS), ("Report", REPORT_ICONS)):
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
    """Remove Factory Device from Factory Management sidebar so it lives under KTG Master Data."""
    for target_dt in ("Workspace Sidebar Item", "Sidebar Item"):
        if not frappe.db.exists("DocType", target_dt):
            continue
        rows = frappe.get_all(
            target_dt,
            filters={"link_type": "DocType", "link_to": "Factory Device", "parent": "Factory Management"},
            fields=["name"],
        )
        for row in rows:
            frappe.delete_doc(target_dt, row["name"], ignore_permissions=True, force=True)


def execute():
    unpin_import_spl()
    sync_sidebar_icons()
    move_factory_device_sidebar_link()
    frappe.clear_cache()
