"""PDF files for the GovShield demo: money receipts, invoices and approved documents.

Standard library only (nothing to install on the server). Every document is one A4 page drawn with
the built-in Helvetica font, coloured boxes and lines. Each page carries a DEMO notice at the top and
bottom. The layout has no signature, seal, emblem or official-looking heading.

The built-in fonts show Windows-1252 characters only, so any other character (for example Bangla
letters in a name) is shown as "?".
"""

PAGE_W = 595            # A4 in points
PAGE_H = 842
MARGIN = 48
CONTENT_W = PAGE_W - 2 * MARGIN

NAVY = "#0b3450"
INK = "#0f172a"
GREY = "#64748b"
RULE = "#e2e8f0"
BOX = "#f1f5f9"
DEMO_BG = "#fef3c7"
DEMO_INK = "#854d0e"
PAID_BG = "#d1fae5"
PAID_EDGE = "#6ee7b7"
PAID_INK = "#065f46"

DEMO_RECEIPT = "DEMO RECEIPT · Simulated payment · No real money was transferred"
DEMO_INVOICE = "DEMO INVOICE · Simulated payment · No real money was transferred"
DEMO_DOCUMENT = "DEMO DOCUMENT · Fictional data · Not an official government document"
RECEIPT_FOOTER = ("This is a computer-generated receipt from a fictional demo portal. It is not an official "
                  "government receipt and does not prove a payment to any public office.")
INVOICE_FOOTER = ("This is a computer-generated invoice from a fictional demo portal. It is not an official "
                  "government invoice.")
DOCUMENT_FOOTER = ("This is a computer-generated document from a fictional demo portal. It is not an official "
                   "government document.")

# Helvetica glyph widths (1/1000 em) for the characters 32 to 126
_HELV = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]


def _line(text):
    """One line of text the built-in fonts can show."""
    return " ".join(str(text).encode("cp1252", "replace").decode("cp1252").split())


def _width(text, size, bold=False):
    total = 0
    for ch in text:
        code = ord(ch)
        total += _HELV[code - 32] if 32 <= code <= 126 else 556
    return total * size / 1000.0 * (1.06 if bold else 1.0)


def _fit(text, size, max_width, bold=False):
    """The font size, reduced if needed, so that the text fits the width."""
    while size > 7 and _width(text, size, bold) > max_width:
        size -= 0.5
    return size


