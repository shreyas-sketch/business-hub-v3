"""
The Business Blueprint as an A4 PDF (spec section 11): 9 pages, white, black and grey text, one accent colour, Inter only.

The spec suggests HTML printed by headless Chromium; the hub's image has no browser, so the same design is drawn here with
reportlab (as the hub's other PDFs are), with the spec's measurements and colours. render() reports `pages`: anything other than
9 means some text ran past a page, and the coach is told.
"""
import threading
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import tables as _tables
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                Spacer, TableStyle)

INK, BODY, MUTED, RULE, ACC, CALLOUT = (HexColor(c) for c in ("#161616", "#3A3A3A", "#767676", "#DCDCDC", "#9C7A24", "#FAF8F3"))
FONT_DIR = Path(__file__).parent / "fonts"
R, M, S, B = "BP-Inter", "BP-Inter-500", "BP-Inter-600", "BP-Inter-700"
PAGES = 9
W, H = A4
SIDE, TOP, BOTTOM = 22 * mm, 26 * mm, 24 * mm
CW = W - 2 * SIDE                       # 166 mm of text width on pages 2–9

_lock = threading.Lock()


class Table(_tables.Table):
    """Tables sit at the left edge of the text, never centred."""

    def __init__(self, *a, **kw):
        kw.setdefault("hAlign", "LEFT")
        super().__init__(*a, **kw)

_done = False


def _fonts() -> None:
    global _done
    if _done:
        return
    with _lock:
        if not _done:
            for name, w in ((R, 400), (M, 500), (S, 600), (B, 700)):
                pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f"Inter-{w}.ttf")))
            pdfmetrics.registerFontFamily(R, normal=R, bold=S, italic=R, boldItalic=S)
            _done = True


def _st(name, font=R, size=10.0, lead=1.55, color=BODY, **kw) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * lead, textColor=color, **kw)


ST = {}


def _styles() -> dict:
    if not ST:
        ST.update(
            body=_st("body"), small=_st("small", size=9.4, lead=1.5), muted=_st("muted", size=8.6, lead=1.45, color=MUTED),
            cell=_st("cell", size=9.4, lead=1.5), cell_b=_st("cell_b", S, 9.4, 1.5, INK), cell_now=_st("cell_now", S, 8.7, 1.42, INK),
            cell_next=_st("cell_next", R, 8.7, 1.42, BODY), plan_b=_st("plan_b", S, 9.2, 1.4, INK), num=_st("num", B, 11, 1.3, ACC),
            row=_st("row", size=9.8, lead=1.5), row_q=_st("row_q", size=8.6, lead=1.45, color=MUTED), row_a=_st("row_a", S, 9.8, 1.5, INK),
            now=_st("now", S, 9.8, 1.5, INK), nxt=_st("nxt", R, 9.8, 1.5, BODY),
            h1=_st("h1", B, 20, 1.15, INK), h2=_st("h2", B, 11.5, 1.3, INK, spaceBefore=2 * mm),
            eng=_st("eng", B, 13, 1.2, INK), find_h=_st("find_h", S, 10, 1.5, INK),
            call_t=_st("call_t", B, 15, 1.3, INK), cv_title=_st("cv_title", B, 34, 1.1, INK), cv_sub=_st("cv_sub", R, 15, 1.35, BODY),
            cv_biz=_st("cv_biz", S, 13, 1.3, BODY), facts_k=_st("facts_k", R, 10.5, 1.4, MUTED), facts_v=_st("facts_v", S, 10.5, 1.4, INK),
            foot_v=_st("foot_v", S, 10.5, 1.45, INK), tiny=_st("tiny", R, 8, 1.4, MUTED), formula=_st("formula", B, 13.5, 1.3, INK),
            right=_st("right", size=9.4, lead=1.5, alignment=2), right_b=_st("right_b", S, 9.4, 1.5, INK, alignment=2),
            right_m=_st("right_m", size=9.4, lead=1.5, color=MUTED, alignment=2), cell_m=_st("cell_m", size=9.4, lead=1.5, color=MUTED),
        )
    return ST


def P(text: str, style: str) -> Paragraph:
    return Paragraph(text, _styles()[style])


def E(s) -> str:
    return escape(str(s or ""))


