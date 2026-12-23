"""
The Business Blueprint (v2.5; "OwnerDesk Business Blueprint: feature spec", 10 Dec 2026): a 9-page A4 plan made from an owner's
13 sign-up answers, for their coach to review, approve and send before the event.

  1. calculate(answers)   code: each engine's status, the priority order, the wording variants (spec section 5)
  2. personalise          one Claude call (ai/blueprint_tasks.py) writes only the short personal fields (section 7)
  3. check                code: shape, lengths, banned words, no new numbers; one retry naming the failures, then the
                          standard text for each field that still fails (section 9). A blueprint is always produced.
  4. document(bp, ...)    library text + calculated data + Claude's fields + the coach's edits, ready to print (section 8)
  5. the coach edits the written fields, sets their name and phone, approves, downloads the PDF, sends (section 10)

The Immediate and Next items come only from the content library (blueprint_library.json): the things owners build on the event
day. Claude never writes them; it fills the three short {slots} inside them. The document never names the event.

blueprints {_id: owner id, owner_id, library_version, version, answers_at, answers_snapshot, calculated, generated,
            fallback_fields, problems, coach_edits {path: text}, coach {name, phone, coach_id}, state draft|approved|sent,
            source ai|standard, model, tokens, cost_inr, created_at, generated_at, approved_at, approved_by, sent_at, sent_by}
"""
import asyncio
import json
import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .db import IST, db, now

log = logging.getLogger("blueprint")

LIB = json.loads((Path(__file__).parent / "blueprint_library.json").read_text())
ORDER: list[str] = LIB["canonical_order"]
STATUS_LABEL: dict[str, str] = LIB["status_labels"]

# the sign-up question behind each engine's status (the options are the library's answers, word for word)
STATUS_Q = {"lead": "q7", "conversion": "q8", "sales": "q9", "operations": "q10", "brand": "q11", "data": "q12"}
# question 13's options → the engine each one is about
TIME_AREA = {"Getting enquiries": "lead", "Replying and quoting": "conversion", "Follow-ups and payments": "sales",
             "Running daily work": "operations", "Marketing and social media": "brand", "Reports and numbers": "data"}
TEAM_LABEL = {"Just me": "Just you", "2–10": "2 to 10 people", "11–30": "11 to 30 people", "More than 30": "More than 30 people"}
CUSTOMER = {"Other businesses": "b2b", "Individual customers": "b2c", "Both": "both"}
CUSTOMER_LABEL = {"b2b": "Other businesses (B2B)", "b2c": "Individual customers (B2C)", "both": "Businesses and individuals"}
TIME_Q = "Which two things take most of your own time?"
SOURCE_Q = "Where do most new customers come from?"

# fixed text (the sample PDF)
TEXT = {
    "eyebrow": "Business Blueprint",
    "based_on": "Your answers to the sign-up questionnaire",
    "callout_title": "Buy your time back.",
    "callout": "That is the aim of this blueprint. Every area you put right hands hours back to you, starting with the two that take the most.",
    "engines_intro": "Every business runs on six engines. Here is where each of yours stands today, based on your answers, and the order we suggest you work on them.",
    "order_note": "First, the two areas you told us take most of your own time. Then the engines that are missing, then those that are partly there, then those already working.",
    "order_none_working": "None of your engines is fully working yet, so each one has room to give you time back.",
    "detail_intro": "For each engine: what you told us, what it means for your business, what needs to happen immediately, and what comes next.",
    "growth_intro": "Every business earns from three numbers. Move any one and revenue moves. Move all three and it multiplies.",
    "growth_rule": "If each of the three numbers improves by 10%, revenue grows by about 33%: 1.1 × 1.1 × 1.1 = 1.33.",
    "plan_intro": "Everything in this blueprint, in priority order. Immediate is what needs to happen first. Next is what follows once it is running.",
    "ready_intro": "Keep these ready. Everything in the Immediate column is built from them.",
    "coach_line": "Your coach will walk you through this blueprint on a call, answer your questions, and help you decide what to start with.",
}
GROWTH_ROWS = [("more_customers", "More customers", "Lead + Conversion"), ("more_repeat_orders", "More repeat orders", "Brand + Sales"),
               ("bigger_orders", "Bigger orders", "Conversion")]

