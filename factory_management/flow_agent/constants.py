AGENT_NAME = "Trợ lý Kim Thành Group"
AGENT_DESCRIPTION = (
    "Tra cứu và giải thích dữ liệu công ty, xưởng, chuyền, khách hàng, mùa sản xuất, sản phẩm và thiết bị."
)

TOOL_NAMES = (
    "factory_context",
    "factory_search",
    "factory_get_record",
    "factory_list_doctypes",
)

FLOW_TOOL_NAMES = tuple(f"factory_management/{name}" for name in TOOL_NAMES)

BUILTIN_READ_TOOLS = (
    "frappe/find_doctypes",
    "frappe/describe",
    "frappe/read_records",
)

OPTIONAL_REPORT_TOOLS = {
    "quality_control": ("quality_control/read_qc_report",),
    "uqqc": ("uqqc/read_uqqc_report", "uqqc/find_uqqc_report_filters"),
}

DOCTYPE_FIELDS: dict[str, tuple[str, ...]] = {
    "Company": ("company_name", "company_code", "short_name", "active"),
    "Factory": ("factory_name", "factory_code", "factory_key", "company", "is_active"),
    "Production Line": ("line_code", "line_name", "factory", "company", "is_active"),
    "Line Group": ("group_code", "group_name", "company", "factory", "is_active", "line_1", "line_2"),
    "Line Group Assignment": ("line", "line_group", "is_active", "assignment_uid"),
    "Customer": ("customer_name", "customer_code", "is_active"),
    "Production Season": ("season_code", "season_name", "from_date", "to_date", "is_active"),
    "Product": ("product_code", "product_name", "customer", "production_season", "season", "is_active"),
    "Product Variant": ("product", "market", "product_color", "size", "is_active"),
    "Market": ("code", "name_en", "is_active"),
    "Product Color": ("color_code", "color_name", "is_active"),
    "ProductSize": ("size_code", "size_label", "sort_order", "is_active"),
    "Factory Device": ("device_name", "status", "is_active", "company", "factory", "line", "last_seen_at"),
    "Data Epoch": (),
    "Trim": (),
    "Item": ("item_code", "item_name", "item_group"),
}

FACTORY_DOCTYPES = frozenset(DOCTYPE_FIELDS)

MAX_LIMIT = 50
MAX_CONTEXT_CHARS = 12_000
