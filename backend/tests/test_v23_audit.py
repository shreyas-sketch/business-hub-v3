"""v2.3 Engine Audit: the Day 1 audit on the hub. Have it / Missing for each of the 9 lines (Lead, Operations, Brand), a rupee
cost a month and hours a week for each gap, growth unlocked and hours back (× the item's rate, capped at half a month's
sales), the fix for each gap (open, opening on an event day, or in the plan), history with the change since last time, the
PDF and the share card, and Admin → Engine Audit. 0 AI tokens. Every business, person and number here is invented."""
from datetime import timedelta

from app import plans
from app.db import db, now
from tests.conftest import new_owner
from tests.v23_helpers import admin_client, owner_id, setup_v23, v23_member

# the 9 lines of the AI Business Breakthrough 2027 Day 1 audit slides, in their order: Lead, Operations, Brand
ALL_KEYS = ["lead_site", "lead_found", "lead_captured", "ops_written", "ops_team", "ops_keyperson",
            "brand_weekly", "brand_same", "brand_planned",
            # then the Day 2 slides, below the Day 1 lines: the Sales audit and the Conversion audit
            "sales_followup", "sales_quote_chase", "sales_pay_remind", "conv_fast_reply", "conv_quote_sameday", "conv_one_place"]
DAY1_KEYS = ALL_KEYS[:9]


def all_have(**changes) -> dict:
    out = {k: {"status": "have"} for k in ALL_KEYS}
    out.update(changes)
    return out


async def test_audit_is_off_until_the_v23_setup(client):
    o = await new_owner("9811000001", name="Owner Test")
    r = await o.get("/api/audit")
    assert r.status_code == 403
    await setup_v23()
    assert (await o.get("/api/audit")).status_code == 200       # a free account can take it too (Start section)


async def test_items_by_engine_with_their_fixes(client):
    m = await v23_member("9811000002")
    a = (await m.get("/api/audit")).json()
    assert [i["key"] for i in a["items"]] == ALL_KEYS
    assert [e["key"] for e in a["engines"]] == ["lead", "operations", "brand", "sales", "conversion"]
    assert [e["label"] for e in a["engines"]] == ["Lead", "Operations", "Brand", "Sales", "Conversion"]
    fixes = {i["key"]: i["fix"] for i in a["items"]}
    assert fixes["lead_site"] == {"state": "open", "label": "Website", "path": "/website"}
    assert fixes["ops_written"]["label"] == "SOP Writer" and fixes["ops_written"]["state"] == "open"
    assert fixes["brand_same"] == {"state": "open", "label": "Brand kit", "path": "/brand-kit"}
    st = {i["key"]: i["statement"] for i in a["items"]}
    assert list(st.values()) == [
        "A website that brings you enquiries every week", "New customers who find you without a referral",
        "Every enquiry captured in one place, even at night",
        "Your key tasks written down, step by step", "A team that does the daily work without calling you",
        "A business that keeps running if your best person leaves tomorrow",
        "Something posted about your business every week", "The same look and message everywhere a customer sees you",
        "Next month's posts already planned",
        "Every enquiry followed up until there is a yes or a no", "Every quotation chased, without you having to remember it",
        "Payment reminders that go out on their own", "Every enquiry answered within minutes, day or night",
        "Quotations that go out the same day", "Every enquiry in one place, not spread across phones and notebooks"]
    assert next(i for i in a["items"] if i["key"] == "ops_team")["hint_hours"] == "Hours spent answering your team's calls and questions"
    assert all(i["hint_cost"] and i["hint_hours"] and i["rate"] == 0.5 and i["hours_rate"] == 0.5 for i in a["items"])
    assert a["latest"] is None and a["history"] == [] and a["note"] == "Estimated from your own numbers." and a["cap_pct"] == 50

    free = await v23_member("9811000003", paid=False)
    fx = {i["key"]: i["fix"] for i in (await free.get("/api/audit")).json()["items"]}
    assert fx["lead_site"]["state"] == "plan" and fx["lead_site"]["path"] == "/plans"
    assert fx["lead_site"]["tier_name"] == "OwnerDesk Membership"


