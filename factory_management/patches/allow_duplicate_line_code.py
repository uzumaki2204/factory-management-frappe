"""Allow duplicate Production Line codes across companies while dropping the global unique index."""

import re

import frappe

from factory_management.install import MASTER_TYPE_MODULES, MASTER_TYPES, ensure_doctype


DOCTYPE = "Production Line"


def _drop_line_code_unique_index():
    if not frappe.db.table_exists(DOCTYPE):
        return

    indexes = frappe.db.sql(
        """
        SELECT DISTINCT INDEX_NAME
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND COLUMN_NAME = 'line_code'
          AND NON_UNIQUE = 0
          AND INDEX_NAME != 'PRIMARY'
        """,
        (f"tab{DOCTYPE}",),
        pluck=True,
    )
    for index_name in indexes:
        if re.fullmatch(r"[A-Za-z0-9_]+", index_name):
            frappe.db.sql_ddl(f"ALTER TABLE `tab{DOCTYPE}` DROP INDEX `{index_name}`")


def execute():
    ensure_doctype(DOCTYPE, MASTER_TYPES[DOCTYPE], module=MASTER_TYPE_MODULES[DOCTYPE])
    _drop_line_code_unique_index()
    frappe.clear_cache(doctype=DOCTYPE)
