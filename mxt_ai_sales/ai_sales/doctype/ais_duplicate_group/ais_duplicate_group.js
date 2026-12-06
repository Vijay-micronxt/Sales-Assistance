// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS Duplicate Group", {
	refresh(frm) {
		if (frm.doc.status !== "Open") return;
		frm.add_custom_button(__("Merge into Lead to Keep"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save your choice of Lead to keep first"));
				return;
			}
			const others = frm.doc.members.map((m) => m.lead).filter((l) => l !== frm.doc.keep_lead);
			frappe.confirm(
				__("Merge {0} into {1}? Their history moves to {1} and they are removed. This cannot be undone.", [
					others.join(", "),
					frm.doc.keep_lead,
				]),
				() =>
					frappe
						.call("mxt_ai_sales.hygiene.merge_group", { name: frm.doc.name, keep_lead: frm.doc.keep_lead })
						.then(() => frm.reload_doc())
			);
		});
		frm.add_custom_button(__("Not Duplicates"), () =>
			frappe
				.call("mxt_ai_sales.hygiene.dismiss_group", { name: frm.doc.name })
				.then(() => frm.reload_doc())
		);
	},
});
