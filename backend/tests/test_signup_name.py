"""A new account always has the person's name: by mobile code, by email, through a team invite. Logging in never asks again."""
from app.db import db, now
from app.services import new_id
from tests.conftest import login


async def _code(client, phone: str) -> str:
    r = await client.post("/api/auth/otp", json={"phone": phone})
    assert r.status_code == 200, r.text
    return r.json()["dev_code"]


async def test_a_new_number_needs_a_name_and_the_code_still_works_after(client):
    code = await _code(client, "9811200001")
    r = await client.post("/api/auth/verify", json={"phone": "9811200001", "code": code})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "name_required"
    for blank in ("", "   ", "123 456", "--"):
        r = await client.post("/api/auth/verify", json={"phone": "9811200001", "code": code, "name": blank})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "name_required", blank
    assert not await db().users.find_one({"phone": "+919811200001"})          # nothing made yet
    r = await client.post("/api/auth/verify", json={"phone": "9811200001", "code": code, "name": "  Asha   Mehta "})
    assert r.status_code == 200 and r.json()["new"] is True                    # the same code, with the name
    assert (await client.get("/api/me")).json()["user"]["name"] == "Asha Mehta"


async def test_hindi_and_marathi_names_are_names(client):
    code = await _code(client, "9811200002")
    r = await client.post("/api/auth/verify", json={"phone": "9811200002", "code": code, "name": "आशा मेहता"})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/me")).json()["user"]["name"] == "आशा मेहता"


async def test_an_existing_account_logs_in_without_a_name(client):
    await login(client, "9811200003", name="Ravi Kulkarni")
    await client.post("/api/auth/logout")
    code = await _code(client, "9811200003")
    r = await client.post("/api/auth/verify", json={"phone": "9811200003", "code": code})
    assert r.status_code == 200 and r.json()["new"] is False
    assert (await client.get("/api/me")).json()["user"]["name"] == "Ravi Kulkarni"


async def test_a_team_invite_brings_the_name(client):
    await db().team_invites.insert_one({"_id": new_id(), "phone": "+919811200004", "name": "Kapil Shah", "role": "staff",
                                        "status": "pending", "owner_id": "someone", "created_at": now()})
    code = await _code(client, "9811200004")
    r = await client.post("/api/auth/verify", json={"phone": "9811200004", "code": code})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/me")).json()["user"]["name"] == "Kapil Shah"


async def test_email_sign_up_needs_a_name(client):
    body = {"email": "nina@example.in", "password": "longenough1", "phone": "9811200005"}
    for name in (None, "", "  ", "42"):
        r = await client.post("/api/auth/register", json={**body, **({"name": name} if name is not None else {})})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "name_required", name
    assert not await db().users.find_one({"email": "nina@example.in"})
    r = await client.post("/api/auth/register", json={**body, "name": "Nina Desai"})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/me")).json()["user"]["name"] == "Nina Desai"
