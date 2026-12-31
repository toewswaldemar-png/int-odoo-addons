from datetime import date, datetime
from urllib.parse import quote

from odoo.exceptions import AccessError, UserError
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
        self.assertEqual(sunday.mapped("time"), [10.0, 15.0])
        self.assertEqual(sunday[0].role_ids, self.piano + self.conductor)
        self.assertEqual(len(self._january()), 19, "a second run adds nothing")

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

    def test_start_is_date_and_local_time(self):
        self.env.ref("base.user_admin").tz = "Europe/Berlin"
        service = self.Service.create({"start": "2027-07-04 13:00:00", "name": "Gottesdienst"})
        self.assertEqual((service.date, service.time), (date(2027, 7, 4), 15.0), "summer time")
        service.start = datetime(2027, 1, 5, 18, 30)
        self.assertEqual((service.date, service.time), (date(2027, 1, 5), 19.5))
        self.assertEqual(service.start, datetime(2027, 1, 5, 18, 30))

    def test_date_of_a_calendar_event_stays(self):
        service = self.Service.create({"entry_id": self.wedding.id})
        self.assertEqual(service.start, datetime(2027, 1, 23, 9))
        service.start = datetime(2027, 1, 23, 13)
        self.assertEqual(service.time, 14.0)
        with self.assertRaises(UserError):
            service.start = datetime(2027, 1, 24, 13)

    def test_players_in_the_list(self):
        anna, ben = self.Player.create([{"name": "Anna"}, {"name": "Ben"}])
        service = self.Service.create({
            "date": "2027-01-03", "name": "Gottesdienst", "role_ids": [Command.set((self.piano + self.conductor).ids)],
        })
        service.write({"piano_player_id": anna.id, "conductor_player_id": ben.id})
        self.assertEqual(service.lineup, "Klavier: Anna · Vorsänger: Ben")
        service.piano_player_id = ben
        self.assertEqual((service.piano_player_id, service.conductor_player_id), (ben, ben))
        service.conductor_player_id = False
        self.assertEqual(service.open_role_ids, self.conductor)
        self.assertEqual(service.assignment_ids.player_id, ben)

    def test_no_double_assignment(self):
        anna = self.Player.create({"name": "Anna"})
        line = Command.create({"role_id": self.piano.id, "player_id": anna.id})
        with mute_logger("odoo.sql_db"), self.assertRaises(Exception), self.cr.savepoint():
            self.Service.create({"date": "2027-01-03", "name": "Gottesdienst", "assignment_ids": [line, line]})

    def test_forms(self):
        wizard = Form(self.Generate)
        wizard.month, wizard.year = "1", 2027
        wizard.save().action_generate()

    def test_players_are_chosen_in_the_form(self):
        anna, ben = self.Player.create([{"name": "Anna"}, {"name": "Ben"}])
        form = Form(self.Service)
        form.name = "Gottesdienst"
        form.start = datetime(2027, 1, 3, 9)
        form.piano_player_id = anna
        form.conductor_player_id = ben
        service = form.save()
        self.assertEqual(service.lineup, "Klavier: Anna · Vorsänger: Ben")

    def test_players_are_offered_by_duty(self):
        both = self.Player.create({"name": "Beides"})
        singer = self.Player.create({"name": "Nur Gesang", "is_pianist": False})
        for field, expected in (("piano_player_id", both), ("conductor_player_id", both + singer)):
            domain = self.Service._fields[field].get_comodel_domain(self.Service)
            self.assertEqual((both + singer).filtered_domain(domain), expected)

    def test_link_goes_into_a_whatsapp_message(self):
        anna = self.Player.create({"name": "Anna"})
        action = anna.action_send_link()
        self.assertTrue(action["url"].startswith("https://wa.me/?text="))
        self.assertIn(quote(anna.access_url), action["url"])

    def test_date_entered_by_hand_needs_both_duties(self):
        service = self.Service.create({"date": "2027-01-02", "name": "Gebetswoche"})
        self.assertEqual(service.open_role_ids, self.piano + self.conductor)

    def test_members_are_read_only_and_others_have_no_access(self):
        with self.assertRaises(AccessError):
            self.person.with_user(self.editor).write({"first_name": "Nein"})
        other = new_test_user(self.env, login="spielplan_other", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.env["int.spielplan.service"].with_user(other).search([])
