"""Small text helpers shared by the AI drafts and WhatsApp messages."""

TITLES = {"mr", "mrs", "ms", "miss", "dr", "shri", "shree", "smt", "sri", "kumari", "prof", "er", "adv", "ca"}
# names the hub writes itself when it doesn't know the person's name — never said to the customer ("Hello WhatsApp,")
PLACEHOLDER_NAMES = {"customer", "whatsapp customer"}


def greeting_name(name: str) -> str:
    """How to address someone in a message: 'Mrs. Kulkarni' stays whole, 'Neha Joshi' becomes 'Neha'. A placeholder name
    ("WhatsApp customer") gives "", so the message uses its no-name greeting."""
    parts = (name or "").split()
    if not parts or " ".join(parts).lower() in PLACEHOLDER_NAMES:
        return ""
    if parts[0].rstrip(".").lower() in TITLES:
        return " ".join(parts[:2]) if len(parts) > 1 else ""
    return parts[0]


# ───────────────────────── rupee amounts as owners write them ─────────────────────────
import re as _re  # noqa: E402

_SCALE = {"k": 1_000, "thousand": 1_000, "l": 100_000, "lac": 100_000, "lacs": 100_000, "lakh": 100_000, "lakhs": 100_000,
          "cr": 10_000_000, "crore": 10_000_000, "crores": 10_000_000}
_AMOUNT = _re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(k|thousand|lakhs?|lacs?|l|crores?|cr)\b)?", _re.I)


def amounts_in(text: str) -> list[float]:
    """Every amount in a line an owner wrote, as rupees: "₹1,80,000/-" → 180000, "1.8 lakh" or "1.8L" → 180000, "18k" →
    18000, "2 cr" → 20000000. A number with a scale word gives both readings ("5 L" could be litres), so a check against
    this list never refuses a price the owner wrote."""
    out = []
    for raw, scale in _AMOUNT.findall(text or ""):
        try:
            n = float(raw.replace(",", ""))
        except ValueError:
            continue
        out.append(round(n, 2))
        if scale:
            out.append(round(n * _SCALE[scale.lower()], 2))
    return out


def first_amount(text: str) -> float:
    """The price in an offer's price field ("₹1.8 lakh onwards" → 180000), 0 when there is none."""
    m = _AMOUNT.search(text or "")
    if not m:
        return 0.0
    try:
        n = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0.0
    return round(n * _SCALE[m.group(2).lower()], 2) if m.group(2) else round(n, 2)