# ───────────────────────── small drawn pieces ─────────────────────────
class Label(Flowable):
    """Small uppercase letter-spaced label (7.6 pt, .1em)."""

    def __init__(self, text, size=7.6, color=MUTED, font=S, space=0.1, align="left"):
        super().__init__()
        self.text, self.size, self.color, self.font, self.space, self.align = text.upper(), size, color, font, space, align

    def _w(self):
        return pdfmetrics.stringWidth(self.text, self.font, self.size) + self.space * self.size * max(0, len(self.text) - 1)

    def wrap(self, aw, ah):
        self.aw = aw
        return min(self._w(), aw) if self.align == "left" else aw, self.size * 1.3

    def draw(self):
        c = self.canv
        t = c.beginText()
        x = 0 if self.align == "left" else self.aw - self._w()
        t.setTextOrigin(x, self.size * 0.3)
        t.setFont(self.font, self.size)
        t.setCharSpace(self.space * self.size)
        t.setFillColor(self.color)
        t.textOut(self.text)
        c.drawText(t)


class Eyebrow(Label):
    """The cover's "BUSINESS BLUEPRINT": accent, .2em spacing, a 1.2 pt accent rule 4 mm under it."""

    def __init__(self, text):
        super().__init__(text, 9, ACC, B, 0.2)

    def wrap(self, aw, ah):
        return self._w(), 9 * 1.2 + 4 * mm

    def draw(self):
        c = self.canv
        t = c.beginText()
        t.setTextOrigin(0, 4 * mm + 1.5)
        t.setFont(self.font, self.size)
        t.setCharSpace(self.space * self.size)
        t.setFillColor(self.color)
        t.textOut(self.text)
        c.drawText(t)
        c.setStrokeColor(ACC)
        c.setLineWidth(1.2)
        c.line(0, 0.6, self._w(), 0.6)


def _marker(c, x, y, d, status):
    """Status marker: outline circle = missing, half-filled = partly there, filled = working."""
    r = d / 2
    c.setLineWidth(1)
    c.setStrokeColor(ACC)
    if status == "working":
        c.setFillColor(ACC)
        c.circle(x + r, y + r, r, stroke=1, fill=1)
    else:
        if status == "partial":
            c.setFillColor(ACC)
            p = c.beginPath()
            p.moveTo(x + r, y)
            p.arcTo(x, y, x + d, y + d, startAng=270, extent=-180)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        c.circle(x + r, y + r, r, stroke=1, fill=0)


class Status(Flowable):
    """The marker and the word, always together (never colour alone)."""

    def __init__(self, status, label, size=9.0):
        super().__init__()
        self.status, self.label, self.size = status, label, size

    def wrap(self, aw, ah):
        self.width = 2.8 * mm + 1.8 * mm + pdfmetrics.stringWidth(self.label, S, self.size)
        return self.width, self.size * 1.45

    def draw(self):
        c = self.canv
        d = 2.8 * mm
        base = self.size * 0.42
        _marker(c, 0, base - 0.3 * mm, d, self.status)
        c.setFillColor(INK)
        c.setFont(S, self.size)
        c.drawString(d + 1.8 * mm, base, self.label)


class Square(Flowable):
    """Immediate: filled accent square; Next: outline accent square; ready: an empty ink box."""

    def __init__(self, kind, size=2 * mm, top=1.55 * mm):
        super().__init__()
        self.kind, self.size, self.top = kind, size, top

    def wrap(self, aw, ah):
        return self.size, self.size + self.top

    def draw(self):
        c = self.canv
        if self.kind == "now":
            c.setFillColor(ACC)
            c.rect(0, 0, self.size, self.size, stroke=0, fill=1)
        elif self.kind == "next":
            c.setStrokeColor(ACC)
            c.setLineWidth(1)
            c.rect(0, 0, self.size, self.size, stroke=1, fill=0)
        else:
            c.setStrokeColor(INK)
            c.setLineWidth(0.8)
            c.rect(0, 0, self.size, self.size, stroke=1, fill=0)


class HeadLine(Flowable):
    """A rule across the text width."""

    def __init__(self, width=1.2, color=INK, before=0, after=0):
        super().__init__()
        self.lw, self.color, self.before, self.after = width, color, before, after

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.before + self.after + self.lw

    def draw(self):
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.lw)
        self.canv.line(0, self.after, self.aw, self.after)


def bullets(items, kind, width, style=None, gap=1.2 * mm) -> Table:
    style = style or ("now" if kind == "now" else "nxt")
    rows = [[Square(kind, top=_styles()[style].fontSize * 0.32), P(E(x), style)] for x in items]
    t = Table(rows, colWidths=[5 * mm, width - 5 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), gap),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 0)]))
    return t


def section(n, title) -> list:
    t = Table([[P(f'<font color="#9C7A24">{n}</font>', "h1"), P(E(title), "h1")]], colWidths=[None, CW - 12 * mm])
    t._argW[0] = pdfmetrics.stringWidth(str(n), B, 20) + 4 * mm
    t._argW[1] = CW - t._argW[0]
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5 * mm),
                           ("LINEBELOW", (0, 0), (-1, -1), 1.2, INK), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    return [t, Spacer(1, 4.2 * mm)]


