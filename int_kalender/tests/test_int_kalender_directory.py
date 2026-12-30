import re
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from ..controllers import int_kalender_download as download_controller
from ..models import int_kalender_person as person_models


@tagged('post_install', '-at_install')
class TestMemberDirectory(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.editor = new_test_user(cls.env, login='directory_editor', groups='int_kalender.int_kalender_group_editor')
        cls.reader = new_test_user(cls.env, login='directory_reader', groups='base.group_user')
        cls.Person = cls.env['int.kalender.person'].with_user(cls.editor)
        cls.Person.search([]).write({'active': False})
        family = cls.env['int.kalender.household'].create({
            'name': 'Muster', 'street': 'Testweg 1', 'city': 'Testdorf', 'phone': '000 111',
        })
        cls.Person.create([
            {'first_name': 'Jung', 'household_id': family.id, 'birthdate': '2010-05-04'},
            {'first_name': 'Alt', 'household_id': family.id, 'birthdate': '1980-11-11', 'phone': '000 222'},
            {'first_name': 'Gast', 'last_name': 'Anders', 'household_id': family.id},
            {'first_name': '<Solo>', 'last_name': 'Muster', 'street': 'Weg 2', 'landline': '000 333'},
            {'first_name': 'Weg', 'last_name': 'Archiviert', 'active': False},
        ])

    def test_families_under_one_surname(self):
        html = self.Person._directory_html()
        self.assertIn('<span class="total">4</span>', html)
        self.assertEqual(html.count('<div class="card">'), 1)
        self.assertEqual(html.count('<div class="house">'), 2)
        self.assertLess(html.index('Alt</td>'), html.index('Jung</td>'))
        self.assertIn('Testweg 1<span class="dot">·</span><span class="muted">Testdorf</span>', html)
        self.assertIn('11.11.80</td>', html)
        self.assertIn('Gast Anders', html)
        self.assertIn('&lt;Solo&gt;', html)
        for number in ('000 111', '000 222', '000 333'):
            self.assertIn(number, html)
        self.assertNotIn('Archiviert', html)

    def test_families_by_the_age_of_their_oldest_member(self):
        families = self.env['int.kalender.household'].create([{'name': 'Reihe'}, {'name': 'Reihe'}])
        self.Person.create([
            {'first_name': 'Anna', 'household_id': families[0].id, 'birthdate': '2012-01-01'},
            {'first_name': 'Zeno', 'household_id': families[0].id, 'birthdate': '1970-01-01'},
            {'first_name': 'Maria', 'household_id': families[1].id, 'birthdate': '1990-01-01'},
        ])
        html = self.Person._directory_html()
        self.assertLess(html.index('Zeno</td>'), html.index('Anna</td>'))
        self.assertLess(html.index('Anna</td>'), html.index('Maria</td>'))

    def test_husband_wife_children(self):
        family = self.env['int.kalender.household'].create({'name': 'Rolle'})
        self.Person.create([
            {'first_name': 'Kind', 'household_id': family.id, 'family_role': 'child', 'birthdate': '2000-01-01'},
            {'first_name': 'Frau', 'household_id': family.id, 'family_role': 'wife', 'birthdate': '1970-01-01'},
            {'first_name': 'Mann', 'household_id': family.id, 'family_role': 'husband', 'birthdate': '1972-01-01'},
        ])
        html = self.Person._directory_html()
        self.assertLess(html.index('Mann</td>'), html.index('Frau</td>'))
        self.assertLess(html.index('Frau</td>'), html.index('Kind</td>'))

    def test_area_code_set_back(self):
        self.Person.create({'first_name': 'Nummer', 'last_name': 'Probe', 'landline': '000/444', 'phone': '000 \\ 555'})
        html = self.Person._directory_html()
        for number in ('444', '555'):
            self.assertIn(f'<span class="muted area">000</span><span class="number">{number}</span>', html)

    def test_font_in_the_page(self):
        self.assertIn('url(data:font/woff2;base64,d09GMg', self.Person._directory_html())

    def test_editors_only(self):
        with patch.object(person_models, 'check_browser'):
            action = self.Person.browse().action_download_directory()
            self.assertEqual(action['params']['url'], '/int_kalender/members/pdf')
            with self.assertRaises(AccessError):
                self.env['int.kalender.person'].with_user(self.reader).browse().action_download_directory()

    def test_nobody_to_print(self):
        self.Person.search([]).write({'active': False})
        with self.assertRaises(UserError):
            self.Person._directory_html()


@tagged('post_install', '-at_install')
class TestMemberDirectoryDownload(HttpCase):
    def test_download(self):
        editor = new_test_user(self.env, login='directory_http', password='directory_http',
                               groups='int_kalender.int_kalender_group_editor')
        self.env['int.kalender.person'].with_user(editor).create({'first_name': 'Eva', 'last_name': 'Muster'})
        self.authenticate('directory_http', 'directory_http')
        with patch.object(download_controller, 'render_directory_pdf', return_value=b'%PDF-test') as render:
            response = self.url_open('/int_kalender/members/pdf', data={'csrf_token': re.search(r'csrf_token:\s*"([^"]+)"', self.url_open("/odoo").text).group(1)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'%PDF-test')
        self.assertIn('Mitglieder.pdf', response.headers['Content-Disposition'])
        self.assertIn('Eva', render.call_args.args[0])
