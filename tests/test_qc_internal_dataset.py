"""Tests for Quality Control internal report backend and Desk menu/icon sync."""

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
    def test_qc_internal_dataset_report_removed_and_backend_moved_to_quality_control(self):
        self.assertFalse((ROOT / "factory_management/factory_management/report/qc_internal_dataset").exists())
        self.assertTrue((ROOT / "factory_management/quality_control/internal_report.py").is_file())
        page_js = (
            ROOT / "factory_management/quality_control/page/qc_internal_report/qc_internal_report.js"
        ).read_text(encoding="utf-8")
        self.assertIn("factory_management.quality_control.internal_report.get_dataset", page_js)
        self.assertNotIn("QC Internal Dataset", page_js)

    def test_get_dataset_enforces_roles_and_returns_columns_and_result(self):
        captured = []
        frappe_stub = self._make_frappe_stub(
            captured,
            rows_factory=lambda _: [{"occurredDate": "2026-12-12", "quantitySummary": 5}],
        )
        frappe_stub.whitelist = lambda *a, **kw: (lambda fn: fn)
        frappe_stub.PermissionError = PermissionError
        frappe_stub.session = types.SimpleNamespace(user="Guest")
        frappe_stub.get_roles = lambda user=None: []
        mod = self._load_dataset_module(frappe_stub)

        with self.assertRaises(PermissionError):
            mod.get_dataset()

        frappe_stub.session = types.SimpleNamespace(user="viewer@example.invalid")
        frappe_stub.get_roles = lambda user=None: ["Desk User"]
        with self.assertRaises(PermissionError):
            mod.get_dataset(json.dumps({"from_date": "2026-12-12", "to_date": "2026-12-12"}))

        frappe_stub.get_roles = lambda user=None: ["QC Report Reader"]
        payload = mod.get_dataset(json.dumps({"from_date": "2026-12-12", "to_date": "2026-12-12"}))
        self.assertEqual(payload["columns"][0]["fieldname"], "occurredDate")
        self.assertEqual(payload["result"], [{"occurredDate": "2026-12-12", "quantitySummary": 5}])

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
        frappe_stub.PermissionError = PermissionError
        frappe_stub.whitelist = lambda *a, **kw: (lambda fn: fn)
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
            mod = importlib.import_module("factory_management.quality_control.internal_report")
            return importlib.reload(mod)


