"""v2.5 coach X-Ray: a client's activity, the post-event call brief and its PDF, and the paid / didn't-pay list.
Every person, business and number here is invented."""
import io
import zipfile
from datetime import datetime, timedelta, timezone

from pypdf import PdfReader

from app import xray
from app.ai import xray_tasks
from app.db import db, now
from tests.conftest import new_owner

SUPER = "+919999900000"
COACH = "9800800001"
OTHER_COACH = "9800800009"

ANSWERS = {"q1": "Manufacturing", "q14": "₹1 – 5 crore", "q15": "5–10 years", "q2": "We make invented packaging boxes for food companies in Gujarat.", "q3": "2–10",
           "q4": "Other businesses", "q5": "Referrals", "q6": "Not yet", "q7": "No website", "q8": "Next day or later",
           "q9": "From memory", "q10": "It stops", "q11": "Never or rarely", "q12": "I ask someone",
           "q13": ["Replying and quoting", "Follow-ups and payments"]}


async def _uid(c) -> str:
    return (await c.get("/api/me")).json()["user"]["id"]


def _text(pdf: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


async def _setup():
    """A coach with two clients from one event batch: one who paid, one who didn't. A third owner isn't theirs."""
    admin = await new_owner(SUPER)
    await db().cohorts.insert_one({"_id": "EVT-DEC", "code": "EVT-DEC", "created_at": now()})
    unpaid, paid, stranger = await new_owner("9800800002", name="Ravi Invented"), await new_owner("9800800003", name="Meera Invented"), await new_owner("9800800004")
    ids = [await _uid(c) for c in (unpaid, paid, stranger)]
    until = now() - timedelta(days=1)
    await db().users.update_many({"_id": {"$in": ids[:2]}}, {"$set": {"cohort": "EVT-DEC", "trial": {"plan": "lite", "until": until, "reason": "event", "cohort": "EVT-DEC"}}})
    await db().users.update_one({"_id": ids[1]}, {"$set": {"sub": {"status": "active", "id": "sub_invented"}}})
    await db().businesses.update_one({"owner_id": ids[0]}, {"$set": {"owner_id": ids[0], "name": "Invented Boxes", "city": "Surat"}}, upsert=True)
    assert (await unpaid.post("/api/signup-form", json={"answers": ANSWERS})).status_code == 200
    cid = (await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})).json()["coaches"][0]["id"]
    assert (await admin.post(f"/api/admin/coaches/{cid}/cohorts", json={"cohort": "EVT-DEC"})).status_code == 200
    coach = await new_owner(COACH, name="Invented Coach")
    return admin, coach, unpaid, ids


async def test_the_coach_sees_who_didnt_pay_and_filters_by_batch(client):
    admin, coach, _, (unpaid, paid, stranger) = await _setup()
    d = (await coach.get("/api/coach/clients")).json()
    assert {c["id"]: c["paid"] for c in d["clients"]} == {unpaid: False, paid: True}
    assert d["cohorts"] == ["EVT-DEC"]
    assert [c["id"] for c in (await coach.get("/api/coach/clients?paid=no")).json()["clients"]] == [unpaid]
    assert [c["id"] for c in (await coach.get("/api/coach/clients?paid=yes")).json()["clients"]] == [paid]
    assert (await coach.get("/api/coach/clients?cohort=OTHER")).json()["clients"] == []
    # the admin sees every owner, and can filter the same way
    every = {c["id"] for c in (await admin.get("/api/coach/clients?paid=no")).json()["clients"]}
    assert unpaid in every and stranger in every and paid not in every


async def test_the_coach_sees_what_the_client_did(client):
    _, coach, unpaid_c, (unpaid, _, stranger) = await _setup()
    a = (await coach.get(f"/api/coach/clients/{unpaid}/activity")).json()["activity"]
    whats = [x["what"] for x in a]
    assert "Logged in" in whats and "Filled in the sign-up form" in whats and "Made their OwnerDesk account" in whats
    assert a == sorted(a, key=lambda x: x["at"], reverse=True)
    # only their own clients
    assert (await coach.get(f"/api/coach/clients/{stranger}/activity")).status_code == 404
    # owners can't read the coach's pages
    assert (await unpaid_c.get(f"/api/coach/clients/{unpaid}/activity")).status_code == 403


