// Copyright (c) 2026, MicroNXT Solutions
// Sales Dashboard: what needs doing today. Every number opens the list behind it.

frappe.pages["ais-sales-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Sales Dashboard"), single_column: true });
	page.set_secondary_action(__("Refresh"), () => load(page), "refresh");
	page.add_menu_item(__("Rebuild my follow-up list"), () => rebuild(page));
	wrapper.ais_page = page;
};

frappe.pages["ais-sales-dashboard"].on_page_show = function (wrapper) {
	wrapper.ais_page && load(wrapper.ais_page);
};

const AIS_TONES = { red: "var(--red-500)", orange: "var(--orange-500)", blue: "var(--blue-500)", green: "var(--green-500)" };

function load(page) {
	frappe.call("mxt_ai_sales.dashboard.get_dashboard").then((r) => render(page, r.message));
}

function rebuild(page) {
	frappe
		.call({ method: "mxt_ai_sales.followups.refresh_my_list", freeze: true, freeze_message: __("Building your list") })
		.then(() => load(page));
}

function go(route) {
	if (route[0] === "List") {
		frappe.route_options = route[2] || {};
		frappe.set_route("List", route[1]);
	} else {
		frappe.route_options = route[1] || {};
		frappe.set_route(route[0]);
	}
}

function section(title, subtitle) {
	return $(`<div style="margin: 24px 0 10px">
		<h5 style="margin: 0">${title}</h5>
		${subtitle ? `<div class="text-muted small">${subtitle}</div>` : ""}
	</div>`);
}

function action_cards(actions) {
	const $row = $('<div class="row"></div>');
	actions.forEach((a) => {
		const done = a.count === 0;
		$(`<div class="col-sm-6 col-md-3" style="margin-bottom: 12px">
			<div class="frappe-card ais-action-card" style="padding: 14px 16px; cursor: pointer; height: 100%;
				border-left: 4px solid ${AIS_TONES[a.tone] || "var(--gray-400)"}">
				<div class="text-muted small">${frappe.utils.escape_html(a.label)}</div>
				<div style="font-size: 28px; font-weight: 600; line-height: 1.3">${a.count}</div>
				<div class="small ${done ? "text-success" : "text-muted"}">
					${done ? "✓ " + __("All clear") : frappe.utils.escape_html(a.hint)}</div>
			</div></div>`)
			.on("click", () => go(a.route))
			.appendTo($row);
	});
	return $row;
}

