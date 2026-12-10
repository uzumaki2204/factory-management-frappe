"""Enforce company-scoped uniqueness of Production Line codes."""

import frappe

from factory_management.device_registry import message


def validate_unique_line_code(doc, method=None):
    code = (doc.get("line_code") or "").strip()
    if not code:
        frappe.throw(message("error.line_code_invalid"), frappe.ValidationError)

    doc.line_code = code
    company = (doc.get("company") or "").strip()
    doc.company = company or None

    duplicate = frappe.db.sql(
        """
        SELECT name
        FROM `tabProduction Line`
        WHERE LOWER(TRIM(COALESCE(line_code, ''))) = LOWER(%s)
          AND COALESCE(company, '') = %s
          AND name != %s
        LIMIT 1
        """,
        (code, company, doc.name or ""),
    )
    if duplicate:
        key = "error.line_code_company_duplicate" if company else "error.line_code_unscoped_duplicate"
        frappe.throw(message(key).format(code=code, company=company), frappe.ValidationError)
