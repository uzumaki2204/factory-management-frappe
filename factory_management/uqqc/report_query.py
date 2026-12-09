"""Bounded report reads over transactional daily and lifetime counters."""

from hashlib import sha256
import json

import frappe

from factory_management.uqqc.report_model import BASE_FROM, DATE_RANGE_WHERE, DEVICE_JOINS, FILTER_COLUMN_MAP, QC_EXPR


SUMMARY_KEYS = ("occurredOn", "deviceQc", "companyCode", "sampleCode")
DEVICE_KEYS = ("companyName", "occurredOn", "deviceQc", "deviceName", "sampleCode", "marketName", "colorCode", "sizeLabel")
OPTION_FIELDS = {
    "qc": (QC_EXPR, QC_EXPR),
    "company": ("company.name", "company.company_name"),
    "product": ("product.name", "CONCAT(COALESCE(product.product_code, ''), ' (', COALESCE(product.product_name, ''), ')')"),
    "device": ("e.device", "device.device_name"),
    "market": ("e.market", "market.name_en"),
    "color": ("e.color", "CONCAT(COALESCE(color.color_code, ''), ' (', COALESCE(color.color_name, ''), ')')"),
    "size": ("e.size", "size.size_label"),
}


class ReportReader:
    def __init__(self, kind, start, end, filters):
        self.kind = kind
        self.filters = filters
        self.params = {"from_date": start, "to_date": end}
        self.identity = sha256(json.dumps([kind, start, end, filters], sort_keys=True).encode()).hexdigest()

    def page(self, cursor=None, page_size=100):
        keys = SUMMARY_KEYS if self.kind == "summary" else DEVICE_KEYS
        params = dict(self.params)
        where = ""
        if cursor:
            try:
                decoded = json.loads(cursor)
                values = decoded["values"]
                if not isinstance(values, list) or decoded["query"] != self.identity or len(values) != len(keys):
                    raise ValueError
                if not all(isinstance(value, str) and len(value) <= 1024 for value in values):
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                frappe.throw(frappe._("Invalid report cursor."), frappe.ValidationError)
            params.update({f"cursor_{i}": value for i, value in enumerate(values)})
            where = "WHERE (" + ", ".join(f"r.`{key}`" for key in keys) + ") > (" \
                + ", ".join(f"%(cursor_{i})s" for i in range(len(keys))) + ")"
        sql = self.statement()
        params.update(self.params)
        params["page_limit"] = page_size + 1
        order = ", ".join(f"r.`{key}`" for key in keys)
        # nosemgrep: frappe-sql-format-injection -- Only constant SQL identifiers. All caller values are bound.
        rows = frappe.db.sql(f"SELECT r.* FROM ({sql}) r {where} ORDER BY {order} LIMIT %(page_limit)s",
                             params, as_dict=True)
        more = len(rows) > page_size
        rows = rows[:page_size]
        next_cursor = None
        if more:
            next_cursor = json.dumps({"query": self.identity, "values": [str(rows[-1][key]) for key in keys]})
        return {"result": rows, "next_cursor": next_cursor}

    def statement(self):
        where = self._where()
        dimensions = ["COALESCE(company.company_name, '') AS companyName", "e.report_date AS occurredOn",
                      f"{QC_EXPR} AS deviceQc", "COALESCE(product.product_code, '') AS sampleCode"]
        if self.kind == "device":
            dimensions += ["COALESCE(device.device_name, '') AS deviceName", "COALESCE(market.name_en, '') AS marketName",
                           "COALESCE(color.color_code, '') AS colorCode", "COALESCE(size.size_label, '') AS sizeLabel"]
        else:
            dimensions += ["COALESCE(company.company_code, '') AS companyCode"]
        group = ", ".join(DEVICE_KEYS if self.kind == "device" else (*SUMMARY_KEYS, "companyName"))
        daily = "SELECT " + ", ".join(dimensions) + ", " + _sums() + " " + BASE_FROM \
            + (DEVICE_JOINS if self.kind == "device" else "") \
            + f" WHERE {DATE_RANGE_WHERE} AND e.event_count > 0 {where} GROUP BY {group}"
        if self.kind == "device":
            return daily
        lifetime_from = BASE_FROM.replace("`tabUQQC Report Daily`", "`tabUQQC Report Lifetime`")
        # The original contract shares lifetime totals by displayed product code,
        # even if multiple master IDs have the same code.
        lifetime_where = self._where(skip="product")
        totals = f"SELECT {QC_EXPR} AS deviceQc, COALESCE(company.company_code, '') AS companyCode, " \
            f"COALESCE(product.product_code, '') AS sampleCode, {_sums('total')} {lifetime_from} " \
            f"WHERE e.event_count > 0 {lifetime_where} GROUP BY deviceQc, companyCode, sampleCode"
        return f"""SELECT daily.*, daily.pass + daily.defect AS inspected,
            CASE WHEN daily.pass + daily.defect = 0 THEN 0
                 ELSE ROUND(100.0 * daily.defect / (daily.pass + daily.defect), 2) END AS defectRate,
            COALESCE(totals.totalPass, 0) AS totalPass, COALESCE(totals.totalRework, 0) AS totalRework,
            COALESCE(totals.totalDefect, 0) AS totalDefect,
            COALESCE(totals.totalPass, 0) + COALESCE(totals.totalDefect, 0) AS totalInspected,
            CASE WHEN COALESCE(totals.totalPass, 0) + COALESCE(totals.totalDefect, 0) = 0 THEN 0
                 ELSE ROUND(100.0 * totals.totalDefect / (totals.totalPass + totals.totalDefect), 2) END AS totalDefectRate
            FROM ({daily}) daily LEFT JOIN ({totals}) totals
              ON totals.deviceQc = daily.deviceQc AND totals.companyCode = daily.companyCode
              AND totals.sampleCode = daily.sampleCode"""

    def metrics(self):
        # Period totals include every matching row, independent of the current page.
        sql = self.statement()
        sums = ", ".join(f"COALESCE(SUM(r.`{key}`), 0) AS `{key}`" for key in ("pass", "rework", "defect"))
        # nosemgrep: frappe-sql-format-injection -- Only constant SQL identifiers. All caller values are bound.
        metrics = dict(frappe.db.sql(f"SELECT {sums} FROM ({sql}) r", self.params, as_dict=True)[0])
        metrics = {key: int(value or 0) for key, value in metrics.items()}
        metrics["inspected"] = metrics["pass"] + metrics["defect"]
        metrics["defectRate"] = round(100 * metrics["defect"] / metrics["inspected"], 2) if metrics["inspected"] else 0
        if self.kind == "summary":
            # Lifetime values repeat on each day. Sum each QC/company/product only once.
            distinct = f"SELECT deviceQc, companyCode, sampleCode, MAX(totalPass) AS totalPass, " \
                f"MAX(totalRework) AS totalRework, MAX(totalDefect) AS totalDefect FROM ({sql}) r " \
                "GROUP BY deviceQc, companyCode, sampleCode"
            sums = ", ".join(f"COALESCE(SUM(r.{key}), 0) AS {key}" for key in ("totalPass", "totalRework", "totalDefect"))
            # nosemgrep: frappe-sql-format-injection -- Only constant SQL identifiers. All caller values are bound.
            row = frappe.db.sql(f"SELECT {sums} FROM ({distinct}) r", self.params, as_dict=True)[0]
            metrics.update({key: int(value or 0) for key, value in row.items()})
            metrics["totalInspected"] = metrics["totalPass"] + metrics["totalDefect"]
        return metrics

    def options(self, field, search="", after=None):
        value, label = OPTION_FIELDS[field]
        where = self._where(skip=field)
        company_scope = " AND COALESCE(company.contract_management_only, 0) = 0" if field == "company" else ""
        self.params.update({"search": "%" + search[:100] + "%", "after": after or ""})
        sql = f"SELECT DISTINCT COALESCE({value}, '') AS value, COALESCE({label}, '') AS label " \
            f"{BASE_FROM}{DEVICE_JOINS if self.kind == 'device' else ''} " \
            f"WHERE {DATE_RANGE_WHERE} AND e.event_count > 0 {company_scope}{where}"
        rows = frappe.db.sql(f"SELECT * FROM ({sql}) options WHERE value <> '' AND value > %(after)s "
                             "AND label LIKE %(search)s ORDER BY value LIMIT 101", self.params, as_dict=True)
        return {"options": rows[:100], "next_after": rows[99]["value"] if len(rows) > 100 else None}

    def valid_values(self, field):
        value = OPTION_FIELDS[field][0]
        where = self._where()
        sql = f"SELECT DISTINCT {value} AS value {BASE_FROM}" \
            + (DEVICE_JOINS if self.kind == "device" else "") \
            + f" WHERE {DATE_RANGE_WHERE} AND e.event_count > 0 {where} LIMIT 100"
        return {row["value"] for row in frappe.db.sql(sql, self.params, as_dict=True)}

    def _where(self, skip=None):
        clauses = []
        for field, values in self.filters.items():
            if field == skip:
                continue
            expression = QC_EXPR if field == "qc" else FILTER_COLUMN_MAP[field]
            placeholders = []
            for index, value in enumerate(values):
                key = f"{field}_{index}"
                placeholders.append(f"%({key})s")
                self.params[key] = value
            clauses.append(f"{expression} IN ({', '.join(placeholders)})")
        return "".join(" AND " + clause for clause in clauses)


def _sums(prefix=""):
    return ", ".join(f"SUM(e.{kind}_qty) AS `{prefix + kind.title() if prefix else kind}`"
                     for kind in ("pass", "rework", "defect"))
