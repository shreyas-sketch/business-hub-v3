"""
The Monday profit note (feature profit_note, agent "profit_note"): every Monday 09:30 India time, what the owner kept last
week, what is overdue, and one job for today. A WhatsApp message with a link; the voice note plays on the page.
(WhatsApp has no approved template with audio, so a business can't start a chat with a voice note.)

Every number is worked out here by code. No AI is asked anything; only the finished words are read aloud (speech.py).

    kept = sales (without GST) × (100 − spend_per_100) / 100 − monthly_costs × 12 / 52

Sales of a week: what the owner typed for it, or else the sales book (hub invoices, Razorpay, uploaded sales sheets).
With neither, the profit is unknown and the note asks for the sales. It is never guessed.

The team never sees any of this: the page needs the owner role, and the notice and the activity line carry no amounts.

profit_setup {_id: ws, ws, spend_per_100, monthly_costs (₹), lang en|hi, seen_at, updated_at}
profit_weeks {_id: "<ws>:<Monday>", ws, from, sales (₹, typed) , done {ref, kind, …the job, at}, sent_at, whatsapp}
profit_listen {_id: sha256 of the link's code, ws, from, to, lang, script, lines, data, mime, tries, expires_at}   what Monday's private link plays
profit_audio {_id: ws, ws, hash, mime, data, day, made}   the latest voice note only
"""
import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta

from . import salesbook, speech
from .agents import catalog, jobs
from .agents.catalog import Skip
from .ai_team import _ist_day, last_week, rupees
from .config import settings
from .db import IST, db, now
from .messaging import whatsapp_template
from .services import notify

log = logging.getLogger("hub")

KEY = "profit_note"
QUOTE_WAIT_DAYS = 2       # a quotation sent this long ago with no answer is worth a call
QUOTE_OLD_DAYS = 45       # older than this it is no longer a live quotation
DONE_REST_DAYS = 7        # a job the owner ticked off isn't given again for a week
QUIET_DAYS = 28           # no sales and the page not opened for this long: stop messaging
VOICES_A_DAY = 15
LISTEN_DAYS = 7           # Monday's private link plays without a login for this long
LISTEN_TRIES = 5


# ───────────────────────── numbers ─────────────────────────
def week_of(at: datetime | None = None, back: int = 0) -> tuple[date, date]:
    """(Monday, Sunday) of the last full week, or `back` weeks before it."""
    start, _ = last_week(at or now())
    monday = _ist_day(start) - timedelta(days=7 * back)
    return monday, monday + timedelta(days=6)


async def sales_for(ws: str, weeks: list[tuple[date, date]]) -> list[dict]:
    """[{amount, source typed|records|None, gst_unknown}] for each week, in order."""
    typed = {w["_id"]: w.get("sales") async for w in db().profit_weeks.find({"_id": {"$in": [f"{ws}:{a}" for a, _ in weeks]}})}
    rows = await salesbook.history(ws, since=min(a for a, _ in weeks))
    out = []
    for a, b in weeks:
        mine = [r for r in rows if a.isoformat() <= r["date"] <= b.isoformat()]
        book = round(sum(r["amount"] - (r["gst"] or 0) for r in mine), 2) if mine else None
        t = typed.get(f"{ws}:{a}")
        out.append({"amount": t if t is not None else book, "source": "typed" if t is not None else "records" if mine else None,
                    "records": book, "gst_unknown": t is None and any(r["gst"] is None for r in mine)})
    return out


def work_out(sales: float | None, setup: dict) -> dict | None:
    """What was kept of a week's sales, and the weekly sales that cover the costs."""
    if sales is None:
        return None
    left = (100 - float(setup["spend_per_100"])) / 100
    fixed = float(setup["monthly_costs"]) * 12 / 52
    direct = sales * (1 - left)
    return {"sales": round(sales), "direct": round(direct), "fixed": round(fixed), "kept": round(sales - direct - fixed),
            "break_even": round(fixed / left)}


