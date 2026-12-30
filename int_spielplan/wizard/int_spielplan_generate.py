from calendar import monthrange
from datetime import date

from odoo import api, fields, models
from odoo.fields import Command

MONTHS = [
    ("1", "January"), ("2", "February"), ("3", "March"), ("4", "April"), ("5", "May"), ("6", "June"),
    ("7", "July"), ("8", "August"), ("9", "September"), ("10", "October"), ("11", "November"), ("12", "December"),
]


class IntSpielplanGenerate(models.TransientModel):
    """Create the dates of one month from the weekly services and chosen calendar entries."""

    _name = "int.spielplan.generate"
    _description = "Create Month"

    def _default_next_month(self):
        today = fields.Date.context_today(self)
        return date(today.year + today.month // 12, today.month % 12 + 1, 1)

    month = fields.Selection(MONTHS, required=True, default=lambda self: str(self._default_next_month().month))
    year = fields.Integer(required=True, default=lambda self: self._default_next_month().year)
    date_from = fields.Date(compute="_compute_period")
    date_to = fields.Date(compute="_compute_period")
    entry_ids = fields.Many2many(
        "int.kalender.entry", string="Calendar Events",
        compute="_compute_entry_ids", store=True, readonly=False,
    )
    role_ids = fields.Many2many(
        "int.spielplan.role", string="Roles for Calendar Events",
        default=lambda self: self.env["int.spielplan.role"].search([]),
    )

    _valid_year = models.Constraint("CHECK(year BETWEEN 1000 AND 9999)", "Please enter a four-digit year.")

    @api.depends("month", "year")
    def _compute_period(self):
        for wizard in self:
            if wizard.month and 1000 <= wizard.year <= 9999:
                month = int(wizard.month)
                wizard.date_from = date(wizard.year, month, 1)
                wizard.date_to = date(wizard.year, month, monthrange(wizard.year, month)[1])
            else:
                wizard.date_from = wizard.date_to = False

    @api.depends("month", "year")
    def _compute_entry_ids(self):
        # the events of another month must not stay selected
        for wizard in self:
            wizard.entry_ids = wizard.entry_ids.filtered(
                lambda e: wizard.date_from and wizard.date_from <= e.date <= wizard.date_to
            )

    def action_generate(self):
        """Create the missing dates of the month; existing ones and their assignments stay untouched."""
        self.ensure_one()
        Service = self.env["int.spielplan.service"]
        period = [("date", ">=", self.date_from), ("date", "<=", self.date_to)]
        existing = Service.search(period)
        taken = {(service.template_id.id, service.date) for service in existing}
        templates = self.env["int.spielplan.template"].search([])
        values = [
            {"date": day, "template_id": template.id, "period": template.period}
            for day in (self.date_from.replace(day=number) for number in range(1, self.date_to.day + 1))
            for template in templates
            if int(template.weekday) == day.weekday() and (template.id, day) not in taken
        ]
        planned = Service.search([("entry_id", "in", self.entry_ids.ids)]).entry_id
        values += [
            {"entry_id": entry.id, "role_ids": [Command.set(self.role_ids.ids)]}
            for entry in self.entry_ids - planned
        ]
        Service.create(values)
        action = self.env["ir.actions.actions"]._for_xml_id("int_spielplan.int_spielplan_service_action")
        action["domain"] = period
        action["context"] = {}
        return action
