"""
The event day's live board (Coach → My clients, Admin → Owners' hubs): one tick for each step as an owner does it, the count
for each step, and the SIX list. The rules for "done" are the event's own (its readiness checklist), one or two actions each:

  Lead        the website is published
  Operations  one SOP is saved
  Sales       one unpaid bill is added and its reminder opened, and one quotation is created
  Data        one know-how entry is saved (answers written down, not only a person's name)
  Brand       the brand kit is saved and a brochure is generated
  Conversion  one inquiry is received on their own page and one follow-up is opened to send

Everything else is shown but doesn't count toward the six. Anything they built counts, whenever they built it.
One query for each collection, however many owners, so the whole room can be read every half minute.
"""
from . import plans
from .db import db

STEPS = [                       # (key, the build it counts toward, what the coach reads)
    ("questionnaire", None, "Questionnaire"),
    ("audit", None, "Engine Audit"),
    ("website", "lead", "Website published"),
    ("sop", "operations", "SOP"),
    ("bill", "sales", "Unpaid bill"),
    ("reminder", "sales", "Reminder opened"),
    ("quotation", "sales", "Quotation"),
    ("multiplier", None, "Revenue Multiplier"),
    ("dashboard", None, "Dashboard opened"),
    ("morning", None, "Morning message on"),
    ("profit", None, "Profit activity"),
    ("knowhow", "data", "Know-how entry"),
    ("brandkit", "brand", "Brand kit"),
    ("brochure", "brand", "Brochure"),
    ("posts", None, "Posts"),
    ("inquiry", "conversion", "Inquiry received"),
    ("followup", "conversion", "Follow-up opened"),
    ("prospects", None, "Find new customers"),
]
BUILDS = ("lead", "operations", "sales", "data", "brand", "conversion")
BUILD_LABELS = {"lead": "Lead", "operations": "Operations", "sales": "Sales", "data": "Data", "brand": "Brand", "conversion": "Conversion"}
STARTED = {k for k, _b, _l in STEPS} - {"questionnaire"}       # any of these: they have begun, so no phone call is needed

# step → (collection, the field holding the owner's id, what makes it done)
_SOME = {"$elemMatch": {"a": {"$nin": [None, ""]}}}
_ANSWERED = [{"skill": {"$nin": [None, {}]}}, {"answers": _SOME}, {"owner_answers": _SOME}]
_WHERE = {
    "questionnaire": ("signup_forms", "_id", {}),
    "audit": ("engine_audits", "owner_id", {}),
    "website": ("sites", "owner_id", {"status": "live"}),
    "sop": ("kits", "ws", {"kind": "sop"}),
    "bill": ("dues", "ws", {}),
    # a draft the hub wrote by itself from an inquiry counts once the owner has done something with it
    "quotation": ("quotes", "ws", {"kind": "quote", "$nor": [{"created_by": "auto_quote", "status": "draft"}]}),
    "multiplier": ("levers", "_id", {}),
    "morning": ("agent_settings", "ws", {"key": "digest", "on": True, "opted_in": True}),
    "profit": ("profit_activity", "_id", {}),
    "knowhow": ("key_people", "ws", {"$or": _ANSWERED}),
    "brandkit": ("brand_kits", "_id", {"messages": {"$nin": [None, {}]}}),
    "brochure": ("brochures", "owner_id", {}),
    "posts": ("sm_posts", "owner_id", {}),
    "inquiry": ("leads", "owner_id", {"source": "website"}),
    "prospects": ("prospect_searches", "ws", {}),
}


async def steps_for(users: list[dict]) -> dict[str, dict[str, bool]]:
    """{owner id: {step: done}} for all of them together."""
    ids = [u["_id"] for u in users]
    if not ids:
        return {}
    did: dict[str, set] = {}
    for step, (coll, field, q) in _WHERE.items():
        did[step] = set(await db()[coll].distinct(field, {field: {"$in": ids}, **q}))
    # one a coach sent as a test, marked so since: it still arrived on their page
    did["inquiry"] |= set(await db().test_leads.distinct("owner_id", {"owner_id": {"$in": ids}, "source": "website"}))
    # opened in their own WhatsApp, or sent: from Money owed, an inquiry, or the Send list
    used = {"$or": [{"opened_at": {"$ne": None}}, {"status": "sent"}]}
    did["reminder"] = set(await db().dues.distinct("ws", {"ws": {"$in": ids}, "reminder_first_opened_at": {"$ne": None}})) | set(
        await db().approvals.distinct("ws", {"ws": {"$in": ids}, "kind": "reminder", **used}))
    did["followup"] = set(await db().approvals.distinct("ws", {"ws": {"$in": ids}, "kind": "followup", **used}))
    did["dashboard"] = {u["_id"] for u in users if u.get("dashboard_seen_at")}
    return {i: {k: i in did[k] for k, _b, _l in STEPS} for i in ids}


