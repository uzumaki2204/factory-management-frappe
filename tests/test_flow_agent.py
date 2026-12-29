"""Unit tests for the read-only factory Flow Agent boundary and setup."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_flow_agent_module(module_name: str, rel_path: Path):
    frappe = types.ModuleType("frappe")
    frappe.ValidationError = ValueError
    frappe.PermissionError = PermissionError
    frappe.throw = lambda message, error=None: (_ for _ in ()).throw(error or ValueError(message))
    frappe._ = lambda text: text
    frappe.as_json = json.dumps
    frappe.only_for = lambda _role: None
    frappe.flow = types.SimpleNamespace(ToolContext=object, tool=lambda function: function)
    constants = importlib.util.module_from_spec(
        importlib.util.spec_from_file_location(
            "factory_management.flow_agent.constants",
            ROOT / "factory_management" / "flow_agent" / "constants.py",
        )
    )
    importlib.util.spec_from_file_location(
        "factory_management.flow_agent.constants",
        ROOT / "factory_management" / "flow_agent" / "constants.py",
    ).loader.exec_module(constants)

    security = types.ModuleType("factory_management.flow_agent.security")
    security.validate_context = lambda _ctx: None

    pkg = types.ModuleType("factory_management")
    subpkg = types.ModuleType("factory_management.flow_agent")
    modules = {
        "frappe": frappe,
        "frappe.flow": frappe.flow,
        "factory_management": pkg,
        "factory_management.flow_agent": subpkg,
        "factory_management.flow_agent.constants": constants,
        "factory_management.flow_agent.security": security,
    }
    spec = importlib.util.spec_from_file_location(
        f"factory_management.flow_agent.{module_name}",
        rel_path,
        submodule_search_locations=[],
    )
    module = importlib.util.module_from_spec(spec)
    module.__package__ = "factory_management.flow_agent"
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module, frappe, constants


class FlowAgentToolTests(unittest.TestCase):
    def setUp(self):
        self.module, self.frappe, self.constants = load_flow_agent_module(
            "tools_under_test",
            ROOT / "factory_management" / "flow_agent" / "tools.py",
        )

        class Meta:
            def __init__(self, fields):
                self._fields = fields

            def get_search_fields(self):
                return []

            def __contains__(self, field):
                return field in self._fields

        self.frappe.get_meta = lambda doctype: Meta(
            {"name", *self.constants.DOCTYPE_FIELDS.get(doctype, ())}
        )
        self.frappe.get_list = lambda *args, **kwargs: []
        self.ctx = object()

    def test_search_rejects_unknown_doctype(self):
        with self.assertRaises(ValueError):
            self.module.factory_search("User", "x", ctx=self.ctx)

    def test_search_rejects_unbounded_limit(self):
        with self.assertRaises(ValueError):
            self.module.factory_search("Factory", "x", 51, ctx=self.ctx)

    def test_search_rejects_unknown_filter_field_and_unsafe_operator(self):
        with self.assertRaises(ValueError):
            self.module.factory_search("Factory", filters={"password": "x"}, ctx=self.ctx)
        with self.assertRaises(ValueError):
            self.module.factory_search("Factory", filters={"company": ["sql", "1=1"]}, ctx=self.ctx)

    def test_search_uses_permission_aware_list_with_display_fields_filters_and_url(self):
        calls = []

        def fake_get_list(*args, **kwargs):
            calls.append((args, kwargs))
            return [{"name": "FAC 01", "factory_name": "Xưởng 1", "company": "KT2"}]

        self.frappe.get_list = fake_get_list
        res = self.module.factory_search(
            "Factory",
            "Xưởng",
            5,
            filters={"company": "KT2"},
            ctx=self.ctx,
        )
        self.assertEqual(calls[0][0], ("Factory",))
        self.assertFalse(calls[0][1]["ignore_permissions"])
        self.assertEqual(calls[0][1]["filters"], {"company": "KT2"})
        self.assertIn("factory_name", calls[0][1]["fields"])
        self.assertIn("company", calls[0][1]["fields"])
        self.assertEqual(res["records"][0]["url"], "/desk/factory/FAC%2001")

    def test_get_record_enforces_permissions_and_handles_missing(self):
        self.frappe.get_list = lambda *args, **kwargs: []
        missing = self.module.factory_get_record("Production Line", "LINE-1", ctx=self.ctx)
        self.assertFalse(missing["found"])
        self.assertIsNone(missing["record"])

        self.frappe.get_list = lambda *args, **kwargs: [
            {"name": "LINE-1", "line_code": "L01", "line_name": "Chuyền 1", "factory": "FAC-1"}
        ]
        found = self.module.factory_get_record("Production Line", "LINE-1", ctx=self.ctx)
        self.assertTrue(found["found"])
        self.assertEqual(found["record"]["url"], "/desk/production-line/LINE-1")

        with self.assertRaises(ValueError):
            self.module.factory_get_record("Production Line", "", ctx=self.ctx)

    def test_list_doctypes_includes_master_data_from_instructions(self):
        listed = self.module.factory_list_doctypes(ctx=self.ctx)
        for doctype in (
            "Company",
            "Factory",
            "Production Line",
            "Line Group",
            "Line Group Assignment",
            "Customer",
            "Production Season",
            "Product",
            "Product Variant",
            "Market",
            "Product Color",
            "ProductSize",
            "Factory Device",
        ):
            self.assertIn(doctype, listed["doctypes"])


class FlowAgentSetupTests(unittest.TestCase):
    def setUp(self):
        self.setup, self.frappe, self.constants = load_flow_agent_module(
            "setup_under_test",
            ROOT / "factory_management" / "flow_agent" / "setup.py",
        )

    def test_existing_agent_keeps_enabled_state_and_custom_tools_on_migrate(self):
        saved = []

        class AgentDoc:
            name = self.constants.AGENT_NAME
            title = self.constants.AGENT_NAME
            is_system_generated = 0
            description = "old"
            enabled = 1
            public = 0
            instructions = "old"
            roles = [types.SimpleNamespace(role="System Manager")]
            tools = [types.SimpleNamespace(tool="frappe/read_records")]

            def set(self, field, rows):
                setattr(self, field, [types.SimpleNamespace(**row) for row in rows])

            def save(self, ignore_permissions=False):
                saved.append(ignore_permissions)

        agent = AgentDoc()
        self.frappe.db = types.SimpleNamespace(
            exists=lambda dt, name=None: (
                (dt == "DocType" and name == "Flow Agent")
                or (dt == "Flow Agent" and name == self.constants.AGENT_NAME)
                or dt == "Flow Tool"
            ),
            get_value=lambda *args, **kwargs: "Gemini Helium High",
        )
        self.frappe.get_installed_apps = lambda: ["factory_management", "quality_control", "uqqc"]
        self.frappe.logger = lambda _name: types.SimpleNamespace(warning=lambda _message: None)
        self.frappe.get_doc = lambda dt, name=None: agent if dt == "Flow Agent" else types.SimpleNamespace(
            import_path=f"factory_management.flow_agent.tools.{name.split('/', 1)[1]}",
            type="Imported",
        )

        self.setup.after_migrate()

        self.assertEqual(saved, [True])
        self.assertEqual(agent.enabled, 1)
        self.assertEqual(agent.description, self.constants.AGENT_DESCRIPTION)
        tool_names = [row.tool for row in agent.tools]
        self.assertIn("frappe/read_records", tool_names)
        for name in self.constants.FLOW_TOOL_NAMES:
            self.assertIn(name, tool_names)
        for names in self.constants.OPTIONAL_REPORT_TOOLS.values():
            for name in names:
                self.assertIn(name, tool_names)


if __name__ == "__main__":
    unittest.main()
