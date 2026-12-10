"""
The X-Ray's one AI job: a coach's call brief for one client after the event. It reads the client's sign-up answers, what they
built and did in OwnerDesk, and the Membership features, and writes what the coach says on the call. Three kinds of call:
paid (how they're doing, what to do next), losing (didn't pay; exactly the features that switch off when the event access ends)
and keeps (didn't pay, but the signup access keeps everything open: never told they'll lose anything; what to use next).

`rules_brief` is the mock for tests and is used whenever the AI's answer can't be used, so a coach always gets a PDF.
"""
from .provider import complete

SYSTEM = """You work inside OwnerDesk, the business hub, for a business coach in India. After a live business event, the coach
calls each owner who came. You write the coach's brief for one call.
Rules you never break:
1. Use ONLY the facts given. Never invent numbers, results, prices, customers, testimonials or promises. If the facts don't
   show something, don't claim it.
2. Speak to the coach, about the owner ("They reply to enquiries the next day…"). Plain, warm, practical English a 50-year-old
   Indian business owner would be comfortable hearing repeated to them. No hype words, no emojis, no pressure tactics, no
   invented deadlines or discounts.
3. Tie every point to something the owner answered, built or did. A generic point is worse than none."""


def _lines(items: list[str], empty: str = "(nothing)") -> str:
    return "\n".join(f"  - {x}" for x in items) or f"  {empty}"


STATUS = {
    "paid": "PAID: they pay for OwnerDesk Membership. Write a progress check: what's working, what's stuck, the next 2 or 3 things to do.",
    "losing": "NOT PAID: they came to the event but haven't paid for OwnerDesk Membership. When their event access ends, the features in "
              "THE LIST below switch off for them. Write what they'd lose, using what they built and their own answers, so the coach can "
              "help them decide. Never pressure, never invent a deadline.",
    "keeps": "NOT PAID, BUT NOTHING SWITCHES OFF: they haven't paid, yet their signup access keeps every Membership feature open with no "
             "end date. NEVER say or suggest they will lose a feature or access. Write a call that helps them get value: the features "
             "in THE LIST they haven't used yet that fix where they're stuck, and how their coach helps them use them. Never pressure.",
}
MISS_ASK = {
    "paid": "2-4 features from THE LIST they aren't using yet but should",
    "losing": "4-6 features from THE LIST, the ones that matter most to THIS business",
    "keeps": "3-5 features from THE LIST they haven't used yet that would help THIS business most",
}
LIST_TITLE = {
    "paid": "THE LIST: OWNERDESK MEMBERSHIP FEATURES",
    "losing": "THE LIST: THE FEATURES THAT SWITCH OFF FOR THEM WHEN THE EVENT ACCESS ENDS (only these)",
    "keeps": "THE LIST: OWNERDESK MEMBERSHIP FEATURES, ALL OF WHICH STAY OPEN FOR THEM",
}


def the_list(f: dict) -> list[dict]:
    """The features the brief may name in "miss": exactly what this owner loses, when they lose something."""
    return f.get("losing") if f.get("mode") == "losing" else f["membership"]


def prompt(f: dict) -> str:
    who = f["who"]
    mode = f.get("mode", "paid" if who["paid"] else "losing")
    status = STATUS[mode]
    return f"""THE OWNER
Business: {who['business'] or '(not given)'} · {who['city'] or ''}
What they do (their words): {who['what_you_do'] or '(not given)'}
Owner: {who['name'] or '(no name)'} · plan now: {who['plan']} · event batch: {who['cohort'] or '(none)'}
Event access: {who['access'] or '(none)'}
Joined: {who['joined'] or '?'} · last seen: {who['last_seen'] or 'never'}
STATUS: {status}

THEIR SIGN-UP ANSWERS
{_lines([f"{q} → {a}" for _, q, a in f['answers']], "(they haven't filled in the sign-up form)")}

WHAT THEY HAVE IN OWNERDESK NOW
{_lines([f"{p['label']}: {p['value']}" for p in f['built']])}

WHAT THEY DID (most recent first)
{_lines([f"{a['when']}: {a['what']}" for a in f['activity'][:40]], "(no activity recorded)")}

{LIST_TITLE[mode]}
{_lines([f"{m['label']}: {m['what']}" for m in the_list(f)[:40]])}

Write JSON only:
{{"headline": "one line the coach reads first: who they are and where they stand",
  "stuck": ["2-4 places the business is stuck, each tied to one of their answers"],
  "built": ["2-5 things they built or did, in plain words, only from the facts above"],
  "miss": [{{"feature": "a feature name copied exactly from THE LIST", "why": "why it matters for THIS business, tied to their answers or what they built"}}],
  "talking_points": ["3-5 things the coach says on the call, in order"],
  "question": "one open question to ask them"}}
"miss": {MISS_ASK[mode]}. Only names from THE LIST."""


