from odoo import api, fields, models


class IntKalenderPerson(models.Model):
    """Hold a member of the congregation with the birthday the editions take over."""

    _name = "int.kalender.person"
    _description = "Member"
    _order = "last_name, first_name, id"

    name = fields.Char(compute="_compute_name", store=True)
    first_name = fields.Char(required=True)
    last_name = fields.Char(required=True, compute="_compute_last_name", store=True, readonly=False, precompute=True)
    household_id = fields.Many2one("int.kalender.household", "Family", index=True, ondelete="set null")
    # members of a family get its address, a single person types their own
    street = fields.Char(compute="_compute_address", store=True, readonly=False, precompute=True)
    city = fields.Char(compute="_compute_address", store=True, readonly=False, precompute=True)
    landline = fields.Char(compute="_compute_address", store=True, readonly=False, precompute=True)
    phone = fields.Char("Mobile")
    birthdate = fields.Date()
    calendar_birthday = fields.Boolean("Birthday in Calendar", default=True)
    calendar_name = fields.Char(
        "Name in Calendar",
        help="The name as the calendar prints it. Left empty, it is the first name and the first letter of the last name.",
    )
    show_age = fields.Boolean("Show Age", default=True, help="Switch off to print the birthday of this person without the age.")
    active = fields.Boolean(default=True)

    @api.model_create_multi
    def create(self, vals_list):
        persons = super().create(vals_list)
        self.env["int.kalender.year"]._sync_upcoming_birthdays()
        return persons

    def write(self, vals):
        result = super().write(vals)
        if {"first_name", "last_name", "household_id", "birthdate", "calendar_birthday", "calendar_name", "active"} & vals.keys():
            self.env["int.kalender.year"]._sync_upcoming_birthdays()
        return result

    def unlink(self):
        current = fields.Date.context_today(self).year
        # the entries of past calendars keep the name, the coming ones lose the person
        self.env["int.kalender.entry"].search([("person_id", "in", self.ids), ("year_id.year", ">=", current)]).unlink()
        return super().unlink()

    @api.depends("first_name", "last_name")
    def _compute_name(self):
        for person in self:
            person.name = " ".join(part for part in (person.first_name, person.last_name) if part)

    @api.depends("household_id")
    def _compute_last_name(self):
        for person in self:
            person.last_name = person.last_name or person.household_id.name

    @api.depends("household_id.street", "household_id.city", "household_id.phone")
    def _compute_address(self):
        for person in self:
            household = person.household_id
            person.street = household.street if household else person.street
            person.city = household.city if household else person.city
            person.landline = household.phone if household else person.landline

    def _calendar_name(self):
        self.ensure_one()
        if self.calendar_name and self.calendar_name.strip():
            return self.calendar_name.strip()
        return f"{self.first_name.strip()} {self.last_name.strip()[:1]}."
