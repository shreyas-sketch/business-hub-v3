"""
A reminder to the owner from the hub's own WhatsApp number (the owner-alert template, AISENSY_OWNER_ALERT_CAMPAIGN:
{{1}} the business, {{2}} the line, or a template of its own such as AISENSY_FOLLOWUP_CAMPAIGN for CRM follow-ups), plus
the same line as a notice in the hub. Never to a customer.

Used by agent jobs. If WhatsApp is set up but doesn't take the message (busy, a rate limit at a full event room), the job
runs again in RETRY_MINUTES, up to jobs.MAX_ATTEMPTS times, and the hub notice is left only once: when the message went,
on the last try, or straight away when WhatsApp isn't set up or the owner has no number.

A message the WhatsApp tool took can still be refused by Meta afterwards; wa_delivery remembers it so its delivery status
can say so in the activity log.
"""
from . import messaging, wa_delivery
from .agents import jobs
from .agents.catalog import RetrySoon
from .config import settings
from .db import db
from .services import notify

RETRY_MINUTES = 2
WA_MAX = 850   # {{2}}: Meta refuses a template message longer than 1,024 characters, fixed text and business name included


async def deliver(owner: dict, text: str, kind: str, job: dict | None, campaign: str | None = None, wa_text: str | None = None) -> str:
    """Sends `text` to the owner; returns a short note on how it went, for the activity log.
    `campaign`: a template of its own for this kind of alert (default: the owner-alert template); `wa_text`: what goes in
    its {{2}} when that differs from the hub notice."""
    campaign = campaign or settings.aisensy_owner_alert_campaign
    sent = {"sent": False, "via": "no-phone"}
    if owner.get("phone"):
        b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1}) or {}
        sent = await messaging.whatsapp_template(owner["phone"], campaign, owner.get("name", ""),
                                                 [b.get("name") or "your business", (wa_text or text)[:WA_MAX]], kind)
    can_wait = sent["via"] not in ("no-phone", "whatsapp-not-configured")
    if not sent["sent"] and can_wait and not jobs.last_try(job):
        raise RetrySoon(f"WhatsApp didn't take the message; trying again in {RETRY_MINUTES} minutes.", RETRY_MINUTES)
    await notify(owner["_id"], text[:600])
    if sent["sent"]:
        await wa_delivery.remember(owner["_id"], kind, owner["phone"], campaign, sent, job_id=(job or {}).get("_id"), text=text)
        return "Sent to WhatsApp. If WhatsApp doesn't deliver it, a line here will say why."
    if sent["via"] == "no-phone":
        return "Shown in the hub; there's no WhatsApp number on the account."
    if sent["via"] == "whatsapp-not-configured":
        return "Shown in the hub; WhatsApp isn't set up."
    return f"Shown in the hub; WhatsApp didn't take it after {jobs.MAX_ATTEMPTS} tries."
