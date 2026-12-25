"""The event link that opens the hub on joining: no pack and no access code to type. Every name and number is invented."""
import asyncio

from app.db import db
from tests.conftest import PROFILE, new_owner
from tests.test_access_codes import admin_with, end_now, me, uid

EVENT = {"open": True, "ai": True, "pack_cap": 100, "ai_cap": 100}
JOIN = {"event": "ROOM-1", "business_name": " Asha  Sweets ", "about": "Fresh sweets for offices", "city": "Pune"}


async def room(direct=True, **code):
    a = await admin_with(tokens=100, images=30, **code)
    assert (await a.post("/api/admin/cohorts", json={"code": "ROOM-1", "name": "Workshop"})).status_code == 200
    r = await a.put("/api/admin/event/ROOM-1", json={**EVENT, **({"join_code": "webinar 27"} if direct else {})})
    assert r.status_code == 200, r.text
    return a


async def test_joining_opens_the_hub_with_no_pack_and_no_code(client):
    await room()
    r = await client.get("/api/event/form?e=room-1")
    assert r.json()["direct"] is True and "WEBINAR27" not in r.text      # the code itself is never sent to the page
    c = await new_owner("9838400001", cohort="ROOM-1", src="event")
    assert (await me(c))["paywall"]
    assert (await c.post("/api/event/join", json={**JOIN, "business_name": ""})).status_code == 400
    assert (await c.post("/api/event/join", json={**JOIN, "about": ""})).status_code == 400
    assert (await me(c))["paywall"]
    assert (await c.post("/api/event/join", json=JOIN)).json() == {"ok": True, "open": True}
    m = await me(c)
    assert m["paywall"] is None and m["code_access"] and m["progress"]["profile"] and m["runs"]["left"] == 100 and m["images"]["allowance"] == 30
    b = await db().businesses.find_one({"owner_id": await uid(c)})
    assert (b["name"], b["industry"], b["city"], b["whatsapp"]) == ("Asha Sweets", "Fresh sweets for offices", "Pune", "9838400001")
    assert (await db().agent_settings.find_one({"_id": f"{await uid(c)}:followup"}))["on"] is True
    assert await db().event_runs.count_documents({}) == 0
    # again, and twice at once: one place on the code, nothing changed
    await asyncio.gather(*(c.post("/api/event/join", json={**JOIN, "business_name": "Other"}) for _ in range(3)))
    assert (await db().access_codes.find_one({"_id": "WEBINAR27"}))["uses"] == 1
    assert (await db().businesses.find_one({"owner_id": await uid(c)}))["name"] == "Asha Sweets"


async def test_pressed_twice_at_once_the_first_time_takes_one_place(client):
    await room()
    c = await new_owner("9838400002", cohort="ROOM-1")
    rs = await asyncio.gather(*(c.post("/api/event/join", json=JOIN) for _ in range(4)))
    assert {r.status_code for r in rs} == {200} and (await me(c))["paywall"] is None
    assert (await db().access_codes.find_one({"_id": "WEBINAR27"}))["uses"] == 1
    assert await db().businesses.count_documents({"owner_id": await uid(c)}) == 1


async def test_someone_who_signed_up_earlier_without_the_code_keeps_their_business_and_gets_in(client):
    await room()
    c = await new_owner("9838400003")
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200
    assert (await me(c))["paywall"]
    assert (await c.post("/api/event/join", json={"event": "ROOM-1"})).json()["open"] is True
    m = await me(c)
    assert m["paywall"] is None
    assert (await db().businesses.find_one({"owner_id": await uid(c)}))["name"] == PROFILE["name"]
    assert (await db().users.find_one({"_id": await uid(c)}))["cohort"] == "ROOM-1"


async def test_after_the_end_or_when_full_the_hub_stays_shut(client):
    await room(max_uses=1)
    c, late = await new_owner("9838400004", cohort="ROOM-1"), await new_owner("9838400005", cohort="ROOM-1")
    assert (await c.post("/api/event/join", json=JOIN)).json()["open"] is True
    assert (await late.post("/api/event/join", json=JOIN)).json() == {"ok": True, "open": False}
    assert (await me(late))["paywall"]
    await end_now(c)
    assert (await c.post("/api/event/join", json=JOIN)).json()["open"] is False      # the link never gives a second turn


async def test_the_switch_needs_an_open_code_and_off_brings_the_pack_back(client):
    a = await room(direct=False)
    assert (await client.get("/api/event/form?e=ROOM-1")).json()["direct"] is False
    c = await new_owner("9838400006", cohort="ROOM-1")
    assert (await c.post("/api/event/join", json=JOIN)).status_code == 409 and (await me(c))["paywall"]
    assert (await a.put("/api/admin/event/ROOM-1", json={**EVENT, "join_code": "NOSUCH"})).status_code == 400
    assert (await a.put("/api/admin/event/ROOM-1", json={**EVENT, "join_code": "WEBINAR27"})).json()["join_code"] == "WEBINAR27"
    assert (await a.put("/api/admin/event/ROOM-1", json=EVENT)).json()["join_code"] == "WEBINAR27"        # other settings leave it on
    assert (await client.post("/api/event/join", json=JOIN)).status_code == 401
    await a.put("/api/admin/event/ROOM-1", json={**EVENT, "open": False})
    assert (await c.post("/api/event/join", json=JOIN)).status_code == 409
    assert (await a.put("/api/admin/event/ROOM-1", json={**EVENT, "join_code": ""})).json()["join_code"] == ""
    assert (await client.get("/api/event/form?e=ROOM-1")).json()["direct"] is False
