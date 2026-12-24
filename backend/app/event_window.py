"""
The access window after a one-day event (Admin → Live event → "After the event").

The rule, from the event's checklist:
- attendees who finished all six engines keep OwnerDesk for FINISHER_DAYS more days (to 23:59 IST, the event day + 7);
- everyone else keeps it until midnight (23:59 IST) on the event day.
Paying members are never touched. Nothing is deleted: when the access ends the account drops to Free and their work stays.

"Finished all six engines" means at least one of the event's hands-on activities done in each engine, as the event slides
group them (not the product menu): Lead, Operations, Sales, Conversion, Brand, Data. ACTIVITIES lists them; the coach's
checklist of what each attendee did uses the same list (progress()).

Attendees are the cohort's owners: signed up from its link (users.cohort), given its event access (trial.cohort), given the
signup access from its links (welcome.cohort), or who built an event pack with it (event_runs.cohort).

The window replaces both kinds of access an attendee can have: the event trial, and the open-ended signup access ("New signups
get the full hub", which has no end date and would otherwise outlive the event). A longer trial they had from elsewhere (a
referral, a higher plan) is never cut; their signup access still closes.

It runs by itself: the admin saves the event day and a time, and the scheduler (agents/scheduler.py, every minute) applies it
at that time. A second pass at FINAL_PASS on the event day gives the 7 days to anyone who finished during the evening; it
only ever lengthens access. The admin can also apply it at once, or again, from the same panel.

cohorts.event.window {on, day "YYYY-MM-DD", run_at (UTC), finisher_days, state scheduled|applying|applied|final|done,
                      applied_at, final_at, counts {finished, left_early, paid, kept_longer}, set_by, set_at}
users.trial          {plan "lite", until, reason "event", cohort, window "finished"|"left_early", set_at, set_by}
"""
import logging
from datetime import date, datetime, time as dtime, timedelta, timezone

from . import plans
from .db import IST, db, now

log = logging.getLogger("event_window")

FINISHER_DAYS = 7
FINAL_PASS = dtime(23, 45)          # IST on the event day: finishers since the first pass get their 7 days
ENGINES = ("lead", "operations", "sales", "conversion", "brand", "data")
ENGINE_LABELS = {"lead": "Lead", "operations": "Operations", "sales": "Sales", "conversion": "Conversion", "brand": "Brand", "data": "Data"}


# ───────────────────────── what each attendee did ─────────────────────────
async def _n(coll: str, q: dict) -> int:
    return await db()[coll].count_documents(q, limit=1)


async def _signup(u: dict, since: datetime) -> bool:
    return bool(await _n("signup_forms", {"_id": u["_id"]}))


async def _website(u: dict, since: datetime) -> bool:
    return bool(await _n("sites", {"owner_id": u["_id"], "status": "live"}))


async def _sop(u: dict, since: datetime) -> bool:
    return bool(await _n("kits", {"ws": u["_id"], "kind": "sop"}))


async def _pipeline(u: dict, since: datetime) -> bool:
    # deals the owner added by hand (website inquiries have no created_by)
    return bool(await _n("leads", {"owner_id": u["_id"], "created_by": {"$exists": True}}))


async def _money(u: dict, since: datetime) -> bool:
    return bool(await _n("dues", {"ws": u["_id"]}))


async def _multiplier(u: dict, since: datetime) -> bool:
    return bool(await _n("levers", {"_id": u["_id"]}))


async def _inquiries(u: dict, since: datetime) -> bool:
    q = {"owner_id": u["_id"], "source": "website"}
    return bool(await _n("leads", q) or await _n("test_leads", q))      # a coach's test counts as received


async def _quote(u: dict, since: datetime) -> bool:
    return bool(await _n("quotes", {"ws": u["_id"], "kind": "quote"}))


async def _brand(u: dict, since: datetime) -> bool:
    kit = await db().brand_kits.find_one({"_id": u["_id"]}, {"messages": 1}) or {}
    return bool(kit.get("messages")) or bool(await _n("sm_posts", {"owner_id": u["_id"]}))


async def _dashboard(u: dict, since: datetime) -> bool:
    seen = u.get("dashboard_seen_at")
    return isinstance(seen, datetime) and _aware(seen) >= since


# (key, engine as the event groups it, the checklist's number, what the coach reads, the check). Anything they built counts,
# whenever they built it; only the dashboard has to be opened on the event day (it is the day's last step).
ACTIVITIES = [
    ("signup", None, 3, "Sign-up questionnaire", _signup),
    ("website", "lead", 4, "Website published", _website),
    ("sop", "operations", 5, "SOP written", _sop),
    ("pipeline", "sales", 6, "Deals added to the pipeline", _pipeline),
    ("money", "sales", 6, "Unpaid invoices added", _money),
    ("multiplier", "sales", 8, "Revenue Multiplier worked out", _multiplier),
    ("inquiries", "conversion", 9, "Website inquiries received", _inquiries),
    ("quote", "conversion", 11, "Quotation made", _quote),
    ("brand", "brand", 13, "Brand kit or posts made", _brand),
    ("dashboard", "data", 14, "Dashboard opened on the event day", _dashboard),
]


