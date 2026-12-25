"""
v2.5 sign-up form: the 15 questions a new owner answers after signing up and filling in their business info (on the welcome
call before the Business AI one-day event). Their coach uses the answers to prepare a blueprint for the business. Only coaches
and the OwnerDesk team download the answers as a PDF (from the client's page) and share it with the client; the owner can't.

The wording is the on-screen wording approved by Akshat ("OwnerDesk Sign-up Form: On-Screen Wording", Dec 9, 2026).

Owner:  GET  /api/signup-form          the questions, their answers so far, whether it's done
        POST /api/signup-form          {answers}  every question answered; question 13 exactly two picks
        POST /api/signup-form/skip     {answers}  finish later: the answers so far are kept, and the hub opens without them
Coach:  GET  /api/coach/clients/{id}/signup-form       the answers (coach.py)
        GET  /api/coach/clients/{id}/signup-form.pdf   the answers as a PDF

signup_form_drafts {_id: ws, answers (any of them), at}   skipped for now; gone once the form is sent
signup_forms {_id: ws, answers {q1..q15}, at, by}   (forms sent before q14 and q15 existed show them as "Not answered")
"""
from datetime import datetime, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db import db, now
from ..security import current_user

router = APIRouter(prefix="/api")

# Owners created from this moment are asked on their first login; older owners can still fill it in from the menu.
REQUIRED_FROM = datetime(2026, 12, 9, tzinfo=timezone.utc)

INTRO = {"title": "Tell us about your business", "intro": "15 quick questions. About 3 minutes.",
         "second": "Your coach uses your answers to prepare a blueprint for your business before the event.", "button": "Start"}
CLOSING = {"title": "Thank you. Your answers are in.", "line": "Your coach will call you before the event to walk you through your blueprint.",
           "button": "Go to my OwnerDesk"}
SECTIONS = [
    {"title": "About your business", "line": "", "questions": [
        {"id": "q1", "text": "What kind of business do you run?", "kind": "one",
         "options": ["Manufacturing", "Trading or distribution", "Retail or D2C", "Clinic or healthcare", "Services", "Other"]},
        {"id": "q2", "text": "In one line, what do you sell and to whom?", "kind": "text",
         "example": "We make packaging boxes for food companies in Gujarat."},
        {"id": "q3", "text": "How many people work in the business?", "kind": "one", "options": ["Just me", "2–10", "11–30", "More than 30"]},
        # added 10 Dec 2026, after the first 13 (their ids follow on, so q1..q13 keep their meaning for the blueprint and X-Ray)
        {"id": "q14", "text": "What is your business's yearly revenue, roughly?", "kind": "one",
         "options": ["Less than ₹25 lakh", "₹25 lakh – ₹1 crore", "₹1 – 5 crore", "₹5 – 25 crore", "More than ₹25 crore", "Prefer not to say"]},
        {"id": "q15", "text": "How long have you been running this business?", "kind": "one",
         "options": ["Less than 1 year", "1–3 years", "3–5 years", "5–10 years", "More than 10 years"]},
        {"id": "q4", "text": "Who do you mainly sell to?", "kind": "one", "options": ["Other businesses", "Individual customers", "Both"]},
        {"id": "q5", "text": "Where do most of your new customers come from today?", "kind": "one",
         "options": ["Referrals", "IndiaMART or JustDial", "Website or social media", "Walk-ins", "Sales team or dealers"]},
        {"id": "q6", "text": "Have you used any AI tool in your business yet?", "kind": "one",
         "options": ["Not yet", "Tried ChatGPT a few times", "I use AI regularly"]},
    ]},
    {"title": "Your business today", "line": "Pick the option closest to how things are today. There are no right or wrong answers.", "questions": [
        {"id": "q7", "text": "Does your website bring you enquiries?", "kind": "one", "options": ["No website", "Have one, but no enquiries", "Yes, every month"]},
        {"id": "q8", "text": "When a new enquiry comes, how soon does it get a reply?", "kind": "one", "options": ["Next day or later", "Same day", "Within minutes"]},
        {"id": "q9", "text": "How do you keep track of follow-ups?", "kind": "one", "options": ["From memory", "Diary, WhatsApp or Excel", "A CRM or software"]},
        {"id": "q10", "text": "If you are away for a week, what happens to the work?", "kind": "one", "options": ["It stops", "It slows down", "It runs normally"]},
        {"id": "q11", "text": "How often does your business post on social media?", "kind": "one", "options": ["Never or rarely", "Sometimes", "Every week"]},
        {"id": "q12", "text": "How do you find out this month’s sales and money owed?", "kind": "one",
         "options": ["I ask someone", "I check Tally or Excel myself", "I see it on one dashboard"]},
    ]},
    {"title": "Your time", "line": "Pick exactly two.", "questions": [
        {"id": "q13", "text": "Which two of these take most of your own time?", "kind": "two",
         "options": ["Getting enquiries", "Replying and quoting", "Follow-ups and payments", "Running daily work", "Marketing and social media",
                     "Reports and numbers"]},
    ]},
]
QUESTIONS = [q for s in SECTIONS for q in s["questions"]]
MESSAGES = {"skipped": "Please pick one option to continue.", "two": "Please pick exactly two.", "text": "Please write a line to continue."}


