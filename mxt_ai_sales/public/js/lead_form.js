// MXT AI Sales: an "AI Sales" panel at the top of the Lead form.
// Shows the audit's suggestions and the latest AI research, with actions for managers.
// Nothing is written to the Lead until someone applies it.

frappe.ui.form.on("Lead", {
	refresh(frm) {
		const $old = frm.layout.wrapper.find(".ais-lead-panel");
		if (frm.is_new()) return $old.remove();
		frappe
			.call({ method: "mxt_ai_sales.research.get_lead_ai", args: { lead: frm.doc.name }, quiet: true })
			.then(({ message: d }) => {
				frm.layout.wrapper.find(".ais-lead-panel").remove();
				if (!d || !d.visible) return;
				ais_lead_panel(frm, d).prependTo(frm.layout.wrapper);
			});
	},
});

function ais_lead_panel(frm, d) {
	const esc = frappe.utils.escape_html;
	const $panel = $(`<div class="ais-lead-panel frappe-card" style="margin: 0 0 15px; padding: 12px 16px">
		<div style="font-weight: 600; margin-bottom: 8px">${__("AI Sales")}</div></div>`);

	// Data checks from the audit
	if (d.findings.length) {
		const $checks = $(`<div style="margin-bottom: 10px">
			<div class="text-muted small" style="margin-bottom: 4px">${__("Data checks")}</div></div>`).appendTo($panel);
		d.findings.forEach((f) => {
			const suggestion = f.suggested_value
				? ` <span class="text-muted">→ ${__("suggested")}: <b>${esc(
						f.suggested_field === "lead_owner" ? frappe.user.full_name(f.suggested_value) : f.suggested_value
				  )}</b></span>`
				: "";
			const $line = $(`<div style="margin-bottom: 4px">
				<span class="indicator-pill orange">${esc(__(f.finding_type))}</span>
				<span class="small">${esc(f.detail || "")}</span>${suggestion}
				<span class="ais-actions" style="margin-left: 6px"></span></div>`).appendTo($checks);
			if (!d.can_act) return;
			const $actions = $line.find(".ais-actions");
			if (f.suggested_value) {
				$(`<button class="btn btn-xs btn-primary">${__("Apply")}</button>`)
					.on("click", () =>
						frappe.call("mxt_ai_sales.hygiene.apply_finding", { name: f.name }).then(() => frm.reload_doc())
					)
					.appendTo($actions);
			}
			$(`<button class="btn btn-xs btn-default" style="margin-left: 4px">${__("Ignore")}</button>`)
				.on("click", () =>
					frappe.call("mxt_ai_sales.hygiene.dismiss_finding", { name: f.name }).then(() => frm.reload_doc())
				)
				.appendTo($actions);
		});
	}

	// AI research
	const $ai = $(`<div><div class="text-muted small" style="margin-bottom: 4px">${__("AI research")}</div></div>`).appendTo(
		$panel
	);
	const r = d.research;
	const link = r ? ` <a href="/app/ais-lead-research/${encodeURIComponent(r.name)}" class="small">${esc(r.name)}</a>` : "";
	if (!r) {
		$ai.append(`<div class="small">${__("Not researched yet.")}</div>`);
	} else if (["Queued", "Researching"].includes(r.status)) {
		$ai.append(`<div class="small"><span class="indicator-pill blue">${__(r.status)}</span>
			${__("Results appear here when it finishes. Reload to check.")}${link}</div>`);
	} else if (["Failed", "On Hold"].includes(r.status)) {
		$ai.append(`<div class="small"><span class="indicator-pill ${r.status === "Failed" ? "red" : "yellow"}">${__(
			r.status
		)}</span> ${esc(r.error || "")}${link}</div>`);
	} else {
		const colours = { "Ready for Review": "orange", Applied: "green", Rejected: "gray", "No Match": "gray" };
		const same = { Yes: ["green", __("Right company")], No: ["red", __("Not the same company")], Unsure: ["yellow", __("Company not certain")] }[
			r.same_company
		];
		const fit = r.fit_verdict
			? `<span class="indicator-pill ${{ Strong: "green", Possible: "blue", Weak: "gray", Unknown: "gray" }[r.fit_verdict]}">${__(
					"Fit: {0}",
					[__(r.fit_verdict)]
			  )}</span>`
			: "";
		$ai.append(`<div style="margin-bottom: 6px">
			<span class="indicator-pill ${colours[r.status] || "gray"}">${__(r.status)}</span>
			${same ? `<span class="indicator-pill ${same[0]}">${same[1]}</span>` : ""} ${fit}
			<span class="text-muted small">${frappe.datetime.comment_when(r.creation)}</span>${link}</div>`);
		if (r.matched_company || r.summary) {
			$ai.append(`<div class="small" style="margin-bottom: 4px"><b>${esc(r.matched_company || "")}</b> ${esc(r.summary || "")}</div>`);
		}
		if (r.fit_industry || r.fit_reasons) {
			$ai.append(`<div class="small text-muted" style="margin-bottom: 4px">${esc(
				[r.fit_industry, r.fit_category].filter(Boolean).join(" · ")
			)} ${esc(r.fit_reasons || "")}</div>`);
		}
		if (r.judge_notes) {
			$ai.append(`<div class="small text-muted" style="margin-bottom: 4px">${__("Judge")}: ${esc(r.judge_notes)}</div>`);
		}
		if (r.candidates) {
			$ai.append(`<div class="small" style="margin-bottom: 4px">${__("Possible matches")}:<br>${esc(r.candidates).replace(
				/\n/g,
				"<br>"
			)}</div>`);
		}
		if (r.proposals.length) {
			const rows = r.proposals
				.map((p) => {
					const source = /^https?:\/\//.test(p.source_url || "")
						? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener">${__("source")}</a>`
						: "";
					return `<tr><td>${esc(p.label)}</td><td class="text-muted">${esc(p.current_value || "—")}</td>
						<td><b>${esc(p.proposed_value)}</b></td><td>${__(p.confidence)}</td>
						<td>${p.applied ? __("Applied") : source}</td></tr>`;
				})
				.join("");
			$ai.append(`<table class="table table-sm small" style="margin: 4px 0">
				<thead><tr><th>${__("Field")}</th><th>${__("Now")}</th><th>${__("Suggested")}</th>
				<th>${__("Confidence")}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`);
		}
		if (d.can_act && r.status === "Ready for Review") {
			const $buttons = $('<div style="margin-top: 6px"></div>').appendTo($ai);
			if (r.proposals.length) {
				$(`<button class="btn btn-xs btn-primary">${__("Review and apply")}</button>`)
					.on("click", () => ais_review_dialog(frm, r))
					.appendTo($buttons);
			}
			$(`<button class="btn btn-xs btn-default" style="margin-left: 4px">${__("Reject")}</button>`)
				.on("click", () =>
					frappe.call({ method: "mxt_ai_sales.research.reject_research", args: { name: r.name } }).then(() => frm.reload_doc())
				)
				.appendTo($buttons);
		}
	}
	if (r && r.retry) {
		$(`<button class="btn btn-xs btn-default" style="margin: 6px 4px 0 0">${esc(r.retry.label)}</button>`)
			.on("click", () => ais_retry(r.name, r.retry, () => frm.reload_doc()))
			.appendTo($ai);
	}
	if (d.needs_company) {
		$ai.append(`<div class="small text-muted" style="margin-top: 4px">${__(
			"Add the organization name or website to research this Lead with AI."
		)}</div>`);
	}
	if (d.can_research) {
		$(`<button class="btn btn-xs btn-default" style="margin-top: 6px">${r ? __("Research again with AI") : __("Research with AI")}</button>`)
			.on("click", () => ais_research_leads([frm.doc.name], () => frm.reload_doc()))
			.appendTo($ai);
	}
	return $panel;
}

