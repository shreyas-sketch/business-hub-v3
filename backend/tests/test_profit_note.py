"""The Monday profit note. Every business, person, phone number and amount here is invented."""
from datetime import datetime, timedelta, timezone

import pytest

from app import plans, profit_note as pn, speech
from app.agents import catalog, scheduler
from app.config import settings
from app.db import IST, db
from tests.test_team import join
from tests.v24_helpers import owner_id, v24_member

MONDAY = datetime(2026, 11, 23, 9, 35, tzinfo=IST).astimezone(timezone.utc)
SETUP = {"spend_per_100": 70, "monthly_costs": 52000, "lang": "en"}      # 52,000 a month = 12,000 a week


@pytest.fixture(autouse=True)
def monday(monkeypatch):
    monkeypatch.setattr(pn, "now", lambda: MONDAY)
    monkeypatch.setattr("app.routers.profitnote.now", lambda: MONDAY)


async def member(phone: str, **kw):
    m = await v24_member(phone, **kw)
    plans.META["profit_note"]["on"] = True
    await db().config.update_one({"_id": "features"}, {"$set": {"overrides.profit_note": {"on": True}}}, upsert=True)
    await plans.load(force=True)
    return m, await owner_id(m)


def due(i, ws, name, phone, rupees, day):
    return {"_id": i, "ws": ws, "customer": name, "phone": phone, "amount": rupees * 100, "due_date": day, "status": "due"}


async def run(uid, at=MONDAY):
    spec = catalog.AGENTS["profit_note"]
    owner = await db().users.find_one({"_id": uid})
    ready = await spec.ready([owner])
    if uid not in ready:
        return 0
    return await scheduler.run_slot(spec, [owner], catalog.due_slot(spec.schedule, at)[0], at)


def test_amounts_are_said_the_way_people_say_them():
    assert [pn.say(x) for x in (0, 85, 850, 800, 6200, 42350, 99600, 382400, 100000, 9999999, 25000000)] == [
        "0", "90", "850", "8 hundred", "6 thousand 2 hundred", "42 thousand", "1 lakh", "3 lakh 82 thousand", "1 lakh", "1 crore", "2 crore 50 lakh"]
    assert pn.say(382400, "hi") == "3 लाख 82 हज़ार"


def test_the_sum():
    assert pn.work_out(None, SETUP) is None
    assert pn.work_out(210000, SETUP) == {"sales": 210000, "direct": 147000, "fixed": 12000, "kept": 51000, "break_even": 40000}
    assert pn.work_out(20000, SETUP)["kept"] == -6000


async def test_it_is_off_until_the_admin_switches_it_on(client):
    m = await v24_member("9800460001")
    assert not plans.META["profit_note"]["on"]
    assert (await m.get("/api/profit-note")).status_code == 403


async def test_the_team_never_sees_it(client):
    m, uid = await member("9800460008")
    await m.put("/api/profit-note/setup", json=SETUP)
    mgr, _ = await join(m, "9800460009", "Ravi", "manager")
    for path in ("", "/audio"):
        assert (await mgr.get(f"/api/profit-note{path}")).status_code == 403
    assert (await mgr.put("/api/profit-note/setup", json=SETUP)).status_code == 403


