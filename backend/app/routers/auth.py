import hashlib
import html
import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError
from pydantic import BaseModel, Field

from .. import plans
from ..config import settings
from ..db import db, now
from ..messaging import send_otp
from ..security import (client_ip, clear_session, current_user, hash_otp, hash_password, issue_session, new_otp, normalise_phone,
                        otp_matches, password_matches, rate_limit)
from ..services import attach_referral, invite_link, new_id, new_ref_code, notify, runs_own_hub, runs_status, track
from ..sites import site_url
from .. import backoffice as bo

router = APIRouter(prefix="/api")
log = logging.getLogger("auth")
MAX_OTP_ATTEMPTS = 5


class OtpIn(BaseModel):
    phone: str = Field(max_length=24)


class VerifyIn(BaseModel):
    phone: str = Field(max_length=24)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    # Attribution comes from links people share and edit, so it is trimmed rather than rejected:
    # a long ?src= value must never stop someone logging in.
    name: str | None = Field(default=None, max_length=200)
    ref: str | None = Field(default=None, max_length=200)
    src: str | None = Field(default=None, max_length=200)
    cohort: str | None = Field(default=None, max_length=200)


NAME_NEEDED = {"code": "name_required", "message": "Type your name to create your account."}


def clean_name(raw: str | None) -> str:
    """The person's name as typed, spaces tidied. Empty when it has no letter in it (a new account needs a real name)."""
    name = " ".join((raw or "").split())[:80]
    return name if re.search(r"[^\W\d_]", name) else ""


def _allowed_country(phone: str) -> bool:
    return any(phone.startswith("+" + cc) for cc in settings.otp_country_codes)


@router.post("/auth/otp")
async def request_otp(body: OtpIn, request: Request):
    return await send_login_code(normalise_phone(body.phone), request)


async def send_login_code(phone: str, request: Request) -> dict:
    """The one login-code sender (the login page and "save your Day-1 report" both use it)."""
    if not _allowed_country(phone):
        raise HTTPException(400, "Please use an Indian mobile number.")
    demo = phone in settings.demo_phones
    await rate_limit(f"otp:{phone}", 60 if demo else 5, 3600, "Too many codes requested for this number. Try again in an hour.")
    # Generous per-network limit: a whole workshop room can share one Wi-Fi address.
    await rate_limit(f"otp-ip:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many attempts from this network. Try again later.")
    code = new_otp()
    await db().otps.delete_many({"phone": phone})
    await db().otp_attempts.delete_many({"phone": phone})
    await db().otps.insert_one({"_id": new_id(), "phone": phone, "hash": hash_otp(phone, code),
                                "expires_at": now() + timedelta(minutes=10)})
    if demo:  # a test deployment's demo number: nothing is sent, the code is shown on screen
        return {"sent": True, "via": "demo", "dev_code": code}
    result = await send_otp(phone, code)
    if not result["sent"]:
        raise HTTPException(503, "We couldn't send the code right now. Please try again in a minute.")
    out = {"sent": True, "via": result["via"]}
    if result["via"].startswith("dev-"):
        out["dev_code"] = code  # development only: no WhatsApp/SMS keys configured
    return out


@router.post("/auth/verify")
async def verify_otp(body: VerifyIn, request: Request, response: Response):
    _, created = await login_with_code(normalise_phone(body.phone), body, request, response)
    return {"ok": True, "new": created}


