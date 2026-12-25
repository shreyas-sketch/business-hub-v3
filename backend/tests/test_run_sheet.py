"""The one-day event's run sheet (26 Dec 2026): skip the questions, 14 ready posts, the automatic reply on every attendee's page, more
than one reply to a phone, the Live profit activity in the menu, a voice answer for a key person, and an Engine Audit without hours.
Every name and number here is invented."""
import asyncio
from datetime import timedelta
from io import BytesIO

from app import connections, engine_audit as ea, plans, shared_reply
from app.agents import growth
from app.db import db, now
from app.routers import socialmedia as sm
from tests.conftest import PROFILE, go_live, new_owner
from tests.test_access_codes import admin_with, ist, me, uid
from tests.test_v25_signup_form import ANSWERS


async def social_on(a):
    assert (await a.patch("/api/admin/config/features/social_media", json={"on": True, "tier": "lite"})).status_code == 200     # as on the live hub


async def attendee(phone: str):
    c = await new_owner(phone)
    assert (await c.post("/api/access-code", json={"code": "WEBINAR27"})).status_code == 200
    return c


async def inquire(client, site, phone, message="Do you deliver?", name="Asha Rao"):
    r = await client.post(f"/s/{site['slug']}/inquiry", json={"name": name, "phone": phone, "message": message})
    assert r.status_code == 200, r.text
    return await db().leads.find_one({"phone": "+91" + phone}, sort=[("created_at", -1)])


async def replies_to(phone):
    return [o async for o in db().outbox.find({"kind": "instant", "to": "91" + phone})]


# ───────────────────────── the 15 questions can wait ─────────────────────────
async def test_the_questions_can_be_skipped_and_finished_later(client):
    c = await new_owner("9839100001")
    assert (await me(c))["signup_form"] == {"done": False, "required": True, "skipped": False}
    r = await c.post("/api/signup-form/skip", json={"answers": {"q1": "Manufacturing", "q3": "A thousand", "q13": ["Getting enquiries"], "q2": 5, "zz": "x"}})
    assert r.status_code == 200
    assert (await me(c))["signup_form"] == {"done": False, "required": False, "skipped": True}
    form = (await c.get("/api/signup-form")).json()
    assert form["done"] is False and form["answers"] == {"q1": "Manufacturing", "q13": ["Getting enquiries"]}    # only the usable ones are kept
    assert await db().signup_forms.count_documents({}) == 0                    # the coach's board doesn't count it as filled
    assert (await c.post("/api/signup-form", json={"answers": ANSWERS})).status_code == 200
    assert (await me(c))["signup_form"] == {"done": True, "required": False, "skipped": False}
    assert await db().signup_form_drafts.count_documents({}) == 0
    # skipping after it was sent changes nothing
    assert (await c.post("/api/signup-form/skip", json={"answers": {}})).status_code == 200
    assert (await c.get("/api/signup-form")).json()["answers"] == ANSWERS and (await me(c))["signup_form"]["done"]


# ───────────────────────── 14 ready posts ─────────────────────────
async def test_an_access_code_gets_14_posts_with_images_even_from_a_short_profile(client):
    a = await admin_with()
    await social_on(a)
    c = await attendee("9839100011")
    assert (await c.put("/api/business", json=PROFILE)).status_code == 200
    d = (await c.get("/api/social-media")).json()
    assert len(d["posts"]) == 14 and all(p["image"] for p in d["posts"])
    assert len({p["caption"] for p in d["posts"]}) == 14
    assert d["images"]["limit"] == 30 and d["images"]["left"] == 16              # room to change a post and draw it again
    assert len((await c.get("/api/social-media")).json()["posts"]) == 14          # once
    short = sm.starter_posts({"name": "Invented Traders", "city": "", "industry": "Steel pipes"}, {}, {}, now().date(), 14)
    assert len(short) == 14
    # everyone else still gets 7
    b = await new_owner("9839100012")
    await a.patch(f"/api/admin/users/{await uid(b)}", json={"plan": "lite"})
    await b.put("/api/business", json=PROFILE)
    assert len((await b.get("/api/social-media")).json()["posts"]) <= 7


