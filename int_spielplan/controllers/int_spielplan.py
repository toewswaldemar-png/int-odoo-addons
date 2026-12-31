from urllib.parse import urlencode

from odoo import http
from odoo.exceptions import AccessError
from odoo.addons.bus.websocket import WebsocketConnectionHandler
from odoo.http import request
from odoo.modules import Manifest
from odoo.tools import file_open


class IntSpielplanApp(http.Controller):
    """Serve the schedule to the players, who have a personal link instead of an account."""

    def _player(self, token):
        # an empty token must never match a record
        if not token or not isinstance(token, str):
            return request.env["int.spielplan.player"]
        return request.env["int.spielplan.player"].sudo().search([("access_token", "=", token)], limit=1)

    @http.route("/spielplan/<string:token>", type="http", auth="public", methods=["GET"], readonly=True)
    def app_page(self, token):
        # an old link gets the page as well: the app then says in plain words that it no longer works
        return self._page(token, f"/spielplan/{token}", 200 if self._player(token) else 404)

    # without a key: the app of the editors, behind the Odoo login
    @http.route("/spielplan", type="http", auth="user", methods=["GET"], readonly=True)
    def app_admin_page(self):
        self._check_editor()
        return self._page("", "/spielplan", 200)

    def _page(self, token, path, status):
        query = urlencode({"app_id": "int_spielplan", "path": path, "app_name": "Spielplan"})
        html = request.env["ir.qweb"].sudo()._render("int_spielplan.app_page", {
            "token": token,
            "editor": not token and path == "/spielplan",
            # the server closes connections of a browser that names an outdated version of the protocol
            "bus_version": WebsocketConnectionHandler._VERSION,
            "manifest_url": f"/web/manifest.scoped_app_manifest?{query}",
            "version": Manifest.for_addon("int_spielplan")["version"],
        })
        return request.make_response(f"<!DOCTYPE html>\n{html}", status=status, headers=[
            ("Content-Type", "text/html; charset=utf-8"),
            # the address holds the key: keep it out of caches, search engines and referrers
            ("Cache-Control", "no-store"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Robots-Tag", "noindex"),
        ])

    @http.route("/int_spielplan/data", type="jsonrpc", auth="public")
    def app_data(self, token=None):
        player = self._player(token)
        return player._app_data() if player else False

    @http.route("/int_spielplan/subscribe", type="jsonrpc", auth="public")
    def app_subscribe(self, token=None, subscription=None):
        player = self._player(token)
        return player._subscribe(subscription) if player else False

    @http.route("/int_spielplan/unsubscribe", type="jsonrpc", auth="public")
    def app_unsubscribe(self, token=None, endpoint=None):
        player = self._player(token)
        if player:
            player._unsubscribe(endpoint)
        return bool(player)

    @http.route("/int_spielplan/decline", type="jsonrpc", auth="public")
    def app_decline(self, token=None, service_id=None, role_id=None, declined=True):
        player = self._player(token)
        if not player or not isinstance(service_id, int) or not isinstance(role_id, int):
            return False
        return player._set_declined(service_id, role_id, declined)

    def _check_editor(self):
        if not request.env.user.has_group("int_spielplan.int_spielplan_group_editor"):
            raise AccessError(request.env._("Only editors of the music schedule may change it."))

    # no sudo: the access rights of the logged in user decide
    @http.route("/int_spielplan/admin/data", type="jsonrpc", auth="user")
    def app_admin_data(self):
        self._check_editor()
        players = request.env["int.spielplan.player"].search([])
        return {
            "user": request.env.user.name,
            # who can be chosen; an archived player is only shown where already assigned
            "choices": players.ids,
            # per duty, who is offered for it; any other duty offers everybody
            "can": {
                request.env.ref(f"int_spielplan.int_spielplan_role_{role}").id: players.filtered(flag).ids
                for role, flag in (("piano", "is_pianist"), ("conductor", "is_song_leader"))
            },
            **request.env["int.spielplan.service"]._schedule_data(players),
        }

    @http.route("/int_spielplan/admin/assign", type="jsonrpc", auth="user")
    def app_admin_assign(self, service_id, role_id, player_id=False):
        self._check_editor()
        service = request.env["int.spielplan.service"].browse(int(service_id)).exists()
        role = request.env["int.spielplan.role"].browse(int(role_id)).exists()
        player = request.env["int.spielplan.player"].browse(int(player_id or 0)).exists()
        if not service or not role or (player_id and not player):
            return False
        service._set_player(role, player)
        return True

    # served from below /spielplan/, so that the worker may act for the app there
    @http.route("/spielplan/sw.js", type="http", auth="public", methods=["GET"], readonly=True)
    def app_service_worker(self):
        with file_open("int_spielplan/static/sw/sw.js") as script:
            return request.make_response(script.read(), headers=[
                ("Content-Type", "text/javascript; charset=utf-8"), ("Cache-Control", "no-cache"),
            ])
