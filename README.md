# OwnerDesk · v2.5 (formerly Business AI Action Hub)

> **v2.5** adds the people around the owner: **coaches** who look after their own clients, a **super admin** above the
> admins, **industry templates** (53 industries × 19 features) that a coach or the OwnerDesk team loads into a client's hub,
> the **15-question sign-up form** with its PDF for the coach, a **website layout per kind of business**, an **event link
> that makes the account first**, the coach's **X-Ray**, an AI brief for the call after the event, and the **Business
> Blueprint**, a 9-page plan Claude writes from the sign-up answers for the coach to send before it (`docs/V25_HANDOFF.md`, spec `docs/V25_SPEC.md`). It sits on **v2.4**, the growth features (`docs/V24_HANDOFF.md`), and
> **v2.3**, the 6-engine build and the OwnerDesk restyle (`docs/V23_ENGINES_HANDOFF.md`, `docs/OWNERDESK_RESTYLE.md`).
>
> Nothing in v2.4 or v2.5 has been tried with a real AI key, a real WhatsApp account or real customer data. Each handoff
> lists what still needs a person to check it.

OwnerDesk is the hub every owner leaves the Business AI event with. The menu is the **6 engines of a business** (Lead,
Sales, Conversion, Operations, Brand, Data), plus Start and Account. The engines open day by day during the 3-day event.
There is **one paid plan**: OwnerDesk Membership, ₹1,999 a month or ₹19,999 a year, paid on Razorpay and switched on in
Admin → Onboarding. The v2.3 setup (`backend/app/v23.py`) and the v2.4 setup (`backend/app/v24.py`) each apply themselves
once, on the first start.

## Who does what (v2.5)

| | Super admin | Admin | Coach | Owner | Manager | Staff |
|---|---|---|---|---|---|---|
| Prices, plans, payments, free access, commissions | Yes | No | No | No | No | No |
| Add and remove coaches, give them clients or a whole event batch | Yes | Yes | No | No | No | No |
| Edit template words, Make live, rename industries | Yes | No | No | No | No | No |
| Delete an owner's account for good | Yes | No | No | No | No | No |
| See a client's whole hub ("Open their hub") | Everyone | Everyone | Own clients | — | — | — |
| Change setup content in a client's hub (website text, Knowledge Hub, SOPs, brand kit…) | Yes | Yes | Own clients | — | — | — |
| Send messages, touch money, contacts or plans in a client's hub | No | No | No | — | — | — |
| Set the industry and load or undo industry templates | Yes | Yes | Own clients | No | No | No |
| Download the Business Blueprint or the sign-up answers, see activity, make the X-Ray | Everyone | Everyone | Own clients | No | No | No |
| Check, edit, approve and send the Business Blueprint | Everyone | Everyone | Own clients | No | No | No |
| Confirm an HSN/SAC code, mark a Company Brain draft checked | No | No | No | Yes | No | No |

- **Super admins** are the numbers in `SUPERADMIN_PHONES`; **admins** are `ADMIN_PHONES`. With `SUPERADMIN_PHONES` empty,
  every admin is a super admin. **Coaches** are added in Admin → Coaches, not in a setting.
- **Owners never see industry templates.** Their `/templates` page is "Your coach": the coach, the coach's notes and every
  change made in their hub, with one notice a day when something changed. Nobody can log in as the owner; every change a
  coach or admin makes is logged with their name.

## v2.5 in short

- **Coach (`/coach`).** The coach's clients, given one by one or as a whole event batch, and any owner they find and add.
  Each client shows **Paid / Didn't pay** and setup progress, with filters for paid status and event batch. Per client: the
  **Business Blueprint** and the **sign-up answers**, the **activity** (logins, leads, quotations, invoices, AI used, the event pack, templates), notes for
  the owner, the change log, "Load the ready templates for them", and "Open their hub".
