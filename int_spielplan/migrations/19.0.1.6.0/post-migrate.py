from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Replace morning and afternoon by a start time, and call the conductor song leader."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    # the columns of the removed field are still there while upgrading
    cr.execute("SELECT id, period FROM int_spielplan_template")
    periods = dict(cr.fetchall())
    for template in env["int.spielplan.template"].with_context(active_test=False).search([]):
        fallback = 10.0 if template.weekday == "6" else 19.0
        template.start_time = {"am": 10.0, "pm": 15.0}.get(periods.get(template.id), fallback)
    cr.execute("SELECT id, period FROM int_spielplan_service")
    periods = dict(cr.fetchall())
    for service in env["int.spielplan.service"].search([]):
        service.time = service.template_id.start_time if service.template_id else 15.0 if periods.get(service.id) == "pm" else 10.0

    conductor = env.ref("int_spielplan.int_spielplan_role_conductor", raise_if_not_found=False)
    if conductor and conductor.name == "Dirigent":
        conductor.name = "Vorsänger"

    # only the wording of the duties changed, which is no news to the players
    env.flush_all()
    for player in env["int.spielplan.player"].search([("device_ids", "!=", False)]):
        player.told = player._duties()
