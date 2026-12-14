import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


if "frappe" not in sys.modules:
    sys.modules["frappe"] = types.ModuleType("frappe")

from factory_management import access, hooks


ROOT = Path(__file__).resolve().parents[1] / "factory_management"


class DeskWorkspacesTests(unittest.TestCase):
    def test_apps_screen_routes_to_factory_management_workspace(self):
        entry = hooks.add_to_apps_screen[0]
        self.assertEqual(entry["route"], "/desk/factory-management")
        self.assertEqual(entry["has_permission"], "factory_management.access.can_open")

    def test_access_gate_allows_configured_roles_and_rejects_guest(self):
        with patch.object(access.frappe, "session", types.SimpleNamespace(user="Administrator"), create=True):
            self.assertTrue(access.can_open())
        with patch.object(access.frappe, "session", types.SimpleNamespace(user="Guest"), create=True):
            self.assertFalse(access.can_open())
        with patch.object(access.frappe, "session", types.SimpleNamespace(user="u@example.invalid"), create=True), \
                patch.object(access.frappe, "get_roles", return_value=["QC Report Reader"], create=True):
            self.assertTrue(access.can_open())
        with patch.object(access.frappe, "session", types.SimpleNamespace(user="u@example.invalid"), create=True), \
                patch.object(access.frappe, "get_roles", return_value=["Desk User"], create=True):
            self.assertFalse(access.can_open())

    def test_dock_and_all_five_module_workspaces_are_standard_and_consistent(self):
        dock = json.loads((ROOT / "dock" / "factory_management" / "factory_management.json").read_text(encoding="utf-8"))
        modules = [item["link_to"] for item in dock["items"]]
        self.assertEqual(modules, ["Factory Management", "KTG Master Data", "Quality Control", "UQQC", "API Management"])
        workspace_paths = [
            ROOT / "factory_management" / "workspace" / "factory_management" / "factory_management.json",
            ROOT / "ktg_master_data" / "workspace" / "ktg_master_data" / "ktg_master_data.json",
            ROOT / "quality_control" / "workspace" / "quality_control" / "quality_control.json",
            ROOT / "uqqc" / "workspace" / "uqqc" / "uqqc.json",
            ROOT / "api_management" / "workspace" / "api_management" / "api_management.json",
        ]
        for path in workspace_paths:
            ws = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(ws["public"], 1)
            self.assertEqual(ws["standard"], 1)
            self.assertIn(ws["module"], modules)

        qc_dock = next(item for item in dock["items"] if item["link_to"] == "Quality Control")
        qc_ws = json.loads((ROOT / "quality_control" / "workspace" / "quality_control" / "quality_control.json").read_text(encoding="utf-8"))
        qc_sb = json.loads((ROOT / "quality_control" / "sidebar" / "quality_control" / "quality_control.json").read_text(encoding="utf-8"))
        uqqc_ws = json.loads((ROOT / "uqqc" / "workspace" / "uqqc" / "uqqc.json").read_text(encoding="utf-8"))
        uqqc_sb = json.loads((ROOT / "uqqc" / "sidebar" / "uqqc" / "uqqc.json").read_text(encoding="utf-8"))
        self.assertEqual(qc_dock["icon"], "clipboard-check")
        self.assertEqual(qc_ws["icon"], "clipboard-check")
        self.assertEqual(qc_sb["header_icon"], "clipboard-check")
        for ws in (qc_ws, uqqc_ws):
            self.assertTrue(any(link.get("link_to") == "QC Knowledge Article" for link in ws["links"]))
            self.assertTrue(any(sc.get("link_to") == "QC Knowledge Article" for sc in ws["shortcuts"]))
            self.assertTrue(any(role.get("role") == "QC Content Manager" for role in ws["roles"]))
        for sb in (qc_sb, uqqc_sb):
            self.assertTrue(any(item.get("link_to") == "QC Knowledge Article" for item in sb["items"]))


if __name__ == "__main__":
    unittest.main()