# ───────────────────────── what is waiting, and the one job ─────────────────────────
async def overdue(ws: str, today: date) -> dict:
    rows = [d async for d in db().dues.find({"ws": ws, "status": "due", "due_date": {"$lt": today.isoformat()}}).limit(2000)]
    groups: dict[str, dict] = {}
    for d in rows:
        g = groups.setdefault(salesbook.customer_key(d.get("customer", ""), d.get("phone", "")),
                              {"name": d.get("customer") or "a customer", "phone": d.get("phone") or "", "paise": 0, "since": d["due_date"]})
        g["paise"] += int(d.get("amount") or 0)
        g["since"] = min(g["since"], d["due_date"])
        g["phone"] = g["phone"] or d.get("phone") or ""
    people = sorted(({"key": k, "name": g["name"], "phone": g["phone"], "amount": round(g["paise"] / 100, 2), "since": g["since"]}
                     for k, g in groups.items() if g["paise"] > 0), key=lambda g: -g["amount"])
    return {"total": round(sum(p["amount"] for p in people), 2), "customers": len(people), "people": people}


async def open_quotes(ws: str, today: date) -> list[dict]:
    out = []
    async for q in db().quotes.find({"ws": ws, "kind": "quote", "status": "sent"}).sort("created_at", -1).limit(500):
        sent = q.get("sent_on") or _ist_day(q["created_at"]).isoformat()
        age = (today - date.fromisoformat(sent)).days
        total = float((q.get("totals") or {}).get("total") or 0)
        if total > 0 and QUOTE_WAIT_DAYS <= age <= QUOTE_OLD_DAYS:
            c = q.get("customer") or {}
            out.append({"id": q["_id"], "name": c.get("name") or "a customer", "phone": c.get("phone") or "", "amount": round(total, 2), "days": age})
    return sorted(out, key=lambda q: -q["amount"])


async def pick_job(ws: str, owes: dict, today: date, business: str) -> dict:
    """The one job for today: the most overdue money, else the biggest unanswered quotation, else a referral."""
    recent = (today - timedelta(days=DONE_REST_DAYS)).isoformat()
    done = {(w.get("done") or {}).get("ref") async for w in db().profit_weeks.find({"ws": ws, "done.day": {"$gt": recent}})}
    for p in owes["people"]:
        ref = f"due:{p['key']}"
        if ref not in done:
            return {"ref": ref, "kind": "due", "name": p["name"], "phone": p["phone"], "amount": p["amount"],
                    "message": f"Hello {p['name']}, a gentle reminder that {rupees(p['amount'])} is pending with {business}. "
                               "Could you please share when we can expect the payment? Thank you!"}
    for q in await open_quotes(ws, today):
        ref = f"quote:{q['id']}"
        if ref not in done:
            return {"ref": ref, "kind": "quote", "name": q["name"], "phone": q["phone"], "amount": q["amount"],
                    "message": f"Hello {q['name']}, did you get a chance to look at the quotation from {business}? "
                               "I'm happy to answer any questions. Shall we go ahead?"}
    return {"ref": "referral", "kind": "referral", "name": "", "phone": "", "amount": None,
            "message": f"Hello! It was a pleasure working with you. If a friend or family member needs something similar, please share "
                       f"our number. We'll take good care of them. Thank you! {business}"}


# ───────────────────────── the words ─────────────────────────
WORDS = {"en": ("crore", "lakh", "thousand", "hundred"), "hi": ("करोड़", "लाख", "हज़ार", "सौ")}


def say(amount: float, lang: str = "en") -> str:
    """₹3,82,400 → '3 lakh 82 thousand': the way it's spoken, rounded for the ear."""
    n = abs(float(amount))
    step = 10 if n < 1_000 else 100 if n < 10_000 else 1_000 if n < 1_00_00_000 else 1_00_000
    n = int(n / step + 0.5) * step
    parts = []
    for size, word in zip((1_00_00_000, 1_00_000, 1_000, 100), WORDS[lang]):
        if n >= size and not (size == 100 and n % 100):     # 850 is said as a number, 800 as "8 hundred"
            parts.append(f"{n // size} {word}")
            n %= size
    if n or not parts:
        parts.append(str(n))
    return " ".join(parts)


