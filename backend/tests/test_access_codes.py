"""Paid only: a new signup's hub stays shut until they pay or enter an access code, which opens it until one real end time.
Every name and number here is invented."""
import asyncio
from datetime import datetime, timedelta

from app import plans
from app.db import IST, db, now
from tests.conftest import PROFILE, go_live, new_owner

ADMIN = "9999900000"


def ist(**ahead) -> str:
    return (datetime.now(IST) + timedelta(**ahead)).strftime("%Y-%m-%dT%H:%M")


async def admin_with(code="WEBINAR27", paid=True, **body):
    a = await new_owner(ADMIN)
    if paid:
        assert (await a.patch("/api/admin/config/ui", json={"welcome_paid": True})).status_code == 200
    if code:
        r = await a.post("/api/admin/access-codes", json={"code": code, "ends_at": ist(hours=8), "max_uses": 100, **body})
        assert r.status_code == 200, r.text
    return a


async def me(c):
    return (await c.get("/api/me")).json()


async def uid(c):
    return (await me(c))["user"]["id"]


async def end_now(c):
    await db().users.update_one({"_id": await uid(c)}, {"$set": {"trial.until": now() - timedelta(seconds=1)}})


async def test_a_new_signup_is_shut_out_until_the_code_and_again_after_it(client):
    a = await admin_with(tokens=40, images=5)
    assert (await a.patch("/api/admin/config/features/brochures", json={"on": True, "paid_only": True})).status_code == 200      # as on the live hub
    c = await new_owner("9838300001")
    m = await me(c)
    assert m["paywall"] == {"ended": False} and m["code_access"] is None
    assert [k for k, on in m["features"].items() if on] == ["home", "plans_billing"]
    r = await c.get("/api/leads")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "paywall"
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200          # the details asked for at signup
    assert (await c.get("/api/inputs")).status_code == 200
    assert (await c.get("/api/signup-form")).status_code == 200                      # the questionnaire comes first too
    assert (await c.get("/api/billing")).status_code == 200                          # and they can always pay

    r = await c.post("/api/access-code", json={"code": " webinar-27 "})
    assert r.status_code == 200
    m = await me(c)
    assert m["paywall"] is None and m["code_access"]["until"] == r.json()["until"]
    assert m["features"]["website"] and m["features"]["brochures"] and m["runs"]["left"] == 40 and m["images"]["allowance"] == 5
    assert m["paid"] is False
    site = await go_live(c)

    await end_now(c)
    m = await me(c)
    assert m["paywall"] == {"ended": True} and m["code_access"] is None and (await c.get("/api/leads")).status_code == 403
    assert (await c.post("/api/access-code", json={"code": "WEBINAR27"})).status_code == 409      # once for each account
    assert await db().sites.count_documents({"status": "live"}) == 1 and site                       # nothing is deleted

    await db().users.update_one({"_id": await uid(c)}, {"$set": {"access.lite": now() + timedelta(days=30)}})      # they pay
    m = await me(c)
    assert m["paywall"] is None and m["code_access"] is None and m["paid"] and (await c.get("/api/leads")).status_code == 200
    assert m["business_name"] == PROFILE["name"]


async def test_pages_the_event_does_not_use_stay_locked_on_a_code_until_they_pay(client):
    a = await admin_with()
    for k in plans.CODE_LOCKED + ("crm", "pipeline", "quotations", "money_owed", "inquiry_desk", "smart_dashboard"):      # in Membership and on, as on the live hub
        assert (await a.patch(f"/api/admin/config/features/{k}", json={"on": True, "tier": "lite"})).status_code == 200
    c = await new_owner("9838300011")
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200
    assert (await c.post("/api/access-code", json={"code": "WEBINAR27"})).status_code == 200
    m = await me(c)
    assert {k for k, v in m["feature_locks"].items() if v["lock"] == "code"} == set(plans.CODE_LOCKED)
    assert not any(m["features"][k] for k in plans.CODE_LOCKED)
    for path in ("/api/expenses", "/api/win-back", "/api/lead-magnet"):
        assert (await c.get(path)).status_code == 403, path
    # what the event uses still works, follow-ups (which run on the CRM) included
    assert all(m["features"][k] for k in ("website", "inquiry_desk", "pipeline", "quotations", "money_owed", "smart_dashboard", "sop_library", "crm"))
    assert (await c.get("/api/crm/followups")).status_code == 200
    user = await db().users.find_one({"_id": await uid(c)})
    shown = {i["key"]: i["lock"] for g in plans.engine_menu(user, "owner") for i in g["items"] if i["locked"]}
    assert shown["win_back"] == shown["expenses"] == "code"

    r = await a.patch("/api/admin/config/features/win_back", json={"code_locked": False})      # the admin can open one
    assert r.status_code == 200 and (await me(c))["features"]["win_back"]
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"access.lite": now() + timedelta(days=30)}})     # they pay
    m = await me(c)
    assert all(m["features"][k] for k in plans.CODE_LOCKED) and not any(v["lock"] == "code" for v in m["feature_locks"].values())


