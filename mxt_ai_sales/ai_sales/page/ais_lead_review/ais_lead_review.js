// Copyright (c) 2026, MicroNXT Solutions
// Lead Review: every Lead with data problems, one row each, with the fixes on the row.

const AIS_PROBLEM_LABELS = {
	"Possible Test or Spam": __("Looks like test/spam"),
	"Unassigned Owner": __("No owner"),
	"Missing Contact": __("No email or phone"),
	"Missing Company": __("No company"),
	"Missing Source": __("No source"),
	"Internal Contact": __("Our own contact"),
	Stale: __("No recent activity"),
};
const AIS_PROBLEM_COLOURS = {
	"Possible Test or Spam": "red",
	"Unassigned Owner": "orange",
	"Missing Contact": "orange",
	"Missing Company": "yellow",
	"Missing Source": "yellow",
	"Internal Contact": "gray",
	Stale: "blue",
};

frappe.pages["ais-lead-review"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Lead Review"), single_column: true });
	const review = new AISLeadReview(page);
	page.set_primary_action(__("Run Audit"), () => review.run_audit(), "refresh");
	wrapper.ais_review = review;
};

frappe.pages["ais-lead-review"].on_page_show = function (wrapper) {
	const review = wrapper.ais_review;
	if (!review) return;
	const options = frappe.route_options || {};
	frappe.route_options = null;
	if ("problem" in options) {
		review.problem.set_value(options.problem || "");  // its change handler reloads
	} else {
		review.load();
	}
};

class AISLeadReview {
	constructor(page) {
		this.page = page;
		this.selected = new Set();
		this.filters = {};
		this.problem = page.add_field({
			fieldname: "problem",
			label: __("Problem"),
			fieldtype: "Select",
			options: [""].concat(Object.keys(AIS_PROBLEM_LABELS)),
			change: () => this.load(),
		});
		this.owner = page.add_field({
			fieldname: "owner",
			label: __("Current Owner"),
			fieldtype: "Link",
			options: "User",
			change: () => this.load(),
		});
		this.search = page.add_field({
			fieldname: "search",
			label: __("Search Lead or company"),
			fieldtype: "Data",
			change: () => this.load(),
		});
		this.page.add_actions_menu_item(__("Apply suggestions to selected"), () => this.apply(Array.from(this.selected)));
		this.page.add_actions_menu_item(__("Assign owner to selected"), () => this.assign(Array.from(this.selected)));
		this.page.add_actions_menu_item(__("Research selected with AI"), () => ais_research_leads(Array.from(this.selected)));
		this.$body = $('<div class="ais-lead-review"></div>').appendTo(page.body);
	}

	load() {
		return frappe
			.call("mxt_ai_sales.lead_review.get_lead_review", {
				problem: this.problem.get_value() || null,
				owner: this.owner.get_value() || null,
				search: this.search.get_value() || null,
			})
			.then((r) => this.render(r.message));
	}

