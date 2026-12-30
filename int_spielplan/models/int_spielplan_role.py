from odoo import fields, models


class IntSpielplanRole(models.Model):
    """Hold a task that is assigned for a service, such as the piano or conducting."""

    _name = "int.spielplan.role"
    _description = "Music Role"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)

    _name_unique = models.Constraint("UNIQUE(name)", "A role with this name already exists.")

    def write(self, vals):
        result = super().write(vals)
        self.env["int.spielplan.player"]._bus_changed()
        return result
