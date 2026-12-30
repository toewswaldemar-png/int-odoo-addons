from odoo import fields, models

PERIODS = [("am", "Morning"), ("pm", "Afternoon")]
WEEKDAYS = [
    ("0", "Monday"), ("1", "Tuesday"), ("2", "Wednesday"), ("3", "Thursday"),
    ("4", "Friday"), ("5", "Saturday"), ("6", "Sunday"),
]


class IntSpielplanTemplate(models.Model):
    """Hold a service that recurs every week."""

    _name = "int.spielplan.template"
    _description = "Weekly Service"
    _order = "weekday, period, id"

    name = fields.Char(required=True)
    weekday = fields.Selection(WEEKDAYS, required=True)
    period = fields.Selection(PERIODS, "Time of Day", help="Only needed if there are several services on one day.")
    role_ids = fields.Many2many("int.spielplan.role", string="Required Roles")
    active = fields.Boolean(default=True)
