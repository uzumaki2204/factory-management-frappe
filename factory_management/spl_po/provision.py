"""Idempotent SPL metadata provisioning."""

from factory_management.spl_po.schema import TYPES


def ensure():
    from factory_management.install import _ensure_snapshot_doctype_shells, ensure_doctype, ensure_module
    from factory_management.uqqc.report_schema import ensure_index
    ensure_module()
    _ensure_snapshot_doctype_shells()
    for name in ("SPL Purchase Order Item", "SPL Purchase Order", "SPL Import Settings", "SPL Import Run"):
        ensure_doctype(name, TYPES[name], module="Factory Management", is_child=name.endswith("Item"))
    ensure_index("SPL Purchase Order Item", ["sample_code", "parent"], "spl_po_item_sample_parent")
    ensure_index("SPL Purchase Order", ["po_number"], "spl_po_number")
