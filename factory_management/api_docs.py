"""Editable API contracts in Desk, rendered as OpenAPI for Swagger UI."""

import json
import re
from urllib.parse import urlparse

import frappe
from frappe import _
from factory_management.api_access import ENDPOINT_ROLE_TYPE, REPORT_ROUTES


SERVICE_TYPE = "API Documentation Service"
ENDPOINT_TYPE = "API Documentation Endpoint"


def _manager_only():
    frappe.only_for("System Manager")


def _translate_descriptions(value):
    if isinstance(value, list):
        return [_translate_descriptions(item) for item in value]
    if isinstance(value, dict):
        return {key: _(item) if key in {"description", "summary"} and isinstance(item, str) else _translate_descriptions(item) for key, item in value.items()}
    return value


def _json_field(row, field, expected, default):
    value = row.get(field)
    if not value:
        return default
    try:
        result = json.loads(value)
    except (TypeError, ValueError):
        frappe.throw(_("Invalid API documentation JSON in {0}").format(row.operation_id), frappe.ValidationError)
    if not isinstance(result, expected):
        frappe.throw(_("Invalid API documentation JSON in {0}").format(row.operation_id), frappe.ValidationError)
    return result


@frappe.whitelist(methods=["GET"])
def services():
    _manager_only()
    rows = frappe.get_all(
        SERVICE_TYPE,
        filters={"is_active": 1},
        fields=["service_key", "service_title", "version", "description", "base_url", "openapi_url"],
        order_by="service_title asc",
    )
    return [
        {
            "key": row.service_key,
            "title": _(row.service_title),
            "version": row.version,
            "description": _(row.description) if row.description else "",
            "openapiUrl": row.openapi_url,
        }
        for row in rows
    ]


@frappe.whitelist(methods=["GET"])
def openapi(service: str = "qc"):
    _manager_only()
    service_name = frappe.db.get_value(SERVICE_TYPE, {"service_key": service, "is_active": 1}, "name")
    if not service_name:
        frappe.throw(_("API documentation service was not found"), frappe.DoesNotExistError)
    doc = frappe.get_doc(SERVICE_TYPE, service_name)
    rows = frappe.get_all(
        ENDPOINT_TYPE,
        filters={"service": service_name, "is_active": 1},
        fields=["name", "operation_id", "path", "http_method", "summary", "description", "tags_json", "parameters_json", "request_body_json", "responses_json", "security_json"],
        order_by="path asc, http_method asc",
    )
    roles_by_endpoint = {row.name: [] for row in rows}
    if roles_by_endpoint:
        role_rows = frappe.get_all(
            ENDPOINT_ROLE_TYPE,
            filters={"parent": ["in", list(roles_by_endpoint)], "parenttype": ENDPOINT_TYPE, "parentfield": "allowed_roles"},
            fields=["parent", "role"],
        )
        for role_row in role_rows:
            roles_by_endpoint[role_row.parent].append(role_row.role)
    paths = {}
    for row in rows:
        method = (row.http_method or "").lower()
        if not row.path.startswith("/") or method not in {"get", "post", "put", "patch", "delete"}:
            frappe.throw(_("Invalid API documentation route in {0}").format(row.operation_id), frappe.ValidationError)
        if method in paths.get(row.path, {}):
            frappe.throw(_("Duplicate API documentation route in {0}").format(row.operation_id), frappe.ValidationError)
        operation = {
            "operationId": row.operation_id,
            "summary": _(row.summary),
            "description": _(row.description) if row.description else "",
            "tags": [_(tag) for tag in _json_field(row, "tags_json", list, [])],
            "parameters": _translate_descriptions(_json_field(row, "parameters_json", list, [])),
            "responses": _translate_descriptions(_json_field(row, "responses_json", dict, {})),
            "security": _json_field(row, "security_json", list, [{"FrappeSession": []}, {"ApiToken": []}]),
        }
        if row.operation_id in REPORT_ROUTES or row.operation_id.startswith("uqqc_"):
            operation["x-allowed-roles"] = sorted(roles_by_endpoint[row.name])
        body = _json_field(row, "request_body_json", dict, {})
        if body:
            operation["requestBody"] = body
        paths.setdefault(row.path, {})[method] = operation
    return {
        "openapi": "3.1.0",
        "info": {
            "title": _(doc.service_title),
            "version": doc.version or "1.0.0",
            "description": _(doc.description) if doc.description else "",
        },
        "servers": [{"url": doc.base_url.rstrip("/") if doc.base_url else "/"}],
        "components": {
            "securitySchemes": {
                "FrappeSession": {"type": "apiKey", "in": "cookie", "name": "sid", "description": _("Frappe Desk session")},
                "ApiToken": {"type": "apiKey", "in": "header", "name": "Authorization", "description": _("token api_key:api_secret")},
            }
        },
        "paths": paths,
    }


def ensure_catalog():
    if frappe.db.exists("Page", "qc-api-docs"):
        page = frappe.get_doc("Page", "qc-api-docs")
        changed = False
        if page.module != "API Management":
            page.module = "API Management"
            changed = True
        if not any(row.role == "System Manager" for row in page.roles):
            page.append("roles", {"role": "System Manager"})
            changed = True
        if changed:
            page.flags.do_not_update_json = True
            page.save(ignore_permissions=True)
    else:
        # Standard Desk Pages must also be seeded on production sites where
        # Developer Mode is disabled. Frappe's standard-file importer uses
        # the same validation bypass for app-owned page definitions.
        page = frappe.get_doc({
            "doctype": "Page",
            "name": "qc-api-docs",
            "page_name": "qc-api-docs",
            "title": "API Documentation",
            "module": "API Management",
            "standard": "Yes",
            "roles": [{"role": "System Manager"}],
        })
        page.flags.ignore_validate = True
        page.flags.do_not_update_json = True
        page.insert(ignore_permissions=True)


def validate_service(doc, method=None):
    if not re.fullmatch(r"[a-z0-9_-]+", doc.service_key or ""):
        frappe.throw(_("Invalid API documentation service key"), frappe.ValidationError)
    for field in ("base_url", "openapi_url"):
        value = (doc.get(field) or "").strip()
        if not value:
            continue
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            frappe.throw(_("Invalid API documentation URL"), frappe.ValidationError)


def validate_endpoint(doc, method=None):
    if not (doc.path or "").startswith("/") or (doc.http_method or "").lower() not in {"get", "post", "put", "patch", "delete"}:
        frappe.throw(_("Invalid API documentation route in {0}").format(doc.operation_id), frappe.ValidationError)
    for field, expected in (
        ("tags_json", list), ("parameters_json", list), ("request_body_json", dict),
        ("responses_json", dict), ("security_json", list),
    ):
        _json_field(doc, field, expected, [] if expected is list else {})
    roles = [row.role for row in doc.get("allowed_roles") or []]
    if len(roles) != len(set(roles)):
        frappe.throw(_("Duplicate allowed API role in {0}").format(doc.operation_id), frappe.ValidationError)
    other = frappe.db.exists(ENDPOINT_TYPE, {
        "service": doc.service, "path": doc.path, "http_method": doc.http_method,
        "name": ["!=", doc.name],
    })
    if other:
        frappe.throw(_("Duplicate API documentation route in {0}").format(doc.operation_id), frappe.ValidationError)