def gap(h=4.2):
    return Spacer(1, h * mm)


def grid(header, rows, widths, numeric=(), pad=2.8) -> Table:
    """Spec table: uppercase muted header over a 1 pt ink rule, 0.5 pt rules between rows."""
    data = ([[Label(h, align="right" if i in numeric else "left") for i, h in enumerate(header)]] if header else []) + rows
    t = Table(data, colWidths=widths, repeatRows=0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5 * mm),
             ("RIGHTPADDING", (-1, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), pad * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), pad * mm),
             ("LINEBELOW", (0, 1 if header else 0), (-1, -1), 0.5, RULE)]
    if header:
        style += [("TOPPADDING", (0, 0), (-1, 0), 0), ("BOTTOMPADDING", (0, 0), (-1, 0), 2 * mm), ("LINEBELOW", (0, 0), (-1, 0), 1, INK)]
    t.setStyle(TableStyle(style))
    return t


def callout(flows, width=CW) -> Table:
    t = Table([[flows]], colWidths=[width])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CALLOUT), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACC),
                           ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 5 * mm),
                           ("TOPPADDING", (0, 0), (-1, -1), 4 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 4 * mm)]))
    return t


# ───────────────────────── the pages ─────────────────────────
def _cover(d) -> list:
    out = [Eyebrow(d["text"]["eyebrow"])]
    title = P(E(d["product"]), "cv_title")
    _, th = title.wrap(W - 48 * mm, H)
    extra = max(0.0, th - 2 * 34 * 1.1)            # a third title line comes out of the space above it
    if d["business_name"]:
        extra += 13 * 1.3 + 3 * mm
    out.append(Spacer(1, max(16 * mm, 42 * mm - extra)))
    if d["business_name"]:
        out += [P(E(d["business_name"]), "cv_biz"), Spacer(1, 3 * mm)]
    out.append(title)
    if d["audience"]:
        sub = P(E(d["audience"]), "cv_sub")
        t = Table([[sub]], colWidths=[135 * mm])
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        out.append(t)
    out.append(Spacer(1, 26 * mm))
    facts = Table([[P(E(k), "facts_k"), P(E(v), "facts_v")] for k, v in d["facts"]], colWidths=[62 * mm, W - 48 * mm - 62 * mm])
    facts.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
                               ("LINEABOVE", (0, 0), (-1, -1), 0.5, RULE), ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE)]))
    out.append(facts)
    return out


def _cover_foot(c, d):
    """The bottom of the cover: prepared by, date, based on; then the confidential line."""
    x0, w = 24 * mm, W - 48 * mm
    y_rule = 53 * mm
    c.setStrokeColor(INK)
    c.setLineWidth(1.2)
    c.line(x0, y_rule, x0 + w, y_rule)
    unit = (w - 16 * mm) / 3.6
    cols = [(x0, unit), (x0 + unit + 8 * mm, unit), (x0 + 2 * unit + 16 * mm, 1.6 * unit)]
    for (x, cw), (label, value) in zip(cols, (("Prepared by", d["coach_name"]), ("Date", d["date"]), ("Based on", d["text"]["based_on"]))):
        lab = Label(label)
        lab.wrapOn(c, cw, 20)
        lab.drawOn(c, x, y_rule - 5 * mm - 7.6)
        v = P(E(value), "foot_v")
        _, vh = v.wrapOn(c, cw, 40 * mm)
        v.drawOn(c, x, y_rule - 5 * mm - 7.6 - 2.5 * mm - vh)
    conf = P(E(f"Confidential. Prepared for {d['owner_name']} only."), "tiny")
    conf.wrapOn(c, w, 20)
    conf.drawOn(c, x0, 22 * mm)


def _summary(d) -> list:
    out = section(1, "Summary") + [P(E(d["summary"]), "body"), gap(), P("What your answers show", "h2"), gap(2)]
    rows = [[P(str(i), "num"), [P(E(f["headline"]), "find_h"), P(E(f["detail"]), "body")]] for i, f in enumerate(d["findings"], 1)]
    t = Table(rows, colWidths=[12 * mm, CW - 12 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6 * mm)]))
    p1, p2 = d["start"]
    start = (f"The two areas that take most of your own time come first: <b>{E(p1)}</b> and <b>{E(p2)}</b>. The rest follow in the "
             "order on the next page: missing first, then partly there, then working.")
    out += [t, P("Where to start", "h2"), gap(2), P(start, "body"), gap(6),
            callout([P(E(d["text"]["callout_title"]), "call_t"), Spacer(1, 1.5 * mm), P(E(d["text"]["callout"]), "body")])]
    return out