# coach-only panel (never in the PDF)
TALK_TRACK = ("Out of everything here, the Immediate column is what needs to happen first in your business, "
              "and that's exactly what we're building on Saturday.")
READY_REMINDER = "Ask them to keep the \"Before we start\" items ready (page 9)."


class NoForm(Exception):
    """The owner hasn't filled in the sign-up form, so there is nothing to make a blueprint from."""


# ───────────────────────── 1. calculated by code ─────────────────────────
def _status_of(key: str, answer: str) -> str:
    for status, label in LIB["engines"][key]["answers"].items():
        if label == answer:
            return status
    return "missing"


def calculate(answers: dict) -> dict:
    """Spec 5.2: the two engines picked in question 13 (canonical order), then missing, partly there and working ones."""
    statuses = {k: _status_of(k, answers.get(STATUS_Q[k], "")) for k in ORDER}
    picked = {TIME_AREA[a] for a in answers.get("q13") or [] if a in TIME_AREA}
    top = [k for k in ORDER if k in picked]
    rest = [k for k in ORDER if k not in picked]
    priority = top + [k for s in ("missing", "partial", "working") for k in rest if statuses[k] == s]
    customer = CUSTOMER.get(answers.get("q4", ""), "b2b")
    return {"statuses": statuses, "priority": priority, "top": top,
            "variants": {"team": "solo" if answers.get("q3") == "Just me" else "team", "customer": customer}}


def claude_input(answers: dict, calc: dict) -> dict:
    """Spec 7.2: only the questionnaire answers, as the owner saw them. No names or phone numbers."""
    return {"answers": {"business_type": answers.get("q1", ""), "business_one_line": answers.get("q2", ""),
                        "team_size": answers.get("q3", ""), "customer_type": answers.get("q4", ""),
                        "new_customer_source": answers.get("q5", ""), "ai_usage": answers.get("q6", ""),
                        "top_time_areas": [a for a in answers.get("q13") or []]},
            "engines": [{"key": k, "priority": i, "status": calc["statuses"][k], "question": LIB["engines"][k]["question"],
                         "answer": answers.get(STATUS_Q[k], "")} for i, k in enumerate(calc["priority"], 1)]}


# ───────────────────────── 3. the checks (spec section 9) ─────────────────────────
TEXT_FIELDS = ["summary", *[f"engines.{k}.means" for k in ORDER], "slots.qr_places", "slots.sop_example", "slots.target_buyers",
               *[f"growth_how.{k}" for k, _, _ in GROWTH_ROWS]]
FIELDS = ["cover", "findings", *TEXT_FIELDS]   # what falls back as one piece: the cover's two lines, the three findings, each text
WORDS = {"summary": (45, 80), "means": (25, 55), "headline": (0, 9), "detail": (0, 28), "growth_how": (0, 22)}
CHARS = {"product": 45, "audience": 75, "qr_places": 55, "sop_example": 70, "target_buyers": 45}
BANNED = ["saturday", "sunday", "event", "workshop", "webinar", "session", "one-day", "one day", "programme", "program",
          "mentorship", "mentor", "course", "bootcamp", "training", "price", "fee", "offer", "discount", "ownerdesk", "employz",
          "guarantee", "guaranteed"]
# whole words, and their plurals ("events", "fees") too
_BANNED_RX = re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in sorted(BANNED, key=len, reverse=True))
                        + r")(?:s|es)?\b", re.I)


def _words(s: str) -> int:
    return len(s.split())


def _word_range(kind: str) -> tuple[int, int]:
    lo, hi = WORDS[kind]
    return math.ceil(lo * 0.9), int(hi * 1.1 + 1e-9)     # 10% slack on word counts


