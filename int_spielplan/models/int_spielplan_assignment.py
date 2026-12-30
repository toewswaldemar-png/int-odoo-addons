from odoo import api, fields, models


class IntSpielplanAssignment(models.Model):
    """Hold the role one player has on one date."""

    _name = "int.spielplan.assignment"
    _description = "Assignment"
    _order = "service_id, role_id, id"

    service_id = fields.Many2one("int.spielplan.service", "Service", required=True, ondelete="cascade", index=True)
    role_id = fields.Many2one("int.spielplan.role", "Role", required=True, ondelete="restrict")
    player_id = fields.Many2one("int.spielplan.player", "Player", required=True, ondelete="restrict", index=True)
    declined = fields.Boolean("Cannot Come")
    # the day for which the reminder went out; a moved service is reminded of again
    reminded_for = fields.Date(copy=False)

    _unique_assignment = models.Constraint(
        "UNIQUE(service_id, role_id, player_id)", "This player already has this role on that day.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        assignments = super().create(vals_list)
        assignments.player_id._mark_changed()
        self.env["int.spielplan.player"]._bus_changed()
        return assignments

    def write(self, vals):
        if not {"service_id", "role_id", "player_id", "declined"} & vals.keys():
            return super().write(vals)
        players = self.player_id
        result = super().write(vals)
        (players | self.player_id)._mark_changed()
        self.env["int.spielplan.player"]._bus_changed()
        return result

    def unlink(self):
        players = self.player_id
        result = super().unlink()
        players._mark_changed()
        self.env["int.spielplan.player"]._bus_changed()
        return result
