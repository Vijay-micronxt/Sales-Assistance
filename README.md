# MXT AI Sales (`mxt_ai_sales`)

A Frappe app that holds the configuration for MicroNXT's AI-assisted sales
acquisition. It's built for ERPNext v15 and works for any industry.

- **Phase 1, configuration:** industries, pain points, products, scoring,
  communication policy and lead sources. Every piece is versioned and goes
  through review before anything can use it.
- **Phase 2, daily sales work:** a Lead data-quality audit (duplicates, gaps,
  stale and test records), campaigns that pin published configuration,
  prospects kept inside their campaign's team, and a short daily follow-up
  list for each salesperson with the reason for each item.
- **Phase 3, AI Lead Research:** Claude looks up a Lead's company on the web and
  proposes changes; a manager applies them.
- **Phase 4, Lead Discovery:** Claude finds new businesses that match a
  published industry; a manager approves them into Leads.

AI only proposes; a person decides and ERPNext does the writing. There is no
outreach yet; a later phase adds it.

## Principles

- **Industries, products and policies are records, not code.** You add an
  industry in Desk. It needs no Python change and no migration.
- **Industry attributes are child-table rows.** They are never new columns.
- **Rules use a fixed list of 13 operators.** No Python, Jinja or regex from
  configuration is ever evaluated.
- **Published configuration is immutable.** Publishing writes a hashed
  snapshot to **AIS Config Version**. To change a published record, you revise
  it and publish a new version.
- **Policy layers can only tighten.** A child policy that raises a cap, adds a
  channel, widens the window or weakens consent is rejected on save.
- **AI proposes, a human validates, the ERP executes.** Records start as
  Draft. A different person approves them, and only reviewers approve product
  claims.
- **ERPNext core is untouched.** Lead, Opportunity, Customer and Item are
  reused as they are. The app adds no custom fields or scripts to them.
- **Secrets stay out of everything.** Credentials are Password fields at
  permission level 1, which only AIS Administrators can see. They are never
  written to snapshots, logs or seed files.

## Requirements

- Frappe v15 and ERPNext v15. It was developed and tested on Frappe 15.130.0
  and ERPNext 15.128.0. MXT backoffice runs 15.103.2 and 15.102.0.
- The `anthropic` Python package, for AI Lead Research only. It is listed in
  `pyproject.toml`; on an existing bench run `bench pip install anthropic`.

## Install (staging first)

Run these on a staging bench, not on the production site.

```bash
cd ~/frappe-bench
```

```bash
bench get-app https://github.com/Vijay-micronxt/Sales-Assistance.git --branch <branch>
```

```bash
bench --site <staging-site> install-app mxt_ai_sales
```

```bash
bench --site <staging-site> migrate
```

The repository is private, so `bench get-app` needs GitHub credentials on the
server. A deploy key or a personal access token in the URL both work.

Installing creates:

- the 24 DocTypes in module **AI Sales**
- five roles
- one approval workflow per configuration DocType
- the **AI Sales** workspace

Installing does not load any sample data.

## Seed packs (optional, explicit)

In Desk, an AIS Administrator opens **AI Sales → Starter Packs**. The page
lists each pack with its records and their current state (New, Draft,
Published and so on). **Load** asks for confirmation, loads the pack and the
packs it needs, then lists what was created, updated or left alone. If any
record fails, nothing from that load is kept.

From the server, the same packs load with:

```bash
bench --site <site> execute mxt_ai_sales.seed.load_pack --kwargs '{"name": "tiles_sanitaryware"}'
```

```bash
bench --site <site> execute mxt_ai_sales.seed.load_pack --kwargs '{"name": "healthcare_b2b"}'
```