async def test_setup_then_sales_then_the_note(client):
    m, uid = await member("9800460002")
    v = (await m.get("/api/profit-note")).json()
    assert v["setup"] is None and v["note"] is None
    assert (await m.put("/api/profit-note/sales", json={"week": "2026-11-16", "sales": 5})).status_code == 400
    assert (await m.put("/api/profit-note/setup", json={**SETUP, "spend_per_100": 100})).status_code == 422
    v = (await m.put("/api/profit-note/setup", json=SETUP)).json()
    n = v["note"]
    assert (n["from"], n["to"]) == ("2026-11-16", "2026-11-22")
    assert n["profit"] is None and n["sales"]["source"] is None and "Type last week's sales" in n["lines"][0]      # never guessed
    assert n["job"]["kind"] == "referral"
    assert (await m.put("/api/profit-note/sales", json={"week": "2026-11-09", "sales": 5})).status_code == 409
    await db().profit_weeks.insert_one({"_id": f"{uid}:2026-11-09", "ws": uid, "from": "2026-11-09", "sales": 200000})
    n = (await m.put("/api/profit-note/sales", json={"week": n["from"], "sales": 210000})).json()["note"]
    assert n["profit"]["kept"] == 51000
    assert n["lines"][0] == "Last week you sold about ₹2,10,000, and kept about ₹51,000 after your costs."
    assert n["lines"][1] == "That is ₹3,000 better than the week before."
    n = (await m.put("/api/profit-note/sales", json={"week": n["from"], "sales": 20000})).json()["note"]
    assert "short by about ₹6,000" in n["lines"][0] and "₹40,000 of sales a week" in n["lines"][0]
    hi = (await m.put("/api/profit-note/setup", json={**SETUP, "lang": "hi"})).json()["note"]
    assert "20 हज़ार रुपये" in hi["script"] and hi["script"].startswith("नमस्ते")


async def test_sales_come_from_the_records_without_gst(client):
    m, uid = await member("9800460003")
    await m.put("/api/profit-note/setup", json=SETUP)
    inside = datetime(2026, 11, 22, 23, 0, tzinfo=IST).astimezone(timezone.utc)
    after = datetime(2026, 11, 23, 0, 30, tzinfo=IST).astimezone(timezone.utc)
    await db().quotes.insert_many([
        {"_id": f"pi{i}", "ws": uid, "kind": k, "customer": {"name": "Invented"}, "totals": {"total": t, "gst": g}, "status": s, "created_at": at}
        for i, (k, t, g, s, at) in enumerate([("invoice", 118000, 18000, "due", inside), ("credit_note", 11800, 1800, "issued", inside),
                                              ("invoice", 50000, 0, "cancelled", inside), ("invoice", 70000, 0, "due", after)])])
    n = (await m.get("/api/profit-note")).json()["note"]
    assert n["sales"]["amount"] == 90000 and n["sales"]["source"] == "records" and n["profit"]["kept"] == 15000
    n = (await m.put("/api/profit-note/sales", json={"week": n["from"], "sales": 0})).json()["note"]
    assert n["sales"] == {"amount": 0, "source": "typed", "records": 90000, "gst_unknown": False} and n["profit"]["kept"] == -12000
    n = (await m.put("/api/profit-note/sales", json={"week": n["from"], "sales": None})).json()["note"]
    assert n["sales"]["source"] == "records"


async def test_the_one_job_is_the_most_overdue_money_then_a_quotation(client):
    m, uid = await member("9800460004")
    await m.put("/api/profit-note/setup", json=SETUP)
    await db().dues.insert_many([due("d1", uid, "Asha Traders", "+919800000001", 20000, "2026-11-10"), due("d2", uid, "Asha Traders", "+919800000001", 18000, "2026-11-20"),
                                 due("d3", uid, "Binod Stores", "", 27000, "2026-11-01"), due("d4", uid, "Not Yet", "", 90000, "2026-11-23"),
                                 due("d5", "someone-else", "Other", "", 99000, "2026-11-01")])
    await db().quotes.insert_one({"_id": "q1", "ws": uid, "kind": "quote", "status": "sent", "sent_on": "2026-11-18", "customer": {"name": "Chitra"},
                                  "totals": {"total": 45000}, "created_at": MONDAY - timedelta(days=5)})
    n = (await m.get("/api/profit-note")).json()["note"]
    assert n["overdue"] == {"total": 65000, "customers": 2}
    assert n["job"]["name"] == "Asha Traders" and n["job"]["amount"] == 38000 and n["job"]["phone"] == "+919800000001"
    n = (await m.post("/api/profit-note/done", json={"done": True})).json()["note"]
    assert n["done_at"] and n["job"]["name"] == "Asha Traders"        # stays put once ticked
    owes = await pn.overdue(uid, MONDAY.astimezone(IST).date())
    assert (await pn.pick_job(uid, owes, MONDAY.astimezone(IST).date(), "Us"))["name"] == "Binod Stores"
    later = MONDAY.astimezone(IST).date() + timedelta(days=7)
    assert (await pn.pick_job(uid, owes, later, "Us"))["name"] == "Asha Traders"      # still unpaid a week on: it comes back
    n = (await m.post("/api/profit-note/done", json={"done": False})).json()["note"]
    assert n["done_at"] is None
    await db().dues.delete_many({"ws": uid})
    n = (await m.get("/api/profit-note")).json()["note"]
    assert n["job"]["kind"] == "quote" and n["job"]["name"] == "Chitra"


