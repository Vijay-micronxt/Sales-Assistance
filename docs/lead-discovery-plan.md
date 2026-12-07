# Lead Discovery: technical plan

AI research (Phase 3) improves Leads you already have. **Lead Discovery** finds
businesses you do not have yet. A manager reviews each one; only approved
businesses become Leads. Nothing is created automatically.

Same rules as the rest of the app:

- Industries, categories and places are records (seed packs, published configuration), never code.
- AI proposes, a human approves, ERPNext creates the Lead.
- Core DocTypes are reused (Lead, Customer, Lead Source); none are modified.
- One monthly AI budget covers research and discovery together.
- Secrets stay in site config or Password fields, never in logs, commits or prompts.

## How a discovery run works

1. A manager opens **Lead Discovery**, picks a published industry (and optionally a
   category), a country, state and cities, optional keywords, and how many
   businesses to look for (10–50). The page shows the estimated cost and the
   budget left.
2. A background job asks the research model (Haiku 5.5 by default) with web search
   to list matching businesses. It returns structured rows through a strict tool:
   business name, city, state, country, website, general phone and email,
   what the business does, source page and evidence. **Never names of people.**
3. Code checks every row:
   - the source page was really returned by a search;
   - phone and email are business contacts (generic mailboxes only, valid digits);
   - duplicates are removed against existing Leads, Customers and earlier
     discovered businesses (normalized name + city, website host, last 10 phone digits).
4. One judge call (Opus 5.5 by default) reviews the whole batch: is each a real,
   operating business, and does it fit the target? Rejected rows stay visible with
   the reason, so the manager can see what was filtered.
5. The manager ticks the businesses to keep and clicks **Create Leads**. Each Lead
   gets company name, city, state, country, website, Lead Source "AI Discovery",
   the approving manager as owner, and a comment listing the sources.

Expected cost: about US$0.10–0.20 per run of 10–20 businesses.

## Build sequence

Each step is its own commit, with tests, on `claude/friendly-ride-ieo1ph`.

| # | Step | What it delivers | Status |
|---|------|------------------|--------|
| 1 | Retail starter pack | Seed pack for the businesses StoreNXT sells to: industry, categories, pain points, scoring model, policy. Data only, loaded as Drafts for you to review and publish. | Done |
| 2 | Shared AI budget | Monthly spend adds research and discovery. Settings: businesses per search (default 20, 5–50), web searches per search (default 5), discovery searches per day (default 5). | Done |
| 3 | Discovery engine (pure Python) | `record_businesses` tool schema, row validation, dedupe fingerprints (reusing `engine/duplicates.py`), judge tool and verdict merge, cost estimate. Unit tests without a site. | Done |
| 4 | DocTypes | **AIS Discovery Search** (AIS-DSC-#####: target, places, keywords, status, models, tokens, searches, costs, error, prompt version) and **AIS Discovered Business** (business fields, sources, judge verdict, duplicate of Lead/Customer, status New / Lead Created / Rejected / Duplicate, Lead link, fingerprint). Admin and Manager act; Auditor reads. Uninstall cleanup. | Done |
| 5 | Pipeline | Background job: discover, check, dedupe, judge; budget hold-back before calling; failure and refusal handling; key rotation. Tests with a mocked Claude. | Done |
| 6 | Approve and create Leads | Whitelisted approve, reject and create-leads calls. Lead Source "AI Discovery" created by the app and removed on uninstall if unused. Owner is the approving manager (decided). | Done |
| 7 | Screens | Lead Discovery page (new search with estimate, results with verdicts, bulk approve), workspace link, dashboard card. | Done |
| 8 | Finish | README section, full test run, install/uninstall check, push. Then a pilot: one search, e.g. retail stores in Bhubaneswar (about US$0.15–0.20). | Done (pilot is yours) |

## Safety and privacy

- Only target description and places are sent to Anthropic; no existing Lead or
  Customer data leaves the site (dedupe happens on the site after the answer).
- Personal names are not requested or stored; the tool schema has no field for them,
  and validation drops emails that look personal.
- The judge cannot add businesses, only keep or reject the ones found.
- Daily run limit and monthly cap are checked before each call; a run that would
  exceed the cap is refused with the amount left.

## Open decisions for you

- Review the retail starter pack: industry name, categories, pain points and weights
  describe what StoreNXT sells. Edit them in Desk before publishing.
- Decided: Leads created from discovery are owned by the manager who approves them.

## Result

All eight steps are built, tested and pushed. The pilot search is run on MXT backoffice by you.

| Check | Result |
| --- | --- |
| Pure tests (no site) | 72 passing, including 11 for the discovery engine |
| Site tests | 158 passing, including 12 for discovery, with Claude faked |
| Install, migrate twice, tests, uninstall, reinstall on a fresh site | Clean; nothing left after uninstall, including the AI Discovery Lead Source |
| Page in a browser | Not checked here: Desk assets can't be built in this container (a Frappe package download is blocked). Check it after merging. |

What was added:

- Seed packs `micronxt_offerings` and `apparel_retail` (Draft records only), written from MicroNXT's delivered retail projects. They replaced the first, generic `retail_stores` pack.
- Settings: businesses per search, web searches per search, searches per day; one monthly budget for research and discovery.
- `engine/discovery.py`: tools, checks, matching, judge decisions, cost estimate.
- DocTypes AIS Discovery Search and AIS Discovered Business.
- `discovery.py`: start, background job, hourly resume, create Leads, reject, page data.
- Lead Discovery page, workspace links and shortcut, dashboard card.

## Pilot

1. Merge the branch and run `bench --site <site> migrate`.
2. Load the **Apparel and Textile Retail (StoreNXT)** starter pack (it loads **MicroNXT Offerings** too),
   review it, then publish the pain points, the policy, the industry **Apparel and Textile Retail** and its categories.
3. Check that AI is on in AIS AI Settings.
4. Open **Lead Discovery**, choose **New search**: Apparel and Textile Retail,
   India, Odisha, city Bhubaneswar, 20 businesses. Expected cost about US$0.15–0.20.
5. When it is ready, check a few sources, create Leads from the ones you want,
   and reject the rest. Then tell me the search number (AIS-DSC-…) so I can review
   the results with you.