def _job_line(job: dict, lang: str, money) -> str:
    if lang == "hi":
        return {"due": lambda: f"आज का एक काम: {job['name']} को फ़ोन करें, जिनसे {money(job['amount'])} आने बाकी हैं।",
                "quote": lambda: f"आज का एक काम: {job['name']} को फ़ोन करें। {money(job['amount'])} के कोटेशन का जवाब अभी नहीं आया है।",
                "referral": lambda: "आज का एक काम: किसी एक खुश ग्राहक से कहें कि वे आपका नंबर आगे बताएँ।"}[job["kind"]]()
    return {"due": lambda: f"Your one job today: call {job['name']}, who owes you {money(job['amount'])}.",
            "quote": lambda: f"Your one job today: call {job['name']}, who hasn't answered your quotation for {money(job['amount'])}.",
            "referral": lambda: "Your one job today: ask one happy customer to share your number."}[job["kind"]]()


def sentences(note: dict, lang: str, voice: bool) -> list[str]:
    """The note's sentences. `voice` says amounts in words; written ones use ₹."""
    hi = lang == "hi"
    if voice:
        def money(x): return f"{say(x, lang)} {'रुपये' if hi else 'rupees'}"
    else:
        def money(x): return rupees(round(x))
    p, prev, owes = note["profit"], note["previous"], note["overdue"]
    out = []
    if p is None:
        out.append("पिछले हफ़्ते की बिक्री लिख दें, फिर मैं बताऊँगी कि आपके पास कितना बचा।" if hi
                   else "Type last week's sales and you'll see how much you kept.")
    elif p["kept"] >= 0:
        out.append(f"पिछले हफ़्ते आपने लगभग {money(p['sales'])} की बिक्री की, और खर्चों के बाद लगभग {money(p['kept'])} बचे।" if hi
                   else f"Last week you sold about {money(p['sales'])}, and kept about {money(p['kept'])} after your costs.")
    else:
        out.append(f"पिछले हफ़्ते बिक्री लगभग {money(p['sales'])} रही, पर खर्च ज़्यादा था, इसलिए लगभग {money(-p['kept'])} कम पड़े। "
                   f"खर्च निकालने के लिए हफ़्ते में लगभग {money(p['break_even'])} की बिक्री चाहिए।" if hi
                   else f"Last week you sold about {money(p['sales'])}, but your costs were higher, so you were short by about {money(-p['kept'])}. "
                        f"You need about {money(p['break_even'])} of sales a week to cover your costs.")
    if p and prev:
        diff = p["kept"] - prev["kept"]
        if abs(diff) >= 100:
            out.append(f"यह उससे पहले वाले हफ़्ते से {money(abs(diff))} {'ज़्यादा' if diff > 0 else 'कम'} है।" if hi
                       else f"That is {money(abs(diff))} {'better' if diff > 0 else 'lower'} than the week before.")
    if owes["total"] > 0:
        n = owes["customers"]
        out.append(f"{n} {'ग्राहक' if n == 1 else 'ग्राहकों'} से {money(owes['total'])} की तारीख निकल चुकी है।" if hi
                   else f"{money(owes['total'])} is overdue from {n} {'customer' if n == 1 else 'customers'}.")
    out.append(_job_line(note["job"], lang, money))
    return [s[:1].upper() + s[1:] for s in out]


def script(note: dict, lang: str, first_name: str) -> str:
    """What the voice says."""
    hello = f"Namaste {first_name}.".replace(" .", ".") if lang == "en" else f"नमस्ते {first_name}।".replace(" ।", "।")
    bye = "The message is ready below. Have a good week!" if lang == "en" else "मैसेज नीचे तैयार है। आपका हफ़्ता अच्छा रहे!"
    return " ".join([hello, *sentences(note, lang, True), bye])


