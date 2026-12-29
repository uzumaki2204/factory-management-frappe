"""Read-only Flow tools for the factory management Agent."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import frappe
from frappe import _
from frappe.flow import ToolContext, tool

from .constants import DOCTYPE_FIELDS, FACTORY_DOCTYPES, MAX_CONTEXT_CHARS, MAX_LIMIT
from .security import validate_context

_ALLOWED_OPERATORS = frozenset({"=", "!=", "like", "not like", "in", "not in", ">", ">=", "<", "<="})
_CONTEXT_DOCTYPES = (
    "Company",
    "Factory",
    "Production Line",
    "Line Group",
    "Customer",
    "Production Season",
    "Product",
    "Factory Device",
)


@tool
def factory_list_doctypes(*, ctx: ToolContext) -> dict[str, Any]:
    """List the factory record types and readable fields this Agent can search."""
    validate_context(ctx)
    return {
        "doctypes": sorted(FACTORY_DOCTYPES),
        "fields": {dt: list(DOCTYPE_FIELDS[dt]) for dt in sorted(FACTORY_DOCTYPES)},
    }


@tool
def factory_search(
    doctype: str,
    text: str = "",
    limit: int = 20,
    filters: dict[str, Any] | None = None,
    *,
    ctx: ToolContext,
) -> dict[str, Any]:
    """Search permitted factory records using Frappe permissions."""
    validate_context(ctx)
    doctype = _validate_doctype(doctype)
    text = _validate_text(text)
    limit = _validate_limit(limit)
    fields = _allowed_fields(doctype)
    clean_filters = _validate_filters(filters, fields)
    or_filters = [[field, "like", f"%{text}%"] for field in fields] if text else None
    rows = frappe.get_list(
        doctype,
        fields=fields,
        filters=clean_filters,
        or_filters=or_filters,
        page_length=limit,
        order_by="modified desc",
        ignore_permissions=False,
    )
    return {
        "doctype": doctype,
        "count": len(rows),
        "records": [_with_url(doctype, row) for row in rows],
    }


@tool
def factory_get_record(
    doctype: str,
    name: str,
    *,
    ctx: ToolContext,
) -> dict[str, Any]:
    """Fetch one permitted factory record by document name."""
    validate_context(ctx)
    doctype = _validate_doctype(doctype)
    name = _validate_record_name(name)
    fields = _allowed_fields(doctype)
    rows = frappe.get_list(
        doctype,
        fields=fields,
        filters={"name": name},
        page_length=1,
        ignore_permissions=False,
    )
    if not rows:
        return {"doctype": doctype, "found": False, "record": None}
    return {"doctype": doctype, "found": True, "record": _with_url(doctype, rows[0])}


@tool
def factory_context(query: str = "", *, ctx: ToolContext) -> dict[str, Any]:
    """Return a compact read-only overview for a factory question."""
    validate_context(ctx)
    query = _validate_text(query)
    result: dict[str, Any] = {"query": query, "available_doctypes": sorted(FACTORY_DOCTYPES)}
    if query:
        for doctype in _CONTEXT_DOCTYPES:
            rows = factory_search(doctype, query, 5, ctx=ctx)["records"]
            if rows:
                result[doctype] = rows
    return _truncate(result)


def _validate_doctype(doctype: str) -> str:
    if not isinstance(doctype, str) or doctype not in FACTORY_DOCTYPES:
        frappe.throw(_("Unsupported factory DocType"), frappe.ValidationError)
    return doctype


def _validate_text(text: str) -> str:
    if not isinstance(text, str) or len(text) > 200:
        frappe.throw(_("Search text must be a string with at most 200 characters"), frappe.ValidationError)
    return text.strip()


def _validate_record_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip() or len(name) > 140:
        frappe.throw(
            _("Record name must be a non-empty string with at most 140 characters"),
            frappe.ValidationError,
        )
    return name.strip()


def _validate_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        frappe.throw(_("Limit must be an integer from 1 to {0}").format(MAX_LIMIT), frappe.ValidationError)
    return limit


def _validate_filters(filters: dict[str, Any] | None, allowed_fields: list[str]) -> dict[str, Any] | None:
    if filters is None or filters == {}:
        return None
    if not isinstance(filters, dict) or len(filters) > 10:
        frappe.throw(_("Filters must be a dictionary with at most 10 fields"), frappe.ValidationError)
    allowed = set(allowed_fields)
    clean: dict[str, Any] = {}
    for field, value in filters.items():
        if not isinstance(field, str) or field not in allowed:
            frappe.throw(_("Unsupported filter field: {0}").format(field), frappe.ValidationError)
        clean[field] = _validate_filter_value(value)
    return clean


def _validate_filter_value(value: Any) -> Any:
    if _is_scalar(value):
        return value
    if isinstance(value, (list, tuple)) and len(value) == 2:
        op, operand = value
        if not isinstance(op, str) or op not in _ALLOWED_OPERATORS:
            frappe.throw(_("Unsupported filter operator"), frappe.ValidationError)
        if op in ("in", "not in"):
            if (
                not isinstance(operand, (list, tuple))
                or len(operand) > MAX_LIMIT
                or not all(_is_scalar(v) for v in operand)
            ):
                frappe.throw(_("Invalid list filter value"), frappe.ValidationError)
            return [op, list(operand)]
        if _is_scalar(operand):
            return [op, operand]
    frappe.throw(_("Invalid filter value"), frappe.ValidationError)


def _is_scalar(value: Any) -> bool:
    if isinstance(value, str):
        return len(value) <= 200
    return isinstance(value, (int, float, bool))


def _meta_has_field(meta: Any, field: str) -> bool:
    has_field = getattr(meta, "has_field", None)
    if callable(has_field):
        return bool(has_field(field))
    return False


def _allowed_fields(doctype: str) -> list[str]:
    meta = frappe.get_meta(doctype)
    fields = ["name"]
    for field in DOCTYPE_FIELDS.get(doctype, ()):
        if _meta_has_field(meta, field) and field not in fields:
            fields.append(field)
    for field in meta.get_search_fields()[:6]:
        if _meta_has_field(meta, field) and field not in fields:
            fields.append(field)
    return fields


def _with_url(doctype: str, row: Any) -> dict[str, Any]:
    record = dict(row)
    name = record.get("name")
    if name is not None:
        slug = doctype.lower().replace(" ", "-")
        record["url"] = f"/desk/{slug}/{quote(str(name), safe='')}"
    return record


def _truncate(value: dict[str, Any]) -> dict[str, Any]:
    if len(frappe.as_json(value)) <= MAX_CONTEXT_CHARS:
        return value
    return {"query": value["query"], "available_doctypes": value["available_doctypes"], "truncated": True}
