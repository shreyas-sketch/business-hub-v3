"""What attendees asked for in the 12 December event's chat: a business name that can be changed on the Website page, a card that
says where they are in the event, and a small look at what the hub has for their industry. Every business here is invented."""
from datetime import datetime, timedelta

from app import event_window as ew, plans, templates_engine as te
from app.db import IST, db, now
from tests.conftest import PROFILE, go_live, new_owner

SUPER = "+919999900000"
CODE = "CHAT-FIX"


async def _uid(phone: str) -> str:
    return (await db().users.find_one({"phone": f"+91{phone}"}))["_id"]


async def _event(day_offset: int = 0) -> None:
    day = datetime.now(IST).date() + timedelta(days=day_offset)
    await db().cohorts.insert_one({"_id": "c1", "code": CODE, "name": "One-day event", "workshop_date": day.isoformat(), "created_at": now()})


async def _attendee(phone: str) -> tuple:
    c = await new_owner(phone)
    uid = await _uid(phone)
    await db().users.update_one({"_id": uid}, {"$set": {"cohort": CODE, "plan": "lite"}})
    return c, uid


# ───────────────────────── the business name ─────────────────────────
async def test_the_name_changes_on_the_live_website_and_in_its_text_and_the_address_stays(client):
    c = await new_owner("9800700001")
    await go_live(c)
    uid = await _uid("9800700001")
    old = PROFILE["name"]
    site = await db().sites.find_one({"owner_id": uid})
    content = {**site["content"], "about": f"{old} builds homes. Ask {old}!", "headline": f"Meet {old}s neighbours",
               "offers": [{"name": "Kitchen", "description": f"Built by {old}.", "price": ""}]}
    await db().sites.update_one({"_id": site["_id"]}, {"$set": {"content": content, "generated_content": content, "prompt_preview": {"patch": {}}}})
    r = await c.put("/api/business/name", json={"name": "  Farm   Services "})
    assert r.status_code == 200 and r.json() == {"name": "Farm Services", "website_updated": True}, r.text
    after = await db().sites.find_one({"_id": site["_id"]})
    assert after["content"]["about"] == "Farm Services builds homes. Ask Farm Services!"
    assert after["content"]["headline"] == f"Meet {old}s neighbours"          # only the whole name
    assert after["content"]["offers"][0] == {"name": "Kitchen", "description": "Built by Farm Services.", "price": ""}
    assert after["generated_content"]["about"] == after["content"]["about"]   # still counts as a page they never edited
    assert after["slug"] == site["slug"] and "prompt_preview" not in after and after["status"] == "live"
    page = (await client.get(f"/s/{site['slug']}")).text
    assert "Farm Services" in page
    assert (await c.get("/api/me")).json()["business_name"] == "Farm Services"
    b = await db().businesses.find_one({"owner_id": uid})
    assert b["city"] == PROFILE["city"] and len(b["offers"]) == 2      # nothing else in the profile moved


def test_service_descriptions_get_the_new_name_unless_the_old_one_is_something_they_sell():
    from app.routers.hub import rename_content
    page = {"about": "Zuri is open.", "offers": [{"name": "Course", "description": "Part of Zuri's range.", "price": "Zuri 5"}, {"name": "Class"}]}
    got = rename_content(page, "Zuri", "Nilgiri")
    assert got["about"] == "Nilgiri is open." and got["offers"][0] == {"name": "Course", "description": "Part of Nilgiri's range.", "price": "Zuri 5"}
    assert got["offers"][1]["name"] == "Class" and page["offers"][0]["description"] == "Part of Zuri's range."
    shop = {"about": "Sweets is open.", "offers": [{"name": "Dry sweets", "description": "Sweets made fresh."}]}
    got = rename_content(shop, "Sweets", "Mithai House")
    assert got["about"] == "Mithai House is open." and got["offers"] == shop["offers"]
    assert rename_content({"about": "Zuri"}, "Zuri", "Nilgiri").get("offers") in (None, [])


