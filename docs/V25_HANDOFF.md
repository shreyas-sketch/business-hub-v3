# OwnerDesk v2.5 — industry templates, coaches, super admin: handoff

> **Read section 2 for who can do what today.** Section 1 describes the first build of 26 November. Later v2.5 changes
> (owners no longer see templates, no go-ahead step, the sign-up form, websites per industry, the event link, the X-Ray)
> are in section 2, section 9 and the README.

26 November 2026. Base: OwnerDesk v2.4 (commit `b1c72e5`). The spec is `docs/V25_SPEC.md`.

Nothing here was deployed. Nothing was tried with a real AI key, a real WhatsApp account or real customer data.
Everything was checked with the test AI writer (`AI_PROVIDER=mock`) and invented businesses and people.

---

## 1. What is new

**For the business owner**

- **Ready-made → Industry templates** (`/templates`). The owner (or a manager) picks the industry (53) and how they
  mainly do business (Manufacturer, Trader/Distributor, Service provider, Shop/Retail, Online seller).
- The templates stay **locked until a coach, admin or super admin gives the go-ahead** from their side. The owner can
  never unlock them. One go-ahead opens all of them. If the owner changes the industry, they lock again.
- On 19 pages a **template card** sits above the page: Preview, then "Use this template". It fills **only what is
  empty**, never overwrites, and every use can be **undone**. The page reloads to show what was filled.
- If the plan doesn't include a feature, its card says **"Upgrade to use"**. Event accounts see everything open, as
  before. Staff logins never see templates.
- The owner sees their coach, the coach's notes, and **every change made by a coach or the OwnerDesk team**, and gets
  one notice a day when someone changed something.
- **Saved items** on Invoicing: items with an HSN/SAC code. Template codes arrive marked **"Suggested, please check"**.
  **Only the business owner can confirm a code**. A GST quotation or invoice with an unconfirmed code is refused.
- **Company Brain**: template FAQs and policies arrive as **drafts**. The AI staff don't read a draft until the owner
  fills the blanks and marks it checked.
- **Key-person knowledge**: "Use your industry's questions instead" (free, no AI token).

**For coaches** (`/coach`)

- A coach logs in with their own phone number and sees **only the clients given to them** (one by one, or a whole
  event batch). Per client: progress in numbers, set industry, give the go-ahead, "Load the ready templates for
  them", notes for the owner, the change log, and "Suggest a change to a template".