async def test_the_x_ray_for_an_owner_who_didnt_pay(client):
    _, coach, _, (unpaid, _, stranger) = await _setup()
    x = (await coach.get(f"/api/coach/clients/{unpaid}/xray")).json()
    assert x["paid"] is False and x["mode"] == "losing" and x["source"] == "rules" and "Event access ended" in x["access"]
    b = x["brief"]
    assert "hasn't paid" in b["headline"] and b["miss"] and b["talking_points"] and b["question"]
    # tied to their own answers
    assert any("next day" in s for s in b["stuck"]) and any("memory" in s for s in b["stuck"])
    r = await coach.get(f"/api/coach/clients/{unpaid}/xray.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert 'filename="X-Ray-Invented-Boxes-0002.pdf"' in r.headers["content-disposition"]
    text = _text(r.content)
    for line in ("X-Ray — Invented Boxes", "NOT PAID — call to help them decide", "What they'd lose without Membership", "On the call",
                 "Their sign-up answers", "Next day or later", "Activity (most recent first)", "Logged in"):
        assert line in text, line
    # kept: the PDF and the view reuse it; a new one can be asked for
    first = await db().xrays.find_one({"_id": unpaid})
    assert first["by_name"] == "Invented Coach"
    await coach.get(f"/api/coach/clients/{unpaid}/xray.pdf")
    assert (await db().xrays.find_one({"_id": unpaid}))["at"] == first["at"]
    assert (await coach.post(f"/api/coach/clients/{unpaid}/xray")).status_code == 200
    assert (await db().xrays.find_one({"_id": unpaid}))["at"] > first["at"]
    assert (await coach.get(f"/api/coach/clients/{stranger}/xray.pdf")).status_code == 404


async def test_the_x_ray_is_made_again_once_they_pay(client):
    _, coach, _, (unpaid, _, _) = await _setup()
    assert (await coach.get(f"/api/coach/clients/{unpaid}/xray")).json()["paid"] is False
    await db().users.update_one({"_id": unpaid}, {"$set": {"sub": {"status": "active", "id": "sub_invented_2"}}})
    x = (await coach.get(f"/api/coach/clients/{unpaid}/xray")).json()
    assert x["paid"] is True and "pays for Membership" in x["brief"]["headline"]
    assert "PAID — progress check" in _text((await coach.get(f"/api/coach/clients/{unpaid}/xray.pdf")).content)


async def test_the_batch_zip_holds_one_x_ray_per_client_in_the_list(client):
    _, coach, _, (unpaid, paid, _) = await _setup()
    r = await coach.get("/api/coach/xrays.zip?paid=no&cohort=EVT-DEC")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="X-Rays-EVT-DEC-not-paid.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.namelist() == ["X-Ray-Invented-Boxes-0002.pdf"]
    z = zipfile.ZipFile(io.BytesIO((await coach.get("/api/coach/xrays.zip")).content))
    assert len(z.namelist()) == 2
    assert (await coach.get("/api/coach/xrays.zip?cohort=NOPE")).status_code == 404


async def test_another_coach_and_owners_cant_get_x_rays(client):
    admin, _, unpaid_c, (unpaid, _, _) = await _setup()
    await admin.post("/api/admin/coaches", json={"name": "Second Invented Coach", "phone": OTHER_COACH})
    other = await new_owner(OTHER_COACH, name="Second Invented Coach")
    assert (await other.get(f"/api/coach/clients/{unpaid}/xray")).status_code == 404
    assert (await other.get("/api/coach/xrays.zip")).status_code == 404     # no clients of their own
    assert (await unpaid_c.get(f"/api/coach/clients/{unpaid}/xray.pdf")).status_code == 403
    assert (await unpaid_c.get("/api/coach/xrays.zip")).status_code == 403
    # the admin can
    assert (await admin.get(f"/api/coach/clients/{unpaid}/xray.pdf")).status_code == 200


def test_the_ai_answer_is_kept_to_the_pdfs_shape_and_gaps_are_filled_from_rules():
    follow = {"label": "Follow-ups", "what": "Day 1, 3 and 7 follow-ups", "key": "f", "engine": "conversion"}
    f = {"who": {"business": "Invented Boxes", "name": "Ravi", "paid": False}, "mode": "losing",
         "answers": [("s", "8. When a new enquiry comes", "Next day or later")],
         "built": [{"label": "Website", "value": "Draft, not published"}], "activity": [],
         "membership": [follow], "losing": [follow]}
    out = xray_tasks.clean({"headline": "  Ravi   came  ", "miss": [{"feature": "Follow-ups", "why": "x"}, {"why": "no name"}, "junk"],
                            "stuck": "not a list"}, f)
    assert out["headline"] == "Ravi came"
    assert out["miss"] == [{"feature": "Follow-ups", "why": "x"}]
    assert out["stuck"] == ["New enquiries wait until the next day or later for a reply."]
    assert out["talking_points"] and out["question"]
    assert xray_tasks.clean("not json", f) == xray_tasks.rules_brief(f)


def test_membership_features_are_what_a_member_has_and_a_free_account_doesnt():
    feats = xray.membership_features()
    keys = {m["key"] for m in feats}
    assert feats and "home" not in keys and "plans_billing" not in keys
    assert all(m["label"] and m["what"] for m in feats)


async def _full_hub_owner(phone: str, **welcome):
    """An event signup who didn't pay, whose signup access has no end date (the full hub, or only the 3-Day pages)."""
    admin, coach, _, ids = await _setup()
    c = await new_owner(phone, name="Asha Invented")
    uid = await _uid(c)
    await db().users.update_one({"_id": uid}, {"$set": {"cohort": "EVT-DEC", "welcome": {"on": True, "at": now(), **welcome},
                                                        "trial": {"plan": "lite", "until": now() - timedelta(days=1), "reason": "event", "cohort": "EVT-DEC"}}})
    await db().businesses.update_one({"owner_id": uid}, {"$set": {"owner_id": uid, "name": "Invented Sweets", "city": "Pune"}}, upsert=True)
    return admin, coach, uid


async def test_a_full_hub_signup_who_didnt_pay_is_never_told_they_lose_anything(client):
    _, coach, uid = await _full_hub_owner("9800800005")
    owner = await db().users.find_one({"_id": uid})
    assert xray.mode_of(owner) == "keeps" and xray.losing(owner) == []
    x = (await coach.get(f"/api/coach/clients/{uid}/xray")).json()
    assert x["mode"] == "keeps" and x["paid"] is False and "full hub, no end date" in x["access"]
    assert "nothing switches off" in x["brief"]["headline"]
    text = _text((await coach.get(f"/api/coach/clients/{uid}/xray.pdf")).content)
    assert "NOT PAID — nothing switches off for them" in text and "Features they have and haven't used yet" in text
    assert "they'd lose" not in text.lower() and "miss without" not in text.lower()
    # the AI is told nothing switches off, and only gets features to use next
    prompt = xray_tasks.prompt(await xray.facts(owner))
    assert "NEVER say or suggest they will lose" in prompt and "SWITCH OFF FOR THEM" not in prompt


async def test_a_3_day_signup_loses_only_what_the_3_day_pages_dont_keep(client):
    from app import plans
    _, coach, uid = await _full_hub_owner("9800800006", only="threeday")
    owner = await db().users.find_one({"_id": uid})
    lose = {m["key"] for m in xray.losing(owner)}
    assert xray.mode_of(owner) == "losing" and lose
    assert all(plans.has(xray.MEMBER, k) for k in lose)                  # only what a paying member has
    assert not any(plans.META[k].get("threeday") for k in lose)          # the 3-Day pages stay open for them
    # the 3-Day limit closes every page outside its set until they pay, the free ones too (Leads, for one)
    assert "leads" in lose and not plans.META["leads"].get("threeday")
    x = (await coach.get(f"/api/coach/clients/{uid}/xray")).json()
    assert x["mode"] == "losing" and "3-Day pages only" in x["access"]
    labels = {m["label"] for m in xray.losing(owner)}
    assert x["brief"]["miss"] and all(m["feature"] in labels for m in x["brief"]["miss"])


async def test_the_x_ray_is_made_again_when_their_access_changes(client):
    _, coach, uid = await _full_hub_owner("9800800007")
    assert (await coach.get(f"/api/coach/clients/{uid}/xray")).json()["mode"] == "keeps"
    await db().users.update_one({"_id": uid}, {"$set": {"welcome.on": False}})     # the team switched the full hub off for them
    assert (await coach.get(f"/api/coach/clients/{uid}/xray")).json()["mode"] == "losing"


def test_the_ai_can_only_name_features_on_the_list():
    a = {"label": "Follow-ups", "what": "Day 1, 3 and 7 follow-ups", "key": "a", "engine": "conversion"}
    b = {"label": "Content calendar", "what": "A month of posts", "key": "b", "engine": "brand"}
    f = {"who": {"business": "Invented Boxes", "name": "Ravi", "paid": False}, "mode": "losing", "answers": [], "built": [], "activity": [],
         "membership": [a, b], "losing": [a]}
    out = xray_tasks.clean({"miss": [{"feature": "content calendar", "why": "kept, so not lost"}, {"feature": "follow-ups", "why": "y"},
                                     {"feature": "Follow-ups", "why": "twice"}, {"feature": "Invented feature", "why": "z"}]}, f)
    assert out["miss"] == [{"feature": "Follow-ups", "why": "y"}]
    # nothing usable: the rules version, from the same list
    assert xray_tasks.clean({"miss": [{"feature": "Content calendar"}]}, f)["miss"] == [{"feature": "Follow-ups", "why": a["what"]}]
