"""
The coach's view of a client after the event: what they did (activity) and the X-Ray, a PDF brief for the coach's call.

activity(owner)   what the owner did in OwnerDesk, newest first, read from what the hub already records (events, AI runs, the
                  sign-up form, the event pack, templates used, logins); nothing new is asked of the owner
facts(owner)      everything the X-Ray stands on: who they are, paid or not, sign-up answers, what they have, activity, the
                  Membership features (what a member has that a free account doesn't), and the mode:
                  paid · losing (hasn't paid; features close when the event access ends: exactly which ones) ·
                  keeps (hasn't paid, but the signup access keeps every Membership feature open with no end date)
make(owner, by)   the AI call brief (ai/xray_tasks.py), kept in `xrays` so the PDF and the batch zip reuse it; the coach can
                  make a new one. If the AI fails, the rules version is used, so there is always a PDF.
pdf(f, brief)     the A4 PDF

xrays {_id: owner id, brief, source ai|rules, at, by, by_name, cost_inr}
The AI cost is the OwnerDesk team's (it is recorded here), never the owner's AI runs.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from io import BytesIO

from . import plans
from .ai import xray_tasks
from .ai.provider import AIError, Usage, cost_inr
from .db import IST, db, now

log = logging.getLogger("xray")

KEEP = timedelta(hours=24)        # a brief younger than this is reused by the PDF and the batch zip
ZIP_MAX = 100                     # clients in one batch download
AI_AT_ONCE = 6                    # X-Rays written at the same time for a batch

# event type → what the coach reads. Types not listed are left out (payment internals, webhooks, the customer's own messages).
EVENT_LABELS = {
    "login": "Logged in",
    "lead": "A new lead came in",
    "lead_won": "Won a deal",
    "quote": "Made a quotation",
    "invoice": "Made an invoice",
    "due_paid": "Marked money owed as paid",
    "week_planned": "Planned the week",
    "week_checkin": "Did the Friday check-in",
    "task_done": "Finished a task",
    "task_created": "Added a task",
    "website_read": "Read their website into OwnerDesk",
    "voice_onboarding": "Set up OwnerDesk with a voice note",
    "site_published": "Published their website",
    "lead_magnet_live": "Put a lead magnet live",
    "team_invite": "Invited a team member",
    "team_join": "A team member joined",
    "win_back_on": "Switched on Win-Back",
    "win_back": "Sent a Win-Back message",
    "approval_sent": "Sent a message prepared by OwnerDesk",
    "upgrade_click": "Looked at upgrading",
    "payment_paid": "Paid",
    "tenders_searched": "Searched for tenders",
    "template_sop_written": "Got an SOP written from a template",
    "office_run": "Ran the AI office",
}

# AI run kind → what the coach reads
RUN_LABELS = {
    "site": "website", "site_prompt": "website change", "brand": "brand message", "brand_kit": "brand kit", "posts": "social posts",
    "social_week": "a week of social posts", "calendar": "content calendar", "reply": "a reply to a customer", "polish": "English polishing",
    "lead_ideas": "ways to get more leads", "lead_magnet": "lead magnet", "magnet_build": "lead magnet", "magnet_ideas": "lead magnet ideas",
    "offer_ladder": "offer ladder", "proposal": "a proposal", "quote": "a quotation", "followup": "a follow-up", "sop_map": "SOPs",
    "week": "the week's plan", "read_website": "reading their website", "voice_note": "a voice note", "brochure": "a brochure",
    "competitor_read": "a competitor", "competitor_summary": "competitors", "win_back": "Win-Back", "lead_brief": "a lead brief",
    "deal_fill": "a deal", "call_score": "a sales call", "call_review": "a sales call", "gym": "sales practice", "gym_score": "sales practice",
    "compliance_explain": "compliance", "reputation_reply": "a review reply", "research_content": "research", "pipeline": "the pipeline",
}


def _ist(at) -> datetime | None:
    if not isinstance(at, datetime):
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(IST)


def _when(at) -> str:
    t = _ist(at)
    return t.strftime("%d %b %Y, %I:%M %p") if t else ""


async def activity(owner: dict, limit: int = 200) -> list[dict]:
    """What the owner did, newest first: [{at (ISO), when, what, kind}]."""
    ws = owner["_id"]
    d = db()
    items: list[tuple[datetime, str, str]] = []

    def add(at, what, kind):
        t = _ist(at)
        if t:
            items.append((t, what, kind))

    if owner.get("created_at"):
        add(owner["created_at"], "Made their OwnerDesk account", "account")
    async for e in d.events.find({"user_id": ws, "type": {"$in": list(EVENT_LABELS)}}).sort("at", -1).limit(limit):
        what = EVENT_LABELS[e["type"]]
        src = (e.get("meta") or {}).get("source")
        if e["type"] == "lead" and src:
            what += f" (from {str(src).replace('_', ' ')})"
        add(e.get("at"), what, e["type"])
    async for r in d.runs.find({"user_id": ws, "status": "done"}).sort("created_at", -1).limit(limit):
        add(r.get("created_at"), f"Used AI: {RUN_LABELS.get(r.get('kind'), str(r.get('kind', 'a task')).replace('_', ' '))}", "ai")
    form = await d.signup_forms.find_one({"_id": ws}, {"at": 1})
    if form:
        add(form.get("at"), "Filled in the sign-up form", "signup_form")
    async for p in d.event_runs.find({"user_id": ws}, {"saved_at": 1, "created_at": 1, "cohort": 1}):
        add(p.get("saved_at") or p.get("created_at"), f"Built their event pack{' at ' + p['cohort'] if p.get('cohort') else ''}", "event_pack")
    async for u in d.template_uses.find({"ws": ws, "by": ws}).sort("at", -1).limit(50):
        add(u.get("at"), f"Used an industry template: {u.get('feature', '').replace('_', ' ')}", "template")
    items.sort(key=lambda x: x[0], reverse=True)
    return [{"at": t.isoformat(), "when": t.strftime("%d %b %Y, %I:%M %p"), "what": w, "kind": k} for t, w, k in items[:limit]]


MEMBER = {"phone": "", "sub": {"status": "active"}}


def _menu_features(keep) -> list[dict]:
    out = []
    for k, m in sorted(plans.META.items(), key=lambda kv: kv[1].get("order", 0)):
        if m.get("show", True) and m.get("path") and plans.has(MEMBER, k) and keep(k):
            out.append({"key": k, "label": m["label"], "what": m["what"], "engine": m.get("engine", "more")})
    return out


def membership_features() -> list[dict]:
    """The menu features a Membership member has and a free account doesn't (the admin's live settings)."""
    free = {"phone": ""}
    return _menu_features(lambda k: not plans.has(free, k))


def after_event(owner: dict) -> dict:
    """The owner as they'll be once every trial (the event's included) has ended: what they keep without paying.
    The signup access (the full hub, the 3-Day pages or the L0 starter) has no end date, so it stays."""
    return {**owner, "trial": None, "phone": ""}


def losing(owner: dict) -> list[dict]:
    """The Membership features this owner won't have once the event's access ends, unless they pay."""
    later = after_event(owner)
    return _menu_features(lambda k: not plans.has(later, k))


def mode_of(owner: dict) -> str:
    """paid: a paying member · losing: hasn't paid and features close when the event access ends ·
    keeps: hasn't paid, but their signup access keeps every Membership feature open with no end date."""
    if plans.is_paid(owner):
        return "paid"
    return "losing" if losing(owner) else "keeps"


