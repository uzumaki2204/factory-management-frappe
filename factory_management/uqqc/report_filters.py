"""Authenticated UQQC report, filter search and cursor endpoints."""

import json

import frappe
from frappe import _

from factory_management.uqqc.report_model import DEVICE_COLUMNS, FILTER_FIELDS_BY_TYPE, REPORT_ROLES, SUMMARY_COLUMNS
from factory_management.uqqc.report_query import ReportReader
from factory_management.uqqc.report_schema import require_ready


@frappe.whitelist(methods=["GET", "POST"])
def resolve_filters(from_date: str, to_date: str, report_type: str = "summary",
                    filters: str | dict | None = None, changed_field: str | None = None):
    """Keep the edited field, then clear older selections unsupported by its tuples."""
    _require_report_access()
    require_ready()
    kind = _normalize_report_type(report_type)
    start, end = _parse_date_range(from_date, to_date)
    fields = FILTER_FIELDS_BY_TYPE[kind]
    parsed = _parse_filters(filters, fields)
    order = ([changed_field] if changed_field in fields else []) + [field for field in fields if field != changed_field]
    kept = {}
    for field in order:
        if parsed.get(field):
            candidates = {**kept, field: parsed[field]}
            available = ReportReader(kind, start, end, candidates).valid_values(field)
            values = tuple(value for value in parsed[field] if value in available)
            if values:
                kept[field] = values
    return {"filters": kept}


@frappe.whitelist(methods=["GET", "POST"])
def get_filter_options(report_type: str = "summary", from_date: str | None = None,
                       to_date: str | None = None, field: str = "product", filters: str | dict | None = None,
                       search: str = "", after: str | None = None):
    _require_report_access()
    kind = _normalize_report_type(report_type)
    start, end = _parse_date_range(from_date, to_date)
    parsed = _parse_filters(filters, FILTER_FIELDS_BY_TYPE[kind])
    if field not in FILTER_FIELDS_BY_TYPE[kind]:
        frappe.throw(_("Invalid report filter."), frappe.ValidationError)
    require_ready()
    return ReportReader(kind, start, end, parsed).options(field, search, after)


@frappe.whitelist(methods=["GET", "POST"])
def run_report(from_date: str | None = None, to_date: str | None = None,
               report_type: str = "summary", filters: str | dict | None = None,
               cursor: str | None = None, page_size: int = 100):
    _require_report_access()
    kind = _normalize_report_type(report_type)
    start, end = _parse_date_range(from_date, to_date)
    parsed = _parse_filters(filters, FILTER_FIELDS_BY_TYPE[kind])
    if type(page_size) is not int or not 1 <= page_size <= 500:
        frappe.throw(_("Page size must be between 1 and 500."), frappe.ValidationError)
    require_ready()
    reader = ReportReader(kind, start, end, parsed)
    result = reader.page(cursor, page_size)
    result["columns"] = SUMMARY_COLUMNS if kind == "summary" else DEVICE_COLUMNS
    result["result"] = _format_rows(result["result"], result["columns"])
    result["metrics"] = reader.metrics()
    return result


def _require_report_access():
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    if user == "Administrator":
        return
    roles = set(frappe.get_roles(user))
    if roles.intersection(REPORT_ROLES):
        return
    if frappe.has_permission("UQQC Inspection Event", "report"):
        return
    frappe.throw(_("Not permitted"), frappe.PermissionError)


def _normalize_report_type(report_type):
    kind = str(report_type or "summary").strip().lower()
    if kind not in FILTER_FIELDS_BY_TYPE:
        frappe.throw(_("Invalid UQQC report type."), frappe.ValidationError)
    return kind


def _parse_date_range(raw_from, raw_to):
    if not raw_from or not raw_to:
        frappe.throw(_("Choose both report dates."), frappe.ValidationError)
    try:
        start = frappe.utils.getdate(str(raw_from).strip())
        end = frappe.utils.getdate(str(raw_to).strip())
    except (TypeError, ValueError):
        frappe.throw(_("Choose valid report dates."), frappe.ValidationError)
    if start > end:
        frappe.throw(_("The start date must be on or before the end date."), frappe.ValidationError)
    return start.isoformat(), end.isoformat()


def _parse_filters(raw_filters, allowed_fields):
    if isinstance(raw_filters, str):
        try:
            raw_filters = json.loads(raw_filters) if raw_filters.strip() else {}
        except json.JSONDecodeError:
            frappe.throw(_("Invalid report filters."), frappe.ValidationError)
    if raw_filters is None:
        return {}
    if not isinstance(raw_filters, dict):
        frappe.throw(_("Invalid report filters."), frappe.ValidationError)

    parsed = {}
    for field in allowed_fields:
        values = _normalize_values(raw_filters.get(field))
        if len(values) > 100:
            frappe.throw(_("Select at most 100 values per filter."), frappe.ValidationError)
        if values:
            parsed[field] = tuple(values)
    return parsed


def _normalize_values(raw):
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                decoded = json.loads(text)
                if isinstance(decoded, list):
                    raw = decoded
                else:
                    raw = [text]
            except json.JSONDecodeError:
                raw = [text]
        else:
            raw = [text]
    elif not isinstance(raw, (list, tuple, set)):
        raw = [raw]

    return list(dict.fromkeys(
        str(item).strip()
        for item in raw
        if item is not None and str(item).strip()
    ))


def _format_rows(rows, columns):
    int_fields = {col["fieldname"] for col in columns if col["fieldtype"] == "Int"}
    float_fields = {col["fieldname"] for col in columns if col["fieldtype"] in ("Float", "Percent")}
    date_fields = {col["fieldname"] for col in columns if col["fieldtype"] == "Date"}

    formatted = []
    for row in rows:
        item = dict(row)
        for key in int_fields:
            item[key] = int(item.get(key) or 0)
        for key in float_fields:
            item[key] = float(item.get(key) or 0)
        for key in date_fields:
            val = item.get(key)
            if hasattr(val, "isoformat"):
                item[key] = val.isoformat()[:10]
            elif val is not None:
                item[key] = str(val)[:10]
        formatted.append(item)
    return formatted
