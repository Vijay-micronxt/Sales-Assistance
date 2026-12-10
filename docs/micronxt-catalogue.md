# MicroNXT products and target segments (draft)

Drafted from micronxt.com, read on 10 December 2026: the Solutions page, the
Industries page, every solution and industry page they link to, and the Case
Studies page. Where the site and our delivered projects differ, the delivered
projects win; the site is marketing copy and its case-study metrics are
"directional" by its own note.

This is a draft for review. Products are in the `micronxt_offerings` starter
pack. The segments below become starter packs one at a time, as Tiles and
Apparel did.

## Products

The pack keeps the existing seven product names, because published solution
mappings point to them, and adds six from the site.

| Product (record name) | Site solution | Type | What it is |
| --- | --- | --- | --- |
| MicroNXT ERPNext Implementation | ERP & Business Automation | Service | ERP set up around the business's own sales, purchase, inventory, accounts, approvals and dispatch, moved over from Tally or Excel. |
| StoreNXT POS | StoreNXT POS & Retail Operations | Software | Offline-first counter billing with GST, UPI, card and cash, loyalty, WhatsApp receipts and Shopify, Amazon and Flipkart sync. |
| StoreNXT RFID Store Suite | RFID & Hardware Automation | Bundle | RFID tagging, handheld audits and RFID billing, plus barcode, WeP printers and POS hardware. |
| MicroNXT Owner Dashboards and Reports | (part of ERP on the site) | Software | Owner, purchase and accounts dashboards across branches, with collections and ageing. |
| MicroNXT Customer Loyalty and WhatsApp | (part of StoreNXT on the site) | Software | Customer capture at billing, points and WhatsApp offers to opted-in customers. |
| StoreNXT Mobile Sales and Partner App | Custom Apps & Portals | Software | Salesman app and dealer portal: orders, stock lookup, payments and credit limits. |
| MicroNXT AI Assistant for ERPNext | AI-Assisted Business Solutions | Software | Questions answered from ERP data, daily summaries and exception alerts; people keep approvals. |
| **MicroNXT Payments and Pay-by-Link** (new) | Payments, Pay-by-Link & Reconciliation | Software | Payment links, UPI and QR tied to invoices, orders and fees, with reminders and reconciliation. Paytm, Mswipe, Razorpay. |
| **MicroNXT WhatsApp Automation and Flows** (new) | WhatsApp Automation & Flows | Software | WhatsApp Business API flows for reminders, orders, dealer sales, admissions, tickets and support, saved to ERP. |
| **ParkNXT Parking Management** (new) | ParkNXT Parking Management | Software | POS ticketing, passes, boom barriers, LPR/ANPR-ready, shift-wise collections across sites. |
| **MicroNXT Kiosk and Self-Service** (new) | Kiosk & Self-Service | Bundle | Self-order, ticketing and cashless kiosks for cafeterias, campuses and venues. |
| **BuildLedger Project Control** (new) | Project Control / BuildLedger | Software | Site bills, budgets, stores, material issue, assets and approvals for construction projects. |
| **MicroNXT Education and Campus Management** (new) | Education & Campus Management | Software | Admissions, fee links, parent WhatsApp, cafeteria wallet, bookstore POS and campus dashboards. |

Claims load **unapproved**. Two ParkNXT claims cite the case studies page; the
"more than 60% faster" claim is labelled directional and needs a reviewer's
decision before the AI may quote it.

## Target segments

One row per industry on the site, with what we already have in AI Sales.

| Segment | Who to look for | AI Sales today |
| --- | --- | --- |
| Building Materials & Showrooms | Tile, sanitaryware, bath-fitting showrooms, distributors and builder suppliers | **Pack published** (Tiles and Sanitaryware) |
| Retail & Omnichannel | Fashion stores, supermarkets, lifestyle brands, chain stores, omnichannel retailers | **Apparel pack published**; supermarkets and lifestyle chains not yet covered |
| Distribution & Wholesale | Distributors and wholesalers with dealer networks and field sales | **Pack written** (`distribution_wholesale`), not yet loaded |
| Hospitality, Cafeteria & Campus Commerce | Food courts, corporate and campus cafeterias | **Pack written** (`hospitality_cafeteria`), not yet loaded |
| Institutions, Tourism & Public Venues | Temples, tourism destinations, events, craft villages, public venues | **Pack written** (`public_venues`), not yet loaded |
| Construction & Project Operations | Construction and project companies | **Pack written** (`construction_projects`), not yet loaded |
| Parking & Mobility | Parking operators at malls, hospitals, apartments, campuses, tourism spots, event venues | **Pack written** (`parking_mobility`), not yet loaded |
| Education, Schools & Campuses | Schools, colleges and campuses | **Pack written** (`education_campuses`), not yet loaded |

### Building Materials & Showrooms
- **Problem the site names:** quotes, stock, dispatch, credit and finance spread across disconnected tools.
- **What they need:** quotation and orders, stock reservation, purchase planning, dispatch and delivery confirmation, builder and dealer pricing, advance and credit approvals, bank reconciliation.
- **Lead with:** ERPNext Implementation, Payments and Pay-by-Link, Owner Dashboards, Mobile Sales and Partner App.
- **Proof:** case study "Tiles & Sanitary ERP": cleaner dispatch cycle, live outstanding tracking, owner dashboards.
- **Pack gaps:** the published pack has no pains for stock reservation, partial dispatch or advance payments, and no builder-pricing mapping. Worth adding in a revision.