async def test_an_owner_who_already_had_7_gets_the_rest_and_more_images_on_the_code_reach_everyone(client):
    a = await admin_with(images=7)
    await social_on(a)
    c = await attendee("9839100021")
    await c.put("/api/business", json=PROFILE)
    ws = await uid(c)
    p = await db().businesses.find_one({"owner_id": ws})
    await db().sm_state.insert_one({"_id": ws, "starter_at": now()})                                  # as made before this change
    first = await sm._insert(ws, sm.starter_posts(p, {}, {}, now().date()), "starter", ws)
    owner = await db().users.find_one({"_id": ws})
    await sm._draw_while_left(owner, first)
    r = await a.patch("/api/admin/access-codes/WEBINAR27", json={"images": 30})
    assert r.status_code == 200 and r.json()["images"] == 30 and (await me(c))["images"]["allowance"] == 30
    posts = (await c.get("/api/social-media")).json()["posts"]
    assert len(posts) == len(first) + 7 and all(x["image"] for x in posts) and len({x["caption"] for x in posts}) == len(posts)
    assert {x["_id"] for x in first} <= {x["id"] for x in posts}                                       # theirs stay
    assert len((await c.get("/api/social-media")).json()["posts"]) == len(posts)


async def test_the_posts_are_made_in_the_background_after_the_brand_kit(client):
    await admin_with()
    c = await attendee("9839100025")
    await c.put("/api/business", json=PROFILE)
    r = await c.post("/api/brand-kit/generate")
    assert r.status_code == 200, r.text
    await asyncio.gather(*list(sm._making))
    assert await db().sm_posts.count_documents({"owner_id": await uid(c), "image_file_id": {"$ne": None}}) == 14


# ───────────────────────── the automatic reply on every page ─────────────────────────
async def sender(a, phone="9839100090", template="instant_reply"):
    s = await new_owner(phone)
    await connections.save(await uid(s), "whatsapp", {"provider": "demo", "tpl_instant": template}, "test", "test")
    return s


async def test_every_attendees_page_replies_from_the_chosen_number_with_their_own_business_name(client):
    a = await admin_with()
    s = await sender(a)
    c = await attendee("9839100031")
    site = await go_live(c)
    lead = await inquire(client, site, "9839100501")
    assert not (lead.get("instant_reply") or {}).get("sent") and not await replies_to("9839100501")      # off until the admin says so
    r = await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100090"})
    assert r.status_code == 200 and r.json()["on"] and r.json()["phone"] == "+919839100090" and not r.json()["problem"]
    lead = await inquire(client, site, "9839100501")
    assert lead["instant_reply"]["sent"] and lead["instant_reply"]["via"] == "shared"
    [sent] = await replies_to("9839100501")
    assert sent["params"] == ["Asha", PROFILE["name"]] and sent["ws"] == await uid(s)
    # a second enquiry from the same phone is answered again; the same tap sent twice isn't
    await inquire(client, site, "9839100501", "And do you install?")
    again = await inquire(client, site, "9839100501", "And do you install?")
    assert len(await replies_to("9839100501")) == 2 and again["instant_reply"]["via"] == "skipped-repeat"
    view = (await a.get("/api/admin/event/shared-reply")).json()
    assert view["sent_today"] == 2 and view["failed_today"] == 0
    # when their access ends, the shared number stops for them; the page stays up and the enquiry still arrives
    await db().users.update_one({"_id": await uid(c)}, {"$set": {"trial.until": now() - timedelta(seconds=1)}})
    late = await inquire(client, site, "9839100502")
    assert late and not (late.get("instant_reply") or {}).get("sent")
    assert (await client.get(f"/s/{site['slug']}")).status_code == 200


async def test_an_owners_own_number_answers_first_and_an_owner_can_keep_it_off(client):
    a = await admin_with()
    await sender(a)
    await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100090"})
    c = await attendee("9839100041")
    site, ws = await go_live(c), await uid(c)
    await db().agent_settings.insert_one({"_id": f"{ws}:instant_reply", "ws": ws, "key": "instant_reply", "on": False})
    lead = await inquire(client, site, "9839100511")
    assert not (lead.get("instant_reply") or {}).get("sent")
    await db().agent_settings.delete_one({"_id": f"{ws}:instant_reply"})
    # someone paying, with no code, isn't answered for
    b = await new_owner("9839100042")
    await a.patch(f"/api/admin/users/{await uid(b)}", json={"plan": "growth"})
    other = await inquire(client, await go_live(b), "9839100512")
    assert other["instant_reply"]["via"] == "not-connected"


