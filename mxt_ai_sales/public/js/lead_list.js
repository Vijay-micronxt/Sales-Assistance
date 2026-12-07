// MXT AI Sales: "Research with AI" on the Lead list, for AIS managers only.
// Wraps ERPNext's own onload rather than replacing it.
(() => {
	const settings = (frappe.listview_settings["Lead"] = frappe.listview_settings["Lead"] || {});
	const previous = settings.onload;
	settings.onload = function (listview) {
		if (previous) previous.apply(this, arguments);
		const manager =
			frappe.user.has_role(["AIS Administrator", "AIS Campaign Manager"]) || frappe.session.user === "Administrator";
		if (!manager) return;
		listview.page.add_actions_menu_item(__("Research with AI"), () =>
			ais_research_leads(listview.get_checked_items(true))
		);
	};
})();

// Estimate the cost, confirm, then queue AI research for the given Leads.
function ais_research_leads(leads, done) {
	if (!leads.length) {
		frappe.msgprint(__("Select one or more Leads first."));
		return;
	}
	frappe.call("mxt_ai_sales.research.estimate_research", { leads }).then(({ message: e }) => {
		if (!e.enabled || !e.has_keys) {
			frappe.msgprint(__("AI research is not set up. Open AIS AI Settings to enable it."));
			return;
		}
		if (!e.count) {
			frappe.msgprint(__("Nothing to research: these Leads have no company name or website, were researched recently, are waiting for review, or are flagged as test or spam."));
			return;
		}
		const skipped = e.skipped ? `<br>${__("{0} skipped, at no cost: no company name or website, already researched in the last 90 days, waiting for review, or flagged as test or spam.", [e.skipped])}` : "";
		frappe.confirm(
			__("Research {0} Leads?", [e.count]) +
				`<br>${frappe.utils.escape_html(e.model_label)}.` +
				`<br>${__("Estimated cost about US${0} (about US${1} each).", [e.estimate, e.per_lead])}` +
				`<br>${__("Budget left this month: US${0} of US${1}. Leads left today: {2}.", [e.remaining, e.cap, e.left_today])}` +
				skipped +
				`<br><br>${__("Each Lead's name, company name, city, state, country and website are sent to Anthropic, never its phone, email or notes. Nothing is changed until you apply it.")}`,
			() =>
				frappe
					.call({ method: "mxt_ai_sales.research.request_research", args: { leads }, freeze: true })
					.then(({ message: r }) => {
						frappe.msgprint(
							__("{0} Leads queued. Results appear on each Lead as it finishes.", [r.queued.length])
						);
						if (done) done(r);
					})
		);
	});
}
