from urllib.parse import urlencode

from odoo import http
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
        status = 200 if self._player(token) else 404
        query = urlencode({"app_id": "int_spielplan", "path": f"/spielplan/{token}", "app_name": "Spielplan"})
        html = request.env["ir.qweb"].sudo()._render("int_spielplan.app_page", {
            "token": token,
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

    # served from below /spielplan/, so that the worker may act for the app there
    @http.route("/spielplan/sw.js", type="http", auth="public", methods=["GET"], readonly=True)
    def app_service_worker(self):
        with file_open("int_spielplan/static/sw/sw.js") as script:
            return request.make_response(script.read(), headers=[
                ("Content-Type", "text/javascript; charset=utf-8"), ("Cache-Control", "no-cache"),
            ])
