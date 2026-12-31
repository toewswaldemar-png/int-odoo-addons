from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Give the dates entered by hand, which need no role so far, the two duties."""
    Service = api.Environment(cr, SUPERUSER_ID, {})["int.spielplan.service"]
    Service.search([("template_id", "=", False), ("role_ids", "=", False)]).write({"role_ids": Service._default_roles().ids})