async def test_code_locks_touch_nobody_else(client):
    a = await admin_with(code=None, paid=False)
    for k in plans.CODE_LOCKED:
        await a.patch(f"/api/admin/config/features/{k}", json={"on": True, "tier": "lite"})
    c = await new_owner("9838300012")
    await db().users.update_one({"_id": await uid(c)}, {"$set": {"welcome": {"on": True, "at": now()}}})
    m = await me(c)
    assert all(m["features"][k] for k in plans.CODE_LOCKED)


async def test_owners_from_before_keep_what_they_have(client):
    old = await new_owner("9838300002")
    await db().users.update_one({"_id": await uid(old)}, {"$set": {"welcome": {"on": True, "only": "starter", "at": now()}}})
    before = (await me(old))["features"]
    await admin_with()
    m = await me(old)
    assert m["paywall"] is None and m["features"] == before
    r = await old.post("/api/access-code", json={"code": "WEBINAR27"})
    assert r.status_code == 409 and "already open" in r.json()["detail"]
    assert (await db().access_codes.find_one({"_id": "WEBINAR27"}))["uses"] == 0


async def test_wrong_ended_and_switched_off_codes_open_nothing(client):
    a = await admin_with()
    c = await new_owner("9838300003")
    assert (await c.post("/api/access-code", json={"code": "WEBINAR28"})).status_code == 400
    assert (await c.post("/api/access-code", json={"code": "--"})).status_code == 400
    assert (await a.patch("/api/admin/access-codes/WEBINAR27", json={"on": False})).status_code == 200
    assert (await c.post("/api/access-code", json={"code": "WEBINAR27"})).status_code == 400
    await a.patch("/api/admin/access-codes/WEBINAR27", json={"on": True})
    await db().access_codes.update_one({"_id": "WEBINAR27"}, {"$set": {"ends_at": now() - timedelta(minutes=1)}})
    assert (await c.post("/api/access-code", json={"code": "WEBINAR27"})).status_code == 400
    assert (await me(c))["paywall"]
    for _ in range(6):
        await c.post("/api/access-code", json={"code": "GUESS99"})
    assert (await c.post("/api/access-code", json={"code": "GUESS99"})).status_code == 429


async def test_the_last_place_goes_to_one_person(client):
    await admin_with(max_uses=2)
    people = [await new_owner(f"98383001{i:02d}") for i in range(6)]
    got = await asyncio.gather(*(p.post("/api/access-code", json={"code": "WEBINAR27"}) for p in people))
    assert sorted(r.status_code for r in got) == [200, 200, 409, 409, 409, 409]
    assert (await db().access_codes.find_one({"_id": "WEBINAR27"}))["uses"] == 2 == await db().access_code_uses.count_documents({})


async def test_a_new_end_time_moves_everyone_who_used_the_code(client):
    a = await admin_with()
    c = await new_owner("9838300004")
    await c.post("/api/access-code", json={"code": "WEBINAR27"})
    r = await a.patch("/api/admin/access-codes/WEBINAR27", json={"ends_at": ist(hours=20)})
    assert r.status_code == 200 and (await me(c))["code_access"]["until"] == r.json()["ends_at"]
    assert (await a.patch("/api/admin/access-codes/WEBINAR27", json={"ends_at": ist(hours=-1)})).status_code == 400


async def test_event_links_and_invites_do_not_go_around_the_paywall(client):
    a = await admin_with(code=None)
    friend = await new_owner("9838300005")
    await db().users.update_one({"_id": await uid(friend)}, {"$set": {"ref_code": "FRIEND7"}})
    await db().cohorts.insert_one({"_id": "EVT-1", "code": "EVT-1", "name": "Event", "event": {"open": True, "ai": True}})
    assert (await client.get("/api/public/invite/FRIEND7")).json()["trial_days"] == 0       # and the invite page doesn't promise free days
    for phone, extra in (("9838300006", {"cohort": "EVT-1"}), ("9838300007", {"ref": "FRIEND7", "src": "invite"})):
        c = await new_owner(phone, **extra)
        assert (await me(c))["paywall"], extra
    assert a


async def test_only_super_admins_make_codes(client):
    c = await new_owner("9838300008")
    assert (await c.get("/api/admin/access-codes")).status_code == 403
    assert (await c.post("/api/admin/access-codes", json={"code": "MINE1", "ends_at": ist(days=1)})).status_code == 403


async def test_admins_and_invited_team_members_never_meet_the_paywall(client):
    a = await admin_with(code=None)
    assert (await me(a))["paywall"] is None
    boss = await new_owner("9838300009")
    await db().team_invites.insert_one({"_id": "i1", "owner_id": await uid(boss), "phone": "+919838300010", "status": "pending", "role": "staff", "name": "Ravi"})
    await new_owner("9838300010")
    assert not (await db().users.find_one({"phone": "+919838300010"})).get("paywall")


def test_a_code_never_changes_a_paying_member():
    u = {"plan": "lite", "paywall": True, "trial": {"plan": "lite", "until": now() + timedelta(hours=1), "reason": "code", "runs": 5}}
    assert plans.code_trial(u) is None and not plans.walled(u) and plans.monthly_runs(u) == plans.PLANS["lite"]["runs"]
