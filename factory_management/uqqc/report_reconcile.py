"""One-time backfill reconciliation against raw events in a consistent snapshot."""

import frappe

from factory_management.uqqc.rollup import COUNTERS, DAILY, DIMENSIONS, LIFETIME


def validate():
    """Raise before publishing Ready if any group differs from its source."""
    dimensions = ("report_date", *DIMENSIONS)
    raw = "SELECT DATE(DATE_ADD(occurred_at, INTERVAL 7 HOUR)) AS report_date, " \
        + ", ".join(DIMENSIONS) + ", " \
        + ", ".join(f"SUM(CASE WHEN event_kind = '{kind}' THEN quantity ELSE 0 END) AS {kind}_qty"
                    for kind in ("pass", "rework", "defect")) \
        + ", COUNT(*) AS event_count FROM `tabUQQC Inspection Event` GROUP BY " + ", ".join(dimensions)
    lifetime = "SELECT device, line, product, " \
        + ", ".join(f"SUM({field}) AS {field}" for field in COUNTERS) \
        + " FROM `tabUQQC Report Daily` GROUP BY device, line, product"
    # Keep every comparison in one statement. This is consistent even when the
    # server uses READ COMMITTED and sync workers keep adding events.
    comparisons = _comparison_sql(raw, DAILY, dimensions) + " UNION ALL " \
        + _comparison_sql(lifetime, LIFETIME, DIMENSIONS[:3])
    if frappe.db.sql("SELECT 1 FROM (" + comparisons + ") mismatches LIMIT 1"):
        raise frappe.ValidationError("UQQC report reconciliation failed. Inspect the report counters before retrying.")


def _comparison_sql(source, table, dimensions):
    joins = " AND ".join(f"COALESCE(expected.`{field}`, '') = actual.`{field}`" for field in dimensions)
    differences = " OR ".join(f"expected.{field} <> actual.{field}" for field in COUNTERS)
    groups = f"SELECT 1 AS mismatch FROM ({source}) expected LEFT JOIN `tab{table}` actual ON {joins} " \
        f"WHERE actual.name IS NULL OR {differences}"
    sums = ", ".join(f"COALESCE(SUM({field}), 0) AS {field}" for field in COUNTERS)
    totals = f"SELECT 1 AS mismatch FROM (SELECT {sums} FROM ({source}) source) expected " \
        f"CROSS JOIN (SELECT {sums} FROM `tab{table}`) actual WHERE {differences}"
    return groups + " UNION ALL " + totals
