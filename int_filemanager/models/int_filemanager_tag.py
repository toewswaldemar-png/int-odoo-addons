from odoo import api, fields, models


class IntFilemanagerTag(models.Model):
    _name = "int.filemanager.tag"
    _description = "Filemanager tag"
    _order = "name"

    name = fields.Char(required=True)
    color = fields.Integer(default=0)
    # The name in lower case, as in ``int.filemanager.named``: the index is made on it.
    name_key = fields.Char(compute="_compute_name_key", store=True, readonly=True, copy=False, exportable=False)

    # Case aside, like the names of folders and documents: "Invoice" and "invoice" are one tag.
    _name_uniq = models.UniqueIndex("(name_key)", "A tag with this name already exists.")

    @api.depends("name")
    def _compute_name_key(self):
        for tag in self:
            tag.name_key = tag.name.lower() if tag.name else False