async def login_with_code(phone: str, body: VerifyIn, request: Request, response: Response) -> tuple[dict, bool]:
    """Checks the code, creates the account the first time (Free plan), starts the session. Day-1 reports made with
    this number are attached here, whichever way the person logs in."""
    await rate_limit(f"verify-ip:{client_ip(request)}", settings.otp_per_ip_per_hour * 2, 3600, "Too many attempts from this network. Try again later.")
    otp = await db().otps.find_one({"phone": phone})
    if not otp or otp["expires_at"] < now():
        raise HTTPException(400, "This code has expired. Ask for a new one.")
    slot = await _claim_attempt(otp)
    if not slot:
        raise HTTPException(429, "Too many wrong codes. Ask for a new one.")
    if not otp_matches(phone, body.code, otp["hash"]):
        raise HTTPException(400, "That code is not right. Check the message and try again.")
    if not clean_name(body.name) and await _would_create(phone):
        # a new account needs the person's name: the code stays valid, so the page asks for the name and sends both again.
        # The code was right, so the guess it used is given back: typing the name never costs one of the attempts.
        await db().otp_attempts.delete_one({"_id": slot})
        raise HTTPException(400, NAME_NEEDED)
    deleted = await db().otps.delete_one({"_id": otp["_id"]})
    if not deleted.deleted_count:  # the same code was used twice at once; only the first wins
        raise HTTPException(400, "This code has expired. Ask for a new one.")

    user = await db().users.find_one({"phone": phone})
    if user and user.get("phone_verified") is False:
        # signed up by email with this number but never proved it: the code proves the number is this person's, so that
        # sign-up lets go of it (it keeps its email login) and this person gets their own account, not the other one
        await _release_number(user)
        user = None
    created = False
    if not user:
        user, created = await _create_user(phone, body)
    elif not user.get("team_of"):
        user = await _accept_team_invite(user)
    if not created and not user.get("name") and clean_name(body.name):   # the event link asks for the name with the number
        user["name"] = clean_name(body.name)
        await db().users.update_one({"_id": user["_id"]}, {"$set": {"name": user["name"]}})
    if user.get("disabled"):
        raise HTTPException(403, "This account has been paused. Please contact the Business AI team.")
    # ADMIN_PHONES / SUPERADMIN_PHONES and the coaches list are the single source of truth
    role = "admin" if bo.is_admin_phone(phone) else "coach" if await bo.coach_for(user) else "owner"
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": now(), "role": role}})
    user["role"] = role
    await track("login", user["_id"])
    issue_session(response, user)
    from ..day1_runs import attach_runs  # the number is now proven, so reports made with it can be opened here
    try:
        await attach_runs(user)
    except Exception:  # noqa: BLE001  logging in must never depend on the Day-1 report
        log.exception("attaching Day-1 reports failed for %s", user["_id"])
    return user, created


async def _would_create(phone: str) -> bool:
    """True when logging in with this number makes a new account that has no name to take (a team invite brings one)."""
    user = await db().users.find_one({"phone": phone}, {"phone_verified": 1})
    if user and user.get("phone_verified") is not False:
        return False
    invite = await db().team_invites.find_one({"phone": phone, "status": "pending"}, {"name": 1})
    return not clean_name((invite or {}).get("name"))


async def _release_number(user: dict) -> None:
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"phone": f"released:{user['_id']}", "released_phone": user["phone"],
                                                                "phone_released_at": now()}})
    log.warning("number %s released from unverified email sign-up %s", user["phone"][-4:], user["_id"])


# ───────────────────────── Email and password ─────────────────────────
# A second way in, for when WhatsApp or SMS codes can't reach someone. The mobile number typed at sign-up is not
# verified, so an email sign-up can never take over anything tied to a number: not an existing account, not a team
# invite, not an admin number.
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")