| Pack | What it contains |
| --- | --- |
| `baseline` | Global outreach and follow-up policies, two lead sources and three **sample** products. Loaded automatically by the packs below. |
| `tiles_sanitaryware` | First target segment: dealers, distributors and project suppliers. Solution mappings use the real offerings from `micronxt_offerings`. |
| `healthcare_b2b` | Selling operations software to clinics, labs, pharmacies and distributors as businesses. No patient-data attributes; the agent guidance and policy disclosures forbid patient data. |
| `micronxt_offerings` | MicroNXT and StoreNXT's real products and services, written from delivered projects: ERPNext implementation, StoreNXT POS, RFID store suite, owner dashboards, loyalty and WhatsApp, mobile sales and partner app, AI assistant. Claims load unapproved. |
| `apparel_retail` | Clothing, saree and textile stores and their wholesalers: industry, eight pain points, three categories (single showroom, multi-branch, wholesaler), scoring model, outreach policy and solution mappings to the real offerings. The first target for Lead Discovery ([plan](docs/lead-discovery-plan.md)). |
| `distribution_wholesale` | Distributors, wholesalers and super stockists with dealer networks and field sales: industry, eight pain points (dealer orders, credit limits, collections, salesman visibility, stock, Tally, schemes, serial numbers), three categories (consumer goods distributor, electrical and hardware wholesaler, brand super stockist), scoring model, outreach policy and solution mappings to the real offerings. |
| `public_venues` | Temples and religious trusts, tourist sites and museums, event and exhibition organisers, and craft villages: industry, eight pain points (counter queues, shift cash, paper tickets, daily footfall and collections, stall settlements, seva bookings, parking, visitor WhatsApp), four categories, scoring model, an outreach policy that writes only to the venue's office and stays away from festival seasons, and solution mappings to the real offerings. |
| `parking_mobility` | Parking contractors and paid parking at malls, hospitals and residential communities: industry, eight pain points (gate leakage, queues, passes, shift collections, multi-site view, time disputes, revenue-share reports, cash-only gates), four categories, scoring model, outreach policy and solution mappings led by ParkNXT. |
| `education_campuses` | Private school groups, colleges and campuses, and coaching institutes: industry, eight pain points (fees, parent messages, admission enquiries, separate tools, canteen and store cash, bookstore stock, transport, management view), three categories, scoring model, an outreach policy that writes only to the institution's office, and solution mappings to the real offerings. Holds no student or parent personal data. |
| `hospitality_cafeteria` | Corporate cafeteria operators, food courts, and bakery and QSR chains: industry, eight pain points (meal-time queues, kitchen orders, employee meals, coupons and cash, consumption, outlet settlements, raw material, regulars), three categories, scoring model, an outreach policy that keeps away from meal service, and solution mappings to the real offerings. |
| `construction_projects` | Building contractors, infrastructure subcontractors and real estate developers: industry, eight pain points (site bills, overruns, material issue, purchase approvals, petty cash, equipment, project view, subcontractor bills), three categories, scoring model, outreach policy and solution mappings led by BuildLedger. |

How packs behave:

- Records are created as **Draft** and nothing is published.
- Every seeded product claim is **unapproved**. The `baseline` and
  `healthcare_b2b` packs still use "Sample:" products; `micronxt_offerings` and every
  other industry pack use the real offerings.
- Loading is idempotent. Running a pack again updates matching Drafts and
  leaves Published or Retired records alone. To take an update for a published
  record, **Revise** it first (which turns it back into a Draft), load the pack,
  then review and publish it again.

## Using it in Desk

New to the app? Open **AI Sales Guide** (first shortcut in the AI Sales
workspace). It explains every part in plain language, who does what, and how to
start, and shows which setup steps this site has done. Every AI Sales role can
open it.

Administrators, Campaign Managers, Reviewers and Auditors also see a
**Configuration health** card on the Guide. It checks the live configuration
and lists findings, each linked to its record:

- **Error**: something a pilot would trip over. Examples: a mapping that
  points to a retired or unpublished product, a category or scoring model that
  uses an attribute its industry no longer has, or AI enabled with no keys.
