import base64
import json
import os
from datetime import datetime, timedelta
from unittest.mock import MagicMock, call, patch

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import int_spielplan_player as notify
from ..tools.int_spielplan_push import is_push_endpoint


def b64(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def subscription(name="one"):
    key = ec.generate_private_key(ec.SECP256R1()).public_key()
    return {
        "endpoint": f"https://fcm.googleapis.com/fcm/send/{name}",
        "keys": {"p256dh": b64(key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)), "auth": b64(os.urandom(16))},
    }


@tagged("post_install", "-at_install")
class TestIntSpielplanNotify(TransactionCase):
    def setUp(self):
        super().setUp()
        # a Wednesday, 10:00 in Germany
        self.clock = freeze_time("2027-01-06 09:00:00")
        self.time = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.piano = self.env.ref("int_spielplan.int_spielplan_role_piano")
        self.anna = self.env["int.spielplan.player"].create({"name": "Anna"})
        self.messages = []
        self.status = 201
        patcher = patch.object(notify, "send_push", side_effect=self._send)
        patcher.start()
        self.addCleanup(patcher.stop)
        # a test must not commit; the run of the scheduled action is checked by its calls
        saver = patch.object(self.env.registry["ir.cron"], "_commit_progress", return_value=float("inf"))
        self.commit_progress = saver.start()
        self.addCleanup(saver.stop)

    def _send(self, session, endpoint, keys, payload, *args):
        if self.status == 410:
            raise notify.SubscriptionGone()
        if self.status != 201:
            raise ConnectionError()
        self.messages.append(json.loads(payload)["body"])

    def _service(self, day, **values):
        return self.env["int.spielplan.service"].create({
            "date": day, "name": "Gebetszeit",
            "assignment_ids": [Command.create({"role_id": self.piano.id, "player_id": self.anna.id})],
            **values,
        })

    def _run(self, minutes=6):
        self.messages.clear()
        self.time.tick(timedelta(minutes=minutes))
        self.env["int.spielplan.player"]._cron_notify()
        return self.messages

    def test_progress_is_saved_after_each_player(self):
        ben = self.env["int.spielplan.player"].create({"name": "Ben"})
        self.anna._subscribe(subscription("anna"))
        ben._subscribe(subscription("ben"))
        self._run()
        self.assertEqual(self.commit_progress.call_args_list, [call(remaining=2), call(1), call(1)])

    def test_switching_on_does_not_report_what_is_planned(self):
        self._service("2027-01-15")
        self.assertTrue(self.anna._subscribe(subscription()))
        self.assertEqual(self.messages, ["Erinnerungen sind eingeschaltet."])
        self.assertEqual(self._run(), [])

    def test_new_and_removed_duties_in_one_message_after_a_quiet_moment(self):
        self.anna._subscribe(subscription())
        first = self._service("2027-01-15")
        self._service("2027-01-22")
        self.assertEqual(self._run(minutes=2), [], "still being planned")
        message = self._run()
        self.assertEqual(len(message), 1)
        self.assertEqual(message[0].count("Neu: "), 2)
        self.assertIn("15.01. 10:00 Uhr Gebetszeit · Klavier", message[0])
        self.assertEqual(self._run(), [], "nothing is reported twice")
        first.unlink()
        self.assertEqual(self._run()[0].count("Nicht mehr: "), 1)

    def test_taken_back_before_sending_is_no_news(self):
        self.anna._subscribe(subscription())
        self._service("2027-01-15").assignment_ids.unlink()
        self.assertEqual(self._run(), [])

    def test_moved_service_and_declining_are_reported(self):
        service = self._service("2027-01-15")
        self.anna._subscribe(subscription())
        service.date = "2027-01-16"
        self.assertIn("Neu: ", self._run()[0])
        service.assignment_ids.declined = True
        self.assertIn("Nicht mehr: ", self._run()[0])

    def test_failed_message_is_tried_again(self):
        self.anna._subscribe(subscription())
        self._service("2027-01-15")
        self.status = 500
        self.assertEqual(self._run(), [])
        self.status = 201
        self.assertEqual(len(self._run()), 1)

    def test_reminder_on_the_evening_before_only_once(self):
        self._service("2027-01-07", time=10.0)
        self.anna._subscribe(subscription())
        self.assertEqual(self._run(), [], "not before the evening")
        self.time.move_to("2027-01-06 16:30:00")
        self.assertIn("Morgen: ", self._run()[0])
        self.assertEqual(self._run(), [])

    def test_gone_phone_is_forgotten(self):
        self.anna._subscribe(subscription())
        self._service("2027-01-15")
        self.status = 410
        self._run()
        self.assertFalse(self.anna.device_ids)

    def test_only_addresses_of_push_services(self):
        for endpoint in (
            "http://fcm.googleapis.com/x", "https://example.com/x", "https://192.168.1.1/x",
            "https://fcm.googleapis.com.example.com/x", "https://user@fcm.googleapis.com/x", None,
        ):
            self.assertFalse(is_push_endpoint(endpoint), endpoint)
            self.assertFalse(self.anna._subscribe({**subscription(), "endpoint": endpoint}))
        self.assertTrue(is_push_endpoint("https://web.push.apple.com/abc"))
        self.assertFalse(self.anna.device_ids)

    def test_phones_end_with_the_link(self):
        for number in range(7):
            self.anna._subscribe(subscription(str(number)))
        self.assertEqual(len(self.anna.device_ids), 5)
        self.anna.action_new_link()
        self.assertFalse(self.anna.device_ids)
        self.anna._subscribe(subscription())
        self.anna.active = False
        self.assertFalse(self.anna.device_ids)

    def test_editor_sends_a_test_message_but_reads_phones_only(self):
        editor = new_test_user(self.env, login="push_editor", groups="int_spielplan.int_spielplan_group_editor")
        anna = self.anna.with_user(editor)
        with self.assertRaises(UserError):
            anna.action_test_message()
        self.anna._subscribe(subscription())
        anna.action_test_message()
        self.assertEqual(self.messages[-1], "Testnachricht vom Spielplan.")
        with self.assertRaises(AccessError):
            anna.device_ids.unlink()


@tagged("post_install", "-at_install")
class TestIntSpielplanPush(TransactionCase):
    def test_message_is_encrypted_and_kept_for_a_day(self):
        player = self.env["int.spielplan.player"].create({"name": "Anna"})
        response = MagicMock(status_code=201)
        with patch.object(notify.Session, "post", return_value=response) as post:
            self.assertTrue(player._subscribe(subscription()))
        headers, data = post.call_args.kwargs["headers"], post.call_args.kwargs["data"]
        self.assertEqual(headers["TTL"], "86400")
        self.assertTrue(headers["Authorization"].startswith("vapid t="))
        self.assertNotIn(b"Erinnerungen", data)
