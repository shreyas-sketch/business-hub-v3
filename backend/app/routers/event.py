"""
Live event link (see app/event.py).

Public, no login:
  GET  /api/event/form?e=CODE              is the link open, the states, the business types, the consent line
  POST /api/event/gstin                    what a GST number says (valid, state, which business types fit) — no portal is called
  POST /api/event/runs                     website + GST + 3 taps → {token, eta}
  GET  /api/event/runs/<token>             progress and everything built so far
  POST /api/event/runs/<token>/brand       pick one of the 3 brand messages
  GET  /api/event/runs/<token>/design/<key>.png   the WhatsApp Status poster or the social post
  POST /api/event/runs/<token>/code        the hub's WhatsApp login code, to the number typed
  POST /api/event/runs/<token>/verify      code + email + name → account created (or logged in), the pack put inside it
Logged in:
  POST /api/event/runs/<token>/claim       the pack put into the logged-in account (the event link makes the account first)
  POST /api/event/join                     when the event opens the hub on joining: the business in three lines, and the hub is open
  GET  /api/event/mine                     the latest pack saved into this account
Admin (Admin → Live event):
  list, settings (open, AI on, caps, Membership-features-until), live numbers for the speaker, packs, try again
"""
import re
from datetime import date, datetime, time as dtime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import event as ev, fetch, knowledge, plans
from ..config import settings
from ..db import IST, db, now
from ..security import client_ip, current_user, normalise_phone, optional_user, rate_limit, require_admin, require_superadmin
from ..services import new_id, notify, track
from .auth import VerifyIn, login_with_code, send_login_code

router = APIRouter()
admin = APIRouter(prefix="/api/admin/event", dependencies=[Depends(require_admin)])
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


async def _run(token: str) -> dict:
    run = await db().event_runs.find_one({"token": (token or "")[:40]})
    if not run:
        raise HTTPException(404, "We couldn't find this pack. Open the event link again.")
    return run


# ───────────────────────── public: the form ─────────────────────────
@router.get("/api/event/form")
async def form(e: str = ""):
    c = await ev.cohort(e)
    cfg = ev.event_of(c)
    return {"valid": bool(c), "open": bool(c) and cfg["open"], "event": c["code"] if c else None, "name": (c or {}).get("name") or "",
            "direct": bool(cfg.get("join_code")),      # straight to the hub: no pack and no access code to type (the code stays here)
            "program": settings.program_name, "ai": cfg["ai"], "consent": ev.CONSENT_TEXT, "states": knowledge.STATES,
            "entities": [{"value": a, "label": b} for a, b in knowledge.ENTITIES]}


class GstIn(BaseModel):
    gstin: str = Field(max_length=30)


@router.post("/api/event/gstin")
async def gstin(body: GstIn, request: Request):
    await rate_limit(f"event-gst:{client_ip(request)}", settings.event_runs_per_ip * 5, 600, "Too many checks from this network. Try again in a minute.")
    return ev.parse_gstin(body.gstin)


class RunIn(BaseModel):
    event: str = Field(min_length=1, max_length=60)
    website: str | None = Field(default=None, max_length=500)
    business_name: str | None = Field(default=None, max_length=80)    # only without a website
    about: str | None = Field(default=None, max_length=1000)          # only without a website: what you sell, in a line or two
    city: str | None = Field(default=None, max_length=80)
    gstin: str | None = Field(default=None, max_length=30)
    state: str | None = Field(default=None, max_length=60)            # when there's no GST number (or it doesn't say)
    gst_scheme: str = Field(default="monthly", pattern="^(monthly|qrmp)$")
    staff: int = Field(default=0, ge=0, le=1_000_000)
    entity: str | None = Field(default=None, pattern="^(proprietor|partnership|llp|pvt_ltd|opc|other)$")
    consent: bool = False
    competitors: list[str] = Field(default_factory=list, max_length=6)   # up to 3 competitor websites; the website is written to stand out


