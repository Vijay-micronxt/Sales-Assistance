// Copyright (c) 2026, MicroNXT Solutions

frappe.listview_settings["AIS Lead Finding"] = {
	get_indicator(doc) {
		const colors = { Open: "orange", Applied: "green", Acknowledged: "blue", Dismissed: "gray", Resolved: "green" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		list.page.add_inner_button(__("Run Audit"), () =>
			frappe.call("mxt_ai_sales.hygiene.start_audit").then((r) => {
				frappe.show_alert({ message: __("Audit {0} finished", [r.message]), indicator: "green" });
				list.refresh();
			})
		);
		list.page.add_action_item(__("Apply Selected"), () => {
			const names = list.get_checked_items(true);
			frappe
				.call("mxt_ai_sales.hygiene.apply_findings", { names })
				.then((r) => {
					const errors = Object.entries(r.message || {}).filter(([, v]) => String(v).startsWith("Error"));
					frappe.msgprint(
						errors.length
							? errors.map(([k, v]) => `${k}: ${v}`).join("<br>")
							: __("{0} findings applied", [names.length])
					);
					list.refresh();
				});
		});
	},
};
