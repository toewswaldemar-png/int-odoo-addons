import io
import os

from odoo.tests.common import TransactionCase, new_test_user, tagged


def remove(path):
    if os.path.exists(path):
        os.unlink(path)


@tagged("post_install", "-at_install")
class TestBeleg(TransactionCase):
    """The voucher data of a document."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Document = cls.env["int.filemanager.document"]
        cls.folder = cls.env["int.filemanager.folder"].create(
            {"name": "Vouchers", "access_mode": "open"},
        )
        cls.user = new_test_user(
            cls.env,
            login="beleg_user",
            groups="base.group_user,int_filemanager.int_filemanager_group_user",
        )

    def _document(self, name, **values):
        document = self.Document._create_from_stream(
            io.BytesIO(name.encode()),
            name,
            self.folder,
            **values,
        )
        self.addCleanup(remove, self.Document._blob_path(document.checksum))
        return document

    def test_a_document_is_no_voucher_until_it_has_a_type(self):
        document = self._document("plain.txt")
        self.assertFalse(document.beleg_type)
        self.assertFalse(document.beleg_state)
        document.beleg_type = "invoice_in"
        self.assertEqual(document.beleg_state, "new")
        document.beleg_type = False
        self.assertFalse(document.beleg_state)

    def test_a_user_checks_a_voucher_and_opens_it_again(self):
        document = self._document("check.txt", beleg_type="other")
        document.with_user(self.user).action_beleg_check()
        self.assertEqual(document.beleg_state, "checked")
        document.with_user(self.user).action_beleg_reopen()
        self.assertEqual(document.beleg_state, "new")

    def test_checking_leaves_documents_without_a_type_alone(self):
        document = self._document("untyped.txt")
        document.action_beleg_check()
        self.assertFalse(document.beleg_state)

    def test_the_same_number_of_the_same_partner_is_a_duplicate(self):
        values = {
            "beleg_type": "invoice_in",
            "beleg_number": "R-1",
            "beleg_partner_vat": "DE111111125",
        }
        first = self._document("one.txt", **values)
        second = self._document("two.txt", **values)
        other_partner = self._document(
            "three.txt",
            **{**values, "beleg_partner_vat": "DE222222223"},
        )
        no_number = self._document("four.txt", beleg_type="invoice_in")
        self.assertTrue(first.beleg_is_duplicate)
        self.assertTrue(second.beleg_is_duplicate)
        self.assertFalse(other_partner.beleg_is_duplicate)
        self.assertFalse(no_number.beleg_is_duplicate)
        found = self.Document.search(
            [
                ("beleg_is_duplicate", "=", True),
                ("id", "in", (first | second | other_partner | no_number).ids),
            ],
        )
        self.assertEqual(found, first | second)

    def test_the_action_makes_files_vouchers_and_keeps_the_type_of_the_others(self):
        plain = self._document("plain-one.txt")
        typed = self._document("typed-one.txt", beleg_type="invoice_in")
        (plain | typed).with_user(self.user).action_beleg_create()
        self.assertEqual((plain.beleg_type, plain.beleg_state), ("other", "new"))
        self.assertEqual(typed.beleg_type, "invoice_in")
