import io
import os

from odoo.tests.common import TransactionCase, new_test_user, tagged

from . import samples
from odoo.addons.int_filemanager_einvoice.tools import parser, pdf


def remove(path):
    if os.path.exists(path):
        os.unlink(path)


@tagged("post_install", "-at_install")
class TestDocument(TransactionCase):
    """An uploaded XML file becomes a voucher with data, lines and a PDF view."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Document = cls.env["int.filemanager.document"]
        cls.folder = cls.env["int.filemanager.folder"].create(
            {"name": "Invoices", "access_mode": "open"},
        )
        cls.user = new_test_user(
            cls.env,
            login="einvoice_user",
            groups="base.group_user,int_filemanager.int_filemanager_group_user",
        )

    def _upload(self, content, name, folder=None):
        document = self.Document._create_from_stream(
            io.BytesIO(content),
            name,
            folder or self.folder,
        )
        self.addCleanup(remove, self.Document._blob_path(document.checksum))
        if document.preview_checksum:
            self.addCleanup(remove, self.Document._blob_path(document.preview_checksum))
        return document

    def test_an_uploaded_ubl_invoice_becomes_a_voucher(self):
        document = self._upload(samples.UBL.encode(), "RE-2026-0042.xml")
        self.assertEqual(document.einvoice_syntax, "ubl")
        self.assertEqual(document.beleg_type, "invoice_in")
        self.assertEqual(document.beleg_state, "new")
        self.assertEqual(document.beleg_number, "RE-2026-0042")
        self.assertEqual(str(document.beleg_date), "2026-05-04")
        self.assertEqual(document.beleg_partner_name, "Muster Werkstatt GmbH")
        self.assertEqual(document.beleg_partner_vat, "DE111111125")
        self.assertEqual(document.beleg_currency_id.name, "EUR")
        self.assertEqual(
            (
                document.beleg_amount_net,
                document.beleg_amount_tax,
                document.beleg_amount_total,
            ),
            (200.0, 38.0, 238.0),
        )
        self.assertEqual(document.einvoice_payment_iban, "DE02120300000000202051")
        self.assertEqual(
            document.einvoice_line_ids.mapped("name"),
            ["Arbeitszeit Werkstatt", "Ersatzteil mit Rabatt"],
        )
        self.assertEqual(document.einvoice_line_ids.mapped("net"), [100.0, 100.0])

    def test_the_viewer_gets_a_pdf_made_of_the_xml(self):
        document = self._upload(samples.UBL.encode(), "RE-2026-0042.xml")
        self.assertEqual(document.preview_state, "done")
        self.assertEqual(document.viewer_pdf_checksum, document.preview_checksum)
        with open(self.Document._blob_path(document.preview_checksum), "rb") as stream:
            self.assertTrue(stream.read(5).startswith(b"%PDF"))
        # The original stays what was uploaded.
        with open(self.Document._blob_path(document.checksum), "rb") as stream:
            self.assertEqual(stream.read(), samples.UBL.encode())

    def test_an_invoice_that_we_wrote_is_an_outgoing_one(self):
        self.env.company.vat = "DE 111 111 125"
        document = self._upload(samples.UBL.encode(), "RE-out.xml")
        self.assertEqual(document.beleg_type, "invoice_out")
        # The partner of an outgoing invoice is the buyer.
        self.assertEqual(document.beleg_partner_name, "Beispiel Handel GmbH")

    def test_a_cii_credit_note(self):
        document = self._upload(samples.CII.encode(), "GS-77.xml")
        self.assertEqual(
            (document.einvoice_syntax, document.beleg_type),
            ("cii", "credit_note_in"),
        )
        self.assertEqual(document.beleg_amount_total, 53.5)
        self.assertEqual(document.einvoice_line_ids.unit, "LTR")

    def test_the_contact_is_found_by_the_vat_id(self):
        partner = self.env["res.partner"].create(
            {"name": "Muster Werkstatt", "vat": "DE111111125"},
        )
        document = self._upload(samples.UBL.encode(), "RE-contact.xml")
        self.assertEqual(document.beleg_partner_id, partner)

    def test_an_xml_file_that_is_no_invoice_stays_a_plain_document(self):
        document = self._upload(samples.NOT_AN_INVOICE.encode(), "note.xml")
        self.assertFalse(document.beleg_type)
        self.assertFalse(document.einvoice_syntax)
        self.assertFalse(document.einvoice_error)
        self.assertFalse(document.preview_checksum)

    def test_a_faulty_invoice_is_stored_with_its_problem(self):
        document = self._upload(samples.EMPTY_UBL.encode(), "empty.xml")
        self.assertFalse(document.beleg_type)
        self.assertIn("invoice number", document.einvoice_error)

    def test_the_pdf_of_the_sender_is_paired_in_either_order(self):
        sender_pdf = pdf.render(parser.parse(samples.UBL.encode()))
        xml_first = self._upload(samples.UBL.encode(), "pair_1.xml")
        visual = self._upload(sender_pdf, "pair_1.pdf")
        self.assertEqual(xml_first.einvoice_visual_id, visual)
        # A PDF that is there first is found when the XML comes.
        other_pdf = self._upload(sender_pdf + b"\n%other", "pair_2.pdf")
        second = self._upload(
            samples.UBL.replace("RE-2026-0042", "RE-2026-0043").encode(),
            "pair_2.xml",
        )
        self.assertEqual(second.einvoice_visual_id, other_pdf)

    def test_a_user_cannot_set_what_the_reading_sets(self):
        document = self._upload(samples.UBL.encode(), "RE-user.xml")
        document.with_user(self.user).write(
            {"einvoice_error": "made up", "beleg_state": "checked"},
        )
        self.assertFalse(document.einvoice_error)
        # The voucher fields are the user's to correct and to check.
        self.assertEqual(document.beleg_state, "checked")

    def test_a_user_reads_the_invoice_again(self):
        document = self._upload(samples.UBL.encode(), "RE-again.xml")
        document.einvoice_line_ids.unlink()
        document.beleg_number = "wrong"
        document.with_user(self.user).action_einvoice_read()
        self.assertEqual(document.beleg_number, "RE-2026-0042")
        self.assertEqual(len(document.einvoice_line_ids), 2)

    def test_two_documents_with_one_voucher_number_are_duplicates(self):
        first = self._upload(samples.UBL.encode(), "dup_1.xml")
        second = self._upload(samples.UBL.encode() + b"\n", "dup_2.xml")
        other = self._upload(
            samples.UBL.replace("RE-2026-0042", "RE-2026-0099").encode(),
            "dup_3.xml",
        )
        self.assertTrue(first.beleg_is_duplicate)
        self.assertTrue(second.beleg_is_duplicate)
        self.assertFalse(other.beleg_is_duplicate)
        found = self.Document.search(
            [
                ("beleg_is_duplicate", "=", True),
                ("id", "in", (first | second | other).ids),
            ],
        )
        self.assertEqual(found, first | second)

    def test_the_buttons_say_that_they_are_done(self):
        document = self._upload(samples.UBL.encode(), "RE-notice.xml")
        for button in (
            document.action_einvoice_read,
            document.action_einvoice_make_pdf,
        ):
            action = button()
            self.assertEqual(
                (action["type"], action["tag"]),
                ("ir.actions.client", "display_notification"),
            )
            self.assertTrue(action["params"]["message"])

    def test_the_e_invoice_is_made_a_pdf_document_beside_the_xml(self):
        document = self._upload(samples.UBL.encode(), "RE-topdf.xml")
        action = document.action_einvoice_to_pdf()
        made = self.Document.browse(action["res_id"])
        self.addCleanup(remove, self.Document._blob_path(made.checksum))
        self.assertEqual(
            (made.name, made.mimetype, made.folder_id),
            ("RE-topdf.pdf", "application/pdf", self.folder),
        )
        with open(self.Document._blob_path(made.checksum), "rb") as stream:
            self.assertTrue(stream.read(5).startswith(b"%PDF"))
        # It hangs on the XML, and it is no voucher of its own.
        self.assertEqual(document.einvoice_visual_id, made)
        self.assertFalse(made.beleg_type)

    def test_there_is_never_a_second_pdf_of_the_same_name(self):
        document = self._upload(samples.UBL.encode(), "RE-once.xml")
        first = self.Document.browse(document.action_einvoice_to_pdf()["res_id"])
        self.addCleanup(remove, self.Document._blob_path(first.checksum))
        self.assertEqual(document.action_einvoice_to_pdf()["res_id"], first.id)
        self.assertEqual(
            self.Document.search_count(
                [
                    ("folder_id", "=", self.folder.id),
                    ("name", "=ilike", "RE-once%.pdf"),
                ],
            ),
            1,
        )

    def test_a_pdf_of_the_sender_with_the_name_is_opened_and_none_is_made(self):
        sender_pdf = pdf.render(parser.parse(samples.UBL.encode()))
        document = self._upload(samples.UBL.encode(), "RE-sender.xml")
        sender = self._upload(sender_pdf, "RE-sender.pdf")
        self.assertEqual(document.action_einvoice_to_pdf()["res_id"], sender.id)
        self.assertEqual(
            self.Document.search_count(
                [
                    ("folder_id", "=", self.folder.id),
                    ("name", "=ilike", "RE-sender%.pdf"),
                ],
            ),
            1,
        )

    def test_a_pdf_that_is_not_paired_yet_is_paired_by_the_button(self):
        # What the first version of the button left behind: a PDF of the name, not hung on the XML.
        sender_pdf = pdf.render(parser.parse(samples.UBL.encode()))
        document = self._upload(samples.UBL.encode(), "RE-loose.xml")
        loose = self._upload(sender_pdf, "RE-loose.pdf")
        document.einvoice_visual_id = False
        self.assertEqual(document.action_einvoice_to_pdf()["res_id"], loose.id)
        self.assertEqual(document.einvoice_visual_id, loose)