def _inputs(body: RunIn) -> tuple[dict, dict, dict | None]:
    """The form, checked: the website (or the business in a line), and the business identity the compliance calendar needs."""
    if not body.consent:
        raise HTTPException(400, "Please tick the box to say this is your business.")
    inp: dict = {"website_url": None, "business_name": (body.business_name or "").strip()[:80], "about": (body.about or "").strip()[:1000],
                 "city": (body.city or "").strip()[:80]}
    if (body.website or "").strip():
        try:
            inp["website_url"] = fetch.normalise_url(body.website)
        except fetch.FetchError as e:
            raise HTTPException(400, str(e))
    elif len(inp["business_name"]) < 2:
        raise HTTPException(400, "No website? Type your business name.")
    elif len(inp["about"]) < 3:      # one word is enough: "Tyres", "Tea"
        raise HTTPException(400, "No website? Type what you sell, even in one word.")
    from .. import rivals
    try:
        inp["competitors"] = rivals.clean(body.competitors, inp["website_url"])
    except rivals.RivalError as e:
        raise HTTPException(400, str(e))
    gst = None
    if (body.gstin or "").strip():
        gst = ev.parse_gstin(body.gstin)
        if not gst["valid"]:
            raise HTTPException(400, gst["error"])
        allowed = [x["value"] for x in gst["entities"]]
        entity = body.entity if body.entity in allowed else (allowed[0] if len(allowed) == 1 else None)
        if not entity:
            raise HTTPException(400, f"Your GST number is for a {gst['pan_kind'].lower()}. Pick which one.")
        state = gst["state"] or body.state
    else:
        entity, state = body.entity, body.state
        if not entity:
            raise HTTPException(400, "Pick your type of business.")
    if state not in knowledge.STATES:
        raise HTTPException(400, "Pick your state.")
    identity = {"entity": entity, "gst_registered": bool(gst), "gstin": gst["gstin"] if gst else "", "gst_scheme": body.gst_scheme if gst else "monthly",
                "state": state, "staff": int(body.staff), "registrations": []}
    return inp, identity, gst


@router.post("/api/event/runs")
async def create_run(body: RunIn, request: Request):
    inp, identity, gst = _inputs(body)
    await rate_limit(f"event-ip:{client_ip(request)}", settings.event_runs_per_ip, 600,
                     "Too many packs from this network just now. Please try again in a few minutes.")
    try:
        run = await ev.create(body.event, inp, identity, gst)
    except ev.EventError as e:
        raise HTTPException(e.status, e.message)
    return {"token": run["token"], "status": run["status"], "eta": await ev.eta(run)}


@router.get("/api/event/runs/{token}")
async def run_status(token: str):
    run = await _run(token)
    return {**ev.view(run), "eta": await ev.eta(run),
            "error": "We couldn't build this pack. Please ask the team at the desk." if run["status"] == "failed" else None}


class PickIn(BaseModel):
    pick: int = Field(ge=0, le=2)


@router.post("/api/event/runs/{token}/brand")
async def pick_brand(token: str, body: PickIn, request: Request):
    run = await _run(token)
    opts = (run.get("brand") or {}).get("options") or []
    if body.pick >= len(opts):
        raise HTTPException(400, "Pick one of the brand messages shown.")
    if run.get("user_id"):
        # the account is made before the pack now, so the pack is saved while they are still picking: its owner may keep
        # picking, as long as the hub's brand message is still one of the pack's (never over one they wrote or chose there)
        user = await optional_user(request)
        if not user or user["_id"] != run["user_id"] or user.get("team_of"):
            raise HTTPException(409, "This pack is saved in your hub — change your brand message there.")
        b = await db().businesses.find_one({"owner_id": user["_id"]}, {"brand": 1}) or {}
        current = (b.get("brand") or {}).get("message")
        if current and current not in {o.get("message") for o in opts}:
            raise HTTPException(409, "You've changed your brand message in your hub — change it there.")
        if current:   # already in the hub (if not, the pack's pick goes in when the rest of the pack does)
            chosen = opts[body.pick]
            await db().businesses.update_one({"owner_id": user["_id"]}, {"$set": {
                "brand": {"message": chosen["message"], "pitch": chosen.get("pitch", ""), "chosen_at": now()}, "updated_at": now()}})
    await db().event_runs.update_one({"_id": run["_id"]}, {"$set": {"brand.pick": body.pick}})
    return {"pick": body.pick}


class AboutIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=80)
    about: str = Field(min_length=3, max_length=1000)
    city: str = Field(default="", max_length=80)


@router.post("/api/event/runs/{token}/about")
async def add_about(token: str, body: AboutIn):
    """The website couldn't be read: the business in a line or two, and the hub writes the rest from that."""
    run = await _run(token)
    try:
        run = await ev.add_about(run, body.business_name.strip(), body.about.strip(), body.city.strip())
    except ev.EventError as e:
        raise HTTPException(e.status, e.message)
    return {**ev.view(run), "eta": await ev.eta(run)}


@router.get("/api/event/runs/{token}/design/{name}")
async def design(token: str, name: str):
    m = re.fullmatch(r"(status_poster|social_square)\.png", name or "")
    if not m:
        raise HTTPException(404, "Not found")
    run = await _run(token)
    if not run.get("design") or not (run.get("profile") or {}).get("name"):
        raise HTTPException(404, "Not ready yet")
    await rate_limit(f"event-design:{run['_id']}", 60, 600, "Too many pictures just now. Try again in a minute.")
    data = await ev.design_png(run, m.group(1))
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=60"})


class CodeIn(BaseModel):
    phone: str = Field(min_length=10, max_length=24)


def _indian(phone_raw: str) -> str:
    phone = normalise_phone(phone_raw)
    if not re.fullmatch(r"\+91[6-9]\d{9}", phone):
        raise HTTPException(400, "Please enter a 10-digit Indian WhatsApp number.")
    return phone


@router.post("/api/event/runs/{token}/code")
async def run_code(token: str, body: CodeIn, request: Request):
    run = await _run(token)
    phone = _indian(body.phone)
    if run.get("user_id"):
        owner = await db().users.find_one({"_id": run["user_id"]}, {"phone": 1})
        # saved, but putting it into the account didn't finish: the same number may finish it
        if run.get("applied") or not owner or owner.get("phone") != phone:
            raise HTTPException(409, "This pack is already saved. Log in with your WhatsApp number to open it.")
    out = await send_login_code(phone, request)
    return {**out, "to": "your WhatsApp number"}


class SaveIn(BaseModel):
    phone: str = Field(min_length=10, max_length=24)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    email: str = Field(min_length=5, max_length=120)
    name: str = Field(min_length=1, max_length=80)


async def _with_access(user_id: str, applied: dict) -> dict:
    """The event access can come with the account (made first, from the event's code) and not with the pack: the saved card
    still says until when it is open."""
    trial = (await db().users.find_one({"_id": user_id}, {"trial": 1}) or {}).get("trial") or {}
    if "trial" in applied or trial.get("reason") != "event" or not isinstance(trial.get("until"), datetime) or trial["until"] <= now():
        return applied
    return {**applied, "trial": "open" if plans.open_ended(trial["until"]) else trial["until"].isoformat()}


@router.post("/api/event/runs/{token}/verify")
async def run_verify(token: str, body: SaveIn, request: Request, response: Response):
    run = await _run(token)
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(400, "That email doesn't look right.")
    name = re.sub(r"\s+", " ", body.name).strip()[:80]
    if not name:
        raise HTTPException(400, "Type your name.")
    phone = _indian(body.phone)
    if run.get("user_id"):
        existing = await db().users.find_one({"_id": run["user_id"]}, {"phone": 1})
        if not existing or existing.get("phone") != phone:
            raise HTTPException(409, "This pack is already saved in another account.")
    user, created = await login_with_code(phone, VerifyIn(phone=phone, code=body.code, name=name, cohort=run["cohort"], src="event"), request, response)
    if not await ev.adopt(run, user):
        raise HTTPException(409, "This pack is already saved in another account.")
    fresh = await db().event_runs.find_one({"_id": run["_id"]})
    applied = fresh.get("applied") or await ev.apply(fresh, user, email, name)
    applied = await ev.late_apply(run["_id"]) or applied       # it finished while we were saving
    pending = bool((await db().event_runs.find_one({"_id": run["_id"]}, {"apply_pending": 1}) or {}).get("apply_pending"))
    applied = await _with_access(user["_id"], applied)
    return {"ok": True, "new": created, "applied": applied, "pending": pending}