async def test_the_name_can_hold_any_characters_and_a_bad_one_is_refused(client):
    c = await new_owner("9800700002")
    assert (await c.put("/api/business/name", json={"name": "Early Bird"})).status_code == 400     # no business yet
    assert (await c.put("/api/business", json={**PROFILE, "name": "A+ (Pune)"})).status_code == 200
    uid = await _uid("9800700002")
    assert (await c.post("/api/site/generate")).status_code == 200
    await db().sites.update_one({"owner_id": uid}, {"$set": {"content.about": "A+ (Pune) is open."}})
    for bad in ("", "x", "  ", "--", "a" * 81):
        assert (await c.put("/api/business/name", json={"name": bad})).status_code in (400, 422), bad
    r = await c.put("/api/business/name", json={"name": r"श्री \1 & Co"})
    assert r.status_code == 200, r.text
    assert (await db().sites.find_one({"owner_id": uid}))["content"]["about"] == r"श्री \1 & Co is open."
    assert (await c.put("/api/business/name", json={"name": r"श्री \1 & Co"})).json()["website_updated"] is False


async def test_a_longer_name_that_no_longer_fits_the_page_leaves_the_text_alone(client):
    c = await new_owner("9800700003")
    assert (await c.put("/api/business", json={**PROFILE, "name": "Abc"})).status_code == 200
    assert (await c.post("/api/site/generate")).status_code == 200
    uid = await _uid("9800700003")
    line = ("Abc " * 30).strip()      # 119 letters: the headline holds 120
    await db().sites.update_one({"owner_id": uid}, {"$set": {"content.headline": line}})
    r = await c.put("/api/business/name", json={"name": "A much longer business name"})
    assert r.status_code == 200 and r.json()["website_updated"] is False
    assert (await db().sites.find_one({"owner_id": uid}))["content"]["headline"] == line
    assert (await c.get("/api/site")).status_code == 200


async def test_only_the_owner_changes_the_name(client):
    c = await new_owner("9800700004")
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200
    uid = await _uid("9800700004")
    m = await new_owner("9800700005")
    await db().users.update_one({"_id": uid}, {"$set": {"plan": "growth"}})
    await db().users.update_one({"phone": "+919800700005"}, {"$set": {"team_of": uid, "team_role": "manager"}})
    assert (await m.put("/api/business/name", json={"name": "Taken Over"})).status_code == 403
    assert (await db().businesses.find_one({"owner_id": uid}))["name"] == PROFILE["name"]


# ───────────────────────── the event steps ─────────────────────────
async def test_the_card_follows_what_the_attendee_has_done_and_can_be_hidden(client):
    await _event()
    c, uid = await _attendee("9800700011")
    d = (await c.get("/api/event/catchup")).json()
    assert d["show"] and d["done"] == 0 and d["next"] == "signup" and d["event"] == "One-day event"
    assert all(s["path"].startswith("/") and s["label"] for s in d["steps"])
    await db().signup_forms.insert_one({"_id": uid, "answers": {}, "at": now(), "by": uid})
    await db().kits.insert_one({"_id": "k1", "ws": uid, "kind": "sop", "title": "Opening the shop", "updated_at": now()})
    d = (await c.get("/api/event/catchup")).json()
    assert d["done"] == 2 and d["next"] == "website"        # the first one still open, not the one after the last done
    assert {s["key"] for s in d["steps"] if s["done"]} == {"signup", "sop"}
    assert (await c.post("/api/event/catchup/hide")).status_code == 200
    assert (await c.get("/api/event/catchup")).json() == {"show": False}


async def test_the_steps_match_the_events_own_checklist(client):
    from app.routers.catchup import STEPS
    assert [s[0] for s in STEPS] == [a[0] for a in ew.ACTIVITIES if a[0] != "dashboard"]
    assert all(s[1] is None or s[1] in plans.META for s in STEPS)


async def test_a_step_whose_page_is_locked_is_left_out(client):
    await _event()
    c, uid = await _attendee("9800700012")
    admin = await new_owner(SUPER)
    assert (await admin.patch("/api/admin/config/features/brand_kit", json={"on": False})).status_code == 200
    d = (await c.get("/api/event/catchup")).json()
    assert "brand" not in {s["key"] for s in d["steps"]} and d["total"] == len(d["steps"])