async def test_totals_growth_hours_and_top_gaps_with_no_tokens(client):
    m = await v23_member("9811000004")
    before = (await m.get("/api/me")).json()["runs"]["used"]
    r = await m.post("/api/audit", json={"answers": {"lead_site": {"status": "missing"}}})
    assert r.status_code == 400 and "still to go" in r.json()["detail"]
    answers = all_have(
        lead_found={"status": "missing", "monthly_cost": 40000, "hours_week": 4},
        ops_team={"status": "missing", "monthly_cost": 90000, "hours_week": 6},
        brand_weekly={"status": "missing", "monthly_cost": 15000, "hours_week": 3},
        ops_written={"status": "missing", "monthly_cost": 25000, "hours_week": 10},
    )
    res = (await m.post("/api/audit", json={"answers": answers})).json()
    t = res["totals"]
    assert t["in_place"] == 11 and t["total"] == 15 and t["gaps"] == 4
    assert t["cost_month"] == 170000
    assert t["growth_month"] == 85000 and t["hours_week"] == 23 and t["hours_back_week"] == 11.5
    assert "unsure_amounts" not in t and not t["capped"]
    rows = {x["item_key"]: x for x in res["answers"]}
    assert rows["brand_weekly"]["monthly_cost"] == 15000 and "cost_unsure" not in rows["brand_weekly"]
    assert rows["ops_team"]["growth_unlocked"] == 45000 and rows["ops_team"]["hours_back"] == 3
    assert res["top_gaps"] == ["ops_team", "lead_found", "ops_written"]
    ops = next(e for e in res["engines"] if e["key"] == "operations")
    assert ops["in_place"] == 1 and ops["total"] == 3 and ops["cost_month"] == 115000 and ops["hours_week"] == 16
    assert res["change"] is None and res["note"] == "Estimated from your own numbers."
    assert (await m.get("/api/me")).json()["runs"]["used"] == before          # 0 AI tokens

    got = (await m.get("/api/audit")).json()
    assert got["latest"]["id"] == res["id"] and len(got["history"]) == 1 and got["draft"] is None


async def test_growth_is_capped_at_half_a_months_sales(client):
    m = await v23_member("9811000005")
    answers = all_have(lead_site={"status": "missing", "monthly_cost": 300000, "hours_week": 2},
                       lead_captured={"status": "missing", "monthly_cost": 100000, "hours_week": 2})
    res = (await m.post("/api/audit", json={"answers": answers, "revenue_month": 100000})).json()
    t = res["totals"]
    assert t["capped"] and t["cap_amount"] == 50000 and t["growth_month"] == 50000 and t["cost_month"] == 400000
    rows = {x["item_key"]: x for x in res["answers"]}
    assert rows["lead_site"]["growth_unlocked"] == 37500 and rows["lead_captured"]["growth_unlocked"] == 12500
    assert res["revenue"] == {"month": 100000, "source": "the sales a month you typed"}

    # with no sales typed, the Knowledge Hub's monthly revenue target is used
    assert (await m.put("/api/knowledge/targets", json={"monthly_revenue": 600000})).status_code == 200
    got = (await m.get("/api/audit")).json()
    assert got["revenue"]["month"] == 600000 and "Knowledge Hub" in got["revenue"]["source"]
    res2 = (await m.post("/api/audit", json={"answers": answers})).json()
    assert not res2["totals"]["capped"] and res2["totals"]["growth_month"] == 200000
    assert res2["change"]["in_place"] == 0 and res2["change"]["cost_month"] == 0


