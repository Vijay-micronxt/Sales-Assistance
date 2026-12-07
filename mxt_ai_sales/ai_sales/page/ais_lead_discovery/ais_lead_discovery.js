// Copyright (c) 2026, MicroNXT Solutions
// Lead Discovery: AI finds businesses that match a published industry; a manager decides which become Leads.

const AIS_DISCOVERY_STATUS = {
	Queued: "blue",
	Searching: "blue",
	"Ready for Review": "orange",
	"No Results": "gray",
	Done: "green",
	"On Hold": "yellow",
	Failed: "red",
};
const AIS_BUSINESS_STATUS = { New: "orange", "Lead Created": "green", Rejected: "gray", Duplicate: "gray" };
const AIS_FIT = { Strong: "green", Possible: "blue", Weak: "gray", Unknown: "gray" };
const AIS_REAL = { Yes: ["green", __("Real business")], No: ["red", __("Not a business")], Unsure: ["yellow", __("Not certain")] };

frappe.pages["ais-lead-discovery"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Lead Discovery"), single_column: true });
	wrapper.ais_discovery = new AISLeadDiscovery(page);
};

frappe.pages["ais-lead-discovery"].on_page_show = function (wrapper) {
	const discovery = wrapper.ais_discovery;
	if (!discovery) return;
	const options = frappe.route_options || {};
	frappe.route_options = null;
	discovery.load(options.search || discovery.current);
};

class AISLeadDiscovery {
	constructor(page) {
		this.page = page;
		this.current = null;
		this.picked = new Set();
		this.page.set_secondary_action(__("Refresh"), () => this.load(this.current), "refresh");
		this.$body = $('<div class="ais-lead-discovery"></div>').appendTo(page.body);
	}

	load(search) {
		clearTimeout(this.timer);
		return frappe.call("mxt_ai_sales.discovery.get_discovery", { search: search || null }).then(({ message }) => this.render(message));
	}

	render(data) {
		const esc = frappe.utils.escape_html;
		this.data = data;
		this.current = data.search && data.search.name;
		this.picked.clear();
		this.$body.empty();
		if (data.can_act) {
			this.page.set_primary_action(__("New search"), () => this.new_search(), "search");
		}

		$(`<p class="text-muted" style="margin: 12px 0">${__(
			"AI looks on the web for businesses that match a published industry. Nothing becomes a Lead until you choose Create Leads."
		)}</p>`).appendTo(this.$body);

		if (!data.searches.length) {
			$(`<div class="frappe-card text-center text-muted" style="padding: 40px">${__(
				"No searches yet. Choose New search to find businesses."
			)}</div>`).appendTo(this.$body);
			return;
		}

		const $layout = $(`<div class="row">
			<div class="col-md-4 ais-searches"></div>
			<div class="col-md-8 ais-results"></div></div>`).appendTo(this.$body);
		this.render_searches($layout.find(".ais-searches"), data.searches);
		if (data.search) this.render_search($layout.find(".ais-results"), data.search, data.businesses, data.can_act);

		// While a search runs, check again every 15 seconds.
		if (data.search && ["Queued", "Searching"].includes(data.search.status)) {
			this.timer = setTimeout(() => {
				if (frappe.get_route_str() === "ais-lead-discovery") this.load(this.current);
			}, 15000);
		}
	}

	render_searches($el, searches) {
		const esc = frappe.utils.escape_html;
		const $list = $('<div class="frappe-card" style="padding: 4px 0"></div>').appendTo($el);
		searches.forEach((s) => {
			const active = s.name === this.current;
			$(`<div class="ais-search-row" style="padding: 8px 12px; cursor: pointer; border-bottom: 1px solid var(--border-color);
				${active ? "background: var(--control-bg)" : ""}">
				<div><b>${esc(s.title || s.name)}</b></div>
				<div class="small">
					<span class="indicator-pill ${AIS_DISCOVERY_STATUS[s.status] || "gray"}">${__(s.status)}</span>
					<span class="text-muted">${__("{0} new · {1} Leads", [s.new_count || 0, s.leads_created || 0])}
					· US$${(s.cost_usd || 0).toFixed(2)} · ${frappe.datetime.comment_when(s.creation)}</span>
				</div></div>`)
				.on("click", () => this.load(s.name))
				.appendTo($list);
		});
	}

