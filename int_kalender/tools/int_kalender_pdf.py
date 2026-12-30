import io
import logging
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from threading import BoundedSemaphore

from PIL import Image, ImageFilter

from odoo.tools.pdf import PdfReadError, PdfReader
from odoo.tools.translate import LazyTranslate

from .int_kalender_astro import json_bytes

_lt = LazyTranslate(__name__)
_logger = logging.getLogger(__name__)

RENDERER = Path(__file__).resolve().parent.parent / "pdf_renderer"
RENDER_TIMEOUT = 240
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "chrome")
LAYOUTS = (
    "classic", "panorama", "week_grid", "week_cards", "magazine", "event_index", "portrait",
    "day_blocks", "day_rows",
)
# A4 landscape at 150 dpi, far more than a blurred picture needs
SOFT_SIZE = (1754, 1240)
_render_slot = BoundedSemaphore(1)


class PdfRenderError(Exception):
    """Error of the PDF export whose message can be shown to an editor."""


def _executable(variable, candidates):
    configured = os.environ.get(variable)
    for candidate in (configured,) if configured else candidates:
        path = shutil.which(candidate)
        if path:
            return str(Path(path).resolve())
    raise PdfRenderError(_lt("Please set %(variable)s for the Odoo service (see the README of the module).", variable=variable))


def check_configuration():
    """Return the paths of Node.js and the browser, and check that Astro and Vivliostyle are installed.

    :raise PdfRenderError: if one of them is missing
    """
    node = _executable("INT_KALENDER_NODE", ("node",))
    browser = _executable("INT_KALENDER_CHROMIUM", BROWSERS)
    dependency_dir = RENDERER / "node_modules"
    if not all((dependency_dir / script).is_file() for script in ("astro/bin/astro.mjs", "@vivliostyle/cli/dist/cli.js")):
        raise PdfRenderError(_lt("Astro and Vivliostyle are missing. Run npm ci once in the folder pdf_renderer of the module."))
    return node, browser


def _stop_render(process):
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=5, check=True,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        process.kill()
    process.wait()


def _run_renderer(project, node, browser):
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    environment = {**os.environ, "ASTRO_TELEMETRY_DISABLED": "1"}
    log_path = project / "render.log"
    command = [node, str(RENDERER / "render.mjs"), str(project), browser]
    if os.name != "nt":
        # Odoo limits the address space of its process (limit_memory_hard), which Node.js and Astro need far more
        # of than they use; the shell lifts that limit for the renderer only and starts it as before when it cannot
        command = ["sh", "-c", 'ulimit -S -v unlimited 2>/dev/null; exec "$@"', "sh", *command]
    with log_path.open("wb") as log, subprocess.Popen(
        command,
        cwd=project, env=environment, stdin=subprocess.DEVNULL,
        stdout=log, stderr=subprocess.STDOUT, **kwargs,
    ) as process:
        try:
            result = process.wait(timeout=RENDER_TIMEOUT)
        except BaseException:
            _stop_render(process)
            raise
    if result:
        with log_path.open("rb") as log:
            log.seek(max(0, log_path.stat().st_size - 4000))
            _logger.warning("Astro/Vivliostyle returned %s:\n%s", result, log.read().decode("utf-8", errors="replace"))
        raise PdfRenderError(_lt("Astro or Vivliostyle could not build the calendar. The Odoo server log has the details."))


def _soft_picture(content):
    """Return the photo as a blurred and slightly lightened picture of the size of a page, as a JPEG."""
    with Image.open(io.BytesIO(content)) as source:
        photo = source.convert("RGB")
    # many photos carry a frame of their own, which would show as a stripe along the page
    edge_x, edge_y = photo.width // 25, photo.height // 25
    photo = photo.crop((edge_x, edge_y, photo.width - edge_x, photo.height - edge_y))
    width, height = SOFT_SIZE
    scale = max(width / photo.width, height / photo.height)
    photo = photo.resize((max(width, round(photo.width * scale)), max(height, round(photo.height * scale))))
    left, top = (photo.width - width) // 2, (photo.height - height) // 2
    photo = photo.crop((left, top, left + width, top + height)).filter(ImageFilter.GaussianBlur(34))
    output = io.BytesIO()
    Image.blend(photo, Image.new("RGB", SOFT_SIZE, "white"), 0.25).save(output, format="JPEG", quality=88)
    return output.getvalue()


def soft_backgrounds(payload, assets):
    """Give every month without a background one made from its photo.

    :return: copies of the data file and the images; the arguments stay as they are
    """
    assets = dict(assets)
    months = []
    for month in payload["months"]:
        media = month["media"]
        if not media["background"]:
            path = f"bilder/{payload['year']}/{month['month']:02}-weich.jpg"
            assets[path] = _soft_picture(assets[media["photo"]])
            month = {**month, "media": {**media, "background": path}}
        months.append(month)
    return {**payload, "months": months}, assets


def _stage_project(project, payload, assets, layout):
    shutil.copytree(RENDERER / "src", project / "src")
    for name in ("package.json", "astro.config.mjs", "vivliostyle.config.js"):
        shutil.copyfile(RENDERER / name, project / name)
    (project / "src/data").mkdir(exist_ok=True)
    (project / "src/data/odoo-export.json").write_bytes(json_bytes(payload))
    (project / "src/data/render-options.json").write_bytes(json_bytes({"layout": layout, "layoutLabel": layout, "previewMonth": None}))
    for name, image in assets.items():
        path = PurePosixPath(name)
        if (
            len(path.parts) != 3
            or path.parts[:2] != ("bilder", str(payload["year"]))
            or not path.name.isascii()
            or any(char in path.name for char in "\\/:")
            or path.name in (".", "..")
        ):
            raise PdfRenderError(_lt("An image path lies outside the calendar folder."))
        destination = project / "public" / Path(*path.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(image)


def render_pdf(payload, assets, *, layout="classic", soft_background=True):
    """Render the snapshot of an edition in a private project and return the complete PDF.

    :param payload: the data file of the export
    :param assets: the images of the export by their path in the project
    :param layout: the key of the layout of the monthly pages
    :param soft_background: make the missing backgrounds of the day rows layout from the month photos
    :raise PdfRenderError: if the PDF cannot be built
    """
    if layout not in LAYOUTS:
        raise PdfRenderError(_lt("The chosen calendar layout is unknown."))
    node, browser = check_configuration()
    if layout == "day_rows" and soft_background:
        payload, assets = soft_backgrounds(payload, assets)
    if not _render_slot.acquire(blocking=False):
        raise PdfRenderError(_lt("A PDF export is already running. Please try again in a moment."))
    try:
        with tempfile.TemporaryDirectory(prefix="int-kalender-") as directory:
            project = Path(directory)
            _stage_project(project, payload, assets, layout)
            _run_renderer(project, node, browser)
            body = (project / "kalender.pdf").read_bytes()
            if not body.startswith(b"%PDF-") or len(PdfReader(io.BytesIO(body)).pages) != 13:
                raise PdfRenderError(_lt("The PDF export must have a cover and twelve monthly pages."))
            return body
    except subprocess.TimeoutExpired as error:
        raise PdfRenderError(_lt("The PDF export stopped after %(seconds)s seconds.", seconds=RENDER_TIMEOUT)) from error
    except (OSError, PdfReadError) as error:
        _logger.warning("Calendar PDF could not be generated or read", exc_info=True)
        raise PdfRenderError(_lt("The PDF file could not be built or read on the server.")) from error
    finally:
        _render_slot.release()
