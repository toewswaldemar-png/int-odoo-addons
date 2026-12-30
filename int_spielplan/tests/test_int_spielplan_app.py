import json
from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestIntSpielplanApp(HttpCase):
    def setUp(self):
        super().setUp()
        person = self.env["int.kalender.person"].create(
            {"first_name": "Anna", "last_name": "Muster", "phone": "000 123", "birthdate": "1990-05-04"},
        )
        self.anna = self.env["int.spielplan.player"].create({"person_id": person.id})
        self.ben = self.env["int.spielplan.player"].create({"name": "Ben"})
        piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        today = fields.Date.today()
        self.service, self.old = self.env["int.spielplan.service"].create([
            {
                "date": today + timedelta(days=days), "name": name, "role_ids": [Command.set(piano.ids)],
                "assignment_ids": [Command.create({"role_id": piano.id, "player_id": self.ben.id})],
            }
            for days, name in ((3, "Gebetszeit"), (-40, "Vorbei"))
        ])

    def _data(self, token):
        response = self.url_open(
            "/int_spielplan/data",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {"token": token}}),
            headers={"Content-Type": "application/json"},
        )
        return response.json()["result"]

    def test_each_player_gets_an_own_key(self):
        self.assertTrue(self.anna.access_token)
        self.assertNotEqual(self.anna.access_token, self.ben.access_token)
        self.assertTrue(self.anna.access_url.endswith(f"/spielplan/{self.anna.access_token}"))

    def test_data_holds_names_dates_and_roles_only(self):
        data = self._data(self.anna.access_token)
        self.assertEqual(data["me"], self.anna.id)
        self.assertEqual([s["name"] for s in data["services"]], ["Gebetszeit"])
        self.assertEqual({p["name"] for p in data["players"]}, {"Anna M.", "Ben"})
        self.assertEqual({key for p in data["players"] for key in p}, {"id", "name", "color"})
        text = json.dumps(data)
        for secret in ("000 123", "1990", "Muster", self.ben.access_token):
            self.assertNotIn(secret, text)

    def test_wrong_keys_get_nothing(self):
        for token in (None, "", False, "wrong", 1, [self.anna.access_token]):
            self.assertFalse(self._data(token), token)
        self.assertEqual(self.url_open("/spielplan/wrong").status_code, 404)

    def test_page_with_its_files(self):
        response = self.url_open(f"/spielplan/{self.anna.access_token}")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.text.startswith("<!DOCTYPE html>"))
        self.assertIn(f'data-token="{self.anna.access_token}"', response.text)
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        for path in ("app/spielplan.js", "app/spielplan.css", "description/icon.png", "description/icon.svg"):
            self.assertEqual(self.url_open(f"/int_spielplan/static/{path}").status_code, 200, path)
        manifest = response.text.split('rel="manifest" href="')[1].split('"')[0].replace("&amp;", "&")
        values = self.url_open(manifest).json()
        self.assertEqual((values["name"], values["start_url"]), ("Spielplan", f"/spielplan/{self.anna.access_token}"))

    def test_new_link_and_archived_player(self):
        old = self.anna.access_token
        self.anna.action_new_link()
        self.assertNotEqual(self.anna.access_token, old)
        self.assertFalse(self._data(old))
        self.assertTrue(self._data(self.anna.access_token))
        self.anna.active = False
        self.assertFalse(self._data(self.anna.access_token))

    def test_editor_can_renew_a_link(self):
        editor = new_test_user(self.env, login="link_editor", groups="int_spielplan.int_spielplan_group_editor")
        old = self.ben.access_token
        self.ben.with_user(editor).action_new_link()
        self.assertNotEqual(self.ben.access_token, old)

    def test_service_worker(self):
        response = self.url_open("/spielplan/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/javascript"))
        self.assertIn('addEventListener("push"', response.text)