def clean(answers: dict) -> dict:
    """Every question answered with one of its options (question 2: a line of text; question 13: exactly two picks)."""
    out = {}
    for q in QUESTIONS:
        a = answers.get(q["id"])
        if q["kind"] == "text":
            a = " ".join(str(a or "").split())[:300]
            if len(a) < 3:
                raise HTTPException(400, {"code": "missing", "question": q["id"], "message": MESSAGES["text"]})
        elif q["kind"] == "two":
            picks = list(dict.fromkeys(a if isinstance(a, list) else []))
            if len(picks) != 2 or any(p not in q["options"] for p in picks):
                raise HTTPException(400, {"code": "two", "question": q["id"], "message": MESSAGES["two"]})
            a = picks
        elif a not in q["options"]:
            raise HTTPException(400, {"code": "missing", "question": q["id"], "message": MESSAGES["skipped"]})
        out[q["id"]] = a
    return out


async def answers_of(ws: str) -> dict | None:
    return await db().signup_forms.find_one({"_id": ws})


async def state(owner: dict, role: str, level: str | None, viewing) -> dict:
    """For /api/me: whether this owner still has to fill in the form (new owners only; never their team, coaches or admins)."""
    if role != "owner" or level or viewing:
        return {"done": False, "required": False, "skipped": False}
    done = bool(await db().signup_forms.find_one({"_id": owner["_id"]}, {"_id": 1}))
    created = owner.get("created_at")
    if created and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    skipped = not done and bool(await db().signup_form_drafts.find_one({"_id": owner["_id"]}, {"_id": 1}))
    return {"done": done, "required": not done and not skipped and bool(created and created >= REQUIRED_FROM), "skipped": skipped}


def _questions_view() -> dict:
    return {"intro": INTRO, "closing": CLOSING, "sections": SECTIONS, "messages": MESSAGES}


async def _owner_only(user: dict) -> dict:
    from .. import backoffice as bo
    if user.get("team_of") or await bo.level(user):
        raise HTTPException(403, "Only the business owner fills in the sign-up form.")
    return user


@router.get("/signup-form")
async def get_form(user: dict = Depends(current_user)):
    await _owner_only(user)
    d = await answers_of(user["_id"]) or {}
    draft = {} if d else await db().signup_form_drafts.find_one({"_id": user["_id"]}) or {}
    return {**_questions_view(), "answers": (d or draft).get("answers") or {}, "done": bool(d), "at": d["at"].isoformat() if d.get("at") else None}


