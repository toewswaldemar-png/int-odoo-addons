from odoo import fields, models


class HmWorkshopComboLevel(models.Model):
    _name = "hm.workshop.combo.level"
    _description = "Level of a combination of a device"
    _order = "sequence, id"

    template_id = fields.Many2one("hm.workshop.combo", string="Combination", required=True, index=True, ondelete="cascade")
    device_id = fields.Many2one(related="template_id.device_id", string="Device")
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, help="What the list shows when the level is clamped, for example Stage 2 (60 %).")
    step_ids = fields.One2many("hm.workshop.combo.level.line", "level_id", string="Rows", copy=True)
