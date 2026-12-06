// Copyright (c) 2026, MicroNXT Solutions

frappe.listview_settings["AIS Follow-up Item"] = {
	filters: [
		["status", "=", "Open"],
		["for_date", "=", frappe.datetime.get_today()],
	],
	get_indicator(doc) {
		const colors = { Open: "orange", Done: "green", Snoozed: "blue", Dismissed: "gray" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		list.page.add_inner_button(__("Refresh My List"), () =>
			frappe.call("mxt_ai_sales.followups.refresh_my_list").then(() => list.refresh())
		);
		const set_status = (status, extra = {}) => {
			const names = list.get_checked_items(true);
			Promise.all(
				names.map((name) =>
					frappe.call("mxt_ai_sales.followups.set_item_status", { name, status, ...extra })
				)
			).then(() => list.refresh());
		};
		list.page.add_action_item(__("Mark Done"), () => set_status("Done"));
		list.page.add_action_item(__("Dismiss"), () => set_status("Dismissed"));
		list.page.add_action_item(__("Snooze"), () =>
			frappe.prompt(
				{ fieldname: "until", fieldtype: "Date", label: __("Snooze until"), reqd: 1 },
				(v) => set_status("Snoozed", { snoozed_until: v.until })
			)
		);
	},
};