def _wrap(text, size, max_width):
    lines, line = [], ""
    for word in _line(text).split(" "):
        candidate = (line + " " + word) if line else word
        if line and _width(candidate, size) > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def _rgb(hex_color):
    value = hex_color.lstrip("#")
    return " ".join("%.3f" % (int(value[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def _pdf_string(text):
    return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _money(value):
    return "BDT {:,.2f}".format(float(value))


class _Page:
    """Drawing commands for one page. Positions count down from the top edge, like a web page."""

    def __init__(self):
        self.ops = []

    def box(self, x, top, w, h, fill, edge=None):
        self.ops.append("%s rg" % _rgb(fill))
        if edge:
            self.ops.append("%s RG 0.8 w %.2f %.2f %.2f %.2f re B" % (_rgb(edge), x, PAGE_H - top - h, w, h))
        else:
            self.ops.append("%.2f %.2f %.2f %.2f re f" % (x, PAGE_H - top - h, w, h))

    def rule(self, x1, x2, top, color, width=0.6):
        self.ops.append("%s RG %.2f w %.2f %.2f m %.2f %.2f l S"
                        % (_rgb(color), width, x1, PAGE_H - top, x2, PAGE_H - top))

    def text(self, x, baseline, value, size, color, bold=False):
        value = _line(value)
        self.ops.append("BT /%s %.1f Tf %s rg %.2f %.2f Td %s Tj ET"
                        % ("F2" if bold else "F1", size, _rgb(color), x, PAGE_H - baseline, _pdf_string(value)))

    def text_right(self, right, baseline, value, size, color, bold=False):
        value = _line(value)
        self.text(right - _width(value, size, bold), baseline, value, size, color, bold)

    def text_center(self, center, baseline, value, size, color, bold=False):
        value = _line(value)
        self.text(center - _width(value, size, bold) / 2.0, baseline, value, size, color, bold)

    def content(self):
        return "\n".join(self.ops).encode("cp1252")


def _demo_band(page, text, top):
    page.box(0, top, PAGE_W, 28, DEMO_BG)
    page.text_center(PAGE_W / 2.0, top + 18, text, 8.5, DEMO_INK, bold=True)


def _status_pill(page, status, right, top):
    label = _line(status).upper()
    w = _width(label, 9.5, bold=True) + 26
    x = right - w
    page.box(x, top, w, 22, PAID_BG, edge=PAID_EDGE)
    page.text_center(x + w / 2.0, top + 15, label, 9.5, PAID_INK, bold=True)


def _page(demo, office, subtitle, number_label, number, date, hero_label, hero_text, hero_size,
          status, rows, footer):
    """The layout shared by receipts, invoices and approved documents."""
    page = _Page()
    _demo_band(page, demo, 0)

    page.text(MARGIN, 66, office, 17, NAVY, bold=True)
    page.text(MARGIN, 84, subtitle.upper(), 9, GREY, bold=True)
    page.text_right(PAGE_W - MARGIN, 66, "%s: %s" % (number_label, number), 10, INK, bold=True)
    page.text_right(PAGE_W - MARGIN, 82, date, 9, GREY)
    page.rule(MARGIN, PAGE_W - MARGIN, 96, NAVY, 1.5)

    page.box(MARGIN, 112, CONTENT_W, 76, BOX)
    page.text(MARGIN + 18, 136, hero_label, 8.5, GREY, bold=True)
    hero_size = _fit(hero_text, hero_size, CONTENT_W - 190, bold=True)
    page.text(MARGIN + 18, 166, hero_text, hero_size, NAVY, bold=True)
    _status_pill(page, status, PAGE_W - MARGIN - 18, 134)

    page.text(MARGIN, 212, "DETAILS", 8.5, GREY, bold=True)
    top = 226
    page.rule(MARGIN, PAGE_W - MARGIN, top, RULE)
    for label, value in rows:
        page.text(MARGIN + 12, top + 17, label.upper(), 7.5, GREY, bold=True)
        value_size = _fit(_line(value), 10.5, CONTENT_W - 212)
        page.text(MARGIN + 200, top + 17, value, value_size, INK)
        top += 26
        page.rule(MARGIN, PAGE_W - MARGIN, top, RULE)

    top += 30
    for line in _wrap(footer, 8.5, CONTENT_W):
        page.text(MARGIN, top, line, 8.5, GREY)
        top += 12

    _demo_band(page, demo, PAGE_H - 28)
    return page


def _assemble(page, title):
    """Wraps one page into a complete PDF file (version 1.4, cross-reference table included)."""
    content = page.content()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        ("<< /Title %s /Producer (GovShield demo) >>" % _pdf_string(_line(title))).encode("cp1252"),
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 7 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_at)
    return bytes(out)


def receipt_pdf(r):
    """Money receipt. r is the dictionary made by payment_receipt() in server.py."""
    page = _page(
        demo=DEMO_RECEIPT, office=r["office"], subtitle="Money Receipt",
        number_label="Receipt no.", number=r["receiptNo"], date=r["date"],
        hero_label="TOTAL PAID", hero_text=_money(r["amount"]), hero_size=24,
        status=r["status"],
        rows=[("Payer name", r["payerName"]), ("NID (masked)", r["payerNid"]), ("Payment for", r["type"]),
              ("Reference no.", r["reference"]), ("Method", r["method"])],
        footer=RECEIPT_FOOTER,
    )
    return _assemble(page, "Money Receipt " + r["receiptNo"])


def invoice_pdf(r):
    """Invoice for a paid application. r is the dictionary made by application_invoice() in server.py."""
    page = _page(
        demo=DEMO_INVOICE, office=r["office"], subtitle="Invoice",
        number_label="Invoice no.", number=r["invoiceNo"], date=r["date"],
        hero_label="TOTAL PAID", hero_text=_money(r["amount"]), hero_size=24,
        status=r["status"],
        rows=[("Application ID", r["applicationId"]), ("Service", r["service"]),
              ("Applicant name", r["applicantName"]), ("NID (masked)", r["nidMasked"]),
              ("Item", r["item"]), ("Payment method", r["method"]), ("Transaction ID", r["transactionId"])],
        footer=INVOICE_FOOTER,
    )
    return _assemble(page, "Invoice " + r["invoiceNo"])


def document_pdf(doc):
    """Invoice or receipt, whichever the administrator's document lookup returned."""
    return invoice_pdf(doc) if doc.get("kind") == "invoice" else receipt_pdf(doc)


def approved_pdf(d):
    """Approved document for a citizen's application. d is made by application_document() in server.py."""
    page = _page(
        demo=DEMO_DOCUMENT, office="GovShield", subtitle="Digital Government Services Portal",
        number_label="Reference", number=d["reference"], date=d["date"],
        hero_label="DOCUMENT", hero_text=d["service"], hero_size=20,
        status="Approved",
        rows=[("Reference", d["reference"]), ("Issued to", d["holder"]), ("NID (masked)", d["nid"]),
              ("Application date", d["date"]), ("Status", "Approved")],
        footer=DOCUMENT_FOOTER,
    )
    return _assemble(page, "Approved document " + d["reference"])
