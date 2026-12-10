"""v2.5 industry templates. Every person, business and number here is invented."""
from datetime import timedelta

import pytest

from app import company_brain, followups, templates_engine as te
from app import template_content as tc
from app.ai import proposal_tasks
from app.db import db, now
from app.routers import sopset
from app.template_features import blanks_in
from tests.conftest import new_owner
from tests.v24_helpers import owner_id, v24_member

SUPER = "+919999900000"
COACH = "9800600001"
BLANK_PROFILE = {"name": "Invented Precision Works", "city": "Pune", "industry": "CNC machining and fabrication for OEMs", "offers": [],
                 "ideal_customer": "", "why_us": "", "proof": "", "whatsapp": "98200 00061", "email": "hello@invented-precision.example.in",
                 "language": "English"}


async def _member(phone: str = "9800600002", plan: str = "office"):
    c = await v24_member(phone, profile=BLANK_PROFILE)
    uid = await owner_id(c)
    await db().users.update_one({"_id": uid}, {"$set": {f"access.{plan}": now() + timedelta(days=30)}})
    return c, uid


async def _coach_for(uid: str):
    admin = await new_owner(SUPER)
    cid = (await admin.post("/api/admin/coaches", json={"name": "Invented Coach", "phone": COACH})).json()["coaches"][0]["id"]
    await admin.post(f"/api/admin/coaches/{cid}/clients", json={"owner_ids": [uid]})
    return admin, await new_owner(COACH, name="Invented Coach")


async def _open(c, uid: str, industry: str = "manufacturing"):
    """Super admin has made the industry live; the client's coach sets it and opens the client's hub. Returns (admin, coach): the
    coach is looking at the client's hub, which is the only way templates are seen and used (owners never see them)."""
    admin, coach = await _coach_for(uid)
    assert (await admin.post(f"/api/admin/templates/{industry}/live", json={"on": True})).status_code == 200
    assert (await coach.put(f"/api/coach/clients/{uid}/industry", json={"industry": industry, "model": None})).status_code == 200
    for key in ("company_brain", "lead_response", "win_back"):     # switched off by the v2.3 setup; switched on here to test them
        assert (await admin.patch(f"/api/admin/config/features/{key}", json={"on": True})).status_code == 200
    assert (await coach.post(f"/api/view/{uid}")).status_code == 200
    return admin, coach


# ───────────────────────── the content itself ─────────────────────────
def test_all_53_industries_have_content_for_every_feature_and_every_model():
    assert len(tc.INDUSTRY_LIST) == 53 and set(tc.CONTENT) == set(tc.INDUSTRY_KEYS)
    ai_fed = ("knowledge", "brand_kit", "inquiries", "call_coach", "lead_response", "prospects", "payment_reminders", "key_person")
    for key in tc.INDUSTRY_KEYS:
        for model in tc.MODELS:
            for f in te.FEATURES:
                c = tc.build(key, model, f.key)
                if f.key == "win_back" and c is None:
                    continue
                assert c, (key, model, f.key)
                if f.key in ai_fed:
                    assert not blanks_in(c), (key, f.key, blanks_in(c))   # the AI writers read these: never a blank


def test_content_rules_hold_in_every_industry():
    from app.routers.leadideas import CHANNELS
    from app.routers.sopset import FUNCTIONS
    from app.routers.expenses import KINDS
    from app.ai.keyperson_tasks import SECTIONS
    for key, x in tc.CONTENT.items():
        assert 4 <= len(x.offers) <= 12 and 4 <= len(x.why) <= 6 and 4 <= len(x.faqs) <= 10, key
        assert all(i[0] in CHANNELS for i in x.ideas) and 4 <= len(x.ideas) <= 7, key
        assert all(s[0] in FUNCTIONS for s in x.sops), key
        assert x.expense[0] in KINDS, key
        assert all(s in SECTIONS for s, _q in x.kp), key
        assert len(x.magnet[1]) >= 6 and len(x.posts) >= 5 and 3 <= len(x.kinds) <= 6, key
        assert all(len(o[0]) <= 80 for o in x.offers) and len(x.web[0]) <= 120 and len(x.web[1]) <= 300, key
        assert len(x.what or "") <= 40, key
        for _n, _u, hsn, gst in x.items:
            assert hsn == "" or hsn.isdigit() and 4 <= len(hsn) <= 8, (key, hsn)
            assert gst in (0, 0.25, 3, 5, 12, 18, 28), (key, gst)
        if x.no_promo:
            assert x.winback is False, key
    for key in ("alcohol", "funeral", "immigration", "aerospace", "oil_gas"):
        assert tc.INDUSTRY[key]["special"], key