async def test_the_voice_is_made_once_for_the_same_words(client, monkeypatch):
    m, uid = await member("9800460005")
    assert (await m.get("/api/profit-note/audio")).status_code == 400
    await m.put("/api/profit-note/setup", json=SETUP)
    said = []

    async def speak(text, lang):
        said.append((text, lang))
        return b"sound", "audio/mpeg"
    monkeypatch.setattr(speech, "speak", speak)
    r = await m.get("/api/profit-note/audio")
    assert r.content == b"sound" and r.headers["content-type"] == "audio/mpeg"
    await m.get("/api/profit-note/audio")
    assert len(said) == 1
    await m.put("/api/profit-note/sales", json={"week": "2026-11-16", "sales": 210000})
    await m.get("/api/profit-note/audio")
    assert len(said) == 2 and "51 thousand rupees" in said[1][0]
    await db().profit_audio.update_one({"_id": uid}, {"$set": {"made": pn.VOICES_A_DAY, "hash": "x"}})
    assert (await m.get("/api/profit-note/audio")).status_code == 502 and len(said) == 2


async def test_monday_goes_to_the_owner_once_and_amounts_stay_out_of_the_shared_lists(client, monkeypatch):
    m, uid = await member("9800460006")
    assert await run(uid) == 0                       # not set up: never messaged
    await m.put("/api/profit-note/setup", json=SETUP)
    await m.put("/api/profit-note/sales", json={"week": "2026-11-16", "sales": 210000})

    async def broken(text, lang):
        raise speech.SpeechError("down")
    monkeypatch.setattr(speech, "speak", broken)     # the written note goes out even when the voice engine is down
    assert await run(uid) == 1 and await run(uid) == 0
    [wa] = [o async for o in db().outbox.find({"kind": "profit_note"})]
    owner = await db().users.find_one({"_id": uid})
    assert wa["to"] == owner["phone"] and "₹51,000" in wa["params"][1] and "/listen/" in wa["params"][1]
    log = await db().agent_log.find_one({"ws": uid, "agent": "profit_note"})
    notice = await db().notices.find_one({"user_id": uid, "text": {"$regex": "profit note"}})
    assert log["status"] == "done" and "₹" not in log["text"] and "₹" not in notice["text"]
    assert (await m.get("/api/profit-note")).json()["note"]["sent_at"]


async def test_its_own_template_the_switch_and_quiet_owners(client):
    m, uid = await member("9800460007")
    await m.put("/api/profit-note/setup", json=SETUP)
    old = settings.aisensy_profit_note_campaign
    object.__setattr__(settings, "aisensy_profit_note_campaign", "monday_profit_note")
    try:
        assert await run(uid) == 1
    finally:
        object.__setattr__(settings, "aisensy_profit_note_campaign", old)
    [wa] = [o async for o in db().outbox.find({"kind": "profit_note"})]
    assert len(wa["params"]) == 3 and "http" not in " ".join(wa["params"])
    assert (await client.get(f"/listen/{wa['buttons'][0]['parameters'][0]['text']}")).status_code == 200
    assert (await m.patch("/api/profit-note/switch", json={"on": False})).json()["on"] is False
    assert await run(uid, MONDAY + timedelta(days=7)) == 0
    await m.patch("/api/profit-note/switch", json={"on": True})
    await run(uid, MONDAY + timedelta(days=35))      # five weeks with no sales and no visit
    assert await db().outbox.count_documents({"kind": "profit_note"}) == 1
    assert (await db().agent_log.find_one({"ws": uid, "agent": "profit_note"}, sort=[("at", -1)]))["status"] == "skipped"


