"""Add the contract-only Company marker and limit other master-data pickers."""

import frappe

from factory_management.install import DEVICE_TYPES, MASTER_TYPES, ensure_doctype


def execute():
    for name in (
        "Company",
        "Department",
        "Factory",
        "Factory Device",
        "Line Group",
        "Production Line",
    ):
        fields = MASTER_TYPES.get(name) or DEVICE_TYPES.get(name, [])
        ensure_doctype(name, fields, module="KTG Master Data")
        frappe.clear_cache(doctype=name)

    frappe.db.sql(
        "UPDATE `tabCompany` SET contract_management_only = 0 "
        "WHERE contract_management_only IS NULL"
    )
