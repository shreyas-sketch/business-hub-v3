"""One-day event, features 1/14 and 15: the dashboard shows follow-ups due (Today and Pipeline tiles) and who owes money
(Money tile), and seed_ai_team.py gives the sample business's AI team page numbers on all seven cards, today and this
month, without anything waiting to be sent, and takes it all out again. Every business, person and number is invented."""
from datetime import timedelta

import seed_ai_team
from app import dashboard_cache, plans
from app.crm import today_ist
from app.db import db, now
from tests.v23_helpers import owner_id, v23_member
from tests.v24_helpers import v24_member


async def _tiles(c, ws) -> dict:
    dashboard_cache.bust(ws)
    return {t["key"]: t for t in (await c.get("/api/dashboard")).json()["tiles"]}


async def test_the_dashboard_shows_follow_ups_due_and_who_owes(client):
    c = await v23_member("9800980001")
    ws = await owner_id(c)
    t = today_ist()
    for name, day in (("Ramesh Patel", t), ("Neha Joshi", t - timedelta(days=2)), ("Vivek Rao", t + timedelta(days=3))):
        r = await c.post("/api/crm/deals", json={"name": name, "value": 50000, "follow_up_on": day.isoformat()})
        assert r.status_code == 200, r.text
    lost = (await c.post("/api/crm/deals", json={"name": "Asha Kulkarni", "follow_up_on": t.isoformat()})).json()
    await c.patch(f"/api/crm/deals/{lost['id']}", json={"status": "lost"})
    for customer, amount, day in (("Mehta Traders", 40000, t - timedelta(days=12)), ("Mehta Traders", 10000, t + timedelta(days=5)),
                                  ("Sharma Stores", 90000, t + timedelta(days=2)), ("Kapoor Dental", 30000, t - timedelta(days=1)),
                                  ("Joshi Bakers", 5000, t + timedelta(days=20))):
        r = await c.post("/api/money", json={"customer": customer, "amount": amount, "due_date": day.isoformat()})
        assert r.status_code == 200, r.text

    tiles = await _tiles(c, ws)
    today = {i["key"]: i for i in tiles["today"]["data"]["items"]}
    assert today["followups"]["n"] == 2 and today["followups"]["label"] == "Follow-ups due"
    pipe = tiles["pipeline"]["data"]
    assert pipe["followups_due"] == 2 and pipe["followups_overdue"] == 1
    assert pipe["followups_names"] == ["Neha Joshi", "Ramesh Patel"]          # overdue first, a closed deal never counts
    money = tiles["money"]["data"]
    # one row per customer, overdue ones first (biggest first), then the biggest of the rest; three shown
    assert money["owing"] == [{"customer": "Mehta Traders", "amount": 50000, "overdue": True},
                              {"customer": "Kapoor Dental", "amount": 30000, "overdue": True},
                              {"customer": "Sharma Stores", "amount": 90000, "overdue": False}]
    assert money["owing_more"] == 1


async def _member_with_a_month(phone: str):
    c = await v24_member(phone)
    ws = await owner_id(c)
    t = today_ist()
    for i, name in enumerate(["Ramesh Patel", "Neha Joshi", "Vivek Rao", "Asha Kulkarni"]):
        r = await c.post("/api/inquiries/whatsapp", json={"name": name, "phone": f"98200 9800{i}",
                                                          "message": "Need a quotation for a modular kitchen, 10 by 8, this month."})
        assert r.status_code == 200, r.text
    from app import lead_research
    await lead_research.settle()                                                  # the automatic briefs have finished …
    await db().leads.update_many({"owner_id": ws}, {"$unset": {"brief": ""}})   # … and go, as on an account whose briefs never ran
    await c.post("/api/money", json={"customer": "Mehta Traders", "amount": 40000, "due_date": (t - timedelta(days=3)).isoformat()})
    return c, ws


async def test_seed_fills_every_ai_team_card_today_and_this_month_and_comes_out_again(client):
    c, ws = await _member_with_a_month("9800980002")
    owner = await db().users.find_one({"_id": ws})
    business = await db().businesses.find_one({"owner_id": ws})
    await plans.load()
    pending_before = await db().approvals.count_documents({"ws": ws, "status": "pending"})
    s = seed_ai_team.Seeder(db(), owner, business, now())
    await s.run()
    assert not s.notes, s.notes

    page = (await c.get("/api/ai-team")).json()
    roles = {r["key"]: r for r in page["roles"]}
    assert set(roles) == {"prospector", "outreach_writer", "researcher", "pipeline_keeper", "call_coach", "followup", "payment_reminder"}
    for key, r in roles.items():
        first = r["counts"][0]
        assert first["today"] and first["today"] > 0, (key, r["counts"])
        assert first["month"] and first["month"] >= first["today"], (key, r["counts"])
    assert any(line["role"] == "researcher" for line in page["feed"])
    # nothing new waits in the Send list, and no prospect can be messaged (no phone, example.com email)
    assert await db().approvals.count_documents({"ws": ws, "status": "pending"}) == pending_before
    async for p in db().prospects.find({"ws": ws, "seed": "ai_team"}):
        assert p["phone"] == "" and p["email"].endswith("@example.com") and p["source"] == "list"
    # the pages behind the cards open
    for path in ("/api/prospects", "/api/call-coach", "/api/approvals"):
        r = await c.get(path)
        assert r.status_code == 200, (path, r.text[:300])

    removed = await seed_ai_team.remove(db(), ws)
    assert removed["briefs"] == 4 and removed["gym_sessions"] == 9
    roles = {r["key"]: r for r in (await c.get("/api/ai-team")).json()["roles"]}
    assert all(not r["counts"][0]["month"] for r in roles.values()), {k: r["counts"] for k, r in roles.items()}
    assert await db().leads.count_documents({"owner_id": ws}) == 4      # the account's own inquiries are kept
    assert await db().dues.count_documents({"ws": ws}) == 1


async def test_check_mode_adds_nothing(client):
    c, ws = await _member_with_a_month("9800980003")
    owner = await db().users.find_one({"_id": ws})
    s = seed_ai_team.Seeder(db(), owner, await db().businesses.find_one({"owner_id": ws}), now(), check=True)
    await s.run()
    assert s.counts["gym_sessions"] == 9 and s.counts["briefs"] == 4
    for coll in seed_ai_team.COLLECTIONS:
        assert not await db()[coll].find_one({"ws": ws, "seed": "ai_team"}), coll
    assert not await db().leads.find_one({"owner_id": ws, "brief.seed": "ai_team"})