function render(page, d) {
	const esc = frappe.utils.escape_html;
	const $b = $(page.body).empty().css({ "padding-bottom": "40px" });

	const waiting = d.my_actions.reduce((n, a) => n + a.count, 0) + (d.team_actions || []).reduce((n, a) => n + a.count, 0);
	$(`<div style="margin: 16px 0 4px">
		<h3 style="margin: 0">${__("Hello {0}", [esc(d.full_name.split(" ")[0])])}</h3>
		<div class="text-muted">${frappe.datetime.str_to_user(d.today)} ·
			${waiting ? __("{0} things are waiting for you below.", [waiting]) : __("Nothing is waiting for you. Good work.")}</div>
	</div>`).appendTo($b);

	// Setup checklist, only while something is missing.
	const missing = (d.setup || []).filter((s) => !s.done);
	if (missing.length) {
		section(__("Finish setting up"), __("{0} of {1} steps done", [d.setup.length - missing.length, d.setup.length])).appendTo($b);
		const $list = $('<div class="frappe-card" style="padding: 6px 16px"></div>').appendTo($b);
		d.setup.forEach((s) => {
			$(`<div style="padding: 8px 0; border-bottom: 1px solid var(--border-color); ${s.done ? "" : "cursor: pointer"}">
				<span style="display: inline-block; width: 22px">${s.done ? "✅" : "⬜"}</span>
				<span class="${s.done ? "text-muted" : ""}" style="${s.done ? "text-decoration: line-through" : "font-weight: 500"}">
					${esc(s.label)}</span>
				${s.done ? "" : `<div class="text-muted small" style="margin-left: 22px">${esc(s.hint)}</div>`}
			</div>`)
				.on("click", () => !s.done && go(s.route))
				.appendTo($list);
		});
	}

	section(__("Your actions today")).appendTo($b);
	action_cards(d.my_actions).appendTo($b);

	// Today's list.
	section(__("Your follow-up list"), __("Most urgent first. Open a row to act on it.")).appendTo($b);
	const $list = $('<div class="frappe-card" style="padding: 0"></div>').appendTo($b);
	if (!d.my_items.length) {
		$(`<div class="text-muted text-center" style="padding: 24px">
			${d.has_list_today ? __("You have handled everything on today's list.") : __("Your list for today has not been built yet.")}
			${d.has_list_today ? "" : `<div style="margin-top: 8px"><button class="btn btn-sm btn-default ais-rebuild">${__("Build it now")}</button></div>`}
		</div>`)
			.appendTo($list)
			.find(".ais-rebuild")
			.on("click", () => rebuild(page));
	}
	d.my_items.forEach((item) => {
		const $row = $(`<div style="display: flex; align-items: center; gap: 12px; padding: 10px 16px;
				border-bottom: 1px solid var(--border-color)">
			<div style="flex: 1; min-width: 0">
				<a class="ais-open" style="font-weight: 500">${esc(item.reference_title || item.reference_name)}</a>
				<span class="text-muted small"> · ${esc(__(item.reference_doctype))}</span>
				<div class="small text-muted">${esc(item.reason)}</div>
			</div>
			<button class="btn btn-xs btn-default ais-done">${__("Done")}</button>
			<button class="btn btn-xs btn-default ais-snooze">${__("Tomorrow")}</button>
		</div>`).appendTo($list);
		$row.find(".ais-open").on("click", () => frappe.set_route("Form", item.reference_doctype, item.reference_name));
		const set = (status, until) =>
			frappe
				.call("mxt_ai_sales.followups.set_item_status", { name: item.name, status, snoozed_until: until || null })
				.then(() => load(page));
		$row.find(".ais-done").on("click", () => set("Done"));
		$row.find(".ais-snooze").on("click", () => set("Snoozed", frappe.datetime.add_days(d.today, 1)));
	});
	if (d.my_items.length) {
		$(`<div style="padding: 8px 16px"><a>${__("See the full list")}</a></div>`)
			.on("click", () => go(["List", "AIS Follow-up Item", { user: d.user, for_date: d.today }]))
			.appendTo($list);
	}

	if (d.team_actions) {
		section(
			__("Team and data"),
			d.last_audit
				? __("Lead audit last ran {0}", [frappe.datetime.comment_when(d.last_audit.finished_on)]) +
						(d.stale_audit ? " · " + __("it should run daily; check the scheduler") : "")
				: __("The Lead audit has not run yet")
		).appendTo($b);
		action_cards(d.team_actions).appendTo($b);
	}

	if (d.team && d.team.length) {
		section(__("Today's follow-ups by person")).appendTo($b);
		const rows = d.team
			.map(
				(p) => `<tr>
				<td>${esc(p.full_name)}</td>
				<td class="text-right">${p.Open}</td>
				<td class="text-right">${p.Done}</td>
				<td class="text-right">${p.Snoozed + p.Dismissed}</td>
				<td class="text-right ${p.overdue ? "text-danger" : ""}">${p.overdue}</td>
			</tr>`
			)
			.join("");
		$(`<table class="table frappe-card" style="background: var(--card-bg)">
			<thead><tr><th>${__("Salesperson")}</th><th class="text-right">${__("Open")}</th>
			<th class="text-right">${__("Done")}</th><th class="text-right">${__("Snoozed or dismissed")}</th>
			<th class="text-right">${__("Overdue tasks")}</th></tr></thead><tbody>${rows}</tbody></table>`).appendTo($b);
	}

	section(__("Campaigns"), __("Prospects in each stage")).appendTo($b);
	if (!d.campaigns.length) {
		$(`<div class="frappe-card text-muted text-center" style="padding: 24px">${__("No active campaigns yet.")}</div>`).appendTo($b);
	} else {
		const head = d.campaigns[0].stages.map((s) => `<th class="text-right">${esc(__(s.stage))}</th>`).join("");
		const rows = d.campaigns
			.map(
				(c) => `<tr class="ais-campaign" data-name="${esc(c.name)}" style="cursor: pointer">
				<td><b>${esc(c.campaign_name)}</b>
					<div class="text-muted small">${esc(c.industry)} · ${esc(__(c.status))}</div></td>
				${c.stages.map((s) => `<td class="text-right ${s.count ? "" : "text-muted"}">${s.count}</td>`).join("")}
				<td class="text-right"><b>${c.total}</b></td></tr>`
			)
			.join("");
		$(`<table class="table table-hover frappe-card" style="background: var(--card-bg)">
			<thead><tr><th>${__("Campaign")}</th>${head}<th class="text-right">${__("Total")}</th></tr></thead>
			<tbody>${rows}</tbody></table>`)
			.appendTo($b)
			.find(".ais-campaign")
			.on("click", (e) => go(["List", "AIS Prospect", { campaign: $(e.currentTarget).data("name") }]));
	}
}
