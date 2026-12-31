from odoo import models


class ResGroups(models.Model):
    # the channel of the editors' app is their group
    _name = "res.groups"
    _inherit = ["res.groups", "bus.listener.mixin"]
