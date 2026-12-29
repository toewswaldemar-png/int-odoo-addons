"""Events get a type and an end date instead of a period typed into the text.

For every event: a typo is corrected ("Zegunisse"), "bis 07.03" or "vom 01.01-07.01" becomes the end date,
the matching event type is chosen, and the same event on following days becomes one entry with an end date.
"""

import re
from datetime import timedelta

from odoo import SUPERUSER_ID, api
from odoo.addons.int_kalender.tools.int_kalender_periods import read_period

CORRECTIONS = (("Zegunisse", "Zeugnisse"),)


def _corrected(name):
    for wrong, right in CORRECTIONS:
        name = name.replace(wrong, right)
    return re.sub(r"\bZeugnis\b", "Zeugnistag", name)


def migrate(cr, version):
    if not version:  # a new installation has nothing to carry over
        return
    env = api.Environment(cr, SUPERUSER_ID, {"tracking_disable": True})
    types = {entry_type.name: entry_type for entry_type in env["int.kalender.entry.type"].search([])}
    events = env["int.kalender.entry"].search([("category", "=", "event")], order="month_id, date, sequence, id")
    for event in events:
        name, detail, first, last = read_period(_corrected(event.name), event.detail, event.date)
        event.write({
            "name": name,
            "detail": detail or False,
            "date": first,
            "date_end": last or event.date_end,
            "type_id": types[name].id if name in types else False,
        })
    # the same event on following days is one event of several days
    events = events.exists().sorted(lambda event: (event.month_id.id, event.name, event.detail or "", event.date))
    previous = env["int.kalender.entry"]
    for event in events:
        same = previous and (previous.month_id, previous.name, previous.detail, previous.column) == (
            event.month_id, event.name, event.detail, event.column
        )
        if same and event.date == (previous.date_end or previous.date) + timedelta(days=1):
            previous.date_end = event.date_end or event.date
            event.unlink()
        else:
            previous = event
