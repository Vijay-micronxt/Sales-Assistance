// Copyright (c) 2026, MicroNXT Solutions
// AI Sales Guide: a plain-language tour of what the app does, who does what, and how to start.

frappe.pages["ais-guide"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("AI Sales Guide"), single_column: true });
	wrapper.ais_guide = new AISGuide(page);
};

frappe.pages["ais-guide"].on_page_show = function (wrapper) {
	if (wrapper.ais_guide) wrapper.ais_guide.load();
};

// Each section: id, title, paragraphs (plain text), optional steps, optional buttons [label, route].
// Kept as data so the guide stays easy to update as the app grows.
const AIS_GUIDE = [
	{
		id: "what",
		title: __("What AI Sales does"),
		text: [
			__("AI Sales helps the team find the right businesses, keep Lead data clean, and follow up every day without anything slipping."),
			__("It follows one rule everywhere: AI proposes, a person decides, and ERPNext records the result. Nothing is changed, created or sent until someone with the right role says yes."),
			__("It works with ERPNext's own Leads, Opportunities and Customers. It adds its own records next to them and never changes how ERPNext works."),
		],
		cards: [
			[__("Know the market"), __("Industries, business types, pain points and your products, written down once and reused everywhere.")],
			[__("Clean Lead data"), __("A daily audit finds duplicates, missing details, test entries and Leads nobody owns.")],
			[__("AI research"), __("Claude looks up a Lead's company on the web and suggests missing details, with sources.")],
			[__("Lead Discovery"), __("Claude finds new businesses that match your target; a manager picks which become Leads.")],
			[__("Daily follow-ups"), __("Each salesperson gets a short list each morning, with the reason for every item.")],
			[__("Campaigns"), __("Group prospects for a push, with a fixed set of rules for the whole campaign.")],
		],
	},
	{
		id: "roles",
		title: __("Who does what"),
		text: [__("Everyone gets one AI Sales role. The role decides what you see and what you can do.")],
		table: [
			[__("Role"), __("What they do")],
			[__("AIS Administrator"), __("Sets up the app: loads starter packs, AI settings, roles. Can do everything a manager can.")],
			[__("AIS Campaign Manager"), __("Runs sales: audits, fixes Lead data, AI research, Lead Discovery, campaigns. Writes drafts of market knowledge.")],
			[__("AIS Reviewer"), __("Approves or rejects drafts before they go live, and approves product claims. A second pair of eyes.")],
			[__("AIS Sales User"), __("Works their own follow-up list and prospects. Sees only published market knowledge.")],
			[__("AIS Auditor"), __("Reads everything, changes nothing.")],
		],
		buttons: [[__("Users"), "List/User"]],
	},
	{
		id: "knowledge",
		title: __("Market knowledge: the building blocks"),
		text: [
			__("Everything AI Sales knows about your market is a record you can read and edit, never hidden in code. Each record goes through review before anyone uses it."),
		],
		table: [
			[__("Record"), __("What it holds")],
			[__("Industry Profile"), __("A market you sell to: description, the details worth knowing about a business there, who decides, and guidance for the AI.")],
			[__("Business Category"), __("A kind of business within an industry, for example single store or multi-branch, with typical size.")],
			[__("Pain Point"), __("A problem those businesses have, and the signs that show it.")],
			[__("Product"), __("What you sell: capabilities, and claims a Reviewer has approved.")],
			[__("Solution Mapping"), __("Which product answers which pain point, and the one-line pitch.")],
			[__("Scoring Model"), __("How a prospect is scored for fit, from its details.")],
			[__("Communication Policy"), __("When and how often the team may contact businesses, on which channels, and phrases never to use.")],
		],
		steps: [
			__("Draft: a manager writes or edits it."),
			__("In Review: the manager submits it; a different person reviews it."),
			__("Published: approved and in use. A published record cannot be edited; Revise makes a new draft, and the published version stays until the new one is approved."),
			__("Every published version is kept, so you can always see what was used and when."),
		],
		buttons: [
			[__("Industry Profiles"), "List/AIS Industry Profile"],
			[__("Products"), "List/AIS Product"],
			[__("Config Versions"), "List/AIS Config Version"],
		],
	},
	{
		id: "start",
		title: __("Getting started"),
		text: [__("Do these once, in this order. The checklist at the top shows which are done on this site.")],
		steps: [
			__("Load a starter pack (Starter Packs page). It creates drafts of an industry, its categories, pain points, products, scoring and policy. Nothing is published."),
			__("Read the drafts and change anything that does not match your business."),
			__("Publish in order: pain points, then the policy, then the industry, then its categories, then scoring, products and solution mappings. A record can only be published after the records it points to."),
			__("Publish the default Follow-up Policy and set its Default Owner: the person who gets Leads that have no real owner."),
			__("Give each person their AI Sales role, and the usual ERPNext Sales User or Sales Manager role."),
			__("Turn on AI in AIS AI Settings, if you will use AI research or Lead Discovery."),
		],
		buttons: [
			[__("Starter Packs"), "ais-starter-packs"],
			[__("Follow-up Policy"), "List/AIS Follow-up Policy"],
			[__("AI Settings"), "Form/AIS AI Settings"],
		],
	},
	{
		id: "daily",
		title: __("Daily work"),
		text: [
			__("Sales Dashboard: the first page of the day. Your actions with counts, and for managers the team's view and the setup checklist."),
			__("My Follow-ups: each morning every salesperson gets a short, ranked list with the reason for each item: a next action due, an overdue task, a new Lead not yet contacted, a Lead gone quiet, a qualified Lead with no opportunity, an overdue opportunity or a quotation with no follow-up. Mark items done, snooze or dismiss them."),
			__("Campaigns and prospects: a campaign groups prospects for a push and pins the published rules it uses, so later edits do not change a running campaign. Salespeople see only their own campaigns' prospects."),
		],
		buttons: [
			[__("Sales Dashboard"), "ais-sales-dashboard"],
			[__("My Follow-ups"), "query-report/AIS Daily Follow-ups"],
			[__("Campaigns"), "List/AIS Campaign"],
		],
	},
	{
		id: "review",
		title: __("Lead Review: keeping Lead data clean"),
		text: [
			__("Every day an audit checks all Leads and lists what needs attention: no owner, no email or phone, no company, no source, test or spam entries, and Leads with no recent activity. Possible duplicates are grouped separately."),
			__("Lead Review shows one row per Lead with its problems and a suggested fix. A manager applies the suggestion, assigns an owner, disables a test entry, or dismisses the problem. Duplicates are merged with ERPNext's own merge."),
			__("Suggestions are never written to a Lead until someone applies them."),
		],
		buttons: [
			[__("Lead Review"), "ais-lead-review"],
			[__("Duplicate Groups"), "List/AIS Duplicate Group"],
		],
	},
	{
		id: "research",
		title: __("AI research on a Lead"),
		text: [
			__("For a Lead you already have, Claude searches the web for its company and suggests missing details: organization name, website, city, state, country, general email and phone, industry and number of employees. Each suggestion comes with the page it was found on."),
		],
		steps: [
			__("Pick Leads in Lead Review or the Lead list and choose Research with AI. You see the cost before anything runs."),
			__("A low-cost model searches; a stronger model checks the result as a judge: is it the right company, and does each detail hold up?"),
			__("The result appears on the Lead, in the AI Sales panel at the top. Choose Review and apply, tick what is right, and only those values are written."),
			__("If the company could not be pinned down, a manager can try once more with a stronger model. A Lead is retried at most once."),
		],
		note: __("Skipped at no cost: Leads with no company name or website, Leads researched in the last 90 days, and Leads flagged as test or spam."),
		buttons: [
			[__("Lead Review"), "ais-lead-review"],
			[__("Lead Research records"), "List/AIS Lead Research"],
		],
	},
	{
		id: "discovery",
		title: __("Lead Discovery: finding new businesses"),
		text: [
			__("For businesses you do not have yet. Claude searches the web for businesses that match a published industry in the places you choose. A manager decides which become Leads."),
		],
		steps: [
			__("Open Lead Discovery and choose New search: industry, optional category, country, state or cities, optional keywords, and how many businesses. You see the estimated cost first."),
			__("Claude searches and lists businesses with their source pages. The app keeps only businesses seen on real search results, only general mailboxes such as info@, and never names of people."),
			__("Businesses you already know (as a Lead, Customer or earlier find) are marked as already known, with the match."),
			__("A judge checks the new ones once: is it a real business, and how well does it fit? Recommended ones are ticked."),
			__("Choose Create Leads from ticked. Each Lead is owned by you, has Lead Source AI Discovery, and carries a comment with the source. Reject the rest; they will not be offered again."),
		],
		buttons: [[__("Lead Discovery"), "ais-lead-discovery"]],
	},
	{
		id: "costs",
		title: __("Costs and the monthly budget"),
		text: [
			__("AI research and Lead Discovery share one monthly budget, set by your system administrator (US$10 unless changed). Every run records what it cost, and the AI Settings page shows what has been spent this month."),
			__("Typical costs with the default models: about US$0.06 to 0.12 per Lead researched, about US$0.10 to 0.20 per discovery search of 20 businesses."),
			__("Before anything runs, the app checks that the budget left covers it. When the budget is used up, waiting work is put on hold until next month or a higher budget. Daily limits apply too."),
		],
		buttons: [[__("AI Settings"), "Form/AIS AI Settings"]],
	},
	{
		id: "privacy",
		title: __("Privacy and safety"),
		steps: [
			__("For research, only a Lead's name, company name, city, state, country and website are sent to Anthropic; never its phone, email or notes."),
			__("For discovery, only the industry description, categories, places and keywords are sent; never your Leads or Customers."),
			__("AI keys are kept in the server's settings, never shown on screen or in error messages."),
			__("Personal email addresses found by the AI are refused; only general company mailboxes are kept."),
			__("Product claims are used only after a Reviewer approves them; communication policies list phrases that must never be used."),
		],
	},
	{
		id: "faq",
		title: __("Questions and fixes"),
		faq: [
			[__("A research or discovery search stays Queued."), __("The background worker for long jobs is not running. Ask your system administrator to check it.")],
			[__("It says AI is not set up."), __("Turn on AI in AIS AI Settings, and ask your system administrator to add the Claude key to the site's settings.")],
			[__("I cannot publish a record."), __("Publish the records it points to first; the message names them. Approval must come from a different person than the one who submitted.")],
			[__("The industry I want is not in Lead Discovery."), __("Only published industries can be searched. Publish it, with its pain points and policy.")],
			[__("I cannot delete a Lead."), __("AI research or a discovered business points to it. Delete those records first.")],
			[__("My follow-up list is empty."), __("The default Follow-up Policy must be published, and you need the AIS Sales User role.")],
		],
	},
];

