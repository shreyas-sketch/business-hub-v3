"""The event's readiness checklist: a reminder ready as soon as a bill is added, follow-ups ready as soon as an inquiry arrives,
the coaches' live board with the SIX list, the brochure as a PDF, and the morning message only for owners who asked for it.
Every person, business and number here is invented."""
from datetime import timedelta
from urllib.parse import quote

import pytest

from app import event_board as eb, event_window as ew
from app.agents import hooks, scheduler
from app.ai import agent_tasks
from app.config import settings
from app.db import db, now
from tests.conftest import new_owner
from tests.test_agents import BUSINESS, QUIET, followup_jobs, inquiry, owner_on, pending, quiet
from tests.test_coach_event_checklist import SUPER, _coach_with, _did_everything, _owner


@pytest.fixture
def at_once():
    object.__setattr__(settings, "followups_at_once", True)
    yield
    object.__setattr__(settings, "followups_at_once", False)


async def written():
    import asyncio
    await asyncio.gather(*list(hooks._tasks))


# ───────────────────────── payment reminder ─────────────────────────
async def test_a_reminder_is_ready_as_soon_as_a_bill_is_added(client):
    c, uid, _site = await owner_on("9834100100", "running")
    ahead = (now() + timedelta(days=9)).date().isoformat()
    d = (await c.post("/api/money", json={"customer": "Ramesh Patel", "phone": "98341 00001", "amount": 12500, "due_date": ahead})).json()
    text = d["reminder"]["text"]
    assert text.startswith("Hello Ramesh,") and BUSINESS in text and "₹12,500" in text and "is due on" in text
    assert d["reminder"]["link"] == f"https://wa.me/919834100001?text={quote(text)}" and not d["reminder"]["opened"]
    late = (await c.post("/api/money", json={"customer": "Asha Rao", "phone": "9834100002", "amount": 900, "due_date": "2026-01-05"})).json()
    assert "was due on" in late["reminder"]["text"]
    assert (await c.post("/api/money", json={"customer": "No Number", "amount": 900, "due_date": ahead})).json()["reminder"] is None
    assert await db().outbox.count_documents({"kind": "reminder"}) == 0       # nothing is sent by the hub

    r = (await c.post(f"/api/money/{d['id']}/reminder", json={"sent": False})).json()
    assert r["reminder"]["opened"] and r["reminders_sent"] == 0              # opened isn't sent
    for _ in range(2):                                                        # a double tap counts once
        r = (await c.post(f"/api/money/{d['id']}/reminder", json={"sent": True})).json()
    assert r["reminders_sent"] == 1 and not r["reminder"]["opened"]
    await c.patch(f"/api/money/{d['id']}", json={"status": "paid"})
    assert (await c.post(f"/api/money/{d['id']}/reminder", json={})).status_code == 409
    other = await new_owner("9834100109")
    await db().users.update_one({"phone": "+919834100109"}, {"$set": {"plan": "running"}})
    assert (await other.post(f"/api/money/{late['id']}/reminder", json={})).status_code == 404


# ───────────────────────── follow-ups ─────────────────────────
async def test_all_follow_ups_are_written_when_the_inquiry_arrives(client, at_once):
    c, uid, site = await owner_on("9834100200", "program")
    await quiet(c, *QUIET)
    before = (await c.get("/api/me")).json()["runs"]["used"]
    lead = await inquiry(client, site)
    await written()
    [a] = await pending(c)
    assert a["title"] == "Follow-up 1 of 3 to Neha Joshi" and await db().outbox.count_documents({"kind": "followup"}) == 0
    f = (await c.get("/api/inquiries")).json()["items"][0]["followups"]
    assert f["ready"]["n"] == 1 and [x["day"] for x in f["later"]] == [3, 7] and f["next_n"] == 2
    used = (await c.get("/api/me")).json()["runs"]["used"]
    assert used == before + 1
    r = await c.post(f"/api/approvals/{a['id']}/own")
    assert r.json()["link"].startswith("https://wa.me/919834000001")
    js = await followup_jobs(lead["_id"])
    await scheduler.tick(at=js[0]["run_at"] + timedelta(minutes=1))           # day 1: already written, so not written again
    assert await pending(c) == [] and (await db().agent_jobs.find_one({"_id": js[0]["_id"]}))["status"] in ("done", "skipped")
    await scheduler.tick(at=js[1]["run_at"] + timedelta(minutes=1))           # day 3: the text the owner could already read, no new token
    [b] = await pending(c)
    assert b["n"] == 2 and b["text"] == f["later"][0]["text"] and (await c.get("/api/me")).json()["runs"]["used"] == used


async def test_when_the_set_cant_be_written_each_follow_up_is_written_on_its_day(client, at_once, monkeypatch):
    from app.ai.provider import AIError
    c, uid, site = await owner_on("9834100300", "program")
    await quiet(c, *QUIET)

    async def busy(*a, **k):
        raise AIError("overloaded")
    monkeypatch.setattr(agent_tasks, "followup_set", busy)
    lead = await inquiry(client, site)
    await written()
    assert await pending(c) == []
    await scheduler.tick(at=(await followup_jobs(lead["_id"]))[0]["run_at"] + timedelta(minutes=1))
    assert len(await pending(c)) == 1