async def test_no_card_without_an_event_after_it_for_a_team_login_or_when_all_is_done(client, monkeypatch):
    c = await new_owner("9800700013")
    assert (await c.get("/api/event/catchup")).json() == {"show": False}       # not an attendee
    await _event(day_offset=-(ew.FINISHER_DAYS + 1))
    a, uid = await _attendee("9800700014")
    assert (await a.get("/api/event/catchup")).json() == {"show": False}       # long over
    today = datetime.now(IST).date()
    await db().cohorts.update_one({"code": CODE}, {"$set": {"workshop_date": (today - timedelta(days=ew.FINISHER_DAYS)).isoformat()}})
    assert (await a.get("/api/event/catchup")).json()["show"]                  # the last day still shows it
    await db().users.update_one({"phone": "+919800700013"}, {"$set": {"team_of": uid, "team_role": "manager"}})
    await db().users.update_one({"_id": uid}, {"$set": {"plan": "growth"}})
    assert (await c.get("/api/event/catchup")).json() == {"show": False}
    assert (await c.post("/api/event/catchup/hide")).status_code == 403

    async def all_done(u, day):
        return {"activities": [{"key": x[0], "done": True} for x in ew.ACTIVITIES]}
    monkeypatch.setattr(ew, "progress", all_done)
    assert (await a.get("/api/event/catchup")).json() == {"show": False}


async def test_the_pack_says_which_event_it_was_made_at(client):
    c, uid = await _attendee("9800700015")
    assert (await c.get("/api/event/mine")).json() is None
    await db().event_runs.insert_one({"_id": "r1", "token": "t1", "cohort": CODE, "user_id": uid, "applied": {"all": "ok"}, "saved_at": now(),
                                      "status": "done", "steps": {}, "created_at": now()})
    r = await c.get("/api/event/mine")
    assert r.status_code == 200 and r.json()["event"] == CODE and r.json()["token"] == "t1", r.text


# ───────────────────────── for your industry ─────────────────────────
async def _live(*keys: str) -> None:
    for k in keys:
        await db().industry_status.insert_one({"_id": k, "status": "live"})


async def test_the_preview_guesses_the_industry_shows_a_few_titles_and_no_template(client):
    await _live("healthcare", "food")
    c = await new_owner("9800700021")
    assert (await c.put("/api/business", json={**PROFILE, "industry": "Diagnostic centre with home sample collection", "offers": []})).status_code == 200
    d = (await c.get("/api/industry-preview")).json()
    assert d["industry"] == "healthcare" and "Healthcare" in d["label"] and len(d["parts"]) >= 3
    assert {i["key"] for i in d["industries"]} == {"healthcare", "food"}
    assert all(0 < len(p["items"]) <= 4 and all(isinstance(x, str) for x in p["items"]) for p in d["parts"])
    assert "[add" not in str(d) and "{" not in "".join(x for p in d["parts"] for x in p["items"])
    assert (await c.get("/api/industry-preview?industry=food")).json()["industry"] == "food"
    # looking changes nothing, and the templates themselves stay with the coach
    uid = await _uid("9800700021")
    assert not await db().template_uses.count_documents({"ws": uid}) and not te.pick_of(await db().users.find_one({"_id": uid})).get("industry")
    assert (await c.get("/api/templates/sops")).json()["state"] == "hidden"
    assert (await c.post("/api/templates/sops/use", json={})).status_code == 403


async def test_an_industry_that_isnt_live_is_never_shown(client):
    c = await new_owner("9800700022")
    assert (await c.put("/api/business", json={**PROFILE, "industry": "Restaurant and catering"})).status_code == 200
    assert (await c.get("/api/industry-preview")).json() == {"industries": [], "industry": None, "label": "", "parts": []}
    await _live("healthcare")
    d = (await c.get("/api/industry-preview")).json()
    assert d["industry"] is None and d["parts"] == [] and len(d["industries"]) == 1
    assert (await c.get("/api/industry-preview?industry=food")).status_code == 404


async def test_every_industry_has_a_preview(client):
    from app.template_content import INDUSTRY_KEYS
    await _live(*INDUSTRY_KEYS)
    c = await new_owner("9800700023")
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200
    for k in INDUSTRY_KEYS:
        d = (await c.get(f"/api/industry-preview?industry={k}")).json()
        assert len(d["parts"]) >= 3 and "[add" not in str(d["parts"]) and "{" not in "".join(x for p in d["parts"] for x in p["items"]), k
