"""Create and configure the site-owned factory Flow Agent."""

from pathlib import Path

import frappe
from frappe import _

from .constants import (
    AGENT_DESCRIPTION,
    AGENT_NAME,
    BUILTIN_READ_TOOLS,
    FLOW_TOOL_NAMES,
    OPTIONAL_REPORT_TOOLS,
)


def after_migrate() -> None:
    """Register tools and configure the Agent when Frappe Flow is installed."""
    if not frappe.db.exists("DocType", "Flow Agent"):
        return
    _ensure_tools()
    if not _get_model():
        frappe.logger("factory_management").warning(
            "Skipping Flow Agent setup because no enabled Flow Model exists."
        )
        return
    _ensure_agent()


def configure() -> dict[str, object]:
    """Configure the Agent explicitly as a System Manager operation."""
    frappe.only_for("System Manager")
    if not frappe.db.exists("DocType", "Flow Agent"):
        frappe.throw(_("Frappe Flow is not installed."))
    _ensure_tools()
    agent = _ensure_agent()
    if not agent:
        frappe.throw(_("Create an enabled Flow Model before configuring this Agent."))
    return {"agent": agent.name, "enabled": bool(agent.enabled), "status": "configured"}


def verify() -> dict[str, object]:
    """Report whether the Agent has the expected read-only configuration."""
    frappe.only_for("System Manager")
    if not frappe.db.exists("DocType", "Flow Agent") or not frappe.db.exists("Flow Agent", AGENT_NAME):
        return {"configuration_valid": False, "missing_agent": True}
    agent = frappe.get_doc("Flow Agent", AGENT_NAME)
    tools = {row.tool for row in agent.tools}
    missing_tools = sorted(set(FLOW_TOOL_NAMES) - tools)
    has_instructions = agent.instructions == _instructions()
    has_description = agent.description == AGENT_DESCRIPTION
    return {
        "agent": agent.name,
        "enabled": bool(agent.enabled),
        "public": bool(agent.public),
        "roles": [row.role for row in agent.roles],
        "tools": sorted(tools),
        "missing_tools": missing_tools,
        "has_description": has_description,
        "has_instructions": has_instructions,
        "configuration_valid": (
            not agent.public
            and bool(agent.roles)
            and not missing_tools
            and has_description
            and has_instructions
        ),
    }


def _ensure_tools() -> None:
    for name in FLOW_TOOL_NAMES:
        full_path = f"factory_management.flow_agent.tools.{name.split('/', 1)[1]}"
        existing = frappe.db.exists("Flow Tool", name)
        if existing:
            tool_doc = frappe.get_doc("Flow Tool", name)
            if tool_doc.import_path != full_path or tool_doc.type != "Imported":
                frappe.throw(_("Flow Tool has an unexpected definition: {0}").format(name))
            continue
        frappe.get_doc(
            {
                "doctype": "Flow Tool",
                "name": name,
                "type": "Imported",
                "import_path": full_path,
                "enabled": 1,
                "requires_confirmation": 0,
            }
        ).insert(ignore_permissions=True)


def _get_model() -> str | None:
    return frappe.db.get_value(
        "Flow Model",
        {"enabled": 1},
        "name",
        order_by="modified desc",
    )


def _initial_tools() -> list[str]:
    tools = list(FLOW_TOOL_NAMES)
    for name in (*BUILTIN_READ_TOOLS, *_available_report_tools()):
        if frappe.db.exists("Flow Tool", name) and name not in tools:
            tools.append(name)
    return tools


def _available_report_tools() -> list[str]:
    installed_apps = set(frappe.get_installed_apps())
    return [
        name
        for app, names in OPTIONAL_REPORT_TOOLS.items()
        if app in installed_apps
        for name in names
        if frappe.db.exists("Flow Tool", name)
    ]


def _ensure_agent():
    if frappe.db.exists("Flow Agent", AGENT_NAME):
        agent = frappe.get_doc("Flow Agent", AGENT_NAME)
        if agent.is_system_generated:
            frappe.throw(_("Use a site-managed Flow Agent: {0}").format(AGENT_NAME))
    else:
        agent = frappe.get_doc(
            {
                "doctype": "Flow Agent",
                "title": AGENT_NAME,
                "model": _get_model(),
                "description": AGENT_DESCRIPTION,
                "enabled": 0,
                "public": 0,
                "roles": [{"role": "System Manager"}],
                "tools": [{"tool": name} for name in _initial_tools()],
                "instructions": _instructions(),
            }
        )
        agent.insert(ignore_permissions=True)
        return agent

    changed = False
    if agent.description != AGENT_DESCRIPTION:
        agent.description = AGENT_DESCRIPTION
        changed = True
    if agent.public:
        agent.public = 0
        changed = True
    if not agent.roles:
        agent.set("roles", [{"role": "System Manager"}])
        changed = True

    existing_tools = [row.tool for row in agent.tools]
    desired_tools = list(dict.fromkeys([
        *existing_tools,
        *FLOW_TOOL_NAMES,
        *_available_report_tools(),
    ]))
    if existing_tools != desired_tools:
        agent.set("tools", [{"tool": name} for name in desired_tools])
        changed = True

    instructions = _instructions()
    if agent.instructions != instructions:
        agent.instructions = instructions
        changed = True

    if changed:
        agent.save(ignore_permissions=True)
    return agent


def _instructions() -> str:
    return Path(__file__).with_name("instructions.md").read_text(encoding="utf-8").strip()