def text_problems(s: str, digits: set[str] | None) -> list[str]:
    """What every written text must pass: no banned word, no "!", and (for Claude) no number the owner didn't give."""
    out = []
    bad = sorted({m.group(1).lower() for m in _BANNED_RX.finditer(s)})
    if bad:
        out.append("uses words that are not allowed: " + ", ".join(f'"{b}"' for b in bad))
    if "!" in s:
        out.append('has an exclamation mark ("!")')
    if digits is not None:
        new = sorted({d for d in re.findall(r"\d+", s) if d not in digits}, key=int)
        if new:
            out.append("has numbers that are not in the answers: " + ", ".join(new))
    return out


def answer_digits(answers: dict) -> set[str]:
    return set(re.findall(r"\d+", json.dumps(answers, ensure_ascii=False)))


def _get(d: dict, path: str):
    cur = d
    for p in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(p)
        elif isinstance(cur, list) and p.isdigit() and int(p) < len(cur):
            cur = cur[int(p)]
        else:
            return None
    return cur


def _s(v) -> str | None:
    return " ".join(v.split()) if isinstance(v, str) else None


def normalise(raw) -> dict:
    """Claude's answer, cut to the fields the blueprint uses, with the spacing tidied. Missing or wrong types become None."""
    raw = raw if isinstance(raw, dict) else {}
    cover = raw.get("cover") if isinstance(raw.get("cover"), dict) else {}
    found = raw.get("findings") if isinstance(raw.get("findings"), list) else None
    return {"cover": {"product": _s(cover.get("product")), "audience": _s(cover.get("audience"))},
            "summary": _s(raw.get("summary")),
            "findings": None if found is None else [{"headline": _s((f or {}).get("headline")) if isinstance(f, dict) else None,
                                                     "detail": _s((f or {}).get("detail")) if isinstance(f, dict) else None} for f in found],
            "engines": {k: {"means": _s(_get(raw, f"engines.{k}.means"))} for k in ORDER},
            "slots": {k: _s(_get(raw, f"slots.{k}")) for k in ("qr_places", "sop_example", "target_buyers")},
            "growth_how": {k: _s(_get(raw, f"growth_how.{k}")) for k, _, _ in GROWTH_ROWS}}


def check(out: dict, digits: set[str]) -> dict[str, list[str]]:
    """field → what is wrong with it (spec section 9). Empty when every field passes."""
    probs: dict[str, list[str]] = {}

    def bad(field, msg):
        probs.setdefault(field, []).append(msg)

    def words(field, s, kind):
        lo, hi = _word_range(kind)
        n = _words(s)
        if n < lo or n > hi:
            bad(field, f"is {n} words; it must be {WORDS[kind][0] or 'at most'}{' to ' if WORDS[kind][0] else ' '}{WORDS[kind][1]} words")

    def chars(field, s, kind):
        if len(s) > CHARS[kind]:
            bad(field, f"is {len(s)} characters; it must be at most {CHARS[kind]}")

    c = out.get("cover") or {}
    product, audience = c.get("product"), c.get("audience")
    if not product or not audience:
        bad("cover", "product and audience are both needed")
    else:
        chars("cover", product, "product")
        chars("cover", audience, "audience")
        if not audience.startswith("for "):
            bad("cover", 'audience must start with "for "')
        if "." in product:
            bad("cover", "product must not have a full stop")
        for p in text_problems(f"{product} {audience}", digits):
            bad("cover", p)

    found = out.get("findings")
    if not isinstance(found, list) or len(found) != 3:
        bad("findings", "there must be exactly three findings")
    else:
        for i, f in enumerate(found, 1):
            if not f.get("headline") or not f.get("detail"):
                bad("findings", f"finding {i} needs a headline and a detail")
                continue
            words("findings", f["headline"], "headline")
            words("findings", f["detail"], "detail")
            for p in text_problems(f"{f['headline']} {f['detail']}", digits):
                bad("findings", f"finding {i} {p}")

    for field in TEXT_FIELDS:
        s = _get(out, field)
        if not s:
            bad(field, "is missing")
            continue
        if field == "summary":
            words(field, s, "summary")
        elif field.endswith(".means"):
            words(field, s, "means")
        elif field.startswith("growth_how."):
            words(field, s, "growth_how")
        else:
            chars(field, s, field.split(".")[1])
        for p in text_problems(s, digits):
            bad(field, p)
    return probs


