"""
v2.5 industry templates: who sees what, the preview, Use and Undo, the industry pick and the go-ahead.

The flow: the owner (or their coach) picks the industry and business model. The templates stay locked until a coach, an
admin or a super admin gives the go-ahead from their side (the owner never can). One go-ahead opens every template of that
industry that is live. Owners only see live templates: everything starts as Draft and a super admin makes an industry live
after reading its preview page. In each feature the owner then sees a "[Industry] templates" card: Preview, then Use, which
fills only what is empty (template_features). Undo puts it back while nothing has changed since.

users.template     {industry, model, picked_by_level, picked_by, picked_at, unlocked, unlocked_by, unlocked_by_name, unlocked_at}
industries         {_id: key, label, on, order}                         super admin's renames and switches (the list is in code)
industry_status    {_id: key, status draft|live, by, at, reviewed_by (special industries)}
template_edits     {_id: "industry:feature:model|*", content, version, by, at}   super admin's edits (the content is in code)
template_uses      {_id, ws, feature, industry, model, version, by, by_name, by_level, at, summary, undo, undone_at, undone_by}
template_suggestions {_id, industry, feature, text, by, by_name, at, status open|done}
coach_notes        {_id, ws, by, by_name, text, at}
"""
import logging
import re
from dataclasses import dataclass

from fastapi import HTTPException

from . import plans
from . import template_content as tc
from .db import db, now, public
from .services import new_id
from .template_features import APPLY, UNDO, TCtx, blanks_in

CODE_VERSION = "1"
log = logging.getLogger("templates")


@dataclass(frozen=True)
class Feature:
    key: str
    label: str            # menu name
    plan: str             # the plan feature that has to be on
    path: str             # the page
    phase: int
    what: str             # what the template adds, one line


FEATURES = [
    Feature("knowledge", "Knowledge Hub", "business_brain", "/knowledge", 1, "Typical offers, your ideal customer and why customers choose you"),
    Feature("website", "Website", "website", "/website", 1, "Headline, services, how you work and FAQs"),
    Feature("brand_kit", "Brand kit", "brand_kit", "/brand-kit", 1, "Core message, tagline and tone of voice"),
    Feature("sops", "SOP Writer", "sop_library", "/sops", 1, "Your industry's SOPs, written in full"),
    Feature("pipeline", "Sales pipeline", "pipeline", "/pipeline", 1, "Stages that match how your industry sells, and lost reasons"),
    Feature("invoicing", "Quotations & invoices", "quotations", "/quotes", 1, "Common items with suggested HSN/SAC codes, and quotation terms"),
    Feature("payment_reminders", "Payment follow-ups", "auto_reminders", "/money", 2, "Reminder wording in your industry's tone"),
    Feature("inquiries", "Inquiries", "inquiry_desk", "/inquiries", 2, "The questions a reply asks a new inquiry"),
    Feature("lead_response", "Lead Response", "lead_response", "/lead-response", 2, "What new leads can book"),
    Feature("win_back", "Win-Back", "win_back", "/win-back", 2, "When a customer counts as quiet, and an offer to pick"),
    Feature("lead_magnet", "Lead magnet", "lead_magnet", "/lead-magnet", 2, "A ready checklist guide for your website"),
    Feature("social", "Social media", "social_media", "/social", 2, "Post ideas for your industry"),
    Feature("lead_ideas", "Ways to get more leads", "lead_ideas", "/lead-ideas", 2, "Lead ideas for your industry"),
    Feature("prospects", "Find new customers", "prospects", "/prospects", 2, "The kinds of businesses your industry sells to"),
    Feature("expenses", "Expenses", "expenses", "/expenses", 3, "Your industry's expense categories"),
    Feature("compliance", "Compliance calendar", "compliance_calendar", "/compliance", 3, "Licences and renewals your industry often needs"),
    Feature("call_coach", "Call coach", "call_coach", "/call-coach", 3, "What a good sales call covers in your industry"),
    Feature("key_person", "Key-person knowledge", "key_person", "/key-person", 3, "Questions to ask the key people in your industry"),
    Feature("company_brain", "Company Brain", "company_brain", "/company-brain", 3, "Starter FAQs and policies"),
]
BY_KEY = {f.key: f for f in FEATURES}
LEVEL_WORDS = {"owner": "you", "manager": "your manager", "coach": "your coach", "admin": "the OwnerDesk team", "superadmin": "the OwnerDesk team"}


