"""An AI key that stops working (refused, expired, no credit): the admins are told once, owners read that it's being fixed, and
follow-ups wait for the AI to come back instead of using up their tries. Every name and number here is invented."""
import asyncio
from datetime import timedelta

import httpx
import pytest

from app import services, transcribe
from app.agents import scheduler
from app.ai import provider
from app.db import db, now
from tests.conftest import PROFILE, new_owner
from tests.test_agents import QUIET, followup_jobs, inquiry, owner_on, quiet
from tests.test_ai_check import ADMIN, real_engine

REFUSED = 'anthropic 401: {"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}'


async def refused(*a, **k):
    raise provider.Down(REFUSED)


async def busy(*a, **k):
    raise provider.AIError("anthropic 529")


async def fine(*a, **k):
    return {"message": "Hello, did you get a chance to look at our quotation? Happy to answer any question."}, provider.Usage(10, 3, "test")


async def mails_sent():
    await asyncio.gather(*services._mail_tasks)
    return [o async for o in db().outbox.find({"channel": "email", "kind": "ai_down"})]


async def admin_with_email():
    admin = await new_owner(ADMIN)
    uid = (await admin.get("/api/me")).json()["user"]["id"]
    await db().users.update_one({"_id": uid}, {"$set": {"email": "admin@example.in"}})
    return uid


def test_only_failures_someone_must_fix_count():
    yes = [REFUSED, 'openai 401: {"error":{"message":"Your API key has expired."}}', "anthropic 403: no permission",
           'anthropic 400: {"error":{"message":"Your credit balance is too low"}}', "No ANTHROPIC_API_KEY is set, so it can't be written"]
    no = ["anthropic 429", "anthropic 529", "anthropic 500: oops", "The AI engine could not be reached", "The AI returned an unreadable answer",
          "anthropic: the answer was cut off (max_tokens)", "anthropic 400: prompt has 401 words"]
    assert all(provider.needs_fix(e) for e in yes) and not any(provider.needs_fix(e) for e in no)


async def test_a_refused_key_tells_the_admins_once_and_the_owner_the_truth(client, monkeypatch):
    uid = await admin_with_email()
    owner = await new_owner("9838200001")
    assert (await owner.put("/api/business", json=PROFILE)).status_code == 200
    real_engine(monkeypatch, refused)
    for _ in range(2):
        r = await owner.post("/api/site/generate")
        assert r.status_code == 502 and r.json()["detail"] == services.AI_DOWN
    notes = [n["text"] async for n in db().notices.find({"user_id": uid, "text": {"$regex": "stopped working"}})]
    assert len(notes) == 1 and "ANTHROPIC_API_KEY" in notes[0] and "x-api-key" not in notes[0]
    mails = await mails_sent()
    assert [m["to"] for m in mails] == ["admin@example.in"]
    assert not await db().notices.find_one({"user_id": {"$ne": uid}, "text": {"$regex": "stopped working"}})      # admins only
    # still down three hours later: told again
    await db().config.update_one({"_id": "ai_down_alert:anthropic"}, {"$set": {"at": now() - timedelta(hours=4)}})
    await owner.post("/api/site/generate")
    assert await db().notices.count_documents({"user_id": uid, "text": {"$regex": "stopped working"}}) == 2


async def test_many_owners_at_once_make_one_alert(client):
    uid = await admin_with_email()
    await asyncio.gather(*(services.note_ai_failure("site", provider.Down(REFUSED)) for _ in range(20)))
    assert await db().notices.count_documents({"user_id": uid}) == 1 and len(await mails_sent()) == 1


async def test_a_busy_ai_is_still_called_busy_and_alerts_nobody(client, monkeypatch):
    uid = await admin_with_email()
    owner = await new_owner("9838200002")
    assert (await owner.put("/api/business", json=PROFILE)).status_code == 200
    real_engine(monkeypatch, busy)
    r = await owner.post("/api/site/generate")
    assert r.status_code == 502 and "busy" in r.json()["detail"]
    assert await db().notices.count_documents({"user_id": uid}) == 0 and await mails_sent() == []