# ───────────────────────── who can open them ─────────────────────────
async def test_only_the_team_and_the_clients_coach_see_templates_never_the_owner(client):
    c, uid = await _member()
    # the owner: no template cards, no industry list, and can't pick or use one
    assert (await c.get("/api/templates/knowledge")).json()["state"] == "hidden"
    over = (await c.get("/api/templates")).json()
    assert over["templates"] is False and over["features"] == [] and over["industries"] == [] and not over["can_pick"]
    assert (await c.put("/api/templates/industry", json={"industry": "manufacturing", "model": "manufacturer"})).status_code == 403
    assert (await c.post("/api/templates/knowledge/use", json={})).status_code == 403
    assert (await c.post("/api/coach/clients/" + uid + "/go-ahead", json={"on": True})).status_code == 403
    # the coach, looking at the client's hub: no go-ahead step, only the industry being live
    admin, coach = await _coach_for(uid)
    assert (await coach.post(f"/api/view/{uid}")).status_code == 200
    assert (await coach.get("/api/templates/knowledge")).json()["state"] == "no_industry"
    assert (await coach.put("/api/templates/industry", json={"industry": "manufacturing", "model": "manufacturer"})).status_code == 200
    assert (await coach.get("/api/templates/knowledge")).json()["state"] == "not_ready"     # still Draft
    assert (await coach.post("/api/admin/templates/manufacturing/live", json={"on": True})).status_code == 403
    assert (await admin.post("/api/admin/templates/manufacturing/live", json={"on": True})).status_code == 200
    assert (await coach.get("/api/templates/knowledge")).json()["state"] == "ready"
    assert (await coach.get("/api/templates")).json()["templates"] is True
    # the owner still sees nothing, but does see their coach and the change the coach made
    assert (await c.get("/api/templates/knowledge")).json()["state"] == "hidden"
    over = (await c.get("/api/templates")).json()
    assert over["features"] == [] and over["coaches"] and any(ch["level"] == "coach" for ch in over["changes"])


async def test_a_feature_their_plan_lacks_still_gets_its_template_and_a_switched_off_feature_says_so(client):
    c, uid = await _member(plan="lite")
    admin, coach = await _open(c, uid)
    card = (await coach.get("/api/templates/company_brain")).json()      # Company Brain isn't in Membership
    assert card["state"] == "ready" and card["locked"] and card["tier_name"] and "upgrade" in card["locked_note"]
    assert not (await coach.get("/api/templates/knowledge")).json().get("locked")
    # "Load for them" puts it in too, so it's there the day they upgrade
    r = await coach.post(f"/api/coach/clients/{uid}/load")
    assert r.status_code == 200, r.text
    await sopset.settle()
    assert "company_brain" in {x["feature"] for x in r.json()["results"] if x["done"]}
    assert (await coach.get("/api/templates/company_brain")).json()["state"] == "used"
    assert (await admin.patch("/api/admin/config/features/company_brain", json={"on": False})).status_code == 200
    assert (await coach.get("/api/templates/company_brain")).json()["state"] == "off"
    assert (await coach.get("/api/templates/knowledge")).json()["state"] == "used"     # loaded above with the rest