- **Warning**: worth fixing before a pilot. Examples: placeholder `Sample:`
  products in mappings, an industry with no policy, no scoring model or no
  mappings, a product with no approved claims, or no follow-up owner.
- **Note**: unused or unmapped records.

The check only reads. Run it again after publishing or retiring anything.

Open **AI Sales** in Desk. The workflow for each record is:

1. **Draft.** An AIS Campaign Manager or Administrator edits the record, then
   chooses **Submit for Review**.
   Submit for Review, and later Approve, refuse an incomplete record and say
   what is missing:
   - a pain point needs a detection signal;
   - a product needs a description and a capability;
   - a top-level industry needs an attribute and a pain point (a
     sub-industry inherits them);
   - a scoring model needs a rule.
2. **In Review.** The content is locked. An AIS Reviewer can approve product
   claims, then chooses **Approve**, or **Reject** to send it back to Draft.
   The person who created the record cannot approve it.
3. **Published.** An immutable **AIS Config Version** is created. Everything
   the record links to must already be published.
4. **Revise** returns the record to Draft. The live version stays in use until
   the next publish, which supersedes it.
5. **Retire** is for Administrators only. It marks the live version Retired.

Publish in dependency order:

1. Global policy
2. Pain points and products
3. Industry. Its industry policy can be published before or after it.
4. Categories and scoring models
5. Solution mappings

## Daily sales work (Phase 2)

Before any of this runs, publish a default **AIS Follow-up Policy**. The
baseline seed pack has one in Draft. Set its **Default Owner** to the person who
should pick up unowned work, then submit and approve it. Until a default policy
is published, the daily jobs skip quietly and the buttons explain what's missing.

The policy holds every threshold: days before a new Lead counts as uncontacted,
days before a Lead is stale, quotation follow-up days, the item cap per person,
how long a dismissal lasts, name similarity for duplicates, accounts that are
not people (for example `Administrator`), internal email domains, and the
priority of each follow-up reason.

### Sales Dashboard

**AI Sales → Sales Dashboard** is the place to start each day. Every number
opens the list behind it.

- **Your actions today:** follow-ups on today's list, overdue ToDos, prospect
  actions due, and qualified prospects with no Opportunity. Below them is the
  top of today's follow-up list, with **Done** and **Tomorrow** on each row.
- **Team and data** (Campaign Managers, Administrators and Auditors): Leads with
  no owner, Leads to clean up, possible duplicates, campaigns not started, and
  each salesperson's follow-ups for today.
- **Campaigns:** prospects in each stage, for the campaigns you can see.
- **Finish setting up** (Campaign Managers and Administrators): a checklist that
  shows until the follow-up policy, an industry and scoring model, salespeople
  and an active campaign are in place.

### Lead Review

**AI Sales → Lead Review** shows the audit's findings as **one row per Lead**,
with all its problems on that row and the Lead with the most problems first.
Click a problem total to filter by it, or filter by owner or search.

- **Apply suggestion** writes the suggested owner and company. It never
  disables a Lead.
- **Assign** sets an owner you choose. Several Leads can be assigned at once from
  **Actions**.
- **Disable Lead** appears only on Leads that look like test or spam, and asks
  first.
- **×** on a problem ignores that one; **Ignore** ignores all problems on the Lead.
  Later audits leave ignored problems alone.

The AIS Lead Finding list still holds the same findings, one row per problem.

### Lead data quality

The audit runs daily, or on demand with **Run Audit** in the AIS Lead Finding
list (Campaign Managers and Administrators). It never changes a Lead on its own.

- **Findings:** unassigned owner, missing contact, missing company, missing
  source, possible test or spam, internal contact, and stale.
- **Owner suggestion:** the Lead's creator if a real person, else its last
  editor if a real person, else the policy's default owner.