# ───────────────────────── industries ─────────────────────────
async def industries(include_off: bool = False) -> list[dict]:
    over = {d["_id"]: d async for d in db().industries.find()}
    out = []
    for i, (key, label, model, special) in enumerate(tc.INDUSTRY_LIST):
        o = over.get(key) or {}
        row = {"key": key, "label": o.get("label") or label, "model": model, "on": o.get("on", True), "order": o.get("order", i),
               "special": special, "has_content": key in tc.CONTENT}
        if row["on"] or include_off:
            out.append(row)
    return sorted(out, key=lambda r: (r["order"], r["label"]))


async def industry(key: str) -> dict | None:
    return next((r for r in await industries(True) if r["key"] == key), None)


async def status_of(key: str) -> str:
    d = await db().industry_status.find_one({"_id": key})
    return (d or {}).get("status") or "draft"


async def raw(industry_key: str, model: str | None, feature: str) -> tuple[dict | None, str]:
    """The template (placeholders not filled) and its version: a super admin's edit if there is one, else the written one."""
    m = tc.model_of(industry_key, model)
    for k in (f"{industry_key}:{feature}:{m}", f"{industry_key}:{feature}:*"):
        e = await db().template_edits.find_one({"_id": k})
        if e:
            return e["content"], f"edit-{e['version']}"
    return tc.build(industry_key, m, feature), CODE_VERSION


# ───────────────────────── placeholders ─────────────────────────
async def values(ws: str) -> dict:
    b = await db().businesses.find_one({"owner_id": ws}) or {}
    site = await db().sites.find_one({"owner_id": ws}, {"slug": 1, "status": 1})
    from .sites import site_url
    offers = [o.get("name") for o in b.get("offers") or [] if o.get("name")]
    return {"business_name": b.get("name") or "[add your business name]", "city": b.get("city") or "[add your city]",
            "phone": b.get("whatsapp") or "[add your phone number]", "email": b.get("email") or "[add your email]",
            "website": site_url(site["slug"]) if site and site.get("status") == "live" else "[add your website]",
            "offer": offers[0].lower() if offers else None}


def fill(value, vals: dict, noun: str = ""):
    if isinstance(value, str):
        for k, v in vals.items():
            if k == "offer":
                v = v or noun or "[add what you sell]"
            value = value.replace("{" + k + "}", str(v))
        return value
    if isinstance(value, list):
        return [fill(v, vals, noun) for v in value]
    if isinstance(value, dict):
        return {k: fill(v, vals, noun) for k, v in value.items()}
    return value


# ───────────────────────── the blanks ─────────────────────────
async def blank_answers(owner: dict, industry_key: str, industry_label: str, blanks: list[str]) -> dict[str, dict]:
    """The value for each "[add ...]" blank in this business's templates: from their Knowledge Hub, else a typical value marked
    to check (ai/blank_tasks). Kept per business and industry, so every template says the same thing. OwnerDesk pays the AI."""
    from .ai import blank_tasks
    from .ai.provider import cost_inr
    from .services import track
    ws = owner["_id"]
    want = sorted({b for b in blanks if blank_tasks.fillable(b)})
    if not want:
        return {}
    have = {d["blank"]: d async for d in db().template_blanks.find({"ws": ws, "industry": industry_key, "blank": {"$in": want}})}
    missing = [b for b in want if b not in have][:80]
    if missing:
        p = await db().businesses.find_one({"owner_id": ws}) or {}
        try:
            r, usage = await blank_tasks.fill(p, industry_label, missing)
        except Exception as e:  # noqa: BLE001  the blanks then stay for the owner, as before
            log.warning("Template blanks for %s failed: %s", ws, getattr(e, "detail", e))
            return have
        for a in (r.get("answers") or []) if isinstance(r, dict) else []:
            if not isinstance(a, dict):
                continue
            b, v = a.get("blank"), a.get("value")
            if b not in missing or not isinstance(v, str) or not v.strip() or "[add" in v or len(v) > 200:
                continue
            doc = {"_id": f"{ws}:{industry_key}:{b}", "ws": ws, "industry": industry_key, "blank": b, "value": v.strip().rstrip("."),
                   "from_hub": bool(a.get("from_hub")), "at": now()}
            await db().template_blanks.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            have[b] = doc
        await track("template_blanks", ws, n=len(missing), cost_inr=round(cost_inr(usage), 2) if usage else 0)
    return have


def put_answers(value, answers: dict):
    if isinstance(value, str):
        for b, d in answers.items():
            if b in value:
                value = value.replace(b, d["value"])
        return value
    if isinstance(value, list):
        return [put_answers(v, answers) for v in value]
    if isinstance(value, dict):
        return {k: put_answers(v, answers) for k, v in value.items()}
    return value


