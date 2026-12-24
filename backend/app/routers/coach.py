"""
v2.5 coaches and the template library.

Coach (or admin / super admin) — /api/coach:
    GET  /clients?q=&paid=&cohort=     my clients (admins: every owner), with setup progress at a glance; paid=no: only those
                                       who haven't paid for Membership, paid=yes: only members; cohort: one event batch
    GET  /clients/{id}/activity        what the client did in OwnerDesk, newest first
    GET  /clients/{id}/xray            the X-Ray call brief kept for this client (made when there's none, or it's a day old)
    POST /clients/{id}/xray            make a new X-Ray (the AI writes it again)
    GET  /clients/{id}/xray.pdf        the X-Ray as a PDF
    GET  /xrays.zip?paid=&cohort=&q=   the X-Ray PDFs of the clients in the list (at most 100), in one zip
    GET  /clients/{id}/signup-form[.pdf]   the client's sign-up answers (the PDF downloads)
    GET  /clients/{id}/blueprint       the Business Blueprint made from those answers (written when there's none, or the owner
                                       answered again): the editable fields, the coach's panel, whether it fits on 9 pages
    PUT  /clients/{id}/blueprint       {edits {path: text, or "" to go back to the written text}, coach_name, coach_phone}
    POST /clients/{id}/blueprint/regenerate  {discard_edits}   Claude writes it again (the coach's edits stay unless discarded)
    POST /clients/{id}/blueprint/approve | /sent                the states: draft → approved → sent
    GET  /clients/{id}/blueprint.pdf   the 9-page PDF
    GET  /find?q=                    a coach searching every business owner (only the last 4 phone digits until theirs)
    POST|DELETE /clients/{id}/add      a coach adds an owner to, or takes them off, their own client list
    GET  /clients/{id}                 one client: progress in numbers, their template page, my notes, the change log
    PUT  /clients/{id}/industry        {industry, model}
    POST /clients/{id}/go-ahead        {on}  opens (or closes) the client's industry templates
    POST /clients/{id}/load            {industry?, model?, replace?} "Load for them": sets the industry picked, (with replace)
                                       takes out the templates already used, then loads every ready template, filling only what's empty
    POST /clients/{id}/notes           {text}  a note the owner sees on their Industry templates page
    POST /suggestions                  {industry, feature, text}  a change to a template, for a super admin to approve

Admin — /api/admin (admins; changes to the library and to industries: super admins):
    GET|POST /coaches, DELETE /coaches/{id}, POST|DELETE /coaches/{id}/clients…, POST|DELETE /coaches/{id}/cohorts…
    GET  /owner-search?q=
    GET  /templates, /templates/waiting, /templates/usage, /templates/suggestions, /templates/{industry}?model=
    PUT|DELETE /templates/{industry}/{feature}?model=        super admin: edit a template's words, or go back to the written one
    POST /templates/{industry}/live    {live}                super admin
    PUT  /industries/{key}             {label, on, order}    super admin
    POST /templates/suggestions/{id}/done                     super admin
    GET  /changes?client=&by=           what coaches and admins changed in owners' hubs
"""
import asyncio
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import backoffice as bo
from .. import crm, plans
from .. import templates_engine as te
from ..db import db, now, public
from ..security import current_user, normalise_phone, rate_limit, require_admin, require_superadmin
from ..services import new_id

router = APIRouter(prefix="/api")


async def staff_user(user: dict = Depends(current_user)) -> dict:
    lvl = await bo.level(user)
    if not lvl:
        raise HTTPException(403, "Coaches only")
    user["_level"] = lvl
    return user


async def _client(user: dict, client_id: str) -> dict:
    owner = await bo.can_see(user, user["_level"], client_id)
    if not owner:
        raise HTTPException(404, "Client not found")
    return owner


# ───────────────────────── progress ─────────────────────────
async def summary(owner: dict) -> dict:
    from .. import knowledge
    ws = owner["_id"]
    b = await db().businesses.find_one({"owner_id": ws}) or {}
    site = await db().sites.find_one({"owner_id": ws}, {"status": 1}) or {}
    kh = (await knowledge.completeness_for(ws, b))["percent"] if b else 0
    pick = te.pick_of(owner)
    ind = await te.industry(pick["industry"]) if pick.get("industry") else None
    used = len(await db().template_uses.distinct("feature", {"ws": ws, "undone_at": None}))
    return {"id": ws, "name": owner.get("name", ""), "phone": owner["phone"], "business": b.get("name", ""), "city": b.get("city", ""),
            "what_you_do": b.get("industry", ""), "plan": plans.PLANS[plans.effective_plan(owner)]["name"], "cohort": owner.get("cohort"),
            "industry": ind["label"] if ind else None, "industry_key": pick.get("industry"), "model": pick.get("model"),
            "unlocked": bool(pick.get("unlocked")), "suggested": None if pick.get("industry") else await te.suggest(ws),
            "knowledge_percent": kh, "website": site.get("status") or "none", "templates_used": used,
            "signup_form": bool(await db().signup_forms.find_one({"_id": ws}, {"_id": 1})), "paid": plans.is_paid(owner),
            **(await _blueprint_line(ws)),
            "last_seen": owner["last_seen_at"].isoformat() if owner.get("last_seen_at") else None}


