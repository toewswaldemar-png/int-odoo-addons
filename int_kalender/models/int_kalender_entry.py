from calendar import monthrange
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class IntKalenderEntry(models.Model):
    """Hold a line of the calendar: an event, a birthday or a holiday on one day of a month."""

    _name = "int.kalender.entry"
    _description = "Calendar Entry"
    _order = "date, sequence, id"

    month_id = fields.Many2one("int.kalender.month", "Month", required=True, ondelete="cascade", index=True)
    year_id = fields.Many2one(related="month_id.year_id", store=True, index=True)
    date = fields.Date(required=True)
    date_end = fields.Date(
        "End Date",
        help="For an event of several days: the last day. The calendar prints the period once, on the first day.",
    )
    category = fields.Selection([("event", "Event"), ("birthday", "Birthday"), ("holiday", "Holiday")], required=True, default="event")
    type_id = fields.Many2one("int.kalender.entry.type", "Event Type", index=True, ondelete="restrict")
    # one stored value for the sidebar, which cannot group by a domain over the category and the type
    section = fields.Selection(
        [("congregation", "Congregation Event"), ("brotherhood", "Brotherhood Event"), ("holiday", "Holidays"), ("vacation", "School Holidays"), ("birthday", "Birthdays")],
        compute="_compute_section", store=True,
    )
    name = fields.Char(
        "Text", required=True, compute="_compute_name", store=True, readonly=False, precompute=True,
        help="For a birthday, enter the name as it should appear in the calendar.",
    )
    age = fields.Integer(compute="_compute_age", help="The age reached in the year of the edition, for a birthday taken over from a member.")
    detail = fields.Char("Additional Text")
    person_id = fields.Many2one("int.kalender.person", "Member", index="btree_not_null", readonly=True, copy=False)
    vacation_id = fields.Many2one(
        "int.kalender.vacation", "School Holidays", index="btree_not_null", readonly=True, copy=False, ondelete="cascade",
    )
    time_change = fields.Selection(
        [("forward", "Clocks Forward"), ("back", "Clocks Back")], "Time Change",
        help="For the change between winter and summer time: the daily rows layout prints a clock instead of the text.",
    )
    column = fields.Selection([("left", "Left"), ("middle", "Middle"), ("right", "Right")], "Position", required=True, default="right")
    compact = fields.Boolean("Small Print")
    publish = fields.Boolean("Include in Export", default=True)
    sequence = fields.Integer("Order on the Same Day", default=10)

    @api.depends("type_id")
    def _compute_name(self):
        for entry in self:
            # a later rename of the type leaves the printed text of the past entries as it is
            entry.name = entry.type_id.name or entry.name

    @api.depends("category", "type_id.kind", "vacation_id")
    def _compute_section(self):
        for entry in self:
            if entry.vacation_id:
                entry.section = "vacation"
            elif entry.category == "event":
                entry.section = entry.type_id.kind or "congregation"
            else:
                entry.section = entry.category

    @api.depends("category", "person_id.birthdate", "month_id.year_id.year")
    def _compute_age(self):
        for entry in self:
            born = entry.person_id.birthdate
            entry.age = max(entry.month_id.year_id.year - born.year, 0) if born and entry.category == "birthday" else 0

    def _printed_text(self):
        """Return the text as the calendar prints it: a birthday carries the age where the edition asks for it."""
        self.ensure_one()
        age, rule = self.age, self.month_id.year_id.birthday_age
        printed = age and self.person_id.show_age and (rule == "all" or (rule == "from_70" and age >= 70) or (rule == "round" and age >= 50 and not age % 5))
        return f"{self.name.strip()} ({age})" if printed else self.name.strip()

    @api.onchange("category")
    def _onchange_category(self):
        if not self._origin.id:
            self.column = "right" if self.category == "event" else "left"

    @api.onchange("month_id")
    def _onchange_month_id(self):
        if self.month_id:
            year, month = self.month_id.year_id.year, self.month_id.month
            if not self.date or (self.date.year, self.date.month) != (year, month):
                day = min(self.date.day, monthrange(year, month)[1]) if self.date else 1
                self.date = date(year, month, day)

    @api.constrains("month_id", "date", "date_end", "name")
    def _check_entry(self):
        for entry in self:
            if not entry.name or not entry.name.strip():
                raise ValidationError(self.env._("Please enter a text."))
            if entry.date and (entry.date.year, entry.date.month) != (entry.month_id.year_id.year, entry.month_id.month):
                raise ValidationError(self.env._("The day must lie in the month of the edition."))
            if entry.date_end and entry.date and entry.date_end < entry.date:
                raise ValidationError(self.env._("The end date must not lie before the first day."))

    def _astro_value(self):
        """Return the entry as it stands in the data file of the export."""
        self.ensure_one()
        value = {
            "date": self.date.isoformat(),
            "category": self.category,
            "column": self.column,
            "text": self._printed_text(),
        }
        if self.date_end and self.date_end > self.date:
            value["until"] = self.date_end.isoformat()
        if self.type_id.kind == "brotherhood":
            value["kind"] = "brotherhood"
        if self.detail and self.detail.strip():
            value["detail"] = self.detail.strip()
        if self.time_change and self.category == "event":
            value["timeChange"] = self.time_change
        if self.compact:
            value["compact"] = True
        return value
