import json
from unittest.mock import MagicMock, patch

from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestIntSpielplanBus(TransactionCase):
    def setUp(self):
        super().setUp()
        self.anna = self.env["int.spielplan.player"].create({"name": "Anna"})
        self.piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        self.service = self.env["int.spielplan.service"].create({"date": "2027-01-15", "name": "Gebetszeit"})
        self._reset()

    def _reset(self):
        self.env.cr.precommit.run()
        self.env["bus.bus"].search([]).unlink()

    def _messages(self):
        self.env.cr.precommit.run()
        rows = self.env["bus.bus"].search([])
        found = [(json.loads(r.channel), json.loads(r.message)) for r in rows]
        return [(channel, message) for channel, message in found if message["type"] == "int_spielplan/changed"]

    def _of_anna(self):
        return [m for channel, m in self._messages() if channel[1:] == ["int.spielplan.player", self.anna.id]]

    def test_one_message_without_content_per_change(self):
        self.service.assignment_ids = [Command.create({"role_id": self.piano.id, "player_id": self.anna.id})]
        self.service.name = "Gebet"
        self.assertEqual(self._of_anna(), [{"type": "int_spielplan/changed", "payload": {}}])

    def test_changes_that_are_shown_are_told(self):
        self.service.assignment_ids = [Command.create({"role_id": self.piano.id, "player_id": self.anna.id})]
        for change in (
            lambda: self.service.assignment_ids.write({"declined": True}),
            lambda: self.service.assignment_ids.unlink(),
            lambda: self.anna.write({"color": 3}),
            lambda: self.anna.action_new_link(),
            lambda: self.service.unlink(),
        ):
            self._reset()
            change()
            self.assertEqual(len(self._of_anna()), 1)

    def test_push_keys_exist_from_the_start(self):
        config = self.env["ir.config_parameter"].sudo()
        self.assertTrue(config.get_str("mail.web_push_vapid_public_key"))

    def test_bookkeeping_is_not_told(self):
        self.anna.write({"changed_on": "2027-01-01 10:00:00"})
        self.assertEqual(self._messages(), [])

    def test_channel_only_with_a_valid_key(self):
        # as for a visitor without a login
        anonymous = patch("odoo.addons.bus.models.ir_websocket.wsrequest", MagicMock(session=MagicMock(uid=None)))
        anonymous.start()
        self.addCleanup(anonymous.stop)
        build = self.env["ir.websocket"]._build_bus_channel_list

        def players(channels):
            # channels mix records, tuples and texts; Odoo 20 warns when a record is compared with another type
            return [c for c in channels if getattr(c, "_name", "") == "int.spielplan.player"]

        channels = build([f"int_spielplan:{self.anna.access_token}"])
        self.assertIn(self.anna, players(channels))
        for wrong in ("int_spielplan:wrong", "int_spielplan:", "int_spielplan:False"):
            channels = build([wrong])
            self.assertNotIn(wrong, [c for c in channels if isinstance(c, str)])
            self.assertFalse(players(channels), wrong)
        self.anna.active = False
        self.assertNotIn(self.anna, players(build([f"int_spielplan:{self.anna.access_token}"])))

    def test_editors_hear_of_changes(self):
        self.service.name = "Gebet"
        group = self.env.ref("int_spielplan.int_spielplan_group_editor")
        channels = [channel for channel, message in self._messages()]
        self.assertEqual([c[1:] for c in channels if "res.groups" in c], [["res.groups", group.id, "int_spielplan"]])

    def test_only_an_editor_gets_the_channel_of_the_editors(self):
        group = self.env.ref("int_spielplan.int_spielplan_group_editor")
        editor = new_test_user(self.env, login="bus_editor", groups="int_spielplan.int_spielplan_group_editor")
        other = new_test_user(self.env, login="bus_other", groups="base.group_user")
        for user, expected in ((editor, True), (other, False)):
            with patch("odoo.addons.bus.models.ir_websocket.wsrequest", MagicMock(session=MagicMock(uid=user.id))):
                channels = self.env["ir.websocket"].with_user(user)._build_bus_channel_list(["int_spielplan:editor"])
            has_channel = any(c == (group, "int_spielplan") for c in channels if isinstance(c, tuple))
            self.assertEqual(has_channel, expected, user.login)
