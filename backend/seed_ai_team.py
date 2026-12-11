"""Fills the AI team page of one owner's hub with a month of work, for showing that account on stage (the one-day event's
feature 15): every one of the seven cards gets numbers today and this month, and the feed underneath has lines to open.

Run it where the hub runs (Railway → the service → Shell), on the sample business, after seed_showcase.py (the briefs, the
pipeline keeper and the follow-up writer work on that account's own inquiries, and Collections on its money owed):

    python seed_ai_team.py --phone 9167630897            # does it
    python seed_ai_team.py --phone 9167630897 --check    # only says what it would add, changes nothing
    python seed_ai_team.py --phone 9167630897 --remove   # takes out everything it added, and only that

What it adds, all marked `seed: "ai_team"` (a brief it writes on an existing inquiry is marked `brief.seed`):
- Prospector: business searches and businesses kept, from the owner's OWN list (source "list"): invented business names,
  no phone number and an @example.com email, so nothing can reach a real business. No Google place IDs.
- Outreach writer: first messages, all already sent or closed (none waits in the Send list), and the replies.
- Researcher: briefs on the account's own inquiries that have none, in the plain wording the hub writes without AI.
- Pipeline keeper: conversations filed into the account's open deals, already applied, with nothing to undo.
- Call coach: two invented team members (Ravi, Pooja) and scored calls.
- Follow-up writer and Collections: follow-ups and payment reminders, all already sent.
- One feed line for each piece of work.
Nothing is sent and no AI is used. The account's plan must include the features (Membership, paid: Find new customers and
Call coach are for paying members).
"""
import argparse
import asyncio
import os
import random
import sys
from datetime import datetime, timedelta, timezone

os.environ["RUN_SCHEDULER"] = "false"
os.environ["V23_AUTO_APPLY"] = "false"

from app import plans  # noqa: E402
from app.ai import brief_tasks  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import IST, connect, now  # noqa: E402
from app.security import normalise_phone  # noqa: E402
from app.services import new_id  # noqa: E402

TAG = "ai_team"
DAYS = 30
COLLECTIONS = ("prospect_searches", "prospects", "approvals", "deal_updates", "call_team", "gym_sessions", "agent_log")

PLACES = ["Shree Sai", "Om Sai", "Balaji", "Mahalaxmi", "Ganesh", "Siddhivinayak", "Jai Hind", "Navkar", "Sunrise", "Sai Krupa",
          "Gurukrupa", "Ambika", "Shivam", "Ashirwad", "Vighnaharta", "Shubham", "Krishna", "Durga", "Annapurna", "Swami Samarth"]
KINDS = ["FMCG distributors", "Hardware stores", "Kirana wholesalers", "Electrical contractors", "Interior designers", "Builders"]
SUFFIX = {"FMCG distributors": "Distributors", "Hardware stores": "Hardware", "Kirana wholesalers": "Traders",
          "Electrical contractors": "Electricals", "Interior designers": "Interiors", "Builders": "Developers"}
TEAM = ["Ravi", "Pooja"]
CRITERIA = ["Listening and questions", "Value before price", "Handling the objection", "Clear next step"]
FIXES = [
    "Share what's included and why it lasts before you say the price.",
    "Hold the discount: ask what the other quote includes first.",
    "End with a fixed next step: a site visit on a day you both agree.",
    "Ask who else decides, and bring them into the next call.",
    "Repeat their main worry back to them before you answer it.",
    "Send the quotation the same day and say when you'll call.",
]
BEST = ["Asked good questions about the customer's needs.", "Explained the warranty clearly.", "Stayed calm when price came up."]
SOURCES_FILED = ["paste", "voice", "whatsapp", "call"]


