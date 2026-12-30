"""The member directory: one A4 sheet, the families in cards below the pill of their surname.

The page is printed by the headless browser of the PDF export. A script in the page deals the cards onto four
columns and takes the largest type size at which everything fits on the sheet.
"""

import base64
import os
import re
import subprocess
import tempfile
from html import escape
from pathlib import Path

from odoo.tools.translate import LazyTranslate

from .int_kalender_pdf import BROWSERS, PdfRenderError, _executable, _render_slot, _stop_render

_lt = LazyTranslate(__name__)

DIRECTORY_TIMEOUT = 90
# Inter (SIL Open Font License, see LICENSE.txt next to it), embedded so that the server needs no installed font
FONT = Path(__file__).resolve().parent.parent / "static" / "fonts" / "InterVariable.woff2"


def _icon(paths):
    return (
        '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
        f'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    )


# line icons after the Lucide set, drawn inline so that the page needs no icon font
USERS = _icon(
    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
    '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
)
PIN = _icon('<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>')
PHONE = _icon(
    '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67'
    'A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6'
    'l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>'
)
CAKE = _icon(
    '<path d="M20 21v-8a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8"/><path d="M4 16s.5-1 2-1 2.5 2 4 2 2.5-2 4-2 2.5 2 4 2 2-1 '
    '2-1"/><path d="M2 21h20"/><path d="M7 8v3"/><path d="M12 8v3"/><path d="M17 8v3"/><path d="M7 4h.01"/>'
    '<path d="M12 4h.01"/><path d="M17 4h.01"/>'
)

STYLE = """
@page { size: A4 portrait; margin: 9mm 9mm 8mm; }
* { margin: 0; padding: 0; box-sizing: border-box; }
:root { --size: 11; --column: calc((192mm - 10.5mm) / 4); }
body { width: 192mm; font: calc(var(--size) * 1pt)/1.12 InterDirectory, 'Liberation Sans', Arial, sans-serif;
       color: #18181b; }
header { display: flex; justify-content: space-between; align-items: baseline; gap: 8pt;
         border-bottom: 1.6pt solid #166534; padding-bottom: 3pt; margin-bottom: 6pt; }
h1 { font: 700 12.2pt/1.1 InterDirectory, 'Liberation Sans', sans-serif; color: #166534; white-space: nowrap; }
h1 .total { font: 400 10pt InterDirectory, 'Liberation Sans', sans-serif; background: #dcfce7; border-radius: 99pt; padding: 1pt 7pt;
            vertical-align: .2em; }
header > span { color: #71717a; font-size: 7pt; white-space: nowrap; }
main { display: flex; align-items: flex-start; gap: 3.5mm; }
.next { break-before: page; }
.col { width: var(--column); flex: none; display: flow-root; }
.card { width: var(--column); flex: none; border: 1.4pt solid #5f8f6f; border-radius: 7pt;
        padding: 2.5pt 2.5pt 1pt; margin-bottom: 5pt; }
h2 { display: inline-block; font-size: calc((var(--size) + 1) * 1pt); color: #14532d; background: #dcfce7;
     border-radius: 99pt; padding: 0 6pt; margin-bottom: 1pt; }
.house { break-inside: avoid; margin-bottom: 1.5pt; }
.house + .house { border-top: .7pt solid #e4e4e7; padding-top: 1pt; }
.head p { color: #3f3f46; font-size: calc((var(--size) - 1.2) * 1pt); padding: 0 2pt; white-space: nowrap; }
.muted { color: #71717a; }
.dot { color: #a1a1aa; margin: 0 .35em; }
.area { margin-right: .45em; }
.number { color: #18181b; }
.ic { width: .85em; height: .85em; margin-right: .35em; vertical-align: -.08em; }
table { width: 100%; border-collapse: collapse; margin-top: 2pt; }
td { padding: 0 2pt; height: 1.3em; line-height: 1.3em; white-space: nowrap; vertical-align: middle;
     font-variant-numeric: tabular-nums; font-kerning: none; }
td.born { width: 1%; text-align: right; color: #3f3f46; font-size: calc((var(--size) - .8) * 1pt); }
td.born .ic { color: #5f8f6f; }
td.mobile { color: #3f3f46; font-size: calc((var(--size) - 1.2) * 1pt); }
"""

SCRIPT = """
Promise.all(['400', '700'].map((weight) => document.fonts.load(weight + ' 11px InterDirectory'))).then(() => {
  const main = document.querySelector('main');
  const source = main.innerHTML;
  const make = (parent, tag, name) =>
    parent.appendChild(Object.assign(document.createElement(tag), {className: name}));

  // one size for all address lines: the one that fits all but the longest, which alone stays smaller
  const fitAddresses = () => {
    const lines = [...document.querySelectorAll('.head p')];
    const fit = lines.map((line) => {
      let pixels = parseFloat(getComputedStyle(line).fontSize);
      while (line.scrollWidth > line.clientWidth && pixels > 6) {
        pixels -= .25;
        line.style.fontSize = pixels + 'px';
      }
      return pixels;
    });
    const common = [...fit].sort((x, y) => x - y)[Math.min(1, fit.length - 1)];
    lines.forEach((line, index) => { line.style.fontSize = Math.min(common, fit[index]) + 'px'; });
  };

  // fill column by column; a surname that goes on in the next column gets a card with its name there again
  const deal = () => {
    const cards = [...main.children];
    main.textContent = '';
    let column = make(main, 'div', 'col');
    const limit = 280 * 96 / 25.4 - main.getBoundingClientRect().top - 4;
    for (const card of cards) {
      const title = card.querySelector('h2').innerHTML;
      let box = null;
      for (const house of [...card.querySelectorAll('.house')]) {
        for (let attempt = 0; attempt < 2; attempt++) {
          const fresh = !box;
          if (fresh) {
            box = make(column, 'div', 'card');
            make(box, 'h2', '').innerHTML = title;
          }
          box.appendChild(house);
          if (column.offsetHeight <= limit || (fresh && box === column.firstChild)) break;
          house.remove();
          if (fresh) box.remove();
          box = null;
          column = make(main, 'div', 'col');
        }
      }
    }
  };

  for (let step = 55; step >= 35; step--) {
    document.documentElement.style.setProperty('--size', step / 5);
    main.innerHTML = source;
    fitAddresses();
    deal();
    if (main.children.length <= 4) return;
  }
  // too many members for one sheet even in the smallest size: the further columns go to further pages
  const columns = [...main.children];
  for (let start = 4; start < columns.length; start += 4) {
    const page = make(document.body, 'main', 'next');
    columns.slice(start, start + 4).forEach((column) => page.appendChild(column));
  }
});
"""


def directory_html(organization, stamp, total, surnames):
    """Return the page of the directory.

    :param str stamp: the date of the sheet as it is printed
    :param int total: the number of members
    :param list surnames: ``(surname, households)`` in the order of the sheet; a household is a dict with
        ``street``, ``city``, ``phone`` and ``persons``, those are dicts with ``name``, ``birthdate`` (a date or
        a false value) and ``mobile``
    """
    cards = "".join(
        f'<div class="card"><h2>{USERS}{escape(surname)}</h2>{"".join(_household(h) for h in households)}</div>'
        for surname, households in surnames
    )
    font = base64.b64encode(FONT.read_bytes()).decode()
    face = (
        "@font-face { font-family: InterDirectory; font-weight: 100 900; "
        f"src: url(data:font/woff2;base64,{font}) format('woff2'); }}"
    )
    return (
        f'<!DOCTYPE html><html lang="de"><meta charset="utf-8"><style>{face}{STYLE}</style>'
        f'<header><h1>{escape(organization)} · Mitglieder <span class="total">{total}</span></h1>'
        f'<span>Stand {escape(stamp)} · Nur für den Gebrauch in der Gemeinde</span></header>'
        f'<main>{cards}</main><script>{SCRIPT}</script></html>'
    )


def _place(street, city):
    """Return the address line: the street, then the city set back behind a dot."""
    if not (street and city):
        return escape(street or city or "")
    return f'{escape(street)}<span class="dot">·</span><span class="muted">{escape(city)}</span>'


def _number(number):
    """Return a phone number: the area code set back, the slash behind it left out."""
    parts = re.split(r"\s*[/\\]\s*", number or "", maxsplit=1)
    if len(parts) != 2:
        return f'<span class="number">{escape(parts[0])}</span>' if parts[0] else ""
    return f'<span class="muted area">{escape(parts[0])}</span><span class="number">{escape(parts[1])}</span>'


def _household(household):
    lines = [(PIN, _place(household["street"], household["city"])), (PHONE, _number(household["phone"]))]
    head = "".join(f"<p>{icon}{text}</p>" for icon, text in lines if text)
    rows = ""
    for person in household["persons"]:
        born = CAKE + person["birthdate"].strftime("%d.%m.%y") if person["birthdate"] else ""
        rows += f'<tr><td>{escape(person["name"])}</td><td class="born">{born}</td></tr>'
        if person["mobile"]:
            rows += f'<tr><td class="mobile" colspan="2">{PHONE}{_number(person["mobile"])}</td></tr>'
    return f'<div class="house"><div class="head">{head}</div><table>{rows}</table></div>'


def check_browser():
    """Return the path of the browser.

    :raise PdfRenderError: if there is none
    """
    return _executable("INT_KALENDER_CHROMIUM", BROWSERS)


def render_directory_pdf(html):
    """Print the page with the headless browser and return the PDF."""
    browser = check_browser()
    if not _render_slot.acquire(blocking=False):
        raise PdfRenderError(_lt("Another PDF is being built. Please try again in a minute."))
    try:
        with tempfile.TemporaryDirectory(prefix="int_kalender_", ignore_cleanup_errors=True) as folder:
            return _print(browser, Path(folder), html)
    finally:
        _render_slot.release()


def _print(browser, folder, html):
    page, output = folder / "page.html", folder / "page.pdf"
    page.write_text(html, encoding="utf-8")
    command = [
        browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
        f"--user-data-dir={folder / 'profile'}", "--no-pdf-header-footer", f"--print-to-pdf={output}", page.as_uri(),
    ]
    environment = {**os.environ}
    if os.name == "nt":
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW}
    else:
        kwargs = {"start_new_session": True}
        # the service account may have no writable home, and the address space limit of Odoo is too small here
        environment.update(HOME=str(folder), XDG_CONFIG_HOME=str(folder), XDG_CACHE_HOME=str(folder))
        command = ["sh", "-c", 'ulimit -S -v unlimited 2>/dev/null; exec "$@"', "sh", *command]
    with subprocess.Popen(
        command, cwd=folder, env=environment, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs,
    ) as process:
        try:
            process.wait(timeout=DIRECTORY_TIMEOUT)
        except subprocess.TimeoutExpired as error:
            _stop_render(process)
            raise PdfRenderError(_lt("The browser took too long to build the PDF.")) from error
        except BaseException:
            _stop_render(process)
            raise
    if not output.is_file():
        raise PdfRenderError(_lt("The browser could not build the PDF."))
    return output.read_bytes()
