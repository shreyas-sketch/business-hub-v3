"""
Admin → Reports: what the participants did between two dates, on screen and as an Excel file.

- Who is counted: business owners only. Team logins, coaches and admins are left out. Pick one event batch or everyone, and either
  every account that existed by the last day or only the accounts opened in the dates.
- Each step ("Website created") shows how many of them did it in the dates, how many have done it so far (up to the last day),
  and who has and hasn't.
- Every other feature is listed too, from the AI runs and activity the hub records, under its menu name.

Steps are read from the saved record where there is one (a website made by the live-event pack logs no activity), and from the
activity log otherwise. Work a coach or an agent did in a participant's hub counts as that participant's. Days are India time.
"""
import asyncio
import io
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..db import IST, db
from ..security import require_admin
from ..services import track
from .crm import _cell
from .onboarding import AGENT_NAMES, _access, _agent_name, _mobile

router = APIRouter(prefix="/api/admin/reports", dependencies=[Depends(require_admin)])

CHUNK = 1000
LOG_LIMIT = 50_000      # rows in the Excel activity log; the file says so when there were more
PARTICIPANTS = {"team_of": {"$in": [None, ""]}, "role": {"$nin": ["admin", "coach"]}}


def _event(*types: str, **match) -> tuple:
    return "events", "user_id", "at", {"type": {"$in": list(types)}, **match}


# (key, what the admin reads, group, records that show it: (collection, owner field, date field, which ones))
STEPS = [
    ("login", "Logged in", "Start", [_event("login")]),
    ("signup_form", "Sign-up form filled", "Start", [_event("signup_form_done")]),
    ("business", "Business details added", "Start", [("businesses", "owner_id", "created_at", {"industry": {"$exists": True}})]),
    ("knowledge", "Knowledge Hub updated", "Start", [_event("knowledge_saved")]),
    ("audit", "Engine Audit taken", "Start", [_event("engine_audit")]),
    ("site_created", "Website created", "Lead", [("sites", "owner_id", "created_at", {})]),
    ("site_live", "Website published", "Lead", [("sites", "owner_id", "first_live_at", {})]),
    ("magnet", "Lead magnet published", "Lead", [_event("lead_magnet_live")]),
    ("lead_ideas", "Lead ideas made", "Lead", [("lead_ideas", "owner_id", "created_at", {})]),
    ("quote", "Quotation made", "Sales", [("quotes", "ws", "created_at", {"kind": "quote"})]),
    ("invoice", "Invoice made", "Sales", [("quotes", "ws", "created_at", {"kind": "invoice"})]),
    ("inquiry", "Inquiry received", "Conversion", [("leads", "owner_id", "created_at", {}), ("test_leads", "owner_id", "created_at", {})]),
    ("pipeline", "Pipeline built", "Conversion", [_event("pipeline_built")]),
    ("crm_import", "Contacts imported", "Conversion", [_event("crm_imported")]),
    ("won", "Deal won", "Conversion", [_event("lead_won")]),
    ("sop", "SOP written", "Operations", [_event("kit_created", **{"meta.kind": "sop"}), _event("sop_set_written", **{"meta.done": {"$gt": 0}}),
                                          _event("template_sop_written")]),
    ("compliance", "Compliance calendar made", "Operations", [("compliance_items", "owner_id", "created_at", {})]),
    ("task", "Task added", "Operations", [_event("task_created")]),
    ("brand", "Brand message chosen", "Brand", [_event("brand_chosen")]),
    ("brand_kit", "Brand kit written", "Brand", [_event("brand_kit")]),
    ("social", "Social posts made", "Brand", [_event("social_starter", "social_week", "social_month")]),
    ("score", "Business score taken", "Data", [_event("score_taken")]),
    ("expense", "Expense added", "Data", [_event("expense_added")]),
    ("ai", "Used AI", "Overall", [("runs", "user_id", "created_at", {"status": "done"})]),
    ("paid", "Paid for Membership", "Overall", [_event("payment_paid", "onboarding_paid")]),
]
LABEL = {k: label for k, label, _, _ in STEPS}


