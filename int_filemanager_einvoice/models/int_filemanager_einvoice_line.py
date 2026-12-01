from odoo import fields, models


class IntFilemanagerEinvoiceLine(models.Model):
    _name = "int.filemanager.einvoice.line"
    _description = "Line of an e-invoice"
    _order = "document_id, sequence, id"

    document_id = fields.Many2one(
        "int.filemanager.document",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sequence = fields.Integer()
    number = fields.Char(string="Position")
    name = fields.Char(string="Description")
    description = fields.Text(string="Details")
    seller_code = fields.Char(string="Article number")
    quantity = fields.Float(digits=(16, 3))
    unit = fields.Char(string="Unit code")
    currency_id = fields.Many2one(related="document_id.beleg_currency_id")
    unit_price = fields.Monetary(currency_field="currency_id")
    discount = fields.Monetary(currency_field="currency_id")
    tax_rate = fields.Float(string="VAT %", digits=(16, 2))
    net = fields.Monetary(string="Net amount", currency_field="currency_id")
