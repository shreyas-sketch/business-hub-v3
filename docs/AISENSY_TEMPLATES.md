# AiSensy templates: ready to submit

Every WhatsApp message the hub starts is sent on a template approved by Meta. Create each one in AiSensy (Manage →
Template Message → New template), wait for approval, then make an **API campaign** on it and put the campaign's name in
the place shown. The variables must stay in this order: the hub fills `{{1}}`, `{{2}}`… in exactly this order.

Rules Meta applies, so these pass first time:
- A template can't start or end with a variable. Each body below starts and ends with fixed text.
- Each variable needs a sample value when you submit. Use the samples given.
- Don't add or remove variables. A template with a different count fails to send, and Admin → Logs says why.
- Submit the week before the event. Approval can take from minutes to a day or two.

Language: English for all. A Hindi or Marathi copy can be added later as a second language on the same template name.

---

## A. The hub's own number (set once, in Railway variables)

### 1. Login code: `AISENSY_OTP_CAMPAIGN`
Also used by the event link's "Send my code" and by the Day-1 report.

- **Name:** `hub_login_code`
- **Category:** Authentication
- **Body:** Meta fixes the text for this category. Pick the options in AiSensy:
  - "{{1}} is your verification code." (fixed)
  - Add the security line: "For your security, do not share this code." **On**
  - Expiry line: **10 minutes**. Codes in the hub last 10 minutes.
- **Button:** Copy code. Keep `AISENSY_OTP_BUTTON=true`.
- **Sample:** `{{1}}` = `482913`

### 2. New inquiry alert to the owner: `AISENSY_LEAD_ALERT_CAMPAIGN`
- **Name:** `hub_new_inquiry_alert`
- **Category:** Utility
- **Body:**
  ```
  New inquiry for {{1}} on your Business AI Action Hub.

  Name: {{2}}
  Phone: {{3}}
  Message: {{4}}

  Reply from your hub, or call them directly.
  ```
- **Samples:** `{{1}}` Shree Ganesh Interiors · `{{2}}` Neha Joshi · `{{3}}` +91 98330 00011 · `{{4}}` Need full interiors for a 2BHK in Thane.

### 2b. The Monday profit note: `AISENSY_PROFIT_NOTE_CAMPAIGN` (optional)
Without it the note goes out on the owner alert below, with the link written in the message. WhatsApp templates can't carry a
voice note (a header is text, a picture, a video, a document or a location), so the button opens the page that plays it.

- **Name:** `hub_monday_profit_note`
- **Category:** Utility
- **Body:**
  ```
  Namaste {{1}}, here is the weekly summary you asked for, for {{2}}.

  {{3}}

  Tap the button to hear it as a voice note.
  ```
- **Button:** Visit website, **dynamic** link. Text: `Listen now`. Link: `https://ownerdesk.io/listen/{{1}}` · sample: `https://ownerdesk.io/listen/sample123`
  (the hub fills in a private code each week; it plays that one note for 7 days, with no login)
- **Samples:** `{{1}}` Ramesh · `{{2}}` Shree Ganesh Interiors · `{{3}}` Last week you sold about ₹2,10,000, and kept about ₹51,000 after your costs. ₹65,000 is overdue from 3 customers. Your one job today: call Asha Traders, who owes you ₹38,000.

### 3. Any other alert to the owner: `AISENSY_OWNER_ALERT_CAMPAIGN`
Used for compliance reminders, cash-flow warnings, the Monday CEO report, WhatsApp chats that need the owner, new email
inquiries and attachments, CRM follow-up reminders and the unpaid-invoices reminder sent when the owner switches payment
reminders on. A follow-up dated today arrives a minute or two after it's saved (never before 8am), and an owner's
follow-ups due together come as one message:

- "Your business just reminded you: follow up today with 5 enquiries worth ₹1,75,000: Ramesh Patel (₹50,000); Neha Joshi (₹30,000); …"
- "Your business just reminded you: 3 unpaid invoices, ₹1,20,000 owed. Mehta Traders ₹40,000 (12 days overdue); Sharma Stores ₹30,000 (due today); … Payment reminders are on: …"

If AiSensy doesn't take one (busy, a rate limit with a full event room), it is tried again after 2 minutes, 3 tries in all.

