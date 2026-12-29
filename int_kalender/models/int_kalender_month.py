from datetime import date

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_date

from ..tools.int_kalender_astro import image_asset


class IntKalenderMonth(models.Model):
    """Hold the page of one month of an edition: theme, texts and pictures."""

    _name = "int.kalender.month"
    _description = "Calendar Month"
    _order = "year_id desc, month, id"

    year_id = fields.Many2one("int.kalender.year", "Edition", required=True, ondelete="cascade", index=True)
    month = fields.Integer("Month Number", required=True)
    theme = fields.Char()
    motto = fields.Text()
    verse_lines = fields.Text("Bible Verse", help="One line of text for each printed line.")
    verse_reference = fields.Char("Bible Reference")
    thanksgiving = fields.Text("Thanksgiving & Worship", help=(
        "An empty line separates two bullet points. Put ** around a key word to print it in bold. "
        "Add ' | Phil 4,7' at the end of a point to print a Bible reference."
    ))
    prayers = fields.Text("Prayer & Intercession", help=(
        "An empty line separates two bullet points. Put ** around a key word to print it in bold. "
        "Add ' | Phil 4,7' at the end of a point to print a Bible reference."
    ))
    photo = fields.Binary("Month Photo", attachment=True)
    photo_alt = fields.Char("Photo Alternative Text")
    background = fields.Binary(attachment=True)
    entry_ids = fields.One2many("int.kalender.entry", "month_id", string="Entries")

    _unique_month = models.Constraint("UNIQUE(year_id, month)", "This month already exists in the edition.")
    _valid_month = models.Constraint("CHECK(month BETWEEN 1 AND 12)", "The month number must be between 1 and 12.")

    @api.depends("month", "year_id.year")
    def _compute_display_name(self):
        for month in self:
            if 1 <= month.month <= 12 and month.year_id.year:
                month.display_name = format_date(self.env, date(month.year_id.year, month.month, 1), date_format="LLLL yyyy")
            else:
                month.display_name = False

    @api.model_create_multi
    def create(self, vals_list):
        return super(IntKalenderMonth, self.with_context(image_no_postprocess=True)).create(vals_list)

    def write(self, vals):
        for field in ("year_id", "month"):
            if field in vals and any((month[field].id if field == "year_id" else month[field]) != vals[field] for month in self):
                raise ValidationError(self.env._("The edition and the number of an existing month cannot be changed."))
        return super(IntKalenderMonth, self.with_context(image_no_postprocess=True)).write(vals)

    @api.constrains("photo", "background")
    def _check_images(self):
        for month in self.with_context(bin_size=False):
            for field in ("photo", "background"):
                if month[field]:
                    try:
                        image_asset(month[field], field, verify=True)
                    except ValueError as error:
                        raise ValidationError(self.env._("%(field)s: please upload a readable JPEG, PNG or WebP of at most 16 MiB and 30 megapixels.", field=month._fields[field]._description_string(self.env))) from error