- **"Open their hub"** shows the client's OwnerDesk exactly as the owner sees it: customers, chats, invoices, money owed,
  bank statements, expenses (Harsh's decision, point 3). A banner says whose hub it is; "Back to my clients" leaves it.
- In the hub a coach **can change setup content only**: website text, Knowledge Hub, SOPs, brand kit, pipeline
  stages, quotation items and terms, message wording, lead magnet, social posts, expenses categories, compliance
  items, key-person questions, Company Brain drafts, and the templates. **Everything else is refused** (403
  `view_only`): sending messages, money, contacts and deals, plans and billing, publishing the website.

**For the OwnerDesk team**

- **Admin → Coaches**: add and remove coaches, give clients one by one or a whole batch, take them back.
  A removed coach loses access on their next click.
- **Admin → Industry templates**: the library (53 industries, Draft or Live), who is waiting for a go-ahead (owners
  with no coach land here), what is used, coaches' suggestions, and every change made in owners' hubs.
- Per industry: a preview of all 19 templates for any business model, **edit the words** (super admin), "Back to the
  written one", rename or hide the industry, and **Make live**.
- **Owners' hubs** (`/coach` for admins): every owner, with "Open their hub".

---

## 2. Who can do what

> **Updated 10 December 2026.** On 9 December, industry templates were taken away from owners and their team, and the
> go-ahead step was removed (commit "industry templates only for the OwnerDesk team and the client's coach"). Section 1
> above still describes the first v2.5 build of 26 November; this table is how the code works now.

| | Super admin | Admin | Coach | Owner | Manager | Staff |
|---|---|---|---|---|---|---|
| Prices, plans, payments, free access, commissions | Yes | No | No | No | No | No |
| Add / remove coaches, give clients or a whole event batch | Yes | Yes | No | No | No | No |
| Add an owner to their own client list | — | — | Yes | No | No | No |
| Edit template words, Make live, rename industries | Yes | No | No | No | No | No |
| See a client's whole hub | Yes (any owner) | Yes (any owner) | Own clients | — | — | — |
| Change setup content in a client's hub | Yes | Yes | Own clients | — | — | — |
| Send messages, touch money, contacts or plans in a client's hub | No | No | No | — | — | — |
| Set the industry, load / use / undo templates | Yes | Yes | Own clients | No | No | No |
| See industry templates at all | Yes | Yes | Own clients | No | No | No |
| Sign-up form PDF, activity, X-Ray (section 9) | Yes (any owner) | Yes (any owner) | Own clients | No | No | No |
| Confirm an HSN/SAC code, mark a Company Brain draft checked | No | No | No | Yes | No | No |

- There is **no go-ahead step** any more: once a coach or admin sets the industry and the industry is live, its templates
  are ready to use. Owners, managers and staff get 403 on pick, use and undo, and see no template cards, no industry list
  and no "Pick your industry" prompt. The owner's `/templates` page is **Your coach**: the coach, the coach's notes and
  every change made in their hub.

- **Super admins** are the numbers in the new setting `SUPERADMIN_PHONES` (comma-separated, like `ADMIN_PHONES`).
  **Admins** are `ADMIN_PHONES`. If `SUPERADMIN_PHONES` is empty, every admin is a super admin, so nothing changes on the
  day this is deployed. Super admin numbers should also be in `ADMIN_PHONES`.
- **Coaches** are added inside OwnerDesk (Admin → Coaches), not in a setting. A number already in an owner's team
  can't be a coach.
- Nobody can log in as the owner. A coach or admin looks at the hub with their own login; every change is logged with
  their name.

---

## 3. The content

- **53 industries × 19 features = 1,005 templates** (Alcohol and Funeral have no Win-Back). 319 offers, 277 FAQs, 266
  SOP titles, 185 quotation items, 266 post ideas, 263 lead ideas, 120 compliance items, 109 key-person questions.
- All of it is **AI-drafted** and starts as **Draft**. Owners see an industry only after a super admin reads its
  preview and presses Make live.
- **Alcohol, Funeral, Immigration, Aerospace, Oil & Gas** can't go live until the super admin types **the name of the
  person who checked them** (someone who knows the law or the trade). Alcohol and Funeral have no offers, no sale or
  festival posts, and no Win-Back. Immigration never promises a visa or quotes success rates. Certifications and
  approvals are always blanks, never claimed.
- What only the owner knows is a blank like `[add your lead time]`, shown highlighted. **Blanks are never put into
  anything the AI reads** (Knowledge Hub, brand kit, inquiry questions, call checklist, lead response). The website, the
  lead magnet, quotation terms and Company Brain drafts **refuse to publish or save with a blank left in**.
- Placeholders `{business_name}`, `{city}`, `{phone}`, `{email}`, `{website}`, `{offer}` are filled from the owner's
  Knowledge Hub when the template is shown.
- **GST rates are suggestions** (146 items at 18%, 17 at 5%, 3 at 3%, 19 at 0%), using the GST 2.0 slabs from
  September 2025. Liquor is shown as outside GST (state excise and VAT). Funeral services are shown as exempt.
  **A CA should check the HSN/SAC codes and rates before the industries go live.** Owners must confirm each code anyway.

---

## 4. Safety rules, and where they are enforced

| Rule | Where |
|---|---|
| Owner can't unlock their own templates | `templates_engine.set_go_ahead` is only called from `/api/coach/...`; the owner's industry change re-locks |
| Coach sees only their clients | `backoffice.can_see` / `client_filter` on every coach call and on entering a hub |
| In a client's hub, only setup content can change | `backoffice.guard_write`, run inside `security.current_user` for every request; allow-list `VIEW_WRITE_ALLOW`, everything else 403 |
| Every coach/admin change is logged, owner told | `backoffice.audit` + `notify_owner_once` (one notice a day) |
| Templates never overwrite | each applier in `template_features.py` fills empty fields only and stores before/after for undo; undo only if unchanged since |
| HSN/SAC confirmed by the owner only | `routers/templates.py` `_check_confirm`; GST quotations and invoices check in `check_lines` |
| Drafts unused by the AI until checked | `company_brain` skips `draft: true`; `/brain-docs/{id}/checked` is owner-only, refuses blanks |
| Blanks never published | `hub.publish_site`, `program.publish_magnet`, `desk._no_blanks` |
| Special industries need a named reviewer | `templates_engine.set_live` |
| A stray view cookie on an owner's browser does nothing | `backoffice.view_target` checks the person's own level first |

---

## 5. Tests

- **Backend: 892 pass, 6 fail.** New: `tests/test_v25_roles.py` (7) and `tests/test_v25_templates.py` (26): roles, coach scope,
  view mode allow-list, go-ahead, plan locks, each feature's use and undo, blanks, HSN confirmation, drafts, staff
  can't use, special-industry review, all 53 industries have content for every feature and business model.
- The 6 that fail also fail **on the clean v2.4 code**, because they depend on the date (4 in `test_agents.py`, 1 in
  `test_reputation.py`, and `test_event_demos.py`, which fails late in the month). They were not changed.
- **Screens: `qa/screens_v25.py` — 41 of 41 checks pass**, 25 screenshots (desktop 1366 px and phone 390 px), no page
  errors, nothing scrolls sideways. It walks: owner picks → admin can't edit → super admin makes live and edits a
  template → coach gives the go-ahead, opens the hub, uses templates, is refused money/contacts/plans/publishing →
  owner sees the notice, the note and the change log, confirms an HSN code, undoes the coach's website change.

How to run them:

```bash
cd backend
timeout 1500 python3 -m pytest -q -p no:cacheprovider tests/
export APP_ENV=development APP_URL=http://localhost:8000 DB_NAME=qa25 AI_PROVIDER=mock RUN_SCHEDULER=false \
  ADMIN_PHONES=+919999900000,+919999900001 SUPERADMIN_PHONES=+919999900000
python3 ../qa/seed_v25.py                       # empties qa25 and seeds invented owners, a coach, the admins
uvicorn app.main:app --port 8000 &
cd .. && (cd frontend && npm run build) && QA_DB=qa25 python3 qa/screens_v25.py /tmp/shots25
```

---

## 6. Not tested yet

- **The content has not been read by a person.** A super admin should read each industry's preview before Make live.
- **GST codes and rates** have not been checked by a CA.
- The five special industries have not had their legal or trade review.
- The real AI's use of the template wording (inquiry questions, call checklist, reminder wording) — only the test writer.
- Many coaches and thousands of owners: the coach list shows the 100 most recently active; the waiting list 500.
- Real phones (only Chromium at phone size).

---

## 7. Decisions for Harsh

1. **Admins (developer team) can open any owner's hub and see everything**, like coaches do for their clients. That
   follows "admin = everything except prices, plans, payments, free access". If the developer team should not see
   owners' money and customers, say so and admins can be limited to the template library.
2. **Managers can pick the industry and use templates**, like the owner ("owner and managers use templates"). Only the
   owner confirms HSN codes and Company Brain drafts.
3. "Load the ready templates for them" skips **Win-Back and the compliance calendar**, because those need the owner's
   own choices (the offer, which licences apply and their dates). The owner does those two.
4. The v2.3 setup keeps **Lead Response, Win-Back and Company Brain switched off**. Their templates say "switched off"
   until they are switched on in Admin → Features & plans.

---

## 8. Changes outside the new files

- `security.py`: `require_superadmin`; `current_user` runs the view-mode write guard.
- `context.py`: `get_ctx` returns the client's hub when a coach or admin is looking at it (`ctx.viewer`).
- `auth.py` `/me`: `level`, `viewing`. Admin prices/plans/payments/commissions calls now need a super admin.
- `keyperson.py`: returns the industry starter questions.
- Hooks that read template data: payment reminder wording, inquiry questions (proposal fallback and AI prompt), call
  checklist, HSN on invoice PDFs, new lead-idea channels.
- New collections: `coaches`, `coach_clients`, `coach_notes`, `audit_log`, `template_uses`, `template_edits`,
  `industry_status`, `industries`, `template_suggestions`. Indexes are made on start.
- The new change log is at `GET /api/admin/changes` (not `/api/admin/audit`, which is the v2.3 Engine Audit).

---

## 9. Addendum (10 December 2026): the client's activity and the X-Ray

For the coach's calls after the event. Not deployed; checked with the test AI writer only.

- **Coach → My clients** shows **Paid / Didn't pay** for each client (paid = a Membership plan that isn't only a trial or
  the signup access), with a filter for it and for the event batch. **Download X-Rays for this list** gives one zip with an
  X-Ray PDF for every client in the filtered list (at most 100).
