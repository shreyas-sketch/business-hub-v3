"""v2.5 Business Blueprint: the 9-page plan made from the 13 sign-up answers. Every person, business and number here is invented."""
import io
import json
import re

import pytest
from pypdf import PdfReader

from app import blueprint as bpm
from app import blueprint_pdf
from app.routers.signup_form import QUESTIONS
from tests.conftest import new_owner

SUPER = "+919999900000"
COACH = "9800710001"
OTHER_COACH = "9800710009"
STATUS_ORDER = ["lead", "operations", "sales", "brand", "conversion", "data"]


def persona(one, kind, team, sells, source, ai, statuses, top) -> dict:
    st = dict(zip(STATUS_ORDER, statuses.split(" / ")))
    a = {"q1": kind, "q2": one, "q3": team, "q14": "₹1 – 5 crore", "q15": "5–10 years", "q4": sells, "q5": source, "q6": ai, "q13": top}
    for key, q in bpm.STATUS_Q.items():
        a[q] = bpm.LIB["engines"][key]["answers"][st[key]]
    return a


# spec section 14: the five test personas and the order each must get
PERSONAS = {
    "A": (persona("We make corrugated boxes and cartons for FMCG and pharma companies across Maharashtra.", "Manufacturing", "11–30",
                  "Other businesses", "Referrals", "Tried ChatGPT a few times", "partial / missing / partial / missing / partial / partial",
                  ["Follow-ups and payments", "Running daily work"]), "Operations, Sales, Brand, Lead, Conversion, Data"),
    "B": (persona("Dental clinic offering implants and braces for families in Pune.", "Clinic or healthcare", "2–10", "Individual customers",
                  "Walk-ins", "Not yet", "missing / partial / missing / partial / missing / missing", ["Getting enquiries", "Replying and quoting"]),
          "Lead, Conversion, Sales, Data, Operations, Brand"),
    "C": (persona("Handmade leather bags sold online and in our Jaipur store.", "Retail or D2C", "2–10", "Individual customers",
                  "Website or social media", "I use AI regularly", "working / missing / partial / working / working / partial",
                  ["Running daily work", "Reports and numbers"]), "Operations, Data, Sales, Lead, Brand, Conversion"),
    "D": (persona("Chartered accountant offering GST and tax filing for small businesses in Ahmedabad.", "Services", "Just me",
                  "Other businesses", "Referrals", "Not yet", "missing / missing / missing / missing / partial / partial",
                  ["Getting enquiries", "Marketing and social media"]), "Lead, Brand, Operations, Sales, Conversion, Data"),
    "E": (persona("Wholesale distributor of electrical cables and switches to contractors in Surat.", "Trading or distribution", "11–30",
                  "Other businesses", "Sales team or dealers", "Tried ChatGPT a few times", "partial / partial / working / missing / partial / missing",
                  ["Follow-ups and payments", "Reports and numbers"]), "Sales, Data, Brand, Lead, Operations, Conversion"),
}

# spec Appendix A: a good Claude output for persona A
GOOD_A = {
    "cover": {"product": "Corrugated Boxes and Cartons", "audience": "for FMCG and pharma companies across Maharashtra"},
    "summary": "You make corrugated boxes and cartons for FMCG and pharma companies across Maharashtra, with a team of 11 to 30 people. Most new "
               "customers come through referrals, and you have tried ChatGPT a few times. This blueprint takes your answers and turns them into a "
               "plan for your business, in the order that will give you the most back first.",
    "findings": [{"headline": "Your business runs on referrals and on you.",
                  "detail": "New orders come when someone recommends you, and the daily work stops when you step away for a week."},
                 {"headline": "Your own time goes into two places.",
                  "detail": "Follow-ups and payments, and running the daily work. Both can run on systems instead of on you."},
                 {"headline": "The pieces exist, but they are not connected.",
                  "detail": "A website, WhatsApp, Excel and Tally each hold part of the business. Nothing shows you the whole picture in one place."}],
    "engines": {
        "operations": {"means": "Order details, job settings and quality checks live in your head. Your team of 11 to 30 waits for your answer "
                                "instead of following a written method, so the plant slows down whenever you are not there."},
        "sales": {"means": "Quotations to FMCG and pharma buyers go out, and the follow-up depends on someone remembering. Chasing payments "
                           "from business customers falls back on you, one call at a time."},
        "brand": {"means": "When a buyer or a new contact looks you up, there is little to show what you make, who you supply or why they "
                           "should trust you. Referrals carry the whole load."},
        "lead": {"means": "New orders depend on who recommends you. You cannot turn them up when the plant has spare capacity, and your "
                          "website is not doing any of the work."},
        "conversion": {"means": "A same-day reply is a good start. But a buyer who asks three box makers for a rate often goes with the one "
                                "who replies first, with a clear quotation."},
        "data": {"means": "The numbers exist, but you have to sit down and dig for them. Money owed by buyers is not in front of you every "
                          "morning, so it gets noticed late."}},
    "slots": {"qr_places": "visiting cards, challans and invoices", "sop_example": "how a new box order moves from PO to dispatch",
              "target_buyers": "FMCG and pharma units"},
    "growth_how": {"more_customers": "A website that brings enquiries from FMCG and pharma buyers, and every enquiry answered fast.",
                   "more_repeat_orders": "A business your buyers see every week, and follow-ups that never stop.",
                   "bigger_orders": "Clear, professional quotations, sent the same day."},
}
# spec section 2, rule 1: words that never appear anywhere in the document
EVENT_WORDS = re.compile(r"\b(saturday|event|events|workshop|webinar|one day|programme|mentorship|course|bootcamp|price|fee|fees|offer|offers)\b", re.I)


