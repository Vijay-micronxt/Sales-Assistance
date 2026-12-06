# MXT AI Sales (`mxt_ai_sales`)

A Frappe app that holds the configuration for MicroNXT's AI-assisted sales
acquisition. It's built for ERPNext v15 and works for any industry.

Phase 1 is configuration only: industries, pain points, products, scoring,
communication policy and lead sources. Every piece is versioned and goes
through review before anything can use it. Later phases will add the agents
and outreach that read this configuration. Phase 1 has no agents, model calls,
campaigns or outreach.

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
- No extra Python packages.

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

```bash
bench --site <site> execute mxt_ai_sales.seed.load_pack --kwargs '{"name": "tiles_sanitaryware"}'
```

```bash
bench --site <site> execute mxt_ai_sales.seed.load_pack --kwargs '{"name": "healthcare_b2b"}'
```

| Pack | What it contains |
| --- | --- |
| `baseline` | Global outreach policy, two lead sources and three **sample** products. Loaded automatically by the two packs below. |
| `tiles_sanitaryware` | First target segment: dealers, distributors and project suppliers. |
| `healthcare_b2b` | Selling operations software to clinics, labs, pharmacies and distributors as businesses. No patient-data attributes; the agent guidance and policy disclosures forbid patient data. |

How packs behave:

- Records are created as **Draft** and nothing is published.
- Every seeded product claim is **unapproved**. Product names start with
  "Sample:" until you replace them with real offerings.
- Loading is idempotent. Running a pack again updates matching Drafts and
  leaves Published or Retired records alone.

## Using it in Desk

Open **AI Sales** in Desk. The workflow for each record is:

1. **Draft.** An AIS Campaign Manager or Administrator edits the record, then
   chooses **Submit for Review**.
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

## Roles

| Role | Configuration records | Config Version | Lead Source credential |
| --- | --- | --- | --- |
| AIS Administrator | Create, edit, delete Drafts; every transition | Read, export | Read and write |
| AIS Campaign Manager | Create, edit Drafts; submit, revise | Read | Hidden |
| AIS Reviewer | Approve or reject; approve claims; no content edits | Read | Hidden |
| AIS Auditor | Read every state, export | Read, export | Hidden |
| AIS Sales User | Read **Published** records only; no Lead Source access | Read | No access |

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
python3 -m unittest mxt_ai_sales.tests.test_rules mxt_ai_sales.tests.test_policy_merge mxt_ai_sales.tests.test_snapshot mxt_ai_sales.tests.test_no_industry_literals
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

## Uninstall

```bash
bench --site <site> uninstall-app mxt_ai_sales
```

Uninstalling removes:

- the app's DocTypes and their data, including all versions
- the workflows
- the five AIS roles and their assignments
- the workspace
- any workflow states and actions the app created, if nothing else uses them

## Layout

```
mxt_ai_sales/
  hooks.py, install.py, permissions.py, constants.py, versioning.py
  engine/            rules.py, policy_merge.py, snapshot.py (pure Python)
  ai_sales/          config_document.py (shared controller), doctype/, workspace/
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

## Open items

- **WhatsApp script on Lead.** MXT backoffice has an enabled server script,
  "Lead - Created/Updated WhatsApp Notification" (After Save). Today it messages
  the internal team only, which is fine. It is planned to message leads too.
  That extension must not be built into this script. In Phase 5, messages to
  leads go through the consent gate and the communication policy, like every
  other outbound message, and the script keeps its internal alerts only.