- **Apply** writes the suggestion to the Lead with your own Lead permissions and
  leaves a comment on it. Only `lead_owner`, `company_name` and `disabled` can
  be changed this way. **Dismiss** and **Acknowledge** stay put on later runs.
  Findings whose problem is fixed resolve themselves.
- **Duplicate groups** match on email, phone or similar company and person
  names. Internal email addresses are ignored. Review a group, pick the Lead to
  keep, then choose **Merge into Lead to Keep**. This uses ERPNext's standard
  merge: the other Leads are deleted and their links, ToDos, comments and
  emails move to the kept one. **It can't be undone.** You need write and delete
  permission on every Lead in the group. **Not Duplicates** keeps the group from
  coming back.

### Campaigns and prospects

- A campaign names an industry, an optional business category, a communication
  policy and a scoring model, plus its team.
- The policy must be the industry's default policy or one that tightens it.
- **Activate** pins the published version of each of these, including the
  industry's ancestors and the policy chain. It refuses if any is unpublished.
  After activation those four fields are locked. To change them, start a new
  campaign. Status changes only through **Activate**, **Pause** and **Close**.
  A closed campaign is read-only.
- Prospects belong to one campaign. Sales Users see only the campaigns they are
  on and those campaigns' prospects. Managers, Administrators and Auditors see
  all of them.
- A prospect is scored with the campaign's pinned scoring model. Republishing
  the model later does not change existing campaigns. Attributes must be
  defined on the campaign's pinned industry.
- The **next action** and its date live on the prospect and in one ERPNext
  ToDo for the assignee. No field is added to Lead.
- **Create Lead** makes the ERPNext Lead. **Create Opportunity** works only
  after a person sets the stage to Qualified. It needs a default Company and
  marks the prospect Converted.

### Daily follow-ups

Once a day a list is built for every salesperson, at most the policy's cap,
most urgent first. A record appears once per person, under its most urgent
reason. Each item says why it is there:

| Reason | When |
| --- | --- |
| Next action due | A prospect's next-action date is today or past |
| Overdue task | An open ERPNext ToDo on a Lead, Opportunity or Quotation is past its date |
| Opportunity past close date | An open Opportunity's expected closing date has passed |
| Quotation awaiting follow-up | A submitted, open Quotation has had no email for the set days |
| Qualified, create Opportunity | A qualified prospect has no Opportunity yet |
| New lead not contacted | A new Lead has no logged activity after the set days |
| Lead has no owner | Owner is empty or not a person; goes to the default owner |
| Stale lead | No activity (emails, comments, notes, ToDos, Opportunities) for the set days |

Open **My Follow-ups** in the AI Sales workspace, or the AIS Follow-up Item
list. Mark items **Done**, **Dismiss** them (they stay away for the policy's
dismissal days) or **Snooze** them to a date. **Refresh My List** rebuilds today's
list. Rebuilding the same day doesn't duplicate items or undo what you marked.
Each person sees only their own items.

### Scheduler

Two daily jobs: `mxt_ai_sales.hygiene.scheduled_audit` and
`mxt_ai_sales.followups.scheduled_generate`, and two hourly
jobs, `mxt_ai_sales.research.scheduled_resume` and
`mxt_ai_sales.discovery.scheduled_resume`, that restart the AI research and
Lead Discovery queues after a restart. Both run on the `long` queue, so a worker for it must
be running. They need the bench scheduler
enabled on the site (`bench --site <site> enable-scheduler`).

ERPNext roles still apply to Leads, Opportunities and Quotations. Salespeople
need **Sales User** and managers who merge Leads need **Sales Manager**, as
usual.

## AI Lead Research (Phase 3)

Claude looks up a Lead's company on the web and proposes changes to the Lead.
Nothing is written until a manager accepts it.

1. A manager selects Leads in **Lead Review** (Actions, *Research selected
   with AI*) or the Lead list (Actions, *Research with AI*). A dialog shows the
   estimated cost and the budget left, then queues them.
