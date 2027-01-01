from calendar import monthrange
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date

from ..tools.int_kalender_astro import SCHEMA_VERSION, image_asset, text_lines, text_paragraphs
from ..tools.int_kalender_pdf import PdfRenderError, check_configuration

# the headings of the two text blocks of a monthly page; the printed calendar is in German, so they are content and not translated
DEFAULT_THANKSGIVING_HEADING = "Dank & Anbetung für"
DEFAULT_PRAYER_HEADING = "Gebet & Fürbitte um"

PDF_LAYOUTS = [
    ("classic", "Classic"),
    ("panorama", "Panorama"),
    ("week_grid", "Week Grid"),
    ("week_cards", "Week Cards"),
    ("magazine", "Photo Magazine"),
    ("event_index", "Event Index"),
    ("portrait", "Desk Calendar (Portrait)"),
    ("day_blocks", "Day Blocks"),
    ("day_rows", "Day Rows"),
]


class IntKalenderYear(models.Model):
    """Hold the calendar of one year, the edition, with its twelve monthly pages."""

    _name = "int.kalender.year"
    _description = "Calendar Edition"
    _order = "year desc, id desc"
    _rec_name = "title"

    year = fields.Integer("Calendar Year", required=True, default=lambda self: fields.Date.today().year)
    title = fields.Char(required=True)
    organization = fields.Char("Congregation", required=True)
    pdf_layout = fields.Selection(PDF_LAYOUTS, "PDF Layout", required=True, default="classic", help="Design of the monthly pages when this edition is exported as PDF.")
    soft_background = fields.Boolean(
        "Background from Month Photo", default=True,
        help="The day rows layout shows the blurred month photo behind a page that has no background of its own. Switch it off for white pages.",
    )
    cover_image = fields.Binary(attachment=True)
    cover_alt = fields.Char("Cover Alternative Text")
    cover_print_title = fields.Boolean("Print Title on Cover", default=True, help="Print the title and the congregation over the cover image. Switch it off for an image that already carries them.")
    birthday_age = fields.Selection(
        [("none", "Do Not Show"), ("all", "Everyone"), ("from_70", "From 70"), ("round", "Every Fifth Year from 50")],
        "Age at Birthdays", required=True, default="all",
        help="Which birthdays are printed with the age the person reaches in the year of the edition.",
    )
    thanksgiving_heading = fields.Char("Thanksgiving Heading", default=DEFAULT_THANKSGIVING_HEADING, help="Heading above the thanksgiving points of every monthly page.")
    prayer_heading = fields.Char("Prayer Heading", default=DEFAULT_PRAYER_HEADING, help="Heading above the prayer points of every monthly page.")
    month_ids = fields.One2many("int.kalender.month", "year_id", string="Months", copy=False)
    vacation_ids = fields.One2many("int.kalender.vacation", "year_id", string="School Holidays", copy=False)

    _unique_year = models.Constraint("UNIQUE(year)", "There is already an edition for this year.")
    _valid_year = models.Constraint("CHECK(year BETWEEN 1000 AND 9999)", "Please enter a four-digit year.")

    @api.onchange("year")
    def _onchange_year(self):
        if not self.year:
            return
        # a title of the kind the module proposes follows the year, a title the editor wrote stays
        proposal = self.env._("Parish Calendar %(year)s", year="\0")
        prefix, suffix = proposal.split("\0")
        title = self.title or ""
        proposed = title.startswith(prefix) and title.endswith(suffix) and title[len(prefix):len(title) - len(suffix)].isdigit()
        if not self._origin.id or proposed:
            self.title = self.env._("Parish Calendar %(year)s", year=self.year)

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            # the web client sends an empty list for the months of a new edition
            if not vals.get("month_ids"):
                vals["month_ids"] = [fields.Command.create({"month": month}) for month in range(1, 13)]
        # keep the originals for printing, the attachments are stored as uploaded
        editions = super(IntKalenderYear, self.with_context(image_no_postprocess=True)).create(vals_list)
        editions._sync_birthdays()
        return editions.with_env(self.env)

    def write(self, vals):
        moved = self.filtered(lambda edition: "year" in vals and edition.year != vals["year"])
        result = super(IntKalenderYear, self.with_context(image_no_postprocess=True)).write(vals)
        # the days of the entries belong to the year of the edition, so they move with it
        for entry in moved.month_ids.entry_ids.filtered(lambda entry: not entry.vacation_id):
            year, month = entry.month_id.year_id.year, entry.month_id.month
            moved_date = date(year, month, min(entry.date.day, monthrange(year, month)[1]))
            # both ends move in one write, so the end never lies before the first day
            entry.write({"date": moved_date, "date_end": moved_date + (entry.date_end - entry.date) if entry.date_end else False})
        # the school holidays keep their dates, their entries follow the new year
        moved.vacation_ids._sync_entry()
        return result

    @api.constrains("cover_image")
    def _check_cover_image(self):
        for edition in self.with_context(bin_size=False):
            if edition.cover_image:
                try:
                    image_asset(edition.cover_image, "cover", verify=True)
                except ValueError as error:
                    raise ValidationError(self.env._("Cover: please upload a readable JPEG, PNG or WebP of at most 16 MiB and 30 megapixels.")) from error

    def _check_export_ready(self):
        """Check that the edition is complete: cover, title, congregation and all twelve months with theme and photo."""
        self.ensure_one()
        self.check_access("read")
        edition = self.with_context(bin_size=True)
        if not (edition.cover_image and edition.title.strip() and edition.organization.strip()):
            raise UserError(self.env._("Fill in the title, the congregation and the cover image before the export."))
        if sorted(edition.month_ids.mapped("month")) != list(range(1, 13)):
            raise UserError(self.env._("The edition must have all twelve months for the export."))
        missing = [
            format_date(self.env, date(edition.year, month.month, 1), date_format="LLLL")
            for month in edition.month_ids.sorted("month")
            if not (month.theme and month.theme.strip() and month.photo)
        ]
        if missing:
            raise UserError(self.env._("Fill in the theme and the photo for: %(months)s.", months=", ".join(missing)))

    def _astro_export(self, include_images=False):
        """Return the data file of the export, schema version 2, and the images by their path in the Astro project."""
        self._check_export_ready()
        edition = self.with_context(bin_size=False)
        assets = {}
        root = f"bilder/{edition.year}"

        def asset_path(image, stem):
            path, image_bytes = image_asset(image, f"{root}/{stem}")
            if include_images:
                assets[path] = image_bytes
            return path

        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "year": edition.year,
            "cover": {
                "title": edition.title.strip(),
                "organization": edition.organization.strip(),
                "image": asset_path(edition.cover_image, "titelblatt"),
                "imageAlt": edition.cover_alt or "",
                "printTitle": edition.cover_print_title,
            },
            "labels": {
                "thanksgiving": (edition.thanksgiving_heading or "").strip() or DEFAULT_THANKSGIVING_HEADING,
                "prayers": (edition.prayer_heading or "").strip() or DEFAULT_PRAYER_HEADING,
            },
            "months": [],
        }
        for month in edition.month_ids.sorted("month"):
            first_day = date(edition.year, month.month, 1)
            last_day = date(edition.year, month.month, monthrange(edition.year, month.month)[1])
            prefix = f"{month.month:02}"
            payload["months"].append({
                "month": month.month,
                "theme": month.theme.strip(),
                "verse": {"lines": text_lines(month.verse_lines), "reference": month.verse_reference or ""},
                "motto": month.motto or "",
                "media": {
                    "background": asset_path(month.background, f"{prefix}-hintergrund") if month.background else "",
                    "photo": asset_path(month.photo, f"{prefix}-foto"),
                    "photoAlt": month.photo_alt or "",
                },
                "thanksgiving": text_paragraphs(month.thanksgiving),
                "prayers": text_paragraphs(month.prayers),
                # the school holidays are printed as a bar, so their entries stay out of the lines of the days
                "entries": [entry._astro_value() for entry in month.entry_ids.filtered(lambda entry: entry.publish and not entry.vacation_id)],
                # the whole period, also where it begins or ends in another month
                "vacations": [
                    {"name": vacation.name.strip(), "from": vacation.date_from.isoformat(), "to": vacation.date_to.isoformat()}
                    for vacation in edition.vacation_ids
                    if vacation.date_from <= last_day and vacation.date_to >= first_day
                ],
            })
        return payload, assets

    @api.model
    def _sync_upcoming_birthdays(self):
        """Follow a change of the members in the editions from this year on; past calendars stay as they were printed."""
        if self.env.context.get("int_kalender_no_sync"):
            return
        current = fields.Date.context_today(self).year
        # an edition of this year whose birthdays were all typed by hand is left as it is
        self.search([("year", ">=", current)]).filtered(
            lambda edition: edition.year > current or edition.month_ids.entry_ids.person_id
        )._sync_birthdays()

    def _sync_birthdays(self):
        """Bring the birthdays of the editions in line with the members; entries typed by hand stay."""
        Entry = self.env["int.kalender.entry"]
        persons = self.env["int.kalender.person"].search([("birthdate", "!=", False), ("calendar_birthday", "=", True)])
        for edition in self:
            months = {month.month: month for month in edition.month_ids}
            entries = Entry.search([("year_id", "=", edition.id), ("category", "=", "birthday")])
            linked = {entry.person_id: entry for entry in entries.filtered("person_id")}
            typed = {(entry.date, entry.name): entry for entry in entries if not entry.person_id}
            new_values, kept = [], Entry
            for person in persons:
                month = person.birthdate.month
                if month not in months:
                    continue
                # someone born on 29 February is listed on the 28th in the other years
                day = date(edition.year, month, min(person.birthdate.day, monthrange(edition.year, month)[1]))
                name = person._calendar_name()
                entry = linked.get(person) or typed.pop((day, name), Entry)
                if not entry:
                    new_values.append({"month_id": months[month].id, "date": day, "name": name, "category": "birthday", "column": "left", "person_id": person.id})
                    continue
                kept |= entry
                if (entry.date, entry.name, entry.person_id) != (day, name, person):
                    entry.write({"month_id": months[month].id, "date": day, "name": name, "person_id": person.id})
            (entries.filtered("person_id") - kept).unlink()
            Entry.create(new_values)

    def action_export_json(self):
        """Download the data file of the edition."""
        return self._export_action("json")

    def action_export_zip(self):
        """Download the data file together with the images, ready to unpack into an Astro project."""
        return self._export_action("zip")

    def action_export_pdf(self):
        """Check the edition and the PDF engine, then let the web client download the PDF."""
        self._check_export_ready()
        try:
            check_configuration()
        except PdfRenderError as error:
            raise UserError(str(error)) from error
        return {
            "type": "ir.actions.client",
            "tag": "int_kalender.pdf_download",
            "params": {"url": f"/int_kalender/{self.id}/pdf"},
        }

    def _export_action(self, extension):
        self._check_export_ready()
        return {"type": "ir.actions.act_url", "url": f"/int_kalender/{self.id}/{extension}", "target": "download"}
