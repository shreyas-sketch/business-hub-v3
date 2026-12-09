"""
v2.5 industry templates: what "Use this template" does in each of the 19 features, and how Undo puts it back.

Every applier fills only what is EMPTY. Anything the owner already wrote stays. It returns a one-line summary and the undo
record (what was there before and what the template wrote), and raises a plain 400 when there is nothing to fill.
Undo only puts things back while they still hold what the template wrote, so an edit made since is never wiped.
Nothing here sends a message: templates write drafts and settings only.
"""
import re
from datetime import date
from typing import Any, Awaitable, Callable

from fastapi import HTTPException

from .db import db, now
from .services import new_id

BLANK = re.compile(r"\[add [^\]]{1,160}\]")


def blanks_in(value: Any) -> list[str]:
    """Every "[add ...]" blank in a value (text, list or dict), in order."""
    out: list[str] = []
    if isinstance(value, str):
        out += BLANK.findall(value)
    elif isinstance(value, dict):
        for v in value.values():
            out += blanks_in(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            out += blanks_in(v)
    return out


def _empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v)


def get_path(doc: dict | None, path: str) -> Any:
    node: Any = doc or {}
    for p in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(p)
    return node


def nothing(what: str) -> HTTPException:
    return HTTPException(400, f"{what} is already filled in, so nothing was changed. Anything you wrote is kept.")


class TCtx:
    """Who is using the template, in whose hub."""
    def __init__(self, owner: dict, actor: dict, level: str):
        self.owner, self.actor, self.level = owner, actor, level

    @property
    def ws(self) -> str:
        return self.owner["_id"]


# ───────────────────────── generic undo: fields of one document ─────────────────────────
async def set_fields(coll: str, doc_id: Any, before_doc: dict | None, changes: dict, extra: dict | None = None, upsert: bool = False) -> dict:
    """Writes `changes` (path → value) and returns the undo record."""
    before = {p: get_path(before_doc, p) for p in changes}
    await db()[coll].update_one({"_id": doc_id}, {"$set": {**changes, **(extra or {})}}, upsert=upsert)
    return {"kind": "fields", "coll": coll, "id": doc_id, "before": before, "after": changes}


async def undo_fields(rec: dict) -> None:
    doc = await db()[rec["coll"]].find_one({"_id": rec["id"]})
    moved = [p for p, v in rec["after"].items() if get_path(doc, p) != v]
    if moved:
        raise HTTPException(409, "This has been changed since the template was used, so Undo would overwrite those changes. "
                                 "Change it back by hand instead.")
    sets = {p: v for p, v in rec["before"].items() if v is not None}
    unsets = {p: "" for p, v in rec["before"].items() if v is None}
    update: dict = {}
    if sets:
        update["$set"] = sets
    if unsets:
        update["$unset"] = unsets
    if update:
        await db()[rec["coll"]].update_one({"_id": rec["id"]}, update)


async def _business(ws: str) -> dict:
    b = await db().businesses.find_one({"owner_id": ws})
    if not b or not b.get("name"):
        raise HTTPException(400, "Fill in your business name and what you do in the Knowledge Hub first.")
    return b


# ───────────────────────── 1. Knowledge Hub ─────────────────────────
async def knowledge(t: TCtx, c: dict, choices: dict) -> dict:
    b = await _business(t.ws)
    changes: dict = {}
    if _empty(b.get("offers")):
        changes["offers"] = [{"name": o["name"][:80], "price": "", "unit": o.get("unit", "")[:30]} for o in c["offers"]][:12]
    if _empty(b.get("ideal_customer")):
        changes["ideal_customer"] = c["ideal_customer"][:300]
    picked = [w for w in (choices.get("why") or []) if w in c["why_choices"]]
    if picked and _empty(b.get("why_us")):
        changes["why_us"] = "\n".join(picked)[:500]
    if not changes:
        raise nothing("Your Knowledge Hub (offers, ideal customer and why customers choose you)")
    rec = await set_fields("businesses", b["_id"], b, changes, {"updated_at": now()})
    from . import knowledge as kh
    kh.after_save(t.owner, {"basics"})
    names = {"offers": f"{len(changes.get('offers', []))} offers", "ideal_customer": "your ideal customer", "why_us": "why customers choose you"}
    return {"summary": "Added " + ", ".join(names[k] for k in changes), "undo": rec}