# ───────────────────────── the standard text (spec section 9 fallbacks) ─────────────────────────
def _lower_first(s: str) -> str:
    return s[0].lower() + s[1:] if len(s) > 1 and s[1].islower() else s


def _trim(s: str, n: int) -> str:
    """At most n characters, cut at a word: before "for", "to", "in" or "across" when that leaves a clean phrase."""
    s = s.strip()
    if len(s) <= n:
        return s
    head = s[:n + 1]
    cuts = [m.start() for m in re.finditer(r"\s(?:for|to|in|across|with)\s", head)]
    if cuts and cuts[-1] >= 15:
        return head[:cuts[-1]].rstrip(" ,;:-–")
    return head.rsplit(" ", 1)[0].rstrip(" ,;:-–")


def _sentence(s: str) -> str:
    s = s.strip()
    return s if s.endswith((".", "?")) else s + "."


def fallback(field: str, answers: dict, calc: dict):
    one = answers.get("q2", "").strip()
    if field == "cover":
        return {"product": _trim(one.rstrip("."), 60), "audience": ""}
    if field == "summary":
        kind = answers.get("q1", "")
        kind = "" if kind in ("", "Other") else _lower_first(kind) + " "
        team = "You run it on your own" if calc["variants"]["team"] == "solo" else f"You have a team of {TEAM_LABEL.get(answers.get('q3'), answers.get('q3', '')).lower()}"
        return (f"You run a {kind}business: {_sentence(one)} {team}, most new customers come from "
                f"{_lower_first(answers.get('q5', ''))}, and on AI you said: {_sentence(answers.get('q6', ''))} This blueprint turns your "
                "answers into a plan for your business, in the order that gives you the most back first.")
    if field == "findings":
        areas = list(answers.get("q13") or []) + ["", ""]
        third = {"missing": ("Your numbers reach you late.", "To see sales and money owed, you have to ask someone."),
                 "partial": ("The pieces exist, but they are not connected.",
                             "Your numbers sit in different places, and nothing shows the whole picture."),
                 "working": ("You can already see your numbers.", "The next step is every engine feeding into that one view.")}[calc["statuses"]["data"]]
        return [{"headline": f"New customers come mainly through {_lower_first(answers.get('q5', ''))}.",
                 "detail": "That works, but you cannot turn it up when you need more orders."},
                {"headline": "Your own time goes into two places.",
                 "detail": f"{areas[0]}, and {_lower_first(areas[1])}. Both can run on systems instead of on you."},
                {"headline": third[0], "detail": third[1]}]
    if field.startswith("engines."):
        key = field.split(".")[1]
        return LIB["engines"][key]["fallback_means"][calc["statuses"][key]]
    if field.startswith("slots."):
        return LIB["slot_fallbacks"][field.split(".")[1]]
    if field.startswith("growth_how."):
        return LIB["growth"]["fallback_how"][field.split(".")[1]]
    raise KeyError(field)


def _put(d: dict, path: str, value) -> None:
    parts = path.split(".")
    cur = d
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def standard(answers: dict, calc: dict) -> dict:
    """Every field from the standard text: the test writer's answer, and what a field falls back to."""
    out: dict = {}
    for f in FIELDS:
        _put(out, f, fallback(f, answers, calc))
    return out


