"""Grouped MariaDB reads for QCBrother reports."""

from datetime import date, timezone

import frappe

from .model import ReportSourceError, clean, po_key
from .service import ReportService


BASE = """
    JOIN `tabFactory Device` device ON device.name = e.device
    JOIN `tabProduction Line` line ON line.name = e.line AND line.company = device.company
    JOIN `tabCompany` company ON company.name = line.company
    JOIN `tabProduct` product ON product.name = e.product
"""
VARIANTS = """
    JOIN `tabMarket` market ON market.name = e.market
    JOIN `tabProduct Color` color ON color.name = e.color
    JOIN `tabProductSize` size ON size.name = e.size
"""
KINDS = ("pass", "rework", "defect")
CORE = {"deviceNo": "device.device_name", "companyCode": "company.company_code",
        "companyName": "company.company_name", "sampleCode": "product.product_code"}
VARIANT_COLUMNS = {"countryCode": "market.code", "countryName": "market.name_en",
                   "colorCode": "color.color_code", "sizeCode": "size.size_code", "sizeName": "size.size_label"}
DETAILS = {"factoryCode": "factory.factory_code", "lineCode": "line.line_code",
           "lineName": "line.line_name", "defectCode": "defect.code", "defectName": "defect.title",
           "positionCode": "pos.code", "positionName": "pos.title"}


class UqqcReportService(ReportService):
    def _sources(self, query, mode):
        return self.repository.events(query, mode)

    def _totals(self, query, samples):
        return self.repository.events(query, "totals", samples)