def _email(raw: str) -> str:
    email = (raw or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address.")
    return email


def _check_password(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(400, "Use at least 8 characters for your password.")


class RegisterIn(VerifyIn):
    code: str | None = None  # not used: sign-up by email has no code
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PasswordLoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class SetPasswordIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    current_password: str | None = Field(default=None, max_length=200)


async def _finish_login(user: dict, response: Response) -> None:
    if user.get("disabled"):
        raise HTTPException(403, "This account has been paused. Please contact the Business AI team.")
    # the same rule as the code login: ADMIN_PHONES / SUPERADMIN_PHONES and the coaches list are the single source of truth
    # (ADMIN_PHONES alone used to demote a super admin listed only in SUPERADMIN_PHONES, and every coach, to "owner")
    role = "admin" if bo.is_admin_phone(user["phone"]) else "coach" if await bo.coach_for(user) else "owner"
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": now(), "role": role}})
    await track("login", user["_id"])
    issue_session(response, user)


@router.post("/auth/register")
async def register(body: RegisterIn, request: Request, response: Response):
    await rate_limit(f"register-ip:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many sign-ups from this network. Try again later.")
    email = _email(body.email)
    _check_password(body.password)
    phone = normalise_phone(body.phone)
    if not _allowed_country(phone):
        raise HTTPException(400, "Please use an Indian mobile number.")
    if not clean_name(body.name):
        raise HTTPException(400, NAME_NEEDED)
    if bo.is_admin_phone(phone):           # SUPERADMIN_PHONES too
        raise HTTPException(403, "This number logs in with the mobile code.")
    if await db().users.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(409, "This email already has an account. Log in instead.")
    if await db().users.find_one({"phone": phone}, {"_id": 1}) or await db().team_invites.find_one({"phone": phone, "status": "pending"}, {"_id": 1}):
        raise HTTPException(409, "This mobile number already has an account or a team invite. Log in with the code sent to it.")
    user, _ = await _create_user(phone, body)
    try:
        await db().users.update_one({"_id": user["_id"]}, {"$set": {"email": email, "password": hash_password(body.password),
                                                                    "phone_verified": False}})
    except DuplicateKeyError:  # the same email signed up twice at once
        await db().users.delete_one({"_id": user["_id"]})
        raise HTTPException(409, "This email already has an account. Log in instead.")
    await _finish_login(user, response)
    return {"ok": True, "new": True}


@router.post("/auth/login")
async def password_login(body: PasswordLoginIn, request: Request, response: Response):
    email = (body.email or "").strip().lower()[:254]
    await rate_limit(f"pw-ip:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many attempts from this network. Try again later.")
    await rate_limit(f"pw:{email}", 10, 900, "Too many attempts for this email. Try again in 15 minutes.")
    user = await db().users.find_one({"email": email})
    if not user or not password_matches(body.password, user.get("password")):
        raise HTTPException(400, "That email and password don't match.")
    await _finish_login(user, response)
    return {"ok": True, "new": False}


@router.put("/auth/password")
async def set_password(body: SetPasswordIn, user: dict = Depends(current_user)):
    """Adds (or changes) email login on the account you're logged in to."""
    email = _email(body.email)
    _check_password(body.password)
    if user.get("password") and not password_matches(body.current_password or "", user["password"]):
        raise HTTPException(400, "Your current password is not right.")
    other = await db().users.find_one({"email": email, "_id": {"$ne": user["_id"]}}, {"_id": 1})
    if other:
        raise HTTPException(409, "This email is already used by another account.")
    try:
        await db().users.update_one({"_id": user["_id"]}, {"$set": {"email": email, "password": hash_password(body.password)}})
    except DuplicateKeyError:
        raise HTTPException(409, "This email is already used by another account.")
    return {"ok": True, "email": email}


# ───────────────────────── Forgot password: a one-time link by email (Resend) ─────────────────────────
# The link carries a random token after "#" (never sent to a server, so never in a log); only its SHA-256 is stored. It works
# once, for PASSWORD_RESET_MINUTES, and asking again makes the older link stop working. The answer to "send me a link" is the
# same whether or not the email has an account. Using it sets the password, logs out every other session and logs them in.
# password_resets {_id: sha256(token), user_id, email, at, expires_at, used_at, ip}
class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(default="", max_length=200)


def _reset_hash(token: str) -> str:
    return hashlib.sha256(token.strip().encode()).hexdigest()


def _reset_email(link: str, name: str, minutes: int) -> tuple[str, str, str]:
    program = settings.program_name or "OwnerDesk"
    hello = f"Hello {name.split(' ')[0]}," if name else "Hello,"
    subject = f"Reset your {program} password"
    text = (f"{hello}\n\nSomeone (we hope you) asked to reset the password for your {program} account. Open this link to choose a "
            f"new one:\n\n{link}\n\nIt works once, for {minutes} minutes. If you didn't ask, ignore this email: your password stays as "
            f"it is.\n\nYou can always log in with the 6-digit code on your WhatsApp instead.\n\n— {program}")
    safe = html.escape
    body = (f"<p>{safe(hello)}</p><p>Someone (we hope you) asked to reset the password for your {safe(program)} account.</p>"
            f"<p><a href=\"{safe(link)}\" style=\"display:inline-block;padding:12px 20px;background:#111;color:#fff;border-radius:8px;"
            f"text-decoration:none\">Choose a new password</a></p>"
            f"<p style=\"color:#555;font-size:14px\">It works once, for {minutes} minutes. If you didn't ask, ignore this email: your "
            f"password stays as it is. You can always log in with the 6-digit code on your WhatsApp instead.</p>"
            f"<p style=\"color:#555;font-size:13px\">If the button doesn't open, copy this into your browser:<br>{safe(link)}</p>")
    return subject, text, body


@router.post("/auth/password/forgot")
async def forgot_password(body: ForgotIn, request: Request):
    from .. import system_mail
    email = (body.email or "").strip().lower()[:254]
    await rate_limit(f"pwreset-ip:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many attempts from this network. Try again later.")
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address.")
    await rate_limit(f"pwreset:{email}", 5, 3600, "We've sent several links to this email in the last hour. Check your inbox and spam folder.")
    out: dict = {"ok": True, "minutes": settings.password_reset_minutes}
    user = await db().users.find_one({"email": email})
    if user and user.get("password") and not user.get("disabled") and not user.get("deleting_at"):
        token = secrets.token_urlsafe(32)
        await db().password_resets.delete_many({"user_id": user["_id"], "used_at": None})    # only the newest link works
        await db().password_resets.insert_one({"_id": _reset_hash(token), "user_id": user["_id"], "email": email, "at": now(),
                                               "expires_at": now() + timedelta(minutes=settings.password_reset_minutes), "used_at": None,
                                               "ip": client_ip(request)})
        link = f"{settings.app_url}/reset#{token}"
        subject, text, body_html = _reset_email(link, user.get("name") or "", settings.password_reset_minutes)
        sent = await system_mail.send(email, subject, text, body_html, "password_reset")
        await track("password_reset_requested", user["_id"], sent=sent["sent"], via=sent["via"])
        if sent["via"] == "dev":
            out["dev_link"] = link          # a laptop or the tests: no email service, so the link is shown on screen
        elif not sent["sent"]:
            # the one case that says more than "check your email": nothing could be sent, and the person must not wait for it
            raise HTTPException(503, "We couldn't send the email just now. Log in with the 6-digit code on your WhatsApp instead.")
    return out


async def _valid_reset(token: str) -> dict | None:
    return await db().password_resets.find_one({"_id": _reset_hash(token), "used_at": None, "expires_at": {"$gt": now()}})


@router.post("/auth/password/reset/check")
async def check_reset(body: ResetIn, request: Request):
    """Before the form shows: is the link still good? (The email is shown masked, so they know which account.)"""
    await rate_limit(f"pwreset-check:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many attempts from this network. Try again later.")
    doc = await _valid_reset(body.token)
    if not doc:
        return {"ok": False}
    local, _, domain = doc["email"].partition("@")
    return {"ok": True, "email": f"{local[:2]}{'•' * max(len(local) - 2, 1)}@{domain}"}


@router.post("/auth/password/reset")
async def reset_password(body: ResetIn, request: Request, response: Response):
    await rate_limit(f"pwreset-use:{client_ip(request)}", settings.otp_per_ip_per_hour, 3600, "Too many attempts from this network. Try again later.")
    _check_password(body.password)
    gone = "This link has expired or was already used. Ask for a new one from the login page."
    # claimed in one step, so the same link can't be used twice at once
    doc = await db().password_resets.find_one_and_update({"_id": _reset_hash(body.token), "used_at": None, "expires_at": {"$gt": now()}},
                                                         {"$set": {"used_at": now(), "used_ip": client_ip(request)}})
    if not doc:
        raise HTTPException(400, gone)
    user = await db().users.find_one({"_id": doc["user_id"]})
    if not user or user.get("email") != doc["email"] or user.get("deleting_at"):
        raise HTTPException(400, gone)
    if user.get("disabled"):
        raise HTTPException(403, "This account has been paused. Please contact the Business AI team.")
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"password": hash_password(body.password), "password_reset_at": now()},
                                                      "$inc": {"session_version": 1}})       # every other session is logged out
    await db().password_resets.delete_many({"user_id": user["_id"], "used_at": None})
    await track("password_reset", user["_id"])
    await _finish_login(await db().users.find_one({"_id": user["_id"]}), response)
    return {"ok": True}


