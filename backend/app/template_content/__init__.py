"""
v2.5 industry templates: the content. Written once per industry, so using a template costs no AI token.

- INDUSTRIES: the 53 industries (key, label, the business model most of them run, special care). Keys never change; a super
  admin can rename or switch one off in Admin → Templates (collection `industries`), and assignments stay.
- MODELS: the 5 business models. ARCHETYPES: what every business of that model gets where its industry says nothing more
  (how-we-work steps, pipeline, quotation terms, payment reminder tone, call checklist, key-person questions, policies).
- The industries themselves are in the industries_*.py files, one X(...) each. Every piece starts as Draft: a super admin
  reads the industry's preview and makes it live (templates_engine).

Placeholders: {business_name} {city} {phone} {email} {website} {offer} are filled from the owner's Knowledge Hub when a template
is previewed or used. "[add ...]" is a blank the owner must fill: a page with a blank can't be published, a Company Brain
document with a blank can't be used by the AI staff, and a quotation can't be saved with a blank in its terms. Content that the
AI writers read (Knowledge Hub, brand kit, inquiry questions, call checklist) never has blanks.
"""
from dataclasses import dataclass, field

MODELS = {"manufacturer": "Manufacturer", "trader": "Trader / Distributor", "service": "Service provider", "shop": "Shop / Retail",
          "online": "Online seller"}

# key, label, the usual model, special care (None, or the rule shown to the super admin before making it live)
INDUSTRY_LIST = [
    ("manufacturing", "Manufacturing", "manufacturer", None),
    ("trading", "Trading & Distribution", "trader", None),
    ("it_software", "IT, Software & Networking", "service", None),
    ("consulting", "Consulting", "service", None),
    ("healthcare", "Healthcare, Pharma & Medical", "service", None),
    ("engineering", "Industrial Equipment & Engineering", "manufacturer", None),
    ("food", "Food, Spices & Restaurants", "shop", None),
    ("marketing", "Marketing & Advertising", "service", None),
    ("retail", "Retail / Shops", "shop", None),
    ("textiles", "Textiles, Garments & Apparel", "manufacturer", None),
    ("ecommerce", "E-commerce / Online Business", "online", None),
    ("finance", "Finance, Insurance & Accounting", "service", None),
    ("construction", "Building Materials & Construction", "trader", None),
    ("design_interiors", "Design, Architecture & Interiors", "service", None),
    ("automobile", "Automobile & Auto Accessories", "shop", None),
    ("import_export", "Import / Export", "trader", None),
    ("beauty_fmcg", "Beauty, Personal Care & FMCG", "trader", None),
    ("metals", "Metals, Iron & Steel", "trader", None),
    ("electrical", "Electrical, Electronics & Appliances", "trader", None),
    ("agriculture", "Agriculture & Agri-produce", "trader", None),
    ("furniture", "Furniture & Home Décor", "manufacturer", None),
    ("chemicals", "Chemicals, Plastics & Polymers", "manufacturer", None),
    ("logistics", "Logistics, Freight & Transport", "service", None),
    ("gifting", "Gifting & Stationery", "trader", None),
    ("education", "Education, Coaching & Training", "service", None),
    ("hospitality", "Hospitality, Travel & Hotels", "service", None),
    ("real_estate", "Real Estate", "service", None),
    ("jewellery", "Jewellery, Gold & Diamonds", "shop", None),
    ("events", "Events & Weddings", "service", None),
    ("solar", "Solar & Energy", "service", None),
    ("printing", "Paper, Printing & Packaging", "manufacturer", None),
    ("recruitment", "Recruitment, Staffing & HR", "service", None),
    ("legal", "Legal Services", "service", None),
    ("media", "Photography, Film & Media", "service", None),
    ("publishing", "Publishing & Books", "trader", None),
    ("telecom", "Telecom", "service", None),
    ("security_facility", "Security & Facility Management", "service", None),
    ("home_services", "Cleaning & Home Services", "service", None),
    ("fitness", "Fitness, Wellness & Yoga", "service", None),
    ("sports", "Sports & Sports Academies", "service", None),
    ("astrology", "Astrology & Spiritual Services", "service", None),
    ("pet_care", "Pet Care", "service", None),
    ("ngo", "NGO / Non-profit", "service", None),
    ("waste_environment", "Waste Management & Environmental", "service", None),
    ("aerospace", "Aerospace, Aviation & Defence", "manufacturer",
     "Tender and approval-driven. Certifications are blanks, never claimed. Check with someone who knows defence and aviation "
     "procurement before making it live."),
    ("oil_gas", "Oil & Gas / Petrochemicals", "trader",
     "Tender and approval-driven, with strict safety rules. Certifications are blanks, never claimed. Check with someone who "
     "knows the trade before making it live."),
    ("hvac_mep", "HVAC & MEP Services", "service", None),
    ("art_crafts", "Art, Dance & Handicrafts", "service", None),
    ("bpo", "BPO & Outsourcing", "service", None),
    ("alcohol", "Alcohol & Liquor", "trader",
     "Liquor advertising is restricted in India and rules differ state by state. No promotional posts or offers. Have someone "
     "who knows the excise law read it before making it live."),
    ("immigration", "Immigration & Visa Services", "service",
     "No promised outcomes or success rates. Some activities need a licence. Have someone who knows the law read it before "
     "making it live."),
    ("translation", "Translation & Language Services", "service", None),
    ("funeral", "Funeral Services", "service",
     "Customers are grieving: gentle tone, no festival or sale posts, no Win-Back. Have someone who knows the trade read it "
     "before making it live."),
]
assert len(INDUSTRY_LIST) == 53
INDUSTRY_KEYS = [k for k, *_ in INDUSTRY_LIST]
INDUSTRY = {k: {"key": k, "label": lab, "model": m, "special": sp} for k, lab, m, sp in INDUSTRY_LIST}