# ───────────────────────── using them ─────────────────────────
async def test_knowledge_fills_only_whats_empty_with_the_why_lines_the_owner_ticked_and_undo_puts_it_back(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    card = (await coach.get("/api/templates/knowledge")).json()
    assert card["preview"]["offers"] and card["choices"][0]["key"] == "why"
    pick = card["preview"]["why_choices"][:2]
    r = await coach.post("/api/templates/knowledge/use", json={"choices": {"why": pick + ["Invented claim nobody ticked"]}})
    assert r.status_code == 200, r.text
    b = (await c.get("/api/business")).json()
    assert len(b["offers"]) >= 4 and all(o["price"] == "" for o in b["offers"]) and b["why_us"] == "\n".join(pick)
    # used again: nothing left to fill
    assert (await coach.post("/api/templates/knowledge/use", json={})).status_code == 400
    assert (await coach.post("/api/templates/knowledge/undo")).status_code == 200
    b = (await c.get("/api/business")).json()
    assert b["offers"] == [] and b["why_us"] == "" and b["ideal_customer"] == ""


async def test_undo_never_overwrites_what_the_owner_changed_since(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    await coach.post("/api/templates/call_coach/use", json={})
    await db().businesses.update_one({"owner_id": uid}, {"$set": {"call_checklist": ["Invented own point"]}})
    r = await coach.post("/api/templates/call_coach/undo")
    assert r.status_code == 409
    assert (await db().businesses.find_one({"owner_id": uid}))["call_checklist"] == ["Invented own point"]


async def test_a_website_from_a_template_goes_in_complete_and_still_cant_go_live_with_a_blank(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    r = await coach.post("/api/templates/website/use", json={})
    assert r.status_code == 200, r.text
    assert "To check" in r.json()["summary"]           # typical values, not from the Knowledge Hub, are listed
    site = (await c.get("/api/site")).json()
    assert site["status"] == "draft" and "Pune" in site["content"]["headline"]
    from app.ai.blank_tasks import fillable
    assert not [b for b in blanks_in(site["content"]) if fillable(b)], blanks_in(site["content"])
    use = await db().template_uses.find_one({"ws": uid, "feature": "website"})
    assert use["to_check"]
    # a blank put back by hand still stops it going live
    s = await db().sites.find_one({"owner_id": uid})
    await db().sites.update_one({"_id": s["_id"]}, {"$set": {"content.headline": s["content"]["headline"] + " [add something]"}})
    r = await c.post("/api/site/publish")
    assert r.status_code == 400 and "Fill the blanks" in r.json()["detail"]
    await db().sites.update_one({"_id": s["_id"]}, {"$set": {"content.headline": s["content"]["headline"]}})
    assert (await c.post("/api/site/publish")).status_code == 200


async def test_hsn_codes_are_suggestions_until_the_owner_confirms_them(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    assert (await coach.post("/api/templates/invoicing/use", json={})).status_code == 200
    items = (await c.get("/api/quotes/saved-items")).json()["items"]
    job = next(i for i in items if i["hsn"])
    assert not job["hsn_confirmed"]
    line = {"name": job["name"], "qty": 10, "unit": job["unit"], "rate": 100, "gst": 12, "saved_item": job["id"]}
    quote = {"customer": {"name": "Invented Buyer"}, "items": [line], "gst_mode": "intra", "notes": "", "terms": "Invented terms with no blanks."}
    r = await c.post("/api/quotes", json=quote)
    assert r.status_code == 400 and "Confirm the HSN" in r.json()["detail"]
    # a coach looking at the hub can't confirm it
    await coach.post(f"/api/view/{uid}")
    r = await coach.put(f"/api/quotes/saved-items/{job['id']}", json={"name": job["name"], "unit": job["unit"], "hsn": job["hsn"], "gst": 12, "confirmed": True})
    assert r.status_code == 403
    r = await c.put(f"/api/quotes/saved-items/{job['id']}", json={"name": job["name"], "unit": job["unit"], "hsn": job["hsn"], "gst": 12, "confirmed": True})
    assert r.status_code == 200
    r = await c.post("/api/quotes", json=quote)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["hsn"] == job["hsn"]
    # the template's terms went in complete; a blank typed into the terms still stops a quotation
    assert "[add " not in ((await db().quote_settings.find_one({"_id": uid})) or {}).get("terms", "")
    r = await c.post("/api/quotes", json={**quote, "terms": "Payment within [add days] days."})
    assert r.status_code == 400 and "blanks" in r.json()["detail"]


async def test_company_brain_drafts_are_not_used_until_the_owner_checks_them(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    assert (await coach.post("/api/templates/company_brain/use", json={})).status_code == 200
    docs = [d for d in (await c.get("/api/brain-docs")).json()["docs"] if d.get("draft")]
    assert len(docs) == 2
    assert await company_brain.context(uid, "drawing sample lead time material") == ""
    pol = next(d for d in docs if d["kind"] == "policy")
    assert "[add " not in pol["text"]                 # went in complete, but still a draft until someone checks it
    assert (await c.post(f"/api/brain-docs/{pol['id']}/checked")).status_code == 200
    assert "dispatch" in (await company_brain.context(uid, "dispatch delivery freight")).lower()


async def test_reminders_proposals_and_call_scoring_use_the_templates(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    for f in ("payment_reminders", "inquiries", "call_coach"):
        assert (await coach.post(f"/api/templates/{f}/use", json={})).status_code == 200, f
    b = await db().businesses.find_one({"owner_id": uid})
    msg = followups.message("overdue", 1, followups.SAMPLE_DUE, b)
    assert msg["text"].startswith("Dear ") and "look forward to your next order" in msg["text"]
    fb = proposal_tasks.fallback(b, {"name": "Invented Buyer", "message": "need something"})
    assert "drawing" in fb["whatsapp_text"]
    from app.ai.chat_tasks import _checklist
    assert "tolerances" in _checklist(b)


async def test_a_coach_can_load_everything_for_the_owner_who_sees_who_did_it(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    r = await coach.post(f"/api/coach/clients/{uid}/load")
    assert r.status_code == 200, r.text
    await sopset.settle()
    done = {x["feature"] for x in r.json()["results"] if x["done"]}
    assert {"knowledge", "website", "sops", "pipeline", "social", "expenses", "prospects"} <= done
    assert "win_back" not in done and "compliance" not in done      # those need the owner's own choices
    over = (await coach.get("/api/templates")).json()
    used = [f for f in over["features"] if f["state"] == "used"]
    assert used and all(f["used"]["by"] == "your coach" for f in used)
    assert any(ch["level"] == "coach" for ch in over["changes"])
    # nothing was sent to anyone
    assert await db().approvals.count_documents({"ws": uid}) == 0


async def test_a_coach_picks_the_industry_to_load_and_can_switch_to_another(client):
    c, uid = await _member()
    admin, coach = await _open(c, uid)
    assert (await admin.post("/api/admin/templates/trading/live", json={"on": True})).status_code == 200
    r = await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "manufacturing"})
    assert r.status_code == 200, r.text
    first = (await db().template_uses.distinct("industry", {"ws": uid, "undone_at": None}))
    assert first == ["manufacturing"]
    await sopset.settle()
    # switching the industry replaces everything: the earlier ones are taken out and the new industry's are loaded
    r = await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "trading"})
    assert r.status_code == 200 and r.json()["templates"]["pick"]["industry"] == "trading"
    assert any(x["note"] == "Took out the earlier template." for x in r.json()["results"])
    await sopset.settle()
    assert await db().template_uses.distinct("industry", {"ws": uid, "undone_at": None}) == ["trading"]
    # the same industry again: nothing is redone unless asked
    r = await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "trading"})
    assert not any(x["note"] == "Took out the earlier template." for x in r.json()["results"])
    r = await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "trading", "replace": True})
    assert any(x["note"] == "Took out the earlier template." for x in r.json()["results"])
    await sopset.settle()
    # the owner can't do it, and a coach can't for someone else's client
    assert (await c.post(f"/api/coach/clients/{uid}/load", json={"industry": "trading"})).status_code in (401, 403)