async def _blueprint_line(ws: str) -> dict:
    bp = await db().blueprints.find_one({"_id": ws}, {"state": 1, "fallback_fields": 1, "source": 1})
    return {"blueprint": bp.get("state") if bp else None,
            "blueprint_standard": bool(bp and bp.get("source") == "ai" and bp.get("fallback_fields"))}


async def progress(owner: dict) -> list[dict]:
    """What the client has done in their hub, in numbers (the coach can open the hub to see the details)."""
    ws = owner["_id"]
    week, month = now() - timedelta(days=7), now() - timedelta(days=30)
    b = await db().businesses.find_one({"owner_id": ws}) or {}
    site = await db().sites.find_one({"owner_id": ws}, {"status": 1}) or {}

    async def n(coll: str, q: dict) -> int:
        return await db()[coll].count_documents(q)
    rows = [
        ("Website", {"live": "Live", "draft": "Draft, not published"}.get(site.get("status"), "Not made yet")),
        ("Brand kit", "Written" if (await db().brand_kits.find_one({"_id": ws}, {"messages": 1}) or {}).get("messages") else "Not yet"),
        ("SOPs written", await n("kits", {"ws": ws, "kind": "sop"})),      # SOPs are kept under ws, not owner_id
        ("Pipeline", "Set up" if await db().pipelines.find_one({"_id": ws}, {"_id": 1}) else "Not set up"),
        ("Open deals", await n("leads", {"owner_id": ws, "status": {"$in": list(crm.OPEN)}})),
        ("Inquiries in the last 7 days", await n("leads", {"owner_id": ws, "created_at": {"$gte": week}})),
        ("Follow-ups drafted in the last 30 days", await n("approvals", {"ws": ws, "kind": "followup", "created_at": {"$gte": month}})),
        ("Quotations in the last 30 days", await n("quotes", {"ws": ws, "kind": "quote", "created_at": {"$gte": month}})),
        ("Money owed being tracked", await n("dues", {"ws": ws, "status": "due"})),
        ("Social posts this month", await n("sm_posts", {"owner_id": ws, "created_at": {"$gte": month}})),
        ("AI team actions in the last 7 days", await n("agent_log", {"ws": ws, "at": {"$gte": week}})),
        ("Offers in the Knowledge Hub", len(b.get("offers") or [])),
    ]
    return [{"label": k, "value": v} for k, v in rows]


async def _client_query(user: dict, q: str, cohort: str) -> dict:
    """The Mongo filter for this person's client list (admins: every owner), narrowed by a search and an event batch."""
    lvl = user["_level"]
    if bo.at_least(lvl, "admin"):
        filt: dict = {"team_of": None, "role": {"$ne": "admin"}}
        # coaches log in like owners; one without a business of their own isn't an owner's hub to list
        coach_phones = [c["phone"] async for c in db().coaches.find({"active": True}, {"phone": 1})]
        if coach_phones:
            coach_ids = [u["_id"] async for u in db().users.find({"phone": {"$in": coach_phones}, "team_of": None}, {"_id": 1})]
            with_biz = {b["owner_id"] async for b in db().businesses.find({"owner_id": {"$in": coach_ids}, "name": {"$nin": [None, ""]}}, {"owner_id": 1})}
            hide = [i for i in coach_ids if i not in with_biz]
            if hide:
                filt["_id"] = {"$nin": hide}
    else:
        coach = await bo.coach_for(user)
        filt = await bo.client_filter(coach)
    q = q.strip()
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        owners_by_biz = [b["owner_id"] async for b in db().businesses.find({"name": rx}, {"owner_id": 1}).limit(200)]
        digits = re.sub(r"\D", "", q)
        ors = [{"name": rx}, {"_id": {"$in": owners_by_biz}}] + ([{"phone": {"$regex": re.escape(digits)}}] if len(digits) >= 4 else [])
        filt = {"$and": [filt, {"$or": ors}]}
    cohort = cohort.strip().upper()
    if cohort:
        filt = {"$and": [filt, {"cohort": cohort}]}
    return filt


async def _client_list(user: dict, q: str, paid: str, cohort: str, limit: int) -> list[dict]:
    """Client user records, most recently seen first. Paid is worked out per owner (it has several sources), so the list
    reads on until it has `limit` that match."""
    want = {"yes": True, "no": False}.get(paid.strip().lower())
    out = []
    async for u in db().users.find(await _client_query(user, q, cohort)).sort("last_seen_at", -1).limit(5000):
        if want is None or plans.is_paid(u) == want:
            out.append(u)
            if len(out) >= limit:
                break
    return out