@router.post("/api/event/runs/{token}/claim")
async def run_claim(token: str, user: dict = Depends(current_user)):
    """The event link makes the account first (name + WhatsApp code), so the pack goes into that account with no second code:
    the person holds the pack's link and has already proven their WhatsApp number at login."""
    run = await _run(token)
    if run["status"] == "failed":
        raise HTTPException(409, "This pack couldn't be built. Please ask the team at the desk.")
    if not await ev.adopt(run, user):
        raise HTTPException(409, "This pack is already saved in another account.")
    fresh = await db().event_runs.find_one({"_id": run["_id"]})
    applied = fresh.get("applied") or await ev.apply(fresh, user, user.get("email") or "", user.get("name") or "")
    applied = await ev.late_apply(run["_id"]) or applied
    pending = bool((await db().event_runs.find_one({"_id": run["_id"]}, {"apply_pending": 1}) or {}).get("apply_pending"))
    applied = await _with_access(user["_id"], applied)
    return {"ok": True, "applied": applied, "pending": pending}


class JoinIn(BaseModel):
    event: str = Field(min_length=1, max_length=60)
    business_name: str = Field(default="", max_length=80)      # only when the account has no business yet
    about: str = Field(default="", max_length=1000)
    city: str = Field(default="", max_length=80)


@router.post("/api/event/join")
async def join(body: JoinIn, user: dict = Depends(current_user)):
    """Straight to the hub (Admin → Live event → "Open the hub on joining"): what the pack and the typed access code used to
    set up, without either. Anything the account already has is kept; pressing it twice changes nothing."""
    from ..agents import jobs as agent_jobs
    from .access_codes import open_with
    c = await ev.cohort(body.event)
    cfg = ev.event_of(c)
    if not c or not cfg["open"] or not cfg.get("join_code"):
        raise HTTPException(409, "This link is closed right now. Please ask the team.")
    if user.get("team_of") or user.get("role") != "owner":
        return {"ok": True, "open": True}
    ws = user["_id"]
    await rate_limit(f"event-join:{ws}", 20, 600, "Too many tries. Please wait a few minutes and try again.")
    b = await db().businesses.find_one({"owner_id": ws}) or {}
    if not (b.get("name") and b.get("industry")):
        name, about = re.sub(r"\s+", " ", body.business_name).strip(), body.about.strip()
        if len(b.get("name") or name) < 2:
            raise HTTPException(400, "Type your business name.")
        if len(b.get("industry") or about) < 3:
            raise HTTPException(400, "Type what you sell, even in one word.")
        p = ev.profile_from_words(name, about, body.city.strip())
        patch = {k: p[k] for k in ("name", "city", "industry", "language") if p[k] and not b.get(k)}
        if not b.get("whatsapp"):
            patch["whatsapp"] = re.sub(r"\D", "", user.get("phone", ""))[-10:]
        if about and not ((b.get("inputs") or {}).get("about") or "").strip():
            patch["inputs.about"] = about[:400]       # the website's first question, already answered
        await db().businesses.update_one({"owner_id": ws}, {"$set": {**patch, "updated_at": now()},
                                                             "$setOnInsert": {"_id": new_id(), "owner_id": ws, "created_at": now()}}, upsert=True)
    if not user.get("cohort"):
        await db().users.update_one({"_id": ws}, {"$set": {"cohort": c["code"]}})
    # as with the pack: the room's own inquiries get their follow-ups, unless the owner has already chosen
    if not await db().agent_settings.find_one({"_id": f"{ws}:followup"}, {"_id": 1}):
        await agent_jobs.save_settings(ws, "followup", {"on": True, "opted_in": True, "opted_in_by": "event"})
    try:
        await open_with(ws, cfg["join_code"])
        await track("event_joined", ws, cohort=c["code"])
    except HTTPException:      # already a member, already open, or the code has ended or is full: the hub shows which
        pass
    return {"ok": True, "open": not plans.walled(await db().users.find_one({"_id": ws}))}


