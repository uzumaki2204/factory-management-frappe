"""Compose route-specific permissions without expanding access to other pages."""

import frappe
import frappe.permissions

_EDIT_PERMISSIONS = {"create", "write", "delete", "share", "import", "export", "print", "email"}


def ensure_web_page_permissions():
    """Let System Managers open the Web Page form without changing other pages' access."""
    frappe.permissions.setup_custom_perms("Web Page")
    filters = {"parent": "Web Page", "role": "System Manager", "permlevel": 0, "if_owner": 0}
    name = frappe.db.get_value("Custom DocPerm", filters, "name")
    if name:
        row = frappe.get_doc("Custom DocPerm", name)
        changed = False
        for field in ("read", "write", "create", "delete"):
            if not row.get(field):
                row.set(field, 1)
                changed = True
        if changed:
            row.save(ignore_permissions=True)
    else:
        frappe.get_doc({
            "doctype": "Custom DocPerm",
            "parent": "Web Page",
            "parenttype": "DocType",
            "parentfield": "permissions",
            "role": "System Manager",
            "permlevel": 0,
            "read": 1,
            "write": 1,
            "create": 1,
            "delete": 1,
        }).insert(ignore_permissions=True)
    frappe.clear_cache(doctype="Web Page")


def _routes():
    apps = frappe.get_installed_apps()
    return [route for app, route in (("quality_control", "qc"), ("uqqc", "uqqc")) if app in apps]


def _has_other_page_role_permission(user, ptype):
    roles = set(frappe.get_roles(user)) - {"System Manager"}
    permission = "read" if ptype in (None, "select") else ptype
    return any(
        row.role in roles and row.get(permission)
        for row in frappe.get_meta("Web Page").permissions
    )


def has_permission(doc, ptype=None, user=None, **_kwargs):
    """Only System Managers may edit installed tablet pages."""
    user = user or frappe.session.user
    routes = _routes()
    if user == "Administrator" or not routes:
        return True
    roles = set(frappe.get_roles(user))
    if (doc.get("name") or "").lower() in routes or (doc.get("route") or "").strip("/") in routes:
        return ptype not in _EDIT_PERMISSIONS or "System Manager" in roles
    if "System Manager" in roles:
        return _has_other_page_role_permission(user, ptype)
    return True


def query_conditions(user=None, **_kwargs):
    user = user or frappe.session.user
    routes = _routes()
    if not routes or user == "Administrator" or "System Manager" not in frappe.get_roles(user):
        return ""
    if _has_other_page_role_permission(user, "read"):
        return ""
    values = ", ".join(frappe.db.escape(route) for route in routes)
    return f"(`tabWeb Page`.`name` IN ({values}) OR `tabWeb Page`.`route` IN ({values}))"
