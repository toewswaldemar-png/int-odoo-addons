from odoo import fields, models


class IntSpielplanDevice(models.Model):
    """Hold a phone or browser on which a player switched reminders on."""

    _name = "int.spielplan.device"
    _description = "Phone of a Player"

    player_id = fields.Many2one("int.spielplan.player", "Player", required=True, ondelete="cascade", index=True)
    endpoint = fields.Char(required=True)
    keys = fields.Char(required=True)

    _endpoint_unique = models.Constraint("UNIQUE(endpoint)", "This phone is already registered.")
