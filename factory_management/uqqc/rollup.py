"""Transactional report counters. Raw events remain the source of truth."""

from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import json

import frappe


EVENT = "UQQC Inspection Event"
DAILY = "UQQC Report Daily"
LIFETIME = "UQQC Report Lifetime"
DIMENSIONS = ("device", "line", "product", "market", "color", "size")
COUNTERS = ("pass_qty", "rework_qty", "defect_qty", "event_count")
FIELDS = (*DIMENSIONS, "event_kind", "quantity", "occurred_at", "uqqc_report_counted")


def clear_after_event_reset():
    """Used only by the existing administrative workflows that remove all events."""
    if frappe.db.exists("DocType", DAILY):
        frappe.db.delete(DAILY)
        frappe.db.delete(LIFETIME)
        frappe.db.set_value("UQQC Report State", "current", {"status": "Ready", "error": ""})


def before_save(doc, method=None):
    """Lock the stored version, including flags changed by the backfill worker."""
    previous = None if doc.flags.in_insert else locked_event(doc.name)
    doc._uqqc_report_previous = previous
    doc.uqqc_report_counted = int(bool(previous and previous.uqqc_report_counted))


def on_update(doc, method=None):
    stored = locked_event(doc.name)
    previous = getattr(doc, "_uqqc_report_previous", None)
    if previous and previous.uqqc_report_counted:
        apply_changes([(previous, -1), (stored, 1)])
    elif stored and not stored.uqqc_report_counted:
        # Read the stored payload: ignore_if_duplicate can also run on_update.
        apply_changes([(stored, 1)])
    if stored and not stored.uqqc_report_counted:
        frappe.db.set_value(EVENT, doc.name, "uqqc_report_counted", 1, update_modified=False)
    doc.uqqc_report_counted = 1


def on_trash(doc, method=None):
    stored = locked_event(doc.name)
    if stored and stored.uqqc_report_counted:
        apply_changes([(stored, -1)])


def after_rename(doc, method=None, old=None, new=None, merge=False):
    """Frappe renames raw Link fields. Rekey the corresponding report groups too."""
    field = {"Factory Device": "device", "Production Line": "line", "Product": "product",
             "Market": "market", "Product Color": "color", "ProductSize": "size"}.get(doc.doctype)
    if not field or not old or old == new:
        return
    for table in (DAILY, LIFETIME):
        fields = ("report_date", *DIMENSIONS) if table == DAILY else DIMENSIONS[:3]
        if field not in fields:
            continue
        cursor = ""
        while True:
            rows = frappe.db.sql(f"SELECT * FROM `tab{table}` WHERE BINARY `{field}` = BINARY %s "
                                 "AND name > %s ORDER BY name LIMIT 500 FOR UPDATE", (old, cursor), as_dict=True)
            if not rows:
                break
            for row in rows:
                row[field] = new
                key = tuple(str(row[name]) for name in fields)
                _increment(table, key, tuple(int(row[name]) for name in COUNTERS))
                frappe.db.delete(table, {"name": row.name})
            cursor = rows[-1].name


def locked_event(name):
    return frappe.db.get_value(EVENT, name, FIELDS, as_dict=True, for_update=True)


def contribution(event):
    """Use the report's fixed UTC+7 boundary, including historical imports."""
    moment = event["occurred_at"]
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    day = (moment + timedelta(hours=7)).date().isoformat()
    dimensions = tuple(str(event.get(field) or "") for field in DIMENSIONS)
    quantities = [0, 0, 0, 1]
    quantities[("pass", "rework", "defect").index(event["event_kind"])] = int(event["quantity"])
    return (day, *dimensions), tuple(quantities)


def apply_changes(changes):
    deltas = defaultdict(lambda: [0, 0, 0, 0])
    for event, sign in changes:
        daily_key, counts = contribution(event)
        for table, key in ((DAILY, daily_key), (LIFETIME, daily_key[1:4])):
            delta = deltas[(table, key)]
            for index, count in enumerate(counts):
                delta[index] += sign * count
    # Consistent row order reduces deadlocks. Bulk upserts also keep historical
    # backfills from issuing one round trip per distinct group.
    for table in (DAILY, LIFETIME):
        entries = [(key, counts) for (target, key), counts in sorted(deltas.items()) if target == table and any(counts)]
        if entries:
            _increment_many(table, entries)


def _increment(table, key, counts):
    _increment_many(table, [(key, counts)])


def _increment_many(table, entries):
    fields = ("report_date", *DIMENSIONS) if table == DAILY else DIMENSIONS[:3]
    columns = ("name", *fields, *COUNTERS)
    values = []
    negative_names = []
    for key, counts in entries:
        name = sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
        values.extend((name, *key, *counts))
        if counts[-1] < 0:
            negative_names.append(name)
    row_placeholder = "(" + ", ".join(["%s"] * len(columns)) + ")"
    # Table and column names come only from the constants above. Atomic upsert
    # avoids check-then-insert races and lost increments across sync workers.
    frappe.db.sql(
        f"INSERT INTO `tab{table}` ({', '.join('`' + field + '`' for field in columns)}) "
        + "VALUES " + ", ".join([row_placeholder] * len(entries)) + " ON DUPLICATE KEY UPDATE "
        + ", ".join(f"`{field}` = `{field}` + VALUES(`{field}`)" for field in COUNTERS),
        values,
    )
    if negative_names:
        placeholders = ", ".join(["%s"] * len(negative_names))
        # nosemgrep: frappe-sql-format-injection -- Only constant SQL identifiers. All caller values are bound.
        frappe.db.sql(f"DELETE FROM `tab{table}` WHERE name IN ({placeholders}) AND event_count = 0", negative_names)