- **X-Ray.** An AI brief for the coach's call after the event, as a PDF, one client at a time or a zip for the filtered list
  (at most 100). It says where they're stuck (from their sign-up answers), what they built and did, and what to say on the call.
  It works out what **this** owner loses if they don't pay: an owner whose signup access keeps the full hub is never told
  they'll lose anything. The AI cost is OwnerDesk's, never the owner's AI runs.
- **Business Blueprint.** A 9-page A4 plan for the owner, made from their sign-up answers and waiting on the coach's
  client page as soon as they send them. Code works out each engine's status (missing, partly there, working), the priority
  order (the two areas they say take most of their time first) and every Immediate and Next item, word for word from the content library
  (`app/blueprint_library.json`). One Claude call (`BLUEPRINT_MODEL`, default `claude-sonnet-5-5`) writes only the short
  personal parts: cover, summary, three findings, "What it means" for each engine, three slots and the growth lines. Every
  answer is checked (lengths, banned words such as the event's name, no numbers the owner didn't give); a failure gets one
  retry, then the standard text for that field only. Without Claude (`AI_PROVIDER=mock` or no `ANTHROPIC_API_KEY`) every
  field is the standard text and the blueprint is still complete. The coach edits the written parts, sets their name and
  phone, previews the PDF, approves it, downloads it, sends it on WhatsApp by hand and marks it sent; call notes beside the
  editor never go in the PDF. The owner doesn't see it in their hub. The main download on the client's page, and the link
  in Admin → Coaches, is the blueprint; the plain list of answers is a smaller "Just the answers" button beside it.
- **Activity report (Admin → Reports).** Pick the dates and an event batch: accounts opened, how many participants did each step
  ("Website created: 8 of 12"), who has and hasn't, and an Excel file with one row per participant and a dated activity log.
- **Industry templates.** 53 industries × 19 features (1,005 templates, all AI-drafted, each industry starting as Draft
  until a super admin reads it and presses Make live). Templates fill only what's empty, every use can be undone, blanks are
  filled from the Knowledge Hub or with a typical value marked "to check", and switching the industry replaces everything
  (anything edited by hand stays). HSN/SAC codes arrive "Suggested, please check" and only the owner can confirm them;
  Company Brain FAQs and policies arrive as drafts the AI staff don't read until the owner checks them. Five industries
  (Alcohol, Funeral, Immigration, Aerospace, Oil & Gas) need a named reviewer before they go live. A feature the client's
  plan doesn't include still gets its template (marked "Needs <plan>"): "Load for them" fills it, or "Put it in" on the
  Industry templates page, so it's ready the day they upgrade. Only features switched off for everyone get none.
- **Sign-up needs a name.** A new number gets "Welcome. What's your name?" after the code, and the account is made only
  with a name; the same code still works. Existing accounts log straight in, email sign-up asks for the name, and a team
  invite brings the name the owner typed. A name needs a letter in it (Hindi and Marathi names included); the server checks it.
- **Delete an account (super admins).** On Admin → the owner's page, "See what would be deleted" lists the records by kind;
  typing the owner's phone number turns on "Delete this account for good". It removes the owner, their team's logins and
  everything of theirs from every collection (`app/account_delete.py`), logs them out, and lets the number sign up again
  fresh. OwnerDesk's payments, refunds and commissions are kept for GST and Razorpay, and the deletion goes in the audit
  log. Refused for yourself, admins, active coaches, team-member logins, and owners whose Membership subscription is still
  running in Razorpay (cancel it there first). A live custom domain stays on the released-domains list to remove in
  Railway. Only a database backup brings a deleted account back.
- **Sign-up form.** 15 questions after sign-up and the business info (about 3 minutes), including the business's yearly
  revenue (in bands, or "Prefer not to say") and how long it has been running. Forms sent before those two were added show
  them as "Not answered"; the blueprint doesn't use them. Sending it writes the owner's Business Blueprint. Only coaches
  and the OwnerDesk team download the blueprint or the answers.
- **Event link (`/event?e=CODE`).** Make the account first (name and WhatsApp number, 6-digit code), then the 15 questions,
  then website and GST for the pack, which goes straight into the account (`docs/EVENT.md`).
