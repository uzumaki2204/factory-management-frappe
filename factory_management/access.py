"""Desk app visibility for Factory Management."""

import frappe


ALLOWED_ROLES = {"System Manager", "QC Report Reader", "QC Content Manager", "UQQC Catalog Manager", "Trim Manager"}


def can_open():
    user = frappe.session.user
    if user == "Administrator":
        return True
    if user == "Guest":
        return False
    return bool(ALLOWED_ROLES.intersection(frappe.get_roles(user)))
