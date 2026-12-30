from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools.int_kalender_directory import check_browser, directory_html
from ..tools.int_kalender_pdf import PdfRenderError


def _sort_key(text):
    """Sort umlauts next to their base letter, as a phone book does."""
    return (text or "").casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")


class IntKalenderPerson(models.Model):
    """Hold a member of the congregation with the birthday the editions take over."""

    _name = "int.kalender.person"
    _description = "Member"
    _order = "last_name, first_name, id"

    name = fields.Char(compute="_compute_name", store=True)
    first_name = fields.Char(required=True)
    last_name = fields.Char(required=True, compute="_compute_last_name", store=True, readonly=False, precompute=True)
    household_id = fields.Many2one("int.kalender.household", "Family", index=True, ondelete="set null")
    # in the member directory a family starts with the husband, followed by the wife and the children
    family_role = fields.Selection(
        [("husband", "Husband"), ("wife", "Wife"), ("child", "Child")], "Role in Family",
    )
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

    def action_download_directory(self):
        """Check the browser, then let the web client download the member directory."""
        self.check_access("read")
        try:
            check_browser()
        except PdfRenderError as error:
            raise UserError(str(error)) from error
        return {
            "type": "ir.actions.client",
            "tag": "int_kalender.pdf_download",
            "params": {"url": "/int_kalender/members/pdf"},
        }

    @api.model
    def _directory_html(self):
        """Return the page of the member directory with all members that are not archived.

        The members of a family stand together with its address, a single person counts as a family of their own.
        """
        persons = self.search([("active", "=", True)])
        if not persons:
            raise UserError(self.env._("There are no members to print."))
        households = [(family.name, family, members) for family, members in persons.grouped("household_id").items() if family]
        households += [(person.last_name, person, person) for person in persons if not person.household_id]
        # husband and wife head a family, the others follow by age; families of one surname follow each other by
        # the age of their oldest member
        def age_key(person):
            return person.birthdate or date.max, _sort_key(person.first_name)

        ranks = {"husband": 0, "wife": 1}
        households = [
            (surname, address, members.sorted(lambda p: (ranks.get(p.family_role, 2), *age_key(p))))
            for surname, address, members in households
        ]
        households.sort(key=lambda item: (_sort_key(item[0]), min(age_key(person) for person in item[2])))
        surnames = {}
        for surname, address, members in households:
            surnames.setdefault(surname, []).append({
                "street": address.street,
                "city": address.city,
                # a family has one phone number, a single person their landline
                "phone": address.phone if address._name == "int.kalender.household" else address.landline,
                "persons": [{
                    "name": person.first_name if person.last_name == surname else person.name,
                    "birthdate": person.birthdate,
                    "mobile": person.phone,
                } for person in members],
            })
        edition = self.env["int.kalender.year"].search([], order="year desc", limit=1)
        stamp = fields.Date.context_today(self).strftime("%d.%m.%Y")
        return directory_html(edition.organization or self.env.company.name, stamp, len(persons), list(surnames.items()))

    def _calendar_name(self):
        self.ensure_one()
        if self.calendar_name and self.calendar_name.strip():
            return self.calendar_name.strip()
        return f"{self.first_name.strip()} {self.last_name.strip()[:1]}."