async def test_an_expired_voice_key_is_told_apart_from_the_writing_ai(client, monkeypatch):
    import dataclasses
    uid = await admin_with_email()
    monkeypatch.setattr(transcribe, "settings", dataclasses.replace(transcribe.settings, openai_api_key="sk-old"))
    real = httpx.AsyncClient
    monkeypatch.setattr(transcribe.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(
        lambda req: httpx.Response(401, json={"error": {"message": "Your API key has expired."}})), **k))
    with pytest.raises(services.AIDown):
        await transcribe.transcribe(b"x", "note.webm", "audio/webm")
    note = await db().notices.find_one({"user_id": uid})
    assert note["text"].startswith("Voice notes and call recordings have stopped working") and "OPENAI_API_KEY" in note["text"]


async def _lead_with_followups(client, phone, name):
    c, uid, site = await owner_on(phone, "program")
    await quiet(c, *QUIET)
    lead = await inquiry(client, site, name, "98382 00199", "Kitchen for a 2BHK")
    return uid, lead, sorted(await followup_jobs(lead["_id"]), key=lambda j: j["payload"]["n"])


async def _job(j):
    return await db().agent_jobs.find_one({"_id": j["_id"]})


async def test_a_follow_up_waits_for_the_ai_and_is_written_when_it_is_back(client, monkeypatch):
    uid, lead, jobs_ = await _lead_with_followups(client, "9838200003", "Tara Bhosle")
    first, at = jobs_[0], jobs_[0]["run_at"] + timedelta(minutes=1)
    real_engine(monkeypatch, refused)
    for _ in range(6):                    # six hours down: past the three tries a busy AI gets
        await scheduler.tick(at=at)
        j = await _job(first)
        assert j["status"] == "scheduled" and j["attempts"] == 0 and "unavailable" in j["note"]
        at += timedelta(minutes=61)
    assert await db().agent_log.count_documents({"ws": uid, "agent": "followup"}) == 1        # one line, not one an hour
    real_engine(monkeypatch, fine)
    await scheduler.tick(at=at)
    assert (await _job(first))["status"] == "done"
    assert await db().approvals.count_documents({"lead_id": lead["_id"], "status": "pending"}) == 1


async def test_two_follow_ups_that_waited_make_one_message(client, monkeypatch):
    uid, lead, jobs_ = await _lead_with_followups(client, "9838200004", "Nikhil Jain")
    real_engine(monkeypatch, refused)
    at = jobs_[0]["run_at"] + timedelta(minutes=1)
    await scheduler.tick(at=at)
    at = jobs_[1]["run_at"] + timedelta(minutes=1)      # the second one is due and the AI is still down
    await scheduler.tick(at=at)
    real_engine(monkeypatch, fine)
    await scheduler.tick(at=at + timedelta(minutes=61))
    one, two = await _job(jobs_[0]), await _job(jobs_[1])
    assert one["status"] == "skipped" and "later follow-up" in one["note"] and two["status"] == "done"
    assert await db().approvals.count_documents({"lead_id": lead["_id"]}) == 1


async def test_a_follow_up_is_given_up_after_three_days_down(client, monkeypatch):
    uid, lead, jobs_ = await _lead_with_followups(client, "9838200005", "Farah Siddiqui")
    real_engine(monkeypatch, refused)
    last = jobs_[-1]              # no later follow-up takes its place
    at = last["run_at"] + timedelta(minutes=1)
    await scheduler.tick(at=at)
    await scheduler.tick(at=at + timedelta(days=3, minutes=1))
    j = await _job(last)
    assert j["status"] == "failed" and "too long" in j["note"]


async def test_a_busy_ai_still_gives_up_after_three_tries(client, monkeypatch):
    uid, lead, jobs_ = await _lead_with_followups(client, "9838200006", "Meera Kulkarni")
    real_engine(monkeypatch, busy)
    at = jobs_[0]["run_at"] + timedelta(minutes=1)
    for _ in range(3):
        await scheduler.tick(at=at)
        at += timedelta(minutes=31)
    j = await _job(jobs_[0])
    assert j["status"] == "failed" and "busy" in j["note"]