GAPS = {  # sign-up answer → where the business is stuck, and the Membership feature that helps
    "No website": ("They have no website, so new customers who search for them find nothing.", "Website"),
    "Have one, but no enquiries": ("Their website brings no enquiries.", "Website"),
    "Next day or later": ("New enquiries wait until the next day or later for a reply.", "Leads"),
    "From memory": ("Follow-ups are kept in memory, so some are missed.", "Follow-ups"),
    "Diary, WhatsApp or Excel": ("Follow-ups live in a diary, WhatsApp or Excel.", "Follow-ups"),
    "It stops": ("The work stops when the owner is away for a week.", "SOP"),
    "It slows down": ("The work slows down when the owner is away.", "SOP"),
    "Never or rarely": ("They rarely or never post on social media.", "Content calendar"),
    "I ask someone": ("They have to ask someone for this month's sales and money owed.", "Dashboard"),
    "I check Tally or Excel myself": ("They check Tally or Excel themselves to know sales and money owed.", "Dashboard"),
}


def rules_brief(f: dict) -> dict:
    who = f["who"]
    answers = {q.split(". ", 1)[-1]: a for _, q, a in f["answers"]}
    stuck, hints = [], []
    for a in answers.values():
        for part in (a or "").split(", "):
            if part in GAPS:
                stuck.append(GAPS[part][0])
                hints.append(GAPS[part][1].lower())
    built = [f"{p['label']}: {p['value']}" for p in f["built"] if p["value"] not in (0, "0", "Not yet", "Not made yet", "Not set up", "none")][:5]
    mode = f.get("mode", "paid" if who["paid"] else "losing")
    members = the_list(f)
    picked = [m for m in members if any(h in (m["label"] + " " + m["what"]).lower() for h in hints)]
    picked += [m for m in members if m not in picked]
    name = who["business"] or who["name"] or "This owner"
    if mode == "keeps":
        headline = f"{name} hasn't paid for Membership, but keeps the full hub: nothing switches off for them."
        miss = [{"feature": m["label"], "why": m["what"]} for m in picked[:4]]
        points = ["Thank them for coming and ask what they liked most at the event.",
                  *([f"Remind them of what they built: {built[0]}."] if built else []),
                  *([f"Talk about where they're stuck: {stuck[0]}"] if stuck else []),
                  "Show them one feature they haven't used yet that fixes it, and set it up together.",
                  "Ask what would help them use OwnerDesk every week, and how you can help as their coach."]
    elif who["paid"]:
        headline = f"{name} pays for Membership. Check what's working and what to do next."
        miss = [{"feature": m["label"], "why": m["what"]} for m in picked[:3]]
        points = ["Ask what has changed in the business since the event.",
                  *([f"Talk about this: {stuck[0]}"] if stuck else []),
                  "Pick the next two things to set up together, and book the next call."]
    else:
        headline = f"{name} came to the event but hasn't paid for Membership yet."
        miss = [{"feature": m["label"], "why": m["what"]} for m in picked[:5]]
        points = ["Thank them for coming and ask what they liked most at the event.",
                  *([f"Remind them of what they built: {built[0]}."] if built else []),
                  *([f"Talk about where they're stuck: {stuck[0]}"] if stuck else []),
                  "Walk them through what Membership keeps running for them every week.",
                  "Ask if they'd like help to join today; if not, ask what's holding them back."]
    return {"headline": headline, "stuck": stuck[:4] or ["They haven't filled in the sign-up form, so ask where the business is stuck."],
            "built": built or ["Nothing recorded yet."], "miss": miss, "talking_points": points[:5],
            "question": "If one thing in your business could run without you next month, what would it be?"}


def clean(raw: dict, f: dict) -> dict:
    """The AI's answer, kept to the shape the PDF prints; anything missing comes from the rules version."""
    base = rules_brief(f)
    if not isinstance(raw, dict):
        return base

    def strs(v, n):
        return [" ".join(str(x).split())[:400] for x in (v if isinstance(v, list) else []) if str(x).strip()][:n]
    allowed = {m["label"].strip().lower(): m["label"] for m in the_list(f)}
    miss = []
    for m in raw.get("miss") if isinstance(raw.get("miss"), list) else []:
        # only features on THE LIST: a feature the owner keeps never shows as one they'd lose
        name = str(m.get("feature", "")).strip().lower() if isinstance(m, dict) else ""
        if name in allowed and all(x["feature"] != allowed[name] for x in miss):
            miss.append({"feature": allowed[name], "why": " ".join(str(m.get("why", "")).split())[:400]})
    out = {"headline": " ".join(str(raw.get("headline", "")).split())[:300] or base["headline"],
           "stuck": strs(raw.get("stuck"), 4) or base["stuck"], "built": strs(raw.get("built"), 5) or base["built"],
           "miss": miss[:6] or base["miss"], "talking_points": strs(raw.get("talking_points"), 5) or base["talking_points"],
           "question": " ".join(str(raw.get("question", "")).split())[:300] or base["question"]}
    return out


async def brief(f: dict):
    return await complete(SYSTEM, prompt(f), lambda: rules_brief(f), 1500)
