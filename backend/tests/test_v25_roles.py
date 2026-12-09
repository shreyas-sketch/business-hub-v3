"""v2.5: super admin, admin and coach. Every person, business and number here is invented."""
from datetime import timedelta

from app import backoffice as bo
from app.config import settings
from app.db import db, now
from tests.conftest import new_owner
from tests.v24_helpers import owner_id, v24_member

SUPER = "+919999900000"     # ADMIN_PHONES in conftest
DEV = "+919999900001"
COACH = "9800500001"


async def test_without_a_super_admin_list_every_admin_is_a_super_admin(client):
    a = await new_owner(SUPER)
    me = (await a.get("/api/me")).json()
    assert me["user"]["role"] == "admin" and me["user"]["level"] == "superadmin"
    assert (await a.get("/api/admin/payments")).status_code == 200     # super admin only


async def test_an_admin_cant_change_prices_plans_or_payments_but_a_super_admin_can(client):
    old = (settings.admin_phones, settings.superadmin_phones)
    try:
        object.__setattr__(settings, "admin_phones", (DEV,))
        object.__setattr__(settings, "superadmin_phones", (SUPER,))
        dev, boss = await new_owner(DEV), await new_owner(SUPER)
        assert (await dev.get("/api/me")).json()["user"]["level"] == "admin"
        assert (await boss.get("/api/me")).json()["user"]["level"] == "superadmin"
        member = await v24_member("9800500002")
        mid = await owner_id(member)
        # the admin team sees owners and the admin pages
        assert (await dev.get("/api/admin/users")).status_code == 200
        assert (await dev.get(f"/api/admin/owners/{mid}")).status_code == 200
        # but plans, free AI runs, prices and payments are the super admin's
        assert (await dev.patch(f"/api/admin/users/{mid}", json={"plan": "growth"})).status_code == 403
        assert (await dev.get("/api/admin/payments")).status_code == 403
        assert (await dev.patch("/api/admin/config/plans/lite", json={"price_minor": 100})).status_code == 403
        assert (await boss.patch(f"/api/admin/users/{mid}", json={"plan": "growth"})).status_code == 200
        # taking a number off the list takes the access away on the next request
        object.__setattr__(settings, "admin_phones", ())
        assert (await dev.get("/api/admin/users")).status_code == 403
    finally:
        object.__setattr__(settings, "admin_phones", old[0])
        object.__setattr__(settings, "superadmin_phones", old[1])


async def _coach_with_client(admin, member_id: str):
    r = await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})
    assert r.status_code == 200, r.text
    cid = r.json()["coaches"][0]["id"]
    assert (await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": [member_id]})).status_code == 200
    coach = await new_owner(COACH, name="Invented Coach")
    return coach, cid


async def test_a_coach_sees_only_their_own_clients(client):
    admin = await new_owner(SUPER)
    mine, other = await v24_member("9800500003"), await v24_member("9800500004")
    mine_id, other_id = await owner_id(mine), await owner_id(other)
    coach, _ = await _coach_with_client(admin, mine_id)
    me = (await coach.get("/api/me")).json()
    assert me["user"]["role"] == "coach" and me["user"]["level"] == "coach"
    ids = [c["id"] for c in (await coach.get("/api/coach/clients")).json()["clients"]]
    assert ids == [mine_id]
    assert (await coach.get(f"/api/coach/clients/{other_id}")).status_code == 404
    assert (await coach.post(f"/api/view/{other_id}")).status_code == 403
    # a coach has no admin pages
    assert (await coach.get("/api/admin/users")).status_code == 403


async def test_the_admin_can_find_an_owner_to_give_a_coach(client):
    # Admin → Coaches → "Add clients one by one" searches here. It used to be /api/admin/owners/find, which admin.py's
    # /api/admin/owners/{user_id} answered first ("Owner not found"), so no owner could ever be found or assigned.
    admin = await new_owner(SUPER)
    member = await v24_member("9800500005")
    mid = await owner_id(member)
    r = await admin.get("/api/admin/owner-search", params={"q": "500005"})
    assert r.status_code == 200, r.text
    assert mid in [o["id"] for o in r.json()["owners"]]
    assert (await member.get("/api/admin/owner-search", params={"q": "500005"})).status_code == 403


async def test_a_whole_event_batch_can_be_given_to_a_coach(client):
    admin = await new_owner(SUPER)
    assert (await admin.post("/api/admin/cohorts", json={"code": "PUNE-NOV", "name": "Pune November"})).status_code == 200
    a = await v24_member("9800500005")
    aid = await owner_id(a)
    await db().users.update_one({"_id": aid}, {"$set": {"cohort": "PUNE-NOV"}})
    r = await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})
    cid = r.json()["coaches"][0]["id"]
    assert (await admin.post(f"/api/admin/coaches/{cid}/cohorts", json={"cohort": "pune-nov"})).status_code == 200
    coach = await new_owner(COACH)
    assert [c["id"] for c in (await coach.get("/api/coach/clients")).json()["clients"]] == [aid]


