"""The access window after a one-day event (app/event_window.py): finishers keep OwnerDesk for 7 more days, everyone else
until midnight on the event day; paying members untouched; the open-ended signup access closes with it; it runs by itself
at the saved time and again in the evening for late finishers, never twice and never shortening anyone.
Every business and number here is made up."""
from datetime import datetime, time as dtime, timedelta

from app import event_window as ew, plans
from app.agents import scheduler
from app.db import IST, db, now
from tests.conftest import new_owner

ADMIN = "9999900000"
CODE = "ONE-DAY-01"


def today():
    return now().astimezone(IST).date()


async def setup_cohort():
    admin = await new_owner(ADMIN)
    r = await admin.post("/api/admin/cohorts", json={"code": CODE, "name": "One-day event", "workshop_date": today().isoformat()})
    assert r.status_code in (200, 201), r.text
    return admin


async def attendee(uid: str, phone: str, finished: bool, **extra) -> dict:
    """An attendee on the signup access (the full hub, no end date), with every engine done or only the website."""
    u = {"_id": uid, "phone": phone, "name": f"Invented {uid}", "plan": "free", "role": "owner", "cohort": CODE, "team_of": None,
         "session_version": 0, "created_at": now(), "welcome": {"on": True, "at": now()}, "ref_code": f"REF-{uid}", **extra}
    await db().users.insert_one(u)
    await db().sites.insert_one({"_id": f"site-{uid}", "owner_id": uid, "slug": uid, "status": "live"})
    if finished:
        await db().kits.insert_one({"_id": f"sop-{uid}", "ws": uid, "kind": "sop", "title": "Opening the shop"})
        await db().leads.insert_one({"_id": f"deal-{uid}", "owner_id": uid, "name": "Invented Buyer", "created_by": uid, "status": "new"})
        await db().quotes.insert_one({"_id": f"q-{uid}", "ws": uid, "kind": "quote", "customer": {"name": "Invented Buyer"}})
        await db().brand_kits.insert_one({"_id": uid, "messages": {"core": "Fresh every morning"}})
        await db().users.update_one({"_id": uid}, {"$set": {"dashboard_seen_at": now()}})
    return await db().users.find_one({"_id": uid})


async def test_finishers_keep_seven_days_and_everyone_else_until_midnight(client):
    admin = await setup_cohort()
    await attendee("ew-fin", "+919833077001", finished=True)
    await attendee("ew-early", "+919833077002", finished=False)
    await attendee("ew-paid", "+919833077003", finished=False, sub={"status": "active"})
    await db().users.insert_one({"_id": "ew-other", "phone": "+919833077004", "plan": "free", "cohort": "SOMEONE-ELSE", "welcome": {"on": True},
                                  "ref_code": "REF-ew-other"})

    pv = (await admin.get(f"/api/admin/event/{CODE}/window")).json()
    assert pv["preview"]["counts"] == {"finished": 1, "left_early": 1, "paid": 1}
    fin_row = next(r for r in pv["preview"]["rows"] if r["id"] == "ew-fin")
    assert all(fin_row["engines"].values())

    r = await admin.post(f"/api/admin/event/{CODE}/window/apply", json={"day": today().isoformat()})
    assert r.status_code == 200, r.text
    assert r.json()["counts"]["finished"] == 1 and r.json()["counts"]["left_early"] == 1 and r.json()["counts"]["paid"] == 1

    fin, early = await db().users.find_one({"_id": "ew-fin"}), await db().users.find_one({"_id": "ew-early"})
    midnight = datetime.combine(today(), dtime(23, 59, 59), tzinfo=IST)
    assert fin["trial"]["until"] == midnight + timedelta(days=7) and fin["trial"]["window"] == "finished"
    assert early["trial"]["until"] == midnight and early["trial"]["window"] == "left_early"
    assert not fin["welcome"]["on"] and not early["welcome"]["on"]          # the open-ended signup access closed with it

    # until the window ends both have Membership; after it, the early leaver is Free and the finisher still has it
    assert plans.effective_plan(early) == "lite" and plans.effective_plan(fin) == "lite"
    assert plans.effective_plan(early, midnight + timedelta(minutes=1)) == "free"
    assert plans.effective_plan(fin, midnight + timedelta(days=6)) == "lite"
    assert plans.effective_plan(fin, midnight + timedelta(days=7, minutes=1)) == "free"

    paid = await db().users.find_one({"_id": "ew-paid"})
    assert "trial" not in paid and paid["welcome"]["on"]                     # paying members aren't touched
    assert (await db().users.find_one({"_id": "ew-other"}))["welcome"]["on"]   # another cohort isn't touched
    assert await db().sites.count_documents({"owner_id": "ew-early"}) == 1    # nothing they made is deleted

    # each is told once, however often it runs
    await admin.post(f"/api/admin/event/{CODE}/window/apply", json={"day": today().isoformat()})
    assert await db().notices.count_documents({"user_id": "ew-fin", "_id": {"$regex": "^evwin:"}}) == 1
    assert await db().notices.count_documents({"user_id": "ew-early", "_id": {"$regex": "^evwin:"}}) == 1


