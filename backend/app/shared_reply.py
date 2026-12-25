"""
The automatic reply for owners who haven't connected a WhatsApp number of their own (the one-day event, 26 Dec 2026).

While an attendee's access code is open, a customer's inquiry on their page is answered at once from ONE connected number: the
account the admin chooses (Admin → Live event). It uses that account's approved "instant reply" template, whose two blanks are
the customer's first name and the attendee's business name, so the reply names the attendee's business. Off until the admin
switches it on. An owner whose own number answers never uses it, and it stops for each attendee when their access ends.

If the customer writes back, the message reaches the chosen account's WhatsApp; its AI must not answer for another business,
so chat_ai asks `answered_for_another` first.

config         {_id "shared_reply", on, owner_id, updated_at, by}
shared_replies {_id, ws (the attendee), sender, business, phone (digits), sent, at}
"""
from datetime import timedelta

from . import connections, integrations, plans
from .agents.growth import DOUBLE_TAP, PER_NUMBER_PER_DAY, first_reply_key
from .agents.jobs import claim_again, get_settings, record, release
from .db import db, now
from .services import new_id
from .text import greeting_name

PER_DAY = 3000                       # across every attendee: protects the chosen number
QUIET_FOR = timedelta(days=2)        # the chosen account's AI leaves these customers' chats to a person for this long


async def setting() -> dict:
    return await db().config.find_one({"_id": "shared_reply"}) or {}


async def _sender(owner_id: str | None) -> tuple[dict | None, str]:
    """(the connection to send with, "") or (None, why not)."""
    owner = await db().users.find_one({"_id": owner_id}) if owner_id else None
    if not owner or owner.get("disabled"):
        return None, "Choose the account whose WhatsApp number sends the replies."
    conn = await connections.get(owner_id, "whatsapp")
    if not connections.ready("whatsapp", conn):
        return None, "That account's WhatsApp number isn't connected."
    if not conn.get("tpl_instant"):
        return None, "That account has no instant reply template set in Connections."
    return conn, ""


async def reply(owner: dict, business: dict, lead: dict) -> dict | None:
    """Answers this inquiry from the shared number. None when it isn't for this owner (off, or no open access code)."""
    if not lead.get("phone") or not plans.code_trial(owner):
        return None
    cfg = await setting()
    ws = owner["_id"]
    if not cfg.get("on") or cfg.get("owner_id") == ws or not (await get_settings(ws, "instant_reply")).get("on", True):
        return None
    conn, _why = await _sender(cfg.get("owner_id"))
    if not conn:
        return {"sent": False, "via": "shared-not-ready"}
    to = integrations.digits(lead["phone"])
    day_ago = now() - timedelta(days=1)
    if await db().shared_replies.count_documents({"phone": to, "sent": True, "at": {"$gt": day_ago}}) >= PER_NUMBER_PER_DAY:
        return {"sent": False, "via": "skipped-number"}
    if await db().shared_replies.count_documents({"sent": True, "at": {"$gt": day_ago}}) >= PER_DAY:
        return {"sent": False, "via": "skipped-cap"}
    key = first_reply_key(ws, to, lead)
    if not await claim_again(key, DOUBLE_TAP):
        return {"sent": False, "via": "skipped-repeat"}
    name, biz = greeting_name(lead.get("name", "")) or "there", business.get("name") or "us"
    # noted before sending, so an answer that comes straight back already finds it
    row = {"_id": new_id(), "ws": ws, "sender": cfg["owner_id"], "business": biz, "phone": to, "sent": True, "at": now()}
    await db().shared_replies.insert_one(row)
    res = await integrations.wa_template(cfg["owner_id"], conn, to, conn["tpl_instant"], [name, biz], lead.get("name", ""), "instant")
    who = lead.get("name") or "a new lead"
    if res.get("sent"):
        await record(ws, "instant_reply", "done", f"Replied to {who} on WhatsApp for you.", ref=lead["_id"])
    else:
        await release(key)
        await db().shared_replies.update_one({"_id": row["_id"]}, {"$set": {"sent": False, "error": str(res.get("error") or "")[:300]}})
        await record(ws, "instant_reply", "failed", f"Couldn't reply to {who} on WhatsApp.", ref=lead["_id"])
    return {"sent": bool(res.get("sent")), "via": "shared", "at": now()}


async def answered_for_another(sender: str, thread: dict) -> bool:
    """The last thing this customer got from `sender`'s number was a reply on behalf of another business."""
    last = await db().shared_replies.find_one({"sender": sender, "phone": integrations.digits(thread["phone"]), "sent": True,
                                               "at": {"$gt": now() - QUIET_FOR}}, {"at": 1}, sort=[("at", -1)])
    return bool(last and (not thread.get("last_out_at") or thread["last_out_at"] < last["at"]))


async def view() -> dict:
    cfg = await setting()
    owner = await db().users.find_one({"_id": cfg.get("owner_id")}, {"phone": 1}) if cfg.get("owner_id") else None
    b = await db().businesses.find_one({"owner_id": cfg.get("owner_id")}, {"name": 1}) if owner else None
    _conn, why = await _sender(cfg.get("owner_id")) if owner else (None, "")
    day_ago = now() - timedelta(days=1)
    return {"on": bool(cfg.get("on")), "phone": (owner or {}).get("phone", ""), "business": (b or {}).get("name", ""), "problem": why,
            "sent_today": await db().shared_replies.count_documents({"sent": True, "at": {"$gt": day_ago}}),
            "failed_today": await db().shared_replies.count_documents({"sent": False, "at": {"$gt": day_ago}})}


async def save(on: bool, owner_id: str | None, by: str) -> str:
    """Saves it, or returns why it can't be switched on."""
    if on:
        conn, why = await _sender(owner_id)
        if not conn:
            return why
    await db().config.update_one({"_id": "shared_reply"}, {"$set": {"on": on, "owner_id": owner_id, "updated_at": now(), "by": by}}, upsert=True)
    return ""


async def ensure_indexes() -> None:
    await db().shared_replies.create_index([("phone", 1), ("at", -1)])
    await db().shared_replies.create_index("at")
