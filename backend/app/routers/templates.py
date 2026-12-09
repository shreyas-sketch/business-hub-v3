"""
v2.5 industry templates, the owner's side, plus looking at a client's hub (coaches and admins), the saved quotation items
(HSN/SAC confirmed by the owner) and Company Brain drafts (checked by the owner).

    GET  /api/templates                      the Industry templates page (the owner's team: only their coach, notes and changes)
    PUT  /api/templates/industry             {industry, model}  a coach or admin looking at the hub (never the owner's team)
    GET  /api/templates/{feature}            one feature's card, with the preview
    POST /api/templates/{feature}/use        {choices}  fills only what is empty
    POST /api/templates/{feature}/undo
    POST /api/view/{client_id}               a coach or admin starts looking at a client's hub (cookie)
    POST /api/view/exit
    POST|PUT|DELETE /api/quotes/saved-items  saved quotation items; only the owner confirms an HSN/SAC code
    PUT  /api/brain-docs/{id}                edit a draft;  POST /api/brain-docs/{id}/checked  the owner marks it checked
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .. import backoffice as bo
from .. import templates_engine as te
from ..config import settings
from ..context import Ctx, feature, get_ctx
from ..db import db, now
from ..security import current_user
from ..services import new_id
from ..template_features import blanks_in, clean_hsn

router = APIRouter(prefix="/api")


def _level(ctx: Ctx) -> str:
    return ctx.viewer or ctx.role


def _may_use(ctx: Ctx) -> None:
    """Industry templates are for the OwnerDesk team and the owner's coach only (looking at the hub): never the owner or their team."""
    if not ctx.viewer:
        raise HTTPException(403, "Industry templates are set up by your coach or the OwnerDesk team.")


@router.get("/templates")
async def overview(ctx: Ctx = Depends(get_ctx)):
    return await te.overview(ctx.owner, ctx.role, ctx.viewer)


class PickIn(BaseModel):
    industry: str = Field(min_length=2, max_length=40)
    model: str | None = Field(default=None, max_length=20)


@router.put("/templates/industry")
async def pick(body: PickIn, ctx: Ctx = Depends(get_ctx)):
    _may_use(ctx)
    owner = await db().users.find_one({"_id": ctx.ws})
    if te.pick_of(owner).get("industry") and await db().template_uses.find_one({"ws": ctx.ws, "undone_at": None}):
        # templates are in use: a new industry switches them all (as Load on the coach's client page does)
        out = await te.switch(owner, ctx.user, _level(ctx), body.industry, body.model)
        text = "Set the industry to {} and switched the templates" if out["changed"] else "Set the industry to {}"
    else:
        await te.set_pick(ctx.ws, body.industry, body.model, ctx.user, _level(ctx))
        out, text = {"results": []}, "Set the industry to {}"
    ind = await te.industry(body.industry) or {}
    await bo.audit(ctx.user, ctx.viewer, ctx.ws, "industry", {"text": text.format(ind.get("label", body.industry))})
    owner = await db().users.find_one({"_id": ctx.ws})
    return {**(await te.overview(owner, ctx.role, ctx.viewer)), "results": out["results"]}


@router.get("/templates/{feature_key}")
async def one(feature_key: str, ctx: Ctx = Depends(get_ctx)):
    return await te.card(ctx.owner, ctx.role, ctx.viewer, feature_key)


class UseIn(BaseModel):
    choices: dict = Field(default_factory=dict)


@router.post("/templates/{feature_key}/use")
async def use(feature_key: str, body: UseIn, ctx: Ctx = Depends(get_ctx)):
    _may_use(ctx)
    return await te.use(ctx.owner, ctx.user, _level(ctx), feature_key, body.choices)


@router.post("/templates/{feature_key}/undo")
async def undo(feature_key: str, ctx: Ctx = Depends(get_ctx)):
    _may_use(ctx)
    return await te.undo(ctx.owner, ctx.user, _level(ctx), feature_key)


# ───────────────────────── looking at a client's hub ─────────────────────────
@router.post("/view/exit")
async def view_exit(response: Response):
    response.delete_cookie(bo.VIEW_COOKIE, path="/")
    return {"ok": True}


@router.post("/view/{client_id}")
async def view_start(client_id: str, response: Response, user: dict = Depends(current_user)):
    lvl = await bo.level(user)
    owner = await bo.can_see(user, lvl, client_id)
    if not owner:
        raise HTTPException(403, "You don't have access to this client.")
    response.set_cookie(bo.VIEW_COOKIE, client_id, httponly=True, samesite="lax", secure=settings.secure_cookies, path="/")
    await bo.audit(user, lvl, client_id, "opened", {"text": "Opened the hub"})
    return {"ok": True, "client_id": client_id}


# ───────────────────────── saved quotation items ─────────────────────────
class SavedItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(default="nos", max_length=20)
    hsn: str = Field(default="", max_length=12)
    gst: float = Field(default=18, ge=0, le=28)
    confirmed: bool | None = None       # the HSN/SAC code is right: the business owner only


async def _items(ws: str) -> list[dict]:
    return list((await db().quote_settings.find_one({"_id": ws}) or {}).get("saved_items") or [])


def _check_confirm(ctx: Ctx, body: SavedItemIn) -> None:
    if body.confirmed and (ctx.viewer or ctx.role != "owner"):
        raise HTTPException(403, "Only the business owner can confirm an HSN/SAC code.")
    if body.confirmed and not clean_hsn(body.hsn):
        raise HTTPException(400, "Type the HSN or SAC code (4 to 8 digits) before you confirm it.")


@router.get("/quotes/saved-items")
async def saved_items(ctx: Ctx = Depends(feature("quotations", "manager"))):
    return {"items": await _items(ctx.ws), "can_confirm": ctx.role == "owner" and not ctx.viewer}


