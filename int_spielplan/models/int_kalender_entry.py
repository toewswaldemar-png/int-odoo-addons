from odoo import models


class IntKalenderEntry(models.Model):
    _inherit = "int.kalender.entry"

    def write(self, vals):
        result = super().write(vals)
        # a moved or renamed event moves its date in the schedule without a write on it
        if {"date", "name"} & vals.keys() and self.env["int.spielplan.service"].sudo().search_count([("entry_id", "in", self.ids)], limit=1):
            self.env["int.spielplan.player"]._bus_changed()
        return result
