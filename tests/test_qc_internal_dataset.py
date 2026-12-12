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

    def test_execute_with_empty_filters_populates_all_sql_params(self):
        captured = []
        frappe_stub = types.ModuleType("frappe")
        frappe_stub._dict = lambda d=None: dict(d or {})
        frappe_stub.utils = types.ModuleType("frappe.utils")
        frappe_stub.utils.today = lambda: "2026-12-12"
        frappe_stub.db = types.SimpleNamespace(
            sql=lambda query, params=None, as_dict=False: captured.append(params) or []
        )

        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        with patch.dict(sys.modules, {"frappe": frappe_stub, "frappe.utils": frappe_stub.utils}):
            import importlib
            mod = importlib.import_module("factory_management.factory_management.report.qc_internal_dataset.qc_internal_dataset")
            mod = importlib.reload(mod)
            for arg in (None, {}):
                cols, rows = mod.execute(arg)
                self.assertEqual(rows, [])
                self.assertEqual(cols[0]["fieldname"], "occurredDate")
                self.assertEqual(cols[-1]["fieldname"], "quantitySummary")

        self.assertEqual(len(captured), 2)
        for params in captured:
            self.assertEqual(params["from_date"], "2026-12-12")
            self.assertEqual(params["to_date"], "2026-12-12")
            for opt in mod.OPTIONAL_FILTERS:
                self.assertIn(opt, params)
                self.assertEqual(params[opt], "")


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
