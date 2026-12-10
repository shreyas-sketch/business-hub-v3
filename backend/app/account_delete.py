"""
Deleting an owner's account for good (super admins only, from Admin → the owner's page).

An owner's data is spread over most of the database, tied to them in one of these ways:
  ws, owner_id, user_id        the owner (ws is always the owner's id, also for their team's work)
  _id                          the owner's id, or "<owner id>:<something>" (usage counters, monthly results, quotas)
  team_of (users)              their team's logins, whose own records are found the same way
  run_id / _id of a run        the files of their Day-1 report and event runs
  phone                        login codes, and Day-1 or event runs made before the account existed
Every collection is swept with those keys, so a collection added later is covered without changing this file.

Kept on purpose (the business's own records, or the record of the deletion):
  payments, refunds, commissions, referral_rewards   OwnerDesk's money records, needed for GST and Razorpay
  audit_log                                          who did what, including this deletion
  released_domains                                   custom domains still to remove in Railway
An owner whose Membership subscription is still running is refused: cancel it in Razorpay first, or they keep being charged.

Order: the account is paused first (logged out everywhere), the sweep runs, the user record goes last. If anything fails
half-way the owner stays paused and pressing Delete again finishes the job.
"""
import re

from fastapi import HTTPException

from .db import db, now

KEEP = {"payments", "refunds", "commissions", "referral_rewards", "audit_log", "released_domains"}
PHONE_KEYED = {"otps", "otp_attempts", "day1_runs", "event_runs"}


async def _target(owner_id: str, by: dict) -> dict:
    from . import backoffice as bo
    u = await db().users.find_one({"_id": owner_id})
    if not u:
        raise HTTPException(404, "Owner not found. They may already have been deleted.")
    if u["_id"] == by["_id"]:
        raise HTTPException(400, "You can't delete your own account.")
    if u.get("team_of"):
        raise HTTPException(400, "This is a team member's login. Delete the business owner's account, or remove them from the owner's team.")
    if u.get("role") == "admin" or bo.is_admin_phone(u.get("phone", "")):
        raise HTTPException(400, "This number is an OwnerDesk admin. Take it out of ADMIN_PHONES first.")
    if await db().coaches.find_one({"phone": u.get("phone"), "active": True}):
        raise HTTPException(400, "This number is an active coach. Remove the coach in Admin → Coaches first.")
    return u


def _blocker(u: dict) -> str | None:
    sub = u.get("sub") or {}
    if sub.get("status") in ("active", "pending"):
        return "Their Membership subscription is still running. Cancel it in Razorpay first, or they keep being charged after the account is gone."
    return None


async def _keys(u: dict) -> tuple[list[str], list[str], list[str]]:
    """The owner's id with their team's ids, the run ids that own files, and the phone numbers."""
    ids = [u["_id"]] + [m["_id"] async for m in db().users.find({"team_of": u["_id"]}, {"_id": 1})]
    phones = [p for p in [u.get("phone")] if p]
    runs = [r["_id"] async for r in db().day1_runs.find({"$or": [{"user_id": {"$in": ids}}, {"phone": {"$in": phones}}]}, {"_id": 1})]
    runs += [r["_id"] async for r in db().event_runs.find({"$or": [{"user_id": {"$in": ids}}, {"phone": {"$in": phones}}]}, {"_id": 1})]
    return ids, runs, phones


def _filter(coll: str, ids: list[str], runs: list[str], phones: list[str]) -> dict:
    ors: list[dict] = [{"ws": {"$in": ids}}, {"owner_id": {"$in": ids}}, {"user_id": {"$in": ids}}, {"_id": {"$in": ids}},
                       {"_id": {"$regex": "^(" + "|".join(re.escape(i) for i in ids) + "):"}}]
    if coll == "users":
        ors.append({"team_of": {"$in": ids}})
    if coll in ("day1_files", "event_files") and runs:
        ors += [{"_id": {"$in": runs}}, {"run_id": {"$in": runs}}]
    if coll in PHONE_KEYED and phones:
        ors.append({"phone": {"$in": phones}})
    return {"$or": ors}