# ───────────────────────── 2. Website ─────────────────────────
SITE_KEYS = ("headline", "subheadline", "about", "offers", "why", "steps", "faq")


def _site_content(c: dict) -> dict:
    from .routers.hub import SiteContent
    return SiteContent.model_validate({
        "headline": c["headline"][:120], "subheadline": c["subheadline"][:300], "about": c["about"][:1200], "cta": c["cta"][:40],
        "offers": [{"name": o["name"][:80], "description": o.get("description", "")[:300], "price": ""} for o in c["offers"]][:12],
        "why": [{"title": w["title"][:80], "text": w["text"][:300]} for w in c["why"]][:6],
        "steps": [{"title": s["title"][:80], "text": s["text"][:300]} for s in c["steps"]][:6],
        "faq": [{"q": f["q"][:160], "a": f["a"][:500]} for f in c["faq"]][:10]}).model_dump()


async def website(t: TCtx, c: dict, choices: dict) -> dict:
    from .routers.hub import ACCENTS, _slugify, _unique_slug
    content = _site_content(c)
    b = await _business(t.ws)
    site = await db().sites.find_one({"owner_id": t.ws})
    if not site:
        slug = await _unique_slug(_slugify(b["name"]), t.ws)
        sid = new_id()
        await db().sites.insert_one({"_id": sid, "owner_id": t.ws, "slug": slug, "status": "draft", "content": content, "generated_content": None,
                                     "accent": ACCENTS[0], "showcase": False, "views": 0, "created_at": now(), "updated_at": now(),
                                     "from_template": True})
        return {"summary": "Made your website as a draft. Fill the blanks, then publish it.", "undo": {"kind": "site_created", "id": sid, "content": content}}
    current = site.get("content") or {}
    changes = {f"content.{k}": content[k] for k in SITE_KEYS if _empty(current.get(k)) and not _empty(content.get(k))}
    if not changes:
        raise nothing("Your website")
    keys = [p.split(".", 1)[1] for p in changes]
    await db().site_versions.insert_one({"_id": new_id(), "site_id": site["_id"], "owner_id": t.ws, "reason": "template", "instruction": "Industry template",
                                         "changed": keys, "before": {k: current.get(k) for k in keys}, "after": {k: content[k] for k in keys}, "at": now()})
    rec = await set_fields("sites", site["_id"], site, changes, {"updated_at": now(), "updated_by": t.actor["_id"]})
    from .routers.sitemagnets import SECTION_NAMES
    return {"summary": "Filled " + ", ".join(SECTION_NAMES.get(k, k) for k in keys) + " on your website", "undo": rec}


async def undo_website(t: TCtx, rec: dict) -> None:
    if rec["kind"] != "site_created":
        return await undo_fields(rec)
    site = await db().sites.find_one({"_id": rec["id"]})
    if not site:
        return
    if site.get("status") != "draft" or site.get("content") != rec["content"]:
        raise HTTPException(409, "The website has been changed or published since, so Undo would lose that work. Edit it by hand instead.")
    await db().sites.delete_one({"_id": rec["id"]})


