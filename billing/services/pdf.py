from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as PdfImage
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from billing.services.logo_storage import logo_bytes_for_url
from billing.templatetags.billing_format import format_fcfa

GREEN = colors.HexColor("#0F6B4F")
INK = colors.HexColor("#1B2420")
MUTED = colors.HexColor("#5C6A63")
RULE = colors.HexColor("#E8E0D2")


def _paragraph(value, style):
    return Paragraph(escape(str(value or "")).replace("\n", "<br/>"), style)


def build_invoice_pdf(invoice, profile):
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"Facture {invoice.number}",
        author=profile.company_name,
    )
    base = getSampleStyleSheet()
    company = ParagraphStyle(
        "Company", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=GREEN
    )
    heading = ParagraphStyle(
        "InvoiceTitle",
        parent=base["Title"],
        fontName="Times-Bold",
        fontSize=25,
        leading=29,
        textColor=GREEN,
        alignment=TA_RIGHT,
    )
    body = ParagraphStyle(
        "InvoiceBody",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=14,
        textColor=INK,
    )
    small = ParagraphStyle("InvoiceSmall", parent=body, fontSize=8, leading=11, textColor=MUTED)
    right = ParagraphStyle("InvoiceRight", parent=body, alignment=TA_RIGHT)
    story = []

    logo_data = logo_bytes_for_url(profile.logo_url)
    if logo_data:
        try:
            issuer_mark = PdfImage(
                BytesIO(logo_data), width=28 * mm, height=16 * mm, kind="proportional"
            )
        except (OSError, ValueError):
            issuer_mark = _paragraph(profile.company_name, company)
    else:
        issuer_mark = _paragraph(profile.company_name, company)

    header = Table(
        [
            [issuer_mark, _paragraph("FACTURE", heading)],
            [_paragraph(profile.address, small), _paragraph(invoice.number, right)],
        ],
        colWidths=[87 * mm, 87 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.extend([header, Spacer(1, 12 * mm)])

    issuer_lines = [
        "ÉMISE PAR",
        profile.company_name,
        profile.address,
        profile.phone,
        profile.email,
    ]
    if profile.nif:
        issuer_lines.append(f"NIF {profile.nif}")
    if profile.rccm:
        issuer_lines.append(f"RCCM {profile.rccm}")
    client_lines = [
        "FACTURÉ À",
        invoice.client.name,
        invoice.client.address,
        invoice.client.phone,
        invoice.client.email,
    ]
    parties = Table(
        [
            [_paragraph("\n".join(issuer_lines), body), _paragraph("\n".join(client_lines), body)],
            [
                _paragraph(f"Date d’émission : {invoice.issue_date:%d/%m/%Y}", small),
                _paragraph(f"Échéance : {invoice.due_date:%d/%m/%Y}", small),
            ],
        ],
        colWidths=[87 * mm, 87 * mm],
    )
    parties.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])
    )
    story.append(parties)

    rows = [["Description", "Qté", "Prix unitaire", "Total HT"]]
    for line in invoice.lines.all():
        rows.append(
            [
                _paragraph(line.description, body),
                format(line.quantity, "f"),
                format_fcfa(line.unit_price),
                format_fcfa(line.line_total),
            ]
        )
    line_table = Table(rows, colWidths=[88 * mm, 18 * mm, 34 * mm, 34 * mm], repeatRows=1)
    line_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3EEE5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, GREEN),
                ("LINEBELOW", (0, 1), (-1, -1), 0.35, RULE),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.extend([Spacer(1, 8 * mm), line_table, Spacer(1, 5 * mm)])

    totals = Table(
        [
            ["Sous-total HT", format_fcfa(invoice.subtotal)],
            [
                f"TVA ({invoice.vat_rate if invoice.vat_enabled else 0} %)",
                format_fcfa(invoice.vat_amount),
            ],
            ["TOTAL À PAYER", format_fcfa(invoice.total)],
        ],
        colWidths=[57 * mm, 40 * mm],
        hAlign="RIGHT",
    )
    totals.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONTNAME", (0, 0), (-1, 1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, 1), 9),
                ("TEXTCOLOR", (0, 0), (-1, 1), MUTED),
                ("LINEABOVE", (0, 2), (-1, 2), 0.8, RULE),
                ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
                ("FONTSIZE", (0, 2), (-1, 2), 11),
                ("TEXTCOLOR", (0, 2), (-1, 2), GREEN),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(totals)
    if invoice.notes or invoice.payment_terms or profile.iban_or_mobile_money:
        story.append(Spacer(1, 10 * mm))
        footer_text = "Conditions de paiement\n" + (invoice.payment_terms or "")
        footer_text += "\n\nNote\n" + (invoice.notes or "")
        if profile.iban_or_mobile_money:
            footer_text += "\n\nInstructions de paiement\n" + profile.iban_or_mobile_money
        story.append(_paragraph(footer_text, small))

    def draw_footer(canvas, _document):
        canvas.saveState()
        canvas.setStrokeColor(GREEN)
        canvas.setLineWidth(2)
        canvas.line(18 * mm, 15 * mm, A4[0] - 18 * mm, 15 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, profile.company_name)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, invoice.number)
        canvas.restoreState()

    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buffer.getvalue()
