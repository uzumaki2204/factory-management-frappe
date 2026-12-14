"""Compatibility entry points for the offline migration utility, never HTTP methods."""
import frappe


def preflight(directory):
    return frappe.get_attr("quality_control.source_refresh.preflight")(directory)


def apply(directory):
    return frappe.get_attr("quality_control.source_refresh.apply")(directory)