async def test_draft_history_change_pdf_and_card(client):
    m = await v23_member("9811000006")
    draft = {"answers": {"lead_site": {"status": "missing", "monthly_cost": 5000}}, "revenue_month": 80000}
    assert (await m.put("/api/audit/draft", json=draft)).status_code == 200
    got = (await m.get("/api/audit")).json()
    assert got["draft"]["answers"]["lead_site"]["monthly_cost"] == 5000 and got["draft"]["revenue_month"] == 80000

    first = (await m.post("/api/audit", json={"answers": all_have(lead_site={"status": "missing", "monthly_cost": 20000,
                                                                                "hours_week": 5},
                                                                     brand_planned={"status": "missing", "monthly_cost": 8000})})).json()
    second = (await m.post("/api/audit", json={"answers": all_have(brand_planned={"status": "missing", "monthly_cost": 8000})})).json()
    assert second["change"] == {"since": first["completed_at"], "in_place": 1, "cost_month": -20000, "hours_week": -5}
    got = (await m.get("/api/audit")).json()
    assert [h["id"] for h in got["history"]] == [second["id"], first["id"]] and got["draft"] is None

    r = await m.get(f"/api/audit/{first['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"
    assert "Engine-Audit-Shree-Ganesh-Interiors.pdf" in r.headers["content-disposition"]
    r = await m.get(f"/api/audit/{first['id']}/card.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:8] == b"\x89PNG\r\n\x1a\n"

    other = await v23_member("9811000007")
    assert (await other.get(f"/api/audit/{first['id']}/pdf")).status_code == 404
    assert (await other.get(f"/api/audit/{first['id']}/card.png")).status_code == 404


async def test_an_item_drops_out_when_its_feature_is_switched_off(client):
    m = await v23_member("9811000008")
    adm = await admin_client()
    assert (await adm.patch("/api/admin/config/features/social_media", json={"on": False})).status_code == 200
    keys = [i["key"] for i in (await m.get("/api/audit")).json()["items"]]
    assert "brand_weekly" not in keys and "brand_planned" not in keys and len(keys) == 13
    res = (await m.post("/api/audit", json={"answers": {k: {"status": "have"} for k in keys}})).json()
    assert res["totals"]["total"] == 13


async def test_event_day_shows_when_a_fix_opens(client):
    await setup_v23()
    m = await v23_member("9811000009", paid=False)
    uid = await owner_id(m)
    await db().cohorts.insert_one({"_id": "AUDITDAY", "code": "AUDITDAY", "name": "Event", "created_at": now(),
                                   "event": {"open": True, "day": 1}})
    await db().users.update_one({"_id": uid}, {"$set": {"trial": {"plan": "lite", "until": now() + timedelta(days=3), "reason": "event",
                                                                 "cohort": "AUDITDAY"}}})
    await plans.load(force=True)
    fx = {i["key"]: i["fix"] for i in (await m.get("/api/audit")).json()["items"]}
    assert fx["lead_site"]["state"] == "open"
    assert fx["lead_captured"] == {"state": "day", "label": "Inquiries", "path": "/inquiries", "opens_day": 2}
    assert fx["ops_written"]["state"] == "day" and fx["ops_written"]["opens_day"] == 2
    assert fx["brand_same"]["state"] == "day" and fx["brand_same"]["opens_day"] == 3


async def test_admin_edits_items_rates_and_the_cap(client):
    m = await v23_member("9811000010")
    adm = await admin_client()
    view = (await adm.get("/api/admin/audit")).json()
    assert len(view["items"]) == 15 and view["cap_pct"] == 50 and view["stats"]["audits"] == 0
    r = await adm.put("/api/admin/audit/items/lead_found", json={"statement": "A free guide on my website collects leads every week",
                                                                   "rate": 0.25, "hours_rate": 1})
    assert r.status_code == 200
    item = next(i for i in r.json()["items"] if i["key"] == "lead_found")
    assert item["changed"] and item["rate"] == 0.25 and item["default"]["rate"] == 0.5
    assert (await adm.put("/api/admin/audit/items/ops_keyperson", json={"on": False})).status_code == 200
    assert (await adm.put("/api/admin/audit/settings", json={"cap_pct": 20})).json()["cap_pct"] == 20
    assert (await adm.put("/api/admin/audit/items/nope", json={"on": False})).status_code == 404
    assert (await adm.put("/api/admin/audit/items/lead_found", json={"rate": 2})).status_code == 422

    a = (await m.get("/api/audit")).json()
    items = {i["key"]: i for i in a["items"]}
    assert "ops_keyperson" not in items and items["lead_found"]["statement"].startswith("A free guide on my website")
    assert a["cap_pct"] == 20
    answers = {k: {"status": "have"} for k in items}
    answers["lead_found"] = {"status": "missing", "monthly_cost": 40000, "hours_week": 4}
    res = (await m.post("/api/audit", json={"answers": answers, "revenue_month": 1000000})).json()
    assert res["totals"]["growth_month"] == 10000 and res["totals"]["hours_back_week"] == 4 and not res["totals"]["capped"]

    r = (await adm.post("/api/admin/audit/items/lead_found/reset")).json()
    item = next(i for i in r["items"] if i["key"] == "lead_found")
    assert not item["changed"] and item["rate"] == 0.5 and r["stats"]["audits"] == 1 and r["stats"]["owners"] == 1
    assert (await m.get("/api/admin/audit")).status_code == 403


async def test_edits_made_to_the_earlier_questions_dont_reword_the_new_ones(client):
    """Admin edits saved for the earlier lists (config "items": the 16 statements, "items_day1": the 14 Day 1 processes) are
    not read: the 9 keep their own words, even where a key was used before."""
    m = await v23_member("9811000012")
    from app import engine_audit as ea
    await db().config.update_one({"_id": "engine_audit"}, {"$set": {
        "items": {"lead_site": {"statement": "My website brings me inquiries every week"}},
        "items_day1": {"ops_team": {"statement": "Old wording"}, "brand_kit": {"on": False}}}}, upsert=True)
    ea.forget_cache()
    items = {i["key"]: i for i in (await m.get("/api/audit")).json()["items"]}
    assert items["lead_site"]["statement"] == "A website that brings you enquiries every week"
    assert items["ops_team"]["statement"] == "A team that does the daily work without calling you" and len(items) == 15


async def test_an_audit_of_the_earlier_questions_shows_no_change_line(client):
    m = await v23_member("9811000014")
    uid = await owner_id(m)
    await db().engine_audits.insert_one({"_id": "old-14", "owner_id": uid, "completed_at": now() - timedelta(days=1),
                                         "answers": [], "engines": [], "top_gaps": [],
                                         "totals": {"in_place": 10, "total": 14, "cost_month": 0, "hours_week": 12}})
    res = (await m.post("/api/audit", json={"answers": all_have()})).json()
    assert res["totals"]["total"] == 15 and res["change"] is None


async def test_there_is_no_not_sure_answer_and_older_ones_read_as_missing(client):
    m = await v23_member("9811000013")
    r = await m.post("/api/audit", json={"answers": all_have(lead_found={"status": "unsure"})})
    assert r.status_code == 422                                     # only Have it or Missing
    from app import engine_audit as ea
    items = [dict(v) for v in ea.defaults().values()]
    old = {k: {"status": "have"} for k in ALL_KEYS} | {"lead_found": {"status": "unsure", "monthly_cost": 5000, "cost_unsure": True}}
    res = ea.compute(items, old, None, 50)                          # a draft saved when there was a "Not sure"
    row = next(x for x in res["rows"] if x["item_key"] == "lead_found")
    assert row["status"] == "missing" and row["monthly_cost"] == 5000 and res["totals"]["gaps"] == 1
    assert ea.STATUS_WORD["unsure"] == "Missing"                    # an older audit's PDF says Missing