def pdf_text(data: bytes) -> tuple[int, str]:
    r = PdfReader(io.BytesIO(data))
    return len(r.pages), "\n".join(p.extract_text() or "" for p in r.pages)


def flat(s: str) -> str:
    return " ".join(s.split())


def doc_for(a: dict, generated: dict | None = None, biz: str = "") -> dict:
    calc = bpm.calculate(a)
    bp = {"answers_snapshot": a, "calculated": calc, "generated": generated or bpm.standard(a, calc), "coach_edits": [],
          "coach": {"name": "Invented Coach", "phone": "+919800710001"}}
    return bpm.document(bp, {"name": "Invented Owner"}, {"name": biz})


# ───────────────────────── calculated by code ─────────────────────────
def test_the_library_answers_are_the_sign_up_options():
    by_id = {q["id"]: q for q in QUESTIONS}
    for key, q in bpm.STATUS_Q.items():
        assert list(bpm.LIB["engines"][key]["answers"].values()) == by_id[q]["options"]
    assert set(bpm.TIME_AREA) == set(by_id["q13"]["options"])
    assert set(bpm.TEAM_LABEL) == set(by_id["q3"]["options"]) and set(bpm.CUSTOMER) == set(by_id["q4"]["options"])


@pytest.mark.parametrize("name", list(PERSONAS))
def test_each_persona_gets_the_spec_order(name):
    a, expected = PERSONAS[name]
    calc = bpm.calculate(a)
    assert ", ".join(bpm.LIB["engines"][k]["name"] for k in calc["priority"]) == expected


def test_variants_solo_and_b2c():
    d = doc_for(PERSONAS["D"][0])
    ops = next(e for e in d["engines"] if e["key"] == "operations")
    assert ops["immediate"] == [bpm.LIB["engines"]["operations"]["immediate"]["solo"][0].replace("{sop_example}", bpm.LIB["slot_fallbacks"]["sop_example"])]
    assert "your team" not in ops["immediate"][0]
    assert "The one task you repeat most often. You will describe it in one minute, and it becomes your first SOP." in d["ready"]
    b = doc_for(PERSONAS["B"][0])
    sales = next(e for e in b["engines"] if e["key"] == "sales")
    assert sales["immediate"] == ["Your pending enquiries and pending payments in one pipeline, each with a date and a reminder."]
    assert any(x.startswith("Three pending payments") for x in b["ready"]) and not any("unpaid invoices" in x for x in b["ready"])
    assert dict(b["facts"])["Customers"] == "Individual customers (B2C)" and dict(d["facts"])["Team"] == "Just you"


def test_the_order_note_says_when_nothing_is_working():
    assert doc_for(PERSONAS["A"][0])["order_note"].endswith(bpm.TEXT["order_none_working"])
    assert bpm.TEXT["order_none_working"] not in doc_for(PERSONAS["C"][0])["order_note"]


# ───────────────────────── the checks ─────────────────────────
def test_the_spec_good_output_passes_every_check():
    a = PERSONAS["A"][0]
    assert bpm.check(bpm.normalise(GOOD_A), bpm.answer_digits(a)) == {}