async def _collections() -> list[str]:
    names = await db().list_collection_names()
    return sorted(n for n in names if n not in KEEP and not n.startswith("system."))


async def preview(owner_id: str, by: dict) -> dict:
    """What deleting would remove, by collection, before anything is touched."""
    u = await _target(owner_id, by)
    ids, runs, phones = await _keys(u)
    found = {}
    for c in await _collections():
        n = await db()[c].count_documents(_filter(c, ids, runs, phones))
        if n:
            found[c] = n
    b = await db().businesses.find_one({"owner_id": u["_id"]}, {"name": 1}) or {}
    site = await db().sites.find_one({"owner_id": u["_id"]}, {"slug": 1, "domain": 1}) or {}
    return {"id": u["_id"], "phone": u.get("phone", ""), "name": u.get("name", ""), "business": b.get("name", ""),
            "team": len(ids) - 1, "records": sum(found.values()), "by_collection": found,
            "website": site.get("slug"), "domain": (site.get("domain") or {}).get("name"),
            "kept": sorted(KEEP - {"audit_log", "released_domains"}), "blocked": _blocker(u)}


async def delete(owner_id: str, by: dict, lvl: str | None, confirm_phone: str) -> dict:
    """Deletes the owner, their team's logins and everything of theirs. `confirm_phone` must be the owner's number."""
    from . import backoffice as bo
    from .integrations import digits
    u = await _target(owner_id, by)
    if digits(confirm_phone)[-10:] != digits(u.get("phone", ""))[-10:] or len(digits(confirm_phone)) < 10:
        raise HTTPException(400, "Type the owner's phone number exactly to confirm.")
    if (why := _blocker(u)):
        raise HTTPException(409, why)
    # 1. pause: logged out everywhere, and nothing new is written for them while the sweep runs
    await db().users.update_many({"$or": [{"_id": u["_id"]}, {"team_of": u["_id"]}]},
                                 {"$set": {"disabled": True, "deleting_at": now()}, "$inc": {"session_version": 1}})
    ids, runs, phones = await _keys(u)
    b = await db().businesses.find_one({"owner_id": u["_id"]}, {"name": 1}) or {}
    # a blueprint being written for them in the background finishes first, so it can't land after the sweep
    import asyncio
    from . import blueprint
    await asyncio.sleep(0)          # one queued just now registers itself first
    task = blueprint._running.get(u["_id"])
    if task and not task.done():
        try:
            await task
        except Exception:   # noqa: BLE001  (whatever happened to it, the sweep removes what it wrote)
            pass
    # 2. a live custom domain stays on the list for the admin to remove in Railway
    site = await db().sites.find_one({"owner_id": u["_id"]}) or {}
    d = site.get("domain") or {}
    if d.get("name") and d.get("status") in ("verified", "live"):
        await db().released_domains.update_one({"_id": d["name"]}, {"$set": {"site_id": site["_id"], "owner_id": u["_id"], "was": d.get("status"),
                                                                           "released_at": now(), "reason": "account deleted"}}, upsert=True)
    # 3. the sweep; the users collection last, so a failure leaves a paused owner to delete again
    removed = {}
    for c in [c for c in await _collections() if c != "users"] + ["users"]:
        r = await db()[c].delete_many(_filter(c, ids, runs, phones))
        if r.deleted_count:
            removed[c] = r.deleted_count
    await db().blueprints.delete_many({"_id": {"$in": ids}})     # in case one was still being written
    phone = u.get("phone", "")
    await bo.audit(by, lvl, u["_id"], "account_deleted", {"business": b.get("name", ""), "phone_ends": phone[-4:], "team": len(ids) - 1,
                                                          "records": sum(removed.values())})
    return {"ok": True, "records": sum(removed.values()), "by_collection": removed}
