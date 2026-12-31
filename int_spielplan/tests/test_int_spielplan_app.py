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

    def _call(self, url, **params):
        response = self.url_open(
            url, data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
            headers={"Content-Type": "application/json"},
        )
        return response.json()

    def test_the_editors_app_needs_an_editor(self):
        new_test_user(self.env, login="plain_user", password="plain_user_pw", groups="base.group_user")
        piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        assign = {"service_id": self.service.id, "role_id": piano.id, "player_id": self.anna.id}
        # without a login
        self.assertIn("/web/login", self.url_open("/spielplan").url)
        self.assertIn("error", self._call("/int_spielplan/admin/data"))
        self.assertIn("error", self._call("/int_spielplan/admin/assign", **assign))
        # logged in, but not an editor
        self.authenticate("plain_user", "plain_user_pw")
        self.assertEqual(self.url_open("/spielplan").status_code, 403)
        self.assertIn("error", self._call("/int_spielplan/admin/data"))
        self.assertIn("error", self._call("/int_spielplan/admin/assign", **assign))
        self.assertEqual(self.service.assignment_ids.player_id, self.ben)

    def test_an_editor_assigns_in_the_app(self):
        new_test_user(self.env, login="app_editor", password="app_editor_pw", groups="int_spielplan.int_spielplan_group_editor")
        self.authenticate("app_editor", "app_editor_pw")
        piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        page = self.url_open("/spielplan")
        self.assertEqual(page.status_code, 200)
        self.assertIn('data-editor="1"', page.text)
        data = self._call("/int_spielplan/admin/data")["result"]
        self.assertLessEqual(set((self.anna | self.ben).ids), set(data["choices"]))
        self.assertNotIn(self.anna.access_token, json.dumps(data))

        def assign(player_id):
            result = self._call("/int_spielplan/admin/assign", service_id=self.service.id, role_id=piano.id, player_id=player_id)
            self.env.invalidate_all()
            return result["result"]

        self.assertTrue(assign(self.anna.id))
        self.assertEqual(self.service.assignment_ids.player_id, self.anna)
        self.assertTrue(assign(False))
        self.assertFalse(self.service.assignment_ids)
        # who cannot come stays noted, and can be chosen again
        self.assertTrue(assign(self.anna.id))
        self.service.assignment_ids.declined = True
        self.assertTrue(assign(self.ben.id))
        self.assertEqual(self.service.assignment_ids.filtered("declined").player_id, self.anna)
        self.assertTrue(assign(self.anna.id))
        self.assertEqual(self.service.assignment_ids.player_id, self.anna)
        self.assertFalse(self.service.assignment_ids.declined)
        self.assertFalse(assign(999999))

    def _decline(self, token, declined=True, service=None):
        piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        result = self._call(
            "/int_spielplan/decline", token=token, service_id=(service or self.service).id, role_id=piano.id, declined=declined,
        )
        self.env.invalidate_all()
        return result["result"]

    def _notices(self):
        return self.env["mail.message"].search([("model", "=", "int.spielplan.service"), ("res_id", "=", self.service.id), ("message_type", "=", "user_notification")])

    def test_a_player_cancels_and_takes_it_up_again(self):
        editor = new_test_user(self.env, login="told_editor", groups="int_spielplan.int_spielplan_group_editor")
        self.assertTrue(self._decline(self.ben.access_token))
        self.assertTrue(self.service.assignment_ids.declined)
        self.assertTrue(self.service.is_open)
        self.assertIn(editor.partner_id, self._notices().partner_ids)
        self.assertIn("Ben kann nicht", self._notices().subject)
        # a second tap changes nothing and tells nobody again
        self.assertTrue(self._decline(self.ben.access_token))
        self.assertEqual(len(self._notices()), 1)
        self.assertTrue(self._decline(self.ben.access_token, declined=False))
        self.assertFalse(self.service.assignment_ids.declined)
        self.assertEqual(len(self._notices()), 2)

    def test_only_the_own_coming_duty_can_be_cancelled(self):
        self.assertFalse(self._decline(self.anna.access_token))
        self.assertFalse(self._decline("wrong"))
        self.assertFalse(self._decline(self.ben.access_token, service=self.old))
        self.assertFalse(self._decline(self.ben.access_token, declined="yes"))
        self.assertFalse(self.service.assignment_ids.declined)

    def test_no_way_back_once_somebody_else_took_over(self):
        self.assertTrue(self._decline(self.ben.access_token))
        self.service._set_player(self.env.ref("int_spielplan.int_spielplan_role_piano"), self.anna)
        self.assertFalse(self._decline(self.ben.access_token, declined=False))
        self.assertEqual(self.service.assignment_ids.filtered("declined").player_id, self.ben)

    def test_the_own_cancellation_is_not_news_to_the_player(self):
        self.ben.told = self.ben._duties()
        self._decline(self.ben.access_token)
        self.assertEqual(self.ben.told or {}, self.ben._duties())
        self._decline(self.ben.access_token, declined=False)
        self.assertEqual(self.ben.told or {}, self.ben._duties())