async def test_only_a_super_admin_edits_the_words_and_the_shape_stays(client):
    c, uid = await _member()
    admin, coach = await _open(c, uid)
    tpl = (await admin.get("/api/admin/templates/manufacturing")).json()
    inq = next(f for f in tpl["features"] if f["feature"] == "inquiries")["content"]
    edited = {"questions": ["Invented question one?", "Invented question two?"]}
    assert (await coach.put("/api/admin/templates/manufacturing/inquiries", json={"content": edited})).status_code == 403
    assert (await admin.put("/api/admin/templates/manufacturing/inquiries", json={"content": {"wrong": []}})).status_code == 400
    r = await admin.put("/api/admin/templates/manufacturing/inquiries", json={"content": edited})
    assert r.status_code == 200, r.text
    card = (await coach.get("/api/templates/inquiries")).json()
    assert card["preview"]["questions"] == edited["questions"] and card["version"] == "edit-1"
    assert (await admin.delete("/api/admin/templates/manufacturing/inquiries")).status_code == 200
    assert (await coach.get("/api/templates/inquiries")).json()["preview"]["questions"] == inq["questions"]


@pytest.mark.parametrize("feature", ["brand_kit", "sops", "pipeline", "lead_magnet", "social", "lead_ideas", "prospects", "expenses",
                                     "lead_response", "key_person"])
