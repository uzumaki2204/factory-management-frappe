"""Tests for Line Group 2-line validation, assignment sync, and Factory Device workspace move."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def _load_line_group_mod(frappe_stub):
    path = ROOT / "factory_management/line_group_assignment.py"
    with patch.dict(sys.modules, {"frappe": frappe_stub}):
        spec = importlib.util.spec_from_file_location("line_group_assignment_under_test", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class LineGroupMergeTests(unittest.TestCase):
    def test_workspace_moved_factory_device_to_ktg_master_data(self):
        fm = json.loads(
            (ROOT / "factory_management/factory_management/workspace/factory_management/factory_management.json")
            .read_text(encoding="utf-8")
        )
        ktg = json.loads(
            (ROOT / "factory_management/ktg_master_data/workspace/ktg_master_data/ktg_master_data.json")
            .read_text(encoding="utf-8")
        )
        self.assertNotIn("Factory Device", [l.get("link_to") for l in fm["links"]])
        self.assertIn("Factory Device", [l.get("link_to") for l in ktg["links"]])

    def test_validate_rejects_same_line_or_single_line_or_wrong_factory(self):
        class ValidationError(Exception):
            pass

        frappe_stub = types.ModuleType("frappe")
        frappe_stub._ = lambda s: s

        def throw(msg):
            raise ValidationError(msg)

        frappe_stub.throw = throw
        frappe_stub.db = types.SimpleNamespace(
            get_value=lambda dt, name, fields, as_dict=True: {
                "L1": {"company": "C1", "factory": "F1"},
                "L2": {"company": "C1", "factory": "F2"},
            }.get(name)
        )
        mod = _load_line_group_mod(frappe_stub)

        with self.assertRaises(ValidationError):
            mod.validate_line_group({"line_1": "L1", "line_2": ""})
        with self.assertRaises(ValidationError):
            mod.validate_line_group({"line_1": "L1", "line_2": "L1"})
        with self.assertRaises(ValidationError):
            mod.validate_line_group({"company": "C1", "factory": "F1", "line_1": "L1", "line_2": "L2"})

    def test_sync_creates_updates_and_deactivates_assignments(self):
        inserted = []
        updated = []
        frappe_stub = types.ModuleType("frappe")
        frappe_stub.get_all = lambda dt, filters=None, fields=None, limit_page_length=None: [
            {"name": "LGA-1", "line": "L1", "is_active": 0},
            {"name": "LGA-OLD", "line": "L_OLD", "is_active": 1},
        ]
        frappe_stub.db = types.SimpleNamespace(
            set_value=lambda dt, name, field, val: updated.append((name, field, val))
        )
        frappe_stub.get_doc = lambda payload: types.SimpleNamespace(
            insert=lambda **kw: inserted.append(payload)
        )
        mod = _load_line_group_mod(frappe_stub)

        doc = types.SimpleNamespace(name="GRP-1", is_active=1, get=lambda k: {"line_1": "L1", "line_2": "L2", "is_active": 1}.get(k))
        mod.sync_line_group_assignments(doc)

        self.assertEqual(inserted, [{"doctype": "Line Group Assignment", "line": "L2", "line_group": "GRP-1", "is_active": 1}])
        self.assertEqual(updated, [("LGA-1", "is_active", 1), ("LGA-OLD", "is_active", 0)])


if __name__ == "__main__":
    unittest.main()
