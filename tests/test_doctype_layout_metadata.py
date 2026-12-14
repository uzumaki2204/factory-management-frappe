"""Native Desk layout checks. Run with Python; no Frappe site needed."""

import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BREAKS = {"Tab Break", "Section Break", "Column Break"}
TARGETS = set("""
company customer department factory factory_device line_group line_group_assignment
market product product_color product_variant production_line production_season productsize
qc_defect qc_defect_position qc_favorite qc_inspection_event qc_legacy_map
qc_knowledge_article qc_knowledge_article_product
spl_import_run spl_purchase_order spl_purchase_order_item
uqqc_defect uqqc_defect_position uqqc_inspection_event
api_documentation_endpoint api_documentation_service
""".split())


def load(name):
    path = ROOT / "factory_management/doctype_metadata" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class DocTypeLayoutMetadataTests(unittest.TestCase):
    def test_layout_fields_and_references_are_valid(self):
        for name in sorted(TARGETS):
            with self.subTest(doctype=name):
                snapshot = load(name)
                data = snapshot["doctype"]
                fields = data["fields"] + snapshot.get("custom_fields", [])
                names = [field["fieldname"] for field in fields]
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual(data["custom"], 1)
                self.assertIn(fields[0]["fieldtype"], {"Section Break", "Tab Break"})
                if data.get("title_field"):
                    self.assertIn(data["title_field"], names)
                for field in snapshot.get("custom_fields", []):
                    if field.get("insert_after"):
                        self.assertIn(field["insert_after"], names)
                        self.assertNotEqual(field["insert_after"], field["fieldname"])
                for field in fields:
                    if field["fieldtype"] in BREAKS:
                        for flag in ("reqd", "unique", "in_list_view", "in_standard_filter", "in_preview"):
                            self.assertFalse(field.get(flag), (name, field["fieldname"], flag))
                        if field["fieldtype"] != "Column Break":
                            self.assertTrue(field.get("label"))

    def test_lists_are_compact_and_property_setters_agree(self):
        for name in sorted(TARGETS - {"spl_purchase_order_item", "qc_knowledge_article_product"}):
            with self.subTest(doctype=name):
                snapshot = load(name)
                fields = {field["fieldname"]: field for field in snapshot["doctype"]["fields"]}
                count = sum(bool(field.get("in_list_view")) for field in fields.values())
                self.assertTrue(2 <= count <= 5, count)
                self.assertTrue(snapshot["doctype"].get("title_field"), name)
                for hidden_field in ("legacy_id", "operation_id"):
                    if hidden_field in fields:
                        self.assertFalse(fields[hidden_field].get("in_list_view"), (name, hidden_field))
                self.assertTrue(snapshot["doctype"]["show_preview_popup"])
                self.assertGreaterEqual(sum(bool(field.get("in_preview")) for field in fields.values()), 2)
                self.assertTrue(any(field.get("in_standard_filter") for field in fields.values()))
                setters = snapshot.get("property_setters", [])
                self.assertEqual(len(setters), len({row["name"] for row in setters}))
                for setter in setters:
                    if setter.get("property") == "in_list_view":
                        field = fields[setter["field_name"]]
                        self.assertEqual(int(setter["value"]), int(bool(field.get("in_list_view"))))

    def test_inspection_opens_business_fields_before_sync_identifiers(self):
        for prefix in ("qc", "uqqc"):
            with self.subTest(prefix=prefix):
                fields = load(f"{prefix}_inspection_event")["doctype"]["fields"]
                tabs = [field for field in fields if field["fieldtype"] == "Tab Break"]
                self.assertEqual([field["label"] for field in tabs], ["Details", "Sync"])
                split = fields.index(tabs[1])
                business = {field["fieldname"] for field in fields[:split]}
                technical = {field["fieldname"] for field in fields[split:]}
                self.assertTrue({"device", "product", "occurred_at"}.issubset(business))
                self.assertTrue({"local_event_id", "synced_at"}.issubset(technical))
                self.assertNotIn("local_event_id", business)

    def test_purchase_order_items_keep_full_width_on_first_tab(self):
        fields = load("spl_purchase_order")["doctype"]["fields"]
        first = fields[1:next(i for i in range(1, len(fields)) if fields[i]["fieldtype"] == "Tab Break")]
        names = [field["fieldname"] for field in first]
        self.assertTrue({"po_number", "customer", "status", "items"}.issubset(names))
        section = names.index("spl_po_items_section")
        table = names.index("items")
        self.assertFalse(any(field["fieldtype"] == "Column Break" for field in first[section:table]))

    def test_layout_labels_have_vietnamese_translations(self):
        path = ROOT / "factory_management/translations/vi.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            translated = {row[0] for row in csv.reader(stream) if len(row) >= 2 and row[1]}
        for name in sorted(TARGETS):
            with self.subTest(doctype=name):
                for field in load(name)["doctype"]["fields"]:
                    if field["fieldtype"] in {"Tab Break", "Section Break"}:
                        self.assertIn(field["label"], translated)

    def test_custom_fields_have_explicit_anchors(self):
        for name in ("product", "api_documentation_service", "api_documentation_endpoint"):
            with self.subTest(doctype=name):
                for field in load(name)["custom_fields"]:
                    self.assertTrue(field.get("insert_after"), field["fieldname"])


if __name__ == "__main__":
    unittest.main()
