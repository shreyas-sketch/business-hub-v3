# OwnerDesk v2.5 — spec (as agreed with Harsh, 26 November 2026)

Source: `INDUSTRY_TEMPLATES_PROPOSAL.md` (v3) and Harsh's answers. Built on v2.4. The handoff is `docs/V25_HANDOFF.md`.

## Goal

Give every business owner ready-made setup content for their industry, so they can launch in one go. Let coaches see
what their clients have done in OwnerDesk and help set it up, without touching money, customers or messages.

## Decisions

1. Build everything at once: all 53 industries, all 19 features.
2. The owner or the coach picks the industry and the business model. Templates stay locked until a coach, admin or
   super admin gives the go-ahead from their side. The owner can never unlock them. One go-ahead opens all.
   Owners without a coach go to a waiting list the admin team clears.
3. GST / HSN: suggested only. The business owner confirms each code. Compliance extras: the owner ticks what applies.
4. Roles:
   - **Super admin** (product owners): everything, including prices, plans, payments, free access, adding admins.
   - **Admin** (developer / backend team): everything except prices, plans, payments, free access.
   - **Coach** (added inside OwnerDesk): only their clients, given one by one or as a whole event batch.
5. A coach sees everything in a client's hub: customers, phones, chats, invoices, money owed, bank statements, expenses.
6. A coach can set the industry, give the go-ahead, load templates and edit setup content (website text, Knowledge Hub,
   SOPs, brand kit, pipeline stages, quotation items, message wording). Every change is logged and can be undone; the
   owner sees "Changed by your coach". A coach can't send messages to customers, touch money, contacts or plans, or log
   in as the owner.
7. Content starts as Draft. A super admin reads an industry's preview and presses "Make live". Alcohol, Funeral,
   Immigration, Aerospace, Oil & Gas stay Draft until a legal or trade review.
8. Plan doesn't include the feature → the template shows "Upgrade to use". Event accounts see everything open.
9. The owner and managers use templates; staff don't. English only.
10. Tested, screenshots, one zip, not deployed.

## The 19 features a template fills

Knowledge Hub · Website · Brand kit · SOP Writer · Sales pipeline · Quotations & invoices (items with suggested HSN/SAC,
terms) · Payment follow-ups (wording) · Inquiries (questions) · Lead Response (what leads can book) · Win-Back (quiet
days, offer to pick) · Lead magnet · Social media (post ideas) · Ways to get more leads · Find new customers (kinds of
businesses) · Expenses (categories) · Compliance calendar (licences to tick) · Call coach (checklist) · Key-person
knowledge (questions) · Company Brain (FAQs and policies, as drafts).

## Rules every template follows

- Fills only what is empty. Never overwrites. Every use can be undone.
- What only the owner knows is a highlighted blank, `[add …]`. Nothing the AI reads ever holds a blank. Nothing is
  published with a blank in it.
- No invented facts: no certifications, approvals, results or numbers the owner hasn't given.
- No real customer names, numbers or messages anywhere in templates, tests or screenshots.
