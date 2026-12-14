"""Exercise the pre-sync cutover without a live database."""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / "factory_management"


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.apps = ["factory_management", "quality_control", "spl", "uqqc"]
        self.modules = {"quality_control": ["Quality Control"], "spl": ["SPL"], "uqqc": ["UQQC"]}
        self.owners = {"Quality Control": "factory_management", "UQQC": "factory_management", "SPL": "spl"}
        self.patches = (ROOT / "legacy_patches.txt").read_text().splitlines()
        self.writes = []
        self.page = types.SimpleNamespace(standard="Yes", module="Factory Management")
        self.sidebar = types.SimpleNamespace(standard=1, module="UQQC", app="factory_management")

        def get_value(dt, name, field, **kwargs):
            if dt == "Page":
                return self.page
            if dt == "Sidebar":
                return self.sidebar if name == "UQQC" else None
            if dt == "DocType":
                return self.owners.get(name)
            return self.owners.get(name) if field == "app_name" else 0

        def set_value(dt, name, field, value, **kwargs):
            self.writes.append((dt, name, field, value))
            if dt == "Module Def":
                self.owners[name] = value
            else:
                setattr(self.page if dt == "Page" else self.sidebar, field, value)

        def throw(message):
            raise ValueError(message)

        frappe = types.SimpleNamespace(
            db=types.SimpleNamespace(get_value=get_value, set_value=set_value),
            get_installed_apps=lambda: self.apps, get_module_list=self.modules.get,
            get_all=lambda *args, **kwargs: self.patches, throw=throw, _=str,
        )
        stubs = {"frappe": frappe, "factory_management.trim.provision": types.SimpleNamespace(ensure_role=lambda: None)}
        context = patch.dict(sys.modules, stubs)
        context.start()
        self.addCleanup(context.stop)
        spec = importlib.util.spec_from_file_location("split_install", ROOT / "install.py")
        self.install = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.install)

    def test_repeated_migration_only_reassigns_legacy_metadata(self):
        self.install.before_migrate()
        self.install.before_migrate()
        self.assertEqual(self.writes, [
            ("Page", "spl-po-import", "module", "SPL"),
            ("Module Def", "Quality Control", "app_name", "quality_control"),
            ("Module Def", "UQQC", "app_name", "uqqc"),
            ("Sidebar", "UQQC", "app", "uqqc"),
        ])

    def test_site_owned_page_is_never_overwritten(self):
        self.page.standard = "No"
        with self.assertRaisesRegex(ValueError, "SPL PO Import"):
            self.install.before_migrate()
        self.assertFalse(self.writes)

    def test_incomplete_cutover_stops_before_writes(self):
        self.modules["uqqc"] = []
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.install.before_migrate()
        self.modules["uqqc"] = ["UQQC"]
        self.patches.pop()
        with self.assertRaisesRegex(ValueError, "0.1.100"):
            self.install.before_migrate()
        self.assertFalse(self.writes)

    def test_core_and_supported_combinations_do_not_claim_optional_modules(self):
        self.owners.update({"Quality Control": "quality_control", "UQQC": "uqqc"})
        for extra in ([], ["quality_control"], ["spl"], ["spl", "uqqc"]):
            self.apps = ["factory_management", *extra]
            self.install.before_migrate()
        self.apps = ["factory_management", "uqqc"]
        with self.assertRaisesRegex(ValueError, "SPL before UQQC"):
            self.install.before_migrate()
        self.assertFalse(self.writes)