async def test_a_set_with_a_follow_up_missing_is_refused():
    with pytest.raises(ValueError):
        agent_tasks.followup_set_texts({"messages": ["Hello Neha, shall we talk this week?"]}, 3)


# ───────────────────────── the live board ─────────────────────────
async def test_the_six_builds_need_exactly_the_steps_the_event_asks_for(client):
    await _owner("eb-six", "+919834100401")
    await _did_everything("eb-six")
    u = await db().users.find_one({"_id": "eb-six"})
    steps = (await eb.steps_for([u]))["eb-six"]
    assert all(eb.builds_of(steps).values()) and (await ew.checklist(u))["finished"]
    needed = {"website", "sop", "bill", "reminder", "quotation", "knowhow", "brandkit", "brochure", "inquiry", "followup"}
    for k in steps:
        assert all(eb.builds_of({**steps, k: False}).values()) == (k not in needed), k
    # a draft quotation the hub made by itself isn't the owner's until they send it
    await db().quotes.update_one({"_id": "q-eb-six"}, {"$set": {"created_by": "auto_quote", "status": "draft"}})
    assert not (await eb.steps_for([u]))["eb-six"]["quotation"]
    await db().quotes.update_one({"_id": "q-eb-six"}, {"$set": {"status": "sent"}})
    assert (await eb.steps_for([u]))["eb-six"]["quotation"]
    # only a person's name isn't know-how yet
    await db().key_people.update_one({"_id": "kp-eb-six"}, {"$set": {"owner_answers": [{"q": "What?", "a": ""}]}})
    assert not (await eb.steps_for([u]))["eb-six"]["knowhow"]


async def test_a_coach_sees_only_their_own_owners_live_and_exports_the_six_list(client):
    admin = await new_owner(SUPER)
    await db().cohorts.insert_one({"_id": "EB-DAY", "code": "EB-DAY", "name": "Invented day", "workshop_date": "2026-12-26"})
    for uid, phone in (("eb-a", "+919834100411"), ("eb-b", "+919834100412"), ("eb-c", "+919834100413")):
        await _owner(uid, phone)
        await db().users.update_one({"_id": uid}, {"$set": {"cohort": "EB-DAY"}})
    await _did_everything("eb-a")
    await db().businesses.insert_one({"_id": "b-eb-a", "owner_id": "eb-a", "name": "=Invented Foods"})
    await db().signup_forms.update_one({"_id": "eb-a"}, {"$set": {"answers": {"q3": "11–30", "q14": "₹1 – 5 crore"}}})
    coach = await _coach_with(admin, ["eb-a", "eb-b"])
    d = (await coach.get("/api/coach/board")).json()
    assert d["total"] == 2 and d["six"] == 1 and d["not_started"] == 1
    a = next(o for o in d["owners"] if o["id"] == "eb-a")
    assert a["six"] and a["done"] == 6 and a["page"].endswith("invented-eb-a") and a["team"] == "11–30" and a["sales"] == "₹1 – 5 crore"
    assert next(s for s in d["steps"] if s["key"] == "website")["count"] == 1
    csv = (await coach.get("/api/coach/six.csv")).text
    assert "'=Invented Foods" in csv and "Invented eb-b" not in csv
    room = (await admin.get("/api/coach/board")).json()                      # the whole room, the latest event's by default
    assert room["cohort"] == "EB-DAY" and room["total"] == 3 and next(o for o in room["owners"] if o["id"] == "eb-a")["coach"] == "Invented Coach"
    assert (await (await new_owner("9834100419")).get("/api/coach/board")).status_code == 403


# ───────────────────────── brochure PDF ─────────────────────────
async def test_the_brochure_downloads_as_a_pdf(client):
    from app.magnet_pdf import page_count
    from tests.test_v23_foundation import mark_paid, setup_v23
    await setup_v23()
    c, uid, _site = await owner_on("9834100500", "program")
    await mark_paid(uid)
    assert (await c.get("/api/brochures/business.pdf")).status_code == 404
    assert (await c.post("/api/brochures/business/generate")).status_code == 200
    r = await c.get("/api/brochures/business.pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.headers["content-type"] == "application/pdf"
    assert page_count(r.content) >= 1 and "business-brochure.pdf" in r.headers["content-disposition"]
    assert (await c.get("/api/brochures/other.pdf")).status_code == 404


# ───────────────────────── morning message ─────────────────────────
async def test_the_morning_message_goes_only_to_owners_who_switched_it_on(client):
    from tests.test_agents import ist
    a, aid, _ = await owner_on("9834100600", "program")
    b, bid, _ = await owner_on("9834100601", "program")
    for c in (a, b):
        await quiet(c, *[k for k in QUIET if k != "digest"])
        assert not next(x for x in (await c.get("/api/agents")).json()["agents"] if x["key"] == "digest")["on"]
    assert (await a.patch("/api/agents/digest", json={"on": True})).json()["on"]
    await scheduler.tick(at=ist(2026, 12, 27, 8, 31))
    assert [o["to"][-10:] async for o in db().outbox.find({"kind": "digest"})] == ["9834100600"]
    assert (await a.patch("/api/agents/digest", json={"on": False})).json()["on"] is False
    await scheduler.tick(at=ist(2026, 12, 28, 8, 31))
    assert await db().outbox.count_documents({"kind": "digest"}) == 1
