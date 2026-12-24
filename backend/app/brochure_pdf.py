"""
A brochure as an A4 PDF in the owner's brand: a headline band with their logo, every section, what customers say, and how to
reach them. Drawn with the lead magnet's page builder (magnet_pdf.Doc), so Hindi and Marathi render correctly. No AI here.
"""
import threading

from PIL import Image

from . import designs
from .magnet_pdf import DPI, H, MUTED, W, Doc

_RENDERS = threading.BoundedSemaphore(3)       # drawing a page takes CPU: a few at a time, the rest wait their turn


class Brochure(Doc):
    def footers(self) -> None:
        name, total = self.business.get("name", ""), len(self.pages)
        for i, c in enumerate(self.pages, 1):
            f = c.font("body", 22, name)
            c.draw.text((c.pad, H - c.pad + 10), name[:70], font=f, fill=MUTED)
            label = f"{i} / {total}"
            c.draw.text((W - c.pad - f.getlength(label), H - c.pad + 10), label, font=f, fill=MUTED)


def render(content: dict, contact: list[str], label: str, design: dict, business: dict, logo: Image.Image | None) -> bytes:
    with _RENDERS:
        return designs.pdf(pages(content, contact, label, design, business, logo), DPI)


def pages(content: dict, contact: list[str], label: str, design: dict, business: dict, logo: Image.Image | None) -> list[Image.Image]:
    doc = Brochure(design, business, logo, label)
    c = doc.new_page()
    band = int(H * 0.36)
    c.draw.rectangle((0, 0, W, band), fill=c.primary)
    c.draw.rectangle((0, band, W, band + 12), fill=c.accent)
    c.brand_mark(business.get("name", ""), c.pad, c.pad - 20, 90, c.on_primary, int(W * 0.6))
    y = c.pad + 130
    y += c.text(content.get("headline", ""), c.pad, y, W - 2 * c.pad, 230, "heading", 68, c.on_primary, leading=1.12, min_size=38) + 24
    c.text(content.get("subheadline", ""), c.pad, y, W - 2 * c.pad, max(40, band - y - 24), "body", 32, c.on_primary, leading=1.35, min_size=20)
    doc.y = band + 70
    for s in content.get("sections") or []:
        if s.get("heading"):
            doc.room(190)
            doc.para(s["heading"], size=40, color=c.primary, role="heading", leading=1.2, gap=12)
        for chunk in [x for x in (s.get("text") or "").split("\n") if x.strip()]:
            doc.para(chunk, size=28, gap=12)
        for x in s.get("points") or []:
            doc.point(x, tick=False, size=28)
        doc.y += 26
    if content.get("proof"):
        doc.room(190)
        doc.para("What our customers say", size=40, color=c.primary, role="heading", leading=1.2, gap=12)
        for x in content["proof"]:
            doc.para(f"“{x}”", size=28, gap=12)
        doc.y += 26
    doc.room(170 + 46 * len(contact))
    if content.get("cta"):
        doc.para(content["cta"], size=34, color=c.primary, role="heading", leading=1.25, gap=16)
    for x in contact:
        doc.para(x, size=28, gap=4)
    doc.footers()
    return [p.img for p in doc.pages]