class UqqcRepository:
    def __init__(self, company_id_code=None):
        self.company_id_code = company_id_code
        self._rollups = None

    def events(self, query, mode="summary", samples=None):
        if (query.company_id and not self.company_id_code) or query.event_no not in ("", "PASS", "REWORK"):
            return
        filters, values = self._filters(query)
        if samples is not None and not query.sample_code:
            # Include every master ID that projects to a requested sample, including duplicate codes.
            ids = tuple(row["name"] for row in _rows("SELECT name, product_code FROM `tabProduct`", ())
                        if clean(row["product_code"]) in samples)
            if not ids:
                return
            filters.append(f"e.product IN ({_placeholders(len(ids))})")
            values.extend(ids)

        totals, summary = mode == "totals", mode == "summary"
        columns, joins = dict(CORE), BASE
        group_ids = "e.device, e.line, e.product"
        offset = None if totals else _offset_seconds(query)
        if not totals:
            columns.update(VARIANT_COLUMNS)
            joins += VARIANTS
            group_ids += ", e.market, e.color, e.size"

        rollup = not summary and (totals or offset == 25200) and self._rollup_ready()
        if rollup and totals:
            # Lifetime drops variant IDs. Preserve raw totals if scoped groups have missing masters.
            rollup = not _rows("SELECT 1 FROM `tabUQQC Report Daily` e " + BASE
                               + VARIANTS.replace("JOIN", "LEFT JOIN") + " WHERE e.event_count > 0 AND ("
                               "market.name IS NULL OR color.name IS NULL OR size.name IS NULL)"
                               + _and(filters) + " LIMIT 1", values)
        if rollup:
            table = "tabUQQC Report Lifetime" if totals else "tabUQQC Report Daily"
            filters.append("e.event_count > 0")
            if not totals:
                columns["occurredAt"] = "e.report_date"
                filters.append("e.report_date BETWEEN %s AND %s")
                values.extend((query.begin, query.end))
            counters = [f"SUM(e.{kind}_qty) AS `{kind}`" for kind in KINDS]
        else:
            table = "tabUQQC Inspection Event"
            joins += " LEFT JOIN `tabUQQC Defect` defect ON defect.name = e.defect "
            if totals:
                joins += VARIANTS  # Missing variants were excluded by the original inner joins.
            else:
                columns["occurredAt"] = "e.occurred_at" if offset is None else (
                    f"DATE(DATE_ADD(e.occurred_at, INTERVAL {offset} SECOND))")
                filters.append("e.occurred_at >= %s AND e.occurred_at < %s")
                values.extend(query.bounds())
            filters.append("(e.event_kind IN ('pass', 'rework') OR (e.event_kind = 'defect' AND defect.name IS NOT NULL))")
            if query.event_no:
                filters.append("e.event_kind = %s")
                values.append(query.event_no.lower())
            if summary:
                joins += " LEFT JOIN `tabFactory` factory ON factory.name = line.factory " \
                         " LEFT JOIN `tabUQQC Defect Position` pos ON pos.name = e.defect_position "
                columns.update(DETAILS, eventNo="CASE e.event_kind WHEN 'pass' THEN 'PASS' "
                               "WHEN 'rework' THEN 'REWORK' ELSE '' END")
                group_ids += ", e.defect, e.defect_position"
                counters = ["SUM(e.quantity) AS quantity"]
            else:
                counters = [f"SUM(CASE WHEN e.event_kind = '{kind}' THEN e.quantity ELSE 0 END) AS `{kind}`"
                            for kind in KINDS]

        # Master IDs prevent case-insensitive SQL grouping from merging distinct display values.
        selection = ", ".join([*(f"{expr} AS `{key}`" for key, expr in columns.items()), *counters])
        groups = ", ".join(f"`{key}`" for key in columns)
        for row in _rows(f"SELECT {selection} FROM `{table}` e {joins} WHERE 1=1"
                         + _and(filters) + f" GROUP BY {group_ids}, {groups}", values):
            if summary:
                yield row
            else:
                for kind in KINDS:
                    if row[kind] or kind == "pass":  # Preserve groups whose counts net to zero.
                        yield dict(row, eventNo="" if kind == "defect" else kind.upper(), quantity=row[kind])

    def _rollup_ready(self):
        if self._rollups is None:
            state = frappe.db.get_value("UQQC Report State", "current", "status", ignore=True)
            # Rollups lack defect IDs. Probe distinct IDs through the (event_kind, defect) index.
            self._rollups = state == "Ready" and not _rows("""
                SELECT 1 FROM (SELECT DISTINCT defect FROM `tabUQQC Inspection Event`
                                WHERE event_kind = 'defect') defect_ids
                  LEFT JOIN `tabUQQC Defect` defect ON defect.name = defect_ids.defect
                 WHERE defect.name IS NULL LIMIT 1
            """, ())
        return self._rollups

    def _filters(self, query):
        filters, values = [], []
        for predicate, value in (("company.company_code = %s", self.company_id_code if query.company_id else None),
                                 ("company.company_code = %s", query.company_code),
                                 ("LOCATE(%s, UPPER(device.device_name)) > 0", query.qc),
                                 ("product.product_code = %s", query.sample_code)):
            if value:
                filters.append(predicate)
                values.append(value)
        return filters, values

    def order_details(self, keys):
        statement = """
            SELECT item.parent AS `purchaseOrderId`, item.sample_code AS `sampleCode`,
                   market.code AS `countryCode`, color.color_code AS `colorCode`,
                   size.size_code AS `sizeCode`, po.po_number AS `poNumber`,
                   item.order_qty AS `orderQty`
              FROM `tabSPL Purchase Order Item` item
              JOIN `tabSPL Purchase Order` po ON po.name = item.parent
              JOIN `tabMarket` market ON market.name = po.market
              JOIN `tabProduct Color` color ON color.name = item.product_color
              JOIN `tabProductSize` size ON size.name = item.size
             WHERE item.parenttype = 'SPL Purchase Order'
               AND item.parentfield = 'items'
               AND item.sample_code IN ({})
               AND (item.sample_code, market.code, color.color_code, size.size_code) IN ({})
        """
        keys = sorted(keys)
        for start in range(0, len(keys), 500):
            batch = keys[start:start + 500]
            requested = set(batch)
            samples = sorted({key[0] for key in batch})
            tuples = ", ".join(["(%s, %s, %s, %s)"] * len(batch))
            rows = _rows(statement.format(_placeholders(len(samples)), tuples),
                         [*samples, *(value for key in batch for value in key)])
            yield from (row for row in rows if po_key(row) in requested)

    def order_revisions(self, numbers):
        if not numbers:
            return []
        values = sorted(numbers)
        placeholders = ", ".join(["%s"] * len(values))
        statement = """
            SELECT po.name AS `id`, po.po_number AS `poNumber`,
                   po.revision_no AS `revisionNo`, po.status AS `status`,
                   po.document_status_external AS `documentStatus`
              FROM `tabSPL Purchase Order` po
             WHERE po.po_number IN ({})
        """.format(placeholders)
        return _rows(statement, values)


def _offset_seconds(query):
    if isinstance(query.zone, timezone):
        offset = query.zone.utcoffset(None).total_seconds()
        return int(offset) if offset.is_integer() else None
    # ponytail: group by timestamp for other IANA zones; Python applies all historical transitions.
    if getattr(query.zone, "key", None) == "Asia/Ho_Chi_Minh" and query.begin >= date(1976, 1, 1):
        return 25200
    return None


def _and(filters):
    return "".join(" AND " + predicate for predicate in filters)


def _placeholders(count):
    return ", ".join(["%s"] * count)


def _rows(statement, values):
    try:
        return frappe.db.sql(statement, values, as_dict=True)
    except Exception:
        raise ReportSourceError("QCBROTHER_UQQC_UNAVAILABLE") from None
