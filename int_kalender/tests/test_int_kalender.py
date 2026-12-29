from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from ..tools.int_kalender_periods import read_period


@tagged("post_install", "-at_install")
class TestIntKalender(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.edition = cls.env["int.kalender.year"].create({"year": 2026, "title": "Calendar 2026", "organization": "Parish"})
        cls.january = cls.edition.month_ids.filtered(lambda month: month.month == 1)

    def test_edition_has_twelve_months(self):
        self.assertEqual(sorted(self.edition.month_ids.mapped("month")), list(range(1, 13)))

    def test_empty_month_list_still_gets_twelve_months(self):
        edition = self.env["int.kalender.year"].create({"year": 2027, "title": "Calendar 2027", "organization": "Parish", "month_ids": []})
        self.assertEqual(len(edition.month_ids), 12)

    def test_year_is_unique(self):
        with self.assertRaises(Exception), self.cr.savepoint():
            self.env["int.kalender.year"].create({"year": 2026, "title": "Again", "organization": "Parish"})

    def test_year_change_moves_the_entries(self):
        february = self.edition.month_ids.filtered(lambda month: month.month == 2)
        entries = self.env["int.kalender.entry"].create([
            {"month_id": self.january.id, "date": "2026-01-05", "name": "Start"},
            {"month_id": february.id, "date": "2026-02-28", "name": "Last day"},
        ])
        self.edition.year = 2028
        self.assertEqual(entries.mapped("date"), [date(2028, 1, 5), date(2028, 2, 28)])
        self.assertEqual(self.january.display_name[-4:], "2028")
        february.entry_ids.date = "2028-02-29"
        self.edition.year = 2027
        self.assertEqual(february.entry_ids.date, date(2027, 2, 28))

    def test_title_follows_the_year_unless_written_by_hand(self):
        form = Form(self.env["int.kalender.year"].browse(self.edition.id))
        form.title = "Calendar by hand"
        form.year = 2030
        self.assertEqual(form.title, "Calendar by hand")
        form.title = self.env._("Parish Calendar %(year)s", year=2030)
        form.year = 2031
        self.assertEqual(form.title, self.env._("Parish Calendar %(year)s", year=2031))

    def test_month_is_fixed(self):
        with self.assertRaises(ValidationError):
            self.january.month = 2

    def test_entry_must_lie_in_its_month(self):
        with self.assertRaises(ValidationError):
            self.env["int.kalender.entry"].create({"month_id": self.january.id, "date": "2026-02-01", "name": "Too late"})

    def test_entry_needs_a_text(self):
        with self.assertRaises(ValidationError):
            self.env["int.kalender.entry"].create({"month_id": self.january.id, "date": "2026-01-01", "name": "  "})

    def test_entry_column_follows_category(self):
        form = Form(self.env["int.kalender.entry"])
        self.assertEqual(form.column, "right")
        form.category = "birthday"
        self.assertEqual(form.column, "left")

    def test_event_type_fills_the_text(self):
        entry_type = self.env["int.kalender.entry.type"].create({"name": "Test Hour"})
        entry = self.env["int.kalender.entry"].create({"month_id": self.january.id, "date": "2026-01-04", "type_id": entry_type.id})
        self.assertEqual(entry.name, "Test Hour")
        entry_type.name = "Test Hour (new)"
        self.assertEqual(entry.name, "Test Hour", "a rename of the type leaves the printed text alone")
        entry.name = "Own text"
        self.assertEqual(entry.type_id, entry_type)
        with self.assertRaises(Exception), self.cr.savepoint():
            self.env["int.kalender.entry.type"].create({"name": "Test Hour (new)"})

    def test_event_types_of_the_parish_are_installed(self):
        types = self.env["int.kalender.entry.type"]
        self.assertEqual(types.search([("name", "=", "Abendmahl")]).kind, "congregation")
        self.assertEqual(types.search([("name", "=", "Pr-Sem")]).kind, "brotherhood")

    def test_end_date_may_not_lie_before_the_first_day(self):
        with self.assertRaises(ValidationError):
            self.env["int.kalender.entry"].create(
                {"month_id": self.january.id, "date": "2026-01-10", "date_end": "2026-01-09", "name": "Backwards"}
            )

    def test_section_follows_category_and_type(self):
        edition = self.env["int.kalender.year"].create({"year": 2031, "title": "Test", "organization": "Test"})
        month = edition.month_ids.filtered(lambda month: month.month == 1)
        brother = self.env["int.kalender.entry.type"].create({"name": "Test Section", "kind": "brotherhood"})
        values = {"month_id": month.id, "date": "2031-01-05", "name": "Test"}
        entry = self.env["int.kalender.entry"].create(values)
        self.assertEqual((entry.year_id, entry.section), (edition, "congregation"))
        entry.type_id = brother
        self.assertEqual(entry.section, "brotherhood")
        brother.kind = "congregation"
        self.assertEqual(entry.section, "congregation")
        entry.category = "holiday"
        self.assertEqual(entry.section, "holiday")
        entry.category = "birthday"
        self.assertEqual(entry.section, "birthday")

    def test_export_carries_end_date_and_brotherhood(self):
        brother = self.env["int.kalender.entry.type"].create({"name": "Test Meeting", "kind": "brotherhood"})
        entry = self.env["int.kalender.entry"].create(
            {"month_id": self.january.id, "date": "2026-01-10", "date_end": "2026-01-12", "type_id": brother.id}
        )
        self.assertEqual(entry._astro_value(), {
            "date": "2026-01-10", "category": "event", "column": "right", "text": "Test Meeting",
            "until": "2026-01-12", "kind": "brotherhood",
        })
        one_day = self.env["int.kalender.entry"].create(
            {"month_id": self.january.id, "date": "2026-01-10", "date_end": "2026-01-10", "name": "One day"}
        )
        self.assertNotIn("until", one_day._astro_value())

    def test_year_change_moves_the_end_date_along(self):
        entry = self.env["int.kalender.entry"].create(
            {"month_id": self.january.id, "date": "2026-01-10", "date_end": "2026-01-12", "name": "Three days"}
        )
        self.edition.year = 2028
        self.assertEqual((entry.date, entry.date_end), (date(2028, 1, 10), date(2028, 1, 12)))

    def test_typed_periods_are_read(self):
        start = date(2026, 3, 6)
        self.assertEqual(read_period("Pr-Sem bis 07.03", None, start), ("Pr-Sem", "", start, date(2026, 3, 7)))
        self.assertEqual(
            read_period("Kinderfreizeit bis 02.07", None, date(2026, 6, 29)),
            ("Kinderfreizeit", "", date(2026, 6, 29), date(2026, 7, 2)),
        )
        self.assertEqual(
            read_period("Gebetswoche", "vom 01.01-07.01", date(2026, 1, 2)),
            ("Gebetswoche", "", date(2026, 1, 1), date(2026, 1, 7)),
        )
        self.assertEqual(read_period("Fest", "bis 31.06", start), ("Fest", "bis 31.06", start, None))
        self.assertEqual(read_period("Abendmahl", "", start), ("Abendmahl", "", start, None))

    def test_migration_turns_old_entries_into_typed_ones(self):
        migration = Path(__file__).parent.parent / "migrations" / "19.0.1.1.0" / "post-migration.py"
        spec = spec_from_file_location("int_kalender_post_migration", migration)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        march = self.edition.month_ids.filtered(lambda month: month.month == 3)
        entries = self.env["int.kalender.entry"]
        for day in (13, 14, 15):
            entries |= entries.create({"month_id": march.id, "date": f"2026-03-{day}", "name": "Evangelisation"})
        entries.create({"month_id": march.id, "date": "2026-03-06", "name": "Pr-Sem bis 07.03"})
        entries.create({"month_id": march.id, "date": "2026-03-20", "name": "Zegunisse"})
        entries.create({"month_id": march.id, "date": "2026-03-22", "name": "Zeugnis"})
        entries.create({"month_id": march.id, "date": "2026-03-25", "name": "Familie / Jugend"})
        module.migrate(self.env.cr, "19.0.1.0.0")
        self.env.invalidate_all()
        events = {event.name: event for event in march.entry_ids}
        self.assertEqual(sorted(events), ["Evangelisation", "Familie / Jugend", "Pr-Sem", "Zeugnisse", "Zeugnistag"])
        self.assertEqual((events["Evangelisation"].date, events["Evangelisation"].date_end), (date(2026, 3, 13), date(2026, 3, 15)))
        self.assertEqual(events["Evangelisation"].type_id.name, "Evangelisation")
        self.assertEqual((events["Pr-Sem"].date_end, events["Pr-Sem"].type_id.kind), (date(2026, 3, 7), "brotherhood"))
        self.assertEqual(events["Zeugnisse"].type_id.name, "Zeugnisse")
        self.assertFalse(events["Familie / Jugend"].type_id)

    def test_unreadable_image_is_refused(self):
        with self.assertRaises(ValidationError):
            self.january.photo = "bm90IGFuIGltYWdl"

    def test_editor_cannot_delete_editions(self):
        editor = self.env["res.users"].create({
            "name": "Editor",
            "login": "int_kalender_editor",
            "group_ids": [(6, 0, [self.env.ref("int_kalender.int_kalender_group_editor").id])],
        })
        with self.assertRaises(AccessError):
            self.edition.with_user(editor).unlink()
        self.edition.with_user(editor).write({"title": "Changed"})

    def test_birthdays_follow_the_members(self):
        Person = self.env["int.kalender.person"]
        Person.search([]).birthdate = False
        edition = self.env["int.kalender.year"].create({"year": 2031, "title": "Test", "organization": "Test"})
        january = edition.month_ids.filtered(lambda month: month.month == 1)
        Entry = self.env["int.kalender.entry"]
        typed = Entry.create({"month_id": january.id, "date": "2031-01-05", "name": "Anna B.", "category": "birthday"})
        anna = Person.create({"first_name": "Anna", "last_name": "Berg", "birthdate": "1950-01-05"})
        family = self.env["int.kalender.household"].create({"name": "Klein", "street": "Main 1"})
        leap = Person.create({"first_name": "Paul", "household_id": family.id, "birthdate": "2000-02-29"})
        self.assertEqual((leap.last_name, leap.street, family.display_name), ("Klein", "Main 1", "Klein (Paul)"))

        def birthdays():
            return Entry.search([("year_id", "=", edition.id), ("category", "=", "birthday")])

        self.assertEqual(birthdays().mapped("name"), ["Anna B.", "Paul K."])
        self.assertEqual(typed.person_id, anna)
        self.assertEqual(str(birthdays()[1].date), "2031-02-28")
        anna.write({"birthdate": "1950-03-07", "calendar_name": "Oma Anna"})
        leap.active = False
        self.assertEqual([(str(entry.date), entry.name) for entry in birthdays()], [("2031-03-07", "Oma Anna")])
        later = self.env["int.kalender.year"].create({"year": 2032, "title": "Later", "organization": "Test"})
        self.assertEqual(later.month_ids.entry_ids.mapped("name"), ["Oma Anna"])
        anna.unlink()
        self.assertFalse(birthdays())

    def test_birthday_carries_the_age(self):
        edition = self.env["int.kalender.year"].create({"year": 2033, "title": "Ages", "organization": "Test"})
        person = self.env["int.kalender.person"].create({"first_name": "Old", "last_name": "Timer", "birthdate": "1960-04-02"})
        entry = edition.month_ids.entry_ids.filtered(lambda entry: entry.person_id == person)
        self.assertEqual((entry.age, entry._astro_value()["text"]), (73, "Old T. (73)"))
        for rule, text in (("none", "Old T."), ("from_70", "Old T. (73)"), ("round", "Old T.")):
            edition.birthday_age = rule
            self.assertEqual(entry._printed_text(), text)
        edition.birthday_age = "all"
        person.show_age = False
        self.assertEqual(entry._printed_text(), "Old T.")