# ───────────────────────── 3. Brand kit ─────────────────────────
async def brand_kit(t: TCtx, c: dict, choices: dict) -> dict:
    from . import brand_kit as bk
    from .routers.brandkit import _write_voice
    want = {"core.one_line": c["one_line"], "marketing.tagline": c["tagline"], "sales.whatsapp_intro": c["whatsapp_intro"],
            "voice.tone": c["tone"], "voice.dos": c["dos"], "voice.donts": c["donts"],
            "core.positioning.who": c["who"], "core.positioning.what": c["what"]}
    kit = await db().brand_kits.find_one({"_id": t.ws}) or {}
    if not kit.get("messages"):
        raw: dict = {}
        for p, v in want.items():
            node = raw
            parts = p.split(".")
            for x in parts[:-1]:
                node = node.setdefault(x, {})
            node[parts[-1]] = v
        messages = bk.shape_messages(raw)
        b = await _business(t.ws)
        site = await db().sites.find_one({"owner_id": t.ws}, {"accent": 1})
        design = kit.get("design") or bk.default_design(b.get("name", ""), (site or {}).get("accent"))
        await db().brand_kits.update_one({"_id": t.ws}, {"$set": {"messages": messages, "design": design, "edited_paths": sorted(want),
                                                                  "updated_at": now(), "from_template": True}}, upsert=True)
        await _write_voice(t.ws, messages)
        return {"summary": "Wrote your brand kit's core message, tagline and tone of voice", "undo": {"kind": "kit_created", "messages": messages}}
    msgs = kit["messages"]
    changes = {f"messages.{p}": v for p, v in want.items() if _empty(get_path(msgs, p))}
    if not changes:
        raise nothing("Your brand kit")
    rec = await set_fields("brand_kits", t.ws, kit, changes, {"updated_at": now()})
    await db().brand_kits.update_one({"_id": t.ws}, {"$addToSet": {"edited_paths": {"$each": [p.split(".", 1)[1] for p in changes]}}})
    await _write_voice(t.ws, (await db().brand_kits.find_one({"_id": t.ws}))["messages"])
    return {"summary": f"Filled {len(changes)} empty items in your brand kit", "undo": rec}


async def undo_brand_kit(t: TCtx, rec: dict) -> None:
    if rec["kind"] != "kit_created":
        await undo_fields(rec)
    else:
        kit = await db().brand_kits.find_one({"_id": t.ws}) or {}
        if kit.get("messages") != rec["messages"]:
            raise HTTPException(409, "The brand kit has been changed since, so Undo would lose that work. Edit it by hand instead.")
        await db().brand_kits.update_one({"_id": t.ws}, {"$unset": {"messages": "", "edited_paths": "", "from_template": ""}})
    from .routers.brandkit import _write_voice
    kit = await db().brand_kits.find_one({"_id": t.ws}) or {}
    await _write_voice(t.ws, kit.get("messages") or {})


# ───────────────────────── 4. SOP Writer ─────────────────────────
async def sops(t: TCtx, c: dict, choices: dict) -> dict:
    from .routers.sopset import FUNCTIONS, _key
    m = await db().sop_maps.find_one({"_id": t.ws}) or {}
    have = {p["key"] for p in m.get("processes") or []} | {p["title"].strip().lower() for p in m.get("processes") or []}
    add = []
    for p in c["processes"]:
        fn = p["function"] if p["function"] in FUNCTIONS else "Operations/Delivery"
        key = _key(fn, p["title"])
        if key in have or p["title"].strip().lower() in have or len((m.get("processes") or [])) + len(add) >= 40:
            continue
        have.add(key)
        add.append({"key": key, "function": fn, "title": p["title"][:120], "why": p.get("why", "")[:200], "selected": True, "sop_id": None, "status": None})
    if not add:
        raise nothing("Your SOP list")
    await db().sop_maps.update_one({"_id": t.ws}, {"$push": {"processes": {"$each": add}}, "$setOnInsert": {"edited": True}}, upsert=True)
    from .routers.sopset import write_for_template
    if await write_for_template(t.ws, t.actor["_id"], add):
        summary = (f"Added {len(add)} processes to the SOP list and is writing each SOP in full now: the steps, a checklist, the words to "
                   "use and when to escalate. They show up in the SOP Library over the next few minutes.")
    else:
        summary = f"Added {len(add)} processes to the SOP list. Another set of SOPs is being written right now, so write these in the SOP Library."
    return {"summary": summary, "undo": {"kind": "sops", "keys": [a["key"] for a in add]}}


