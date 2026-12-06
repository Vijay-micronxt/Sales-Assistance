// Copyright (c) 2026, MicroNXT Solutions

frappe.ui.form.on("AIS AI Settings", {
	refresh(frm) {
		frappe.call("mxt_ai_sales.research.get_status").then(({ message: s }) => {
			const esc = frappe.utils.escape_html;
			const row = (label, value) => `<tr><td class="text-muted">${label}</td><td>${value}</td></tr>`;
			const keys = s.key_count
				? __("{0} found in {1}", [s.key_count, esc(s.key_source)])
				: `<span class="text-danger">${__("None found. Add claude_api_keys to site config.")}</span>`;
			frm.get_field("usage_html").$wrapper.html(`
				<table class="table table-sm" style="margin: 0">
					${row(__("API keys"), keys)}
					${row(
						__("Spent this month"),
						`US$${s.spent.toFixed(2)} ${__("of")} US$${s.cap} (${__("left")}: US$${s.remaining.toFixed(2)})`
					)}
					${row(__("Held back per Lead"), `US$${s.estimate_per_lead}`)}
					${row(__("Researched today"), `${s.today} / ${s.daily_limit}`)}
					${row(__("Queued / on hold / to review"), `${s.queued} / ${s.on_hold} / ${s.to_review}`)}
					${s.sdk_installed ? "" : row(__("Setup"), `<span class="text-danger">${__("Run: bench pip install anthropic")}</span>`)}
				</table>
				<p class="text-muted small" style="margin-top: 6px">${__("The monthly cap is ai_sales_monthly_cap_usd in site config.")}</p>`);
		});
		frm.add_custom_button(__("Research queue"), () => frappe.set_route("List", "AIS Lead Research"));
	},
});