def merge(attempts: list[tuple[dict, dict]], answers: dict, calc: dict) -> tuple[dict, list[str]]:
    """Each field from the latest attempt where it passed; the standard text where it never did."""
    out: dict = {}
    fell: list[str] = []
    for f in FIELDS:
        for cleaned, probs in reversed(attempts):
            if cleaned is not None and f not in probs and _get(cleaned, f) is not None:
                _put(out, f, _get(cleaned, f))
                break
        else:
            _put(out, f, fallback(f, answers, calc))
            fell.append(f)
    return out, fell


# ───────────────────────── 2. the Claude call ─────────────────────────
async def personalise(answers: dict, calc: dict) -> dict:
    """One Claude call; if it fails the checks, one more with the failures named; then the standard text field by field."""
    from .ai import blueprint_tasks as bt
    from .ai.provider import AIError, ClaudeUsage, complete_claude, live
    from .services import note_ai_failure

    if not live():
        # no Claude (AI_PROVIDER=mock): every field is the standard text, and the record says so
        return {"generated": standard(answers, calc), "fallback_fields": list(FIELDS), "problems": [], "source": "standard",
                "model": "none", "cost_inr": 0.0, "tokens": {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "calls": 0}}
    digits = answer_digits(answers)
    messages = [{"role": "user", "content": bt.user_message(claude_input(answers, calc))}]
    attempts: list[tuple[dict | None, dict]] = []
    usage = ClaudeUsage(model=settings.blueprint_model)
    errors = []
    for i in range(2):
        try:
            raw, u = await complete_claude(bt.SYSTEM, messages, lambda: standard(answers, calc), bt.SCHEMA,
                                           settings.blueprint_model, settings.blueprint_effort, max_tokens=4000)
            usage = usage.add(u)
        except AIError as e:
            log.warning("Blueprint: the Claude call failed (%s)", e)
            await note_ai_failure("Business Blueprint", e)
            errors.append(str(e))
            continue
        cleaned = normalise(raw)
        probs = check(cleaned, digits)
        attempts.append((cleaned, probs))
        if not probs:
            break
        messages = [messages[0], {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)},
                    {"role": "user", "content": bt.retry_message(probs)}]
    generated, fell = merge([a for a in attempts if a[0] is not None], answers, calc)
    cost = round(usage.input_tokens / 1e6 * settings.blueprint_cost_in_per_m + usage.output_tokens / 1e6 * settings.blueprint_cost_out_per_m, 4)
    last = attempts[-1][1] if attempts else {"call": errors}
    return {"generated": generated, "fallback_fields": fell, "problems": [{"field": f, "problems": ps} for f, ps in last.items()],
            "source": "ai", "model": usage.model, "cost_inr": cost,
            "tokens": {"input": usage.input_tokens, "output": usage.output_tokens, "cache_read": usage.cache_read_tokens,
                       "cache_write": usage.cache_write_tokens, "calls": len(attempts) + len(errors)}}


# ───────────────────────── making and keeping it ─────────────────────────
_gate: asyncio.Semaphore | None = None
_gate_loop = None
_running: dict[str, asyncio.Task] = {}


def _semaphore() -> asyncio.Semaphore:
    global _gate, _gate_loop
    loop = asyncio.get_running_loop()
    if _gate is None or _gate_loop is not loop:
        _gate, _gate_loop = asyncio.Semaphore(max(1, settings.blueprint_at_once)), loop
    return _gate


def _iso(at) -> str:
    if not isinstance(at, datetime):
        return ""
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc).isoformat(timespec="milliseconds")


async def _default_coach(owner: dict, by: dict | None) -> dict:
    """The coach whose name and phone go on the blueprint: the one making it, else the owner's first assigned coach."""
    from . import backoffice as bo
    c = await bo.coach_for(by) if by else None
    if not c:
        mine = await bo.coaches_of(owner)
        c = mine[0] if mine else None
    return {"name": c["name"], "phone": c["phone"], "coach_id": c["_id"]} if c else {"name": "", "phone": "", "coach_id": None}