	render(data) {
		const esc = frappe.utils.escape_html;
		this.data = data;
		this.selected.clear();
		this.$body.empty();

		const audit = data.last_audit
			? __("Last audit {0}: {1} Leads checked.", [
					frappe.datetime.comment_when(data.last_audit.finished_on),
					data.last_audit.leads_checked,
			  ])
			: __("No audit has run yet. Choose Run Audit.");
		$(`<p class="text-muted" style="margin: 12px 0 8px">${audit}
			${__("Suggestions are never written to a Lead until you apply them.")}</p>`).appendTo(this.$body);

		// Totals per problem: click one to filter.
		const $totals = $('<div style="margin-bottom: 12px"></div>').appendTo(this.$body);
		Object.entries(data.totals).forEach(([type, n]) => {
			$(`<button class="btn btn-xs btn-default" style="margin: 0 6px 6px 0">
				<span class="indicator-pill ${AIS_PROBLEM_COLOURS[type] || "gray"}">${esc(AIS_PROBLEM_LABELS[type] || type)}</span>
				<b style="margin-left: 4px">${n}</b></button>`)
				.on("click", () => this.problem.set_value(this.problem.get_value() === type ? "" : type))
				.appendTo($totals);
		});

		if (!data.rows.length) {
			$(`<div class="frappe-card text-center text-muted" style="padding: 40px">
				${__("No Leads need attention for these filters.")}</div>`).appendTo(this.$body);
			return;
		}

		const $table = $(`<table class="table table-hover frappe-card" style="background: var(--card-bg)">
			<thead><tr>
				<th style="width: 30px"><input type="checkbox" class="ais-all"></th>
				<th>${__("Lead")}</th>
				<th>${__("Owner")}</th>
				<th>${__("What needs fixing")}</th>
				<th>${__("AI research")}</th>
				<th style="width: 190px"></th>
			</tr></thead><tbody></tbody></table>`).appendTo(this.$body);
		const $tbody = $table.find("tbody");
		$table.find(".ais-all").on("change", (e) => {
			$tbody.find(".ais-pick").prop("checked", e.target.checked).trigger("change");
		});

		data.rows.forEach((row) => $tbody.append(this.row(row, data.can_act)));
		$(`<p class="text-muted small">${__("{0} Leads shown.", [data.total_leads])}</p>`).appendTo(this.$body);
	}

	row(row, can_act) {
		const esc = frappe.utils.escape_html;
		const owner = row.suggested_owner
			? `<div class="text-muted small">${esc(row.lead_owner || __("none"))}</div>
			   <div>→ <b>${esc(frappe.user.full_name(row.suggested_owner))}</b>
			   <span class="text-muted small">${__("suggested")}</span></div>`
			: esc(row.lead_owner ? frappe.user.full_name(row.lead_owner) : __("none"));
		const chips = row.problems
			.map(
				(p) => `<span class="indicator-pill ${AIS_PROBLEM_COLOURS[p.type] || "gray"} ais-chip"
					title="${esc(p.detail || "")}" style="margin: 0 4px 4px 0; cursor: default">
					${esc(AIS_PROBLEM_LABELS[p.type] || p.type)}
					${can_act ? `<a class="ais-dismiss" data-name="${esc(p.name)}" title="${__("Dismiss")}"
						style="margin-left: 4px">×</a>` : ""}</span>`
			)
			.join("");
		const spam = row.problems.find((p) => p.type === "Possible Test or Spam");
		const $tr = $(`<tr>
			<td><input type="checkbox" class="ais-pick"></td>
			<td><a href="/app/lead/${encodeURIComponent(row.lead)}"><b>${esc(row.title)}</b></a>
				<div class="text-muted small">${esc(row.lead)} · ${esc(__(row.status || ""))}</div></td>
			<td>${owner}</td>
			<td>${chips}</td>
			<td>${ais_research_cell(row)}</td>
			<td class="text-right"></td>
		</tr>`);
		$tr.find(".ais-pick").on("change", (e) =>
			e.target.checked ? this.selected.add(row.lead) : this.selected.delete(row.lead)
		);
		if (can_act) {
			const $actions = $tr.find("td:last");
			if (row.applicable) {
				$(`<button class="btn btn-xs btn-primary">${__("Apply suggestion")}</button>`)
					.on("click", () => this.apply([row.lead]))
					.appendTo($actions);
			}
			if (row.problems.some((p) => p.type === "Unassigned Owner")) {
				$(`<button class="btn btn-xs btn-default" style="margin-left: 4px">${__("Assign")}</button>`)
					.on("click", () => this.assign([row.lead], row.suggested_owner))
					.appendTo($actions);
			}
			if (spam) {
				$(`<button class="btn btn-xs btn-danger" style="margin-left: 4px">${__("Disable Lead")}</button>`)
					.on("click", () =>
						frappe.confirm(__("Disable Lead {0}? It stays in the system but drops out of lists.", [esc(row.title)]), () =>
							frappe.call("mxt_ai_sales.hygiene.apply_finding", { name: spam.name }).then(() => this.load())
						)
					)
					.appendTo($actions);
			}
			if (row.can_research) {
				$(`<button class="btn btn-xs btn-default" style="margin-left: 4px">${__("Research")}</button>`)
					.on("click", () => this.research(row.lead))
					.appendTo($actions);
			}
			$(`<button class="btn btn-xs btn-default" style="margin-left: 4px" title="${__("Ignore every problem on this Lead")}">${__("Ignore")}</button>`)
				.on("click", () =>
					frappe.confirm(__("Ignore all problems on {0}? Later audits will not raise them again.", [esc(row.title)]), () =>
						frappe.call("mxt_ai_sales.lead_review.dismiss_lead", { lead: row.lead }).then(() => this.load())
					)
				)
				.appendTo($actions);
			$tr.find(".ais-dismiss").on("click", (e) => {
				frappe
					.call("mxt_ai_sales.hygiene.dismiss_finding", { name: $(e.currentTarget).data("name") })
					.then(() => this.load());
			});
		}
		return $tr;
	}