def _aware(t: datetime) -> datetime:
    """The database returns aware times (tz_aware=True); a naive one is UTC."""
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def day_start(day: date) -> datetime:
    return datetime.combine(day, dtime(0, 0), tzinfo=IST)


def day_end(day: date) -> datetime:
    return datetime.combine(day, dtime(23, 59, 59), tzinfo=IST)


async def progress(u: dict, day: date | None) -> dict:
    """{activities: [{key, engine, n, label, done}], engines: {engine: bool}, finished: bool}. With no event day, a
    dashboard visit on any day counts."""
    since = day_start(day) if day else datetime(2000, 1, 1, tzinfo=timezone.utc)
    acts = []
    for key, engine, n, label, check in ACTIVITIES:
        try:
            done = bool(await check(u, since))
        except Exception:  # noqa: BLE001  one odd record never stops the window for the whole room
            log.exception("event window: checking %s for %s failed", key, u.get("_id"))
            done = False
        acts.append({"key": key, "engine": engine, "n": n, "label": label, "done": done})
    engines = {e: any(a["done"] for a in acts if a["engine"] == e) for e in ENGINES}
    return {"activities": acts, "engines": engines, "finished": all(engines.values())}


# ───────────────────────── the coach's checklist: done or not, and what they built ─────────────────────────
# The event's hands-on activities by their number on the checklist. 6 is two steps (deals with follow-ups, unpaid invoices):
# it counts as done when both are.
CHECKLIST = [
    (3, "Signed up and filled the questionnaire", ("signup",)),
    (4, "Website published", ("website",)),
    (5, "SOP written", ("sop",)),
    (6, "Pipeline, follow-ups and unpaid invoices", ("pipeline", "money")),
    (8, "Revenue Multiplier", ("multiplier",)),
    (9, "Website inquiries received", ("inquiries",)),
    (11, "Quotation made", ("quote",)),
    (13, "Brand kit and posts", ("brand",)),
    (14, "Dashboard opened", ("dashboard",)),
]


def _when(t) -> str:
    return _aware(t).astimezone(IST).strftime("%d %b, %I:%M %p") if isinstance(t, datetime) else ""


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


async def built(u: dict) -> dict:
    """{activity key: one line on what they made}, empty when they made nothing for it."""
    from .billing import inr
    from .sites import site_url
    ws, out = u["_id"], {}
    form = await db().signup_forms.find_one({"_id": ws}, {"at": 1})
    if form:
        out["signup"] = ("Questionnaire filled " + _when(form.get("at"))).strip()
    site = await db().sites.find_one({"owner_id": ws}, {"status": 1, "slug": 1})
    if site:
        out["website"] = f"Live at {site_url(site['slug'])}" if site.get("status") == "live" and site.get("slug") else "Made, not published yet"
    sops = [d.get("title") or "Untitled" async for d in db().kits.find({"ws": ws, "kind": "sop"}, {"title": 1}).sort("updated_at", -1).limit(3)]
    if sops:
        n = await db().kits.count_documents({"ws": ws, "kind": "sop"})
        out["sop"] = f"{_plural(n, 'SOP')}: " + ", ".join(sops) + (" …" if n > len(sops) else "")
    deals = [d async for d in db().leads.find({"owner_id": ws, "created_by": {"$exists": True}}, {"value": 1, "follow_up_on": 1}).limit(1000)]
    if deals:
        value = sum(float(d.get("value") or 0) for d in deals)
        fu = sum(1 for d in deals if d.get("follow_up_on"))
        out["pipeline"] = f"{_plural(len(deals), 'deal')}" + (f" worth {inr(round(value * 100))}" if value else "") + f", {fu} with a follow-up date"
    dues = [d async for d in db().dues.find({"ws": ws}, {"amount": 1, "status": 1}).limit(1000)]
    if dues:
        unpaid = [d for d in dues if d.get("status") == "due"]
        rem = await db().followup_auto.find_one({"_id": ws}, {"on": 1})
        out["money"] = f"{_plural(len(unpaid), 'unpaid invoice')}, {inr(sum(int(d.get('amount') or 0) for d in unpaid))} owed" + (
            "; payment reminders on" if (rem or {}).get("on") else "")
    lev = await db().levers.find_one({"_id": ws}, {"result": 1})
    if lev and lev.get("result"):
        r = lev["result"]
        out["multiplier"] = (f"{inr(round((r.get('revenue') or 0) * 100))} → {inr(round((r.get('new_revenue') or 0) * 100))} a year"
                             + (f" (+{r['growth_pct']}%)" if r.get("growth_pct") is not None else ""))
    n = sum([await db()[c].count_documents({"owner_id": ws, "source": "website"}) for c in ("leads", "test_leads")])
    if n:
        out["inquiries"] = f"{n} {'inquiry' if n == 1 else 'inquiries'} from the website"
    n = await db().quotes.count_documents({"ws": ws, "kind": "quote"})
    if n:
        out["quote"] = _plural(n, "quotation")
    kit = await db().brand_kits.find_one({"_id": ws}, {"messages": 1}) or {}
    posts = await db().sm_posts.count_documents({"owner_id": ws})
    if kit.get("messages") or posts:
        out["brand"] = ("Brand kit saved" if kit.get("messages") else "No brand kit yet") + f" · {_plural(posts, 'post')}"
    if isinstance(u.get("dashboard_seen_at"), datetime):
        out["dashboard"] = f"Last opened {_when(u['dashboard_seen_at'])}"
    return out


