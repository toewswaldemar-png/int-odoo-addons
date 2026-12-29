"""Import a trusted Astro project into a new edition, or into the edition of that year that has no months yet.

Run it in the shell of the database, with ASTRO_CALENDAR_PROJECT set to the project folder:

    ASTRO_CALENDAR_PROJECT=/path/to/astro-project odoo shell -c odoo.conf -d DATABASE < import_astro.py
"""

import base64
import json
import os
import sys
from pathlib import Path

from odoo.fields import Command


def import_astro(environment, project_root):
    """Create the edition of the project from its data file and images, and return it.

    An edition of that year without months is filled instead and keeps its title and congregation.
    """
    payload = json.loads((project_root / "src/data/odoo-export.json").read_text(encoding="utf-8-sig"))
    year = payload["year"]
    months = payload["months"]
    if payload["schemaVersion"] != 2 or sorted(item["month"] for item in months) != list(range(1, 13)):
        raise ValueError("Astro format 2 with one record for each of the twelve months is expected.")
    edition_model = environment["int.kalender.year"]
    existing = edition_model.search([("year", "=", year)])
    if existing.month_ids:
        raise ValueError(f"There is already an edition for {year}. The import was stopped.")
    public = (project_root / "public").resolve(strict=True)

    def image_data(path):
        file = (public / path).resolve(strict=True)
        if not file.is_relative_to(public / "bilder"):
            raise ValueError(f"The image path must lie in public/bilder: {path}")
        return base64.b64encode(file.read_bytes())

    def entry_value(entry, sequence):
        return {
            "date": entry["date"],
            "name": entry["text"],
            "category": entry["category"],
            "column": entry["column"],
            "sequence": sequence,
            "detail": entry.get("detail") or False,
            "compact": bool(entry.get("compact")),
        }

    cover = payload["cover"]
    month_commands = [Command.create({
        "month": month["month"],
        "theme": month["theme"],
        "motto": month["motto"],
        "verse_lines": "\n".join(month["verse"]["lines"]),
        "verse_reference": month["verse"]["reference"],
        "thanksgiving": "\n\n".join(month["thanksgiving"]),
        "prayers": "\n\n".join(month["prayers"]),
        "photo": image_data(month["media"]["photo"]),
        "background": month["media"]["background"] and image_data(month["media"]["background"]),
        "photo_alt": month["media"]["photoAlt"],
        "entry_ids": [Command.create(entry_value(entry, index)) for index, entry in enumerate(month["entries"])],
    }) for month in months]
    values = {"cover_alt": cover["imageAlt"], "cover_image": image_data(cover["image"]), "month_ids": month_commands}
    if existing:
        existing.write(values)
        return existing
    return edition_model.create({"year": year, "title": cover["title"], "organization": cover["organization"], **values})


def run(environment):
    project = Path(os.environ["ASTRO_CALENDAR_PROJECT"]).resolve(strict=True)
    edition = import_astro(environment, project)
    edition._check_export_ready()
    environment.cr.commit()
    sys.stdout.write(f"Edition {edition.year}: {len(edition.month_ids)} months imported.\n")


if "env" in globals():
    run(env)  # noqa: F821 - the odoo shell provides env
