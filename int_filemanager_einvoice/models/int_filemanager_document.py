"""An XML file that is an e-invoice becomes a voucher: its data are read, and the viewer shows a PDF of it."""

import io
import logging
import os
import re

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, formatLang
from odoo.tools.sql import escape_psql

from odoo.addons.int_filemanager.models.int_filemanager_document import PDF
from odoo.addons.int_filemanager.tools.files import remove_file
from odoo.addons.int_filemanager_einvoice.tools import parser, pdf

_logger = logging.getLogger(__name__)

XML_MIMETYPES = ("application/xml", "text/xml")
# What only the reading of the XML sets: a user cannot write it through RPC (see ``write``). The voucher
# fields of ``int_filemanager_beleg`` stay open: a person corrects them, the XML stays as it came.
EINVOICE_FIELDS = (
    "einvoice_syntax",
    "einvoice_customization",
    "einvoice_buyer_name",
    "einvoice_buyer_reference",
    "einvoice_payment_iban",
    "einvoice_payment_bic",
    "einvoice_payment_reference",
    "einvoice_payment_terms",
    "einvoice_notes",
    "einvoice_error",
    "einvoice_line_ids",
    "einvoice_visual_id",
)


def _vat_key(vat):
    """Return a VAT ID without spaces and signs, in capitals, to compare two of them."""
    return re.sub(r"\W", "", vat or "").upper()