def event_day_of(u: dict, cohort: dict | None) -> date | None:
    """The day the owner's event ran: the window's day, else the cohort's workshop date. None: no event (any day counts)."""
    if not cohort:
        return None
    v = window_of(cohort).get("day") or cohort.get("workshop_date")
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


async def checklist(u: dict) -> dict:
    """For the coach: each numbered activity, done or not, with what they built, and whether they finished all six engines."""
    code = u.get("cohort") or (u.get("trial") or {}).get("cohort")
    cohort = await db().cohorts.find_one({"code": code}) if code else None
    day = event_day_of(u, cohort)
    p = await progress(u, day)
    done = {a["key"]: a["done"] for a in p["activities"]}
    made = await built(u)
    # all six: the same rule as the event's live board and its SIX list (event_board.py)
    from . import event_board
    built_six = event_board.builds_of((await event_board.steps_for([u]))[u["_id"]])
    items = []
    for n, label, keys in CHECKLIST:
        items.append({"n": n, "label": label, "done": all(done.get(k) for k in keys),
                      "built": " · ".join(made[k] for k in keys if made.get(k))})
    return {"items": items, "done": sum(1 for i in items if i["done"]), "total": len(items), "finished": all(built_six.values()),
            "engines": built_six, "cohort": code, "day": day.isoformat() if day else None}


async def mark_dashboard_seen(owner_id: str) -> None:
    """The owner (not a coach or admin looking at their hub) opened their dashboard. Written at most once an hour."""
    t = now()
    await db().users.update_one({"_id": owner_id, "$or": [{"dashboard_seen_at": None}, {"dashboard_seen_at": {"$lt": t - timedelta(hours=1)}}]},
                                {"$set": {"dashboard_seen_at": t}})


# ───────────────────────── who is an attendee ─────────────────────────
async def attendees(code: str) -> list[dict]:
    run_users = [r["user_id"] async for r in db().event_runs.find({"cohort": code, "user_id": {"$nin": [None, ""]}}, {"user_id": 1})]
    ors = [{"cohort": code}, {"trial.cohort": code}, {"welcome.cohort": code}]
    if run_users:
        ors.append({"_id": {"$in": run_users}})
    coach_phones = [c["phone"] async for c in db().coaches.find({"active": True}, {"phone": 1})]
    q = {"$or": ors, "team_of": None, "role": {"$nin": ["admin", "coach"]}, "deleting_at": None}
    if coach_phones:
        q["phone"] = {"$nin": coach_phones}
    return [u async for u in db().users.find(q)]


# ───────────────────────── the window ─────────────────────────
def window_of(cohort: dict) -> dict:
    return ((cohort or {}).get("event") or {}).get("window") or {}


def until_for(day: date, finished: bool, finisher_days: int = FINISHER_DAYS) -> datetime:
    return day_end(day + timedelta(days=finisher_days if finished else 0))


def _kept_longer(u: dict, until: datetime) -> bool:
    """A trial from elsewhere (a referral, a higher plan) that outlasts the window: never cut."""
    t = u.get("trial") or {}
    tu = t.get("until")
    if t.get("reason") == "event" or not isinstance(tu, datetime) or _aware(tu) <= now():
        return False
    return plans.rank(t.get("plan", "free")) > plans.rank("lite") or _aware(tu) >= until


