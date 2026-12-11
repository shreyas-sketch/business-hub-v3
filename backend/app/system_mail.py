"""
OwnerDesk's own email to its users (not to their customers): today, the password reset link. Sent through Resend
(https://resend.com, POST /emails). Customers' email (payment follow-ups, proposals, invoices) stays on SES (app/mailer.py).

- RESEND_API_KEY and RESEND_FROM (a sender on a domain verified in Resend, e.g. "OwnerDesk <no-reply@mail.employz.ai>").
- No key on a laptop or in tests: written to the `outbox` collection instead of sent, like the other channels.
- No key on a real deployment: nothing is sent, the failure is logged, and the caller decides what the person sees.
"""
import logging

import httpx

from .config import settings
from .db import db, now

log = logging.getLogger("system_mail")


def configured() -> bool:
    return bool(settings.resend_api_key and settings.resend_from)


def http_client() -> httpx.AsyncClient:
    """One place to build the HTTP client, so tests can put a fake Resend behind it."""
    return httpx.AsyncClient(timeout=15)


async def send(to: str, subject: str, text: str, html: str, kind: str) -> dict:
    """{"sent": bool, "via": "resend" | "dev" | "none", "id": str | None}. Never raises."""
    if configured():
        try:
            async with http_client() as client:
                r = await client.post(f"{settings.resend_api_base}/emails",
                                      headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                                      json={"from": settings.resend_from, "to": [to], "subject": subject, "text": text, "html": html,
                                            "tags": [{"name": "kind", "value": kind}]})
            if r.status_code >= 300:
                log.error("Resend refused the %s email: %s %s", kind, r.status_code, r.text[:200])
                return {"sent": False, "via": "resend", "id": None}
            return {"sent": True, "via": "resend", "id": (r.json() or {}).get("id")}
        except Exception as e:  # noqa: BLE001  a network failure must not become a 500 on the reset page
            log.error("Resend: the %s email failed: %s", kind, str(e)[:200])
            return {"sent": False, "via": "resend", "id": None}
    if settings.local_dev:
        await db().outbox.insert_one({"channel": "email", "via": "resend-dev", "to": to, "kind": kind, "subject": subject, "text": text, "at": now()})
        log.info("DEV email → %s [%s] %s", to, kind, subject)
        return {"sent": True, "via": "dev", "id": None}
    log.error("No RESEND_API_KEY / RESEND_FROM: the %s email to %s was not sent", kind, to[-12:])
    return {"sent": False, "via": "none", "id": None}