class UnpinImportSplAndSidebarIconsTests(unittest.TestCase):
    def test_unpin_move_device_and_sidebar_sync(self):
        deleted = []
        updated = []
        saved_sidebars = {}
        frappe_stub = types.ModuleType("frappe")
        frappe_stub.utils = types.ModuleType("frappe.utils")
        existing_doctypes = {
            "DocType",
            "Dock Item",
            "Workspace",
            "Sidebar",
            "Sidebar Item",
            "Desktop Icon",
            "Workspace Sidebar Item",
            "Report",
        }
        existing_docs = {
            "Desktop Icon",
            "Dock Item",
            "Workspace",
            "Workspace Sidebar Item",
            "Sidebar",
            "Sidebar Item",
            "Report",
            "KTG Master Data",
            "Factory Management",
            "Quality Control",
            "QC Internal Dataset",
        }

        def db_get_value(dt, name, field):
            if dt == "Workspace" and name == "Quality Control" and field == "icon":
                return "check-circle"
            if dt == "Sidebar" and name == "Quality Control" and field == "header_icon":
                return "circle-check"
            return None

        frappe_stub.db = types.SimpleNamespace(
            exists=lambda dt, name=None: (dt in existing_doctypes) and (name is None or name in existing_docs),
            get_value=db_get_value,
            set_value=lambda dt, name, field, val, update_modified=False: updated.append((dt, name, field, val)),
        )

        def get_all(dt, filters=None, fields=None, limit_page_length=None):
            if dt == "Desktop Icon":
                return [
                    {"name": "Import SPL", "label": "Import SPL", "link_to": "spl-po-import"},
                    {"name": "QC Internal Dataset", "label": "QC Internal Dataset", "link_to": "QC Internal Dataset"},
                    {"name": "Factory Management", "label": "Factory Management", "link_to": "Factory Management"},
                ]
            if dt == "Dock Item" and filters == {"link_to": "Quality Control"}:
                return [{"name": "dock-qc", "icon": "check-circle"}]
            if dt == "Workspace Sidebar Item" and filters == {"link_type": "Page", "link_to": "spl-po-import"}:
                return [{"name": "item-1", "icon": ""}]
            if dt == "Workspace Sidebar Item" and filters == {"link_type": "Report", "link_to": "UQQC Item Summary"}:
                return [{"name": "item-2", "icon": None}]
            if dt == "Sidebar Item" and filters == {"link_type": "DocType", "link_to": "Factory Device", "parent": "Factory Management"}:
                return [{"name": "old-fd-item"}]
            if dt == "Sidebar Item" and filters == {"link_type": "DocType", "link_to": "Factory"}:
                return [{"name": "item-3", "icon": "list"}]
            return []

        class FakeSidebar:
            def __init__(self, name, items):
                self.name = name
                self.items = items

            def append(self, field, row):
                self.items.append(types.SimpleNamespace(**row))

            def save(self, **kw):
                saved_sidebars[self.name] = [
                    (getattr(i, "type", "Link"), getattr(i, "label", None), getattr(i, "link_to", None))
                    for i in self.items
                ]

        def get_doc(dt, name):
            if name == "KTG Master Data":
                return FakeSidebar(name, [types.SimpleNamespace(type="Link", label="Factory", link_to="Factory", idx=1)])
            if name == "Factory Management":
                return FakeSidebar(
                    name,
                    [
                        types.SimpleNamespace(type="Link", label="Time Slot", link_type="DocType", link_to="Time Slot", child=0, idx=1),
                        types.SimpleNamespace(type="Section Break", label="Reports", link_type="DocType", link_to=None, child=0, idx=2),
                        types.SimpleNamespace(type="Link", label="QC Internal Dataset", link_type="Report", link_to="QC Internal Dataset", child=1, idx=3),
                        types.SimpleNamespace(type="Section Break", label="Pages", link_type="DocType", link_to=None, child=0, idx=4),
                        types.SimpleNamespace(type="Link", label="Trim Import", link_type="Page", link_to="trim-import", child=1, idx=5),
                    ],
                )
            raise KeyError((dt, name))

        frappe_stub.get_all = get_all
        frappe_stub.get_doc = get_doc
        frappe_stub.delete_doc = lambda dt, name, **kw: deleted.append((dt, name))
        frappe_stub.clear_cache = lambda: None

        mod = _load_module(
            "unpin_spl_under_test",
            "factory_management/patches/unpin_import_spl_desktop_icon.py",
            frappe_stub,
        )
        mod.execute()
        self.assertIn(("Desktop Icon", "Import SPL"), deleted)
        self.assertIn(("Desktop Icon", "QC Internal Dataset"), deleted)
        self.assertIn(("Report", "QC Internal Dataset"), deleted)
        self.assertIn(("Sidebar Item", "old-fd-item"), deleted)
        self.assertEqual(
            saved_sidebars["KTG Master Data"],
            [("Link", "Factory", "Factory"), ("Link", "Factory Device", "Factory Device")],
        )
        self.assertEqual(
            saved_sidebars["Factory Management"],
            [
                ("Link", "Time Slot", "Time Slot"),
                ("Section Break", "Pages", None),
                ("Link", "Trim Import", "trim-import"),
            ],
        )
        self.assertIn(("Dock Item", "dock-qc", "icon", "clipboard-check"), updated)
        self.assertIn(("Workspace", "Quality Control", "icon", "clipboard-check"), updated)
        self.assertIn(("Sidebar", "Quality Control", "header_icon", "clipboard-check"), updated)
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
        app_root = ROOT / "factory_management"
        ktg = json.loads((app_root / "ktg_master_data/sidebar/ktg_master_data/ktg_master_data.json").read_text(encoding="utf-8"))
        fm = json.loads((app_root / "factory_management/sidebar/factory_management/factory_management.json").read_text(encoding="utf-8"))
        fm_ws = json.loads((app_root / "factory_management/workspace/factory_management/factory_management.json").read_text(encoding="utf-8"))

        self.assertEqual(ktg["standard"], 1)
        self.assertEqual(fm["standard"], 1)
        ktg_links = [item.get("link_to") for item in ktg["items"] if item.get("link_type") == "DocType"]
        fm_links = [item.get("link_to") for item in fm["items"] if item.get("link_type") == "DocType"]
        fm_all_targets = [item.get("link_to") for item in fm["items"]]
        self.assertIn("Factory Device", ktg_links)
        self.assertNotIn("Factory Device", fm_links)
        self.assertNotIn("QC Internal Dataset", fm_all_targets)
        self.assertNotIn("Reports", [item.get("label") for item in fm["items"]])
        self.assertNotIn("QC Internal Dataset", [link.get("link_to") for link in fm_ws["links"]])
        self.assertNotIn("Reports", [link.get("label") for link in fm_ws["links"]])

        for path in app_root.glob("**/sidebar/*/*.json"):
            sidebar = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn(sidebar.get("header_icon"), invalid_icons, f"Invalid header_icon in {path}")
            for item in sidebar["items"]:
                self.assertNotIn(item.get("icon"), invalid_icons, f"Invalid icon in {path}: {item}")
                if item.get("type") == "Link":
                    self.assertTrue(item.get("icon"), f"Missing icon for {item} in {path}")
                if item.get("type") == "Section Break":
                    self.assertEqual(item.get("indent"), 0)

        for pattern in ("dock/*/*.json", "**/workspace/*/*.json", "**/page/*/*.json"):
            for path in app_root.glob(pattern):
                doc = json.loads(path.read_text(encoding="utf-8"))
                self.assertNotIn(doc.get("icon"), invalid_icons, f"Invalid icon in {path}")
                for child_key in ("items", "links"):
                    for entry in doc.get(child_key, []):
                        self.assertNotIn(entry.get("icon"), invalid_icons, f"Invalid icon in {path}: {entry}")


if __name__ == "__main__":
    unittest.main()