def test_the_checks_catch_each_rule():
    a = PERSONAS["A"][0]
    bad = json.loads(json.dumps(GOOD_A))
    bad["cover"] = {"product": "Boxes.", "audience": "FMCG buyers"}
    bad["summary"] = "Too short. See you on Saturday!"
    bad["findings"] = bad["findings"][:2]
    bad["engines"]["brand"]["means"] = GOOD_A["engines"]["brand"]["means"] + " Our special offer saves ₹5,000 for 50 buyers."
    bad["slots"]["qr_places"] = "x" * 60
    del bad["growth_how"]["bigger_orders"]
    probs = bpm.check(bpm.normalise(bad), bpm.answer_digits(a))
    assert set(probs) == {"cover", "summary", "findings", "engines.brand.means", "slots.qr_places", "growth_how.bigger_orders"}
    assert any('"for "' in p for p in probs["cover"]) and any("full stop" in p for p in probs["cover"])
    assert any('"saturday"' in p for p in probs["summary"]) and any("!" in p for p in probs["summary"])
    assert any("words" in p for p in probs["summary"])
    assert any('"offer"' in p for p in probs["engines.brand.means"])
    assert any("5" in p and "50" in p for p in probs["engines.brand.means"])   # numbers the owner never gave
    # numbers that are in the answers are fine (11 and 30 come from "11–30"), plurals of banned words are caught
    assert bpm.text_problems("A team of 11 to 30 people", bpm.answer_digits(a)) == []
    assert bpm.text_problems("Join our events and sessions", None)


async def test_one_retry_names_the_failures_then_each_field_falls_back(client, monkeypatch):
    """Claude fails a check; the retry fixes all but the summary; only the summary gets the standard text."""
    from app.ai import provider
    a = PERSONAS["A"][0]
    first = json.loads(json.dumps(GOOD_A))
    first["summary"] = "Short summary for Saturday."
    first["engines"]["data"]["means"] = "Too short."
    second = json.loads(json.dumps(GOOD_A))
    second["summary"] = "Still the event."
    second["cover"]["product"] = "Corrugated Boxes and Cartons That Ship"
    seen = []

    async def fake_claude(system, messages, mock, schema, model, effort="", max_tokens=4000):
        seen.append(messages)
        return (first if len(seen) == 1 else second), provider.ClaudeUsage(1000, 400, model, 900, 0)
    monkeypatch.setattr(provider, "live", lambda: True)
    monkeypatch.setattr(provider, "complete_claude", fake_claude)
    out = await bpm.personalise(a, bpm.calculate(a))
    assert len(seen) == 2
    retry = seen[1][-1]["content"]
    assert "summary" in retry and '"saturday"' in retry and "engines.data.means" in retry
    assert out["fallback_fields"] == ["summary"]
    assert out["generated"]["summary"] == bpm.fallback("summary", a, bpm.calculate(a))
    assert out["generated"]["engines"]["data"]["means"] == GOOD_A["engines"]["data"]["means"]   # fixed in the retry
    assert out["generated"]["cover"]["product"] == "Corrugated Boxes and Cartons That Ship"
    assert out["source"] == "ai" and out["tokens"]["calls"] == 2 and out["tokens"]["cache_read"] == 1800 and out["cost_inr"] > 0


async def test_claude_failing_twice_still_gives_a_complete_blueprint(client, monkeypatch):
    from app.ai import provider

    async def down(*a, **k):
        raise provider.AIError("anthropic 500: down")
    monkeypatch.setattr(provider, "live", lambda: True)
    monkeypatch.setattr(provider, "complete_claude", down)
    a = PERSONAS["E"][0]
    out = await bpm.personalise(a, bpm.calculate(a))
    assert out["fallback_fields"] == bpm.FIELDS and out["generated"] == bpm.standard(a, bpm.calculate(a))


# ───────────────────────── the PDF ─────────────────────────
@pytest.mark.parametrize("name", list(PERSONAS))
def test_every_persona_prints_9_pages_from_the_standard_text(name):
    a, expected = PERSONAS[name]
    d = doc_for(a, biz="Invented Traders" if name == "C" else "")
    data, pages = blueprint_pdf.render(d)
    assert data.startswith(b"%PDF") and pages == 9
    n, text = pdf_text(data)
    text = flat(text)
    assert n == 9 and "9 / 9" in text and "10 / 9" not in text
    assert not EVENT_WORDS.search(text.replace("OwnerDesk", ""))
    # the Immediate and Next items word for word from the library (slots and variants only)
    for e in d["engines"]:
        for item in e["immediate"] + e["next"]:
            assert flat(item) in text or flat(item)[:40] in text
    assert "Business Blueprint · Invented Owner" in text and "Prepared by Invented Coach" in text


