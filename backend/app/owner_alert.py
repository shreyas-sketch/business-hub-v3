"""
A reminder to the owner from the hub's own WhatsApp number (the owner-alert template, AISENSY_OWNER_ALERT_CAMPAIGN:
{{1}} the business, {{2}} the line), plus the same line as a notice in the hub. Never to a customer.

Used by agent jobs. If WhatsApp is set up but doesn't take the message (busy, a rate limit at a full event room), the job
runs again in RETRY_MINUTES, up to jobs.MAX_ATTEMPTS times, and the hub notice is left only once: when the message went,
on the last try, or straight away when WhatsApp isn't set up or the owner has no number.
"""
from . import messaging
from .agents import jobs
from .agents.catalog import RetrySoon
from .config import settings
from .db import db
from .services import notify

RETRY_MINUTES = 2


async def deliver(owner: dict, text: str, kind: str, job: dict | None) -> str:
    """Sends `text` to the owner; returns a short note on how it went, for the activity log."""
    sent = {"sent": False, "via": "no-phone"}
    if owner.get("phone"):
        b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1}) or {}
        sent = await messaging.whatsapp_template(owner["phone"], settings.aisensy_owner_alert_campaign, owner.get("name", ""),
                                                 [b.get("name") or "your business", text[:900]], kind)
    can_wait = sent["via"] not in ("no-phone", "whatsapp-not-configured")
    if not sent["sent"] and can_wait and not jobs.last_try(job):
        raise RetrySoon(f"WhatsApp didn't take the message; trying again in {RETRY_MINUTES} minutes.", RETRY_MINUTES)
    await notify(owner["_id"], text[:600])
    if sent["sent"]:
        return "Sent to your WhatsApp."
    if sent["via"] == "no-phone":
        return "Shown in the hub; there's no WhatsApp number on the account."
    if sent["via"] == "whatsapp-not-configured":
        return "Shown in the hub; WhatsApp isn't set up."
    return f"Shown in the hub; WhatsApp didn't take it after {jobs.MAX_ATTEMPTS} tries."