class Seeder:
    def __init__(self, d, owner: dict, business: dict, at: datetime, check: bool = False, rng: random.Random | None = None):
        self.d, self.owner, self.business, self.at, self.check = d, owner, business, at, check
        self.ws = owner["_id"]
        self.rng = rng or random.Random(7)
        self.counts: dict[str, int] = {}
        self.notes: list[str] = []
        local = at.astimezone(IST)
        self.midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    # ── times: some today (before now), the rest over the last 30 days ──
    def when(self, today: bool = False) -> datetime:
        if today:
            span = max(int((self.at - self.midnight).total_seconds()) - 5, 1)
            return self.at - timedelta(seconds=self.rng.randint(1, span))
        return self.at - timedelta(days=self.rng.randint(1, DAYS - 1), minutes=self.rng.randint(0, 600))

    def times(self, n: int, today: int) -> list[datetime]:
        return sorted([self.when(True) for _ in range(min(today, n))] + [self.when() for _ in range(max(n - today, 0))])

    async def put(self, coll: str, docs: list[dict]) -> None:
        self.counts[coll] = self.counts.get(coll, 0) + len(docs)
        if docs and not self.check:
            for doc in docs:
                doc["seed"] = TAG
            await self.d[coll].insert_many(docs)

    def log(self, role: str, text: str, at: datetime, ref: str | None = None) -> dict:
        return {"_id": new_id(), "ws": self.ws, "agent": role, "text": text[:400], "status": "done", "at": at, "ref": ref}

    # ── the seven roles ──
    async def prospector_and_outreach(self) -> None:
        city = (self.business.get("city") or "").strip() or "your city"
        searches, prospects, approvals, feed = [], [], [], []
        for at in self.times(12, 2):
            kind = self.rng.choice(KINDS)
            found = self.rng.randint(14, 25)
            sid = new_id()
            searches.append({"_id": sid, "ws": self.ws, "kinds": [kind], "area": city, "radius_km": None, "found": found,
                             "new": found - self.rng.randint(2, 6), "at": at, "by": self.ws})
            feed.append(self.log("prospector", f"Found {found} {kind.lower()} in {city}", at, f"search:{sid}"))
            for _ in range(3):
                kept = at + timedelta(minutes=self.rng.randint(1, 20))
                if kept > self.at:
                    kept = self.at - timedelta(seconds=1)
                name = f"{self.rng.choice(PLACES)} {SUFFIX[kind]}"
                status = self.rng.choices(["kept", "contacted", "replied", "deal", "not_interested"], [3, 5, 2, 1, 1])[0]
                pid = new_id()
                p = {"_id": pid, "ws": self.ws, "source": "list", "place_id": None, "kind": kind, "name": name, "phone": "",
                     "email": f"hello.{pid[:6].lower()}@example.com", "website": "", "city": city, "status": status, "notes": "",
                     "kept_at": kept, "drafted_at": None, "contacted_at": None, "replied_at": None, "closed_at": None, "lead_id": None,
                     "followups_sent": 0, "next_followup_on": None, "updated_at": kept, "search_id": sid, "drafts_n": 0}
                feed.append(self.log("prospector", f"Kept {name}", kept, f"prospect:{pid}"))
                if status != "kept":
                    drafted = min(kept + timedelta(minutes=self.rng.randint(2, 60)), self.at - timedelta(seconds=1))
                    sent = min(drafted + timedelta(minutes=self.rng.randint(5, 240)), self.at - timedelta(seconds=1))
                    p.update(drafted_at=drafted, contacted_at=sent, drafts_n=1, updated_at=sent)
                    approvals.append({"_id": new_id(), "ws": self.ws, "agent": "outreach_writer", "kind": "outreach", "prospect_id": pid,
                                      "step": "first", "title": f"First message to {name}", "to_name": name, "to_phone": "",
                                      "text": f"Hello, this is {self.business.get('name') or 'us'}. We work with {kind.lower()} in {city}. "
                                              "Could we share how we help businesses like yours?",
                                      "status": "sent", "via": "own", "created_at": drafted, "decided_at": sent, "decided_by": self.ws})
                    feed.append(self.log("outreach_writer", f"Wrote a first message to {name}", drafted, f"prospect:{pid}"))
                    if status in ("replied", "deal", "not_interested"):
                        replied = min(sent + timedelta(hours=self.rng.randint(1, 30)), self.at - timedelta(seconds=1))
                        p.update(replied_at=replied, updated_at=replied)
                        if status != "replied":
                            p["closed_at"] = replied
                prospects.append(p)
        await self.put("prospect_searches", searches)
        await self.put("prospects", prospects)
        await self.put("approvals", approvals)
        await self.put("agent_log", feed)

    async def researcher(self) -> None:
        since = self.at - timedelta(days=DAYS)
        leads = [x async for x in self.d.leads.find({"owner_id": self.ws, "brief": {"$exists": False}, "created_at": {"$gte": since},
                                                     "source": {"$ne": "prospecting"}}).sort("created_at", -1).limit(25)]
        if not leads:
            self.notes.append("Researcher: no inquiries without a brief in the last 30 days (run seed_showcase.py first)")
        feed = []
        for i, lead in enumerate(leads):
            created = lead["created_at"] if lead["created_at"].tzinfo else lead["created_at"].replace(tzinfo=timezone.utc)
            at = min(created + timedelta(minutes=self.rng.randint(1, 4)), self.at - timedelta(seconds=1))
            if i < 2 and at < self.midnight:
                at = self.when(True)      # a couple written today, so the card has a today number
            b = brief_tasks.rules_brief(self.business, lead, None)
            brief = {"status": "done", "who": b["who"], "asking": b["asking"], "questions": b["questions"][:3], "first_line": b["first_line"],
                     "sources": [], "looked_up": False, "note": "", "at": at, "by": "auto", "written_by": "rules", "tokens": 0, "seed": TAG}
            if not self.check:
                await self.d.leads.update_one({"_id": lead["_id"], "brief": {"$exists": False}}, {"$set": {"brief": brief}})
            feed.append(self.log("researcher", f"Wrote a brief on {lead.get('name') or 'a new inquiry'}", at, f"lead:{lead['_id']}"))
        self.counts["briefs"] = len(leads)
        await self.put("agent_log", feed)

    async def pipeline_keeper(self) -> None:
        leads = [x async for x in self.d.leads.find({"owner_id": self.ws, "status": {"$in": ["new", "contacted"]}}).sort("created_at", -1).limit(18)]
        if not leads:
            self.notes.append("Pipeline keeper: no open deals (run seed_showcase.py first)")
            return
        docs, feed = [], []
        for at, lead in zip(self.times(len(leads), 2), leads):
            name = lead.get("name") or "a deal"
            summary = self.rng.choice(["Asked for the price list and delivery time.", "Wants a site visit this week.",
                                       "Comparing two quotes; worried about quality.", "Ready to order if the price is right."])
            docs.append({"_id": new_id(), "ws": self.ws, "lead_id": lead["_id"], "contact_id": lead.get("contact_id"),
                         "source": self.rng.choice(SOURCES_FILED), "call_id": None, "summary": summary, "needs": "", "next_step": "Call back",
                         "follow_up_on": None, "applied": {"note": False, "follow_up_on": None},   # nothing changed on the deal: nothing to undo
                         "suggested": {}, "state": "applied", "undo": None, "undone_at": None, "at": at, "applied_at": at,
                         "by": self.ws, "by_name": "OwnerDesk", "written_by": "rules", "tokens": 0})
            feed.append(self.log("pipeline_keeper", f"Filed a conversation into {name}", at, f"lead:{lead['_id']}"))
        await self.put("deal_updates", docs)
        await self.put("agent_log", feed)

    async def call_coach(self) -> None:
        team, members = [], {}
        for name in TEAM:
            have = await self.d.call_team.find_one({"ws": self.ws, "name": name, "removed_at": None})
            if have:
                members[name] = have["_id"]
            else:
                mid = new_id()
                members[name] = mid
                team.append({"_id": mid, "ws": self.ws, "name": name, "removed_at": None, "at": self.at - timedelta(days=DAYS), "by": self.ws})
        await self.put("call_team", team)
        calls, feed = [], []
        for i, at in enumerate(self.times(9, 1)):
            member = TEAM[i % 2]
            base = 4 + i * 0.35                       # the scores climb over the month
            scores = [{"criterion": c, "score": max(2, min(9, round(base + self.rng.uniform(-1.5, 1.5)))), "note": ""} for c in CRITERIA]
            overall = round(sum(s["score"] for s in scores) / len(scores), 1)
            fixes = self.rng.sample(FIXES, 3)
            cid = new_id()
            turns = [{"role": "salesperson", "text": "Good afternoon sir, you filled our form about a quotation."},
                     {"role": "customer", "text": "Yes, tell me the price first."}]
            calls.append({"_id": cid, "ws": self.ws, "user_id": self.ws, "kind": "call", "scenario": "call", "title": f"Call by {member}",
                          "messages": turns, "status": "scored", "call_id": None, "created_at": at, "scored_at": at, "source": "call_coach",
                          "member": member, "member_id": members[member], "input": "paste",
                          "score": {"scores": scores, "overall": overall, "fixes": fixes, "best": self.rng.choice(BEST), "moments": [None] * 3}})
            feed.append(self.log("call_coach", f"Scored a call by {member}: {overall}/10", at, f"call:{cid}"))
        await self.put("gym_sessions", calls)
        await self.put("agent_log", feed)

    async def followup_writer(self) -> None:
        leads = [x async for x in self.d.leads.find({"owner_id": self.ws, "source": {"$ne": "prospecting"}}).sort("created_at", -1).limit(30)]
        if not leads:
            self.notes.append("Follow-up writer: no inquiries (run seed_showcase.py first)")
            return
        docs, feed = [], []
        for at, lead in zip(self.times(len(leads), 2), leads):
            first = (lead.get("name") or "there").split()[0]
            day = self.rng.choice([1, 3, 7])
            sent = min(at + timedelta(minutes=self.rng.randint(5, 120)), self.at - timedelta(seconds=1))
            docs.append({"_id": new_id(), "ws": self.ws, "agent": "followup", "kind": "followup", "title": f"Day {day} follow-up to {first}",
                         "to_name": lead.get("name", ""), "to_phone": "", "lead_id": lead["_id"],
                         "text": f"Hi {first}, just checking if you had a chance to look at our details. Happy to answer any questions.",
                         "status": "sent", "via": "owner-whatsapp", "created_at": at, "decided_at": sent, "decided_by": self.ws})
            feed.append(self.log("followup", f"Wrote the day {day} follow-up to {lead.get('name') or 'a lead'}", at, f"lead:{lead['_id']}"))
        await self.put("approvals", docs)
        await self.put("agent_log", feed)

    async def collections(self) -> None:
        dues = [x async for x in self.d.dues.find({"ws": self.ws}).sort("due_date", 1).limit(10)]
        if not dues:
            self.notes.append("Collections: nothing in Money owed (run seed_showcase.py first)")
            return
        docs, feed = [], []
        for at, due in zip(self.times(len(dues), 1), dues):
            who = due.get("customer") or "a customer"
            sent = min(at + timedelta(minutes=self.rng.randint(5, 90)), self.at - timedelta(seconds=1))
            docs.append({"_id": new_id(), "ws": self.ws, "agent": "payment_reminder", "kind": "reminder", "title": f"Payment reminder to {who}",
                         "to_name": who, "to_phone": "", "due_id": due["_id"], "n": 1,
                         "text": f"Hello {who}, a gentle reminder about the pending payment. Please let us know when we can expect it.",
                         "status": "sent", "via": "owner-whatsapp", "created_at": at, "decided_at": sent, "decided_by": self.ws})
            feed.append(self.log("payment_reminder", f"Prepared a payment reminder for {who}", at))
        await self.put("approvals", docs)
        await self.put("agent_log", feed)

    async def run(self) -> None:
        await self.prospector_and_outreach()
        await self.researcher()
        await self.pipeline_keeper()
        await self.call_coach()
        await self.followup_writer()
        await self.collections()