- **Name:** `hub_owner_alert`
- **Category:** Utility
- **Body:**
  ```
  Update for {{1}} from your Business AI Action Hub:

  {{2}}

  Open your hub to see the details.
  ```
- **Samples:** `{{1}}` Shree Ganesh Interiors · `{{2}}` GSTR-3B for September is due on 20 Oct. Mark it done in your compliance calendar once it's filed.

**Keep it Utility.** Meta can move a template to Marketing after approval, and then holds many messages back with
"This message was not delivered to maintain healthy ecosystem engagement" (error 131049): AiSensy's campaign page shows
them under Failed. In December 2026 the live `hub_owner_alert` read "Hello, here is an update for {{1}}: {{2}} Open your
Action Hub to see the details and take action." and more than half its messages failed this way. A vague "update" and
"take action" read as marketing; use the wording above, and check the category in AiSensy if Failed grows.

### 3b. CRM follow-up reminders: `AISENSY_FOLLOWUP_CAMPAIGN`
The owner's own follow-up dates on contacts and deals, on a template of their own so a marketing hold on other alerts
can't stop them. Until it is set, follow-ups go on the owner-alert template above.

- **Name:** `hub_followup_reminder`
- **Category:** Utility
- **Body:**
  ```
  Follow-up reminder for {{1}}: you asked to be reminded today about {{2}}.

  You set this reminder in OwnerDesk. Open it to see the details.
  ```
- **Samples:** `{{1}}` Shree Ganesh Interiors · `{{2}}` Ramesh Patel (₹50,000) — send the revised quotation
- What the hub puts in `{{2}}`: one reminder, "Ramesh Patel (₹50,000) — send the revised quotation"; several due together,
  "5 enquiries worth ₹1,75,000: Ramesh Patel (₹50,000); Neha Joshi (₹30,000); …".

### 4. Morning digest to the owner: `AISENSY_DIGEST_CAMPAIGN`
- **Name:** `hub_morning_digest`
- **Category:** Utility
- **Body:**
  ```
  Good morning. Here's today for {{1}}:

  {{2}}

  Open your hub to act on it.
  ```
- **Samples:** `{{1}}` Shree Ganesh Interiors · `{{2}}` 2 new inquiries, 4 messages in your Send list, ₹75,000 overdue from 2 customers.

### 5. Day-1 report to the webinar attendee: `AISENSY_REPORT_CAMPAIGN`
Only needed for the ₹99 webinar report (`/report`). See `docs/DAY1_REPORT.md`.

- **Name:** `hub_day1_report`
- **Category:** Utility
- **Header:** Image. Use Document instead to send the PDF, and set `AISENSY_REPORT_MEDIA=pdf`.
- **Body:**
  ```
  Hi {{1}}, your Business AI report is ready.

  {{2}}

  Tap the button below to see the full report.
  ```
- **Button:** Visit website, dynamic URL. Text `See the full report`, URL `https://hub.employz.ai/r/{{1}}`. Use your real hub
  address in place of `hub.employz.ai`.
  - The button's `{{1}}` is the report's link code, not the name.
  - Without a button: set `AISENSY_REPORT_LINK=text`, and use this body instead:
    `Hi {{1}}, your Business AI report is ready.` / `{{2}}` / `See the full report here: {{3}}` / `Thank you for joining the webinar.`
- **Samples:** `{{1}}` Neha · `{{2}}` Your Business AI Score is 41/100. At your numbers, about ₹20,40,000 a year goes cold. · button `{{1}}` `a1b2c3d4`

---

## B. An owner's own number (Growth Mentorship and up)

Each owner creates these (B7 only for Lead Response) in **their own** AiSensy account and types each template's name in the hub: Connections →
WhatsApp — your own number. They're sent from the owner's number, so the customer sees the owner's business.

For 2, 5 and 6, the hub writes the whole message, starting "Hello <name>,", and sends it as `{{3}}`. So those templates
don't greet the customer again.

### 1. Instant reply to a new inquiry: Connections → "Template: instant reply"
- **Name:** `instant_reply`
- **Category:** Utility
- **Body:**
  ```
  Hello {{1}}, thank you for contacting {{2}}. We've got your message and will reply shortly.
  ```
- **Samples:** `{{1}}` Neha · `{{2}}` Shree Ganesh Interiors

