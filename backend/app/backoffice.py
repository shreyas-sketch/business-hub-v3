"""
v2.5 (backoffice): who runs OwnerDesk, and a coach's view of a client's hub.

Levels, checked on every request from the server's settings and the coaches list (never from anything a browser sends):
- super admin: SUPERADMIN_PHONES, or every ADMIN_PHONES number while SUPERADMIN_PHONES is empty. Everything.
- admin: ADMIN_PHONES (the backend team). Everything except prices, plans, payments and free access.
- coach: an active entry in `coaches`, added by an admin or super admin. Only the clients assigned to them, one by one or a
  whole cohort (event batch) at a time.
users.role stays "admin" for admins and super admins, so every older admin check keeps working; coaches get "coach".

Looking at a client's hub: POST /api/view/{client} sets the `ah_view` cookie (only for someone allowed to see that client).
While it is set, every request of that coach or admin runs in the client's hub (context.get_ctx and /api/me). They can read
everything. A change is refused unless it is setup content (VIEW_WRITE_ALLOW). Each allowed change is written to
audit_log, and the owner gets one notice a day saying their coach made changes.

coaches       {_id, phone, name, active, added_by, at, removed_at}
coach_clients {_id, coach_id, owner_id | cohort, by, at}
audit_log     {_id, at, by, by_name, by_level, client, action, detail}
"""
import re

from fastapi import HTTPException, Request

from .config import settings
from .db import db, now

VIEW_COOKIE = "ah_view"
LEVELS = ("coach", "admin", "superadmin")
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")

# What a coach or admin may change while looking at a client's hub: the setup content. Everything else (sending messages,
# money, contacts and customers, plans, payments, automations, AI runs that spend the owner's tokens) is refused.
VIEW_WRITE_ALLOW = [(m, re.compile(p)) for m, p in (
    ("PUT", r"^/api/business$"),
    ("PUT", r"^/api/knowledge/identity$"),
    ("POST", r"^/api/knowledge/facts$"),
    ("PUT", r"^/api/site$"),
    ("PUT", r"^/api/brand-kit/messages$"),
    ("POST", r"^/api/brand-kit/messages/reset$"),
    ("PUT", r"^/api/brand-kit/design$"),
    ("PUT", r"^/api/sop-set/map$"),
    ("PUT", r"^/api/kits/sop/[A-Za-z0-9_-]+$"),
    ("POST", r"^/api/kits/sop/[A-Za-z0-9_-]+/versions/[A-Za-z0-9_-]+/restore$"),
    ("PUT", r"^/api/crm/pipeline/stages$"),
    ("PUT", r"^/api/quotes/settings$"),
    ("PUT", r"^/api/lead-magnet$"),
    ("PUT", r"^/api/social-media/posts/[A-Za-z0-9_-]+$"),
    ("PUT", r"^/api/expenses/settings$"),
    ("POST", r"^/api/compliance/items$"),
    ("PATCH", r"^/api/compliance/items/[A-Za-z0-9_-]+$"),
    ("PUT", r"^/api/key-person/[A-Za-z0-9_-]+/questionnaire$"),
    ("POST", r"^/api/brain-docs$"),
    ("PUT", r"^/api/prospects/kinds$"),
    ("POST", r"^/api/quotes/saved-items$"),
    ("PUT", r"^/api/quotes/saved-items/[A-Za-z0-9_-]+$"),
    ("PUT", r"^/api/brain-docs/[A-Za-z0-9_-]+$"),
    ("PUT", r"^/api/templates/industry$"),
    ("POST", r"^/api/templates/[a-z_]+/use$"),
    ("POST", r"^/api/templates/[a-z_]+/undo$"),
)]
# Requests that are never about the client's hub, so viewing doesn't affect them.
VIEW_EXEMPT = re.compile(r"^/api/(view/|auth/|coach/|admin/|notices)")


def is_admin_phone(phone: str) -> bool:
    return bool(phone) and (phone in settings.admin_phones or phone in settings.superadmin_phones)


def is_superadmin_phone(phone: str) -> bool:
    supers = settings.superadmin_phones
    return bool(phone) and (phone in supers if supers else phone in settings.admin_phones)


async def coach_for(user: dict | None) -> dict | None:
    if not user or not user.get("phone") or user.get("team_of"):
        return None
    return await db().coaches.find_one({"phone": user["phone"], "active": True})


async def level(user: dict | None) -> str | None:
    """superadmin | admin | coach | None (an owner or a team member)."""
    if not user or user.get("disabled"):
        return None
    if user.get("role") == "admin" and is_admin_phone(user.get("phone", "")):
        return "superadmin" if is_superadmin_phone(user["phone"]) else "admin"
    if await coach_for(user):
        return "coach"
    return None


def at_least(lvl: str | None, need: str) -> bool:
    return bool(lvl) and LEVELS.index(lvl) >= LEVELS.index(need)


# ───────────────────────── coaches and their clients ─────────────────────────
async def coach_cohorts(coach_id: str) -> list[str]:
    return [c["cohort"] async for c in db().coach_clients.find({"coach_id": coach_id, "cohort": {"$ne": None}}, {"cohort": 1})]


async def client_filter(coach: dict) -> dict:
    """A Mongo filter on users: the owners this coach is assigned (directly, or through a cohort)."""
    direct = [c["owner_id"] async for c in db().coach_clients.find({"coach_id": coach["_id"], "owner_id": {"$ne": None}}, {"owner_id": 1})]
    cohorts = await coach_cohorts(coach["_id"])
    ors = []
    if direct:
        ors.append({"_id": {"$in": direct}})
    if cohorts:
        ors.append({"cohort": {"$in": cohorts}})
    if not ors:
        return {"_id": {"$in": []}}
    return {"$or": ors, "team_of": None}