@router.get("/coach/clients")
async def clients(q: str = "", paid: str = "", cohort: str = "", user: dict = Depends(staff_user)):
    from .. import event_window as ew
    out = []
    for u in await _client_list(user, q, paid, cohort, 100):
        ck = await ew.checklist(u)       # the event's hands-on activities: how many done, and all six engines or not
        out.append({**await summary(u), "event": {"done": ck["done"], "total": ck["total"], "finished": ck["finished"]}})
    if bo.at_least(user["_level"], "admin"):
        cohorts = [c["code"] async for c in db().cohorts.find({}, {"code": 1}).sort("code", 1)]
    else:
        coach = await bo.coach_for(user)
        cohorts = sorted(set(await bo.coach_cohorts(coach["_id"]))) if coach else []
    return {"clients": out, "level": user["_level"], "cohorts": cohorts}


async def _board_owners(user: dict, cohort: str) -> tuple[list[dict], str]:
    """A coach: their own owners (one event batch if they pick it). An admin: everyone in an event batch, the latest event's
    unless they pick another."""
    from .. import event_window as ew
    cohort = cohort.strip().upper()
    if not bo.at_least(user["_level"], "admin"):
        return await _client_list(user, "", "", cohort, 500), cohort
    if not cohort:
        c = await db().cohorts.find_one({"workshop_date": {"$nin": [None, ""]}}, {"code": 1}, sort=[("workshop_date", -1)])
        cohort = c["code"] if c else ""
    return (await ew.attendees(cohort) if cohort else []), cohort


@router.get("/coach/board")
async def event_board(cohort: str = "", user: dict = Depends(staff_user)):
    """The event's live board: a tick for each step, the count for each step, the SIX list. The page reads it again every
    half minute."""
    from .. import event_board as eb
    owners, code = await _board_owners(user, cohort)
    return {**await eb.board(owners), "cohort": code}


@router.get("/coach/six.csv")
async def six_list(cohort: str = "", user: dict = Depends(staff_user)):
    """Everyone with all six builds done, for a spreadsheet."""
    from fastapi.responses import Response
    from .. import event_board as eb
    owners, code = await _board_owners(user, cohort)
    return Response(eb.six_csv(await eb.board(owners)).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="SIX-list{"-" + code if code else ""}.csv"', "Cache-Control": "private, no-store"})


async def _owner_search(q: str, limit: int = 30) -> list[dict]:
    """Business owners matching a name, business name or phone: never admins or team members."""
    q = q.strip()
    if len(q) < 2:
        return []
    rx = {"$regex": re.escape(q), "$options": "i"}
    by_biz = [b["owner_id"] async for b in db().businesses.find({"name": rx}, {"owner_id": 1}).limit(50)]
    digits = re.sub(r"\D", "", q)
    ors = [{"name": rx}, {"_id": {"$in": by_biz}}] + ([{"phone": {"$regex": re.escape(digits)}}] if len(digits) >= 4 else [])
    out = []
    async for u in db().users.find({"$or": ors, "team_of": None, "role": {"$ne": "admin"}}).limit(limit):
        b = await db().businesses.find_one({"owner_id": u["_id"]}, {"name": 1, "city": 1}) or {}
        out.append({"id": u["_id"], "name": u.get("name", ""), "phone": u["phone"], "business": b.get("name", ""), "city": b.get("city", ""),
                    "cohort": u.get("cohort")})
    return out


@router.get("/coach/find")
async def coach_find(q: str = "", user: dict = Depends(staff_user)):
    """A coach searching every business owner, to add one to their own list. Shows whether each is already theirs and who
    else coaches them; only the last 4 digits of the phone, until the owner is their client."""
    coach = await bo.coach_for(user)
    out = []
    for o in await _owner_search(q):
        owner = await db().users.find_one({"_id": o["id"]})
        coaches = await bo.coaches_of(owner)
        o["signup_form"] = bool(await db().signup_forms.find_one({"_id": o["id"]}, {"_id": 1}))
        mine = bool(coach) and any(c["_id"] == coach["_id"] for c in coaches)
        out.append({**o, "phone": o["phone"] if mine or bo.at_least(user["_level"], "admin") else "…" + o["phone"][-4:],
                    "mine": mine, "coaches": [c["name"] for c in coaches]})
    return {"owners": out, "can_add": bool(coach)}


@router.post("/coach/clients/{client_id}/add")
async def coach_add(client_id: str, user: dict = Depends(staff_user)):
    """A coach adds a business owner to their own client list."""
    coach = await bo.coach_for(user)
    if not coach:
        raise HTTPException(400, "Admins already see every owner. Only coaches keep a client list.")
    owner = await db().users.find_one({"_id": client_id})
    if not owner or owner.get("team_of") or owner.get("role") == "admin":
        raise HTTPException(404, "Client not found")
    if owner["_id"] == user["_id"]:
        raise HTTPException(400, "You can't be your own coach.")
    if not await bo.can_see(user, "coach", client_id):
        await db().coach_clients.insert_one({"_id": new_id(), "coach_id": coach["_id"], "owner_id": client_id, "cohort": None,
                                             "by": user["_id"], "at": now(), "self_added": True})
        await bo.audit(user, "coach", client_id, "coach_added_client", {"text": f"{coach['name']} became your coach"})
    return {"ok": True}


@router.delete("/coach/clients/{client_id}/add")
async def coach_remove(client_id: str, user: dict = Depends(staff_user)):
    """A coach takes an owner off their own list. A whole event batch assigned by the OwnerDesk team stays."""
    coach = await bo.coach_for(user)
    if not coach:
        raise HTTPException(400, "Only coaches keep a client list.")
    r = await db().coach_clients.delete_many({"coach_id": coach["_id"], "owner_id": client_id})
    if r.deleted_count:
        await bo.audit(user, "coach", client_id, "coach_removed_client", {"text": f"{coach['name']} is no longer your coach"})
    return {"ok": True, "still_yours": bool(await bo.can_see(user, "coach", client_id))}


@router.get("/coach/clients/{client_id}")
async def client(client_id: str, user: dict = Depends(staff_user)):
    owner = await _client(user, client_id)
    from .. import event_window as ew
    return {"client": await summary(owner), "progress": await progress(owner), "event": await ew.checklist(owner),
            "templates": await te.overview(owner, "owner", user["_level"]), "level": user["_level"]}


@router.get("/coach/clients/{client_id}/signup-form")
async def client_signup_form(client_id: str, user: dict = Depends(staff_user)):
    """The client's answers to the sign-up form, for their coach and the OwnerDesk team."""
    from . import signup_form as sf
    owner = await _client(user, client_id)
    d = await sf.answers_of(owner["_id"])
    return {"done": bool(d), "at": d["at"].isoformat() if d else None,
            "rows": [{"section": s, "question": q, "answer": a} for s, q, a in sf.rows((d or {}).get("answers") or {})] if d else []}


@router.get("/coach/clients/{client_id}/signup-form.pdf")
async def client_signup_form_pdf(client_id: str, user: dict = Depends(staff_user)):
    from fastapi.responses import Response
    from . import signup_form as sf
    owner = await _client(user, client_id)
    d = await sf.answers_of(owner["_id"])
    if not d:
        raise HTTPException(404, "This owner hasn't filled in the sign-up form yet.")
    b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1, "city": 1}) or {}
    data = sf.pdf(d["answers"], d.get("at"), b.get("name", ""), owner.get("name", ""), owner.get("phone", ""), b.get("city", ""))
    name = re.sub(r"[^A-Za-z0-9]+", "-", b.get("name") or owner.get("name") or "owner").strip("-")[:50] or "owner"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="Sign-up-form-{name}.pdf"'})