async def undo_sops(t: TCtx, rec: dict) -> None:
    """Takes out the processes the template added and the SOPs it wrote for them. An SOP edited since is kept, with its process."""
    m = await db().sop_maps.find_one({"_id": t.ws}) or {}
    if (m.get("batch") or {}).get("running") and (m.get("batch") or {}).get("template"):
        raise HTTPException(409, "The template's SOPs are still being written. Undo in a few minutes, once they're done.")
    keep = []
    for p in m.get("processes") or []:
        if p["key"] not in rec["keys"] or not p.get("sop_id"):
            continue
        doc = await db().kits.find_one({"_id": p["sop_id"], "ws": t.ws, "kind": "sop"})
        if doc and doc.get("from_template") and not doc.get("updated_by"):     # nobody has edited it since
            await db().kits.delete_one({"_id": doc["_id"]})
        elif doc:
            keep.append(p["key"])
    await db().sop_maps.update_one({"_id": t.ws}, {"$pull": {"processes": {"key": {"$in": [k for k in rec["keys"] if k not in keep]}}}})


# ───────────────────────── 5. Pipeline ─────────────────────────
async def pipeline(t: TCtx, c: dict, choices: dict) -> dict:
    from . import crm
    from .routers.crm import _save_pipeline
    if await crm.pipeline_of(t.ws):
        raise HTTPException(400, "You already have your own pipeline stages, so the template didn't change them. "
                                 "You can copy stage names from the preview into Edit stages.")
    built = {"stages": [{"name": s["name"][:40], "ff": s["ff"], "hint": s.get("hint", "")[:120]} for s in c["stages"]][:10],
             "lost_reasons": [r[:80] for r in c["lost_reasons"]][:10]}
    doc = await _save_pipeline(t.ws, {}, built, t.actor["_id"], "template")
    return {"summary": f"Set up your pipeline with {len(doc['stages'])} stages", "undo": {"kind": "pipeline", "updated_at": doc["updated_at"]}}


async def undo_pipeline(t: TCtx, rec: dict) -> None:
    from . import crm
    p = await crm.pipeline_of(t.ws)
    if not p:
        return
    if p.get("updated_at") != rec["updated_at"]:
        raise HTTPException(409, "Your pipeline stages have been changed since, so Undo would lose that work. Edit the stages by hand instead.")
    await db().pipelines.delete_one({"_id": t.ws})
    stages = crm.field_stages()
    async for lead in db().leads.find({"owner_id": t.ws, "status": {"$in": list(crm.OPEN)}}, {"stage": 1, "pstage": 1}).limit(20000):
        await db().leads.update_one({"_id": lead["_id"]}, {"$set": {"pstage": crm.pstage_of({**lead, "pstage": None}, stages)}})


# ───────────────────────── 6. Quotations & invoices ─────────────────────────
def clean_hsn(v: str) -> str:
    v = re.sub(r"\s+", "", str(v or ""))
    return v if re.fullmatch(r"\d{4,8}", v) else ""


async def invoicing(t: TCtx, c: dict, choices: dict) -> dict:
    qs = await db().quote_settings.find_one({"_id": t.ws}) or {}
    items = list(qs.get("saved_items") or [])
    have = {i["name"].strip().lower() for i in items}
    added = []
    for i in c["items"]:
        if i["name"].strip().lower() in have or len(items) + len(added) >= 60:
            continue
        added.append({"id": new_id()[:12], "name": i["name"][:160], "unit": (i.get("unit") or "nos")[:20], "hsn": clean_hsn(i.get("hsn")),
                      "gst": float(i.get("gst") or 18), "hsn_confirmed": False, "from_template": True})
    changes: dict = {}
    if _empty(qs.get("terms")) and c.get("terms"):
        changes["terms"] = c["terms"][:1500]
    if not added and not changes:
        raise nothing("Your saved items and quotation terms")
    rec = await set_fields("quote_settings", t.ws, qs, changes, upsert=True) if changes else None
    if added:
        await db().quote_settings.update_one({"_id": t.ws}, {"$push": {"saved_items": {"$each": added}}}, upsert=True)
    bits = ([f"{len(added)} saved items (check each HSN/SAC code before you use it)"] if added else []) + (["your quotation terms"] if changes else [])
    return {"summary": "Added " + " and ".join(bits), "undo": {"kind": "invoicing", "fields": rec, "item_ids": [a["id"] for a in added]}}


