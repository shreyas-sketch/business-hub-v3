"""
What became of the hub's WhatsApp alerts to owners after the WhatsApp tool took them.

AiSensy answers a send at once ("accepted"). Meta decides afterwards whether the message is delivered, and can refuse it:
for example 131049, "not delivered to maintain healthy ecosystem engagement", Meta's cap on marketing messages per person,
which hits a template Meta has put in the Marketing category. Without this, the hub's activity log said "Sent" for a
message the owner never got.

owner_alert.deliver() remembers each alert it hands over (wa_sends). AiSensy's message-status webhook then reports sent /
delivered / read / failed (/api/hooks/whatsapp-status/<secret>, or the older /api/hooks/day1-status/<secret>; both feed
the Day-1 reports and these alerts). A failure goes in the agent's activity log with Meta's reason in plain words, and on
the job, so the owner and the team see it. The hub notice of the alert itself was already left when it was sent.

wa_sends {_id, ws, kind, job_id, phone, campaign, message_id, text, status: accepted|sent|delivered|read|failed,
          reason, code, sent_at, updated_at}

Matching a status to a send: by WhatsApp message id when AiSensy returned one at send time and the webhook carries the
same id; otherwise the latest alert to that number in the last FALLBACK_WINDOW (approximate: two alerts to one number
within minutes of each other can be confused, which only changes which of them shows the failure).
"""
import logging
from datetime import timedelta

from .db import db, now
from .services import new_id

log = logging.getLogger("wa_delivery")

FALLBACK_WINDOW = timedelta(hours=2)
RANK = {"accepted": 0, "sent": 1, "delivered": 2, "read": 3}
KNOWN = ("sent", "delivered", "read", "failed")

# Meta's error codes an owner-alert template meets, in plain words
REASONS = {
    131049: "WhatsApp held it back to limit marketing messages to this number (Meta error 131049). The template needs "
            "the Utility category in AiSensy",
    130472: "WhatsApp held it back: this number is in a Meta test that limits marketing messages (Meta error 130472)",
    131026: "this number can't receive it: it isn't on WhatsApp, or hasn't accepted WhatsApp's latest terms (Meta error 131026)",
    131050: "this number has asked not to get marketing messages (Meta error 131050)",
    131042: "a billing problem on the hub's WhatsApp account (Meta error 131042)",
    131047: "more than 24 hours have passed since the number last wrote to the hub (Meta error 131047)",
    132000: "the template's variables don't match what was approved (Meta error 132000)",
    132001: "the template doesn't exist in that language or isn't approved (Meta error 132001)",
    132015: "the template is paused by Meta for low quality (Meta error 132015)",
    132016: "the template is disabled by Meta for low quality (Meta error 132016)",
}
PHRASES = (("healthy ecosystem", 131049), ("part of an experiment", 130472))


async def ensure_indexes() -> None:
    d = db()
    await d.wa_sends.create_index("message_id", sparse=True)
    await d.wa_sends.create_index([("phone", 1), ("sent_at", -1)])
    try:   # only the last few months matter
        await d.wa_sends.create_index("sent_at", name="wa_sends_ttl", expireAfterSeconds=90 * 86400)
    except Exception:  # noqa: BLE001
        pass


async def remember(ws: str, kind: str, phone: str, campaign: str, result: dict, job_id: str | None = None, text: str = "") -> None:
    """After the WhatsApp tool took an alert (result["sent"] true): keep it, so its delivery status can find it.
    Never raises: the alert has gone either way."""
    at = now()
    try:
        await db().wa_sends.insert_one({"_id": new_id(), "ws": ws, "kind": kind, "job_id": job_id, "phone": phone, "campaign": campaign,
                                        "message_id": result.get("id"), "text": (text or "")[:600], "status": "accepted",
                                        "reason": "", "code": None, "sent_at": at, "updated_at": at})
    except Exception:  # noqa: BLE001
        log.exception("Could not keep WhatsApp %s to %s for its delivery status", kind, phone)


# ───────────────────────── reading a status webhook ─────────────────────────
def _code_of(x) -> int | None:
    try:
        return int(str(x).strip())
    except (TypeError, ValueError):
        return None


def _reason_from(node: dict) -> tuple[int | None, str]:
    """(Meta error code, its text) from a status: Meta's errors list, or AiSensy's failure fields, whichever is there."""
    cands = []
    for k in ("errors", "error", "failureResponse", "failure_response", "failure"):
        v = node.get(k)
        cands.extend(v if isinstance(v, list) else [v])
    for c in cands:
        if isinstance(c, dict):
            code = _code_of(c.get("code") or c.get("error_code"))
            text = next((str(c[k]) for k in ("reason", "message", "title", "error_message", "details") if c.get(k)), "")
            if not text and isinstance(c.get("error_data"), dict):
                text = str(c["error_data"].get("details") or "")
            if code or text:
                return code, text
        elif isinstance(c, str) and c.strip():
            return None, c.strip()
    text = next((str(node[k]) for k in ("failureReason", "failure_reason", "reason", "errorMessage") if node.get(k)), "")
    return _code_of(node.get("errorCode") or node.get("error_code")), text


