app_name = "factory_management"
app_title = "Factory Management"
app_publisher = "Onichan"
app_description = "Factory master data, devices, API Management and Trim"
app_email = ""
app_license = "Proprietary"
add_to_apps_screen = [{
    "name": app_name,
    "title": app_title,
    "logo": "/assets/factory_management/images/factory-management-desktop.svg",
    "route": "/desk/factory-management",
    "has_permission": "factory_management.access.can_open",
}]

before_install = ["factory_management.trim.provision.ensure_role", "factory_management.install.ensure_content_role"]
before_migrate = ["factory_management.install.before_migrate", "factory_management.install.ensure_content_role"]
after_install = "factory_management.install.after_install"
after_migrate = [
    "factory_management.install.ensure_schema",
    "factory_management.flow_agent.setup.after_migrate",
]
after_request = ["factory_management.api_response.direct_qc_response"]
override_whitelisted_methods = {
    "frappe.desk.reportview.get": "factory_management.list_filters.get",
    "frappe.desk.reportview.get_list": "factory_management.list_filters.get_list",
    "frappe.desk.reportview.get_count": "factory_management.list_filters.get_count",
}
doctype_js = {
    "Data Import": "public/js/data_import_bulk_skip.js",
    "Product": "public/js/product_variant_combinations.js",
}
doctype_list_js = {
    "Trim": "public/js/trim_list.js",
}
flow_tools = [
    "factory_management.flow_agent.tools.factory_context",
    "factory_management.flow_agent.tools.factory_search",
    "factory_management.flow_agent.tools.factory_get_record",
    "factory_management.flow_agent.tools.factory_list_doctypes",
]

scheduler_events = {"daily": ["factory_management.trim.service.cleanup_snapshots"]}
has_permission = {"Web Page": "factory_management.web_page_permissions.has_permission"}
permission_query_conditions = {"Web Page": "factory_management.web_page_permissions.query_conditions"}
extend_doctype_class = {"File": ["factory_management.qc_knowledge.PrivateArticleFile"]}
doc_events = {
    "QC Knowledge Article": {"validate": "factory_management.qc_knowledge.validate_article"},
    "API Documentation Service": {"validate": "factory_management.api_docs.validate_service"},
    "API Documentation Endpoint": {"validate": "factory_management.api_docs.validate_endpoint"},
    "Factory Device": {
        "before_naming": "factory_management.device_registry.before_naming",
        "autoname": "factory_management.device_registry.autoname",
    },
    "Production Line": {
        "validate": "factory_management.production_line_naming.validate_unique_line_code",
    },
    "Trim": {"before_validate": "factory_management.trim.identity.set_derived_fields"},
    "Factory": {"before_naming": "factory_management.factory_naming.before_naming"},
    "Line Group": {
        "validate": "factory_management.line_group_assignment.validate_line_group",
        "on_update": "factory_management.line_group_assignment.sync_line_group_assignments",
    },
    "Line Group Assignment": {
        "before_validate": "factory_management.line_group_assignment.ensure_assignment_uid",
    },
}

app_include_js = [
    "factory_device.bundle.js",
    "/assets/factory_management/js/factory_device_list.js",
    "/assets/factory_management/js/line_group_form.js",
    "/assets/factory_management/js/hide_id_list_defaults.js",
    "/assets/factory_management/js/dock_url_fix_v1.js",
    "/assets/factory_management/js/desktop_shortcuts.js",
    "/assets/factory_management/js/sidebar_page_icons.js",
]
app_include_css = [
    "/assets/factory_management/css/desktop_shortcuts.css",
    "/assets/factory_management/css/import_pages.css",
]