async def undo_invoicing(t: TCtx, rec: dict) -> None:
    if rec.get("fields"):
        await undo_fields(rec["fields"])
    if rec["item_ids"]:
        await db().quote_settings.update_one({"_id": t.ws}, {"$pull": {"saved_items": {"id": {"$in": rec["item_ids"]}, "hsn_confirmed": False}}})


# ───────────────────────── 7. Payment follow-ups ─────────────────────────
GREETINGS = ("hello", "dear", "namaste")


async def payment_reminders(t: TCtx, c: dict, choices: dict) -> dict:
    b = await _business(t.ws)
    changes: dict = {}
    if _empty(b.get("reminder_greeting")) and c["greeting"] in GREETINGS:
        changes["reminder_greeting"] = c["greeting"]
    if _empty(b.get("reminder_closing")):
        changes["reminder_closing"] = c["closing"][:200]
    if not changes:
        raise nothing("Your payment reminder wording")
    rec = await set_fields("businesses", b["_id"], b, changes)
    return {"summary": "Set the greeting and closing line of your payment reminders. If they were switched on, look at the samples and approve "
                       "them again.", "undo": rec}


# ───────────────────────── 8. Inquiries ─────────────────────────
async def inquiries(t: TCtx, c: dict, choices: dict) -> dict:
    b = await _business(t.ws)
    if not _empty(b.get("inquiry_questions")):
        raise nothing("Your inquiry questions")
    qs = [re.sub(r"\s+", " ", q).strip()[:160] for q in c["questions"] if q.strip()][:5]
    rec = await set_fields("businesses", b["_id"], b, {"inquiry_questions": qs})
    return {"summary": f"Added {len(qs)} questions the reply to a new inquiry asks when nothing matches your offers", "undo": rec}


# ───────────────────────── 9. Lead Response ─────────────────────────
async def lead_response(t: TCtx, c: dict, choices: dict) -> dict:
    st = await db().lead_response_settings.find_one({"_id": t.ws}) or {}
    if not _empty(st.get("what")):
        raise nothing("What people book in Lead Response")
    what = " ".join(c["what"].split())[:40]
    rec = await set_fields("lead_response_settings", t.ws, st, {"what": what}, upsert=True)
    return {"summary": f"Lead Response now offers “{what}”. It stays off until you switch it on.", "undo": rec}


# ───────────────────────── 10. Win-Back ─────────────────────────
async def win_back(t: TCtx, c: dict, choices: dict) -> dict:
    st = await db().winback_settings.find_one({"_id": t.ws}) or {}
    changes: dict = {}
    if st.get("days") is None and c["days"] in (45, 60, 90, 120):
        changes["days"] = c["days"]
    offer = choices.get("offer")
    if isinstance(offer, list):
        offer = offer[0] if offer else None
    if offer and offer in c["offer_choices"] and _empty(st.get("offer")):
        changes["offer"] = offer[:160]
    if not changes:
        raise nothing("Your Win-Back settings") if st.get("days") is not None else HTTPException(400, "Pick an offer first.")
    rec = await set_fields("winback_settings", t.ws, st, changes, upsert=True)
    return {"summary": "Set Win-Back's " + " and ".join({"days": "quiet-customer days", "offer": "offer"}[k] for k in changes)
                       + ". Win-Back stays off until you read the sample and switch it on.", "undo": rec}


# ───────────────────────── 11. Lead magnet ─────────────────────────
async def lead_magnet(t: TCtx, c: dict, choices: dict) -> dict:
    g = await db().lead_magnets.find_one({"_id": t.ws})
    if g and g.get("content"):
        raise nothing("Your lead magnet guide")
    content = {"title": c["title"][:140], "subtitle": c["subtitle"][:200], "promise": "", "intro": c["intro"][:800],
               "sections": [{"heading": s["heading"][:140], "text": s.get("text", "")[:800], "points": [p[:300] for p in s["points"]][:8]}
                            for s in c["sections"]][:10], "cta": c["cta"][:400]}
    await db().lead_magnets.update_one({"_id": t.ws}, {"$set": {"content": content, "inputs": {"from": "template"}, "updated_at": now()},
                                                       "$setOnInsert": {"published": False, "created_at": now()}}, upsert=True)
    return {"summary": "Wrote your lead magnet guide as a draft. Check it, then publish it.", "undo": {"kind": "magnet", "content": content}}


