from odoo import fields, models
from odoo.tools import SQL


# A reference to a row that is not in the copy (a deleted article, a placeholder id) is left empty: the joins on the primary key of the other
# table keep only the ones that exist, so no link leads to a missing record.


class IntIbdbArticle(models.Model):
    _name = "int.ibdb.article"
    _description = "Article of the legacy ERP"
    _auto = False
    _order = "number desc"
    _rec_name = "name1"

    number = fields.Integer(string="Number", readonly=True)
    article_no = fields.Char(string="Article number", readonly=True)
    name1 = fields.Char(string="Description", readonly=True)
    name2 = fields.Char(string="Description 2", readonly=True)
    name3 = fields.Char(string="Description 3", readonly=True)
    short_name = fields.Char(readonly=True)
    order_no = fields.Char(string="Order number", readonly=True)
    ident1 = fields.Char(string="Identification 1", readonly=True, help="For a controller or a device the article number of the manufacturer, for example 3EGM009885R0001.")
    ident2 = fields.Char(string="Identification 2", readonly=True)
    drawing = fields.Char(readonly=True)
    unit = fields.Char(readonly=True)
    stock = fields.Float(digits=(16, 2), readonly=True)
    purchase_price = fields.Float(digits=(16, 2), readonly=True)
    sales_price = fields.Float(digits=(16, 2), readonly=True)
    location = fields.Char(readonly=True)
    note = fields.Text(readonly=True)
    created_on = fields.Date(readonly=True)
    bom_id = fields.Many2one("int.ibdb.bom", string="Bill of materials", readonly=True)
    line_ids = fields.One2many("int.ibdb.bom.line", "article_id", string="Used in", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            "SELECT a.oid AS id, a.nummer AS number, a.artnr AS article_no, a.bezeichnung1 AS name1, a.bezeichnung2 AS name2, a.bezeichnung3 AS name3,"
            " a.kurzbezeichnung AS short_name, a.bestellnr AS order_no, a.identnr1 AS ident1, a.identnr2 AS ident2, a.zeichnung AS drawing,"
            " a.einheit AS unit, a.bestand AS stock, a.eknetto AS purchase_price, a.vknetto AS sales_price, a.lagerort AS location,"
            " a.bemerkung AS note, a.anlage::date AS created_on, s.oid AS bom_id FROM ibdb.artikel a LEFT JOIN ibdb.stuecklisten s ON s.oid = a.stueckoid"
        )


class IntIbdbBom(models.Model):
    _name = "int.ibdb.bom"
    _description = "Bill of materials of the legacy ERP"
    _auto = False
    _order = "number desc"
    _rec_name = "name1"

    number = fields.Char(string="Number", readonly=True)
    name1 = fields.Char(string="Description", readonly=True)
    name2 = fields.Char(string="Description 2", readonly=True)
    name3 = fields.Char(string="Description 3", readonly=True)
    ident1 = fields.Char(string="Identification 1", readonly=True, help="The article number of the device or part, for example 3EGM092066R0001.")
    ident2 = fields.Char(string="Identification 2", readonly=True)
    customer_no = fields.Char(string="Customer article number", readonly=True)
    created_on = fields.Date(readonly=True)
    note = fields.Text(readonly=True)
    line_ids = fields.One2many("int.ibdb.bom.line", "bom_id", string="Positions", readonly=True)
    line_count = fields.Integer(string="Number of positions", compute="_compute_line_count")

    @property
    def _table_query(self):
        return SQL(
            "SELECT oid AS id, nummer AS number, bezeichnung1 AS name1, bezeichnung2 AS name2, bezeichnung3 AS name3, identnr1 AS ident1,"
            " identnr2 AS ident2, kdartnr AS customer_no, anlage::date AS created_on, bemerkung AS note FROM ibdb.stuecklisten"
        )

    def _compute_line_count(self):
        counts = dict(self.env["int.ibdb.bom.line"]._read_group([("bom_id", "in", self.ids)], ["bom_id"], ["__count"]))
        for bom in self:
            bom.line_count = counts.get(bom, 0)


class IntIbdbBomLine(models.Model):
    _name = "int.ibdb.bom.line"
    _description = "Position of a bill of materials of the legacy ERP"
    _auto = False
    _order = "sort, id"
    _rec_name = "name1"

    bom_id = fields.Many2one("int.ibdb.bom", string="Bill of materials", readonly=True)
    article_id = fields.Many2one("int.ibdb.article", string="Article", readonly=True)
    sort = fields.Integer(string="Sort", readonly=True)
    number = fields.Integer(string="Number", readonly=True)
    name1 = fields.Char(string="Description", readonly=True)
    name2 = fields.Char(string="Description 2", readonly=True)
    quantity = fields.Float(digits=(16, 3), readonly=True)
    unit = fields.Char(readonly=True)
    order_no = fields.Char(string="Order number", readonly=True)
    ident1 = fields.Char(string="Identification 1", readonly=True)
    place = fields.Char(string="Place of use", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            "SELECT p.oid AS id, s.oid AS bom_id, a.oid AS article_id, p.sortier AS sort, p.nummer AS number, p.bezeichnung1 AS name1,"
            " p.bezeichnung2 AS name2, p.anzahl AS quantity, p.einheit AS unit, p.bestellnr AS order_no, p.identnr1 AS ident1, p.einbauort AS place"
            " FROM ibdb.stuecklistenartikel p LEFT JOIN ibdb.stuecklisten s ON s.oid = p.soid LEFT JOIN ibdb.artikel a ON a.oid = p.artoid"
        )