def _phone_from(raw) -> str | None:
    from .day1_runs import _phone_from as day1_phone
    return day1_phone(raw)


def events_in(payload) -> list[tuple[str, str, str | None, int | None, str]]:
    """(phone, status, message id, error code, error text) from a WhatsApp status webhook: Meta's shape
    (entry → changes → value → statuses) or a flat one such as AiSensy's ({phone/destination/…, status/event}), also under
    "data", "payload" or "data" → "message"."""
    out = []
    if not isinstance(payload, dict):
        return out
    for entry in payload.get("entry") or []:
        for change in (entry or {}).get("changes") or []:
            for st in ((change or {}).get("value") or {}).get("statuses") or []:
                if isinstance(st, dict):
                    code, text = _reason_from(st)
                    out.append((_phone_from(st.get("recipient_id")), str(st.get("status") or "").lower(), st.get("id"), code, text))
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    for node in (payload, data, payload.get("payload"), data.get("message")):
        if not isinstance(node, dict):
            continue
        phone = next((node.get(k) for k in ("phone", "phone_number", "destination", "mobile", "to", "waId", "wa_id", "recipient_id") if node.get(k)), None)
        status = next((node.get(k) for k in ("status", "event", "message_status", "type") if node.get(k)), None)
        mid = next((node.get(k) for k in ("messageId", "message_id", "wamid", "id") if isinstance(node.get(k), str)), None)
        if phone and status:
            code, text = _reason_from(node)
            out.append((_phone_from(phone), str(status).lower().split(".")[-1], mid, code, text))
    return [e for e in out if e[0] and e[1] in KNOWN]


def plain_reason(code: int | None, text: str) -> str:
    low = (text or "").lower()
    code = code or next((c for phrase, c in PHRASES if phrase in low), None)
    if code in REASONS:
        return REASONS[code]
    if text:
        return f"{text.strip().rstrip('.')}" + (f" (Meta error {code})" if code else "")
    return f"WhatsApp gave error {code}" if code else "WhatsApp gave no reason"


# ───────────────────────── recording it ─────────────────────────
async def _find(phone: str, message_id: str | None) -> dict | None:
    if message_id:
        doc = await db().wa_sends.find_one({"message_id": message_id})
        if doc:
            return doc if doc["phone"] == phone else None
    return await db().wa_sends.find_one({"phone": phone, "sent_at": {"$gte": now() - FALLBACK_WINDOW}}, sort=[("sent_at", -1)])


async def record_status(phone: str, status: str, message_id: str | None = None, code: int | None = None, text: str = "") -> bool:
    """Puts a delivery status on the alert it is about. Returns whether one was found."""
    doc = await _find(phone, message_id)
    if not doc:
        return False
    at = now()
    if status == "failed":
        if doc.get("status") == "failed":
            return True
        reason = plain_reason(code, text)
        done = await db().wa_sends.update_one({"_id": doc["_id"], "status": {"$ne": "failed"}},
                                              {"$set": {"status": "failed", "reason": reason, "code": code, "updated_at": at}})
        if done.modified_count:
            await _tell(doc, reason, at)
        return True
    if RANK.get(status, -1) > RANK.get(doc.get("status"), 99):   # never back from read to delivered, never out of failed
        await db().wa_sends.update_one({"_id": doc["_id"], "status": doc.get("status")}, {"$set": {"status": status, "updated_at": at}})
    return True


async def _tell(doc: dict, reason: str, at) -> None:
    """A refused alert: a line in that agent's activity log and on its job, and in the server log for the team."""
    from .agents import jobs
    log.warning("WhatsApp %s to %s was refused after the WhatsApp tool took it: %s", doc.get("kind"), doc.get("phone"), reason)
    note = f"WhatsApp didn't deliver this to your phone: {reason}. It is in your hub's notices."
    if doc.get("job_id"):
        await db().agent_jobs.update_one({"_id": doc["job_id"]}, {"$set": {"note": note[:300], "delivery": "failed"}})
    if doc.get("ws") and doc.get("kind"):
        await jobs.record(doc["ws"], doc["kind"], "failed", note, at)


async def handle(payload) -> int:
    """One status webhook: every status in it goes to the Day-1 reports and to these alerts. Returns how many matched."""
    from . import day1_runs
    matched = 0
    for phone, status, mid, code, text in events_in(payload)[:50]:
        matched += await day1_runs.record_status(phone, status, mid)
        matched += await record_status(phone, status, mid, code, text)
    return matched