def access_line(owner: dict) -> str:
    if plans.is_paid(owner):
        return "Membership (paid)"
    t = owner.get("trial") or {}
    until = t.get("until")
    if t.get("reason") == "event" and isinstance(until, datetime):
        if plans.open_ended(until):
            return "Event access, open until the team closes it"
        ended = (until if until.tzinfo else until.replace(tzinfo=timezone.utc)) <= now()
        line = f"Event access {'ended' if ended else 'open until'} {_when(until)}"
        w = owner.get("welcome") or {}
        if w.get("on"):
            line += "; then " + {"threeday": "the 3-Day pages only", "starter": "the starter pages only"}.get(w.get("only"), "the full hub, no end date")
        return line
    w = owner.get("welcome") or {}
    if w.get("on"):
        return {"threeday": "Signup access: the 3-Day pages only, no end date", "starter": "Signup access: the starter pages only, no end date"}.get(
            w.get("only"), "Signup access: the full hub, no end date")
    return "Free"


async def facts(owner: dict) -> dict:
    from .routers import coach, signup_form as sf
    s = await coach.summary(owner)
    form = await sf.answers_of(owner["_id"])
    coaches = [c["name"] for c in await _coaches(owner)]
    built = await coach.progress(owner) + [
        {"label": "Knowledge Hub filled", "value": f"{s['knowledge_percent']}%"},
        {"label": "Compliance dates in their calendar", "value": await db().compliance_items.count_documents({"owner_id": owner["_id"]})},
        {"label": "Industry templates used", "value": s["templates_used"]},
    ]
    mode = mode_of(owner)
    return {"who": {"id": owner["_id"], "name": s["name"], "phone": s["phone"], "business": s["business"], "city": s["city"],
                    "what_you_do": s["what_you_do"], "plan": s["plan"], "cohort": s["cohort"], "paid": mode == "paid",
                    "access": access_line(owner), "joined": _when(owner.get("created_at")), "last_seen": _when(owner.get("last_seen_at")),
                    "coaches": coaches},
            "mode": mode, "answers": sf.rows(form["answers"]) if form else [], "answered_at": _when(form.get("at")) if form else "",
            "built": built, "activity": await activity(owner, 60), "membership": membership_features(),
            "losing": losing(owner) if mode == "losing" else []}


