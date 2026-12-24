"""Added just before the one-day event: marking a coach's inquiry as a test, the margin on Revenue Multiplier, and the live
profit activity with the coach's view of it. Every person, business and number here is invented."""
from app import event_board as eb, event_window as ew
from app.agents import hooks
from app.config import settings
from app.db import db, now
from tests.conftest import new_owner
from tests.test_agents import QUIET, followup_jobs, inquiry, owner_on, pending, quiet
from tests.test_coach_event_checklist import SUPER, _coach_with
from tests.test_event_readiness import written
from tests.v23_helpers import setup_v23


async def _with_test_inquiry(client, phone):
    object.__setattr__(settings, "followups_at_once", True)
    try:
        c, uid, site = await owner_on(phone, "program")
        await quiet(c, *QUIET)
        lead = await inquiry(client, site)
        await written()
        await hooks_done()
    finally:
        object.__setattr__(settings, "followups_at_once", False)
    return c, uid, lead


async def hooks_done():
    from app.routers.inquiries import settle
    await settle()
    assert not [t for t in hooks._tasks if not t.done()]


async def test_a_test_inquiry_leaves_every_number_and_nothing_more_goes_out(client):
    c, uid, lead = await _with_test_inquiry(client, "9834200100")
    u = await db().users.find_one({"_id": uid})
    [a] = await pending(c)
    await c.post(f"/api/approvals/{a['id']}/opened")                      # the owner tapped the day 1 follow-up, as the event asks
    await db().quotes.insert_many([
        {"_id": "tq-auto", "ws": uid, "kind": "quote", "number": "Q-1", "lead_id": lead["_id"], "created_by": "auto_quote", "status": "draft", "created_at": now()},
        {"_id": "tq-mine", "ws": uid, "kind": "quote", "number": "Q-2", "lead_id": lead["_id"], "created_by": uid, "status": "draft", "created_at": now()}])
    for _ in range(2):                                                    # a double tap is harmless
        assert (await c.post(f"/api/inquiries/{lead['_id']}/test", json={"test": True})).status_code == 200
    d = (await c.get("/api/inquiries")).json()
    assert d["items"] == [] and d["counts"]["new"] == 0 and [t["id"] for t in d["tests"]] == [lead["_id"]]
    assert (await c.get("/api/leads")).json() == [] and await pending(c) == []
    assert {j["status"] for j in await db().agent_jobs.find({"ws": uid, "payload.lead_id": lead["_id"]}).to_list(None)} <= {"cancelled", "done", "skipped"}
    assert {q["_id"] async for q in db().quotes.find({"ws": uid})} == {"tq-mine"}      # the owner's own quotation stays
    # the coach still sees both ticks: the inquiry arrived, and the follow-up was opened
    st = (await eb.steps_for([u]))[uid]
    assert st["inquiry"] and st["followup"] and await ew._inquiries(u, now())

    assert (await c.post(f"/api/inquiries/{lead['_id']}/test", json={"test": False})).status_code == 200
    d = (await c.get("/api/inquiries")).json()
    assert [i["id"] for i in d["items"]] == [lead["_id"]] and d["tests"] == [] and await pending(c) == []
    back = await db().leads.find_one({"_id": lead["_id"]})
    assert back["phone"] == lead["phone"] and not {"test_at", "test_by", "test_quotes"} & set(back)
    assert await db().quotes.count_documents({"ws": uid}) == 2 and await db().test_leads.count_documents({}) == 0
    assert not [j for j in await followup_jobs(lead["_id"]) if j["status"] == "scheduled"]


async def test_only_the_owner_of_an_inquiry_can_mark_it_and_a_won_one_stays(client):
    c, uid, lead = await _with_test_inquiry(client, "9834200200")
    other, _oid, _site = await owner_on("9834200201", "program")
    assert (await other.post(f"/api/inquiries/{lead['_id']}/test", json={})).status_code == 404
    await db().leads.update_one({"_id": lead["_id"]}, {"$set": {"status": "won"}})
    assert (await c.post(f"/api/inquiries/{lead['_id']}/test", json={})).status_code == 409
    await db().leads.update_one({"_id": lead["_id"]}, {"$set": {"status": "new", "proposal_writing": True}, "$unset": {"proposal": ""}})
    assert (await c.post(f"/api/inquiries/{lead['_id']}/test", json={})).status_code == 409      # its proposal is still on the way
    assert await db().leads.count_documents({"owner_id": uid}) == 1