@router.get("/api/event/mine")
async def mine(user: dict = Depends(current_user)):
    run = await db().event_runs.find_one({"user_id": user["_id"]}, sort=[("saved_at", -1)])
    if not run:
        return None
    if not run.get("applied") and not user.get("team_of"):   # saved, but the save stopped before the pack went in: finish it now
        await ev.apply(run, user, user.get("email", ""), user.get("name", ""))
        await ev.late_apply(run["_id"])
        run = await db().event_runs.find_one({"_id": run["_id"]})
    return {"token": run["token"], "event": run.get("cohort"), "applied": run.get("applied") or {}, "saved_at": run["saved_at"].isoformat() if run.get("saved_at") else None,
            **{k: v for k, v in ev.view(run).items() if k in ("steps", "compliance", "check")}}


# ───────────────────────── Admin → Live event ─────────────────────────
def _cfg_out(c: dict) -> dict:
    cfg = ev.event_of(c)
    until = cfg.get("trial_until")
    return {"open": cfg["open"], "ai": cfg["ai"], "pack_cap": cfg["pack_cap"], "ai_cap": cfg["ai_cap"],
            "trial_until": until.astimezone(IST).date().isoformat() if isinstance(until, datetime) else None,
            # v2.3: the event day (which engines are open), and each attendee's AI tokens and social images for the event
            # ("tokens", not "runs": the live numbers below already use "runs" for the packs)
            "day": cfg.get("day"), "tokens": cfg.get("runs") or plans.EVENT_RUNS_DEFAULT,
            "join_code": cfg.get("join_code") or "",
            "images": cfg.get("images") or plans.EVENT_IMAGES_DEFAULT, "ended_at": cfg.get("ended_at"),
            # the 3-Day set: owners who sign up from this cohort's links up to this day get only the 3-Day pages
            "threeday_until": _day(cfg.get("threeday_until"))}


def _day(v) -> str | None:
    return v.astimezone(IST).date().isoformat() if isinstance(v, datetime) else None


@admin.get("")
async def events():
    out = []
    async for c in db().cohorts.find().sort("created_at", -1).limit(50):
        out.append({"code": c["code"], "name": c.get("name", ""), "date": c.get("workshop_date"), **_cfg_out(c),
                    "link": f"{settings.app_url}/event?e={c['code']}",
                    "join_link": f"{settings.app_url}/join?c={c['code']}", "counters": await ev.counters(c["code"])})
    return out


class EventIn(BaseModel):
    open: bool
    ai: bool = True
    pack_cap: int = Field(ge=1, le=20_000)
    ai_cap: int = Field(ge=0, le=20_000)
    trial_until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")   # the last day Membership features stay open
    # v2.3: AI tokens and social media images each attendee gets for the event (None keeps what's set)
    tokens: int | None = Field(default=None, ge=1, le=10_000)
    images: int | None = Field(default=None, ge=0, le=1_000)
    # an access code the event link uses for everyone who joins: no pack and no code to type ("" switches it off, None keeps it)
    join_code: str | None = Field(default=None, max_length=40)


# ── the automatic reply for everyone in the room (shared_reply.py). Before "/{code}", which would take the word as a code ──
class SharedReplyIn(BaseModel):
    on: bool
    phone: str = Field(default="", max_length=24)       # the account whose connected number sends the replies


@admin.get("/shared-reply")
async def get_shared_reply():
    from .. import shared_reply
    return await shared_reply.view()


