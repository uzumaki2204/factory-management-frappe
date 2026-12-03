"""Owner-scoped report exports, streamed to private files on a long worker."""

import csv
from pathlib import Path
import json
from uuid import uuid4

import frappe
from frappe import _

from factory_management.uqqc.report_filters import _normalize_report_type, _parse_date_range, _parse_filters, _require_report_access
from factory_management.uqqc.report_model import DEVICE_COLUMNS, FILTER_FIELDS_BY_TYPE, SUMMARY_COLUMNS
from factory_management.uqqc.report_query import DEVICE_KEYS, SUMMARY_KEYS, ReportReader
from factory_management.uqqc.report_schema import EXPORT, require_ready


@frappe.whitelist(methods=["POST"])
def start_export(from_date: str, to_date: str, report_type: str = "summary", filters: str | dict | None = None):
    _require_report_access()
    require_ready()
    kind = _normalize_report_type(report_type)
    start, end = _parse_date_range(from_date, to_date)
    parsed = _parse_filters(filters, FILTER_FIELDS_BY_TYPE[kind])
    doc = frappe.get_doc({"doctype": EXPORT, "status": "Queued",
                          "parameters": json.dumps([kind, start, end, parsed])}).insert(ignore_permissions=True)
    frappe.enqueue("factory_management.uqqc.report_export.run", queue="long", timeout=3600,
                   enqueue_after_commit=True, export_name=doc.name)
    return {"name": doc.name, "status": doc.status}


@frappe.whitelist(methods=["GET"])
def get_export(name: str):
    _require_report_access()
    doc = frappe.get_doc(EXPORT, name)
    if doc.owner != frappe.session.user:
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    return {"name": doc.name, "status": doc.status, "file_url": doc.file_url,
            "error": doc.error, "row_count": doc.row_count}


def run(export_name):
    doc = frappe.get_doc(EXPORT, export_name)
    path = None
    try:
        frappe.set_user(doc.owner)  # nosemgrep: frappe-setuser -- Server-stored owner, followed by a report permission check.
        _require_report_access()
        require_ready()
        frappe.db.set_value(EXPORT, doc.name, "status", "Running")
        frappe.db.commit()  # Publish progress before the background read transaction.
        kind, start, end, filters = json.loads(doc.parameters)
        reader = ReportReader(kind, start, end, filters)
        columns = SUMMARY_COLUMNS if kind == "summary" else DEVICE_COLUMNS
        keys = SUMMARY_KEYS if kind == "summary" else DEVICE_KEYS
        sql = reader.statement() + " ORDER BY " + ", ".join(f"`{key}`" for key in keys)
        filename = "uqqc-report-" + uuid4().hex + ".csv"
        path = Path(frappe.get_site_path("private", "files", filename))
        row_count = write_csv(sql, reader.params, columns, path)
        file_doc = frappe.get_doc({"doctype": "File", "file_name": filename,
                                   "file_url": "/private/files/" + filename, "is_private": 1,
                                   "attached_to_doctype": EXPORT, "attached_to_name": doc.name,
                                   "file_size": path.stat().st_size}).insert(ignore_permissions=True)
        frappe.db.set_value(EXPORT, doc.name, {"status": "Complete", "file_url": file_doc.file_url,
                                              "row_count": row_count, "error": ""})
    except Exception:
        frappe.db.rollback()
        if path:
            path.unlink(missing_ok=True)
        frappe.log_error(title="UQQC report export failed")
        frappe.db.set_value(EXPORT, doc.name, {"status": "Failed", "error": _("Report export failed. Try again.")})
        frappe.db.commit()
        raise


def write_csv(sql, parameters, columns, path):
    """One SQL statement gives the entire export a consistent database snapshot."""
    row_count = 0
    with path.open("x", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow([column["label"] for column in columns])
        with frappe.db.unbuffered_cursor():
            for row in frappe.db.sql(sql, parameters, as_dict=True, as_iterator=True):
                writer.writerow([csv_cell(row.get(column["fieldname"]), column) for column in columns])
                row_count += 1
    return row_count


def cleanup():
    """Keep completed private downloads for seven days."""
    cutoff = frappe.utils.add_days(frappe.utils.now_datetime(), -7)
    jobs = frappe.get_all(EXPORT, filters={"status": ["in", ["Complete", "Failed"]], "modified": ["<", cutoff]},
                          pluck="name", limit_page_length=1000)
    for name in jobs:
        files = frappe.get_all("File", filters={"attached_to_doctype": EXPORT, "attached_to_name": name}, pluck="name")
        for file_name in files:
            frappe.delete_doc("File", file_name, ignore_permissions=True)
        frappe.delete_doc(EXPORT, name, ignore_permissions=True)


def csv_value(value):
    # Spreadsheet programs must not interpret master labels as formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_cell(value, column):
    if column["fieldtype"] == "Int":
        return int(value or 0)
    return csv_value(value)