@dataclass
class X:
    """One industry's content. Anything left out comes from the archetype of the business model being used."""
    key: str
    noun: str                         # what they sell, as a short phrase ("machined components"): {offer} when the owner has none
    buyers: str                       # who buys
    offers: list                      # [(name, unit)]
    ideal: str                        # the ideal customer, one sentence
    why: list                         # "why customers choose us" suggestions: the owner ticks the true ones
    faqs: list                        # [(question, answer)]; answers may have [add ...] blanks
    web: tuple                        # (headline, subheadline, about)
    brand: tuple                      # (one line, tagline, WhatsApp intro, tone, [dos], [donts])
    sops: list                        # [(function, title, why)]
    items: list                       # quotation items [(name, unit, suggested HSN/SAC or "", suggested GST %)]
    inq: list                         # questions to ask a new inquiry
    magnet: tuple                     # (title, [8 checklist points])
    posts: list                       # [(headline, body)]
    ideas: list                       # [(channel key, title, why, first step)]
    kinds: list                       # kinds of businesses (or people) they sell to: Find new customers
    expense: tuple                    # (expense kind, [extra categories])
    compliance: list                  # [(title, why, rule key or None, recurrence)] the owner ticks the ones that apply
    call: list                        # what a good sales call covers in this industry (added to the model's checklist)
    kp: list                          # [(section, question)] key-person questions for this industry
    stages: list | None = None        # [(name, field stage, hint)] — else the model's
    lost: list | None = None
    terms: str | None = None
    steps: list | None = None         # website "how we work" [(title, text)]
    what: str | None = None           # Lead Response: what they book ("a site visit")
    winback: tuple | None = None      # (days, [offer choices]) — None: the model's; False: no Win-Back for this industry
    remind: tuple | None = None       # (greeting "hello"|"dear"|"namaste", closing line) for payment reminders
    policies: list | None = None      # Company Brain [(title, text)] — else the model's
    variants: dict = field(default_factory=dict)   # model → {stages, lost, items, terms, steps, web}
    no_promo: bool = False            # no festival/sale posts, no offers (alcohol, funeral)


FF = ("identification", "logic", "pain", "vision", "close")