	render_search($el, s, businesses, can_act) {
		const esc = frappe.utils.escape_html;
		const place = [s.cities ? s.cities.split("\n").join(", ") : "", s.state, s.country].filter(Boolean).join(", ");
		const $head = $(`<div class="frappe-card" style="padding: 12px 16px; margin-bottom: 12px">
			<div style="display: flex; justify-content: space-between; align-items: baseline">
				<div><b>${esc(s.title || s.name)}</b>
					<span class="indicator-pill ${AIS_DISCOVERY_STATUS[s.status] || "gray"}">${__(s.status)}</span></div>
				<a href="/app/ais-discovery-search/${encodeURIComponent(s.name)}" class="small">${esc(s.name)}</a>
			</div>
			<div class="small text-muted" style="margin-top: 4px">${esc(s.industry)}${
				s.business_category ? " · " + esc(s.business_category) : ""
			} · ${esc(place)}${s.keywords ? " · " + esc(s.keywords) : ""}</div>
			<div class="small" style="margin-top: 4px">${__(
				"Found {0}: {1} new, {2} already known. {3} Leads created. Cost US${4}.",
				[s.found_count || 0, s.new_count || 0, s.duplicate_count || 0, s.leads_created || 0, (s.cost_usd || 0).toFixed(3)]
			)}</div></div>`).appendTo($el);
		if (["Queued", "Searching"].includes(s.status)) {
			$head.append(`<div class="small text-muted" style="margin-top: 6px">${__(
				"Searching usually takes one to three minutes. This page refreshes by itself."
			)}</div>`);
		}
		if (s.error) $head.append(`<div class="small text-danger" style="margin-top: 6px">${esc(s.error)}</div>`);
		if (s.notes) $head.append(`<div class="small" style="margin-top: 6px">${__("AI")}: ${esc(s.notes)}</div>`);
		if (s.judge_notes) $head.append(`<div class="small text-warning" style="margin-top: 6px">${esc(s.judge_notes)}</div>`);
		if (s.dropped) {
			const $more = $(`<div class="small" style="margin-top: 6px"><a>${__("Not kept: {0}", [s.dropped.split("\n").length])}</a>
				<div class="text-muted" style="display: none; white-space: pre-line">${esc(s.dropped)}</div></div>`).appendTo($head);
			$more.find("a").on("click", () => $more.find("div").toggle());
		}

		if (!businesses.length) return;
		const open = businesses.filter((b) => b.status === "New");
		if (can_act && open.length) {
			const $bar = $(`<div style="margin-bottom: 8px">
				<button class="btn btn-sm btn-primary ais-create">${__("Create Leads from ticked")}</button>
				<button class="btn btn-sm btn-default ais-reject" style="margin-left: 6px">${__("Reject ticked")}</button>
				<span class="text-muted small" style="margin-left: 8px">${__(
					"Recommended businesses are ticked. Leads are owned by you."
				)}</span></div>`).appendTo($el);
			$bar.find(".ais-create").on("click", () => this.create(Array.from(this.picked)));
			$bar.find(".ais-reject").on("click", () => this.reject(Array.from(this.picked)));
		}

		const $table = $(`<table class="table frappe-card small" style="background: var(--card-bg)">
			<thead><tr><th style="width: 28px"></th><th>${__("Business")}</th><th>${__("Judge")}</th><th>${__("Status")}</th></tr></thead>
			<tbody></tbody></table>`).appendTo($el);
		businesses.forEach((b) => $table.find("tbody").append(this.business_row(b, can_act)));
	}

