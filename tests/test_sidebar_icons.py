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


    def test_unpin_uqqc_and_qc_desktop_icons(self):
        deleted = []
        frappe_stub = types.ModuleType("frappe")
        frappe_stub.utils = types.ModuleType("frappe.utils")
        frappe_stub.db = types.SimpleNamespace(exists=lambda dt, name=None: dt == "DocType" and name == "Desktop Icon")
        frappe_stub.get_all = lambda dt, fields=None, limit_page_length=None: [
            {"name": "UQQC", "label": "UQQC", "link_to": "UQQC"},
            {"name": "UQQC Report", "label": "UQQC Report", "link_to": "uqqc-report"},
            {"name": "QC", "label": "QC", "link_to": "qc"},
            {"name": "UQ Quality Control", "label": "UQ Quality Control", "link_to": "UQQC"},
            {"name": "Quality Control", "label": "Quality Control", "link_to": "Quality Control"},
        ]
        frappe_stub.delete_doc = lambda dt, name, **kw: deleted.append((dt, name))
        frappe_stub.clear_cache = lambda: None

        mod = _load_module(
            "unpin_uqqc_qc_under_test",
            "factory_management/patches/unpin_uqqc_and_qc_desktop_icons.py",
            frappe_stub,
        )
        mod.execute()
        self.assertEqual(
            deleted,
            [
                ("Desktop Icon", "UQQC"),
                ("Desktop Icon", "UQQC Report"),
                ("Desktop Icon", "QC"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
