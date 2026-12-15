"""Remove redundant UQQC, UQQC Report, and QC Desktop Icon pins."""

import frappe


PRESERVED_LABELS = frozenset(("Quality Control", "UQ Quality Control"))
UNPIN_LABELS = frozenset(("UQQC", "UQQC Report", "QC"))
UNPIN_LINKS = frozenset(("UQQC", "uqqc-report", "UQQC Report", "QC", "qc"))


def unpin_uqqc_and_qc_icons():
    """Delete legacy UQQC, UQQC Report, and QC Desktop Icon records."""
    if not frappe.db.exists("DocType", "Desktop Icon"):
        return
    rows = frappe.get_all(
        "Desktop Icon",
        fields=["name", "label", "link_to"],
        limit_page_length=0,
    )
    for row in rows:
        name = (row.get("name") or "").strip()
        label = (row.get("label") or "").strip()
        link_to = (row.get("link_to") or "").strip()
        if label in PRESERVED_LABELS:
            continue
        if name in UNPIN_LABELS or label in UNPIN_LABELS or link_to in UNPIN_LINKS:
            frappe.delete_doc("Desktop Icon", row["name"], ignore_permissions=True, force=True)


def execute():
    unpin_uqqc_and_qc_icons()
    frappe.clear_cache()
