// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS Campaign", {
	refresh(frm) {
		if (frm.is_new()) return;
		const act = (method, label) =>
			frm.add_custom_button(__(label), () =>
				frm.call(method).then(() => frm.reload_doc())
			);
		if (["Planned", "Paused"].includes(frm.doc.status)) act("activate", "Activate");
		if (frm.doc.status === "Active") act("pause", "Pause");
		if (frm.doc.status !== "Closed") {
			frm.add_custom_button(__("Close"), () =>
				frappe.confirm(__("Close this campaign? It cannot be reopened."), () =>
					frm.call("close").then(() => frm.reload_doc())
				)
			);
		}
		if (frm.doc.status === "Active") {
			frm.add_custom_button(__("Prospects"), () =>
				frappe.set_route("List", "AIS Prospect", { campaign: frm.doc.name })
			);
		}
	},
});
