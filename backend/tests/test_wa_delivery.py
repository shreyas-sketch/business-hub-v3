"""CRM follow-up reminders on a WhatsApp template of their own, and what became of an owner alert after AiSensy took it.

Meta refused the owner-alert template as marketing (error 131049, "not delivered to maintain healthy ecosystem
engagement") while the hub's activity log said "Sent to your WhatsApp". Follow-ups now go on AISENSY_FOLLOWUP_CAMPAIGN when
it is set, and AiSensy's status webhook turns a refused message into a line in the activity log. Every business, person and
number is invented."""
from datetime import timedelta

import pytest

from app import wa_delivery
from app.agents import scheduler
from app.config import settings
from app.crm import today_ist
from app.db import db
from tests.v23_helpers import owner_id, v23_member

SECRET = "wa-status-secret-0000"


@pytest.fixture(autouse=True)
def _settings_back():
    """Settings these tests change go back afterwards."""
    keys = ("aisensy_followup_campaign", "aisensy_owner_alert_campaign", "whatsapp_status_secret", "day1_status_secret")
    saved = {k: getattr(settings, k) for k in keys}
    yield
    for k, v in saved.items():
        object.__setattr__(settings, k, v)


async def _follow_up_today(c, name="Ramesh Patel", value=50000, note="Send the revised quotation") -> dict:
    r = await c.post("/api/crm/deals", json={"name": name, "value": value, "follow_up_on": today_ist().isoformat()})
    assert r.status_code == 200, r.text
    if note:   # the note is set on the deal's edit form
        assert (await c.patch(f"/api/crm/deals/{r.json()['id']}", json={"follow_up_note": note})).status_code == 200
    return r.json()


async def _run_reminder(deal: dict) -> dict:
    job = await db().agent_jobs.find_one({"_id": f"crmfu:deal:{deal['id']}"})
    await scheduler.tick(at=job["run_at"] + timedelta(seconds=30))
    return await db().agent_jobs.find_one({"_id": job["_id"]})


async def test_follow_ups_use_their_own_template_once_it_is_set(client):
    object.__setattr__(settings, "aisensy_followup_campaign", "hub_followup_reminder")
    c = await v23_member("9800980001")
    ws = await owner_id(c)
    job = await _run_reminder(await _follow_up_today(c))
    assert job["status"] == "done"
    wa = [o async for o in db().outbox.find({"channel": "whatsapp", "kind": "crm_followup"})]
    assert len(wa) == 1
    # {{2}} reads on from "…you asked to be reminded today about"; the hub notice keeps the full line
    assert wa[0]["params"][1] == "Ramesh Patel (₹50,000) — Send the revised quotation"
    notice = await db().notices.find_one({"user_id": ws, "text": {"$regex": "^Your business just reminded you"}})
    assert notice["text"] == "Your business just reminded you: follow up today with Ramesh Patel (₹50,000) — Send the revised quotation"
    sent = await db().wa_sends.find_one({"ws": ws, "kind": "crm_followup"})
    assert sent["campaign"] == "hub_followup_reminder" and sent["status"] == "accepted" and sent["job_id"] == job["_id"]


async def test_without_the_follow_up_template_the_owner_alert_one_is_used(client):
    object.__setattr__(settings, "aisensy_followup_campaign", "")
    object.__setattr__(settings, "aisensy_owner_alert_campaign", "hub_owner_alert")
    c = await v23_member("9800980002")
    ws = await owner_id(c)
    await _run_reminder(await _follow_up_today(c))
    wa = await db().outbox.find_one({"channel": "whatsapp", "kind": "crm_followup"})
    assert wa["params"][1].startswith("Your business just reminded you: follow up today with Ramesh Patel")
    assert (await db().wa_sends.find_one({"ws": ws}))["campaign"] == "hub_owner_alert"


async def test_a_long_combined_reminder_stays_under_whatsapps_limit(client):
    c = await v23_member("9800980003")
    for i in range(12):
        await _follow_up_today(c, f"Customer number {i:02d} with a long name", 10000 + i, "x" * 120)
    first = min([j["run_at"] async for j in db().agent_jobs.find({"agent": "crm_followup", "ws": await owner_id(c)})])
    await scheduler.tick(at=first + timedelta(seconds=30))
    wa = await db().outbox.find_one({"channel": "whatsapp", "kind": "crm_followup"})
    assert len(wa["params"][1]) <= 850