async def generate(owner_id: str, by: dict | None = None, discard_edits: bool = False) -> dict:
    """A new blueprint from the owner's latest answers. The coach's edits stay unless they choose to discard them."""
    from .routers import signup_form as sf
    form = await sf.answers_of(owner_id)
    owner = await db().users.find_one({"_id": owner_id})
    if not form or not owner:
        raise NoForm()
    answers = form["answers"]
    calc = calculate(answers)
    async with _semaphore():
        made = await personalise(answers, calc)
    old = await db().blueprints.find_one({"_id": owner_id}) or {}
    coach = old.get("coach") if (old.get("coach") or {}).get("name") else await _default_coach(owner, by)
    doc = {"_id": owner_id, "owner_id": owner_id, "library_version": LIB["version"], "version": int(old.get("version") or 0) + 1,
           "answers_at": form.get("at"), "answers_snapshot": answers, "calculated": calc, **made,
           "coach_edits": [] if discard_edits else (old.get("coach_edits") or []), "coach": coach, "state": "draft",
           "created_at": old.get("created_at") or now(), "generated_at": now(), "generated_by": (by or {}).get("_id"),
           "approved_at": None, "approved_by": None, "sent_at": old.get("sent_at"), "sent_by": old.get("sent_by")}
    await db().blueprints.replace_one({"_id": owner_id}, doc, upsert=True)
    return doc


async def ensure(owner_id: str, by: dict | None = None) -> dict:
    """The blueprint for these answers: the kept one, or a new one when there is none or the owner has answered again since.
    Two requests at once for the same owner share one Claude call."""
    from .routers import signup_form as sf
    form = await sf.answers_of(owner_id)
    if not form:
        raise NoForm()
    bp = await db().blueprints.find_one({"_id": owner_id})
    if bp and _iso(bp.get("answers_at")) == _iso(form.get("at")):
        return bp
    task = _running.get(owner_id)
    if task is None or task.done():
        task = asyncio.ensure_future(generate(owner_id, by))
        _running[owner_id] = task
        task.add_done_callback(lambda t, k=owner_id: _running.pop(k, None) if _running.get(k) is t else None)
    return await asyncio.shield(task)


def after_submit(owner_id: str) -> None:
    """Called when an owner sends the sign-up form: the draft is written in the background, so it's waiting for the coach."""
    async def run():
        try:
            await ensure(owner_id)
        except Exception:   # the coach's page makes it again on demand
            log.exception("Blueprint for %s: background generation failed", owner_id)
    t = asyncio.ensure_future(run())
    _background.add(t)
    t.add_done_callback(_background.discard)


_background: set[asyncio.Task] = set()


async def drain() -> None:
    """Wait for the blueprints being written in the background (tests; a clean shutdown)."""
    while _background or any(not t.done() for t in _running.values()):
        await asyncio.gather(*list(_background), *[t for t in _running.values() if not t.done()], return_exceptions=True)


# ───────────────────────── the coach's edits ─────────────────────────
EDITABLE = {"cover.product": 60, "cover.audience": 100, "summary": 700,
            **{f"findings.{i}.{p}": n for i in range(3) for p, n in (("headline", 90), ("detail", 240))},
            **{f"engines.{k}.means": 450 for k in ORDER},
            "slots.qr_places": 80, "slots.sop_example": 100, "slots.target_buyers": 70,
            **{f"growth_how.{k}": 200 for k, _, _ in GROWTH_ROWS}}


def label_of(path: str) -> str:
    """The field's name on the coach's screen."""
    parts = path.split(".")
    if parts[0] == "findings":
        return f"Finding {int(parts[1]) + 1}: {parts[2]}"
    if parts[0] == "engines":
        return f"{LIB['engines'][parts[1]]['name']}: what it means"
    return {"cover.product": "Cover title (what they sell)", "cover.audience": "Cover subtitle (who they sell to, starts with “for”)",
            "summary": "Summary", "slots.qr_places": "Lead, Immediate: where their QR code goes",
            "slots.sop_example": "Operations, Immediate: their first SOP (“such as …”)",
            "slots.target_buyers": "Lead, Next: who they could approach nearby",
            "growth_how.more_customers": "Growth number: how more customers come",
            "growth_how.more_repeat_orders": "Growth number: how more repeat orders come",
            "growth_how.bigger_orders": "Growth number: how bigger orders come"}.get(path, path)


