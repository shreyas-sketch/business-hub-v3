"""Forgot password: a one-time link by email through Resend (app/system_mail.py, routers/auth.py). Plus email login keeping
super admins and coaches as they are. Every person, number and address here is invented."""
from contextlib import contextmanager
from datetime import timedelta

import httpx

from app import system_mail
from app.config import settings
from app.db import db, now
from tests.conftest import new_owner

BASE = "https://hub.example.in"


@contextmanager
def setting(**kw):
    old = {k: getattr(settings, k) for k in kw}
    for k, v in kw.items():
        object.__setattr__(settings, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            object.__setattr__(settings, k, v)


def fresh() -> httpx.AsyncClient:
    from app.main import app
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE)


async def _email_owner(email: str, phone: str, password: str = "first-password-1") -> httpx.AsyncClient:
    c = fresh()
    r = await c.post("/api/auth/register", json={"name": "Invented Owner", "email": email, "password": password, "phone": phone})
    assert r.status_code == 200, r.text
    return c


def _token(link: str) -> str:
    assert link.startswith(f"{BASE}/reset#")
    return link.split("#", 1)[1]


async def test_the_link_sets_a_new_password_logs_out_elsewhere_and_logs_this_one_in(client):
    other_device = await _email_owner("riya@invented-tiffins.in", "9833100001")
    assert (await other_device.get("/api/me")).status_code == 200

    c = fresh()
    r = await c.post("/api/auth/password/forgot", json={"email": " Riya@Invented-Tiffins.in "})
    assert r.status_code == 200, r.text
    link = r.json()["dev_link"]                                      # no Resend key in tests: shown, and in the outbox
    mail = await db().outbox.find_one({"channel": "email", "kind": "password_reset", "to": "riya@invented-tiffins.in"})
    assert mail and link in mail["text"] and "Hello Invented" in mail["text"]
    stored = await db().password_resets.find_one({})
    assert _token(link) not in str(stored)                           # only its hash is kept

    check = (await c.post("/api/auth/password/reset/check", json={"token": _token(link)})).json()
    assert check["ok"] and check["email"].endswith("@invented-tiffins.in") and "riya" not in check["email"]

    assert (await c.post("/api/auth/password/reset", json={"token": _token(link), "password": "short"})).status_code == 400
    r = await c.post("/api/auth/password/reset", json={"token": _token(link), "password": "second-password-2"})
    assert r.status_code == 200, r.text
    assert (await c.get("/api/me")).status_code == 200               # logged in here
    assert (await other_device.get("/api/me")).status_code == 401    # and out everywhere else

    old = await fresh().post("/api/auth/login", json={"email": "riya@invented-tiffins.in", "password": "first-password-1"})
    assert old.status_code == 400
    new = await fresh().post("/api/auth/login", json={"email": "riya@invented-tiffins.in", "password": "second-password-2"})
    assert new.status_code == 200

    # once only
    again = await c.post("/api/auth/password/reset", json={"token": _token(link), "password": "third-password-3"})
    assert again.status_code == 400 and "expired" in again.json()["detail"]
    assert (await c.post("/api/auth/password/reset/check", json={"token": _token(link)})).json() == {"ok": False}


async def test_an_unknown_email_gets_the_same_answer_and_nothing_is_sent(client):
    r = await fresh().post("/api/auth/password/forgot", json={"email": "nobody@invented-nowhere.in"})
    assert r.status_code == 200 and r.json() == {"ok": True, "minutes": settings.password_reset_minutes}
    assert await db().outbox.count_documents({"kind": "password_reset"}) == 0
    assert (await fresh().post("/api/auth/password/forgot", json={"email": "not an email"})).status_code == 400


