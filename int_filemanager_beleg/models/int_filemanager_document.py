"""The voucher data of a document: what an archive for invoices and receipts needs to find a file again."""

from odoo import api, fields, models

BELEG_TYPES = [
    ("invoice_in", "Incoming invoice"),
    ("credit_note_in", "Incoming credit note"),
    ("invoice_out", "Outgoing invoice"),
    ("credit_note_out", "Outgoing credit note"),
    ("other", "Other voucher"),
]


class IntFilemanagerDocument(models.Model):
    _inherit = "int.filemanager.document"

    # A document is a voucher when it has a type; every other document stays as it is.
    beleg_type = fields.Selection(
        BELEG_TYPES,
        string="Voucher type",
        tracking=True,
        index="btree_not_null",
    )
    beleg_state = fields.Selection(
        [("new", "New"), ("checked", "Checked")],
        string="Voucher state",
        compute="_compute_beleg_state",
        store=True,
        readonly=False,
        tracking=True,
        index="btree_not_null",
    )
    beleg_number = fields.Char(string="Voucher number", index="btree_not_null")
    beleg_date = fields.Date(string="Voucher date")
    beleg_due_date = fields.Date(string="Due date")
    # The other side of the voucher: who sent an incoming one, who got an outgoing one.
    beleg_partner_name = fields.Char(string="Partner name")
    beleg_partner_vat = fields.Char(string="Partner VAT ID")
    beleg_partner_id = fields.Many2one(
        "res.partner",
        string="Contact",
        ondelete="set null",
        index="btree_not_null",
    )
    beleg_currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )
    beleg_amount_net = fields.Monetary(
        string="Net amount",
        currency_field="beleg_currency_id",
    )
    beleg_amount_tax = fields.Monetary(string="Tax", currency_field="beleg_currency_id")
    beleg_amount_total = fields.Monetary(
        string="Gross amount",
        currency_field="beleg_currency_id",
    )
    beleg_is_duplicate = fields.Boolean(
        string="Voucher duplicate",
        compute="_compute_beleg_is_duplicate",
        search="_search_beleg_is_duplicate",
        exportable=False,
        help="Another document that you may read has the same voucher number from the same partner.",
    )

    @api.depends("beleg_type")
    def _compute_beleg_state(self):
        for document in self:
            if not document.beleg_type:
                document.beleg_state = False
            elif not document.beleg_state:
                document.beleg_state = "new"

    @api.model
    def _beleg_duplicate_groups(self, domain):
        """Return the groups of vouchers that share number and partner, as ``(number, vat, name, ids)``."""
        return self._read_group(
            [("beleg_number", "!=", False), *domain],
            ["beleg_number", "beleg_partner_vat", "beleg_partner_name"],
            ["id:array_agg"],
            having=[("__count", ">", 1)],
        )

    @api.depends("beleg_number", "beleg_partner_vat", "beleg_partner_name")
    @api.depends_context("uid")
    def _compute_beleg_is_duplicate(self):
        numbers = [number for number in set(self.mapped("beleg_number")) if number]
        duplicated = set()
        if numbers:
            groups = self._beleg_duplicate_groups([("beleg_number", "in", numbers)])
            duplicated = {(number, vat, name) for number, vat, name, _ids in groups}
        for document in self:
            document.beleg_is_duplicate = bool(
                document.beleg_number
                and (
                    document.beleg_number,
                    document.beleg_partner_vat,
                    document.beleg_partner_name,
                )
                in duplicated,
            )

    def _search_beleg_is_duplicate(self, operator, value):
        if operator != "in":
            return NotImplemented
        ids = [
            document_id
            for *_key, ids in self._beleg_duplicate_groups([])
            for document_id in ids
        ]
        return [("id", "in", ids)]

    def action_beleg_create(self):
        """Make the documents vouchers (of the type "other") where they have no type yet."""
        self.filtered(lambda document: not document.beleg_type).beleg_type = "other"

    def action_beleg_check(self):
        """Mark the vouchers as checked."""
        self.filtered("beleg_type").beleg_state = "checked"

    def action_beleg_reopen(self):
        """Mark the vouchers as new again."""
        self.filtered("beleg_type").beleg_state = "new"
