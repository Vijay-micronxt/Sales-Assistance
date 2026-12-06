// Copyright (c) 2026, MicroNXT Solutions

frappe.query_reports["AIS Daily Follow-ups"] = {
	filters: [
		{ fieldname: "user", label: __("Salesperson"), fieldtype: "Link", options: "User", default: frappe.session.user },
		{ fieldname: "for_date", label: __("Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nOpen\nDone\nSnoozed\nDismissed", default: "Open" },
	],
};
