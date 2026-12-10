"""MariaDB lifecycle regression cases. Run on a migrated disposable Frappe site."""

from datetime import timedelta, timezone
from unittest.mock import patch
from uuid import uuid4
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import frappe
from frappe.tests import IntegrationTestCase

from factory_management.qcbrother_reporting.model import ReportQuery
from factory_management.qcbrother_reporting.uqqc import UqqcReportService, UqqcRepository
from factory_management.uqqc.report_backfill import process_batch
from factory_management.uqqc.report_query import ReportReader
from factory_management.uqqc.report_export import get_export, write_csv
from factory_management.uqqc.report_model import SUMMARY_COLUMNS
from factory_management.uqqc.api import sync
from factory_management.uqqc.report_filters import get_filter_options, run_report


class TestReportRollups(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        frappe.db.savepoint("uqqc_report_case")
        self.suffix = uuid4().hex[:10]
        self.company = self.create("Company", company_code="R" + self.suffix, company_name="Rollup test")
        self.line = self.create("Production Line", line_code="R" + self.suffix, line_name="Rollup test", company=self.company.name)
        self.device = self.create("Factory Device", device_name="testQC2QC1" + self.suffix, company=self.company.name)
        self.product = self.create("Product", product_code="R" + self.suffix, product_name="Rollup shirt")
        self.market = self.create("Market", code="R" + self.suffix, name_en="Test market")
        self.color = self.create("Product Color", color_code="R" + self.suffix, color_name="Test color")
        self.size = self.create("ProductSize", size_code="R" + self.suffix, size_label="Test size " + self.suffix)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point="uqqc_report_case")
        super().tearDown()

    def create(self, doctype, **values):
        return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)

    def event(self, kind="pass", quantity=1, occurred="2026-10-05 17:00:00", insert=True):
        doc = frappe.get_doc({"doctype": "UQQC Inspection Event", "local_event_id": uuid4().hex,
                              "device": self.device.name, "line": self.line.name, "product": self.product.name,
                              "market": self.market.name, "color": self.color.name, "size": self.size.name,
                              "event_kind": kind, "quantity": quantity, "occurred_at": occurred,
                              "synced_at": "2026-10-10 00:00:00", "uqqc_report_counted": 0})
        if insert:
            doc.insert(ignore_permissions=True)
        return doc

    def reader(self, kind="summary"):
        return ReportReader(kind, "2026-10-06", "2026-10-07", {"company": (self.company.name,)})

    def test_insert_edit_delete_and_transaction_rollback(self):
        event = self.event(quantity=4)
        self.assertEqual(self.reader().metrics()["pass"], 4)
        event.quantity = 7
        event.occurred_at = "2026-10-06 17:00:00"
        event.event_kind = "rework"
        event.save(ignore_permissions=True)
        rows = self.reader().page()["result"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((str(rows[0].occurredOn), rows[0].rework, rows[0].deviceQc), ("2026-10-07", 7, "QC2"))
        frappe.db.savepoint("before_event_delete")
        frappe.delete_doc(event.doctype, event.name, ignore_permissions=True)
        self.assertEqual(self.reader().page()["result"], [])
        frappe.db.rollback(save_point="before_event_delete")
        self.assertEqual(self.reader().metrics()["rework"], 7)

    def test_replayed_sync_does_not_add_counters(self):
        for doc in (self.line, self.product, self.market, self.color, self.size):
            frappe.db.set_value(doc.doctype, doc.name, "is_active", 1)
        frappe.db.set_value("Factory Device", self.device.name, {"status": "Approved", "is_active": 1})
        self.create("Product Variant", product=self.product.name, product_color=self.color.name,
                    size=self.size.name, market=self.market.name, is_active=1)
        payload = {"id": self.device.name, "passEvents": [{
            "localEventId": uuid4().hex, "occurredAt": "2026-10-05T17:00:00+00:00",
            "lineId": self.line.name, "productId": self.product.name, "marketId": self.market.name,
            "colorId": self.color.name, "sizeId": self.size.name,
        }]}
        self.assertEqual(sync(payload, None)["acceptedCount"], 1)
        self.assertEqual(sync(payload, None)["acceptedCount"], 1)
        self.assertEqual(self.reader().metrics()["pass"], 1)

    def test_backfill_retry_and_stale_document_flag(self):
        event = self.event(quantity=5, insert=False)
        event.name = uuid4().hex
        event.db_insert()  # Model an event written before report counters existed.
        stale = frappe.get_doc(event.doctype, event.name)
        while not frappe.db.get_value(event.doctype, event.name, "uqqc_report_counted"):
            self.assertGreater(process_batch([event.name]), 0)
        self.assertEqual(process_batch([event.name]), 0)
        self.assertEqual(self.reader().metrics()["pass"], 5)
        stale.quantity = 8
        stale.save(ignore_permissions=True)
        self.assertEqual(self.reader().metrics()["pass"], 8)

    def test_all_time_totals_paging_and_master_rename(self):
        self.event(quantity=100, occurred="2020-01-01 00:00:00")
        self.event(quantity=2)
        self.event("defect", 3, "2026-10-06 17:00:00")
        first = self.reader().page(page_size=1)
        second = self.reader().page(first["next_cursor"], page_size=1)
        self.assertEqual(first["result"][0].totalPass, 102)
        self.assertIsNone(second["next_cursor"])
        self.assertEqual(self.reader().metrics()["totalPass"], 102)
        renamed = frappe.rename_doc("Product", self.product.name, "renamed-" + self.suffix, force=True)
        self.assertEqual(self.reader().metrics()["totalPass"], 102)
        self.assertEqual(frappe.db.get_value("UQQC Report Lifetime", {"product": renamed}, "pass_qty"), 102)

    def test_counters_exceed_32bit_without_overflow(self):
        self.event(quantity=2_000_000_000)
        self.event(quantity=2_000_000_000)
        self.assertEqual(self.reader().metrics()["pass"], 4_000_000_000)
        self.assertEqual(self.reader().page()["result"][0].totalPass, 4_000_000_000)
        for doctype in ("UQQC Report Daily", "UQQC Report Lifetime"):
            self.assertTrue(frappe.db.get_column_type(doctype, "pass_qty").startswith("bigint"))

    def test_qcbrother_aggregate_rollup_matches_raw(self):
        self.event(quantity=100, occurred="2020-01-01 00:00:00")
        self.event(quantity=2)
        self.event("rework", 3, "2026-10-06 16:59:59")
        self.event("rework", 4, "2026-10-06 17:00:00")
        query = ReportQuery.parse("2026-10-06", "2026-10-06", timezone(timedelta(hours=7)), 31,
                                  company_code=self.company.company_code, qc="QC1")
        with patch.object(UqqcRepository, "_rollup_ready", return_value=True):
            rolled_up = UqqcReportService(UqqcRepository()).aggregate(query)
        with patch.object(UqqcRepository, "_rollup_ready", return_value=False):
            raw = UqqcReportService(UqqcRepository()).aggregate(query)
        self.assertEqual(rolled_up, raw)
        self.assertEqual(len(raw), 1)
        self.assertEqual(tuple(raw[0][key] for key in ("deviceQc", "pass", "rework", "totalPass", "totalRework")),
                         ("QC2", 2, 3, 102, 7))

    def test_streamed_csv_and_owner_permission(self):
        self.event(quantity=4)
        reader = self.reader()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "report.csv"
            self.assertEqual(write_csv(reader.statement(), reader.params, SUMMARY_COLUMNS, path), 1)
            with path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["Số lượng đạt"], "4")
        export = self.create("UQQC Report Export", status="Complete", parameters="{}")
        self.assertEqual(get_export(export.name)["status"], "Complete")
        user = self.create("User", email="rollup-" + self.suffix + "@example.invalid", first_name="Report reader",
                           send_welcome_email=0, roles=[{"role": "QC Report Reader"}])
        try:
            frappe.set_user(user.name)
            self.assertFalse(frappe.has_permission("UQQC Inspection Event", "read"))
            report = run_report("2026-10-06", "2026-10-07", filters={"company": [self.company.name]})
            self.assertEqual(report["metrics"]["pass"], 4)
            options = get_filter_options("summary", "2026-10-06", "2026-10-07", "product",
                                         filters={"company": [self.company.name]})
            self.assertIn(self.product.name, [option["value"] for option in options["options"]])
            self.assertRaises(frappe.PermissionError, get_export, export.name)
        finally:
            frappe.set_user("Administrator")
