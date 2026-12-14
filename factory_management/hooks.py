app_name = "factory_management"
app_title = "Factory Management"
app_publisher = "Onichan"
app_description = "Quality Control"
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
before_migrate = before_install
after_install = "factory_management.install.after_install"
after_migrate = "factory_management.install.ensure_schema"
after_request = ["factory_management.api_response.direct_qc_response"]
data_import_providers = {
    "UQQC Inspection Event": "factory_management.uqqc.import_provider.UqqcInspectionEventImportProvider",
    "QC Inspection Event": "factory_management.quality_control.import_provider.QCInspectionEventImportProvider",
}
override_whitelisted_methods = {
    "frappe.desk.reportview.get": "factory_management.uqqc.list_filters.get",
    "frappe.desk.reportview.get_list": "factory_management.uqqc.list_filters.get_list",
    "frappe.desk.reportview.get_count": "factory_management.uqqc.list_filters.get_count",
}
doctype_js = {
    "Data Import": "public/js/data_import_bulk_skip.js",
}
doctype_list_js = {
    "Trim": "public/js/trim_list.js",
}
scheduler_events = {
    "cron": {"* * * * *": ["factory_management.spl_po.schedule.tick",
                                "factory_management.uqqc.report_schema.enqueue_backfill"]},
    "daily": ["factory_management.spl_po.service.cleanup_snapshots",
              "factory_management.trim.service.cleanup_snapshots",
              "factory_management.uqqc.report_export.cleanup"],
}
update_website_context = [
    "factory_management.qc_web_page.update_website_context",
    "factory_management.uqqc.web_page.update_website_context",
]
has_permission = {"Web Page": "factory_management.web_page_permissions.has_permission"}
permission_query_conditions = {"Web Page": "factory_management.web_page_permissions.query_conditions"}
extend_doctype_class = {"File": ["factory_management.qc_knowledge.PrivateArticleFile"]}
doc_events = {
    "QC Knowledge Article": {"validate": "factory_management.qc_knowledge.validate_article"},
    "UQQC Inspection Event": {
        "before_save": "factory_management.uqqc.rollup.before_save",
        "on_update": "factory_management.uqqc.rollup.on_update",
        "on_trash": "factory_management.uqqc.rollup.on_trash",
    },
    "SPL Import Settings": {"validate": "factory_management.spl_po.settings.validate"},
    "API Documentation Service": {"validate": "factory_management.api_docs.validate_service"},
    "API Documentation Endpoint": {"validate": "factory_management.api_docs.validate_endpoint"},
    "QC Defect": {"validate": "factory_management.catalog.validate_qc_defect"},
    "QC Defect Position": {"validate": "factory_management.catalog.validate_qc_position"},
    "UQQC Defect": {"validate": "factory_management.catalog.validate_uqqc_defect"},
    "UQQC Defect Position": {"validate": "factory_management.catalog.validate_uqqc_position"},
    "Factory Device": {
        "after_rename": "factory_management.uqqc.rollup.after_rename",
        "before_naming": "factory_management.device_registry.before_naming",
        "autoname": "factory_management.device_registry.autoname",
    },
    "Production Line": {
        "validate": "factory_management.production_line_naming.validate_unique_line_code",
        "after_rename": "factory_management.uqqc.rollup.after_rename",
    },
    "Product": {"after_rename": "factory_management.uqqc.rollup.after_rename"},
    "Market": {"after_rename": "factory_management.uqqc.rollup.after_rename"},
    "Product Color": {"after_rename": "factory_management.uqqc.rollup.after_rename"},
    "ProductSize": {"after_rename": "factory_management.uqqc.rollup.after_rename"},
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
    "/assets/factory_management/js/spl_import_settings.js",
]
app_include_css = [
    "/assets/factory_management/css/desktop_shortcuts.css",
    "/assets/factory_management/css/import_pages.css",
    "/assets/factory_management/css/spl_import_settings.css",
    "/assets/factory_management/css/uqqc_report.css",
]
