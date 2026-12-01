from datetime import date
from decimal import Decimal

from odoo.tests.common import BaseCase, tagged

from . import samples
from odoo.addons.int_filemanager_einvoice.tools import parser, pdf


@tagged("post_install", "-at_install")
class TestParser(BaseCase):
    """The reading of UBL and CII invoices, and the PDF view; no database is needed."""

    def test_a_ubl_invoice_is_read(self):
        invoice = parser.parse(samples.UBL.encode())
        self.assertEqual((invoice.syntax, invoice.kind), ("ubl", "invoice"))
        self.assertEqual(invoice.number, "RE-2026-0042")
        self.assertEqual(invoice.issue_date, date(2026, 5, 4))
        self.assertEqual(invoice.due_date, date(2026, 5, 18))
        self.assertEqual(invoice.currency, "EUR")
        self.assertEqual(invoice.seller.name, "Muster Werkstatt GmbH")
        self.assertEqual(invoice.seller.vat, "DE111111125")
        self.assertEqual(
            (invoice.seller.zip, invoice.seller.city),
            ("12345", "Musterstadt"),
        )
        self.assertEqual(invoice.seller.email, "info@muster-werkstatt.example")
        self.assertEqual(invoice.buyer.name, "Beispiel Handel GmbH")
        self.assertEqual(invoice.buyer_reference, "KD-1001")
        self.assertEqual(
            (invoice.iban, invoice.bic),
            ("DE02120300000000202051", "BYLADEM1001"),
        )
        self.assertEqual(invoice.payment_reference, "KD-1001_RE-2026-0042")
        self.assertEqual(
            (invoice.net, invoice.tax, invoice.gross, invoice.payable),
            (200, 38, 238, 238),
        )
        self.assertEqual(
            [(part.rate, part.base, part.tax) for part in invoice.tax_parts],
            [(19, 200, 38)],
        )
        self.assertEqual(invoice.notes, ["Fahrzeug AB-CD 123"])

    def test_the_lines_of_a_ubl_invoice(self):
        first, second = parser.parse(samples.UBL.encode()).lines
        self.assertEqual(
            (first.number, first.name, first.unit, first.seller_code),
            ("10", "Arbeitszeit Werkstatt", "HUR", "AZ-1"),
        )
        self.assertEqual(
            (first.quantity, first.unit_price, first.net, first.discount),
            (2, 50, 100, 0),
        )
        self.assertEqual(first.tax_rate, Decimal(19))
        # The discount is the amount that the sender took off the price of the line.
        self.assertEqual(
            (second.unit_price, second.discount, second.net),
            (150, 50, 100),
        )
        self.assertEqual(second.description, "Ein Ersatzteil, 33 % Rabatt")

    def test_the_contact_the_account_holder_the_delivery_and_the_object(self):
        invoice = parser.parse(samples.UBL.encode())
        self.assertEqual(
            (
                invoice.seller.contact_name,
                invoice.seller.contact_phone,
                invoice.seller.contact_email,
            ),
            ("Erika Beispiel", "01234/5678", "info@muster-werkstatt.example"),
        )
        self.assertEqual(invoice.account_holder, "Muster Werkstatt GmbH")
        self.assertEqual(
            (invoice.delivery.street, invoice.delivery.zip, invoice.delivery.city),
            ("Lieferweg 9", "99999", "Lieferstadt"),
        )
        self.assertEqual(
            invoice.object_reference,
            "FAHRZEUG#AB-CD 123#FIN0000000000001",
        )

    def test_the_discount_and_the_tax_category_of_a_line(self):
        first, second = parser.parse(samples.UBL.encode()).lines
        self.assertEqual(
            (first.discount_percent, first.discount_reason, first.tax_category),
            (None, "", "S"),
        )
        self.assertEqual((second.discount, second.discount_reason), (50, "Treuerabatt"))
        self.assertEqual(round(second.discount_percent, 2), Decimal("33.33"))

    def test_a_cii_credit_note_is_read(self):
        invoice = parser.parse(samples.CII.encode())
        self.assertEqual((invoice.syntax, invoice.kind), ("cii", "credit_note"))
        self.assertEqual(invoice.number, "GS-77")
        self.assertEqual(invoice.issue_date, date(2026, 6, 10))
        self.assertEqual(invoice.due_date, date(2026, 6, 24))
        self.assertEqual(invoice.delivery_date, date(2026, 6, 8))
        self.assertEqual(invoice.seller.vat, "DE222222223")
        self.assertEqual(
            (invoice.seller.street, invoice.seller.zip),
            ("Ölweg 3", "10115"),
        )
        self.assertEqual(
            (invoice.iban, invoice.bic),
            ("DE89370400440532013000", "COBADEFFXXX"),
        )
        self.assertEqual(
            (invoice.net, invoice.tax, invoice.gross),
            (50, Decimal("3.50"), Decimal("53.50")),
        )
        (line,) = invoice.lines
        self.assertEqual(
            (line.name, line.unit, line.quantity, line.net),
            ("Schmierstoff", "LTR", 5, 50),
        )
        self.assertEqual(line.tax_rate, Decimal(7))

    def test_an_xml_file_that_is_no_invoice(self):
        with self.assertRaises(parser.NotEInvoice):
            parser.parse(samples.NOT_AN_INVOICE.encode())
        with self.assertRaises(parser.NotEInvoice):
            parser.parse(b"this is no xml at all")

    def test_a_document_type_declaration_is_refused(self):
        with self.assertRaises(parser.NotEInvoice):
            parser.parse(samples.WITH_ENTITY.encode())

    def test_an_invoice_without_the_basics_is_faulty(self):
        with self.assertRaises(parser.InvalidEInvoice) as caught:
            parser.parse(samples.EMPTY_UBL.encode())
        self.assertIn("invoice number", str(caught.exception))

    def test_the_pdf_view_is_a_pdf_of_every_syntax(self):
        for sample in (samples.UBL, samples.CII):
            data = pdf.render(parser.parse(sample.encode()))
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertGreater(len(data), 2000)
