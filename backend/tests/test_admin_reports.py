"""Admin → Reports: what participants did between two dates, on screen and as an Excel file. Everyone here is invented."""
import io
from datetime import datetime, timedelta

from openpyxl import load_workbook

from app.db import IST, db, now
from app.services import new_id

from tests.conftest import go_live, login, new_owner

ADMIN = "+919999900000"
URL = "/api/admin/reports"
TODAY = lambda n=0: (now().astimezone(IST) + timedelta(days=n)).date().isoformat()  # noqa: E731


async def person(name, at=None, **extra):
    uid = new_id()
    await db().users.insert_one({"_id": uid, "phone": f"+9198{uid[:8]}", "name": name, "plan": "free", "ref_code": uid[:12], "role": "owner",
                                 "created_at": at or now(), **extra})
    return uid


async def site(uid, at, live=None):
    await db().sites.insert_one({"_id": new_id(), "owner_id": uid, "slug": uid, "status": "draft", "created_at": at, **({"first_live_at": live} if live else {})})


async def event(uid, type_, at=None, **meta):
    await db().events.insert_one({"_id": new_id(), "type": type_, "user_id": uid, "meta": meta, "at": at or now()})


async def get(client, start=None, end=None, **params):
    r = await client.get(URL, params={"start": start or TODAY(), "end": end or TODAY(), **params})
    assert r.status_code == 200, r.text
    return r.json()


def step(d, key):
    return next(s for s in d["steps"] if s["key"] == key)


async def test_websites_created_out_of_the_batch(client):
    await db().cohorts.insert_one({"_id": "BAI-X", "code": "BAI-X", "name": "Test batch", "created_at": now()})
    ids = [await person(f"P{i}", at=now() - timedelta(days=20), cohort="BAI-X") for i in range(12)]
    outsider = await person("Someone else")
    for uid in ids[:3]:
        await site(uid, now())
    await site(ids[3], now() - timedelta(days=10), live=now())       # made earlier, published in the dates
    await site(outsider, now())
    await login(client, ADMIN)
    d = await get(client, cohort="bai-x")
    assert d["participants"] == 12 and d["opened"] == 0 and d["active"] == 4
    assert (step(d, "site_created")["did"], step(d, "site_created")["so_far"]) == (3, 4)
    assert (step(d, "site_live")["did"], step(d, "site_live")["so_far"]) == (1, 1)
    late = next(p for p in d["people"] if p["id"] == ids[3])
    assert "site_created" in late["so_far"] and "site_created" not in late["did"] and "site_live" in late["did"]
    assert (await get(client))["participants"] == 13        # everyone
    assert (await client.get(URL, params={"start": TODAY(), "end": TODAY(), "cohort": "NOPE"})).status_code == 404


async def test_someone_who_saved_a_pack_at_the_event_is_in_the_batch(client):
    await db().cohorts.insert_one({"_id": "BAI-Y", "code": "BAI-Y", "created_at": now()})
    uid = await person("Pack Priya")
    await db().event_runs.insert_one({"_id": new_id(), "token": new_id(), "cohort": "BAI-Y", "user_id": uid, "created_at": now()})
    await login(client, ADMIN)
    assert [p["id"] for p in (await get(client, cohort="BAI-Y"))["people"]] == [uid]


async def test_days_are_india_time_and_the_last_day_is_whole(client):
    day = datetime(2026, 3, 10, tzinfo=IST)
    a, b, c = [await person(n, at=t) for n, t in (("First minute", day), ("Last minute", day + timedelta(hours=23, minutes=59)), ("Next day", day + timedelta(days=1)))]
    await login(client, ADMIN)
    d = await get(client, "2026-03-10", "2026-03-10", who="new")
    assert {p["id"] for p in d["people"]} == {a, b} and d["opened"] == 2
    d = await get(client, "2026-03-11", "2026-03-11")
    assert d["participants"] == 3 and d["opened"] == 1       # an account opened after the last day isn't counted, earlier ones are
    assert c in {p["id"] for p in d["people"]}