def builds_of(steps: dict[str, bool]) -> dict[str, bool]:
    return {b: all(steps[k] for k, build, _l in STEPS if build == b) for b in BUILDS}


async def board(users: list[dict]) -> dict:
    from .sites import site_url
    ids = [u["_id"] for u in users]
    steps = await steps_for(users)
    biz = {b["owner_id"]: b async for b in db().businesses.find({"owner_id": {"$in": ids}}, {"owner_id": 1, "name": 1, "city": 1})}
    sites = {s["owner_id"]: s["slug"] async for s in db().sites.find({"owner_id": {"$in": ids}, "status": "live"}, {"owner_id": 1, "slug": 1}) if s.get("slug")}
    forms = {f["_id"]: f.get("answers") or {} async for f in db().signup_forms.find({"_id": {"$in": ids}}, {"answers.q3": 1, "answers.q14": 1})}
    profit = {p["_id"]: {"headache": p["headache"], "monthly": p["monthly"]}
              async for p in db().profit_activity.find({"_id": {"$in": ids}}, {"headache": 1, "monthly": 1})}
    names = {c["_id"]: c["name"] async for c in db().coaches.find({"active": True}, {"name": 1})}
    coach: dict[str, list[str]] = {}
    async for c in db().coach_clients.find({"owner_id": {"$in": ids}}, {"owner_id": 1, "coach_id": 1}):
        if c["coach_id"] in names and names[c["coach_id"]] not in coach.setdefault(c["owner_id"], []):
            coach[c["owner_id"]].append(names[c["coach_id"]])
    rows = []
    for u in users:
        i, st = u["_id"], steps[u["_id"]]
        built = builds_of(st)
        rows.append({"id": i, "name": u.get("name", ""), "phone": u.get("phone", ""), "business": (biz.get(i) or {}).get("name", ""),
                     "city": (biz.get(i) or {}).get("city", ""), "coach": ", ".join(sorted(coach.get(i, []))),
                     "page": site_url(sites[i]) if i in sites else None, "team": _answer(forms.get(i), "q3"), "sales": _answer(forms.get(i), "q14"),
                     "profit": profit.get(i), "steps": st, "builds": built, "done": sum(built.values()), "six": all(built.values()),
                     "started": any(st[k] for k in STARTED), "paid": plans.is_paid(u)})
    rows.sort(key=lambda r: (r["business"] or r["name"] or r["phone"]).lower())
    return {"steps": [{"key": k, "label": lab, "build": b, "count": sum(r["steps"][k] for r in rows)} for k, b, lab in STEPS],
            "builds": [{"key": b, "label": BUILD_LABELS[b], "count": sum(r["builds"][b] for r in rows)} for b in BUILDS],
            "owners": rows, "total": len(rows), "six": sum(r["six"] for r in rows), "not_started": sum(not r["started"] for r in rows)}


def _answer(answers: dict | None, q: str) -> str:
    v = (answers or {}).get(q)
    return ", ".join(str(x) for x in v) if isinstance(v, list) else str(v or "")


def _cell(v) -> str:
    """A spreadsheet must show what an owner typed, never run it as a formula."""
    s = str(v or "")
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def six_csv(data: dict) -> str:
    """The SIX list for the coach lead: one owner on each line, in Excel's UTF-8."""
    import csv
    import io
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Name", "Business", "City", "WhatsApp", "Coach", "Yearly sales", "Team size", "Page"])
    for r in data["owners"]:
        if r["six"]:
            w.writerow([_cell(x) for x in (r["name"], r["business"], r["city"], r["phone"].lstrip("+"), r["coach"], r["sales"], r["team"], r["page"])])
    return "\ufeff" + out.getvalue()
