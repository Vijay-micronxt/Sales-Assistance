// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS AI Settings", {
	refresh(frm) {
		frappe.call("mxt_ai_sales.research.get_status").then(({ message: s }) => {
			const esc = frappe.utils.escape_html;
			const row = (label, value) => `<tr><td class="text-muted" style="width: 45%">${label}</td><td>${value}</td></tr>`;
			const good = (text) => `<span class="indicator-pill green">${esc(text)}</span>`;
			const bad = (text) => `<span class="indicator-pill red">${esc(text)}</span>`;

			let connection;
			if (!s.sdk_installed) {
				connection = bad(__("Not ready")) + `<div class="small text-muted">${__("Ask your system administrator to finish installing AI research.")}</div>`;
			} else if (s.key_count) {
				connection = good(__("Connected")) + `<div class="small text-muted">${esc(s.connection)}</div>`;
			} else {
				connection =
					bad(__("Not connected")) +
					`<div class="small text-muted">${__("Ask your system administrator to connect Claude, or enter a key below.")}</div>`;
			}
			const providers = (s.providers || [])
				.map((p) => {
					const status = p.used_for_research
						? good(__("Used for research"))
						: `<span class="indicator-pill gray">${__("Not used for research")}</span>`;
					const keys = p.has_keys ? __("Key on this site") : __("No key on this site");
					const note = p.note ? ` ${esc(p.note)}` : "";
					return `<div style="margin-bottom: 4px"><b>${esc(p.label)}</b> ${status}<div class="small text-muted">${keys}.${note}</div></div>`;
				})
				.join("");
			const money = (n) => `US$${Number(n).toFixed(2)}`;
			frm.get_field("usage_html").$wrapper.html(`
				<table class="table table-sm" style="margin: 0">
					${row(__("Claude"), connection)}
					${row(__("How each Lead is researched"), (s.models || []).map((m) => `${esc(m.step)}: ${esc(m.model)}`).join("<br>"))}
					${row(__("AI providers on this site"), providers)}
					${row(__("Budget this month"), __("{0} used of {1}, {2} left", [money(s.spent), money(s.cap), money(s.remaining)]))}
					${row(__("Usual cost per Lead"), __("About {0}", [money(s.estimate_per_lead)]))}
					${row(__("Leads researched today"), __("{0} of {1}", [s.today, s.daily_limit]))}
					${row(__("Waiting / paused / to review"), `${s.queued} / ${s.on_hold} / ${s.to_review}`)}
				</table>
				<p class="text-muted small" style="margin-top: 6px">${__("The monthly budget is set by your system administrator.")}</p>`);
		});
		frm.add_custom_button(__("Research results"), () => frappe.set_route("List", "AIS Lead Research"));
	},
});