def _check_words(blanks: list[str], answers: dict) -> list[str]:
    return [f"{b[5:-1]}: {answers[b]['value']}" for b in blanks if b in answers and not answers[b]["from_hub"]]


# ───────────────────────── the pick and the go-ahead ─────────────────────────
def pick_of(owner: dict) -> dict:
    return owner.get("template") or {}


async def set_pick(owner_id: str, industry_key: str, model: str | None, by: dict, level: str) -> dict:
    """Owner or manager: a new industry locks the templates again until the next go-ahead. Coach or admin: unchanged."""
    ind = await industry(industry_key)
    if not ind or not ind["on"]:
        raise HTTPException(400, "Pick your industry from the list.")
    if model is not None and model not in tc.MODELS:
        raise HTTPException(400, "Pick your business model from the list.")
    owner = await db().users.find_one({"_id": owner_id}) or {}
    cur = pick_of(owner)
    staff = level in ("coach", "admin", "superadmin")
    unlocked = bool(cur.get("unlocked")) and (staff or cur.get("industry") == industry_key)
    new = {**cur, "industry": industry_key, "model": model or ind["model"], "picked_by_level": level, "picked_by": by["_id"], "picked_at": now(),
           "unlocked": unlocked}
    if not unlocked:
        for k in ("unlocked_by", "unlocked_by_name", "unlocked_at"):
            new.pop(k, None)
    await db().users.update_one({"_id": owner_id}, {"$set": {"template": new}})
    return new


async def set_go_ahead(owner_id: str, on: bool, by: dict, level: str) -> dict:
    owner = await db().users.find_one({"_id": owner_id}) or {}
    cur = pick_of(owner)
    if on and not cur.get("industry"):
        raise HTTPException(400, "Pick the industry first.")
    new = {**cur, "unlocked": on, "unlocked_by": by["_id"] if on else None, "unlocked_by_name": (by.get("name") or "") if on else None,
           "unlocked_at": now() if on else None}
    await db().users.update_one({"_id": owner_id}, {"$set": {"template": new}})
    if on:
        ind = await industry(cur["industry"])
        from .services import notify
        await notify(owner_id, f"Your {ind['label'] if ind else ''} templates are open. Find them on each page, or on the Industry templates page.")
    return new


# ───────────────────────── one feature's card ─────────────────────────
def _choices(feature: str, c: dict) -> list[dict]:
    if feature == "knowledge":
        return [{"key": "why", "kind": "many", "label": "Why customers choose you — tick only what's true", "options": [{"value": w, "label": w} for w in c["why_choices"]]}]
    if feature == "win_back":
        return [{"key": "offer", "kind": "one", "label": "Pick the offer Win-Back will mention", "options": [{"value": o, "label": o} for o in c["offer_choices"]]}]
    if feature == "compliance":
        return [{"key": "items", "kind": "dates", "label": "Tick the ones that apply to your business and give the next due date",
                 "options": [{"value": x["key"], "label": x["title"], "why": x.get("why", "")} for x in c["choices"]]}]
    return []


async def _last_use(ws: str, feature: str) -> dict | None:
    return await db().template_uses.find_one({"ws": ws, "feature": feature, "undone_at": None}, sort=[("at", -1)])