def _window(start: date, end: date) -> tuple[datetime, datetime]:
    """The first moment of the first day and the first moment after the last day, India time."""
    if start > end:
        raise HTTPException(400, "The first day must be on or before the last day.")
    if start.year < 2020 or end.year > 2100:
        raise HTTPException(400, "Pick dates between 2020 and 2100.")
    return datetime.combine(start, time(), IST), datetime.combine(end + timedelta(days=1), time(), IST)


async def _participants(since: datetime, until: datetime, cohort: str, who: str) -> list[dict]:
    d = db()
    query: dict = {**PARTICIPANTS, "created_at": {"$lt": until, **({"$gte": since} if who == "new" else {})}}
    if cohort:      # the batch: joined with its link, or saved a pack at the event (as Admin → Live event counts the room)
        saved = await d.event_runs.distinct("user_id", {"cohort": cohort, "user_id": {"$ne": None}})
        query["$or"] = [{"cohort": cohort}, {"_id": {"$in": saved}}]
    return [u async for u in d.users.find(query).sort("created_at", -1)]


async def _gather(start: date, end: date, cohort: str, who: str) -> dict:
    since, until = _window(start, end)
    cohort = cohort.strip().upper()[:40]
    d = db()
    if cohort and not await d.cohorts.find_one({"code": cohort}, {"_id": 1}):
        raise HTTPException(404, "There is no event batch with this code.")
    users = await _participants(since, until, cohort, who)
    ids = [u["_id"] for u in users]
    parts = [ids[i:i + CHUNK] for i in range(0, len(ids), CHUNK)]
    business: dict[str, dict] = {}
    done: dict[str, dict[str, dict]] = {k: {} for k, *_ in STEPS}      # step → owner → {n, first (in the dates), ever}
    features: dict[str, set] = {}                                     # menu name → owners who used it in the dates

    async def step(key: str, source: tuple, part: list[str]) -> None:
        coll, owner, at, match = source
        inside = {"$gte": [f"${at}", since]}
        async for r in d[coll].aggregate([
                {"$match": {owner: {"$in": part}, at: {"$lt": until}, **match}},
                {"$group": {"_id": f"${owner}", "n": {"$sum": {"$cond": [inside, 1, 0]}}, "ever": {"$min": f"${at}"},
                            "first": {"$min": {"$cond": [inside, f"${at}", None]}}}}]):
            was = done[key].get(r["_id"])
            if was:     # shown by more than one kind of record
                r["n"] += was["n"]
                r["ever"] = min(was["ever"], r["ever"])
                r["first"] = min((x for x in (was["first"], r["first"]) if x), default=None)
            done[key][r["_id"]] = r

    async def used(coll: str, at: str, kind: str, match: dict, part: list[str]) -> None:
        async for r in d[coll].aggregate([{"$match": {"user_id": {"$in": part}, at: {"$gte": since, "$lt": until}, **match}},
                                          {"$group": {"_id": {"owner": "$user_id", "kind": f"${kind}"}}}]):
            features.setdefault(_agent_name(r["_id"]["kind"]), set()).add(r["_id"]["owner"])

    async def names(part: list[str]) -> None:
        async for b in d.businesses.find({"owner_id": {"$in": part}}, {"owner_id": 1, "name": 1, "city": 1, "email": 1}):
            business[b["owner_id"]] = b

    # "lead" is left out of the features: an inquiry arriving isn't something the participant did (it has its own step)
    for part in parts:      # sources side by side, one group of owners at a time
        await asyncio.gather(names(part), used("runs", "created_at", "kind", {"status": "done"}, part),
                             used("events", "at", "type", {"type": {"$in": [t for t in AGENT_NAMES if t != "lead"]}}, part),
                             *[step(k, s, part) for k, _, _, sources in STEPS for s in sources])
    return {"since": since, "until": until, "cohort": cohort, "users": users, "business": business, "done": done, "features": features}


