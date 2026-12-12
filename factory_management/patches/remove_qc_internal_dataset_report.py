"""Remove retired QC Internal Dataset report and sync Quality Control menu icons."""

import frappe

from factory_management.patches.unpin_import_spl_desktop_icon import (
    remove_qc_internal_dataset_report,
    sync_sidebar_icons,
)


def execute():
    remove_qc_internal_dataset_report()
    sync_sidebar_icons()
    frappe.clear_cache()
