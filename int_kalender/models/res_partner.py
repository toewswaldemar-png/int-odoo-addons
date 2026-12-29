from odoo import fields, models

EDITOR = "int_kalender.int_kalender_group_editor"


class ResPartner(models.Model):
    """Keep the birthdays of the congregation at the contacts, the editions take them over from there."""

    _inherit = "res.partner"

    # only the editors of the calendar see the birthdays
    birthdate = fields.Date(groups=EDITOR)
    calendar_birthday = fields.Boolean("Birthday in Calendar", default=True, groups=EDITOR)
    calendar_name = fields.Char(
        "Name in Calendar", groups=EDITOR,
        help="The name as the calendar prints it. Left empty, it is the first name and the first letter of the last name.",
    )

    def _calendar_name(self):
        self.ensure_one()
        if self.calendar_name and self.calendar_name.strip():
            return self.calendar_name.strip()
        words = (self.name or "").split()
        return f"{' '.join(words[:-1])} {words[-1][0]}." if len(words) > 1 else " ".join(words)