async def test_the_private_link_plays_one_note_without_a_login_for_7_days(client, monkeypatch):
    m, uid = await member("9800460010")
    await db().dues.insert_one(due("x1", uid, "<b>Asha</b>", "", 5000, "2026-11-01"))
    await m.put("/api/profit-note/setup", json=SETUP)

    async def speak(text, lang):
        return b"0123456789", "audio/mpeg"
    monkeypatch.setattr(speech, "speak", speak)
    assert await run(uid) == 1
    wa = await db().outbox.find_one({"kind": "profit_note"})
    path = "/listen/" + wa["params"][1].rsplit("/listen/", 1)[1]
    client.cookies.clear()
    assert (await client.get("/api/profit-note")).status_code == 401          # the visitor has no login
    page = await client.get(path)
    assert page.status_code == 200 and "&lt;b&gt;Asha" in page.text and "<b>Asha" not in page.text and "noindex" in page.text
    r = await client.get(path + "/audio")
    assert r.status_code == 200 and r.content == b"0123456789"
    for want, code, body in (("bytes=0-1", 206, b"01"), ("bytes=4-", 206, b"456789"), ("bytes=-3", 206, b"789"), ("bytes=50-", 416, b"")):
        r = await client.get(path + "/audio", headers={"range": want})
        assert (r.status_code, r.content) == (code, body), want
    assert await db().profit_listen.count_documents({"_id": path.rsplit("/", 1)[1]}) == 0      # the code itself is never stored
    assert (await client.get("/listen/wrong")).status_code == 404 and (await client.get("/listen/wrong/audio")).status_code == 404
    monkeypatch.setattr(pn, "now", lambda: MONDAY + timedelta(days=7, minutes=1))
    assert (await client.get(path)).status_code == 404 and (await client.get(path + "/audio")).status_code == 404


async def test_the_link_makes_the_voice_later_when_monday_failed(client, monkeypatch):
    calls = []

    async def broken(text, lang):
        calls.append(1)
        raise speech.SpeechError("down")
    monkeypatch.setattr(speech, "speak", broken)
    code = await pn.make_link("ws1", SETUP, {"from": "a", "to": "b", "script": "s", "lines": ["l"]}, None)
    assert [(await client.get(f"/listen/{code}/audio")).status_code for _ in range(7)] == [502] * 7
    assert len(calls) == pn.LISTEN_TRIES


async def test_the_owner_can_send_it_to_their_own_whatsapp_now(client, monkeypatch):
    m, uid = await member("9800460011")
    assert (await m.post("/api/profit-note/send")).status_code == 400          # not set up yet
    await m.put("/api/profit-note/setup", json=SETUP)
    await m.put("/api/profit-note/sales", json={"week": "2026-11-16", "sales": 210000})
    assert (await m.post("/api/profit-note/send")).json() == {"ok": True}
    [wa] = [o async for o in db().outbox.find({"kind": "profit_note"})]
    owner = await db().users.find_one({"_id": uid})
    assert wa["to"] == owner["phone"] and "₹51,000" in wa["params"][1] and "/listen/" in wa["params"][1]
    assert await run(uid) == 1                                                # Monday's own message still goes out
    mgr, _ = await join(m, "9800460012", "Ravi", "manager")
    assert (await mgr.post("/api/profit-note/send")).status_code == 403

    async def refused(*a, **k):
        return {"sent": False}
    monkeypatch.setattr(pn, "whatsapp_template", refused)
    assert (await m.post("/api/profit-note/send")).status_code == 502
    for _ in range(8):
        await m.post("/api/profit-note/send")
    assert (await m.post("/api/profit-note/send")).status_code == 429