def _active(g: dict) -> set[str]:
    """Did something in the dates. Logging in, an inquiry arriving and a payment recorded by the team aren't work in the hub."""
    out = {uid for k, owners in g["done"].items() if k not in ("login", "inquiry", "paid") for uid, r in owners.items() if r["n"]}
    return out.union(*g["features"].values()) if g["features"] else out


def _summary(g: dict) -> list[dict]:
    return [{"key": k, "label": label, "group": group, "did": sum(1 for r in g["done"][k].values() if r["n"]), "so_far": len(g["done"][k]),
             "times": sum(r["n"] for r in g["done"][k].values())} for k, label, group, _ in STEPS]


def _new(g: dict) -> int:
    return sum(1 for u in g["users"] if u["created_at"] >= g["since"])


@router.get("")
async def report(start: date, end: date, cohort: str = "", who: str = "all"):
    if who not in ("all", "new"):
        raise HTTPException(400, "Pick everyone or only new accounts.")
    g = await _gather(start, end, cohort, who)
    active = _active(g)
    people = []
    for u in g["users"]:
        b = g["business"].get(u["_id"]) or {}
        mine = {k: owners[u["_id"]] for k, owners in g["done"].items() if u["_id"] in owners}
        people.append({"id": u["_id"], "name": u.get("name", ""), "business": b.get("name", ""), "phone": _mobile(u), "cohort": u.get("cohort") or "",
                       "opened": u["created_at"].isoformat(), "active": u["_id"] in active,
                       "did": [k for k, r in mine.items() if r["n"]], "so_far": list(mine)})
    batches = [{"code": c["code"], "name": c.get("name", "")} async for c in db().cohorts.find({}, {"code": 1, "name": 1}).sort("created_at", -1)]
    return {"participants": len(people), "opened": _new(g), "active": len(active), "steps": _summary(g), "people": people, "batches": batches,
            "features": sorted(({"label": k, "did": len(v)} for k, v in g["features"].items()), key=lambda x: (-x["did"], x["label"]))}


async def _log(g: dict) -> tuple[list[tuple], bool]:
    """Every step taken in the dates, oldest first: (when, owner, step). True when there were more than the file holds."""
    ids = [u["_id"] for u in g["users"]]
    rows: list[tuple] = []
    for key, label, _, sources in STEPS:
        for coll, owner, at, match in sources:
            for i in range(0, len(ids), CHUNK):
                cur = db()[coll].find({owner: {"$in": ids[i:i + CHUNK]}, at: {"$gte": g["since"], "$lt": g["until"]}, **match}, {owner: 1, at: 1})
                rows += [(r[at], r[owner], label) async for r in cur.sort(at, 1).limit(LOG_LIMIT + 1)]
    rows.sort(key=lambda r: r[0])
    return rows[:LOG_LIMIT], len(rows) > LOG_LIMIT