async def preview(code: str, day: date, finisher_days: int = FINISHER_DAYS, limit: int = 500) -> dict:
    rows, counts = [], {"finished": 0, "left_early": 0, "paid": 0}
    for u in await attendees(code):
        if plans.is_paid(u):
            counts["paid"] += 1
            continue
        p = await progress(u, day)
        counts["finished" if p["finished"] else "left_early"] += 1
        if len(rows) < limit:
            rows.append({"id": u["_id"], "name": u.get("name") or "", "phone_ends": (u.get("phone") or "")[-4:], "finished": p["finished"],
                         "engines": p["engines"], "until": until_for(day, p["finished"], finisher_days).isoformat()})
    rows.sort(key=lambda r: (not r["finished"], r["name"].lower()))
    return {"counts": counts, "rows": rows, "finished_until": until_for(day, True, finisher_days).isoformat(),
            "left_early_until": until_for(day, False).isoformat()}


async def apply(code: str, day: date, by: str | None, finisher_days: int = FINISHER_DAYS, upgrade_only: bool = False) -> dict:
    """Sets every unpaid attendee's access to the window. upgrade_only: only attendees who now count as finished and
    don't have the finisher's window yet (the evening pass); nobody's access is shortened."""
    counts = {"finished": 0, "left_early": 0, "paid": 0, "kept_longer": 0, "unchanged": 0}
    for u in await attendees(code):
        if plans.is_paid(u):
            counts["paid"] += 1
            continue
        p = await progress(u, day)
        kind = "finished" if p["finished"] else "left_early"
        t = u.get("trial") or {}
        if upgrade_only and (kind != "finished" or (t.get("reason") == "event" and t.get("window") == "finished")):
            counts["unchanged"] += 1
            continue
        until = until_for(day, p["finished"], finisher_days)
        patch: dict = {}
        if (u.get("welcome") or {}).get("on"):     # the open-ended signup access ends with the window
            patch.update({"welcome.on": False, "welcome.changed_at": now(), "welcome.changed_by": by or "event_window"})
        if _kept_longer(u, until):
            counts["kept_longer"] += 1
        else:
            patch["trial"] = {"plan": "lite", "until": until, "reason": "event", "cohort": code, "window": kind,
                              "set_at": now(), "set_by": by or "event_window"}
            counts[kind] += 1
        if patch:
            await db().users.update_one({"_id": u["_id"]}, {"$set": patch})
        if "trial" in patch:
            when = until.astimezone(IST).strftime("%d %b")
            text = (f"Well done, you finished all six engines. OwnerDesk stays open for you until midnight on {when}. Everything you made is saved."
                    if kind == "finished" else
                    "OwnerDesk stays open for you until midnight tonight. Everything you made is saved. Finish all six engines "
                    "today to keep it for 7 more days.")
            try:   # one notice per attendee and kind, however often the window runs
                await db().notices.insert_one({"_id": f"evwin:{code}:{u['_id']}:{kind}", "user_id": u["_id"], "text": text, "read": False, "at": now()})
            except Exception:  # noqa: BLE001  already told
                pass
    await plans.load(force=True)
    return counts


async def tick(at: datetime | None = None) -> int:
    """Run by the scheduler every minute: the first pass at the saved time, the evening pass at FINAL_PASS. Each pass is
    claimed first, so several web workers never run it twice."""
    at = at or now()
    done = 0
    async for c in db().cohorts.find({"event.window.on": True, "event.window.state": {"$in": ["scheduled", "applied"]}}):
        w = window_of(c)
        day = date.fromisoformat(w["day"])
        final_at = datetime.combine(day, FINAL_PASS, tzinfo=IST)
        if w["state"] == "scheduled" and isinstance(w.get("run_at"), datetime) and _aware(w["run_at"]) <= at:
            claimed = await db().cohorts.update_one({"_id": c["_id"], "event.window.state": "scheduled"},
                                                    {"$set": {"event.window.state": "applying"}})
            if not claimed.modified_count:
                continue
            try:
                counts = await apply(c["code"], day, None, w.get("finisher_days") or FINISHER_DAYS)
            except Exception:
                await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window.state": "scheduled"}})   # the next minute tries again
                raise
            nxt = "applied" if at < final_at else "done"
            await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window.state": nxt, "event.window.applied_at": at,
                                                                       "event.window.counts": counts}})
            done += 1
        elif w["state"] == "applied" and at >= final_at:
            claimed = await db().cohorts.update_one({"_id": c["_id"], "event.window.state": "applied"},
                                                    {"$set": {"event.window.state": "final"}})
            if not claimed.modified_count:
                continue
            try:
                counts = await apply(c["code"], day, None, w.get("finisher_days") or FINISHER_DAYS, upgrade_only=True)
            except Exception:
                await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window.state": "applied"}})
                raise
            await db().cohorts.update_one({"_id": c["_id"]}, {"$set": {"event.window.state": "done", "event.window.final_at": at,
                                                                       "event.window.final_counts": counts}})
            done += 1
    return done