def edits_of(bp: dict) -> dict[str, str]:
    """The coach's edits by field path. Kept as a list of {path, text}: database field names can't hold the dots of a path."""
    return {e["path"]: e["text"] for e in bp.get("coach_edits") or [] if isinstance(e, dict) and e.get("path") in EDITABLE}


def final(bp: dict) -> dict:
    """The text the document prints: the coach's edit if there is one, otherwise what was generated (or the standard text)."""
    out = json.loads(json.dumps(bp["generated"], default=str))
    for path, text in edits_of(bp).items():
        if path in EDITABLE:
            parts = path.split(".")
            if parts[0] == "findings":
                out["findings"][int(parts[1])][parts[2]] = text
            else:
                _put(out, path, text)
    return out


def edit_problems(path: str, text: str) -> list[str]:
    if path not in EDITABLE:
        return ["this part can't be edited"]
    out = []
    if len(text) > EDITABLE[path]:
        out.append(f"is too long ({len(text)} characters; at most {EDITABLE[path]})")
    if path == "cover.audience" and text and not text.startswith("for "):
        out.append('must start with "for "')
    if path != "cover.audience" and not text.strip():
        out.append("can't be empty")
    return out + text_problems(text, None)


# ───────────────────────── 4. the document ─────────────────────────
def _fill(item: str, slots: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: slots.get(m.group(1)) or LIB["slot_fallbacks"].get(m.group(1), ""), item)


def items(key: str, calc: dict, slots: dict) -> tuple[list[str], list[str]]:
    """An engine's Immediate and Next items: library text, the variant for this owner, the slots filled."""
    e = LIB["engines"][key]
    now_items = e["immediate"]
    if isinstance(now_items, dict):
        v = calc["variants"]
        now_items = now_items.get(v["team"]) or now_items.get("b2c" if v["customer"] == "b2c" else "b2b")
    return [_fill(x, slots) for x in now_items], [_fill(x, slots) for x in e["next"]]


def keep_ready(calc: dict) -> list[str]:
    k = LIB["keep_ready"]
    v = calc["variants"]
    return [*k["b2c" if v["customer"] == "b2c" else "b2b"], *k["common"], *k[v["team"]], *k["end"]]


def _quote(s: str) -> str:
    return _sentence(s)


def nice_phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 12 and d.startswith("91"):
        return f"+91 {d[2:7]} {d[7:]}"
    return p or ""


