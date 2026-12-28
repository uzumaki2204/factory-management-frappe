"""Permission boundary for factory Flow tools."""

import frappe
from frappe import _
from frappe.flow import ToolContext

from .constants import AGENT_NAME


def validate_context(ctx: ToolContext) -> None:
    if not ctx or ctx.agent != AGENT_NAME or ctx.user != frappe.session.user:
        frappe.throw(_("Factory Agent context denied"), frappe.PermissionError)
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Factory Agent requires a signed-in user"), frappe.PermissionError)
    frappe.has_permission("Flow Agent", "read", AGENT_NAME, throw=True)