- **A client's page** has their **activity** (logins, leads, quotations, invoices, AI used, the sign-up form, the event pack,
  templates used, newest first) and the **X-Ray**: the AI's brief for the call: where they're stuck (from their 13 answers),
  what they built and did, what they'd miss without Membership (didn't pay) or what to use next (paid), what to say on the
  call, and one question to ask. The PDF also carries their numbers, their 13 answers and the activity.
- The brief is **kept for a day** and reused by the PDF and the zip; "Write it again" makes a new one. It is made again on
  its own when the owner pays (or stops paying). If the AI fails, a rules version is used, so there is always a PDF.
- **The AI cost is the team's**, recorded in `xrays.cost_inr`, never the owner's AI runs. Limits: 60 new X-Rays and 10 zips
  an hour per coach; 6 written at the same time in a batch.
- Coaches see only their own clients' X-Rays and activity; admins and super admins see everyone's; owners never.
- **What they'd lose is worked out for each owner**, not taken from the plan list. The signup access ("New signups get" in
  Admin → Onboarding) has no end date, so the X-Ray compares what the owner keeps once the event access ends with what a
  paying member has. Three kinds of X-Ray:
  - **Paid**: a progress check and the Membership features to use next.
  - **Didn't pay, loses features**: exactly the features that close for them (an event trial only; or the 3-Day or starter
    pages, which also close the free pages outside their set, such as Leads, until they pay).
  - **Didn't pay, keeps the full hub**: nothing switches off. The AI is told never to say they'll lose anything; the brief is
    about the features they haven't used yet and how the coach helps. While the full hub is the default for new signups,
    most event signups who don't pay get this one.
  The AI may only name features from the owner's own list; anything else it writes there is dropped. The kept brief is made
  again when the kind changes (they pay, or the team switches their signup access off).
