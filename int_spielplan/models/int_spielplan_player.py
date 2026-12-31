import json
import logging
import secrets
from datetime import timedelta
from urllib.parse import quote

from markupsafe import Markup
from requests import Session

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date

from ..tools.int_spielplan_push import SubscriptionGone, is_push_endpoint, send_push

_logger = logging.getLogger(__name__)

# wait until the schedule has been left alone for a moment, so a player gets one message, not one per click
QUIET = timedelta(minutes=5)
REMINDER_HOUR = 17
MAX_DEVICES = 5
MAX_LINES = 4
# the app is German only
APP_LANG = "de_DE"
CHANGED = "int_spielplan/changed"
EDITORS = "int_spielplan"


class IntSpielplanPlayer(models.Model):
    """Hold a person who can be assigned: a member of the congregation or a guest."""

    _name = "int.spielplan.player"
    _description = "Player"
    _inherit = ["bus.listener.mixin"]
    _order = "name, id"

    person_id = fields.Many2one("int.kalender.person", "Member", index="btree_not_null", ondelete="set null", help="Leave empty for a guest.")
    name = fields.Char(required=True, compute="_compute_name", store=True, readonly=False, precompute=True)
    color = fields.Integer()
    active = fields.Boolean(default=True)
    # who is offered for which duty; a new player, and on the update every existing one, gets both
    is_pianist = fields.Boolean("Piano", default=True)
    is_song_leader = fields.Boolean("Song Leader", default=True)
    # computed, not a default: a default would give all existing players the same key on an update
    access_token = fields.Char(compute="_compute_access_token", store=True, precompute=True, copy=False)
    access_url = fields.Char("Personal Link", compute="_compute_access_url")

    device_ids = fields.One2many("int.spielplan.device", "player_id", "Phones")
    has_reminders = fields.Boolean("Reminders On", compute="_compute_has_reminders")
    # the duties the player was last told about, to report what changed since then
    told = fields.Json(copy=False)
    changed_on = fields.Datetime(copy=False)

    _person_unique = models.Constraint("UNIQUE(person_id)", "This member is already a player.")
    _token_unique = models.Constraint("UNIQUE(access_token)", "This key is already in use.")

    @api.depends("person_id.first_name", "person_id.last_name", "person_id.calendar_name")
    def _compute_name(self):
        for player in self:
            # a guest, and a player whose member is deleted, keeps the name
            player.name = player.person_id._calendar_name() if player.person_id else player.name

    @api.depends("person_id")
    def _compute_access_token(self):
        for player in self:
            player.access_token = player.access_token or secrets.token_urlsafe(24)

    @api.depends("access_token")
    def _compute_access_url(self):
        for player in self:
            player.access_url = f"{player.get_base_url()}/spielplan/{player.access_token}" if player.access_token else False

    @api.depends("device_ids")
    def _compute_has_reminders(self):
        for player in self:
            player.has_reminders = bool(player.device_ids)

    @api.model_create_multi
    def create(self, vals_list):
        players = super().create(vals_list)
        self._bus_changed()
        return players

    def write(self, vals):
        # before the change, so the app of a player who gets archived still hears of it
        if {"name", "color", "active", "access_token"} & vals.keys():
            self._bus_changed()
        result = super().write(vals)
        if "active" in vals and not vals["active"]:
            self.sudo().device_ids.unlink()
        return result

    def action_new_link(self):
        """Give the player a new key; the old link stops working."""
        for player in self:
            player.access_token = secrets.token_urlsafe(24)
        # whoever holds the old link must not get messages any more
        self.sudo().device_ids.unlink()

    def action_send_link(self):
        """Open WhatsApp with the personal link in a message; the editor picks the chat and sends it."""
        self.ensure_one()
        self.check_access("write")
        text = f"Hallo {self.name}, hier ist dein persönlicher Link zum Spielplan: {self.access_url}\nBitte nicht weitergeben."
        return {"type": "ir.actions.act_url", "url": f"https://wa.me/?text={quote(text)}", "target": "new"}

    def action_test_message(self):
        self.ensure_one()
        self.check_access("write")
        if not self.sudo().device_ids:
            raise UserError(self.env._("This player has not switched reminders on."))
        if not self._push("Testnachricht vom Spielplan."):
            raise UserError(self.env._("The message could not be sent. The server log names the reason."))

    def _app_data(self):
        """Return what the app of this player shows: names, dates and roles, nothing else about a person.

        Called with elevated rights for a visitor without an account, so every value is picked by name.
        """
        self.ensure_one()
        return {
            "me": self.id,
            "push_key": self.env["mail.push.device"].sudo().get_web_push_vapid_public_key(),
            **self.env["int.spielplan.service"]._schedule_data(self),
        }

    @api.model
    def _bus_changed(self):
        """Send one message per open app and transaction, however many records change."""
        told = self.env.cr.precommit.data.setdefault("int_spielplan.told", set())
        for player in self.sudo().with_context(active_test=True).search([("id", "not in", list(told))]):
            player._bus_send(CHANGED, {})
            told.add(player.id)
        # the editors, who use the app with their Odoo account; 0 is the id of no player
        if 0 not in told:
            self.env.ref("int_spielplan.int_spielplan_group_editor")._bus_send(CHANGED, {}, subchannel=EDITORS)
            told.add(0)

    def _mark_changed(self):
        if self:
            self.sudo().write({"changed_on": fields.Datetime.now()})
            self.env.ref("int_spielplan.int_spielplan_cron_notify").sudo()._trigger(fields.Datetime.now() + QUIET)

    def _local_now(self):
        tz = self.env.ref("base.user_admin").sudo().tz or "Europe/Berlin"
        return fields.Datetime.context_timestamp(self.with_context(tz=tz), fields.Datetime.now())

    def _duty_text(self, assignment):
        service = assignment.service_id
        day = format_date(self.env, service.date, date_format="EEE dd.MM.", lang_code=APP_LANG)
        return f"{day} {service._time_label()} Uhr {service.name} · {assignment.role_id.name}"

    def _duties(self):
        """Return the coming duties of the player as they can be stored and compared."""
        self.ensure_one()
        assignments = self.env["int.spielplan.assignment"].search([
            ("player_id", "=", self.id), ("declined", "=", False),
            ("service_id.date", ">=", self._local_now().date()),
        ])
        return {
            f"{a.service_id.id}:{a.role_id.id}": {"date": a.service_id.date.isoformat(), "text": self._duty_text(a)}
            for a in assignments.sorted(lambda a: (a.service_id.date, a.service_id.time, a.role_id.sequence))
        }

    def _set_declined(self, service_id, role_id, declined):
        """Note that the player cannot come to a coming service, or can after all, and tell the editors.

        Called with elevated rights for a visitor who holds the link, so only an own assignment is touched.
        """
        self.ensure_one()
        assignment = self.env["int.spielplan.assignment"].search([
            ("player_id", "=", self.id), ("service_id", "=", service_id), ("role_id", "=", role_id),
            ("service_id.date", ">=", self._local_now().date()),
        ], limit=1)
        if not assignment or not isinstance(declined, bool):
            return False
        if assignment.declined == declined:
            return True
        service = assignment.service_id
        # somebody else has taken over in the meantime
        if not declined and service.assignment_ids.filtered(lambda a: a.role_id == assignment.role_id and a != assignment and not a.declined):
            return False
        assignment.declined = declined
        # the player did this, so it is no news to them
        key, told = f"{service.id}:{assignment.role_id.id}", dict(self.told or {})
        if declined:
            told.pop(key, None)
        else:
            told[key] = {"date": service.date.isoformat(), "text": self._duty_text(assignment)}
        self.told = told
        self._tell_editors(service, f"{self.name} {'kann nicht' if declined else 'kann doch'}: {self._duty_text(assignment)}")
        return True

    def _tell_editors(self, service, text):
        """Notify the editors the way each of them has chosen in Odoo: in the inbox or by email."""
        editors = self.env.ref("int_spielplan.int_spielplan_group_editor").sudo().user_ids
        if editors:
            self.env["mail.thread"].sudo().message_notify(
                partner_ids=editors.partner_id.ids, author_id=self.env.ref("base.partner_root").id,
                subject=f"Spielplan: {text}", body=Markup("<p>%s</p>") % text,
                model=service._name, res_id=service.id,
            )

    def _push(self, body):
        """Send a message to all phones of the player and return whether one of them took it."""
        self.ensure_one()
        config = self.env["ir.config_parameter"].sudo()
        public_key = self.env["mail.push.device"].sudo().get_web_push_vapid_public_key()
        private_key = config.get_param("mail.web_push_vapid_private_key")
        base_url = self.get_base_url()
        # push services want to know whom to contact; Apple accepts an https or mailto address only
        contact = base_url if base_url.startswith("https://") else f"mailto:{self.env.company.email or 'admin@example.com'}"
        payload = json.dumps({"title": "Spielplan", "body": body, "url": f"/spielplan/{self.access_token}"})
        session, sent = Session(), False
        for device in self.sudo().device_ids:
            try:
                send_push(session, device.endpoint, device.keys, payload, private_key, public_key, contact)
                sent = True
            except SubscriptionGone:
                device.unlink()
            except Exception:  # noqa: BLE001 - one phone must not stop the messages to the others
                _logger.warning("Could not send to a phone of player %s", self.id, exc_info=True)
        return sent

    def _notify_changes(self):
        self.ensure_one()
        now, told, today = self._duties(), self.told or {}, self._local_now().date().isoformat()
        new = [duty["text"] for key, duty in now.items() if told.get(key, {}).get("text") != duty["text"]]
        gone = [duty["text"] for key, duty in told.items() if key not in now and duty["date"] >= today]
        lines = [f"Neu: {text}" for text in new] + [f"Nicht mehr: {text}" for text in gone]
        if len(lines) > MAX_LINES:
            lines = lines[:MAX_LINES] + [f"und {len(lines) - MAX_LINES} weitere Änderungen"]
        # without a change there is nothing to send, only past duties to forget
        if not lines or self._push("\n".join(lines)):
            self.sudo().write({"told": now, "changed_on": False})

    def _remind(self):
        self.ensure_one()
        now = self._local_now()
        if now.hour < REMINDER_HOUR:
            return
        tomorrow = now.date() + timedelta(days=1)
        due = self.env["int.spielplan.assignment"].search([
            ("player_id", "=", self.id), ("declined", "=", False), ("service_id.date", "=", tomorrow),
        ]).filtered(lambda a: a.reminded_for != tomorrow)
        if due:
            texts = [self._duty_text(a) for a in due.sorted(lambda a: (a.service_id.time, a.role_id.sequence))]
            if self._push("\n".join(f"Morgen: {text}" for text in texts)):
                due.sudo().write({"reminded_for": tomorrow})

    @api.model
    def _cron_notify(self):
        players = self.search([("device_ids", "!=", False)])
        Cron = self.env["ir.cron"]
        Cron._commit_progress(remaining=len(players))
        for player in players:
            if not player.changed_on or player.changed_on <= fields.Datetime.now() - QUIET:
                player._notify_changes()
            player._remind()
            # save after each player: a later error must not send these messages a second time
            if not Cron._commit_progress(1):
                break

    def _subscribe(self, subscription):
        """Register the phone of a visitor who holds the link of this player."""
        self.ensure_one()
        endpoint = subscription.get("endpoint") if isinstance(subscription, dict) else None
        keys = subscription.get("keys") if endpoint else None
        if not is_push_endpoint(endpoint) or not isinstance(keys, dict):
            return False
        if not all(isinstance(keys.get(name), str) and len(keys[name]) < 200 for name in ("p256dh", "auth")):
            return False
        values = {"player_id": self.id, "keys": json.dumps({name: keys[name] for name in ("p256dh", "auth")})}
        Device = self.env["int.spielplan.device"].sudo()
        device = Device.search([("endpoint", "=", endpoint)])
        if device.player_id == self:
            device.keys = values["keys"]
            return True
        # what is planned already is not news to a player who just switched the reminders on
        if not self.device_ids:
            self.told = self._duties()
        if device:
            device.write(values)
        else:
            self.device_ids[:max(len(self.device_ids) - MAX_DEVICES + 1, 0)].unlink()
            Device.create({**values, "endpoint": endpoint})
        self._push("Erinnerungen sind eingeschaltet.")
        return True

    def _unsubscribe(self, endpoint):
        self.ensure_one()
        self.device_ids.filtered(lambda d: d.endpoint == endpoint).unlink()