2. A background job researches them one at a time, with a short pause
   between Leads. Each Lead goes through these steps:
   - **Research** (Haiku by default): searches the web and collects facts,
     each with its page and a quote. This is where most tokens go, so it
     uses the low-cost model.
   - **Retry, at most once** (Sonnet by default): only when the research
     found no company or several possible ones. By default a manager
     decides: the Lead shows a *Try again with Sonnet* button with its cost,
     and nothing runs until it is clicked (*When to retry: Ask me first*).
     It can also be set to retry automatically. A retry is never retried,
     and a Lead researched in the last 90 days is not researched again.
   - **Checks in code** (free): facts whose page was not in the search
     results, personal emails, bad phone numbers and invalid values are
     dropped.
   - **Judge** (Opus by default): reads only the Lead, the facts and their
     quotes, a few thousand tokens, and decides whether it is the right
     company, rejects facts the quotes do not support, and judges the fit.
     It never searches. If it says "not the same company", nothing is
     proposed; if it is unsure, every fact is marked low confidence. Each result is an **AIS Lead Research** record: what the
   company does, a fit verdict against the published industries, and the
   proposed changes, each with its source page and a quote.
3. The results appear on the Lead itself, in an **AI Sales** panel at the
   top of the Lead form, next to the audit's data checks; Lead Review shows
   each Lead's AI status in its own column. The manager checks the sources,
   clicks *Review and apply*, ticks the changes to keep and clicks *Apply
   ticked*. The same is available on the AIS Lead Research record. The Lead is saved with the manager's own
   permissions and gets a comment listing the changes and sources.

