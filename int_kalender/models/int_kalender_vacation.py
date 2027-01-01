from datetime import date

from odoo import api, fields, models


class IntKalenderVacation(models.Model):
    """Hold one period of school holidays, listed as a calendar entry and drawn as a bar beside its days."""

    _name = "int.kalender.vacation"
    _description = "School Holidays"
    _order = "date_from, id"

    year_id = fields.Many2one("int.kalender.year", "Edition", required=True, ondelete="cascade", index=True)
    name = fields.Char("Text", required=True)
    date_from = fields.Date("First Day", required=True)
    date_to = fields.Date("Last Day", required=True)

    _valid_period = models.Constraint("CHECK(date_to >= date_from)", "The last day cannot lie before the first day.")

    entry_ids = fields.One2many("int.kalender.entry", "vacation_id")

    @api.model_create_multi
    def create(self, vals_list):
        vacations = super().create(vals_list)
        vacations._sync_entry()
        return vacations

    def write(self, vals):
        result = super().write(vals)
        self._sync_entry()
        return result

    def _sync_entry(self):
        """Keep one entry for each period: it starts within the year of the edition, in the month of its first day."""
        for vacation in self:
            edition, entry = vacation.year_id, vacation.entry_ids
            first = max(vacation.date_from, date(edition.year, 1, 1))
            month = edition.month_ids.filtered(lambda month: month.month == first.month)
            if not month or first > min(vacation.date_to, date(edition.year, 12, 31)):
                entry.unlink()
                continue
            values = {
                "month_id": month.id,
                "date": first,
                "date_end": vacation.date_to if vacation.date_to > first else False,
                "name": vacation.name.strip(),
            }
            if entry:
                entry.write(values)
            else:
                entry.create(values | {"vacation_id": vacation.id, "category": "holiday"})
