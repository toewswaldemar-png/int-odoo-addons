import secrets
from datetime import date

from odoo import api, fields, models


class IntSpielplanPlayer(models.Model):
    """Hold a person who can be assigned: a member of the congregation or a guest."""

    _name = "int.spielplan.player"
    _description = "Player"
    _order = "name, id"

    person_id = fields.Many2one("int.kalender.person", "Member", index="btree_not_null", ondelete="set null", help="Leave empty for a guest.")
    name = fields.Char(required=True, compute="_compute_name", store=True, readonly=False, precompute=True)
    color = fields.Integer()
    active = fields.Boolean(default=True)
    # computed, not a default: a default would give all existing players the same key on an update
    access_token = fields.Char(compute="_compute_access_token", store=True, precompute=True, copy=False)
    access_url = fields.Char("Personal Link", compute="_compute_access_url")

    _person_unique = models.Constraint("UNIQUE(person_id)", "This member is already a player.")
    _token_unique = models.Constraint("UNIQUE(access_token)", "This key is already in use.")

    @api.depends("person_id.first_name", "person_id.last_name", "person_id.calendar_name")
    def _compute_name(self):
        for player in self:
            # a guest, and a player whose member is deleted, keeps the name
            player.name = player.person_id._calendar_name() if player.person_id else player.name

    @api.depends("person_id")
    def _compute_access_token(self):
        for player in self:
            player.access_token = player.access_token or secrets.token_urlsafe(24)

    @api.depends("access_token")
    def _compute_access_url(self):
        for player in self:
            player.access_url = f"{player.get_base_url()}/spielplan/{player.access_token}" if player.access_token else False

    def action_new_link(self):
        """Give the player a new key; the old link stops working."""
        for player in self:
            player.access_token = secrets.token_urlsafe(24)

    def _app_data(self):
        """Return what the app of this player shows: names, dates and roles, nothing else about a person.

        Called with elevated rights for a visitor without an account, so every value is picked by name.
        """
        self.ensure_one()
        today = fields.Date.context_today(self)
        services = self.env["int.spielplan.service"].search([("date", ">=", date(today.year, today.month, 1))])
        roles = self.env["int.spielplan.role"].search([])
        players = services.assignment_ids.player_id | self
        return {
            "me": self.id,
            "push_key": self.env["mail.push.device"].sudo().get_web_push_vapid_public_key(),
            "roles": [{"id": role.id, "name": role.name} for role in roles],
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
