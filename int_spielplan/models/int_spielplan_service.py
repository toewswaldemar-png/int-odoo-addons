from odoo import api, fields, models
from odoo.tools.misc import format_date

from .int_spielplan_template import PERIODS


class IntSpielplanService(models.Model):
    """Hold one date of the schedule with the players assigned to it."""

    _name = "int.spielplan.service"
    _description = "Scheduled Service"
    # "am" sorts before "pm"
    _order = "date, period, id"

    entry_id = fields.Many2one(
        "int.kalender.entry", "Calendar Entry", index="btree_not_null", ondelete="set null", copy=False,
        domain=[("category", "=", "event")],
    )
    template_id = fields.Many2one("int.spielplan.template", "Weekly Service", ondelete="set null")
    date = fields.Date(required=True, index=True, compute="_compute_date", store=True, readonly=False, precompute=True)
    weekday = fields.Char(compute="_compute_weekday")
    period = fields.Selection(PERIODS, "Time of Day")
    name = fields.Char("Service", required=True, compute="_compute_name", store=True, readonly=False, precompute=True)
    role_ids = fields.Many2many(
        "int.spielplan.role", string="Required Roles", compute="_compute_role_ids", store=True, readonly=False, precompute=True,
    )
    assignment_ids = fields.One2many("int.spielplan.assignment", "service_id", "Assignments")
    lineup = fields.Char("Assigned", compute="_compute_lineup")
    open_role_ids = fields.Many2many("int.spielplan.role", string="Open", compute="_compute_open_role_ids")
    is_open = fields.Boolean("Has Open Roles", compute="_compute_is_open", store=True)

    _template_date_unique = models.Constraint("UNIQUE(template_id, date)", "This weekly service already exists on that day.")

    @api.depends("entry_id.date")
    def _compute_date(self):
        for service in self:
            service.date = service.entry_id.date or service.date

    @api.depends("date")
    def _compute_weekday(self):
        for service in self:
            service.weekday = format_date(self.env, service.date, date_format="EEE") if service.date else False

    @api.depends("entry_id.name", "template_id")
    def _compute_name(self):
        for service in self:
            # a later rename of the weekly service leaves the existing dates as they are
            service.name = service.entry_id.name or service.template_id.name or service.name

    @api.depends("template_id")
    def _compute_role_ids(self):
        for service in self:
            service.role_ids = service.template_id.role_ids or service.role_ids

    @api.depends("assignment_ids.role_id", "assignment_ids.player_id.name", "assignment_ids.declined")
    def _compute_lineup(self):
        for service in self:
            players = service.assignment_ids.filtered(lambda a: not a.declined)
            service.lineup = " · ".join(
                f"{role.name}: {', '.join(players.filtered(lambda a: a.role_id == role).player_id.mapped('name'))}"
                for role in players.role_id.sorted(lambda r: (r.sequence, r.id))
            )

    @api.depends("role_ids", "assignment_ids.role_id", "assignment_ids.declined")
    def _compute_open_role_ids(self):
        for service in self:
            service.open_role_ids = service._missing_roles()

    @api.depends("role_ids", "assignment_ids.role_id", "assignment_ids.declined")
    def _compute_is_open(self):
        for service in self:
            service.is_open = bool(service._missing_roles())

    @api.model_create_multi
    def create(self, vals_list):
        services = super().create(vals_list)
        self.env["int.spielplan.player"]._bus_changed()
        return services

    def write(self, vals):
        result = super().write(vals)
        if {"date", "period", "name"} & vals.keys():
            self.assignment_ids.player_id._mark_changed()
        self.env["int.spielplan.player"]._bus_changed()
        return result

    def unlink(self):
        # the database removes the assignments, so their own unlink does not run
        players = self.assignment_ids.player_id
        result = super().unlink()
        players._mark_changed()
        self.env["int.spielplan.player"]._bus_changed()
        return result

    def _missing_roles(self):
        self.ensure_one()
        return self.role_ids - self.assignment_ids.filtered(lambda a: not a.declined).role_id