def test_the_spec_example_prints_on_9_pages():
    data, pages = blueprint_pdf.render(doc_for(PERSONAS["A"][0], bpm.normalise(GOOD_A)))
    assert pages == 9
    text = flat(pdf_text(data)[1])
    assert "Corrugated Boxes and Cartons" in text and "visiting cards, challans and invoices" in text
    assert "The two areas that take most of your own time come first: Operations and Sales." in text


def test_text_too_long_for_a_page_is_reported():
    a = PERSONAS["A"][0]
    long = json.loads(json.dumps(GOOD_A))
    for k in long["engines"]:
        long["engines"][k]["means"] = " ".join(["Plenty of words here"] * 60)
    _, pages = blueprint_pdf.render(doc_for(a, bpm.normalise(long)))
    assert pages > 9


# ───────────────────────── end to end: the owner, their coach ─────────────────────────
async def _uid(c) -> str:
    return (await c.get("/api/me")).json()["user"]["id"]


async def _setup():
    owner = await new_owner("9800710002", name="Invented Owner")
    uid = await _uid(owner)
    admin = await new_owner(SUPER)
    cid = (await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})).json()["coaches"][0]["id"]
    await admin.post("/api/admin/coaches", json={"name": "Other Coach", "phone": OTHER_COACH})
    coach = await new_owner(COACH, name="Invented Coach")
    await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": [uid]})
    return owner, uid, admin, coach


def _form(a: dict) -> dict:
    return {"answers": a}


