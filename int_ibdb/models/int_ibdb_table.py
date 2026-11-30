import json

from markupsafe import Markup, escape

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL


class IntIbdbTable(models.Model):
    _name = "int.ibdb.table"
    _description = "Table of the legacy ERP"
    _auto = False
    _order = "tbl"
    _rec_name = "tbl"

    tbl = fields.Char(string="Table", readonly=True)
    source = fields.Char(string="Name in the original", readonly=True)
    row_count = fields.Integer(string="Rows", readonly=True)
    key_columns = fields.Char(string="Key", readonly=True, help="The columns that identify a row, as the original had them.")
    column_names = fields.Char(string="Columns", readonly=True)
    indexed = fields.Boolean(string="In the search", readonly=True, help="The rows of the table are found by the text search.")

    @property
    def _table_query(self):
        return SQL("SELECT id, tbl, source, row_count, key_columns, columns AS column_names, indexed FROM ibdb._tables")

    # === ROWS === #

    def action_open_rows(self):
        """Open the rows of this table that the search knows."""
        self.ensure_one()
        if not self.indexed:
            raise UserError(self.env._("The rows of %s are not in the search. Open one by its number from another table instead.", self.tbl))
        return {
            "type": "ir.actions.act_window",
            "name": self.tbl,
            "res_model": "int.ibdb.search",
            "view_mode": "list,form",
            "domain": [("tbl", "=", self.tbl)],
        }

    def _row_values(self, pk):
        """Return the row of this table with the given key as a dict {column: value}, or {} when there is none.

        The table and the columns come from the catalog of the copy, never from the user, so they are safe to use as identifiers.
        """
        self.ensure_one()
        keys = [key for key in (self.key_columns or "").split(",") if key]
        if keys:
            where = SQL("concat_ws('/', %s) = %s", SQL(", ").join(SQL("%s::text", SQL.identifier(key)) for key in keys), pk)
        else:
            where = SQL("%s::text = %s", SQL.identifier("_rowid"), pk)
        self.env.cr.execute(SQL("SELECT row_to_json(t)::text FROM %s t WHERE %s LIMIT 1", SQL.identifier("ibdb", self.tbl), where))
        row = self.env.cr.fetchone()
        return json.loads(row[0]) if row else {}

    def _row_html(self, pk):
        """Return the row as a two-column table, without the empty values."""
        self.ensure_one()
        values = self._row_values(pk)
        lines = [
            Markup("<tr><th>%s</th><td>%s</td></tr>") % (name, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
            for name, value in values.items()
            if value not in (None, "")
        ]
        if not lines:
            return Markup("<p class='text-muted'>%s</p>") % escape(self.env._("The row is not in the copy any more."))
        return Markup("<table class='table table-sm'><tbody>%s</tbody></table>") % Markup("").join(lines)