async def test_a_refused_reminder_shows_as_refused_with_metas_reason(client):
    object.__setattr__(settings, "whatsapp_status_secret", SECRET)
    c = await v23_member("9800980004")
    ws = await owner_id(c)
    owner = await db().users.find_one({"_id": ws})
    job = await _run_reminder(await _follow_up_today(c))
    assert job["note"].startswith("Your business just reminded you") and "Sent to WhatsApp" in job["note"]

    # off without the secret, and a wrong one is refused
    assert (await client.post("/api/hooks/whatsapp-status/wrong", json={})).status_code == 404
    # Meta's shape, with the error that hit the owner-alert template
    meta = {"entry": [{"changes": [{"value": {"statuses": [{
        "id": "wamid.HBgM", "recipient_id": owner["phone"].lstrip("+"), "status": "failed",
        "errors": [{"code": 131049, "title": "This message was not delivered to maintain healthy ecosystem engagement."}]}]}}]}]}
    r = await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json=meta)
    assert r.status_code == 200 and r.json()["matched"] >= 1
    sent = await db().wa_sends.find_one({"ws": ws})
    assert sent["status"] == "failed" and sent["code"] == 131049 and "Utility" in sent["reason"]
    job = await db().agent_jobs.find_one({"_id": job["_id"]})
    assert job["delivery"] == "failed" and job["note"].startswith("WhatsApp didn't deliver this to your phone")
    line = await db().agent_log.find_one({"ws": ws, "agent": "crm_followup", "status": "failed"})
    assert "131049" in line["text"] and "in your hub's notices" in line["text"]

    # the same failure again changes nothing; a later "read" doesn't undo it
    await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json=meta)
    assert await db().agent_log.count_documents({"ws": ws, "agent": "crm_followup", "status": "failed"}) == 1
    await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json={"phone": owner["phone"], "status": "read"})
    assert (await db().wa_sends.find_one({"ws": ws}))["status"] == "failed"


async def test_aisensy_shapes_and_delivered_then_read(client):
    object.__setattr__(settings, "whatsapp_status_secret", SECRET)
    c = await v23_member("9800980005")
    ws = await owner_id(c)
    owner = await db().users.find_one({"_id": ws})
    await _run_reminder(await _follow_up_today(c))
    digits = owner["phone"].lstrip("+")
    aisensy = {"topic": "message.status.updated", "data": {"message": {"id": "a1", "phone_number": digits, "status": "DELIVERED"}}}
    assert (await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json=aisensy)).json()["matched"] >= 1
    assert (await db().wa_sends.find_one({"ws": ws}))["status"] == "delivered"
    await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json={"data": {"phone": digits, "status": "read"}})
    assert (await db().wa_sends.find_one({"ws": ws}))["status"] == "read"
    # another number matches nothing
    assert (await client.post(f"/api/hooks/whatsapp-status/{SECRET}", json={"phone": "919000000000", "status": "failed"})).json()["matched"] == 0
    assert not await db().agent_log.find_one({"ws": ws, "status": "failed"})


async def test_the_day1_webhook_address_also_records_owner_alerts(client):
    object.__setattr__(settings, "day1_status_secret", "s3cret-hook-0000")
    c = await v23_member("9800980006")
    ws = await owner_id(c)
    owner = await db().users.find_one({"_id": ws})
    await _run_reminder(await _follow_up_today(c))
    failed = {"data": {"message": {"phone_number": owner["phone"].lstrip("+"), "status": "FAILED",
                                   "failureResponse": {"code": "131026", "reason": "Message undeliverable"}}}}
    assert (await client.post("/api/hooks/day1-status/s3cret-hook-0000", json=failed)).json()["matched"] >= 1
    sent = await db().wa_sends.find_one({"ws": ws})
    assert sent["status"] == "failed" and sent["code"] == 131026 and "isn't on WhatsApp" in sent["reason"]


def test_reasons_in_plain_words():
    assert "Utility" in wa_delivery.plain_reason(None, "This message was not delivered to maintain healthy ecosystem engagement.")
    assert "130472" in wa_delivery.plain_reason(None, "User's number is part of an experiment")
    assert wa_delivery.plain_reason(999, "Something odd") == "Something odd (Meta error 999)"
    assert wa_delivery.plain_reason(None, "") == "WhatsApp gave no reason"
