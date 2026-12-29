from odoo import api, fields, models


class IntKalenderHousehold(models.Model):
    """Hold a family of the congregation: the address its members share."""

    _name = "int.kalender.household"
    _description = "Family"
    _order = "name, id"

    name = fields.Char("Family Name", required=True)
    street = fields.Char()
    city = fields.Char()
    phone = fields.Char("Landline")
    person_ids = fields.One2many("int.kalender.person", "household_id", string="Persons")

    # families share their names, the first member tells them apart
    @api.depends("name", "person_ids.first_name")
    def _compute_display_name(self):
        for household in self:
            first = household.person_ids.sorted("id")[:1].first_name
            household.display_name = f"{household.name} ({first})" if first else household.name
