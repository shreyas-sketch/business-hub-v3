"""The event's Sales-engine hands-on (checklist item 6): five enquiries with follow-up dates and three unpaid invoices with
payment reminders switched on. The owner's WhatsApp gets "Your business just reminded you…" within a minute or two, as
ONE message per kind however many deals they add, and a WhatsApp that doesn't go through is tried again in 2 minutes.
Every business, person and number is invented."""
from datetime import datetime, timedelta, timezone

from app import messaging
from app.agents import jobs, scheduler
from app.crm import EARLIEST_HOUR, today_ist
from app.db import IST, db, now
from tests.v23_helpers import owner_id, v23_member

ENQUIRIES = [("Ramesh Patel", 50000), ("Neha Joshi", 30000), ("Vivek Rao", 75000), ("Asha Kulkarni", 20000), ("Kiran Shah", 0)]


async def _five_deals_due_today(c) -> list[dict]:
    today = today_ist().isoformat()
    deals = []
    for name, value in ENQUIRIES:
        r = await c.post("/api/crm/deals", json={"name": name, "value": value or None, "follow_up_on": today})
        assert r.status_code == 200, r.text
        deals.append(r.json())
    return deals


def _expected_run_at(saved_at: datetime) -> datetime:
    t = today_ist()
    earliest = datetime(t.year, t.month, t.day, EARLIEST_HOUR, tzinfo=IST)
    return max(saved_at + timedelta(seconds=60), earliest)


async def _job(job_id: str) -> dict:
    return await db().agent_jobs.find_one({"_id": job_id})


async def test_a_follow_up_dated_today_runs_in_a_minute_not_at_10am(client):
    c = await v23_member("9800960001")
    before = now()
    d = (await c.post("/api/crm/deals", json={"name": "Ramesh Patel", "follow_up_on": today_ist().isoformat()})).json()
    job = await _job(f"crmfu:deal:{d['id']}")
    run_at = job["run_at"] if job["run_at"].tzinfo else job["run_at"].replace(tzinfo=timezone.utc)   # naive from Mongo is UTC
    lo, hi = _expected_run_at(before), _expected_run_at(now())
    assert lo - timedelta(seconds=1) <= run_at <= hi + timedelta(seconds=1)
    # a later date still waits for 10am that day
    tomorrow = (today_ist() + timedelta(days=1)).isoformat()
    await c.patch(f"/api/crm/deals/{d['id']}", json={"follow_up_on": tomorrow})
    job = await _job(f"crmfu:deal:{d['id']}")
    assert job["run_at"].replace(tzinfo=None) == datetime.fromisoformat(f"{tomorrow}T04:30:00")


async def test_five_deals_due_today_arrive_as_one_whatsapp(client):
    c = await v23_member("9800960002")
    ws = await owner_id(c)
    deals = await _five_deals_due_today(c)
    last = max([(await _job(f"crmfu:deal:{d['id']}"))["run_at"] for d in deals])
    first = min([(await _job(f"crmfu:deal:{d['id']}"))["run_at"] for d in deals])
    await scheduler.tick(at=first + timedelta(seconds=30))
    wa = [o async for o in db().outbox.find({"channel": "whatsapp", "kind": "crm_followup"})]
    assert len(wa) == 1, [w["params"] for w in wa]
    owner = await db().users.find_one({"_id": ws})
    assert wa[0]["to"] == owner["phone"]
    text = wa[0]["params"][1]
    assert text.startswith("Your business just reminded you: follow up today with 5 enquiries worth ₹1,75,000: ")
    for name, _ in ENQUIRIES:
        assert name in text
    assert "Ramesh Patel (₹50,000)" in text
    # every reminder is closed, none goes again later
    statuses = [(await _job(f"crmfu:deal:{d['id']}"))["status"] for d in deals]
    assert set(statuses) <= {"done", "skipped"}
    await scheduler.tick(at=last + timedelta(minutes=5))
    assert await db().outbox.count_documents({"channel": "whatsapp", "kind": "crm_followup"}) == 1
    assert await db().notices.count_documents({"user_id": ws, "text": {"$regex": "^Your business just reminded you"}}) == 1


async def test_a_closed_deal_is_left_out_of_the_combined_message(client):
    c = await v23_member("9800960003")
    deals = await _five_deals_due_today(c)
    await c.patch(f"/api/crm/deals/{deals[1]['id']}", json={"status": "lost"})
    first = min([(await _job(f"crmfu:deal:{d['id']}"))["run_at"] for d in deals])
    await scheduler.tick(at=first + timedelta(seconds=30))
    wa = [o async for o in db().outbox.find({"channel": "whatsapp", "kind": "crm_followup"})]
    assert len(wa) == 1 and "4 enquiries" in wa[0]["params"][1] and "Neha Joshi" not in wa[0]["params"][1]