@admin.put("/shared-reply")
async def set_shared_reply(body: SharedReplyIn, user: dict = Depends(require_superadmin)):
    from .. import shared_reply
    owner = await db().users.find_one({"phone": normalise_phone(body.phone)}, {"_id": 1}) if body.phone.strip() else None
    if body.phone.strip() and not owner:
        raise HTTPException(404, "No OwnerDesk account has that number.")
    why = await shared_reply.save(body.on, (owner or {}).get("_id"), user["_id"])
    if why:
        raise HTTPException(400, why)
    return await shared_reply.view()


@admin.put("/{code}")
async def save_event(code: str, body: EventIn, user: dict = Depends(require_admin)):
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found. Create it in Admin first.")
    until = None
    if body.trial_until:
        day = datetime.fromisoformat(body.trial_until).date()
        until = datetime.combine(day, dtime(23, 59, 59), tzinfo=IST)
        if until < now():
            raise HTTPException(400, "Pick a last day that hasn't passed.")
    cfg = {"open": body.open, "ai": body.ai, "pack_cap": body.pack_cap, "ai_cap": min(body.ai_cap, body.pack_cap), "trial_until": until,
           "updated_at": now(), "updated_by": user["_id"]}
    old = c.get("event") or {}
    for k in ("day", "runs", "images", "ended_at", "threeday_until", "window", "join_code"):   # settings saved by their own buttons stay as they are
        if k in old:
            cfg[k] = old[k]
    if body.tokens is not None:
        cfg["runs"] = body.tokens      # stored as "runs", like the plans' AI allowance
    if body.images is not None:
        cfg["images"] = body.images
    if body.join_code is not None:
        from .access_codes import tidy
        code_ = tidy(body.join_code)
        if code_:
            ac = await db().access_codes.find_one({"_id": code_})
            if not ac or not ac["on"] or ac["ends_at"] <= now():
                raise HTTPException(400, "There's no open access code with that name. Make it in Admin → Onboarding first.")
        cfg["join_code"] = code_
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event": cfg}})
    await plans.load(force=True)
    await track("event_settings", user["_id"], cohort=c["code"], open=body.open)
    return {"code": c["code"], **_cfg_out({"event": cfg})}


class ThreeDayIn(BaseModel):
    until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")   # the last day a signup gets the 3-Day pages; None: off


@admin.post("/{code}/threeday")
async def set_threeday(code: str, body: ThreeDayIn, user: dict = Depends(require_admin)):
    """Owners who sign up from this cohort's links (the join link or the event link) up to and including this day get only
    the 3-Day set's pages (Admin → Features & plans → "In the 3-Day set") until they pay. Owners who already had an account
    keep what they have. It doesn't touch the L0 starter or what other signups get."""
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found. Create it in Admin first.")
    until = None
    if body.until:
        until = datetime.combine(datetime.fromisoformat(body.until).date(), dtime(23, 59, 59), tzinfo=IST)
        if until < now():
            raise HTTPException(400, "Pick a last day that hasn't passed.")
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.threeday_until": until, "event.threeday_set_at": now(),
                                                               "event.threeday_set_by": user["_id"]}})
    await track("event_threeday", user["_id"], cohort=c["code"], until=body.until)
    return {"code": c["code"], **_cfg_out(await ev.cohort(code))}


class DayIn(BaseModel):
    day: int = Field(ge=0, le=3)   # 0: nothing yet · 1: Lead and Sales · 2: + Conversion and Operations · 3: + Brand and Data


@admin.post("/{code}/day")
async def set_day(code: str, body: DayIn, user: dict = Depends(require_admin)):
    """v2.3: opens the event's engines day by day for every attendee on the event's access (paying members have them all)."""
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found. Create it in Admin first.")
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.day": body.day, "event.day_set_at": now(), "event.day_set_by": user["_id"]}})
    await plans.load(force=True)
    await track("event_day", user["_id"], cohort=c["code"], day=body.day)
    return {"code": c["code"], **_cfg_out(await ev.cohort(code))}