# ───────────────────────── the note ─────────────────────────
async def get_setup(ws: str) -> dict | None:
    return await db().profit_setup.find_one({"_id": ws})


async def suggested_costs(ws: str) -> float:
    """The monthly costs already in the Business Brain, to start the setup from."""
    b = await db().businesses.find_one({"owner_id": ws}, {"money.fixed_costs": 1}) or {}
    return round(sum(float(c.get("amount") or 0) for c in (b.get("money") or {}).get("fixed_costs") or []))


async def build(owner: dict, setup: dict, at: datetime | None = None) -> dict:
    ws, at = owner["_id"], at or now()
    today = at.astimezone(IST).date()
    week, before = week_of(at), week_of(at, 1)
    this, last = await sales_for(ws, [week, before])
    b = await db().businesses.find_one({"owner_id": ws}, {"name": 1}) or {}
    owes = await overdue(ws, today)
    saved = await db().profit_weeks.find_one({"_id": f"{ws}:{week[0]}"}) or {}
    done = saved.get("done")
    job = {k: v for k, v in done.items() if k not in ("at", "day")} if done else await pick_job(ws, owes, today, b.get("name") or "us")
    note = {"from": week[0].isoformat(), "to": week[1].isoformat(), "sales": this, "profit": work_out(this["amount"], setup),
            "previous": work_out(last["amount"], setup), "overdue": {"total": owes["total"], "customers": owes["customers"]},
            "job": job, "done_at": done["at"].isoformat() if done else None,
            "sent_at": saved["sent_at"].isoformat() if saved.get("sent_at") else None, "whatsapp": bool(saved.get("whatsapp"))}
    lang = setup.get("lang") or "en"
    first = (owner.get("name") or "").split(" ")[0]
    note["script"] = script(note, lang, first)
    note["lines"] = sentences(note, lang, False)
    return note


async def view(owner: dict) -> dict:
    ws = owner["_id"]
    setup = await get_setup(ws)
    out = {"setup": None, "note": None, "voice": speech.available(), "on": await jobs.is_on_for(owner, KEY),
           "suggested_costs": await suggested_costs(ws) if not setup else None}
    if setup:
        out["setup"] = {k: setup.get(k) for k in ("spend_per_100", "monthly_costs", "lang")}
        out["note"] = await build(owner, setup)
    return out


async def audio(owner: dict, setup: dict, note: dict) -> tuple[bytes, str]:
    """The voice note for these exact words: made once, then kept until the words change."""
    ws, lang = owner["_id"], setup.get("lang") or "en"
    digest = hashlib.sha256(f"{lang}|{note['script']}".encode()).hexdigest()
    have = await db().profit_audio.find_one({"_id": ws}) or {}
    if have.get("hash") == digest:
        return bytes(have["data"]), have["mime"]
    day = now().astimezone(IST).date().isoformat()
    made = have.get("made", 0) if have.get("day") == day else 0
    if made >= VOICES_A_DAY:
        raise speech.SpeechError("daily limit")
    data, mime = await speech.speak(note["script"], lang)
    await db().profit_audio.update_one({"_id": ws}, {"$set": {"ws": ws, "hash": digest, "mime": mime, "data": data, "day": day, "made": made + 1}},
                                       upsert=True)
    return data, mime