@router.post("/quotes/saved-items")
async def add_saved_item(body: SavedItemIn, ctx: Ctx = Depends(feature("quotations", "manager"))):
    _check_confirm(ctx, body)
    items = await _items(ctx.ws)
    if len(items) >= 60:
        raise HTTPException(400, "You can keep up to 60 saved items. Remove one first.")
    if any(i["name"].strip().lower() == body.name.strip().lower() for i in items):
        raise HTTPException(400, "That item is already saved.")
    item = {"id": new_id()[:12], "name": body.name.strip(), "unit": body.unit.strip() or "nos", "hsn": clean_hsn(body.hsn), "gst": body.gst,
            "hsn_confirmed": bool(body.confirmed), "confirmed_by": ctx.actor if body.confirmed else None}
    await db().quote_settings.update_one({"_id": ctx.ws}, {"$push": {"saved_items": item}}, upsert=True)
    return await saved_items(ctx)


@router.put("/quotes/saved-items/{item_id}")
async def edit_saved_item(item_id: str, body: SavedItemIn, ctx: Ctx = Depends(feature("quotations", "manager"))):
    _check_confirm(ctx, body)
    items = await _items(ctx.ws)
    cur = next((i for i in items if i["id"] == item_id), None)
    if not cur:
        raise HTTPException(404, "Not found")
    hsn = clean_hsn(body.hsn)
    confirmed = bool(body.confirmed) if body.confirmed is not None else (cur.get("hsn_confirmed") and hsn == cur.get("hsn"))
    patch = {"saved_items.$.name": body.name.strip(), "saved_items.$.unit": body.unit.strip() or "nos", "saved_items.$.hsn": hsn,
             "saved_items.$.gst": body.gst, "saved_items.$.hsn_confirmed": bool(confirmed)}
    if body.confirmed:
        patch["saved_items.$.confirmed_by"] = ctx.actor
        patch["saved_items.$.confirmed_at"] = now()
    await db().quote_settings.update_one({"_id": ctx.ws, "saved_items.id": item_id}, {"$set": patch})
    return await saved_items(ctx)


@router.delete("/quotes/saved-items/{item_id}")
async def delete_saved_item(item_id: str, ctx: Ctx = Depends(feature("quotations", "manager"))):
    await db().quote_settings.update_one({"_id": ctx.ws}, {"$pull": {"saved_items": {"id": item_id}}})
    return await saved_items(ctx)


async def check_lines(ws: str, lines: list[dict], gst_mode: str) -> list[dict]:
    """Quotations and invoices: a line from a saved item carries its HSN/SAC code only once the owner confirmed it; on a GST
    quotation or invoice an unconfirmed code stops the save."""
    items = {i["id"]: i for i in await _items(ws)}
    for line in lines:
        sid = line.get("saved_item")
        line.pop("hsn", None)
        if not sid:
            line.pop("saved_item", None)
            continue        # the line keeps its saved item's id, so editing the quotation later keeps the code
        it = items.get(sid)
        if not it:
            continue
        if it.get("hsn_confirmed") and it.get("hsn"):
            line["hsn"] = it["hsn"]
        elif gst_mode != "none":
            raise HTTPException(400, f"Confirm the HSN/SAC code for “{it['name']}” in Saved items first. Only the business owner can confirm it.")
    return lines


# ───────────────────────── Company Brain drafts ─────────────────────────
class DraftIn(BaseModel):
    title: str = Field(default="", max_length=120)
    text: str = Field(min_length=20, max_length=200_000)


@router.put("/brain-docs/{doc_id}")
async def edit_draft(doc_id: str, body: DraftIn, ctx: Ctx = Depends(feature("company_brain", "manager"))):
    d = await db().brain_docs.find_one({"_id": doc_id, "ws": ctx.ws})
    if not d:
        raise HTTPException(404, "Not found")
    if not d.get("draft"):
        raise HTTPException(400, "Only a draft can be edited here. Remove the document and add it again to change it.")
    patch = {"text": body.text.strip(), "chars": len(body.text.strip()), "updated_at": now(), "updated_by": ctx.actor}
    if body.title.strip():
        patch["title"] = body.title.strip()
    await db().brain_docs.update_one({"_id": doc_id}, {"$set": patch})
    return {"ok": True, "blanks": sorted(set(blanks_in(body.text)))}


@router.post("/brain-docs/{doc_id}/checked")
async def mark_checked(doc_id: str, ctx: Ctx = Depends(feature("company_brain", "owner"))):
    """The owner read it and it's true: from now on the AI staff answer from it."""
    if ctx.viewer:
        raise HTTPException(403, "Only the business owner can mark a document as checked.")
    from .. import company_brain as cb
    d = await db().brain_docs.find_one({"_id": doc_id, "ws": ctx.ws})
    if not d or not d.get("draft"):
        raise HTTPException(404, "Not found")
    left = sorted(set(blanks_in(d.get("text", ""))))
    if left:
        raise HTTPException(400, f"Fill the blanks first: {', '.join(left[:3])}{' …' if len(left) > 3 else ''}")
    parts = cb.chunks(d["text"])
    if parts:
        await db().brain_chunks.insert_many([{"_id": new_id(), "ws": ctx.ws, "doc_id": doc_id, "n": i, "text": p, "words": sorted(cb.words(p))[:300]}
                                             for i, p in enumerate(parts)])
    await db().brain_docs.update_one({"_id": doc_id}, {"$set": {"draft": False, "passages": len(parts), "checked_by": ctx.actor, "checked_at": now()},
                                                      "$unset": {"text": ""}})
    return {"ok": True}