ARCHETYPES = {
    "manufacturer": {
        "steps": [("Share your requirement", "Send a drawing, sample or specification on WhatsApp or email."),
                  ("Get a clear quote", "We confirm material, quantity and lead time, then send the quotation."),
                  ("Sample or trial lot", "For a new part or product, we make a sample or trial lot first."),
                  ("Production and dispatch", "We produce, check and dispatch with the invoice and e-way bill.")],
        "stages": [("New inquiry", "identification", "Just came in. Reply the same day."),
                   ("Drawing / spec received", "logic", "You know exactly what they need."),
                   ("Sample / trial", "pain", "Sample sent or trial lot running."),
                   ("Quote sent", "vision", "Quotation with lead time shared."),
                   ("Negotiation", "vision", "Price, terms or schedule being settled."),
                   ("PO received", "close", "Purchase order or advance received.")],
        "lost": ["Price too high", "Lead time too long", "Didn't meet the specification", "Stayed with their existing vendor", "No reply after the quote"],
        "terms": "Prices are ex-works; GST extra as applicable.\nPayment: [add your advance %] advance with the purchase order, balance before dispatch.\n"
                 "Delivery: [add lead time] from order confirmation and approved drawing.\nThis quotation is valid for 15 days.",
        "remind": ("dear", "We value working with you and look forward to your next order."),
        "what": "a call with our team",
        "winback": (90, ["A free check of your next drawing before you order", "A priority slot in next week's production",
                         "Our updated rate list for repeat orders"]),
        "call": ["Asked what the part or product is for, and the quantity per month", "Confirmed the delivery date and place",
                 "Agreed a clear next step with a date (sample, quote or visit)"],
        "kp": [("Daily and weekly work", "What do you check first thing every morning, and why?"),
               ("Step-by-step processes", "Walk us through how an order moves from inquiry to dispatch."),
               ("Decisions", "When do you say no to an order, and who decides?"),
               ("Customers, suppliers and contacts", "Which suppliers do you call when material is short, and what do you ask them?"),
               ("Tools and systems", "Which software, files or registers do you use, and where is the access kept?"),
               ("Problems and fixes", "What goes wrong most often, and how do you fix it?")],
        "policies": [("Delivery", "We dispatch within [add lead time] of order confirmation. Freight: [add how freight is charged]."),
                     ("Rejections and returns", "Report rejections within [add days] of delivery, with photos and the invoice number. "
                                                "We check and then replace, rework or credit."),
                     ("Warranty", "[add your warranty terms, or remove this section if you give none]"),
                     ("Cancellation", "Orders already in production can't be cancelled. [add what happens to the advance]")],
        "sops": [("Sales", "Replying to a new inquiry the same day", "Fast replies win orders."),
                 ("Accounts", "Following up on payments due", "Money owed gets collected on time.")],
        "cta": "Send your requirement on WhatsApp",
    },
    "trader": {
        "steps": [("Tell us what you need", "Product, quantity and where you need it."),
                  ("Get rates and stock", "We share today's rates and what's in stock."),
                  ("Confirm the order", "Confirm on WhatsApp or by purchase order."),
                  ("Delivery and billing", "Delivered with a proper GST invoice.")],
        "stages": [("New inquiry", "identification", "Just came in. Reply with rates the same day."),
                   ("Rates shared", "logic", "Rate list or quotation sent."),
                   ("Sample / visit", "pain", "Sample sent, or they visited."),
                   ("Negotiation", "vision", "Rate, credit or delivery being settled."),
                   ("Order confirmed", "close", "Order or advance received.")],
        "lost": ["Price too high", "Bought from their regular supplier", "Stock or size not available", "Credit terms didn't suit them",
                 "No reply after the rates"],
        "terms": "Rates are subject to stock at the time of order.\nPayment: [add your credit days or advance terms].\n"
                 "Delivery: [add delivery time and charges].\nGoods once sold are taken back only as per our returns policy.",
        "remind": ("dear", "Thank you for your continued business with us."),
        "what": "a call with our sales team",
        "winback": (60, ["Our latest rate list for regular buyers", "Priority booking of stock before the season", "A sample of our new range"]),
        "call": ["Asked the product, quantity and how often they buy", "Shared rates and checked stock before promising", "Agreed delivery and payment terms clearly"],
        "kp": [("Daily and weekly work", "What do you check every morning: stock, orders or payments?"),
               ("Step-by-step processes", "Walk us through how an order goes from WhatsApp to delivery."),
               ("Decisions", "How do you decide credit for a new buyer?"),
               ("Customers, suppliers and contacts", "Which suppliers and transporters do you call most, and for what?"),
               ("Tools and systems", "Which software, files or registers do you use, and where is the access kept?"),
               ("Problems and fixes", "What goes wrong most often with orders or deliveries, and how do you fix it?")],
        "policies": [("Delivery", "Delivery within [add days] in [add your delivery area]. Charges: [add delivery charges]."),
                     ("Returns", "Damaged or wrong goods must be reported within [add days] of delivery with photos. [add your return rule]"),
                     ("Credit", "[add your credit terms for regular buyers]"),
                     ("Rates", "Rates change with the market. A rate is confirmed only when the order is confirmed.")],
        "sops": [("Sales", "Replying to a rate inquiry the same day", "Buyers compare rates fast."),
                 ("Accounts", "Following up on payments due", "Credit doesn't turn into bad debt.")],
        "cta": "Get today's rates on WhatsApp",
    },
    "service": {
        "steps": [("Tell us what you need", "A short call or message so we understand the job."),
                  ("Consultation or visit", "We look at the details and answer your questions."),
                  ("Clear proposal", "Scope, timeline and fees in writing."),
                  ("We get it done", "Regular updates until the work is complete.")],
        "stages": [("New inquiry", "identification", "Just came in. Reply first."),
                   ("First call done", "logic", "You know what they need and why."),
                   ("Consultation / visit", "pain", "Met them or saw the site."),
                   ("Proposal sent", "vision", "Scope and fees shared."),
                   ("Follow-up and talks", "vision", "Answering questions, settling details."),
                   ("Confirmed", "close", "Advance received or agreement signed.")],
        "lost": ["Fees too high", "Chose another provider", "Not the right time", "Budget not approved", "No reply after the proposal"],
        "terms": "Scope: as described above. Anything outside it is quoted separately.\nFees: [add advance %] advance to start, balance [add when].\n"
                 "Timeline: [add timeline] from the advance and the inputs we need from you.\nTaxes extra as applicable.",
        "remind": ("hello", "Thank you for choosing us."),
        "what": "a consultation",
        "winback": (120, ["A free check-up of the work we did", "Priority booking for your next job", "A short review call, free of charge"]),
        "call": ["Understood the problem in the customer's own words", "Explained what happens next and how long it takes",
                 "Agreed a clear next step with a date"],
        "kp": [("Daily and weekly work", "What does a normal day look like for you, hour by hour?"),
               ("Step-by-step processes", "Walk us through how a new job goes from first call to completion."),
               ("Decisions", "When do you say no to a job or a client?"),
               ("Customers, suppliers and contacts", "Which clients or partners call you directly, and about what?"),
               ("Tools and systems", "Which software, files or registers do you use, and where is the access kept?"),
               ("Problems and fixes", "What goes wrong most often, and how do you fix it?")],
        "policies": [("Booking and scheduling", "Bookings are confirmed with [add advance or confirmation rule]. Rescheduling: [add notice period]."),
                     ("Cancellation", "[add your cancellation and refund rule]"),
                     ("Quality", "If something isn't right, tell us within [add days] and we'll come back to fix it. [add any limits]"),
                     ("Payments", "[add how and when clients pay]")],
        "sops": [("Sales", "Replying to a new inquiry the same day", "Fast replies win clients."),
                 ("Accounts", "Following up on payments due", "Money owed gets collected on time.")],
        "cta": "Talk to us on WhatsApp",
    },
    "shop": {
        "steps": [("Visit or message us", "Come to the store or message us on WhatsApp."),
                  ("See the options", "We share photos, prices and what's in stock."),
                  ("Buy in store or on WhatsApp", "Pay at the counter or by UPI."),
                  ("Pick up or delivery", "Take it with you or get it delivered.")],
        "stages": [("New inquiry", "identification", "Just came in. Reply with options."),
                   ("Options shared", "logic", "Photos, catalogue or prices sent."),
                   ("Store visit", "pain", "They came to see it."),
                   ("Price talks", "vision", "Discussing price or delivery."),
                   ("Bought", "close", "Sale made.")],
        "lost": ["Price too high", "Bought elsewhere", "Not in stock", "Just looking", "No reply after the options"],
        "terms": "Prices include GST unless stated.\nExchange: [add your exchange rule].\nDelivery: [add delivery charges and area].",
        "remind": ("hello", "Thank you for shopping with us."),
        "what": "a store visit",
        "winback": (60, ["An early look at our new arrivals", "A special offer for our regular customers", "Free delivery on your next order"]),
        "call": ["Asked what they are looking for and who it's for", "Shared options in their budget", "Invited them to visit or confirmed the order"],
        "kp": [("Daily and weekly work", "What do you do to open and close the store every day?"),
               ("Step-by-step processes", "How do you handle a customer from walk-in to bill?"),
               ("Decisions", "When do you give a discount, and how much?"),
               ("Customers, suppliers and contacts", "Which suppliers do you reorder from, and how often?"),
               ("Tools and systems", "Which billing software or registers do you use, and where is the access kept?"),
               ("Problems and fixes", "What problems come up most at the counter, and how do you fix them?")],
        "policies": [("Exchange and returns", "[add your exchange and return rule, with the number of days]"),
                     ("Delivery", "We deliver in [add area] within [add days]. Charges: [add delivery charges]."),
                     ("Payments", "We accept cash, UPI and cards. [add anything else]"),
                     ("Warranty", "[add warranty terms for the products that have one]")],
        "sops": [("Sales", "Replying to a WhatsApp inquiry with photos and prices", "Quick answers bring people to the store."),
                 ("Operations/Delivery", "Opening and closing the store", "Every day starts and ends the same way.")],
        "cta": "Message us on WhatsApp",
    },
    "online": {
        "steps": [("Browse", "See the range on our website or catalogue."),
                  ("Order", "Order online or on WhatsApp."),
                  ("Fast dispatch", "Packed with care and dispatched quickly."),
                  ("Support", "We reply to every question about your order.")],
        "stages": [("New inquiry", "identification", "Just came in. Reply with the link."),
                   ("Catalogue shared", "logic", "Product links or catalogue sent."),
                   ("Questions answered", "pain", "Size, use or delivery questions answered."),
                   ("Payment pending", "vision", "Order discussed, waiting for payment."),
                   ("Ordered", "close", "Paid and ordered.")],
        "lost": ["Price too high", "Delivery charges or time", "Bought on a marketplace", "Size or variant not available", "No reply"],
        "terms": "Prices include GST unless stated.\nDispatch within [add days] of payment.\nReturns: [add your return window and rule].",
        "remind": ("hello", "Thank you for ordering from us."),
        "what": "a quick call",
        "winback": (45, ["Early access to our new launch", "Free shipping on your next order", "A small gift with your next order"]),
        "call": ["Asked what they want to use it for", "Answered size, delivery and return questions", "Sent the link or payment details and confirmed the order"],
        "kp": [("Daily and weekly work", "What do you check every morning: orders, stock or messages?"),
               ("Step-by-step processes", "Walk us through an order from payment to delivery."),
               ("Decisions", "When do you accept a return, and when don't you?"),
               ("Customers, suppliers and contacts", "Which courier and suppliers do you deal with, and for what?"),
               ("Tools and systems", "Which store software, marketplaces or sheets do you use, and where is the access kept?"),
               ("Problems and fixes", "What goes wrong most often with orders, and how do you fix it?")],
        "policies": [("Shipping", "We dispatch within [add days] and deliver in [add days] to most pin codes. Charges: [add shipping charges]."),
                     ("Returns", "[add your return window and rule]"),
                     ("Refunds", "Refunds go back to the original payment method within [add days] of the return reaching us."),
                     ("Cash on delivery", "[add whether you offer cash on delivery]")],
        "sops": [("Operations/Delivery", "Packing and dispatching an order", "Every order leaves the same way."),
                 ("Customer care", "Answering a 'where is my order' message", "Customers stay calm and come back.")],
        "cta": "Order on WhatsApp",
    },
}