class IntFilemanagerDocument(models.Model):
    _inherit = "int.filemanager.document"

    einvoice_syntax = fields.Selection(
        [("ubl", "UBL (XRechnung)"), ("cii", "CII (ZUGFeRD, Factur-X)")],
        string="E-invoice syntax",
        readonly=True,
        copy=False,
    )
    einvoice_customization = fields.Char(
        string="E-invoice profile",
        readonly=True,
        copy=False,
    )
    einvoice_buyer_name = fields.Char(string="Buyer", readonly=True, copy=False)
    einvoice_buyer_reference = fields.Char(
        string="Buyer reference",
        readonly=True,
        copy=False,
    )
    einvoice_payment_iban = fields.Char(string="IBAN", readonly=True, copy=False)
    einvoice_payment_bic = fields.Char(string="BIC", readonly=True, copy=False)
    einvoice_payment_reference = fields.Char(
        string="Payment reference",
        readonly=True,
        copy=False,
    )
    einvoice_payment_terms = fields.Char(
        string="Payment terms",
        readonly=True,
        copy=False,
    )
    einvoice_notes = fields.Text(
        string="Notes of the invoice",
        readonly=True,
        copy=False,
    )
    einvoice_error = fields.Char(string="E-invoice problem", readonly=True, copy=False)
    einvoice_line_ids = fields.One2many(
        "int.filemanager.einvoice.line",
        "document_id",
        string="Invoice lines",
        readonly=True,
        copy=False,
    )
    # The PDF beside the XML (same name in the same folder): the one of the sender, or the one that the
    # button made. It is not part of the invoice: the XML is, and that is what the data and the PDF view
    # come from.
    einvoice_visual_id = fields.Many2one(
        "int.filemanager.document",
        string="PDF",
        readonly=True,
        copy=False,
        ondelete="set null",
    )

    def write(self, vals):
        if not self.env.su:
            vals = {
                key: value for key, value in vals.items() if key not in EINVOICE_FIELDS
            }
        return super().write(vals)

    @api.model
    def _create_from_stream(
        self,
        stream,
        name,
        folder,
        mimetype=None,
        check=None,
        **values,
    ):
        document = super()._create_from_stream(
            stream,
            name,
            folder,
            mimetype=mimetype,
            check=check,
            **values,
        )
        document._einvoice_after_upload()
        return document

    def _einvoice_is_xml(self):
        self.ensure_one()
        return self.extension == "xml" or self.mimetype in XML_MIMETYPES

    def _einvoice_after_upload(self):
        """Read an uploaded XML file, or link an uploaded PDF to its XML.

        A fault here must not undo the upload: the file is stored, and the button reads it again.
        """
        for document in self:
            try:
                with self.env.cr.savepoint():
                    if document._einvoice_is_xml():
                        document._einvoice_read()
                    elif document.mimetype == PDF:
                        document._einvoice_link_visual()
            except Exception:
                _logger.exception(
                    "The e-invoice in document %s could not be read.",
                    document.id,
                )

    def _einvoice_bytes(self):
        """Return the bytes of the file."""
        self.ensure_one()
        with open(self._blob_path(self.checksum), "rb") as stream:
            return stream.read(parser.MAX_SIZE + 1)

    def _einvoice_parse(self):
        """Return the ``EInvoice`` of the file; the exceptions of the parser are left to the caller."""
        return parser.parse(self.sudo()._einvoice_bytes())

    def _einvoice_read(self):
        """Read the XML, set the voucher data, the lines and the PDF view.

        :return: ``True`` when the file is an e-invoice; ``False`` when it is none or a faulty one (the
            problem is in ``einvoice_error`` then)
        """
        self.ensure_one()
        # sudo: int.filemanager.document: users cannot write the fields of the reading (see ``write``)
        document = self.sudo()
        try:
            invoice = document._einvoice_parse()
        except parser.NotEInvoice:
            if document.einvoice_syntax or document.einvoice_error:
                document.write(
                    {
                        "einvoice_syntax": False,
                        "einvoice_error": False,
                        "einvoice_line_ids": [(5, 0, 0)],
                    },
                )
            return False
        except parser.InvalidEInvoice as error:
            document.write({"einvoice_error": str(error)})
            return False
        document.write(document._einvoice_values(invoice))
        document._einvoice_make_pdf(invoice)
        document._einvoice_link_visual()
        return True

    def _einvoice_find_partner(self, party):
        """Return the contact with the VAT ID of ``party`` if there is exactly one, else an empty recordset."""
        partners = self.env["res.partner"]
        if party.vat:
            # sudo: res.partner: the matching reads the contacts of all companies
            found = partners.sudo().search(
                [("vat", "in", [party.vat, _vat_key(party.vat)])],
                limit=2,
            )
            if len(found) == 1:
                return found
        return partners

    def _einvoice_values(self, invoice):
        """Return the values of the fields that the reading of ``invoice`` sets."""
        self.ensure_one()
        company = self.company_id or self.env.company
        # Our own VAT ID as the seller: an invoice that we wrote, not one that we got.
        outgoing = bool(company.vat) and _vat_key(company.vat) == _vat_key(
            invoice.seller.vat,
        )
        partner = invoice.buyer if outgoing else invoice.seller
        currency = (
            self.env["res.currency"]
            .with_context(active_test=False)
            .search([("name", "=", invoice.currency)], limit=1)
        )
        return {
            "beleg_type": f"{invoice.kind}_{'out' if outgoing else 'in'}",
            "beleg_number": invoice.number,
            "beleg_date": invoice.issue_date,
            "beleg_due_date": invoice.due_date,
            "beleg_partner_name": partner.name,
            "beleg_partner_vat": partner.vat,
            "beleg_partner_id": self._einvoice_find_partner(partner).id,
            "beleg_currency_id": (currency or company.currency_id).id,
            "beleg_amount_net": float(invoice.net),
            "beleg_amount_tax": float(invoice.tax),
            "beleg_amount_total": float(invoice.gross),
            "einvoice_syntax": invoice.syntax,
            "einvoice_customization": invoice.customization,
            "einvoice_buyer_name": invoice.buyer.name,
            "einvoice_buyer_reference": invoice.buyer_reference,
            "einvoice_payment_iban": invoice.iban,
            "einvoice_payment_bic": invoice.bic,
            "einvoice_payment_reference": invoice.payment_reference,
            "einvoice_payment_terms": invoice.payment_terms,
            "einvoice_notes": "\n".join(invoice.notes),
            "einvoice_error": False,
            "einvoice_line_ids": [(5, 0, 0)]
            + [
                (
                    0,
                    0,
                    {
                        "sequence": index,
                        "number": line.number,
                        "name": line.name,
                        "description": line.description
                        if line.description != line.name
                        else False,
                        "seller_code": line.seller_code,
                        "quantity": float(line.quantity),
                        "unit": line.unit,
                        "unit_price": float(line.unit_price),
                        "discount": float(line.discount),
                        "tax_rate": float(line.tax_rate)
                        if line.tax_rate is not None
                        else 0.0,
                        "net": float(line.net),
                    },
                )
                for index, line in enumerate(invoice.lines, start=1)
            ],
        }

    def _einvoice_labels(self):
        """Return the texts of the PDF view in the language of the user."""
        _ = self.env._
        return {
            "invoice": _("Invoice"),
            "credit_note": _("Credit note"),
            "seller": _("From"),
            "buyer": _("To"),
            "number": _("Invoice number"),
            "date": _("Date"),
            "due_date": _("Due"),
            "delivery_date": _("Delivery date"),
            "buyer_reference": _("Buyer reference"),
            "position": _("Pos."),
            "description": _("Description"),
            "quantity": _("Quantity"),
            "unit_price": _("Unit price"),
            "discount": _("Discount"),
            "tax_rate": _("VAT"),
            "net": _("Net"),
            "total_net": _("Net total"),
            "total_tax": _("VAT"),
            "total_gross": _("Gross total"),
            "prepaid": _("Prepaid"),
            "payable": _("Amount due"),
            "payment": _("Payment"),
            "iban": _("IBAN"),
            "bic": _("BIC"),
            "reference": _("Payment reference"),
            "account_holder": _("Account holder"),
            "contact": _("Contact"),
            "phone": _("Phone"),
            "delivery_address": _("Delivery address"),
            "object_reference": _("Object reference"),
            "terms": _("Terms"),
            "notes": _("Notes"),
            "footer": _(
                "Reading aid made from the XML file. The XML file is the invoice.",
            ),
            "piece": _("pcs"),
        }

    def _einvoice_pdf_bytes(self, invoice):
        """Return the PDF of ``invoice`` as bytes, in the language of the user."""
        self.ensure_one()
        env = self.env
        decimal_point = (
            env["res.lang"]._lang_get(env.lang or "en_US").decimal_point or "."
        )

        def quantity(value):
            text = f"{value:f}"
            text = text.rstrip("0").rstrip(".") if "." in text else text
            return text.replace(".", decimal_point)

        return pdf.render(
            invoice,
            labels=self._einvoice_labels(),
            amount=lambda value: formatLang(env, float(value), digits=2),
            day=lambda value: format_date(env, value) if value else "",
            quantity=quantity,
        )

    def _einvoice_make_pdf(self, invoice):
        """Draw the PDF of ``invoice`` and give it to the viewer in place of the XML."""
        self.ensure_one()
        data = self._einvoice_pdf_bytes(invoice)
        stored = self._store_stream(io.BytesIO(data), "preview")
        # sudo: int.filemanager.document: users cannot write the preview (see ``write`` of the filemanager)
        document = self.sudo()
        old = document.preview_checksum
        try:
            if stored["checksum"] != old:
                document.with_context(tracking_disable=True).write(
                    {
                        "preview_checksum": stored["checksum"],
                        "preview_state": "done",
                        "thumbnail": False,
                        "thumbnail_state": False,
                    },
                )
                # The row first, then the file: the blob garbage collector looks at the rows.
                document.flush_recordset(["preview_checksum"])
                self._publish_blob(stored["tmp_path"], stored["checksum"])
                for xmlid in self._crons_after_preview():
                    # sudo: ir.cron: the scheduled actions belong to the superuser
                    self.env.ref(xmlid).sudo()._trigger()
        finally:
            remove_file(stored["tmp_path"])
        if old and old != stored["checksum"]:
            self._mark_blob_for_gc(old)

    def _einvoice_link_visual(self):
        """Pair an e-invoice with the PDF of the sender, and a PDF with its e-invoice.

        They belong together when they have the same name apart from the extension and lie in one folder.
        """
        self.ensure_one()
        stem = escape_psql(os.path.splitext(self.name or "")[0])
        # sudo: int.filemanager.document: the pairing is stored on the e-invoice, whoever uploaded the second file
        documents = self.sudo()
        if self.einvoice_syntax:
            pdf_document = documents.search(
                [
                    ("folder_id", "=", self.folder_id.id),
                    ("mimetype", "=", PDF),
                    ("name", "=ilike", f"{stem}.pdf"),
                ],
                limit=1,
            )
            if pdf_document and self.einvoice_visual_id != pdf_document:
                documents.browse(self.id).einvoice_visual_id = pdf_document
        elif self.mimetype == PDF:
            documents.search(
                [
                    ("folder_id", "=", self.folder_id.id),
                    ("einvoice_syntax", "!=", False),
                    ("einvoice_visual_id", "=", False),
                    ("name", "=ilike", f"{stem}.xml"),
                ],
            ).write({"einvoice_visual_id": self.id})

    def _einvoice_notification(self, message):
        """Return the action that shows ``message`` to the user and leaves the form where it is."""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"message": message, "type": "success", "sticky": False},
        }

    def action_einvoice_read(self):
        """Read the e-invoice again (a button of the form): the voucher data, the lines and the PDF view."""
        self.check_access("write")
        for document in self:
            if not document._einvoice_is_xml():
                raise UserError(
                    self.env._("Only an XML file can be read as an e-invoice."),
                )
            if not document._einvoice_read():
                raise UserError(
                    document.einvoice_error
                    or self.env._(
                        "The file %s is no e-invoice in UBL or CII.",
                        document.name,
                    ),
                )
        return self._einvoice_notification(
            self.env._(
                "E-invoice read: %s lines.",
                sum(len(document.einvoice_line_ids) for document in self),
            ),
        )

    def action_einvoice_make_pdf(self):
        """Draw the PDF view of the e-invoice again, without changing the voucher data."""
        self.check_access("write")
        for document in self:
            try:
                invoice = document._einvoice_parse()
            except parser.EInvoiceError as error:
                raise UserError(
                    self.env._(
                        "The file %s cannot be drawn: %s",
                        document.name,
                        str(error),
                    ),
                ) from error
            document._einvoice_make_pdf(invoice)
        # The same XML gives the same PDF, so the viewer shows no change: say that it is done.
        return self._einvoice_notification(
            self.env._("The PDF view was drawn from the XML file."),
        )

    def action_einvoice_to_pdf(self):
        """Open the PDF of the e-invoice; make it first if there is none."""
        self.ensure_one()
        self._einvoice_link_visual()  # a PDF of the same name in the folder is the one
        if not self.einvoice_visual_id:
            # Stored under the name of the XML, it pairs itself with it (see _einvoice_after_upload).
            self.env["int.filemanager.document"]._create_from_stream(
                io.BytesIO(self._einvoice_pdf_bytes(self._einvoice_parse())),
                f"{os.path.splitext(self.name)[0]}.pdf",
                self.folder_id,
                mimetype=PDF,
            )
        return self.einvoice_visual_id._get_records_action()

    def action_einvoice_open_visual(self):
        """Open the PDF of the sender."""
        self.ensure_one()
        return self.einvoice_visual_id._get_records_action()
