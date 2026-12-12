"""Execute report SQL and counter mutations on an isolated relational fixture.

SQLite translates only bind/upsert syntax. MariaDB/Frappe lifecycle coverage
is in factory_management.uqqc.test_report_rollups.
"""

import importlib.util
from pathlib import Path
import re
import sqlite3
import sys
import types
import unittest
from unittest.mock import patch


ROOT = Path(__file__).parents[1]


class AttrDict(dict):
    __getattr__ = dict.get


class Database:
    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.create_function("LOCATE", 2, lambda needle, haystack: (haystack or "").find(needle) + 1)
        self.connection.create_function("CONCAT", -1, lambda *parts: "".join(str(part) for part in parts))

    def sql(self, statement, values=(), as_dict=False):
        statement = statement.replace("DATE(DATE_ADD(occurred_at, INTERVAL 7 HOUR))", "DATE(occurred_at, '+7 hours')")
        statement = re.sub(r"%\((\w+)\)s", r":\1", statement).replace("%s", "?")
        statement = statement.replace("ON DUPLICATE KEY UPDATE", "ON CONFLICT(name) DO UPDATE SET")
        statement = re.sub(r"VALUES\(`(\w+)`\)", r"excluded.\1", statement)
        cursor = self.connection.execute(statement, values)
        return [AttrDict(row) if as_dict else tuple(row) for row in cursor.fetchall()]

    def get_value(self, table, name, fields, **kwargs):
        rows = self.sql(f"SELECT {', '.join(fields)} FROM `tab{table}` WHERE name = ?", (name,), as_dict=True)
        return rows[0] if rows else None

    def set_value(self, table, name, field, value, **kwargs):
        self.sql(f"UPDATE `tab{table}` SET `{field}` = ? WHERE name = ?", (value, name))


def load_module(name, frappe):
    spec = importlib.util.spec_from_file_location("rollup_test_" + name, ROOT / "factory_management/uqqc" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"frappe": frappe}):
        spec.loader.exec_module(module)
    return module


class RollupQueryTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.frappe = types.SimpleNamespace(db=self.db, _=lambda value: value, ValidationError=ValueError,
                                            throw=lambda message, kind: (_ for _ in ()).throw(kind(message)))
        self.rollup = load_module("rollup", self.frappe)
        self.query = load_module("report_query", self.frappe)
        schemas = {
            "Company": "name TEXT PRIMARY KEY, company_code TEXT, company_name TEXT",
            "Production Line": "name TEXT PRIMARY KEY, company TEXT",
            "Factory Device": "name TEXT PRIMARY KEY, company TEXT, device_name TEXT",
            "Product": "name TEXT PRIMARY KEY, product_code TEXT, product_name TEXT",
            "Market": "name TEXT PRIMARY KEY, name_en TEXT",
            "Product Color": "name TEXT PRIMARY KEY, color_code TEXT, color_name TEXT",
            "ProductSize": "name TEXT PRIMARY KEY, size_label TEXT",
        }
        for table in (self.rollup.DAILY, self.rollup.LIFETIME):
            fields = ("report_date", *self.rollup.DIMENSIONS) if table == self.rollup.DAILY else self.rollup.DIMENSIONS[:3]
            schemas[table] = "name TEXT PRIMARY KEY, " + ", ".join(field + " TEXT" for field in fields) + ", " \
                + ", ".join(field + " INTEGER" for field in self.rollup.COUNTERS)
        schemas[self.rollup.EVENT] = "name TEXT PRIMARY KEY, " \
            + ", ".join(field + (" INTEGER" if field in ("quantity", "uqqc_report_counted") else " TEXT") for field in self.rollup.FIELDS)
        for table, fields in schemas.items():
            self.db.sql(f"CREATE TABLE `tab{table}` ({fields})")
        for statement in (
            "INSERT INTO `tabCompany` VALUES ('C', 'CO', 'Company')",
            "INSERT INTO `tabProduction Line` VALUES ('L', 'C')",
            "INSERT INTO `tabFactory Device` VALUES ('D', 'C', 'abcQC2defQC1')",
            "INSERT INTO `tabProduct` VALUES ('P', 'STYLE', 'Shirt')",
            "INSERT INTO `tabMarket` VALUES ('US', 'USA')",
            "INSERT INTO `tabProduct Color` VALUES ('RED', 'RED', 'Red')",
            "INSERT INTO `tabProductSize` VALUES ('S', 'Small')",
        ):
            self.db.sql(statement)
        self.db.connection.commit()

    def tearDown(self):
        self.db.connection.close()

    def event(self, occurred="2026-10-05 17:00:00", kind="pass", quantity=1, **values):
        return AttrDict(device="D", line="L", product="P", market="US", color="RED", size="S",
                        occurred_at=occurred, event_kind=kind, quantity=quantity, **values)

    def reader(self, kind="summary", start="2026-10-06", end="2026-10-07", filters=None):
        return self.query.ReportReader(kind, start, end, filters or {})

    def test_lifetime_and_footer_are_independent_of_dates_and_page(self):
        self.rollup.apply_changes([(self.event("2020-01-01 00:00:00", quantity=300), 1),
                                   (self.event(quantity=2), 1),
                                   (self.event("2026-10-06 17:00:00", "defect", 3), 1)])
        reader = self.reader()
        first = reader.page(page_size=1)
        second = reader.page(first["next_cursor"], page_size=1)
        self.assertEqual([first["result"][0]["occurredOn"], second["result"][0]["occurredOn"]],
                         ["2026-10-06", "2026-10-07"])
        self.assertIsNone(second["next_cursor"])
        self.assertEqual(first["result"][0]["totalPass"], 302)
        self.assertEqual(first["result"][0]["deviceQc"], "QC2")
        metrics = reader.metrics()
        self.assertEqual((metrics["pass"], metrics["defect"], metrics["totalPass"], metrics["totalDefect"]), (2, 3, 302, 3))

    def test_edits_delete_empty_groups_and_rollback_is_atomic(self):
        original = self.event(quantity=7)
        changed = self.event("2026-10-06 17:00:00", "rework", 4)
        self.rollup.apply_changes([(original, 1)])
        self.rollup.apply_changes([(original, -1), (changed, 1)])
        self.assertEqual(self.reader("device").page()["result"][0]["rework"], 4)
        self.assertEqual(len(self.reader("device").page()["result"]), 1)
        self.db.connection.commit()
        self.rollup.apply_changes([(changed, -1)])
        self.assertEqual(self.reader().page()["result"], [])
        self.db.connection.rollback()
        self.assertEqual(self.reader().metrics()["rework"], 4)

    def test_summary_keeps_lifetime_grouped_by_displayed_product_code(self):
        self.db.sql("INSERT INTO `tabProduct` VALUES ('P2', 'STYLE', 'Other master with same code')")
        other = self.event(quantity=20)
        other["product"] = "P2"
        self.rollup.apply_changes([(self.event(quantity=3), 1), (other, 1)])
        filtered_reader = self.reader(filters={"product": ("P",)})
        row = filtered_reader.page()["result"][0]
        self.assertEqual((row["pass"], row["totalPass"]), (3, 23))
        metrics = filtered_reader.metrics()
        self.assertEqual((metrics["pass"], metrics["totalPass"], metrics["totalInspected"]), (3, 23, 23))

    def test_summary_metrics_empty_period_skips_lifetime_query_and_deduplicates_days(self):
        self.rollup.apply_changes([
            (self.event("2020-01-01 00:00:00", quantity=100), 1),
            (self.event("2026-10-05 17:00:00", quantity=4), 1),
            (self.event("2026-10-06 17:00:00", "rework", 2), 1),
        ])
        statements = []
        original_sql = self.db.sql

        def recording_sql(statement, values=(), as_dict=False):
            statements.append(statement)
            return original_sql(statement, values, as_dict=as_dict)

        self.db.sql = recording_sql
        try:
            empty = self.reader(start="2026-11-01", end="2026-11-02").metrics()
            self.assertEqual((empty["pass"], empty["totalPass"], empty["totalInspected"]), (0, 0, 0))
            self.assertEqual(len(statements), 1)
            self.assertNotIn("tabUQQC Report Lifetime", statements[0])

            statements.clear()
            filled = self.reader().metrics()
            self.assertEqual((filled["pass"], filled["rework"], filled["totalPass"], filled["totalRework"]), (4, 2, 104, 2))
            self.assertEqual(len(statements), 2)
            self.assertNotIn("tabUQQC Report Lifetime", statements[0])
            self.assertIn("tabUQQC Report Lifetime", statements[1])
        finally:
            self.db.sql = original_sql

    def test_bound_filter_search_and_cursor_mismatch(self):
        self.rollup.apply_changes([(self.event(), 1)])
        self.assertEqual(self.reader(filters={"product": ("P' OR 1=1--",)}).page()["result"], [])
        self.assertEqual(self.reader().options("product", "Shirt")["options"][0]["value"], "P")
        self.assertEqual(self.reader().options("product", "absent")["options"], [])
        for cursor in ('{}', '[]', 'null', '{"query":"wrong","values":[]}'):
            with self.subTest(cursor=cursor), self.assertRaises(ValueError):
                self.reader().page(cursor)

    def test_duplicate_insert_hook_does_not_count_again(self):
        event = self.event(uqqc_report_counted=0)
        fields = ("name", *self.rollup.FIELDS)
        self.db.sql("INSERT INTO `tabUQQC Inspection Event` (" + ", ".join(fields) + ") VALUES ("
                    + ", ".join("?" for _ in fields) + ")", ("event", *(event[field] for field in self.rollup.FIELDS)))
        doc = types.SimpleNamespace(name="event")
        self.rollup.on_update(doc)
        self.rollup.on_update(doc)
        self.assertEqual(self.reader().metrics()["pass"], 1)

    def test_backfill_reconciliation_detects_wrong_counters_and_extra_groups(self):
        event = self.event(quantity=4, uqqc_report_counted=1)
        fields = ("name", *self.rollup.FIELDS)
        self.db.sql("INSERT INTO `tabUQQC Inspection Event` (" + ", ".join(fields) + ") VALUES ("
                    + ", ".join("?" for _ in fields) + ")", ("event", *(event[field] for field in self.rollup.FIELDS)))
        self.rollup.apply_changes([(event, 1)])
        reconcile = load_module("report_reconcile", self.frappe)
        reconcile.validate()
        self.db.sql("UPDATE `tabUQQC Report Lifetime` SET pass_qty = pass_qty + 1")
        with self.assertRaises(ValueError):
            reconcile.validate()
        self.db.sql("UPDATE `tabUQQC Report Lifetime` SET pass_qty = pass_qty - 1")
        ghost = self.event(quantity=1)
        ghost["line"] = "ghost"
        self.rollup.apply_changes([(ghost, 1)])
        with self.assertRaises(ValueError):
            reconcile.validate()


if __name__ == "__main__":
    unittest.main()