class AISGuide {
	constructor(page) {
		this.page = page;
		this.$body = $('<div class="ais-guide" style="max-width: 1100px"></div>').appendTo(page.body);
	}

	load() {
		frappe.call({ method: "mxt_ai_sales.guide.get_guide", quiet: true }).then(({ message }) => this.render(message || {}));
	}

	render(data) {
		this.$body.empty();
		const $layout = $(`<div class="row" style="margin-top: 12px">
			<div class="col-md-3 hidden-xs hidden-sm"><div class="ais-guide-toc frappe-card" style="padding: 12px 16px; position: sticky; top: 80px"></div></div>
			<div class="col-md-9 ais-guide-main"></div></div>`).appendTo(this.$body);
		const $toc = $layout.find(".ais-guide-toc").append(`<div class="text-muted small" style="margin-bottom: 6px">${__("Contents")}</div>`);
		const $main = $layout.find(".ais-guide-main");

		this.progress($main, data);
		if (data.can_check_health) this.health($main);
		AIS_GUIDE.forEach((s) => {
			$(`<div class="small" style="margin-bottom: 4px"><a>${frappe.utils.escape_html(s.title)}</a></div>`)
				.on("click", () => document.getElementById(`ais-guide-${s.id}`).scrollIntoView({ behavior: "smooth" }))
				.appendTo($toc);
			$main.append(this.section(s));
		});
	}