# ───────────────────────── the Business Blueprint ─────────────────────────
async def _blueprint_for(user: dict, client_id: str) -> tuple[dict, dict]:
    from .. import blueprint as bpm
    owner = await _client(user, client_id)
    try:
        bp = await bpm.ensure(owner["_id"], user)
    except bpm.NoForm:
        raise HTTPException(404, "This owner hasn't filled in the sign-up form yet, so there is no blueprint.")
    if not (bp.get("coach") or {}).get("name"):          # the coach's name and phone fill in from their profile
        c = await bo.coach_for(user)
        if c:
            bp["coach"] = {"name": c["name"], "phone": c["phone"], "coach_id": c["_id"]}
            await db().blueprints.update_one({"_id": bp["_id"]}, {"$set": {"coach": bp["coach"]}})
    return owner, bp


async def _blueprint_view(owner: dict, bp: dict) -> dict:
    from .. import blueprint as bpm, blueprint_pdf
    b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1}) or {}
    doc = bpm.document(bp, owner, b)
    _, pages = await asyncio.to_thread(blueprint_pdf.render, doc)
    out = bpm.view({**bp, "overflow": pages != blueprint_pdf.PAGES}, doc)
    out["pages"] = pages
    out["whatsapp"] = owner.get("phone", "")
    return out


@router.get("/coach/clients/{client_id}/blueprint")
async def client_blueprint(client_id: str, user: dict = Depends(staff_user)):
    owner, bp = await _blueprint_for(user, client_id)
    return await _blueprint_view(owner, bp)


class BlueprintEdit(BaseModel):
    edits: dict[str, str | None] = Field(default_factory=dict)
    coach_name: str | None = Field(default=None, max_length=80)
    coach_phone: str | None = Field(default=None, max_length=24)


@router.put("/coach/clients/{client_id}/blueprint")
async def edit_blueprint(client_id: str, body: BlueprintEdit, user: dict = Depends(staff_user)):
    """The coach's edits to the written fields (library items, statuses and the order are locked). "" goes back to the
    written text. An approved blueprint that is changed goes back to draft, to be approved again."""
    from .. import blueprint as bpm
    owner, bp = await _blueprint_for(user, client_id)
    edits = bpm.edits_of(bp)
    problems = {}
    for path, text in body.edits.items():
        text = " ".join((text or "").split())
        written = bpm._get(bp["generated"], path) if path in bpm.EDITABLE else None
        if path in bpm.EDITABLE and (not text or text == written):
            edits.pop(path, None)
            continue
        bad = bpm.edit_problems(path, text)
        if bad:
            problems[path] = bad
        else:
            edits[path] = text
    if problems:
        path, bad = next(iter(problems.items()))
        raise HTTPException(400, {"code": "edit", "path": path, "problems": problems, "message": f"{bpm.label_of(path)} {bad[0]}."})
    patch = {"coach_edits": [{"path": k, "text": v} for k, v in edits.items()]}
    coach = dict(bp.get("coach") or {})
    if body.coach_name is not None:
        coach["name"] = " ".join(body.coach_name.split())
    if body.coach_phone is not None:
        coach["phone"] = body.coach_phone.strip()
    patch["coach"] = coach
    changed = patch["coach_edits"] != (bp.get("coach_edits") or []) or coach != (bp.get("coach") or {})
    if changed and bp.get("state") == "approved":
        patch.update(state="draft", approved_at=None, approved_by=None)
    await db().blueprints.update_one({"_id": bp["_id"]}, {"$set": patch})
    if changed:
        await bo.audit(user, user["_level"], owner["_id"], "blueprint_edit", {"text": "Edited the Business Blueprint"})
    return await _blueprint_view(owner, {**bp, **patch})


