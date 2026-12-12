"""Create private report storage and enqueue resumable historical backfill."""

import frappe
import time

from factory_management.uqqc.rollup import COUNTERS, DAILY, DIMENSIONS, EVENT, LIFETIME


STATE = "UQQC Report State"
EXPORT = "UQQC Report Export"


def ensure():
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

    create_custom_fields({EVENT: [{
        "fieldname": "uqqc_report_counted", "label": "Report Counted", "fieldtype": "Check",
        "default": "0", "hidden": 1, "read_only": 1, "no_copy": 1,
    }]})
    for table, dimensions, title_field in (
        (DAILY, ("report_date", *DIMENSIONS), "report_date"),
        (LIFETIME, DIMENSIONS[:3], "product"),
    ):
        table_fields = (
            [_field(name, "Date" if name == "report_date" else "Data", in_list_view=1) for name in dimensions]
            + [_field(name, "Int", default="0", in_list_view=1) for name in COUNTERS]
        )
        _doctype(table, table_fields, title_field=title_field)
        for counter in COUNTERS:
            _ensure_bigint(table, counter)
    _doctype(STATE, [_field("status", in_list_view=1), _field("error", "Small Text", in_list_view=1)], title_field="status")
    _doctype(EXPORT, [
        _field("status", in_list_view=1),
        _field("parameters", "Long Text", in_list_view=1),
        _field("file_url", "Small Text", in_list_view=1),
        _field("error", "Small Text", in_list_view=1),
        _field("row_count", "Int", in_list_view=1),
    ], title_field="status")
    _ensure_bigint(EXPORT, "row_count")
    ensure_index(EVENT, ["uqqc_report_counted"], "uqqc_report_pending")
    for fields, name in ((("report_date",), "uqqc_daily_date"),
                         (("product", "report_date"), "uqqc_daily_product_date"),
                         (("line", "report_date"), "uqqc_daily_line_date"),
                         (("device", "report_date"), "uqqc_daily_device_date")):
        ensure_index(DAILY, list(fields), name)
    ensure_index(LIFETIME, ["product"], "uqqc_lifetime_product")
    ensure_index(LIFETIME, ["device"], "uqqc_lifetime_device")
    ensure_index(LIFETIME, ["line"], "uqqc_lifetime_line")
    if not frappe.db.exists(STATE, "current"):
        frappe.get_doc({"doctype": STATE, "status": "Building"}).insert(ignore_permissions=True, set_name="current")
    for report in ("uqqc_item_summary", "uqqc_device_details"):
        frappe.reload_doc("uqqc", "report", report, force=True)
    enqueue_backfill()


def enqueue_backfill():
    if frappe.db.get_value(STATE, "current", "status") == "Building":
        # A new minute can recover an abandoned RQ job after a worker is killed.
        # The database lock in run() still permits only one active backfill.
        frappe.enqueue("factory_management.uqqc.report_backfill.run", queue="long", timeout=3600,
                       job_id=f"uqqc-report-backfill-{int(time.time()) // 60}",
                       deduplicate=True, enqueue_after_commit=True)


def retry_backfill():
    """Administrative CLI recovery after inspecting the failure in Report State."""
    frappe.only_for("System Manager")
    frappe.db.set_value(STATE, "current", {"status": "Building", "error": ""})
    enqueue_backfill()


def require_ready():
    if frappe.db.get_value(STATE, "current", "status") != "Ready":
        frappe.throw(frappe._("UQQC report is preparing historical data. Try again after the backfill finishes."))


def ensure_index(doctype, fields, name):
    """Avoid redundant ALTER TABLE work on populated report and event tables."""
    rows = frappe.db.sql(
        "SELECT INDEX_NAME AS index_name, COLUMN_NAME AS column_name FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s ORDER BY INDEX_NAME, SEQ_IN_INDEX",
        ("tab" + doctype,), as_dict=True,
    )
    indexes = {}
    for row in rows:
        indexes.setdefault(row.index_name, []).append(row.column_name)
    if any(columns[:len(fields)] == list(fields) for columns in indexes.values()):
        return
    frappe.db.add_index(doctype, fields, name)


def _field(name, kind="Data", **extra):
    return {"fieldname": name, "label": name.replace("_", " ").title(), "fieldtype": kind, **extra}


def _ensure_bigint(doctype, field):
    # Frappe v16 maps Long Int in the DB driver but does not accept it as a
    # DocField type. Keep Int metadata and explicitly preserve 64-bit storage.
    if not frappe.db.get_column_type(doctype, field).lower().startswith("bigint"):
        frappe.db.change_column_type(doctype, field, "bigint(20)")


def _doctype(name, fields, title_field=None):
    from factory_management.install import ensure_default_list_view_settings

    if not frappe.db.exists("DocType", name):
        payload = {
            "doctype": "DocType", "name": name, "module": "UQQC", "custom": 1,
            "autoname": "hash", "fields": fields, "permissions": ([{
                "role": "All", "read": 1, "if_owner": 1,
            }] if name == EXPORT else []),
        }
        if title_field:
            payload["title_field"] = title_field
        frappe.get_doc(payload).insert(ignore_permissions=True)
    else:
        doc = frappe.get_doc("DocType", name)
        changed = False
        if title_field and doc.title_field != title_field:
            doc.title_field = title_field
            changed = True
        if not any(getattr(row, "in_list_view", 0) for row in doc.fields):
            wanted = {row["fieldname"] for row in fields if row.get("in_list_view")}
            for row in doc.fields:
                if row.fieldname in wanted and not row.in_list_view:
                    row.in_list_view = 1
                    changed = True
        if changed:
            doc.save(ignore_permissions=True)

    list_fields = [row for row in fields if row.get("in_list_view")]
    if len(list_fields) > 4:
        ensure_default_list_view_settings(name, list_fields)