	progress($main, data) {
		const esc = frappe.utils.escape_html;
		const steps = data.steps || [];
		const done = steps.filter((s) => s.done).length;
		const roles = (data.roles || []).map(esc).join(", ") || __("none");
		const $card = $(`<div class="frappe-card" style="padding: 16px 20px; margin-bottom: 16px">
			<div style="display: flex; justify-content: space-between; align-items: baseline">
				<b>${__("Where this site is")}</b>
				<span class="text-muted small">${__("{0} of {1} done", [done, steps.length])} · ${__("Your role")}: ${roles}</span>
			</div><div class="ais-steps" style="margin-top: 10px"></div></div>`).appendTo($main);
		steps.forEach((s) => {
			$(`<div style="padding: 3px 0; cursor: pointer">
				<span class="indicator-pill ${s.done ? "green" : "gray"}" style="min-width: 70px">${s.done ? __("Done") : __("To do")}</span>
				<span style="margin-left: 8px">${esc(s.label)}</span></div>`)
				.on("click", () => ais_guide_go(s.route))
				.appendTo($card.find(".ais-steps"));
		});
	}

	health($main) {
		const $card = $(`<div id="ais-guide-health" class="frappe-card" style="padding: 16px 20px; margin-bottom: 16px">
			<div style="display: flex; justify-content: space-between; align-items: baseline">
				<b>${__("Configuration health")}</b>
				<button class="btn btn-xs btn-default ais-recheck">${__("Check again")}</button>
			</div>
			<div class="text-muted small" style="margin-top: 4px">${__("Problems across published configuration that each record's own checks cannot see, such as a mapping that offers a retired product.")}</div>
			<div class="ais-health-body" style="margin-top: 10px">${__("Checking...")}</div></div>`).appendTo($main);
		const run = () => {
			$card.find(".ais-health-body").text(__("Checking..."));
			frappe.call({ method: "mxt_ai_sales.health.get_health", quiet: true })
				.then(({ message }) => this.render_health($card.find(".ais-health-body"), message || {}))
				.catch(() => $card.find(".ais-health-body").text(__("Could not run the check.")));
		};
		$card.find(".ais-recheck").on("click", run);
		run();
	}