@admin.post("/{code}/end-access")
async def end_access(code: str, user: dict = Depends(require_admin)):
    """v2.3: ends the event's access now for every attendee who hasn't paid. Nothing is deleted: their hub keeps everything,
    and Plans & billing shows how to continue. Paying members aren't touched."""
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    ended = 0
    async for u in db().users.find({"trial.reason": "event", "trial.cohort": c["code"], "trial.until": {"$gt": now()}}):
        if plans.is_paid(u):
            continue
        await db().users.update_one({"_id": u["_id"]}, {"$set": {"trial.until": now(), "trial.ended_by": user["_id"]}})
        await notify(u["_id"], "Your event access has ended. Everything you made is saved — continue with OwnerDesk Membership "
                               "to keep using it (Plans & billing).")
        ended += 1
    # the 3-Day pages given at signup from this cohort's links close too (their work stays), and the links stop giving them
    async for u in db().users.find({"welcome.on": True, "welcome.only": "threeday", "welcome.cohort": c["code"]}):
        if plans.is_paid(u):
            continue
        await db().users.update_one({"_id": u["_id"]}, {"$set": {"welcome.on": False, "welcome.changed_at": now(), "welcome.changed_by": user["_id"]}})
        await notify(u["_id"], "Your 3-day event access has ended. Everything you made is saved — continue with OwnerDesk Membership "
                               "to keep using it (Plans & billing).")
        ended += 1
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.ended_at": now(), "event.open": False, "event.threeday_until": None}})
    await plans.load(force=True)
    await track("event_end_access", user["_id"], cohort=c["code"], ended=ended)
    return {"ended": ended, "code": c["code"], **_cfg_out(await ev.cohort(code))}


# ───────────────────────── after a one-day event: the access window (app/event_window.py) ─────────────────────────
def _window_out(c: dict) -> dict:
    from .. import event_window as ew
    w = ew.window_of(c)
    run_at = w.get("run_at")
    return {"on": bool(w.get("on")), "day": w.get("day"), "time": run_at.astimezone(IST).strftime("%H:%M") if isinstance(run_at, datetime) else None,
            "finisher_days": w.get("finisher_days") or ew.FINISHER_DAYS, "state": w.get("state") or "off",
            "applied_at": w.get("applied_at"), "final_at": w.get("final_at"), "counts": w.get("counts"), "final_counts": w.get("final_counts")}


def _window_day(c: dict, raw: str | None) -> date:
    from .. import event_window as ew
    v = raw or ew.window_of(c).get("day") or c.get("workshop_date")
    try:
        return date.fromisoformat(str(v)[:10]) if v else now().astimezone(IST).date()
    except ValueError:
        raise HTTPException(400, "The event day should look like 2026-12-12.")


@admin.get("/{code}/window")
async def window(code: str, day: str | None = None):
    """The saved window, and who would get what if it ran now (counted from what each attendee has done)."""
    from .. import event_window as ew
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    d = _window_day(c, day)
    w = _window_out(c)
    return {"code": c["code"], "window": {**w, "day": w["day"] or d.isoformat()},
            "preview": await ew.preview(c["code"], d, w["finisher_days"]), "engines": ew.ENGINE_LABELS}


class WindowIn(BaseModel):
    on: bool
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")          # the event day
    time: str = Field(default="18:30", pattern=r"^\d{2}:\d{2}$")  # when it applies, India time, on the event day
    finisher_days: int = Field(default=7, ge=1, le=60)


