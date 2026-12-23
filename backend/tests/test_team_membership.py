"""Team members on Membership: 3 logins, what a manager and a staff member can and can't reach, and what happens when the owner's
access ends. Every name and number here is invented."""
from datetime import timedelta

from app import v24
from app.db import db, now
from tests.test_team import join
from tests.v23_helpers import owner_id, v23_member

# only the owner: the business's own settings, its plan and payments, the team, connections
OWNER_ONLY = [("PUT", "/api/business", {"name": "Changed"}), ("POST", "/api/site/publish", None), ("POST", "/api/site/generate", None),
              ("GET", "/api/billing", None), ("POST", "/api/billing/checkout", {"tier": "lite"}), ("GET", "/api/team", None),
              ("POST", "/api/team/invites", {"phone": "9838500099", "name": "X"}), ("GET", "/api/connections", None)]
# managers and the owner, never staff
NOT_STAFF = ["/api/money", "/api/quotes", "/api/cash-flow", "/api/approvals", "/api/customers",
             "/api/expenses/summary", "/api/expenses/export.csv"]


async def member_with_team(phone, days=30):
    owner = await v23_member(phone)
    await v24.apply("test", "test")
    uid = await owner_id(owner)
    await db().users.update_one({"_id": uid}, {"$set": {"access.lite": now() + timedelta(days=days)}})
    return owner, uid


async def test_three_logins_on_membership(client):
    owner, _ = await member_with_team("9838500001")
    for i in range(3):
        assert (await owner.post("/api/team/invites", json={"phone": f"983850010{i}", "name": f"Person {i}"})).status_code == 200
    r = await owner.post("/api/team/invites", json={"phone": "9838500103", "name": "One more"})
    assert r.status_code == 400 and "up to 3" in r.json()["detail"]


async def test_what_each_role_can_reach(client):
    owner, _ = await member_with_team("9838500002")
    staff, _ = await join(owner, "9838500003", "Ravi Kumar", "staff")
    manager, _ = await join(owner, "9838500004", "Neha Joshi", "manager")
    for who, c in (("staff", staff), ("manager", manager)):
        for method, path, body in OWNER_ONLY:
            r = await c.request(method, path, json=body)
            assert r.status_code == 403, (who, method, path, r.status_code, r.text[:120])
    for path in NOT_STAFF:
        assert (await owner.get(path)).status_code == 200, path         # a real address, open to the owner
        assert (await manager.get(path)).status_code == 200, path
        assert (await staff.get(path)).status_code == 403, path
    assert (await staff.get("/api/leads")).status_code == 200 and (await staff.get("/api/crm/deals")).status_code == 200
    opens = (await owner.get("/api/team")).json()["opens"]
    assert "Inquiries" in opens["staff"] and "Dashboard" in opens["manager"] and "Dashboard" not in opens["staff"]
    assert not {"Plans & billing", "Team", "Website", "Knowledge Hub"} & set(opens["manager"] + opens["staff"])


async def test_the_team_stops_and_starts_with_the_owners_access(client):
    owner, uid = await member_with_team("9838500005")
    staff, _ = await join(owner, "9838500006", "Ravi Kumar", "staff")
    await db().users.update_one({"_id": uid}, {"$set": {"access.lite": now() - timedelta(minutes=1)}})
    assert "paused" in (await staff.get("/api/me")).json()["blocked"] and (await staff.get("/api/leads")).status_code == 403
    await db().users.update_one({"_id": uid}, {"$set": {"access.lite": now() + timedelta(days=30)}})      # the owner pays again
    assert (await staff.get("/api/leads")).status_code == 200 and "blocked" not in (await staff.get("/api/me")).json()


async def test_free_access_brings_the_team_too(client):
    owner = await v23_member("9838500007", paid=False)
    uid = await owner_id(owner)
    await db().users.update_one({"_id": uid}, {"$set": {"trial": {"plan": "lite", "until": now() + timedelta(hours=5), "reason": "code"}}})
    await join(owner, "9838500008", "Ravi Kumar", "staff")
    assert (await owner.get("/api/team")).json()["limit"] == 3
