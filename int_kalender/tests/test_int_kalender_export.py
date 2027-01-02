import base64
from io import BytesIO
import json
import re
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from ..controllers import int_kalender_download as download_controller
from ..models import int_kalender_year as year_models
from ..tools import int_kalender_pdf as pdf_tools
from ..tools.int_kalender_astro import astro_zip
from ..tools.int_kalender_pdf import SOFT_SIZE, PdfRenderError, soft_backgrounds


def sample_png(size=(12, 8)):
    buffer = BytesIO()
    Image.new('RGB', size, 'white').save(buffer, format='PNG')
    return buffer.getvalue()


@tagged('post_install', '-at_install')
class TestCalendarExport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.editor = new_test_user(cls.env, login='kalender_editor', groups='int_kalender.int_kalender_group_editor')
        cls.reader = new_test_user(cls.env, login='kalender_reader', groups='base.group_user')
        cls.edition = cls.env['int.kalender.year'].with_user(cls.editor).create({
            'year': 2096, 'title': 'Gemeindekalender 2096', 'organization': 'Testgemeinde',
        })
        cls.january = cls.edition.month_ids.filtered(lambda month: month.month == 1)

    def test_calendar_shape_and_permissions(self):
        self.assertEqual(self.edition.month_ids.mapped('month'), list(range(1, 13)))
        self.assertEqual(self.edition.pdf_layout, 'classic')
        self.assertEqual([value for value, _ in self.edition._fields['pdf_layout'].selection], [
            'classic', 'panorama', 'week_grid', 'week_cards', 'magazine', 'event_index', 'portrait', 'day_blocks',
            'day_rows',
        ])
        with self.assertRaises(UserError):
            self.edition.action_export_json()
        with self.assertRaises(AccessError):
            self.edition.with_user(self.reader).action_export_json()
        with self.assertRaises(ValidationError):
            self.january.photo = base64.b64encode(b'keine Bilddatei')

    def test_export_without_background(self):
        image = base64.b64encode(sample_png())
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image})
        payload, assets = self.edition._astro_export(include_images=True)
        self.assertEqual({month['media']['background'] for month in payload['months']}, {''})
        self.assertEqual(len(assets), 13)

    def test_school_holidays_reach_the_months_they_touch(self):
        image = base64.b64encode(sample_png())
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image})
        self.edition.vacation_ids = [(0, 0, {'name': 'Sommerferien', 'date_from': '2096-06-28', 'date_to': '2096-08-06'})]
        months = self.edition._astro_export()[0]['months']
        self.assertEqual([month['month'] for month in months if month['vacations']], [6, 7, 8])
        self.assertEqual(months[6]['vacations'], [{'name': 'Sommerferien', 'from': '2096-06-28', 'to': '2096-08-06'}])

    def test_school_holidays_are_entries_that_are_not_printed_twice(self):
        image = base64.b64encode(sample_png())
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image})
        self.edition.vacation_ids = [(0, 0, {'name': 'Weihnachtsferien', 'date_from': '2095-12-23', 'date_to': '2096-01-08'})]
        vacation = self.edition.vacation_ids
        entry = vacation.entry_ids
        self.assertEqual((str(entry.date), str(entry.date_end), entry.section), ('2096-01-01', '2096-01-08', 'vacation'))
        self.assertEqual(self.edition._astro_export()[0]['months'][0]['entries'], [])
        vacation.write({'date_from': '2096-03-23', 'date_to': '2096-04-07'})
        self.assertEqual((vacation.entry_ids, entry.month_id.month, str(entry.date)), (entry, 3, '2096-03-23'))
        self.edition.year = 2097
        self.assertFalse(vacation.entry_ids)
        self.edition.year = 2096
        entry = vacation.entry_ids
        vacation.unlink()
        self.assertFalse(entry.exists())

    def test_time_change_reaches_the_export(self):
        image = base64.b64encode(sample_png())
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image})
        self.env['int.kalender.entry'].with_user(self.editor).create({
            'month_id': self.january.id, 'date': '2096-01-29', 'name': 'Sommerzeit', 'time_change': 'forward',
        })
        self.assertEqual(self.edition._astro_export()[0]['months'][0]['entries'][0]['timeChange'], 'forward')

    def test_soft_backgrounds_from_the_photos(self):
        image = base64.b64encode(sample_png())
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image})
        self.january.background = image
        payload, assets = self.edition._astro_export(include_images=True)
        soft, soft_assets = soft_backgrounds(payload, assets)
        self.assertEqual(soft['months'][0]['media']['background'], payload['months'][0]['media']['background'])
        self.assertEqual(soft['months'][1]['media']['background'], 'bilder/2096/02-weich.jpg')
        with Image.open(BytesIO(soft_assets['bilder/2096/02-weich.jpg'])) as picture:
            self.assertEqual(picture.size, SOFT_SIZE)
        # the export of the data keeps what the editor uploaded
        self.assertEqual(payload['months'][1]['media']['background'], '')
        self.assertEqual(len(soft_assets), len(assets) + 11)

    def test_soft_background_can_be_switched_off(self):
        self.assertTrue(self.edition.soft_background)
        with patch.object(pdf_tools, 'soft_backgrounds', side_effect=AssertionError) as soft, \
                patch.object(pdf_tools, 'check_configuration', return_value=('node', 'browser')), \
                patch.object(pdf_tools, '_stage_project', side_effect=OSError):
            with self.assertRaises(PdfRenderError):
                pdf_tools.render_pdf({}, {}, layout='day_rows', soft_background=False)
        soft.assert_not_called()

    def test_year_zip_and_entries(self):
        png = sample_png((2400, 1300))
        image = base64.b64encode(png)
        self.edition.cover_image = image
        self.edition.month_ids.write({'theme': 'Gebet', 'photo': image, 'background': image})
        self.january.write({'verse_lines': 'Vers 1\nVers 2', 'thanksgiving': 'Punkt\nzweite Zeile\n\nPunkt zwei\n\n**Frieden** in Familien | Phil 4,7'})
        entries = self.env['int.kalender.entry'].with_user(self.editor)
        entries.create([
            {'month_id': self.january.id, 'date': '2096-01-02', 'name': 'Lina M.',
             'category': 'birthday', 'column': 'left', 'sequence': 1},
            {'month_id': self.january.id, 'date': '2096-01-02', 'name': 'Gebetswoche',
             'detail': 'bis 07.01', 'compact': True, 'sequence': 2},
            {'month_id': self.january.id, 'date': '2096-01-03', 'name': 'Entwurf', 'publish': False},
        ])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            entries.create({'month_id': self.january.id, 'date': '2096-02-01', 'name': 'Wrong month'})

        self.env.invalidate_all()
        payload, assets = self.edition._astro_export(include_images=True)
        self.assertEqual(payload['schemaVersion'], 2)
        self.assertEqual(payload['year'], 2096)
        self.assertIs(payload['cover']['printTitle'], True)
        self.assertEqual(payload['labels'], {'thanksgiving': 'Dank & Anbetung für', 'prayers': 'Gebet & Fürbitte um'})
        self.edition.write({'thanksgiving_heading': ' Wir danken für ', 'prayer_heading': ''})
        labels = self.edition._astro_export()[0]['labels']
        self.assertEqual(labels, {'thanksgiving': 'Wir danken für', 'prayers': 'Gebet & Fürbitte um'})
        self.assertEqual(len(payload['months']), 12)
        january = payload['months'][0]
        self.assertEqual(january['thanksgiving'], ['Punkt\nzweite Zeile', 'Punkt zwei', '**Frieden** in Familien | Phil 4,7'])
        self.assertEqual(january['verse']['lines'], ['Vers 1', 'Vers 2'])
        self.assertEqual(january['entries'], [
            {'date': '2096-01-02', 'category': 'birthday', 'column': 'left', 'text': 'Lina M.'},
            {'date': '2096-01-02', 'category': 'event', 'column': 'right', 'text': 'Gebetswoche',
             'detail': 'bis 07.01', 'compact': True},
        ])
        self.assertEqual(len(assets), 25)
        self.assertTrue(all(content == png for content in assets.values()))
        with ZipFile(BytesIO(astro_zip(payload, assets))) as archive:
            self.assertEqual(json.loads(archive.read('src/data/odoo-export.json')), payload)
            self.assertEqual(archive.read(f"public/{payload['cover']['image']}"), png)
        self.assertEqual(self.edition.action_export_json()['target'], 'download')


