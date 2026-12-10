"""Deleting an owner's account (super admins). Every person, business and number here is invented."""
from app.config import settings
from app.db import db, now
from app.services import new_id
from tests.conftest import new_owner
from tests.test_v25_blueprint import PERSONAS
from tests.v24_helpers import owner_id, v24_member

SUPER = "+919999900000"     # ADMIN_PHONES in conftest
GONE, KEPT, MEMBER = "9800600001", "9800600002", "9800600003"


async def _owner_with_data(admin, phone: str):
    """An owner with a team login, sign-up answers, a customer, a file, a usage counter, a payment and a coach note."""
    c = await v24_member(phone)
    uid = await owner_id(c)
    assert (await admin.patch(f"/api/admin/users/{uid}", json={"plan": "growth"})).status_code == 200
    assert (await c.post("/api/signup-form", json={"answers": PERSONAS["A"][0]})).status_code == 200
    r = await c.post("/api/customers", json={"name": "Invented Customer", "phone": "9800600099"})
    assert r.status_code in (200, 201), r.text
    await db().files.insert_one({"_id": new_id(), "owner_id": uid, "filename": "x.pdf", "data": b"x", "created_at": now()})
    await db().growth_usage.insert_one({"_id": f"{uid}:posts:2026-12", "n": 3})
    await db().payments.insert_one({"_id": new_id(), "user_id": uid, "status": "paid", "amount_minor": 199900, "at": now()})
    await db().coach_notes.insert_one({"_id": new_id(), "ws": uid, "text": "Invented note", "at": now()})
    return c, uid


async def test_a_super_admin_sees_what_goes_then_deletes_it_all_and_nothing_of_anyone_else(client):
    admin = await new_owner(SUPER)
    gone, gid = await _owner_with_data(admin, GONE)
    kept, kid = await _owner_with_data(admin, KEPT)
    assert (await gone.post("/api/team/invites", json={"phone": MEMBER, "name": "Invented Member", "role": "staff"})).status_code == 200
    member = await new_owner(MEMBER)
    mid = (await member.get("/api/me")).json()["user"]["id"]

    p = (await admin.get(f"/api/admin/owners/{gid}/delete")).json()
    assert p["team"] == 1 and p["blocked"] is None and p["records"] > 5
    for c in ("users", "businesses", "signup_forms", "files", "growth_usage", "coach_notes"):
        assert p["by_collection"].get(c), c
    assert "payments" not in p["by_collection"] and "payments" in p["kept"]
    assert await db().users.count_documents({"_id": gid}) == 1      # looking deletes nothing

    # the phone number must be typed to confirm
    assert (await admin.post(f"/api/admin/owners/{gid}/delete", json={"confirm_phone": KEPT})).status_code == 400
    r = await admin.post(f"/api/admin/owners/{gid}/delete", json={"confirm_phone": "+91 " + GONE})
    assert r.status_code == 200, r.text
    assert r.json()["records"] >= p["records"] - 2      # the blueprint may still have been being written when we looked

    for c in await db().list_collection_names():
        if c in ("payments", "audit_log"):
            continue
        left = await db()[c].count_documents({"$or": [{"ws": {"$in": [gid, mid]}}, {"owner_id": {"$in": [gid, mid]}},
                                                      {"user_id": {"$in": [gid, mid]}}, {"_id": {"$in": [gid, mid]}},
                                                      {"_id": {"$regex": f"^{gid}:"}}, {"team_of": gid}]})
        assert left == 0, c
    assert await db().payments.count_documents({"user_id": gid}) == 1     # OwnerDesk's money records stay
    log = await db().audit_log.find_one({"client": gid, "action": "account_deleted"})
    assert log and log["detail"]["phone_ends"] == GONE[-4:] and log["detail"]["team"] == 1

    # they and their team are logged out; the other owner has everything
    assert (await gone.get("/api/me")).status_code == 401
    assert (await member.get("/api/me")).status_code == 401
    assert (await kept.get("/api/me")).status_code == 200
    for c in ("users", "businesses", "signup_forms", "files", "growth_usage", "coach_notes"):
        assert await db()[c].count_documents({"$or": [{"_id": kid}, {"owner_id": kid}, {"ws": kid}, {"_id": {"$regex": f"^{kid}:"}}]}), c
    assert (await admin.get(f"/api/admin/owners/{gid}")).status_code == 404

    # the same number can sign up again and starts empty
    again = await new_owner(GONE)
    me = (await again.get("/api/me")).json()
    assert me["user"]["id"] != gid
    assert await db().businesses.count_documents({"owner_id": me["user"]["id"]}) == 0
    assert await db().signup_forms.count_documents({"_id": me["user"]["id"]}) == 0