async def _claim_attempt(otp: dict) -> str | None:
    """Each guess must first claim one of MAX_OTP_ATTEMPTS numbered slots. Slot ids are unique, so even
    hundreds of guesses sent at the same instant get at most MAX_OTP_ATTEMPTS comparisons, on any database.
    Returns the slot claimed, or None when all are used."""
    for n in range(MAX_OTP_ATTEMPTS):
        slot = f"{otp['_id']}:{n}"
        try:
            await db().otp_attempts.insert_one({"_id": slot, "phone": otp["phone"], "at": now()})
            return slot
        except DuplicateKeyError:
            continue
    return None


async def _accept_team_invite(user: dict) -> dict:
    """Someone who signed up on their own but never set up a business can still join a team they were invited to."""
    invite = await db().team_invites.find_one({"phone": user["phone"], "status": "pending"})
    if not invite or user.get("disabled") or await runs_own_hub(user):  # never fold an existing hub into someone else's team
        return user
    await db().users.update_one({"_id": user["_id"]}, {"$set": {"team_of": invite["owner_id"], "team_role": invite.get("role", "staff"),
                                                                "name": user.get("name") or invite.get("name", "")}})
    await db().team_invites.update_one({"_id": invite["_id"]}, {"$set": {"status": "joined", "user_id": user["_id"], "joined_at": now()}})
    await track("team_join", invite["owner_id"], member=user["_id"])
    return await db().users.find_one({"_id": user["_id"]})