@tagged('post_install', '-at_install')
class TestCalendarDownload(HttpCase):
    def test_download_routes_require_editor(self):
        editor = new_test_user(self.env, login='calendar_download_editor',
                               groups='int_kalender.int_kalender_group_editor')
        reader = new_test_user(self.env, login='calendar_download_reader', groups='base.group_user')
        image = base64.b64encode(sample_png())
        edition = self.env['int.kalender.year'].with_user(editor).create({
            'year': 2096, 'title': 'Gemeindekalender 2096', 'organization': 'Testgemeinde', 'cover_image': image,
        })
        edition.month_ids.write({'theme': 'Gebet', 'photo': image, 'background': image})
        json_url = edition.action_export_json()['url']
        zip_url = edition.action_export_zip()['url']

        self.assertIn(self.url_open(json_url, allow_redirects=False).status_code, (302, 303, 401))
        self.authenticate(reader.login, reader.login)
        self.assertIn(self.url_open(json_url).status_code, (403, 404))
        self.assertIn(self.url_open(zip_url).status_code, (403, 404))

        self.authenticate(editor.login, editor.login)
        response = self.url_open(json_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('odoo-export.json', response.headers['Content-Disposition'])
        payload = response.json()
        self.assertEqual(payload['schemaVersion'], 2)
        response = self.url_open(zip_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], 'application/zip')
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertEqual(json.loads(archive.read('src/data/odoo-export.json')), payload)

        self.assertEqual(edition.pdf_layout, 'classic')
        edition.pdf_layout = 'portrait'
        self.assertEqual(edition._astro_export()[0], payload)
        with patch.object(year_models, 'check_configuration', side_effect=PdfRenderError('Chromium fehlt')):
            with self.assertRaisesRegex(UserError, 'Chromium fehlt'):
                edition.action_export_pdf()
        with patch.object(year_models, 'check_configuration'):
            action = edition.action_export_pdf()
        self.assertEqual(action['tag'], 'int_kalender.pdf_download')
        pdf_url = action['params']['url']

        self.assertEqual(self.url_open(pdf_url, data={'token': 'dummy'}).status_code, 400)
        self.authenticate(reader.login, reader.login)
        csrf = self._csrf_token()
        self.assertIn(self.url_open(pdf_url, data={'csrf_token': csrf}).status_code, (403, 404))

        self.authenticate(editor.login, editor.login)
        csrf = self._csrf_token()
        with patch.object(download_controller, 'render_pdf', side_effect=PdfRenderError('Render fehlgeschlagen')):
            failure = self.url_open(pdf_url, data={'csrf_token': csrf})
        self.assertEqual(failure.status_code, 500)
        self.assertIn('Render fehlgeschlagen', failure.text)
        with patch.object(download_controller, 'render_pdf', return_value=b'%PDF-test') as renderer:
            pdf_response = self.url_open(pdf_url, data={'csrf_token': csrf})
        renderer.assert_called_once()
        passed_payload, images = renderer.call_args.args
        self.assertEqual(passed_payload, payload)
        self.assertEqual(renderer.call_args.kwargs, {'layout': 'portrait', 'soft_background': True})
        self.assertEqual(len(images), 25)
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response.headers['Content-Type'], 'application/pdf')
        self.assertIn('Gemeindekalender-2096.pdf', pdf_response.headers['Content-Disposition'])
        self.assertEqual(pdf_response.content, b'%PDF-test')

    def _csrf_token(self):
        page = self.url_open('/odoo').text
        return re.search(r'csrf_token:\s*"([^"]+)"', page).group(1)