async def remove(d, ws: str) -> dict:
    out = {}
    for coll in COLLECTIONS:
        out[coll] = (await d[coll].delete_many({"ws": ws, "seed": TAG})).deleted_count
    out["briefs"] = (await d.leads.update_many({"owner_id": ws, "brief.seed": TAG}, {"$unset": {"brief": ""}})).modified_count
    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phone", required=True)
    ap.add_argument("--check", action="store_true", help="only say what would be added")
    ap.add_argument("--remove", action="store_true", help="take out everything this script added")
    a = ap.parse_args()
    d = connect()
    phone = normalise_phone(a.phone)
    owner = await d.users.find_one({"phone": phone})
    if not owner:
        sys.exit(f"No account with {phone} in database {settings.db_name}.")
    if owner.get("team_of"):
        sys.exit("That number is a team member's login; give the owner's number.")
    if a.remove:
        print(f"Removed: {await remove(d, owner['_id'])}")
        return
    if await d.agent_log.find_one({"ws": owner["_id"], "seed": TAG}, {"_id": 1}):
        sys.exit("This account already has the AI team's sample month. Run with --remove first to fill it again.")
    business = await d.businesses.find_one({"owner_id": owner["_id"]}) or {}
    await plans.load()
    missing = [f for f in ("prospects", "lead_brief", "deal_autofill", "call_coach", "follow_up_agent", "reminder_agent") if not plans.has(owner, f)]
    print(f"{business.get('name') or '(no business name)'} · plan: {plans.PLANS[plans.effective_plan(owner)]['name']} · database {settings.db_name}")
    if missing:
        print(f"  Note: this account's plan doesn't show these cards: {', '.join(missing)} (paid Membership shows all seven).")
    s = Seeder(d, owner, business, now(), check=a.check)
    await s.run()
    print(("Would add: " if a.check else "Added: ") + ", ".join(f"{k} {v}" for k, v in s.counts.items()))
    for n in s.notes:
        print(f"  {n}")


if __name__ == "__main__":
    asyncio.run(main())
