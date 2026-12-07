// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS Lead Research", {
	refresh(frm) {
		frm.disable_save();
		const can_act =
			frappe.user.has_role(["AIS Administrator", "AIS Campaign Manager"]) || frappe.session.user === "Administrator";
		const colors = {
			"Ready for Review": "orange",
			Applied: "green",
			Rejected: "gray",
			Failed: "red",
			"No Match": "gray",
			"On Hold": "yellow",
		};
		frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "blue");
		frm.add_custom_button(__("Open Lead"), () => frappe.set_route("Form", "Lead", frm.doc.lead));
		if (!can_act) return;
		const close = (label) =>
			frm.add_custom_button(label, () =>
				frappe
					.call({ method: "mxt_ai_sales.research.reject_research", args: { name: frm.doc.name } })
					.then(() => frm.reload_doc())
			);
		if (frm.doc.status === "Ready for Review") {
			if ((frm.doc.proposals || []).length) {
				frm.add_custom_button(__("Review and apply"), () => review(frm)).addClass("btn-primary");
			}
			close(__("Reject"));
		}
		frappe.call({ method: "mxt_ai_sales.research.get_retry_offer", args: { name: frm.doc.name }, quiet: true }).then(({ message: offer }) => {
			if (!offer) return;
			frm.add_custom_button(offer.label, () =>
				frappe.confirm(__("{0}? This costs about US${1}. A Lead is retried only once.", [frappe.utils.escape_html(offer.label), offer.cost]), () =>
					frappe
						.call({ method: "mxt_ai_sales.research.retry_research", args: { name: frm.doc.name }, freeze: true })
						.then(() => frm.reload_doc())
				)
			);
		});
		if (["No Match", "Failed", "On Hold", "Queued"].includes(frm.doc.status)) {
			close(__("Close"));
		}
	},
});

function review(frm) {
	const esc = frappe.utils.escape_html;
	const fields = [
		{
			fieldtype: "HTML",
			options: `<p class="text-muted">${__("Tick the changes to write to the Lead. Check each source before accepting.")}</p>`,
		},
	];
	(frm.doc.proposals || []).forEach((p) => {
		const link = /^https?:\/\//.test(p.source_url || "")
			? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener">${__("source")}</a>`
			: "";
		fields.push({
			fieldname: p.name,
			fieldtype: "Check",
			label: `${esc(p.label)}: ${esc(p.current_value || "—")} → ${esc(p.proposed_value)} (${__(p.confidence)})`,
			default: p.confidence === "Low" ? 0 : 1,
			description: `${esc(p.evidence || "")} ${link}`,
		});
	});
	const d = new frappe.ui.Dialog({
		title: __("Apply AI research to {0}", [frm.doc.lead_title || frm.doc.lead]),
		fields,
		primary_action_label: __("Apply ticked"),
		primary_action(values) {
			const rows = (frm.doc.proposals || []).filter((p) => values[p.name]).map((p) => p.name);
			frappe
				.call({ method: "mxt_ai_sales.research.apply_research", args: { name: frm.doc.name, rows }, freeze: true })
				.then(({ message: r }) => {
					d.hide();
					let msg = r.applied.length
						? __("Lead updated: {0}", [r.applied.join(", ")])
						: __("Nothing applied; research closed.");
					if (r.skipped.length) msg += "<br>" + r.skipped.map(esc).join("<br>");
					frappe.msgprint(msg);
					frm.reload_doc();
				});
		},
	});
	d.show();
}