async def undo_lead_magnet(t: TCtx, rec: dict) -> None:
    g = await db().lead_magnets.find_one({"_id": t.ws}) or {}
    if g.get("content") != rec["content"] or g.get("published"):
        raise HTTPException(409, "The guide has been changed or published since, so Undo would lose that work. Edit it by hand instead.")
    await db().lead_magnets.delete_one({"_id": t.ws})


# ───────────────────────── 12. Social media ─────────────────────────
async def social(t: TCtx, c: dict, choices: dict) -> dict:
    from .routers.socialmedia import _insert
    posts = [{"template": "social_square", "fields": {"headline": p["headline"][:90], "body": p["body"][:220], "cta": "Message us"},
              "caption": f"{p['headline']}\n\n{p['body']}"} for p in c["posts"]][:12]
    if not posts:
        raise HTTPException(400, "There are no posts in this template.")
    docs = await _insert(t.ws, posts, "template", t.actor["_id"])
    return {"summary": f"Added {len(docs)} posts. Make their images when you're ready to post them.", "undo": {"kind": "posts", "ids": [d["_id"] for d in docs]}}


async def undo_social(t: TCtx, rec: dict) -> None:
    """Removes the template's posts that haven't been given an image or marked as posted since."""
    posted = {p["post_ref"].split(":", 1)[1] async for p in db().social_posts.find({"owner_id": t.ws, "post_ref": {"$in": [f"sm:{i}" for i in rec["ids"]]}},
                                                                                     {"post_ref": 1})}
    await db().sm_posts.delete_many({"_id": {"$in": [i for i in rec["ids"] if i not in posted]}, "owner_id": t.ws, "image_file_id": None})


# ───────────────────────── 13. Ways to get more leads ─────────────────────────
async def lead_ideas(t: TCtx, c: dict, choices: dict) -> dict:
    from .agents import rhythm
    from .routers.leadideas import CHANNELS
    month = rhythm.today_ist().strftime("%Y-%m")
    key = f"{t.ws}:{month}"
    if await db().lead_ideas.find_one({"_id": key}):
        raise nothing("This month's ideas")
    ideas = [{"channel": i["channel"], "title": i["title"][:120], "why": i["why"][:240], "first_step": i["first_step"][:240], "tried": False,
              "tried_at": None} for i in c["ideas"] if i["channel"] in CHANNELS][:7]
    await db().lead_ideas.insert_one({"_id": key, "owner_id": t.ws, "month": month, "business_type": "template", "ideas": ideas,
                                      "created_at": now(), "by": t.actor["_id"]})
    return {"summary": f"Added {len(ideas)} ideas for this month", "undo": {"kind": "ideas", "id": key}}


async def undo_lead_ideas(t: TCtx, rec: dict) -> None:
    d = await db().lead_ideas.find_one({"_id": rec["id"]})
    if d and any(x.get("tried") for x in d.get("ideas") or []):
        raise HTTPException(409, "You've ticked an idea as tried since, so Undo would lose that. Leave the ideas as they are.")
    await db().lead_ideas.delete_one({"_id": rec["id"]})


# ───────────────────────── 14. Find new customers ─────────────────────────
async def prospects(t: TCtx, c: dict, choices: dict) -> dict:
    from .prospecting import MAX_KINDS
    st = await db().prospect_settings.find_one({"_id": t.ws}) or {}
    if not _empty(st.get("kinds")):
        raise nothing("Who to look for")
    kinds = [re.sub(r"\s+", " ", k).strip()[:60] for k in c["kinds"] if k.strip()][:MAX_KINDS]
    rec = await set_fields("prospect_settings", t.ws, st, {"kinds": kinds, "kinds_by": "template"}, {"updated_at": now()}, upsert=True)
    return {"summary": f"Filled who to look for with {len(kinds)} kinds of business", "undo": rec}