async def card(owner: dict, role: str, viewer: str | None, feature: str, with_preview: bool = True) -> dict:
    f = BY_KEY.get(feature)
    if not f:
        raise HTTPException(404, "Not found")
    base = {"feature": f.key, "label": f.label, "what": f.what, "path": f.path, "plan_feature": f.plan}
    if not viewer:      # only the OwnerDesk team and the owner's coach (looking at the hub) see and use templates; never the owner's own team
        return {**base, "state": "hidden"}
    pick = pick_of(owner)
    if not pick.get("industry"):
        return {**base, "state": "no_industry", "message": "Pick your industry and ready-made content for it shows up here."}
    ind = await industry(pick["industry"]) or {"label": pick["industry"], "key": pick["industry"]}
    base.update(industry=ind["key"], industry_label=ind["label"], model=tc.model_of(ind["key"], pick.get("model")),
                model_label=tc.MODELS[tc.model_of(ind["key"], pick.get("model"))])
    if await status_of(ind["key"]) != "live":     # no go-ahead step: owners never see templates, so the team and coaches use them as soon as the industry is live
        return {**base, "state": "not_ready", "message": f"Templates for {ind['label']} are still being checked. They show up here once they're ready."}
    content, version = await raw(ind["key"], pick.get("model"), feature)
    if not content:
        return {**base, "state": "none", "message": f"There's no {f.label} template for {ind['label']}."}
    if not plans.has(owner, f.plan):
        # a feature their plan doesn't have yet still gets its template, so it's ready the day they upgrade
        from .context import locked_detail
        d = locked_detail(f.plan)
        if d["code"] == "off":
            return {**base, "state": "off", "message": f"{f.label} isn't switched on in OwnerDesk right now."}
        base.update(locked=True, tier_name=d.get("tier_name"),
                    locked_note=f"{f.label} is part of {d.get('tier_name') or 'a higher plan'}. The template can go in now; they see it when they upgrade.")
    b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1, "industry": 1})
    if not b or not b.get("name"):
        return {**base, "state": "no_profile", "message": "Fill in your business name and what you do in the Knowledge Hub first."}
    use = await _last_use(owner["_id"], feature)
    out = {**base, "state": "used" if use else "ready", "version": version,
           "used": {"at": use["at"].isoformat(), "by": LEVEL_WORDS.get(use.get("by_level"), "someone"), "by_name": use.get("by_name", ""),
                    "summary": use.get("summary", "")} if use else None}
    if with_preview:
        x = tc.CONTENT.get(ind["key"])
        filled = fill(content, await values(owner["_id"]), x.noun if x else "")
        out.update(preview=filled, choices=_choices(feature, filled), blanks=sorted(set(blanks_in(filled))))
    return out


async def overview(owner: dict, role: str, viewer: str | None) -> dict:
    """The Industry templates page for the team and coaches (the pick, every feature's state). The owner's own team gets only
    their coach, the coach's notes and what was changed in their hub: templates are never shown to them."""
    from .backoffice import coaches_of
    pick = pick_of(owner)
    coaches = await coaches_of(owner)
    notes = [{"text": n["text"], "by": n.get("by_name", ""), "at": n["at"].isoformat()}
             async for n in db().coach_notes.find({"ws": owner["_id"]}).sort("at", -1).limit(10)]
    changes = [{"at": a["at"].isoformat(), "by": a.get("by_name", ""), "level": a.get("by_level"), "action": a.get("action"),
                "what": _change_words(a)} async for a in db().audit_log.find({"client": owner["_id"]}).sort("at", -1).limit(15)]
    if not viewer:
        return {"templates": False, "pick": {"industry": None, "model": None, "unlocked": False, "unlocked_by": None, "unlocked_at": None},
                "industries": [], "models": [], "suggested": None, "features": [], "used": 0, "available": 0,
                "coaches": [{"name": c["name"], "phone": c["phone"]} for c in coaches], "notes": notes, "changes": changes, "can_pick": False}
    cards = [await card(owner, role, viewer, f.key, with_preview=False) for f in FEATURES]
    return {"templates": True, "pick": {"industry": pick.get("industry"), "model": pick.get("model"), "unlocked": bool(pick.get("unlocked")),
                                        "unlocked_by":pick.get("unlocked_by_name"), "unlocked_at": pick["unlocked_at"].isoformat() if pick.get("unlocked_at") else None},
            "industries": [{"key": i["key"], "label": i["label"], "model": i["model"]} for i in await industries()],
            "models": [{"key": k, "label": v} for k, v in tc.MODELS.items()],
            "suggested": await suggest(owner["_id"]), "features": cards, "used": sum(1 for c in cards if c["state"] == "used"),
            "available": sum(1 for c in cards if c["state"] in ("ready", "used")),
            "coaches": [{"name": c["name"], "phone": c["phone"]} for c in coaches], "notes": notes, "changes": changes,
            "can_pick": True}


PATH_WORDS = [(r"^/api/business(/name)?$", "the Knowledge Hub basics"), (r"^/api/knowledge", "the Knowledge Hub"), (r"^/api/site", "the website"),
              (r"^/api/brand-kit", "the brand kit"), (r"^/api/(sop-set|kits)", "the SOPs"), (r"^/api/crm/pipeline", "the pipeline stages"),
              (r"^/api/quotes", "the quotation settings"), (r"^/api/lead-magnet", "the lead magnet"), (r"^/api/social-media", "a social post"),
              (r"^/api/expenses", "the expense categories"), (r"^/api/compliance", "the compliance calendar"), (r"^/api/key-person", "key-person questions"),
              (r"^/api/brain-docs", "the Company Brain"), (r"^/api/prospects", "who to look for"), (r"^/api/templates", "the industry templates")]


def _change_words(a: dict) -> str:
    d = a.get("detail") or {}
    if a.get("action") == "change":
        path = d.get("path", "")
        return "Changed " + next((w for rx, w in PATH_WORDS if re.match(rx, path)), "a setting")
    return d.get("text") or a.get("action", "")