async def test_whatsapp_refused_is_tried_again_in_two_minutes_and_noticed_once(client, monkeypatch):
    c = await v23_member("9800960004")
    ws = await owner_id(c)
    d = (await c.post("/api/crm/deals", json={"name": "Ramesh Patel", "follow_up_on": today_ist().isoformat()})).json()
    real = messaging.whatsapp_template
    calls = []

    async def busy_then_ok(*a, **k):
        calls.append(a)
        if len(calls) == 1:
            return {"sent": False, "via": "whatsapp"}
        return await real(*a, **k)
    monkeypatch.setattr(messaging, "whatsapp_template", busy_then_ok)
    job = await _job(f"crmfu:deal:{d['id']}")
    at = job["run_at"] + timedelta(seconds=30)
    await scheduler.tick(at=at)
    job = await _job(job["_id"])
    assert job["status"] == "scheduled" and job["attempts"] == 1
    assert job["run_at"].replace(tzinfo=None) == (at + timedelta(minutes=2)).replace(tzinfo=None)
    assert not await db().notices.find_one({"user_id": ws, "text": {"$regex": "^Your business just reminded you"}})
    await scheduler.tick(at=at + timedelta(minutes=2, seconds=5))
    assert (await _job(job["_id"]))["status"] == "done"
    assert await db().outbox.count_documents({"channel": "whatsapp", "kind": "crm_followup"}) == 1
    assert await db().notices.count_documents({"user_id": ws, "text": {"$regex": "^Your business just reminded you"}}) == 1


async def test_whatsapp_down_for_good_still_leaves_the_hub_notice(client, monkeypatch):
    c = await v23_member("9800960005")
    ws = await owner_id(c)
    d = (await c.post("/api/crm/deals", json={"name": "Ramesh Patel", "follow_up_on": today_ist().isoformat()})).json()

    async def down(*a, **k):
        return {"sent": False, "via": "whatsapp"}
    monkeypatch.setattr(messaging, "whatsapp_template", down)
    at = (await _job(f"crmfu:deal:{d['id']}"))["run_at"] + timedelta(seconds=30)
    for i in range(jobs.MAX_ATTEMPTS):
        await scheduler.tick(at=at + timedelta(minutes=2 * i, seconds=i))
    job = await _job(f"crmfu:deal:{d['id']}")
    assert job["status"] == "done" and "didn't take it" in job["note"]
    assert await db().notices.count_documents({"user_id": ws, "text": {"$regex": "^Your business just reminded you"}}) == 1


async def _due(c, customer: str, amount: int, due_date: str, email: str = "") -> dict:
    r = await c.post("/api/money", json={"customer": customer, "amount": amount, "due_date": due_date, "email": email})
    assert r.status_code == 200, r.text
    return r.json()


async def test_switching_payment_reminders_on_reminds_the_owner_of_what_is_unpaid(client):
    c = await v23_member("9800960006")
    ws = await owner_id(c)
    t = today_ist()
    await _due(c, "Mehta Traders", 40000, (t - timedelta(days=12)).isoformat(), "accounts@mehta.example")
    await _due(c, "Sharma Stores", 30000, t.isoformat(), "pay@sharma.example")
    await _due(c, "Kapoor Dental", 50000, (t + timedelta(days=9)).isoformat())
    s = (await c.get("/api/followups/auto")).json()
    r = await c.post("/api/followups/auto/approve", json={"hash": s["hash"]})
    assert r.status_code == 200, r.text
    job = await _job(f"payowner:{ws}")
    assert job["status"] == "scheduled"
    await scheduler.run_due_jobs(job["run_at"] + timedelta(seconds=30))
    wa = [o async for o in db().outbox.find({"channel": "whatsapp", "kind": "payment_owner_alert"})]
    assert len(wa) == 1
    owner = await db().users.find_one({"_id": ws})
    assert wa[0]["to"] == owner["phone"]
    text = wa[0]["params"][1]
    assert text.startswith("Your business just reminded you: 3 unpaid invoices, ₹1,20,000 owed. Mehta Traders ₹40,000 (12 days overdue); "
                           "Sharma Stores ₹30,000 (due today); Kapoor Dental ₹50,000 (due ")
    assert "1 without an email address won't" in text
    assert not await db().outbox.find_one({"to": {"$regex": "(mehta|sharma)"}})   # never a customer
    # switching it on again later reminds them again; switching it off before it runs sends nothing
    await c.post("/api/followups/auto/off")
    s = (await c.get("/api/followups/auto")).json()
    await c.post("/api/followups/auto/approve", json={"hash": s["hash"]})
    await c.post("/api/followups/auto/off")
    await scheduler.run_due_jobs(now() + timedelta(minutes=1))
    assert await db().outbox.count_documents({"channel": "whatsapp", "kind": "payment_owner_alert"}) == 1


async def test_a_full_room_gets_one_message_each_in_one_tick(client):
    """30 owners, each adding 5 deals due today and switching payment reminders on: one follow-up WhatsApp and one payment
    WhatsApp per owner, all from a single scheduler tick."""
    owners = []
    for i in range(30):
        c = await v23_member(f"98009700{i:02d}")
        await _five_deals_due_today(c)
        await _due(c, "Mehta Traders", 40000, today_ist().isoformat(), "accounts@mehta.example")
        s = (await c.get("/api/followups/auto")).json()
        await c.post("/api/followups/auto/approve", json={"hash": s["hash"]})
        owners.append(await owner_id(c))
    latest = max([j["run_at"] async for j in db().agent_jobs.find({"agent": "crm_followup"})])
    await scheduler.tick(at=latest + timedelta(seconds=5))
    for kind in ("crm_followup", "payment_owner_alert"):
        sent = [o["to"] async for o in db().outbox.find({"channel": "whatsapp", "kind": kind})]
        assert len(sent) == 30 and len(set(sent)) == 30, kind
    assert not await db().agent_jobs.find_one({"agent": {"$in": ["crm_followup", "payment_owner_alert"]}, "status": "scheduled"})
