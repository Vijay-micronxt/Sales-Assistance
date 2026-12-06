// Copyright (c) 2026, MicroNXT Solutions
// Findings are reviewed one row per Lead on the Lead Review page, so the list
// view sends people there. Report view (/app/ais-lead-finding/view/report)
// still shows one row per problem for exports.

frappe.listview_settings["AIS Lead Finding"] = {
	get_indicator(doc) {
		const colors = { Open: "orange", Applied: "green", Acknowledged: "blue", Dismissed: "gray", Resolved: "green" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		if (list.view_name !== "List") return;  // Report view stays available
		frappe.show_alert({ message: __("Findings are reviewed one row per Lead"), indicator: "blue" });
		frappe.set_route("ais-lead-review");
	},
};