async def suggest(ws: str) -> str | None:
    """The hub's best guess at the industry, from the owner's "What you do" line."""
    b = await db().businesses.find_one({"owner_id": ws}, {"industry": 1, "offers": 1}) or {}
    text = f" {b.get('industry', '')} {' '.join(o.get('name', '') for o in b.get('offers') or [])} ".lower()
    if not text.strip():
        return None
    best, score = None, 0
    for key, words in SUGGEST_WORDS.items():
        n = sum(1 for w in words if w in text)
        if n > score:
            best, score = key, n
    return best


SUGGEST_WORDS = {
    "manufacturing": (" manufactur", "factory", "machining", "fabricat", "cnc", "production"), "trading": ("trader", "trading", "wholesale", "distribut", "dealer", "stockist"),
    "it_software": ("software", "it services", "app develop", "website develop", "networking", "saas", "cloud"), "consulting": ("consult", "advisory"),
    "healthcare": ("clinic", "hospital", "doctor", "dental", "pharma", "medical", "diagnostic", "physio"), "engineering": ("engineering", "industrial equipment", "machinery", "pumps", "valves"),
    "food": ("restaurant", "cafe", "café", "food", "spice", "masala", "catering", "bakery", "sweets", "cloud kitchen"), "marketing": ("marketing", "advertis", "digital agency", "branding"),
    "retail": ("retail", "shop", "store", "showroom", "boutique"), "textiles": ("textile", "garment", "apparel", "fabric", "saree", "clothing"),
    "ecommerce": ("e-commerce", "ecommerce", "online store", "d2c", "amazon", "flipkart", "shopify"), "finance": ("finance", "insurance", "accounting", "accountant", " ca ", "chartered", "tax", "loan", "bookkeep", "audit", " gst ", "payroll"),
    "construction": ("construction", "building material", "cement", "tiles", "contractor", "civil"), "design_interiors": ("interior", "architect", "design studio"),
    "automobile": ("automobile", "auto ", "car ", "bike", "vehicle", "tyre", "garage"), "import_export": ("import", "export"),
    "beauty_fmcg": ("beauty", "cosmetic", "salon", "skincare", "fmcg", "personal care"), "metals": ("steel", "iron", "metal", "aluminium", "copper", "scrap"),
    "electrical": ("electrical", "electronic", "appliance", "wires", "cables", "lighting"), "agriculture": ("agri", "farm", "seeds", "fertili", "grain", "dairy"),
    "furniture": ("furniture", "décor", "decor", "furnishing", "modular"), "chemicals": ("chemical", "plastic", "polymer", "resin", "paint"),
    "logistics": ("logistic", "transport", "freight", "courier", "cargo", "fleet"), "gifting": ("gift", "stationery", "corporate gifts"),
    "education": ("coaching", "school", "tuition", "training", "academy", "institute", "classes", "education"), "hospitality": ("hotel", "resort", "travel", "tour", "homestay"),
    "real_estate": ("real estate", "property", "builder", "developer", "flats", "plots"), "jewellery": ("jewel", "gold", "diamond", "silver"),
    "events": ("event", "wedding", "decorator", "planner", "banquet"), "solar": ("solar", "renewable", "energy", "inverter"),
    "printing": ("printing", "packaging", "paper", "corrugated", "cartons", "labels"), "recruitment": ("recruit", "staffing", "placement", "manpower", " hr "),
    "legal": ("legal", "law firm", "advocate", "lawyer"), "media": ("photograph", "film", "video production", "studio", "media"),
    "publishing": ("publish", "books", "magazine"), "telecom": ("telecom", "mobile", "broadband", "fibre", "sim"),
    "security_facility": ("security", "guard", "facility management", "housekeeping"), "home_services": ("cleaning", "pest", "home service", "plumb", "repair service"),
    "fitness": ("gym", "fitness", "yoga", "wellness", "spa", "zumba"), "sports": ("sports", "cricket", "football", "academy", "badminton"),
    "astrology": ("astrolog", "vastu", "numerolog", "spiritual", "tarot"), "pet_care": ("pet", "dog", "veterinar", "grooming"),
    "ngo": ("ngo", "non-profit", "nonprofit", "trust", "foundation", "charity"), "waste_environment": ("waste", "recycl", "environment", "effluent"),
    "aerospace": ("aerospace", "aviation", "defence", "defense", "aircraft"), "oil_gas": ("oil", "gas", "petro", "lubricant", "refinery"),
    "hvac_mep": ("hvac", "air condition", "mep", "ventilation", "plumbing", "fire fighting"), "art_crafts": ("art", "dance", "handicraft", "craft", "music class"),
    "bpo": ("bpo", "call centre", "call center", "outsourc", "back office"), "alcohol": ("liquor", "alcohol", "wine", "beer", "spirits"),
    "immigration": ("immigration", "visa", "study abroad", "overseas"), "translation": ("translat", "interpret", "language"),
    "funeral": ("funeral", "cremation", "last rites"),
}


