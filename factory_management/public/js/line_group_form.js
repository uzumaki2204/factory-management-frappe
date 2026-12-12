// Line Group is a Custom DocType, so load through app_include_js.
frappe.ui.form.on("Line Group", {
	setup(frm) {
		frm.set_query("factory", () => ({
			filters: frm.doc.company ? { company: frm.doc.company } : {},
		}));

		const lineFilters = (otherField) => {
			const filters = { is_active: 1 };
			if (frm.doc.company) filters.company = frm.doc.company;
			if (frm.doc.factory) filters.factory = frm.doc.factory;
			const other = frm.doc[otherField];
			if (other) filters.name = ["!=", other];
			return { filters };
		};

		frm.set_query("line_1", () => lineFilters("line_2"));
		frm.set_query("line_2", () => lineFilters("line_1"));
	},

	async refresh(frm) {
		frm.set_df_property("line_1", "reqd", 1);
		frm.set_df_property("line_2", "reqd", 1);

		if (!frm.is_new() && !frm.doc.line_1 && !frm.doc.line_2) {
			const rows = await frappe.db.get_list("Line Group Assignment", {
				filters: { line_group: frm.doc.name, is_active: 1 },
				fields: ["line"],
				order_by: "creation asc",
				limit: 2,
			});
			if (rows?.length >= 1) frm.doc.line_1 = rows[0].line;
			if (rows?.length >= 2) frm.doc.line_2 = rows[1].line;
			frm.refresh_fields(["line_1", "line_2"]);
		}
	},

	company(frm) {
		return frm.set_value({ factory: null, line_1: null, line_2: null });
	},

	factory(frm) {
		return frm.set_value({ line_1: null, line_2: null });
	},

	async line_1(frm) {
		if (!frm.doc.line_1) return;
		if (frm.doc.line_1 === frm.doc.line_2) {
			frappe.msgprint(__("Line 1 and Line 2 must be different production lines."));
			await frm.set_value("line_1", null);
			return;
		}
		if (!frm.doc.company || !frm.doc.factory) {
			const res = await frappe.db.get_value("Production Line", frm.doc.line_1, ["company", "factory"]);
			const msg = res?.message || {};
			if (!frm.doc.company && msg.company) await frm.set_value("company", msg.company);
			if (!frm.doc.factory && msg.factory) await frm.set_value("factory", msg.factory);
		}
	},

	async line_2(frm) {
		if (!frm.doc.line_2) return;
		if (frm.doc.line_2 === frm.doc.line_1) {
			frappe.msgprint(__("Line 1 and Line 2 must be different production lines."));
			await frm.set_value("line_2", null);
			return;
		}
		if (!frm.doc.company || !frm.doc.factory) {
			const res = await frappe.db.get_value("Production Line", frm.doc.line_2, ["company", "factory"]);
			const msg = res?.message || {};
			if (!frm.doc.company && msg.company) await frm.set_value("company", msg.company);
			if (!frm.doc.factory && msg.factory) await frm.set_value("factory", msg.factory);
		}
	},

	validate(frm) {
		if (!frm.doc.line_1 || !frm.doc.line_2) {
			frappe.throw(__("Please select both Line 1 and Line 2."));
		}
		if (frm.doc.line_1 === frm.doc.line_2) {
			frappe.throw(__("Line 1 and Line 2 must be different production lines."));
		}
	},
});