@admin.put("/{code}/window")
async def save_window(code: str, body: WindowIn, user: dict = Depends(require_admin)):
    """Schedules the window: at `time` on the event day it applies by itself, then again at 23:45 for late finishers."""
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    try:
        d = date.fromisoformat(body.day)
        hh, mm = (int(x) for x in body.time.split(":"))
        run_at = datetime.combine(d, dtime(hh, mm), tzinfo=IST)
    except ValueError:
        raise HTTPException(400, "Check the day and the time.")
    if body.on and datetime.combine(d, dtime(23, 59, 59), tzinfo=IST) < now():
        raise HTTPException(400, "That event day has passed. Use Apply now instead.")
    old = (c.get("event") or {}).get("window") or {}
    keep = {k: old[k] for k in ("applied_at", "final_at", "counts", "final_counts") if k in old}
    state = "scheduled" if body.on else "off"
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window": {
        **keep, "on": body.on, "day": d.isoformat(), "run_at": run_at, "finisher_days": body.finisher_days, "state": state,
        "set_by": user["_id"], "set_at": now()}}})
    await track("event_window", user["_id"], cohort=c["code"], on=body.on, day=body.day, time=body.time)
    return {"code": c["code"], "window": _window_out(await ev.cohort(code))}


class ApplyIn(BaseModel):
    day: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@admin.post("/{code}/window/apply")
async def apply_window(code: str, body: ApplyIn, user: dict = Depends(require_admin)):
    """Applies the window now (or again). Finishers get the event day + 7; everyone else midnight on the event day."""
    from .. import event_window as ew
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    d = _window_day(c, body.day)
    w = ew.window_of(c)
    counts = await ew.apply(c["code"], d, user["_id"], w.get("finisher_days") or ew.FINISHER_DAYS)
    final_at = datetime.combine(d, ew.FINAL_PASS, tzinfo=IST)
    state = "applied" if now() < final_at else "done"     # before 23:45 on the event day, the evening pass still runs
    await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window.on": True, "event.window.day": d.isoformat(),
                                                               "event.window.finisher_days": w.get("finisher_days") or ew.FINISHER_DAYS,
                                                               "event.window.state": state, "event.window.applied_at": now(),
                                                               "event.window.counts": counts, "event.window.applied_by": user["_id"]}})
    await track("event_window_apply", user["_id"], cohort=c["code"], **counts)
    return {"code": c["code"], "counts": counts, "window": _window_out(await ev.cohort(code))}


@admin.get("/{code}/live")
async def live(code: str):
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    return {**await ev.live(c["code"]), **_cfg_out(c), "name": c.get("name", "")}


@admin.get("/{code}/qr.png")
async def link_qr(code: str):
    """The event link as a QR code, for the projector."""
    import io

    import qrcode
    c = await ev.cohort(code)
    if not c:
        raise HTTPException(404, "Cohort not found")
    q = qrcode.QRCode(border=2, box_size=14, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(f"{settings.app_url}/event?e={c['code']}")
    q.make(fit=True)
    buf = io.BytesIO()
    q.make_image(fill_color="#14151A", back_color="#FFFFFF").save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@admin.get("/{code}/runs")
async def runs(code: str, status: str = ""):
    q = {"cohort": code.strip().upper()[:40]}
    if status in ("queued", "rules", "ai_queued", "ai", "done", "failed"):
        q["status"] = status
    out = []
    async for r in db().event_runs.find(q, {"_facts": 0}).sort("created_at", -1).limit(500):
        steps = r.get("steps") or {}
        out.append({"id": r["_id"], "business": (r.get("profile") or {}).get("name") or r["input"].get("business_name") or "",
                    "website": (r.get("site") or {}).get("host") or r["input"].get("website_url"), "status": r["status"], "ai": r.get("ai_allowed"),
                    "steps": {k: (v or {}).get("status") for k, v in steps.items()}, "saved": bool(r.get("user_id")),
                    "seconds": round((r["finished_at"] - r["created_at"]).total_seconds(), 1) if r.get("finished_at") else None,
                    "ai_cost_inr": round(float(r.get("ai_cost_inr") or 0), 2), "error": r.get("error"), "created_at": r["created_at"].isoformat()})
    return out


@admin.post("/runs/{run_id}/retry")
async def retry(run_id: str):
    if not await ev.retry(run_id):
        raise HTTPException(400, "Only a pack that failed can be tried again.")
    return {"ok": True}


async def ensure_indexes() -> None:
    await ev.ensure_indexes()