async def _coaches(owner: dict) -> list[dict]:
    from . import backoffice as bo
    return await bo.coaches_of(owner)


async def make(owner: dict, by: dict) -> dict:
    """A new X-Ray brief for this owner, written by the AI (the rules version if the AI fails), and kept."""
    f = await facts(owner)
    source, usage = "ai", Usage()
    try:
        raw, usage = await xray_tasks.brief(f)
        brief = xray_tasks.clean(raw, f)
    except AIError as e:
        log.warning("X-Ray for %s: AI failed, rules used: %s", owner["_id"], e)
        from .services import note_ai_failure
        await note_ai_failure("X-Ray", e)
        brief, source = xray_tasks.rules_brief(f), "rules"
    from .ai.provider import live
    if not live():
        source = "rules"   # the test writer (AI_PROVIDER=mock) returns the rules version
    doc = {"_id": owner["_id"], "brief": brief, "source": source, "at": now(), "by": by["_id"],
           "by_name": by.get("name") or by.get("phone", ""), "paid": f["who"]["paid"], "mode": f["mode"], "cost_inr": cost_inr(usage)}
    await db().xrays.replace_one({"_id": owner["_id"]}, doc, upsert=True)
    return {**doc, "facts": f}


async def latest(owner: dict, by: dict, fresh: bool = False) -> dict:
    """The kept brief if it is recent and what the owner would lose hasn't changed since (they paid, stopped paying, or their
    access changed); else a new one."""
    doc = None if fresh else await db().xrays.find_one({"_id": owner["_id"]})
    at = _ist(doc.get("at")) if doc else None
    if doc and at and at > now() - KEEP and doc.get("mode") == mode_of(owner):
        return {**doc, "facts": await facts(owner)}
    return await make(owner, by)


async def many(owners: list[dict], by: dict) -> list[dict]:
    gate = asyncio.Semaphore(AI_AT_ONCE)

    async def one(o):
        async with gate:
            return await latest(o, by)
    return await asyncio.gather(*(one(o) for o in owners))


def view(doc: dict) -> dict:
    return {"brief": doc["brief"], "source": doc["source"], "at": _ist(doc["at"]).isoformat(), "by": doc.get("by_name", ""),
            "paid": doc["facts"]["who"]["paid"], "mode": doc["facts"]["mode"], "access": doc["facts"]["who"]["access"]}


def filename(f: dict) -> str:
    import re
    name = re.sub(r"[^A-Za-z0-9]+", "-", f["who"]["business"] or f["who"]["name"] or "owner").strip("-")[:50] or "owner"
    return f"X-Ray-{name}-{f['who']['phone'][-4:]}.pdf"