def _engines_today(d) -> list:
    rows = [[P(str(e["n"]), "num"), [P(E(e["name"]), "cell_b"), P(E(e["covers"]), "muted")], P(E(e["question"]), "cell"),
             P(E(e["answer"]), "cell_b"), Status(e["status"], e["status_label"])] for e in d["engines"]]
    table = grid(["Priority", "Engine", "We asked", "You said", "Status"], rows, [18 * mm, 33 * mm, 52 * mm, 35 * mm, 28 * mm])
    key = Table([[Label("Status key", align="left"), Status("missing", "Missing"), Status("partial", "Partly there"), Status("working", "Working")]],
                colWidths=[26 * mm, 24 * mm, 32 * mm, CW - 82 * mm])
    key.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                             ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
                             ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE)]))
    return section(2, "Your six engines today") + [P(E(d["text"]["engines_intro"]), "body"), gap(), table, gap(2), key, gap(),
                                                   P("How the order was set", "h2"), gap(2), P(E(d["order_note"]), "body")]


def _engine(e) -> KeepTogether:
    right = Table([[P(f"Priority {e['n']} ·", "right_m"), Status(e["status"], e["status_label"])]], colWidths=[None, None])
    right._argW = [20 * mm, 4.6 * mm + pdfmetrics.stringWidth(e["status_label"], S, 9) + 1 * mm]
    right.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 1.2 * mm), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    head = Table([[P(f'<font color="#9C7A24">3.{e["n"]}</font>&nbsp;&nbsp;{E(e["name"])}', "eng"), right]],
                 colWidths=[CW - sum(right._argW), sum(right._argW)])
    head.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2 * mm), ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                              ("LINEBELOW", (0, 0), (-1, -1), 1.2, INK)]))
    cw = CW - 30 * mm
    answers = []
    for q, a in e["answers"]:
        answers += [P(E(q), "row_q"), P(f"“{E(a)}”", "row_a"), Spacer(1, 0.9 * mm)]
    rows = [[Label("Your answers"), answers[:-1]], [Label("What it means"), P(E(e["means"]), "row")],
            [Label("Immediate"), bullets(e["immediate"], "now", cw)], [Label("Next"), bullets(e["next"], "next", cw)]]
    t = Table(rows, colWidths=[30 * mm, cw])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 2.3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.3 * mm),
                           ("TOPPADDING", (0, 0), (0, -1), 2.8 * mm), ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE)]))
    return KeepTogether([head, t])


def _growth(d) -> list:
    x = '<font color="#9C7A24">&nbsp;&nbsp;×&nbsp;&nbsp;</font>'
    eq = '<font color="#9C7A24">&nbsp;&nbsp;=&nbsp;&nbsp;</font>'
    formula = Table([[P(f"Customers{x}Orders a year{x}Average order{eq}Revenue", "formula")]], colWidths=[CW])
    formula.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 3.4 * mm),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4 * mm), ("LINEABOVE", (0, 0), (-1, -1), 0.5, RULE),
                                 ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE)]))
    widths = [46 * mm, 30 * mm, 30 * mm, 30 * mm, 30 * mm]
    example = grid(["", "Customers", "Orders a year", "Average order", "Revenue"],
                   [[P("Today", "cell_m"), P("100", "right"), P("4", "right"), P("₹25,000", "right"), P("₹1,00,00,000", "right")],
                    [P("With 10% on each", "cell_m"), P("110", "right"), P("4.4", "right"), P("₹27,500", "right"), P("₹1,33,10,000", "right_b")]],
                   widths, numeric=(1, 2, 3, 4))
    how = grid(["Number", "Engines", "How"], [[P(E(g["number"]), "cell_b"), P(E(g["engines"]), "cell"), P(E(g["how"]), "cell")] for g in d["growth"]],
               [30 * mm, 28 * mm, CW - 58 * mm])
    yours = grid(["", "Customers", "Orders a year", "Average order", "Revenue"],
                 [[P(label, "cell_m"), P("", "right"), P("", "right"), P("₹", "right_m"), P("₹", "right_m")] for label in ("Today", "With 10% on each")],
                 widths, numeric=(1, 2, 3, 4))
    now = d["growth_now"]
    return section(4, "Your growth number") + [
        P(E(d["text"]["growth_intro"]), "body"), gap(3), formula, gap(3), P(E(d["text"]["growth_rule"]), "body"), gap(2),
        P('A worked example <font name="BP-Inter" size="9.4" color="#767676">(an example, not your figures)</font>', "h2"), gap(1.5), example,
        P("Which engines move which number", "h2"), gap(1.5), how, P("Your figures", "h2"), gap(1.5), yours, gap(5),
        callout([P(f"<b>Immediate:</b> {E(now[0].lower() + now[1:])}", "body")])]