async def test_in_a_clients_hub_a_coach_sees_everything_but_changes_only_the_setup(client):
    admin = await new_owner(SUPER)
    member = await v24_member("9800500006")
    mid = await owner_id(member)
    await db().users.update_one({"_id": mid}, {"$set": {"access.growth": now() + timedelta(days=30)}})
    coach, _ = await _coach_with_client(admin, mid)
    assert (await coach.post(f"/api/view/{mid}")).status_code == 200
    me = (await coach.get("/api/me")).json()
    assert me["viewing"]["client_id"] == mid and me["user"]["role"] == "owner" and me["business_name"]
    # reading: the client's own data, money included
    assert (await coach.get("/api/business")).json()["name"] == (await member.get("/api/business")).json()["name"]
    assert (await coach.get("/api/money")).status_code == 200
    # setup content can change, and the owner is told
    b = (await member.get("/api/business")).json()
    r = await coach.put("/api/business", json={**{k: b[k] for k in ("name", "city", "industry", "offers", "ideal_customer", "why_us", "proof",
                                                                      "whatsapp", "email", "language")}, "ideal_customer": "Invented families in Pune"})
    assert r.status_code == 200, r.text
    assert (await member.get("/api/business")).json()["ideal_customer"] == "Invented families in Pune"
    assert await db().audit_log.count_documents({"client": mid, "action": "change"}) == 1
    notes = (await member.get("/api/me")).json()["notices"]
    assert any("made changes in your hub" in n["text"] for n in notes)
    # but not money, contacts, messages or plans
    for method, path, body in [("post", "/api/money", {"customer": "Invented Buyer", "amount": 1000, "due_date": "2026-12-01"}),
                               ("post", "/api/crm/deals", {"name": "Invented Buyer", "phone": "98111 30001"}),
                               ("post", "/api/billing/checkout", {"tier": "growth"}),
                               ("post", "/api/site/publish", None)]:
        r = await getattr(coach, method)(path, json=body) if body is not None else await getattr(coach, method)(path)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "view_only", (path, r.text)
    # leaving the client's hub
    assert (await coach.post("/api/view/exit")).status_code == 200
    assert (await coach.get("/api/me")).json()["viewing"] is None


async def test_a_removed_coach_loses_access_at_once(client):
    admin = await new_owner(SUPER)
    member = await v24_member("9800500007")
    mid = await owner_id(member)
    coach, cid = await _coach_with_client(admin, mid)
    assert (await coach.post(f"/api/view/{mid}")).status_code == 200
    assert (await admin.delete(f"/api/admin/coaches/{cid}")).status_code == 200
    assert (await coach.get("/api/coach/clients")).status_code == 403
    r = await coach.get("/api/business")
    assert r.status_code in (200, 400)       # no longer the client's hub: their own (empty) one
    assert await bo.level((await db().users.find_one({"phone": "+91" + COACH}))) is None


async def test_an_owner_with_a_stray_view_cookie_is_not_affected(client):
    a, b = await v24_member("9800500008"), await v24_member("9800500009")
    bid = await owner_id(b)
    a.cookies.set(bo.VIEW_COOKIE, bid, domain="hub.example.in")
    me = (await a.get("/api/me")).json()
    assert me["viewing"] is None and me["user"]["id"] != bid
    r = await a.put("/api/prospects/kinds", json={"kinds": ["invented builders"]})
    assert r.status_code in (200, 403) and (r.status_code != 403 or r.json()["detail"].get("code") != "view_only")


async def test_a_refused_or_failed_change_in_a_clients_hub_is_not_logged_or_told(client):
    """A change that doesn't go through (an owner-only HSN confirm, a bad body) leaves no "Changed …" line and no notice."""
    admin = await new_owner(SUPER)
    member = await v24_member("9800500011")
    mid = await owner_id(member)
    await db().users.update_one({"_id": mid}, {"$set": {"access.growth": now() + timedelta(days=30)}})
    coach, _ = await _coach_with_client(admin, mid)
    assert (await coach.post(f"/api/view/{mid}")).status_code == 200
    before = await db().audit_log.count_documents({"client": mid, "action": "change"})
    # allowed path, refused inside: only the owner confirms a code
    r = await coach.post("/api/quotes/saved-items", json={"name": "Invented part", "unit": "nos", "gst": 18, "hsn": "9988", "confirmed": True})
    assert r.status_code == 403, r.text
    # allowed path, bad body
    assert (await coach.put("/api/business", json={"name": ""})).status_code == 422
    assert await db().audit_log.count_documents({"client": mid, "action": "change"}) == before
    notes = (await member.get("/api/me")).json()["notices"]
    assert not any("made changes in your hub" in n["text"] for n in notes)
    # the same item without confirming goes through, and is logged once with one notice
    r = await coach.post("/api/quotes/saved-items", json={"name": "Invented part", "unit": "nos", "gst": 18, "hsn": "9988"})
    assert r.status_code == 200, r.text
    assert await db().audit_log.count_documents({"client": mid, "action": "change"}) == before + 1
    texts = [n["text"] for n in (await member.get("/api/me")).json()["notices"] if "made changes in your hub" in n["text"]]
    assert len(texts) == 1 and texts[0].startswith("Your coach ")


async def test_the_teams_notice_has_no_name_glued_on_and_coaches_arent_listed_as_owners(client):
    admin = await new_owner(SUPER)
    member = await v24_member("9800500012")
    mid = await owner_id(member)
    await db().users.update_one({"_id": mid}, {"$set": {"access.growth": now() + timedelta(days=30)}})
    coach, _ = await _coach_with_client(admin, mid)
    coach_id = (await coach.get("/api/me")).json()["user"]["id"]
    listed = [c["id"] for c in (await admin.get("/api/coach/clients")).json()["clients"]]
    assert mid in listed and coach_id not in listed
    assert (await admin.post(f"/api/view/{mid}")).status_code == 200
    b = (await member.get("/api/business")).json()
    r = await admin.put("/api/business", json={**{k: b[k] for k in ("name", "city", "industry", "offers", "ideal_customer", "why_us", "proof",
                                                                      "whatsapp", "email", "language")}, "why_us": "Invented same-day service"})
    assert r.status_code == 200, r.text
    texts = [n["text"] for n in (await member.get("/api/me")).json()["notices"] if "made changes in your hub" in n["text"]]
    assert texts and all(t.startswith("The OwnerDesk team made changes") for t in texts)