# ───────────────────────── the PDF ─────────────────────────
TAG = {"paid": "PAID — progress check", "losing": "NOT PAID — call to help them decide",
       "keeps": "NOT PAID — nothing switches off for them"}
MISS_HEADING = {"paid": "Membership features to use next", "losing": "What they'd lose without Membership",
                "keeps": "Features they have and haven't used yet"}
def pdf(f: dict, doc: dict) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    b, who = doc["brief"], f["who"]
    buf = BytesIO()
    title = f"X-Ray — {who['business'] or who['name'] or 'Business owner'}"
    pdoc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                             title=title, author="OwnerDesk")
    ink, muted, line = HexColor("#1d1d1b"), HexColor("#6b6b66"), HexColor("#dedcd4")
    accent = {"paid": HexColor("#2f6f4f"), "losing": HexColor("#b4532a"), "keeps": HexColor("#8a6d1d")}[f["mode"]]
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=ink, spaceAfter=3)
    sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=9.5, leading=13, textColor=muted)
    tag = ParagraphStyle("tag", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=accent, spaceBefore=6)
    lead = ParagraphStyle("lead", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=ink, spaceBefore=8, spaceAfter=4)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=ink, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=ink)
    small = ParagraphStyle("small", fontName="Helvetica", fontSize=9, leading=12, textColor=muted)
    bold = ParagraphStyle("bold", fontName="Helvetica-Bold", fontSize=10, leading=13.5, textColor=ink)

    def p(text, style=body):
        return Paragraph(escape(str(text)), style)

    def bullets(items):
        return [Paragraph("• " + escape(str(x)), body) for x in items]

    def table(rows, widths):
        t = Table(rows, colWidths=widths)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    contact = " · ".join(x for x in (who["name"], who["phone"], who["city"]) if x)
    story = [p(title, h1), p(contact, sub),
             p(" · ".join(x for x in (f"Plan: {who['plan']}", f"Batch: {who['cohort']}" if who["cohort"] else "",
                                       f"Coach: {', '.join(who['coaches'])}" if who["coaches"] else "") if x), sub),
             p(TAG[f["mode"]] + f" · {who['access']}", tag),
             p(b["headline"], lead)]

    story += [p("Where they're stuck", h2), *bullets(b["stuck"])]
    story += [p("What they built and did", h2), *bullets(b["built"])]
    if b["miss"]:
        story.append(p(MISS_HEADING[f["mode"]], h2))
        story.append(table([[p(m["feature"], bold), p(m["why"])] for m in b["miss"]], [52 * mm, 122 * mm]))
    story += [p("On the call", h2)]
    story += [Paragraph(f"{i}. " + escape(t), body) for i, t in enumerate(b["talking_points"], 1)]
    story += [Spacer(1, 4), p(f"Ask: {b['question']}", bold)]

    story += [p("In OwnerDesk now", h2), table([[p(x["label"], small), p(x["value"], bold)] for x in f["built"]], [110 * mm, 64 * mm])]
    if f["answers"]:
        story += [p(f"Their sign-up answers ({f['answered_at']})", h2),
                  table([[p(q, small), p(a, bold)] for _, q, a in f["answers"]], [104 * mm, 70 * mm])]
    else:
        story += [p("Their sign-up answers", h2), p("They haven't filled in the sign-up form.", small)]
    acts = f["activity"][:40]
    story += [p("Activity (most recent first)", h2),
              table([[p(a["when"], small), p(a["what"])] for a in acts], [44 * mm, 130 * mm]) if acts else p("Nothing recorded yet.", small)]
    story += [Spacer(1, 10),
              KeepTogether([p(f"Made {_when(doc['at'])} for {doc.get('by_name') or 'the coach'} · "
                              f"{'written by AI from the facts above' if doc['source'] == 'ai' else 'written by rules from the facts above'}. "
                              "For the coach and the OwnerDesk team only.", small)])]
    pdoc.build(story)
    return buf.getvalue()


def zip_of(files: list[tuple[str, bytes]]) -> bytes:
    import zipfile
    buf = BytesIO()
    seen: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            n = seen.get(name, 0)
            seen[name] = n + 1
            z.writestr(name if not n else name.replace(".pdf", f"-{n + 1}.pdf"), data)
    return buf.getvalue()