async def test_team_logins_coaches_and_admins_are_not_participants(client):
    owner = await person("Owner")
    await person("Staff", team_of=owner)
    await person("Coach", role="coach")
    await login(client, ADMIN)
    assert [p["id"] for p in (await get(client))["people"]] == [owner]


async def test_logging_in_or_getting_an_inquiry_is_not_being_active(client):
    a, b = await person("Only logged in"), await person("Used a feature")
    await event(a, "login")
    await event(a, "lead")
    await db().leads.insert_one({"_id": new_id(), "owner_id": a, "created_at": now()})
    await event(b, "competitor_added")
    await event(b, "competitor_added")
    await login(client, ADMIN)
    d = await get(client)
    assert d["active"] == 1 and step(d, "login")["did"] == 1 and step(d, "inquiry")["did"] == 1
    assert [f["did"] for f in d["features"]] == [1]


async def test_a_step_with_several_kinds_of_record_counts_a_person_once(client):
    uid = await person("Sop Sana")
    await event(uid, "kit_created", at=now() - timedelta(days=5), kind="sop")
    await event(uid, "sop_set_written", done=4, failed=0)
    other = await person("Not Sops")
    await event(other, "kit_created", kind="jd")
    await event(other, "sop_set_written", done=0, failed=3)
    await login(client, ADMIN)
    s = step(await get(client), "sop")
    assert (s["did"], s["so_far"], s["times"]) == (1, 1, 1)
    s = step(await get(client, TODAY(-7)), "sop")
    assert (s["did"], s["times"]) == (1, 2)


async def test_the_real_journey_shows_up(client):
    c = await new_owner("9853000001")
    await go_live(c)
    await login(client, ADMIN)
    d = await get(client)
    did = set(d["people"][0]["did"])
    assert {"login", "business", "brand", "site_created", "site_live", "ai"} <= did


async def test_the_excel_file(client):
    uid = await person("=HYPERLINK(1)", at=now() - timedelta(days=30))
    await site(uid, now())
    await event(uid, "score_taken", at=now() - timedelta(days=9))
    await event(uid, "login")
    await person("Quiet Qadir")
    await login(client, ADMIN)
    r = await client.get(f"{URL}/export.xlsx", params={"start": TODAY(), "end": TODAY()})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Summary", "Participants", "Other features", "Activity log"]
    made = next(row for row in wb["Summary"].iter_rows(values_only=True) if row[0] == "Website created")
    assert made[2:7] == (1, 2, 0.5, 1, 1)
    rows = list(wb["Participants"].iter_rows(values_only=True))
    row = dict(zip(rows[0], next(x for x in rows if "HYPERLINK" in str(x[0]))))
    assert row["Name"] == "'=HYPERLINK(1)" and row["Active in these dates"] == "Yes" and row["Business score taken"] == "Earlier"
    assert row["Website created"].date().isoformat() == TODAY() and not row["Website published"]
    assert all(c.data_type != "f" for ws in wb for line in ws.iter_rows() for c in line)
    assert {x[4] for x in wb["Activity log"].iter_rows(min_row=2, values_only=True)} == {"Website created", "Logged in"}
    assert await db().events.count_documents({"type": "report_export"}) == 1


async def test_bad_choices_and_only_admins(client):
    c = await new_owner("9853000002")
    for path in ("", "/export.xlsx"):
        assert (await c.get(URL + path, params={"start": TODAY(), "end": TODAY()})).status_code == 403
    await login(client, ADMIN)
    for path in ("", "/export.xlsx"):
        assert (await client.get(URL + path, params={"start": TODAY(), "end": TODAY(-1)})).status_code == 400
        assert (await client.get(URL + path, params={"start": TODAY(), "end": TODAY(), "who": "x"})).status_code == 400
        assert (await client.get(URL + path, params={"start": "soon", "end": TODAY()})).status_code == 422