# ───────────────────────── use and undo ─────────────────────────
async def use(owner: dict, actor: dict, level: str, feature: str, choices: dict | None) -> dict:
    c = await card(owner, "owner", level if level not in ("owner", "manager") else None, feature)
    if c["state"] not in ("ready", "used"):
        raise HTTPException(400, c.get("message") or "This template isn't available.")
    f = BY_KEY[feature]
    blanks = sorted(set(blanks_in(c["preview"])))
    answers = await blank_answers(owner, c["industry"], c["industry_label"], blanks) if blanks else {}
    content, choices = put_answers(c["preview"], answers), put_answers(choices or {}, answers)
    result = await APPLY[feature](TCtx(owner, actor, level), content, choices)
    checks = _check_words(blanks, answers)
    if checks:
        result["summary"] += ". To check (typical values, not from the Knowledge Hub): " + "; ".join(checks[:6]) + ("; and more" if len(checks) > 6 else "")
    pick = pick_of(owner)
    doc = {"_id": new_id(), "ws": owner["_id"], "feature": feature, "industry": pick["industry"], "model": tc.model_of(pick["industry"], pick.get("model")),
           "version": c["version"], "by": actor["_id"], "by_name": actor.get("name") or actor.get("phone", ""), "by_level": level, "at": now(),
           "summary": result["summary"], "undo": result["undo"], "undone_at": None, "to_check": checks}
    await db().template_uses.insert_one(doc)
    if level in ("coach", "admin", "superadmin"):
        from .backoffice import audit
        await audit(actor, level, owner["_id"], "template", {"feature": feature, "text": f"Used the {f.label} template: {result['summary']}"})
    return {"summary": result["summary"], "card": await card(owner, "owner", level if level not in ("owner", "manager") else None, feature)}


async def undo(owner: dict, actor: dict, level: str, feature: str) -> dict:
    u = await _last_use(owner["_id"], feature)
    if not u:
        raise HTTPException(400, "There's nothing to undo.")
    await UNDO[feature](TCtx(owner, actor, level), u["undo"])
    await db().template_uses.update_one({"_id": u["_id"]}, {"$set": {"undone_at": now(), "undone_by": actor["_id"]}})
    if level in ("coach", "admin", "superadmin"):
        from .backoffice import audit
        await audit(actor, level, owner["_id"], "template", {"feature": feature, "text": f"Undid the {BY_KEY[feature].label} template"})
    return {"summary": "Undone.", "card": await card(owner, "owner", level if level not in ("owner", "manager") else None, feature)}


async def undo_all(owner: dict, actor: dict, level: str) -> list[dict]:
    """Before loading another industry: take out every template still in use, whichever industry it came from. Undo only puts
    back what still holds the template's words, so anything the owner or coach wrote since is kept."""
    out = []
    for f in FEATURES:
        n = 0
        while n < 20 and await _last_use(owner["_id"], f.key):
            try:
                await undo(owner, actor, level, f.key)
            except Exception as e:      # noqa: BLE001 — one feature failing must not stop the rest
                out.append({"feature": f.key, "label": f.label, "done": False,
                            "note": f"Couldn't take out the earlier template: {e.detail if isinstance(e, HTTPException) else 'error'}"})
                break
            n += 1
        if n:
            out.append({"feature": f.key, "label": f.label, "done": True, "note": "Took out the earlier template."})
    return out


async def load_all(owner: dict, actor: dict, level: str) -> list[dict]:
    """A coach's "Load for them": every template that is ready, filling only what's empty. Features that need the owner's
    own choices (why customers choose you, the Win-Back offer, compliance dates) are left for the owner."""
    out = []
    pre, first = [], None      # every blank of every template being loaded, filled in one AI run
    for f in FEATURES:
        if f.key in ("win_back", "compliance"):
            continue
        c = await card(owner, "owner", level, f.key)
        if c["state"] == "ready":
            pre += blanks_in(c["preview"])
            first = first or c
    if pre and first:
        await blank_answers(owner, first["industry"], first["industry_label"], pre)
    for f in FEATURES:
        c = await card(owner, "owner", level, f.key, with_preview=False)
        if c["state"] != "ready" or f.key in ("win_back", "compliance"):
            out.append({"feature": f.key, "label": f.label, "done": False, "note": c.get("message") or ("Left for the owner to choose." if c["state"] == "ready" else "")})
            continue
        try:
            r = await use(owner, actor, level, f.key, {})
            out.append({"feature": f.key, "label": f.label, "done": True, "note": r["summary"]})
        except HTTPException as e:
            out.append({"feature": f.key, "label": f.label, "done": False, "note": e.detail if isinstance(e.detail, str) else "Not done."})
    return out


