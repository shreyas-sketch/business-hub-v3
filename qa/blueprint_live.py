"""One real Claude call for the Business Blueprint, on an invented owner (the spec's packaging manufacturer, persona A).
No database is touched. Prints what Claude wrote, what failed the checks, the tokens and the cost, and saves the PDF.

    cd backend && ANTHROPIC_API_KEY=... python3 ../qa/blueprint_live.py [out.pdf]

ANTHROPIC_API_KEY can instead be in backend/.env. BLUEPRINT_MODEL and BLUEPRINT_EFFORT are read as in the hub.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("APP_URL", "http://localhost:8000")
os.environ["AI_PROVIDER"] = "anthropic"

from app import blueprint as bpm, blueprint_pdf  # noqa: E402
from app.config import settings  # noqa: E402

ANSWERS = {"q1": "Manufacturing", "q14": "₹1 – 5 crore", "q15": "5–10 years", "q2": "We make corrugated boxes and cartons for FMCG and pharma companies across Maharashtra.",
           "q3": "11–30", "q4": "Other businesses", "q5": "Referrals", "q6": "Tried ChatGPT a few times",
           "q7": "Have one, but no enquiries", "q8": "Same day", "q9": "Diary, WhatsApp or Excel", "q10": "It stops",
           "q11": "Never or rarely", "q12": "I check Tally or Excel myself", "q13": ["Follow-ups and payments", "Running daily work"]}


async def main() -> None:
    if not (settings.anthropic_api_key or settings.anthropic_api_keys):
        sys.exit("Set ANTHROPIC_API_KEY (or put it in backend/.env).")
    calc = bpm.calculate(ANSWERS)
    r = await bpm.personalise(ANSWERS, calc)
    print(json.dumps(r["generated"], indent=2, ensure_ascii=False))
    print("\nmodel:", r["model"], "| source:", r["source"], "| calls:", r["tokens"]["calls"])
    print("tokens:", r["tokens"], "| cost ₹", round(r["cost_inr"], 2))
    print("standard text used in:", r["fallback_fields"] or "nothing")
    for p in r["problems"]:
        print("failed a check:", p)
    bp = {"answers_snapshot": ANSWERS, "calculated": calc, "generated": r["generated"], "coach_edits": [],
          "coach": {"name": "Invented Coach", "phone": "+919800700001"}}
    data, pages = blueprint_pdf.render(bpm.document(bp, {"name": "Invented Owner"}, {"name": "Invented Packaging Works"}))
    out = sys.argv[1] if len(sys.argv) > 1 else "blueprint_live.pdf"
    Path(out).write_bytes(data)
    print(f"PDF: {out} ({pages} pages)")


asyncio.run(main())
