"""Backend dataset query for the Quality Control internal report page."""

from __future__ import annotations

from datetime import date, datetime
from hashlib import sha256
import json

import frappe
from frappe.utils import today


ALLOWED_REPORT_ROLES = {"QC Report Reader", "System Manager"}

COLUMNS = [
    {"fieldname": "occurredDate", "label": "occurredDate", "fieldtype": "Date", "width": 90},
    {"fieldname": "qc", "label": "qc", "fieldtype": "Data", "width": 60},
    {"fieldname": "companiesCode", "label": "companiesCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "companiesName", "label": "companiesName", "fieldtype": "Data", "width": 140},
    {"fieldname": "companyId", "label": "companyId", "fieldtype": "Data", "width": 120},
    {"fieldname": "factoriesCode", "label": "factoriesCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "factoriesName", "label": "factoriesName", "fieldtype": "Data", "width": 130},
    {"fieldname": "factoryId", "label": "factoryId", "fieldtype": "Data", "width": 120},
    {"fieldname": "lineGroupsCode", "label": "lineGroupsCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "lineGroupsName", "label": "lineGroupsName", "fieldtype": "Data", "width": 120},
    {"fieldname": "productionLinesCode", "label": "productionLinesCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "productionLinesName", "label": "productionLinesName", "fieldtype": "Data", "width": 120},
    {"fieldname": "productionLineId", "label": "productionLineId", "fieldtype": "Data", "width": 120},
    {"fieldname": "customersCode", "label": "customersCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "customersName", "label": "customersName", "fieldtype": "Data", "width": 130},
    {"fieldname": "productsCode", "label": "productsCode", "fieldtype": "Data", "width": 100},
    {"fieldname": "productsName", "label": "productsName", "fieldtype": "Data", "width": 140},
    {"fieldname": "productId", "label": "productId", "fieldtype": "Data", "width": 120},
    {"fieldname": "qcDefectsCode", "label": "qcDefectsCode", "fieldtype": "Data", "width": 90},
    {"fieldname": "qcDefectsName", "label": "qcDefectsName", "fieldtype": "Data", "width": 160},
    {"fieldname": "eventType", "label": "eventType", "fieldtype": "Data", "width": 120},
    {"fieldname": "quantitySummary", "label": "quantitySummary", "fieldtype": "Int", "width": 100},
]

OPTIONAL_FILTERS = ("qc", "company", "factory", "line_group", "production_line", "customer", "product")
FILTER_PREDICATES = {
    "qc": ("SUBSTRING(d.device_name, 4, 3) = %(qc)s",),
    "company": ("c.name = %(company)s",),
    "factory": ("f.name = %(factory)s",),
    "line_group": ("lg.name = %(line_group)s",),
    # Filter inside idx_qc_occurred_report first while preserving LEFT JOIN match semantics.
    "production_line": ("e.line = %(production_line)s", "pl.name = %(production_line)s"),
    "customer": ("cu.name = %(customer)s",),
    "product": ("e.product = %(product)s", "p.name = %(product)s"),
}

MAX_RANGE_DAYS = 31
CACHE_TTL_SECONDS = 60
CACHE_LOCK_TIMEOUT = 30
CACHE_LOCK_BLOCKING_TIMEOUT = 15
CACHE_PREFIX = "qc_internal_dataset:v1:"


@frappe.whitelist(methods=["POST"])
def get_dataset(filters: str | dict | None = None) -> dict:
    """Return grouped QC internal report columns and rows for authorized Desk users."""
    _require_report_permission()
    parsed = _parse_filters_argument(filters)
    columns, rows = execute(parsed)
    return {"columns": columns, "result": rows}


def execute(filters=None):
    params, force_refresh = _normalize_filters(filters)
    rows = _load_rows(params, force_refresh=force_refresh)
    return COLUMNS, rows


def _require_report_permission():
    user = getattr(getattr(frappe, "session", None), "user", None)
    if not user or user == "Guest":
        _permission_error(_("Bạn cần đăng nhập để xem báo cáo QC nội bộ."))
    if user == "Administrator":
        return
    roles = set(frappe.get_roles(user))
    if not (roles & ALLOWED_REPORT_ROLES):
        _permission_error(_("Bạn không có quyền truy cập báo cáo QC nội bộ."))


def _parse_filters_argument(filters: str | dict | None) -> dict:
    if filters is None or filters == "":
        return {}
    if isinstance(filters, dict):
        return filters
    if isinstance(filters, str):
        try:
            parsed = json.loads(filters)
        except ValueError:
            _validation_error(_("Bộ lọc báo cáo không hợp lệ."))
        if not isinstance(parsed, dict):
            _validation_error(_("Bộ lọc báo cáo không hợp lệ."))
        return parsed
    _validation_error(_("Bộ lọc báo cáo không hợp lệ."))


def _normalize_filters(filters) -> tuple[dict[str, str], bool]:
    parsed = frappe._dict(filters or {})
    default_day = str(today())
    raw_from = parsed.get("from_date") or default_day
    raw_to = parsed.get("to_date") or raw_from
    start = _parse_date(raw_from)
    end = _parse_date(raw_to)
    if start > end:
        _validation_error(_("Từ ngày không được lớn hơn Đến ngày."))
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        _validation_error(
            _("Khoảng ngày tra cứu tối đa {0} ngày. Vui lòng thu hẹp khoảng ngày.").format(MAX_RANGE_DAYS)
        )
    params = {"from_date": start.isoformat(), "to_date": end.isoformat()}
    for key in OPTIONAL_FILTERS:
        value = str(parsed.get(key) or "").strip()
        if value:
            params[key] = value
    return params, _is_truthy(parsed.get("force_refresh"))


def _build_query(params: dict[str, str]) -> tuple[str, dict[str, str]]:
    bound = {"from_date": params["from_date"], "to_date": params["to_date"]}
    clauses = [
        "e.occurred_at >= %(from_date)s",
        "e.occurred_at < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)",
    ]
    for key in OPTIONAL_FILTERS:
        value = params.get(key)
        if not value:
            continue
        bound[key] = value
        clauses.extend(FILTER_PREDICATES[key])

    where_sql = "\n  AND ".join(clauses)

    # Single-pass covering index range scan (idx_qc_occurred_report) with narrow 9-key GROUP BY
    # to avoid double temp-table materialization and keep temp rows compact in memory.
    query = f"""
SELECT
    DATE(e.occurred_at) AS occurredDate,
    SUBSTRING(d.device_name, 4, 3) AS qc,
    MAX(c.company_code) AS companiesCode,
    MAX(c.company_name) AS companiesName,
    c.name AS companyId,
    MAX(f.factory_code) AS factoriesCode,
    MAX(f.factory_name) AS factoriesName,
    f.name AS factoryId,
    MAX(COALESCE(lg.group_code, pl.line_code)) AS lineGroupsCode,
    MAX(COALESCE(lg.group_name, pl.line_name)) AS lineGroupsName,
    MAX(pl.line_code) AS productionLinesCode,
    MAX(pl.line_name) AS productionLinesName,
    pl.name AS productionLineId,
    MAX(cu.customer_code) AS customersCode,
    MAX(cu.customer_name) AS customersName,
    MAX(p.product_code) AS productsCode,
    MAX(p.product_name) AS productsName,
    p.name AS productId,
    MAX(qd.code) AS qcDefectsCode,
    MAX(qd.title) AS qcDefectsName,
    e.event_type AS eventType,
    CAST(SUM(COALESCE(e.quantity_delta, 0)) AS SIGNED) AS quantitySummary
FROM `tabQC Inspection Event` e
INNER JOIN `tabFactory Device` d ON d.name = e.device
LEFT JOIN `tabProduct` p ON p.name = e.product
LEFT JOIN `tabCustomer` cu ON cu.name = p.customer
LEFT JOIN `tabProduction Line` pl ON pl.name = e.line
LEFT JOIN `tabFactory` f ON f.name = COALESCE(pl.factory, d.factory)
LEFT JOIN `tabCompany` c ON c.name = COALESCE(f.company, pl.company, d.company)
LEFT JOIN `tabLine Group Assignment` lga ON lga.line = pl.name AND lga.is_active = 1
LEFT JOIN `tabLine Group` lg ON lg.name = lga.line_group
LEFT JOIN `tabQC Defect` qd ON qd.name = e.defect AND qd.record_type = 'Defect'
WHERE {where_sql}
GROUP BY
    DATE(e.occurred_at),
    SUBSTRING(d.device_name, 4, 3),
    c.name,
    f.name,
    pl.name,
    lg.name,
    p.name,
    qd.name,
    e.event_type
ORDER BY
    occurredDate DESC,
    companiesName,
    productionLinesCode,
    productsCode,
    qcDefectsCode,
    qcDefectsName,
    eventType
"""
    return query, bound


def _query_rows(params: dict[str, str]) -> list[dict]:
    query, bound = _build_query(params)
    # nosemgrep: frappe-sql-format-injection -- Only constant SQL identifiers. All caller values are bound.
    rows = frappe.db.sql(query, bound, as_dict=True)
    return [dict(row) for row in rows]


def _load_rows(params: dict[str, str], *, force_refresh: bool = False) -> list[dict]:
    cache = _cache_client()
    if cache is None:
        return _query_rows(params)

    key = _cache_key(params)
    if not force_refresh:
        cached = _cache_get(cache, key)
        if cached is not None:
            return cached

    lock = _acquire_lock(cache, key)
    try:
        if not force_refresh:
            cached = _cache_get(cache, key)
            if cached is not None:
                return cached
        rows = _query_rows(params)
        _cache_set(cache, key, rows)
        return rows
    finally:
        _release_lock(lock)


def _cache_client():
    cache = getattr(frappe, "cache", None)
    if callable(cache):
        try:
            return cache()
        except Exception:
            return None
    return cache


def _cache_key(params: dict[str, str]) -> str:
    digest = sha256(json.dumps(params, sort_keys=True).encode("utf-8")).hexdigest()
    return f"{CACHE_PREFIX}{digest}"


def _cache_get(cache, key: str):
    try:
        return cache.get_value(key)
    except Exception:
        return None


def _cache_set(cache, key: str, rows: list[dict]):
    try:
        cache.set_value(key, rows, expires_in_sec=CACHE_TTL_SECONDS)
    except Exception:
        pass


def _acquire_lock(cache, key: str):
    lock_factory = getattr(cache, "lock", None)
    if not callable(lock_factory):
        return None
    try:
        make_key = getattr(cache, "make_key", None)
        lock_name = make_key(f"{key}:lock") if callable(make_key) else f"{key}:lock"
        lock = lock_factory(
            lock_name,
            timeout=CACHE_LOCK_TIMEOUT,
            blocking_timeout=CACHE_LOCK_BLOCKING_TIMEOUT,
        )
        return lock if lock.acquire(blocking=True) else None
    except Exception:
        return None


def _release_lock(lock):
    if lock is None:
        return
    try:
        lock.release()
    except Exception:
        pass


def _parse_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except (TypeError, ValueError):
        _validation_error(_("Khoảng ngày không hợp lệ."))


def _is_truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value or "").strip().lower() in {"1", "true", "yes"}


def _(message: str) -> str:
    translate = getattr(frappe, "_", None)
    return translate(message) if callable(translate) else message


def _validation_error(message: str):
    error_type = getattr(frappe, "ValidationError", ValueError)
    throw = getattr(frappe, "throw", None)
    if callable(throw):
        throw(message, error_type)
    raise error_type(message)


def _permission_error(message: str):
    error_type = getattr(frappe, "PermissionError", PermissionError)
    throw = getattr(frappe, "throw", None)
    if callable(throw):
        throw(message, error_type)
    raise error_type(message)