async def _create_user(phone: str, body: VerifyIn) -> tuple[dict, bool]:
    invite = await db().team_invites.find_one({"phone": phone, "status": "pending"})
    cohort, c = None, None
    if body.cohort:
        c = await db().cohorts.find_one({"code": body.cohort.strip().upper()[:40]})
        cohort = c["code"] if c else None
    body.ref = (body.ref or "").strip()[:12] or None
    body.src = (body.src or "").strip().lower()[:24] or None
    user = {"_id": new_id(), "phone": phone, "name": clean_name(body.name), "plan": "free", "bonus_runs": 0,
            "role": "admin" if bo.is_admin_phone(phone) else "owner", "cohort": cohort, "session_version": 0, "created_at": now()}
    threeday_until = ((c or {}).get("event") or {}).get("threeday_until")
    if invite:  # joining someone's team, not starting their own hub
        user.update(team_of=invite["owner_id"], team_role=invite.get("role", "staff"), name=user["name"] or invite.get("name", ""), cohort=None)
    elif hasattr(threeday_until, "tzinfo") and threeday_until > now():
        # signed up from a cohort link set to give the 3-Day pages (Admin → Live event): only those open until they join.
        # It wins over the hub-wide "New signups get" choice, so the L0 signups elsewhere carry on as they are.
        user["welcome"] = {"on": True, "only": "threeday", "at": now(), "cohort": cohort}
    elif plans.UI.get("welcome_paid"):   # a new hub stays shut until they pay or enter an access code
        user["paywall"] = True
    elif plans.UI.get("welcome_threeday"):   # every new hub starts with only the 3-Day pages open, the rest locked until they join
        user["welcome"] = {"on": True, "only": "threeday", "at": now(), "cohort": cohort}
    elif plans.UI.get("welcome_starter"):   # a new hub starts with only the L0 starter pages open, the rest locked until they join
        user["welcome"] = {"on": True, "only": "starter", "at": now()}
    elif plans.UI.get("welcome_full_hub"):   # a new hub starts with everything open, until the admin switches it off
        user["welcome"] = {"on": True, "at": now()}
    for _ in range(5):
        user["ref_code"] = new_ref_code()
        try:
            await db().users.insert_one(user)
            break
        except DuplicateKeyError:
            existing = await db().users.find_one({"phone": phone})
            if existing:  # the same person verified twice at once
                return existing, False
    else:
        raise HTTPException(500, "Could not create the account. Please try again.")
    if invite:
        await db().team_invites.update_one({"_id": invite["_id"]}, {"$set": {"status": "joined", "user_id": user["_id"], "joined_at": now()}})
        await track("team_join", invite["owner_id"], member=user["_id"])
        return await db().users.find_one({"_id": user["_id"]}), True
    await track("signup", user["_id"], cohort=cohort, src=body.src or ("cohort" if cohort else "direct"))
    if c and c.get("event") and not c["event"].get("ended_at"):   # a live event's code: Membership access, not Free
        from .. import event as ev
        trial = ev.event_access(user, cohort, ev.event_of(c))
        if trial:
            await db().users.update_one({"_id": user["_id"]}, {"$set": {"trial": trial}})
            await notify(user["_id"], ev.access_line(trial["until"]))
    await attach_referral(user, body.ref, body.src)
    return await db().users.find_one({"_id": user["_id"]}), True