def _date(at) -> str:
    t = (at if isinstance(at, datetime) else now())
    t = (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(IST)
    return f"{t.day} {t:%B %Y}"


def document(bp: dict, owner: dict, business: dict) -> dict:
    """Everything the 9 pages print, in order."""
    a, calc = bp["answers_snapshot"], bp["calculated"]
    w = final(bp)
    slots = w["slots"]
    owner_name = owner.get("name") or "Business owner"
    biz = (business or {}).get("name") or ""
    product = w["cover"]["product"]
    coach = bp.get("coach") or {}
    engines = []
    for n, key in enumerate(calc["priority"], 1):
        e = LIB["engines"][key]
        status = calc["statuses"][key]
        lines = [(e["question"], _quote(a.get(STATUS_Q[key], "")))]
        if key == "lead":
            lines.append((SOURCE_Q, _quote(a.get("q5", ""))))
        for area in a.get("q13") or []:
            if TIME_AREA.get(area) == key:
                lines.append((TIME_Q, f"{area} is one of them."))
        now_items, next_items = items(key, calc, slots)
        engines.append({"n": n, "key": key, "name": e["name"], "covers": e["covers"], "status": status, "status_label": STATUS_LABEL[status],
                        "question": e["question"], "answer": _quote(a.get(STATUS_Q[key], "")), "answers": lines,
                        "means": w["engines"][key]["means"], "immediate": now_items, "next": next_items})
    p1, p2 = (LIB["engines"][k]["name"] for k in calc["priority"][:2])
    order_note = TEXT["order_note"] + ("" if any(s == "working" for s in calc["statuses"].values()) else " " + TEXT["order_none_working"])
    return {
        "owner_name": owner_name, "business_name": biz, "product": product, "audience": w["cover"]["audience"],
        "header_right": biz or product, "date": _date(bp.get("approved_at") or bp.get("generated_at")),
        "coach_name": coach.get("name") or "Your coach", "coach_phone": nice_phone(coach.get("phone", "")),
        "facts": [("Prepared for", owner_name), ("Business", a.get("q1", "")),
                  ("Customers", CUSTOMER_LABEL[calc["variants"]["customer"]]),
                  ("Team", TEAM_LABEL.get(a.get("q3", ""), a.get("q3", ""))), ("New customers come from", a.get("q5", "")),
                  ("Use of AI so far", a.get("q6", ""))],
        "summary": w["summary"], "findings": w["findings"], "start": (p1, p2), "order_note": order_note, "engines": engines,
        "growth": [{"number": label, "engines": which, "how": w["growth_how"][k]} for k, label, which in GROWTH_ROWS],
        "growth_now": LIB["growth"]["immediate"], "growth_next": LIB["growth"]["next"],
        "ready": keep_ready(calc), "text": TEXT,
        "filename": f"Business Blueprint - {re.sub(r'[^A-Za-z0-9 &-]+', '', biz or product).strip()[:60] or 'Owner'}.pdf",
    }


def coach_panel(doc: dict) -> dict:
    """Beside the preview, never in the PDF: how to open the call."""
    first = doc["engines"][:2]
    return {"open_with": [{"engine": e["name"], "status": e["status_label"], "answers": [{"q": q, "a": x} for q, x in e["answers"]]}
                          for e in first],
            "build_heading": "What we build on Saturday",
            "build": [{"engine": e["name"], "items": e["immediate"]} for e in doc["engines"]] + [{"engine": "Growth number", "items": [doc["growth_now"]]}],
            "talk_track": TALK_TRACK, "reminder": READY_REMINDER}


def view(bp: dict, doc: dict) -> dict:
    """For the coach's editor: the state, every editable field with its text and whether it is the standard text, the panel."""
    w = final(bp)
    gen = bp["generated"]
    fell = set(bp.get("fallback_fields") or [])
    edits = edits_of(bp)

    def group(path: str) -> str:
        return path.split(".")[0] if path.split(".")[0] in ("cover", "findings") else path

    fields = [{"path": p, "label": label_of(p), "text": _get(w, p) or "", "generated": _get(gen, p) or "", "edited": p in edits,
               "standard": group(p) in fell and p not in edits, "max": EDITABLE[p]} for p in EDITABLE]
    return {"state": bp.get("state", "draft"), "version": bp.get("version", 1), "library_version": bp.get("library_version"),
            "source": bp.get("source"), "model": bp.get("model"), "fallback_fields": sorted(fell),
            "generated_at": _iso(bp.get("generated_at")), "approved_at": _iso(bp.get("approved_at")) or None,
            "sent_at": _iso(bp.get("sent_at")) or None, "coach": {"name": (bp.get("coach") or {}).get("name", ""),
                                                                    "phone": (bp.get("coach") or {}).get("phone", "")},
            "fields": fields, "document": {k: v for k, v in doc.items() if k != "text"}, "panel": coach_panel(doc),
            "overflow": bool(bp.get("overflow"))}


async def ensure_indexes() -> None:
    await db().blueprints.create_index("state")
