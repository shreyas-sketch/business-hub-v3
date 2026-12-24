"""
Two cards for owners, from what attendees asked in the 12 December event's chat.

    GET  /api/event/catchup                     where an attendee is in the event's steps: done, next, still to do
    POST /api/event/catchup/hide                the owner closed the card (for this event)
    GET  /api/industry-preview?industry=KEY     a small, read-only look at what the hub has for their kind of business

The catch-up steps are the event's hands-on activities, checked from the owner's own records (event_window.progress): nobody
ticks a box. The card shows from sign-up until SHOW_DAYS after the event day, or until every step is done.

The preview is a sample, not the template: a few titles from each part, for industries a super admin has made live. The full
Industry templates, and using them, stay with the coach and the OwnerDesk team (routers/templates.py).

users.catchup_hidden   the event code whose card the owner closed
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import event_window as ew
from .. import plans
from .. import templates_engine as te
from ..context import Ctx, get_ctx, manager_ctx, owner_ctx
from ..db import IST, db
from ..template_features import blanks_in

router = APIRouter(prefix="/api")

SHOW_DAYS = ew.FINISHER_DAYS
# (activity, the plan feature its page needs, page, what to do, what they get)
STEPS = [
    ("signup", None, "/signup-form", "Answer the 15 questions", "Your coach prepares your blueprint from them."),
    ("website", "website", "/website", "Publish your website", "Check it, then press Publish. You get a link and a QR code."),
    ("sop", "sop_library", "/sops", "Write one SOP", "Say or type how one job is done. The hub writes the steps."),
    ("pipeline", "pipeline", "/pipeline", "Add a deal", "Put in one customer you're talking to now, with a follow-up date."),
    ("money", "money_owed", "/money", "Add a payment you're owed", "The hub shows who is late and drafts the reminder."),
    ("multiplier", "revenue_levers", "/levers", "Work out your Revenue Multiplier", "Three numbers show what 10% more of each adds up to."),
    ("inquiries", "website", "/website", "Get your first website inquiry", "Open your website's link and send the form once yourself."),
    ("quote", "quotations", "/quotes", "Make a quotation", "From an inquiry, or type what the customer wants."),
    ("brand", "brand_kit", "/brand-kit", "Make your brand kit", "Your message, colours and posts in one look."),
]


async def _cohort(u: dict) -> dict | None:
    code = u.get("cohort") or (u.get("trial") or {}).get("cohort") or (u.get("welcome") or {}).get("cohort")
    return await db().cohorts.find_one({"code": code}) if code else None


@router.get("/event/catchup")
async def catchup(ctx: Ctx = Depends(get_ctx)):
    if ctx.role != "owner" or ctx.viewer:      # the owner's own steps: not for their team, or a coach looking at the hub
        return {"show": False}
    cohort = await _cohort(ctx.owner)
    day = ew.event_day_of(ctx.owner, cohort)
    if not day or ctx.owner.get("catchup_hidden") == cohort["code"] or datetime.now(IST).date() > day + timedelta(days=SHOW_DAYS):
        return {"show": False}
    done = {a["key"]: a["done"] for a in (await ew.progress(ctx.owner, day))["activities"]}
    steps = [{"key": k, "label": label, "what": what, "path": path, "done": done.get(k, False)}
             for k, feature, path, label, what in STEPS if not feature or plans.has(ctx.owner, feature)]
    left = [s for s in steps if not s["done"]]
    if not left:
        return {"show": False}
    return {"show": True, "event": cohort.get("name") or "", "steps": steps, "done": len(steps) - len(left), "total": len(steps),
            "next": left[0]["key"]}


@router.post("/event/catchup/hide")
async def hide(ctx: Ctx = Depends(owner_ctx)):
    cohort = await _cohort(ctx.owner)
    if cohort and not ctx.viewer:
        await db().users.update_one({"_id": ctx.ws}, {"$set": {"catchup_hidden": cohort["code"]}})
    return {"show": False}


# ───────────────────────── for your industry ─────────────────────────
def _whole(rows: list, n: int) -> list:
    """The first n without a blank ("[add …]") the owner would have to fill."""
    return [r for r in rows if not blanks_in(r)][:n]


@router.get("/industry-preview")
async def industry_preview(industry: str | None = Query(default=None, max_length=40), ctx: Ctx = Depends(manager_ctx)):
    live = {d["_id"] async for d in db().industry_status.find({"status": "live"}, {"_id": 1})}
    choices = [{"key": i["key"], "label": i["label"]} for i in await te.industries() if i["key"] in live]
    keys = {c["key"] for c in choices}
    if industry and industry not in keys:
        raise HTTPException(404, "There's nothing ready for that industry yet.")
    key = industry or te.pick_of(ctx.owner).get("industry") or await te.suggest(ctx.ws)
    out = {"industries": choices, "industry": None, "label": "", "parts": []}
    if key not in keys:
        return out
    vals = await te.values(ctx.ws)

    async def content(feature: str) -> dict:
        c, _version = await te.raw(key, None, feature)
        return te.fill(c or {}, vals)
    sops = _whole([p["title"] for p in (await content("sops")).get("processes", [])], 4)
    ask = _whole((await content("inquiries")).get("questions", []), 3)
    ideas = _whole([i["title"] for i in (await content("lead_ideas")).get("ideas", [])], 3)
    kinds = _whole((await content("prospects")).get("kinds", []), 4)
    parts = [("sops", "sop_library", "SOPs to write first", "/sops", sops),
             ("inquiries", "inquiry_desk", "What to ask a new inquiry", "/inquiries", ask),
             ("lead_ideas", "lead_ideas", "Ways to get more leads", "/lead-ideas", ideas),
             ("prospects", "prospects", "Who to look for", "/prospects", kinds)]
    out.update(industry=key, label=next(c["label"] for c in choices if c["key"] == key),
               parts=[{"key": k, "title": t, "path": path if plans.has(ctx.owner, f) else None, "items": rows} for k, f, t, path, rows in parts if rows])
    return out
