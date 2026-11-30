import unicodedata

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL

# What does not fall apart into a letter and a mark when the accents are taken off; PostgreSQL unaccent has the same rules for these.
EXTRA_FOLDING = str.maketrans({"ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th"})


def fold(text):
    """Return the text the way the search index keeps it: lower case, without accents (ä is a, ß is ss)."""
    text = (text or "").lower().translate(EXTRA_FOLDING)
    return "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char))


class IntIbdbSearch(models.Model):
    _name = "int.ibdb.search"
    _description = "Searchable row of the legacy ERP"
    _auto = False
    _order = "tbl, title, id"
    _rec_name = "title"

    tbl = fields.Char(string="Table", readonly=True)
    pk = fields.Char(string="Key", readonly=True)
    title = fields.Char(readonly=True)
    body_norm = fields.Char(string="Text (for the search)", readonly=True)
    search_text = fields.Char(
        string="Text",
        compute="_compute_search_text",
        search="_search_search_text",
        help="All the words must be in the text of the row, in any order. Case and accents do not matter.",
    )
    row_html = fields.Html(string="Row in the original", compute="_compute_row_html", sanitize=False)

    @property
    def _table_query(self):
        return SQL("SELECT id, tbl, pk, title, body_norm FROM ibdb.search_index")

    def _compute_search_text(self):
        self.search_text = False

    @api.model
    def _search_search_text(self, operator, value):
        """Return the rows that have all the words of the value in their text."""
        if operator not in ("ilike", "like") or not isinstance(value, str):
            return NotImplemented
        words = fold(value).split()
        if not words:
            return Domain.TRUE
        return Domain.AND([[("body_norm", "like", word)] for word in words])

    def _compute_row_html(self):
        tables = {table.tbl: table for table in self.env["int.ibdb.table"].search([("tbl", "in", self.mapped("tbl"))])}
        for row in self:
            table = tables.get(row.tbl)
            row.row_html = table._row_html(row.pk) if table else False
