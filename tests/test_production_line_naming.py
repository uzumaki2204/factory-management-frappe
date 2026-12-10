"""Company-scoped Production Line code uniqueness and metadata checks."""

import importlib.util
import json
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).parents[1]


def _load_module(name, path, frappe_mod):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"frappe": frappe_mod}):
        spec.loader.exec_module(module)
    return module


class ProductionLineNamingTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.frappe = types.ModuleType("frappe")
        self.frappe.local = types.SimpleNamespace(lang="en")
        self.frappe.ValidationError = type("ValidationError", (Exception,), {})
        self.frappe.PermissionError = type("PermissionError", (Exception,), {})
        self.frappe.DoesNotExistError = type("DoesNotExistError", (Exception,), {})
        self.frappe.whitelist = lambda **_kwargs: (lambda fn: fn)

        def throw(message, error=None):
            raise (error or self.frappe.ValidationError)(message)

        def sql(query, params=()):
            return self.conn.execute(query.replace("%s", "?"), params).fetchall()

        self.frappe.throw = throw
        self.frappe.db = types.SimpleNamespace(sql=sql)

        self.conn.execute(
            "CREATE TABLE `tabProduction Line` (name TEXT PRIMARY KEY, line_code TEXT, company TEXT)"
        )
        self.conn.executemany(
            "INSERT INTO `tabProduction Line` VALUES (?, ?, ?)",
            [
                ("line-kt1-001", "001", "KT1"),
                ("line-kt2-001", "001", "KT2"),
                ("line-none-002", "002", None),
            ],
        )

        self.naming = _load_module(
            "production_line_naming_under_test",
            ROOT / "factory_management" / "production_line_naming.py",
            self.frappe,
        )

    def tearDown(self):
        self.conn.close()

    def _doc(self, name=None, line_code="", company=None):
        class Doc(dict):
            __getattr__ = dict.get
            __setattr__ = dict.__setitem__

        return Doc({"name": name, "line_code": line_code, "company": company})

    def test_allows_same_line_code_in_different_company(self):
        doc = self._doc(line_code=" 001 ", company="KT3")
        self.naming.validate_unique_line_code(doc)
        self.assertEqual(doc.line_code, "001")
        self.assertEqual(doc.company, "KT3")

    def test_rejects_duplicate_line_code_in_same_company_case_and_space_insensitive(self):
        with self.assertRaises(self.frappe.ValidationError) as ctx:
            self.naming.validate_unique_line_code(self._doc(line_code=" 001 ", company="KT1"))
        self.assertIn("KT1", str(ctx.exception))

        self.conn.execute("INSERT INTO `tabProduction Line` VALUES ('line-kt1-l01', 'L01', 'KT1')")
        with self.assertRaises(self.frappe.ValidationError):
            self.naming.validate_unique_line_code(self._doc(line_code="l01", company="KT1"))

    def test_allows_editing_same_record_without_false_duplicate(self):
        self.naming.validate_unique_line_code(self._doc(name="line-kt1-001", line_code="001", company="KT1"))
        self.naming.validate_unique_line_code(self._doc(name="line-kt1-001", line_code="003", company="KT1"))
        self.naming.validate_unique_line_code(self._doc(name="line-kt1-001", line_code="002", company="KT1"))

    def test_rejects_editing_record_to_duplicate_code_or_company(self):
        with self.assertRaises(self.frappe.ValidationError):
            self.naming.validate_unique_line_code(self._doc(name="line-kt1-001", line_code="001", company="KT2"))

    def test_blank_company_scope_and_blank_line_code(self):
        with self.assertRaises(self.frappe.ValidationError):
            self.naming.validate_unique_line_code(self._doc(line_code="   ", company="KT1"))
        with self.assertRaises(self.frappe.ValidationError):
            self.naming.validate_unique_line_code(self._doc(line_code="002", company=None))
        self.naming.validate_unique_line_code(self._doc(line_code="002", company="KT1"))

    def test_metadata_install_and_hooks_allow_duplicate_line_code(self):
        snapshot = json.loads(
            (ROOT / "factory_management" / "doctype_metadata" / "production_line.json").read_text(
                encoding="utf-8"
            )
        )
        doctype = snapshot["doctype"]
        self.assertEqual(doctype["autoname"], "hash")
        self.assertEqual(doctype["naming_rule"], "")
        self.assertEqual(doctype["title_field"], "line_code")
        self.assertEqual(doctype["show_title_field_in_link"], 1)
        code_field = next(f for f in doctype["fields"] if f["fieldname"] == "line_code")
        self.assertEqual(code_field["unique"], 0)
        self.assertEqual(code_field["reqd"], 1)

        install = _load_module(
            "install_under_test",
            ROOT / "factory_management" / "install.py",
            self.frappe,
        )
        install_line_code = next(
            f for f in install.MASTER_TYPES["Production Line"] if f["fieldname"] == "line_code"
        )
        self.assertFalse(install_line_code.get("unique"))
        self.assertEqual(install.DOCTYPE_SETTINGS["Production Line"]["autoname"], "hash")

        hooks = _load_module(
            "hooks_under_test",
            ROOT / "factory_management" / "hooks.py",
            self.frappe,
        )
        self.assertEqual(
            hooks.doc_events["Production Line"]["validate"],
            "factory_management.production_line_naming.validate_unique_line_code",
        )

    def test_importer_existing_scopes_production_lines_by_company(self):
        calls = []
        self.frappe.db = types.SimpleNamespace(
            get_value=lambda dt, filters, field: calls.append((dt, filters, field)) or "matched-name"
        )
        api_mod = types.ModuleType("factory_management.api")
        api_mod._data = lambda v, d=None: v
        api_mod._fail = lambda k, e=None: None
        spec = importlib.util.spec_from_file_location(
            "importer_under_test", ROOT / "factory_management" / "importer.py"
        )
        importer = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"frappe": self.frappe, "factory_management.api": api_mod}):
            spec.loader.exec_module(importer)

        result = importer._existing(
            "Production Line",
            "ProductionLines",
            {"line_code": "001", "company": "KT2"},
            "line_code",
        )
        self.assertEqual(result, "matched-name")
        self.assertEqual(
            calls,
            [("Production Line", {"line_code": "001", "company": "KT2"}, "name")],
        )

    def test_patch_drops_unique_index_and_syncs_doctype(self):
        ddl = []
        self.frappe.db = types.SimpleNamespace(
            table_exists=lambda _dt: True,
            sql=lambda *_args, **_kwargs: ["line_code"],
            sql_ddl=lambda stmt: ddl.append(stmt),
        )
        self.frappe.clear_cache = lambda **_kwargs: None
        install_mod = types.ModuleType("factory_management.install")
        install_mod.MASTER_TYPE_MODULES = {"Production Line": "KTG Master Data"}
        install_mod.MASTER_TYPES = {"Production Line": []}
        ensured = []
        install_mod.ensure_doctype = lambda dt, _fields, module=None: ensured.append((dt, module))

        spec = importlib.util.spec_from_file_location(
            "patch_under_test",
            ROOT / "factory_management" / "patches" / "allow_duplicate_line_code.py",
        )
        patch_mod = importlib.util.module_from_spec(spec)
        with patch.dict(
            sys.modules, {"frappe": self.frappe, "factory_management.install": install_mod}
        ):
            spec.loader.exec_module(patch_mod)
            patch_mod.execute()

        self.assertEqual(ensured, [("Production Line", "KTG Master Data")])
        self.assertEqual(ddl, ["ALTER TABLE `tabProduction Line` DROP INDEX `line_code`"])


if __name__ == "__main__":
    unittest.main()