@router.post("/auth/logout")
async def logout(response: Response):
    clear_session(response)
    return {"ok": True}


@router.get("/me")
async def me(request: Request, user: dict = Depends(current_user)):
    owner, role = user, "owner"
    level = await bo.level(user)
    target = await bo.view_target(user, request)
    viewing = None
    if target:      # v2.5: a coach or admin looking at a client's hub sees that hub
        owner = target[0]
        b = await db().businesses.find_one({"owner_id": owner["_id"]}, {"name": 1}) or {}
        viewing = {"client_id": owner["_id"], "business_name": b.get("name") or owner.get("name") or owner.get("phone", ""),
                   "owner_name": owner.get("name", ""), "as": level}
    elif user.get("team_of"):
        owner = await db().users.find_one({"_id": user["team_of"]}) or {}
        role = user.get("team_role", "staff")
        if not owner or owner.get("disabled") or not plans.has(owner, "team_logins"):
            return {"blocked": "Your team access is paused. Please ask the business owner.",
                    "user": {"id": user["_id"], "phone": user["phone"], "name": user.get("name", ""), "role": "owner"}}
    ws = owner["_id"]
    business = await db().businesses.find_one({"owner_id": ws}) or {}
    site = await db().sites.find_one({"owner_id": ws}, {"status": 1, "slug": 1, "published_at": 1, "domain": 1})
    leads = await db().leads.count_documents({"owner_id": ws})
    notices = [{"id": n["_id"], "text": n["text"], "at": n["at"].isoformat()}
               async for n in db().notices.find({"user_id": user["_id"], "read": False}).sort("at", -1).limit(5)]
    effective = plans.effective_plan(owner)
    trial = owner.get("trial") or {}
    sources = plans.plan_sources(owner)
    sub = owner.get("sub") or {}
    approvals = await db().approvals.count_documents({"ws": ws, "status": "pending"}) if role != "staff" else 0
    my_tasks = await db().tasks.count_documents({"ws": ws, "assignee_id": user["_id"], "status": "open"})
    from .. import knowledge
    from . import signup_form
    from .dashboard import landing_for
    kh = (await knowledge.completeness_for(ws, business))["percent"] if business else 0
    return {
        "user": {"id": user["_id"], "phone": user["phone"], "name": user.get("name", ""), "email": user.get("email"),
                 # in a client's hub the page is the client's, so the admin menu stays out of it
                 "role": "owner" if viewing else "admin" if level in ("admin", "superadmin") else "coach" if level == "coach" else "owner",
                 "level": level,
                 "plan": owner.get("plan", "free"), "effective_plan": effective, "plan_name": plans.PLANS[effective]["name"],
                 "plan_source": plans.plan_source(owner),
                 "trial_until": trial["until"].isoformat() if trial.get("until") and not plans.open_ended(trial["until"])
                 and sources.get("trial") == effective != owner.get("plan", "free") else None,
                 "access_until": (owner.get("access") or {})[effective].isoformat() if (owner.get("access") or {}).get(effective) else None,
                 "subscription": {"status": sub.get("status"), "paid_until": sub["paid_until"].isoformat() if sub.get("paid_until") else None} if sub else None},
        "workspace": {"role": role, "owner_name": owner.get("name", ""), "is_team": role != "owner"},
        "runs": await runs_status(owner),
        "features": {k: plans.has(owner, k) for k in plans.FEATURES},
        "feature_tiers": {k: v[0] for k, v in plans.FEATURES.items()},
        "feature_info": {k: {"label": m["label"], "what": m["what"], "on": m["on"]} for k, m in plans.META.items()}
        | {x["key"]: {"label": x["label"], "what": x["what"], "on": plans.META[k]["on"]} for k, extra in plans.WITH_PAGE.items() for x in extra},
        "menu": plans.menu_for(owner, role),
        "tiers": {t: {"name": p["name"], "short": p["short"], "price_minor": p["price_minor"], "period": p["period"]} for t, p in plans.PLANS.items()},
        "sites_domain": settings.sites_domain or None,
        "progress": {"profile": bool(business.get("name") and business.get("industry")),
                     "brand": bool((business.get("brand") or {}).get("message")),
                     "site_live": bool(site and site.get("status") == "live"), "first_lead": leads > 0},
        "business_name": business.get("name", ""),
        "site": {"slug": site["slug"], "status": site["status"], "url": site_url(site["slug"])} if site else None,
        "invite_link": invite_link(owner) if role == "owner" and not viewing else None,
        "viewing": viewing,
        "signup_form": await signup_form.state(owner, role, level, viewing),
        "notices": notices,
        "approvals_waiting": approvals,
        "my_open_tasks": my_tasks,
        "knowledge_percent": kh,
        "landing": await landing_for(owner, role, kh),
        "program": {"name": settings.program_name, "speakers": settings.speaker_line},
        **_v23_me(owner),
    }