async def test_it_runs_by_itself_at_the_saved_time_then_gives_late_finishers_their_seven_days(client):
    admin = await setup_cohort()
    await attendee("ew-a", "+919833077011", finished=False)
    d = today()
    r = await admin.put(f"/api/admin/event/{CODE}/window", json={"on": True, "day": d.isoformat(), "time": "18:30"})
    assert r.status_code == 200, r.text
    assert r.json()["window"]["state"] == "scheduled"

    run_at = datetime.combine(d, dtime(18, 30), tzinfo=IST)
    assert await ew.tick(run_at - timedelta(minutes=1)) == 0                 # not yet
    assert "trial" not in await db().users.find_one({"_id": "ew-a"})
    out = await scheduler.tick(run_at + timedelta(seconds=5))               # the scheduler's minute
    assert out["event_windows"] == 1
    assert await ew.tick(run_at + timedelta(minutes=1)) == 0                 # never twice
    a = await db().users.find_one({"_id": "ew-a"})
    assert a["trial"]["window"] == "left_early"

    # they finish the rest in the evening: the 23:45 pass gives them the 7 days
    await db().kits.insert_one({"_id": "sop-ew-a", "ws": "ew-a", "kind": "sop", "title": "Packing an order"})
    await db().leads.insert_one({"_id": "deal-ew-a", "owner_id": "ew-a", "name": "Invented Buyer", "created_by": "ew-a", "status": "new"})
    await db().quotes.insert_one({"_id": "q-ew-a", "ws": "ew-a", "kind": "quote"})
    await db().sm_posts.insert_one({"_id": "p-ew-a", "owner_id": "ew-a"})
    await db().users.update_one({"_id": "ew-a"}, {"$set": {"dashboard_seen_at": now()}})
    final_at = datetime.combine(d, ew.FINAL_PASS, tzinfo=IST)
    assert await ew.tick(final_at - timedelta(minutes=1)) == 0
    assert await ew.tick(final_at) == 1
    a = await db().users.find_one({"_id": "ew-a"})
    assert a["trial"]["window"] == "finished" and a["trial"]["until"] == datetime.combine(d + timedelta(days=7), dtime(23, 59, 59), tzinfo=IST)
    c = await db().cohorts.find_one({"code": CODE})
    assert c["event"]["window"]["state"] == "done"
    assert await ew.tick(final_at + timedelta(minutes=5)) == 0


async def test_the_evening_pass_never_shortens_anyone(client):
    await setup_cohort()
    await attendee("ew-b", "+919833077021", finished=True)
    d = today()
    await ew.apply(CODE, d, None)
    # the dashboard visit no longer counts (say the record was changed): the evening pass leaves the finisher as they are
    await db().users.update_one({"_id": "ew-b"}, {"$unset": {"dashboard_seen_at": ""}})
    counts = await ew.apply(CODE, d, None, upgrade_only=True)
    assert counts["unchanged"] == 1
    assert (await db().users.find_one({"_id": "ew-b"}))["trial"]["window"] == "finished"


async def test_a_longer_trial_from_elsewhere_is_kept_but_the_signup_access_still_closes(client):
    await setup_cohort()
    long_until = now() + timedelta(days=30)
    await attendee("ew-ref", "+919833077031", finished=False, trial={"plan": "lite", "until": long_until, "reason": "referral"})
    counts = await ew.apply(CODE, today(), None)
    assert counts["kept_longer"] == 1
    u = await db().users.find_one({"_id": "ew-ref"})
    assert u["trial"]["reason"] == "referral" and abs((u["trial"]["until"] - long_until).total_seconds()) < 1
    assert not u["welcome"]["on"]


async def test_opening_the_dashboard_counts_for_the_owner(client):
    owner = await new_owner("9833077041", cohort=CODE)
    me = (await owner.get("/api/me")).json()
    uid = me["user"]["id"]
    assert (await owner.get("/api/dashboard")).status_code == 200
    u = await db().users.find_one({"_id": uid})
    assert isinstance(u.get("dashboard_seen_at"), datetime)
    p = await ew.progress(u, today())
    assert p["engines"]["data"] and not p["finished"]


async def test_saving_the_event_settings_keeps_the_window(client):
    admin = await setup_cohort()
    d = today().isoformat()
    assert (await admin.put(f"/api/admin/event/{CODE}/window", json={"on": True, "day": d, "time": "19:00"})).status_code == 200
    r = await admin.put(f"/api/admin/event/{CODE}", json={"open": True, "ai": True, "pack_cap": 400, "ai_cap": 300})
    assert r.status_code == 200, r.text
    w = (await admin.get(f"/api/admin/event/{CODE}/window")).json()["window"]
    assert w["on"] and w["time"] == "19:00" and w["state"] == "scheduled"


async def test_only_admins_set_the_window(client):
    await setup_cohort()
    owner = await new_owner("9833077051")
    assert (await owner.get(f"/api/admin/event/{CODE}/window")).status_code == 403
    assert (await owner.post(f"/api/admin/event/{CODE}/window/apply", json={})).status_code == 403