What the AI may propose: organization name (only when empty), website,
general company phone, general company email (info@, sales@ and the like,
never a person's address), city, state, country, industry and number of
employees. Every value must come from a page in the search results; values
the AI could not have seen are dropped and listed under *Not proposed*. When
several companies could match, nothing is proposed and the candidates are
listed instead.

What is sent to Anthropic: the Lead's name, organization name, city, state,
country and website, and the names of the published industries and
categories. Never the Lead's phone, email, notes or owner. The Lead name may
be a person's name.

### Setup

| Setting | Where | Default |
| --- | --- | --- |
| API keys | site config `claude_api_keys_ai_sales`, else `claude_api_keys` (a list), else `enable_ai_assistant.claude_api_keys`, else the Password field in AIS AI Settings | none |
| Monthly cap in US$ | site config `ai_sales_monthly_cap_usd` | 10 |
| Price overrides | site config `ai_sales_prices`, e.g. `{"claude-opus-5-5": {"input": 4, "output": 20}}` | list prices |
| On or off, research, judge and retry models, searches per Lead, Leads per day | AIS AI Settings | off, Haiku 5.5, Opus 5.5, Sonnet 5.5, 3, 50 |

The settings page shows only whether Claude is connected (and whether the key is
shared with the AI Assistant), the budget and today's usage. It never shows the
config key names or the keys.

When several keys are listed, the next one is tried if a key is refused or
rate limited. Keys are never stored on records, logged, shown in the browser
or sent in a prompt; error text is scrubbed of them.

Models: Claude Haiku 5.5 (lowest cost, the default), Claude Sonnet 5.5
(balanced) or Claude Opus 5.5 (most accurate). Other providers' keys in site
config are not used: research needs web search with sources.

Keeping it cheap:

- With the default split a Lead usually costs about US$0.12: about US$0.06
  for the research (mostly web searches at about US$0.01 each) and US$0.06
  for the Opus judge. A retry a manager asks for adds about US$0.21 for that
  Lead. US$10 covers roughly 80 Leads a month, against about 33 with Opus
  doing everything. Each record shows the research and judge cost separately, so
  the pilot gives the real figures.
- Searches per Lead default to 3.
- Nothing is spent on a Lead that has neither an organization name nor a
  website, already has research open, was researched in the last 90 days, or
  is flagged by the audit as a possible test or spam record.
- If the judge often rejects the research, set the research model to Sonnet.

### How the cap is tracked

Every Claude response reports the tokens and web searches it used. Each run's
cost is worked out from those and the price table and stored on its research
record, including failed runs. Spend this month is the sum of those records.
Before each Lead the job checks that spend plus a held-back amount per Lead
(the most one Lead can cost: research and judge, plus the retry when it is automatic; US$0.12 with the defaults) stays under the cap; if not, the rest
of the queue goes **On Hold** until next month or a higher cap. Queuing them
again resumes them. The figure is the app's own estimate from list prices;
Anthropic's invoice is the final word.

Only AIS Administrators and Campaign Managers can run, apply or reject
research. Auditors can read the records.


| Role | Configuration records | Config Version | Lead Source credential |
| --- | --- | --- | --- |
| AIS Administrator | Create, edit, delete Drafts; every transition | Read, export | Read and write |
| AIS Campaign Manager | Create, edit Drafts; submit, revise | Read | Hidden |
| AIS Reviewer | Approve or reject; approve claims; no content edits | Read | Hidden |
| AIS Auditor | Read every state, export | Read, export | Hidden |
| AIS Sales User | Read **Published** records only; no Lead Source access | Read | No access |

Phase 2 records:

| Role | Campaigns | Prospects | Findings and duplicates | Follow-up items |
| --- | --- | --- | --- | --- |
| AIS Administrator | All; create, activate, pause, close | All | Run audit, apply, merge, dismiss | All |
| AIS Campaign Manager | All; create, activate, pause, close | All | Run audit, apply, merge, dismiss | All |
| AIS Sales User | Read the ones they are on | Their campaigns' only | No access | Their own |
| AIS Auditor | Read all | Read all | Read | Read all |

## Lead Discovery (Phase 4)

AI research improves Leads you already have. Lead Discovery finds businesses
you don't have yet: Claude searches the web for businesses that match a
published industry, and a manager decides which ones become Leads. Nothing is
created automatically. The plan and build order are in
[docs/lead-discovery-plan.md](docs/lead-discovery-plan.md).

1. A manager opens **Lead Discovery** (AI Sales workspace, or the dashboard
   card *New businesses to review*) and chooses **New search**:
   - an industry, and optionally one of its categories (published ones only);
   - a country, a state and/or cities, and optional keywords;
   - how many businesses to look for.

   The form shows the estimated cost, the budget left and the searches left today.
2. A background job runs the search:
   - **Search** (the research model, Haiku by default) uses web search and
     lists businesses through a strict tool: name, place, website, general
     phone and email, what they do, source page and evidence. The tool has no
     field for people's names.
   - **Checks in code:** a business is kept only if its source page was really
     returned by a search. Personal email addresses, directory or social pages
     given as a website, and invalid phone numbers are left out with a note.
     Repeats within the search are dropped.
   - **Already known:** each business is matched on the site against Leads,
     Customers and earlier finds, by the same website, the same phone number,
     or the same or a similar name in the same city. Matches are saved as
     *Duplicate*, with the record they match and why.
   - **Judge** (the judge model, Opus by default), once for all new businesses:
     is it an operating business, and how well does it fit? If nothing is
     new, there is no judge call.
3. The manager reviews the results on the page. Recommended businesses (real,
   Strong or Possible fit) are ticked. **Create Leads from ticked** makes one
   Lead each, with:
   - the business name as the organization, plus city, state, country,
     website, phone and email;
   - Lead Source **AI Discovery**, and the approving manager as owner;
   - a comment with the search, the source page, the evidence and the
     judge's reason.

   Each business is checked once more against Leads and Customers first.
   **Reject ticked** keeps the business on record, so later searches don't
   offer it again.

Each search also tells the AI which names earlier searches for the same
industry already found, so repeated searches look further.

### What is sent to Anthropic

Only the published industry's description, its categories and pain points,
the places and the keywords. Leads and Customers never leave the site:
matching happens after the answer comes back.

### Settings and cost

In **AIS AI Settings**, under *Finding new businesses*:

| Setting | Default | Meaning |
| --- | --- | --- |
| Businesses per search (max) | 20 | 5 to 50 |
| Web searches per discovery search (max) | 5 | US$0.01 each |
| Discovery searches per day (max) | 5 | |

The research and judge models are the same ones AI research uses.
A search for 20 businesses costs about US$0.10 to 0.20 with the default
models. It spends from the same monthly cap as AI research. A search
starts only if the budget left covers 1.5 times its estimate; queued searches
go **On Hold** when the cap is reached. Hourly, queued searches are picked up
again after a restart.

Only AIS Administrators and Campaign Managers can start searches, create Leads
or reject businesses; creating Leads also needs ERPNext permission to create
Leads. Auditors can read everything. Salespeople don't see discovery.

### Before the first search

1. Load the `apparel_retail` starter pack (or your own), check it against what
   you sell, and publish the industry and its categories. Only published
   industries can be searched.
2. Turn on AI in AIS AI Settings (the same switch as AI research).

## Rules and policies

- **Scoring rule operators:** `eq ne gt gte lt lte in not_in contains
  not_contains exists not_exists between`.
  - Lists and ranges are comma-separated, for example `Tier 1, Tier 2` or
    `10, 50`.
  - A missing attribute never matches, except with `not_exists`. It is
    reported as missing rather than raising an error.
- **Policy merge** (`mxt_ai_sales.engine.policy_merge.merge`): a child policy
  may lower caps, lengthen cooldowns, narrow the window or days, drop
  channels, require stricter approval or consent, and add disclosures or
  banned claims. Anything else is rejected, and every violation is listed.
- **Inheritance in a child policy:** empty settings are inherited from the
  parent. That covers no channel rows, an empty window, a cooldown of 0, and
  no days.

Both engines are plain Python in `mxt_ai_sales/engine/` and don't import
`frappe`.

## Tests

The pure engine tests and the code scan need no site:

```bash
python3 -m unittest mxt_ai_sales.tests.test_rules mxt_ai_sales.tests.test_policy_merge mxt_ai_sales.tests.test_snapshot mxt_ai_sales.tests.test_no_industry_literals mxt_ai_sales.tests.test_engine_phase2 mxt_ai_sales.tests.test_research_engine mxt_ai_sales.tests.test_discovery_engine
```

The full suite needs a test site with `allow_tests`. Never point it at
production.

```bash
bench --site <test-site> set-config allow_tests true
```

```bash
bench --site <test-site> run-tests --app mxt_ai_sales
```

| Acceptance check | Test |
| --- | --- |
| New industry from Desk, no code | `test_industry_no_code` |
| Editing a published record keeps the earlier snapshot | `test_versioning` |
| Policy merge rejects a raised cap or an added channel | `test_policy_merge`, `test_policy_records` |
| Unknown operators rejected, missing attributes handled | `test_rules` |
| Sales User cannot edit or publish | `test_permissions` |
| No industry names in app code | `test_no_industry_literals` |
| Seeds are idempotent and never publish or approve | `test_seed_packs` |
| Duplicate, phone and name matching; owner suggestion; follow-up ranking | `test_engine_phase2` |
| Audit findings, apply and dismiss permissions, duplicate merge | `test_lead_hygiene` |
| Campaign pins, locked fields, policy check, prospect isolation and scoring | `test_campaigns` |
| Follow-up reasons, cap, idempotency, snooze, dismiss, own items only | `test_followups` |
| AI proposals need a seen source; personal emails refused; cost | `test_research_engine` |
| Discovered businesses need a seen source; no people; dedupe against Leads and Customers; judge decisions | `test_discovery_engine` |
| Lead Discovery with Claude faked: only published industries, places required, daily limit and budget hold-back; sources checked, duplicates of Leads, Customers and earlier finds marked, one judge call for new businesses only, no Lead data or keys sent, key failover, refusal, cap hold; Leads created only by a manager, owned by them, with Lead Source AI Discovery and a sources comment; taken emails and unknown countries left out; rechecked for duplicates; reject | `test_discovery` |
| Incomplete records cannot go to review or publish | `test_publish_checks` |
| Pilot, Claude faked: all industry packs publish together with no health errors; per pack, a discovery search sees its categories, a find becomes a Lead, research fits it to the pack's industry, and a campaign on the pack's scoring model and policy scores it Qualified | `test_pilot` |
| Configuration health: who can run it, a fresh pack is clean, retired products, placeholders, removed attributes, missing scoring models | `test_health` |
| AI research with Claude faked: judge decisions, one retry only, apply, key failover, no keys in errors or prompts, cap, limits, roles | `test_research` |

The site tests create a Company, Lead Source, Sales Stage and Warehouse Type
if a bare test site lacks them. All of it is rolled back.

## Uninstall

```bash
bench --site <site> uninstall-app mxt_ai_sales
```

Uninstalling removes:

- the app's DocTypes and their data, including all versions
- the workflows
- the five AIS roles and their assignments
- ToDos, comments, versions and files attached to the app's records
- the daily report and scheduled jobs
- the workspace
- any workflow states and actions the app created, if nothing else uses them
- the **AI Discovery** Lead Source, if the app created it and no Lead uses it

## Layout

```
mxt_ai_sales/
  hooks.py, install.py, permissions.py, constants.py, versioning.py
  hygiene.py         Lead audit, apply, merge
  campaigns.py       membership and pinned configuration
  followups.py       daily follow-up lists
  research.py        AI Lead Research (Claude calls, budget, apply)
  discovery.py       Lead Discovery (searches, matching, create Leads, page data)
  guide.py           data for the AI Sales Guide page
  health.py          configuration health check (read only)
  engine/            rules, policy_merge, snapshot, duplicates, lead_checks, followup, research, discovery (pure Python)
  ai_sales/          config_document.py (shared controller), doctype/, report/, workspace/
  seed/              loader and packs/*.json
  tests/
```

## Decisions

- **Publish order for industries and their policies.** An industry policy may
  be published before its industry. An industry can't be published until its
  default policy is.
- **Tightening a parent policy.** Saving a stricter parent policy is allowed and
  shows a warning that names the child policies that now loosen it. Those child
  policies can't be used until they are revised, because the merge refuses them.
- **Sample products.** The "Sample:" products and claims in the seed packs are
  placeholders. The team replaces them with real offerings, and a Reviewer
  approves the claims before any use.

- **Duplicate Leads are merged, not linked.** Confirmed duplicates use ERPNext's
  standard merge.
- **Next action lives on the prospect and in a ToDo.** No custom field on Lead.
- **Discovered Leads belong to the approving manager.** They reassign them as usual.
- **AI records keep their Lead.** A Lead linked from AI research or a
  discovered business can't be deleted until those records are deleted first.
- **Owner suggestion order:** creator, then last editor, then the policy's
  default owner. Administrator and other accounts listed as not people never
  count as owners.

## Open items

- **Shared Administrator login.** On MXT backoffice, the Leads owned by
  Administrator were also created and last edited by Administrator. Every one
  of them gets the default owner as its suggestion. Individual logins for each
  salesperson would let ownership and the audit trail work as intended.

- **WhatsApp script on Lead.** MXT backoffice has an enabled server script,
  "Lead - Created/Updated WhatsApp Notification" (After Save). Today it messages
  the internal team only, which is fine. It is planned to message leads too.
  That extension must not be built into this script. In Phase 5, messages to
  leads go through the consent gate and the communication policy, like every
  other outbound message, and the script keeps its internal alerts only.