class RegenIn(BaseModel):
    discard_edits: bool = False


@router.post("/coach/clients/{client_id}/blueprint/regenerate")
async def regenerate_blueprint(client_id: str, body: RegenIn | None = None, user: dict = Depends(staff_user)):
    from .. import blueprint as bpm
    owner = await _client(user, client_id)
    await rate_limit(f"blueprint:{user['_id']}", 40, 3600, "That's a lot of new blueprints in an hour. Try again a little later.")
    try:
        bp = await bpm.generate(owner["_id"], user, discard_edits=bool(body and body.discard_edits))
    except bpm.NoForm:
        raise HTTPException(404, "This owner hasn't filled in the sign-up form yet, so there is no blueprint.")
    await bo.audit(user, user["_level"], owner["_id"], "blueprint_regenerate", {"text": "Wrote the Business Blueprint again"})
    return await _blueprint_view(owner, bp)


async def _set_state(user: dict, client_id: str, state: str) -> dict:
    owner, bp = await _blueprint_for(user, client_id)
    if state == "sent" and bp.get("state") == "draft":
        raise HTTPException(400, "Approve the blueprint before you mark it as sent.")
    stamp = {"approved": {"approved_at": now(), "approved_by": user["_id"]}, "sent": {"sent_at": now(), "sent_by": user["_id"]}}[state]
    await db().blueprints.update_one({"_id": bp["_id"]}, {"$set": {"state": state, **stamp}})
    await bo.audit(user, user["_level"], owner["_id"], f"blueprint_{state}",
                   {"text": {"approved": "Approved the Business Blueprint", "sent": "Sent the Business Blueprint"}[state]})
    return await _blueprint_view(owner, {**bp, "state": state, **stamp})


@router.post("/coach/clients/{client_id}/blueprint/approve")
async def approve_blueprint(client_id: str, user: dict = Depends(staff_user)):
    return await _set_state(user, client_id, "approved")


@router.post("/coach/clients/{client_id}/blueprint/sent")
async def sent_blueprint(client_id: str, user: dict = Depends(staff_user)):
    return await _set_state(user, client_id, "sent")


@router.get("/coach/clients/{client_id}/blueprint.pdf")
async def blueprint_pdf_file(client_id: str, inline: bool = False, user: dict = Depends(staff_user)):
    """The 9-page PDF; inline=1 shows it in the page (the coach's preview), otherwise it downloads."""
    from fastapi.responses import Response
    from .. import blueprint as bpm, blueprint_pdf
    owner, bp = await _blueprint_for(user, client_id)
    b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1}) or {}
    doc = bpm.document(bp, owner, b)
    data, _ = await asyncio.to_thread(blueprint_pdf.render, doc)
    name = doc["filename"].replace('"', "")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{name}"', "Cache-Control": "no-store"})


# ───────────────────────── activity and the X-Ray ─────────────────────────
@router.get("/coach/clients/{client_id}/activity")
async def client_activity(client_id: str, user: dict = Depends(staff_user)):
    from .. import xray
    owner = await _client(user, client_id)
    return {"activity": await xray.activity(owner)}


@router.get("/coach/clients/{client_id}/xray")
async def client_xray(client_id: str, user: dict = Depends(staff_user)):
    from .. import xray
    owner = await _client(user, client_id)
    return xray.view(await xray.latest(owner, user))


@router.post("/coach/clients/{client_id}/xray")
async def client_xray_new(client_id: str, user: dict = Depends(staff_user)):
    from .. import xray
    owner = await _client(user, client_id)
    await rate_limit(f"xray:{user['_id']}", 60, 3600, "That's a lot of new X-Rays in an hour. Try again a little later.")
    return xray.view(await xray.latest(owner, user, fresh=True))