# ───────────────────────── the private link (no login) ─────────────────────────
def _code_id(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def make_link(ws: str, setup: dict, note: dict, sound: tuple[bytes, str] | None) -> str:
    """A code that plays this one note, as it is now, for LISTEN_DAYS. Only its hash is stored."""
    code = secrets.token_urlsafe(18)
    await db().profit_listen.insert_one({
        "_id": _code_id(code), "ws": ws, "from": note["from"], "to": note["to"], "lang": setup.get("lang") or "en", "script": note["script"],
        "lines": note["lines"], "data": sound[0] if sound else None, "mime": sound[1] if sound else None, "tries": 0,
        "expires_at": now() + timedelta(days=LISTEN_DAYS)})
    return code


async def from_link(code: str) -> dict | None:
    return await db().profit_listen.find_one({"_id": _code_id(code), "expires_at": {"$gt": now()}})


async def link_audio(doc: dict) -> tuple[bytes, str]:
    if doc.get("data"):
        return bytes(doc["data"]), doc["mime"]
    # the voice engine was down on Monday: made on the first listen, a few tries at most
    got = await db().profit_listen.find_one_and_update({"_id": doc["_id"], "tries": {"$lt": LISTEN_TRIES}}, {"$inc": {"tries": 1}})
    if not got:
        raise speech.SpeechError("too many tries")
    data, mime = await speech.speak(doc["script"], doc["lang"])
    await db().profit_listen.update_one({"_id": doc["_id"]}, {"$set": {"data": data, "mime": mime}})
    return data, mime


# ───────────────────────── Monday ─────────────────────────
async def runner(owner: dict, run: dict):
    ws = owner["_id"]
    setup = await get_setup(ws)
    if not setup:
        raise Skip("The profit note isn't set up yet.")
    note = await build(owner, setup, run["at"])
    seen = setup.get("seen_at") or setup["updated_at"]
    if note["profit"] is None and run["at"] - seen > timedelta(days=QUIET_DAYS):
        raise Skip("No sales added and the page hasn't been opened for 4 weeks, so no message was sent.")
    sent = await send(owner, setup, note)
    await db().profit_weeks.update_one({"_id": f"{ws}:{note['from']}"}, {"$set": {
        "ws": ws, "from": note["from"], "sent_at": now(), "whatsapp": sent}}, upsert=True)
    await notify(ws, "Your Monday profit note is ready.")
    # the activity log is open to managers too, so it carries no amounts
    return "Your Monday profit note is ready." + ("" if sent else " (Shown in the hub; the WhatsApp message didn't go out.)")


async def send(owner: dict, setup: dict, note: dict) -> bool:
    """The note to the owner's own WhatsApp, with its private link: on Mondays, or when the owner presses "Send to my WhatsApp now"."""
    ws, sound = owner["_id"], None
    try:
        sound = await audio(owner, setup, note)      # ready before the owner taps; if it fails, the page tries again
    except Exception as e:  # noqa: BLE001 — the written note still goes out
        log.warning("profit note voice not ready: %s", str(e)[:200])
    b = await db().businesses.find_one({"owner_id": ws}, {"name": 1}) or {}
    listen = "अपना वॉइस नोट सुनें" if setup.get("lang") == "hi" else "Listen to your voice note"
    business, words = b.get("name") or "your business", " ".join(note["lines"])
    own = settings.aisensy_profit_note_campaign
    code, buttons = await make_link(ws, setup, note, sound), None
    if own:      # its own template: the code goes into the template's "Listen now" button (…/listen/{{1}})
        buttons = [{"type": "button", "sub_type": "url", "index": 0, "parameters": [{"type": "text", "text": code}]}]
        campaign, params = own, [(owner.get("name") or "").split(" ")[0] or "there", business, words]
    else:
        campaign = settings.aisensy_owner_alert_campaign or settings.aisensy_digest_campaign
        params = [business, f"{words} {listen}: {settings.app_url.rstrip('/')}/listen/{code}"]
    sent = await whatsapp_template(owner["phone"], campaign, owner.get("name", ""), params, KEY, buttons=buttons)
    return bool(sent.get("sent"))


async def _ready(owners: list[dict]) -> set:
    return set(await db().profit_setup.distinct("_id", {"_id": {"$in": [o["_id"] for o in owners]}}))


catalog.register(KEY, {
    "name": "Monday profit note", "feature": KEY, "trigger": "schedule", "group": "alerts",
    "what": "Every Monday, a WhatsApp message with a voice note to play: what you kept last week, what's overdue, and one job for today.",
    "when": "Every Monday at 9:30am, once you've set it up",
    "schedule": {"every": "week", "weekday": 0, "at": "09:30", "grace_hours": 8}, "ready": _ready}, runner)