function ais_review_dialog(frm, r) {
	const esc = frappe.utils.escape_html;
	const fields = [
		{
			fieldtype: "HTML",
			options: `<p class="text-muted">${__("Tick the changes to write to the Lead. Check each source before accepting.")}</p>`,
		},
	];
	r.proposals.forEach((p) => {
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
		title: __("Apply AI research"),
		fields,
		primary_action_label: __("Apply ticked"),
		primary_action(values) {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save your changes to the Lead first."));
				return;
			}
			const rows = r.proposals.filter((p) => values[p.name]).map((p) => p.name);
			frappe
				.call({ method: "mxt_ai_sales.research.apply_research", args: { name: r.name, rows }, freeze: true })
				.then(({ message: res }) => {
					d.hide();
					let msg = res.applied.length ? __("Lead updated: {0}", [res.applied.join(", ")]) : __("Nothing applied; research closed.");
					if (res.skipped.length) msg += "<br>" + res.skipped.map(esc).join("<br>");
					frappe.show_alert({ message: msg, indicator: "green" });
					frm.reload_doc();
				});
		},
	});
	d.show();
}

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

// A manager decides whether a stuck Lead is tried once more with the stronger model.
function ais_retry(name, offer, done) {
	frappe.confirm(
		__("{0}? This costs about US${1}. A Lead is retried only once.", [frappe.utils.escape_html(offer.label), offer.cost]),
		() =>
			frappe
				.call({ method: "mxt_ai_sales.research.retry_research", args: { name }, freeze: true })
				.then(() => {
					frappe.show_alert({ message: __("Queued. The result appears here when it finishes."), indicator: "blue" });
					if (done) done();
				})
	);
}
