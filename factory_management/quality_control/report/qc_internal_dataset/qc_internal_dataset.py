"""Script Report backend for QC Internal Dataset."""

from __future__ import annotations

import frappe
from frappe.utils import today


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

QUERY = """
SELECT
    DATE(e.occurred_at) AS occurredDate,
    SUBSTRING(d.device_name, 4, 3) AS qc,
    c.company_code AS companiesCode,
    c.company_name AS companiesName,
    c.name AS companyId,
    f.factory_code AS factoriesCode,
    f.factory_name AS factoriesName,
    f.name AS factoryId,
    COALESCE(lg.group_code, pl.line_code) AS lineGroupsCode,
    COALESCE(lg.group_name, pl.line_name) AS lineGroupsName,
    pl.line_code AS productionLinesCode,
    pl.line_name AS productionLinesName,
    pl.name AS productionLineId,
    cu.customer_code AS customersCode,
    cu.customer_name AS customersName,
    p.product_code AS productsCode,
    p.product_name AS productsName,
    p.name AS productId,
    qd.code AS qcDefectsCode,
    qd.title AS qcDefectsName,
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
WHERE e.occurred_at >= %(from_date)s
  AND e.occurred_at < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)
  AND (COALESCE(%(qc)s, '') = '' OR SUBSTRING(d.device_name, 4, 3) = %(qc)s)
  AND (COALESCE(%(company)s, '') = '' OR c.name = %(company)s)
  AND (COALESCE(%(factory)s, '') = '' OR f.name = %(factory)s)
  AND (COALESCE(%(line_group)s, '') = '' OR lg.name = %(line_group)s)
  AND (COALESCE(%(production_line)s, '') = '' OR pl.name = %(production_line)s)
  AND (COALESCE(%(customer)s, '') = '' OR cu.name = %(customer)s)
  AND (COALESCE(%(product)s, '') = '' OR p.name = %(product)s)
GROUP BY
    DATE(e.occurred_at),
    SUBSTRING(d.device_name, 4, 3),
    c.company_code,
    c.company_name,
    c.name,
    f.factory_code,
    f.factory_name,
    f.name,
    COALESCE(lg.group_code, pl.line_code),
    COALESCE(lg.group_name, pl.line_name),
    pl.line_code,
    pl.line_name,
    pl.name,
    cu.customer_code,
    cu.customer_name,
    p.product_code,
    p.product_name,
    p.name,
    qd.code,
    qd.title,
    e.event_type
ORDER BY
    DATE(e.occurred_at) DESC,
    c.company_name,
    pl.line_code,
    p.product_code,
    qd.code,
    qd.title,
    e.event_type
"""


def _normalize_filters(filters) -> dict[str, str]:
    parsed = frappe._dict(filters or {})
    default_day = str(today())
    from_date = str(parsed.get("from_date") or default_day)
    to_date = str(parsed.get("to_date") or from_date)
    params = {"from_date": from_date, "to_date": to_date}
    for key in OPTIONAL_FILTERS:
        params[key] = str(parsed.get(key) or "")
    return params


def execute(filters=None):
    params = _normalize_filters(filters)
    rows = frappe.db.sql(QUERY, params, as_dict=True)
    return COLUMNS, rows