@router.get("/coach/clients/{client_id}/xray.pdf")
async def client_xray_pdf(client_id: str, user: dict = Depends(staff_user)):
    from fastapi.responses import Response
    from .. import xray
    owner = await _client(user, client_id)
    doc = await xray.latest(owner, user)
    return Response(xray.pdf(doc["facts"], doc), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{xray.filename(doc["facts"])}"'})


@router.get("/coach/xrays.zip")
async def xrays_zip(q: str = "", paid: str = "", cohort: str = "", event: str = "", user: dict = Depends(staff_user)):
    """The X-Rays of the clients in the list as it's filtered (at most 100), in one zip. `event`: all (did every event
    activity), engines (finished all six engines) or not (missed one), as the list filters it."""
    from fastapi.responses import Response
    from .. import event_window as ew, xray
    await rate_limit(f"xray-zip:{user['_id']}", 10, 3600, "Too many batch downloads in an hour. Try again a little later.")
    owners = await _client_list(user, q, paid, cohort, xray.ZIP_MAX)
    if event in ("all", "engines", "not"):
        keep = []
        for o in owners:
            ck = await ew.checklist(o)
            full = ck["done"] == ck["total"]
            if (event == "all" and full) or (event == "engines" and ck["finished"]) or (event == "not" and not full):
                keep.append(o)
        owners = keep
    if not owners:
        raise HTTPException(404, "No client matches this list.")
    docs = await xray.many(owners, user)
    data = xray.zip_of([(xray.filename(d["facts"]), xray.pdf(d["facts"], d)) for d in docs])
    tag = "-".join(x for x in (cohort.strip().upper(), {"no": "not-paid", "yes": "paid"}.get(paid.strip().lower(), ""),
                               {"all": "every-activity", "engines": "six-engines", "not": "missed-one"}.get(event, "")) if x) or "clients"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="X-Rays-{tag}.zip"'})


class PickIn(BaseModel):
    industry: str = Field(min_length=2, max_length=40)
    model: str | None = Field(default=None, max_length=20)


@router.put("/coach/clients/{client_id}/industry")
async def set_industry(client_id: str, body: PickIn, user: dict = Depends(staff_user)):
    owner = await _client(user, client_id)
    await te.set_pick(owner["_id"], body.industry, body.model, user, user["_level"])
    ind = await te.industry(body.industry)
    await bo.audit(user, user["_level"], owner["_id"], "industry", {"text": f"Set the industry to {ind['label']}"})
    return await client(client_id, user)


class OnIn(BaseModel):
    on: bool = True


@router.post("/coach/clients/{client_id}/go-ahead")
async def go_ahead(client_id: str, body: OnIn, user: dict = Depends(staff_user)):
    owner = await _client(user, client_id)
    await te.set_go_ahead(owner["_id"], body.on, user, user["_level"])
    await bo.audit(user, user["_level"], owner["_id"], "go_ahead", {"text": "Gave the go-ahead for the templates" if body.on else "Closed the templates"})
    return await client(client_id, user)


class LoadIn(BaseModel):
    industry: str | None = Field(default=None, min_length=2, max_length=40)
    model: str | None = Field(default=None, max_length=20)
    replace: bool = False      # take out the templates already used (e.g. another industry's) before loading


@router.post("/coach/clients/{client_id}/load")
async def load(client_id: str, body: LoadIn | None = None, user: dict = Depends(staff_user)):
    """Load the templates of the industry the coach picks (or the one already set). With replace, the templates already used are
    taken out first, so the client's hub switches to the new industry's."""
    body = body or LoadIn()
    owner = await _client(user, client_id)
    out = await te.switch(owner, user, user["_level"], body.industry, body.model, body.replace)
    if out["changed"]:
        ind = await te.industry(body.industry)
        await bo.audit(user, user["_level"], owner["_id"], "industry", {"text": f"Set the industry to {ind['label']} and switched the templates"})
    return {"results": out["results"], **(await client(client_id, user))}


class NoteIn(BaseModel):
    text: str = Field(min_length=2, max_length=1000)


@router.post("/coach/clients/{client_id}/notes")
async def note(client_id: str, body: NoteIn, user: dict = Depends(staff_user)):
    owner = await _client(user, client_id)
    await db().coach_notes.insert_one({"_id": new_id(), "ws": owner["_id"], "by": user["_id"], "by_name": user.get("name", ""), "text": body.text.strip(), "at": now()})
    await bo.audit(user, user["_level"], owner["_id"], "note", {"text": "Left a note"})
    return await client(client_id, user)


class SuggestIn(BaseModel):
    industry: str = Field(min_length=2, max_length=40)
    feature: str = Field(min_length=2, max_length=40)
    text: str = Field(min_length=5, max_length=2000)


@router.post("/coach/suggestions")
async def suggest(body: SuggestIn, user: dict = Depends(staff_user)):
    if not await te.industry(body.industry) or body.feature not in te.BY_KEY:
        raise HTTPException(400, "Pick the industry and the feature.")
    await db().template_suggestions.insert_one({"_id": new_id(), "industry": body.industry, "feature": body.feature, "text": body.text.strip(),
                                                "by": user["_id"], "by_name": user.get("name", ""), "at": now(), "status": "open"})
    return {"ok": True}


# ═════════════════════════ admin: coaches ═════════════════════════
class CoachIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=6, max_length=24)