	business_row(b, can_act) {
		const esc = frappe.utils.escape_html;
		const link = (url, text) =>
			/^https?:\/\//.test(url || "") ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text || "");
		const contacts = [b.website ? link(b.website, b.website.replace(/^https?:\/\//, "")) : "", esc(b.phone || ""), esc(b.email || "")]
			.filter(Boolean)
			.join(" · ");
		const real = AIS_REAL[b.real_business];
		const judge = [
			real ? `<span class="indicator-pill ${real[0]}">${real[1]}</span>` : "",
			b.fit_verdict ? `<span class="indicator-pill ${AIS_FIT[b.fit_verdict]}">${__("Fit: {0}", [__(b.fit_verdict)])}</span>` : "",
		].join(" ");
		let status = `<span class="indicator-pill ${AIS_BUSINESS_STATUS[b.status] || "gray"}">${__(b.status)}</span>`;
		if (b.lead) status += `<div><a href="/app/lead/${encodeURIComponent(b.lead)}">${esc(b.lead)}</a></div>`;
		if (b.duplicate_of) {
			const route = frappe.router.slug(b.duplicate_doctype);
			status += `<div class="text-muted">${esc(b.duplicate_reason || "")}
				<a href="/app/${route}/${encodeURIComponent(b.duplicate_of)}">${esc(b.duplicate_of)}</a></div>`;
		}
		const $tr = $(`<tr>
			<td>${can_act && b.status === "New" ? '<input type="checkbox" class="ais-pick">' : ""}</td>
			<td><b>${esc(b.business_name)}</b>
				<div class="text-muted">${esc([b.city, b.state].filter(Boolean).join(", "))}${b.category ? " · " + esc(b.category) : ""}</div>
				${b.description ? `<div>${esc(b.description)}</div>` : ""}
				${contacts ? `<div>${contacts}</div>` : ""}
				<div class="text-muted">${link(b.source_url, __("source"))}${b.evidence ? ": " + esc(b.evidence) : ""}</div>
				${b.notes ? `<div class="text-muted" style="white-space: pre-line">${esc(b.notes)}</div>` : ""}</td>
			<td>${judge}<div class="text-muted">${esc(b.judge_reason || "")}</div></td>
			<td>${status}</td></tr>`);
		const $pick = $tr.find(".ais-pick");
		$pick.on("change", (e) => (e.target.checked ? this.picked.add(b.name) : this.picked.delete(b.name)));
		if (b.recommended && $pick.length) $pick.prop("checked", true).trigger("change");
		return $tr;
	}

	create(names) {
		if (!names.length) return frappe.msgprint(__("Tick one or more businesses first."));
		frappe.confirm(__("Create {0} Leads owned by you, with Lead Source AI Discovery?", [names.length]), () =>
			frappe
				.call({ method: "mxt_ai_sales.discovery.create_leads", args: { names }, freeze: true })
				.then(({ message: r }) => this.report(__("{0} Leads created.", [r.created.length]), r.skipped))
		);
	}

	reject(names) {
		if (!names.length) return frappe.msgprint(__("Tick one or more businesses first."));
		frappe.confirm(__("Reject {0} businesses? Later searches will not offer them again.", [names.length]), () =>
			frappe
				.call({ method: "mxt_ai_sales.discovery.reject_businesses", args: { names }, freeze: true })
				.then(({ message: r }) => this.report(__("{0} rejected.", [r.rejected.length]), r.skipped))
		);
	}

	report(message, skipped) {
		const esc = frappe.utils.escape_html;
		if (skipped && skipped.length) {
			frappe.msgprint(message + "<br><br>" + skipped.map(esc).join("<br>"));
		} else {
			frappe.show_alert({ message, indicator: "green" });
		}
		this.load(this.current);
	}

	new_search() {
		const d = new frappe.ui.Dialog({
			title: __("Find new businesses"),
			fields: [
				{
					fieldname: "industry",
					fieldtype: "Link",
					label: __("Industry"),
					options: "AIS Industry Profile",
					reqd: 1,
					get_query: () => ({ filters: { ais_status: "Published" } }),
					description: __("Only published industries can be searched."),
				},
				{
					fieldname: "business_category",
					fieldtype: "Link",
					label: __("Business category (optional)"),
					options: "AIS Business Category",
					get_query: () => ({ filters: { ais_status: "Published", industry: d.get_value("industry") || "" } }),
				},
				{ fieldname: "keywords", fieldtype: "Data", label: __("Keywords (optional)"), description: __("For example: footwear, electronics") },
				{ fieldtype: "Column Break" },
				{ fieldname: "country", fieldtype: "Link", label: __("Country"), options: "Country", default: frappe.defaults.get_default("country") },
				{ fieldname: "state", fieldtype: "Data", label: __("State") },
				{ fieldname: "cities", fieldtype: "Small Text", label: __("Cities"), description: __("One per line. Give a state or at least one city.") },
				{ fieldtype: "Section Break" },
				{ fieldname: "max_results", fieldtype: "Int", label: __("How many businesses"), default: 20, change: () => estimate() },
				{ fieldname: "estimate_html", fieldtype: "HTML" },
			],
			primary_action_label: __("Start search"),
			primary_action(values) {
				frappe
					.call({ method: "mxt_ai_sales.discovery.start_discovery", args: values, freeze: true })
					.then(({ message: name }) => {
						d.hide();
						frappe.show_alert({ message: __("Search started. Results appear here in a few minutes."), indicator: "blue" });
						discovery.load(name);
					});
			},
		});
		const discovery = this;
		const estimate = frappe.utils.debounce(() => {
			frappe.call("mxt_ai_sales.discovery.estimate_discovery", { max_results: d.get_value("max_results") }).then(({ message: e }) => {
				let html;
				if (!e.enabled || !e.has_keys) {
					html = `<p class="text-danger">${__("AI is not set up. Open AIS AI Settings to enable it.")}</p>`;
				} else {
					html = `<p class="text-muted">${__(
						"Looks for up to {0} businesses (most allowed: {1}). Estimated cost about US${2}. Budget left this month: US${3} of US${4}. Searches left today: {5}.",
						[e.count, e.max_results, e.estimate, e.remaining, e.cap, e.left_today]
					)}<br>${__(
						"Only the industry description, categories, places and keywords are sent to Anthropic, never your Leads or Customers."
					)}</p>`;
				}
				d.fields_dict.estimate_html.$wrapper.html(html);
			});
		}, 300);
		d.show();
		estimate();
	}
}