def _access(owner: dict) -> dict:
    """The timer at the top of the hub, and whether the hub is shut until they pay. `now` is the server's clock, so a phone
    with the wrong time still counts down to the right moment."""
    from .. import billing
    t, code = owner.get("trial") or {}, plans.code_trial(owner)
    return {"code_access": {"until": code["until"].isoformat(), "now": now().isoformat()} if code else None,
            "pay_online": billing.mode() == "razorpay",
            "paywall": {"ended": t.get("reason") == "code"} if plans.walled(owner) else None}


def _v23_me(owner: dict) -> dict:
    """v2.3 (OwnerDesk): the engines and their event days, why a feature is closed (a later event day, or members only),
    the member's access, and the links every member sees (community, support, how to pay)."""
    trial = plans.event_trial(owner)
    locks = {}
    for k, m in plans.META.items():
        if not m["on"] or plans.has(owner, k):
            continue
        if m.get("grants_only"):   # open only to owners the admin has granted it to: no plan or event day opens it
            locks[k] = {"lock": "grant"}
        elif plans.starter_locked(owner, k):   # outside the L0 starter or 3-Day set given at signup: opens once they join
            locks[k] = {"lock": plans.signup_set(owner)}
        elif plans.code_closed(owner, k):      # the access code doesn't open it: opens once they join
            locks[k] = {"lock": "code"}
        elif plans.day_locked(owner, k):
            locks[k] = {"lock": "day", "opens_day": plans.feature_day(k)}
        elif m.get("paid_only") and plans.rank(plans.effective_plan(owner)) >= plans.rank(m["tier"]):
            locks[k] = {"lock": "paid"}
    lite = plans.PLANS["lite"]
    access_until = (owner.get("access") or {}).get("lite")
    return {
        "ui": {"menu": plans.UI.get("menu", "groups")},
        "engines": plans.engines_for(owner),
        "feature_locks": locks,
        "paid": plans.is_paid(owner),
        "starter": plans.starter_only(owner),
        "threeday": plans.threeday_only(owner),
        "event": {"cohort": trial.get("cohort"), "day": plans.event_day(owner), "until": None if plans.open_ended(trial["until"]) else trial["until"].isoformat()} if trial else None,
        **_access(owner),
        "membership": {"name": lite["name"], "price_minor": lite["price_minor"], "price_year_minor": lite.get("price_year_minor", 0),
                       "runs": lite["runs"] + lite.get("extra_runs", 0), "images": lite.get("images", 30),
                       "paid_until": access_until.isoformat() if hasattr(access_until, "isoformat") else None},
        "images": {"allowance": plans.monthly_images(owner)},
        # the community group is for members; support and the payment links are for everyone
        "links": {**{k: plans.UI.get(k, "") for k in ("support_email", "pay_monthly_link", "pay_yearly_link")},
                  "community_link": plans.UI.get("community_link", "") if plans.is_paid(owner) else ""},
    }


class NoticesIn(BaseModel):
    ids: list[str] | None = Field(default=None, max_length=20)  # the notices the owner actually saw; empty = all


@router.post("/notices/read")
async def read_notices(body: NoticesIn | None = None, user: dict = Depends(current_user)):
    query = {"user_id": user["_id"], "read": False}
    if body and body.ids:
        query["_id"] = {"$in": [str(i)[:40] for i in body.ids]}
    await db().notices.update_many(query, {"$set": {"read": True}})
    return {"ok": True}
