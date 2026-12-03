"""Shared UQQC report columns and dimension expressions."""

REPORT_ROLES = {"QC Report Reader", "System Manager"}
FILTER_FIELDS_BY_TYPE = {
    "summary": ("qc", "company", "product"),
    "device": ("qc", "company", "product", "device", "market", "color", "size"),
}

# Match the UTC+7 day boundaries and QC1/QC2 extraction used by UQQC Query Reports.
QC_EXPR = (
    "CASE "
    "WHEN LOCATE('QC1', UPPER(device.device_name)) > 0 "
    "AND (LOCATE('QC2', UPPER(device.device_name)) = 0 "
    "OR LOCATE('QC1', UPPER(device.device_name)) < LOCATE('QC2', UPPER(device.device_name))) THEN 'QC1' "
    "WHEN LOCATE('QC2', UPPER(device.device_name)) > 0 THEN 'QC2' "
    "ELSE '' END"
)

BASE_FROM = (
    "FROM `tabUQQC Report Daily` e "
    "JOIN `tabFactory Device` device ON device.name = e.device "
    "JOIN `tabProduction Line` line ON line.name = e.line AND line.company = device.company "
    "JOIN `tabCompany` company ON company.name = line.company "
    "JOIN `tabProduct` product ON product.name = e.product"
)

DEVICE_JOINS = (
    " JOIN `tabMarket` market ON market.name = e.market"
    " JOIN `tabProduct Color` color ON color.name = e.color"
    " JOIN `tabProductSize` size ON size.name = e.size"
)

DATE_RANGE_WHERE = "e.report_date >= %(from_date)s AND e.report_date <= %(to_date)s"

FILTER_COLUMN_MAP = {
    "company": "company.name",
    "product": "product.name",
    "device": "e.device",
    "market": "e.market",
    "color": "e.color",
    "size": "e.size",
}

SUMMARY_COLUMNS = [
    {"fieldname": "occurredOn", "label": "Ngày", "fieldtype": "Date", "width": 100},
    {"fieldname": "deviceQc", "label": "QC", "fieldtype": "Data", "width": 70},
    {"fieldname": "companyName", "label": "Công ty", "fieldtype": "Data", "width": 150},
    {"fieldname": "sampleCode", "label": "Mã hàng", "fieldtype": "Data", "width": 120},
    {"fieldname": "pass", "label": "Số lượng đạt", "fieldtype": "Int", "width": 110},
    {"fieldname": "rework", "label": "Số lượng tái sửa", "fieldtype": "Int", "width": 120},
    {"fieldname": "defect", "label": "Số lượng lỗi", "fieldtype": "Int", "width": 100},
    {"fieldname": "inspected", "label": "Tổng kiểm", "fieldtype": "Int", "width": 100},
    {"fieldname": "defectRate", "label": "Tỷ lệ lỗi", "fieldtype": "Percent", "width": 100},
    {"fieldname": "totalRework", "label": "Lũy kế tái sửa", "fieldtype": "Int", "width": 120},
    {"fieldname": "totalPass", "label": "Lũy kế đạt", "fieldtype": "Int", "width": 110},
    {"fieldname": "totalDefect", "label": "Lũy kế lỗi", "fieldtype": "Int", "width": 100},
    {"fieldname": "totalInspected", "label": "Lũy kế kiểm", "fieldtype": "Int", "width": 110},
    {"fieldname": "totalDefectRate", "label": "Tỷ lệ lũy kế", "fieldtype": "Percent", "width": 120},
]

DEVICE_COLUMNS = [
    {"fieldname": "companyName", "label": "Công ty", "fieldtype": "Data", "width": 150},
    {"fieldname": "occurredOn", "label": "Ngày", "fieldtype": "Date", "width": 100},
    {"fieldname": "deviceQc", "label": "QC", "fieldtype": "Data", "width": 70},
    {"fieldname": "deviceName", "label": "Mã máy", "fieldtype": "Data", "width": 130},
    {"fieldname": "sampleCode", "label": "Mã hàng", "fieldtype": "Data", "width": 120},
    {"fieldname": "marketName", "label": "Thị trường", "fieldtype": "Data", "width": 100},
    {"fieldname": "colorCode", "label": "Màu", "fieldtype": "Data", "width": 80},
    {"fieldname": "sizeLabel", "label": "Size", "fieldtype": "Data", "width": 80},
    {"fieldname": "pass", "label": "Đạt", "fieldtype": "Int", "width": 90},
    {"fieldname": "rework", "label": "Tái sửa", "fieldtype": "Int", "width": 100},
    {"fieldname": "defect", "label": "Lỗi", "fieldtype": "Int", "width": 90},
]


