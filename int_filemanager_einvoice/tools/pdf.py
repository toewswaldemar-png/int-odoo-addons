"""Draw a readable page of an e-invoice (a visual aid: the XML is the invoice).

The module uses reportlab, which Odoo needs anyway, and the font that reportlab brings (Bitstream Vera, with the
letters of Western Europe and the euro sign), so it needs no program on the server.
"""

import io
import os
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT = "IntEinvoiceVera"
FONT_BOLD = "IntEinvoiceVeraBd"

# What the text of the page says; the module that calls passes the translations.
LABELS = {
    "invoice": "Invoice",
    "credit_note": "Credit note",
    "seller": "From",
    "buyer": "To",
    "number": "Invoice number",
    "date": "Date",
    "due_date": "Due",
    "delivery_date": "Delivery date",
    "buyer_reference": "Buyer reference",
    "position": "Pos.",
    "description": "Description",
    "quantity": "Quantity",
    "unit_price": "Unit price",
    "discount": "Discount",
    "tax_rate": "VAT",
    "net": "Net",
    "total_net": "Net total",
    "total_tax": "VAT",
    "total_gross": "Gross total",
    "prepaid": "Prepaid",
    "payable": "Amount due",
    "payment": "Payment",
    "iban": "IBAN",
    "bic": "BIC",
    "reference": "Payment reference",
    "account_holder": "Account holder",
    "contact": "Contact",
    "phone": "Phone",
    "delivery_address": "Delivery address",
    "object_reference": "Object reference",
    "discount_percent": "Discount",
    "terms": "Terms",
    "notes": "Notes",
    "footer": "Reading aid made from the XML file. The XML file is the invoice.",
    "piece": "pcs",
}

# UN/ECE units of measure (recommendation 20) that invoices often use.
UNITS = {
    "HUR": "h",
    "DAY": "d",
    "MIN": "min",
    "KGM": "kg",
    "GRM": "g",
    "MTR": "m",
    "LTR": "l",
    "MTK": "m²",
    "KMT": "km",
}
PIECES = {"C62", "H87", "XPP", "EA", "XPK", "XBX"}


def _register_fonts():
    if FONT not in pdfmetrics.getRegisteredFontNames():
        folder = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
        pdfmetrics.registerFont(TTFont(FONT, os.path.join(folder, "Vera.ttf")))
        pdfmetrics.registerFont(TTFont(FONT_BOLD, os.path.join(folder, "VeraBd.ttf")))
        pdfmetrics.registerFontFamily(
            FONT,
            normal=FONT,
            bold=FONT_BOLD,
            italic=FONT,
            boldItalic=FONT_BOLD,
        )


def _plain_amount(value):
    return f"{value:,.2f}"


def _plain_date(value):
    return value.isoformat() if value else ""