async def _coach_view(c: dict) -> dict:
    direct = await db().coach_clients.count_documents({"coach_id": c["_id"], "owner_id": {"$ne": None}})
    cohorts = await bo.coach_cohorts(c["_id"])
    total = await db().users.count_documents(await bo.client_filter(c))
    return {"id": c["_id"], "name": c["name"], "phone": c["phone"], "active": c.get("active", False), "clients": total, "direct": direct,
            "cohorts": cohorts, "added_at": c["at"].isoformat() if c.get("at") else None}


@router.get("/admin/coaches", dependencies=[Depends(require_admin)])
async def list_coaches():
    return {"coaches": [await _coach_view(c) async for c in db().coaches.find({"active": True}).sort("name", 1)],
            "cohorts": [c["code"] async for c in db().cohorts.find({}, {"code": 1}).sort("code", 1)]}


@router.post("/admin/coaches")
async def add_coach(body: CoachIn, admin: dict = Depends(require_admin)):
    phone = normalise_phone(body.phone)
    if bo.is_admin_phone(phone):
        raise HTTPException(400, "That number is an admin already.")
    if await db().coaches.find_one({"phone": phone, "active": True}):
        raise HTTPException(400, "That number is a coach already.")
    u = await db().users.find_one({"phone": phone})
    if u and u.get("team_of"):
        raise HTTPException(400, "That number is in a business owner's team. Use another number for the coach.")
    doc = {"_id": new_id(), "phone": phone, "name": body.name.strip(), "active": True, "added_by": admin["_id"], "at": now()}
    await db().coaches.insert_one(doc)
    if u:
        await db().users.update_one({"_id": u["_id"]}, {"$set": {"role": "coach"}})
    await bo.audit(admin, await bo.level(admin), None, "coach_added", {"text": f"Added coach {doc['name']}", "coach": doc["_id"]})
    return await list_coaches()


@router.delete("/admin/coaches/{coach_id}")
async def remove_coach(coach_id: str, admin: dict = Depends(require_admin)):
    c = await db().coaches.find_one({"_id": coach_id, "active": True})
    if not c:
        raise HTTPException(404, "Not found")
    await db().coaches.update_one({"_id": coach_id}, {"$set": {"active": False, "removed_at": now(), "removed_by": admin["_id"]}})
    await db().users.update_one({"phone": c["phone"], "role": "coach"}, {"$set": {"role": "owner"}})
    await bo.audit(admin, await bo.level(admin), None, "coach_removed", {"text": f"Removed coach {c['name']}", "coach": coach_id})
    return await list_coaches()


class AssignIn(BaseModel):
    owner_ids: list[str] = Field(default_factory=list, max_length=200)


@router.post("/admin/coaches/{coach_id}/clients")
async def assign(coach_id: str, body: AssignIn, admin: dict = Depends(require_admin)):
    if not await db().coaches.find_one({"_id": coach_id, "active": True}):
        raise HTTPException(404, "Not found")
    n = 0
    for oid in dict.fromkeys(body.owner_ids):
        u = await db().users.find_one({"_id": oid})
        if not u or u.get("team_of") or u.get("role") == "admin":
            continue
        if not await db().coach_clients.find_one({"coach_id": coach_id, "owner_id": oid}):
            await db().coach_clients.insert_one({"_id": new_id(), "coach_id": coach_id, "owner_id": oid, "cohort": None, "by": admin["_id"], "at": now()})
            n += 1
    return {"added": n, **(await list_coaches())}


@router.delete("/admin/coaches/{coach_id}/clients/{owner_id}")
async def unassign(coach_id: str, owner_id: str, admin: dict = Depends(require_admin)):
    await db().coach_clients.delete_many({"coach_id": coach_id, "owner_id": owner_id})
    return await list_coaches()


class CohortIn(BaseModel):
    cohort: str = Field(min_length=3, max_length=40)


@router.post("/admin/coaches/{coach_id}/cohorts")
async def assign_cohort(coach_id: str, body: CohortIn, admin: dict = Depends(require_admin)):
    if not await db().coaches.find_one({"_id": coach_id, "active": True}):
        raise HTTPException(404, "Not found")
    code = body.cohort.strip().upper()
    if not await db().cohorts.find_one({"code": code}):
        raise HTTPException(400, "There's no event batch (cohort) with that code.")
    if not await db().coach_clients.find_one({"coach_id": coach_id, "cohort": code}):
        await db().coach_clients.insert_one({"_id": new_id(), "coach_id": coach_id, "owner_id": None, "cohort": code, "by": admin["_id"], "at": now()})
    return await list_coaches()


@router.delete("/admin/coaches/{coach_id}/cohorts/{cohort}")
async def unassign_cohort(coach_id: str, cohort: str, admin: dict = Depends(require_admin)):
    await db().coach_clients.delete_many({"coach_id": coach_id, "cohort": cohort.upper()})
    return await list_coaches()


@router.get("/admin/coaches/{coach_id}/clients", dependencies=[Depends(require_admin)])
async def coach_clients(coach_id: str):
    c = await db().coaches.find_one({"_id": coach_id})
    if not c:
        raise HTTPException(404, "Not found")
    direct = {x["owner_id"] async for x in db().coach_clients.find({"coach_id": coach_id, "owner_id": {"$ne": None}})}
    out = []
    async for u in db().users.find(await bo.client_filter(c)).limit(500):
        s = await summary(u)
        s["direct"] = u["_id"] in direct
        out.append(s)
    return {"coach": await _coach_view(c), "clients": out}


