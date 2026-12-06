frappe.listview_settings["AIS Lead Research"] = {
	get_indicator(doc) {
		const colors = {
			"Ready for Review": "orange",
			Applied: "green",
			Rejected: "gray",
			Failed: "red",
			"No Match": "gray",
			"On Hold": "yellow",
			Queued: "blue",
			Researching: "blue",
		};
		return [__(doc.status), colors[doc.status] || "blue", `status,=,${doc.status}`];
	},
};
