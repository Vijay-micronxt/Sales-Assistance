// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS Lead Finding", {
	refresh(frm) {
		if (frm.doc.status !== "Open") return;
		const label = frm.doc.suggested_field ? __("Apply") : __("Acknowledge");
		frm.add_custom_button(label, () =>
			frappe
				.call("mxt_ai_sales.hygiene.apply_finding", {
					name: frm.doc.name,
					value: frm.doc.suggested_value || null,
				})
				.then(() => frm.reload_doc())
		);
		frm.add_custom_button(__("Dismiss"), () =>
			frappe
				.call("mxt_ai_sales.hygiene.dismiss_finding", { name: frm.doc.name })
				.then(() => frm.reload_doc())
		);
	},
});