async def test_who_can_delete_and_what_is_refused(client):
    old = (settings.admin_phones, settings.superadmin_phones)
    try:
        object.__setattr__(settings, "admin_phones", (SUPER, "+919999900001"))
        object.__setattr__(settings, "superadmin_phones", (SUPER,))
        boss, dev = await new_owner(SUPER), await new_owner("+919999900001")
        c = await v24_member(GONE)
        uid = await owner_id(c)
        # an admin who isn't a super admin, a coach and the owner can't
        assert (await dev.get(f"/api/admin/owners/{uid}/delete")).status_code == 403
        assert (await dev.post(f"/api/admin/owners/{uid}/delete", json={"confirm_phone": GONE})).status_code == 403
        assert (await c.post(f"/api/admin/owners/{uid}/delete", json={"confirm_phone": GONE})).status_code == 403
        # not yourself, not another admin
        boss_id = (await boss.get("/api/me")).json()["user"]["id"]
        dev_id = (await dev.get("/api/me")).json()["user"]["id"]
        assert (await boss.get(f"/api/admin/owners/{boss_id}/delete")).status_code == 400
        assert (await boss.get(f"/api/admin/owners/{dev_id}/delete")).status_code == 400
        # a running Membership subscription has to be cancelled in Razorpay first
        await db().users.update_one({"_id": uid}, {"$set": {"sub": {"id": "sub_invented", "status": "active"}}})
        assert "Razorpay" in (await boss.get(f"/api/admin/owners/{uid}/delete")).json()["blocked"]
        assert (await boss.post(f"/api/admin/owners/{uid}/delete", json={"confirm_phone": GONE})).status_code == 409
        assert await db().users.count_documents({"_id": uid, "disabled": {"$ne": True}}) == 1     # untouched
        await db().users.update_one({"_id": uid}, {"$set": {"sub.status": "cancelled"}})
        # an active coach's number
        r = await boss.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": "9800600005"})
        assert r.status_code == 200, r.text
        coach_id = await owner_id(await new_owner("9800600005"))
        assert "coach" in (await boss.get(f"/api/admin/owners/{coach_id}/delete")).json()["detail"]
        # a team member's login: delete the owner instead
        await db().users.update_one({"_id": uid}, {"$set": {"plan": "growth"}})
        assert (await c.post("/api/team/invites", json={"phone": MEMBER, "name": "Invented Member", "role": "staff"})).status_code == 200
        mid = (await (await new_owner(MEMBER)).get("/api/me")).json()["user"]["id"]
        assert (await boss.get(f"/api/admin/owners/{mid}/delete")).status_code == 400
        # and then it works
        assert (await boss.post(f"/api/admin/owners/{uid}/delete", json={"confirm_phone": GONE})).status_code == 200
        assert (await boss.get(f"/api/admin/owners/{uid}/delete")).status_code == 404
    finally:
        object.__setattr__(settings, "admin_phones", old[0])
        object.__setattr__(settings, "superadmin_phones", old[1])


async def test_a_live_custom_domain_is_left_on_the_list_to_remove_in_railway(client):
    admin = await new_owner(SUPER)
    c = await v24_member(GONE)
    uid = await owner_id(c)
    await db().sites.insert_one({"_id": new_id(), "owner_id": uid, "slug": "invented-boxes", "status": "live",
                                 "domain": {"name": "www.invented-boxes.in", "status": "live"}})
    assert (await admin.get(f"/api/admin/owners/{uid}/delete")).json()["domain"] == "www.invented-boxes.in"
    assert (await admin.post(f"/api/admin/owners/{uid}/delete", json={"confirm_phone": GONE})).status_code == 200
    assert await db().sites.count_documents({"owner_id": uid}) == 0
    rel = await db().released_domains.find_one({"_id": "www.invented-boxes.in"})
    assert rel and rel["reason"] == "account deleted"