async def test_each_template_fills_and_undoes_cleanly(client, feature):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    r = await coach.post(f"/api/templates/{feature}/use", json={})
    assert r.status_code == 200, (feature, r.text)
    await sopset.settle()       # the SOP template writes its SOPs in the background
    assert (await coach.get(f"/api/templates/{feature}")).json()["state"] == "used"
    r = await coach.post(f"/api/templates/{feature}/undo")
    assert r.status_code == 200, (feature, r.text)
    assert (await coach.get(f"/api/templates/{feature}")).json()["state"] == "ready"


async def test_compliance_and_win_back_take_the_owners_own_choices(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    card = (await coach.get("/api/templates/compliance")).json()
    first = card["choices"][0]["options"][0]["value"]
    assert (await coach.post("/api/templates/compliance/use", json={"choices": {}})).status_code == 400
    r = await coach.post("/api/templates/compliance/use", json={"choices": {"items": {first: "2027-03-31"}}})
    assert r.status_code == 200, r.text
    assert await db().compliance_items.count_documents({"owner_id": uid, "due_date": "2027-03-31"}) == 1
    wb = (await coach.get("/api/templates/win_back")).json()
    offer = wb["choices"][0]["options"][0]["value"]
    r = await coach.post("/api/templates/win_back/use", json={"choices": {"offer": offer}})
    assert r.status_code == 200, r.text
    st = await db().winback_settings.find_one({"_id": uid})
    assert st["offer"] == offer and not st.get("on")


# ───────────────────────── v2.5 extra checks ─────────────────────────
async def test_the_owners_team_never_sees_or_uses_templates_but_the_coach_does(client):
    c, uid = await _member("9800600031", plan="growth")
    admin, coach = await _open(c, uid)
    assert (await admin.patch("/api/admin/config/features/team_logins", json={"on": True})).status_code == 200   # off in the v2.3 setup
    for role, phone in (("staff", "9800600032"), ("manager", "9800600033")):
        r = await c.post("/api/team/invites", json={"phone": phone, "name": f"Invented {role}", "role": role})
        assert r.status_code == 200, r.text
    staff, manager = await new_owner("9800600032"), await new_owner("9800600033")
    for who in (staff, manager, c):
        assert (await who.get("/api/templates/knowledge")).json()["state"] == "hidden"
        assert (await who.post("/api/templates/knowledge/use", json={"choices": {"why": []}})).status_code == 403
        assert (await who.put("/api/templates/industry", json={"industry": "trading", "model": None})).status_code == 403
    r = await coach.post("/api/templates/knowledge/use", json={"choices": {"why": []}})
    assert r.status_code == 200, r.text


async def test_a_special_industry_needs_a_named_review_before_it_goes_live(client):
    admin = await new_owner(SUPER)
    for key in ("alcohol", "funeral", "immigration", "aerospace", "oil_gas"):
        r = await admin.post(f"/api/admin/templates/{key}/live", json={"on": True})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "needs_review", key
    r = await admin.post("/api/admin/templates/funeral/live", json={"on": True, "reviewed_by": "Invented Reviewer"})
    assert r.status_code == 200, r.text
    row = next(i for i in (await admin.get("/api/admin/templates")).json()["industries"] if i["key"] == "funeral")
    assert row["status"] == "live" and row["reviewed_by"] == "Invented Reviewer"
    # an ordinary industry needs no reviewer
    assert (await admin.post("/api/admin/templates/textiles/live", json={"on": True})).status_code == 200


def test_no_promo_industries_have_no_offers_or_festival_ideas():
    for key, x in tc.CONTENT.items():
        if not x.no_promo:
            continue
        assert x.winback is False and tc.build(key, None, "win_back") is None
        assert not any(c in ("festival_posts", "corporate_orders") for c, *_ in x.ideas), key
        text = " ".join(h + " " + b for h, b in x.posts).lower()
        assert not any(w in text for w in ("offer", "discount", "sale", "festival", "% off")), key


async def test_a_coach_finds_other_owners_and_adds_them_to_their_list(client):
    c, uid = await _member()
    other, oid = await _member("9800600044")
    await db().businesses.update_one({"owner_id": oid}, {"$set": {"name": "Invented Spice Traders"}})
    admin, coach = await _coach_for(uid)
    # not theirs yet: can't open it, but finds it with only the last 4 phone digits
    assert (await coach.get(f"/api/coach/clients/{oid}")).status_code == 404
    found = (await coach.get("/api/coach/find", params={"q": "spice traders"})).json()
    hit = next(o for o in found["owners"] if o["id"] == oid)
    assert not hit["mine"] and hit["phone"].startswith("…") and hit["phone"].endswith("0044") and found["can_add"]
    assert next(o for o in (await coach.get("/api/coach/find", params={"q": "precision"})).json()["owners"] if o["id"] == uid)["mine"]
    # add: now in their list and they can open it; the owner sees it in their change log
    assert (await coach.post(f"/api/coach/clients/{oid}/add")).status_code == 200
    assert (await coach.post(f"/api/coach/clients/{oid}/add")).status_code == 200      # twice is fine
    assert await db().coach_clients.count_documents({"owner_id": oid}) == 1
    assert oid in [x["id"] for x in (await coach.get("/api/coach/clients")).json()["clients"]]
    assert (await coach.get(f"/api/coach/clients/{oid}")).status_code == 200
    assert any("became your coach" in ch["what"] for ch in (await other.get("/api/templates")).json()["changes"])
    # remove: gone again
    assert (await coach.delete(f"/api/coach/clients/{oid}/add")).json()["still_yours"] is False
    assert (await coach.get(f"/api/coach/clients/{oid}")).status_code == 404
    # owners can't use it, and an admin has no list to add to
    assert (await other.get("/api/coach/find", params={"q": "precision"})).status_code == 403
    assert (await other.post(f"/api/coach/clients/{uid}/add")).status_code == 403
    assert (await admin.post(f"/api/coach/clients/{oid}/add")).status_code == 400


async def test_the_sop_template_writes_each_sop_in_full_without_the_owners_tokens(client):
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    runs_before = await db().runs.count_documents({"user_id": uid})
    r = await coach.post("/api/templates/sops/use", json={})
    assert r.status_code == 200, r.text
    assert "writing each SOP in full" in r.json()["summary"]
    await sopset.settle()
    m = await db().sop_maps.find_one({"_id": uid})
    procs = [p for p in m["processes"] if p.get("sop_id")]
    assert procs and all(p["status"] == "written" for p in procs) and not m["batch"]["running"]
    sop = await db().kits.find_one({"_id": procs[0]["sop_id"]})
    assert sop["from_template"] and sop["content"]["steps"] and sop["content"]["title"]
    assert await db().runs.count_documents({"user_id": uid}) == runs_before       # the owner's AI tokens weren't used
    # undo: SOPs not edited since go with their processes; an edited one stays
    edited = procs[1]
    await db().kits.update_one({"_id": edited["sop_id"]}, {"$set": {"updated_by": uid}})
    assert (await coach.post("/api/templates/sops/undo")).status_code == 200
    m = await db().sop_maps.find_one({"_id": uid})
    assert [p["key"] for p in m["processes"]] == [edited["key"]]
    assert await db().kits.count_documents({"ws": uid, "kind": "sop"}) == 1


async def test_switching_the_industry_rewrites_the_sops_nobody_edited(client):
    c, uid = await _member()
    admin, coach = await _open(c, uid)
    assert (await admin.post("/api/admin/templates/trading/live", json={"on": True})).status_code == 200
    assert (await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "manufacturing"})).status_code == 200
    await sopset.settle()
    # two SOPs the owner wrote in the SOP Writer: one left as written, one edited by hand
    base = {"ws": uid, "kind": "sop", "inputs": {"process": "Invented process", "notes": "", "mode": "process", "function": "Sales"},
            "created_by": uid, "created_at": now(), "updated_at": now()}
    content = {"title": "Invented SOP", "steps": [], "function": "Sales"}
    await db().kits.insert_many([{**base, "_id": "sop-plain", "title": "Plain", "content": content},
                                 {**base, "_id": "sop-edited", "title": "Edited", "content": content, "updated_by": uid}])
    template_sops = [d["_id"] async for d in db().kits.find({"ws": uid, "from_template": True})]
    assert template_sops
    r = await coach.post(f"/api/coach/clients/{uid}/load", json={"industry": "trading"})
    assert r.status_code == 200, r.text
    assert any(x["feature"] == "sops_rewrite" for x in r.json()["results"])
    await sopset.settle()
    assert (await db().kits.find_one({"_id": "sop-plain"})).get("rewritten_at")          # rewritten for the new industry
    assert await db().kit_versions.count_documents({"kit_id": "sop-plain"}) == 1           # the old wording is kept
    assert not (await db().kits.find_one({"_id": "sop-edited"})).get("rewritten_at")    # edited by hand: kept as it is
    assert not await db().kits.count_documents({"_id": {"$in": template_sops}})          # the old template SOPs are gone
    assert await db().kits.count_documents({"ws": uid, "from_template": True}) >= 1      # and the new industry's are written


async def test_template_blanks_are_filled_once_and_contact_details_are_never_invented(client):
    from app.ai import blank_tasks
    assert not blank_tasks.fillable("[add your phone number]") and not blank_tasks.fillable("[add your email]")
    assert blank_tasks.fillable("[add lead time]")
    c, uid = await _member()
    _admin, coach = await _open(c, uid)
    assert (await coach.post(f"/api/coach/clients/{uid}/load")).status_code == 200
    await sopset.settle()
    n = await db().template_blanks.count_documents({"ws": uid})
    assert n and not [d async for d in db().template_blanks.find({"ws": uid}) if d["value"].startswith("[add")]
    assert not await db().template_blanks.find_one({"ws": uid, "blank": {"$regex": "^\\[add your (phone|email|website)"}})
