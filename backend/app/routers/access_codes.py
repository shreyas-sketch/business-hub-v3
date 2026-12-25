"""
Access codes: a code that opens the hub, free, until a set moment (the webinar's one-day code), except the pages marked
locked on access codes (plans.CODE_LOCKED, Admin → Features & plans), which open once the owner pays. The end is the same
for everyone who uses it, so the timer at the top of the hub is the real one. Made in Admin → Onboarding.

access_codes        {_id "BAI27DEC", ends_at (UTC), max_uses, uses, tokens, images, on, created_at, created_by}
access_code_uses    {_id "<code>:<user id>", code, user_id, at}     one use for each account, ever
users.trial         {plan "lite", until, reason "code", code, runs, images}
"""
import logging
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from .. import plans
from ..context import Ctx, owner_ctx
from ..db import IST, db, now
from ..security import rate_limit, require_admin, require_superadmin
from ..services import track

router = APIRouter(prefix="/api")
admin = APIRouter(prefix="/api/admin/access-codes", dependencies=[Depends(require_admin)])
log = logging.getLogger("access_codes")

WHEN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$"      # India time, as the admin's date box gives it
WRONG = "That code isn't right, or it has ended. Check it and try again."


async def ensure_indexes() -> None:
    await db().access_code_uses.create_index([("code", 1), ("at", -1)])


def tidy(code: str) -> str:
    """People type a code with spaces, dashes and small letters: "bai 27-dec" is BAI27DEC."""
    return re.sub(r"[^A-Z0-9]", "", code.upper())


# ───────────────────────── the owner ─────────────────────────
class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


@router.post("/access-code")
async def use_code(body: CodeIn, ctx: Ctx = Depends(owner_ctx)):
    await rate_limit(f"access-code:{ctx.ws}", 10, 600, "Too many tries. Please wait 10 minutes and try again.")
    return {"until": (await open_with(ctx.ws, body.code)).isoformat()}


async def open_with(ws: str, typed: str) -> datetime:
    """Opens this owner's hub with the code, or says why not. The event link uses it too, when it opens the hub on joining."""
    user = await db().users.find_one({"_id": ws})
    if plans.is_paid(user):
        raise HTTPException(409, "You're already a member, so you don't need a code.")
    running = plans.code_trial(user)
    if not running and plans.rank(plans.effective_plan(user)) >= plans.rank("lite"):
        raise HTTPException(409, "OwnerDesk is already open on your account, so you don't need a code.")
    code = tidy(typed)
    c = await db().access_codes.find_one({"_id": code}) if code else None
    if c and running and running.get("code") == code:
        return running["until"]
    if not c or not c["on"] or c["ends_at"] <= now():
        raise HTTPException(400, WRONG)
    use = f"{code}:{ws}"
    try:
        await db().access_code_uses.insert_one({"_id": use, "code": code, "user_id": ws, "at": now()})
    except DuplicateKeyError:
        raise HTTPException(409, "You've already used this code.")
    # the last place goes to one person, however many press at the same moment
    took = await db().access_codes.update_one({"_id": code, "on": True, "ends_at": {"$gt": now()}, "uses": {"$lt": c["max_uses"]}}, {"$inc": {"uses": 1}})
    if not took.modified_count:
        await db().access_code_uses.delete_one({"_id": use})
        raise HTTPException(409, "All the places on this code are taken.")
    await db().users.update_one({"_id": ws}, {"$set": {"trial": {
        "plan": "lite", "until": c["ends_at"], "reason": "code", "code": code, "runs": c["tokens"], "images": c["images"]}}})
    await track("access_code", ws, code=code)
    return c["ends_at"]


# ───────────────────────── the admin ─────────────────────────
class NewCode(BaseModel):
    code: str = Field(min_length=4, max_length=30)
    ends_at: str = Field(pattern=WHEN)
    max_uses: int = Field(default=300, ge=1, le=5000)
    tokens: int = Field(default=50, ge=1, le=1000)
    images: int = Field(default=30, ge=1, le=100)


class CodePatch(BaseModel):
    on: bool | None = None
    ends_at: str | None = Field(default=None, pattern=WHEN)
    max_uses: int | None = Field(default=None, ge=1, le=5000)
    images: int | None = Field(default=None, ge=1, le=100)


def _utc(value: str) -> datetime:
    try:
        at = datetime.fromisoformat(value).replace(tzinfo=IST)
    except ValueError:
        raise HTTPException(400, "Choose a real date and time.")
    if at <= now():
        raise HTTPException(400, "Choose an end time that hasn't passed.")
    return at


def _view(c: dict) -> dict:
    return {"code": c["_id"], "ends_at": c["ends_at"].isoformat(), "ends_local": c["ends_at"].astimezone(IST).strftime("%Y-%m-%dT%H:%M"),
            "max_uses": c["max_uses"], "uses": c["uses"], "tokens": c["tokens"], "images": c["images"], "on": c["on"], "ended": c["ends_at"] <= now()}


@admin.get("")
async def list_codes():
    return [_view(c) async for c in db().access_codes.find({}).sort("created_at", -1).limit(100)]


@admin.post("")
async def make_code(body: NewCode, who: dict = Depends(require_superadmin)):
    code = tidy(body.code)
    if len(code) < 4:
        raise HTTPException(400, "Use at least 4 letters or numbers.")
    doc = {"_id": code, "ends_at": _utc(body.ends_at), "max_uses": body.max_uses, "uses": 0, "tokens": body.tokens, "images": body.images,
           "on": True, "created_at": now(), "created_by": who["_id"]}
    try:
        await db().access_codes.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "There's already a code with this name.")
    return _view(await db().access_codes.find_one({"_id": code}))


@admin.patch("/{code}")
async def change_code(code: str, body: CodePatch, who: dict = Depends(require_superadmin)):
    """Switching a code off stops new uses only. A new end time moves everyone who used the code, and their timer, with it;
    a new number of images reaches everyone who used it too."""
    patch = body.model_dump(exclude_none=True)
    if "ends_at" in patch:
        patch["ends_at"] = _utc(patch["ends_at"])
    if not patch:
        raise HTTPException(400, "Nothing to change.")
    r = await db().access_codes.update_one({"_id": code}, {"$set": patch})
    if not r.matched_count:
        raise HTTPException(404, "Code not found")
    if "ends_at" in patch:
        await db().users.update_many({"trial.reason": "code", "trial.code": code}, {"$set": {"trial.until": patch["ends_at"]}})
    if "images" in patch:
        await db().users.update_many({"trial.reason": "code", "trial.code": code}, {"$set": {"trial.images": patch["images"]}})
    log.info("access code %s changed by %s: %s", code, who["_id"], sorted(patch))
    return _view(await db().access_codes.find_one({"_id": code}))
