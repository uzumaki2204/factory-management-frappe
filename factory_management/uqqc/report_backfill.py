"""Backfill commits bounded batches. Each marker and its counters are atomic."""

import frappe
from hashlib import sha256

from factory_management.uqqc.report_schema import STATE
from factory_management.uqqc.report_reconcile import validate
from factory_management.uqqc.rollup import EVENT, FIELDS, apply_changes


def run():
    """Safe to retry after a worker stops or a deadlock rolls a batch back."""
    lock_name = "uqqc-backfill-" + sha256(frappe.local.site.encode()).hexdigest()[:32]
    # A connection-scoped lock is released even if a worker is killed. A Redis
    # lease would delay recovery until its timeout after a forced restart.
    if not frappe.db.sql("SELECT GET_LOCK(%s, 0)", (lock_name,))[0][0]:
        return
    try:
        while True:
            if not process_batch():
                # Release the empty pending-range lock before the full check.
                frappe.db.commit()  # nosemgrep: frappe-manual-commit -- Release the empty pending-range lock.
                validate()
                frappe.db.set_value(STATE, "current", {"status": "Ready", "error": ""})
                frappe.db.commit()  # nosemgrep: frappe-manual-commit -- Publish the completed background backfill.
                return
            frappe.db.commit()  # nosemgrep: frappe-manual-commit -- Persist complete background batches for retry.
    except Exception:
        frappe.db.rollback()
        frappe.db.set_value(STATE, "current", {"status": "Failed", "error": frappe.get_traceback()})
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- Preserve background failure status after rollback.
        frappe.log_error(title="UQQC report backfill failed")
        raise
    finally:
        frappe.db.sql("SELECT RELEASE_LOCK(%s)", (lock_name,))


def process_batch(event_names=None):
    """The caller owns the transaction so tests can exercise retries and rollback."""
    subset = " AND name IN %(names)s" if event_names is not None else ""
    params = {"names": tuple(event_names)} if event_names else {}
    if event_names is not None and not event_names:
        return 0
    rows = frappe.db.sql(
        "SELECT name, " + ", ".join(FIELDS) + " FROM `tabUQQC Inspection Event` "
        "WHERE uqqc_report_counted = 0" + subset + " ORDER BY name LIMIT 500 FOR UPDATE", params, as_dict=True,
    )
    apply_changes([(row, 1) for row in rows])
    if rows:
        frappe.db.set_value(EVENT, {"name": ["in", [row.name for row in rows]]}, "uqqc_report_counted", 1,
                            update_modified=False)
    return len(rows)