async def switch(owner: dict, actor: dict, level: str, industry_key: str | None, model: str | None, replace: bool = False) -> dict:
    """A coach or admin loads an industry's templates. Changing the industry (or business model) replaces everything: the old
    templates are taken out (anything edited since stays), the new ones are loaded, and every SOP nobody has edited is
    rewritten for the new industry. With the same industry, `replace` redoes every template."""
    cur = pick_of(owner)
    changed = bool(industry_key) and (industry_key != cur.get("industry") or (bool(model) and model != cur.get("model")))
    if changed:
        await set_pick(owner["_id"], industry_key, model, actor, level)
        owner = await db().users.find_one({"_id": owner["_id"]})
    if not pick_of(owner).get("industry"):
        raise HTTPException(400, "Pick the industry first.")
    had = bool(cur.get("industry"))
    results = []
    if (changed and had) or replace:
        results += await undo_all(owner, actor, level)
    results += await load_all(owner, actor, level)
    if changed and had:
        from .routers.sopset import rewrite_unedited
        n = await rewrite_unedited(owner["_id"], actor["_id"])
        if n:
            results.append({"feature": "sops_rewrite", "label": "SOP Writer", "done": True,
                            "note": f"Rewriting {n} SOP{'s' if n != 1 else ''} nobody has edited, for the new industry (a few minutes)."})
    return {"results": results, "changed": changed}


# ───────────────────────── admin ─────────────────────────
async def library() -> list[dict]:
    status = {d["_id"]: d async for d in db().industry_status.find()}
    edits: dict[str, int] = {}
    async for e in db().template_edits.find({}, {"_id": 1}):
        k = e["_id"].split(":")[0]
        edits[k] = edits.get(k, 0) + 1
    uses: dict[str, int] = {}
    async for u in db().template_uses.find({"undone_at": None}, {"industry": 1}):
        uses[u["industry"]] = uses.get(u["industry"], 0) + 1
    owners: dict[str, int] = {}
    async for o in db().users.find({"template.industry": {"$ne": None}}, {"template": 1}):
        k = o["template"].get("industry")
        owners[k] = owners.get(k, 0) + 1
    out = []
    for i in await industries(True):
        n = sum(1 for f in FEATURES if tc.build(i["key"], None, f.key))
        s = status.get(i["key"]) or {}
        out.append({**i, "status": s.get("status") or "draft", "live_by": s.get("by_name"), "reviewed_by": s.get("reviewed_by"), "live_at": s["at"].isoformat() if s.get("at") else None,
                    "templates": n, "edited": edits.get(i["key"], 0), "uses": uses.get(i["key"], 0), "owners": owners.get(i["key"], 0)})
    return out


async def preview_all(industry_key: str, model: str | None) -> dict:
    ind = await industry(industry_key)
    if not ind:
        raise HTTPException(404, "Not found")
    m = tc.model_of(industry_key, model)
    out = []
    for f in FEATURES:
        content, version = await raw(industry_key, m, f.key)
        out.append({"feature": f.key, "label": f.label, "phase": f.phase, "content": content, "version": version,
                    "blanks": sorted(set(blanks_in(content))) if content else []})
    st = await db().industry_status.find_one({"_id": industry_key}) or {}
    return {"industry": ind, "model": m, "models": [{"key": k, "label": v} for k, v in tc.MODELS.items()], "status": st.get("status") or "draft",
            "reviewed_by": st.get("reviewed_by"), "live_by": st.get("by_name"), "features": out}


