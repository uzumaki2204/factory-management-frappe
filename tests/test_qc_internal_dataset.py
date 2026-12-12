"""Tests for QC Internal Dataset Script Report and Desk unpin/icon sync."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name, rel_path, frappe_stub):
    path = ROOT / rel_path
    with patch.dict(sys.modules, {"frappe": frappe_stub, "frappe.utils": frappe_stub.utils}):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class QcInternalDatasetTests(unittest.TestCase):
    def test_report_json_is_script_report_with_icon_and_matching_module_path(self):
        meta = json.loads(
            (ROOT / "factory_management/factory_management/report/qc_internal_dataset/qc_internal_dataset.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(meta["module"], "Factory Management")
        self.assertEqual(meta["report_type"], "Script Report")
        self.assertEqual(meta["icon"], "bar-chart-2")
        self.assertTrue((ROOT / "factory_management/factory_management/report/__init__.py").is_file())
        self.assertTrue((ROOT / "factory_management/factory_management/report/qc_internal_dataset/__init__.py").is_file())
        self.assertTrue((ROOT / "factory_management/factory_management/report/qc_internal_dataset/qc_internal_dataset.js").is_file())

    def test_execute_with_empty_filters_omits_unused_where_clauses_and_uses_narrow_group_by(self):
        captured = []
        frappe_stub = self._make_frappe_stub(captured)
        mod = self._load_dataset_module(frappe_stub)

        for arg in (None, {}):
            cols, rows = mod.execute(arg)
            self.assertEqual(rows, [])
            self.assertEqual(cols[0]["fieldname"], "occurredDate")
            self.assertEqual(cols[-1]["fieldname"], "quantitySummary")

        self.assertEqual(len(captured), 2)
        for query, params in captured:
            self.assertEqual(params, {"from_date": "2026-12-12", "to_date": "2026-12-12"})
            self.assertIn("FROM `tabQC Inspection Event` e", query)
            self.assertIn("MAX(c.company_name) AS companiesName", query)
            self.assertNotIn("COALESCE(%(company)s", query)
            self.assertNotIn("c.name = %(company)s", query)

    def test_execute_builds_dynamic_predicates_with_index_friendly_line_and_product_filters(self):
        captured = []
        frappe_stub = self._make_frappe_stub(captured)
        mod = self._load_dataset_module(frappe_stub)

        mod.execute({
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
            "company": "COMP-1",
            "production_line": "LINE-1",
            "product": "PROD-1",
            "qc": "QC1",
        })

        self.assertEqual(len(captured), 1)
        query, params = captured[0]
        self.assertEqual(params, {
            "from_date": "2026-12-01",
            "to_date": "2026-12-31",
            "company": "COMP-1",
            "production_line": "LINE-1",
            "product": "PROD-1",
            "qc": "QC1",
        })
        self.assertIn("e.line = %(production_line)s", query)
        self.assertIn("pl.name = %(production_line)s", query)
        self.assertIn("e.product = %(product)s", query)
        self.assertIn("p.name = %(product)s", query)
        self.assertIn("c.name = %(company)s", query)
        self.assertIn("SUBSTRING(d.device_name, 4, 3) = %(qc)s", query)
        self.assertNotIn("cu.name = %(customer)s", query)

    def test_date_range_validation_allows_31_days_and_rejects_invalid_ranges(self):
        captured = []
        frappe_stub = self._make_frappe_stub(captured)
        mod = self._load_dataset_module(frappe_stub)

        mod.execute({"from_date": "2026-12-01", "to_date": "2026-12-31"})
        self.assertEqual(len(captured), 1)

        with self.assertRaises(ValueError):
            mod.execute({"from_date": "2026-12-01", "to_date": "2027-01-01"})
        with self.assertRaises(ValueError):
            mod.execute({"from_date": "2026-12-10", "to_date": "2026-12-05"})
        with self.assertRaises(ValueError):
            mod.execute({"from_date": "not-a-date", "to_date": "2026-12-05"})
        self.assertEqual(len(captured), 1)

    def test_redis_cache_hits_and_force_refresh_bypasses_and_updates_cache(self):
        captured = []
        store = {}
        set_calls = []
        locks = []

        class FakeLock:
            def __init__(self, name):
                self.name = name
                self.acquired = False
                self.released = False

            def acquire(self, blocking=True):
                self.acquired = True
                return True

            def release(self):
                self.released = True

        class FakeCache:
            def make_key(self, key):
                return f"site:{key}"

            def get_value(self, key):
                return store.get(key)

            def set_value(self, key, value, expires_in_sec=None):
                store[key] = value
                set_calls.append((key, expires_in_sec))

            def lock(self, name, timeout=None, blocking_timeout=None):
                lock = FakeLock(name)
                locks.append((name, timeout, blocking_timeout, lock))
                return lock

        fake_cache = FakeCache()
        frappe_stub = self._make_frappe_stub(
            captured,
            rows_factory=lambda call_no: [{"occurredDate": "2026-12-12", "quantitySummary": call_no}],
            cache=fake_cache,
        )
        mod = self._load_dataset_module(frappe_stub)

        _, first = mod.execute({"from_date": "2026-12-12", "to_date": "2026-12-12"})
        _, second = mod.execute({"from_date": "2026-12-12", "to_date": "2026-12-12"})
        _, refreshed = mod.execute({"from_date": "2026-12-12", "to_date": "2026-12-12", "force_refresh": 1})
        _, after_refresh = mod.execute({"from_date": "2026-12-12", "to_date": "2026-12-12"})

        self.assertEqual(first, [{"occurredDate": "2026-12-12", "quantitySummary": 1}])
        self.assertEqual(second, first)
        self.assertEqual(refreshed, [{"occurredDate": "2026-12-12", "quantitySummary": 2}])
        self.assertEqual(after_refresh, refreshed)
        self.assertEqual(len(captured), 2)
        self.assertEqual(len(set_calls), 2)
        self.assertEqual(set_calls[0][0], set_calls[1][0])
        self.assertEqual(set_calls[0][1], mod.CACHE_TTL_SECONDS)
        self.assertTrue(all(lock.acquired and lock.released for _, _, _, lock in locks))

    def test_qc_internal_report_page_defaults_to_today_and_guards_31_days(self):
        source = (
            ROOT / "factory_management/quality_control/page/qc_internal_report/qc_internal_report.js"
        ).read_text(encoding="utf-8")
        self.assertIn("from_date: makeControl('TỪ NGÀY', 'from_date', 'Date', today)", source)
        self.assertIn("const MAX_RANGE_DAYS = 31;", source)
        self.assertIn("if (force) filters.force_refresh = 1;", source)
        self.assertIn("runReport(false);", source)

    def test_ensure_qc_report_indexes_is_idempotent_and_uses_online_ddl(self):
        ddl_statements = []
        fallback_calls = []
        existing_stats = {
            "tabQC Inspection Event": [],
            "tabLine Group Assignment": [
                {"index_name": "idx_lga_line_active", "column_name": "line"},
                {"index_name": "idx_lga_line_active", "column_name": "is_active"},
                {"index_name": "idx_lga_line_active", "column_name": "line_group"},
            ],
        }

        frappe_stub = types.ModuleType("frappe")
        frappe_stub.utils = types.ModuleType("frappe.utils")
        frappe_stub.db = types.SimpleNamespace(
            sql=lambda query, params=None, as_dict=False: existing_stats.get(params[0], []),
            sql_ddl=lambda stmt: ddl_statements.append(stmt),
            add_index=lambda dt, fields, name: fallback_calls.append((dt, fields, name)),
        )

        mod = _load_module("install_index_test", "factory_management/install.py", frappe_stub)
        mod.ensure_qc_report_indexes()

        self.assertEqual(len(ddl_statements), 1)
        self.assertIn("ALTER TABLE `tabQC Inspection Event` ADD INDEX `idx_qc_occurred_report`", ddl_statements[0])
        self.assertIn("ALGORITHM=INPLACE, LOCK=NONE", ddl_statements[0])
        self.assertEqual(fallback_calls, [])

        # Verify fallback to frappe.db.add_index when online DDL fails
        frappe_stub.db.sql_ddl = lambda stmt: (_ for _ in ()).throw(RuntimeError("not supported"))
        mod.ensure_qc_report_indexes()
        self.assertEqual(len(fallback_calls), 1)
        self.assertEqual(fallback_calls[0][0], "QC Inspection Event")
        self.assertEqual(fallback_calls[0][2], "idx_qc_occurred_report")

    def _make_frappe_stub(self, captured, rows_factory=None, cache=None):
        frappe_stub = types.ModuleType("frappe")
        frappe_stub._ = lambda value: value
        frappe_stub._dict = lambda d=None: dict(d or {})
        frappe_stub.ValidationError = ValueError
        frappe_stub.throw = lambda message, exc=ValueError: (_ for _ in ()).throw(exc(message))
        frappe_stub.utils = types.ModuleType("frappe.utils")
        frappe_stub.utils.today = lambda: "2026-12-12"

        def fake_sql(query, params=None, as_dict=False):
            captured.append((query, params))
            return rows_factory(len(captured)) if rows_factory else []

        frappe_stub.db = types.SimpleNamespace(sql=fake_sql)
        if cache is not None:
            frappe_stub.cache = lambda: cache
        return frappe_stub

    def _load_dataset_module(self, frappe_stub):
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        with patch.dict(sys.modules, {"frappe": frappe_stub, "frappe.utils": frappe_stub.utils}):
            import importlib
            mod = importlib.import_module(
                "factory_management.factory_management.report.qc_internal_dataset.qc_internal_dataset"
            )
            return importlib.reload(mod)


class UnpinImportSplAndSidebarIconsTests(unittest.TestCase):
    def test_unpin_move_device_and_sidebar_sync(self):
        deleted = []
        updated = []
        saved_sidebars = []
        frappe_stub = types.ModuleType("frappe")
        frappe_stub.utils = types.ModuleType("frappe.utils")
        frappe_stub.db = types.SimpleNamespace(
            exists=lambda dt, name=None: (dt in {"DocType", "Sidebar", "Sidebar Item", "Desktop Icon", "Workspace Sidebar Item"}) and (
                name is None or name in {"Desktop Icon", "Workspace Sidebar Item", "Sidebar", "Sidebar Item", "KTG Master Data"}
            ),
            set_value=lambda dt, name, field, val, update_modified=False: updated.append((dt, name, field, val)),
        )

        def get_all(dt, filters=None, fields=None, limit_page_length=None):
            if dt == "Desktop Icon":
                return [
                    {"name": "Import SPL", "label": "Import SPL", "link_to": "spl-po-import"},
                    {"name": "Factory Management", "label": "Factory Management", "link_to": "Factory Management"},
                ]
            if dt == "Workspace Sidebar Item" and filters == {"link_type": "Page", "link_to": "spl-po-import"}:
                return [{"name": "item-1", "icon": ""}]
            if dt == "Workspace Sidebar Item" and filters == {"link_type": "Report", "link_to": "QC Internal Dataset"}:
                return [{"name": "item-2", "icon": None}]
            if dt == "Sidebar Item" and filters == {"link_type": "DocType", "link_to": "Factory Device", "parent": "Factory Management"}:
                return [{"name": "old-fd-item"}]
            if dt == "Sidebar Item" and filters == {"link_type": "DocType", "link_to": "Factory"}:
                return [{"name": "item-3", "icon": "list"}]
            return []

        class FakeSidebar:
            def __init__(self):
                self.items = [types.SimpleNamespace(link_to="Factory", idx=1)]

            def append(self, field, row):
                self.items.append(types.SimpleNamespace(**row))

            def save(self, **kw):
                saved_sidebars.append([i.link_to for i in self.items])

        frappe_stub.get_all = get_all
        frappe_stub.get_doc = lambda dt, name: FakeSidebar()
        frappe_stub.delete_doc = lambda dt, name, **kw: deleted.append((dt, name))
        frappe_stub.clear_cache = lambda: None

        mod = _load_module(
            "unpin_spl_under_test",
            "factory_management/patches/unpin_import_spl_desktop_icon.py",
            frappe_stub,
        )
        mod.execute()
        self.assertIn(("Desktop Icon", "Import SPL"), deleted)
        self.assertIn(("Sidebar Item", "old-fd-item"), deleted)
        self.assertEqual(saved_sidebars, [["Factory", "Factory Device"]])
        self.assertIn(("Workspace Sidebar Item", "item-1", "icon", "upload"), updated)
        self.assertIn(("Workspace Sidebar Item", "item-2", "icon", "chart-column"), updated)
        self.assertIn(("Sidebar Item", "item-3", "icon", "factory"), updated)

    def test_standard_sidebar_definitions(self):
        invalid_icons = {
            "alert-circle",
            "alert-triangle",
            "bar-chart",
            "bar-chart-2",
            "check-circle",
            "check-square",
            "columns",
            "pie-chart",
            "sliders",
        }
        ktg_path = (
            Path(__file__).resolve().parents[1]
            / "factory_management"
            / "ktg_master_data"
            / "sidebar"
            / "ktg_master_data"
            / "ktg_master_data.json"
        )
        fm_path = (
            Path(__file__).resolve().parents[1]
            / "factory_management"
            / "factory_management"
            / "sidebar"
            / "factory_management"
            / "factory_management.json"
        )
        ktg = json.loads(ktg_path.read_text(encoding="utf-8"))
        fm = json.loads(fm_path.read_text(encoding="utf-8"))
        self.assertEqual(ktg["standard"], 1)
        self.assertEqual(fm["standard"], 1)
        ktg_links = [item.get("link_to") for item in ktg["items"] if item.get("link_type") == "DocType"]
        fm_links = [item.get("link_to") for item in fm["items"] if item.get("link_type") == "DocType"]
        self.assertIn("Factory Device", ktg_links)
        self.assertNotIn("Factory Device", fm_links)
        for sidebar in (ktg, fm):
            for item in sidebar["items"]:
                self.assertNotIn(item.get("icon"), invalid_icons)
                if item.get("type") == "Link":
                    self.assertTrue(item.get("icon"), f"Missing icon for {item}")
                if item.get("type") == "Section Break":
                    self.assertEqual(item.get("indent"), 0)


if __name__ == "__main__":
    unittest.main()