	render_health($body, data) {
		const esc = frappe.utils.escape_html;
		const counts = data.counts || {};
		const findings = data.findings || [];
		const colour = { Error: "red", Warning: "orange", Info: "gray" };
		$body.empty();
		$body.append(`<div style="margin-bottom: 8px">
			<span class="indicator-pill red">${__("{0} errors", [counts.Error || 0])}</span>
			<span class="indicator-pill orange" style="margin-left: 6px">${__("{0} warnings", [counts.Warning || 0])}</span>
			<span class="indicator-pill gray" style="margin-left: 6px">${__("{0} notes", [counts.Info || 0])}</span></div>`);
		if (!findings.length) {
			$body.append(`<div class="text-muted">${__("No problems found in published configuration.")}</div>`);
			return;
		}
		const LIMIT = 25;
		findings.slice(0, LIMIT).forEach((r) => {
			$(`<div style="padding: 3px 0; cursor: pointer">
				<span class="indicator-pill ${colour[r.severity] || "gray"}" style="min-width: 70px">${esc(__(r.severity))}</span>
				<span style="margin-left: 8px"><b>${esc(r.name || "")}</b> <span class="text-muted small">${esc(__(r.doctype || ""))}</span></span>
				<div class="small" style="margin-left: 86px">${esc(r.message)}</div></div>`)
				.on("click", () => r.route && ais_guide_go(r.route))
				.appendTo($body);
		});
		if (findings.length > LIMIT) {
			$body.append(`<div class="text-muted small" style="margin-top: 6px">${__("And {0} more. Fix the errors first, then check again.", [findings.length - LIMIT])}</div>`);
		}
	}

	section(s) {
		const esc = frappe.utils.escape_html;
		const $s = $(`<div id="ais-guide-${s.id}" class="frappe-card" style="padding: 16px 20px; margin-bottom: 16px">
			<h4 style="margin-top: 0">${esc(s.title)}</h4></div>`);
		(s.text || []).forEach((t) => $s.append(`<p>${esc(t)}</p>`));
		if (s.cards) {
			const $grid = $('<div class="row"></div>').appendTo($s);
			s.cards.forEach(([title, text]) =>
				$grid.append(`<div class="col-sm-6 col-md-4" style="margin-bottom: 10px">
					<div style="border: 1px solid var(--border-color); border-radius: 8px; padding: 10px 12px; height: 100%">
					<b>${esc(title)}</b><div class="small text-muted">${esc(text)}</div></div></div>`)
			);
		}
		if (s.table) {
			const [head, ...rows] = s.table;
			$s.append(`<table class="table table-sm" style="margin-bottom: 10px">
				<thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
				<tbody>${rows.map((r) => `<tr><td style="white-space: nowrap"><b>${esc(r[0])}</b></td><td>${esc(r[1])}</td></tr>`).join("")}</tbody></table>`);
		}
		if (s.steps) {
			$s.append(`<ol style="padding-left: 20px">${s.steps.map((t) => `<li style="margin-bottom: 4px">${esc(t)}</li>`).join("")}</ol>`);
		}
		if (s.note) $s.append(`<p class="text-muted small">${esc(s.note)}</p>`);
		if (s.faq) {
			s.faq.forEach(([q, a]) => $s.append(`<p style="margin-bottom: 8px"><b>${esc(q)}</b><br>${esc(a)}</p>`));
		}
		if (s.buttons) {
			const $bar = $('<div style="margin-top: 6px"></div>').appendTo($s);
			s.buttons.forEach(([label, route]) =>
				$(`<button class="btn btn-xs btn-default" style="margin: 0 6px 6px 0">${__("Open {0}", [esc(label)])}</button>`)
					.on("click", () => ais_guide_go(route))
					.appendTo($bar)
			);
		}
		return $s;
	}
}

function ais_guide_go(route) {
	frappe.set_route(...route.split("/"));
}
