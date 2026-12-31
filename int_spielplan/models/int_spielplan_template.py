from odoo import fields, models

WEEKDAYS = [
    ("0", "Monday"), ("1", "Tuesday"), ("2", "Wednesday"), ("3", "Thursday"),
    ("4", "Friday"), ("5", "Saturday"), ("6", "Sunday"),
]


class IntSpielplanTemplate(models.Model):
    """Hold a service that recurs every week."""

    _name = "int.spielplan.template"
    _description = "Weekly Service"
    _order = "weekday, start_time, id"

    name = fields.Char(required=True)
    weekday = fields.Selection(WEEKDAYS, required=True)
    start_time = fields.Float("Start Time", required=True, default=10.0, help="Local time of the parish.")
    role_ids = fields.Many2many("int.spielplan.role", string="Required Roles")
    active = fields.Boolean(default=True)

    _valid_start_time = models.Constraint("CHECK(start_time >= 0 AND start_time < 24)", "Please enter a time between 00:00 and 23:59.")
