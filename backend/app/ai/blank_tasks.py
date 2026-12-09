"""
v2.5 industry templates: filling a template's "[add ...]" blanks for one business, so a template goes in complete.

Each blank gets the fact from the business profile (Knowledge Hub) when it is there. When it isn't, a typical, modest value
for that kind of business in India goes in, and the template marks it "to check". Contact details, certifications, licences,
awards and client names are never invented: those blanks stay for the owner.
"""
import re

from .provider import complete
from .tasks import profile_text

SYSTEM = """You fill the blanks in ready-made business templates for an Indian small business, inside OwnerDesk.
For each blank:
- If the business profile states the fact, use it exactly ("from_hub": true).
- If it doesn't, write a typical, modest value that is normal for this kind of business in India ("from_hub": false).
  Prefer ranges and plain wording ("2 to 3 weeks", "usually 100 pieces"). The owner or their coach checks every one of these.
- Never invent contact details, certifications, licences, registrations, awards, client names, reviews or guarantees: for
  those give "value": null, and the blank stays for the owner.
Each value replaces the blank inside a sentence, so write only the words that go in its place: no quotes, no full stops at
the end, no "[add".
Reply as JSON: {"answers": [{"blank": "<the blank exactly as given>", "value": "<words or null>", "from_hub": true|false}]}"""

NEVER = re.compile(r"\[add (your )?(business name|city|phone|phone number|email|website|whatsapp|gst|gstin|address)\b", re.I)


def fillable(blank: str) -> bool:
    return not NEVER.match(blank)


async def fill(p: dict, industry_label: str, blanks: list[str]):
    def mock():
        return {"answers": [{"blank": b, "value": "typical " + b[5:-1].replace("your ", ""), "from_hub": False} for b in blanks]}
    listing = "\n".join(f"- {b}" for b in blanks)
    return await complete(SYSTEM, f"""{profile_text(p)}
Industry (as set by their coach): {industry_label}

THE BLANKS
{listing}""", mock, max_tokens=1500)