async def test_the_margin_turns_extra_sales_into_extra_profit(client):
    c, _uid, _site = await owner_on("9834200300", "program")
    base = {"customers": 100, "avg_value": 1000, "frequency": 10}
    r = (await c.put("/api/levers", json=base)).json()["levers"]
    assert r["result"]["growth_pct"] == 33.1 and r["result"]["extra"] == 331_000 and r["result"]["extra_profit"] is None
    r = (await c.put("/api/levers", json={**base, "margin": 20})).json()["levers"]
    assert r["margin"] == 20 and r["result"]["extra_profit"] == 66_200
    assert (await c.get("/api/levers")).json()["levers"]["result"]["extra_profit"] == 66_200
    assert (await c.put("/api/levers", json={**base, "margin": 0})).json()["levers"]["result"]["extra_profit"] == 0
    assert (await c.put("/api/levers", json={**base, "margin": 101})).status_code == 422


# five invented businesses: (headache, times a month, cost each time, part, profit back every month)
FIVE = [("Customers pay late and I keep calling them", 12, 1500, "payments", 9_000),
        ("Orders packed wrongly and sent again", 8, 2200, "sops", 8_800),
        ("Enquiries that nobody replies to", 30, 4000, "inquiries", 60_000),
        ("Late fee on GST returns", 1, 2500, "compliance", 1_250),
        ("Machine stops when Ramu is on leave", 2.5, 18_500, "knowhow", 23_125)]


async def test_the_live_profit_activity_for_five_businesses_and_the_coach_sees_each_entry(client):
    admin, ids = await new_owner(SUPER), []
    for n, (headache, times, cost, part, back) in enumerate(FIVE):
        await db().ratelimits.delete_many({})                             # the admin signs in once per owner: more than 5 codes an hour
        c, uid, _site = await owner_on(f"98342004{n:02d}", "program")
        ids.append(uid)
        assert (await c.get("/api/profit-activity")).json()["entry"] is None
        r = await c.put("/api/profit-activity", json={"headache": f"  {headache} ", "times": times, "cost": cost, "part": part})
        assert r.status_code == 200 and r.json()["entry"]["monthly"] == back and r.json()["entry"]["headache"] == headache
        assert (await c.get("/api/profit-activity")).json()["entry"]["part"] == part
        for wrong in ({"times": 0}, {"cost": -1}, {"headache": ""}):
            assert (await c.put("/api/profit-activity", json={"headache": headache, "times": times, "cost": cost, "part": part, **wrong})).status_code == 422
        assert (await c.put("/api/profit-activity", json={"headache": headache, "times": times, "cost": cost, "part": "magic"})).status_code == 400
    await db().ratelimits.delete_many({})
    coach = await _coach_with(admin, ids[:2])
    d = (await coach.get("/api/coach/board")).json()
    assert {(o["profit"]["headache"], o["profit"]["monthly"]) for o in d["owners"]} == {(FIVE[0][0], 9_000), (FIVE[1][0], 8_800)}
    assert next(s for s in d["steps"] if s["key"] == "profit") == {"key": "profit", "label": "Profit activity", "build": None, "count": 2}


async def test_finishing_the_engine_audit_ticks_the_coach_board(client):
    """Through the page itself: the board looked the audits up under a field they don't have, so nobody was ever ticked."""
    await setup_v23()
    c, uid, _site = await owner_on("9834200500", "program")
    u = await db().users.find_one({"_id": uid})
    assert not (await eb.steps_for([u]))[uid]["audit"]
    items = (await c.get("/api/audit")).json()["items"]
    r = await c.post("/api/audit", json={"answers": {i["key"]: {"status": "missing"} for i in items}})
    assert r.status_code == 200, r.text
    assert (await eb.steps_for([u]))[uid]["audit"]