async def save_edit(industry_key: str, model: str | None, feature: str, content: dict, by: dict) -> dict:
    if feature not in BY_KEY or not await industry(industry_key):
        raise HTTPException(404, "Not found")
    base = tc.build(industry_key, model, feature)
    if base is None:
        raise HTTPException(400, "This industry has no template for that feature.")
    if not isinstance(content, dict) or set(content) != set(base):
        raise HTTPException(400, "Keep the same parts as the template; change the words only.")
    _same_shape(base, content)
    key = f"{industry_key}:{feature}:{model or '*'}"
    old = await db().template_edits.find_one({"_id": key}) or {}
    await db().template_edits.replace_one({"_id": key}, {"_id": key, "content": content, "version": int(old.get("version") or 0) + 1,
                                                         "by": by["_id"], "by_name": by.get("name", ""), "at": now()}, upsert=True)
    return await preview_all(industry_key, model)


def _same_shape(a, b, where: str = "") -> None:
    """An edit keeps the template's shape: the same keys, and text where there was text (lists can grow or shrink)."""
    if isinstance(a, dict):
        if not isinstance(b, dict) or set(a) != set(b):
            raise HTTPException(400, f"Keep the same parts as the template{(' in ' + where) if where else ''}.")
        for k in a:
            _same_shape(a[k], b[k], k)
    elif isinstance(a, list):
        if not isinstance(b, list) or len(b) > 40:
            raise HTTPException(400, f"{where or 'This'} must stay a list (up to 40).")
        if a:
            for x in b:
                _same_shape(a[0], x, where)
    elif isinstance(a, (int, float)) and not isinstance(a, bool):
        if not isinstance(b, (int, float)) or isinstance(b, bool):
            raise HTTPException(400, f"{where or 'This'} must be a number.")
    elif isinstance(a, str) or a is None:
        if b is not None and not isinstance(b, str):
            raise HTTPException(400, f"{where or 'This'} must be text.")
        if isinstance(b, str) and len(b) > 2000:
            raise HTTPException(400, f"{where or 'This'} is too long.")


async def set_live(industry_key: str, live: bool, by: dict, reviewed_by: str = "") -> dict:
    ind = await industry(industry_key)
    if not ind:
        raise HTTPException(404, "Not found")
    if live and industry_key not in tc.CONTENT:
        raise HTTPException(400, "There's no content for this industry yet.")
    special = (tc.INDUSTRY.get(industry_key) or {}).get("special")
    if live and special and len(reviewed_by) < 2:
        # Alcohol, Funeral, Immigration, Aerospace, Oil & Gas: someone who knows the law or the trade reads it first
        raise HTTPException(400, {"code": "needs_review", "message": f"{special} Type the name of the person who checked it."})
    await db().industry_status.update_one({"_id": industry_key}, {"$set": {"status": "live" if live else "draft", "by": by["_id"],
                                                                           "by_name": by.get("name", ""), "at": now(),
                                                                           "reviewed_by": reviewed_by if live and special else None}}, upsert=True)
    return await preview_all(industry_key, None)


async def waiting() -> list[dict]:
    from .backoffice import coaches_of
    out = []
    async for u in db().users.find({"template.industry": {"$ne": None}, "template.unlocked": {"$ne": True}}).sort("template.picked_at", 1).limit(500):
        b = await db().businesses.find_one({"owner_id": u["_id"]}, {"name": 1, "city": 1}) or {}
        ind = await industry(u["template"]["industry"]) or {}
        out.append({"id": u["_id"], "name": u.get("name", ""), "phone": u["phone"], "business": b.get("name", ""), "city": b.get("city", ""),
                    "industry": ind.get("label"), "model": tc.MODELS.get(tc.model_of(u["template"]["industry"], u["template"].get("model")), ""),
                    "picked_at": u["template"]["picked_at"].isoformat() if u["template"].get("picked_at") else None,
                    "coaches": [c["name"] for c in await coaches_of(u)], "plan": plans.PLANS[plans.effective_plan(u)]["name"]})
    return out


async def usage() -> list[dict]:
    rows: dict[tuple, int] = {}
    async for u in db().template_uses.find({"undone_at": None}, {"industry": 1, "feature": 1}):
        k = (u["industry"], u["feature"])
        rows[k] = rows.get(k, 0) + 1
    labels = {i["key"]: i["label"] for i in await industries(True)}
    return sorted([{"industry": labels.get(i, i), "feature": BY_KEY[f].label if f in BY_KEY else f, "uses": n} for (i, f), n in rows.items()],
                  key=lambda r: -r["uses"])


async def suggestions() -> list[dict]:
    return [public(s) async for s in db().template_suggestions.find().sort("at", -1).limit(200)]


async def ensure_indexes() -> None:
    await db().template_uses.create_index([("ws", 1), ("feature", 1), ("at", -1)])
    await db().template_uses.create_index([("industry", 1)])
    await db().users.create_index("template.industry", sparse=True)
    await db().coach_notes.create_index([("ws", 1), ("at", -1)])
