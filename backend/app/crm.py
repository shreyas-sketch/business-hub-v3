"""
CRM, pipeline and opportunities (v2.3, Conversion engine) — the data side. The pages are in routers/crm.py.

The model is built on what the hub already has, so there is never a second copy of a deal:

leads            = the opportunities (deals). Their existing fields stay as they are (status new|contacted|won|lost,
                   `stage` = the Football Field stage, value, source, message, proposal, crm …). v2.3 adds:
                   pstage (the business's own pipeline stage id), contact_id, expected_close "YYYY-MM-DD",
                   follow_up_on "YYYY-MM-DD", follow_up_note, assignee_id, lost_reason.
                   Moving a deal to a pipeline stage also sets `stage` to that stage's Football Field stage, so the
                   Dashboard, the funnel leak finder, Employz.ai sync and every report keep working unchanged.
contacts         {_id, ws, name, phone ("+91…" or None), email (lower-case or None), company, company_id, source, tags [],
                  notes, follow_up_on, follow_up_note, assignee_id, created_at, updated_at, last_activity_at}
                  One per person per business, matched by phone first, then email. Every new lead from any channel
                  (website form, guide, lead magnet download, email, pasted WhatsApp — all go through public.save_lead)
                  creates or updates its contact; leads made elsewhere (the Growth WhatsApp AI, older data) are picked up
                  the next time the CRM or the pipeline is opened. A customer (desk.py `customers`) is the same person
                  when the phone matches — shown on the contact, not copied.
companies        {_id, ws, name, name_key (lower-case), website, notes, created_at}
crm_activities   {_id, ws, contact_id, lead_id, kind call|meeting|note|created|stage|won|lost|reopened|followup|quote|invoice,
                  text, at, by, by_name}
pipelines        {_id: ws, answers {...}, stages [{id, name, ff, hint}], lost_reasons [..], built_by ai|rules, built_at, updated_at}
                  ONE pipeline per business. Until the owner builds it, the board shows the 5 Football Field stages.

Follow-up reminders: setting a follow-up date on a contact or a deal schedules one agent job ("crm_followup") for 10:00
India time that day. A date of today (or earlier) runs about a minute after it's saved, so an owner sees it arrive while
they're still in the hub (at a live event too), though never before 08:00. It leaves a notice in the hub and sends the
same line to the owner's WhatsApp from the hub's number (the follow-up template AISENSY_FOLLOWUP_CAMPAIGN, or until that is
set the owner-alert template; owner_alert.py). Reminders of one
owner that fall due within a few minutes of each other go as ONE message ("follow up today with 5 enquiries…"), so a
room adding five deals each gets five reminders in one WhatsApp, not five. No customer is ever messaged by it. The
in-hub list of follow-ups due is always there too.
"""
import logging
import re
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from .ai.crm_tasks import FF, FF_LABEL
from .db import IST, db, now
from .security import normalise_phone
from .services import new_id, notify

logger = logging.getLogger("crm")

DEFAULT_HINTS = {"identification": "Who they are, and what they need.", "logic": "The reason they'd buy.",
                 "pain": "What it costs them to wait.", "vision": "Their life with your solution.", "close": "Ask for the order."}
OPEN = ("new", "contacted")
SOURCE_LABEL = {"website": "Website", "guide": "Free guide", "lead_magnet": "Lead magnet", "whatsapp": "WhatsApp", "email": "Email",
                "manual": "Added by hand", "import": "Imported", "phone": "Phone", "walk_in": "Walk-in", "referral": "Referral",
                "marketplace": "IndiaMART / Justdial", "social": "Instagram / Facebook", "exhibition": "Exhibition", "other": "Other",
                "customer": "Customer list", "event": "Event", "card": "Card / QR", "qr": "Card / QR", "gateway": "Payment",
                "employz": "Employz.ai", "prospecting": "Find new customers"}
TAG_RE = re.compile(r"[^\w\s&+-]", re.UNICODE)


# ───────────────────────── small helpers ─────────────────────────
def norm_phone(raw) -> str | None:
    s = str(raw or "").strip()[:24]
    if not s:
        return None
    try:
        return normalise_phone(s)
    except HTTPException:
        return None


def norm_email(raw) -> str | None:
    s = str(raw or "").strip().lower()[:254]
    return s if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", s) else None


def clean_tags(tags) -> list[str]:
    out = []
    for t in (tags or [])[:20]:
        t = TAG_RE.sub("", str(t or "")).strip()[:30]
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    return out