# ───────────────────────── 15. Expenses ─────────────────────────
async def expenses(t: TCtx, c: dict, choices: dict) -> dict:
    from .routers.expenses import KINDS, _slug, categories_for
    s = await db().expense_settings.find_one({"_id": t.ws}) or {}
    changes: dict = {}
    kind = s.get("kind") if s.get("kind") in KINDS else None
    if not kind and c["kind"] in KINDS:
        changes["kind"] = kind = c["kind"]
    kind = kind or "other"
    custom = list(s.get("custom") or [])
    standard = {x["label"].lower() for x in categories_for(kind, custom)}
    added = []
    for label in c["categories"]:
        label = re.sub(r"\s+", " ", label).strip()[:40]
        if len(label) < 2 or label.lower() in standard:
            continue
        standard.add(label.lower())
        base = "c_" + (_slug(label) or new_id()[:6])
        k, n = base, 2
        while any(x["key"] == k for x in custom + added):
            k, n = f"{base}_{n}", n + 1
        added.append({"key": k, "label": label})
    if added:
        changes["custom"] = custom + added
    if not changes:
        raise nothing("Your expense categories")
    rec = await set_fields("expense_settings", t.ws, s, changes, {"updated_at": now(), "updated_by": t.actor["_id"]}, upsert=True)
    from .dashboard_cache import bust
    bust(t.ws)
    return {"summary": "Set up your expense categories" + (f" ({len(added)} added for your industry)" if added else ""), "undo": rec}


# ───────────────────────── 16. Compliance calendar ─────────────────────────
async def compliance(t: TCtx, c: dict, choices: dict) -> dict:
    from .config import settings
    from .routers.compliance import rules
    picked = choices.get("items") or {}
    if not isinstance(picked, dict) or not picked:
        raise HTTPException(400, "Tick the ones that apply to your business, and give the next due date for each.")
    by_key = {x["key"]: x for x in c["choices"]}
    table = {r["key"]: r for r in await rules()}
    docs = []
    for key, due in picked.items():
        x = by_key.get(key)
        if not x:
            continue
        try:
            d = date.fromisoformat(str(due))
        except ValueError:
            raise HTTPException(400, f"Give the next due date for “{x['title']}”.")
        if await db().compliance_items.find_one({"owner_id": t.ws, "title": x["title"]}):
            continue
        r = table.get(x.get("rule_key") or "") or {}
        docs.append({"_id": new_id(), "owner_id": t.ws, "rule_key": x.get("rule_key") if r else None, "title": x["title"][:120], "category": "licence",
                     "period": "", "due_date": d.isoformat(), "recurrence": x.get("recurrence") or "yearly",
                     "reminder_days": list(settings.compliance_reminder_days), "status": "upcoming", "doc_file_id": None,
                     "penalty_note": r.get("penalty_note", ""), "plain": r.get("plain", "") or x.get("why", ""), "authority": r.get("authority", ""),
                     "source_url": r.get("source_url", ""), "source": "owner", "from_template": True, "amount": None, "done_at": None,
                     "notes": "", "reminded": [], "created_by": t.actor["_id"], "created_at": now()})
    if not docs:
        raise HTTPException(400, "Those are already in your compliance calendar.")
    await db().compliance_items.insert_many(docs)
    return {"summary": f"Added {len(docs)} reminders to your compliance calendar", "undo": {"kind": "compliance", "ids": [d["_id"] for d in docs]}}


async def undo_compliance(t: TCtx, rec: dict) -> None:
    await db().compliance_items.delete_many({"_id": {"$in": rec["ids"]}, "owner_id": t.ws, "status": {"$ne": "done"}, "doc_file_id": None})