- Logins are now recorded (`events` type `login`) so the activity shows them; earlier logins weren't recorded.
- Code: `app/xray.py`, `app/ai/xray_tasks.py`, routes in `routers/coach.py`, `pages/Coach.jsx`; tests `tests/test_v25_xray.py` (12).

## 10. Addendum (10 December 2026): the Business Blueprint

Built to "OwnerDesk Business Blueprint: feature spec" (10 Dec 2026) and its sample PDF (packaging manufacturer). Not
deployed; the Claude call is checked with a stand-in only, never against the live API.

- **When an owner sends the 13-question sign-up form**, a 9-page A4 blueprint is written in the background, so the draft is
  waiting on the coach's client page (**Business Blueprint · before the event**). If the server restarted meanwhile, opening
  the page writes it. Answering the form again makes a new version of the same blueprint, not a second one.
- **Claude writes only the short personal parts** (cover title and subtitle, summary, three findings, "What it means" for
  each engine, the three slots, the three "How" lines): one call per owner, `BLUEPRINT_MODEL` (default `claude-sonnet-5-5`),
  always Claude (`ANTHROPIC_API_KEY`) whatever `AI_PROVIDER` says, with a JSON schema (structured outputs) and the system
  prompt cached. Its system prompt is the spec's, as is, plus the spec's worked example (Appendix A).
  - No temperature 0.5: current Claude models refuse a non-default temperature. Answers still differ between owners.
  - Server-side refusal fallback is switched on (`fallbacks: "default"`); if the account doesn't accept it, the call is made
    again without it.
- **Code works out the rest** (spec section 5): each engine's status, the priority order (the two picked in question 13,
  then missing, partly there, working), the solo and B2C wording, and all library text. The Immediate and Next items come
  only from `app/blueprint_library.json` (version `2026-12-10`), the spec's content library word for word. When the event
  day changes, change that file and bump its `version`.
- **Every answer is checked** (spec section 9): shape, lengths (10% slack on words), banned words (and their plurals) and
  "!", no number that isn't in the answers, cover rules. A failure gets one retry naming the failures; a field that still
  fails gets the standard text, for that field only, and the coach sees "standard text used" on it. With Claude off
  (`AI_PROVIDER=mock`, or no key), every field is the standard text and the blueprint is still complete.
- **The coach** edits any written part (library items, statuses and the order are locked), sets their name and phone (filled
  from their coach profile), previews the real PDF, approves, downloads, opens a WhatsApp chat with the owner (attaching the
  PDF is by hand) and marks it sent. Draft → approved → sent; changing an approved one sends it back to draft. "Write it
  again" keeps the coach's edits unless they choose to throw them away. Edits are refused if they use a banned word.
  Beside the editor, for the call only: the two priorities with the owner's own answers, "What we build on Saturday" (the
  Immediate items in order), the talk track and the "keep these ready" reminder.
- **The PDF** is drawn with reportlab and Inter to the spec's design (measurements, colours, markers), not with headless
  Chromium: the image has no browser. If any text runs past a page (more than 9 pages), the coach is told.
- **Who sees it**: the owner's coaches, admins and super admins. Not the owner (the spec's "shown in the attendee's
  OwnerDesk" is optional and not built).
- Not built from the spec: a job queue table (background tasks with `BLUEPRINT_AT_ONCE`, default 8, at once per process
  instead), sending from OwnerDesk itself (WhatsApp/email), the owner's own view.
- Code: `app/blueprint.py`, `app/blueprint_pdf.py`, `app/blueprint_library.json`, `app/ai/blueprint_tasks.py`,
  `complete_claude` in `app/ai/provider.py`, routes in `routers/coach.py`, `pages/Coach.jsx`; tests
  `tests/test_v25_blueprint.py` (20: the five spec personas, the checks, retry and fallback, Claude off, 9 pages, the coach's
  whole flow).
- **Before going live**, make one real call: `cd backend && ANTHROPIC_API_KEY=... python3 ../qa/blueprint_live.py` (an
  invented owner, no database; prints what Claude wrote, any failed checks, the tokens and the cost, and saves the PDF).