def today_ist() -> date:
    return now().astimezone(IST).date()


def iso_day(raw) -> str | None:
    """'2026-11-03' (or a datetime) → '2026-11-03'; anything else → None."""
    if isinstance(raw, datetime):
        return raw.astimezone(IST).date().isoformat()
    s = str(raw or "").strip()[:10]
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def day_text(day_iso: str | None) -> str:
    """'2026-11-03' → '3 Nov'."""
    try:
        d = date.fromisoformat(str(day_iso)[:10])
    except ValueError:
        return str(day_iso or "")
    return f"{d.day} {d.strftime('%b')}"


def business_kind(b: dict) -> str:
    """The kind of business, for the pipeline's suggestions: a factory that packs food is a manufacturer, not a restaurant."""
    from .ai.kit_tasks import business_type
    text = f"{b.get('industry', '')} {' '.join(o.get('name', '') for o in b.get('offers') or [])}".lower()
    if any(w in text for w in ("manufactur", "factory", "packaging", "corrugated", "boxes", "fabricat", "machining", "moulding", "molding")):
        return "manufacturing"
    return business_type(b) if b else "services"


def _aware(dt):
    return dt if not isinstance(dt, datetime) or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt) -> str | None:
    return _aware(dt).isoformat() if isinstance(dt, datetime) else None


# ───────────────────────── pipeline ─────────────────────────
def field_stages() -> list[dict]:
    """The 5 Football Field stages as a pipeline: what the board shows before the owner builds their own."""
    return [{"id": ff, "name": FF_LABEL[ff], "ff": ff, "hint": DEFAULT_HINTS[ff]} for ff in FF]


async def pipeline_of(ws: str) -> dict | None:
    return await db().pipelines.find_one({"_id": ws})


async def stages_of(ws: str) -> list[dict]:
    p = await pipeline_of(ws)
    return (p or {}).get("stages") or field_stages()