### Retail & Omnichannel
- **Problem:** retailers need live stock, faster checkout, accurate inventory, customer history, payment tracking and owner control, not just billing.
- **What they need:** multi-store POS, inventory sync across outlets, Shopify, Amazon and marketplace sync, RFID retail, loyalty and WhatsApp receipts, returns and exchanges.
- **Lead with:** StoreNXT POS, RFID Store Suite, Customer Loyalty and WhatsApp, Owner Dashboards, AI Assistant.
- **Proof:** "Retail RFID & ERP Automation": higher stock accuracy, faster checkout, reduced shrinkage.
- **Categories to add beyond apparel:** supermarket or grocery chain, lifestyle or footwear chain, omnichannel brand selling on marketplaces.

### Distribution & Wholesale
- **Problem:** manual dealer orders, credit exposure, outstanding collections and poor sales visibility.
- **What they need:** dealer portal, salesman app, credit limit control, serial number tracking, pay-by-link and WhatsApp reminders, outstanding dashboards.
- **Lead with:** Mobile Sales and Partner App, Payments and Pay-by-Link, WhatsApp Automation, ERPNext Implementation.
- **Proof:** "Dealer / SIS Sales Automation": faster order capture, better on-time collection, live sales dashboards.
- **Likely categories:** FMCG or consumer-durables distributor, electrical and hardware wholesaler, brand super-stockist.

### Hospitality, Cafeteria & Campus Commerce
- **Problem:** manual counters and disconnected billing slow the peak hour and make consumption reports unreliable.
- **What they need:** food-court POS, KOT and kitchen display, employee meal tracking, wallet or subscription billing, QR ordering and kiosks, consumption reports.
- **Lead with:** StoreNXT POS, Kiosk and Self-Service, Payments and Pay-by-Link.
- **Proof:** no case study on the site yet.
- **Likely categories:** corporate cafeteria operator, food court, campus canteen, bakery or QSR outlet with kiosk.

### Institutions, Tourism & Public Venues
- **Problem:** high footfall and manual counters mean queues, reconciliation pain and revenue leakage.
- **What they need:** entry ticketing, QR validation, counter POS, event ticketing, digital payments, stall or artisan settlement, visitor WhatsApp.
- **Lead with:** StoreNXT POS, Kiosk and Self-Service, Payments and Pay-by-Link, WhatsApp Automation, ParkNXT for venues with parking.
- **Proof:** "High-Footfall Institution POS & Ticketing": faster counters, centralised collection reports.
- **Likely categories:** temple or trust, tourism site or museum, event and exhibition organiser, craft village.
- **Care:** temples and trusts are often government-linked or committee-run, and decision-making is slow. The policy should allow long gaps and avoid festival periods.

### Construction & Project Operations
- **Problem:** scattered bills, stores and approvals lead to leakage and late decisions.
- **What they need:** project-wise expenses, bill verification, purchase and stores, material issue, budget against actual, asset register, site approvals.
- **Lead with:** BuildLedger Project Control, with ERPNext Implementation for finance, and the AI Assistant for variance summaries.
- **Proof:** "Construction Project Cost Control": budget-against-actual visibility, structured approvals, reduced leakage.
- **Likely categories:** building contractor, infrastructure subcontractor, real-estate developer.

### Parking & Mobility
- **Problem:** manual parking means revenue leakage, queues and poor visibility.
- **What they need:** POS ticketing, flat and time-based rates, monthly passes, boom barriers, LPR/ANPR, operator-wise collections, multi-site dashboards.
- **Lead with:** ParkNXT Parking Management, Payments and Pay-by-Link, WhatsApp pass delivery.
- **Proof:** "Smart Parking Operations": more than 60% faster entry and exit (directional), no manual step for pass holders, shift-wise reporting.
- **Likely categories:** parking contractor, mall or hospital facility team, apartment association, municipal or tourism parking.

### Education, Schools & Campuses
- **Problem:** separate tools for admissions, fees, parent communication and campus commerce.
- **What they need:** admissions and records, fee pay-by-link, WhatsApp to parents, cafeteria wallet, bookstore and uniform POS, transport and access, dashboards.
- **Lead with:** Education and Campus Management, Payments and Pay-by-Link, WhatsApp Automation, Kiosk and Self-Service.
- **Proof:** "Education / Campus Workflow Automation": faster fee collection, automated parent updates.
- **Likely categories:** private K-12 school group, college or university campus, coaching institute.
- **Care:** outreach goes to the institution's management. Never collect or store student or parent personal data in AI Sales.

## Suggested order for new packs

1. ~~**Distribution & Wholesale.**~~ Written as `distribution_wholesale`.
2. ~~**Institutions, Tourism & Public Venues.**~~ Written as `public_venues`.
3. ~~**Parking & Mobility.**~~ Written as `parking_mobility`.
4. ~~Then Education, Hospitality and Construction.~~ Written as `education_campuses`, `hospitality_cafeteria` and `construction_projects`.
