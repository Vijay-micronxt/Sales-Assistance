// Copyright (c) 2026, MicroNXT Solutions

const AIS_STAGE_COLOURS = {
	New: "blue",
	Researching: "light-blue",
	Contacted: "purple",
	Engaged: "orange",
	Qualified: "green",
	Disqualified: "red",
	Converted: "darkgrey",
};

frappe.listview_settings["AIS Prospect"] = {
	add_fields: ["stage", "band"],
	get_indicator(doc) {
		return [__(doc.stage), AIS_STAGE_COLOURS[doc.stage] || "gray", "stage,=," + doc.stage];
	},
};