async def test_who_can_switch_it_and_what_stops_it(client):
    a = await admin_with()
    await new_owner("9839100050")
    r = await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100050"})
    assert r.status_code == 400 and "isn't connected" in r.json()["detail"]
    assert (await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100059"})).status_code == 404
    assert (await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": ""})).status_code == 400
    c = await attendee("9839100051")
    assert (await c.get("/api/admin/event/shared-reply")).status_code == 403
    assert (await c.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100050"})).status_code == 403


async def test_a_number_cant_be_pestered_and_a_refused_send_is_counted_and_can_go_again(client, monkeypatch):
    from app import integrations
    a = await admin_with()
    await sender(a)
    await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100090"})
    c = await attendee("9839100061")
    site = await go_live(c)
    real = integrations.wa_template

    async def refused(*x, **k):
        return {"sent": False, "via": "owner-whatsapp", "error": "no balance"}
    monkeypatch.setattr(integrations, "wa_template", refused)
    lead = await inquire(client, site, "9839100521")
    assert lead["instant_reply"]["sent"] is False
    assert (await a.get("/api/admin/event/shared-reply")).json()["failed_today"] == 1
    monkeypatch.setattr(integrations, "wa_template", real)
    assert (await inquire(client, site, "9839100521"))["instant_reply"]["sent"]
    monkeypatch.setattr(shared_reply, "PER_NUMBER_PER_DAY", 1)
    assert (await inquire(client, site, "9839100521", "Something else"))["instant_reply"]["via"] == "skipped-number"


async def test_the_chosen_accounts_ai_doesnt_answer_another_business_customer(client):
    a = await admin_with()
    s = await sender(a)
    sid = await uid(s)
    await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100090"})
    c = await attendee("9839100071")
    await inquire(client, await go_live(c), "9839100531")
    thread = {"phone": "919839100531"}
    assert await shared_reply.answered_for_another(sid, thread)
    assert not await shared_reply.answered_for_another(sid, {"phone": "919839100532"})
    assert not await shared_reply.answered_for_another(sid, {**thread, "last_out_at": now() + timedelta(seconds=1)})   # they've since heard from the account itself


async def test_100_owners_at_once_each_get_a_reply(client):
    a = await admin_with()
    await sender(a)
    await a.put("/api/admin/event/shared-reply", json={"on": True, "phone": "9839100090"})
    c = await attendee("9839100081")
    owner, b = await db().users.find_one({"_id": await uid(c)}), {"name": "Invented Traders"}
    got = await asyncio.gather(*(shared_reply.reply(owner, b, {"_id": f"l{n}", "name": "Asha", "phone": f"+9198392{n:05d}", "message": "Hi"}) for n in range(100)))
    assert all(g["sent"] for g in got) and await db().outbox.count_documents({"kind": "instant"}) == 100


async def test_the_owners_own_number_answers_the_same_phone_every_time_up_to_a_ceiling(client, monkeypatch):
    a = await admin_with(code=None, paid=False)
    c = await new_owner("9839100085")
    await a.patch(f"/api/admin/users/{await uid(c)}", json={"plan": "growth"})
    await connections.save(await uid(c), "whatsapp", {"provider": "demo", "tpl_instant": "instant_v1"}, "test", "test")
    site = await go_live(c)
    for n in range(2):
        assert (await inquire(client, site, "9839100541", f"Try {n}"))["instant_reply"]["sent"]
    monkeypatch.setattr(growth, "PER_NUMBER_PER_DAY", 2)
    assert (await inquire(client, site, "9839100541", "Try 4"))["instant_reply"]["via"] == "skipped-number"
    # the same words again, once the double-tap gap has passed
    assert (await inquire(client, site, "9839100542"))["instant_reply"]["sent"]
    monkeypatch.setattr(growth, "DOUBLE_TAP", timedelta(0))
    assert (await inquire(client, site, "9839100542"))["instant_reply"]["sent"]


# ───────────────────────── the menu, the voice answer ─────────────────────────
async def test_live_profit_activity_is_in_the_menu_right_after_the_revenue_multiplier(client):
    await admin_with()
    c = await attendee("9839100091")
    items = [i for g in (await me(c))["menu"] for i in g["items"]]
    at = next(n for n, i in enumerate(items) if i["key"] == "revenue_levers")
    assert items[at + 1]["path"] == "/profit-activity" and items[at + 1]["label"] == "Live profit activity"
    assert (await me(c))["feature_info"]["profit_activity"]["what"]          # its card on the Sales page says what it does
    assert items[at + 1]["locked"] == items[at]["locked"]
    assert sum(i["path"] == "/profit-activity" for i in items) == 1
    was = plans.META["revenue_levers"]["on"]
    try:
        plans.META["revenue_levers"]["on"] = False         # it goes when the Revenue Multiplier goes
        assert not any(i["path"] == "/profit-activity" for g in plans.menu_for({"_id": "x"}, "owner") for i in g["items"])
    finally:
        plans.META["revenue_levers"]["on"] = was


async def test_a_key_person_answer_can_be_spoken_by_the_owner_only(client, monkeypatch):
    from app.routers import team
    monkeypatch.setattr(team.voice, "available", lambda: True)

    async def heard(data, name, ctype):
        return "He alone knows the dispatch route."
    monkeypatch.setattr(team.voice, "transcribe", heard)
    a = await admin_with(code=None, paid=False)
    c = await new_owner("9839100095")
    await a.patch(f"/api/admin/users/{await uid(c)}", json={"plan": "office"})
    await a.patch("/api/admin/config/features/key_person", json={"on": True})
    f = {"file": ("a.webm", b"x" * 100, "audio/webm")}
    r = await c.post("/api/voice/transcribe?for=keyperson", files=f)
    assert r.status_code == 200 and r.json()["text"] == "He alone knows the dispatch route."
    m = await new_owner("9839100096")
    await db().users.update_one({"_id": await uid(m)}, {"$set": {"team_of": await uid(c), "team_role": "manager"}})
    assert (await m.post("/api/voice/transcribe?for=keyperson", files=f)).status_code == 403


# ───────────────────────── the Engine Audit shows results, not hours ─────────────────────────
async def test_the_audit_says_which_result_each_gap_hurts_and_never_hours(client):
    from pypdf import PdfReader
    a = await admin_with(code=None, paid=False)
    await a.patch("/api/admin/config/features/engine_audit", json={"on": True})
    c = await new_owner("9839100099")
    await a.patch(f"/api/admin/users/{await uid(c)}", json={"plan": "office"})
    d = (await c.get("/api/audit")).json()
    by = {i["key"]: i["result"]["label"] for i in d["items"]}
    want = {"lead": "Bring more in", "brand": "Bring more in", "sales": "Stop the leak", "conversion": "Stop the leak", "operations": "Less firefighting"}
    assert by and all(by[i["key"]] == want[i["engine"]] for i in d["items"])
    gaps = {i["key"] for i in d["items"] if i["engine"] in ("sales", "operations")}
    r = await c.post("/api/audit", json={"answers": {k: {"status": "missing" if k in gaps else "have"} for k in by}})
    assert r.status_code == 200, r.text
    res = r.json()
    n = {x["key"]: x["gaps"] for x in res["results"]}
    assert [x["label"] for x in res["results"]] == ["Stop the leak", "Bring more in", "Less firefighting"]
    assert n["more"] == 0 and n["leak"] + n["fires"] == len(gaps) and sum(x["total"] for x in res["results"]) == len(by)
    assert all(row["result"]["label"] == want[row["engine"]] for row in res["answers"])
    pdf = await c.get(f"/api/audit/{res['id']}/pdf")
    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "hour" not in text.lower() and "Hurts: Stop the leak" in text and "Hurts: Less firefighting" in text
    assert (await c.get(f"/api/audit/{res['id']}/card.png")).content.startswith(b"\x89PNG")
    assert ea.result_rows([{"engine": "lead", "status": "unsure"}])[0]["gaps"] == 1          # audits saved with the old "Not sure"
