"""v2.5 sign-up form: 13 questions after sign-up, and the coach's PDF of the answers. Every person and number here is invented."""
from datetime import datetime, timezone

from app.db import db
from app.routers.signup_form import QUESTIONS
from tests.conftest import new_owner

SUPER = "+919999900000"
COACH = "9800700001"

ANSWERS = {"q1": "Manufacturing", "q14": "₹1 – 5 crore", "q15": "5–10 years", "q2": "We make invented packaging boxes for food companies in Gujarat.", "q3": "2–10",
           "q4": "Other businesses", "q5": "Referrals", "q6": "Not yet", "q7": "No website", "q8": "Same day",
           "q9": "Diary, WhatsApp or Excel", "q10": "It slows down", "q11": "Sometimes", "q12": "I check Tally or Excel myself",
           "q13": ["Replying and quoting", "Follow-ups and payments"]}


async def _uid(c) -> str:
    return (await c.get("/api/me")).json()["user"]["id"]


async def test_a_new_owner_answers_the_15_questions_first(client):
    assert len(QUESTIONS) == 15
    c = await new_owner("9800700002")
    me = (await c.get("/api/me")).json()
    assert me["signup_form"] == {"done": False, "required": True, "skipped": False}
    form = (await c.get("/api/signup-form")).json()
    assert form["intro"]["title"] == "Tell us about your business" and len(form["sections"]) == 3 and not form["done"]
    # a skipped question, a made-up option, and question 13 with one pick are all refused
    r = await c.post("/api/signup-form", json={"answers": {**ANSWERS, "q5": None}})
    assert r.status_code == 400 and r.json()["detail"]["message"] == "Please pick one option to continue."
    assert (await c.post("/api/signup-form", json={"answers": {**ANSWERS, "q3": "A thousand"}})).status_code == 400
    r = await c.post("/api/signup-form", json={"answers": {**ANSWERS, "q13": ["Getting enquiries"]}})
    assert r.status_code == 400 and r.json()["detail"]["message"] == "Please pick exactly two."
    r = await c.post("/api/signup-form", json={"answers": ANSWERS})
    assert r.status_code == 200 and r.json()["closing"]["title"] == "Thank you. Your answers are in."
    assert (await c.get("/api/me")).json()["signup_form"] == {"done": True, "required": False, "skipped": False}
    assert (await c.get("/api/signup-form")).json()["answers"]["q13"] == ANSWERS["q13"]


async def test_owners_from_before_the_form_are_not_stopped(client):
    c = await new_owner("9800700003")
    await db().users.update_one({"_id": await _uid(c)}, {"$set": {"created_at": datetime(2026, 1, 5, tzinfo=timezone.utc)}})
    assert (await c.get("/api/me")).json()["signup_form"] == {"done": False, "required": False, "skipped": False}


async def test_the_coach_downloads_the_answers_as_a_pdf(client):
    c = await new_owner("9800700004")
    uid = await _uid(c)
    admin = await new_owner(SUPER)
    cid = (await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})).json()["coaches"][0]["id"]
    coach = await new_owner(COACH, name="Invented Coach")
    # not their client yet, and nothing filled in
    assert (await coach.get(f"/api/coach/clients/{uid}/signup-form.pdf")).status_code == 404
    await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": [uid]})
    assert (await coach.get(f"/api/coach/clients/{uid}/signup-form")).json() == {"done": False, "at": None, "rows": []}
    assert (await coach.get(f"/api/coach/clients/{uid}/signup-form.pdf")).status_code == 404
    assert (await c.post("/api/signup-form", json={"answers": ANSWERS})).status_code == 200
    d = (await coach.get(f"/api/coach/clients/{uid}/signup-form")).json()
    assert d["done"] and len(d["rows"]) == 15 and d["rows"][14]["answer"] == "Replying and quoting, Follow-ups and payments"
    # the two added questions sit with the business questions, after the team size
    assert [r["answer"] for r in d["rows"][2:5]] == ["2–10", "₹1 – 5 crore", "5–10 years"]
    assert d["rows"][3]["question"] == "4. What is your business's yearly revenue, roughly?"
    r = await coach.get(f"/api/coach/clients/{uid}/signup-form.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert "attachment" in r.headers["content-disposition"]
    # the list shows who has filled it in; the admin's owner search too
    assert next(x for x in (await coach.get("/api/coach/clients")).json()["clients"] if x["id"] == uid)["signup_form"]
    assert next(o for o in (await admin.get("/api/admin/owner-search", params={"q": "9800700004"})).json()["owners"] if o["id"] == uid)["signup_form"]
    # the owner can't use the coach's download, and coaches don't fill in the form
    assert (await c.get(f"/api/coach/clients/{uid}/signup-form.pdf")).status_code == 403
    assert (await coach.post("/api/signup-form", json={"answers": ANSWERS})).status_code == 403
    assert (await coach.get("/api/me")).json()["signup_form"]["required"] is False


async def test_revenue_and_years_must_be_answered_and_older_forms_show_them_as_not_answered(client):
    c = await new_owner("9800700009")
    for q in ("q14", "q15"):
        r = await c.post("/api/signup-form", json={"answers": {k: v for k, v in ANSWERS.items() if k != q}})
        assert r.status_code == 400 and r.json()["detail"]["question"] == q
    r = await c.post("/api/signup-form", json={"answers": {**ANSWERS, "q15": "About 7 years"}})
    assert r.status_code == 400 and r.json()["detail"]["question"] == "q15"
    from app.routers.signup_form import rows
    old = {k: v for k, v in ANSWERS.items() if k not in ("q14", "q15")}     # sent before the two questions existed
    assert [a for _, q, a in rows(old) if "revenue" in q or "How long" in q] == ["Not answered", "Not answered"]
