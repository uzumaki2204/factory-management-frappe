"""Keep Desk report names while bounding legacy result sizes."""

import frappe

from factory_management.uqqc.report_filters import run_report


def execute(kind, filters):
    filters = dict(filters or {})
    result = run_report(filters.pop("from_date", None), filters.pop("to_date", None), kind, filters, page_size=500)
    message = ""
    if result["next_cursor"]:
        message = frappe._("Showing the first 500 rows. Open UQQC Report for more pages and a complete CSV export.")
    return result["columns"], result["result"], message