	research(lead) {
		ais_research_leads([lead], () => this.load());
	}

	apply(leads) {
		if (!leads.length) return frappe.msgprint(__("Select at least one Lead"));
		frappe
			.call({ method: "mxt_ai_sales.lead_review.apply_suggestions", args: { leads }, freeze: true })
			.then((r) => this.report(r.message, __("{0} suggestions applied")));
	}

	assign(leads, suggested) {
		if (!leads.length) return frappe.msgprint(__("Select at least one Lead"));
		const dialog = new frappe.ui.Dialog({
			title: __("Assign owner to {0} Leads", [leads.length]),
			fields: [
				{ fieldname: "user", label: __("Salesperson"), fieldtype: "Link", options: "User", reqd: 1, default: suggested,
				  get_query: () => ({ filters: { enabled: 1, user_type: "System User" } }) },
			],
			primary_action_label: __("Assign"),
			primary_action: ({ user }) => {
				dialog.hide();
				frappe
					.call({ method: "mxt_ai_sales.lead_review.assign_owner", args: { leads, user }, freeze: true })
					.then((r) => this.report(r.message, __("{0} Leads assigned")));
			},
		});
		dialog.show();
	}

	report(results, message) {
		const errors = Object.entries(results || {}).filter(([, v]) => String(v).startsWith("Error"));
		const done = Object.keys(results || {}).length - errors.length;
		if (errors.length) {
			frappe.msgprint(errors.map(([k, v]) => `${frappe.utils.escape_html(k)}: ${frappe.utils.escape_html(v)}`).join("<br>"));
		} else {
			frappe.show_alert({ message: message.replace("{0}", done), indicator: "green" });
		}
		this.load();
	}

	run_audit() {
		frappe
			.call({ method: "mxt_ai_sales.hygiene.start_audit", freeze: true, freeze_message: __("Checking every Lead") })
			.then(() => this.load());
	}
}

// The AI research column: latest result for the Lead, linked to the Lead form where it is shown in full.
function ais_research_cell(row) {
	const esc = frappe.utils.escape_html;
	const r = row.ai;
	if (!r) return `<span class="text-muted small">${__("Not researched")}</span>`;
	const colours = { "Ready for Review": "orange", Applied: "green", Rejected: "gray", "No Match": "gray", Failed: "red", "On Hold": "yellow" };
	const parts = [`<span class="indicator-pill ${colours[r.status] || "blue"}">${esc(__(r.status))}</span>`];
	if (r.fit_verdict) parts.push(`<span class="small">${__("Fit: {0}", [esc(__(r.fit_verdict))])}</span>`);
	if (r.status === "Ready for Review" && r.proposals) {
		parts.push(`<a class="small" href="/app/lead/${encodeURIComponent(row.lead)}">${__("{0} suggestions", [r.proposals])}</a>`);
	}
	return parts.join(" ");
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
