"""Tell open apps over Odoo's bus that the schedule changed.

The message carries no names or dates: an app that receives it loads the plan again with its own key.
"""
from odoo import api, models

# what a browser asks for; only the server turns it into the channel of the player
CHANNEL_PREFIX = "int_spielplan:"
CHANGED = "int_spielplan/changed"


class IrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    def _build_bus_channel_list(self, channels):
        channels = list(channels)
        tokens = [c.removeprefix(CHANNEL_PREFIX) for c in channels if isinstance(c, str) and c.startswith(CHANNEL_PREFIX)]
        if tokens:
            channels = [c for c in channels if not (isinstance(c, str) and c.startswith(CHANNEL_PREFIX))]
            # a record as channel cannot be asked for from outside, a text could be
            channels.extend(self.env["int.spielplan.player"].sudo().search([("access_token", "in", [t for t in tokens if t])]))
        return super()._build_bus_channel_list(channels)


class IntSpielplanPlayer(models.Model):
    _inherit = "int.spielplan.player"

    @api.model
    def _bus_changed(self):
        """Send one message per open app and transaction, however many records change."""
        told = self.env.cr.precommit.data.setdefault("int_spielplan.told", set())
        for player in self.sudo().with_context(active_test=True).search([("id", "not in", list(told))]):
            self.env["bus.bus"]._sendone(player, CHANGED, {})
            told.add(player.id)

    @api.model_create_multi
    def create(self, vals_list):
        players = super().create(vals_list)
        self._bus_changed()
        return players

    def write(self, vals):
        shown = {"name", "color", "active", "access_token"} & vals.keys()
        # before the change, so the app of a player who gets archived still hears of it
        if shown:
            self._bus_changed()
        return super().write(vals)


class IntSpielplanService(models.Model):
    _inherit = "int.spielplan.service"

    @api.model_create_multi
    def create(self, vals_list):
        services = super().create(vals_list)
        self.env["int.spielplan.player"]._bus_changed()
        return services

    def write(self, vals):
        result = super().write(vals)
        self.env["int.spielplan.player"]._bus_changed()
        return result

    def unlink(self):
        result = super().unlink()
        self.env["int.spielplan.player"]._bus_changed()
        return result


class IntSpielplanAssignment(models.Model):
    _inherit = "int.spielplan.assignment"

    @api.model_create_multi
    def create(self, vals_list):
        assignments = super().create(vals_list)
        self.env["int.spielplan.player"]._bus_changed()
        return assignments

    def write(self, vals):
        result = super().write(vals)
        if {"service_id", "role_id", "player_id", "declined"} & vals.keys():
            self.env["int.spielplan.player"]._bus_changed()
        return result

    def unlink(self):
        result = super().unlink()
        self.env["int.spielplan.player"]._bus_changed()
        return result


class IntSpielplanRole(models.Model):
    _inherit = "int.spielplan.role"

    def write(self, vals):
        result = super().write(vals)
        self.env["int.spielplan.player"]._bus_changed()
        return result


class IntKalenderEntry(models.Model):
    _inherit = "int.kalender.entry"

    def write(self, vals):
        result = super().write(vals)
        # a moved or renamed event moves its date in the schedule without a write on it
        if {"date", "name"} & vals.keys() and self.env["int.spielplan.service"].sudo().search_count([("entry_id", "in", self.ids)], limit=1):
            self.env["int.spielplan.player"]._bus_changed()
        return result