async def coaches_of(owner: dict) -> list[dict]:
    """The active coaches assigned to this owner (directly or through their cohort)."""
    ids = {c["coach_id"] async for c in db().coach_clients.find({"$or": [{"owner_id": owner["_id"]},
                                                                           *([{"cohort": owner["cohort"]}] if owner.get("cohort") else [])]})}
    if not ids:
        return []
    return [c async for c in db().coaches.find({"_id": {"$in": list(ids)}, "active": True})]


async def can_see(user: dict, lvl: str | None, owner_id: str) -> dict | None:
    """The client's user record if this person may look at their hub, else None."""
    if not lvl:
        return None
    owner = await db().users.find_one({"_id": owner_id})
    if not owner or owner.get("team_of") or owner.get("role") == "admin":
        return None
    if at_least(lvl, "admin"):
        return owner
    coach = await coach_for(user)
    if not coach:
        return None
    if await db().coach_clients.find_one({"coach_id": coach["_id"], "owner_id": owner_id}):
        return owner
    if owner.get("cohort") and await db().coach_clients.find_one({"coach_id": coach["_id"], "cohort": owner["cohort"]}):
        return owner
    return None


# ───────────────────────── looking at a client's hub ─────────────────────────
async def view_target(user: dict | None, request: Request | None) -> tuple[dict, str] | None:
    """(the client, the viewer's level) when this coach or admin is looking at a client's hub, else None."""
    if request is None or not user:
        return None
    client_id = request.cookies.get(VIEW_COOKIE)
    if not client_id:
        return None
    lvl = await level(user)
    if not lvl:
        return None                     # an owner with a stray cookie: it means nothing for them
    owner = await can_see(user, lvl, client_id)
    if not owner:
        raise HTTPException(403, {"code": "view_ended", "message": "You don't have access to this client any more. Go back to your clients."})
    return owner, lvl


def write_allowed(method: str, path: str) -> bool:
    return any(m == method and rx.match(path) for m, rx in VIEW_WRITE_ALLOW)


async def guard_write(user: dict, request: Request) -> None:
    """Runs on every logged-in request. While a coach or admin looks at a client's hub, only setup content can change."""
    if request.method not in WRITE_METHODS or not request.cookies.get(VIEW_COOKIE):
        return
    path = request.url.path
    if VIEW_EXEMPT.match(path):
        return
    target = await view_target(user, request)
    if not target:
        return
    owner, lvl = target
    if not write_allowed(request.method, path):
        raise HTTPException(403, {"code": "view_only", "message": "While you look at a client's hub you can change their setup only "
                                                                  "(website text, Knowledge Hub, brand kit, SOPs, pipeline stages, quotation items, "
                                                                  "templates). The owner does the rest."})
    # Logged and told only once the change has gone through (record_view_change, run by the middleware in main.py):
    # a change that is refused or fails must not show up in the owner's log as "Changed …".
    request.state.view_change = {"user": user, "lvl": lvl, "owner_id": owner["_id"], "method": request.method, "path": path}


async def record_view_change(pending: dict) -> None:
    """After a successful setup change in a client's hub: the change log line and the owner's notice."""
    user, lvl, owner_id, path = pending["user"], pending["lvl"], pending["owner_id"], pending["path"]
    if not path.startswith("/api/templates/"):      # template use, undo and the industry write their own clearer line
        await audit(user, lvl, owner_id, "change", {"method": pending["method"], "path": path})
    await notify_owner_once(owner_id, user, lvl)


# ───────────────────────── the log ─────────────────────────
async def audit(by: dict, lvl: str | None, client: str | None, action: str, detail: dict | None = None) -> None:
    from .services import new_id
    await db().audit_log.insert_one({"_id": new_id(), "at": now(), "by": by["_id"], "by_name": by.get("name") or by.get("phone", ""),
                                     "by_level": lvl, "client": client, "action": action, "detail": detail or {}})


async def notify_owner_once(owner_id: str, by: dict, lvl: str | None) -> None:
    """One notice a day to the owner, so changes by a coach never happen silently."""
    from .agents.rhythm import today_ist
    key = f"coachchange:{owner_id}:{by['_id']}:{today_ist().isoformat()}"
    # "Your coach Priya …" reads well; the team's names are in the change log ("The OwnerDesk team Invented …" didn't)
    name = (by.get("name") or "").split(" ")[0] if lvl == "coach" else ""
    who = "Your coach" if lvl == "coach" else "The OwnerDesk team"
    text = f"{who}{' ' + name if name else ''} made changes in your hub today. See them on the Industry templates page."
    try:
        await db().notices.insert_one({"_id": key, "user_id": owner_id, "text": text, "read": False, "at": now()})
    except Exception:  # noqa: BLE001  already told today (duplicate key)
        pass


async def ensure_indexes() -> None:
    await db().coaches.create_index("phone")
    await db().coach_clients.create_index([("coach_id", 1), ("owner_id", 1)])
    await db().coach_clients.create_index([("coach_id", 1), ("cohort", 1)])
    await db().coach_clients.create_index("owner_id")
    await db().audit_log.create_index([("client", 1), ("at", -1)])
    await db().audit_log.create_index([("by", 1), ("at", -1)])