def stage_id(name: str, taken: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "stage"
    sid, n = base, 2
    while sid in taken:
        sid, n = f"{base}-{n}", n + 1
    taken.add(sid)
    return sid


def pstage_of(lead: dict, stages: list[dict]) -> str:
    """The pipeline stage a deal is in: its own, while that stage still exists and matches its Football Field stage (a move
    made elsewhere — the old Leads page, Employz.ai — changes `stage` only); otherwise the first stage on that field stage."""
    ff = lead.get("stage") if lead.get("stage") in FF else "identification"
    own = lead.get("pstage")
    if own and any(s["id"] == own and s["ff"] == ff for s in stages):
        return own
    for s in stages:
        if s["ff"] == ff:
            return s["id"]
    # no stage on that part of the field: the nearest one before it, else the first
    before = [s for s in stages if FF.index(s["ff"]) <= FF.index(ff)]
    return (before[-1] if before else stages[0])["id"]


# ───────────────────────── contacts ─────────────────────────
async def company_for(ws: str, name: str) -> str | None:
    name = str(name or "").strip()[:120]
    if len(name) < 2:
        return None
    key = name.lower()
    c = await db().companies.find_one({"ws": ws, "name_key": key}, {"_id": 1})
    if c:
        return c["_id"]
    doc = {"_id": new_id(), "ws": ws, "name": name, "name_key": key, "website": "", "notes": "", "created_at": now()}
    try:
        await db().companies.insert_one(doc)
        return doc["_id"]
    except DuplicateKeyError:
        c = await db().companies.find_one({"ws": ws, "name_key": key}, {"_id": 1})
        return c["_id"] if c else None


async def find_contact(ws: str, phone: str | None, email: str | None) -> dict | None:
    if phone:
        c = await db().contacts.find_one({"ws": ws, "phone": phone})
        if c:
            return c
    if email:
        return await db().contacts.find_one({"ws": ws, "email": email})
    return None


async def upsert_contact(ws: str, name: str, phone=None, email=None, company: str = "", source: str = "", tags=None,
                         notes: str = "") -> dict | None:
    """The contact for this phone (or email): created when new; when it exists, only empty fields are filled in (an owner's
    own edits are never overwritten). Returns None when there is neither a phone nor an email to know the person by."""
    phone, email = norm_phone(phone), norm_email(email)
    if not phone and not email:
        return None
    name = str(name or "").strip()[:80]
    for _ in range(2):
        existing = await find_contact(ws, phone, email)
        if existing:
            fill = {}
            if name and (not existing.get("name") or existing.get("name") in ("Customer", "WhatsApp customer")):
                fill["name"] = name
            if phone and not existing.get("phone"):
                fill["phone"] = phone
            if email and not existing.get("email"):
                fill["email"] = email
            if company and not existing.get("company"):
                fill["company"], fill["company_id"] = company.strip()[:120], await company_for(ws, company)
            if fill:
                fill["updated_at"] = now()
                await db().contacts.update_one({"_id": existing["_id"]}, {"$set": fill})
                existing.update(fill)
            return existing
        doc = {"_id": new_id(), "ws": ws, "name": name or "Customer", "phone": phone, "email": email,
               "company": (company or "").strip()[:120], "company_id": await company_for(ws, company) if company else None,
               "source": (source or "manual")[:30], "tags": clean_tags(tags), "notes": (notes or "")[:2000], "follow_up_on": None,
               "follow_up_note": "", "assignee_id": None, "created_at": now(), "updated_at": now(), "last_activity_at": now()}
        try:
            await db().contacts.insert_one(doc)
            return doc
        except DuplicateKeyError:
            continue   # made by a parallel request a moment ago: use that one
    return await find_contact(ws, phone, email)


async def add_activity(ws: str, contact_id: str | None, lead_id: str | None, kind: str, text: str, by: str | None = None,
              by_name: str = "", at: datetime | None = None) -> dict:
    doc = {"_id": new_id(), "ws": ws, "contact_id": contact_id, "lead_id": lead_id, "kind": kind, "text": (text or "")[:2000],
           "at": at or now(), "by": by, "by_name": (by_name or "")[:80]}
    await db().crm_activities.insert_one(doc)
    if contact_id:
        await db().contacts.update_one({"_id": contact_id}, {"$set": {"last_activity_at": doc["at"]}})
    return doc


async def on_new_lead(ws: str, lead: dict) -> None:
    """Every new lead: its contact (created or matched), the first pipeline stage, and a line in the contact's history.
    Never raises: a lead must always be saved and alerted, whatever happens here."""
    try:
        contact = await upsert_contact(ws, lead.get("name", ""), lead.get("phone"), lead.get("email"), lead.get("company", ""),
                                       lead.get("source", ""))
        stages = await stages_of(ws)
        patch = {"pstage": pstage_of(lead, stages)}
        if contact:
            patch["contact_id"] = contact["_id"]
        await db().leads.update_one({"_id": lead["_id"]}, {"$set": patch})
        lead.update(patch)
        src = SOURCE_LABEL.get(lead.get("source", ""), (lead.get("source") or "a new channel").replace("_", " "))
        if contact:
            await add_activity(ws, contact["_id"], lead["_id"], "created", f"New inquiry from {src}" + (f": {lead['message'][:200]}" if lead.get("message") else ""),
                      at=lead.get("created_at"))
    except Exception:  # noqa: BLE001
        logger.exception("CRM could not file lead %s", lead.get("_id"))


async def backfill(ws: str, limit: int = 300) -> int:
    """Leads made before v2.3 or outside save_lead get their contact the next time the CRM is opened."""
    n = 0
    async for lead in db().leads.find({"owner_id": ws, "contact_id": {"$exists": False}}).sort("created_at", 1).limit(limit):
        contact = await upsert_contact(ws, lead.get("name", ""), lead.get("phone"), lead.get("email"), "", lead.get("source", ""))
        await db().leads.update_one({"_id": lead["_id"]}, {"$set": {"contact_id": contact["_id"] if contact else None}})
        if contact:
            n += 1
            if not await db().crm_activities.find_one({"lead_id": lead["_id"], "kind": "created"}, {"_id": 1}):
                src = SOURCE_LABEL.get(lead.get("source", ""), (lead.get("source") or "").replace("_", " ") or "an inquiry")
                await add_activity(ws, contact["_id"], lead["_id"], "created", f"New inquiry from {src}", at=lead.get("created_at"))
    return n


async def on_lead_patched(ws: str, before: dict, patch: dict, by: str | None, by_name: str = "") -> None:
    """A deal moved or was decided on another page (the Leads page, a quotation): one line in the contact's history."""
    try:
        cid = before.get("contact_id")
        if not cid:
            return
        name = before.get("name") or "Deal"
        if patch.get("status") and patch["status"] != before.get("status"):
            word = {"won": "won", "lost": "lost", "contacted": "contacted", "new": "reopened"}.get(patch["status"], patch["status"])
            await add_activity(ws, cid, before["_id"], patch["status"] if patch["status"] in ("won", "lost") else "stage",
                      f"{name} marked {word}", by, by_name)
        elif patch.get("stage") and patch["stage"] != before.get("stage"):
            await add_activity(ws, cid, before["_id"], "stage", f"{name} moved to {FF_LABEL.get(patch['stage'], patch['stage'])}", by, by_name)
    except Exception:  # noqa: BLE001
        logger.exception("CRM history line failed for lead %s", before.get("_id"))


# ───────────────────────── follow-up reminders ─────────────────────────
def _remind_at(day_iso: str) -> datetime:
    d = date.fromisoformat(day_iso)
    return datetime(d.year, d.month, d.day, 10, 0, tzinfo=IST).astimezone(timezone.utc)


TODAY_DELAY = timedelta(seconds=60)      # a date of today: long enough for the next few deals to join the same message
EARLIEST_HOUR = 8                         # …but never before 08:00 India time
COMBINE_AHEAD = timedelta(minutes=3)      # reminders due this soon after the one running go in the same message
COMBINE_MAX = 30


def _run_at(day_iso: str) -> datetime:
    d = date.fromisoformat(day_iso)
    t = today_ist()
    if d > t:
        return _remind_at(day_iso)
    earliest = datetime(t.year, t.month, t.day, EARLIEST_HOUR, 0, tzinfo=IST).astimezone(timezone.utc)
    return max(now() + TODAY_DELAY, earliest)


async def set_reminder(ws: str, kind: str, target_id: str, day_iso: str | None) -> None:
    """kind: contact | deal. One job per target; a new date moves it, no date cancels it."""
    from .agents import jobs
    job_id = f"crmfu:{kind}:{target_id}"
    if not day_iso:
        await jobs.cancel({"_id": job_id}, "Follow-up date removed")
        return
    await jobs.reschedule(ws, "crm_followup", job_id, _run_at(day_iso), {"kind": kind, "id": target_id, "on": day_iso})


async def _reminder_line(ws: str, p: dict) -> dict | None:
    """What one reminder is about, or None when the date was changed or the deal closed since it was set."""
    if p.get("kind") == "deal":
        doc = await db().leads.find_one({"_id": p.get("id"), "owner_id": ws})
        if not doc or doc.get("follow_up_on") != p.get("on") or doc.get("status") not in OPEN:
            return None
        return {"kind": "deal", "name": doc.get("name") or "a deal", "value": float(doc.get("value") or 0),
                "note": (doc.get("follow_up_note") or "").strip()}
    doc = await db().contacts.find_one({"_id": p.get("id"), "ws": ws})
    if not doc or doc.get("follow_up_on") != p.get("on"):
        return None
    return {"kind": "contact", "name": doc.get("name") or "a contact", "value": 0.0, "note": (doc.get("follow_up_note") or "").strip()}


def reminder_body(lines: list[dict]) -> str:
    """Who and what to follow up: {{2}} of the follow-up template ("…you asked to be reminded today about {{2}}.")."""
    from .routers.desk import rupees

    def one(x: dict, note_in_brackets: bool) -> str:
        s = x["name"] + (f" ({rupees(x['value'])})" if x["value"] else "")
        if x["note"]:
            s += f" ({x['note']})" if note_in_brackets else f" — {x['note']}"
        return s
    if len(lines) == 1:
        return one(lines[0], False)
    worth = sum(x["value"] for x in lines)
    what = "enquiries" if all(x["kind"] == "deal" for x in lines) else "people"
    return f"{len(lines)} {what}" + (f" worth {rupees(worth)}" if worth else "") + ": " + "; ".join(one(x, True) for x in lines)


def reminder_text(lines: list[dict]) -> str:
    """The hub notice, and the WhatsApp line on the owner-alert template."""
    return "Your business just reminded you: follow up today with " + reminder_body(lines)


async def _reminder_runner(owner: dict, run: dict):
    from . import owner_alert
    from .agents.catalog import Skip
    job = run.get("job") or {}
    ws = owner["_id"]
    mine = await _reminder_line(ws, job.get("payload") or {})
    jid = job.get("_id")
    lines = [mine] if mine else []
    if jid:
        # Take this reminder for this run (another run may already have sent it together with its own) …
        took = await db().agent_jobs.update_one({"_id": jid, "taken_by": {"$in": [None, jid]}}, {"$set": {"taken_by": jid}})
        if not took.matched_count:
            raise Skip("Sent together with another follow-up reminder.")
        # … and the owner's other reminders due in the next few minutes, so they arrive as one message.
        until = run["at"] + COMBINE_AHEAD
        async for o in db().agent_jobs.find({"ws": ws, "agent": "crm_followup", "status": "scheduled", "taken_by": None,
                                             "run_at": {"$lte": until}, "_id": {"$ne": jid}}).sort("run_at", 1).limit(COMBINE_MAX):
            await db().agent_jobs.update_one({"_id": o["_id"], "status": "scheduled", "taken_by": None},
                                             {"$set": {"taken_by": jid, "status": "done", "finished_at": run["at"],
                                                       "note": "Sent together with another follow-up reminder."}})
        async for o in db().agent_jobs.find({"ws": ws, "agent": "crm_followup", "taken_by": jid, "_id": {"$ne": jid}}).sort("run_at", 1):
            line = await _reminder_line(ws, o.get("payload") or {})
            if line:
                lines.append(line)
    if not lines:
        raise Skip("The follow-up was changed or the deal is closed.")
    text = reminder_text(lines)
    from .config import settings
    own = settings.aisensy_followup_campaign   # the follow-up template, once approved; until then the owner-alert one
    how = await owner_alert.deliver(owner, text, "crm_followup", job or None,
                                    campaign=own or None, wa_text=reminder_body(lines) if own else None)
    return f"{text[:200]} ({how})"


def register_agent() -> None:
    from .agents import catalog
    if "crm_followup" in catalog.AGENTS:
        return
    catalog.register("crm_followup", {
        "name": "CRM follow-up reminders", "what": "On the day you set, a reminder in your hub and on your WhatsApp to follow up a contact or a deal.",
        "when": "10am on each follow-up date", "feature": "crm", "trigger": "lead", "customer_facing": False,
        "info_only": True, "group": "alerts"}, _reminder_runner)


register_agent()


async def due_followups(ws: str, days: int = 7) -> dict:
    """Contacts and open deals with a follow-up date up to `days` ahead (overdue ones first)."""
    today = today_ist()
    until = (today + timedelta(days=days)).isoformat()
    items = []
    async for c in db().contacts.find({"ws": ws, "follow_up_on": {"$ne": None, "$lte": until}}).limit(300):
        items.append({"kind": "contact", "id": c["_id"], "contact_id": c["_id"], "name": c.get("name", ""), "phone": c.get("phone"),
                      "on": c["follow_up_on"], "note": c.get("follow_up_note", "")})
    async for d in db().leads.find({"owner_id": ws, "status": {"$in": list(OPEN)}, "follow_up_on": {"$ne": None, "$lte": until}}).limit(300):
        items.append({"kind": "deal", "id": d["_id"], "contact_id": d.get("contact_id"), "name": d.get("name", ""), "phone": d.get("phone"),
                      "on": d["follow_up_on"], "note": d.get("follow_up_note", ""), "value": d.get("value")})
    items.sort(key=lambda x: x["on"])
    t = today.isoformat()
    return {"overdue": [i for i in items if i["on"] < t], "today": [i for i in items if i["on"] == t],
            "upcoming": [i for i in items if i["on"] > t]}


async def ensure_indexes() -> None:
    d = db()
    await d.contacts.create_index([("ws", 1), ("phone", 1)], unique=True, partialFilterExpression={"phone": {"$type": "string"}})
    await d.contacts.create_index([("ws", 1), ("email", 1)], unique=True, partialFilterExpression={"email": {"$type": "string"}})
    await d.contacts.create_index([("ws", 1), ("updated_at", -1)])
    await d.contacts.create_index([("ws", 1), ("follow_up_on", 1)])
    await d.companies.create_index([("ws", 1), ("name_key", 1)], unique=True)
    await d.crm_activities.create_index([("ws", 1), ("contact_id", 1), ("at", -1)])
    await d.crm_activities.create_index([("ws", 1), ("lead_id", 1), ("at", -1)])
    await d.leads.create_index([("owner_id", 1), ("contact_id", 1)])
    await d.leads.create_index([("owner_id", 1), ("follow_up_on", 1)])
