"""The coach's checklist of the one-day event's hands-on activities (app/event_window.py checklist): done or not, what each
attendee built, the client list's count and filter, and the X-Ray zip for those who did every activity.
Every person, business and number here is invented."""
from app import event_window as ew
from app.db import db, now
from tests.conftest import new_owner

SUPER = "+919999900000"     # ADMIN_PHONES in conftest
COACH = "9800600001"


async def _coach_with(admin, owner_ids: list[str]):
    r = await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})
    assert r.status_code == 200, r.text
    cid = r.json()["coaches"][0]["id"]
    assert (await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": owner_ids})).status_code == 200
    return await new_owner(COACH, name="Invented Coach")


async def _owner(uid: str, phone: str) -> None:
    await db().users.insert_one({"_id": uid, "phone": phone, "name": f"Invented {uid}", "plan": "free", "role": "owner", "team_of": None,
                                 "session_version": 0, "created_at": now(), "last_seen_at": now(), "ref_code": f"REF-{uid}"})


async def _did_everything(uid: str) -> None:
    await db().signup_forms.insert_one({"_id": uid, "answers": {}, "at": now(), "by": uid})
    await db().sites.insert_one({"_id": f"s-{uid}", "owner_id": uid, "slug": f"invented-{uid}", "status": "live"})
    await db().kits.insert_one({"_id": f"k-{uid}", "ws": uid, "kind": "sop", "title": "Opening the counter", "updated_at": now()})
    for i in range(5):
        await db().leads.insert_one({"_id": f"d{i}-{uid}", "owner_id": uid, "name": f"Invented Buyer {i}", "created_by": uid,
                                     "value": 20000, "follow_up_on": "2026-12-15", "status": "new"})
    for i in range(3):
        await db().dues.insert_one({"_id": f"u{i}-{uid}", "ws": uid, "customer": "Invented Buyer", "amount": 1_500_000, "status": "due"})
    await db().followup_auto.insert_one({"_id": uid, "on": True})
    await db().levers.insert_one({"_id": uid, "result": {"revenue": 10_000_000, "new_revenue": 13_310_000, "growth_pct": 33.1}})
    await db().leads.insert_one({"_id": f"w-{uid}", "owner_id": uid, "name": "Invented Visitor", "source": "website", "status": "new"})
    await db().quotes.insert_one({"_id": f"q-{uid}", "ws": uid, "kind": "quote"})
    await db().brand_kits.insert_one({"_id": uid, "messages": {"core": "Fresh every morning"}})
    await db().sm_posts.insert_many([{"_id": f"p{i}-{uid}", "owner_id": uid} for i in range(30)])
    await db().users.update_one({"_id": uid}, {"$set": {"dashboard_seen_at": now()}})
    # what the SIX list asks for on top (app/event_board.py)
    await db().dues.update_one({"_id": f"u0-{uid}"}, {"$set": {"reminder_first_opened_at": now()}})
    await db().brochures.insert_one({"_id": f"{uid}:business", "owner_id": uid, "kind": "business"})
    await db().key_people.insert_one({"_id": f"kp-{uid}", "ws": uid, "name": "Invented Helper", "owner_answers": [{"q": "What?", "a": "Billing"}, {"q": "Who?", "a": ""}]})
    await db().approvals.insert_one({"_id": f"a-{uid}", "ws": uid, "kind": "followup", "status": "pending", "opened_at": now()})


async def test_the_checklist_shows_what_each_attendee_did_and_built(client):
    await _owner("ck-all", "+919800600011")
    await _did_everything("ck-all")
    ck = await ew.checklist(await db().users.find_one({"_id": "ck-all"}))
    assert [i["n"] for i in ck["items"]] == [3, 4, 5, 6, 8, 9, 11, 13, 14]
    assert ck["done"] == ck["total"] == 9 and ck["finished"]
    built = {i["n"]: i["built"] for i in ck["items"]}
    assert "invented-ck-all" in built[4]
    assert "1 SOP: Opening the counter" in built[5]
    assert "5 deals worth ₹1,00,000, 5 with a follow-up date" in built[6]
    assert "3 unpaid invoices, ₹45,000 owed; payment reminders on" in built[6]
    assert built[8] == "₹1,00,00,000 → ₹1,33,10,000 a year (+33.1%)"
    assert built[9] == "1 inquiry from the website"
    assert built[13] == "Brand kit saved · 30 posts"


async def test_step_six_needs_both_the_deals_and_the_unpaid_invoices(client):
    await _owner("ck-six", "+919800600012")
    await db().leads.insert_one({"_id": "d-ck-six", "owner_id": "ck-six", "name": "Invented Buyer", "created_by": "ck-six", "status": "new"})
    ck = await ew.checklist(await db().users.find_one({"_id": "ck-six"}))
    six = next(i for i in ck["items"] if i["n"] == 6)
    assert not six["done"] and "1 deal" in six["built"]
    assert ck["done"] == 0 and not ck["finished"]


async def test_the_coach_sees_the_checklist_on_the_client_page_and_the_count_in_the_list(client):
    admin = await new_owner(SUPER)
    await _owner("ck-a", "+919800600013")
    await _owner("ck-b", "+919800600014")
    await _did_everything("ck-a")
    await db().sites.insert_one({"_id": "s-ck-b", "owner_id": "ck-b", "slug": "invented-ck-b", "status": "live"})
    coach = await _coach_with(admin, ["ck-a", "ck-b"])

    page = (await coach.get("/api/coach/clients/ck-a")).json()
    assert page["event"]["done"] == 9 and page["event"]["finished"]
    sops = next(p for p in page["progress"] if p["label"] == "SOPs written")
    assert sops["value"] == 1                                          # counted under ws (it always said 0 before)

    rows = {c["id"]: c["event"] for c in (await coach.get("/api/coach/clients")).json()["clients"]}
    assert rows["ck-a"] == {"done": 9, "total": 9, "finished": True}
    assert rows["ck-b"]["done"] == 1 and not rows["ck-b"]["finished"]


async def test_the_x_ray_zip_can_take_only_those_who_did_every_activity(client):
    import io
    import zipfile
    admin = await new_owner(SUPER)
    await _owner("ck-z1", "+919800600015")
    await _owner("ck-z2", "+919800600016")
    await _did_everything("ck-z1")
    coach = await _coach_with(admin, ["ck-z1", "ck-z2"])
    r = await coach.get("/api/coach/xrays.zip?event=all")
    assert r.status_code == 200, r.text
    assert "every-activity" in r.headers["content-disposition"]
    assert len(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == 1
    r = await coach.get("/api/coach/xrays.zip?event=not")
    assert len(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == 1
