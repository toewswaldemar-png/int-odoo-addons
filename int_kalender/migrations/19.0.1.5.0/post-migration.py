"""The members move from the contacts into models of the calendar.

The columns of the former fields still exist here, the update drops them only after the migrations.
The contacts themselves are left alone.
"""

import re

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:  # a new installation has nothing to carry over
        return
    # the entries are linked below, a sync in between would add them a second time
    env = api.Environment(cr, SUPERUSER_ID, {"int_kalender_no_sync": True})
    cr.execute("""
        SELECT p.id, p.name, p.birthdate, p.calendar_birthday, p.calendar_name, p.active, p.street, p.city, p.phone,
               h.id, h.name, h.street, h.city, h.phone
          FROM res_partner p
     LEFT JOIN res_partner h ON h.id = p.parent_id AND h.is_company
         WHERE p.birthdate IS NOT NULL AND p.is_company IS NOT TRUE
      ORDER BY p.id
    """)
    households = {}
    for (partner_id, name, birthdate, in_calendar, calendar_name, active, street, city, phone,
         parent_id, parent_name, parent_street, parent_city, parent_phone) in cr.fetchall():
        household = env["int.kalender.household"]
        if parent_id:
            household = households.get(parent_id)
            if not household:
                family = re.fullmatch(r"Familie (.+) \((.+)\)", parent_name)
                household = households[parent_id] = env["int.kalender.household"].create({
                    "name": family[1] if family else parent_name, "street": parent_street, "city": parent_city, "phone": parent_phone,
                })
        if household and name.endswith(f" {household.name}"):
            first_name, last_name = name[: -len(household.name) - 1], household.name
        else:
            first_name, _, last_name = name.rpartition(" ")
        values = {
            "first_name": first_name or last_name, "last_name": last_name, "household_id": household.id,
            "birthdate": birthdate, "calendar_birthday": in_calendar, "calendar_name": calendar_name, "active": active,
        }
        if household:
            values["phone"] = phone if phone != parent_phone else False
        else:
            values.update(street=street, city=city, landline=phone)
        person = env["int.kalender.person"].create(values)
        env.flush_all()
        cr.execute("UPDATE int_kalender_entry SET person_id = %s WHERE partner_id = %s", (person.id, partner_id))
    env.invalidate_all()
