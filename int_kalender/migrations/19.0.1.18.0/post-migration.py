from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """List the school holidays entered before this version as calendar entries."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["int.kalender.vacation"].search([])._sync_entry()