async def test_the_blueprint_is_waiting_for_the_coach_after_the_form(client):
    owner, uid, admin, coach = await _setup()
    assert (await coach.get(f"/api/coach/clients/{uid}/blueprint")).status_code == 404   # no form yet
    a = PERSONAS["A"][0]
    assert (await owner.post("/api/signup-form", json=_form(a))).status_code == 200
    await bpm.drain()
    from app.db import db
    kept = await db().blueprints.find_one({"_id": uid})
    assert kept and kept["state"] == "draft" and kept["library_version"] == bpm.LIB["version"] and kept["version"] == 1
    assert kept["coach"]["name"] == "Invented Coach" and kept["source"] == "standard"   # no Claude in tests: the standard text
    # the coach's list shows it
    row = next(x for x in (await coach.get("/api/coach/clients")).json()["clients"] if x["id"] == uid)
    assert row["blueprint"] == "draft"

    v = (await coach.get(f"/api/coach/clients/{uid}/blueprint")).json()
    assert v["state"] == "draft" and v["pages"] == 9 and not v["overflow"]
    assert [e["name"] for e in v["document"]["engines"]] == PERSONAS["A"][1].split(", ")
    assert v["panel"]["build_heading"] == "What we build on Saturday" and "Saturday" in v["panel"]["talk_track"]
    assert [x["engine"] for x in v["panel"]["open_with"]] == ["Operations", "Sales"]
    assert all(f["standard"] for f in v["fields"]) and {f["path"] for f in v["fields"]} == set(bpm.EDITABLE)

    # the coach edits: a banned word is refused; a good edit is kept and printed
    r = await coach.put(f"/api/coach/clients/{uid}/blueprint", json={"edits": {"summary": "See you at the workshop on Saturday."}})
    assert r.status_code == 400 and r.json()["detail"]["path"] == "summary"
    assert (await coach.put(f"/api/coach/clients/{uid}/blueprint", json={"edits": {"engines.lead.means": "x"}, "coach_phone": "+919800710001"})).status_code == 200
    r = await coach.put(f"/api/coach/clients/{uid}/blueprint", json={"edits": {"cover.product": "Invented Corrugated Boxes", "locked.item": "no"}})
    assert r.status_code == 400 and r.json()["detail"]["path"] == "locked.item"
    v = (await coach.put(f"/api/coach/clients/{uid}/blueprint", json={"edits": {"cover.product": "Invented Corrugated Boxes"}})).json()
    f = next(x for x in v["fields"] if x["path"] == "cover.product")
    assert f["edited"] and not f["standard"] and v["document"]["product"] == "Invented Corrugated Boxes"

    # approve, then send; editing an approved one sends it back to draft
    assert (await coach.post(f"/api/coach/clients/{uid}/blueprint/sent")).status_code == 400
    assert (await coach.post(f"/api/coach/clients/{uid}/blueprint/approve")).json()["state"] == "approved"
    v = (await coach.put(f"/api/coach/clients/{uid}/blueprint", json={"edits": {"slots.sop_example": "how an invented order is packed"}})).json()
    assert v["state"] == "draft"
    await coach.post(f"/api/coach/clients/{uid}/blueprint/approve")
    v = (await coach.post(f"/api/coach/clients/{uid}/blueprint/sent")).json()
    assert v["state"] == "sent" and v["sent_at"]

    # the PDF: 9 pages, the coach's edits in it
    r = await coach.get(f"/api/coach/clients/{uid}/blueprint.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert 'filename="Business Blueprint - Invented Corrugated Boxes.pdf"' in r.headers["content-disposition"]
    n, text = pdf_text(r.content)
    assert n == 9 and "Invented Corrugated Boxes" in flat(text) and "how an invented order is packed" in flat(text)

    # a regenerate keeps the edits; discarding them goes back to the written text
    v = (await coach.post(f"/api/coach/clients/{uid}/blueprint/regenerate", json={})).json()
    assert v["state"] == "draft" and v["version"] == 2 and v["document"]["product"] == "Invented Corrugated Boxes"
    v = (await coach.post(f"/api/coach/clients/{uid}/blueprint/regenerate", json={"discard_edits": True})).json()
    assert v["document"]["product"] != "Invented Corrugated Boxes" and not any(x["edited"] for x in v["fields"])

    # answering the form again makes a new version, not a second blueprint
    b = PERSONAS["B"][0]
    assert (await owner.post("/api/signup-form", json=_form(b))).status_code == 200
    await bpm.drain()
    v = (await coach.get(f"/api/coach/clients/{uid}/blueprint")).json()
    assert v["version"] == 4 and [e["name"] for e in v["document"]["engines"]] == PERSONAS["B"][1].split(", ")
    assert await db().blueprints.count_documents({}) == 1

    # who can see it: the admin yes; the owner and a coach who isn't theirs, no
    assert (await admin.get(f"/api/coach/clients/{uid}/blueprint")).status_code == 200
    assert (await owner.get(f"/api/coach/clients/{uid}/blueprint")).status_code == 403
    other = await new_owner(OTHER_COACH, name="Other Coach")
    assert (await other.get(f"/api/coach/clients/{uid}/blueprint")).status_code == 404
    assert (await other.get(f"/api/coach/clients/{uid}/blueprint.pdf")).status_code == 404


def test_the_longest_text_the_checks_allow_still_fits_9_pages():
    """Every written field at its longest (word limits with the 10% slack, character limits full), with natural words."""
    words = ("When a contractor asks for a rate on cables and switches, the quotation often waits until the evening because the "
             "owner checks stock, prices and credit terms before anything goes out to the buyer, and by then the order has "
             "sometimes gone to another dealer in the market who replied first with a clear rate").split() * 3
    a = PERSONAS["E"][0]
    lo_hi = {k: bpm._word_range(k)[1] for k in bpm.WORDS}
    g = {"cover": {"product": "Electrical Cables, Switches and Fittings Co", "audience": ("for contractors, builders and electricians across "
                                                                                       "Gujarat and Rajasthan")[:75]},
         "summary": " ".join(words[:lo_hi["summary"]]),
         "findings": [{"headline": " ".join(words[:lo_hi["headline"]]), "detail": " ".join(words[:lo_hi["detail"]])} for _ in range(3)],
         "engines": {k: {"means": " ".join(words[:lo_hi["means"]])} for k in bpm.ORDER},
         "slots": {"qr_places": "visiting cards, delivery challans, invoices and counter"[:55],
                   "sop_example": "how a contractor order moves from the quote to dispatch and the invoice"[:70],
                   "target_buyers": "contractors and builders in Ahmedabad, Surat"[:45]},
         "growth_how": {k: " ".join(words[:lo_hi["growth_how"]]) for k, _, _ in bpm.GROWTH_ROWS}}
    calc = bpm.calculate({**a, "q13": ["Getting enquiries", "Replying and quoting"]})
    bp = {"answers_snapshot": a, "calculated": calc, "generated": g, "coach_edits": [], "coach": {"name": "Invented Coach Name", "phone": "+919800710001"}}
    d = bpm.document(bp, {"name": "Invented Owner Name"}, {"name": "Invented Electricals and Hardware Private Limited"})
    assert blueprint_pdf.render(d)[1] == 9