def _plan(d) -> list:
    wn = wx = (CW - 8 * mm - 29 * mm) / 2
    rows = [[P(str(e["n"]), "num"), [P(E(e["name"]), "plan_b"), Spacer(1, 0.6 * mm), Status(e["status"], e["status_label"], 8.6)],
             bullets(e["immediate"], "now", wn - 3 * mm, "cell_now", 0.6 * mm), bullets(e["next"], "next", wx, "cell_next", 0.6 * mm)]
            for e in d["engines"]]
    rows.append([P("+", "num"), P("Growth number", "plan_b"), bullets([d["growth_now"]], "now", wn - 3 * mm, "cell_now"),
                 bullets([d["growth_next"]], "next", wx, "cell_next")])
    return section(5, "Your plan on one page") + [P(E(d["text"]["plan_intro"]), "body"), gap(3),
                                                  grid(["#", "Engine", "Immediate", "Next"], rows, [8 * mm, 29 * mm, wn, wx], pad=2.1)]


def _ready(d) -> list:
    rows = [[Square("box", 3.6 * mm, 1.0 * mm), P(E(x), "body")] for x in d["ready"]]
    t = Table(rows, colWidths=[9 * mm, CW - 9 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 2.4 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4 * mm),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE)]))
    who = " · ".join(x for x in (d["coach_name"], d["coach_phone"]) if x)
    box = callout([Label("Your coach"), Spacer(1, 2 * mm), P(E(who), "find_h"), Spacer(1, 1 * mm), P(E(d["text"]["coach_line"]), "body")])
    return section(6, "Before we start") + [P(E(d["text"]["ready_intro"]), "body"), gap(2), t, gap(6), box]


# ───────────────────────── the document ─────────────────────────
def _build(d: dict, total: int) -> tuple[bytes, int]:
    buf = BytesIO()

    def chrome(c, doc):
        c.saveState()
        c.setFont(R, 7.8)
        c.setFillColor(MUTED)
        top = H - 12 * mm - 7.8
        c.drawString(SIDE, top, f"Business Blueprint · {d['owner_name']}")
        c.drawRightString(W - SIDE, top, d["header_right"])
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.line(SIDE, top - 2.2 * mm - 1.5, W - SIDE, top - 2.2 * mm - 1.5)
        c.line(SIDE, 11 * mm + 7.8 + 2.2 * mm, W - SIDE, 11 * mm + 7.8 + 2.2 * mm)
        c.drawString(SIDE, 11 * mm, f"Prepared by {d['coach_name']} · {d['date']}")
        c.drawRightString(W - SIDE, 11 * mm, f"{doc.page} / {total}")
        c.restoreState()

    def cover(c, doc):
        c.saveState()
        _cover_foot(c, d)
        c.restoreState()

    doc = BaseDocTemplate(buf, pagesize=A4, title=f"Business Blueprint — {d['business_name'] or d['product']}",
                          author=d["coach_name"], subject=f"Prepared for {d['owner_name']}", creator="OwnerDesk")
    doc.addPageTemplates([
        PageTemplate("cover", [Frame(24 * mm, 60 * mm, W - 48 * mm, H - 30 * mm - 60 * mm, 0, 0, 0, 0)], onPage=cover),
        PageTemplate("body", [Frame(SIDE, BOTTOM, CW, H - TOP - BOTTOM, 0, 0, 0, 0)], onPage=chrome),
    ])
    e = d["engines"]
    story = [*_cover(d), NextPageTemplate("body"), PageBreak(),
             *_summary(d), PageBreak(), *_engines_today(d), PageBreak(),
             *section(3, "Engine by engine"), P(E(d["text"]["detail_intro"]), "body"), gap(4), _engine(e[0]), gap(5), _engine(e[1]), PageBreak(),
             _engine(e[2]), gap(5), _engine(e[3]), PageBreak(), _engine(e[4]), gap(5), _engine(e[5]), PageBreak(),
             *_growth(d), PageBreak(), *_plan(d), PageBreak(), *_ready(d)]
    doc.build(story)
    return buf.getvalue(), doc.page


def render(d: dict) -> tuple[bytes, int]:
    """The PDF and its page count (9 when everything fits)."""
    _fonts()
    data, pages = _build(d, PAGES)
    if pages != PAGES:
        data, pages = _build(d, pages)
    return data, pages
