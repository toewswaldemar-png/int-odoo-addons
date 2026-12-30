import json

from odoo import http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request
from odoo.tools import html_escape

from ..tools.int_kalender_astro import astro_zip, json_bytes
from ..tools.int_kalender_directory import render_directory_pdf
from ..tools.int_kalender_pdf import PdfRenderError, render_pdf


class IntKalenderDownload(http.Controller):
    @http.route("/int_kalender/members/pdf", type="http", auth="user", methods=["POST"])
    def download_directory(self, **_form):
        persons = request.env["int.kalender.person"]
        persons.check_access("read")
        try:
            body = render_directory_pdf(persons._directory_html())
        except (UserError, PdfRenderError) as error:
            return self._error_response(error)
        return self._attachment_response(body, "Mitglieder.pdf", "application/pdf")

    @http.route("/int_kalender/<int:edition_id>/pdf", type="http", auth="user", methods=["POST"])
    def download_pdf(self, edition_id, **_form):
        edition = request.env["int.kalender.year"].browse(edition_id)
        edition.check_access("read")
        if not edition.exists():
            return request.not_found()
        try:
            payload, assets = edition._astro_export(include_images=True)
            body = render_pdf(payload, assets, layout=edition.pdf_layout, soft_background=edition.soft_background)
        except (UserError, PdfRenderError) as error:
            return self._error_response(error)
        return self._attachment_response(body, f"Gemeindekalender-{edition.year}.pdf", "application/pdf")

    @http.route("/int_kalender/<int:edition_id>/<string:extension>", type="http", auth="user", methods=["GET"])
    def download(self, edition_id, extension):
        if extension not in ("json", "zip"):
            return request.not_found()
        edition = request.env["int.kalender.year"].browse(edition_id)
        edition.check_access("read")
        if not edition.exists():
            return request.not_found()
        payload, assets = edition._astro_export(include_images=(extension == "zip"))
        if extension == "zip":
            body, name, mime = astro_zip(payload, assets), f"astro-kalender-{edition.year}.zip", "application/zip"
        else:
            body, name, mime = json_bytes(payload), "odoo-export.json", "application/json; charset=utf-8"
        return self._attachment_response(body, name, mime)

    @staticmethod
    def _error_response(error):
        # the download client of the web client expects the envelope of report_download
        error = error if isinstance(error, UserError) else UserError(str(error))
        data = {"code": 0, "message": "Odoo Server Error", "data": http.serialize_exception(error)}
        return request.make_response(html_escape(json.dumps(data)), status=500, headers=[
            ("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "private, no-store"),
        ])

    @staticmethod
    def _attachment_response(body, name, mime):
        return request.make_response(body, headers=[
            ("Content-Type", mime),
            ("Content-Disposition", content_disposition(name)),
            ("Cache-Control", "private, no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ])