- **Websites.** Each kind of business gets its own page plan, headings and stock photo searches (`app/site_looks.py`); the
  industry the coach sets decides the look. Before the coach sets it, the words of what the business does place it:
  accounting words (accounting, bookkeeping, audit, GST, ITR, taxation) win over "AI", "software" and "digital", so an
  accountant who uses AI gets the professional-services page, not the IT or generic one. A stock photo is never labelled as
  the business's own work.

## v2.4 in short

AI team (one card per AI role, what it did today and this month), Find new customers (businesses on Google Maps or the
owner's own list; the owner sends every message from their own WhatsApp or email, the hub never does), Call coach (a call
scored out of 10 with 3 fixes), lead research on every new inquiry, the pipeline that fills itself from a pasted chat or a
voice note, a weekly growth line on WhatsApp, and Quick answers on the dashboard. Needs `GOOGLE_PLACES_API_KEY` for Google
Maps search and an OpenAI or Gemini key for recordings; see `docs/V24_HANDOFF.md`.

## v2.3 in short

The OwnerDesk rename and restyle, the 6-engine menu with only the agreed features, the engines opening day by day at the
event, the **Engine Audit** (have it / missing / not sure, with estimated rupees and hours, no AI), a full **CRM** with a
drag-and-drop pipeline, **key-person knowledge** capture, and the one paid plan. See `docs/V23_ENGINES_HANDOFF.md`.

## The six plans (the earlier ladder, still in the code)

Before v2.3 the hub grew with the owner through six plans. The ladder is still in `backend/app/plans.py` and every feature
can still be moved between plans; the v2.3 setup switches the hub to the engine menu and the one paid plan.

| Plan | Price | AI runs/month | In one line |
|---|---|---|---|
| Free | ₹0 | 10 | Website at `name.employz.ai`, Business Brain from a website / voice note / typed lines, Business AI Score, launch kit, AI Writer |
| Membership | ₹1,999/month (autopay) | 150 | The weekly rhythm (Monday plan, daily 5-minute action and streak, Friday score), festival calendar, member call, cohort board, AI tools, Magic Number, Gaps scan |
| Action Program | ₹10,000 once (1 year) | 300 | Lead magnet at `/guide`, offer ladder on the site, revenue levers and the 10×10×10 pledge, customer portfolio (A/B/C/D), Football Field pipeline, leak finder, 4 end goals, Send list with follow-ups and reviews |
| Running the Business | ₹25,000 once (1 year) | 400 | Employz.ai CRM starter (sync), customers A/B/C, GST quotations and invoices, money owed, payment reminders, quote follow-ups, customer desk |
| Growth Mentorship | ₹1,50,000 once (6 months) | 3,000 | 6 AI staff on the owner's own WhatsApp (AiSensy) and Employz.ai, done-for-you setup, Company Brain, money campaigns, Control Room, Sales Training Gym, AI results, team of 10 |
| LegacyWorkforce | ₹6,00,000 once (1 year) | 6,000 | 30 AI staff (6 in each of 5 departments, from 82 roles), the AI office, staff that act on their own, Tally/email/calendar, team of 25 |

**Every feature is managed from Admin → Features & plans**: move it to another plan (drag and drop), switch it off for
everyone, rename it, change its description and menu order, choose whether locked pages show as a teaser, edit each
plan's price and limits, give one owner a feature without changing their plan, and undo any change from the log. Defaults
live in `backend/app/plans.py`; the admin's changes are stored in the database and apply within seconds. `docs/PHASES.md`
lists every feature by plan.

**What new signups get** is chosen in Admin → Onboarding: the full hub (the default, `WELCOME_FULL_HUB=true`), only the
3-Day pages, or only the L0 starter pages, until they pay. This access has no end date: switching the setting off later
affects new signups only. A live event can also give its batch only the 3-Day pages (Admin → Live event).

**Three rules hold everywhere:**

