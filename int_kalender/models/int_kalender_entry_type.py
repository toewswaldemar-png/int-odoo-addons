from odoo import fields, models


class IntKalenderEntryType(models.Model):
    """Name an event that returns in the calendar and say whether the congregation or the brotherhood holds it."""

    _name = "int.kalender.entry.type"
    _description = "Calendar Event Type"
    _order = "sequence, name"

    name = fields.Char(required=True)
    kind = fields.Selection(
        [("congregation", "Congregation Event"), ("brotherhood", "Brotherhood Event")],
        required=True,
        default="congregation",
        help="The calendar prints the events of the brotherhood in their own color.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint("unique(name)", "An event type with this name already exists.")