def _workbook(g: dict, log: list[tuple], cut: bool, start: date, end: date, who: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    bold, head = Font(bold=True), PatternFill("solid", fgColor="EDE7D9")
    text = lambda v: _cell(str(v or "").strip())  # noqa: E731  what owners typed can't become a formula
    day = lambda at: at.astimezone(IST).replace(tzinfo=None) if at else None  # noqa: E731  Excel has no time zones
    total, active = len(g["users"]), _active(g)
    wb = Workbook()

    def table(ws, header: list[str], widths: list[int]) -> None:
        ws.append(header)
        for c in ws[ws.max_row]:
            c.font, c.fill, c.alignment = bold, head, Alignment(wrap_text=True, vertical="top")
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    def dates(ws, columns, fmt: str) -> None:
        for col in columns:
            for (c,) in ws.iter_rows(min_row=2, min_col=col, max_col=col):
                c.number_format = fmt

    ws = wb.active
    ws.title = "Summary"
    for k, v in (("Activity report", ""), ("Dates (India time)", f"{start:%d %b %Y} to {end:%d %b %Y}"), ("Event batch", g["cohort"] or "Everyone"),
                 ("Accounts counted", "Only those opened in these dates" if who == "new" else "All open by the last day"),
                 ("Participants", total), ("Accounts opened in these dates", _new(g)), ("Did something in the hub", len(active))):
        ws.append([k, v])
        ws.cell(ws.max_row, 1).font = bold
        ws.cell(ws.max_row, 2).alignment = Alignment(horizontal="left")
    ws.append([])
    table(ws, ["Activity", "Area", "Participants who did it in these dates", "Out of", "%", "Times", "Participants who have done it so far"], [34, 34, 20, 10, 8, 10, 20])
    for s in _summary(g):
        ws.append([s["label"], s["group"], s["did"], total, s["did"] / total if total else 0, s["times"], s["so_far"]])
        ws.cell(ws.max_row, 5).number_format = "0%"

    ws = wb.create_sheet("Participants")
    table(ws, ["Name", "Business", "Mobile", "Email", "City", "Batch", "Account opened", "Access now", "Active in these dates", "Steps done in these dates"]
          + [LABEL[k] for k, *_ in STEPS], [22, 28, 14, 28, 14, 16, 14, 14, 12, 12] + [14] * len(STEPS))
    for u in g["users"]:
        b = g["business"].get(u["_id"]) or {}
        mine = [g["done"][k].get(u["_id"]) for k, *_ in STEPS]
        ws.append([text(u.get("name")), text(b.get("name")), _mobile(u), text(u.get("email") or b.get("email")), text(b.get("city")), u.get("cohort") or "",
                   day(u["created_at"]), _access(u)["label"], "Yes" if u["_id"] in active else "No", sum(1 for r in mine if r and r["n"])]
                  + [day(r["first"]) if r and r["n"] else "Earlier" if r else "" for r in mine])
    dates(ws, [7, *range(11, 11 + len(STEPS))], "dd mmm yyyy")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Other features")
    table(ws, ["Feature used in these dates", "Participants", "Out of", "%"], [40, 14, 10, 8])
    for name, owners in sorted(g["features"].items(), key=lambda x: (-len(x[1]), x[0])):
        ws.append([name, len(owners), total, len(owners) / total if total else 0])
        ws.cell(ws.max_row, 4).number_format = "0%"

    ws = wb.create_sheet("Activity log")
    table(ws, ["When (India time)", "Name", "Business", "Mobile", "Activity"], [20, 22, 28, 14, 30])
    by_id = {u["_id"]: u for u in g["users"]}
    for at, uid, label in log:
        u = by_id[uid]
        ws.append([day(at), text(u.get("name")), text((g["business"].get(uid) or {}).get("name")), _mobile(u), label])
    dates(ws, [1], "dd mmm yyyy hh:mm")
    if cut:
        ws.append([f"Only the first {LOG_LIMIT:,} rows are here. Pick fewer days for the rest."])
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@router.get("/export.xlsx")
async def export(start: date, end: date, cohort: str = "", who: str = "all", admin: dict = Depends(require_admin)):
    if who not in ("all", "new"):
        raise HTTPException(400, "Pick everyone or only new accounts.")
    g = await _gather(start, end, cohort, who)
    log, cut = await _log(g)
    data = await asyncio.to_thread(_workbook, g, log, cut, start, end, who)     # a big file doesn't hold up everyone else's hub
    await track("report_export", None, by=admin["_id"], start=start.isoformat(), end=end.isoformat(), cohort=g["cohort"], who=who, members=len(g["users"]))
    name = f"ownerdesk-activity-{(g['cohort'] or 'everyone').lower()}-{start}-to-{end}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