def _plain_quantity(value):
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def render(
    invoice,
    labels=None,
    amount=_plain_amount,
    day=_plain_date,
    quantity=_plain_quantity,
):
    """Return the PDF of ``invoice`` (an ``EInvoice``) as bytes.

    :param labels: the texts of the page by the keys of ``LABELS``; missing keys keep the English text
    :param amount: formats an amount
    :param day: formats a date
    :param quantity: formats a quantity
    """
    _register_fonts()
    text = {**LABELS, **(labels or {})}
    normal = ParagraphStyle("normal", fontName=FONT, fontSize=9, leading=12)
    small = ParagraphStyle(
        "small",
        parent=normal,
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#555555"),
    )
    heading = ParagraphStyle(
        "heading",
        parent=normal,
        fontName=FONT_BOLD,
        fontSize=15,
        leading=19,
        spaceAfter=4,
    )
    right = ParagraphStyle("right", parent=normal, alignment=TA_RIGHT)
    bold_right = ParagraphStyle("bold_right", parent=right, fontName=FONT_BOLD)
    head = ParagraphStyle(
        "head",
        parent=normal,
        fontName=FONT_BOLD,
        fontSize=8,
        textColor=colors.HexColor("#333333"),
    )
    head_right = ParagraphStyle("head_right", parent=head, alignment=TA_RIGHT)

    def para(value, style=normal):
        return Paragraph(escape(str(value or "")).replace("\n", "<br/>"), style)

    def party(label, who):
        lines = [
            who.name,
            who.street,
            " ".join(part for part in (who.zip, who.city) if part),
            who.country,
            who.email,
        ]
        if who.vat:
            lines.append(f"VAT ID {who.vat}")
        contact = [who.contact_name, who.contact_phone]
        if who.contact_email != who.email:
            contact.append(who.contact_email)
        if any(contact):
            lines.append(
                f"{text['contact']}: " + ", ".join(part for part in contact if part),
            )
        body = "<br/>".join(escape(line) for line in lines if line)
        return [
            Paragraph(f"<b>{escape(text[label])}</b>", small),
            Paragraph(body, normal),
        ]

    story = []
    title = text["credit_note"] if invoice.kind == "credit_note" else text["invoice"]
    story.append(Paragraph(escape(f"{title} {invoice.number}"), heading))
    story.append(Spacer(1, 3 * mm))

    seller, buyer = party("seller", invoice.seller), party("buyer", invoice.buyer)
    parties = Table([[seller, buyer]], colWidths=[85 * mm, 85 * mm])
    parties.setStyle(
        TableStyle(
            [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)],
        ),
    )
    story.append(parties)
    story.append(Spacer(1, 4 * mm))

    meta = [
        (text["date"], day(invoice.issue_date)),
        (text["due_date"], day(invoice.due_date)),
        (text["delivery_date"], day(invoice.delivery_date)),
        (text["buyer_reference"], invoice.buyer_reference),
        (text["object_reference"], invoice.object_reference),
    ]
    meta = [(label, value) for label, value in meta if value]
    if meta:
        table = Table(
            [[para(label, small), para(value)] for label, value in meta],
            colWidths=[40 * mm, 110 * mm],
            hAlign="LEFT",
        )
        table.setStyle(
            TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                ],
            ),
        )
        story.append(table)
        story.append(Spacer(1, 4 * mm))

    rows = [
        [
            para(text["position"], head),
            para(text["description"], head),
            para(text["quantity"], head_right),
            para(text["unit_price"], head_right),
            para(text["tax_rate"], head_right),
            para(text["net"], head_right),
        ],
    ]
    for line in invoice.lines:
        unit = text["piece"] if line.unit in PIECES else UNITS.get(line.unit, line.unit)
        name = f"<b>{escape(line.name)}</b>" if line.name else ""
        if line.description and line.description != line.name:
            name += ("<br/>" if name else "") + escape(line.description)
        if line.seller_code and line.seller_code != line.name:
            name += f"<br/><font size='7.5' color='#555555'>{escape(line.seller_code)}</font>"
        if line.discount:
            discount = f"{text['discount']}: {amount(line.discount)}"
            if line.discount_percent is not None:
                discount += f" ({quantity(line.discount_percent)} %)"
            if line.discount_reason:
                discount += f" - {line.discount_reason}"
            name += f"<br/><font size='7.5' color='#555555'>{escape(discount)}</font>"
        rows.append(
            [
                para(line.number),
                Paragraph(name, normal),
                para(f"{quantity(line.quantity)} {unit}".strip(), right),
                para(amount(line.unit_price), right),
                para(
                    ""
                    if line.tax_rate is None
                    else f"{quantity(line.tax_rate)} % {line.tax_category}".strip(),
                    right,
                ),
                para(amount(line.net), right),
            ],
        )
    lines = Table(
        rows,
        colWidths=[12 * mm, 70 * mm, 24 * mm, 24 * mm, 14 * mm, 26 * mm],
        repeatRows=1,
    )
    lines.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#333333")),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#cccccc")),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ],
        ),
    )
    story.append(lines)
    story.append(Spacer(1, 4 * mm))

    currency = invoice.currency
    totals = [
        [
            para(text["total_net"], right),
            para(f"{amount(invoice.net)} {currency}", right),
        ],
    ]
    for part in invoice.tax_parts:
        label = (
            f"{text['total_tax']} {quantity(part.rate)} %"
            if part.rate is not None
            else text["total_tax"]
        )
        totals.append(
            [para(label, right), para(f"{amount(part.tax)} {currency}", right)],
        )
    if not invoice.tax_parts:
        totals.append(
            [
                para(text["total_tax"], right),
                para(f"{amount(invoice.tax)} {currency}", right),
            ],
        )
    totals.append(
        [
            para(text["total_gross"], right),
            para(f"{amount(invoice.gross)} {currency}", right),
        ],
    )
    if invoice.prepaid:
        totals.append(
            [
                para(text["prepaid"], right),
                para(f"{amount(invoice.prepaid)} {currency}", right),
            ],
        )
    totals.append(
        [
            para(text["payable"], bold_right),
            para(f"{amount(invoice.payable)} {currency}", bold_right),
        ],
    )
    table = Table(totals, colWidths=[40 * mm, 35 * mm], hAlign="RIGHT")
    table.setStyle(
        TableStyle([("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.HexColor("#333333"))]),
    )
    story.append(table)
    story.append(Spacer(1, 6 * mm))

    payment = [
        (text["account_holder"], invoice.account_holder),
        (text["iban"], invoice.iban),
        (text["bic"], invoice.bic),
        (text["reference"], invoice.payment_reference),
        (text["terms"], invoice.payment_terms),
    ]
    payment = [(label, value) for label, value in payment if value]
    if payment:
        story.append(Paragraph(f"<b>{escape(text['payment'])}</b>", normal))
        table = Table(
            [[para(label, small), para(value)] for label, value in payment],
            colWidths=[40 * mm, 130 * mm],
            hAlign="LEFT",
        )
        table.setStyle(
            TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                ],
            ),
        )
        story.append(table)
        story.append(Spacer(1, 4 * mm))
    delivery = invoice.delivery
    address = [
        delivery.name,
        delivery.street,
        " ".join(part for part in (delivery.zip, delivery.city) if part),
        delivery.country,
    ]
    if any(address):
        story.append(Paragraph(f"<b>{escape(text['delivery_address'])}</b>", normal))
        story.append(para(", ".join(part for part in address if part), normal))
        story.append(Spacer(1, 4 * mm))
    if invoice.notes:
        story.append(Paragraph(f"<b>{escape(text['notes'])}</b>", normal))
        for note in invoice.notes:
            story.append(para(note, normal))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont(FONT, 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(20 * mm, 10 * mm, text["footer"])
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, str(canvas.getPageNumber()))
        canvas.drawString(20 * mm, 13.5 * mm, invoice.customization)
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{title} {invoice.number}",
        author=invoice.seller.name,
        invariant=True,
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
