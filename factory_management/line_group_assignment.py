"""Helpers for Line Group merge creation and Line Group Assignment sync."""

import uuid

import frappe


def ensure_assignment_uid(doc, method=None):
    if doc.is_new() and not str(doc.get("assignment_uid") or "").strip():
        doc.assignment_uid = str(uuid.uuid4())


def _clean(value):
    return str(value or "").strip()


def validate_line_group(doc, method=None):
    """Validate 2-line selection on Line Group and align Company/Factory scope."""
    line_1 = _clean(doc.get("line_1"))
    line_2 = _clean(doc.get("line_2"))
    if not line_1 and not line_2:
        return

    if not line_1 or not line_2:
        frappe.throw(frappe._("Please select both Line 1 and Line 2."))
    if line_1 == line_2:
        frappe.throw(frappe._("Line 1 and Line 2 must be different production lines."))

    line_rows = {
        line: frappe.db.get_value("Production Line", line, ["company", "factory"], as_dict=True)
        for line in (line_1, line_2)
    }
    first = line_rows[line_1] or {}
    if not _clean(doc.get("company")) and _clean(first.get("company")):
        doc.company = first.get("company")
    if not _clean(doc.get("factory")) and _clean(first.get("factory")):
        doc.factory = first.get("factory")

    group_company = _clean(doc.get("company"))
    group_factory = _clean(doc.get("factory"))
    for line in (line_1, line_2):
        row = line_rows.get(line)
        if not row:
            frappe.throw(frappe._("Selected production lines must belong to the same Company and Factory as the Line Group."))
        if group_company and _clean(row.get("company")) != group_company:
            frappe.throw(frappe._("Selected production lines must belong to the same Company and Factory as the Line Group."))
        if group_factory and _clean(row.get("factory")) != group_factory:
            frappe.throw(frappe._("Selected production lines must belong to the same Company and Factory as the Line Group."))


def sync_line_group_assignments(doc, method=None):
    """Synchronize selected Line 1 and Line 2 on Line Group into Line Group Assignment."""
    line_1 = _clean(doc.get("line_1"))
    line_2 = _clean(doc.get("line_2"))
    if not line_1 or not line_2:
        return

    selected = [line_1, line_2]
    active_flag = int(bool(doc.get("is_active")))
    existing = frappe.get_all(
        "Line Group Assignment",
        filters={"line_group": doc.name},
        fields=["name", "line", "is_active"],
        limit_page_length=200,
    )
    by_line = {}
    for row in existing:
        by_line.setdefault(row["line"], row)

    for line in selected:
        if line in by_line:
            row = by_line[line]
            if int(bool(row.get("is_active"))) != active_flag:
                frappe.db.set_value("Line Group Assignment", row["name"], "is_active", active_flag)
        else:
            frappe.get_doc({
                "doctype": "Line Group Assignment",
                "line": line,
                "line_group": doc.name,
                "is_active": active_flag,
            }).insert(ignore_permissions=True)

    for row in existing:
        if row["line"] not in selected and int(bool(row.get("is_active"))):
            frappe.db.set_value("Line Group Assignment", row["name"], "is_active", 0)