# filled in by the industries_*.py files
CONTENT: dict[str, X] = {}


def register(*items: X) -> None:
    for x in items:
        assert x.key in INDUSTRY, x.key
        CONTENT[x.key] = x


def model_of(industry: str, model: str | None) -> str:
    return model if model in MODELS else INDUSTRY[industry]["model"]


def _pick(x: X, model: str, name: str):
    v = (x.variants.get(model) or {}).get(name)
    if v is not None:
        return v
    v = getattr(x, name, None)
    return v if v is not None else ARCHETYPES[model].get(name)


def build(industry: str, model: str | None, feature: str) -> dict | None:
    """The raw template (placeholders not filled) for one feature, or None when this industry has none for it."""
    x = CONTENT.get(industry)
    if not x:
        return None
    m = model_of(industry, model)
    a = ARCHETYPES[m]
    if feature == "knowledge":
        return {"offers": [{"name": n, "unit": u} for n, u in x.offers], "ideal_customer": x.ideal, "why_choices": list(x.why)}
    if feature == "website":
        web = _pick(x, m, "web") or x.web
        head, sub, about = web
        return {"headline": head, "subheadline": sub, "about": about, "cta": a["cta"],
                "offers": [{"name": n, "description": "", "price": ""} for n, _u in x.offers[:6]],
                "why": [{"title": w, "text": "[add a real example or number that shows this]"} for w in x.why[:3]],
                "steps": [{"title": t, "text": s} for t, s in (_pick(x, m, "steps") or [])],
                "faq": [{"q": q, "a": ans} for q, ans in x.faqs[:6]]}
    if feature == "brand_kit":
        one, tag, intro, tone, dos, donts = x.brand
        return {"one_line": one, "tagline": tag, "whatsapp_intro": intro, "tone": tone, "dos": list(dos), "donts": list(donts),
                "who": x.buyers, "what": x.noun}
    if feature == "sops":
        rows = list(x.sops) + [s for s in a["sops"] if s[1] not in {t for _f, t, _w in x.sops}]
        return {"processes": [{"function": f, "title": t, "why": w} for f, t, w in rows]}
    if feature == "pipeline":
        return {"stages": [{"name": n, "ff": ff, "hint": h} for n, ff, h in _pick(x, m, "stages")], "lost_reasons": list(_pick(x, m, "lost"))}
    if feature == "invoicing":
        items = _pick(x, m, "items")
        return {"items": [{"name": n, "unit": u, "hsn": h, "gst": g} for n, u, h, g in items], "terms": _pick(x, m, "terms")}
    if feature == "payment_reminders":
        greet, close = x.remind or a["remind"]
        return {"greeting": greet, "closing": close}
    if feature == "inquiries":
        return {"questions": list(x.inq)}
    if feature == "lead_response":
        return {"what": x.what or a["what"]}
    if feature == "win_back":
        if x.winback is False:
            return None
        days, offers = x.winback or a["winback"]
        return {"days": days, "offer_choices": list(offers)}
    if feature == "lead_magnet":
        title, points = x.magnet
        half = (len(points) + 1) // 2
        return {"title": title, "subtitle": f"A short checklist from {{business_name}}, {{city}}",
                "intro": f"Use this before you decide. It takes five minutes and saves a costly mistake.",
                "sections": [{"heading": "Before you ask for a quote", "text": "", "points": points[:half]},
                             {"heading": "Before you decide", "text": "", "points": points[half:]}],
                "cta": "Have a question? Message {business_name} on WhatsApp."}
    if feature == "social":
        return {"posts": [{"headline": h, "body": b} for h, b in x.posts]}
    if feature == "lead_ideas":
        return {"ideas": [{"channel": c, "title": t, "why": w, "first_step": s} for c, t, w, s in x.ideas]}
    if feature == "prospects":
        return {"kinds": list(x.kinds)}
    if feature == "expenses":
        kind, extra = x.expense
        return {"kind": kind, "categories": list(extra)}
    if feature == "compliance":
        return {"choices": [{"key": f"c{i}", "title": t, "why": w, "rule_key": r, "recurrence": rec} for i, (t, w, r, rec) in enumerate(x.compliance)]}
    if feature == "call_coach":
        return {"checklist": list(a["call"]) + [c for c in x.call if c not in a["call"]]}
    if feature == "key_person":
        return {"questions": [{"section": s, "q": q} for s, q in list(a["kp"]) + list(x.kp)]}
    if feature == "company_brain":
        return {"faqs": [{"q": q, "a": ans} for q, ans in x.faqs], "policies": [{"title": t, "text": s} for t, s in (x.policies or a["policies"])]}
    return None


from . import industries_a, industries_b, industries_c, industries_d, industries_e, industries_f  # noqa: E402,F401  registers them