# Not /admin/owners/find: admin.py's /admin/owners/{user_id} is registered first and would take "find" as an owner id (404).
@router.get("/admin/owner-search", dependencies=[Depends(require_admin)])
async def find_owners(q: str = ""):
    owners = await _owner_search(q)
    done = {d["_id"] async for d in db().signup_forms.find({"_id": {"$in": [o["id"] for o in owners]}}, {"_id": 1})}
    return {"owners": [{**o, "signup_form": o["id"] in done} for o in owners]}


# ═════════════════════════ admin: the template library ═════════════════════════
@router.get("/admin/templates")
async def library(admin: dict = Depends(require_admin)):
    return {"industries": await te.library(), "waiting": len(await te.waiting()), "suggestions_open": await db().template_suggestions.count_documents({"status": "open"}),
            "can_edit": bo.is_superadmin_phone(admin["phone"]), "features": [{"key": f.key, "label": f.label, "phase": f.phase} for f in te.FEATURES]}


@router.get("/admin/templates/waiting", dependencies=[Depends(require_admin)])
async def waiting():
    return {"owners": await te.waiting()}


@router.get("/admin/templates/usage", dependencies=[Depends(require_admin)])
async def usage():
    return {"rows": await te.usage()}


@router.get("/admin/templates/suggestions", dependencies=[Depends(require_admin)])
async def suggestions():
    labels = {i["key"]: i["label"] for i in await te.industries(True)}
    rows = await te.suggestions()
    for r in rows:
        r["industry_label"] = labels.get(r["industry"], r["industry"])
        r["feature_label"] = te.BY_KEY[r["feature"]].label if r["feature"] in te.BY_KEY else r["feature"]
    return {"suggestions": rows}


@router.post("/admin/templates/suggestions/{sid}/done")
async def suggestion_done(sid: str, admin: dict = Depends(require_superadmin)):
    await db().template_suggestions.update_one({"_id": sid}, {"$set": {"status": "done", "done_by": admin["_id"], "done_at": now()}})
    return await suggestions()


@router.get("/admin/templates/{industry_key}")
async def preview(industry_key: str, model: str | None = None, admin: dict = Depends(require_admin)):
    out = await te.preview_all(industry_key, model)
    out["can_edit"] = bo.is_superadmin_phone(admin["phone"])
    return out


class EditIn(BaseModel):
    content: dict


@router.put("/admin/templates/{industry_key}/{feature_key}")
async def edit(industry_key: str, feature_key: str, body: EditIn, model: str | None = None, admin: dict = Depends(require_superadmin)):
    out = await te.save_edit(industry_key, model, feature_key, body.content, admin)
    await bo.audit(admin, "superadmin", None, "template_edit", {"text": f"Edited {feature_key} for {industry_key}", "industry": industry_key, "feature": feature_key})
    return {**out, "can_edit": True}


@router.delete("/admin/templates/{industry_key}/{feature_key}")
async def reset(industry_key: str, feature_key: str, model: str | None = None, admin: dict = Depends(require_superadmin)):
    await db().template_edits.delete_one({"_id": f"{industry_key}:{feature_key}:{model or '*'}"})
    return {**(await te.preview_all(industry_key, model)), "can_edit": True}


class LiveIn(BaseModel):
    on: bool = True
    reviewed_by: str = Field(default="", max_length=80)     # special industries: who checked the law or trade rules


@router.post("/admin/templates/{industry_key}/live")
async def live(industry_key: str, body: LiveIn, admin: dict = Depends(require_superadmin)):
    out = await te.set_live(industry_key, body.on, admin, body.reviewed_by.strip())
    await bo.audit(admin, "superadmin", None, "template_live", {"text": f"{'Made live' if body.on else 'Back to draft'}: {industry_key}", "industry": industry_key})
    return {**out, "can_edit": True}


class IndustryPatch(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=60)
    on: bool | None = None
    order: int | None = Field(default=None, ge=0, le=999)


@router.put("/admin/industries/{key}")
async def patch_industry(key: str, body: IndustryPatch, admin: dict = Depends(require_superadmin)):
    if not await te.industry(key):
        raise HTTPException(404, "Not found")
    patch = body.model_dump(exclude_none=True)
    if patch:
        await db().industries.update_one({"_id": key}, {"$set": {**patch, "by": admin["_id"], "at": now()}}, upsert=True)
    return {"industries": await te.library()}


@router.get("/admin/changes", dependencies=[Depends(require_admin)])   # not /admin/audit: that is the Engine Audit (v2.3)
async def audit_log(client: str | None = None, by: str | None = None):
    q: dict = {}
    if client:
        q["client"] = client
    if by:
        q["by"] = by
    return {"rows": [public(a) async for a in db().audit_log.find(q).sort("at", -1).limit(300)]}
