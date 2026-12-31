from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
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

    @api.model
    def _schedule_data(self, players):
        """Return what an app shows: the dates from this month on, the roles and the names of the players.

        Also called with elevated rights for a visitor without an account, so every value is picked by name.
        """
        today = fields.Date.context_today(self)
        services = self.search([("date", ">=", date(today.year, today.month, 1))])
        players |= services.assignment_ids.player_id
        return {
            "roles": [{"id": role.id, "name": role.name} for role in self.env["int.spielplan.role"].search([])],
            "players": [{"id": player.id, "name": player.name, "color": player.color} for player in players],
            "services": [{
                "id": service.id,
                "date": service.date.isoformat(),
                "period": service.period or "",
                "name": service.name,
                "roles": service.role_ids.ids,
                "assignments": [
                    {"role": a.role_id.id, "player": a.player_id.id, "declined": a.declined} for a in service.assignment_ids
                ],
            } for service in services],
        }

    def _set_player(self, role, player):
        """Give the role to this player alone, or to nobody. Who cannot come stays noted."""
        self.ensure_one()
        assigned = self.assignment_ids.filtered(lambda a: a.role_id == role)
        own = assigned.filtered(lambda a: a.player_id == player)
        others = assigned.filtered(lambda a: not a.declined and a.player_id != player)
        if player and not player.active:
            raise UserError(self.env._("This player is archived."))
        commands = [Command.delete(a.id) for a in others]
        if own.declined:
            commands.append(Command.update(own.id, {"declined": False}))
        elif player and not own:
            commands.append(Command.create({"role_id": role.id, "player_id": player.id}))
        if commands:
            self.write({"assignment_ids": commands})

    def _missing_roles(self):
        self.ensure_one()
        return self.role_ids - self.assignment_ids.filtered(lambda a: not a.declined).role_id
