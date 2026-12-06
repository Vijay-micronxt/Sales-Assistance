// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS Prospect", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (!frm.doc.lead) {
			frm.add_custom_button(__("Create Lead"), () =>
				frm.call("create_lead").then(() => frm.reload_doc())
			);
		}
		if (frm.doc.stage === "Qualified" && !frm.doc.opportunity) {
			frm.add_custom_button(__("Create Opportunity"), () =>
				frappe.confirm(__("Create an ERPNext Opportunity for this prospect?"), () =>
					frm.call("create_opportunity").then(() => frm.reload_doc())
				)
			);
		}
	},
});
