(() => {
	const DOCTYPES_TO_HIDE_ID = [
		"API Documentation Endpoint",
		"API Documentation Service",
		"Company",
		"Customer",
		"Department",
		"Factory",
		"Factory Data Epoch",
		"Line Group",
		"Line Group Assignment",
		"Market",
		"Product",
		"Product Color",
		"Product Variant",
		"Production Line",
		"Production Season",
		"ProductSize",
		"QC Defect",
		"QC Defect Position",
		"QC Favorite",
		"QC Inspection Event",
		"QC Legacy Map",
		"SPL Import Run",
		"SPL Purchase Order",
		"Trim",
		"Trim Import Run",
		"UQQC Defect",
		"UQQC Defect Position",
		"UQQC Inspection Event",
		"UQQC Report Daily",
		"UQQC Report Export",
		"UQQC Report Lifetime",
		"UQQC Report State",
	];

	frappe.listview_settings = frappe.listview_settings || {};
	for (const doctype of DOCTYPES_TO_HIDE_ID) {
		const current = frappe.listview_settings[doctype] || {};
		if (current.hide_name_column === undefined) {
			frappe.listview_settings[doctype] = { ...current, hide_name_column: true };
		}
	}
})();