1. The hub's central WhatsApp number only ever messages **owners** (login codes, new-inquiry alerts, the digest and owner alerts) — and a ₹99 webinar attendee their own Day-1 report.
2. Customer messages below ₹1.5L are **tap-to-send** from the owner's own WhatsApp (the hub prepares them in the Send list). From Growth Mentorship they can go from the owner's **own connected number** (AiSensy). Money messages (reminders, quotations) always wait for a person; only LegacyWorkforce staff may act on their own, and never with money or links.
3. Below ₹1.5L owners get **AI tools**; **AI staff** start at Growth Mentorship.

## Day-1 report (the ₹99 webinar)

During the webinar each attendee opens `/report?c=<webinar code>`, types their WhatsApp number, first name and website, answers the Score's 10 questions and 6 numbers, and gets a one-page report in the Blueprint brand: a 1080×1920 image for WhatsApp and an A4 PDF. No login and no AI. "Save with WhatsApp code" uses the hub's own login code, makes a Free account and attaches the report; any later payment upgrades that same account. The team sends the reports and exports the cohort for the Performance Hub from **Admin → Day-1 reports**. Setup and the WhatsApp template to submit: `docs/DAY1_REPORT.md`.

## v2.1 — the subscription model

P1 adds the Inquiries inbox with automatic proposals (email in through Amazon SES), Razorpay → automatic GST invoices and credit notes, direct invoices, website edit by prompt and uploaded lead magnets. P0: the Knowledge Hub (Business Brain with identity, money and targets), the Smart Dashboard (the owner's landing page), the compliance calendar, a 30-day cash-flow forecast, "Am I on target?", automatic payment follow-ups by email (approve once), the brand kit with designs, the whole-business SOP set, Mark as posted and ways to get more leads. Decisions and scope: `docs/V2_PLAN.md` (v2.1 section). Email needs Amazon SES (see `backend/.env.example`). Demo login for the launch: 9820000007.

## v2.2 — Conversion, Data and five AI agents

In the ₹1,999 Membership: the funnel leak finder and follow-ups on day 1, 3 and 7 (moved in by the admin's one-click preset), the expense tracker, the bank statement reader, GST set-aside, customer risk and getting paid (fed by a Tally/Excel sales upload), Competitor Watch and Reviews & reputation. Win-Back and Content & company research are in the Action Program; Lead Response is in Growth Mentorship. What was decided and why, what was tested and what needs a decision (Google reviews): `docs/V22_HANDOFF.md`. Deploying: `docs/DEPLOY_CHECKLIST.md` (section 0.5). The demo bank statement (invented): `docs/demo/kaveri-bank-statement.csv`.

## What's inside

```
backend/     FastAPI + MongoDB (Motor)
  app/plans.py              the plans, the features, the admin's overrides, the menu, what new signups get
  app/routers/admin_config.py   Admin → Features & plans: move, switch, rename, menu order, plan settings, grants, change log + undo
  app/v23.py, app/v24.py    the v2.3 and v2.4 setups, each applied once on the first start
  ── v2.5 ──
  app/backoffice.py         super admin / admin / coach levels, a coach's clients, "Open their hub", the write guard in a client's hub, the change log
  app/account_delete.py     deleting an owner's account for good: what would go, the refusals, the sweep, what's kept
  app/routers/coach.py      the coach's pages and Admin → Coaches and Industry templates
  app/templates_engine.py, app/template_features.py, app/template_content/   the 53 industries × 19 templates: preview, use, undo, blanks, make live
  app/routers/templates.py  templates in a client's hub, saved items with HSN/SAC codes, the owner's "Your coach" page
  app/routers/signup_form.py   the 15-question sign-up form and its PDF
  app/xray.py, ai/xray_tasks.py   a client's activity and the X-Ray: facts, the AI brief, what this owner loses, the PDF and zip
  app/blueprint.py, blueprint_pdf.py, blueprint_library.json, ai/blueprint_tasks.py   the Business Blueprint: order, Claude's parts, checks, the 9-page PDF
  app/site_looks.py         a page plan, headings and stock photos for each kind of business
  app/event.py, routers/event.py   the live event: account first, the 15 questions, the pack (`docs/EVENT.md`)
  ── v2.4 ──
  app/ai_team.py, prospecting.py, lead_research.py, deal_fill.py, call_coach.py   AI team, Find new customers, lead briefs, the pipeline that fills itself, Call coach
  ── v2.3 ──
  app/engine_audit.py, crm.py, keyperson.py   the Engine Audit, the CRM and drag-and-drop pipeline, key-person knowledge
  ── v2.2 and earlier ──
  app/day1.py, day1_runs.py, day1_render.py, routers/day1.py   the ₹99 webinar's Day-1 report: library and rules, queue, PNG/PDF, send, export
  app/sites.py              websites at <name>.SITES_DOMAIN (wildcard), /s/<name>, and own domains
  app/fetch.py, onboard.py  reading an owner's existing website safely (SSRF-guarded), voice/typed onboarding, Business AI Score
  app/agents/rhythm.py      Membership's week, streak, weekly score, festival calendar, Magic Number
  app/routers/program.py    lead magnet, offer ladder, levers, portfolio, leak finder, end goals, gaps scan
  app/routers/desk.py       customers A/B/C + import, GST quotations and invoices, Employz.ai CRM
  app/agents/desk.py        quote follow-ups, customer desk, CRM sync
  app/connections.py        each owner's own accounts (WhatsApp/AiSensy, Employz.ai, ElevenLabs, Tally…) — encrypted
  app/integrations.py       AiSensy (campaign + project API), Meta Cloud API, GoHighLevel API v2, ElevenLabs
  app/chat_ai.py            WhatsApp chats: AI replies, hand-over to a person, 24-hour window
  app/agents/growth.py      instant reply, AI Telecaller, re-calls, Control Room, Monday CEO report, AI results
  app/campaigns.py          money campaigns: approved once, sent 10am–7pm, daily cap
  app/company_brain.py      price lists, FAQs, past quotations the AI staff answer from (drafts are skipped until checked)
  app/roles_catalog.py, tools.py   the 82 roles and the ready-made AI tools
  app/agents/               scheduler, Send list (approvals), automations, the AI office
  app/knowledge.py, routers/knowledge.py   Knowledge Hub: sections, completeness, refresh-or-flag when it changes
  app/dashboard_widgets.py, routers/dashboard.py   Smart Dashboard: one entry per tile
  app/compliance_rules.py, routers/compliance.py   compliance calendar: the rules table, items, reminders, documents
  app/cashflow.py, app/sales.py, routers/cashflow.py   cash flow forecast and "Am I on target?"
  app/followups.py, app/mailer.py, routers/followups.py   automatic payment follow-ups; email through Amazon SES
  app/brand_kit.py, app/designs.py, routers/brandkit.py   brand kit: messages, design tokens, server-drawn designs
  app/bankstatement.py, routers/expenses.py, routers/moneyinsights.py   bank statement reader, expenses, GST set-aside, customer risk
  app/competitor_watch.py, routers/reputation.py   Competitor Watch, reviews and reputation
  app/files.py              small files (≤10 MB) in MongoDB: documents, logos, lead magnet PDFs
  routers/inquiries.py, app/inbound.py, ai/proposal_tasks.py   inquiries, email in (SES → SNS), automatic proposal
  routers/gateway.py, payments_in/   direct invoices, Razorpay → invoices and credit notes
  ai/provider.py            one interface to the AI engines (anthropic | gemini | openai | mock), with backups and limits
  tests/                    about 1,120 tests in 91 files — run before every deploy
  seed_demo.py              a demo hub: an owner on every plan with every v2 feature filled in
frontend/    React + Vite; the menu comes from the server (the admin's order and names)
  public/overview.html      the OwnerDesk overview page, served at /overview
docs/        the handoff for each version (V21_BUILD, V22_HANDOFF, V23_ENGINES_HANDOFF, V24_HANDOFF, V25_HANDOFF), specs, EVENT.md,
             DAY1_REPORT.md, DEPLOY_CHECKLIST.md, DEPLOY_RAILWAY.md, GO_REAL.md, and the PDFs
qa/          browser click-throughs and screenshot sweeps for each version (screens_v25.py and seed_v25.py for v2.5)
relay/       the GeM relay (AWS Lambda in Mumbai) the tender finder sends its GeM requests through
```

## Run it on your laptop

You need Python 3.11+, Node 20+, and MongoDB (`docker run -p 27017:27017 mongo:7`, or a free Atlas cluster).

```bash
# backend
cd backend
pip install -r requirements-dev.txt
export APP_ENV=development APP_URL=http://localhost:8000 MONGO_URL=mongodb://127.0.0.1:27017 AI_PROVIDER=mock ADMIN_PHONES=+919999900000
python3 seed_demo.py                 # optional: demo data (logins below)
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173 — proxies /api and /s/ to :8000
```

Demo logins after `seed_demo.py` (the login code is shown on screen in development):

| Number | Who |
|---|---|
| 9820000001 | Shree Ganesh Interiors — LegacyWorkforce (30 AI staff, AI office, team, every module) |
| 9820000011 / 9820000012 | Priya Nair (manager) / Suresh Yadav (staff) on that team |
| 9820000006 | Sharma Modular Kitchens — Growth Mentorship (WhatsApp chats, Telecaller call, campaign, Company Brain, setup) |
| 9820000005 | Patel Sweets & Farsan — Running the Business (customers, GST quotations, invoice, Send list) |
| 9820000003 | Arora Traders — Action Program |
| 9820000002 | Kapoor Dental Clinic — Membership (week, calendar, score, gaps, member call question) |
| 9820000004 | Mehta Engineering Works — Free |
| 9999900000 | Admin (Pulse, Features & plans, member calls, payments, domains, recordings) |

In development, with no WhatsApp or SMS keys set, the login code is shown on the login screen — only when `APP_ENV=development` **and** `APP_URL` is localhost. Demo WhatsApp and voice connections (provider `demo`) write to the `outbox` collection instead of sending. `AI_PROVIDER=mock` returns fixed demo text, so everything can be clicked through without an AI key.

For v2.5 (coaches, admins, super admin and templates), seed the QA hub instead:

```bash
cd backend
export APP_ENV=development APP_URL=http://localhost:8000 DB_NAME=qa25 AI_PROVIDER=mock RUN_SCHEDULER=false \
  ADMIN_PHONES=+919999900000,+919999900001 SUPERADMIN_PHONES=+919999900000
python3 ../qa/seed_v25.py     # EMPTIES the qa25 database first. 9820000025 and 9820000007 (members), 9800700001 (their coach), 9999900000 (super admin), 9999900001 (admin)
```

## Tests

```bash
cd backend && pytest -q        # needs MongoDB at MONGO_URL; creates and wipes a throwaway database
```

About 1,120 tests. A few depend on the date (some fail late in the month) and fail on clean code too; `docs/V25_HANDOFF.md`
section 5 lists them. On Windows more fail, for font and file reasons that don't apply to the Linux image. The suites cover:

- **v2.5:** roles and levels, a coach seeing only their own clients, the write guard in a client's hub, templates (use,
  undo, blanks, HSN confirmation, drafts, special-industry review, every industry having every feature), the sign-up form
  and its PDF, the event link, the X-Ray (activity, paid filters, the PDF and zip, what each owner loses), templates for
  features outside the plan, which website look each kind of business gets (accountants included), and the Business
  Blueprint (the spec's five personas, the checks, retry and fallback, Claude off, always 9 pages, the coach's whole flow),
  a name on every new account, and deleting an account (nothing of another owner's touched, and what's refused).
- **v2.4 and v2.3:** the engine menu and setups, the Engine Audit, the CRM pipeline, key-person knowledge, AI team, Find new
  customers, lead briefs, the pipeline that fills itself, Call coach.
- **Admin:** moving, switching off, renaming and undoing features; core features protected; plan prices; grants.
- **Free:** reading a website (redirects, sub-pages, contact details) and refusing private, odd or non-http addresses;
  voice/typed onboarding; the Business Score; websites at `name.employz.ai`; visiting card.
- **Membership and Action Program:** the week, streak and weekly score; festival calendar; member calls; cohort board;
  Magic Number; Gaps scan; lead magnet; offer ladder; levers; portfolio; leak finder; end goals.
- **Running the Business:** A/B/C sorting; Excel/CSV import; GST maths (CGST/SGST/IGST), invoices into Money owed; quote
  follow-ups that never go out alone; Employz.ai sync against a fake server.
- **Day-1 report:** a phone-only run, the code attaching it, a payment upgrading the same account; 500 queued reports with
  no failures and no AI; the PNG and the A4 PDF.
- **Growth and LegacyWorkforce:** encrypted connections; AiSensy, Meta and ElevenLabs request shapes; WhatsApp AI replies,
  hand-over, the 24-hour window, daily caps, Meta signatures; Telecaller; Company Brain; money campaigns; the workforce.

## Deploy (Railway + MongoDB Atlas)

Everything — the wildcard domain for `name.employz.ai`, the hub's WhatsApp templates, each owner's AiSensy, Employz.ai and
ElevenLabs connections, Razorpay — is in **docs/Action Hub v2 - Developer Guide.pdf** and `docs/DEPLOY_CHECKLIST.md`. In short:

1. MongoDB Atlas M10 and Railway, both in Singapore; deploy this repo (the `Dockerfile` is picked up).
2. Variables from `backend/.env.example`: at minimum `APP_ENV=production`, `APP_URL`, `MONGO_URL`, `JWT_SECRET`,
   `CONNECTIONS_KEY`, `ADMIN_PHONES`, `SUPERADMIN_PHONES` (v2.5; empty means every admin is a super admin), an AI key, a
   login channel (AiSensy and/or MSG91), and `SITES_DOMAIN=employz.ai` with the wildcard record `*.employz.ai` added to
   Railway. v2.4: `GOOGLE_PLACES_API_KEY` for Find new customers, and 25 MB request bodies for call recordings. v2.5:
   `ANTHROPIC_API_KEY` for the Business Blueprint (always Claude, whatever `AI_PROVIDER` says), with `BLUEPRINT_MODEL`,
   `BLUEPRINT_EFFORT` and `BLUEPRINT_AT_ONCE` if the defaults don't suit. Before the first event, make one real call:
   `cd backend && ANTHROPIC_API_KEY=... python3 ../qa/blueprint_live.py`.
3. Payments: Razorpay keys, the ₹1,999 monthly plan id and the webhook.
4. Check `GET /api/health`, log in with a super admin number, review **Admin → Features & plans** and **Admin → Onboarding**
   (what new signups get), add the coaches in **Admin → Coaches**, make the reviewed industries live in **Admin → Industry
   templates**, and create the event batch.

The app refuses to start in production with a weak `JWT_SECRET` or a non-https `APP_URL`.

## Notes for the developer

- **Database:** MongoDB. Attempt limits, run counting and exactly-once jobs rely on unique ids and single-document atomic updates.
- **Scheduler:** automations run from a loop inside each web worker (`RUN_SCHEDULER=true`); every job is claimed first, so several workers never send twice. Money campaigns tick in the same loop.
- **Owners' accounts:** API keys and tokens are encrypted with `CONNECTIONS_KEY` and never sent back to the browser. Each connection has its own secret webhook address. Set `CONNECTIONS_KEY` once and keep it — without it, keys are derived from `JWT_SECRET`.
- **Reading websites:** the address an owner types is untrusted. Only http(s) on ports 80/443, every host is resolved and refused if private, and the connection is pinned to the checked address; 2 MB and 4 redirects at most.
- **Payments:** Razorpay is the source of truth; refunds remove access and void commissions.
- **Disabling:** removing a number from `ADMIN_PHONES` revokes admin access at once; pausing an owner logs them out and takes their website offline; switching a feature off in Admin hides it for everyone within seconds.
