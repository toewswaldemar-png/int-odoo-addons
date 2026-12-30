from odoo import models

# what a browser asks for; only the server turns it into the channel of the player
CHANNEL_PREFIX = "int_spielplan:"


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
