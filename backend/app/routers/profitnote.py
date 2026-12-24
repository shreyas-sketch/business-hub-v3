"""
Monday profit note (Data → Monday profit note). The numbers and the words are in app/profit_note.py. Owner only.

GET   /api/profit-note          the setup, and last week's note once it's set up
PUT   /api/profit-note/setup    {spend_per_100, monthly_costs, lang}
PUT   /api/profit-note/sales    {week: "<Monday>", sales: ₹ or null} — null goes back to the sales in the hub
POST  /api/profit-note/done     {done: bool} — the week's one job, ticked off
PATCH /api/profit-note/switch   {on: bool} — the Monday message
POST  /api/profit-note/send     the note to the owner's own WhatsApp now (SENDS_A_DAY)
GET   /api/profit-note/audio    the voice note

No login, from Monday's WhatsApp message (the code plays that one note for 7 days, and opens nothing else):
GET   /listen/{code}            a small page: the player and the note in writing
GET   /listen/{code}/audio      its sound
"""
import re
from html import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from .. import profit_note as pn
from .. import speech
from ..agents import jobs
from ..context import Ctx, feature
from ..db import IST, db, now
from ..security import rate_limit
from ..services import track

router = APIRouter(prefix="/api/profit-note")
public = APIRouter()
PRIVATE = {"Cache-Control": "private, no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}
SENDS_A_DAY = 10
owner_only = feature(pn.KEY, "owner")


class SetupIn(BaseModel):
    spend_per_100: float = Field(ge=0, le=99)        # material, labour, delivery… out of every ₹100 of sales
    monthly_costs: float = Field(ge=0, le=1e9)       # rent, salaries (the owner's too), EMIs, bills
    lang: str = Field(default="en", pattern="^(en|hi)$")


class SalesIn(BaseModel):
    week: str = Field(max_length=10)
    sales: float | None = Field(default=None, ge=0, le=1e10)


class OnIn(BaseModel):
    on: bool


class DoneIn(BaseModel):
    done: bool


async def _setup(ctx: Ctx) -> dict:
    s = await pn.get_setup(ctx.ws)
    if not s:
        raise HTTPException(400, "Answer the two questions about your costs first.")
    return s


@router.get("")
async def get_note(ctx: Ctx = Depends(owner_only)):
    if ctx.actor == ctx.ws:
        await db().profit_setup.update_one({"_id": ctx.ws}, {"$set": {"seen_at": now()}})
    return await pn.view(ctx.owner)


@router.put("/setup")
async def save_setup(body: SetupIn, ctx: Ctx = Depends(owner_only)):
    first = not await pn.get_setup(ctx.ws)
    await db().profit_setup.update_one({"_id": ctx.ws}, {"$set": {"ws": ctx.ws, **body.model_dump(), "updated_at": now(), "seen_at": now()}}, upsert=True)
    if first:
        await track("profit_note_setup", ctx.ws)
    return await pn.view(ctx.owner)


@router.put("/sales")
async def save_sales(body: SalesIn, ctx: Ctx = Depends(owner_only)):
    await _setup(ctx)
    week = pn.week_of()[0].isoformat()
    if body.week != week:            # the page was left open over a Monday
        raise HTTPException(409, "A new week has started. Refresh the page and type last week's sales.")
    await db().profit_weeks.update_one({"_id": f"{ctx.ws}:{week}"}, {"$set": {"ws": ctx.ws, "from": week, "sales": body.sales}}, upsert=True)
    return await pn.view(ctx.owner)


@router.post("/done")
async def mark_done(body: DoneIn, ctx: Ctx = Depends(owner_only)):
    note = await pn.build(ctx.owner, await _setup(ctx))
    at = now()
    done = {**note["job"], "at": at, "day": at.astimezone(IST).date().isoformat()} if body.done else None
    await db().profit_weeks.update_one({"_id": f"{ctx.ws}:{note['from']}"}, {"$set": {"ws": ctx.ws, "from": note["from"], "done": done}}, upsert=True)
    if done:
        await track("profit_note_done", ctx.ws)
    return await pn.view(ctx.owner)


@router.patch("/switch")
async def switch(body: OnIn, ctx: Ctx = Depends(owner_only)):
    await jobs.save_settings(ctx.ws, pn.KEY, {"on": body.on})
    return await pn.view(ctx.owner)


@router.post("/send")
async def send_now(ctx: Ctx = Depends(owner_only)):
    if ctx.actor != ctx.ws:      # a coach or the team looking at this hub never messages the owner from here
        raise HTTPException(403, "Only the business owner can send this.")
    setup = await _setup(ctx)
    await rate_limit(f"profit-send:{ctx.ws}", SENDS_A_DAY, 86400, f"You can send this {SENDS_A_DAY} times a day. Try again tomorrow.")
    if not await pn.send(ctx.owner, setup, await pn.build(ctx.owner, setup)):
        raise HTTPException(502, "WhatsApp didn't take the message. Try again in a minute.")
    await track("profit_note_sent_now", ctx.ws)
    return {"ok": True}


@router.get("/audio")
async def get_audio(ctx: Ctx = Depends(owner_only)):
    setup = await _setup(ctx)
    try:
        data, mime = await pn.audio(ctx.owner, setup, await pn.build(ctx.owner, setup))
    except speech.SpeechError:
        raise HTTPException(502, "The voice isn't ready right now. You can read the note below, or try again in a minute.")
    return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store"})


# ───────────────────────── the private link ─────────────────────────
def _page(body: str, lang: str = "en", status: int = 200) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Monday profit note · OwnerDesk</title><style>
body{{margin:0;background:#14151A;color:#F5F1E6;font:17px/1.6 system-ui,sans-serif}}main{{max-width:520px;margin:0 auto;padding:32px 20px}}
b.brand{{color:#C9A84C}}h1{{font-size:26px;line-height:1.25;margin:20px 0 4px}}.muted{{color:#B5B2A8;font-size:14px}}audio{{width:100%;margin:18px 0}}
section{{background:#1D1F27;border:1px solid #33353D;border-radius:14px;padding:4px 18px;overflow-wrap:anywhere}}
a.btn{{display:inline-block;margin-top:20px;padding:12px 22px;border-radius:99px;background:#C9A84C;color:#14151A;font-weight:700;text-decoration:none}}
</style></head><body><main><b class="brand">OwnerDesk</b>{body}</main></body></html>""", status_code=status, headers=PRIVATE)


@public.get("/listen/{code}", response_class=HTMLResponse)
async def listen(code: str):
    doc = await pn.from_link(code)
    if not doc:
        return _page('<h1>This link has ended.</h1><p>Each voice note plays for 7 days. Your latest one is in OwnerDesk.</p>'
                     '<a class="btn" href="/profit-note">Open OwnerDesk</a>', status=404)
    lines = "".join(f"<p>{escape(x)}</p>" for x in doc["lines"])
    return _page(f'<h1>Your Monday profit note</h1><audio controls preload="auto" src="/listen/{escape(code)}/audio"></audio>'
                 f'<section lang="{doc["lang"]}">{lines}</section><a class="btn" href="/profit-note">Open the ready message</a>'
                 '<p class="muted">Private to you. This link plays only this note and stops working after 7 days. '
                 "Don't forward it: anyone with it can listen.</p>")


@public.get("/listen/{code}/audio")
async def listen_audio(code: str, request: Request):
    doc = await pn.from_link(code)
    if not doc:
        raise HTTPException(404, "This link has ended.")
    try:
        data, mime = await pn.link_audio(doc)
    except speech.SpeechError:
        raise HTTPException(502, "The voice isn't ready right now. Try again in a minute.")
    size, head = len(data), {**PRIVATE, "Accept-Ranges": "bytes"}
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("range", ""))     # iPhones only play sound served in ranges
    if not m or m.group(0) == "bytes=-":
        return Response(data, media_type=mime, headers=head)
    first, last = m.groups()
    start = int(first) if first else max(size - int(last), 0)
    end = min(int(last), size - 1) if first and last else size - 1
    if start > end:
        return Response(status_code=416, headers={**head, "Content-Range": f"bytes */{size}"})
    return Response(data[start:end + 1], 206, media_type=mime, headers={**head, "Content-Range": f"bytes {start}-{end}/{size}"})


async def ensure_indexes() -> None:
    await db().profit_listen.create_index("expires_at", expireAfterSeconds=0)     # an ended link's note is deleted
    await db().profit_weeks.create_index([("ws", 1), ("done.day", 1)])
