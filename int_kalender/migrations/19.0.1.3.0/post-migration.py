"""Birthdays get their own section: the stored values are not computed again by the update itself."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:  # a new installation has nothing to carry over
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["int.kalender.entry"].search([("category", "=", "birthday")])._compute_section()
