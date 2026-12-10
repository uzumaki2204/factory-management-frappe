"""Move line master DocTypes to KTG Master Data and rename lines by code."""

from collections import defaultdict

import frappe
from frappe.model.rename_doc import rename_doc

from factory_management.device_registry import message


DOCTYPE = "Production Line"
MAX_NAME_LENGTH = 140


def preview():
    """Return name collisions without changing records."""
    if not frappe.db.exists("DocType", DOCTYPE) or not frappe.db.table_exists(DOCTYPE):
        return {"count": 0, "rename_count": 0, "invalid": [], "duplicates": []}

    rows = frappe.get_all(DOCTYPE, fields=["name", "line_code"], limit_page_length=0)
    codes = defaultdict(list)
    invalid = []
    rename_count = 0
    for row in rows:
        code = row.line_code or ""
        if not code or code != code.strip() or len(code) > MAX_NAME_LENGTH:
            invalid.append(row.name)
            continue
        codes[code.casefold()].append(code)
        rename_count += row.name != code

    duplicates = sorted({values[0] for values in codes.values() if len(values) > 1}, key=str.casefold)
    return {"count": len(rows), "rename_count": rename_count,
            "invalid": sorted(invalid), "duplicates": duplicates}


def _validate():
    state = preview()
    if state["invalid"]:
        frappe.throw(message("error.line_code_invalid"), frappe.ValidationError)
    if state["duplicates"]:
        frappe.throw(message("error.line_code_duplicate").format(code=state["duplicates"][0]),
                     frappe.ValidationError)
    return state


def execute():
    # Production Line now uses hash autoname with company-scoped line_code uniqueness.
    return
