from datetime import date

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import Form, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestIntSpielplan(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.editor = new_test_user(cls.env, login="spielplan_editor", groups="int_spielplan.int_spielplan_group_editor")
        cls.piano = cls.env.ref("int_spielplan.int_spielplan_role_piano")
        cls.conductor = cls.env.ref("int_spielplan.int_spielplan_role_conductor")
        cls.person = cls.env["int.kalender.person"].create({"first_name": "Anna", "last_name": "Muster"})
        edition = cls.env["int.kalender.year"].create({"year": 2027, "title": "Calendar 2027", "organization": "Parish"})
        january = edition.month_ids.filtered(lambda month: month.month == 1)
        cls.wedding = cls.env["int.kalender.entry"].create({"month_id": january.id, "date": "2027-01-23", "name": "Hochzeit"})
        env = cls.env(user=cls.editor)
        cls.Service = env["int.spielplan.service"]
        cls.Player = env["int.spielplan.player"]
        cls.Generate = env["int.spielplan.generate"]

    def _january(self, **values):
        self.Generate.create({"month": "1", "year": 2027, **values}).action_generate()
        return self.Service.search([("date", ">=", "2027-01-01"), ("date", "<=", "2027-01-31")])

    def test_month_from_weekly_services(self):
        services = self._january()
        # 4 Wednesdays, 5 Fridays, 5 Sundays with two services each
        self.assertEqual(len(services), 19)
        sunday = services.filtered(lambda s: s.date == date(2027, 1, 3))
        self.assertEqual(sunday.mapped("period"), ["am", "pm"])
        self.assertEqual(sunday[0].role_ids, self.piano + self.conductor)
        self.assertEqual(len(self._january()), 19, "a second run adds nothing")

    def test_month_with_calendar_event(self):
        services = self._january(entry_ids=[Command.set(self.wedding.ids)])
        wedding = services.filtered("entry_id")
        self.assertEqual((wedding.name, wedding.date), ("Hochzeit", date(2027, 1, 23)))
        self.assertEqual(wedding.role_ids, self.piano + self.conductor)
        self.assertEqual(len(self._january(entry_ids=[Command.set(self.wedding.ids)])), 20)

    def test_service_follows_calendar_entry(self):
        service = self.Service.create({"entry_id": self.wedding.id})
        self.wedding.write({"date": "2027-01-30", "name": "Trauung"})
        self.assertEqual((service.date, service.name), (date(2027, 1, 30), "Trauung"))
        self.wedding.unlink()
        service.invalidate_recordset()
        self.assertEqual((service.date, service.name), (date(2027, 1, 30), "Trauung"))

    def test_player_named_after_member_or_guest(self):
        member = self.Player.create({"person_id": self.person.id})
        guest = self.Player.create({"name": "Gast"})
        self.assertEqual((member.name, guest.name), ("Anna M.", "Gast"))
        self.person.first_name = "Anne"
        self.assertEqual(member.name, "Anne M.")

    def test_open_roles_and_declining(self):
        anna = self.Player.create({"name": "Anna"})
        service = self.Service.create({
            "date": "2027-01-03", "name": "Gottesdienst",
            "role_ids": [Command.set((self.piano + self.conductor).ids)],
            "assignment_ids": [Command.create({"role_id": self.piano.id, "player_id": anna.id})],
        })
        self.assertEqual(service.lineup, "Klavier: Anna")
        self.assertEqual(service.open_role_ids, self.conductor)
        service.assignment_ids.declined = True
        self.assertEqual(service.open_role_ids, self.piano + self.conductor)
        self.assertFalse(service.lineup)
        self.assertTrue(service.is_open)

    def test_no_double_assignment(self):
        anna = self.Player.create({"name": "Anna"})
        line = Command.create({"role_id": self.piano.id, "player_id": anna.id})
        with mute_logger("odoo.sql_db"), self.assertRaises(Exception), self.cr.savepoint():
            self.Service.create({"date": "2027-01-03", "name": "Gottesdienst", "assignment_ids": [line, line]})

    def test_forms(self):
        wizard = Form(self.Generate)
        wizard.month, wizard.year = "1", 2027
        wizard.entry_ids.add(self.wedding)
        wizard.month = "2"
        self.assertFalse(wizard.entry_ids, "events of another month are dropped")
        form = Form(self.Service)
        form.entry_id = self.wedding
        self.assertEqual((form.date, form.name), (date(2027, 1, 23), "Hochzeit"))
        form.save()

    def test_members_are_read_only_and_others_have_no_access(self):
        with self.assertRaises(AccessError):
            self.person.with_user(self.editor).write({"first_name": "Nein"})
        other = new_test_user(self.env, login="spielplan_other", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.env["int.spielplan.service"].with_user(other).search([])