### 2. Follow-up: "Template: follow-up"
Also used for inquiry proposals, quotation follow-ups and instructions from the AI office.

- **Name:** `follow_up`
- **Category:** Utility (Meta may move it to Marketing; that's fine, it still sends)
- **Body:**
  ```
  Message from {{2}} for {{1}}:

  {{3}}

  You can reply to this message directly.
  ```
- **Samples:** `{{1}}` Neha · `{{2}}` Shree Ganesh Interiors · `{{3}}` Hello Neha, just checking in on the 2BHK interiors you asked about. We can visit this Saturday to measure. Does 11 am work?

### 3. Payment reminder: "Template: payment reminder"
- **Name:** `payment_reminder`
- **Category:** Utility
- **Body:**
  ```
  Hello {{1}}, a gentle reminder from {{2}} that {{3}} was due on {{4}}.

  How to pay: {{5}}

  If you've already paid, please ignore this message. Thank you!
  ```
- **Samples:** `{{1}}` Joseph · `{{2}}` Shree Ganesh Interiors · `{{3}}` ₹35,000 · `{{4}}` 18 Oct · `{{5}}` UPI to shreeganesh@upi or bank transfer

### 4. Review request: "Template: review request"
- **Name:** `review_request`
- **Category:** Marketing
- **Body:**
  ```
  Hello {{1}}, thank you for choosing {{2}}! If you were happy with our work, could you leave us a quick review? It takes a minute and really helps us: {{3}}

  Thank you!
  ```
- **Samples:** `{{1}}` Neha · `{{2}}` Shree Ganesh Interiors · `{{3}}` https://g.page/r/shree-ganesh/review

### 5. Customer message: "Template: customer message"
Reorder reminders, referral requests, festival greetings.

- **Name:** `customer_message`
- **Category:** Marketing
- **Body:**
  ```
  Message from {{2}} for {{1}}:

  {{3}}

  Reply here if you'd like to know more.
  ```
- **Samples:** `{{1}}` Neha · `{{2}}` Shree Ganesh Interiors · `{{3}}` Hello Neha, wishing you a very happy Diwali from all of us at Shree Ganesh Interiors!

### 6. Money campaign: "Template: money campaign"
The monthly campaign (old-customer revival, festival offer, referral drive). A campaign can also name its own template.

- **Name:** `money_campaign`
- **Category:** Marketing
- **Body:**
  ```
  Message from {{2}} for {{1}}:

  {{3}}

  Reply to this message to book or ask a question.
  ```
- **Samples:** `{{1}}` Neha · `{{2}}` Shree Ganesh Interiors · `{{3}}` Hello Neha, this Diwali we're giving a free chimney with any kitchen booked this month. Shall we send you a quote?

### 7. First reply with a booking (Lead Response): "Template: first reply with a booking"
New in v2.2, for Growth Mentorship owners who switch on Lead Response. Lead Response can't be switched on until this name
is set; if it's removed later, the plain instant reply (B1) answers instead.

- **Name:** `lead_response_v1`
- **Category:** Utility (Meta decides when it reviews it)
- **Body:**
  ```
  Hello {{1}}, thank you for contacting {{2}}. {{3}} We look forward to speaking with you.
  ```
  - `{{3}}` is the booking line the hub writes, for example "Would tomorrow at 10 am or Thursday at 4 pm suit you for a
    free site visit? Just reply with the time." or "Pick a time for a free site visit here: <the owner's link>".
- **Samples:** `{{1}}` Neha · `{{2}}` Sharma Modular Kitchens · `{{3}}` Would tomorrow at 10 am or Thursday at 4 pm suit you for a free site visit? Just reply with the time.
- Test it from the hub: Lead Response → **Send it to my WhatsApp**, then **Switch Lead Response on**.

---

## After approval
1. In AiSensy, create one **API campaign** per template, choosing that template.
2. Put the hub's five campaign names in Railway (section A), then redeploy.
3. Owners type their campaign names in Connections (section B), then press **Test the connection**.
4. Test: log in with a real number (the code arrives), then send yourself an inquiry from a test owner's website (the
   alert arrives).
5. If a message doesn't arrive, Admin → Logs shows AiSensy's own reason: wrong campaign name, template not approved, or a
   low wallet balance.