async def test_an_old_link_stops_working_when_a_new_one_is_sent_and_links_expire(client):
    await _email_owner("kiran@invented-repairs.in", "9833100002")
    c = fresh()
    first = _token((await c.post("/api/auth/password/forgot", json={"email": "kiran@invented-repairs.in"})).json()["dev_link"])
    second = _token((await c.post("/api/auth/password/forgot", json={"email": "kiran@invented-repairs.in"})).json()["dev_link"])
    assert (await c.post("/api/auth/password/reset", json={"token": first, "password": "a-new-password-1"})).status_code == 400
    await db().password_resets.update_many({}, {"$set": {"expires_at": now() - timedelta(minutes=1)}})
    assert (await c.post("/api/auth/password/reset", json={"token": second, "password": "a-new-password-1"})).status_code == 400


async def test_a_paused_account_gets_no_link(client):
    await _email_owner("paused@invented-shop.in", "9833100003")
    await db().users.update_one({"email": "paused@invented-shop.in"}, {"$set": {"disabled": True}})
    r = await fresh().post("/api/auth/password/forgot", json={"email": "paused@invented-shop.in"})
    assert r.status_code == 200 and "dev_link" not in r.json()


async def test_with_a_resend_key_the_email_goes_to_resend(client, monkeypatch):
    await _email_owner("meera@invented-studio.in", "9833100004")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "invented-email-id"})
    monkeypatch.setattr(system_mail, "http_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with setting(resend_api_key="re_invented_key", resend_from="OwnerDesk <no-reply@mail.invented.in>"):
        r = await fresh().post("/api/auth/password/forgot", json={"email": "meera@invented-studio.in"})
    assert r.status_code == 200 and "dev_link" not in r.json()       # a real email went: the link isn't shown
    assert len(seen) == 1
    req = seen[0]
    assert str(req.url) == "https://api.resend.com/emails" and req.headers["authorization"] == "Bearer re_invented_key"
    import json
    body = json.loads(req.content)
    assert body["to"] == ["meera@invented-studio.in"] and body["from"] == "OwnerDesk <no-reply@mail.invented.in>"
    assert "/reset#" in body["text"] and "/reset#" in body["html"] and body["subject"] == "Reset your OwnerDesk password"
    assert await db().outbox.count_documents({"kind": "password_reset"}) == 0


async def test_when_resend_refuses_the_person_is_told_to_use_the_whatsapp_code(client, monkeypatch):
    await _email_owner("arjun@invented-garage.in", "9833100005")
    monkeypatch.setattr(system_mail, "http_client", lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(422, json={"message": "domain not verified"}))))
    with setting(resend_api_key="re_invented_key", resend_from="OwnerDesk <no-reply@mail.invented.in>"):
        r = await fresh().post("/api/auth/password/forgot", json={"email": "arjun@invented-garage.in"})
    assert r.status_code == 503 and "WhatsApp" in r.json()["detail"]


async def test_email_login_keeps_a_super_admin_and_a_coach_as_they_are(client):
    sup, coach_phone = "+919999900009", "9800700009"
    with setting(superadmin_phones=(sup,)):
        boss = await new_owner(sup)
        assert (await boss.put("/api/auth/password", json={"email": "boss@invented-hq.in", "password": "boss-password-1"})).status_code == 200
        c = fresh()
        assert (await c.post("/api/auth/login", json={"email": "boss@invented-hq.in", "password": "boss-password-1"})).status_code == 200
        me = (await c.get("/api/me")).json()
        assert me["user"]["role"] == "admin" and me["user"]["level"] == "superadmin"
        # and an email sign-up can't take a super admin's number
        r = await fresh().post("/api/auth/register", json={"name": "Invented", "email": "x@invented-hq.in", "password": "password-123",
                                                           "phone": "9999900009"})
        assert r.status_code in (403, 409)

        assert (await boss.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": coach_phone})).status_code == 200
        coach = await new_owner(coach_phone, name="Invented Coach")
        assert (await coach.put("/api/auth/password", json={"email": "coach@invented-hq.in", "password": "coach-password-1"})).status_code == 200
        c = fresh()
        assert (await c.post("/api/auth/login", json={"email": "coach@invented-hq.in", "password": "coach-password-1"})).status_code == 200
        assert (await db().users.find_one({"email": "coach@invented-hq.in"}))["role"] == "coach"