class FormIn(BaseModel):
    answers: dict = Field(default_factory=dict)


@router.post("/signup-form")
async def save_form(body: FormIn, user: dict = Depends(current_user)):
    await _owner_only(user)
    answers = clean(body.answers)
    await db().signup_forms.replace_one({"_id": user["_id"]}, {"_id": user["_id"], "answers": answers, "at": now(), "by": user["_id"]}, upsert=True)
    await db().signup_form_drafts.delete_one({"_id": user["_id"]})
    from ..services import track
    await track("signup_form_done", user["_id"])
    from .. import blueprint
    blueprint.after_submit(user["_id"])   # the Business Blueprint is written in the background, ready for the coach
    return {"done": True, "closing": CLOSING}


def clean_draft(answers: dict) -> dict:
    """The usable answers of a form that isn't finished; anything else is dropped, never refused."""
    out = {}
    for q in QUESTIONS:
        a = answers.get(q["id"])
        if q["kind"] == "text":
            a = " ".join(a.split())[:300] if isinstance(a, str) else ""
        elif q["kind"] == "two":
            a = [p for p in dict.fromkeys(x for x in a if isinstance(x, str)) if p in q["options"]][:2] if isinstance(a, list) else []
        elif not isinstance(a, str) or a not in q["options"]:
            a = ""
        if a:
            out[q["id"]] = a
    return out


@router.post("/signup-form/skip")
async def skip_form(body: FormIn, user: dict = Depends(current_user)):
    """Finish later: the event's sign-up goes on without the questions. A form already sent stays as it is."""
    await _owner_only(user)
    if not await answers_of(user["_id"]):
        await db().signup_form_drafts.replace_one({"_id": user["_id"]}, {"_id": user["_id"], "answers": clean_draft(body.answers), "at": now()}, upsert=True)
        from ..services import track
        await track("signup_form_skipped", user["_id"])
    return {"skipped": True}


# ───────────────────────── for the coach: the answers, and the PDF ─────────────────────────
def rows(answers: dict) -> list[tuple[str, str, str]]:
    """(section, "n. question", answer) for every question, in order."""
    out, n = [], 0
    for s in SECTIONS:
        for q in s["questions"]:
            n += 1
            a = answers.get(q["id"])
            out.append((s["title"], f"{n}. {q['text']}", ", ".join(a) if isinstance(a, list) else (a or "Not answered")))
    return out


def pdf(answers: dict, at: datetime | None, business: str, owner_name: str, phone: str, city: str) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Sign-up form — {business or owner_name}", author="OwnerDesk")
    ink, muted, line = HexColor("#1d1d1b"), HexColor("#6b6b66"), HexColor("#dedcd4")
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=ink, spaceAfter=3)
    sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=9.5, leading=13, textColor=muted)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=ink, spaceBefore=10, spaceAfter=4)
    q = ParagraphStyle("q", fontName="Helvetica", fontSize=9.5, leading=13, textColor=muted)
    a = ParagraphStyle("a", fontName="Helvetica-Bold", fontSize=10, leading=13.5, textColor=ink)
    who = " · ".join(x for x in (owner_name, phone, city) if x)
    story = [Paragraph(escape(f"Sign-up form — {business or owner_name or 'Business owner'}"), h1),
             Paragraph(escape(who), sub),
             Paragraph(escape(f"Filled in {at.strftime('%d %b %Y') if at else '—'}. Use it to prepare their blueprint before the event."), sub)]
    current = None
    for section, question, answer in rows(answers):
        if section != current:
            current = section
            story.append(Paragraph(escape(section), h2))
        t = Table([[Paragraph(escape(question), q), Paragraph(escape(answer), a)]], colWidths=[95 * mm, 79 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(t)
    story.append(Spacer(1, 8))
    doc.build(story)
    return buf.getvalue()


async def ensure_indexes() -> None:
    return None
