// Copyright (c) 2026, MicroNXT Solutions
// Starter Packs: load example configuration as Drafts. Nothing is published.

frappe.pages["ais-starter-packs"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Starter Packs"),
		single_column: true,
	});
	page.set_secondary_action(__("Refresh"), () => render(page));
	render(page);
};

const STATE_COLOURS = { New: "blue", Draft: "orange", "In Review": "yellow", Published: "green", Retired: "grey" };

function render(page) {
	const $body = $(page.body).empty();
	$body.append(
		`<div class="alert alert-info" style="margin: 15px 0">
			${__("A starter pack adds example configuration so you can edit it instead of starting from a blank form.")}
			${__("Everything is created as a Draft, product claims are left unapproved, and nothing is published.")}
			${__("Loading a pack again changes nothing; records that are In Review or Published are never touched.")}
		</div>`
	);
	frappe.call("mxt_ai_sales.seed.get_packs").then((r) => {
		(r.message || []).forEach((pack) => $body.append(pack_card(pack, page)));
	});
}

function pack_card(pack, page) {
	const esc = frappe.utils.escape_html;
	const counts = {};
	pack.records.forEach((r) => (counts[r.state] = (counts[r.state] || 0) + 1));
	const summary = Object.entries(counts)
		.map(([state, n]) => `<span class="indicator-pill ${STATE_COLOURS[state] || "grey"}">${n} ${__(state)}</span>`)
		.join(" ");
	const rows = pack.records
		.map(
			(r) => `<tr>
				<td>${esc(__(r.doctype))}</td>
				<td>${esc(r.label)}</td>
				<td><span class="indicator-pill ${STATE_COLOURS[r.state] || "grey"}">${esc(__(r.state))}</span></td>
			</tr>`
		)
		.join("");
	const requires = pack.requires.length
		? `<p class="text-muted small">${__("Also loads")}: ${pack.requires.map(esc).join(", ")}</p>`
		: "";
	const $card = $(`
		<div class="frappe-card" style="padding: 15px; margin-bottom: 15px">
			<div class="flex justify-between align-center">
				<div>
					<h4 style="margin: 0 0 5px">${esc(pack.title)}</h4>
					<p style="margin: 0 0 5px">${esc(pack.description || "")}</p>
					${requires}
				</div>
				<button class="btn btn-primary btn-sm btn-load">${__("Load")}</button>
			</div>
			<div style="margin: 8px 0">${summary}
				<a class="small btn-toggle" style="margin-left: 8px">${__("Show records")}</a></div>
			<table class="table table-bordered small records" style="display: none">
				<thead><tr><th>${__("Type")}</th><th>${__("Record")}</th><th>${__("Current state")}</th></tr></thead>
				<tbody>${rows}</tbody>
			</table>
		</div>`);
	$card.find(".btn-toggle").on("click", () => $card.find(".records").toggle());
	$card.find(".btn-load").on("click", () => {
		frappe.confirm(
			__("Load {0}? New records are created as Drafts and existing Drafts are updated. Nothing is published.", [
				esc(pack.title),
			]),
			() =>
				frappe
					.call({
						method: "mxt_ai_sales.seed.load_starter_pack",
						args: { name: pack.name },
						freeze: true,
						freeze_message: __("Loading {0}", [esc(pack.title)]),
					})
					.then((r) => {
						show_result(r.message);
						render(page);
					})
		);
	});
	return $card;
}

function show_result(result) {
	const esc = frappe.utils.escape_html;
	const section = (label, items) =>
		items.length
			? `<p><b>${label} (${items.length})</b></p><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`
			: "";
	frappe.msgprint({
		title: __("Starter pack loaded"),
		indicator: "green",
		message:
			section(__("Created as Draft"), result.created) +
			section(__("Updated Drafts"), result.updated) +
			section(__("Left alone because they are no longer Drafts"), result.skipped) +
			(result.unchanged.length ? `<p>${__("{0} records were already up to date.", [result.unchanged.length])}</p>` : "") +
			`<p class="text-muted">${__("Next: open each record, replace the examples with your own, then Submit for Review.")}</p>`,
	});
}