# ───────────────────────── 17. Call coach ─────────────────────────
async def call_coach(t: TCtx, c: dict, choices: dict) -> dict:
    b = await _business(t.ws)
    if not _empty(b.get("call_checklist")):
        raise nothing("Your call checklist")
    items = [re.sub(r"\s+", " ", x).strip()[:160] for x in c["checklist"] if x.strip()][:8]
    rec = await set_fields("businesses", b["_id"], b, {"call_checklist": items})
    return {"summary": f"Calls are now also checked against {len(items)} points for your industry", "undo": rec}


# ───────────────────────── 18. Key-person knowledge ─────────────────────────
async def key_person(t: TCtx, c: dict, choices: dict) -> dict:
    from . import keyperson as kp
    b = await _business(t.ws)
    if not _empty(b.get("keyperson_starter")):
        raise nothing("Your starter questions")
    qs = []
    for x in c["questions"]:
        q = kp.safe_question(kp._line(x["q"], 400))
        if q:
            qs.append({"section": kp._section(x["section"]), "q": q})
    rec = await set_fields("businesses", b["_id"], b, {"keyperson_starter": qs[:20]})
    return {"summary": f"Saved {len(qs[:20])} starter questions. Open a person and press “Use the industry questions” (no AI token).", "undo": rec}


# ───────────────────────── 19. Company Brain ─────────────────────────
async def company_brain(t: TCtx, c: dict, choices: dict) -> dict:
    from . import company_brain as cb
    if await db().brain_docs.find_one({"ws": t.ws, "from_template": True}):
        raise nothing("Your starter documents")
    texts = [("Starter FAQs — check every answer", "faq", "\n\n".join(f"Q: {f['q']}\nA: {f['a']}" for f in c["faqs"])),
             ("Starter policies — fill the blanks", "policy", "\n\n".join(f"{p['title']}\n{p['text']}" for p in c["policies"]))]
    if await db().brain_docs.count_documents({"ws": t.ws}) + len(texts) > cb.MAX_DOCS:
        raise HTTPException(400, f"The Company Brain holds up to {cb.MAX_DOCS} documents. Remove an old one first.")
    ids = []
    for title, kind, text in texts:
        doc = {"_id": new_id(), "ws": t.ws, "title": title, "kind": kind if kind in cb.KINDS else "other", "filename": "", "chars": len(text),
               "passages": 0, "by": t.actor["_id"], "created_at": now(), "draft": True, "text": text[:cb.MAX_CHARS], "from_template": True}
        await db().brain_docs.insert_one(doc)
        ids.append(doc["_id"])
    return {"summary": "Added starter FAQs and policies as drafts. The AI staff don't use them until you fill the blanks and mark each one checked.",
            "undo": {"kind": "brain", "ids": ids}}


async def undo_company_brain(t: TCtx, rec: dict) -> None:
    await db().brain_docs.delete_many({"_id": {"$in": rec["ids"]}, "ws": t.ws, "draft": True})


async def _undo_generic(t: TCtx, rec: dict) -> None:
    await undo_fields(rec)


Applier = Callable[[TCtx, dict, dict], Awaitable[dict]]
APPLY: dict[str, Applier] = {
    "knowledge": knowledge, "website": website, "brand_kit": brand_kit, "sops": sops, "pipeline": pipeline, "invoicing": invoicing,
    "payment_reminders": payment_reminders, "inquiries": inquiries, "lead_response": lead_response, "win_back": win_back,
    "lead_magnet": lead_magnet, "social": social, "lead_ideas": lead_ideas, "prospects": prospects, "expenses": expenses,
    "compliance": compliance, "call_coach": call_coach, "key_person": key_person, "company_brain": company_brain,
}
UNDO: dict[str, Callable[[TCtx, dict], Awaitable[None]]] = {
    **{k: _undo_generic for k in APPLY},
    "website": undo_website, "brand_kit": undo_brand_kit, "sops": undo_sops, "pipeline": undo_pipeline, "invoicing": undo_invoicing,
    "lead_magnet": undo_lead_magnet, "social": undo_social, "lead_ideas": undo_lead_ideas, "compliance": undo_compliance,
    "company_brain": undo_company_brain,
}
