"""Seed for the v2.5 checks (qa/screens_v25.py): two invented members on the v2.3 + v2.4 setup, one invented coach, and the
super admin's number. Everything here is invented. It EMPTIES the database it points at, so it refuses to run unless
DB_NAME starts with "qa" and the hub is in development.

    cd backend && APP_ENV=development APP_URL=http://localhost:8000 DB_NAME=qa25 AI_PROVIDER=mock RUN_SCHEDULER=false \\
        ADMIN_PHONES=+919999900000,+919999900001 SUPERADMIN_PHONES=+919999900000 python3 ../qa/seed_v25.py

- 9820000025  Invented Precision Works (Pune): a new member, only the basics filled in. Picks nothing yet (the check does it).
- 9820000007  Kaveri Home Appliances (Pune): a member with a filled profile, picked Retail, no go-ahead yet.
- 9800700001  Invented Coach, given both members.
- +919999900000 super admin, +919999900001 admin (developer team).
Nothing is made live here: the check presses "Make live" itself.
"""
import asyncio
import os
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("ADMIN_PHONES", "+919999900000,+919999900001")
os.environ.setdefault("SUPERADMIN_PHONES", "+919999900000")
if not os.environ.get("DB_NAME", "").startswith("qa") or os.environ["APP_ENV"] != "development":
    sys.exit("Refusing: set APP_ENV=development and a throwaway DB_NAME that starts with 'qa'.")

import httpx  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app import v23, v24  # noqa: E402
from app.db import connect, now  # noqa: E402
from app.main import app  # noqa: E402

BASE = os.environ.get("APP_URL", "http://localhost:8000")
NEW = ("9820000025", "Owner Precision", {"name": "Invented Precision Works", "city": "Pune", "industry": "CNC machining and fabrication for OEMs",
                                         "offers": [], "ideal_customer": "", "why_us": "", "proof": "", "whatsapp": "98200 00025",
                                         "email": "hello@invented-precision.example", "language": "English"})
KAVERI = ("9820000007", "Owner Test", {"name": "Kaveri Home Appliances", "city": "Pune",
                                       "industry": "Retail and wholesale of kitchen and home appliances, with installation",
                                       "offers": [{"name": "Chimney with installation", "price": "₹14,500", "unit": "onwards"}],
                                       "ideal_customer": "Families setting up a new kitchen", "why_us": "Same-day installation",
                                       "proof": "", "whatsapp": "98200 00007", "email": "hello@kaveri-appliances.example", "language": "English"})
COACH = ("9800700001", "Invented Coach")


async def login(phone: str, name: str) -> httpx.AsyncClient:
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE)
    code = (await c.post("/api/auth/otp", json={"phone": phone})).json()["dev_code"]
    r = await c.post("/api/auth/verify", json={"phone": phone, "code": code, "name": name})
    assert r.status_code == 200, r.text
    return c


async def main():
    d = connect()
    for name in await d.list_collection_names():
        await d[name].delete_many({})
    async with LifespanManager(app):
        await v23.apply("seed")
        await v24.apply("seed")
        ids = []
        for phone, name, profile in (NEW, KAVERI):
            c = await login(phone, name)
            assert (await c.put("/api/business", json=profile)).status_code == 200
            uid = (await c.get("/api/me")).json()["user"]["id"]
            await d.users.update_one({"_id": uid}, {"$set": {"access.lite": now() + timedelta(days=30)}})
            ids.append(uid)
            if phone == KAVERI[0]:
                assert (await c.put("/api/templates/industry", json={"industry": "retail", "model": None})).status_code == 200
        admin = await login("9999900000", "Invented Super Admin")
        r = await admin.post("/api/admin/coaches", json={"name": COACH[1], "phone": COACH[0]})
        assert r.status_code == 200, r.text
        cid = r.json()["coaches"][0]["id"]
        assert (await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": ids})).status_code == 200
        for key in ("company_brain", "lead_response", "win_back"):     # off in the v2.3 setup; on here so their templates show
            assert (await admin.patch(f"/api/admin/config/features/{key}", json={"on": True})).status_code == 200
        await login(COACH[0], COACH[1])
        await login("9999900001", "Invented Developer")
        print("seeded", ids)


asyncio.run(main())
